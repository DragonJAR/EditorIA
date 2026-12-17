#!/usr/bin/env python3
"""Registro clone-on-demand de motores externos (manim / handraw / pintura-cpu)."""
from __future__ import annotations

import copy
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import motores_externos as ME  # noqa: E402
import repertorio as REP  # noqa: E402

SCRIPT = os.path.join(SCRIPTS, "motores_externos.py")
CATALOGO = os.path.join(SCRIPTS, "catalogo_repertorio.py")


class TestMotoresExternos(unittest.TestCase):
    def test_validar_ok(self):
        self.assertEqual(ME.validar(), [])

    def test_tres_motores_en_repertorio(self):
        ids = {t["id"] for t in REP.cargar().get("tecnicas", [])}
        for mid in ("manim", "handraw-estilo", "pintura-cpu"):
            self.assertIn(mid, ids)
            res = REP.resolver(mid)
            self.assertEqual(res["motor"], "tecnica")
            self.assertIn("motores_externos.py receta", res["producir"])
            self.assertIn(f"--id {mid}", res["producir"])
            doc_rel = res["producir"].split("·")[-1].strip()
            self.assertTrue(doc_rel.startswith("references/"))
            doc = os.path.join(os.path.dirname(SCRIPTS), doc_rel)
            with open(doc, encoding="utf-8") as fh:
                cuerpo = fh.read()
            self.assertIn("motores_externos.py receta", cuerpo)

    def test_receta_handraw_cita_yang0(self):
        texto = ME.receta("handraw-estilo")
        self.assertIn("yang0", texto)
        self.assertIn("handraw-style", texto)
        self.assertIn("ATRIBUCIÓN OBLIGATORIA", texto)
        self.assertIn("rm -rf /tmp/handraw-style", texto)

    def test_cada_motor_fija_un_commit_completo(self):
        for m in ME.listar():
            self.assertRegex(m.get("commit") or "", r"^[0-9a-f]{40}$", m["id"])

    def test_validar_rechaza_motor_sin_commit_o_con_ref_movil(self):
        """Una rama o un SHA corto no fijan nada: mañana apuntan a otro árbol."""
        datos = copy.deepcopy(ME.cargar())
        datos["motores"][0].pop("commit")
        datos["motores"][1]["commit"] = "main"
        datos["motores"][2]["commit"] = datos["motores"][2]["commit"][:7]
        malos = [m for m in ME.validar(datos) if "'commit'" in m]
        self.assertEqual(len(malos), 3, malos)
        for motor, malo in zip(datos["motores"], malos):
            self.assertTrue(malo.startswith(f"{motor['id']}:"), malo)

    def test_receta_deja_el_clon_en_el_commit_antes_del_setup(self):
        """El clon es --depth 1 (la punta de hoy); lo que se ejecuta es el
        commit del registro, y se fija ANTES de instalar o usar nada."""
        datos = ME.cargar()
        for m in ME.listar(datos):
            lineas = ME.receta(m["id"], datos).splitlines()
            i = lineas.index(m["clon_tmp"])
            self.assertEqual(lineas[i + 1], ME.fijar_commit(m))
            self.assertIn(f"git -C {m['clone_root']} fetch", lineas[i + 1])
            self.assertIn(f"origin {m['commit']}", lineas[i + 1])
            self.assertIn("checkout -q --detach FETCH_HEAD", lineas[i + 1])
            self.assertEqual(lineas[i + 2], m["setup"])

    def test_si_el_commit_no_se_puede_fijar_no_queda_clon_que_ejecutar(self):
        """La receta se pega en bloque: un `&&` solo corta su propia línea. Si
        el repo ya no sirve el commit, el paso borra el clon (el `limpiar` del
        motor) y el setup siguiente no encuentra código sin revisar."""
        import shlex
        import tempfile
        for m in ME.listar():
            self.assertTrue(ME.fijar_commit(m).endswith(f" || {m['limpiar']}"), m["id"])
        with tempfile.TemporaryDirectory() as tmp:
            clon = os.path.join(tmp, "clon")
            subprocess.run(["git", "init", "-q", clon], check=True)
            m = {"clone_root": clon, "commit": "0" * 40,
                 "limpiar": f"rm -rf {shlex.quote(clon)}"}
            r = subprocess.run(["sh", "-c", ME.fijar_commit(m)],
                               capture_output=True, text=True, check=False)
            self.assertFalse(os.path.exists(clon), r.stderr)

    def test_validar_exige_que_clon_commit_y_limpieza_hablen_de_la_misma_carpeta(self):
        datos = copy.deepcopy(ME.cargar())
        with tempfile.TemporaryDirectory() as td:
            datos["motores"][0]["clone_root"] = os.path.join(td, "otra-carpeta")
            malos = [m for m in ME.validar(datos) if "clone_root" in m]
        self.assertEqual(len(malos), 1, malos)
        self.assertTrue(malos[0].startswith(f"{datos['motores'][0]['id']}:"), malos)

    def test_aliases(self):
        self.assertEqual(ME.resolver("manimce"), "manim")
        self.assertEqual(ME.resolver("handraw"), "handraw-estilo")
        self.assertEqual(ME.resolver("inkpaint"), "pintura-cpu")

    def test_ya_cubierto_y_descartado_documentados(self):
        datos = ME.cargar()
        self.assertGreaterEqual(len(datos.get("ya_cubierto") or []), 4)
        self.assertGreaterEqual(len(datos.get("descartado_a_proposito") or []), 1)

    def test_cli_validar_listar_receta(self):
        """Ejecución real: el censo de CLIs solo cuenta subprocess."""
        r = subprocess.run(
            [sys.executable, SCRIPT, "validar"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("OK", r.stdout)
        r2 = subprocess.run(
            [sys.executable, SCRIPT, "listar"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("manim", r2.stdout)
        r3 = subprocess.run(
            [sys.executable, SCRIPT, "receta", "--id", "handraw-estilo"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertIn("yang0", r3.stdout)

    def test_cli_catalogo_repertorio_help(self):
        """Smoke del catálogo visual 128 (preexistente en vertical crear/animar)."""
        r = subprocess.run(
            [sys.executable, CATALOGO, "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage", r.stdout.lower())

    def test_id_canonico_gana_al_alias_y_validar_rechaza_colision(self):
        """A-01: un alias no puede tapar un id canónico y validar() lo detecta."""
        datos = copy.deepcopy(ME.cargar())
        datos["motores"][1]["aliases"] = [datos["motores"][0]["id"]]
        self.assertEqual(ME.resolver(datos["motores"][0]["id"], datos), datos["motores"][0]["id"])
        malos = ME.validar(datos)
        self.assertTrue(any("choca con id" in m for m in malos), malos)

    def test_datos_vacio_explicito_no_carga_disco(self):
        """A-03: pasar datos={} no debe caer silenciosamente al JSON de disco."""
        self.assertEqual(ME.listar({}), [])
        self.assertIsNone(ME.resolver("manim", {}))


if __name__ == "__main__":
    unittest.main()
