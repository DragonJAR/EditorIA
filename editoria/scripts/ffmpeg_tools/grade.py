#!/usr/bin/env python3
"""Aplica el grade de marca a un footage: el "pegamento" de color que unifica
ambos lados de un corte (ver references/modos-produccion.md: "Color como pegamento").

Marca-blanca: este modulo define SOLO la paleta base del grade (neutra,
sutil y determinista). La tinta de marca se aplica desde el brand pack que
recibe el script que llama (ver aplicar_brand en render_plan.py o
load_brand en _comun). Ningún pack se asume si no se pide.

El grade es sutil: negros con cuerpo, contraste suave, calidez leve en
sombras. La misma receta siempre da el mismo look, asi el footage y la
animacion de marca cortan sin salto. No es un look agresivo de cine.

--auto corrige la TOMA antes del grade (references/tecnicas-video.md,
"Auto-grade por toma"): mide cuadros de la toma y deja balance de blancos
(lo claro y poco saturado queda gris), niveles (el velo lavado baja a
negro) y exposicion; la piel conserva la luz y el color con que se grabo.
La correccion se escribe como LUT (<salida>_auto.cube) y el grade de marca
va encima: cada toma con su LUT, todas con el mismo look.

Ejemplos:
  python3 grade.py toma.mp4 -o toma_grade.mp4
  python3 grade.py toma.mp4 --intensidad 0.4 -o toma_grade.mp4
  python3 grade.py toma.mp4 --sin-vineta -o toma_grade.mp4
  python3 grade.py hdr_iphone.mov --to-sdr -o toma_sdr.mp4
  python3 grade.py toma.mp4 --auto -o toma_grade.mp4
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _comun import (STATE, add_common, apply_common, asegurar_padre, decoder_video_args, default_output,
                    die, emit, escape_filter_path, info, probe, require_tool, run, verify_output,
                    ffmpeg_base, video_args)

# --auto. Niveles de salida y luminancia media objetivo (RGB 0-1).
NEGRO, BLANCO, MEDIA = 0.035, 0.96, 0.535
GAMMA_MIN, GAMMA_MAX = 0.85, 1.22     # la cara es un medio tono: no se oscurece de mas
LUMA = (0.2126, 0.7152, 0.0722)       # BT.709
PROTECCION_PIEL = 0.9
LADO_LUT = 33


def filtro_tosdr():
    # HDR (PQ/HLG/BT.2020) -> SDR BT.709. Sin esto, gradear un HDR por el
    # path SDR aplana los colores: el tonemap es obligatorio, no opcional.
    return ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
            "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:range=tv,format=yuv420p")


def filtro_grade(intensidad, vineta, hdr=False):
    k = max(0.0, min(1.0, intensidad))
    contraste = 1.0 + 0.10 * k
    saturacion = 1.0 + 0.12 * k
    brillo = -0.02 * k
    # calidez leve en sombras/medios (tinta de marca, sutil)
    rs, gs, bs = 0.08 * k, -0.02 * k, -0.05 * k
    rm, gm, bm = 0.03 * k, 0.0, -0.02 * k
    vf = (f"eq=contrast={contraste:.3f}:saturation={saturacion:.3f}:brightness={brillo:.3f},"
          f"colorbalance=rs={rs:.3f}:gs={gs:.3f}:bs={bs:.3f}:"
          f"rm={rm:.3f}:gm={gm:.3f}:bm={bm:.3f}")
    if vineta:
        vf += ",vignette=PI/5"
    # HDR se gradea en 10-bit con sus etiquetas de color intactas (video_args
    # lo saca como HEVC Main10); jamas se aplana a 8-bit sin tonemap.
    return vf + (",format=yuv420p10le" if hdr else ",format=yuv420p")


def muestrear(path, duracion, n=8, ancho=320, vf_previo=""):
    """`n` cuadros repartidos en la toma, reducidos a `ancho`, como pixeles
    RGB 0-1 (array N x 3). `vf_previo` (con coma final) va antes: el tonemap
    de --to-sdr, para medir lo mismo que se gradea."""
    import numpy as np
    fps = n / max(duracion or 1.0, 0.1)
    proc = subprocess.run([require_tool("ffmpeg"), "-v", "error", "-nostdin",
                           *decoder_video_args(path), "-i", path, "-vf",
                           f"fps={fps:.6f},{vf_previo}scale={ancho}:-2,format=rgb24",
                           "-frames:v", str(n), "-f", "rawvideo", "-"], capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        die(f"no se pudieron leer cuadros de {path}:\n{proc.stderr.decode(errors='replace')[-800:]}",
            kind="ffmpeg")
    return np.frombuffer(proc.stdout, np.uint8).reshape(-1, 3) / 255.0


def _niveles(luma, c):
    import numpy as np
    return np.clip((luma - c["negro"]) / (c["blanco"] - c["negro"]), 0, 1) * (BLANCO - NEGRO) + NEGRO


def medir_correccion(px):
    """Correccion de la toma a partir de sus pixeles (N x 3, RGB 0-1).

    Balance de blancos: los pixeles claros y poco saturados (pared, techo,
    papel) deben ser grises -> ganancia por canal; si son menos del 0.2 %
    no hay referencia y no se toca. Niveles: el 1 % mas oscuro va a NEGRO y
    el 99.5 % mas claro a BLANCO. Exposicion: gamma para que la luminancia
    media quede en MEDIA, acotada a [GAMMA_MIN, GAMMA_MAX]."""
    import numpy as np
    px = np.asarray(px, dtype=float)
    luma = px @ LUMA
    mx = px.max(1)
    sat = (mx - px.min(1)) / np.maximum(mx, 1e-6)
    neutros = px[(luma > 0.62) & (luma < 0.93) & (sat < 0.12)]
    ganancia = np.ones(3)
    if len(neutros) >= 0.002 * len(px):
        gris = neutros.mean(0)
        ganancia = np.clip(gris.mean() / np.maximum(gris, 1e-6), 0.7, 1.4)
    luma = np.clip(px * ganancia, 0, 1) @ LUMA
    negro, blanco = (float(v) for v in np.percentile(luma, [1, 99.5]))
    if blanco - negro < 0.05:     # cuadro plano: no hay rango que estirar
        negro, blanco = 0.0, 1.0
    c = {"ganancia": [float(g) for g in ganancia], "negro": negro, "blanco": blanco,
         "neutros": round(len(neutros) / max(len(px), 1), 4)}
    media = float(_niveles(luma, c).mean())
    gamma = np.log(MEDIA) / np.log(min(max(media, 1e-3), 0.999))
    c["gamma"] = float(np.clip(gamma, GAMMA_MIN, GAMMA_MAX))
    return c


def _tono_sat_valor(rgb):
    """HSV en numpy: tono en grados 0-360, saturacion y valor 0-1."""
    import numpy as np
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = np.maximum(mx - mn, 1e-9)
    tono = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return np.where(mx == mn, 0.0, tono), (mx - mn) / np.maximum(mx, 1e-6), mx


def mascara_piel(rgb):
    """Peso 0-1 de "esto es piel": tono 0-60 grados, saturacion media, ni
    negro ni quemado, con bordes suaves (sin saltos en la LUT)."""
    import numpy as np
    tono, sat, val = _tono_sat_valor(np.clip(rgb, 0, 1))
    rampa = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1)  # noqa: E731
    return (rampa(tono, 0, 8) * (1 - rampa(tono, 45, 60)) * rampa(sat, 0.12, 0.22)
            * (1 - rampa(sat, 0.7, 0.85)) * rampa(val, 0.15, 0.28) * (1 - rampa(val, 0.93, 0.99)))


def corregir(rgb, c):
    """Aplica la correccion `c` (de medir_correccion) a pixeles RGB 0-1:
    balance de blancos, niveles y gamma sobre la luminancia (conserva el
    tono). La piel conserva su luz y su color tal como se grabo."""
    import numpy as np
    rgb = np.clip(np.asarray(rgb, dtype=float), 0, 1)
    x = np.clip(rgb * np.asarray(c["ganancia"]), 0, 1)
    luma = x @ LUMA
    nueva = _niveles(luma, c) ** c["gamma"]
    x = np.clip(x * (nueva / np.maximum(luma, 1e-6))[..., None], 0, 1)
    w = (PROTECCION_PIEL * mascara_piel(rgb))[..., None]
    return x * (1 - w) + rgb * w


def medir_piel(px, c):
    """Cuanto cambia la piel con la correccion: luz (luminancia x100) y
    tono (grados), promediados con el peso de la mascara. None si la toma
    no tiene piel (menos del 1 % de los pixeles)."""
    import numpy as np
    px = np.asarray(px, dtype=float)
    w = mascara_piel(px)
    if w.sum() < 0.01 * len(px):
        return None
    despues = corregir(px, c)
    prom = lambda v: float((v * w).sum() / w.sum())  # noqa: E731
    h0 = _tono_sat_valor(px)[0]
    h1 = _tono_sat_valor(despues)[0]
    delta_tono = (h1 - h0 + 180.0) % 360.0 - 180.0
    return {"luz": round(prom(despues @ LUMA) * 100 - prom(px @ LUMA) * 100, 2),
            "tono": round(prom(delta_tono), 2)}


def escribir_cube(c, ruta, lado=LADO_LUT):
    """LUT 3D (.cube, R varia mas rapido) con la correccion `c`."""
    import numpy as np
    asegurar_padre(ruta)
    g = np.linspace(0, 1, lado)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    out = corregir(np.stack([r, gg, b], -1).reshape(-1, 3), c)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(f'TITLE "EditorIA grade --auto"\nLUT_3D_SIZE {lado}\n')
        fh.writelines(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n" for v in out)
    return ruta


def filtro_auto(path, meta, cube, vf_previo=""):
    """Mide la toma, escribe su LUT en `cube` y devuelve (filtro lut3d, informe)."""
    filtro = f"lut3d=file={escape_filter_path(cube)}:interp=tetrahedral,"
    if STATE.dry_run:    # medir es leer cuadros: en --dry-run no se escribe la LUT
        return filtro, None
    try:
        import numpy  # noqa: F401
    except ImportError:
        die("--auto necesita numpy: pip install numpy", kind="missing_tool")
    px = muestrear(path, meta.get("duration"), vf_previo=vf_previo)
    c = medir_correccion(px)
    escribir_cube(c, cube)
    c["piel"] = medir_piel(px, c)
    g = c["ganancia"]
    info(f"--auto: ganancias RGB {g[0]:.3f}/{g[1]:.3f}/{g[2]:.3f} (neutros {c['neutros']:.1%}), "
         f"niveles {c['negro']:.3f}-{c['blanco']:.3f}, gamma {c['gamma']:.2f}")
    if c["piel"]:
        info(f"--auto: piel protegida, cambia luz {c['piel']['luz']:+.1f} y tono {c['piel']['tono']:+.1f} grados")
    return filtro, c


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="video a gradear")
    ap.add_argument("-o", "--output", help="video de salida (default: <input>_grade.mp4)")
    ap.add_argument("--intensidad", type=float, default=0.6,
                    help="fuerza del grade 0.0-1.0 (default 0.6)")
    ap.add_argument("--sin-vineta", action="store_true",
                    help="desactiva la vineta sutil")
    ap.add_argument("--to-sdr", action="store_true",
                    help="si el input es HDR, lo convierte a SDR BT.709 (tonemap) "
                         "antes de gradear; sin esto el HDR se conserva en 10-bit")
    ap.add_argument("--auto", action="store_true",
                    help="corrige la toma antes del grade: balance de blancos, niveles y "
                         "exposicion medidos en sus cuadros, con la piel protegida; deja la "
                         "LUT en <salida>_auto.cube (una toma por llamada)")
    ap.add_argument("--crf", type=int, default=18, help="CRF de salida (default 18)")
    add_common(ap)
    args = ap.parse_args()
    apply_common(args)

    if not os.path.isfile(args.input):
        die(f"no existe el archivo: {args.input}")
    if not (0.0 <= args.intensidad <= 1.0):
        die("--intensidad debe estar entre 0.0 y 1.0")

    meta = probe(args.input)
    if not meta.get("video"):
        die("el input no tiene stream de video")

    output = args.output or default_output(args.input, "_grade")
    if not STATE.dry_run:
        asegurar_padre(output)
    hdr = bool(meta["video"].get("hdr"))
    vf = ""
    if args.to_sdr:
        if hdr:
            vf = filtro_tosdr() + ","
            info("HDR detectado: tonemap a SDR BT.709 antes del grade")
            hdr = False
        else:
            info("el input no es HDR; --to-sdr no cambia nada")
    auto = None
    if args.auto:
        if hdr:
            die("--auto mide en SDR: el input es HDR, agrega --to-sdr", kind="input")
        cube = default_output(output, "auto", ext="cube")
        lut, auto = filtro_auto(args.input, meta, cube, vf_previo=vf)
        vf += lut
    vf += filtro_grade(args.intensidad, not args.sin_vineta, hdr=hdr)
    cmd = ffmpeg_base() + ["-i", args.input, "-vf", vf, "-map", "0:v"]
    if meta.get("audio"):
        cmd += ["-map", "0:a", "-c:a", "copy"]
    else:
        cmd += ["-an"]
    # si se hizo tonemap, el output es SDR aunque el input fuera HDR
    out_meta = {"video": dict(meta["video"], hdr=hdr)}
    cmd += video_args(out_meta, crf=args.crf) + [output]
    run(cmd)
    verify_output(output)
    modo = "SDR (tonemap)" if (args.to_sdr and meta["video"].get("hdr")) else ("HDR 10-bit" if hdr else "SDR")
    info(f"OK {output} (grade marca, intensidad {args.intensidad}, {modo})")
    emit(output, intensidad=args.intensidad, hdr=hdr,
         sdr=bool(args.to_sdr and meta["video"].get("hdr")), auto=auto)


if __name__ == "__main__":
    main()
