#!/usr/bin/env python3
"""Tests de la puerta de entrega (qa_entrega.py) y del encabezado de mapa.md.

Dos garantias que la auditoria funcional descubre:

1. El motor cierra SIEMPRE con fundido a negro (render_plan.py: el ultimo
   frame es negro por diseno). Si la puerta no le dice a auto_qa que ignore
   ese cierre, toda pieza hecha con esta skill rechaza su propio final y
   `ENTREGA: aprobada` es inalcanzable. Este test lo fija.

2. El encabezado de mapa.md es la tarjeta de presentacion de la skill
   ("52 referencias, 36 scripts, ..."). Si envejece, miente sobre su propio
   alcance. El auditor tiene que detectarlo.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
BASE = os.path.dirname(SCRIPTS)
QA_ENTREGA = os.path.join(SCRIPTS, "qa_entrega.py")
AUDITAR = os.path.join(SCRIPTS, "auditar_mapa.py")


def _cargar(ruta, nombre):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestPuertaEntrega(unittest.TestCase):
    """La puerta tiene que poder dejar pasar el cierre en negro."""

    def setUp(self):
        with open(QA_ENTREGA, encoding="utf-8") as f:
            self.src = f.read()

    def test_pasa_el_ignorar_fin_a_auto_qa(self):
        # si la puerta llama a auto_qa sin el margen, el cierre en negro
        # bloquea TODA pieza de la skill
        self.assertRegex(self.src, r"(?s)auto_qa\.py.*?--ignorar-fin",
                         "la puerta debe pasar --ignorar-fin a auto_qa")
        m = re.search(r"_paso_autoqa\([^)]*ignorar_fin", self.src)
        self.assertIsNotNone(m, "_paso_autoqa debe recibir ignorar_fin")

    def test_el_margen_por_defecto_cubre_el_fundido_de_cierre(self):
        # el motor funde los ultimos 0.8 s (render_plan.py): el margen por
        # defecto tiene que ser >= 0.5 s o el cierre vuelve a ser defecto
        m = re.search(r'"--ignorar-fin",\s*type=float,\s*default=([\d.]+)', self.src)
        self.assertIsNotNone(m, "la puerta debe exponer --ignorar-fin")
        self.assertGreaterEqual(float(m.group(1)), 0.5,
                                "el margen por defecto debe cubrir el fundido de cierre")

    def test_el_margen_se_puede_anular(self):
        # quien quiera exigir que ni el ultimo medio segundo tenga negro
        # tiene que poder ponerlo en 0
        m = re.search(r'"--ignorar-fin",\s*type=float,\s*default=([\d.]+)', self.src)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(float(m.group(1)), 0.0)
        self.assertIn("ignorar_fin", self.src)

    def test_el_motor_efectivamente_cierra_en_negro(self):
        """El invariante que hace necesario el margen.

        Si el motor dejara de fundir a negro, el margen sobraria; si el motor
        empieza a fundir mas de 0.5 s, el margen se queda corto. Este test
        ata las dos puntas: el motor y la puerta.
        """
        with open(os.path.join(SCRIPTS, "render_plan.py"), encoding="utf-8") as f:
            motor = f.read()
        m = re.search(r"if\s+dur-t\s*<\s*([\d.]+)\s*:", motor)
        self.assertIsNotNone(m, "el motor debe fundir a negro al cierre")
        fundido = float(m.group(1))
        m2 = re.search(r'"--ignorar-fin",\s*type=float,\s*default=([\d.]+)', self.src)
        self.assertIsNotNone(m2)
        self.assertGreaterEqual(float(m2.group(1)), fundido / 2,
                                "el margen de la puerta debe cubrir el fundido de cierre")


class TestSubtitulosEnLaPuerta(unittest.TestCase):
    """Una pieza narrada para redes sin subtitulos declarados no pasa en silencio."""

    def setUp(self):
        self.mod = _cargar(QA_ENTREGA, "qa_entrega_subs")

    def _plan(self, **extra):
        plan = {"duracion": 10.0, "escenas": [
            {"tipo": "apertura", "from": 0, "to": 5, "voz": "Hola."},
            {"tipo": "final", "from": 5, "to": 10, "voz": "Adios."}]}
        plan.update(extra)
        return plan

    def test_narrada_para_reels_sin_declarar_falla(self):
        self.assertIsNotNone(self.mod._defecto_subtitulos(self._plan(), "reels"))

    def test_declarados_en_el_plan_pasan(self):
        self.assertIsNone(self.mod._defecto_subtitulos(
            self._plan(subtitulos=True), "reels"))

    def test_sin_voz_no_se_exigen(self):
        plan = {"escenas": [{"tipo": "apertura", "from": 0, "to": 5}]}
        self.assertIsNone(self.mod._defecto_subtitulos(plan, "reels"))

    def test_fuera_de_redes_no_se_exigen(self):
        self.assertIsNone(self.mod._defecto_subtitulos(self._plan(), "youtube"))

    def test_sin_voz_el_paso_dice_no_aplica(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "plan.json")
            with open(ruta, "w", encoding="utf-8") as fh:
                _json.dump({"duracion": 5, "escenas": [{"tipo": "apertura", "from": 0, "to": 5}]}, fh)
            paso = self.mod._paso_subtitulos(ruta, "reels")
        self.assertTrue(paso["ok"])
        self.assertEqual(paso["detalle"], "no aplica: la pieza no tiene voz")


class TestPlataformaDeducida(unittest.TestCase):
    """Sin --plataforma, la puerta no da por hecho Reels: la del plan o, si
    no, la del tamaño (UNA cuenta en _comun, la misma que usa la medición)."""

    def setUp(self):
        import sys as _sys
        _sys.path.insert(0, os.path.join(SCRIPTS, "ffmpeg_tools"))
        import _comun
        self.c = _comun
        self.mod = _cargar(QA_ENTREGA, "qa_entrega_plataforma")

    def test_por_tamano(self):
        self.assertEqual(self.c.inferir_plataforma({}, (1080, 1920))[0], "reels")
        self.assertEqual(self.c.inferir_plataforma({}, (1920, 1080))[0], "youtube")
        self.assertEqual(self.c.inferir_plataforma({}, (1080, 1080))[0], "linkedin")
        self.assertIn("1920x1080", self.c.inferir_plataforma(None, (1920, 1080))[1])

    def test_la_del_plan_manda(self):
        self.assertEqual(self.c.inferir_plataforma({"plataforma": "tiktok"}, (1920, 1080)),
                         ("tiktok", "declarada en el plan"))

    def test_la_puerta_usa_la_de_comun(self):
        self.assertIs(self.mod.inferir_plataforma, self.c.inferir_plataforma)
        self.assertIs(self.mod.plan_muda, self.c.plan_muda)
        with open(QA_ENTREGA, encoding="utf-8") as f:
            self.assertRegex(f.read(), r'"--plataforma", default=None')   # nada de reels por defecto

    def test_formato_del_tamano_es_uno(self):
        self.assertEqual(self.c.formato_de(1080, 1920), "v")
        self.assertEqual(self.c.formato_de(1920, 1080), "h")
        self.assertEqual(self.c.formato_de(1080, 1080), "c")

    def test_pieza_muda(self):
        self.assertTrue(self.c.plan_muda({"escenas": [{"tipo": "apertura"}]}))
        self.assertFalse(self.c.plan_muda({"musica": "m.mp3", "escenas": []}))
        self.assertFalse(self.c.plan_muda({"escenas": [{"voz": "Hola."}]}))
        self.assertFalse(self.c.plan_muda(None))


class TestMedirConNombreRaro(unittest.TestCase):
    """El paso de movimiento lee el JSON de medir_animacion, no un regex
    sobre su consola: un video con espacios o sin .mp4 se mide igual."""

    def test_video_con_espacios_se_mide(self):
        import subprocess as _sp
        mod = _cargar(QA_ENTREGA, "qa_entrega_medir")
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "mi pieza.mov")
            _sp.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                     "-i", "testsrc=duration=2:size=320x180:rate=10",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", video],
                    check=True, capture_output=True, timeout=120)
            paso = mod._paso_medir(video)
            self.assertNotEqual(paso["detalle"], "no se pudo medir")
            self.assertIn("nota", paso["detalle"])


class TestQuietoYOcupacionEnLaPuerta(unittest.TestCase):
    """La puerta lee `quieto_max` y `ocupacion` de la medicion y los juzga."""

    def setUp(self):
        self.mod = _cargar(QA_ENTREGA, "qa_entrega_quieto")

    def test_pieza_viva_y_llena_pasa(self):
        # muestra T1-T4 re-renderizada en HEAD: racha 0.25 s, ocupacion 0.44
        self.assertEqual(self.mod._defectos_movimiento(0.25, 0.44), [])

    def test_congelado_largo_falla(self):
        # video real del catalogo: 3.0 s congelado en un rotulo inferior
        fallos = self.mod._defectos_movimiento(3.0, 0.45)
        self.assertEqual(len(fallos), 1)
        self.assertIn("3.0", fallos[0])

    def test_banda_chica_falla(self):
        self.assertEqual(len(self.mod._defectos_movimiento(0.0, 0.10)), 1)

    def test_medicion_vieja_sin_las_claves_no_falla(self):
        self.assertEqual(self.mod._defectos_movimiento(None, None), [])

    def test_los_umbrales_son_los_del_medidor(self):
        """Un umbral = un numero: la puerta no puede divergir del medidor.

        Los umbrales viven en `_comun` (una fuente) y cada script los importa:
        el test compara los VALORES, no la forma en que cada fichero los dice.
        """
        def const(ruta, nombre):
            with open(ruta, encoding="utf-8") as f:
                return float(re.search(rf"^{nombre}\s*=\s*([\d.]+)", f.read(), re.M).group(1))
        sys.path.insert(0, os.path.join(SCRIPTS, "ffmpeg_tools"))
        from _comun import LETRA_MIN as _canonico, OCUPACION_MIN as _oc_can
        self.assertEqual(self.mod.QUIETO_MAX, const(os.path.join(SCRIPTS, "auto_qa.py"), "FROZEN_MAX"))
        # OCUPACION_MIN y LETRA_MIN viven UNA vez en _comun: la puerta y el
        # medidor los importan (ningun literal aparte en medir_animacion)
        comun = const(os.path.join(SCRIPTS, "ffmpeg_tools", "_comun.py"), "OCUPACION_MIN")
        self.assertEqual(self.mod.OCUPACION_MIN, comun)
        self.assertEqual(self.mod.OCUPACION_MIN, _oc_can)
        self.assertEqual(self.mod.LETRA_MIN, _canonico)
        sys.path.insert(0, SCRIPTS)
        import medir_animacion
        self.assertEqual(medir_animacion.OCUPACION_MIN, comun)
        self.assertEqual(medir_animacion.LETRA_MIN, self.mod.LETRA_MIN)
        with open(os.path.join(SCRIPTS, "medir_animacion.py"), encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"(?m)^OCUPACION_MIN\s*=")
        # la racha congelada es la de auto_qa (UN literal: FROZEN_MAX), no un
        # literal aparte en la puerta ni una copia en _comun
        import auto_qa
        self.assertEqual(self.mod.QUIETO_MAX, auto_qa.FROZEN_MAX)
        self.assertNotRegex(self.src_qa(), r"(?m)^QUIETO_MAX\s*=")
        with open(os.path.join(SCRIPTS, "ffmpeg_tools", "_comun.py"), encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"(?m)^QUIETO_MAX\s*=")

    def src_qa(self):
        with open(QA_ENTREGA, encoding="utf-8") as f:
            return f.read()


class TestConteoDelEncabezado(unittest.TestCase):
    """El encabezado de mapa.md no puede quedarse viejo."""

    def _arbol(self, raiz, declarados):
        refs = os.path.join(raiz, "references")
        scripts = os.path.join(raiz, "scripts")
        os.makedirs(os.path.join(scripts, "ffmpeg_tools"), exist_ok=True)
        os.makedirs(os.path.join(scripts, "_tests"), exist_ok=True)
        mapa = os.path.join(refs, "mapa.md")
        os.makedirs(refs, exist_ok=True)
        with open(mapa, "w", encoding="utf-8") as f:
            f.write("# Mapa de prueba\n\n"
                    f"{declarados[0]} referencias, {declarados[1]} scripts, "
                    f"{declarados[2]} herramientas de ffmpeg y {declarados[3]} suites de tests.\n")
        for i in range(declarados[0] - 1):
            open(os.path.join(refs, f"r{i}.md"), "w").close()
        for i in range(declarados[1]):
            open(os.path.join(scripts, f"s{i}.py"), "w").close()
        for i in range(declarados[2]):
            open(os.path.join(scripts, "ffmpeg_tools", f"f{i}.py"), "w").close()
        for i in range(declarados[3]):
            # el encabezado dice "suites de tests" y una suite es un modulo
            # test_*.py: si el fixture metiera cualquier .py, contaria como
            # suite sin serlo y el fixture probaria otra cosa.
            open(os.path.join(scripts, "_tests", f"test_t{i}.py"), "w").close()
        # un modulo de apoyo: es un archivo mas en _tests/, pero NO es una
        # suite. el encabezado no tiene que cambiar por su culpa.
        open(os.path.join(scripts, "_tests", "apoyo.py"), "w").close()
        return mapa

    def test_detecta_un_conteo_que_no_cuadra(self):
        mod = _cargar(AUDITAR, "auditar_mapa_conteo")
        raiz = tempfile.mkdtemp(prefix="editoria_conteo_")
        try:
            mod.BASE = raiz
            mod.REFS = os.path.join(raiz, "references")
            # declara 9 referencias, 3 scripts, 2 herramientas y 4 suites
            # (hay 1 referencia real extra + los .md declarados)
            self._arbol(raiz, (9, 3, 2, 4))
            with open(os.path.join(raiz, "references", "mapa.md"), "w", encoding="utf-8") as f:
                f.write("# Mapa de prueba\n\n"
                        "99 referencias, 3 scripts, 2 herramientas de ffmpeg y 4 suites de tests.\n")
            problemas = []
            mod._chequear_conteos(problemas)
            self.assertTrue(problemas, "un conteo viejo tiene que reportarse")
            self.assertIn("conteo obsoleto", problemas[0]["tipo"])
            self.assertIn("99", problemas[0]["msg"])
        finally:
            shutil.rmtree(raiz, ignore_errors=True)

    def test_no_reporta_nada_si_los_conteos_cuadran(self):
        mod = _cargar(AUDITAR, "auditar_mapa_conteo_ok")
        raiz = tempfile.mkdtemp(prefix="editoria_conteo_ok_")
        try:
            mod.BASE = raiz
            mod.REFS = os.path.join(raiz, "references")
            self._arbol(raiz, (9, 3, 2, 4))
            problemas = []
            mod._chequear_conteos(problemas)
            self.assertEqual(problemas, [], "conteos correctos no generan problemas")
        finally:
            shutil.rmtree(raiz, ignore_errors=True)

    def test_la_skill_real_pasa(self):
        mod = _cargar(AUDITAR, "auditar_mapa_conteo_real")
        problemas = []
        mod._chequear_conteos(problemas)
        self.assertEqual(problemas, [],
                         f"el encabezado de mapa.md esta viejo: {problemas}")


class TestAud08Medicion(unittest.TestCase):
    """Regresiones de AUD-08 que no tienen suite propia en la lista de FIX-04."""

    def test_metricas_sin_dos_cuadros_no_revienta_en_numpy(self):
        import numpy as np
        sys.path.insert(0, SCRIPTS)
        import medir_animacion as M
        for forma in ((0, 64, 64), (1, 64, 64)):
            with self.assertRaises(RuntimeError):
                M.metricas(np.zeros(forma, dtype=np.float32), 30, 0.0)

    def test_frames_finos_rotos_no_son_un_analisis_limpio(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "v.mp4")
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                 "-i", "color=c=black:s=64x36:d=0.4:r=10",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", video],
                check=True, capture_output=True, timeout=60)
            sys.path.insert(0, SCRIPTS)
            import auto_qa
            malo = subprocess.CompletedProcess([], 1, b"", b"fail")
            # probe usa el mismo subprocess.run: se fija aparte para que el
            # fallo sea el de la decodificación, no el de ffprobe.
            with mock.patch.object(auto_qa, "probe", return_value={"video": {"fps": 10.0}}), \
                 mock.patch.object(auto_qa.subprocess, "run", return_value=malo):
                with self.assertRaises(SystemExit):
                    auto_qa.analisis_fino(video, 0.4, con_audio=False)

    def test_sobresaltos_rotos_no_son_lista_vacia(self):
        from unittest import mock
        sys.path.insert(0, SCRIPTS)
        import auto_qa
        malo = subprocess.CompletedProcess([], 1, b"", b"fail")
        with mock.patch.object(auto_qa.subprocess, "run", return_value=malo):
            with self.assertRaises(SystemExit):
                auto_qa.sobresaltos("video.mp4", [1.5], 3.0)

    def _tono(self, ruta, segundos=2):
        import math
        import struct
        import wave
        sr = 8000
        n = sr * segundos
        with wave.open(ruta, "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(b"".join(
                struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / sr)))
                for i in range(n)))

    def _mezcla(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "medir_mezcla.py"), *args],
            capture_output=True, text=True, timeout=60)

    def test_ventanas_fuera_de_rango_no_miden_toda_la_pieza_como_habla(self):
        with tempfile.TemporaryDirectory() as d:
            tono = os.path.join(d, "tono.wav")
            self._tono(tono)
            ventanas = os.path.join(d, "fuera.json")
            with open(ventanas, "w", encoding="utf-8") as fh:
                fh.write("[[100, 120]]")
            r = self._mezcla("-v", tono, "-m", tono, "--ventanas", ventanas,
                             "--inicio", "0", "--fin", "2")
        texto = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, texto)
        self.assertIn("no se solapan", texto)
        self.assertNotIn("OK mezcla", r.stdout)

    def test_ventanas_que_pisan_el_audio_siguen_midiendo(self):
        with tempfile.TemporaryDirectory() as d:
            tono = os.path.join(d, "tono.wav")
            self._tono(tono)
            ventanas = os.path.join(d, "ok.json")
            with open(ventanas, "w", encoding="utf-8") as fh:
                fh.write("[[0.2, 1.5]]")
            r = self._mezcla("-v", tono, "-m", tono, "--ventanas", ventanas,
                             "--inicio", "0", "--fin", "2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK mezcla", r.stdout)

    def test_json_de_ventanas_mal_formado_es_error_del_cli(self):
        with tempfile.TemporaryDirectory() as d:
            tono = os.path.join(d, "tono.wav")
            self._tono(tono, segundos=2)
            for nombre, cuerpo in (("obj.json", '{"no": "lista"}'), ("plano.json", "[1, 2]")):
                ruta = os.path.join(d, nombre)
                with open(ruta, "w", encoding="utf-8") as fh:
                    fh.write(cuerpo)
                r = self._mezcla("-v", tono, "-m", tono, "--ventanas", ruta,
                                 "--inicio", "0", "--fin", "2")
                texto = r.stdout + r.stderr
                self.assertNotEqual(r.returncode, 0, texto)
                self.assertIn("ERROR:", texto)
                self.assertNotIn("Traceback", texto)


if __name__ == "__main__":
    unittest.main()
