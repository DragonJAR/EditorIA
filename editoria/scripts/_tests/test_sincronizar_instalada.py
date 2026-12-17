#!/usr/bin/env python3
"""Tests de scripts/sincronizar_instalada.py.

La herramienta deja la copia instalada en el estado publicado y sin
bytecode fantasma. El caso que la hace necesaria: al copiar la skill con
`tar`/`git archive`, los .py quedan con el mtime del commit (en el
pasado) y un __pycache__ que ya estaba en la copia queda MAS NUEVO: python
ejecuta ese codigo y la copia corre un motor que ya no existe. Un FAIL
que no se reproduce en el repo, y todos los checks contra la copia
mienten.

Run with: python3 -m unittest discover -s SKILL/scripts/_tests
"""

import errno
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
BASE = os.path.dirname(SCRIPTS)
HERRAMIENTA = os.path.join(SCRIPTS, "sincronizar_instalada.py")
sys.path.insert(0, SCRIPTS)
import sincronizar_instalada as S  # noqa: E402


def _copia_skill(destino):
    shutil.copytree(os.path.join(BASE, "scripts"), os.path.join(destino, "scripts"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(BASE, "references"), os.path.join(destino, "references"))
    shutil.copy(os.path.join(BASE, "SKILL.md"), os.path.join(destino, "SKILL.md"))
    return destino


def _corre(destino_padre, *args):
    """Corre la COPIA de la herramienta (la instalada), no la del repo.

    La herramienta calcula sus rutas desde su propio __file__: es lo que
    hace que valga para la copia instalada. Si se corriera la del repo,
    sincronizaria el repo real y el test no probaria nada.
    """
    copia = os.path.join(destino_padre, "editoria", "scripts", "sincronizar_instalada.py")
    return subprocess.run(
        [sys.executable, copia, "--destino", destino_padre, *args],
        capture_output=True, text=True, timeout=300)


class TestSincronizarInstalada(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="editoria_sync_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.destino = os.path.join(self.dir, "skills")
        os.makedirs(self.destino)
        _copia_skill(os.path.join(self.destino, "editoria"))

    def _pyc_fantasma(self):
        """Un .pyc LEGITIMO pero con codigo distinto al de su .py.

        Con este se ve por que la comparacion tiene que ser de contenido: el
        .pyc es valido, python lo usaria, y aun asi ejecuta un codigo que
        ya no esta en el .py.
        """
        import importlib.util
        import marshal
        scripts = os.path.join(self.destino, "editoria", "scripts")
        py = os.path.join(scripts, "medir_animacion.py")
        cache = os.path.join(scripts, "__pycache__")
        os.makedirs(cache, exist_ok=True)
        pyc = os.path.join(cache, "medir_animacion.cpython-314.pyc")
        otro = compile("CODIGO_VIEJO = 1\n", os.path.basename(py), "exec")
        with open(pyc, "wb") as f:
            f.write(importlib.util.MAGIC_NUMBER)
            f.write(b"\x00" * 12)      # flags + mtime + tamaño
            f.write(marshal.dumps(otro))
        # mas nuevo que su .py: el caso de git archive sobre una copia con cache
        os.utime(pyc, (os.path.getmtime(py) + 3600, os.path.getmtime(py) + 3600))
        return pyc

    def test_detecta_el_bytecode_fantasma(self):
        self._pyc_fantasma()
        r = _corre(self.destino, "--check")
        self.assertEqual(r.returncode, 1,
                         f"un bytecode fantasma deberia salir como fallo:\n{r.stdout}")
        self.assertIn("bytecode fantasma", r.stdout)

    def test_check_no_escribe(self):
        pyc = self._pyc_fantasma()
        r = _corre(self.destino, "--check")
        self.assertTrue(os.path.exists(pyc), "--check no debe borrar nada")

    def test_limpia_el_cache(self):
        pyc = self._pyc_fantasma()
        r = _corre(self.destino, "--replace")
        self.assertEqual(r.returncode, 0, f"la sincronizacion fallo:\n{r.stdout}\n{r.stderr}")
        self.assertFalse(os.path.exists(pyc), "el bytecode fantasma tiene que quedar borrado")
        self.assertFalse(os.path.exists(os.path.dirname(pyc)), "el __pycache__ tiene que quedar borrado")

    def test_sin_fantasma_no_problema(self):
        r = _corre(self.destino, "--check")
        self.assertEqual(r.returncode, 0, f"sin fantasma deberia salir limpio:\n{r.stdout}")
        self.assertIn("sin bytecode fantasma", r.stdout)

    def test_replace_rechaza_enlaces_internos_sin_escribir_fuera(self):
        externo = os.path.join(self.dir, "archivo_usuario.txt")
        with open(externo, "w", encoding="utf-8") as f:
            f.write("conservar")
        link = os.path.join(self.destino, "editoria", "archivo_enlace")
        os.symlink(externo, link)
        r = _corre(self.destino, "--replace")
        self.assertEqual(r.returncode, 2)
        self.assertIn("enlaces simbolicos", r.stdout)
        with open(externo, encoding="utf-8") as f:
            self.assertEqual(f.read(), "conservar")

    def test_replace_rechaza_destino_que_se_resuelve_al_arbol_fuente(self):
        repo = os.path.join(self.dir, "repo_overlap")
        skill = os.path.join(repo, "editoria")
        scripts = os.path.join(skill, "scripts")
        os.makedirs(scripts)
        shutil.copy(HERRAMIENTA, os.path.join(scripts, "sincronizar_instalada.py"))
        with open(os.path.join(skill, "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("published skill\n")

        def git(*args):
            return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)

        git("init", "-q")
        git("config", "user.email", "test@local")
        git("config", "user.name", "test")
        git("add", "-A")
        git("commit", "-q", "-m", "published")
        personalizado = os.path.join(skill, "local.user-data")
        with open(personalizado, "w", encoding="utf-8") as f:
            f.write("working tree data")
        alias = os.path.join(self.dir, "source-parent-alias")
        os.symlink(repo, alias, target_is_directory=True)

        for parent in (repo, alias):
            with self.subTest(parent=parent):
                r = subprocess.run(
                    [sys.executable, os.path.join(scripts, "sincronizar_instalada.py"),
                     "--destino", parent, "--replace"],
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 2, f"debe rechazarse el solapamiento:\n{r.stdout}")
                self.assertIn("solapa", r.stdout)
                with open(personalizado, encoding="utf-8") as f:
                    self.assertEqual(f.read(), "working tree data")

    def test_un_pyc_recien_compilado_no_es_fantasma(self):
        # al compilar, el .pyc nace con la hora de ahora y el .py puede
        # tener el mtime del commit (pasado): con FECHAS pareceria
        # fantasma, y no lo es. La comparacion es de contenido.
        import py_compile
        scripts = os.path.join(self.destino, "editoria", "scripts")
        py = os.path.join(scripts, "medir_animacion.py")
        cache = os.path.join(scripts, "__pycache__")
        os.makedirs(cache, exist_ok=True)
        pyc = os.path.join(cache, "medir_animacion.cpython-314.pyc")
        py_compile.compile(py, cfile=pyc, doraise=False)
        # el .py con el mtime del commit (pasado): el .pyc queda mas nuevo
        os.utime(py, (1000000, 1000000))
        self.assertGreater(os.path.getmtime(pyc), os.path.getmtime(py),
                           "el .pyc deberia quedar mas nuevo que su .py")
        r = _corre(self.destino, "--check")
        self.assertEqual(r.returncode, 0, f"no deberia marcar fantasma:\n{r.stdout}")
        self.assertIn("sin bytecode fantasma", r.stdout)

    def test_sincroniza_desde_head(self):
        # sin consentimiento, el sincronizador conserva la copia existente
        repo = os.path.join(self.dir, "repo")
        skill = os.path.join(repo, "editoria")
        _copia_skill(skill)
        with open(os.path.join(skill, "references", "mapa.md"), "a", encoding="utf-8") as f:
            f.write("\n<!-- marcador del commit -->\n")

        def _git(*args):
            subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)

        _git("init", "-q")
        _git("config", "user.email", "test@local")
        _git("config", "user.name", "test")
        _git("add", "-A")
        _git("commit", "-q", "-m", "uno")
        # un archivo que solo existe en el arbol de trabajo, no en HEAD
        with open(os.path.join(skill, "references", "mapa.md"), "a", encoding="utf-8") as f:
            f.write("\n<!-- solo en el arbol -->\n")
        destino_mapa = os.path.join(self.destino, "editoria", "references", "mapa.md")
        with open(destino_mapa, "a", encoding="utf-8") as f:
            f.write("\n<!-- personalizacion de usuario -->\n")
        sobra = os.path.join(skill, "references", "mapa.md")

        # la copia instalada es OTRO sitio, y la herramienta se ejecuta
        # desde la skill del repo
        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino],
            capture_output=True, text=True, timeout=300, cwd=skill)
        with open(destino_mapa, encoding="utf-8") as f:
            txt = f.read()
        self.assertNotIn("marcador del commit", txt,
                         "el contenido de HEAD no se debe copiar por defecto")
        self.assertIn("personalizacion de usuario", txt,
                      "los cambios del usuario deben sobrevivir sin --replace")
        self.assertIn("--replace", r.stdout,
                      "el diagnóstico debe indicar cómo autorizar el reemplazo")

        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--replace"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertEqual(r.returncode, 0, f"la sincronizacion autorizada fallo:\n{r.stdout}\n{r.stderr}")
        with open(destino_mapa, encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("marcador del commit", txt)
        self.assertNotIn("solo en el arbol", txt)

    def test_detecta_y_limpia_un_directorio_vacio_que_sobra(self):
        # `git archive` NO guarda los directorios vacios (git no los puede
        # versionar), pero `copytree` SI copia los que hay. Un directorio que
        # se quedo en la copia de una sincronizacion antigua sobrevive a
        # todas las siguientes, porque el sincronizador solo borraba ficheros
        # que sobran. Y el check de ficheros no lo ve: un directorio vacio no
        # es un fichero. O sea: el check decia "coincide" con basura dentro.
        repo = os.path.join(self.dir, "repo_dirs")
        skill = os.path.join(repo, "editoria")
        _copia_skill(skill)

        def _git(*args):
            subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)

        _git("init", "-q")
        _git("config", "user.email", "test@local")
        _git("config", "user.name", "test")
        _git("add", "-A")
        _git("commit", "-q", "-m", "uno")

        # la copia se deja como esta el repo (sin directorios vacios)
        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--replace"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertEqual(r.returncode, 0, f"la sincronizacion fallo:\n{r.stdout}\n{r.stderr}")

        # y ahora aparece un directorio vacio, como el que se colaba hace dias
        sobra = os.path.join(self.destino, "editoria", "referencia_analisis")
        os.makedirs(sobra, exist_ok=True)

        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--check"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertIn("sobra el directorio", r.stdout,
                      f"el check tiene que ver el directorio que sobra:\n{r.stdout}")
        self.assertNotIn("la copia coincide con lo publicado", r.stdout,
                         "con un directorio de mas, la copia NO coincide")

        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--replace"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertEqual(r.returncode, 0, f"la sincronizacion fallo:\n{r.stdout}\n{r.stderr}")
        self.assertFalse(os.path.exists(sobra),
                         "el directorio vacio que sobra tiene que irse")

        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--check"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertIn("la copia coincide con lo publicado", r.stdout,
                      f"despues de sincronizar, la copia coincide del todo:\n{r.stdout}")

    def test_check_devuelve_uno_si_head_difiere_y_no_escribe(self):
        repo = os.path.join(self.dir, "repo_check")
        skill = os.path.join(repo, "editoria")
        _copia_skill(skill)
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@local"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "test"], check=True)
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "publicado"], check=True)
        personalizado = os.path.join(self.destino, "editoria", "SKILL.md")
        with open(personalizado, "w", encoding="utf-8") as f:
            f.write("personalizacion del usuario\n")
        r = subprocess.run(
            [sys.executable, os.path.join(skill, "scripts", "sincronizar_instalada.py"),
             "--destino", self.destino, "--check"],
            capture_output=True, text=True, timeout=300, cwd=skill)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("distinto", r.stdout)
        with open(personalizado, encoding="utf-8") as f:
            self.assertEqual(f.read(), "personalizacion del usuario\n")

    def test_exportacion_head_fallida_no_es_exito(self):
        salida = io.StringIO()
        with mock.patch.object(S, "_raiz_git", return_value=self.dir), \
                mock.patch.object(S, "_exportar_head", return_value=None), \
                mock.patch.object(S.sys, "argv", [HERRAMIENTA, "--destino", self.destino,
                                                 "--check"]), \
                mock.patch.object(S.sys, "stdout", salida):
            self.assertEqual(S.main(), 2)
        self.assertIn("no se pudo exportar HEAD", salida.getvalue())

    def test_publicacion_nativa_deja_anterior_en_staging(self):
        head = os.path.join(self.dir, "head")
        os.makedirs(head)
        with open(os.path.join(head, "nuevo.txt"), "w", encoding="utf-8") as f:
            f.write("nuevo")
        copia = os.path.join(self.destino, "editoria")
        anterior = os.path.join(copia, "SKILL.md")
        with open(anterior, encoding="utf-8") as f:
            contenido = f.read()
        staging = []

        def swap(src, dst, flags):
            self.assertEqual(os.path.basename(src), os.path.basename(copia))
            self.assertEqual(dst, copia)
            self.assertEqual(flags, S.os.RENAME_SWAP)
            with open(os.path.join(src, "nuevo.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "nuevo")
            staging.append(os.path.dirname(src))
            # RENAME_SWAP intercambia ambos árboles: el anterior queda en src.
            en_transito = src + ".nueva"
            S.os.replace(src, en_transito)
            S.os.replace(dst, src)
            S.os.replace(en_transito, dst)
            with open(os.path.join(src, "SKILL.md"), encoding="utf-8") as f:
                self.assertEqual(f.read(), contenido)

        with mock.patch.object(S.os, "renamex_np", create=True, side_effect=swap), \
                mock.patch.object(S.os, "RENAME_SWAP", 2, create=True):
            S._publicar(head, copia)
        self.assertTrue(os.path.isfile(os.path.join(copia, "nuevo.txt")))
        self.assertEqual(len(staging), 1)
        self.assertFalse(os.path.exists(staging[0]))

    def test_fallo_de_copia_no_toca_la_copia_instalada(self):
        head = os.path.join(self.dir, "head")
        os.makedirs(head)
        with open(os.path.join(head, "nuevo.txt"), "w", encoding="utf-8") as f:
            f.write("nuevo")
        with mock.patch.object(S.shutil, "copytree", side_effect=OSError("disco lleno")):
            with self.assertRaises(OSError):
                S._publicar(head, os.path.join(self.destino, "editoria"))
        with open(os.path.join(self.destino, "editoria", "SKILL.md"), encoding="utf-8") as f:
            self.assertIn("EditorIA", f.read())
        self.assertFalse(os.path.exists(os.path.join(self.destino, "editoria", "nuevo.txt")))

    def test_fallo_de_publicacion_restaura_el_arbol_anterior(self):
        head = os.path.join(self.dir, "head")
        os.makedirs(head)
        with open(os.path.join(head, "nuevo.txt"), "w", encoding="utf-8") as f:
            f.write("nuevo")
        copia = os.path.join(self.destino, "editoria")
        anterior = os.path.join(copia, "SKILL.md")
        with open(anterior, encoding="utf-8") as f:
            contenido = f.read()
        real_replace = S.os.replace
        llamadas = []

        def fallar_entrada(src, dst):
            llamadas.append((src, dst))
            if len(llamadas) == 2:
                raise OSError("publicacion fallida")
            return real_replace(src, dst)

        with mock.patch.object(S.os, "replace", side_effect=fallar_entrada), \
                mock.patch.object(S.os, "renamex_np", create=True,
                                  side_effect=OSError(errno.ENOTSUP, "swap no disponible")):
            with self.assertRaises(OSError):
                S._publicar(head, copia)
        self.assertEqual(len(llamadas), 3, "debe respaldar, fallar y restaurar")
        self.assertEqual(llamadas[0][1], copia + ".anterior")
        self.assertEqual(llamadas[1][1], copia)
        self.assertEqual(llamadas[2], (copia + ".anterior", copia))
        with open(anterior, encoding="utf-8") as f:
            self.assertEqual(f.read(), contenido)
        self.assertFalse(os.path.exists(os.path.join(copia, "nuevo.txt")))
        self.assertFalse(os.path.exists(copia + ".anterior"))

    def test_publicacion_reemplaza_arbol_completo(self):
        head = os.path.join(self.dir, "head")
        os.makedirs(head)
        with open(os.path.join(head, "nuevo.txt"), "w", encoding="utf-8") as f:
            f.write("nuevo")
        sobrante = os.path.join(self.destino, "editoria", "sobrante.txt")
        with open(sobrante, "w", encoding="utf-8") as f:
            f.write("viejo")
        S._publicar(head, os.path.join(self.destino, "editoria"))
        self.assertTrue(os.path.isfile(os.path.join(self.destino, "editoria", "nuevo.txt")))
        self.assertFalse(os.path.exists(sobrante))
        self.assertFalse(os.path.exists(os.path.join(self.destino, "editoria.anterior")))


if __name__ == "__main__":
    unittest.main()
