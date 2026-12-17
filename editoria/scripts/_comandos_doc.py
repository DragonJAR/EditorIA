#!/usr/bin/env python3
"""_comandos_doc.py — los comandos que dice el SKILL.md, ¿se pueden ejecutar?

La skill le pide al agente que corra comandos literales. Si uno de esos
comandos esta mal (le falta un argumento obligatorio), el agente se queda
parado con un error de argparse que no esta en ningun sitio de la doc. Este
modulo extrae los comandos del SKILL.md y los valida SIN ejecutarlos: se
intercepta `ArgumentParser.parse_args`, se comprueba que los argumentos
documentados esten completos y se sale antes de que el script haga nada.

No se ejecuta ninguna acion: el script no llega a su main().
"""
import json
import os
import re
import shlex
import subprocess
import sys

# La linea que se mete en el script para interceptar el parser. Va antes del
# runpy: el script ve un argparse normal y no se entera de nada.
_INTERCEPTAR = r'''
import argparse, os, sys, runpy
_Real = argparse.ArgumentParser.parse_args
_RealK = argparse.ArgumentParser.parse_known_args
_dentro = [False]
def _parse(self, args=None, namespace=None):
    _dentro[0] = True
    try:
        _Real(self, args, namespace)
    except SystemExit as e:
        if e.code == 2:
            sys.stderr.write("\n__ARGPARSE_ERROR__\n")
        elif e.code == 0:
            # argparse ACCEPTO los argumentos y salio limpio: es lo que pasa
            # con `--help`. Es un veredicto, no un silencio.
            sys.stderr.write("\n__ARGPARSE_OK__\n")
        raise
    finally:
        _dentro[0] = False
    sys.stderr.write("\n__ARGPARSE_OK__\n")
    sys.exit(0)
def _parsek(self, args=None, namespace=None):
    # `parse_args` llama por dentro a `parse_known_args`: si este saliera
    # aqui, el error de "unrecognized arguments" (que se detecta DESPUES de
    # que parse_known_args vuelve) nunca llegaria. Solo se corta cuando el
    # script llama a parse_known_args por su cuenta.
    res = _RealK(self, args, namespace)
    if not _dentro[0]:
        sys.stderr.write("\n__ARGPARSE_OK__\n")
        sys.exit(0)
    return res
argparse.ArgumentParser.parse_args = _parse
argparse.ArgumentParser.parse_known_args = _parsek
sys.argv = [SCRIPT] + ARGV
# Python mete la CARPETA del script en sys.path al correrlo (un script
# importa a sus hermanos). El interceptor tiene que hacer lo MISMO: sin
# esto, un script que importa a un modulo hermano (como `auditar_plan.py`
# con `speech_estimate`) no arranca, el guard no puede cortarlo y el
# comando se juzga "no verificable" cuando en realidad SI se puede.
sys.path.insert(0, os.path.dirname(os.path.abspath(SCRIPT)))
runpy.run_path(SCRIPT, run_name="__main__")
'''

# el comando de la doc: "python un-script.py args..." o "python3 ..."
# los README del repo usan el prefijo "editoria/scripts/...": se acepta igual
_CMD = re.compile(r"\bpython3?\s+((?:[\w.-]+/)?scripts/[A-Za-z0-9_./-]+\.py(?:\s+[^\n`#]+)?)")


def _unir_continuaciones(txt):
    """Un comando partido con barra invertida es UN comando.

    Sin esto, el bloque de `mezclar_audio.py` se leia como tres comandos y
    el primero se comprobaba sin su `-o`: un fallo falso.
    """
    lineas, buf = [], ""
    for ln in txt.splitlines():
        if buf:
            buf = buf + " " + ln.strip()
        else:
            buf = ln
        if buf.rstrip().endswith("\\"):
            # primero la barra, despues los espacios: al reves, el rstrip se
            # come el caracter de antes y el comando queda mutilado
            buf = buf.rstrip()[:-1].rstrip()
            continue
        lineas.append(buf)
        buf = ""
    if buf:
        lineas.append(buf)
    return "\n".join(lineas)


def _bloques_bash(txt):
    """Los bloques de codigo que son comandos: con etiqueta "bash" y sin etiqueta.

    Dos cosas aprendidas mirando el repo:

    · Una valla SIN etiqueta (` ``` ` ) tambien es una lista de comandos: la
      mitad de los bloques del repo la usan. Si solo se miran las que dicen
      "bash", esos comandos se capturaban de rebote por la prosa (y a medias:
      con la prosa pegada detras), no por lo que son.

    · Las vallas se emparejan UNA con una, en orden. Una regex que exige
      "bash" descuadra los pares: si un bloque dice "text", su cierre se
      empareja con el "bash" siguiente y el bloque de comandos se pierde
      entero. Aqui cada coincidencia se come su apertura Y su cierre.
    """
    salida = []
    for m in re.finditer(r"```([^\n]*)\n(.*?)```", txt, re.S):
        if m.group(1).strip().lower() in ("", "bash", "sh", "shell", "console"):
            salida.append(m.group(2))
    return salida


def comandos_documentados(skill_dir):
    """[(cmd, linea)] con los comandos python que el SKILL.md documenta."""
    with open(os.path.join(skill_dir, "SKILL.md"), encoding="utf-8") as f:
        txt = f.read()
    return _comandos_de_texto(txt)


def comandos_de_referencias(skill_dir):
    r"""Los comandos python que documentan las REFERENCIAS.

    El verificador solo miraba SKILL.md, y ahi se escondian comandos rotos:
    un flag opcional escrito como `[--destino a|b]` (argparse lo rechaza), un
    comando partido en dos lineas sin `\` (se copia roto) y una CLI sin su
    argumento obligatorio. Las referencias son donde el agente busca el
    comando exacto: es el mismo fallo de clase, en el sitio donde mas duele.
    """
    refs = os.path.join(skill_dir, "references")
    if not os.path.isdir(refs):
        return []
    salida = []
    for nombre in sorted(os.listdir(refs)):
        if not nombre.endswith(".md"):
            continue
        with open(os.path.join(refs, nombre), encoding="utf-8") as f:
            txt = f.read()
        for cmd in _comandos_de_texto(txt):
            salida.append(cmd)
    return salida


def comandos_de_readme(skill_dir):
    r"""Los comandos python que documentan los README del repo.

    Los README (ES y EN) son la puerta de entrada del proyecto: un comando
    roto ahi lo copia el usuario entero. Viven FUERA del arbol de la skill
    (un nivel arriba), asi que en la copia instalada no existen: el
    verificador los mira solo si estan.
    """
    raiz = os.path.dirname(skill_dir)
    salida = []
    for nombre in ("README.md", "README.en.md"):
        p = os.path.join(raiz, nombre)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            txt = f.read()
        for cmd in _comandos_de_texto(txt):
            salida.append(cmd)
    return salida


def _comandos_de_texto(txt):
    """Los comandos python de un texto, sin repetir."""
    txt = _unir_continuaciones(txt)
    vistos, salida = set(), []
    for bloque in _bloques_bash(txt):
        for linea in bloque.splitlines():
            linea = linea.split("#")[0].strip()
            m = _CMD.search(linea)
            if not m:
                continue
            completo = m.group(1).strip()
            if completo not in vistos:
                vistos.add(completo)
                salida.append(completo)
    # ademas, los comandos citados en prosa: SOLO los que van entre acentos
    # graves. Fuera de un acento grave, lo que sigue a la ruta es PROSA
    # ("Correr python scripts/validate_skill.py antes de cada commit"), y
    # tragarse esa prosa como si fueran argumentos del comando produce fallos
    # falsos que no son del comando. Los bloques de codigo ya se cubrieron
    # arriba (y sus comentarios se saltan ahi), asi que aqui no se miran.
    for tramo in re.findall(r"`([^`\n]+)`", txt):
        for m in _CMD.finditer(tramo):
            completo = m.group(1).strip()
            if completo not in vistos:
                vistos.add(completo)
                salida.append(completo)
    return salida


def _partir(cmd):
    """Los argumentos de un comando, sin romper comillas ni placeholders.

    `shlex` deja intacto `--prompt "modern upbeat electronic"`, y los
    placeholders de la doc (`{file or url}`) se sustituyen por una palabra
    sin espacios: si no, el placeholder se parte en tres palabras y el
    comando parece roto cuando no lo esta.
    """
    limpio = re.sub(r"\{[^{}]*\}", "PLACEHOLDER", cmd)
    return shlex.split(limpio)


def _usa_argparse(ruta):
    """¿El script usa argparse? Si no, este metodo NO lo puede juzgar.

    El interceptor corta en el primer `parse_args`: si el script no tiene de
    esos, el hijo se lanza ENTERO (el validador se lanza la puerta, que dura
    media hora) y lo matan a los 120 s. Verificarlo no dice nada -ya se sabe
    que no se puede juzgar- y cuesta 2 minutos por cada mencion documentada.
    Se salta la EJECUCION, y el motivo esta aqui, no en una lista blanca: una
    lista blanca se pudre sin que nadie lo note.

    Y no se salta el VERDICTO: un comando documentado que nadie puede
    verificar se DECLARA como problema (ver `_probar`). La regla es una sola
    y la cumple toda la skill: TODA CLI usa argparse y parsea antes del
    trabajo caro (`references/reglas-tecnicas.md`).
    """
    try:
        with open(ruta, encoding="utf-8", errors="replace") as fh:
            fuente = fh.read()
    except OSError:
        return True
    # se busca el USO, no la palabra: un comentario que dice "no usa argparse"
    # no hace que el script use argparse.
    return ("import argparse" in fuente) or ("argparse.ArgumentParser" in fuente) \
        or ("from argparse" in fuente)


def _probar(skill_dir, cmd, timeout=120):
    """(ok, motivo). True = los argumentos documentados bastan."""
    partes = _partir(cmd)
    if not partes:
        return True, ""
    script = partes[0]
    args = partes[1:]
    # los README escriben la ruta con el prefijo de la carpeta del repo
    # ("editoria/...") y la skill vive en ".../editoria": el script se busca
    # desde la carpeta de scripts
    if "/scripts/" in script:
        script = "scripts/" + script.split("/scripts/", 1)[1]
    ruta = os.path.join(skill_dir, script)
    if not os.path.exists(ruta):
        return False, f"no existe {script}"
    if not _usa_argparse(ruta):
        # La EJECUCION se salta (por lo que no se pagan los 2 minutos), pero
        # el COMANDO se DECLARA como problema: un comando documentado que
        # nadie puede verificar es un puntero a nada, y una guarda que no
        # mira algo tiene que decirlo. Toda CLI usa argparse: la regla es
        # una sola, y por eso este hueco no se puede abrir en silencio.
        SIN_VERIFICAR.append(cmd)
        return False, ("el script no usa argparse: sus argumentos no se pueden "
                       "verificar (el interceptor no lo puede cortar)")
    runner = (
        "SCRIPT = %r\nARGV = %r\n" % (ruta, args) + _INTERCEPTAR
    )
    try:
        p = subprocess.run([sys.executable, "-c", runner], capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        # Tiene argparse, pero no llego a parse_args en 120 s: hace el trabajo
        # caro ANTES de parsear. Es la regla de "parsea antes del trabajo caro"
        # rota, y no se puede dejar pasar en silencio: ademas de ser un
        # defecto, es justo lo que hace que la puerta tarde.
        return False, (f"el script no llega a parse_args en {timeout} s: "
                       "parsea despues del trabajo caro")
    err = p.stderr or ""
    if "__ARGPARSE_OK__" in err:
        return True, ""
    if "__ARGPARSE_ERROR__" in err:
        faltan = [ln for ln in err.splitlines()
                  if "required" in ln or "unrecognized" in ln]
        return False, (faltan[-1].strip() if faltan else "argumentos invalidos")
    # El script se lanzo y termino sin pasar por parse_args: tiene argparse en
    # el texto pero NO parsea los argumentos. Sus argumentos no se pueden
    # verificar, y eso se DECLARA (un guard que no mira algo lo dice).
    return False, ("el script no parsea los argumentos (no llego a "
                   "parse_args): no se pueden verificar")


# Los comandos que este guard no puede juzgar (el script no usa argparse).
# Se dicen al final del informe: un guard que no mira algo tiene que decirlo.
# Y no son un salto silencioso: cada uno sale como PROBLEMA de la puerta.
SIN_VERIFICAR = []


def _dice_los_no_verificables():
    if not SIN_VERIFICAR:
        return
    print(f"   {len(SIN_VERIFICAR)} comando(s) NO verificables con este metodo "
          f"(el script no usa argparse): el guard no los puede juzgar, y eso "
          f"sale como FALLO, no como un salto: "
          f"{', '.join(SIN_VERIFICAR[:3])}"
          f"{'...' if len(SIN_VERIFICAR) > 3 else ''}")


def verificar(skill_dir):
    """[problema] — vacio si todos los comandos documentados se pueden correr."""
    problemas = []
    for cmd in comandos_documentados(skill_dir):
        ok, motivo = _probar(skill_dir, cmd)
        if not ok:
            problemas.append(f"{cmd}  ->  {motivo}")
    return problemas


def verificar_todo(skill_dir):
    """[problema] — SKILL.md, las referencias Y los README del repo.

    Un comando roto en una referencia es un fallo tan real como uno roto en
    SKILL.md: el agente copia el comando de la referencia, no del indice. Y
    los README son la puerta de entrada del proyecto.
    """
    problemas = verificar(skill_dir)
    for cmd in comandos_de_referencias(skill_dir):
        ok, motivo = _probar(skill_dir, cmd)
        if not ok:
            problemas.append(f"[referencia] {cmd}  ->  {motivo}")
    for cmd in comandos_de_readme(skill_dir):
        ok, motivo = _probar(skill_dir, cmd)
        if not ok:
            problemas.append(f"[README] {cmd}  ->  {motivo}")
    _dice_los_no_verificables()
    return problemas


# Las CLIs documentadas que la suite NO puede ejecutar de verdad, con el
# motivo. Una CLI documentada tiene que estar EJECUTADA por un test (que usa
# subprocess) o tener un motivo aqui: un comando documentado que nadie ejecuta
# ni vigila por argumentos es un puntero a nada.
#
# Los dos mecanismos de la skill vigilan fallos DISTINTOS y no se delegan:
# la intercepcion de parse_args prueba que los ARGUMENTOS del comando son
# validos para esa herramienta; la ejecucion real prueba el EFECTO (que la
# herramienta no reviente al usarla). El ImportError de look.py estaba DENTRO
# de default_font_file(): la intercepcion llego a parse_args sin despeinarse,
# porque el fallo no estaba en los argumentos sino en el efecto.
# Ninguna CLI documentada queda sin ejecutar por la suite: el validador
# tambien se ejecuta (en su modo barato, `--cabecera`, que lee el commit
# medido sin pagar la puerta entera). El motivo de por que el guard de
# comandos NO copia el comando del validador vive en su propia tabla
# (`scripts/_comandos_copiables.py`): son dos cosas distintas.
MOTIVOS_SIN_EJECUCION = {
}


def scripts_de_los_comandos(skill_dir):
    """Los scripts que invocan los comandos documentados.

    El prefijo de la carpeta del repo se normaliza igual que en el
    verificador (que busca el script dentro de la skill instalada)."""
    cmds = (comandos_documentados(skill_dir) + comandos_de_referencias(skill_dir)
            + comandos_de_readme(skill_dir))
    scripts = set()
    for cmd in cmds:
        partes = _partir(cmd)
        if not partes:
            continue
        s = partes[0]
        if "/scripts/" in s:
            s = "scripts/" + s.split("/scripts/", 1)[1]
        if s.startswith("scripts/") and s.endswith(".py"):
            scripts.add(s)
    return scripts


# Donde vive el mapa de CLIs verificadas por ejecucion real
MAPA_CLIS = os.path.join("scripts", "data", "cli_verificadas.json")


def clis_ejecutadas_por_tests(skill_dir):
    """Las CLIs que ALGUN test ejecuta de verdad (con entradas reales).

    El mapa esta DECLARADO en scripts/data/cli_verificadas.json, y se midio
    instrumentando subprocess durante la suite real: leer los tests no vale
    (un nombre en un comentario no ejecuta nada; una asercion que menciona
    un script tampoco).

    El mapa se VALIDA aqui: si nombra un test que ya no existe, esa CLI se
    queda sin verificar (y el guard lo dice). Un mapa que se queda viejo es
    peor que no tener mapa.
    """
    ruta = os.path.join(skill_dir, MAPA_CLIS)
    if not os.path.exists(ruta):
        return set()
    try:
        with open(ruta, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return set()
    ejecutadas = set()
    for cli, tests in (doc.get("verificadas") or {}).items():
        for t in tests:
            if os.path.exists(os.path.join(skill_dir, t)):
                ejecutadas.add(cli)
                break
    return ejecutadas


def verificar_comando(skill_dir, cmd):
    """Verifica UN comando. El test usa esto: el barrido completo es lento
    (un subproceso por comando) y vive en `validate_skill.py`."""
    ok, motivo = _probar(skill_dir, cmd)
    return [] if ok else [f"{cmd}  ->  {motivo}"]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    raiz = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isdir(raiz):
        sys.exit(f"ERROR: {raiz} no es un directorio")
    ps = verificar(raiz)
    for p in ps:
        print("FALLO", p)
    print(f"{len(ps)} problemas")
    sys.exit(1 if ps else 0)
