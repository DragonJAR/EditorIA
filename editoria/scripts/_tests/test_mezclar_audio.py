#!/usr/bin/env python3
"""Tests de mezclar_audio.py — el ensamblado de voz + musica + SFX.

Cubre: la resolucion de cada ancla (escena, absoluta, palabra, beat, pico),
el salto de cues que no se pueden resolver, la densidad con turno y el
contrato de la CLI. El grafo de mezcla se prueba de punta a punta con un
video sintetico. Y el arreglo por compases de la musica (`musica.py
arreglar`), que deja la pista y su rejilla listas para el mezclador.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import mezclar_audio as M  # noqa: E402


def _plan(duracion=20.0, escenas=None, voz=None):
    escenas = escenas if escenas is not None else [
        {"tipo": "apertura", "from": 0.0, "to": 5.0},
        {"tipo": "bento", "from": 5.0, "to": 12.0},
        {"tipo": "final", "from": 12.0, "to": 20.0},
    ]
    if voz is not None:
        escenas[0]["voz"] = voz
    return {"duracion": duracion, "escenas": escenas}


GRID = {"bpm": 120.0, "beat0": 0.5, "picos": [{"t": 1.0}, {"t": 2.5}, {"t": 4.0}]}


class TestAnclas(unittest.TestCase):
    def test_escena(self):
        t, err = M.resolver(_plan(), {"ancla": "escena", "escena": 2, "at": 0.3}, None, None)
        self.assertIsNone(err)
        self.assertAlmostEqual(t, 5.3)

    def test_absoluta(self):
        t, err = M.resolver(_plan(), {"ancla": "absoluta", "t": 12.4}, None, None)
        self.assertIsNone(err)
        self.assertAlmostEqual(t, 12.4)

    def test_beat(self):
        t, err = M.resolver(_plan(), {"ancla": "beat", "beat": 3}, None, GRID)
        self.assertIsNone(err)
        self.assertAlmostEqual(t, 0.5 + 2 * 0.5)

    def test_pico(self):
        t, err = M.resolver(_plan(), {"ancla": "pico", "pico": 2}, None, GRID)
        self.assertIsNone(err)
        self.assertAlmostEqual(t, 2.5)

    def test_palo_sin_rejilla_falla(self):
        t, err = M.resolver(_plan(), {"ancla": "beat", "beat": 3}, None, None)
        self.assertIsNone(t)
        self.assertIn("rejilla", err)

    def test_pico_fuera_de_rango(self):
        t, err = M.resolver(_plan(), {"ancla": "pico", "pico": 99}, None, GRID)
        self.assertIsNone(t)
        self.assertIsNotNone(err)

    def test_escena_fuera_de_rango(self):
        t, err = M.resolver(_plan(), {"ancla": "escena", "escena": 9, "at": 0.1}, None, None)
        self.assertIsNone(t)
        self.assertIn("rango", err)

    def test_ancla_desconocida(self):
        t, err = M.resolver(_plan(), {"ancla": "telepatia"}, None, None)
        self.assertIsNone(t)
        self.assertIn("ancla", err)

    def test_palabra_usa_el_indice_global(self):
        # la voz de la escena 1 son 3 palabras; la palabra 2 cae en la global 2
        plan = _plan(voz="una dos tres")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"palabras": [{"texto": w, "inicio": i * 0.5, "fin": i * 0.5 + 0.4}
                                    for i, w in enumerate(["una", "dos", "tres"])]}, f)
            ruta = f.name
        try:
            t, err = M.resolver(plan, {"ancla": "palabra", "escena": 1, "palabra": 2}, ruta, None)
            self.assertIsNone(err)
            self.assertAlmostEqual(t, 0.5)
        finally:
            os.unlink(ruta)

    def test_indice_de_palabras_por_escena(self):
        plan = _plan(voz="una dos tres")
        idx = M._indice_palabras_por_escena(plan)
        self.assertIn(0, idx)
        self.assertEqual(idx[0][1], 3)

    def test_el_indice_cuenta_lo_hablado_no_los_tags(self):
        plan = _plan(escenas=[
            {"tipo": "a", "from": 0.0, "to": 1.0, "voz": "[slowly] Hola mundo"},
            {"tipo": "b", "from": 1.0, "to": 2.0, "voz": "A B C"},
        ])
        idx = M._indice_palabras_por_escena(plan)
        self.assertEqual(idx[0], (0, 2))
        self.assertEqual(idx[1], (2, 3))
        pausa = _plan(voz="[long pause] Hola")
        self.assertEqual(M._indice_palabras_por_escena(pausa)[0][1], 1)


class TestDensidad(unittest.TestCase):
    def test_limites_de_densidad(self):
        self.assertEqual(M.CUES_MIN_MIN, 8)
        self.assertEqual(M.CUES_MIN_MAX, 12)

    def test_sonidos_del_pack(self):
        self.assertIn("click", M.SONIDOS)
        self.assertEqual(len(M.SONIDOS), 8)


class TestCli(unittest.TestCase):
    def _correr(self, args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "mezclar_audio.py")] + args,
                              capture_output=True, text=True, timeout=600)

    def test_plan_inexistente_da_error_claro(self):
        r = self._correr([os.path.join(tempfile.gettempdir(), "no_existe_plan.json"),
                           "--video", os.path.join(tempfile.gettempdir(), "no_existe.mp4"),
                           "-o", os.path.join(tempfile.gettempdir(), "x.mp4")])
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_help_funciona(self):
        r = self._correr(["--help"])
        self.assertEqual(r.returncode, 0)
        self.assertIn("--voz-palabras", r.stdout)
        self.assertIn("--grid", r.stdout)

    def test_ensamblado_completo(self):
        """video + voz + musica + SFX: el resultado tiene audio y dura lo mismo."""
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "v.mp4")
            voz = os.path.join(d, "v.wav")
            musica = os.path.join(d, "m.wav")
            sfx = os.path.join(d, "sfx")
            os.makedirs(sfx)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                           "color=c=black:s=320x240:d=2:r=24", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", video], check=True, timeout=180)
            for nombre in ("click", "ding"):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                "sine=frequency=800:duration=0.2", "-c:a", "pcm_s16le",
                                os.path.join(sfx, f"{nombre}.wav")], check=True, timeout=120)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "sine=frequency=220:duration=2", "-c:a", "pcm_s16le", voz],
                           check=True, timeout=120)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "sine=frequency=330:duration=2", "-c:a", "pcm_s16le", musica],
                           check=True, timeout=120)
            plan = {"duracion": 2.0, "escenas": [{"tipo": "apertura", "from": 0.0, "to": 2.0}],
                    "sfx": [{"escena": 1, "ancla": "escena", "at": 0.2, "sonido": "click"},
                            {"escena": 1, "ancla": "absoluta", "t": 1.0, "sonido": "ding"}]}
            ruta = os.path.join(d, "plan.json")
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(plan, f)
            out = os.path.join(d, "final.mp4")
            r = self._correr([ruta, "--video", video, "--voz", voz, "--musica", musica,
                               "--pack", sfx, "-o", out])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(out))
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                    "stream=codec_type", "-of", "csv=p=0", out],
                                   capture_output=True, text=True)
            self.assertIn("audio", probe.stdout)


class TestNivelMusica(unittest.TestCase):
    """La música sola va a 0.8 (como `musica.py musiconly`); bajo la voz, a 0.12.

    Sin este matiz una pieza sin voz queda 16 dB demasiado baja: es el mismo
    nivel que la ruta antigua, y las dos rutas tienen que coincidir.
    """

    def _correr(self, args):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "mezclar_audio.py")] + args,
                              capture_output=True, text=True, timeout=600)

    def _pico(self, ruta, desde=None, dur=None):
        cmd = ["ffmpeg", "-hide_banner", "-nostats"]
        if desde is not None:
            cmd += ["-ss", str(desde)]
        if dur is not None:
            cmd += ["-t", str(dur)]
        cmd += ["-i", ruta, "-af", "astats=metadata=1:reset=0", "-f", "null", "-"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        for linea in r.stderr.splitlines():
            if "Peak level dB" in linea:
                return float(linea.split(":")[-1].strip())
        self.fail("astats no devolvio pico para " + ruta)

    def _material(self, d):
        video = os.path.join(d, "v.mp4")
        musica = os.path.join(d, "m.wav")
        voz = os.path.join(d, "voz.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=black:s=320x240:d=4:r=24", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", video], check=True, timeout=180)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=330:duration=4", "-c:a", "pcm_s16le", musica],
                       check=True, timeout=120)
        # la voz dura 1 s y arranca en 0: despues hay una ventana solo con musica
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=220:duration=1", "-c:a", "pcm_s16le", voz],
                       check=True, timeout=120)
        plan = {"duracion": 4.0, "escenas": [{"tipo": "apertura", "from": 0.0, "to": 4.0}]}
        ruta = os.path.join(d, "plan.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(plan, f)
        return video, musica, voz, ruta

    def test_musica_sola_coincide_con_musica_py_musiconly(self):
        with tempfile.TemporaryDirectory() as d:
            video, musica, _voz, plan = self._material(d)
            a = os.path.join(d, "a.mp4")
            b = os.path.join(d, "b.mp4")
            # el NIVEL de la cama es el mismo que el de musica.py: se compara
            # la mezcla cruda (la normalización de plataforma va aparte)
            r = self._correr([plan, "--video", video, "--musica", musica, "-o", a,
                              "--sin-normalizar"])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "musica.py"),
                                "musiconly", "-v", video, "-m", musica, "-o", b],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertAlmostEqual(self._pico(a), self._pico(b), delta=0.5)


    def test_por_defecto_sale_al_objetivo_de_reels(self):
        """La mezcla sale a -14 LUFS y TP <= -1,0 dBTP (Reels) sin pasos
        extra: antes salía cruda (medido: -33 LUFS con cama + SFX)."""
        sys.path.insert(0, os.path.join(SCRIPTS, "ffmpeg_tools"))
        import loudness as L
        with tempfile.TemporaryDirectory() as d:
            video, musica, _voz, plan = self._material(d)
            a = os.path.join(d, "a.mp4")
            r = self._correr([plan, "--video", video, "--musica", musica, "-o", a])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            m = L.measure(a, -14.0, -1.0, 11.0)
            self.assertAlmostEqual(float(m["input_i"]), -14.0, delta=1.0)
            self.assertLessEqual(float(m["input_tp"]), -1.0 + 0.05)

    def test_bajo_la_voz_la_musica_baja_unos_16_db(self):
        with tempfile.TemporaryDirectory() as d:
            video, musica, voz, plan = self._material(d)
            solo = os.path.join(d, "solo.mp4")
            convoz = os.path.join(d, "convoz.mp4")
            self.assertEqual(self._correr([plan, "--video", video, "--musica", musica,
                                           "-o", solo, "--sin-normalizar"]).returncode, 0)
            self.assertEqual(self._correr([plan, "--video", video, "--musica", musica,
                                           "--voz", voz, "-o", convoz,
                                           "--sin-normalizar"]).returncode, 0)
            # ventana sin voz (2.0-3.5 s): solo la musica
            ventana = {"desde": 2.0, "dur": 1.5}
            alto = self._pico(solo, **ventana)
            bajo = self._pico(convoz, **ventana)
            self.assertGreater(alto - bajo, 10.0,
                               f"la musica bajo la voz solo cayo {alto - bajo:.1f} dB")

    def test_el_modo_sale_dicho_en_la_salida(self):
        with tempfile.TemporaryDirectory() as d:
            video, musica, voz, plan = self._material(d)
            r = self._correr([plan, "--video", video, "--musica", musica,
                               "-o", os.path.join(d, "a.mp4")])
            self.assertIn("musica sola", r.stdout)
            r = self._correr([plan, "--video", video, "--musica", musica, "--voz", voz,
                               "-o", os.path.join(d, "b.mp4")])
            self.assertIn("musica+voz", r.stdout)


class TestGuion(unittest.TestCase):
    """El guion se genera del plan: escrito a mano, desplaza las anclas."""

    def test_el_texto_hablado_no_tiene_tags_ni_asteriscos(self):
        import voz_off as V
        self.assertEqual(V.texto_hablado("Hola [slowly] mundo"), "Hola mundo")
        self.assertEqual(V.texto_hablado("Mira *antes* esto"), "Mira antes esto")
        self.assertEqual(V.texto_hablado("[calm] Bien. [long pause] Listo."),
                         "Bien. Listo.")

    def test_el_guion_sale_del_plan_sin_necesitar_la_api(self):
        """Sin key de TTS el guion se escribe igual: no depende de la API."""
        import voz_off as V
        with tempfile.TemporaryDirectory() as d:
            plan = {"duracion": 6.0, "tamano": "1080x1920", "escenas": [
                {"tipo": "apertura", "from": 0.0, "to": 3.0, "voz": "Hola [slowly] mundo"},
                {"tipo": "bento", "from": 3.0, "to": 6.0, "voz": "Mira *antes* esto"}]}
            ruta = os.path.join(d, "plan.json")
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(plan, f)
            guion = os.path.join(d, "guion.txt")
            clave = os.environ.pop("ELEVENLABS_API_KEY", None)
            try:
                r = subprocess.run(
                    [sys.executable, os.path.join(SCRIPTS, "voz_off.py"), ruta,
                     "-o", os.path.join(d, "voz.mp3"), "--guion", guion],
                    capture_output=True, text=True, timeout=300)
            finally:
                if clave is not None:
                    os.environ["ELEVENLABS_API_KEY"] = clave
            self.assertTrue(os.path.exists(guion),
                            f"el guion debe escribirse antes del TTS:\n{r.stdout}\n{r.stderr}")
            with open(guion, encoding="utf-8") as f:
                texto = f.read()
            self.assertIn("Hola mundo", texto)
            self.assertIn("Mira antes esto", texto)
            self.assertNotIn("[", texto)
            self.assertNotIn("*", texto)


class TestArregloPorCompases(unittest.TestCase):
    """`musica.py arreglar`: el arreglo por compases de references/audio.md.

    La pista de prueba tiene compases de 1 s (240 BPM) que empiezan en 0.25 s.
    Cada compás lleva una marca de 1 ms en su "uno" y un tono cuya amplitud
    dice qué compás es, así el resultado se puede leer muestra a muestra:
    dónde cae cada "uno" y qué compás suena después.
    """

    SR, COMPAS, C0, N = 48000, 1.0, 0.25, 8
    GRID = {"bpm": 240.0, "beat0": 0.25, "compas0": 0.25, "duracion": 8.25,
            "compases": [{"compas": c, "t": 0.25 + c, "kick": "K...", "db": -20.0 + c}
                         for c in range(8)],
            "picos": [{"t": 1.25, "fuerza": 1.0}, {"t": 6.75, "fuerza": 0.5}]}

    def _material(self, d):
        import math
        import struct
        import wave
        n = int((self.C0 + self.N * self.COMPAS) * self.SR)
        datos = []
        for i in range(n):
            t = i / self.SR - self.C0
            if t < 0:
                datos.append(0)
                continue
            c = int(t // self.COMPAS)
            en_marca = (t - c * self.COMPAS) < 0.001
            v = 0.95 if en_marca else 0.05 * (c + 1) * math.sin(2 * math.pi * 440 * t)
            datos.append(int(v * 32767))
        pista = os.path.join(d, "pista.wav")
        with wave.open(pista, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(self.SR)
            w.writeframes(struct.pack(f"<{n}h", *datos))
        grid = os.path.join(d, "grid.json")
        with open(grid, "w", encoding="utf-8") as fh:
            json.dump(self.GRID, fh)
        return pista, grid

    def _arreglar(self, d, tomar, *extra):
        pista, grid = self._material(d)
        out = os.path.join(d, "arreglo.wav")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "musica.py"), "arreglar",
                            "-m", pista, "--grid", grid, "--tomar", tomar, "-o", out, *extra],
                           capture_output=True, text=True, timeout=600)
        return r, out

    def _leer(self, wav):
        """Canal izquierdo en -1..1."""
        import struct
        import wave
        with wave.open(wav, "rb") as w:
            self.assertEqual(w.getframerate(), self.SR)
            ch, n = w.getnchannels(), w.getnframes()
            crudo = struct.unpack(f"<{n * ch}h", w.readframes(n))
        return [v / 32767 for v in crudo[::ch]]

    def _unos(self, x):
        """Segundo en que empieza cada marca de "uno"."""
        out, dentro = [], False
        for i, v in enumerate(x):
            if abs(v) >= 0.8 and not dentro:
                out.append(i / self.SR)
            dentro = abs(v) >= 0.8
        return out

    def _compas_que_suena(self, x, t):
        """Compás fuente que suena alrededor de t (None = silencio)."""
        seg = x[int((t - 0.1) * self.SR):int((t + 0.1) * self.SR)]
        amp = (2 * sum(v * v for v in seg) / len(seg)) ** 0.5
        return None if amp < 0.01 else round(amp / 0.05) - 1

    def test_cada_uno_cae_en_la_rejilla_de_la_pieza_y_suena_el_compas_pedido(self):
        with tempfile.TemporaryDirectory() as d:
            r, out = self._arreglar(d, "4-6,1-2,silencio:1,6-8", "--fade-out", "0")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            x = self._leer(out)
            # seis compases de 1 s: la pieza dura lo que suman, ni una muestra más
            self.assertAlmostEqual(len(x) / self.SR, 6.0, delta=0.001)
            # el primer segmento arranca en 0 s y cada empalme termina en el "uno":
            # ninguna marca se mueve, ninguna se duplica, ninguna se cuela
            unos = self._unos(x)
            self.assertEqual(len(unos), 5, unos)
            for real, esperado in zip(unos, [0.0, 1.0, 2.0, 4.0, 5.0]):
                self.assertAlmostEqual(real, esperado, delta=0.0005)
            self.assertEqual([self._compas_que_suena(x, t + 0.5) for t in range(6)],
                             [4, 5, 1, None, 6, 7])
            self.assertIn("OK", r.stdout)

    def test_el_empalme_es_un_cruce_que_termina_en_el_uno(self):
        """Justo antes del "uno" suenan los dos compases a la vez (el cruce);
        desde el "uno" solo el compás que entra, a su nivel completo."""
        with tempfile.TemporaryDirectory() as d:
            r, out = self._arreglar(d, "6-7,1-2", "--cruce", "0.1", "--fade-out", "0")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            x = self._leer(out)

            def amp(a, b):
                seg = x[int(a * self.SR):int(b * self.SR)]
                return (2 * sum(v * v for v in seg) / len(seg)) ** 0.5
            self.assertAlmostEqual(amp(0.5, 0.85), 0.35, delta=0.01)    # compás 6 solo
            self.assertAlmostEqual(amp(1.01, 1.05), 0.10, delta=0.01)   # compás 1 solo, ya entero
            mitad = amp(0.94, 0.96)                                     # mitad del cruce
            self.assertLess(mitad, 0.34)
            self.assertGreater(mitad, 0.11)

    def test_dur_rellena_o_recorta_y_el_final_se_funde(self):
        with tempfile.TemporaryDirectory() as d:
            r, out = self._arreglar(d, "0-2", "--dur", "3.5")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertAlmostEqual(len(self._leer(out)) / self.SR, 3.5, delta=0.001)
            r, out = self._arreglar(d, "0-4", "--dur", "2.5", "--fade-out", "0.5")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            x = self._leer(out)
            self.assertAlmostEqual(len(x) / self.SR, 2.5, delta=0.001)
            self.assertLess(max(abs(v) for v in x[-48:]), 0.01)         # termina en silencio
            self.assertEqual(self._compas_que_suena(x, 1.5), 1)         # antes del fundido, intacto

    def test_la_cola_abierta_llega_al_final_de_la_pista(self):
        with tempfile.TemporaryDirectory() as d:
            r, out = self._arreglar(d, "2-3,6-", "--fade-out", "0")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertAlmostEqual(len(self._leer(out)) / self.SR, 3.0, delta=0.001)

    def test_mide_los_cortes_con_la_metrica_de_la_puerta(self):
        """Los cortes se miden con beat_sync.medir_sincronia (±1 frame), la
        misma cuenta que imprime medir_animacion: no hay una segunda métrica."""
        with tempfile.TemporaryDirectory() as d:
            r, _ = self._arreglar(d, "4-6,1-2,6-8", "--cortes", "1", "2", "4")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("cortes en el uno del compás: 100.0 % de 3", r.stdout)
            r, _ = self._arreglar(d, "4-6,1-2,6-8", "--cortes", "1", "2.4")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("cortes en el uno del compás: 50.0 % de 2", r.stdout)
            self.assertIn("2.400 s queda a 400 ms del uno", r.stdout)
            plan = os.path.join(d, "plan.json")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump(_plan(4.0, [{"tipo": "apertura", "from": 0.0, "to": 2.0},
                                      {"tipo": "final", "from": 2.0, "to": 4.0}]), fh)
            r, _ = self._arreglar(d, "4-6,1-2,6-8", "--plan", plan)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("cortes en el uno del compás: 100.0 % de 1", r.stdout)

    def test_grid_out_describe_la_pista_arreglada(self):
        """Tras el arreglo la rejilla de la pista fuente ya no vale: los SFX
        anclados por beat o por pico necesitan la de la pieza."""
        with tempfile.TemporaryDirectory() as d:
            g = os.path.join(d, "grid_pieza.json")
            r, _ = self._arreglar(d, "6-8,silencio:1,1-2", "--grid-out", g)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(g, encoding="utf-8") as fh:
                grid = json.load(fh)
            self.assertEqual((grid["bpm"], grid["beat0"], grid["compas0"], grid["duracion"]),
                             (240.0, 0.0, 0.0, 4.0))
            self.assertEqual([(c["compas"], c["t"], c["db"]) for c in grid["compases"]],
                             [(0, 0.0, -14.0), (1, 1.0, -13.0), (2, 2.0, -180.0), (3, 3.0, -19.0)])
            # el pico de 6.75 s (compás 6) pasa a 0.5 s; el de 1.25 s (compás 1), a 3.0 s
            self.assertEqual([p["t"] for p in grid["picos"]], [0.5, 3.0])
            self.assertEqual(grid["picos"][0]["fuerza"], 0.5)
            self.assertTrue(grid["secciones"])
            # la misma rejilla sirve a las anclas del mezclador
            self.assertAlmostEqual(M._instante_beat(grid, 5), 1.0)
            self.assertAlmostEqual(M._instante_pico(grid, 2), 3.0)

    def test_pedidos_imposibles_fallan_sin_escribir_nada(self):
        casos = {"3-3": "vacío", "5-2": "vacío", "0-9": "compás 9", "x-2": "no se entiende",
                 "silencio:0": "silencio", "silencio:1": "ningún compás", "": "--tomar",
                 "2-,4-6": "solo el último"}
        with tempfile.TemporaryDirectory() as d:
            for tomar, pista_del_error in casos.items():
                r, out = self._arreglar(d, tomar)
                self.assertNotEqual(r.returncode, 0, tomar)
                self.assertIn("ERROR", r.stderr, tomar)
                self.assertIn(pista_del_error, r.stderr, tomar)
                self.assertFalse(os.path.exists(out), tomar)

    def test_rejilla_sin_tempo_o_cruce_mas_largo_que_medio_compas(self):
        with tempfile.TemporaryDirectory() as d:
            pista, _grid = self._material(d)
            mala = os.path.join(d, "mala.json")
            with open(mala, "w", encoding="utf-8") as fh:
                json.dump({"beat0": 0.0}, fh)
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "musica.py"), "arreglar",
                                "-m", pista, "--grid", mala, "--tomar", "0-2",
                                "-o", os.path.join(d, "x.wav")], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("bpm", r.stderr)
            r, _ = self._arreglar(d, "0-2,4-6", "--cruce", "0.6")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--cruce", r.stderr)
            with open(mala, "w", encoding="utf-8") as fh:
                json.dump(_plan(4.0, [{"tipo": "apertura", "from": 0.0, "to": 4.0}]), fh)
            r, out = self._arreglar(d, "0-2,4-6", "--plan", mala)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--plan", r.stderr)
            self.assertFalse(os.path.exists(out))

    def test_lo_que_falla_despues_de_validar_tampoco_deja_la_pista_a_medias(self):
        """La rejilla nueva se arma y se guarda ANTES de tocar el audio: una
        rejilla con compases sin sus campos, o un --grid-out que no se puede
        escribir, fallan con ERROR y sin dejar el arreglo en disco."""
        with tempfile.TemporaryDirectory() as d:
            r, out = self._arreglar(d, "0-2,4-6", "--grid-out", d)      # una carpeta
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(r.stderr.startswith("ERROR"), r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertFalse(os.path.exists(out))
            pista, _grid = self._material(d)
            # una salida nunca pisa una entrada ni a la otra salida
            antes = {p: open(p, "rb").read() for p in (pista, _grid)}
            for extra, salida in ((("--grid-out", _grid), None), (("--grid-out", out), None),
                                  ((), pista), ((), _grid)):
                r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "musica.py"), "arreglar",
                                    "-m", pista, "--grid", _grid, "--tomar", "0-2",
                                    "-o", salida or out, *extra], capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0, (extra, salida))
                self.assertIn("mismo archivo", r.stderr)
                self.assertFalse(os.path.exists(out))
                self.assertEqual({p: open(p, "rb").read() for p in antes}, antes)
            rota = os.path.join(d, "rota.json")
            with open(rota, "w", encoding="utf-8") as fh:
                json.dump({"bpm": 240.0, "beat0": 0.25, "compas0": 0.25, "duracion": 8.25,
                           "compases": [{"compas": 0, "t": 0.25}], "picos": []}, fh)
            out = os.path.join(d, "x.wav")
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "musica.py"), "arreglar",
                                "-m", pista, "--grid", rota, "--tomar", "0-2", "-o", out],
                               capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(r.stderr.startswith("ERROR"), r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
