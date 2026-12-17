#!/usr/bin/env python3
"""Convierte un video horizontal a vertical 1080x1920 (o el formato que se pida).

Tres modos (receta de quick-cut en references/modos-rapidos.md):
  crop   : recorte central al formato objetivo (default; pierde los bordes)
  blur   : el video escalado y difuminado detras, el original nitido al frente
           (pillarbox vivo; no se pierde nada del cuadro)
  cara   : el recorte sigue la cara como un operador. YuNet (OpenCV, modelo
           MIT) la busca 10 veces por segundo y la camara sale de una
           trayectoria L1 (Grundmann, Kwatra y Essa 2011, "Auto-directed video
           stabilization with robust L1 optimal camera paths", la del
           estabilizador de YouTube): quieta mientras la cara se mece dentro de
           una tolerancia, paneos rectos con arranque y frenada suaves cuando
           cambia de lugar. Seguir cada cuadro "vibra". Recorte con decimales
           (Lanczos), sin el salto de pixel entero. Sin cara: recorte central.
           Capacidad declarable: OpenCV + scipy (references/capacidades.md).

Ejemplos:
  python3 verticalizar.py charla.mp4 -o charla_v.mp4
  python3 verticalizar.py charla.mp4 --modo blur -o charla_v.mp4
  python3 verticalizar.py charla.mp4 --formato 1080x1920 --crop-y 0.3 -o v.mp4
  python3 verticalizar.py charla.mp4 --modo cara -o charla_v.mp4
"""
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _comun import (STATE, VF_RGB_A_BT709, add_common, apply_common, default_output, die, emit,
                    info, probe, require_tool, run, verify_output, ffmpeg_base, video_args, aac_args)

# --modo cara
MODELO = "face_detection_yunet_2023mar.onnx"      # OpenCV Zoo, MIT
MODELO_URL = ("https://github.com/opencv/opencv_zoo/raw/f12e12798e8314f7c074a6656816c048dcc95b7a/"
              "models/face_detection_yunet/" + MODELO)
MODELO_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
MUESTRAS_HZ = 10          # detecciones por segundo
ANCHO_DETECCION = 640
CARA_Y = 1 / 3            # ojos en el tercio superior (face-safe framing, checklist-qa.md)
TOLERANCIA = 0.08         # cuanto se aleja la cara del centro antes de mover la camara (x ancho de ventana)
PESOS_L1 = (1, 10, 100)   # velocidad, aceleracion y tiron de la camara
INSTALAR = "pip install opencv-python-headless scipy"


def ventana(W, H, tw, th):
    """El recorte mas grande con la proporcion tw:th dentro de W x H."""
    if W / H > tw / th:
        return H * tw / th, float(H)
    return float(W), W * th / tw


def dims_display(meta):
    """Ancho x alto como se VE (Display Matrix / rotate), no el coded size."""
    v = meta.get("video") or {}
    w, h = v.get("width") or 0, v.get("height") or 0
    if abs(v.get("rotation") or 0) in (90, 270):
        return h, w
    return w, h


def ruta_modelo():
    return os.path.join(os.path.expanduser("~/.cache/editoria/modelos"), MODELO)


def _modelo():
    """El modelo YuNet: de la cache o descargado (232 KB, hash verificado).

    El temporal es unico por proceso (NamedTemporaryFile en el mismo dir) para
    que dos descargas concurrentes no compartan `<ruta>.part` ni se borren
    el archivo a medias (AUD-05 B-05)."""
    ruta = ruta_modelo()
    if os.path.isfile(ruta):
        return ruta
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    info(f"descargo el detector de caras YuNet (MIT) a {ruta}")
    try:
        datos = urllib.request.urlopen(MODELO_URL, timeout=60).read()
    except OSError as ex:
        die(f"no pude descargar YuNet ({ex}); bajalo a mano de {MODELO_URL} y dejalo en {ruta}",
            kind="input")
    if hashlib.sha256(datos).hexdigest() != MODELO_SHA256:
        die(f"el modelo descargado no es el esperado (sha256); bajalo a mano de {MODELO_URL} "
            f"y dejalo en {ruta}", kind="input")
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
                dir=os.path.dirname(ruta), prefix=MODELO + ".", suffix=".part",
                delete=False) as fh:
            tmp_path = fh.name
            fh.write(datos)
        os.replace(tmp_path, ruta)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return ruta


def _cuadros(path, ancho, alto, fps, vf_previo=""):
    """Cuadros BGR (uint8 alto x ancho x 3) del video, uno por uno, por ffmpeg.

    Fail-loud como grade.muestrear: si ffmpeg falla o no entrega frames, die
    (no se interpreta como «sin cara» ni se deja un mp4 vacio de 262 B)."""
    import numpy as np
    proc = subprocess.Popen(
        [require_tool("ffmpeg"), "-v", "error", "-nostdin", "-i", path, "-vf",
         f"{vf_previo}fps={fps},scale={ancho}:{alto},format=bgr24",
         "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    n = ancho * alto * 3
    contados = 0
    err = b""
    try:
        while True:
            raw = proc.stdout.read(n)
            if len(raw) < n:
                break
            contados += 1
            yield np.frombuffer(raw, np.uint8).reshape(alto, ancho, 3)
    finally:
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            err = proc.stderr.read() or b""
            proc.stderr.close()
        proc.wait()
    # 0 frames = fallo real (input malo / filtro invalido). Si ya hubo frames y
    # el consumidor cerro el generador, ffmpeg puede salir !=0 por SIGPIPE: OK.
    if contados == 0:
        tail = err.decode(errors="replace")[-800:].strip()
        die(f"no se pudieron leer cuadros de {path}"
            + (f":\n{tail}" if tail else " (0 frames)"), kind="ffmpeg")


def detectar(path, W, H, vf_previo=""):
    """Ojos de la cara mas grande, MUESTRAS_HZ veces por segundo: (t, x, y) en
    pixeles de la fuente; NaN donde no hay cara."""
    import cv2
    import numpy as np
    a = ANCHO_DETECCION
    b = int(round(H * a / W / 2)) * 2
    det = cv2.FaceDetectorYN.create(_modelo(), "", (a, b), 0.6)
    ojos = []
    for f in _cuadros(path, a, b, MUESTRAS_HZ, vf_previo):
        _, caras = det.detect(f)
        if caras is None or not len(caras):
            ojos.append((np.nan, np.nan))
            continue
        c = max(caras, key=lambda c: c[2] * c[3])       # la mas grande: quien habla a camara
        ojos.append(((c[4] + c[6]) / 2 * W / a, (c[5] + c[7]) / 2 * H / b))
    ojos = np.array(ojos, float).reshape(-1, 2)
    return np.arange(len(ojos)) / MUESTRAS_HZ, ojos[:, 0], ojos[:, 1]


def camino_l1(objetivo, tol, bajo, alto, pesos=PESOS_L1):
    """min sum w_k |D_k p| (k = 1, 2, 3) con |p - objetivo| <= tol y bajo <= p <= alto.
    Programacion lineal (HiGHS): el optimo L1 es ralo, tramos quietos y paneos
    rectos en vez de ir detras de cada vaiven."""
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import csr_matrix, eye, hstack, vstack
    objetivo = np.asarray(objetivo, float)
    n = len(objetivo)
    lo = np.minimum(np.maximum(objetivo - tol, bajo), alto)
    hi = np.maximum(np.minimum(objetivo + tol, alto), lo)
    if n < 4:
        return np.clip(objetivo, lo, hi)
    difs = []
    for k in (1, 2, 3):
        d = eye(n, format="csr")
        for _ in range(k):
            d = (d[1:] - d[:-1]).tocsr()
        difs.append(d)
    m = [d.shape[0] for d in difs]
    c = np.concatenate([np.zeros(n)] + [np.full(mk, w) for mk, w in zip(m, pesos)])
    filas = []
    for k, d in enumerate(difs):
        e = [csr_matrix((m[k], mj)) for mj in m]
        e[k] = -eye(m[k], format="csr")
        filas += [hstack([d] + e), hstack([-d] + e)]         # |D_k p| <= e_k
    r = linprog(c, A_ub=vstack(filas).tocsr(), b_ub=np.zeros(2 * sum(m)),
                bounds=list(zip(lo, hi)) + [(0, None)] * sum(m), method="highs")
    if r.status != 0:
        die(f"la trayectoria de camara no tiene solucion: {r.message}")
    return r.x[:n]


def seguir(t, ojos_x, ojos_y, W, H, ww, wh, t_cuadros):
    """Esquina superior izquierda del recorte (x0, y0) por cuadro de salida."""
    import numpy as np
    from scipy.ndimage import gaussian_filter1d, median_filter
    con_cara = int(np.sum(~np.isnan(ojos_x)))
    if con_cara == 0:
        n = len(t_cuadros)
        return np.full(n, (W - ww) / 2), np.full(n, (H - wh) / 2), {"con_cara": 0}

    def rellenar(v):
        ok = ~np.isnan(v)
        return median_filter(np.interp(t, t[ok], v[ok]), 5, mode="nearest")   # quita brincos del detector
    cx = camino_l1(rellenar(ojos_x), TOLERANCIA * ww, ww / 2, W - ww / 2)
    cy = camino_l1(rellenar(ojos_y) + (0.5 - CARA_Y) * wh, TOLERANCIA * ww, wh / 2, H - wh / 2)
    # a la cadencia de salida, con las esquinas del camino redondeadas
    fps = 1 / max(float(np.median(np.diff(t_cuadros))), 1e-6) if len(t_cuadros) > 1 else 30.0
    suave = lambda p, lo, hi: np.clip(gaussian_filter1d(np.interp(t_cuadros, t, p), 0.13 * fps,  # noqa: E731
                                                        mode="nearest"), lo, hi)
    cx, cy = suave(cx, ww / 2, W - ww / 2), suave(cy, wh / 2, H - wh / 2)
    quieta = float(np.mean(np.abs(np.diff(cx)) + np.abs(np.diff(cy)) < 0.05)) if len(cx) > 1 else 1.0
    return cx - ww / 2, cy - wh / 2, {"con_cara": con_cara, "camara_quieta": round(quieta, 3)}


def reencuadrar_cara(entrada, salida, meta, tw, th, crf):
    """--modo cara: detecta, planea la camara y recorta cuadro por cuadro."""
    try:
        import cv2
        import numpy as np
        import scipy  # noqa: F401
    except ImportError:
        die(f"--modo cara necesita OpenCV y scipy: {INSTALAR} "
            "(mientras tanto: --modo crop con --crop-y)", kind="input")
    W, H = dims_display(meta)                        # ffmpeg ya gira los cuadros al decodificar
    vf_previo, out_meta = "", meta
    if meta["video"].get("hdr"):
        from grade import filtro_tosdr               # una sola receta de tonemap
        vf_previo = filtro_tosdr() + ","
        out_meta = dict(meta, video=dict(meta["video"], hdr=False))
        info("HDR detectado: tonemap a SDR BT.709 (los cuadros se recortan en 8 bits)")
    ww, wh = ventana(W, H, tw, th)
    fps = meta["video"].get("fps") or 30.0
    dur = meta.get("duration") or 0.0
    t_cuadros = np.arange(int(round(dur * fps))) / fps
    if STATE.dry_run:
        info(f"[dry-run] seguiria la cara con una ventana {ww:.0f}x{wh:.0f} de {W}x{H}")
        return {"con_cara": None}
    t, ox, oy = detectar(entrada, W, H, vf_previo)
    x0, y0, datos = seguir(t, ox, oy, W, H, ww, wh, t_cuadros)
    if datos["con_cara"] == 0:
        info("sin cara en la toma: recorte central")
    else:
        info(f"cara en {datos['con_cara']} de {len(t)} muestras; camara quieta en "
             f"{datos['camara_quieta']:.0%} de los cuadros")
    k = th / wh
    cmd = ffmpeg_base() + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tw}x{th}", "-r", f"{fps}",
                           "-i", "-", "-i", entrada, "-map", "0:v", "-vf", VF_RGB_A_BT709]
    cmd += (["-map", "1:a"] + aac_args()) if meta.get("audio") else ["-an"]
    cmd += video_args(out_meta, crf=crf) + ["-shortest", salida]
    STATE.commands.append(" ".join(cmd))
    info("$ " + " ".join(cmd))
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i, f in zip(range(len(x0)), _cuadros(entrada, W, H, fps, vf_previo)):
            m = np.float32([[k, 0, -x0[i] * k], [0, k, -y0[i] * k]])
            enc.stdin.write(cv2.warpAffine(f, m, (tw, th), flags=cv2.INTER_LANCZOS4,
                                           borderMode=cv2.BORDER_REFLECT).tobytes())
    except BrokenPipeError:
        pass                                         # el codificador ya cerro: lo dice su codigo
    finally:
        enc.stdin.close()
        enc.wait()
    if enc.returncode != 0:
        die(f"ffmpeg fallo al codificar {salida} (codigo {enc.returncode})", kind="ffmpeg")
    return datos


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="video horizontal de origen")
    ap.add_argument("-o", "--output", help="video de salida (default: <input>_v.mp4)")
    ap.add_argument("--modo", choices=["crop", "blur", "cara"], default="crop",
                    help="crop: recorte central (default); blur: fondo difuminado; cara: el "
                         "recorte sigue la cara como un operador (OpenCV + scipy)")
    ap.add_argument("--formato", default="1080x1920",
                    help="formato objetivo WxH (default 1080x1920)")
    ap.add_argument("--crop-y", type=float, default=0.5,
                    help="posicion vertical del recorte en modo crop: 0.0 arriba, "
                         "0.5 centro, 1.0 abajo (default 0.5). Util para no "
                         "decapitar al hablante")
    ap.add_argument("--crf", type=int, default=18, help="CRF de salida (default 18)")
    add_common(ap)
    args = ap.parse_args()
    apply_common(args)

    if not os.path.isfile(args.input):
        die(f"no existe el archivo: {args.input}")
    try:
        tw, th = map(int, args.formato.lower().split("x"))
    except ValueError:
        die(f"formato invalido: {args.formato!r} (se esperaba WxH)")
    if not (0.0 <= args.crop_y <= 1.0):
        die("--crop-y debe estar entre 0.0 y 1.0")

    meta = probe(args.input)
    if not meta.get("video"):
        die("el input no tiene stream de video")
    vw, vh = dims_display(meta)
    if (vw, vh) == (tw, th):
        die(f"el video ya esta en {args.formato}")

    output = args.output or default_output(args.input, "_v")
    if args.modo == "cara":
        datos = reencuadrar_cara(args.input, output, meta, tw, th, args.crf)
        if not STATE.dry_run:
            v = verify_output(output)
            vv = (v or {}).get("video") or {}
            info(f"OK {output} ({vv.get('width', '?')}x{vv.get('height', '?')})")
        emit(output, formato=args.formato, modo=args.modo, **datos)
        return
    cmd = ffmpeg_base() + ["-i", args.input]
    if args.modo == "crop":
        # scale para cubrir + crop centrado en X; crop-y desplaza la ventana vertical
        # in_w/in_h ya son display (ffmpeg aplica la Display Matrix al decodificar)
        vf = (f"scale={tw}:{th}:force_original_aspect_ratio=increase,"
              f"crop={tw}:{th}:'(in_w-{tw})/2':'(in_h-{th})*{args.crop_y}',format=yuv420p")
        cmd += ["-vf", vf, "-map", "0:v"]
        info(f"recorte central a {args.formato} (crop-y={args.crop_y})")
    else:
        # fondo: cubrir + blur + oscurecer; frente: encajar sin recortar
        fc = (f"[0:v]scale={tw}:{th}:force_original_aspect_ratio=increase,"
              f"crop={tw}:{th},gblur=sigma=40,eq=brightness=-0.25[bg];"
              f"[0:v]scale={tw}:{th}:force_original_aspect_ratio=decrease[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]")
        cmd += ["-filter_complex", fc, "-map", "[v]"]
        info(f"pillarbox vivo (blur) a {args.formato}")
    if meta.get("audio"):
        cmd += ["-map", "0:a"] + aac_args()
    else:
        cmd += ["-an"]
    cmd += video_args(meta, crf=args.crf) + [output]
    run(cmd)
    v = verify_output(output)
    vv = (v or {}).get("video") or {}
    info(f"OK {output} ({vv.get('width', '?')}x{vv.get('height', '?')})")
    emit(output, formato=args.formato, modo=args.modo)


if __name__ == "__main__":
    main()
