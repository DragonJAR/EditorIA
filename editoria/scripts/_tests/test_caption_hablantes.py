#!/usr/bin/env python3
"""Tests for caption.py — speaker colors and phrase grouping rules.

Covers: speaker prefixes ("ANA: ..."), grouping that never mixes speakers,
the optional cut at sentence ends (--corte-oracion),
negation and quantity kept with the following word (unless the word ends
the sentence), speaker color assignment, and one ASS style per speaker.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ffmpeg_tools"))

import caption as cap  # noqa: E402


def palabras(texto, hablante=None, t0=0.0, paso=0.3):
    return [[w, t0 + i * paso, t0 + i * paso + 0.25, hablante] for i, w in enumerate(texto.split())]


class TestHablantes(unittest.TestCase):
    def test_prefijo(self):
        self.assertEqual(cap.separar_hablante("ANA: hola"), ("ANA", "hola"))
        self.assertEqual(cap.separar_hablante("[LUIS]: qué tal"), ("LUIS", "qué tal"))
        # "Nota:" no es un hablante (solo nombres en mayúsculas)
        self.assertEqual(cap.separar_hablante("Nota: algo"), (None, "Nota: algo"))

    def test_con_hablante_normaliza(self):
        cues = cap.con_hablante([(0, 1, "ANA: hola"), (1, 2, "sin prefijo")])
        self.assertEqual(cues[0], (0, 1, "hola", None, "ANA"))
        self.assertEqual(cues[1][4], None)

    def test_nunca_mezcla_hablantes(self):
        ws = palabras("hola qué tal", "ANA") + palabras("muy bien gracias", "LUIS", t0=1.0)
        cues = cap.agrupar_palabras(ws, max_words=6)
        self.assertEqual([c[4] for c in cues], ["ANA", "LUIS"])
        self.assertEqual(cues[0][2], "hola qué tal")

    def test_colores(self):
        cues = [(0, 1, "a", None, "ANA"), (1, 2, "b", None, "LUIS"), (2, 3, "c", None, "ANA")]
        auto = cap.colores_hablantes("auto", cues, "E8480C")
        self.assertEqual(auto["ANA"], "E8480C")            # el acento primero
        self.assertNotEqual(auto["ANA"], auto["LUIS"])
        fijo = cap.colores_hablantes("luis=4fc3f7", cues, "E8480C")
        self.assertEqual(fijo["LUIS"], "4FC3F7")
        self.assertNotEqual(fijo["ANA"], fijo["LUIS"])
        with self.assertRaises(SystemExit):
            cap.colores_hablantes("ANA", cues, "E8480C")

    def test_ass_un_estilo_por_hablante(self):
        args = SimpleNamespace(size=24, margin=30, max_lines=0, fonts_dir=None, font="DejaVu Sans",
                               min_size=14, karaoke=True, highlight_color="E8480C", color="FFFFFF",
                               outline_color="000000", bold=False, box=False, outline=2.0, shadow=0.0,
                               position="bottom", animate="none", karaoke_timing="even",
                               colores_hablantes={"ANA": "FFD400", "LUIS": "4FC3F7"})
        cues = [(0, 1, "hola", [100], "ANA"), (1, 2, "adiós", [100], "LUIS")]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.ass")
            cap.write_ass(cues, p, args, 1080, 1920)
            with open(p, encoding="utf-8-sig") as fh:
                txt = fh.read()
        self.assertIn("Style: H0,", txt)
        self.assertIn("Style: H1,", txt)
        self.assertIn(",H0,,0,0,0,,", txt)
        self.assertIn(",H1,,0,0,0,,", txt)
        # con karaoke el color del hablante es el de la palabra dicha (BGR de ASS)
        self.assertIn("&H0000D4FF", txt)


class TestMargenesYFuentes(unittest.TestCase):
    """La banda vertical no estrecha el texto; las fuentes son del pack."""

    def test_el_margen_vertical_no_se_come_los_laterales(self):
        args = SimpleNamespace(size=28, margin=70, max_lines=2, fonts_dir=None,
                               font="DejaVu Sans", min_size=14, karaoke=False,
                               highlight_color="E8480C", color="FFFFFF",
                               outline_color="000000", bold=False, box=False,
                               outline=2.0, shadow=0.0, position="bottom",
                               animate="none", karaoke_timing="even",
                               colores_hablantes=None)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.ass")
            cap.write_ass([(0, 2, "una frase de prueba razonable", None, None)],
                          p, args, 1080, 1920)
            with open(p, encoding="utf-8-sig") as fh:
                estilo = next(ln for ln in fh if ln.startswith("Style: Default"))
        campos = estilo.rstrip("\n").split(",")
        # MarginL, MarginR, MarginV: laterales de 30 (seguro), vertical 70
        self.assertEqual(campos[-4:-1], ["200", "200", "467"])

    def test_el_fit_no_entrega_un_cue_de_mas_lineas(self):
        # al piso nominal (93) este cue no cabe en 2 lineas de 680 px:
        # entregarlo a ese tamano lo dejaba en 3 lineas sobre la escena
        fuente = os.path.join(os.path.dirname(HERE), "..", "assets", "fonts",
                              "PlusJakartaSans-wght.ttf")
        if not os.path.exists(fuente):
            self.skipTest("sin la fuente empaquetada")
        texto = "Windows reinstalado sistema limpio Todo parece"
        tam, encogido = cap._fit_cue_size(texto, 187, 93, 2, 680, fuente)
        self.assertTrue(encogido)
        self.assertLess(tam, 93)
        self.assertGreaterEqual(tam, cap.PISO_FIT_ABSOLUTO)
        fnt = cap._cargar_fuente_medida(fuente, tam)
        self.assertLessEqual(len(cap._envolver(texto, fnt, 680)), 2)

    def test_el_pack_resuelve_sus_fuentes_desde_su_carpeta(self):
        import json
        import _comun
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "fonts"))
            pack = os.path.join(d, "brand.json")
            with open(pack, "w", encoding="utf-8") as fh:
                json.dump({"fonts_dir": "fonts"}, fh)
            marca = _comun.load_brand(pack)
        # OJO: se comparan las rutas RESUELTAS por los dos lados. En macOS
        # /var es un symlink de /private/var, asi que el temporal puede venir
        # escrito de una forma y load_brand devuelve la otra: el test pasaba o
        # fallaba segun como estuviera escrito el TMPDIR, no segun el codigo.
        self.assertEqual(os.path.realpath(marca["fonts_dir"]),
                         os.path.realpath(os.path.join(d, "fonts")))


class TestAgrupacion(unittest.TestCase):
    def test_negacion_va_con_su_verbo(self):
        # el candidato "eso ya no" terminaría en negación: "no" abre el siguiente
        cues = cap.agrupar_palabras(palabras("eso ya no funciona aquí"), max_words=3)
        self.assertEqual([c[2] for c in cues], ["eso ya", "no funciona aquí"])

    def test_cantidad_va_con_su_unidad(self):
        cues = cap.agrupar_palabras(palabras("en solo 30 segundos de video"), max_words=3)
        self.assertIn("30 segundos", " | ".join(c[2] for c in cues))

    def test_fin_de_frase_puede_cerrar(self):
        # "no." cierra la oración: no se arrastra al caption siguiente
        cues = cap.agrupar_palabras(palabras("claro que no. Mira esto"), max_words=3)
        self.assertEqual(cues[0][2], "claro que no")

    def test_ningun_cue_cruza_un_corte_de_escena(self):
        # un cue a caballo entre dos escenas anticipa la voz del plano
        # siguiente sobre el anterior ("…sigue ahi / Windows" sobre la
        # cuenta atras): con los cortes del plan, cada escena su cue
        ws = palabras("uno dos tres cuatro cinco seis", t0=0.0, paso=0.5)
        cues = cap.agrupar_palabras(ws, max_words=6, cortes=(1.6,))
        self.assertEqual([c[2] for c in cues],
                         ["uno dos tres cuatro", "cinco seis"])
        for c in cues:
            self.assertTrue(c[0] < 1.6 <= c[1] or c[1] <= 1.6 or c[0] >= 1.6)

    def test_phrase_aware_conserva_hablante(self):
        cues = cap.phrase_aware([(0, 2, "uno dos tres cuatro", None, "ANA")], max_words=2)
        self.assertTrue(all(c[4] == "ANA" for c in cues))


class TestCorteDeOracion(unittest.TestCase):
    """--corte-oracion: un cue que junta el final de una oración con el
    principio de la siguiente ("…en Kiev Era falso") se lee como una frase
    que nadie dijo. Con la opción, cada oración abre su cue."""

    DOS = "Pasó en Kiev. Era falso, y lo sabían todos."

    def test_sin_la_opcion_el_agrupado_es_el_de_siempre(self):
        cues = cap.agrupar_palabras(palabras(self.DOS))
        self.assertEqual([c[2] for c in cues],
                         ["Pasó en Kiev Era falso", "y lo sabían todos"])

    def test_cada_oracion_abre_su_cue(self):
        cues = cap.agrupar_palabras(palabras(self.DOS), oraciones=True)
        self.assertEqual([c[2] for c in cues],
                         ["Pasó en Kiev", "Era falso y lo sabían todos"])

    def test_cierra_tambien_con_comillas_o_parentesis_tras_el_punto(self):
        cues = cap.agrupar_palabras(palabras("dijo «no.» Luego siguió (así!) y ya"),
                                    oraciones=True)
        self.assertEqual([c[2] for c in cues], ["dijo no", "Luego siguió así", "y ya"])

    def test_un_decimal_o_una_hora_no_cierran_oracion(self):
        cues = cap.agrupar_palabras(palabras("subió 3.5 puntos a las 10:30 de hoy"),
                                    max_words=8, oraciones=True)
        self.assertEqual(len(cues), 1)

    def test_oracion_de_una_palabra_tiene_cue_legible_y_tiempos_monotonos(self):
        cues = cap.agrupar_palabras(palabras("No. Esto sigue aquí."), oraciones=True)
        self.assertEqual([c[2] for c in cues], ["No", "Esto sigue aquí"])
        self.assertGreaterEqual(cues[0][1] - cues[0][0], 0.3)
        self.assertGreater(cues[1][0], cues[0][1])
        # el karaoke sigue teniendo una duración por palabra
        self.assertEqual([len(c[3]) for c in cues], [1, 3])

    def test_convive_con_el_corte_de_escena_y_el_cambio_de_hablante(self):
        ws = (palabras("Hola a todos. Hoy", "ANA", t0=0.0, paso=0.5)
              + palabras("toca hablar. Claro", "LUIS", t0=2.0, paso=0.5))
        cues = cap.agrupar_palabras(ws, max_words=6, cortes=(0.6,), oraciones=True)
        self.assertEqual([(c[2], c[4]) for c in cues],
                         [("Hola a", "ANA"), ("todos", "ANA"), ("Hoy", "ANA"),
                          ("toca hablar", "LUIS"), ("Claro", "LUIS")])

    def test_phrase_aware_tambien_corta_por_oracion(self):
        cue = [(0, 4, "Pasó en Kiev. Era falso.")]
        self.assertEqual([c[2] for c in cap.phrase_aware(cue)], ["Pasó en Kiev Era falso"])
        self.assertEqual([c[2] for c in cap.phrase_aware(cue, oraciones=True)],
                         ["Pasó en Kiev", "Era falso"])

    def test_cli_con_palabras_escribe_un_srt_cortado_por_oracion(self):
        """Ejecución real de la CLI: mismo JSON de palabras, con y sin la opción."""
        script = os.path.join(os.path.dirname(HERE), "ffmpeg_tools", "caption.py")
        with tempfile.TemporaryDirectory() as tmp:
            pal = os.path.join(tmp, "voz.palabras.json")
            with open(pal, "w", encoding="utf-8") as fh:
                json.dump([{"word": w[0], "start": w[1], "end": w[2]}
                           for w in palabras(self.DOS)], fh, ensure_ascii=False)

            def textos(*extra):
                srt = os.path.join(tmp, "cues.srt")
                r = subprocess.run([sys.executable, script, "--palabras", pal,
                                    "--write-srt", srt, *extra],
                                   capture_output=True, text=True, check=False)
                self.assertEqual(r.returncode, 0, r.stderr)
                return [c[2] for c in cap.parse_srt(srt)]

            self.assertEqual(textos(), ["Pasó en Kiev Era falso", "y lo sabían todos"])
            self.assertEqual(textos("--corte-oracion"),
                             ["Pasó en Kiev", "Era falso y lo sabían todos"])


if __name__ == "__main__":
    unittest.main()
