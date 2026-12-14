#!/usr/bin/env python3
"""Repertorio: la ÚNICA superficie de elección del agente.

Flujo: brief → sugerir del catálogo único → producir según el motor
interno de la opción. El agente NO elige entre «catálogo A vs B»:
escenas del plan, overlays talking-head, gestos de interfaz y técnicas
(canvas, hand-draw, Remotion, HyperFrames, 3d, diagrama) son la misma
familia por intención. El motor es metadato de producción, no un menú.

Fuentes de detalle (DRY, no menús paralelos):
  scripts/data/repertorio.json          intención → escenas (SCENES)
  scripts/data/efectos_talking_head.json overlays (motor efecto)
  scripts/data/motion_ui.json            gestos de interfaz (motor gesto)
  scripts/data/captions_identidades.json captions rail/HF (motor caption)

  listar     intenciones y opciones (escena+efecto+gesto+caption); --todo
             añade paletas/direcciones/tonos/SFX derivados de SU fuente
  sugerir    --intenciones: una opción por intención (por defecto rota
             escenas del plan; con --pedido puntúa toda la familia;
             --completo rota también efectos/gestos/captions)
             --pedido solo: top-N del catálogo entero (sustituye el
             sugerir paralelo de efectos_talking_head)
  resolver   id → motor + cómo producir (receta / escena / gesto / caption)
  cobertura  qué usa un plan, intenciones sin tocar / no_aplica
  validar    escenas huérfanas/fantasmas + efectos/gestos/captions alcanzables

auditar_plan.py y clonar_video.py consumen las familias de ESCENAS;
nadie copia la relación a mano.

Uso:
  python3 scripts/repertorio.py listar [--todo] [--json]
  python3 scripts/repertorio.py sugerir --intenciones gancho,dato,cierre [--pedido "..."] [--anterior plan.json] [--semilla 1] [--json]
  python3 scripts/repertorio.py sugerir --pedido "reels orbitando mi cara" [--json]
  python3 scripts/repertorio.py resolver --id orbit [--json]
  python3 scripts/repertorio.py cobertura plan.json [--json]
  python3 scripts/repertorio.py validar [--json]
"""
import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter

BASE = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(BASE, "data", "repertorio.json")
DATOS_EFECTOS = os.path.join(BASE, "data", "efectos_talking_head.json")
DATOS_GESTOS = os.path.join(BASE, "data", "motion_ui.json")
DATOS_CAPTIONS = os.path.join(BASE, "data", "captions_identidades.json")
DATOS_MOTORES_EXT = os.path.join(BASE, "data", "motores_externos.json")

# Motores internos (metadato). El agente no los elige como menú.
MOTOR_ESCENA = "escena"       # render_plan.SCENES
MOTOR_EFECTO = "efecto"       # CVE en /tmp vía efectos_talking_head.receta
MOTOR_GESTO = "gesto"         # motion UI sobre escena u otro motor
MOTOR_CAPTION = "caption"     # caption.py nativo o HyperFrames on-demand
MOTOR_NATIVO = "nativo"       # grade/hand_draw/… cuando el fx lo declara
MOTOR_TECNICA = "tecnica"     # canvas, trazo, remotion, hyperframes, 3d, diagrama, manim, …


def cargar(ruta=DATOS):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _cargar_efectos():
    with open(DATOS_EFECTOS, encoding="utf-8") as fh:
        return json.load(fh)


def _cargar_gestos():
    with open(DATOS_GESTOS, encoding="utf-8") as fh:
        return json.load(fh)


def _cargar_captions():
    with open(DATOS_CAPTIONS, encoding="utf-8") as fh:
        return json.load(fh)


def _tecnicas(datos):
    return list((datos or {}).get("tecnicas") or [])


def _ids_motores_externos():
    """Ids clone-on-demand (manim / handraw-estilo / pintura-cpu). Fuente única."""
    if not os.path.isfile(DATOS_MOTORES_EXT):
        return set()
    with open(DATOS_MOTORES_EXT, encoding="utf-8") as fh:
        return {m["id"] for m in (json.load(fh).get("motores") or []) if m.get("id")}


def _producir_tecnica(fila):
    """Cómo producir una técnica: clone-on-demand antepone la receta CLI.

    El JSON guarda el doc (`references/…`); para manim/handraw/pintura el
    agente necesita el comando de clonado ANTES del doc (una superficie).
    """
    doc = str((fila or {}).get("producir") or "").strip()
    tid = (fila or {}).get("id")
    if tid in _ids_motores_externos():
        receta = f"python3 scripts/motores_externos.py receta --id {tid}"
        return f"{receta} · {doc}" if doc else receta
    return doc


def _perillas(*trozos):
    out = []
    for t in trozos:
        if isinstance(t, list):
            out.extend(str(x).strip() for x in t if str(x).strip())
        elif str(t or "").strip():
            out.append(str(t).strip())
    return out


def _no_usar_escena(sid, detalle):
    """Cuándo NO usar una escena: `detalle_escenas[sid].no_usar` de
    repertorio.json (una superficie: el repertorio)."""
    return str((detalle or {}).get("no_usar") or "").strip()


_PERILLAS_ESCENA = (
    "copy del brief (borra _muestra)",
    "at, from y to",
    "paleta o brand pack",
)


def _fila_escena(sid, meta, intenciones, aliases=()):
    """La fila de una escena del plan: cuándo, cuándo no, cómo pedirla, qué
    perillas la adaptan y cómo producirla. UNA forma para el catálogo
    (`catalogo_opciones`) y para `resolver`."""
    return {
        "id": sid,
        "motor": MOTOR_ESCENA,
        "intenciones": intenciones,
        "firma": meta.get("firma") or f"escena del plan `{sid}`",
        "ocasion": meta.get("ocasion", ""),
        "no_usar": _no_usar_escena(sid, meta),
        "pedido": f"plan.json tipo={sid}; copy del brief, tiempos at/from/to, look con paleta o brand",
        "perillas": list(_PERILLAS_ESCENA),
        "producir": (f"plan.json tipo={sid} · references/escenas.md · esquema render_plan.esquema_de · "
                     f"muestra scripts/escenas_muestra.json#{sid}"),
        # los nombres que un agente o un brief dirían («barras», «dona»):
        # puntúan en `sugerir --pedido` como los alias de efectos y captions
        "aliases": sorted(a.replace("_", "-") for a in aliases),
    }


def _fila_tecnica(fila, intencion=None):
    out = {
        "id": fila["id"],
        "motor": MOTOR_TECNICA,
        "firma": fila.get("firma", ""),
        "ocasion": fila.get("ocasion", ""),
        "no_usar": str(fila.get("no_usar") or "").strip(),
        "pedido": fila.get("pedido", ""),
        "perillas": _perillas(fila.get("perillas")),
        "producir": _producir_tecnica(fila),
        "aliases": fila.get("aliases", []),
        "keywords": fila.get("keywords", []),
        "intenciones": list(fila.get("intenciones") or []),
    }
    if intencion:
        out["intencion"] = intencion
    return out

_CATALOGO_CACHE = (None, None)


def catalogo():
    """Los tipos salen del dict SCENES de render_plan.py (fuente única)."""
    global _CATALOGO_CACHE
    ruta = os.path.join(BASE, "render_plan.py")
    mtime = os.path.getmtime(ruta)
    if _CATALOGO_CACHE[0] == mtime and _CATALOGO_CACHE[1] is not None:
        return set(_CATALOGO_CACHE[1])
    with open(ruta, encoding="utf-8") as fh:
        src = fh.read()
    m = re.search(r"^SCENES\s*=\s*\{(.*?)\}\s*$", src, re.S | re.M)
    if not m:
        raise RuntimeError(f"no se encontro el dict SCENES en {ruta}")
    tipos = frozenset(re.findall(r'"(\w+)"\s*:\s*sc_', m.group(1)))
    _CATALOGO_CACHE = (mtime, tipos)
    return set(tipos)


def familias(datos=None):
    """{intencion: [escenas]} — subset del plan; compat con auditar/clonar."""
    datos = datos or cargar()
    return {i["id"]: list(i["escenas"]) for i in datos["intenciones"]}


def intencion_de(tipo, datos=None):
    """A qué intenciones sirve una escena (puede ser más de una)."""
    return [k for k, v in familias(datos).items() if tipo in v]


def _opciones_efecto(efectos=None):
    """id → fila efecto (con intenciones)."""
    efectos = efectos if efectos is not None else _cargar_efectos()
    return {e["id"]: e for e in efectos.get("efectos", [])}


def _opciones_gesto(gestos=None):
    gestos = gestos if gestos is not None else _cargar_gestos()
    return {t["id"]: t for t in gestos.get("tecnicas", [])}


def _opciones_caption(captions=None):
    captions = captions if captions is not None else _cargar_captions()
    return {c["id"]: c for c in captions.get("identidades", [])}


def _producir_caption(fila):
    cid = fila["id"]
    if fila.get("preferir") == "nativo":
        return fila.get("ruta") or (
            f"python3 scripts/captions_identidades.py receta --id {cid}"
        )
    return f"python3 scripts/captions_identidades.py receta --id {cid}"


def opciones(intencion, datos=None, efectos=None, gestos=None, captions=None):
    """Lista unificada (orden: escena→efecto→gesto→caption).

    Cada fila dice cuándo, cuándo no, cómo pedirla y qué perillas la adaptan.
    El motor es metadato interno, no un menú.
    """
    datos = datos or cargar()
    fams = familias(datos)
    if intencion not in fams:
        raise ValueError(f"intención desconocida: {intencion} "
                         f"(válidas: {', '.join(fams)})")
    out = []
    detalle = (datos or {}).get("detalle_escenas") or {}
    for e in fams[intencion]:
        fila = _fila_escena(e, detalle.get(e) or {}, None,
                            [a for a, d in alias_escenas(datos).items() if d == e])
        fila.pop("intenciones")
        fila["intencion"] = intencion
        out.append(fila)
    for eid, fila in _opciones_efecto(efectos).items():
        if intencion not in (fila.get("intenciones") or []):
            continue
        preferir = fila.get("preferir", "externo")
        motor = MOTOR_NATIVO if preferir == "nativo" else MOTOR_EFECTO
        out.append({
            "id": eid,
            "motor": motor,
            "intencion": intencion,
            "firma": fila.get("firma", ""),
            "preferir": preferir,
            "nativo": fila.get("nativo"),
            "producir": (
                fila.get("nativo") if preferir == "nativo"
                else f"python3 scripts/efectos_talking_head.py receta --fx {eid}"
            ),
            "aliases": fila.get("aliases", []),
            "keywords": fila.get("keywords", []),
            "ocasion": fila.get("ocasion", ""),
            "no_usar": str(fila.get("no_usar") or "").strip(),
            "pedido": f"repertorio.py resolver --id {eid}",
            "perillas": _perillas(fila.get("adaptar")),
        })
    for gid, fila in _opciones_gesto(gestos).items():
        if intencion not in (fila.get("intenciones") or []):
            continue
        motor_prod = fila.get("motor", "plan")
        out.append({
            "id": gid,
            "motor": MOTOR_GESTO,
            "intencion": intencion,
            "firma": fila.get("firma", ""),
            "motor_produccion": motor_prod,
            "motores_alt": fila.get("motores_alt", []),
            "producir": fila.get("adaptar", f"gesto `{gid}` sobre la escena elegida"),
            "aliases": fila.get("aliases", []),
            "keywords": fila.get("keywords", []),
            "empleo": fila.get("empleo", []),
            "ocasion": fila.get("ocasion", ""),
            "no_usar": str(fila.get("no_usar") or "").strip(),
            "pedido": f"repertorio.py resolver --id {gid}",
            "perillas": _perillas(fila.get("numeros"), fila.get("adaptar")),
        })
    for cid, fila in _opciones_caption(captions).items():
        if intencion not in (fila.get("intenciones") or []):
            continue
        out.append({
            "id": cid,
            "motor": MOTOR_CAPTION,
            "intencion": intencion,
            "firma": fila.get("firma", ""),
            "preferir": fila.get("preferir"),
            "producir": _producir_caption(fila),
            "aliases": fila.get("aliases", []),
            "keywords": fila.get("keywords", []),
            "ocasion": fila.get("ocasion", ""),
            "no_usar": str(fila.get("no_usar") or "").strip(),
            "pedido": f"repertorio.py resolver --id {cid}",
            "perillas": _perillas(fila.get("adaptar")),
        })
    for fila in _tecnicas(datos):
        if intencion not in (fila.get("intenciones") or []):
            continue
        out.append(_fila_tecnica(fila, intencion))
    return out


def familias_opciones(datos=None, efectos=None, gestos=None, captions=None):
    """{intencion: [ids de opción]} — catálogo único por intención."""
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    return {
        i["id"]: [o["id"] for o in opciones(
            i["id"], datos, efectos, gestos, captions)]
        for i in datos["intenciones"]
    }


def alias_escenas(datos=None):
    """{nombre que un agente probaría: tipo del motor} («barras» → bars,
    «cita» → quote). Fuente única: `alias_escenas` de repertorio.json; la usan
    `resolver` y `auditar_plan.sugerir_tipo`."""
    return dict((datos or cargar()).get("alias_escenas") or {})


def catalogo_opciones(datos=None, efectos=None, gestos=None, captions=None):
    """Todas las opciones indexadas por id (primera ocurrencia gana el detalle)."""
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    out = {}
    for i in datos["intenciones"]:
        for o in opciones(i["id"], datos, efectos, gestos, captions):
            if o["id"] not in out:
                out[o["id"]] = o
            else:
                # pertenencia múltiple: acumula intenciones
                prev = out[o["id"]]
                ints = prev.setdefault("intenciones", [prev.get("intencion")])
                if o["intencion"] not in ints:
                    ints.append(o["intencion"])
    return out


# --- demo visual del catálogo (UNA receta por id) ---------------------------
# El video de catálogo no inventa fichas vacías ni overlays opacos: cada
# opción se VE con el motor nativo del plan (centro óptico vía render_plan)
# o caption/grade sobre una base con contenido. Fuente única: demo_de().

_DEMO_EFECTO = {
    # face-track / CVE → análogo visible en escena (misma idea, sin cara)
    "apple-toggles": "pasos", "backdrop-word": "frase", "broll-split": "versus",
    "carousel-spin": "orbita", "check-pills": "demo", "checklist": "constancia",
    "comment-box": "chat", "countdown-flip": "countdown", "cover-star": "hero",
    "dot-reveal": "pildoras", "edit-timeline": "timeline", "glass-widgets": "bento",
    "headline-box": "frase", "headline-wall": "stats", "lean-in": "kenburns",
    "led-sign": "typewriter", "lineup": "pasos", "liquid-glass-graph": "gauge",
    "locked-on": "callout", "match-cut": "versus", "messages": "chat",
    "noise": "notificacion", "orbit": "orbita", "over-the-shoulder-zoom": "stats",
    "pastel-word": "frase", "pause-point": "constancia", "phone-fan": "canales",
    "place-in-grid": "bento", "profile-wall": "ranking", "rabbit-hole": "orbOpen",
    "red-collage": "frase", "reel-frame": "hero", "reject-stamp": "remate",
    "scribble": "subrayado", "shortcut-rain": "notificacion", "slow-push": "kenburns",
    "split-headline": "versus", "spotlight": "hero", "swipe": "versus",
    "tap": "demo", "the-bill": "lista", "tier-list": "ranking", "todo": "constancia",
    "uninstall": "remate",
}
_DEMO_GESTO = {
    "easing": "apertura", "fade": "listo", "zoom": "kenburns", "parallax": "kenburns",
    "offset-delay": "pasos", "morph": "orbOpen", "masking": "subrayado",
    "dimension": "orbita",
}
_DEMO_TECNICA = {
    "3d": "orbita", "canvas": "confetti", "diagrama": "camino",
    "hand-draw": "subrayado", "hyperframes": "demo", "remotion": "pasos",
    "manim": "lista", "handraw-estilo": "frase", "pintura-cpu": "subrayado",
}


def _escena_desde_nativo(nativo):
    """Primer tipo SCENES mencionado en el campo `nativo` de un efecto."""
    if not nativo:
        return None
    tipos = catalogo()
    for tok in re.split(r"[/,+]|\bsi\b|\bdel\b|\ben\b|\bcon\b|\bo\b|\by\b",
                        str(nativo).lower()):
        tok = tok.strip().strip(".")
        if tok in tipos:
            return tok
        if tok.startswith("escena "):
            t = tok.split(" ", 1)[-1].strip()
            if t in tipos:
                return t
    return None


def demo_de(opcion):
    """Receta visual para VER una opción del catálogo único en 9:16.

    Devuelve dict:
      via='escena'  → render_plan tipo=…
      via='caption' → caption.py sobre base con contenido
      via='grade'   → grade.py (moody)

    DRY: una sola tabla; el catálogo 128 y la galería no inventan demos.
    Nunca devuelve ficha vacía — toda opción tiene cuerpo en el centro óptico.
    """
    if isinstance(opcion, str):
        opcion = resolver(opcion) or {"id": opcion, "motor": "?"}
    oid = opcion["id"]
    motor = opcion.get("motor") or "?"
    if motor == MOTOR_ESCENA or oid in catalogo():
        return {"via": "escena", "tipo": oid if oid in catalogo() else opcion["id"],
                "id": oid, "motor": MOTOR_ESCENA}
    if motor == MOTOR_CAPTION:
        return {"via": "caption", "id": oid, "motor": MOTOR_CAPTION,
                "base": "kenburns"}  # base con imagen: el rail no flota en vacío
    if motor == MOTOR_NATIVO or oid == "moody":
        return {"via": "grade", "id": oid, "motor": MOTOR_NATIVO}
    if motor == MOTOR_EFECTO:
        tipo = (_DEMO_EFECTO.get(oid)
                or _escena_desde_nativo(opcion.get("nativo"))
                or "frase")
        return {"via": "escena", "tipo": tipo, "id": oid, "motor": MOTOR_EFECTO,
                "analogo": tipo}
    if motor == MOTOR_GESTO:
        tipo = _DEMO_GESTO.get(oid, "apertura")
        return {"via": "escena", "tipo": tipo, "id": oid, "motor": MOTOR_GESTO,
                "analogo": tipo}
    if motor == MOTOR_TECNICA:
        tipo = _DEMO_TECNICA.get(oid, "listo")
        return {"via": "escena", "tipo": tipo, "id": oid, "motor": MOTOR_TECNICA,
                "analogo": tipo}
    return {"via": "escena", "tipo": "frase", "id": oid, "motor": motor}


def _norm_token(s):
    """Id comparable: casefold y sin separadores `_`/`-` (`orb-open` ≡ `orbOpen`)."""
    return re.sub(r"[-_]+", "", (s or "").strip().casefold())


def _opcion_efecto(e):
    preferir = e.get("preferir", "externo")
    return {
        "id": e["id"],
        "motor": MOTOR_NATIVO if preferir == "nativo" else MOTOR_EFECTO,
        "intenciones": e.get("intenciones", []),
        "firma": e.get("firma", ""),
        "preferir": preferir,
        "nativo": e.get("nativo"),
        "producir": (
            e.get("nativo") if preferir == "nativo"
            else f"python3 scripts/efectos_talking_head.py receta --fx {e['id']}"
        ),
        "ocasion": e.get("ocasion", ""),
        "no_usar": str(e.get("no_usar") or "").strip(),
        "pedido": f"repertorio.py resolver --id {e['id']}",
        "perillas": _perillas(e.get("adaptar")),
    }


def _opcion_gesto(t):
    return {
        "id": t["id"],
        "motor": MOTOR_GESTO,
        "intenciones": t.get("intenciones", []),
        "firma": t.get("firma", ""),
        "motor_produccion": t.get("motor", "plan"),
        "motores_alt": t.get("motores_alt", []),
        "producir": t.get("adaptar", ""),
        "empleo": t.get("empleo", []),
        "ocasion": t.get("ocasion", ""),
        "no_usar": str(t.get("no_usar") or "").strip(),
        "pedido": f"repertorio.py resolver --id {t['id']}",
        "perillas": _perillas(t.get("numeros"), t.get("adaptar")),
    }


def _opcion_caption(c):
    return {
        "id": c["id"],
        "motor": MOTOR_CAPTION,
        "intenciones": c.get("intenciones", []),
        "firma": c.get("firma", ""),
        "preferir": c.get("preferir"),
        "producir": _producir_caption(c),
        "ocasion": c.get("ocasion", ""),
        "no_usar": str(c.get("no_usar") or "").strip(),
        "pedido": f"repertorio.py resolver --id {c['id']}",
        "perillas": _perillas(c.get("adaptar")),
    }


def _fila_escena_resuelta(sid, datos):
    meta = (datos.get("detalle_escenas") or {}).get(sid) or {}
    return _fila_escena(
        sid, meta, intencion_de(sid, datos),
        [a for a, d in alias_escenas(datos).items() if d == sid],
    )


def resolver(nombre, datos=None, efectos=None, gestos=None, captions=None):
    """Normaliza nombre/alias → opción del catálogo único (o None).

    El id canónico gana sobre cualquier alias (una escena `lista` no cae
    en `pasos`; un efecto `checklist` no cae en `constancia`). Escenas:
    casefold y `_` ≡ `-` (`Bars`, `rotulo-inferior`, `orb-open`).
    """
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    bruto = (nombre or "").strip()
    token = _norm_token(bruto)
    if not token:
        return None
    tipos = catalogo()
    por_norm = {}
    for sid in tipos:
        por_norm.setdefault(_norm_token(sid), sid)

    # 1. id canónico de escena, antes de alias_escenas
    sid = por_norm.get(token)
    if sid:
        return _fila_escena_resuelta(sid, datos)

    # 2. id canónico de efecto / gesto / caption / técnica, antes de alias
    for e in efectos.get("efectos", []):
        if _norm_token(e.get("id")) == token:
            return _opcion_efecto(e)
    for t in gestos.get("tecnicas", []):
        if _norm_token(t.get("id")) == token:
            return _opcion_gesto(t)
    for c in captions.get("identidades", []):
        if _norm_token(c.get("id")) == token:
            return _opcion_caption(c)
    for t in _tecnicas(datos):
        if _norm_token(t.get("id")) == token:
            return _fila_tecnica(t)

    # 3. alias de escena («barras» → bars, «dona» → pie)
    for alias, destino in alias_escenas(datos).items():
        if _norm_token(alias) == token and destino in tipos:
            return _fila_escena_resuelta(destino, datos)

    # 4. aliases del resto de capas + looks nombrados
    for e in efectos.get("efectos", []):
        if any(_norm_token(a) == token for a in e.get("aliases", [])):
            return _opcion_efecto(e)
    for look in efectos.get("looks_nombrados", []):
        if _norm_token(look.get("id")) == token:
            de = look.get("de")
            if not de or _norm_token(de) == token:
                return None
            base = resolver(de, datos, efectos, gestos, captions)
            if base:
                base = dict(base)
                base["look"] = look.get("look")
                base["firma"] = look.get("firma", base.get("firma"))
            return base
    for t in gestos.get("tecnicas", []):
        if any(_norm_token(a) == token for a in t.get("aliases", [])):
            return _opcion_gesto(t)
    for c in captions.get("identidades", []):
        if any(_norm_token(a) == token for a in c.get("aliases", [])):
            return _opcion_caption(c)
    for t in _tecnicas(datos):
        if any(_norm_token(a) == token for a in t.get("aliases", [])):
            return _fila_tecnica(t)
    return None


def _score_opcion(texto, tokens, op):
    """Puntúa una opción contra un pedido en prosa."""
    score = 0
    oid = str(op["id"]).lower()
    oid_sp = oid.replace("-", " ")
    if oid in texto or oid_sp in texto:
        score += 50
    for a in op.get("aliases") or []:
        al = str(a).lower()
        for forma in {al, al.replace("-", " ")}:
            # el alias dicho tal cual («con barras») pesa más que uno que solo
            # aparece dentro de otra palabra («cifra» en «cifras de ventas»)
            if re.search(r"(?<![\w])" + re.escape(forma) + r"(?![\w])", texto):
                score += 40
                break
            if forma in texto:
                score += 25
                break
    blob = " ".join([
        op.get("firma", ""),
        op.get("ocasion", ""),
        op.get("producir", "") if isinstance(op.get("producir"), str) else "",
        " ".join(op.get("keywords") or []),
        " ".join(op.get("empleo") or []),
        " ".join(op.get("intenciones") or ([op.get("intencion")] if op.get("intencion") else [])),
    ]).lower()
    for t in tokens:
        if len(t) < 3:
            continue
        if t in oid or t in blob:
            score += 3
        for kw in op.get("keywords") or []:
            if t in kw.lower():
                score += 5
    return score


def sugerir_pedido(pedido, datos=None, efectos=None, gestos=None, captions=None,
                   limite=5, intencion=None):
    """Top-N del catálogo único emparejando el pedido (sustituye el CLI paralelo)."""
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    texto = (pedido or "").strip().lower()
    if not texto:
        return []
    tokens = set(re.findall(r"[a-z0-9áéíóúñü+-]+", texto, re.I))
    candidatas = []
    if intencion:
        candidatas = opciones(intencion, datos, efectos, gestos, captions)
    else:
        seen = set()
        for i in datos["intenciones"]:
            for o in opciones(i["id"], datos, efectos, gestos, captions):
                key = (o["id"], o["motor"])
                if key in seen:
                    continue
                seen.add(key)
                candidatas.append(o)
    scored = []
    for o in candidatas:
        s = _score_opcion(texto, tokens, o)
        if s:
            scored.append((s, o))
    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    return [o for _, o in scored[:limite]]


def validar(datos=None, tipos=None, efectos=None, gestos=None, captions=None):
    """Problemas del repertorio unificado (lista vacía = sano)."""
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    tipos = catalogo() if tipos is None else set(tipos)
    malos, cubiertas = [], set()
    ids = set()
    for i in datos.get("intenciones", []):
        if i["id"] in ids:
            malos.append(f"intención repetida: {i['id']}")
        ids.add(i["id"])
        if not i.get("escenas"):
            malos.append(f"{i['id']}: familia vacía")
        for e in i.get("escenas", []):
            if e not in tipos:
                malos.append(f"{i['id']}: '{e}' no es una escena del motor")
            cubiertas.add(e)
    for h in sorted(tipos - cubiertas):
        malos.append(f"'{h}' está en el motor pero en ninguna intención: "
                     "es inalcanzable desde el flujo normal; añádela a una familia")
    for alias, destino in alias_escenas(datos).items():
        if destino not in tipos:
            malos.append(f"alias_escenas.{alias}: '{destino}' no es una escena del motor")
    for rol, inten in datos.get("roles_clonar", {}).items():
        if inten not in ids:
            malos.append(f"roles_clonar.{rol}: intención desconocida '{inten}'")

    # efectos: cada uno declara intenciones válidas; todos alcanzables
    fx_ids = set()
    for e in efectos.get("efectos", []):
        eid = e.get("id")
        if not eid:
            malos.append("efecto sin id")
            continue
        if eid in fx_ids:
            malos.append(f"efecto repetido: {eid}")
        fx_ids.add(eid)
        ints = e.get("intenciones") or []
        if not ints:
            malos.append(f"efecto '{eid}': sin intenciones (inalcanzable "
                         "desde el catálogo único)")
        for inten in ints:
            if inten not in ids:
                malos.append(f"efecto '{eid}': intención desconocida '{inten}'")
        if not str(e.get("ocasion") or "").strip():
            malos.append(f"efecto '{eid}': sin ocasion")
        if not str(e.get("no_usar") or "").strip():
            malos.append(f"efecto '{eid}': sin no_usar")
        if not str(e.get("adaptar") or "").strip():
            malos.append(f"efecto '{eid}': sin perillas (adaptar)")
    if efectos.get("conteo") and len(fx_ids) != int(efectos["conteo"]):
        malos.append(f"efectos: conteo={efectos.get('conteo')} pero hay {len(fx_ids)}")

    # gestos: igual
    g_ids = set()
    for t in gestos.get("tecnicas", []):
        gid = t.get("id")
        if not gid:
            malos.append("gesto sin id")
            continue
        if gid in g_ids:
            malos.append(f"gesto repetido: {gid}")
        g_ids.add(gid)
        ints = t.get("intenciones") or []
        if not ints:
            malos.append(f"gesto '{gid}': sin intenciones")
        for inten in ints:
            if inten not in ids:
                malos.append(f"gesto '{gid}': intención desconocida '{inten}'")
        if not str(t.get("ocasion") or "").strip():
            malos.append(f"gesto '{gid}': sin ocasion")
        if not str(t.get("no_usar") or "").strip():
            malos.append(f"gesto '{gid}': sin no_usar")
        if not _perillas(t.get("numeros"), t.get("adaptar")):
            malos.append(f"gesto '{gid}': sin perillas")
    if gestos.get("conteo") and len(g_ids) != int(gestos["conteo"]):
        malos.append(f"gestos: conteo={gestos.get('conteo')} pero hay {len(g_ids)}")

    # captions: igual
    cap_ids = set()
    for c in captions.get("identidades", []):
        cid = c.get("id")
        if not cid:
            malos.append("caption sin id")
            continue
        if cid in cap_ids:
            malos.append(f"caption repetido: {cid}")
        cap_ids.add(cid)
        ints = c.get("intenciones") or []
        if not ints:
            malos.append(f"caption '{cid}': sin intenciones")
        for inten in ints:
            if inten not in ids:
                malos.append(f"caption '{cid}': intención desconocida '{inten}'")
        if not str(c.get("ocasion") or "").strip():
            malos.append(f"caption '{cid}': sin ocasion")
        if not str(c.get("no_usar") or "").strip():
            malos.append(f"caption '{cid}': sin no_usar")
        if not str(c.get("adaptar") or "").strip():
            malos.append(f"caption '{cid}': sin perillas (adaptar)")
    if captions.get("conteo") and len(cap_ids) != int(captions["conteo"]):
        malos.append(
            f"captions: conteo={captions.get('conteo')} pero hay {len(cap_ids)}"
        )

    for sid in sorted(tipos):
        det = (datos.get("detalle_escenas") or {}).get(sid) or {}
        if not str(det.get("ocasion") or "").strip():
            malos.append(f"escena '{sid}': sin ocasion")
        if not _no_usar_escena(sid, det):
            malos.append(f"escena '{sid}': sin no_usar")

    tec_ids = set()
    skill = os.path.dirname(BASE)
    for t in _tecnicas(datos):
        tid = t.get("id")
        if not tid:
            malos.append("tecnica sin id")
            continue
        if tid in tec_ids:
            malos.append(f"tecnica repetida: {tid}")
        tec_ids.add(tid)
        for campo in ("ocasion", "no_usar", "firma", "pedido", "producir"):
            if not str(t.get(campo) or "").strip():
                malos.append(f"tecnica '{tid}': falta {campo}")
        if not _perillas(t.get("perillas")):
            malos.append(f"tecnica '{tid}': sin perillas")
        ints = t.get("intenciones") or []
        if not ints:
            malos.append(f"tecnica '{tid}': sin intenciones")
        for inten in ints:
            if inten not in ids:
                malos.append(f"tecnica '{tid}': intención desconocida '{inten}'")
        # JSON guarda el doc; `_producir_tecnica` antepone la receta clone-on-demand
        prod = _producir_tecnica(t)
        doc = prod.split("·")[-1].strip() if "·" in prod else prod
        if not doc.startswith("references/") or not os.path.isfile(os.path.join(skill, doc)):
            malos.append(f"tecnica '{tid}': producir no es un doc real ({doc})")
        if tid in _ids_motores_externos() and "motores_externos.py receta" not in prod:
            malos.append(f"tecnica '{tid}': clone-on-demand sin receta motores_externos")

    # cada motor externo del JSON debe existir como técnica del repertorio
    for mid in sorted(_ids_motores_externos()):
        if mid not in tec_ids:
            malos.append(f"motor externo '{mid}' sin técnica en repertorio.json")
    # demos de técnicas apuntan a escenas reales del motor
    for tid, tipo in _DEMO_TECNICA.items():
        if tid in tec_ids and tipo not in tipos:
            malos.append(f"_DEMO_TECNICA['{tid}']='{tipo}' no está en SCENES")

    # colisiones de id entre capas (rompería resolver)
    capas = (tipos, fx_ids, g_ids, cap_ids, tec_ids)
    choque = set()
    for i, a in enumerate(capas):
        for b in capas[i + 1:]:
            choque |= (a & b)
    for c in sorted(choque):
        malos.append(f"id '{c}' choca entre capas del catálogo único "
                     "(escena/efecto/gesto/caption/tecnica deben ser disjuntos)")

    # Un alias no puede tapar un id canónico ni repetirse entre capas.
    ids_norm = {}
    for capa, conjunto in (
        ("escena", tipos), ("efecto", fx_ids), ("gesto", g_ids),
        ("caption", cap_ids), ("tecnica", tec_ids),
    ):
        for i in conjunto:
            n = _norm_token(i)
            prev = ids_norm.get(n)
            if prev and prev[1] != i:
                malos.append(
                    f"id '{i}' ({capa}) se confunde con '{prev[1]}' ({prev[0]}) "
                    "al normalizar casefold/_/-"
                )
            else:
                ids_norm[n] = (capa, i)

    def _anotar_alias(capa, alias, destino, vistos):
        n = _norm_token(alias)
        if not n:
            malos.append(f"alias {capa} vacío")
            return
        if n in ids_norm:
            duenio, iid = ids_norm[n]
            # «orbopen» → orbOpen es grafía del mismo id, no una sombra.
            if _norm_token(destino) != _norm_token(iid):
                malos.append(
                    f"alias {capa}.{alias} choca con id '{iid}' ({duenio})"
                )
        prev = vistos.get(n)
        if prev and (prev[0] != capa or prev[2] != destino):
            malos.append(
                f"alias '{alias}' ({capa}→{destino}) choca con "
                f"'{prev[1]}' ({prev[0]}→{prev[2]})"
            )
        else:
            vistos[n] = (capa, alias, destino)

    vistos_alias = {}
    for alias, destino in alias_escenas(datos).items():
        _anotar_alias("escena", alias, destino, vistos_alias)
    for e in efectos.get("efectos", []):
        for alias in e.get("aliases") or []:
            _anotar_alias("efecto", alias, e.get("id"), vistos_alias)
    for t in gestos.get("tecnicas", []):
        for alias in t.get("aliases") or []:
            _anotar_alias("gesto", alias, t.get("id"), vistos_alias)
    for c in captions.get("identidades", []):
        for alias in c.get("aliases") or []:
            _anotar_alias("caption", alias, c.get("id"), vistos_alias)
    for t in _tecnicas(datos):
        for alias in t.get("aliases") or []:
            _anotar_alias("tecnica", alias, t.get("id"), vistos_alias)

    return malos


def _rotar(lista, semilla, clave):
    """Rota la familia de forma determinista según (semilla, clave)."""
    if not lista:
        return []
    h = int(hashlib.sha256(f"{semilla}:{clave}".encode()).hexdigest()[:8], 16)
    k = h % len(lista)
    return lista[k:] + lista[:k]


def elegir(intenciones, evitar=(), semilla=0, datos=None, completo=False,
           pedido=None, efectos=None, gestos=None, captions=None):
    """Una opción por intención.

    Por defecto rota solo escenas del plan (compat con auditar/clonar y
    con el flujo plan.json). Con completo=True incluye efectos, gestos y
    captions. Con pedido, puntúa la familia unificada y elige la mejor
    disponible.

    Devuelve [{intencion, opcion, escena, motor, reutilizada, producir}].
    `escena` se rellena cuando motor=escena (alias de opcion) para no
    romper consumidores que leen la clave antigua.
    """
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    fams = familias(datos)
    evitar, elegidas, mano = set(evitar), set(), []
    for inten in intenciones:
        if inten not in fams:
            raise ValueError(f"intención desconocida: {inten} "
                             f"(válidas: {', '.join(fams)})")
        pool = (
            opciones(inten, datos, efectos, gestos, captions)
            if (completo or pedido)
            else [{"id": e, "motor": MOTOR_ESCENA,
                   "producir": f"plan.json tipo={e} · references/escenas.md"}
                  for e in fams[inten]]
        )
        if pedido:
            texto = pedido.strip().lower()
            tokens = set(re.findall(r"[a-z0-9áéíóúñü+-]+", texto, re.I))
            ranked = sorted(
                ((_score_opcion(texto, tokens, o), o) for o in pool),
                key=lambda x: (-x[0], x[1]["id"]),
            )
            # si nada puntúa, cae a rotación
            if ranked and ranked[0][0] > 0:
                orden_ids = [o["id"] for _, o in ranked]
            else:
                orden_ids = _rotar([o["id"] for o in pool], semilla, inten)
        else:
            orden_ids = _rotar([o["id"] for o in pool], semilla, inten)
        if not orden_ids:
            raise ValueError(f"intención sin opciones disponibles: {inten}")
        por_id = {o["id"]: o for o in pool}
        libre = [i for i in orden_ids if i not in evitar and i not in elegidas]
        oid = libre[0] if libre else orden_ids[0]
        meta = por_id[oid]
        fila = {
            "intencion": inten,
            "opcion": oid,
            "escena": oid if meta.get("motor") == MOTOR_ESCENA else None,
            "motor": meta.get("motor", MOTOR_ESCENA),
            "producir": meta.get("producir"),
            "reutilizada": not libre,
        }
        # compat: consumidores antiguos leen solo 'escena'
        if fila["escena"] is None and not completo and not pedido:
            fila["escena"] = oid
        mano.append(fila)
        elegidas.add(oid)
    return mano


def tipos_de(plan):
    return [e.get("tipo") for e in plan.get("escenas", []) if isinstance(e, dict)]


def dominante(plan):
    tipos = tipos_de(plan)
    return Counter(tipos).most_common(1)[0][0] if tipos else None


def resumen(planes, datos=None):
    """Cobertura conjunta de uno o más planes contra el catálogo de escenas."""
    fams = familias(datos)
    usados = Counter()
    for p in planes:
        usados.update(t for t in tipos_de(p) if t)
    cubiertas = {i for t in usados for i in intencion_de(t, datos)}
    no_aplica = {}
    for p in planes:
        for k, v in (p.get("no_aplica") or {}).items():
            no_aplica[k] = v
    return {
        "tipos_usados": dict(usados),
        "n_tipos": len(usados),
        "n_catalogo": len(catalogo()),
        "pct_catalogo": round(100.0 * len(usados) / max(1, len(catalogo())), 1),
        "intenciones_cubiertas": sorted(cubiertas),
        "intenciones_sin_tocar": [
            {"id": i, "declarada_no_aplica": i in no_aplica,
             "motivo": no_aplica.get(i),
             "familia": fams[i]}
            for i in fams if i not in cubiertas],
        "escenas_sin_usar": sorted(catalogo() - set(usados)),
    }


#: La tabla §2b de intencion-escena.md se DERIVA de repertorio.json.
#: Marcadores estables para que actualizar_conteos.py la reescriba y
#: auditar_mapa.py falle si alguien la edita a mano y se desfase.
MARCA_TABLA_INI = "<!-- REPERTORIO_TABLA_INI -->"
MARCA_TABLA_FIN = "<!-- REPERTORIO_TABLA_FIN -->"


def tabla_markdown(datos=None):
    """La tabla §2b: escenas del plan por intención (subset; el catálogo
    completo se lista con `repertorio.py listar`)."""
    datos = datos or cargar()
    lineas = [
        "| intencion | familia (rota segun el argumento y la pieza anterior) |",
        "|---|---|",
    ]
    for i in datos["intenciones"]:
        fam = ", ".join(f"`{e}`" for e in i["escenas"])
        lineas.append(f"| {i['id']} | {fam} |")
    return "\n".join(lineas) + "\n"


def parsear_tabla_prosa(texto):
    """{id: [escenas]} de la tabla marcada en intencion-escena.md, o {}."""
    if MARCA_TABLA_INI not in texto or MARCA_TABLA_FIN not in texto:
        return {}
    bloque = texto.split(MARCA_TABLA_INI, 1)[1].split(MARCA_TABLA_FIN, 1)[0]
    out = {}
    for fila in bloque.splitlines():
        fila = fila.strip()
        if not fila.startswith("|"):
            continue
        celdas = [c.strip() for c in fila.strip("|").split("|")]
        if len(celdas) < 2:
            continue
        inten, fam = celdas[0], celdas[1]
        if inten.startswith("-") or inten.lower().startswith("intencion"):
            continue
        inten = inten.split("/", 1)[0].strip()
        escenas = re.findall(r"`([^`]+)`", fam)
        if inten and escenas:
            out[inten] = escenas
    return out


def diff_tabla_prosa(texto, datos=None):
    """Problemas si la prosa §2b no coincide con repertorio.json."""
    datos = datos or cargar()
    esperada = {i["id"]: list(i["escenas"]) for i in datos["intenciones"]}
    if MARCA_TABLA_INI not in texto or MARCA_TABLA_FIN not in texto:
        return ["references/intencion-escena.md: faltan los marcadores "
                f"{MARCA_TABLA_INI} / {MARCA_TABLA_FIN} alrededor de la tabla §2b"]
    hallada = parsear_tabla_prosa(texto)
    malos = []
    for k in sorted(set(esperada) - set(hallada)):
        malos.append(f"tabla §2b: falta la intención '{k}' "
                     f"(familia: {', '.join(esperada[k])})")
    for k in sorted(set(hallada) - set(esperada)):
        malos.append(f"tabla §2b: intención '{k}' no está en repertorio.json "
                     f"(¿fantasma? cabecera es global del plan, no escena)")
    for k in sorted(set(esperada) & set(hallada)):
        if hallada[k] != esperada[k]:
            malos.append(
                f"tabla §2b '{k}': prosa={hallada[k]} json={esperada[k]}")
    return malos


def reescribir_tabla_prosa(texto, datos=None):
    """Sustituye el bloque marcado por la tabla derivada del JSON."""
    if MARCA_TABLA_INI not in texto or MARCA_TABLA_FIN not in texto:
        return texto
    tabla = tabla_markdown(datos)
    pre, resto = texto.split(MARCA_TABLA_INI, 1)
    _, post = resto.split(MARCA_TABLA_FIN, 1)
    return pre + MARCA_TABLA_INI + "\n" + tabla + MARCA_TABLA_FIN + post


def _leer_plan(ruta):
    with open(ruta, encoding="utf-8") as fh:
        return json.load(fh)


def _otras_dimensiones():
    """El resto del repertorio, DERIVADO de su fuente (nada copiado aquí)."""
    out = {}
    try:
        sys.path.insert(0, os.path.join(BASE, "ffmpeg_tools"))
        from _comun import PALETAS
        out["paletas (ffmpeg_tools/_comun.PALETAS)"] = sorted(PALETAS)
    except Exception as ex:
        out["paletas"] = f"no derivable: {ex}"
    try:
        with open(os.path.join(BASE, "data", "direcciones.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        out["direcciones (data/direcciones.json)"] = [x["id"] for x in d["direcciones"]]
        out["sectores (data/direcciones.json)"] = sorted(d["sectores"])
    except Exception as ex:
        out["direcciones"] = f"no derivable: {ex}"
    try:
        import direccion_arte as DA
        out["tonos (direccion_arte.TONOS)"] = list(DA.TONOS)
        out["modos (direccion_arte.MODOS)"] = list(DA.MODOS)
    except Exception as ex:
        out["tonos/modos"] = f"no derivable: {ex}"
    try:
        import sfx as SFX
        out["sfx (sfx.GENERADORES)"] = sorted(SFX.GENERADORES)
    except Exception as ex:
        out["sfx"] = f"no derivable: {ex}"
    return out


def _resumen_conteos(datos=None, efectos=None, gestos=None, captions=None):
    datos = datos or cargar()
    efectos = efectos if efectos is not None else _cargar_efectos()
    gestos = gestos if gestos is not None else _cargar_gestos()
    captions = captions if captions is not None else _cargar_captions()
    n_esc = len(catalogo())
    n_fx = len(efectos.get("efectos", []))
    n_g = len(gestos.get("tecnicas", []))
    n_cap = len(captions.get("identidades", []))
    n_tec = len(_tecnicas(datos))
    return {
        "n_escenas": n_esc,
        "n_efectos": n_fx,
        "n_gestos": n_g,
        "n_captions": n_cap,
        "n_tecnicas": n_tec,
        "n_opciones": n_esc + n_fx + n_g + n_cap + n_tec,
        "n_intenciones": len(datos.get("intenciones", [])),
    }


def main():
    sys.path.insert(0, os.path.join(BASE, "ffmpeg_tools"))
    from _comun import ayuda_paleta   # el color: el MISMO texto que render_plan --paleta
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog="Color de la pieza — " + ayuda_paleta().replace("%", "%%"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    # El texto de las opciones se dice UNA vez: --json aparece en cinco
    # subcomandos y la puerta exige que toda opcion se explique en --help.
    ayuda_json = "salida en JSON, para leerla desde otra herramienta"

    p = sub.add_parser(
        "listar",
        help="catálogo único por intención (escena+efecto+gesto+caption)",
    )
    p.add_argument("--todo", action="store_true",
                   help="añade paletas, direcciones, tonos, modos y SFX")
    p.add_argument("--solo-escenas", action="store_true",
                   help="solo el subset del motor de planes (compat)")
    p.add_argument("--json", action="store_true", help=ayuda_json)

    p = sub.add_parser("sugerir", help="elige del catálogo único")
    p.add_argument("--intenciones", default="",
                   help="lista separada por comas; si se omite, hace falta --pedido")
    p.add_argument("--pedido", default="",
                   help="prosa del brief: puntúa opciones; solo, top-N del catálogo")
    p.add_argument("--limite", type=int, default=5, help="top-N con --pedido sin intenciones")
    p.add_argument("--completo", action="store_true",
                   help="con --intenciones, rota también efectos/gestos/captions")
    p.add_argument("--anterior", action="append", default=[],
                   help="plan.json de una pieza anterior; se repite y sus tipos se evitan")
    p.add_argument("--evitar", default="",
                   help="ids de tipos que no deben salir, separados por comas")
    p.add_argument("--semilla", type=int, default=0,
                   help="semilla de la rotación: la misma semilla da la misma mano")
    p.add_argument("--json", action="store_true", help=ayuda_json)

    p = sub.add_parser("resolver", help="id/alias → motor interno y cómo producir")
    p.add_argument("--id", required=True,
                   help="apertura | orbit | offset-delay | cap-rail-karaoke | …")
    p.add_argument("--json", action="store_true", help=ayuda_json)

    p = sub.add_parser("cobertura", help="cobertura de un plan contra escenas + no_aplica")
    p.add_argument("planes", nargs="+",
                   help="uno o mas plan.json contra los que medir la cobertura")
    p.add_argument("--json", action="store_true", help=ayuda_json)

    p = sub.add_parser("validar", help="integridad del catálogo único")
    p.add_argument("--json", action="store_true", help=ayuda_json)

    a = ap.parse_args()

    if a.cmd == "validar":
        malos = validar()
        counts = _resumen_conteos()
        if a.json:
            print(json.dumps({"problemas": malos, **counts}, ensure_ascii=False, indent=1))
        elif malos:
            print("REPERTORIO CON PROBLEMAS:")
            for m in malos:
                print(f"  - {m}")
        else:
            print(
                f"REPERTORIO VALIDO: {counts['n_opciones']} opciones "
                f"({counts['n_escenas']} escenas + {counts['n_efectos']} efectos + "
                f"{counts['n_gestos']} gestos + {counts['n_captions']} captions + "
                f"{counts.get('n_tecnicas', 0)} tecnicas) "
                f"en {counts['n_intenciones']} intenciones "
                f"— una sola superficie de elección"
            )
        return 1 if malos else 0

    if a.cmd == "listar":
        datos = cargar()
        efectos, gestos = _cargar_efectos(), _cargar_gestos()
        captions = _cargar_captions()
        counts = _resumen_conteos(datos, efectos, gestos, captions)
        if a.solo_escenas:
            fams = familias(datos)
            salida = {"intenciones": fams, **counts}
        else:
            salida = {
                "intenciones": {
                    i["id"]: opciones(i["id"], datos, efectos, gestos, captions)
                    for i in datos["intenciones"]
                },
                **counts,
            }
        if a.todo:
            salida["otras_dimensiones"] = _otras_dimensiones()
        if a.json:
            print(json.dumps(salida, ensure_ascii=False, indent=1))
        else:
            for inten, filas in salida["intenciones"].items():
                if a.solo_escenas:
                    print(f"{inten}: {', '.join(filas)}")
                else:
                    bits = [f"{o['id']}[{o['motor']}]" for o in filas]
                    print(f"{inten}: {', '.join(bits)}")
            print(
                f"catálogo único: {counts['n_opciones']} opciones "
                f"({counts['n_escenas']} escenas + {counts['n_efectos']} efectos + "
                f"{counts['n_gestos']} gestos + {counts['n_captions']} captions + "
                f"{counts.get('n_tecnicas', 0)} tecnicas)"
            )
            for k, v in salida.get("otras_dimensiones", {}).items():
                print(f"{k}: {v if isinstance(v, str) else ', '.join(map(str, v))}")
        return 0

    if a.cmd == "sugerir":
        pedido = (a.pedido or "").strip()
        ints = [s.strip() for s in a.intenciones.split(",") if s.strip()]
        if not ints and not pedido:
            print("ERROR: hace falta --intenciones y/o --pedido")
            return 1
        if not ints and pedido:
            hits = sugerir_pedido(pedido, limite=a.limite)
            if a.json:
                print(json.dumps({"hits": hits}, ensure_ascii=False, indent=1))
            else:
                if not hits:
                    print("sin coincidencias; prueba listar o un id del catálogo",
                          file=sys.stderr)
                    return 1
                for o in hits:
                    print(f"{o['id']}\t{o['motor']}\t{o.get('firma') or o.get('ocasion', '')}")
                    if o.get("producir"):
                        print(f"  producir: {o['producir']}")
            return 0 if hits else 1
        evitar = {t.strip() for t in a.evitar.split(",") if t.strip()}
        doms = []
        for ruta in a.anterior:
            viejo = _leer_plan(ruta)
            evitar.update(t for t in tipos_de(viejo) if t)
            doms.append(dominante(viejo))
        try:
            mano = elegir(ints, evitar=evitar, semilla=a.semilla,
                          completo=a.completo, pedido=pedido or None)
        except ValueError as ex:
            print(f"ERROR: {ex}")
            return 1
        if a.json:
            print(json.dumps({"mano": mano, "evitados": sorted(evitar),
                              "dominantes_anteriores": doms}, ensure_ascii=False, indent=1))
        else:
            for m in mano:
                extra = (" (reutilizada: toda la familia se evitaba; "
                         "si el argumento no la pide, sube la semilla)") if m["reutilizada"] else ""
                etiqueta = m["opcion"]
                print(f"{m['intencion']}: {etiqueta} [{m['motor']}]{extra}")
                if m.get("producir") and m["motor"] != MOTOR_ESCENA:
                    print(f"  producir: {m['producir']}")
            if doms:
                print(f"evitando tipos de la(s) pieza(s) anterior(es); "
                      f"dominante(s): {', '.join(d or '?' for d in doms)}")
        return 0

    if a.cmd == "resolver":
        r = resolver(a.id)
        if not r:
            print(f"ERROR: opción desconocida: {a.id}", file=sys.stderr)
            return 1
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f"{r['id']} · motor={r['motor']}")
            if r.get("firma"):
                print(f"  firma: {r['firma']}")
            if r.get("intenciones"):
                print(f"  intenciones: {', '.join(r['intenciones'])}")
            if r.get("producir"):
                print(f"  producir: {r['producir']}")
            if r.get("ocasion"):
                print(f"  cuando: {r['ocasion']}")
            if r.get("no_usar"):
                print(f"  no_usar: {r['no_usar']}")
            if r.get("pedido"):
                print(f"  pedido: {r['pedido']}")
            perillas = r.get("perillas") or []
            if perillas:
                print("  perillas: " + ", ".join(str(p) for p in perillas))
            if r.get("preferir"):
                print(f"  preferir: {r['preferir']}"
                      + (f" · nativo: {r['nativo']}" if r.get("nativo") else ""))
            if r.get("motor_produccion"):
                print(f"  motor_produccion: {r['motor_produccion']}"
                      + (f" / {', '.join(r['motores_alt'])}" if r.get("motores_alt") else ""))
        return 0

    if a.cmd == "cobertura":
        planes = [_leer_plan(r) for r in a.planes]
        r = resumen(planes)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f"tipos usados: {r['n_tipos']}/{r['n_catalogo']} del catálogo "
                  f"({r['pct_catalogo']}%) — {', '.join(f'{k}×{v}' for k, v in sorted(r['tipos_usados'].items()))}")
            print(f"intenciones cubiertas: {', '.join(r['intenciones_cubiertas']) or 'ninguna'}")
            for i in r["intenciones_sin_tocar"]:
                if i["declarada_no_aplica"]:
                    print(f"sin tocar (declarado no_aplica): {i['id']} — {i['motivo']}")
                else:
                    print(f"sin tocar (SIN DECLARAR): {i['id']} — familia: {', '.join(i['familia'])}; "
                          f"si no aplica, decláralo en el plan: \"no_aplica\": {{\"{i['id']}\": \"<por qué>\"}}")
            print(f"escenas sin usar en esta(s) pieza(s): {', '.join(r['escenas_sin_usar'])}")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
