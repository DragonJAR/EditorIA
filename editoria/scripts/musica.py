#!/usr/bin/env python3
"""Música de fondo para EditorIA (ElevenLabs Music).
Uso:
  source ~/.secrets.env
  python3 musica.py gen -o musica.mp3 --prompt "..." --dur 30
  python3 musica.py mix -v video.mp4 -a voz.mp3 -m musica.mp3 -o final.mp4
  python3 musica.py arreglar -m musica.mp3 --grid grid.json \
      --tomar "4-12,silencio:1,12-20" --plan plan.json -o musica_pieza.wav
El mix aplica ducking (sidechain): la música baja cuando hay voz en off,
para que la cadencia respire con la narración. La key sale de
$ELEVENLABS_API_KEY (nunca en el skill ni en archivos).
`arreglar` re-arma la pista con sus propios compases (references/audio.md,
"Arreglo por compases") para que el uno caiga en los cortes de la pieza.
"""
import math, os, re, sys, json, argparse, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg_tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _comun import asegurar_padre, audio_codec_for, ffmpeg_base, leer_json, run
from beat_file import finito, finito_positivo

def _ffmpeg(resto, mensaje, borrar=()):
    """ffmpeg via require_tool/run. Si falla, borra las salidas a medias y sale."""
    r = run(ffmpeg_base() + list(resto), check=False, quiet=True)
    if r.returncode != 0:
        for ruta in borrar:
            if ruta and os.path.isfile(ruta):
                os.remove(ruta)
        cola = (r.stderr or "").strip()[:300]
        sys.exit(f"{mensaje}: {cola}" if cola else mensaje)
    return r

def gen(prompt,dur,out):
    asegurar_padre(out)
    if not finito_positivo(dur): sys.exit(f"ERROR: --dur debe ser un numero finito mayor que 0 (recibido: {dur})")
    key=os.environ.get("ELEVENLABS_API_KEY")
    if not key: sys.exit("Falta ELEVENLABS_API_KEY en el entorno. Sin clave (o sin acuerdo de pago) "
                         "no entregues la pieza sin musica: genera la cama procedural con "
                         "'musica.py cama -o cama.wav --dur <segundos>' y mezclala con mix/musiconly, "
                         "declarandola como respaldo (references/sonido.md)")
    try:
        import requests   # solo gen usa la red: mezclar no depende de requests
    except ImportError:
        sys.exit("Falta el paquete requests para la API de ElevenLabs: pip install requests "
                 "(la cama procedural 'musica.py cama' no lo necesita)")
    r=requests.post("https://api.elevenlabs.io/v1/music",
        headers={"xi-api-key":key,"Content-Type":"application/json"},
        json={"prompt":prompt,"music_length_ms":int(dur*1000),
              "model_id":"music_v1"},timeout=180)
    r.raise_for_status()
    with open(out,"wb") as fh:
        fh.write(r.content)
    print("OK",out)

def cama(dur,out,bpm=92,raiz=110.0,menor=True,vol=0.5):
    """Cama musical procedural, sin API y sin derechos: osciladores de ffmpeg.

    El respaldo cuando no hay ELEVENLABS_API_KEY ni acuerdo de pago: un pad
    de acorde (fundamental, quinta, octava y tercera) con un pulso grave al
    tempo, filtrado suave y fundidos de entrada/salida. No es una
    composicion: es la cama declarada como tal, para mezclarla con `mix`
    (ducking bajo la voz) en vez de entregar la pieza sin musica.
    Determinista: los mismos parametros dan el mismo wav.
    """
    asegurar_padre(out)
    if not finito_positivo(dur): sys.exit(f"ERROR: --dur debe ser un numero finito mayor que 0 (recibido: {dur})")
    if not finito(bpm) or float(bpm) < 30:
        sys.exit(f"ERROR: --bpm debe ser finito y >= 30 (recibido: {bpm}). "
                 "No se sustituye por 30: el pulso tiene que ser el que se pidio.")
    tercera=1.1892 if menor else 1.2599  # tercera menor / mayor
    freqs=[raiz, raiz*1.5, raiz*2, raiz*tercera]
    partes=[]; entradas=[]
    for i,f in enumerate(freqs):
        entradas+=["-f","lavfi","-i",f"sine=frequency={f:.2f}:duration={dur}"]
        partes.append(f"[{i}:a]volume={vol/(i+1.6):.3f}[s{i}]")
    entradas+=["-f","lavfi","-i",f"sine=frequency={raiz/2:.2f}:duration={dur}"]
    pulso=60.0/float(bpm)
    partes.append(f"[{len(freqs)}:a]volume={vol*0.7:.3f},tremolo=f={1/pulso:.3f}:d=0.9[pul]")
    mezcla="".join(f"[s{i}]" for i in range(len(freqs)))+"[pul]"
    fade_out=max(0.0,dur-2.0)
    fc=(";".join(partes)+f";{mezcla}amix=inputs={len(freqs)+1}:normalize=0,"
        f"lowpass=f=1400,afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out}:d=2.0,"
        f"atrim=0:{dur}[aout]")
    _ffmpeg([*entradas,"-filter_complex",fc,"-map","[aout]","-ar","48000","-ac","2",out],
            "ERROR: ffmpeg fallo al generar la cama procedural", borrar=(out,))
    print("OK",out,"(cama procedural sin API: pad", "menor" if menor else "mayor",
          f"a {bpm} BPM sobre {raiz:.0f} Hz; declararla como respaldo, no como composicion)")

def vdur(video):
    if not os.path.isfile(video):
        sys.exit(f"ERROR: no existe el video: {video}")
    r=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                      "-of","csv=p=0",video],capture_output=True,text=True)
    s=(r.stdout or "").strip()
    if r.returncode != 0 or not s:
        sys.exit(f"ERROR: ffprobe no pudo leer la duración de {video}")
    try:
        return float(s)
    except ValueError:
        sys.exit(f"ERROR: duración inválida en {video}: {s!r}")

def _normalizar_entrega(out, plataforma):
    """Loudnorm de plataforma solo si se pide. El default queda crudo: el test
    de nivel compara musiconly con mezclar_audio --sin-normalizar."""
    if not plataforma:
        return
    from loudness import normalizar_para
    normalizar_para(out, out, plataforma)

def mix(video,voz,musica,out,mus_vol=0.12,plataforma=None):
    asegurar_padre(out)
    # música a volumen base + ducking por la voz; voz siempre al frente.
    # Defaults verificados (v4 AI Tinkerers): música ~15 dB bajo la voz
    # (medido con scripts/medir_mezcla.py). Ver reglas-tecnicas.md.
    # duración explícita del video (nada de -shortest: recorta si la voz es más corta)
    for etq, ruta in (("video", video), ("voz", voz), ("música", musica)):
        if not os.path.isfile(ruta):
            sys.exit(f"ERROR: no existe el archivo de {etq}: {ruta}")
    dur=vdur(video)
    fc=(f"[2:a]volume={mus_vol},apad=whole_dur={dur}[mx];"
        f"[1:a]apad=whole_dur={dur},asplit=2[vox1][vox2];"
        f"[mx][vox1]sidechaincompress=threshold=0.015:ratio=12:attack=15:"
        f"release=600:makeup=1[duck];"
        f"[duck][vox2]amix=inputs=2:normalize=0:duration=longest,"
        f"atrim=0:{dur}[aout]")
    _ffmpeg(["-i",video,"-i",voz,"-i",musica,"-filter_complex",fc,
             "-map","0:v","-map","[aout]","-c:v","copy","-c:a","aac","-b:a","160k",
             "-movflags","+faststart",out],
            "ERROR: ffmpeg falló al mezclar audio", borrar=(out,))
    _normalizar_entrega(out, plataforma)
    print("OK",out)

def mix_music_only(video,musica,out,mus_vol=0.8,fade_out=2.0,plataforma=None):
    """Video + música de fondo, sin voz. Fade de salida para cerrar limpio."""
    asegurar_padre(out)
    for etq, ruta in (("video", video), ("música", musica)):
        if not os.path.isfile(ruta):
            sys.exit(f"ERROR: no existe el archivo de {etq}: {ruta}")
    dur=vdur(video)
    fc=(f"[1:a]volume={mus_vol},apad=whole_dur={dur},"
        f"afade=t=out:st={max(0.0, dur-fade_out)}:d={fade_out},atrim=0:{dur}[aout]")
    _ffmpeg(["-i",video,"-i",musica,"-filter_complex",fc,"-map","0:v","-map","[aout]",
             "-c:v","copy","-c:a","aac","-b:a","160k","-movflags","+faststart",out],
            "ERROR: ffmpeg falló al mezclar música", borrar=(out,))
    _normalizar_entrega(out, plataforma)
    print("OK",out)

#: Lo que beat_grid.py le da a un compás sin señal (20·log10(1e-9)).
SILENCIO_DB = -180.0

def _compas_s(bpm):
    """Segundos de un compás: cuatro beats, como lo cuentan beat_grid.py y
    beat_sync.py (`4 * beat`)."""
    return 4 * 60.0 / float(bpm)

def plan_arreglo(grid, tomar, dur_pista):
    """`--tomar` -> tramos puestos uno tras otro desde 0 s.

    Cada tramo es A-B (compases de la rejilla, B sin incluir), A- (desde el
    compás A hasta el final de la pista; solo el último) o silencio:N (N
    compases vacíos: el "silent stop" de audio.md). Devuelve
    [{tipo, compases, n, fuente, dur, pieza}] con `fuente` y `pieza` en
    segundos. Lanza ValueError con el pedido que no se puede cumplir."""
    try:
        bpm = float(grid.get("bpm") or 0)
    except (AttributeError, TypeError, ValueError):
        bpm = 0.0
    if isinstance(grid.get("bpm"), bool) or not finito_positivo(bpm):
        raise ValueError("la rejilla no trae un bpm válido (se espera la salida de "
                         "beat_grid.py --json)")
    compas = _compas_s(bpm)
    c0 = float(grid.get("compas0", grid.get("beat0", 0.0)) or 0.0)
    ultimo = int((dur_pista - c0 + 0.02) // compas)      # compases enteros que caben
    items = [i.strip() for i in (tomar or "").split(",") if i.strip()]
    if not items:
        raise ValueError('--tomar está vacío: di qué compases van, p. ej. "4-12,silencio:1,12-20"')
    segs, t = [], 0.0
    for k, item in enumerate(items):
        sil, rango = re.fullmatch(r"silencio:(\d+)", item), re.fullmatch(r"(\d+)-(\d*)", item)
        if sil:
            n = int(sil.group(1))
            if n < 1:
                raise ValueError(f"--tomar {item}: un silencio dura al menos un compás")
            seg = {"tipo": "silencio", "compases": None, "n": n, "fuente": None, "dur": n * compas}
        elif rango:
            a, ini = int(rango.group(1)), c0 + int(rango.group(1)) * compas
            if a >= ultimo:
                raise ValueError(f"--tomar {item}: el compás {a} queda fuera de la pista "
                                 f"({dur_pista:.2f} s, compases 0 a {ultimo - 1})")
            if rango.group(2) == "":
                if k != len(items) - 1:
                    raise ValueError(f'--tomar {item}: "{a}-" (hasta el final de la pista) '
                                     "puede ser solo el último tramo")
                b, fin = None, dur_pista
            else:
                b = int(rango.group(2))
                if b <= a:
                    raise ValueError(f"--tomar {item}: rango vacío (va del compás {a} al {b}; "
                                     "el final no se incluye)")
                if b > ultimo:
                    raise ValueError(f"--tomar {item}: el compás {b} queda fuera de la pista "
                                     f"({dur_pista:.2f} s; el último compás entero termina en el {ultimo})")
                fin = min(c0 + b * compas, dur_pista)
            seg = {"tipo": "compases", "compases": (a, b), "fuente": (ini, fin),
                   "n": int((fin - ini + 1e-6) // compas), "dur": fin - ini}
        else:
            raise ValueError(f"--tomar {item}: no se entiende; usa A-B (compases, B sin incluir), "
                             "A- (hasta el final) o silencio:N")
        seg["pieza"] = (t, t + seg["dur"])
        t += seg["dur"]
        segs.append(seg)
    if not any(s["tipo"] == "compases" for s in segs):
        raise ValueError("--tomar no toma ningún compás de la pista")
    return segs

def rejilla_del_arreglo(grid, segs, duracion):
    """La rejilla de la pista YA arreglada, en el formato de beat_grid.py.

    El primer tramo arranca en 0 s y todos miden compases enteros, así que el
    "uno" cae en 0 y la rejilla sigue siendo una sola: mismo bpm, beat0 =
    compas0 = 0. Compases y picos se trasladan desde la fuente; las secciones
    se recalculan con la función de beat_grid.py."""
    from beat_grid import secciones
    compas = _compas_s(grid["bpm"])
    fuente = {c.get("compas"): c for c in grid.get("compases") or []}
    compases, picos = [], []
    for s in segs:
        p0 = s["pieza"][0]
        for i in range(s["n"]):
            c = None
            if s["tipo"] == "compases" and fuente:    # un compás que la rejilla no midió
                orig = s["compases"][0] + i           # (la cola) toma los datos del vecino
                c = fuente.get(orig) or fuente[min(fuente, key=lambda q: abs(q - orig))]
            if p0 + i * compas < duracion and fuente:
                compases.append({"compas": len(compases), "t": round(p0 + i * compas, 3),
                                 "kick": c["kick"] if c else "....",
                                 "db": c["db"] if c else SILENCIO_DB})
        if s["tipo"] == "compases":
            a, b = s["fuente"]
            picos += [dict(p, t=round(p["t"] - a + p0, 3)) for p in grid.get("picos") or []
                      if a <= p.get("t", -1) < b and p["t"] - a + p0 < duracion]
    return {"bpm": grid["bpm"], "beat0": 0.0, "compas0": 0.0, "duracion": round(duracion, 2),
            "compases": compases, "secciones": secciones(compases, round(duracion, 2)),
            "picos": sorted(picos, key=lambda p: p["t"])}

def _grafo_arreglo(segs, cruce, total, dur, fade_out):
    """filter_complex del arreglo. Cada tramo que no es el primero trae
    `cruce` segundos de más por delante, y acrossfade los solapa con el final
    del anterior: el cruce TERMINA en el uno y el tramo que entra llega entero
    (audio.md). La pieza dura lo que suman los tramos, ni una muestra más."""
    fc = [f"[0:a]asplit={len(segs)}" + "".join(f"[r{k}]" for k in range(len(segs)))]
    acc = "s0"
    for k, s in enumerate(segs):
        if s["tipo"] == "silencio":       # la propia pista, muda: mismo formato sin sondearlo
            pre = cruce if k else 0.0
            fc.append(f"[r{k}]atrim=end=0.01,volume=0,apad=whole_dur={s['dur'] + pre:.6f}[s{k}]")
        else:
            pre = min(cruce, s["fuente"][0]) if k else 0.0
            fc.append(f"[r{k}]atrim=start={s['fuente'][0] - pre:.6f}:end={s['fuente'][1]:.6f},"
                      f"asetpts=PTS-STARTPTS[s{k}]")
        if k:
            union = (f"acrossfade=d={pre:.6f}:c1=qsin:c2=qsin" if pre >= 0.002
                     else "concat=n=2:v=0:a=1")      # sin audio antes del compás: corte seco
            fc.append(f"[{acc}][s{k}]{union}[x{k}]")
            acc = f"x{k}"
    cola = []
    if dur:
        cola.append(f"apad=whole_dur={dur:.6f},atrim=end={dur:.6f}")
    final = dur or total
    if fade_out > 0:
        f = min(fade_out, final)
        cola.append(f"afade=t=out:st={final - f:.6f}:d={f:.6f}")
    fc.append(f"[{acc}]{','.join(cola) or 'anull'}[out]")
    return ";".join(fc)

def _informe_cortes(rejilla, escenas):
    """Cuántos cortes de la pieza caen en el "uno", con la métrica de la
    puerta (beat_sync.medir_sincronia, ±1 frame) y no con una segunda cuenta."""
    from beat_sync import medir_sincronia
    dur, compas = rejilla["duracion"], _compas_s(rejilla["bpm"])
    m = medir_sincronia(escenas, rejilla, dur)
    print(f"cortes en el uno del compás: {m['cortes_compas_pct']} % de {m['cortes']} (±1 frame)")
    for c in sorted({float(e["from"]) for e in escenas})[1:]:
        if medir_sincronia([{"from": 0.0}, {"from": c}], rejilla, dur)["cortes_compas_pct"] < 100:
            print(f"  {c:.3f} s queda a {abs(c - round(c / compas) * compas) * 1000:.0f} ms del uno")

def escenas_medibles(datos):
    """Escenas con `from` numerico. bool no cuenta: es subclase de int y
    `true` se colaba como 1.0 s."""
    crudas = (datos.get("escenas") if isinstance(datos, dict) else None) or []
    return [e for e in crudas
            if isinstance(e, dict)
            and isinstance(e.get("from"), (int, float))
            and not isinstance(e.get("from"), bool)]

def arreglar(musica, grid_json, tomar, out, cruce=0.03, dur=None, fade_out=0.5,
             cortes=None, plan=None, grid_out=None):
    """Arreglo por compases (references/audio.md): cuando la música no cae en
    los momentos del video, se re-arma con sus propios compases en vez de
    regenerarla. La voz manda en una pieza narrada, así que no se mueven los
    cortes (eso es beat_sync.py): se mueve la música."""
    if not os.path.isfile(musica):
        sys.exit(f"ERROR: no existe el archivo de música: {musica}")
    vistos = {}                 # una salida nunca pisa una entrada ni a la otra salida
    for opcion, ruta in (("-m", musica), ("--grid", grid_json), ("--plan", plan),
                         ("-o", out), ("--grid-out", grid_out)):
        real = os.path.realpath(ruta) if ruta else None
        if real in vistos and opcion in ("-o", "--grid-out"):
            sys.exit(f"ERROR: rechazado: {opcion} es el mismo archivo que {vistos[real]} "
                     f"({ruta}); lo sobrescribiría. Usa otra ruta")
        if real:
            vistos.setdefault(real, opcion)
    grid = leer_json(grid_json, "la rejilla (--grid)")
    try:
        segs = plan_arreglo(grid, tomar, vdur(musica))
    except ValueError as ex:
        sys.exit(f"ERROR: {ex}")
    compas = _compas_s(grid["bpm"])
    if not 0 <= cruce <= compas / 2:
        sys.exit(f"ERROR: --cruce {cruce} s: va de 0 a medio compás ({compas / 2:.3f} s)")
    if dur is not None and not finito_positivo(dur):
        sys.exit(f"ERROR: --dur debe ser un numero finito mayor que 0 (recibido: {dur})")
    if fade_out < 0:
        sys.exit(f"ERROR: --fade-out no puede ser negativo (recibido: {fade_out})")
    escenas = None
    if plan:
        datos = leer_json(plan, "el plan (--plan)")
        escenas = escenas_medibles(datos)
        if len(escenas) < 2:
            sys.exit(f"ERROR: --plan {plan}: no trae al menos dos escenas con 'from'; "
                     "sin cortes no hay nada que medir")
    elif cortes:
        escenas = [{"from": 0.0}] + [{"from": float(c)} for c in cortes]
    total = segs[-1]["pieza"][1]
    try:                    # todo lo que puede fallar, antes de escribir el audio
        rejilla = rejilla_del_arreglo(grid, segs, dur or total)
    except (AttributeError, KeyError, TypeError, ValueError) as ex:
        sys.exit("ERROR: la rejilla (--grid) no tiene la forma de beat_grid.py --json "
                 f"(compases con compas/t/kick/db, picos con t): {ex!r}")
    if grid_out:
        asegurar_padre(grid_out)
        try:
            with open(grid_out, "w", encoding="utf-8") as fh:
                json.dump(rejilla, fh, ensure_ascii=False, indent=1)
        except OSError as ex:
            sys.exit(f"ERROR: no se pudo escribir --grid-out {grid_out}: {ex}")
    asegurar_padre(out)
    _ffmpeg(["-i", musica, "-filter_complex",
             _grafo_arreglo(segs, cruce, total, dur, fade_out),
             "-map", "[out]", *audio_codec_for(out), out],
            "ERROR: ffmpeg falló al arreglar la música",
            borrar=(out, grid_out))
    print(f"arreglo por compases: {grid['bpm']} BPM · compás de {compas:.3f} s · "
          f"{len(segs)} tramos · {dur or total:.3f} s")
    for s in segs:
        if s["tipo"] == "silencio":
            que = f"silencio ({s['n']} compás{'es' if s['n'] > 1 else ''})"
        else:
            a, b = s["compases"]
            que = (f"compases {a}–{b if b is not None else 'final'}"
                   f"  (fuente {s['fuente'][0]:.3f}–{s['fuente'][1]:.3f} s)")
        print(f"  {s['pieza'][0]:8.3f}–{s['pieza'][1]:8.3f} s  {que}")
    if grid_out:
        print(f"rejilla de la pista arreglada: {grid_out}")
    if escenas:
        _informe_cortes(rejilla, escenas)
    print("OK", out)

def main():
    ap=argparse.ArgumentParser(); s=ap.add_subparsers(dest="cmd",required=True)
    g=s.add_parser("gen",help="genera música con ElevenLabs Music (requiere ELEVENLABS_API_KEY)"); g.add_argument("-o",required=True)
    g.add_argument("--prompt",required=True); g.add_argument("--dur",type=float,default=30)
    m=s.add_parser("mix",help="video + voz en off + música con ducking (la música baja bajo la voz)"); m.add_argument("-v",required=True); m.add_argument("-a",required=True)
    m.add_argument("-m",required=True); m.add_argument("-o",required=True)
    m.add_argument("--mus-vol",type=float,default=0.12,
                   help="volumen base de la música (def: 0.12 ≈ 15 dB bajo la voz)")
    m.add_argument("--plataforma", default=None,
                   help="si se indica, normaliza la entrega a esa plataforma "
                        "(reels, youtube, ...). Sin esto la mezcla queda cruda")
    c=s.add_parser("cama",help="cama musical procedural con ffmpeg, sin API ni clave (respaldo declarado)")
    c.add_argument("-o",required=True); c.add_argument("--dur",type=float,default=30,
                   help="duración de la cama en segundos")
    c.add_argument("--bpm",type=float,default=92,
                   help="tempo del pulso grave (pulsos por minuto)")
    c.add_argument("--raiz",type=float,default=110.0,
                   help="frecuencia fundamental en Hz (110 = La2)")
    c.add_argument("--mayor",action="store_true",help="acorde mayor (default: menor)")
    c.add_argument("--vol",type=float,default=0.5,
                   help="volumen de la cama (0-1; se mezcla luego con mix a 0.12 bajo la voz)")
    mo=s.add_parser("musiconly",help="video + música de fondo (sin voz)")
    mo.add_argument("-v",required=True); mo.add_argument("-m",required=True)
    mo.add_argument("-o",required=True); mo.add_argument("--mus-vol",type=float,default=0.8)
    mo.add_argument("--fade-out",type=float,default=2.0)
    mo.add_argument("--plataforma", default=None,
                    help="si se indica, normaliza la entrega a esa plataforma. "
                         "Sin esto el nivel queda crudo, igual que antes")
    ar=s.add_parser("arreglar",help="re-arma la música con sus propios compases para que el uno "
                    "caiga en los cortes (audio.md: arreglo por compases); sin API ni clave")
    ar.add_argument("-m",required=True); ar.add_argument("-o",required=True)
    ar.add_argument("--grid",required=True,help="rejilla de la pista (salida de beat_grid.py --json)")
    ar.add_argument("--tomar",required=True,
                    help="tramos en orden, separados por coma: A-B (compases de la rejilla, B sin "
                         "incluir), A- (hasta el final de la pista; solo el último) o silencio:N "
                         "(N compases vacíos). Ej.: \"4-12,silencio:1,12-20\"")
    ar.add_argument("--cruce",type=float,default=0.03,
                    help="segundos del cruce en cada empalme; termina exacto en el uno (def: 0.03)")
    ar.add_argument("--dur",type=float,default=None,
                    help="duración final en segundos: rellena con silencio o recorta (def: lo que suman los tramos)")
    ar.add_argument("--fade-out",type=float,default=0.5,
                    help="segundos de fundido al final (def: 0.5; 0 lo quita)")
    ar.add_argument("--grid-out",help="guarda la rejilla de la pista YA arreglada (la que piden "
                    "mezclar_audio.py --grid y las anclas por beat o pico)")
    med=ar.add_mutually_exclusive_group()
    med.add_argument("--plan",help="plan.json de la pieza: informa cuántos cortes entre escenas caen en el uno")
    med.add_argument("--cortes",type=float,nargs="+",
                     help="lo mismo con tiempos sueltos, en segundos (como beat_sync.py --cortes)")
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "ffmpeg_tools"))
    from _comun import ayudar
    ayudar(ap, {'--prompt': 'descripción de la música: género, tempo, instrumentos, ánimo (en inglés rinde mejor)', '-v': 'video de entrada', '-a': 'voz en off (mp3/wav)', '-m': 'música (mp3/wav)', '--mus-vol': 'volumen de la música (0–1; mix 0.12 ≈ 15 dB bajo la voz, musiconly 0.8)', '--fade-out': 'segundos de fundido de la música al final'})
    a=ap.parse_args()
    if a.cmd=="gen": gen(a.prompt,a.dur,a.o)
    elif a.cmd=="cama": cama(a.dur,a.o,a.bpm,a.raiz,not a.mayor,a.vol)
    elif a.cmd=="musiconly": mix_music_only(a.v,a.m,a.o,a.mus_vol,a.fade_out,a.plataforma)
    elif a.cmd=="arreglar": arreglar(a.m,a.grid,a.tomar,a.o,a.cruce,a.dur,a.fade_out,a.cortes,a.plan,a.grid_out)
    else: mix(a.v,a.a,a.m,a.o,a.mus_vol,a.plataforma)

if __name__=="__main__": main()
