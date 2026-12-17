#!/usr/bin/env python3
"""
verificar_ritmo.py — EditorIA: prueba anti-slideshow de un video ya renderizado.

Mide dos fallas distintas:
  1. cadencia (metrónomo): tomas de igual duración con la misma forma son
     diapositivas aunque se muevan. Requiere CV de duraciones >= 0.25.
  2. quietud: una pieza sin pausas se lee plana. Requiere >= 25% de cuadros
     casi quietos y al menos una pausa >= 1.0 s.

La ráfaga (>= 3 cambios grandes en 1.5 s) es WARN cuando falta: un concepto
sin impactos (un elemento que se transforma, una cámara continua) no es un
defecto.

Y hay un tercer veredicto, que NO es un aprobado: SIN MEDIR. Una comprobación
que no se pudo hacer (la cadencia, cuando el video no tiene cortes
detectables) no aprueba nada. Un "PASS — no lee como slideshow" sobre una
medición que no ocurrió es una afirmación que este verificador no puede
hacer: la pieza sigue sin verificar, y se dice.

Uso:
  python scripts/verificar_ritmo.py video.mp4 [--cortes 0,1.6,3.0,4.8]
  Si no se dan --cortes, se detectan con scene-select de ffmpeg.

Salida: una línea PASS/WARN/FAIL/SIN MEDIR por prueba; exit 1 si alguna FAIL,
exit 2 si alguna comprobación no se pudo medir.
"""
import argparse, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg_tools"))
from _comun import CV_MIN_CADENCIA  # noqa: E402
try:
    import numpy as np
except ModuleNotFoundError as _e_dep:
    if "-h" not in sys.argv and "--help" not in sys.argv:
        sys.exit(f"ERROR: falta dependencia ({_e_dep.name}): pip install numpy")
    np = None

STILL_THRESH = 0.5     # diff media (0-255, a 320px) bajo la cual el cuadro es "quieto"
BIG_THRESH = 8.0       # diff media que cuenta como "cambio grande"
CV_MIN = CV_MIN_CADENCIA   # coeficiente de variación mínimo de duraciones de toma (fuente: _comun)
STILL_MIN = 0.25       # fracción mínima de cuadros quietos
QUIET_STRETCH_MIN = 1.0  # segundos de la pausa más larga requerida
BURST_WIN = 1.5        # ventana de ráfaga en segundos
BURST_COUNT = 3        # cambios grandes mínimos dentro de la ventana


def _tiempo(v):
    """Igual que auditar_plan._t_num: int/float, nunca bool. None si no es número."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def frame_diffs(video):
    """Devuelve (fps_muestreo, diffs[]) entre cuadros consecutivos a 320px."""
    cmd = ["ffmpeg", "-v", "error", "-i", video,
           "-vf", "scale=320:-1,fps=6", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        sys.exit("ERROR: ffmpeg no pudo leer " + video)
    raw = r.stdout
    # averiguar alto desde el primer intento
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", video],
                           capture_output=True, text=True)
    parts = probe.stdout.strip().split(",")
    if probe.returncode != 0 or len(parts) < 2 or not parts[0] or not parts[1]:
        return 6.0, np.array([], dtype=np.float32)
    try:
        w, h = int(parts[0]), int(parts[1])
    except ValueError:
        # ffprobe escribe "N/A" cuando el stream no tiene ancho. Es el mismo
        # «sin medir» que un probe fallido: int() aquí era un traceback y la
        # pieza no llegaba al veredicto.
        return 6.0, np.array([], dtype=np.float32)
    h320 = max(1, round(h * 320 / max(1, w)))
    n = len(raw) // (320 * h320)
    if n < 2:
        return 6.0, np.array([], dtype=np.float32)
    frames = np.frombuffer(raw[:n * 320 * h320], dtype=np.uint8).reshape(n, -1).astype(np.float32)
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=1)
    return 6.0, diffs


def auto_cortes(video):
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", video,
         "-filter:v", "select='gt(scene,0.35)',showinfo",
         "-f", "null", "-"], capture_output=True, text=True)
    cortes = [0.0]
    for line in out.stderr.splitlines():
        if "pts_time:" in line:
            t = line.split("pts_time:")[1].split()[0]
            try:
                cortes.append(float(t))
            except ValueError:
                pass
    return sorted(set(cortes))


def leg(nombre, estado, detalle):
    """Imprime una comprobación y devuelve su estado.

    Los estados no son todos lo mismo:
      PASS      — medida y cumplida
      FAIL      — medida y NO cumplida: esto es lo que falla la pieza
      WARN      — medida, y el concepto no la pide (no es un defecto)
      N/A       — el mínimo no aplica, y el HECHO está declarado (el plan)
      SIN MEDIR — la comprobación no se pudo hacer: falta el dato
    """
    print(f"  {estado:4}  {nombre:10} {detalle}")
    return estado


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--cortes", default=None,
                    help="tiempos de corte en segundos, ej. 0,1.6,3.0,4.8")
    ap.add_argument("--plan", default=None,
                    help="el plan.json de la pieza: de ahi salen los cortes (los "
                         "tiempos de las escenas, que son los beats que percibe "
                         "el espectador) y el HECHO de si la pieza se compone "
                         "sobre footage vivo")
    ap.add_argument("--sobre-footage-vivo", action="store_true",
                    help="la pieza va sobre planos reales que siempre se mueven: el "
                         "silencio visual no aplica (el minimo de cuadros quietos y "
                         "la pausa son de una pieza de motion graphics, donde el "
                         "silencio lo compone el piece, no el footage). Los otros "
                         "minimos (cadencia, rafaga) se siguen midiendo igual. "
                         "El plan lo declara SOLO con \"sobre_footage_vivo\": true, "
                         "que es un HECHO comprobable; aqui queda el equivalente "
                         "para medir un video suelto, sin plan.")
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "ffmpeg_tools"))
    from _comun import ayudar
    ayudar(ap, {'video': 'video renderizado a verificar'})
    a = ap.parse_args()

    fps, diffs = frame_diffs(a.video)
    # Los tres finales que no son lo mismo: lo que se midio y se cumplio, lo
    # que se midio y NO se cumplio (esto falla la pieza) y lo que NO se pudo
    # medir (esto no falla la pieza, pero tampoco la aprueba).
    fallos = []
    sin_medir = []

    def comprobar(nombre, cumple, detalle):
        """Imprime la comprobacion y la guarda. `cumple` es el resultado de
        la comparacion: lo que se midio y se cumplio, o lo que se midio y
        no."""
        leg(nombre, "PASS" if cumple else "FAIL", detalle)
        if not cumple:
            fallos.append(nombre)

    # El plan es el documento de la pieza: ahi viven los cortes (los tiempos
    # de las escenas = los beats que percibe el espectador) y el HECHO de si
    # la pieza se compone sobre footage vivo. Un flag de CLI no deja
    # constancia de nada: dentro de un ano, quien mida la pieza no ve por que
    # el silencio visual no le aplica.
    plan = None
    footage_vivo = a.sobre_footage_vivo
    if a.plan:
        import json as _json
        try:
            with open(a.plan, encoding="utf-8") as fh:
                plan = _json.load(fh)
        except (OSError, ValueError) as _e:
            sys.exit(f"ERROR: no se pudo leer el plan {a.plan}: {_e}")
        if plan.get("sobre_footage_vivo"):
            footage_vivo = True
    if a.cortes:
        # Un --cortes mal escrito (un placeholder como "0,1.6,3.0,...") no
        # puede reventar con un traceback: el que lo escribe es un agente
        # copiando el comando de la prosa, y un traceback no le dice nada.
        # El error dice que se espera y como se escribe.
        try:
            cortes = [float(x) for x in a.cortes.split(",")]
        except ValueError:
            sys.exit('ERROR: --cortes debe ser una lista de segundos separados '
                     'por comas (ej. 0,1.6,3.0,4.8). Valor recibido: '
                     f'"{a.cortes}"')
    elif plan and plan.get("escenas"):
        # auditar_plan ya rechaza una escena sin from/to numérico. Aquí el
        # sort usaba .get y el corte leía s["from"]: un plan mal formado
        # moría con KeyError en vez de decir qué falta.
        crudas = plan["escenas"]
        escenas = [e for e in crudas if isinstance(e, dict)] if isinstance(crudas, list) else None
        if escenas is None or any(_tiempo(e.get("from")) is None or _tiempo(e.get("to")) is None
                                  for e in escenas):
            sys.exit("ERROR: cada escena del plan necesita from/to numéricos")
        if not escenas:
            cortes = auto_cortes(a.video)
        else:
            pares = sorted((_tiempo(e["from"]), _tiempo(e["to"])) for e in escenas)
            cortes = [fr for fr, _ in pares] + [max(to for _, to in pares)]
    else:
        cortes = auto_cortes(a.video)
    if len(cortes) < 2:
        # Sin cortes no hay duraciones de toma que comparar: el coeficiente
        # de variacion no se tiene. Esto NO es un PASS: una comprobacion que
        # no se pudo hacer no aprueba nada, y un verificador que dice "no
        # lee como slideshow" sobre una medicion que no ocurrio esta
        # afirmando algo que no sabe. Sale SIN MEDIR, con su codigo, para que
        # quien mida la pieza sepa que la cadencia sigue sin medirse.
        # Para medirla: --plan (los tiempos de las escenas) o --cortes.
        leg("cadencia", "SIN MEDIR",
            "sin cortes detectados — pasar --plan o --cortes para medirla")
        sin_medir.append("cadencia")
    else:
        durs = np.diff(sorted(cortes))
        cv = float(np.std(durs) / np.mean(durs)) if np.mean(durs) > 0 else 0.0
        comprobar("cadencia", cv >= CV_MIN,
                  f"CV={cv:.2f} (min {CV_MIN}) en {len(durs)} tomas")

    if len(diffs) < 1:
        # frame_diffs ya no revienta: devuelve el array vacío. mean() de ese
        # array es NaN y nan >= 0.25 es falso, así que quietud y pausa salían
        # FAIL de una medición que no ocurrió. Es el mismo SIN MEDIR de la
        # cadencia, no un defecto de la pieza.
        for nombre in ("quietud", "pausa", "ráfaga"):
            leg(nombre, "SIN MEDIR",
                "sin cuadros que comparar — no se pudo muestrear el video")
            sin_medir.append(nombre)
    else:
        quiet = diffs < STILL_THRESH
        still_frac = float(quiet.mean())
        if footage_vivo:
            # Una pieza sobre planos reales que siempre se mueven no tiene el
            # silencio visual que compone una pieza de motion graphics: no es un
            # defecto de la pieza, es que el minimo no aplica a este concepto
            # (el mismo caso que la rafaga, que ya es un WARN cuando el concepto
            # no la pide). Los demas minimos se siguen midiendo igual.
            leg("quietud", "N/A", f"{still_frac:.0%} cuadros quietos — no aplica sobre "
                                  "footage vivo (el silencio visual lo compone el piece)")
        else:
            comprobar("quietud", still_frac >= STILL_MIN,
                      f"{still_frac:.0%} cuadros quietos (min {STILL_MIN:.0%})")

        # pausa más larga: racha de cuadros quietos consecutivos
        best = cur = 0
        for q in quiet:
            cur = cur + 1 if q else 0
            best = max(best, cur)
        stretch = best / fps
        if footage_vivo:
            leg("pausa", "N/A", f"pausa más larga {stretch:.1f}s — no aplica sobre "
                                "footage vivo (el silencio visual lo compone el piece)")
        else:
            comprobar("pausa", stretch >= QUIET_STRETCH_MIN,
                      f"pausa más larga {stretch:.1f}s (min {QUIET_STRETCH_MIN:.0f}s)")

        big = diffs > BIG_THRESH
        win = max(1, int(BURST_WIN * fps))
        bursts = sum(1 for i in range(len(big) - win + 1) if big[i:i + win].sum() >= BURST_COUNT)
        leg("ráfaga", "PASS" if bursts > 0 else "WARN",
            f"{bursts} ventana(s) con ≥{BURST_COUNT} cambios grandes en {BURST_WIN}s")

    if fallos:
        print("RESULTADO:", "FAIL — revisar " + "/".join(fallos)
              + " (ver references/ritmo.md)")
        sys.exit(1)
    if sin_medir:
        # Un fallo se reproba; esto no. Pero tampoco es un aprobado: la
        # comprobacion que no se pudo hacer sigue sin hacerse, y el que lea
        # este codigo tiene que saberlo (por eso el codigo de salida es 2, no
        # 0: un 0 aqui seria un "no lee como slideshow" sin haberlo medido).
        print("RESULTADO:", "SIN MEDIR — " + "/".join(sin_medir)
              + ": la pieza NO esta verificada (ver references/ritmo.md)")
        sys.exit(2)
    print("RESULTADO:", "PASS — no lee como slideshow")
    sys.exit(0)


if __name__ == "__main__":
    main()
