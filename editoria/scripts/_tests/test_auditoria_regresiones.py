"""Tests de regresion de la auditoria exhaustiva (patrones historicos y bugs nuevos)."""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(TESTS_DIR)
FFMPEG_DIR = os.path.join(SCRIPTS_DIR, "ffmpeg_tools")
for _p in (SCRIPTS_DIR, FFMPEG_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class TestAuditoriaRenderPlan(unittest.TestCase):
    def setUp(self):
        import render_plan as R
        self.R = R
        R._reset_identidad()
        R.aplicar_globales({})
        R.formato(1080, 1920)

    def test_blur_adaptativo_se_llama_cuando_n_es_negativo(self):
        R = self.R
        escenas = [R.completar_escena({"tipo": "frase", "from": 0.0, "to": 3.0, "texto": "Hola"}, 0)]
        ctx = R.Ctx()
        with mock.patch.object(R, "_blur_adaptativo", wraps=R._blur_adaptativo) as spy:
            img = R.frame_con_blur(ctx, escenas, 3.0, 1.0, 30, -5, 0.5, set())
            self.assertEqual(spy.call_count, 1)
            self.assertEqual(spy.call_args[0][5], 5)
            self.assertIsNotNone(img)

    def test_colores_hex_en_escenas_no_crashean(self):
        R = self.R
        ctx = R.Ctx()
        casos = [
            {"tipo": "bars", "from": 0.0, "to": 4.0, "rotulo": "R",
             "barras": [{"etiqueta": "A", "valor": 10, "color": "#FF3300"}]},
            {"tipo": "gauge", "from": 0.0, "to": 4.0, "estilo": "anillo",
             "valor": 40, "max": 50, "color": "#00AAFF", "sufijo": "/50"},
            {"tipo": "camino", "from": 0.0, "to": 4.0, "color": "#00FF88",
             "colores": "serie", "estaciones": [{"titulo": "Uno"}, {"titulo": "Dos"}]},
            {"tipo": "subrayado", "from": 0.0, "to": 4.0, "texto": "Lema", "color": "#FFAA00"},
        ]
        for raw in casos:
            e = R.completar_escena(raw, 0)
            capa = R.pintar(ctx, e, 1.5)
            self.assertEqual(capa.size, (R.W, R.H))

    def test_casos_borde_vacios_y_nulos_no_crashean(self):
        R = self.R
        ctx = R.Ctx()
        # sc_apertura sin p1/p2 ni texto2
        e_ap = {"tipo": "apertura", "from": 0.0, "to": 4.0, "texto1": ["Hola"],
                "at": {"cambio": 1.0, "p1": [], "p2": []}}
        self.assertIsNotNone(R.pintar(ctx, e_ap, 0.5))
        self.assertIsNotNone(R.pintar(ctx, e_ap, 2.0))
        # sc_hoy vacio y cuadricula vacia
        self.assertEqual(R.cuadricula(0, 0, 800, 800, 0, 0), [])
        e_hoy = {"tipo": "hoy", "from": 0.0, "to": 3.0, "cuenta": 0, "tarjetas": [],
                 "at": {"rotulo": 0.0, "cuenta": 0.2}}
        self.assertIsNotNone(R.pintar(ctx, e_hoy, 1.0))
        # sc_leads sin temp y nombre vacio
        e_leads = {"tipo": "leads", "from": 0.0, "to": 3.0,
                   "filas": [{"nombre": "", "etapa": "nuevo", "puntaje": 50}],
                   "at": {"rotulo": 0.0}}
        self.assertIsNotNone(R.pintar(ctx, e_leads, 1.0))
        # sc_subrayado solo markup
        e_sub = R.completar_escena({"tipo": "subrayado", "from": 0.0, "to": 3.0, "texto": "**"}, 0)
        self.assertIsNotNone(R.pintar(ctx, e_sub, 1.0))
        # sc_constancia con hecho=None
        e_con = R.completar_escena({"tipo": "constancia", "from": 0.0, "to": 3.0,
                                    "items": [{"texto": "Paso 1", "hecho": None}]}, 0)
        self.assertIsNotNone(R.pintar(ctx, e_con, 1.0))
        # sc_typewriter con cps=0
        e_tw = R.completar_escena({"tipo": "typewriter", "from": 0.0, "to": 3.0,
                                   "texto": "Hola", "cps": 0}, 0)
        self.assertIsNotNone(R.pintar(ctx, e_tw, 1.0))
        # componer con escenas vacias, _color_de_deplecion vacio, tarjeta_cristal w=0
        self.assertIsNotNone(R.componer(ctx, [], 3.0, 1.0, set()))
        self.assertEqual(R._color_de_deplecion(""), R.ACENTO)
        R.tarjeta_cristal(ctx, R.Image.new("RGBA", (100, 100)), 0, 0, 0, 50)

    def test_iris_respeta_presupuesto_manchas(self):
        R = self.R
        escenas = [{"tipo": "frase", "from": 0.0, "to": 2.0},
                   {"tipo": "frase", "from": 2.0, "to": 4.0, "transicion": "iris"}]
        self.assertFalse(R.sale_por_mascara(escenas, 0, set()))
        self.assertTrue(R.sale_por_mascara(escenas, 0, {1}))

    def test_reset_identidad_y_numeros_parciales_no_fugan_estado(self):
        R = self.R
        R.REBOTE = False
        R.TRANSICIONES = "corte_seco"
        R.MARCA_NOMBRE = "TestMarca"
        R.RECORTES.append({"texto": "x"})
        R._reset_identidad()
        self.assertTrue(R.REBOTE)
        self.assertEqual(R.TRANSICIONES, "libre")
        self.assertIsNone(R.MARCA_NOMBRE)
        self.assertEqual(R.RECORTES, [])
        R.aplicar_globales({"numeros": "en"})
        R.aplicar_globales({"numeros": {"miles": " "}})
        self.assertEqual(R.NUMEROS["decimal"], R.LOCALES["es"]["decimal"])


class TestAuditoriaFfmpegYComun(unittest.TestCase):
    def test_default_output_sin_doble_punto_ni_doble_guion(self):
        import _comun as C
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "video.mp4")
            self.assertEqual(C.default_output(src, "_unido", ext=".mp4"),
                             os.path.join(td, "video_unido.mp4"))
            self.assertEqual(C.default_output(src, "", ext=".gif"),
                             os.path.join(td, "video.gif"))
            self.assertEqual(C.default_output(src, "grade"),
                             os.path.join(td, "video_grade.mp4"))

    def test_helpers_dry_comun(self):
        import _comun as C
        self.assertIn("\\;", C.escape_drawtext("a;b"))
        self.assertEqual(C.decoder_video_args("capa.webm"), ["-c:v", "libvpx-vp9"])
        self.assertEqual(C.decoder_video_args("capa.mp4"), [])
        self.assertEqual(C.parse_size("1080x1920"), (1080, 1920))
        with self.assertRaises(SystemExit):
            C.parse_size("0x10")
        with self.assertRaises(SystemExit):
            C.color_hex("#ZZZZZZ")
        self.assertEqual(C.atempo_chain(0.25), "atempo=0.5,atempo=0.500000")
        self.assertEqual(C.atempo_chain(4.0), "atempo=2.0,atempo=2.000000")
        with tempfile.TemporaryDirectory() as td:
            lst = os.path.join(td, "concat.txt")
            C.write_concat_list([os.path.join(td, "it's.mp4")], lst)
            contenido = open(lst, encoding="utf-8").read()
            self.assertIn("'\\''", contenido)

    def test_componer_tiene_alfa_y_artesanal_escala(self):
        import artesanal
        import componer
        with mock.patch("subprocess.run") as mrun:
            mrun.return_value = mock.Mock(returncode=0, stdout="pix_fmt=yuva444p10le\nTAG:alpha_mode=0\n")
            self.assertTrue(componer._tiene_alfa("capa.mov"))
        fc = artesanal.filtro_artesanal(8, 0.1, 0.0, False, True, vw=1280, vh=720)
        self.assertIn("scale=1280:720", fc)


class TestAuditoriaQAYAux(unittest.TestCase):
    def test_repertorio_y_motores_externos_normalizacion(self):
        import motores_externos as ME
        import repertorio as REP
        score = REP._score_opcion("orbopen", {"orbopen"}, {"id": "orbOpen"})
        self.assertGreaterEqual(score, 50)
        datos = {"conteo": None, "entrada": "references/motores-externos.md",
                 "motores": [{"id": "Manim_CE", "aliases": []}]}
        self.assertEqual(ME.resolver("manim-ce", datos), "Manim_CE")
        self.assertIsInstance(ME.validar(datos), list)

    def test_medir_animacion_gancho_px_determinista(self):
        import medir_animacion as MA
        rs = [
            {"formato": "v", "escena": "p", "ventana": (4.0, 6.0), "letra_min": 40,
             "zona": 1.0, "gancho_px": 0, "letra_por_escena": [{"escena": "2:frase", "texto": "B", "letra_px": 40}]},
            {"formato": "v", "escena": "p", "ventana": (0.0, 2.0), "letra_min": 96,
             "zona": 1.0, "gancho_px": 96, "letra_por_escena": [{"escena": "1:apertura", "texto": "A", "letra_px": 96}]},
        ]
        plan = {"duracion": 6.0, "escenas": [{"tipo": "frase", "from": 0.0, "to": 6.0, "texto": "A"}]}
        with mock.patch.object(MA, "_asentar_composicion", return_value={}), \
             mock.patch.object(MA, "composicion_asentada", return_value={"solapes": [], "desbalance": [], "focos": []}), \
             mock.patch.object(MA, "_ctx", return_value=None):
            MA._W["R"] = None
            out = MA._juntar_composicion(rs, plan, ["v"])
        self.assertEqual(out[0]["gancho_px"], 96)

    def test_comandos_copiables_sfx_con_barra_final(self):
        import _comandos_copiables as CC
        with tempfile.TemporaryDirectory() as td:
            pack = os.path.join(td, "pack_sfx")
            partes, ok = CC._sustituir(["sfx/"], {"pack": pack, "stills": os.path.join(td, "stills")})
            self.assertTrue(ok)
            self.assertEqual(partes, [pack])

    def test_speech_estimate_y_auditar_plan_malformados(self):
        import speech_estimate as SE
        plan = {"duracion": "10", "escenas": [
            "basura",
            {"tipo": "frase", "from": 5.0, "to": 8.0, "voz": "Segunda voz larga para comprobar orden"},
            {"tipo": "frase", "from": 0.0, "to": 2.0, "voz": "Primera voz"},
        ]}
        res = SE.auditar_plan_voces(plan)
        self.assertIn("alertas", res)
        self.assertIn("avisos", res)

    def test_beat_sync_y_beat_grid_vacios(self):
        import beat_grid as BG
        import beat_sync as BS
        grid = {"bpm": 120.0, "beat0": 0.0, "compas0": 0.0, "beats": [0.0, 0.5, 1.0, 1.5, 2.0],
                "medios": [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]}
        res = BS.medir_sincronia([], grid, 2.0)
        self.assertEqual(res["cortes"], 0)
        esc = [{"from": 0.0, "to": 1.1, "at": {}}, {"from": 1.1, "to": 2.0, "at": {}}]
        _, info = BS.sincronizar_escenas(esc, grid, 2.0)
        self.assertGreater(info["desvio_max"], 0.0)
        self.assertEqual(len(BG.onset(BG.np.array([], dtype=BG.np.float32) if BG.np is not None else [])), 0)

    def test_registrar_aprendizaje_bloquea_path_traversal(self):
        script = os.path.join(SCRIPTS_DIR, "registrar_aprendizaje.py")
        r = subprocess.run(
            [sys.executable, script, "--destino", "ref", "--ref", "../SKILL",
             "--titulo", "Prueba", "--detalle", "Intento traversal", "--dry-run"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(r.returncode, 0)

    def test_retakes_srt_fraccion_y_chapters_y_guards(self):
        import _guard_doctrina as GD
        import _guard_entorno as GE
        import chapters as CH
        import retakes as RT
        self.assertAlmostEqual(RT.parse_srt_time("00:00:01,50"), 1.5)
        self.assertAlmostEqual(RT.parse_srt_time("00:00:01,500"), 1.5)
        self.assertEqual(CH.fmt_tiempo("no-num"), "00:00")
        self.assertEqual(CH.humanizar("mi_titulo_uno"), "Mi titulo uno")
        self.assertIsNotNone(GD.SUSTANTIVOS.match("capacidad"))
        self.assertIn(".git", GE.IGNORADOS("/tmp", [".git", "a.py"]))


class TestFix06Regresiones(unittest.TestCase):
    """Regresiones de AUD-02 y AUD-03 en render_plan.py (FIX-06)."""

    def test_dato_resuelto_antes_de_validar_esquema(self):
        import render_plan as R
        plan = {
            "duracion": 3.0,
            "datos": {"servicios": {"valor": 6, "fuente": "test"}},
            "escenas": [{
                "tipo": "gauge", "from": 0.0, "to": 3.0,
                "valor": {"$dato": "servicios"}, "etiqueta": "Servicios",
            }],
        }
        escenas = R.preparar_escenas(None, plan)
        self.assertEqual(escenas[0]["valor"], 6)

    def test_revisar_overlay_sin_frames_no_crashea(self):
        import render_plan as R
        with tempfile.TemporaryDirectory() as td:
            avisos = R.revisar_overlay(td, 0, 30)
        self.assertTrue(avisos)

    def test_decimales_de_cientifica_y_nan(self):
        import render_plan as R
        self.assertEqual(R.decimales_de(1e-05), 3)
        self.assertEqual(R.decimales_de(float("nan")), 0)
        self.assertEqual(R.decimales_de(3.5), 1)
        self.assertEqual(R.decimales_de(12), 0)

    def test_color_de_temperatura_acepta_tupla_y_at_canonico(self):
        import render_plan as R
        self.assertEqual(R.color_de_temperatura({"color": [255, 0, 0]}), (255, 0, 0))
        self.assertEqual(R._clave_temp("Hot"), "caliente")
        self.assertEqual(R._clave_temp("Frío"), "frio")

    def test_estrellas_no_perfora_alfa_tarjeta(self):
        from PIL import Image, ImageDraw
        import render_plan as R
        layer = Image.new("RGBA", (R.W, R.H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle([300, 800, 780, 1100], radius=28, fill=(26, 26, 26, 255))
        R.estrellas(layer, 540, 950, 0.0, 5, tam=46, k=1.0)
        self.assertEqual(layer.getpixel((540, 950))[3], 255)

    def test_sc_hoy_acepta_cuenta_texto(self):
        import render_plan as R
        e = {
            "tipo": "hoy", "from": 0.0, "to": 3.0,
            "rotulo": "Hoy", "cuenta": "3 slots",
            "tarjetas": [{"titulo": "A", "detalle": "B"}],
            "at": {"rotulo": 0.0, "cuenta": 0.2, "tarjeta0": 0.4},
        }
        img = R.sc_hoy(R.Ctx(), e, 1.5)
        self.assertIsNotNone(img)


if __name__ == "__main__":
    unittest.main()
