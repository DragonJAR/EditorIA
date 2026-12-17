#!/usr/bin/env python3
"""Tests de regresion FIX-02: caption (--corte-oracion, karaoke) y helpers de ffmpeg_tools."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "ffmpeg_tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import _comun as C  # noqa: E402
import caption as CAP  # noqa: E402
import delivery_check as DC  # noqa: E402


class TestCaptionCorteOracionYRegresiones(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fix02_test_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_word_durations_from_audio_nunca_negativo(self):
        # 8 palabras en 0.30s (30 cs < 5*8=40 cs): antes producia -5 en el ultimo elemento
        pcm = b"\x00\x10" * 2400  # 0.3s a 8kHz s16le (2400 muestras)
        fake = mock.Mock(returncode=0, stdout=pcm)
        with mock.patch.object(CAP, "require_tool", return_value="ffmpeg"), \
             mock.patch("subprocess.run", return_value=fake):
            durs = CAP.word_durations_from_audio("dummy.mp4", 0.0, 0.30, 8)
        self.assertEqual(len(durs), 8)
        self.assertTrue(all(d >= 1 for d in durs), f"duracion <= 0: {durs}")
        self.assertEqual(sum(durs), 30)

    def test_corte_oracion_con_srt_en_dry_run_y_mux(self):
        vid = os.path.join(self.tmp, "v.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=black:s=320x180:d=2:r=10",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", vid], check=True)
        srt = os.path.join(self.tmp, "in.srt")
        with open(srt, "w", encoding="utf-8") as fh:
            fh.write("1\n00:00:00,000 --> 00:00:02,000\nPaso en Kiev. Era falso todo.\n\n")
        out = os.path.join(self.tmp, "sub", "out.mp4")
        out_srt = os.path.join(self.tmp, "sub", "reagrupado.srt")
        r = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "caption.py"), vid,
             "--srt", srt, "--mode", "mux", "--corte-oracion",
             "--write-srt", out_srt, "-o", out],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(out))
        cues = C.parse_srt(out_srt)
        self.assertEqual(len(cues), 2, f"debia separar las 2 oraciones: {cues}")
        self.assertEqual(cues[0][2], "Paso en Kiev")
        self.assertEqual(cues[1][2], "Era falso todo")

    def test_cleanup_partial_output_no_borra_archivo_preexistente(self):
        f_in = os.path.join(self.tmp, "in.mp4")
        f_out = os.path.join(self.tmp, "existing.mp4")
        with open(f_in, "wb") as fh:
            fh.write(b"in")
        with open(f_out, "wb") as fh:
            fh.write(b"protegido")
        C._cleanup_partial_output(["ffmpeg", "-n", "-i", f_in, f_out])
        self.assertTrue(os.path.isfile(f_out))
        C._cleanup_partial_output(["ffmpeg", "-y", "-i", f_in, f_out], existed_before=True)
        self.assertTrue(os.path.isfile(f_out))

    def test_load_brand_resuelve_pack_por_nombre(self):
        packs = C.packs_disponibles()
        if packs:
            b = C.load_brand(packs[0])
            self.assertIsInstance(b, dict)
            self.assertIn("colors", b)

    def test_display_size_y_delivery_check_respetan_rotacion(self):
        self.assertEqual(C.display_size({"width": 1920, "height": 1080, "rotation": -90}), (1080, 1920))
        self.assertEqual(C.display_size({"width": 1920, "height": 1080, "rotation": 0}), (1920, 1080))
        raw = os.path.join(self.tmp, "raw.mp4")
        rot = os.path.join(self.tmp, "rot.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=blue:s=160x90:d=0.3:r=10",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", raw], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation", "90",
                        "-i", raw, "-c", "copy", rot], check=True)
        res = DC.check_file(rot, "reels")
        row_asp = next(r for r in res["rows"] if r["row"] in ("aspecto", "resolucion"))
        self.assertIn("90x160", row_asp["measured"])

    def test_look_at_unico_respeta_output_exacto_y_crea_padre(self):
        vid = os.path.join(self.tmp, "v.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", "color=c=red:s=320x180:d=1:r=10",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", vid], check=True)
        out = os.path.join(self.tmp, "frames_nuevos", "exacto.png")
        r = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "look.py"), vid,
             "--at", "0.2", "--no-timecode", "-o", out],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(out), f"no escribio en -o exacto: {out}")


if __name__ == "__main__":
    unittest.main()
