#!/usr/bin/env python3
"""Normalizacion de sonoridad EBU R128 en dos pasadas (ffmpeg loudnorm).

Pasada 1: mide sonoridad integrada, true peak, LRA y umbral. Pasada 2:
aplica loudnorm en modo lineal con esas mediciones, asi el resultado llega
al objetivo sin el "bombeo" del modo de una sola pasada. Si la medicion no
deja a loudnorm quedarse lineal (voz con picos: la ganancia pasaria el
techo), la pasada 2 es ganancia lineal + un limitador sobremuestreado que
solo toca los picos. El video se copia sin re-encodear.

Objetivos comunes: -14 LUFS (YouTube/Spotify), -16 (Apple Podcasts),
-23 (broadcast EBU).

Ejemplos:
  python3 loudness.py video.mp4
  python3 loudness.py podcast.wav -I -16 --tp -1.5 -o podcast_norm.wav
  python3 loudness.py video.mp4 --measure-only
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _comun import (STATE, add_common, apply_common, emit, AUDIO_CODECS,
                    audio_codec_for, default_output, die, ffmpeg_base, info,
                    probe, require_tool, run)


def measure(path, I, tp, lra):
    """Mide la sonoridad con loudnorm; devuelve el dict JSON de ffmpeg."""
    if STATE.dry_run:
        return {"input_i": "-20.0", "input_tp": "-3.0", "input_lra": "8.0",
                "input_thresh": "-30.0", "target_offset": "0.0", "silent": False}
    ffmpeg = require_tool("ffmpeg")
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-i", path, "-vn", "-af",
           f"loudnorm=I={I}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-"]
    proc = run(cmd, check=False)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if proc.returncode != 0 or not m:
        die(f"la medicion de sonoridad fallo:\n{proc.stderr.strip()[-1500:]}")
    data = json.loads(m.group(0))
    for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        if data.get(k) in (None, "-inf", "inf", "nan"):
            data["silent"] = True
            return data
    data["silent"] = False
    return data


def medicion_incompleta(stats):
    """True si loudnorm devolvio los sentinels de medicion incompleta.

    En af_loudnorm.c una medicion fallida llega como I=0, TP=99, thresh=-70
    (LRA suele ir a 0). No es lo mismo que un tono real con LRA 0: ahi I y TP
    son valores utiles y el path de limitador puede corregir. Con los
    sentinels, `lufs - input_i` seria -14 dB de basura."""
    try:
        i = float(stats["input_i"])
        pico = float(stats["input_tp"])
        umbral = float(stats["input_thresh"])
    except (KeyError, TypeError, ValueError):
        return True
    return pico == 99.0 or umbral == -70.0 or i == 0.0


def loudnorm_lineal(stats, lufs, tp, lra):
    """True si loudnorm se queda en modo lineal con esta medicion.

    Es la regla de ffmpeg (libavfilter/af_loudnorm.c): con linear=true,
    loudnorm se cambia SOLO a modo dinamico, sin error, si la medicion esta
    incompleta (LRA 0, umbral -70, TP 99, I 0) o si la ganancia llevaria el
    pico sobre el techo o el LRA pasa el objetivo. En dinamico la voz queda
    corta y con el rango apretado (medido en 8 tomas reales de voz: entre
    -15.0 y -16.0 LUFS con objetivo -14)."""
    if medicion_incompleta(stats):
        return False
    i, pico, rango, umbral = (float(stats[k]) for k in
                              ("input_i", "input_tp", "input_lra", "input_thresh"))
    if rango == 0:
        return False
    return pico + (lufs - i) <= tp and rango <= lra


def _normalizar_una(entrada, salida, lufs, tp, lra, bitrate, sample_rate, stats, duracion,
                    ganancia=None):
    """Una pasada de normalización (la medición de la entrada se reutiliza).
    Con `ganancia` (dB) no usa loudnorm: ganancia lineal + limitador con el
    techo en `tp`, sobremuestreado x4 para que limite el pico verdadero."""
    meta = probe(entrada)
    if not meta.get("audio"):
        die(f"{entrada} no tiene pista de audio", kind="input")
    stats = stats or measure(entrada, lufs, tp, lra)
    sr = sample_rate or meta["audio"].get("sample_rate") or 48000
    if ganancia is None:
        af = (f"loudnorm=I={lufs}:TP={tp}:LRA={lra}"
              f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:measured_LRA={stats['input_lra']}"
              f":measured_thresh={stats['input_thresh']}:offset={stats['target_offset']}:linear=true:print_format=summary")
    else:
        # alimiter admite limit desde 0.0625 (-24 dBFS). Sin `latency` (es de
        # ffmpeg 5.1+ y el minimo es 4.4): el audio se corre 1 ms, el ataque.
        limite = max(0.0625, 10 ** (tp / 20))
        af = (f"volume={ganancia:.2f}dB,aresample={int(sr) * 4},alimiter=limit={limite:.4f}"
              f":attack=1:release=40:level=false,aresample={sr}")
    if duracion:
        af += f",atrim=0:{duracion:.3f}"
    ext = os.path.splitext(salida)[1].lower()
    cmd = ffmpeg_base() + ["-i", entrada, "-af", af, "-ar", str(sr)]
    if duracion:
        cmd += ["-t", f"{duracion:.3f}"]
    if ext in AUDIO_CODECS or not meta.get("video"):
        cmd += ["-vn"] + audio_codec_for(salida, bitrate)
    else:
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", bitrate]
    cmd.append(salida)
    run(cmd)
    return measure(salida, lufs, tp, lra)


def normalizar(entrada, salida, lufs=-14.0, tp=-1.5, lra=11.0, bitrate="192k", sample_rate=None, stats=None,
               duracion=None, tp_max=None, reintentos=4):
    """Normaliza en dos pasadas (mide → loudnorm lineal) de `entrada` a `salida`;
    el video se copia intacto. `duracion` recorta el audio a ese largo
    (loudnorm + AAC agregan ~0.1 s: el audio no debe pasar al video).
    Devuelve la medición del resultado. Una sola implementación para la CLI,
    render_plan (música del entregable) y mezclar_audio (la mezcla final).

    TECHO VERIFICADO: el AAC suma sobrepico DESPUÉS de loudnorm (medido: con
    -14 LUFS y techo -1.5, el entregable salía a -0.8 dBTP y la entrega de
    Reels, techo -1.0, lo rechazaba). Si el resultado pasa `tp_max` (por
    defecto `tp` + 0.5), se repite con el techo bajado lo que se pasó, hasta
    `reintentos` veces.

    MODO LINEAL VERIFICADO: si la medición no deja a loudnorm quedarse
    lineal (`loudnorm_lineal`), loudnorm se cambiaría solo a dinámico y la
    voz quedaría 1-2 LU corta (8 de 8 tomas reales de voz: ninguna lineal). En
    ese caso usa ganancia lineal + limitador y corrige en lazo cerrado: el
    techo baja lo que el resultado se pasó y la ganancia sube lo que le
    faltó (hasta 3 dB por vuelta). El limitador deja el pico en el techo a
    192 kHz, pero bajar a 48 kHz y el AAC le suman ~1 dB con chasquidos
    agudos: con 2 reintentos el lazo no llegaba, con 4 sí."""
    tp_max = (tp + 0.5) if tp_max is None else tp_max
    stats = stats or measure(entrada, lufs, tp, lra)
    if stats.get("silent") and not STATE.dry_run:
        # en silencio no hay nada que normalizar (loudnorm con -inf falla)
        import shutil
        shutil.copyfile(entrada, salida)
        return stats
    if not STATE.dry_run and medicion_incompleta(stats):
        die("la medicion de sonoridad esta incompleta (I/TP/umbral sentinel de "
            "loudnorm); no se aplica ganancia. Revisa que el audio tenga senal "
            "medible o pasa --measure-only para inspeccionar.", kind="input")
    ganancia = None
    reintentos = max(0, int(reintentos))
    for intento in range(reintentos + 1):
        # en --dry-run la medicion es inventada: no decide nada
        if ganancia is None and not STATE.dry_run and not loudnorm_lineal(stats, lufs, tp, lra):
            ganancia = lufs - float(stats["input_i"])
            info(f"loudnorm no puede quedarse lineal (pico {float(stats['input_tp']):.1f} dBTP, "
                 f"LRA {float(stats['input_lra']):.1f} LU): ganancia {ganancia:+.1f} dB + limitador")
        res = _normalizar_una(entrada, salida, lufs, tp, lra, bitrate, sample_rate, stats,
                              duracion, ganancia)
        if STATE.dry_run or res.get("silent"):
            break
        exceso = float(res["input_tp"]) - tp_max
        falta = lufs - float(res["input_i"])
        if exceso <= 0 and (ganancia is None or abs(falta) <= 0.5):
            break
        if intento == reintentos:
            info(f"tras {reintentos} reintentos el resultado queda a {float(res['input_i']):.1f} LUFS "
                 f"y {float(res['input_tp']):.1f} dBTP (objetivo {lufs}, techo {tp_max})")
            break
        if exceso > 0:
            # loudnorm solo admite TP en [-9, 0]: por debajo, el filtro falla
            tp = max(-9.0, round(tp - exceso - 0.3, 2))
            info(f"true peak {float(res['input_tp']):.1f} dBTP sobre el techo {tp_max}: "
                 f"repito con TP {tp}")
        if ganancia is not None:
            ganancia += max(-3.0, min(3.0, falta))
    return res


def normalizar_para(entrada, salida, plataforma="reels", duracion=None, bitrate="192k"):
    """Normaliza al objetivo de la PLATAFORMA (tabla canónica _delivery:
    LUFS integrado y techo de true peak). Apunta 0.5 dB por debajo del techo
    y lo verifica (`normalizar`)."""
    try:
        from ._delivery import spec_of
    except ImportError:
        from _delivery import spec_of
    sp = spec_of(plataforma)
    techo = float(sp.get("tp", -1.0))
    return normalizar(entrada, salida, lufs=float(sp.get("lufs", -14)), tp=techo - 0.5,
                      bitrate=bitrate, duracion=duracion, tp_max=techo)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="video/audio a normalizar")
    ap.add_argument("-o", "--output", help="archivo de salida (default: <nombre>_loudnorm.<ext>)")
    ap.add_argument("-I", "--lufs", type=float, default=-14.0,
                    help="objetivo de sonoridad integrada en LUFS (default -14)")
    ap.add_argument("--tp", type=float, default=-1.5,
                    help="techo de true peak en dBTP (default -1.5; recomendado para prevenir sobrepicos AAC)")
    ap.add_argument("--lra", type=float, default=11.0,
                    help="objetivo de rango de sonoridad en LU (default 11)")
    ap.add_argument("--measure-only", action="store_true",
                    help="muestra las estadisticas medidas en JSON y sale")
    ap.add_argument("--force", action="store_true",
                    help="normaliza aunque el input parezca ambiente/silencio")
    ap.add_argument("--audio-bitrate", default="192k",
                    help="bitrate AAC cuando el contenedor es video (default 192k)")
    ap.add_argument("--sample-rate", type=int,
                    help="sample rate de salida (default: la del input)")
    add_common(ap)
    args = ap.parse_args()
    apply_common(args)

    meta = probe(args.input)
    if not meta.get("audio"):
        die("el input no tiene stream de audio")

    stats = measure(args.input, args.lufs, args.tp, args.lra)
    if stats.get("silent"):
        info("el audio esta en silencio (sonoridad integrada -inf); no hay nada que normalizar")
        if args.measure_only:
            print(json.dumps({"silent": True, "input_i": "-inf"}, indent=2))
            return 0
        die("el audio del input esta en silencio; la normalizacion no tiene sentido")
    if medicion_incompleta(stats):
        if args.measure_only:
            print(json.dumps({**{k: stats[k] for k in
                                 ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")},
                              "incomplete": True}, indent=2))
            return 0
        die("la medicion de sonoridad esta incompleta (sentinels de loudnorm); "
            "no hay senal medible para normalizar", kind="input")
    info(f"medido: {float(stats['input_i']):.1f} LUFS, TP {float(stats['input_tp']):.1f} dBTP, "
         f"LRA {float(stats['input_lra']):.1f} LU")
    # Ambiente, no voz: subir 25 dB un room tone solo sube el ruido.
    # Se deja el nivel como esta salvo --force explicito.
    if float(stats["input_i"]) < -40.0 and not args.force:
        die("el input mide menos de -40 LUFS: parece ambiente/ruido de fondo, no voz. "
            "Normalizarlo al target solo subiria el ruido. Si es intencional, usa --force.",
            kind="input")
    if args.measure_only:
        print(json.dumps({k: stats[k] for k in
                          ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}, indent=2))
        return 0

    output = args.output or default_output(args.input, "loudnorm")
    after = normalizar(args.input, output, args.lufs, args.tp, args.lra,
                       args.audio_bitrate, args.sample_rate, stats=stats)
    if not after.get("silent"):
        info(f"resultado: {float(after['input_i']):.1f} LUFS, "
             f"TP {float(after['input_tp']):.1f} dBTP (objetivo {args.lufs} LUFS)")
    info(f"escribi {output}")
    if args.json:
        emit(output, result={k: after[k] for k in
                             ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset", "silent")})
    else:
        print(f"OK {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
