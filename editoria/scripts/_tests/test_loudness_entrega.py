#!/usr/bin/env python3
"""Tests de la normalizacion de sonoridad para la ENTREGA.

QUE PROTEGE

1. `normalizar` VERIFICA el techo de true peak del RESULTADO y repite con el
   techo bajado si lo pasa. MEDIDO (en el linaje 1.11.3): el AAC suma
   sobrepico DESPUES de loudnorm, asi que con -14 LUFS y techo -1.5 el
   entregable salia a -0.8 dBTP y la entrega de Reels (techo -1.0) lo
   rechazaba. Sin la verificacion, la pieza se entrega y la puerta la
   rechaza despues.
2. `normalizar_para` usa el objetivo de la PLATAFORMA (tabla canonica
   `_delivery`): LUFS y techo de cada una.
3. `mezclar_audio` normaliza al objetivo de la plataforma y lo DICE.
4. La voz con picos LLEGA al objetivo. MEDIDO: loudnorm con linear=true se
   cambia solo a modo dinamico cuando la ganancia llevaria el pico sobre el
   techo (o el LRA pasa el objetivo, o mide 0). Le paso a 8 de 8 tomas
   reales de voz, que salian entre -15.0 y -16.0 LUFS en vez de -14, sin aviso.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
TOOLS = os.path.join(SCRIPTS, "ffmpeg_tools")
for p in (SCRIPTS, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)

from loudness import (  # noqa: E402
    loudnorm_lineal, measure, medicion_incompleta, normalizar, normalizar_para,
)


class TestTechoVerificado(unittest.TestCase):
    """El techo se comprueba SOBRE EL RESULTADO, no sobre la entrada."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loudness_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _tono(self, nombre, frec=440, vol=0.9, dur=3):
        ruta = os.path.join(self.tmp, nombre)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        f"sine=frequency={frec}:duration={dur}:sample_rate=48000",
                        "-af", f"volume={vol}", "-c:a", "aac", "-b:a", "192k",
                        ruta], check=True, capture_output=True, timeout=180)
        return ruta

    def test_el_techo_del_resultado_se_verifica(self):
        """Con un techo alcanzable, el resultado TIENE que pasar el techo."""
        entrada = self._tono("entrada.m4a")
        salida = os.path.join(self.tmp, "salida.m4a")
        res = normalizar(entrada, salida, lufs=-14.0, tp=-8.0, tp_max=-1.0,
                         reintentos=3)
        self.assertFalse(res.get("silent"), "el tono de prueba salio en silencio")
        tp = float(res["input_tp"])
        self.assertLessEqual(tp, -1.0 + 0.01,
                             f"el resultado paso el techo (-1.0 dBTP): {tp:.2f} dBTP. "
                             f"El techo no se verifica: la entrega lo rechaza")

    def test_cuando_el_techo_no_se_alcanza_reintenta(self):
        """Un techo por debajo de lo que la senal puede dar: reintenta y lo dice.

        El pico de un tono normalizado no puede bajar de certain valor con
        loudnorm; lo que se puede comprobar es que la herramienta NO se
        queda callada: baja el techo e intenta otra vez (y avisa).
        """
        entrada = self._tono("entrada3.m4a")
        salida = os.path.join(self.tmp, "salida3.m4a")
        import contextlib
        import io
        ruido = io.StringIO()
        with contextlib.redirect_stdout(ruido), contextlib.redirect_stderr(ruido):
            res = normalizar(entrada, salida, lufs=-14.0, tp=-8.0, tp_max=-12.0,
                             reintentos=2)
        self.assertFalse(res.get("silent"))
        self.assertIn("repito con TP", ruido.getvalue(),
                      "la herramienta no aviso de que el resultado pasaba el "
                      f"techo: {ruido.getvalue()[-400:]!r}")

    def test_normalizar_para_usa_el_objetivo_de_la_plataforma(self):
        """El objetivo sale de la tabla de la plataforma, no de un literal."""
        import _delivery
        entrada = self._tono("entrada2.m4a")
        salida = os.path.join(self.tmp, "salida2.m4a")
        sp = _delivery.spec_of("reels")
        res = normalizar_para(entrada, salida, "reels")
        self.assertFalse(res.get("silent"))
        objetivo = float(sp.get("lufs", -14))
        medido = float(res["input_i"])
        self.assertLess(abs(medido - objetivo), 1.0,
                        f"la mezcla quedo a {medido:.1f} LUFS y la plataforma "
                        f"pide {objetivo:.1f}")
        techo = float(sp.get("tp", -1.0))
        self.assertLessEqual(float(res["input_tp"]), techo + 0.01,
                             "el resultado pasa el techo de la plataforma")



class TestVozConPicos(unittest.TestCase):
    """Cuando loudnorm no puede quedarse lineal, la voz igual llega al objetivo."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loudness_picos_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_la_regla_de_ffmpeg(self):
        """La misma regla que af_loudnorm.c (verificada contra ffmpeg 9.0)."""
        def st(i, tp, lra, thresh=-30.0):
            return {"input_i": str(i), "input_tp": str(tp), "input_lra": str(lra),
                    "input_thresh": str(thresh)}
        self.assertTrue(loudnorm_lineal(st(-17.0, -10.5, 3.5), -14.0, -1.5, 11.0))
        # la ganancia (+14.8 dB) lleva el pico (-6.9) sobre el techo
        self.assertFalse(loudnorm_lineal(st(-28.8, -6.9, 0.5), -14.0, -1.5, 11.0))
        # LRA sobre el objetivo
        self.assertFalse(loudnorm_lineal(st(-17.0, -10.5, 12.0), -14.0, -1.5, 11.0))
        # LRA medido 0 (un tono): ffmpeg no lo acepta como medicion completa
        self.assertFalse(loudnorm_lineal(st(-14.2, -10.5, 0.0), -14.0, -1.5, 11.0))

    def test_medicion_incompleta_no_aplica_ganancia_basura(self):
        """Sentinels I=0/TP=99/thresh=-70: die, nunca ganancia lufs-0 = -14 dB."""
        def st(i, tp, lra, thresh=-30.0):
            return {"input_i": str(i), "input_tp": str(tp), "input_lra": str(lra),
                    "input_thresh": str(thresh), "target_offset": "0.0", "silent": False}
        self.assertTrue(medicion_incompleta(st(0, 99, 0, -70)))
        self.assertTrue(medicion_incompleta(st(0, -3, 5, -30)))
        self.assertFalse(medicion_incompleta(st(-14.2, -10.5, 0.0)))  # tono real, LRA 0
        self.assertFalse(medicion_incompleta(st(-18.0, -2.0, 8.0)))
        out = os.path.join(self.tmp, "no_debe_existir.m4a")
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            normalizar("/dev/null", out, stats=st(0, 99, 0, -70))
        self.assertEqual(cm.exception.code, 1)
        self.assertIn("incompleta", err.getvalue().lower())

    def test_voz_con_picos_llega_al_objetivo(self):
        """Senal parecida a una voz grabada (frases fuertes y suaves, silabas,
        chasquidos de 3 ms): la ganancia hasta -14 LUFS pasaria el techo. Con
        loudnorm dinamico quedaba a -15.8 LUFS; ocho tomas reales de voz
        quedaban entre -15.0 y -16.0."""
        entrada = os.path.join(self.tmp, "voz.wav")
        envolvente = ("if(lt(mod(t,0.25),0.003),4,0.3+0.7*abs(sin(2*PI*2*t)))"
                      "*if(lt(mod(t,6),3),1,0.45)")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                        f"anoisesrc=c=pink:d=30:a=0.08:seed=7,volume='{envolvente}':eval=frame",
                        "-ar", "48000", "-c:a", "pcm_s16le", entrada],
                       check=True, capture_output=True, timeout=180)
        self.assertFalse(loudnorm_lineal(measure(entrada, -14.0, -1.5, 11.0), -14.0, -1.5, 11.0),
                         "la senal de prueba ya no fuerza el modo dinamico")
        salida = os.path.join(self.tmp, "voz.m4a")
        res = normalizar(entrada, salida, lufs=-14.0, tp=-1.5)
        medido = float(res["input_i"])
        self.assertLess(abs(medido + 14.0), 1.0,
                        f"la voz quedo a {medido:.2f} LUFS y el objetivo es -14")
        self.assertLessEqual(float(res["input_tp"]), -1.0 + 0.01,
                             "el resultado pasa el techo")


class TestRegresionFix03Hermano(unittest.TestCase):
    """Regresiones FIX-03 de módulos hermanos (misma oleada; un solo archivo de test)."""

    def test_shorts_plan_hook_usa_primer_cronologico(self):
        import shorts_plan as SP
        plan = {
            "fuente": "x.mp4",
            "segmentos": [
                {"id": "cuerpo", "from": 45.0, "to": 75.0},
                {"id": "hook", "from": 12.5, "to": 18.0, "hook_overlay": "HOLA"},
            ],
        }
        errores, avisos, _ = SP.validar(plan, dur_fuente=100.0)
        self.assertEqual(errores, [])
        self.assertTrue(any("hook dura" in a for a in avisos), avisos)

    def test_variantes_medir_lufs_respeta_dry_run(self):
        import variantes as VR
        from _comun import STATE
        prev = STATE.dry_run
        STATE.dry_run = True
        try:
            self.assertEqual(VR.medir_lufs("/no/existe-fix03.mp4"), -14.0)
        finally:
            STATE.dry_run = prev


if __name__ == "__main__":
    unittest.main()
