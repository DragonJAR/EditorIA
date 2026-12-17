#!/usr/bin/env python3
"""Tests de la correccion por toma (`grade.py --auto`).

QUE PROTEGE

1. Balance de blancos: lo claro y poco saturado de la toma (pared, techo,
   papel) queda gris. Sin neutros suficientes no se inventa una correccion.
2. Niveles y exposicion: el velo lavado (negros levantados) baja a negro y la
   exposicion se corrige sin oscurecer de mas (gamma acotada: la cara es un
   medio tono).
3. La piel conserva su luz y su color (`tecnicas-video.md`, "Auto-grade por
   toma": pieles protegidas). MEDIDO en un piloto real: el contraste y el
   balance oscurecian la piel morena y el talento lo noto.
4. El CLI mide la toma, escribe la LUT y la aplica ANTES del grade de marca.

Run with: python3 -m unittest discover -s scripts/_tests
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
TOOLS = os.path.join(SCRIPTS, "ffmpeg_tools")
for p in (SCRIPTS, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)

import grade as GR  # noqa: E402

PARED_AZUL = (0.70, 0.72, 0.78)     # pared blanca con dominante azul (luz de dia + LED)
PIEL = (0.62, 0.42, 0.32)           # piel morena, medio tono


def _escena(fondo=PARED_AZUL, n=4000, piel=0.15, velo=0.0):
    """Pixeles de una toma: pared, objetos de color, sombras y algo de piel."""
    rng = np.random.default_rng(7)
    pared = np.array(fondo) + rng.normal(0, 0.01, (n, 3))
    objetos = rng.uniform(0.0, 1.0, (n, 3))
    sombras = rng.uniform(0.0, 0.25, (n // 2, 1)).repeat(3, 1)
    cara = np.array(PIEL) + rng.normal(0, 0.01, (int(n * piel), 3))
    px = np.clip(np.concatenate([pared, objetos, sombras, cara]), 0, 1)
    return np.clip(px * (1 - velo) + velo, 0, 1)


class TestMedir(unittest.TestCase):

    def test_la_dominante_de_la_pared_se_corrige(self):
        c = GR.medir_correccion(_escena())
        pared = GR.corregir(np.array([PARED_AZUL]), c)[0]
        self.assertLess(pared.max() - pared.min(), 0.02,
                        f"la pared sigue con dominante: {np.round(pared, 3)}")

    def test_sin_neutros_no_se_inventa_balance(self):
        rng = np.random.default_rng(3)
        saturados = np.stack([rng.uniform(0.5, 1, 3000), rng.uniform(0, 0.2, 3000),
                              rng.uniform(0, 0.2, 3000)], 1)
        c = GR.medir_correccion(saturados)
        self.assertEqual([round(g, 6) for g in c["ganancia"]], [1.0, 1.0, 1.0])

    def test_el_velo_lavado_baja_a_negro(self):
        c = GR.medir_correccion(_escena(velo=0.18))
        negro_lavado = GR.corregir(np.array([[0.18, 0.18, 0.18]]), c)[0]
        self.assertLess(negro_lavado.max(), 0.06,
                        f"el negro levantado sigue gris: {np.round(negro_lavado, 3)}")

    def test_la_exposicion_no_se_dispara(self):
        oscura = _escena() * 0.15
        c = GR.medir_correccion(oscura)
        self.assertGreaterEqual(c["gamma"], GR.GAMMA_MIN)
        self.assertLessEqual(c["gamma"], GR.GAMMA_MAX)


class TestPielProtegida(unittest.TestCase):

    def test_la_piel_conserva_luz_y_color(self):
        c = GR.medir_correccion(_escena())
        antes = np.array([PIEL])
        despues = GR.corregir(antes, c)
        pared = GR.corregir(np.array([PARED_AZUL]), c)
        self.assertLess(np.abs(despues - antes).max(), 0.03,
                        f"la piel cambio: {np.round(antes[0], 3)} -> {np.round(despues[0], 3)}")
        self.assertGreater(np.abs(pared - np.array([PARED_AZUL])).max(), 0.03,
                           "la pared no se corrigio: la prueba no distingue nada")

    def test_la_medicion_de_piel_lo_reporta(self):
        px = _escena()
        c = GR.medir_correccion(px)
        piel = GR.medir_piel(px, c)
        self.assertIsNotNone(piel, "la escena tiene piel y no se encontro")
        self.assertLess(abs(piel["luz"]), 3.0, piel)
        self.assertLess(abs(piel["tono"]), 3.0, piel)
        self.assertIsNone(GR.medir_piel(np.full((500, 3), 0.5), c),
                          "sin piel en cuadro no hay nada que medir")

    def test_medir_piel_no_salta_360_grados_en_el_borde_rojo(self):
        px = np.tile([0.8, 0.55, 0.54], (1000, 1))
        c = {"ganancia": [1.0, 0.96, 1.04], "negro": 0.0, "blanco": 1.0, "gamma": 1.0}
        piel = GR.medir_piel(px, c)
        self.assertIsNotNone(piel)
        self.assertLess(abs(piel["tono"]), 20.0, f"wrap-around en 0/360: {piel}")


class TestCli(unittest.TestCase):
    """Toma con dominante azul y velo: --auto la corrige y deja la LUT."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="grade_auto_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _pixel(self, video, x, y):
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vf",
                              f"crop=16:16:{x}:{y},scale=1:1:flags=area,format=rgb24",
                              "-frames:v", "1", "-f", "rawvideo", "-"],
                             capture_output=True, check=True, timeout=120).stdout
        return np.frombuffer(out, np.uint8)[:3] / 255.0

    def test_auto_corrige_la_toma_y_escribe_la_lut(self):
        entrada = os.path.join(self.tmp, "toma.mp4")
        pared = "".join(f"{round(v * 255):02x}" for v in PARED_AZUL)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        f"color=c=0x{pared}:s=320x240:d=2:r=10,"
                        "drawbox=x=0:y=0:w=110:h=240:color=0x2e2e2e:t=fill,"
                        "drawbox=x=220:y=0:w=100:h=240:color=0xe02020:t=fill",
                        "-pix_fmt", "yuv420p", entrada],
                       check=True, capture_output=True, timeout=120)
        salida = os.path.join(self.tmp, "toma_auto.mp4")
        r = subprocess.run([sys.executable, os.path.join(TOOLS, "grade.py"), entrada,
                            "--auto", "--intensidad", "0", "--sin-vineta", "-o", salida],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "toma_auto_auto.cube")),
                        "no dejo la LUT junto a la salida")
        antes, despues = self._pixel(entrada, 150, 110), self._pixel(salida, 150, 110)
        self.assertLess(despues.max() - despues.min(), (antes.max() - antes.min()) / 2,
                        f"la pared sigue azul: {np.round(antes, 3)} -> {np.round(despues, 3)}")
        self.assertLess(self._pixel(salida, 40, 110).max(), self._pixel(entrada, 40, 110).max(),
                        "la sombra lavada no bajo")

    def test_auto_con_hdr_pide_to_sdr(self):
        # el HDR se mide en SDR: sin --to-sdr la LUT seria de otro espacio
        entrada = os.path.join(self.tmp, "hdr.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=gray:s=160x120:d=1:r=10", "-vf",
                        "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc",
                        "-pix_fmt", "yuv420p10le", "-c:v", "libx265",
                        "-x265-params", "log-level=error", entrada],
                       check=True, capture_output=True, timeout=120)
        r = subprocess.run([sys.executable, os.path.join(TOOLS, "grade.py"), entrada, "--auto",
                            "-o", os.path.join(self.tmp, "x.mp4")],
                           capture_output=True, text=True, timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--auto mide en SDR", r.stdout + r.stderr)

    def test_escribir_cube_crea_carpeta_padre_y_guarda_numpy(self):
        cube = os.path.join(self.tmp, "subdir_nueva", "out_auto.cube")
        c = {"ganancia": [1.0, 1.0, 1.0], "negro": 0.0, "blanco": 1.0, "gamma": 1.0}
        GR.escribir_cube(c, cube, lado=5)
        self.assertTrue(os.path.isfile(cube))
        from unittest import mock
        with mock.patch.dict(sys.modules, {"numpy": None}):
            with self.assertRaises(SystemExit):
                GR.filtro_auto("in.mp4", {"duration": 1.0}, cube)


if __name__ == "__main__":
    unittest.main()
