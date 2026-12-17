# Mapa de EditorIA — el índice de la skill

76 referencias, 55 scripts, 21 herramientas de ffmpeg y 95 suites de tests. Este
archivo dice **dónde está cada cosa**, **cuál es la fuente canónica** de cada
idea y **por dónde se entra** según la tarea. Sin este mapa, la skill es un
archivo con piezas sueltas; con el mapa, es un sistema.

Cada referencia lleva al pie a quién pertenece y a sus vecinos:

```
→ Canónico: `references/animacion.md` · Dominio: movimiento · Vecinos: ...
```

Navegar es entonces siempre en los dos sentidos: de cualquier archivo a su
canónico, y del canónico a sus hermanos. `scripts/auditar_mapa.py` verifica
estas tres cosas en cada corrida: que todo sea alcanzable desde `SKILL.md`,
que todo pie apunte a archivos que existen, y que el mapa y los pies no se
contradigan.

## 1. Los dominios y su fuente canónica

| dominio | canónico | qué resuelve | cuándo lo lees |
|---|---|---|---|
| **movimiento** | `animacion.md` | los 12 principios, overshoot medido, curvas, coreografía, cámara, tipografía en movimiento; la elección de qué poner (escena/efecto/gesto) es UNA vía `repertorio.py`; el detalle de gestos UI y overlays con cara es interno (`motion-ui.md`, `efectos-talking-head.md`) | siempre que algo se mueva |
| **estructura** | `principios.md` | la idea, el arco, la dirección, el tono, los lenguajes visuales | antes de escribir el guion |
| **plan** | `plan-video.md` | el schema de `plan.json`, el bloque `datos`, los límites del motor | al escribir el plan |
| **escenas** | `escenas.md` | el catálogo de 46 tipos de escena y sus parámetros | al elegir escena |
| **sonido** | `sonido.md` | voz, música y SFX; el ritmo musical vive en `audio.md`, la capa de efectos en `sfx.md` | al mezclar |
| **copy** | `copy.md` | el texto en pantalla, la aritmética del rótulo, la prueba sin inventarla | al escribir el copy |
| **qa** | `qa-entrega.md` | la puerta de entrega; el loop y sus causas en `auto-qa.md`, la lista humana en `checklist-qa.md`, el gate de premios en `rubrica-premios.md`, la segunda opinión en `references/jurado.md` | antes de entregar |
| **marca** | `brand-packs.md` | cómo se declara una identidad y cómo se aplica a una pieza | cuando hay marca |
| **color** | `paleta.md` | el catálogo de paletas del modo libre y cómo elegir una según el brief | antes de renderizar, si no hay marca |
| **produccion** | `formatos.md` | qué sostiene cada tipo de pieza y los workflows para hacerlas | al elegir el formato |
| **operacion** | `instalacion.md` | instalar, el contrato de las CLIs, los idiomas, el protocolo de mejora | al arrancar o al mantener |
| **herramienta** | `capacidades.md` | con qué cuenta la skill, qué capacidades externas puede necesitar la pieza (3D, Remotion, HyperFrames, trazos a mano) y qué hay que instalar si faltan | al arrancar, y en cuanto una pieza las pida |
| **indice** | `mapa.md` | este índice: dónde está cada cosa y por dónde se entra | cuando no sepas dónde está algo |
| **vocabulario** | `glosario.md` | qué significa cada palabra propia de la skill | cuando una instrucción usa jerga |

## 2. Rutas de lectura por tarea

- **"quiero CREAR un video"** → Step 1-5 de `SKILL.md` (entorno, memoria del
  proyecto, plan, render, audio, puerta) → `formatos.md` (qué formato) →
  `principios.md` (la idea) → `dramaturgia.md` (gancho + hilo) → `copy.md`
  (el texto) → `intencion-escena.md` (qué escena) → `plan-video.md` (el
  schema) → `qa-entrega.md` (la puerta).
- **"quiero EDITAR un video que ya tengo"** → Step 6 o 7 de `SKILL.md` →
  `video-real.md` (el oficio de la edicion) → si es talking-head vertical a
  entrega: `flujo-talking-head.md` (corte→captions→motion→master→publicar) →
  `montaje.md` (las 19 operaciones) → `ritmo.md` → `qa-entrega.md`.
- **"talking-head / reel con captions animados"** → `flujo-talking-head.md` →
  `repertorio.py sugerir` (caption + efecto) → `captions-identidades.md` /
  `efectos-talking-head.md` (detalle) → `share-copy.md` → `qa-entrega.md`.
- **"no entiendo esta instruccion"** → `glosario.md` (la palabra) → `escenas.md` (la escena)
  → `plan-video.md` (el parámetro).
- **"¿esta pieza está lista?"** → `qa-entrega.md` (defectos) → `puntuar.py` (los ocho
  ejes de la rúbrica) → `rubrica-premios.md` (el listón).
- **"quiero clonar este video"** → `referencia-video.md` → `formatos.md` → `copy.md` →
  `qa-entrega.md`.
- **"tengo un video grabado"** → `video-real.md` → `modos-produccion.md` → `montaje.md` →
  `qa-entrega.md`.
- **"necesito un resumen de una reunion"** → `scoring-shorts.md` (elegir los momentos) →
  `estilos.md` (el lenguaje visual) → `qa-entrega.md`. El pipeline v2 con scripts
  propios (`pipeline-resumen.md`) es legacy: para piezas nuevas va el motor.
- **"quiero VOZ en off, música o sonido"** → `sonido.md` (la voz, la música y los
  efectos) → `audio.md` (el ensamblado y la mezcla, con el ducking) →
  `plan-video.md` (el campo `voz` de cada escena) → `qa-entrega.md` (la puerta).
  Es el camino del Step 4 cuando la pieza se está haciendo, y el de los
  pasos 3 y 6 cuando el sonido se le añade a una que ya existe.
- **"el video no se siente bien"** → `qa-entrega.md` (que falla) → `auto-qa.md` (la causa) →
  `fluidez.md` (el motor) → `ritmo.md` (el encadenamiento) → `copy.md` (el texto).
- **"quiero un thumbnail"** → `thumbnails.md` → `checklist-qa.md`.
- **"quiero ANIMAR una escena o un elemento"** → `animacion.md` (§0: qué
  técnica cuándo y cómo se pide) → `scripts/repertorio.py sugerir` (catálogo
  único) → la referencia del motor de la opción
  (`escenas.md` / `efectos_talking_head.py receta` / gesto en `motion-ui.md`
  como detalle / `canvas.md`, `hand-draw.md`, `remotion.md`, `hyperframes.md`,
  `3d.md`, `modos-produccion.md`) → `qa-entrega.md`.
- **"quiero animación de interfaz / soft UI / efecto sobre mi cara"** →
  `scripts/repertorio.py sugerir --pedido "…"` (misma superficie que las
  escenas; no hay menú A vs B) → `resolver --id` → producir con el motor
  de la opción → `qa-entrega.md`. Detalle interno si hace falta:
  `motion-ui.md` / `efectos-talking-head.md`.
- **"quiero VIRALIZAR o publicar un video"** → `share-copy.md` (el flujo
  entero: momento, gancho, subtítulos, plataforma, variantes, poster y
  texto) → `scoring-shorts.md` (el momento) → `tecnicas-video.md` (hooks
  y retención) → `qa-entrega.md`.
- **"mi marca"** → `brand-packs.md` (la spec y el checklist operativo:
  activos, placement, no deformar) → `principios.md` → `copy.md` →
  `qa-entrega.md`.
- **"sin marca"** → `paleta.md` (se elige una paleta según el brief) → `principios.md`.
- **"un video hecho con IA"** → `recetas-ai-video.md` → `prompt-motion-graphics.md` →
  `modos-produccion.md` → `qa-entrega.md`.
- **"hazlo en estilo X" / film MG de una toma** → `estilos-codigo.md` (la firma) →
  `prompt-motion-graphics.md` Familia 7 → `recetas-ai-video.md` §7 (jurado de
  estilo) → `qa-entrega.md`.
- **"se me descuadra el tiempo"** → `ritmo.md` → `sonido.md` (el timing de la voz) →
  `audio.md` (el beat grid).

**Las cinco verticales, como dato y no como prosa.** La skill sirve para
cinco cosas, y estan declaradas en `scripts/data/verticales.json` para que
no se puedan quedar viejas en silencio (en la prosa, una lista se queda
vieja y nadie dice "falta la del sonido"): **crear y animar**, **editar**,
**clonar y resumir**, **el sonido** (voz, música, efectos) y **publicar y
viralizar**. La marca no es una sexta vertical: es transversal — el pack
manda sobre el motor que toque (`brand-packs.md`) — y tiene su ruta arriba. El guard
(`scripts/auditar_mapa.py`) comprueba en cada corrida que cada vertical
tiene su ruta de lectura (la de arriba), acaba en la puerta, llega a
herramientas que **alguien ejecuta de verdad** (según el censo), y que lo
que no se puede medir lo lleva con su motivo **al lado** (un motivo sin
escribir es un tapón).

## 3. El mapa completo

| archivo | qué resuelve | dominio |
|---|---|---|
| `mapa.md` | este índice | indice |
| `glosario.md` | el vocabulario de la skill: qué es cada palabra propia | vocabulario |
| `principios.md` | los principios permanentes (3 pilares, el gusto, la marca) | estructura |
| `dramaturgia.md` | gancho + hilo + retención: plantillas de arco, motivo para la siguiente, anti-planitud | estructura |
| `direccion.md` | el listón medido, los 10 patrones, la dirección de energía | estructura |
| `direccion-de-arte.md` | la dirección de arte: la idea del sujeto, las direcciones repartidas, el registro de tells | estructura |
| `metodo-direccion.md` | del brief a la entrega: referente, tres estructuras, tratamiento, sonido, cierre y entrega, cambiar un estilo sin romperlo | estructura |
| `tonos.md` | la energía creativa de la pieza | estructura |
| `estilos.md` | los lenguajes visuales aprendidos | estructura |
| `estilos-codigo.md` | los catálogos de estilos hechos en código: firmas, técnicas con números y motor | estructura |
| `scene-patterns-from-internet.md` | patrones de escena validados | estructura |
| `plan-video.md` | el schema de `plan.json` y el bloque `datos` | plan |
| `arquitectura.md` | cómo encaja la skill por dentro | plan |
| `shorts-plan-schema.md` | el contrato de `shorts-plan.json` | plan |
| `media-hard-rules.md` | las reglas duras del media-tooling | plan |
| `escenas.md` | el catálogo de 46 tipos de escena | escenas |
| `escenas-extendidas.md` | los conceptos portables del catálogo | escenas |
| `animacion.md` | los 12 principios del movimiento | movimiento |
| `fluidez.md` | el motor: resortes, continuidad, ritmo, personalidad | movimiento |
| `reglas-tecnicas.md` | las reglas duras y los problemas ya resueltos | movimiento |
| `coherencia-espacial.md` | dónde se compone: zona segura, alineación, solapes | movimiento |
| `intencion-escena.md` | el índice inverso: intención → opción del catálogo único → producir | movimiento |
| `ritmo.md` | el ritmo y el encadenamiento (anti-slideshow) | movimiento |
| `tecnicas-video.md` | el catálogo de técnicas 2025-2026 | movimiento |
| `motion-ui.md` | detalle interno de gestos UI (8 técnicas); la elección es `repertorio.py` | movimiento |
| `efectos-talking-head.md` | detalle interno de overlays con cara; la elección es `repertorio.py` | movimiento |
| `sonido.md` | voz, música y SFX | sonido |
| `audio.md` | el ritmo musical: beat grid, anchors, compases | sonido |
| `sfx.md` | la capa de efectos de sonido | sonido |
| `copy.md` | el texto que decide si un video se lee como diseñado | copy |
| `share-copy.md` | el texto que acompaña al video al publicarlo | copy |
| `qa-entrega.md` | la puerta de entrega: ocho comprobaciones con plan (tres sin), un veredicto | qa |
| `auto-qa.md` | el loop de ver, detectar y corregir | qa |
| `checklist-qa.md` | la lista de verificación humana | qa |
| `pasadas.md` | las pasadas de refinamiento: corregir lo nombrado, sin tocar el resto | qa |
| `rubrica-premios.md` | el gate de premios: los 8 ejes | qa |
| `jurado.md` | la segunda opinión: qué se le entrega, qué devuelve y cómo se actúa | qa |
| `brand-packs.md` | cómo se declara y se aplica una identidad | marca |
| `formatos.md` | qué sostiene cada tipo de pieza | produccion |
| `modos-produccion.md` | real, animado e híbrido | produccion |
| `modos-rapidos.md` | recetas para piezas simples | produccion |
| `prompt-motion-graphics.md` | la biblioteca de prompts | produccion |
| `recetas-ai-video.md` | video con IA por código | produccion |
| `cine.md` | films de marca | produccion |
| `video-real.md` | editar grabaciones con personas | produccion |
| `flujo-talking-head.md` | cadena talking-head → corte → captions → master → publicar (una ruta, sin skills-menú) | produccion |
| `captions-identidades.md` | detalle interno de identidades de caption; la elección es `repertorio.py` | produccion |
| `pipeline-resumen.md` | el pipeline del resumen animado | produccion |
| `tecnicas-reutilizables.md` | analizar un video que ya existe | produccion |
| `scoring-shorts.md` | elegir los momentos fuertes | produccion |
| `montaje.md` | la navaja suiza de edición | produccion |
| `thumbnails.md` | craft y workflow de miniaturas | produccion |
| `referencia-video.md` | leer, adaptar y recrear una referencia | produccion |
| `instalacion.md` | instalar en Windows, macOS y Linux | operacion |
| `cli-contract.md` | el contrato de las CLIs | operacion |
| `i18n.md` | los idiomas de la skill | operacion |
| `auto-mejora.md` | el protocolo de mejora de la propia skill | operacion |
| `lecciones-produccion.md` | las lecciones aprendidas en producción | operacion |
| `creditos.md` | el material de terceros estudiado o adaptado, con su licencia | operacion |
| `paleta.md` | el color en modo libre: catálogo y regla de elección | color |
| `capacidades.md` | con qué cuenta la skill y qué falta | herramienta |
| `changelog.md` | qué cambió en cada versión de la skill | operacion |
| `remotion.md` | la integración con Remotion | herramienta |
| `hyperframes.md` | la integración con HyperFrames | herramienta |
| `3d.md` | el 3D como material: Blender por MCP y objeto de referencia a Three.js | herramienta |
| `diagramas.md` | diagramas como HTML+SVG con la marca de la pieza | herramienta |
| `canvas.md` | el motor pictórico (p5.js): acuarela, pincel y doodle generativo | herramienta |
| `tiempo-html.md` | el tiempo en los motores HTML: el kit `assets/js/tiempo.mjs` (espejo del motor), motion blur, trampas y las tres puertas | herramienta |
| `dibujado.md` | la vía dibujada a mano: el método de las poses redibujadas, los cinco looks y el kit | herramienta |
| `hand-draw.md` | trazos a mano: suavizado, overlay con alfa y gestos (sin MediaPipe en la skill) | herramienta |
| `motores-externos.md` | clone-on-demand de manim / handraw-estilo / pintura-cpu (misma superficie repertorio) | herramienta |
| `manim.md` | explicadores Manim CE (capacidad) | herramienta |
| `handraw-estilo.md` | stills con biblioteca yang0/handraw-style (atribución obligatoria) | herramienta |
| `pintura-cpu.md` | stills/draw-on numpy+Pillow sin Node | herramienta |
| `herramientas-agente.md` | las herramientas conectadas del agente y su handoff | herramienta |
| `brief.md` | el contrato de trabajo cuando se delega una parte | plan |

## 4. Las reglas que sostienen el sistema

1. **Una idea, un canonico.** Cada concepto tiene una fuente: el resto de los
   archivos la apuntan, no la repiten. Si dos archivos discrepan, el canonico
   gana; si el canonico esta mal, se cambia el canonico.
2. **Nada es una isla.** Todo archivo se alcanza desde `SKILL.md` y todo
   archivo tiene pie. `scripts/auditar_mapa.py` lo verifica.
3. **Un numero, un valor.** Una regla que la skill enseña con un numero
   (el margen lateral, el ancho de la zona segura, el techo de overshoot, la
   densidad de movimiento, el piso de letra) no puede enunciarse con otro
   numero en otro archivo: quien lea el segundo creeria lo que dice ahi. El
   auditor compara cada enunciacion contra el valor del motor y avisa de la
   divergencia. (Los logs fechados quedan fuera: son registros de una
   decision pasada.)
4. **Lo que la doc promete se puede correr.** Cada comando que el `SKILL.md`
   documenta se comprueba sin ejecutarlo: si a `argparse` le falta un
   argumento, el agente se queda parado con un error que no esta en la doc.
   Lo verifica `scripts/_comandos_doc.py`.
5. **Lo que se debe saber, se sabe.** Si una tarea necesita un dato (el
   overshoot maximo, el ancho de la zona segura, el formato de la VO), ese
   dato esta en UN archivo, no repartido en trece.
6. **Lo verificable es automatico.** Si una regla se puede medir, hay un
   script que la mide: `auto_qa`, `medir_animacion`, `lint_copy`,
   `delivery_check`, `qa_entrega`, `auditar_mapa`.
7. **Todo entregable pasa por la puerta.** Cualquier camino que termine en un
   video —crear, editar, clonar, resumir, grabar— acaba en `qa-entrega.md`.
   Sin la puerta, el motor no se puede juzgar: un video con la tipografia
   ilegible, el spec mal o un frame congelado tambien "sale". El indice lo
   verifica: cada ruta que produce un entregable tiene que acabar en
   `qa-entrega.md`, y el paso de edicion del `SKILL.md` tiene que nombrarla.
8. **La prosa es para el juicio, el codigo para el hecho.** Un numero que se
   puede calcular no se escribe a mano en la referencia: se calcula.
9. **"Que se encuentre" tiene cuatro capas, y cada una necesita su guard.** Que
   una herramienta este enlazada en algun sitio no basta: puede existir, estar
   enlazada y seguir siendo invisible. Por eso hay cuatro preguntas y cuatro
   guards:
   - *¿Existe y esta enlazada de ALGO?* -> el check de huerfanos
     (`scripts/validate_skill.py`): un archivo que ninguna referencia
     encuentra es un archivo que nadie usa.
   - *¿Esta en la ENTRADA que el agente lee primero?* -> el guard del indice
     del `SKILL.md` (`scripts/auditar_mapa.py`): una CLI enlazada solo en una
     referencia es media invisible. El caso: `galeria.py` (las 46 escenas del
     catalogo) y `beat_file.py` (el camino inverso a `beat_grid.py`: el beat se
     autora primero y la musica nace de el) estaban enlazadas en una
     referencia y no en el indice: el agente no las encontraba.
   - *¿La doc que la describe dice la verdad?* -> los guards de cifras y de
     reglas: un numero que no coincide con el motor es una promesa rota, por
     muy bien enlazada que este la pagina.
   - *¿Alguien la EJECUTA?* -> el guard de cobertura de CLIs
     (`scripts/auditar_mapa.py`, con el mapa en
     `scripts/data/cli_verificadas.json`): una CLI documentada que nadie
     ejecuta ni vigila por argumentos es un puntero a nada. El mapa se midio
     instrumentando `subprocess` durante la suite real (leer los tests no
     vale: un nombre en un comentario no ejecuta nada) y se valida: si el
     test nombrado desaparece, la CLI se queda sin verificar y el guard lo
     dice.
   - Y el mapa no lo escribe nadie a mano: lo MIDE la misma corrida de la
     suite que la validacion ya hacia (`scripts/_censo_clis.py`, que
     instrumenta `subprocess` y deja registrado que scripts se ejecutaron
     de verdad). El fichero es solo su foto: se regenera con
     `python3 scripts/_censo_clis.py --escribir` y se contrasta con
     `--comparar`. Asi el mapa es un HECHO y no una declaracion que
     envejece en silencio.
   - Y que la EJECUTEN no basta: el agente copia el comando de la prosa, y
     lo que copia tiene que funcionar. `argparse` no puede ver ese defecto
     (un `plan.json` donde va el video es una cadena valida: el comando
     revienta mas tarde, cuando ya no hay nadie mirando). Por eso hay un
     guard que COPIA cada comando documentado, lo CORRE con assets reales
     (el plan de muestra de la skill, un video y un audio minimos, una
     plantilla de clonado) y separa lo que es un veredicto de la
     herramienta de lo que es el comando roto: `scripts/_comandos_copiables.py`.
     Y su lista tiene que ser COMPLETA — todo comando documentado o se
     copia, o tiene el motivo de por que no — porque un puntero a nada
     tambien es un puntero a nada.
     **La unidad es el COMANDO, no el script.** Un script puede necesitar
     la red y aun asi tener una forma que solo necesita un fichero local
     (`clonar_video.py`: `variar` es local, `analizar --url` baja el video).
     Por eso el motivo se declara POR FORMA: si la forma no necesita lo
     que el motivo dice, el comando se copia y se ejecuta. Sin esa
     precision, excluir un script entero se lleva por delante comandos
     que si funcionan, y la cobertura de una vertical se cae sin que nadie
     lo note. Y los saltos se NOMBRAN: un numero de saltados sin motivo
     es un tapon.
     Y hay una capa que lee la PROSA, porque una doctrina se puede deshacer
     por escritura: basta con que alguien llame "opcional" a una capacidad
     en una referencia y la skill vuelve a entregar menos en silencio,
     mientras el mapa, los conteos y los enlaces siguen en verde.
     `scripts/_guard_doctrina.py` lee las frases y falla si la palabra
     prohibida aparece pegada a una capacidad; la negacion que la gobierna
     (la doctrina dicha en voz alta) no es una falta.
   Pasar la primera capa no dice nada de las otras tres, y cada una
   encuentra cosas que la anterior daba por buenas.
   Y la ENTRADA tiene que llevar al camino vigente, no solo a una pagina que
   existe: una entrada correcta que apunta a un documento que se declara
   LEGACY es PEOR que una entrada ausente, porque parece funcionar. El
   caso: el router mandaba "resumen de una reunion" a `pipeline-resumen.md`,
   que se declara legacy en su primera linea, cuando el v2 es el antecesor de
   las escenas del motor y no su camino actual. Por eso, un banner legacy
   tiene que senalar el camino vigente (no decir que doctrina manda: eso es
   doctrina, y el que llega con una tarea no puede elegir entre tres docs).
10. **Un fallo que sale en un sitio y no en otro no es del codigo: es del
    entorno.** Si un check falla en la copia instalada y no en el repo, el
    motor puede estar perfecto y el sintoma —una escena que no se comporta, un
    recorte que no cuadra— apuntar al sitio equivocado. Se REPRODUCE A MANO
    antes de culpar al codigo: primero en el repo, luego el entorno
    (`check_env.py` para el bytecode fantasma; `sincronizar_instalada.py
    --check` para la copia). El orden importa: al reves, se "arregla" lo que
    no estaba roto. El procedimiento, en `references/instalacion.md`.
11. **Un guard que no puede verificar lo que dice, lo dice; y un guard que
    nunca ha fallado es una hipotesis.** Un patron que deja de casar con la
    prosa —una palabra, una barra, una negrita— hace que el check salga en
    silencio diciendo "todo bien" sin mirar nada; lo mismo con un contador
    que lee el archivo equivocado y devuelve 0. Por eso los guards que
    verifican un numero avisan cuando no encuentran la frase que vigilan, y
    por eso cada guard nuevo se prueba INYECTANDO el defecto en el sitio
    exacto donde mira: un guard que no se ha visto fallar no esta
    verificado, esta supuesto. Y cuando un guard se reactiva, puede
    destapar un numero falso que llevaba tiempo publicado: ese es el precio
    de haber tenido el guard apagado, y el numero PUBLICO tiene que quedar
    cierto, no solo detectable.
12. **El historial dice quien escribio cada commit, porque el campo 'autor'
    no lo dice.** Las sesiones de trabajo comparten la misma identidad de git,
    asi que "autor" no distingue nada. Cada commit lleva en el mensaje el
    sufijo de la sesion que lo escribio (`[sesion-a153]`, `[sesion-524d]`): un
    id unico, estable y greppable (`git log --grep=sesion-524d`), que no
    promete una semantica que se pueda cumplir mal —un "[mia]" solo significa
    algo con la conversacion a la vista, y por eso los commits mas antiguos
    lo llevan—. El aviso de `scripts/auditar_mapa.py` sale cuando el
    historial no dice quien escribio cada commit; es un AVISO y no un fallo:
    romper la puerta por higiene del historial seria la forma correcta de que
    la gente aprendiera a odiar la puerta.
13. **El patron de un guard puede ser estrecho, y debe serlo.** Un patron
    ancho —cualquier cifra suelta de la prosa— no distingue el numero que
    verifica de un numero cualquiera, asi que termina marcando cosas que
    estan bien, y un detector que llora se desactiva. Lo que permite el
    patron estrecho es llevar la UNIDAD y el CALIFICADOR: la unidad y la
    palabra que dice que variante es. Solo asi el patron distingue lo que
    tiene que distinguir. Y hay que MEDIRLO: los falsos positivos de un
    guard nuevo se cuentan contra las 76 referencias, no se estiman.
    Y al escribir la prosa, OJO: un ejemplo literal que parezca una
    afirmacion es una afirmacion para el guard (esto looyo en la regla
    misma: un ejemplo con la cifra equivocada hacia saltar al guard que
    escribe las reglas).

14. **Un marcador en un comando documentado es una promesa rota en
    silencio.** El agente copia el comando y lo pega TAL CUAL: lo que va
    entre comillas o tras una bandera es su valor. Si ese valor es un
    marcador (`...`, `<...>` o `{...}`), el marcador llega literal al
    script: a veces el comando ni falla -`argparse` se come "..." como
    valor y la pieza sale con el titulo literal "..."- y a veces se para
    del todo. Y un marcador no lo sustituye nadie si no lleva EXTENSION
    (de ahi sale el `plan.json` y el `video.mp4`): un "plan anterior" con
    espacios no lo cambia nadie.
    La forma que hay que copiar es la que YA FUNCIONA: una ruta real
    (`--anterior ../pieza-anterior/plan.json`), no un nombre de ejemplo.
    Y hay una excepcion: los comandos que se saltan CON MOTIVO (donde el
    marcador es donde va lo del usuario: su carpeta, su URL) son formas
    por definicion, y ahi el marcador es legitimo.
    Lo verifica `scripts/_comandos_copiables.py`: mira solo los comandos
    que se COPIAN y avisa de los marcadores que nadie sustituye.
    OJO al escribir esta misma regla: un parentesis angular con una letra
    dentro lo caza el validador de markdown, asi que aqui los marcadores
    van con puntos. La regla que explica el fallo no puede romper el
    guard que lo caza.

## 5. Los scripts

| script | para que |
|---|---|
| `scripts/check_env.py` | que se puede hacer aqui y que falta |
| `scripts/auditar_plan.py` | que el plan sea valido antes de renderizar |
| `scripts/repertorio.py` | catálogo único de elección: intención→opción→motor (escenas + efectos + gestos + captions); listar/sugerir/resolver/cobertura/validar |
| `scripts/captions_identidades.py` | receta/validar de captions (nativo o HyperFrames on-demand); la elección es `repertorio.py` |
| `scripts/lint_copy.py` | que el copy entre, no se lea como generado y no contradiga al modelo |
| `scripts/render_plan.py` | motor de escenas: componer el video desde el plan. Ademas de las escenas, sabe la COHERENCIA de la pieza: la camara es UNA trayectoria declarada en el plan (`"camara"`, no se reinicia en cada corte), la barra de deplecion es de la PIEZA entera (`"deplecion"`, no de una escena) y las escenas que comparten plano declaran la misma `"zona"` (el contenido conserva su sitio). Las escenas nuevas (`frase`, `constancia`, `gauge` con `forma: "anillo"`) estan en `references/escenas.md` |
| `scripts/voz_off.py` | la voz en off |
| `scripts/voz_local.py` | la voz en off con la voz del sistema (sin API: maqueta) |
| `scripts/musica.py` | musica, mezcla con ducking y arreglo por compases |
| `scripts/auto_qa.py` | los defectos de maquina del render |
| `scripts/medir_animacion.py` | los pops, los tirones y la coherencia de movimiento |
| `scripts/qa_entrega.py` | la puerta: las ocho comprobaciones con plan (tres sin), un veredicto |
| `scripts/actualizar_conteos.py` | reescribir los conteos que enuncian este mapa y el SKILL.md (`--check` solo informa) |
| `scripts/sincronizar_instalada.py` | dejar la copia instalada en lo publicado y sin bytecode fantasma |
| `scripts/mezclar_audio.py` | el ensamblado del audio: voz + música (duckeada) + SFX en su instante |
| `scripts/puntuar.py` | la rúbrica de premios como puerta: ocho ejes, cuatro medidos |
| `scripts/ffmpeg_tools/delivery_check.py` | el spec de la plataforma |
| `scripts/ffmpeg_tools/loudness.py` | la sonoridad de entrega |
| `scripts/contact_sheet.py` | la hoja de contactos (el ojo) |
| `scripts/galeria.py` | el render de todo el catalogo, con QA |
| `scripts/catalogo_repertorio.py` | video de las 128 opciones del repertorio único (`demo_de`); rótulo inferior, sin fichas vacías |
| `scripts/motores_externos.py` | recetas clone-on-demand de manim / handraw-estilo / pintura-cpu |
| `scripts/auditar_mapa.py` | que la skill siga siendo un sistema y no islas |
| `scripts/validate_skill.py` | que la skill entera siga valida |
| `scripts/_comandos_doc.py` | que los comandos que dice el SKILL.md se puedan correr |
| `scripts/_comandos_copiables.py` | que el comando que dice la prosa, COPIADO Y PEGADO con assets reales, funcione (el argumento del tipo equivocado no lo ve argparse) |
| `scripts/_guard_doctrina.py` | que la prosa no vuelva a llamar "opcional" a una capacidad que la pieza puede necesitar (se DECLARA al usuario, no se degrada en silencio) |
| `scripts/_guard_entorno.py` | que la suite dé el MISMO veredicto con repo y sin repo: la copia instalada no tiene repo, y si los tests cambian de veredicto ahí, una sola puerta no basta (lo mide, no lo supone) |
| `scripts/compilar_reel.py` | compilar varios videos en un reel: mide cada clip, elige su mejor momento, los corta con disolvencia y escribe el plan con los tiempos ya calculados (el fondo y el plan salen de la MISMA cuenta: si hicieran cuentas distintas, la voz se desfasaria del footage) |
| `scripts/ffmpeg_tools/componer.py` | meter la tipografía ENCIMA del footage con profundidad: la máscara del desenfoque sale del ALFA de la capa (el fondo se desenfoca SOLO detrás de la letra y el resto queda nítido), genera el velo y avisa de las tres cosas que rompen la pieza (tasas que no casan, capa sin alfa, tamaños distintos) |
| `scripts/ffmpeg_tools/acabado.py` | los acabados de estilo sobre un video ya renderizado (poses sostenidas, pixel art, VHS, CRT, resplandor, aberración cromática); ver `references/estilos.md` |
| `scripts/_cerrar_tip.py` | cerrar un tip: mide en un worktree aislado (puerta, entorno y copia instalada) y lo dice en una línea; no mide en el árbol compartido y no publica |

**Y el canónico de las suites**: `scripts/data/suites.json` declara la lista
de tests que tienen que pasar. La escribe `scripts/actualizar_conteos.py` y la
compara `scripts/auditar_mapa.py` con el árbol (si falta una suite que existe,
o sobra una que no, la promesa envejece en silencio). Vive como dato y no
enumerada en el `SKILL.md` porque en la prosa eran ruido para el agente —que se
las leía en cada petición— y una bomba de relojería para el límite de palabras:
cada suite nueva sumaba una palabra y la puerta caía por una palabra.

---

→ Canónico: `references/mapa.md` · Dominio: indice · Vecinos: `references/plan-video.md`, `references/arquitectura.md`, `references/qa-entrega.md`, `references/changelog.md`
