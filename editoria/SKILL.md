---
name: editoria
description: 'Creates, edits, summarizes, and improves videos (.mp4, .mov, .webm, .srt) including animated meeting summaries, kinetic typography, plan-driven ads, cinematic films, and vertical social clips for any brand or in free mode. Also designs the sound: voice-over, music and sound effects, mixed and measured. Use when the user asks to "make me a video", "summarize this meeting", "edit this ad", "improve this video", "create a reel", "make one like this video", "add music to it", "add a voice-over", "dub it", "add sound effects", to write the on-screen copy or script of a video, or to check a rendered video before delivery. Do NOT use for static images, text-only PDF summaries, or document editing.'
license: MIT
compatibility: 'Python 3.9+, FFmpeg, Pillow, NumPy; optional ElevenLabs API and Node 18+ for Remotion or HyperFrames'
metadata:
  author: Jaime Andrés Restrepo
  version: 1.11.5
  category: video-editing
  tags: [video-editing, motion-graphics, ffmpeg, animation]
---

# EditorIA

Swiss Army knife for creating dynamic, professional videos of any kind, for any brand or in free mode. Every deliverable must look fluid, intentional, and festival-grade. Produces animated summaries, kinetic typography, plan-driven ads, cinematic films, and vertical social pieces across Windows 10/11, macOS (Intel and Apple Silicon), and Linux (see `references/instalacion.md`).

## Critical

- **Language rule**: Respond to the user in the exact language the user writes in. `SKILL.md` is written in English for global routing; `plan.json` keys, `references/*.md` and the CLIs keep their canonical Spanish identifiers. Content (transcripts, captions, voice-overs) works in any language, and the default TTS voice matches the user's. Full policy in `references/i18n.md`.
- **White-label brand rule**: Identity is never hardcoded in code; it lives in a brand pack (`brand/*.json`, spec in `references/brand-packs.md`).
  - When the user names a brand, load its pack (`brand/dragonjar.json` is the included example). The pack fixes colors, fonts, logos, voices, and rules; the brief provides the content.
  - When the user does not name a brand, use free mode: **choose the palette, don't inherit one**. Pick one from the catalog in `references/paleta.md` according to the brief (topic, sector, emotion) and color theory, declared as `"paleta": "{nombre}|#RRGGBB[:claro]"` or `--paleta` (a user hex is the accent; contrast is checked and corrected). Without a palette the engine uses `electrico`; never the example pack's red.
  - Brand pack always wins over a palette. Never invent brand identity.
- **Pre-render validation**: CRITICAL: Before calling `scripts/render_plan.py`, verify:
  - Environment capabilities pass via `python scripts/check_env.py` (`references/capacidades.md`).
  - Every scene `from`/`to` window and `voz` duration passes `python scripts/auditar_plan.py plan.json`.
  - The copy passes `python scripts/lint_copy.py plan.json`: text that the engine cannot place is a render defect, and copy that reads as generated is a quality defect (`references/copy.md`).
  - No credentials or API keys appear in `plan.json` or `brand/*.json` (`$ELEVENLABS_API_KEY` is read from `~/.secrets.env`): `auditar_plan.py` fails with an ERROR if it finds one.
- **Best-result rule**: the bar is the quality of the result, not the comfort
  of the environment. When a piece needs a capability that is not there (3D,
  Remotion, HyperFrames, Canvas, Drawn, local transcription), **say so in the
  first answer**, with the command that installs it, and deliver the best
  version possible meanwhile. Never deliver less in silence: a piece delivered
  without its 3D or without its audio, and nobody told, is an incomplete piece
  (`references/capacidades.md`).
- **Coherence rule**: a piece is one continuous shot, not a list of effects. Declare the camera in the plan (`"camara"`) so it never restarts at a cut, and give the scenes that share a frame the same `"zona"` so the content keeps its place.
- **Paid work rule**: Agree TTS or AI-music work and its expected cost with the user before calling a paid API, record it in the project's `BRIEF.md` (`scripts/proyecto.py`), and treat anything beyond that agreement as the user's decision. After an interruption, resume from the project files and produced material; never pay twice for the same voice or music.

## Motor Selector

| Brief | Motor |
|---|---|
| "What color should this be?" / no brand named | **Palette**: `references/paleta.md` (free-mode catalog and color rules; declare as `"paleta"` in the plan or `--paleta`) |
| "Where is X documented?" / what does this word mean | **Map**: `references/mapa.md` (the index: one canonical source per idea, the reading path per task) + `references/glosario.md` (the vocabulary) |
| Resume, continue, or pick up a video project | **Memory**: `python scripts/proyecto.py {carpeta}` (BRIEF, TRATAMIENTO, PROGRESO, TIMELINE; never overwrites) |
| "Is this piece good enough to ship?" | **Awards gate**: `python scripts/puntuar.py final.mp4 --plan plan.json` (four axes measured, four of judgment, gate: no axis under 4 and mean 4.3) |
| "Which scene / effect / gesture / caption fits this idea?" / "don't repeat the last piece's route" | **Repertoire**: `scripts/repertorio.py listar/sugerir/resolver/cobertura/validar` (one catalog: intent → option → motor; the index is `references/intencion-escena.md`) |
| Write or check the on-screen copy | **Copy**: `references/copy.md` + `scripts/lint_copy.py` (authored before the plan, checked against the engine's auto-fit) |
| Check the piece before delivering | **Gate**: `scripts/qa_entrega.py` (plan, copy, render, spec and motion in one verdict) |
| Ad with scenes and narration | **Plan**: `plan.json` + `scripts/render_plan.py` (46 scene types in `references/escenas.md`; portable concepts in `references/escenas-extendidas.md`) |
| Meeting or transcript summary | **Composition**: pick the moments (`references/scoring-shorts.md`) + styles (`references/estilos.md`), then the create path (Step 1→5) or the edit path (Step 6); the v2 pipeline is legacy |
| Cinematic film 16:9 | **Cine**: recipes in `references/cine.md` (with brand pack: `scripts/film_marca_v2.py` or `scripts/film_marca.py`) |
| See what the engine can draw (the 46 scene types) | **Gallery**: `scripts/galeria.py` (renders every scene of the catalog) |
| See all repertoire options as one video (scenes + effects + gestures + captions + techniques) | **Repertoire catalog**: `scripts/catalogo_repertorio.py -o /tmp/catalogo-128` (`demo_de`; no empty cards) |
| Keep the counts of the skill true | **Counts**: `scripts/actualizar_conteos.py` (rewrites the numbers the prose publishes; `--check` only reports) |
| Compile videos into a reel | **Reel**: `scripts/compilar_reel.py` (cuts the best moment of each) |
| Check the skill is still a system | **Map**: `scripts/auditar_mapa.py` (every reference reaches its canonical, every script is findable) |
| Keep the installed copy in sync | **Install**: `scripts/install_skill.py` (creates a portable link or copy without overwriting user files); `scripts/sincronizar_instalada.py --replace` explicitly authorizes syncing an independent copy and cleaning its cache |
| Quick kinetic card (one phrase) / clip assembly with music / trim or adapt a video | **Quick**: recipes `quick-kinetic` / `quick-montage` / `quick-cut` in `references/modos-rapidos.md` |
| Vertical short from a long video | **Shorts**: `shorts-plan.json` (schema in `references/shorts-plan-schema.md`) + `scripts/ffmpeg_tools/shorts_plan.py` |
| Real video + animation complementing it | **Hybrid**: `references/modos-produccion.md` (bridges, layers, continuity) |
| Existing video + background music | `scripts/musica.py musiconly` then `scripts/ffmpeg_tools/loudness.py` (Step 4 closes the mix; without loudness the gate fails ~−18 LUFS) |
| Video + voice-over + music with ducking | Step 4: `mezclar_audio.py` → `loudness.py` (music ducks under voice; `musica.py mix` alone is not the delivery path) |
| Clip editing (join, cut, fade, PiP, split screen, GIF, etc.) | **Montaje**: `scripts/ffmpeg_tools/montaje.py` (19 operations in `references/montaje.md`) |
| Copy that writes itself word by word, a dial that fills, a record of what is confirmed | **Scenes**: `references/escenas.md` (`frase`, `constancia`, `gauge` with `forma: "anillo"`) |
| Type over real footage (the typography ON the video, with depth) | **Compose**: `scripts/ffmpeg_tools/componer.py` (the blur mask comes from the layer's ALPHA: the background defocuses ONLY behind the type) |
| "Make one like this video" / clone or adapt a reference (file or link) | **Reference**: Step 7 below + `references/referencia-video.md` (project memory, ingestion, word-labeled grids, ANALYSIS/TIMELINE, transformation lenses) |
| Podcast, street interview, ranking, talking head, explainer, narration, short drama, music or lyric video | **Formats**: `references/formatos.md` (what carries each format), combined with the motor that renders it |
| New piece with no brand pack, or a piece that looks generic / "AI-made" | **Art direction**: Step 2 + `references/direccion-de-arte.md` (idea from the subject, dealt directions, tells registry) |
| "Make it bolder / calmer / simpler", polish, animate, retype, recolor, adapt | **Passes**: `references/pasadas.md` (scoped refinements that change only what was named) |
| Verify deliverable against platform spec | **Delivery**: `scripts/ffmpeg_tools/delivery_check.py final.mp4 --platform reels` (specs in `scripts/ffmpeg_tools/_delivery.py`; CLI contract in `references/cli-contract.md`) |
| Complex programmatic animation | **Remotion**: `references/remotion.md` |
| Deterministic HTML piece or data re-render | **HyperFrames**: `references/hyperframes.md` |
| 3D object, product or scene as material | **3D**: `references/3d.md` (Blender via MCP, or a reference image rebuilt as Three.js code; it enters as an alpha overlay) |
| Painted material: watercolor, brush strokes, generative doodle, lyric video | **Canvas**: `references/canvas.md` (p5.js + Chrome headless) |
| Hand-drawn character animation, rotoscope, sand animation, pop-up paper | **Drawn**: `references/dibujado.md` (whole redrawn poses, exposure sheets, the five looks; the kit is cloned and declared, never vendored) |
| Hand-drawn strokes / whiteboard overlay (smooth paths, PNG with alpha) | **Hand draw**: `references/hand-draw.md` + `scripts/hand_draw.py` (offline Pillow path; live camera capture needs MediaPipe — declare it) |
| Math / algorithm explainer (Manim), numbered hand-drawn still (yang0/handraw-style), or CPU draw-on stills | **Same repertoire** (`manim` / `handraw-estilo` / `pintura-cpu`): `repertorio.py sugerir` → `motores_externos.py receta --id …` (clone-on-demand; never a parallel menu. Handraw keeps yang0 attribution. Detail: `references/motores-externos.md`) |
| Diagram of a system (architecture, flow, data, sequence) | **Diagram**: `references/diagramas.md` (one self-contained HTML+SVG, branded from the pack) |
| "Make it look like flat vector / Bauhaus / pixel art / cyberpunk HUD" | **Styles in code**: `references/estilos-codigo.md` (the 15 motion-design styles: signature, techniques, the engine that serves each; plus the cinema catalogue) |
| One-shot motion graphics film | **Prompts**: `references/prompt-motion-graphics.md` (Familia 7) + `references/recetas-ai-video.md` (§7) |
| Animate a scene, a logo, a title, or one element | **Animation selector**: `references/animacion.md` §0 (what fits when, and how each one is requested), then the technique's reference |
| Soft UI / face-track overlays / animated captions (stagger, orbit, karaoke, matte-behind-face…) | **Same repertoire**: `scripts/repertorio.py sugerir --pedido "…"` then `resolver --id …` (produce via the option's motor; never vendor repos nor add captions to `SCENES`. Chain and rules: `references/flujo-talking-head.md`; detail in `motion-ui.md`, `efectos-talking-head.md`, `captions-identidades.md`) |
| Apply a brand correctly (assets, logo, colors, type, placement, never deform) | **Brand checklist**: `references/brand-packs.md` (assets exist, no redraw, no stretch, contrast verified, incomplete pack declared — never invented) |
| Viralizar: prepare a piece to be discovered and shared | **Publish flow**: `references/share-copy.md` (moment, triple hook, burned captions, platform spec, hook×body variantes, poster, share copy), ending at the same gate |

Complete skill architecture map: `references/arquitectura.md`.

**Every row above ends at the gate.** Whichever row you pick, the deliverable
goes through `scripts/qa_entrega.py` and the awards rubric before it ships:
Step 5 for an animated piece (with `--plan`), Step 6 for an edited one
(without).

## Instructions

`references/mapa.md` is the index of this skill: 76 references with one canonical source per idea, the reading path for each kind of task, and the rule that no file is an island. Read it before anything else, and when a rule seems to live in two places. The skill's own vocabulary (mancha, spot, remate, hold, pack, gate) is in `references/glosario.md`.

**Two paths. Pick one before you touch a file:**

| the user wants | go to |
|---|---|
| **create** a video (ad, explainer, resumen, short, film) | **Step 1 → Step 5** below: environment, project memory, plan, render, audio, QA |
| **edit** footage they already have (trim, captions, music, remix, clone a reference) | **Step 6** (footage and transcripts) or **Step 7** (clone a reference) — the plan of Steps 2-4 is only for the parts you *animate*, and `scripts/ffmpeg_tools/montaje.py` does the rest |

Both paths end at the **gate**: nothing ships without `scripts/qa_entrega.py` and the awards rubric. The create path measures composition from the plan (`--plan`); the edit path has no plan, so the gate runs on the render and axis 4 is judged by eye.

### Step 1: Validate Environment and Capabilities

Check available binaries, fonts, and Python libraries before planning or rendering (`references/capacidades.md`). The tools the AGENT itself has connected are capabilities too — and the inventory is the agent's, not the skill's: `references/herramientas-agente.md` says how to identify what you actually have, what each one is for, what it delivers, and what to do when the agent does not have it (say so, never degrade in silence).

```bash
python scripts/check_env.py
```

Expected output: `ENTORNO LISTO` (or a clear diagnostic listing any missing optional dependency and its fallback).

### Step 2: Open the Project Memory, Then Author the Plan

A project is a folder with a memory: `BRIEF.md` (what was asked, the facts, the limits, the agreed budget), `TRATAMIENTO.md` (the creative answer), `PROGRESO.md` (where we are now) and `TIMELINE.md` (what happens when). It is what lets the work resume in another conversation without redoing it or paying twice for the same voice.

```bash
python scripts/proyecto.py {carpeta}
```

Run it before writing the plan and again whenever the brief changes. It never overwrites (`references/auto-mejora.md`).

Before the plan, decide the look instead of defaulting to it (`references/direccion-de-arte.md`): inventory what only this subject has, write the argument as claims with proof (a scene with no claim is deleted), pick the mode (persuade, explain, demonstrate, experience), then deal directions and choose one. `python scripts/direccion_arte.py repartir --brief "video de ciberseguridad" --sector ciberseguridad --tono demo --modo explicar --tiene capturas` deals three; `elegir ID --out FOLDER` writes `SISTEMA.md` (the durable visual decisions) and, when the motor composes it, `estilo.json` (a style pack usable with `--brand`). Fill in the idea sentence and pass the competitor test before building. The user's brief and any brand pack always win over the dealt direction.

Then author the plan: write `plan.json` following `references/plan-video.md` (46 scene types, absolute times, optional `at` per element, `voz` field per scene when narrated). Pick the tone first (`references/tonos.md`). For **hook + narrative thread + retention**, follow the single source `references/dramaturgia.md` (gancho in 0–3 s, `siguiente` on every non-final scene, one arc template, anti-flatness) — do not invent a parallel checklist. See `scripts/escenas_muestra.json` for one sample of each scene type, and `scripts/demo_plan.json` for a six-scene piece with `siguiente` on every non-final scene and a piece-level `camara` (worked example, not a second catalog).

Before writing the scenes, write the argument: one claim per scene with the proof that carries it, in plain text (`references/copy.md` §1), then the bridge to the next scene (`siguiente`). The order of that list is the order of the video, and it is what keeps a piece from falling into the stock sequence.

Then pick from the **one catalog by intent, not by provenance**: `references/intencion-escena.md` is the reverse index (what the client asks for → which option → how to produce). `scripts/repertorio.py` is the single choice surface (plan scenes + face-track overlays + UI gestures + caption identities); motors are metadata on the option. `scripts/demo_plan.json` is one worked example, not the template — deal the hand first, then let the argument adjust it. For any option, `repertorio.py resolver --id …` says how to produce.

```bash
python scripts/repertorio.py sugerir --intenciones gancho,dato,proceso,cierre --anterior ../previous-piece/plan.json
python scripts/repertorio.py sugerir --pedido "reels orbitando mi cara / cascada suave de cards"
python scripts/repertorio.py resolver --id orbit
```

`sugerir --intenciones` rotates each intent's **plan-scene** family by default (same `--semilla`, same hand) and avoids previous pieces' types; `--pedido` scores the full family; `--completo` rotates it. When a family is exhausted it says so (`reutilizada`). Declare intents and `no_aplica` in the plan; verify with `python scripts/repertorio.py cobertura plan.json`. Audit against the previous piece too — without `--anterior` the auditor sees only inside this piece:

```bash
python scripts/auditar_plan.py plan.json --anterior ../previous-piece/plan.json
```

It warns `poco-repertorio` (a piece with few types), `ruta-repetida` (it repeats the previous one's route) and `intencion-sin-escena` / `intencion-olvidada` (declared intents uncovered or undeclared).

If you delegate a part (a scene, a block, a batch of scenes to a subagent or to a later pass), the order is written first: `references/brief.md` is the contract of that part — what, where, with what, with what budget, how it is reviewed before it counts as done, and what comes back. Its ownership rule is the one that keeps the parts talking: a missing helper is written private, a bug in a shared file is reported, not silently patched.

```bash
python scripts/auditar_plan.py plan.json
python scripts/speech_estimate.py plan.json
python scripts/lint_copy.py plan.json
```

Expected output: `PLAN VALIDO` (the script prints `OK · PLAN VALIDO: N escenas auditadas` when there are zero findings). Warnings only still exit 0 and are listed (decide or declare `tells_ok`); exit 1 only on ERROR. Then `COPY: 0 fallos` from `lint_copy.py` (failures mean the engine cannot place the text, or the plan asks for more than the engine draws).


### Step 3: Render Video with Fluidity Motor

Render the plan with spring physics, live backgrounds, and 180-degree shutter motion blur (`references/animacion.md`, `references/fluidez.md`). Use `--blur 1` for fast drafts and `--blur 5` for final delivery. Re-running without `--force` resumes interrupted renders incrementally. When the video is encoded, the render deletes its temporary `{out}.frames/` PNGs (~1.5 GB per minute at 1920x1080) so a batch does not fill the disk; pass `--conservar-frames` to keep them.

Look before you pay: the final frame is a pure function of time, so `--preview 0,2.5,5` composes just those instants and writes a contact sheet of the PLAN (one frame per instant, not the 600 of the video). It is the cheap way to check the first frame, a key scene and the last one.

```bash
python scripts/render_plan.py plan.json --preview 0,2.5,5
```

```bash
python scripts/render_plan.py plan.json -o out.mp4 --blur 5
```

Timing: `--blur 5` composes every frame 5 times — on a modest VM a ~60 s piece takes several minutes (the render prints progress with ETA; re-running without `--force` resumes). The delivery gate (`qa_entrega.py`) on a ~60 s piece takes minutes too: it announces each step and its elapsed time, so run it in the background rather than under a short shell timeout.

Expected output: `out.mp4` rendered at 1080x1920 @30fps (vertical) or 1920x1080 @30fps (horizontal), H.264 `yuv420p`.

### Step 4: Synthesize Voice-Over, SFX, and Music

When the brief includes narration, synthesize voice-over (`references/sonido.md`), align words if needed, generate or select music, and **place the sound effects**. The plan declares the SFX cues (`references/plan-video.md`); `scripts/mezclar_audio.py` resolves each anchor to its instant and mixes voice + ducked music + SFX into the final track (`references/audio.md`).

```bash
python scripts/sfx.py -o assets/sfx/                          # pack de efectos (una vez)
python scripts/voz_off.py plan.json -o voz.mp3 --guion guion.txt   # un segmento por escena + el guion hablado
# sin API key (maqueta; dilo al usuario): python scripts/voz_local.py plan.json -o voz.wav --guion guion.txt
python scripts/alinear.py voz.mp3 guion.txt -o voz.palabras.json
python scripts/musica.py gen --prompt "modern upbeat electronic" --dur 30 -o mus.mp3
# sin API key: python scripts/musica.py cama -o mus.wav --dur 30 --bpm 100
python scripts/beat_grid.py mus.mp3 --json grid.json          # para anclar por beat y por pico
# el camino inverso: si el BEAT se autora primero, la musica nace de el
python scripts/beat_file.py --bpm 120 --duracion 30 -o beat.json  # el beat se autorea primero
python scripts/mezclar_audio.py plan.json --video out.mp4 \
    --voz voz.mp3 --voz-palabras voz.palabras.json \
    --grid grid.json --pack assets/sfx --musica mus.mp3 -o mezclado.mp4
python scripts/medir_mezcla.py -v voz.mp3 -m mus.mp3          # jerarquía de pistas, no el master
python scripts/medir_silencios.py mezcla.wav --exigir             # silencios antes del giro (2 desde 20 s)
# subtítulos (reels/tiktok/shorts): quemar ANTES del loudness; un solo archivo final
python scripts/ffmpeg_tools/caption.py mezclado.mp4 --palabras voz.palabras.json --karaoke --animate pop --plan plan.json -o con_sub.mp4
python scripts/ffmpeg_tools/loudness.py con_sub.mp4 -o final.mp4 -I -14 --tp -1.5
# sin subtítulos: loudness.py mezclado.mp4 -o final.mp4 ...
```

For a narrated social piece the captions are part of the piece: burn them from the aligned words (`caption.py --palabras ... --karaoke --plan plan.json`: cues stay in the reserved bottom band) and declare `"subtitulos": true` in the plan — the delivery gate asks for that declaration on reels/tiktok/shorts. Without an API key the music bed is procedural and free (`musica.py cama`; details in `references/sonido.md`). **Gate the deliverable** (`final.mp4`), never an intermediate (`mezclado.mp4` / a pre-loudness caption file).

**The loudness step is part of the mix, not an extra**: the mixer sums voices, music and cues but does not normalize, so `loudness.py` closes the pipeline — run it on the file you deliver, before the gate.

**Without an API key**: `voz_off.py` stops and says so; there is no silent fallback to a robotic voice. `scripts/voz_local.py` does the same job with the same contract, as a **draft** voice (no emotional direction: the system voice cannot read `[slowly]`) — and that is said to the user. See `references/sonido.md`.

### Step 5: Run Quality Assurance and Verify Delivery

Run the delivery gate: it executes every deterministic check in order and returns one verdict (`references/qa-entrega.md`, `references/auto-qa.md`, `references/checklist-qa.md`, `references/coherencia-espacial.md`). Then verify rhythm (`references/ritmo.md`) and score against the 8-axis awards rubric (`references/rubrica-premios.md`).

```bash
python scripts/qa_entrega.py final.mp4 --plan plan.json
```

Expected output: `ENTREGA: aprobada` with zero defects, zero pops, a motion note of 90 or more, the platform spec met, and the composition measured on the plan (letter at rest ≥ 26 px, safe zone not at its floor, no overlapping text). The fade-to-black margin lives in `references/qa-entrega.md`.

The gate ignores the last 0.5 s when checking for black frames: the engine always closes with a fade to black (the last frame is black by design), so without that margin every piece would reject its own ending. Pass `--ignorar-fin 0` to demand that even the last half second has no black.

The awards gate scores the piece on the rubric's eight axes. Four are measured from the render and the plan; four are judgment and the agent answers them by looking at the piece:

```bash
python scripts/puntuar.py final.mp4 --plan plan.json --ejes "1=4,2=5,5=4,7=4"
```

Expected output: the eight axes with their scores, and `GATE: PASA` only when no axis is under 4 and the mean is 4.3 or more.

The delivery gate and the awards gate measure the composition with the **same** engine call (`medir_animacion --plan`), so they cannot disagree about the letter, the safe zone or the overlaps.

The individual checks, when a step fails and you need to look closer:

fix each finding with a scoped pass (`references/pasadas.md`) rather than touching the render with a vague note.

```bash
python scripts/auto_qa.py final.mp4
python scripts/verificar_ritmo.py final.mp4 --plan plan.json
python scripts/ffmpeg_tools/delivery_check.py final.mp4 --platform reels
python scripts/medir_animacion.py --video final.mp4
python scripts/medir_animacion.py --plan plan.json
python scripts/medir_contraste.py
```

`medir_contraste.py` is the exception: it does not look at your piece, it walks the engine's scene **catalog** (the text of each scene against the surface under it). Run it when you touch the engine or a palette, not on every delivery.

### Step 6: Edit Footage You Already Have (transcripts, free pieces, post-production)

When summarizing meetings or editing camera-first footage (`references/video-real.md`; the v2 pipeline in `references/pipeline-resumen.md` is legacy). For a talking-head reel end-to-end (cut → captions → motion → master → publish) follow the single chain in `references/flujo-talking-head.md` — same tools, no parallel skill menus:

1. Extract 6 to 10 verified moments from the transcript using `references/scoring-shorts.md`.
2. Choose the visual language in `references/estilos.md` and camera direction in `references/direccion.md`.
3. Apply post-production as needed, in the chain's order (what each tool does: `references/flujo-talking-head.md`): `scripts/ffmpeg_tools/transcribir.py` → `scripts/retakes.py` / `scripts/ffmpeg_tools/silence.py` → `scripts/ffmpeg_tools/aplicar_edl.py` → captions (`scripts/repertorio.py sugerir --pedido "…"`, then `scripts/ffmpeg_tools/caption.py` or `scripts/captions_identidades.py receta`) → optional face-tracked motion (`efectos_talking_head.py receta`) → `scripts/beat_grid.py`, `scripts/beat_sync.py`, `scripts/chapters.py`, `scripts/poster_frame.py`, `scripts/ffmpeg_tools/thumbnail.py` (`references/thumbnails.md`). Burn captions **before** loudness.
4. Prepare companion caption in `share-copy.txt` per `references/share-copy.md` and log new production findings via `python scripts/registrar_aprendizaje.py --titulo "Que aprendimos" --detalle "Lo que se vio y por que"` (`references/auto-mejora.md`, `references/lecciones-produccion.md`).
5. **Close at the gate**, like the create path. An edited piece ships on the same terms as an animated one:

```bash
python scripts/qa_entrega.py final.mp4
python scripts/puntuar.py final.mp4 --ejes "1=4,2=4,4=4,5=4,7=4"
```

Without `--plan` the gate checks the render (black frames, freeze, flashes), the platform spec (resolution, fps, duration, loudness, true peak) and the motion coherence (pops, jerks); with `--plan` it also measures letter size, safe zone and overlaps. An edit has no plan, so **axis 4 is judged by eye** — pass it in `--ejes` (`4=4`), don't leave it out.

### Step 7: Clone or Adapt a Reference Video

This is the other half of the editing path: the user brings a video (file or link) and wants "one like this" (`references/referencia-video.md`):

1. Open the project memory: `python scripts/proyecto.py {folder} --referencia {file or url}` creates `BRIEF.md`, `TRATAMIENTO.md`, `PROGRESO.md` and a `TIMELINE.md` per reference (never overwrites) and prints the next commands.
2. Ingest: `python scripts/clonar_video.py analizar --url "{url}" -o referencias/{name}` (download via `scripts/referencia.py`, metadata, audio, cuts, draft `ANALYSIS.md`, `plantilla.json`).
3. Make time visible: `python scripts/alinear.py fuente.mp4 -o fuente.palabras.json` (no script = word-timed transcript), then `python scripts/contact_sheet.py --video fuente.mp4 --cada 1 --palabras fuente.palabras.json --filas 4 -o hoja.png` (spoken words under each tile; `--alrededor "{phrase}"` for a passage, `--todos-los-frames` for motion).
4. Read the whole piece and each visual/sound system (content, placement, entry, behavior, persistence, exit, what it does for the viewer) into `ANALYSIS.md` and `TIMELINE.md`.
5. Transform: keep each element's role, recreate its form for the new person, product or language; anchor events to the new script's words, not the old seconds. Then build with Steps 2-5, compare source and result by function at corresponding words, and close at the gate (`qa_entrega.py` + `puntuar.py`; see `references/referencia-video.md` §10).

## Output Contract and Success Criteria

- **Resolution and codec**: 1080x1920 @30fps for vertical; 1920x1080 @30fps for horizontal (24fps for cinema pieces). H.264, `yuv420p`, CRF 18-22.
- **Three visual pillars**: Every piece obeys `references/principios.md` (visual coherence, spatial harmony, special effects), `references/tecnicas-video.md`, and `references/tecnicas-reutilizables.md`.
- **Audio and SFX**: Procedural SFX via `scripts/sfx.py` (`click`, `pop`, `drop`, `whoosh`, `ding`, `thud`, `tick`, `swell`), waveform visualization via `scripts/audio_viz.py`, loudness via `scripts/ffmpeg_tools/loudness.py`, pre-TTS duration estimation via `scripts/speech_estimate.py`, voice-over via `scripts/voz_off.py` (ElevenLabs) or `scripts/voz_local.py` (the system voice, no API, a draft).
- **Post-production & Viral Cloning kit**: `scripts/clonar_video.py`, `scripts/referencia.py`, and the `scripts/ffmpeg_tools/` family (each tool is in `references/mapa.md` with what it does).
- **Captions and conversation formats**: `scripts/ffmpeg_tools/caption.py --hablantes "ANA=FFD400,LUIS=4FC3F7"` colors each speaker (prefix `ANA:` in cues or `speaker` from WhisperX) and never mixes speakers in a cue; `scripts/ffmpeg_tools/montaje.py dividir` builds split screens (`references/formatos.md`).
- **Clean workspace**: Save final deliverables in the user-requested output folder, never inside the skill folder.
- **Metrics and validation**:
  - Triggering: >=90% on relevant video requests, 0% on unrelated tasks.
  - Execution: 0 failed tool calls per workflow.
  - Consistency: `python scripts/validate_skill.py` exits 0 (46/46 scenes render, scripts compile, references exist) and unit tests in `scripts/_tests/` (93 suites) pass via `python3 -m unittest discover -s scripts/_tests`.

## Examples

### Example 1: Plan-Driven Product Ad

User says: "Make me a 30-second vertical ad for my SaaS product launch"

Actions:

1. Run `python scripts/check_env.py` to confirm environment capabilities.
2. Deal scenes by intent: `python scripts/repertorio.py sugerir --intenciones gancho,dato,proceso,cierre` (do not pick types from memory), then author `plan.json` per `references/plan-video.md`.
3. Audit timing and voice fit with `python scripts/auditar_plan.py plan.json`.
4. Preview cheap frames, then render: `python scripts/render_plan.py plan.json --preview 0,2.5,5` and `python scripts/render_plan.py plan.json -o ad.mp4 --blur 5`.
5. Run the gate: `python scripts/qa_entrega.py ad.mp4 --plan plan.json`, then `python scripts/puntuar.py ad.mp4 --plan plan.json --ejes "1=4,2=5,5=4,7=4"`.

Result: `ad.mp4` (30s, 1080x1920 @30fps, H.264 `yuv420p`) passing visual and delivery QA.

### Example 2: Animated Meeting Summary

User says: "Summarize this meeting transcript into a vertical video"

Actions:

1. Extract 6 to 10 verified highlights from the transcript (`references/scoring-shorts.md`) with zero invented text.
2. Select the `resumen-animado` style from `references/estilos.md`.
3. Build the sequence per `references/pipeline-resumen.md` and inspect key frames with `scripts/contact_sheet.py`.
4. Close at the gate: `python scripts/qa_entrega.py resumen.mp4` and `python scripts/puntuar.py resumen.mp4 --ejes "1=4,2=4,4=4,5=4,7=4"` (axis 4 by eye: an edit has no plan to measure).

Result: Vertical summary video highlighting verified moments with spring transitions and clean safe zones, approved by the gate.

### Example 3: Add Background Music to an Existing Video

User says: "Add background music to this video"

Actions:

1. Generate music with `python scripts/musica.py gen --prompt "cinematic warm ambient" --dur 30 -o mus.mp3` (without an API key: `musica.py cama`).
2. Mix with fade-out: `python scripts/musica.py musiconly -v video.mp4 -m mus.mp3 -o mezclado.mp4`.
3. Close the mix: `python scripts/ffmpeg_tools/loudness.py mezclado.mp4 -o final.mp4 -I -14 --tp -1.5` (without this step the gate fails ~−18 LUFS).
4. Close at the gate: `python scripts/qa_entrega.py final.mp4` and `python scripts/puntuar.py final.mp4 --ejes "1=4,2=4,4=4,5=4,7=4"`.

Result: `final.mp4` with balanced background music, platform loudness, and gate approval.

### Example 4: Iterate on a QA Defect

User says: "Fix the clipped title in scene 2"

Actions:

1. Adjust the scene copy or renderer layout (`references/reglas-tecnicas.md`) and re-run `python scripts/render_plan.py plan.json -o ad.mp4`.
2. Re-gate the piece: `python scripts/qa_entrega.py ad.mp4 --plan plan.json` (and `puntuar.py` with the same axes as before).
3. Record the lesson with `python scripts/registrar_aprendizaje.py --titulo "Que aprendimos" --detalle "Lo que se vio y por que"`.

Result: Defect resolved, piece re-gated, lesson logged.

## Triggering and Evaluation Tests

Should trigger:

- "make me a video"
- "summarize this meeting into a reel"
- "edit this ad and make it more dynamic"
- "improve this video and add background music"
- "turn this transcript into a vertical short"
- "create a brand bumper"
- "make one like this video, but for my product"
- "turn this podcast into a split-screen clip with colored captions"
- "check this video before I send it to the client"
- "make it viral / prepáralo para TikTok y Reels"
- "put our brand on it (here is the logo)"

Should NOT trigger:

- "edit this document"
- "improve this text"
- "make me a static image"
- "summarize this PDF in text"
- "what video camera do you recommend"

## Troubleshooting

### Error: Render stops mid-way without traceback

Cause: The render process was terminated by a command timeout or memory limit rather than a code error.

Solution:

1. Check if the process is still running with `pgrep -f render_plan`.
2. Re-run `python scripts/render_plan.py plan.json -o out.mp4` without `--force` so incremental frame caching resumes from the last rendered frame.

### Error: Clipped text at frame edges

Cause: Text bypassed auto-fit width limits or used an off-center anchor (`references/reglas-tecnicas.md`).

Solution:

1. Keep auto-fit width `<= 1000px` on 1080px canvases and center with `cx = W / 2`.
2. Verify safe-zone margins with `python scripts/medir_animacion.py` and `references/coherencia-espacial.md`.

### Error: Text renders smaller than the scene next to it

Cause: The scene's content is taller or wider than the safe zone, so the engine
shrinks everything to fit (`references/reglas-tecnicas.md`).

Solution:

1. Give the scene its own `zona` (the box it occupies) so the rest of the piece
   does not get shrunk with it.
2. Re-measure with `python scripts/medir_animacion.py`.

More cases (empty scenes after an FFmpeg overlay, large `.frames` caches): `references/reglas-tecnicas.md`, «Problemas frecuentes».

## Performance Notes

- Take your time to do this thoroughly.
- Quality is more important than speed.
- Do not skip validation steps (`scripts/check_env.py`, `scripts/auditar_plan.py`, `scripts/lint_copy.py`, `scripts/qa_entrega.py`, and `scripts/validate_skill.py`).
