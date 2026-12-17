#!/usr/bin/env python3
"""Tests for beat_grid.secciones — song sections by energy for music-driven pieces.

Covers: one section for flat energy, a loud middle detected as "pico" with
denser suggested cuts, isolated spikes not splitting a phrase, the
beat_file.py-compatible schema, and the end-to-end analysis of a synthetic
quiet-loud-quiet track.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import math
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import audio_viz as AV  # noqa: E402
import beat_grid as BG  # noqa: E402
import beat_sync as BS  # noqa: E402
import clonar_video as CV  # noqa: E402
import compilar_reel as CR  # noqa: E402


def compases(dbs, compas_s=2.0):
    return [{"compas": i, "t": i * compas_s, "db": db} for i, db in enumerate(dbs)]


class TestSecciones(unittest.TestCase):
    def test_energia_plana_es_una_seccion(self):
        s = BG.secciones(compases([-20.0] * 16), 32.0)
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0]["energia"], "media")
        self.assertEqual((s[0]["inicio"], s[0]["fin"]), (0.0, 32.0))

    def test_pico_en_el_medio(self):
        s = BG.secciones(compases([-30.0] * 8 + [-12.0] * 8 + [-30.0] * 8), 48.0)
        self.assertEqual([x["rol"] for x in s], ["intro", "pico", "outro"])
        self.assertEqual(s[1]["inicio"], 16.0)
        self.assertLess(s[1]["cortes_cada_beats"], s[0]["cortes_cada_beats"])

    def test_golpe_aislado_no_parte_la_frase(self):
        dbs = [-25.0] * 16
        dbs[5] = -10.0                       # un compás fuerte dentro de una frase
        self.assertEqual(len(BG.secciones(compases(dbs), 32.0)), 1)

    def test_esquema_compatible_con_beat_file(self):
        for x in BG.secciones(compases([-30.0] * 4 + [-10.0] * 4), 16.0):
            for k in ("nombre", "inicio", "fin"):
                self.assertIn(k, x)

    def test_vacio(self):
        self.assertEqual(BG.secciones([], 0.0), [])

    def test_pista_sintetica(self):
        with tempfile.TemporaryDirectory() as d:
            mus = os.path.join(d, "m.wav")
            expr = ("(if(lt(mod(t,0.5),0.06),sin(2*PI*60*t),0)+0.3*sin(2*PI*440*t))"
                    "*(if(between(t,16,32),1,0.12))")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"aevalsrc='{expr}':s=22050:d=48", mus], check=True)
            s = BG.analizar(mus)["secciones"]
        picos = [x for x in s if x["rol"] == "pico"]
        self.assertEqual(len(picos), 1)
        self.assertAlmostEqual(picos[0]["inicio"], 16.0, delta=1.1)
        self.assertAlmostEqual(picos[0]["fin"], 32.0, delta=1.1)


class TestRejillaNoCuelga(unittest.TestCase):
    """A1-A3: un BPM no finito o 0 no puede colgar el barrido ni dividir por cero."""

    def test_barrido_con_cero_no_divide(self):
        bpm, _beat0 = BG.ajustar_rejilla([0.1] * 10, 4.0, 0.0, 0.02)
        self.assertTrue(math.isfinite(bpm))

    def test_analizar_rechaza_el_rango_antes_de_abrir_el_audio(self):
        with self.assertRaises(ValueError) as ctx:
            BG.analizar("/no/existe.mp3", min_bpm=0, max_bpm=120)
        self.assertIn("BPM", str(ctx.exception))

    def test_beats_hasta_rechaza_infinito(self):
        with self.assertRaises(ValueError):
            BS.beats_hasta({"bpm": math.inf, "beat0": 0}, 30)

    def test_sincronizar_rechaza_bpm_cero(self):
        escenas = [{"from": 0.0, "to": 1.0}, {"from": 1.0, "to": 2.0}]
        with self.assertRaises(ValueError):
            BS.sincronizar_escenas(escenas, {"bpm": 0, "beat0": 0}, 10)

    def _cli(self, extra):
        salida = tempfile.mktemp(suffix=".json")
        try:
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "beat_file.py"),
                 "--bpm", "120", "--duracion", "2", "-o", salida, *extra],
                capture_output=True, text=True, timeout=5)
            self.assertNotEqual(r.returncode, 0, r.stderr)
            if os.path.exists(salida):
                with open(salida, encoding="utf-8") as fh:
                    self.assertNotIn("NaN", fh.read())
            return r
        finally:
            if os.path.exists(salida):
                os.remove(salida)

    def test_cli_rechaza_beat0_no_finito(self):
        r = self._cli(["--beat0", "-inf"])
        self.assertIn("beat0", r.stderr)

    def test_cli_rechaza_pico_nan(self):
        r = self._cli(["--pico", "nan"])
        self.assertIn("pico", r.stderr)


class TestReelYClon(unittest.TestCase):
    """A12, B3, B4 y A10 viven en modulos sin suite propia: se importan aqui."""

    def test_tramo_tiene_que_caber_en_el_xfade(self):
        self.assertFalse(CR._tramo_valido(0.0, 0.25))
        self.assertFalse(CR._tramo_valido(0.0, float("nan")))
        self.assertTrue(CR._tramo_valido(0.0, 1.0))

    def test_la_voz_del_cierre_sale_de_la_marca_y_el_pack(self):
        ruta = tempfile.mktemp(suffix=".json")
        try:
            CR._escribe_plan(ruta, [], ["Diez", "servicios"], ["Un", "equipo"],
                             "MarcaX", [], 8.0, "pack", "", "lema del pack")
            import json
            with open(ruta, encoding="utf-8") as fh:
                plan = json.load(fh)
            voz = plan["escenas"][-1]["voz"]
            self.assertNotIn("Seguridad ofensiva", voz)
            self.assertIn("MarcaX", voz)
            self.assertIn("lema del pack", voz)
        finally:
            if os.path.exists(ruta):
                os.remove(ruta)

    def test_cli_rechaza_duracion_mas_corta_que_el_xfade(self):
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "vacio.mp4")
            open(video, "wb").close()
            r = subprocess.run(
                [sys.executable, os.path.join(SCRIPTS, "compilar_reel.py"),
                 video, "-o", os.path.join(d, "out"), "--duracion", "0.1"],
                capture_output=True, text=True, timeout=15)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("duracion", r.stderr)

    def _cortes(self, stdout, **kwargs):
        proc = subprocess.CompletedProcess([], 0, stdout, "")
        with mock.patch("clonar_video.subprocess.run", return_value=proc):
            return CV.detectar_cortes("/tmp/video.mp4", 30.0, **kwargs)

    def test_conserva_un_silencio_medido(self):
        segs = self._cortes("silence_start: 4.20\n")
        self.assertEqual(segs[0]["origen"], "silencio")
        self.assertIn(4.2, [s["from"] for s in segs])
        self.assertNotIn(2.5, [s["from"] for s in segs])
        self.assertAlmostEqual(segs[-1]["to"], 30.0)

    def test_sin_silencios_cae_a_la_cadencia(self):
        segs = self._cortes("")
        self.assertGreaterEqual(len(segs), 3)
        self.assertEqual(segs[0]["origen"], "cadencia")
        self.assertEqual(segs[0]["rol"], "hook")
        self.assertEqual(segs[-1]["rol"], "cierre")

    def test_cadencia_explicita_ignora_los_silencios(self):
        def no_medir(*_a, **_k):
            raise AssertionError("con --cadencia no se miden silencios")

        with mock.patch("clonar_video.subprocess.run", side_effect=no_medir):
            segs = CV.detectar_cortes("/tmp/video.mp4", 30.0, cadencia=True)
        self.assertEqual(segs[0]["origen"], "cadencia")
        self.assertNotIn(4.2, [s["from"] for s in segs])

    def test_el_padre_del_video_se_crea_antes_de_ffmpeg(self):
        orden = []

        def padre(ruta):
            orden.append(("padre", ruta))

        def correr(cmd):
            orden.append(("ffmpeg", cmd))
            return subprocess.CompletedProcess(cmd, 0)

        with tempfile.TemporaryDirectory() as d:
            wav = os.path.join(d, "a.wav")
            open(wav, "wb").close()
            salida = os.path.join(d, "nested", "viz.mp4")
            argv = ["audio_viz.py", wav, "-o", salida, "--modo", "spectrum"]
            with mock.patch("audio_viz.asegurar_padre", side_effect=padre), \
                    mock.patch("audio_viz.probe", return_value={"duration": 1.0}), \
                    mock.patch("audio_viz.subprocess.run", side_effect=correr), \
                    mock.patch.object(sys, "argv", argv):
                AV.main()
        self.assertEqual(orden[0][0], "padre")
        self.assertTrue(orden[0][1].endswith("viz.mp4"))
        self.assertEqual(orden[1][0], "ffmpeg")


if __name__ == "__main__":
    unittest.main()
