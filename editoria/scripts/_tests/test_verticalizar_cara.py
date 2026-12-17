#!/usr/bin/env python3
"""Tests del reencuadre que sigue la cara (`verticalizar.py --modo cara`).

QUE PROTEGE

1. La ventana: el recorte mas grande con la proporcion del formato, y el eje
   por el que se puede mover.
2. La camara se porta como un operador (trayectoria L1, Grundmann et al.
   2011, la del estabilizador de YouTube): quieta mientras la cara se mece
   dentro de una tolerancia, un paneo limpio cuando la cara cambia de lugar,
   y nunca fuera del cuadro. MEDIDO en un piloto real: seguir cada cuadro
   "vibra"; la L1 deja la camara quieta la mayor parte del tiempo.
3. Sin cara en un tramo se rellena con lo vecino; sin cara en toda la toma,
   recorte central (lo de siempre), dicho.
4. El CLI: formato, audio y el aviso cuando no hay cara.

Run with: python3 -m unittest discover -s scripts/_tests
"""

import json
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

import verticalizar as VZ  # noqa: E402

try:
    import cv2  # noqa: F401
    import scipy  # noqa: F401
    CAPACIDAD = True
except ImportError:
    CAPACIDAD = False


class TestVentana(unittest.TestCase):

    def test_horizontal_a_vertical_se_mueve_en_x(self):
        self.assertEqual(VZ.ventana(1920, 1080, 1080, 1920), (607.5, 1080.0))

    def test_vertical_a_cuadrado_se_mueve_en_y(self):
        self.assertEqual(VZ.ventana(1080, 1920, 1080, 1080), (1080.0, 1080.0))


@unittest.skipUnless(CAPACIDAD, "sin OpenCV/scipy: el reencuadre con cara es capacidad declarable")
class TestCamino(unittest.TestCase):

    def test_quieta_si_la_cara_solo_se_mece(self):
        rng = np.random.default_rng(1)
        t = np.arange(300) / 10
        objetivo = 960 + 25 * np.sin(t * 2.5) + rng.normal(0, 4, 300)
        p = VZ.camino_l1(objetivo, 50, 300, 1620)
        quietos = float(np.mean(np.abs(np.diff(p)) < 0.5))
        self.assertGreater(quietos, 0.9, f"la camara se mueve con el vaiven ({quietos:.0%} quieta)")
        self.assertLessEqual(np.abs(p - objetivo).max(), 50 + 1e-6)

    def test_panea_cuando_la_cara_cambia_de_lugar(self):
        objetivo = np.r_[np.full(100, 600.0), np.full(100, 1300.0)]
        p = VZ.camino_l1(objetivo, 50, 300, 1620)
        self.assertLess(abs(p[-1] - 1300), 50.001)
        self.assertTrue(np.all(np.diff(p) >= -1e-6), "el paneo regresa: no es un operador")

    def test_nunca_sale_del_cuadro(self):
        p = VZ.camino_l1(np.full(50, 10.0), 50, 300, 1620)
        self.assertGreaterEqual(p.min(), 300 - 1e-6)

    def test_sin_cara_en_un_tramo_se_rellena(self):
        ojos_x = np.r_[np.full(20, 700.0), np.full(10, np.nan), np.full(20, 700.0)]
        ojos_y = np.where(np.isnan(ojos_x), np.nan, 400.0)
        t = np.arange(50) / 10
        x0, y0, info = VZ.seguir(t, ojos_x, ojos_y, 1920, 1080, 607.5, 1080.0, np.arange(150) / 30)
        self.assertFalse(np.isnan(x0).any() or np.isnan(y0).any())
        self.assertEqual(info["con_cara"], 40)

    def test_sin_cara_en_toda_la_toma_es_el_centro(self):
        nada = np.full(30, np.nan)
        x0, y0, info = VZ.seguir(np.arange(30) / 10, nada, nada, 1920, 1080, 607.5, 1080.0,
                                 np.arange(90) / 30)
        self.assertEqual(info["con_cara"], 0)
        self.assertTrue(np.allclose(x0, (1920 - 607.5) / 2))
        self.assertTrue(np.allclose(y0, 0.0))


class TestRotacion(unittest.TestCase):
    """El movil graba girado: probe() tiene que verlo para saber el ancho real."""

    def test_probe_lee_la_rotacion_del_side_data(self):
        import _comun
        tmp = tempfile.mkdtemp(prefix="rotacion_")
        self.addCleanup(shutil.rmtree, tmp, True)
        base, girado = os.path.join(tmp, "b.mp4"), os.path.join(tmp, "g.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=gray:s=320x180:d=1", "-pix_fmt", "yuv420p", base],
                       check=True, capture_output=True, timeout=60)
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation", "90", "-i", base,
                            "-c", "copy", girado], capture_output=True, timeout=60)
        if r.returncode != 0:
            self.skipTest("este ffmpeg no tiene -display_rotation (es de 6.1+)")
        self.assertIn(abs(_comun.probe(girado)["video"]["rotation"]), (90, 270))

    def test_dims_display_respeta_rotation(self):
        meta = {"video": {"width": 1920, "height": 1080, "rotation": -90}}
        self.assertEqual(VZ.dims_display(meta), (1080, 1920))
        meta0 = {"video": {"width": 1920, "height": 1080, "rotation": 0}}
        self.assertEqual(VZ.dims_display(meta0), (1920, 1080))


class TestModeloTempUnico(unittest.TestCase):
    """AUD-05 B-05: dos descargas concurrentes no comparten `<ruta>.part`."""

    def test_modelo_usa_temporal_unico_antes_de_replace(self):
        import tempfile as _tf
        from unittest import mock
        tmp = tempfile.mkdtemp(prefix="yunet_cache_")
        self.addCleanup(shutil.rmtree, tmp, True)
        destino = os.path.join(tmp, VZ.MODELO)
        payload = b"yunet-fake-bytes"
        digest = __import__("hashlib").sha256(payload).hexdigest()
        created = []

        real_ntf = _tf.NamedTemporaryFile

        def spy_ntf(*args, **kwargs):
            fh = real_ntf(*args, **kwargs)
            created.append(fh.name)
            return fh

        with mock.patch.object(VZ, "ruta_modelo", return_value=destino), \
             mock.patch.object(VZ, "MODELO_SHA256", digest), \
             mock.patch("urllib.request.urlopen") as urlopen, \
             mock.patch("tempfile.NamedTemporaryFile", side_effect=spy_ntf):
            urlopen.return_value.read.return_value = payload
            out = VZ._modelo()
        self.assertEqual(out, destino)
        self.assertTrue(os.path.isfile(destino))
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].endswith(".part"))
        self.assertNotEqual(created[0], destino + ".part")
        self.assertFalse(os.path.exists(created[0]), "el .part unico debe desaparecer tras replace/finally")


class TestCuadrosFailLoud(unittest.TestCase):
    """AUD-10 A1: _cuadros no traga el fallo de ffmpeg ni finge «sin cara»."""

    def test_input_inexistente_muere(self):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            list(VZ._cuadros("/tmp/no-existe-fix03.mp4", 16, 16, 5))
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("cuadros", err.getvalue().lower())

    def test_filtro_invalido_muere(self):
        import contextlib
        import io
        tmp = tempfile.mkdtemp(prefix="cuadros_")
        self.addCleanup(shutil.rmtree, tmp, True)
        entrada = os.path.join(tmp, "ok.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "color=c=gray:s=64x64:d=0.4:r=10", "-pix_fmt", "yuv420p", entrada],
                       check=True, capture_output=True, timeout=60)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            list(VZ._cuadros(entrada, 16, 16, 5, vf_previo="not_a_filter,"))
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("cuadros", err.getvalue().lower())


@unittest.skipUnless(CAPACIDAD and os.path.isfile(VZ.ruta_modelo()),
                     "sin OpenCV/scipy o sin el modelo YuNet en la cache")
class TestCli(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vertical_cara_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_sin_cara_recorta_al_centro_y_lo_dice(self):
        entrada = os.path.join(self.tmp, "h.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=640x360:d=2:r=15", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=2", "-shortest", "-pix_fmt", "yuv420p",
                        entrada], check=True, capture_output=True, timeout=120)
        salida = os.path.join(self.tmp, "v.mp4")
        r = subprocess.run([sys.executable, os.path.join(TOOLS, "verticalizar.py"), entrada,
                            "--modo", "cara", "--formato", "360x640", "-o", salida],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sin cara", r.stdout + r.stderr)
        sal = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                         "stream=codec_type,width,height", "-of", "json", salida],
                                        capture_output=True, text=True, check=True).stdout)["streams"]
        video = next(s for s in sal if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (360, 640))
        self.assertTrue(any(s["codec_type"] == "audio" for s in sal), "se perdio el audio")


if __name__ == "__main__":
    unittest.main()
