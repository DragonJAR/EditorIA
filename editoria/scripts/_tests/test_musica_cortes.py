#!/usr/bin/env python3
"""Regresiones de musica.py: duracion, BPM, escenas medibles y ffmpeg unificado.

La normalizacion de loudness es opt-in (--plataforma). El default queda crudo
porque el contrato de nivel compara musiconly con mezclar --sin-normalizar.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)

import musica  # noqa: E402


class TestCortesDeMusica(unittest.TestCase):
    def test_gen_rechaza_duracion_no_finita_antes_de_la_red(self):
        with self.assertRaises(SystemExit) as ctx:
            musica.gen("pad", float("nan"), os.path.join(tempfile.gettempdir(), "no.mp3"))
        self.assertIn("mayor que 0", str(ctx.exception))

    def test_cama_rechaza_duracion_y_bpm_bajo(self):
        salida = os.path.join(tempfile.mkdtemp(), "cama.wav")
        with self.assertRaises(SystemExit) as ctx:
            musica.cama(float("nan"), salida)
        self.assertIn("mayor que 0", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            musica.cama(1.0, salida, bpm=10)
        self.assertIn("30", str(ctx.exception))
        self.assertIn("No se sustituye", str(ctx.exception))

    def test_bool_no_es_un_from_medible_ni_un_bpm(self):
        datos = {"escenas": ["basura", {"from": True}, {"from": 1.0}, {"from": 2}]}
        self.assertEqual([e["from"] for e in musica.escenas_medibles(datos)], [1.0, 2])
        with self.assertRaises(ValueError):
            musica.plan_arreglo({"bpm": True}, "0-2", 10.0)

    def _grid(self, carpeta):
        ruta = os.path.join(carpeta, "grid.json")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write('{"bpm": 120, "beat0": 0, "compas0": 0, "compases": [], "picos": []}')
        return ruta

    def test_arreglar_pasa_por_ffmpeg_base(self):
        visto = {}

        def falso_run(cmd, check=False, quiet=True):
            visto["cmd"] = list(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with tempfile.TemporaryDirectory() as d:
            musica_wav = os.path.join(d, "m.wav")
            open(musica_wav, "wb").close()
            with mock.patch.object(musica, "vdur", return_value=10.0), \
                    mock.patch.object(musica, "run", side_effect=falso_run):
                musica.arreglar(musica_wav, self._grid(d), "0-2", os.path.join(d, "out.wav"))
        self.assertNotEqual(visto["cmd"][0], "ffmpeg")
        self.assertIn("-nostdin", visto["cmd"])

    def test_la_normalizacion_es_opt_in(self):
        import loudness
        with tempfile.TemporaryDirectory() as d:
            entrada = os.path.join(d, "v.mp4")
            open(entrada, "wb").close()
            salida = os.path.join(d, "out.mp4")
            with mock.patch.object(musica, "_ffmpeg"), \
                    mock.patch.object(musica, "vdur", return_value=1.0), \
                    mock.patch("os.path.isfile", return_value=True), \
                    mock.patch.object(loudness, "normalizar_para") as normalizar:
                musica.mix(entrada, entrada, entrada, salida, plataforma=None)
                normalizar.assert_not_called()
                musica.mix(entrada, entrada, entrada, salida, plataforma="reels")
                normalizar.assert_called_with(salida, salida, "reels")


if __name__ == "__main__":
    unittest.main()
