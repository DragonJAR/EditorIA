#!/usr/bin/env python3
"""A6: si se pide openai-whisper y falla, el error es el de ese motor."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import alinear  # noqa: E402


class TestMotorPedido(unittest.TestCase):
    def test_openai_whisper_roto_no_dice_que_no_hay_motor(self):
        def which(nombre):
            return "/usr/bin/whisper" if nombre == "whisper" else None

        def correr(cmd, capture_output=True, text=True, timeout=600):
            return subprocess.CompletedProcess(cmd, 1, "", "modelo ausente")

        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "audio.wav"
            wav.write_bytes(b"")
            err = io.StringIO()
            with mock.patch("alinear.shutil.which", side_effect=which), \
                    mock.patch("alinear.subprocess.run", side_effect=correr), \
                    redirect_stderr(err):
                with self.assertRaises(SystemExit):
                    alinear._asr_en_cascada(wav, "es", "tiny", "openai-whisper")
        texto = err.getvalue()
        self.assertIn("openai-whisper", texto)
        self.assertNotIn("no hay motor", texto)


if __name__ == "__main__":
    unittest.main()
