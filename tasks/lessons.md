# Lecciones aprendidas — A3 Laboratorio Veterinario

> Actualizar después de cada corrección del usuario.
> El objetivo es no repetir el mismo error.

### L-2026-12-16 — «Pasaron todas» solo vale para lo que se probó
**Problema:** se informó «22 de 23 charlas perfectas» y la primera prueba real falló. En ~4.630 mensajes ningún cliente simulado copió una orden, quitó ni cambió un análisis, y el juez no comparaba el total. La prueba pesada encontró ERR-215.
**Regla:** al informar pruebas, decir qué pedidos NO se probaron. Toda prueba del chat compara códigos y pesos contra lo que el cliente quiso, mirando la orden guardada después de cada mensaje, con varias órdenes, varios análisis y cambios.

### L-2026-12-17 — Los mensajes de prueba los escribe otra IA, y el banco viejo se vuelve a correr
**Problema:** con mis propias frases daba 185 de 185; con mensajes escritos por otra IA la primera tanda dio 89 de 120. Y uno de mis arreglos hizo que «los mismos» copiara los análisis de otro paciente: lo encontró un banco anterior, no la suite.
**Regla:** medir con mensajes que no escribí yo y que no usé para corregir, repetir todo lo grabado después de cada arreglo, y volver a correr los bancos anteriores antes de cerrar. El fallo más grave es el que borra lo que nadie nombró: buscarlo primero.

### L58 — Identificación de cliente también viene como "X es la clínica", no solo "clínica es X" (RESUELTO-026)
**Problema:** `animal Pet es la clínica con la que trabajo` se guardó como `Con La Que Trabajo`; la BD sí tenía `Animal Pets` activo, pero el extractor asumía que el nombre siempre venía después de la palabra clínica/veterinaria.
**Regla:** los extractores de cliente deben cubrir ambos órdenes naturales: `la clínica es X` y `X es la clínica...`. Si el nombre limpio (`Animal Pet`) matchea y la frase completa no, el bug es extracción, no Supabase.

### L57 — Alegra debe buscar contactos con y sin DV antes de crear (RESUELTO-019)
**Problema:** una orden válida no apareció como borrador en Alegra aunque el hook corrió. El log mostró `POST /contacts -> HTTP 400 code 2006`: el contacto ya existía con identificación `53115419` y DV `1`, pero el lookup previo buscaba `53115419-1`; al no encontrarlo intentó crearlo y Alegra lo rechazó como duplicado.
**Regla:** para NIT colombiano, la idempotencia de contactos no puede depender de una sola representación textual. Antes de crear, buscar por el valor original y por el número sin DV (`_split_nit`). Si no hay evento `alegra_invoiced`, revisar primero el warning de Alegra y el evento `created`: si hay líneas/precio/NIT, el fallo está en API/contacto, no en el perfil.

### L56 — La intención compuesta también llega como “análisis extra”, no solo “agregar” (RESUELTO-018)
**Problema:** `sí quiero el perfil 152 más un análisis extra` seleccionaba el perfil 152 pero descartaba la intención de agregar algo más, y respondía con la oferta genérica de pago. El detector solo reconocía verbos (`agregar`, `sumar`, `agrégale`), no el sustantivo natural `análisis extra`. Además, cuando la selección venía desde un menú de perfiles, el handler elegía el perfil y no procesaba el resto del mensaje.
**Regla:** un turno de selección no termina al encontrar el número/código: hay que consumir el mensaje completo. Frases con `análisis/prueba/examen + extra/adicional` son ajuste parcial del perfil base y deben abrir el paso “¿qué análisis quieres agregarle?”, tanto por código directo como por selección desde menú.

### L55 — Nunca armar texto normalizado desde un set; un paso conversacional repetible necesita salida explícita (RESUELTO-017)
**Problema:** al implementar la oferta "¿agregar otro análisis o seguimos?", `_wants_to_proceed_to_payment` construía el texto normalizado con `" ".join(set(tokens))`. Como el orden de un set no es determinista (depende del hash seed), el match de frases ("asi esta bien") pasaba o fallaba según la corrida → test intermitente y, peor, comportamiento inconsistente en producción.
**Regla:** para detectar FRASES (substrings de varias palabras), normalizar SIEMPRE con los tokens en su orden original (`" ".join(_tokenize(text))`), nunca desde un set (los sets solo sirven para pertenencia de un token suelto). Además, todo paso conversacional que se REPITE (ofrecer agregar más) debe tener una salida explícita y robusta ("si ya está, seguimos con el pago") y un detector de "seguir" que gane sobre el de "agregar", para no reabrir el bucle histórico. Centralizar el "qué sigue tras el análisis" en una sola función (`_analysis_settled_response`) y que los guards de pago/siguiente-campo respeten el flag de la oferta. Verificar el loop completo contra el modelo real.

### L54 — Las listas de opciones las arma el CÓDIGO desde la BD, no el modelo; los guards disparan con el mensaje del usuario, no solo con exam_type (RESUELTO-016)
**Problema (reporte del usuario):** al pedir el análisis y responder vago/por área/por síntoma ("no sé", "algo de orina", "dolor de panza"), dejó de mostrarse la lista seleccionable con precios reales. Los guards de área/etiqueta dependían de que el modelo guardara el término en exam_type; el modelo empezó a improvisar la lista en el texto (sin menú detrás, no seleccionable, precios potencialmente inventados).
**Regla:** cualquier lista de perfiles/análisis con precios la construye el código desde la base de datos y la guarda como menú seleccionable (`_test_menu_options`/`_profile_menu_options`); el modelo SOLO clasifica (etiqueta/área canónica en exam_type, o null) y NUNCA escribe la lista. Los guards de selección deben disparar con el MENSAJE del usuario como respaldo cuando el modelo deja exam_type vacío y el bot acaba de pedir el análisis (`_analysis_help_candidate`), y siempre debe existir un catch-all determinístico (perfiles por especie) para que jamás quede una lista improvisada. Sincronizar prompt + guardrails: si el prompt permite que el modelo liste, lo hará mal. Verificar contra el modelo real (`repro_reco.py`), no solo mocks.

### L53 — Una afirmación pelada significa "cliente nuevo" SOLO si el bot lo preguntó (RESUELTO-015, recurrencia de L46)
**Problema (reporte del usuario):** al elegir la opción 1 del menú con "Si la uno", el bot escaló a recepción como cliente nuevo. `_confirms_new_client` da True para cualquier afirmación de ≤4 palabras con "sí", y el flujo de identificación la trataba como "soy cliente nuevo" sin contexto. Mismo patrón que L46: clasificar por longitud, no por contexto.
**Regla:** una afirmación pelada ("sí", "la uno", "dale") solo se interpreta como "soy cliente nuevo" cuando el bot ACABA de preguntar "¿eres cliente nuevo?" (verificar `_asks_if_new_client(_last_bot_message(history))`). La mención EXPLÍCITA de "cliente nuevo" (`_explicitly_says_new_client`) o frases de no-registro cuentan siempre. Antes de escalar a un handoff por una respuesta corta, preguntarse: ¿qué preguntó el bot en el turno anterior? La respuesta corta responde ESA pregunta, no una intención inventada. Auditar otros usos de heurísticas por longitud (`len(tokens) <= N`) con la misma lente.

### L52 — Una pregunta abierta por área durante el ajuste de un perfil debe listar opciones, no caer al resumen (RESUELTO-014)
**Problema (reporte del usuario):** mientras agregaba un análisis a un perfil, el cliente preguntó "que analisis de orina tienen" y el bot repitió el resumen sin responder. Quedó trabado. La causa: el ajuste solo resolvía nombre/código EXACTO; los helpers que listan por área se auto-desactivan cuando ya hay perfil base/`selected_tests`, así que la pregunta abierta nunca llegaba a `find_tests_by_area`.
**Regla:** todo punto del flujo donde el cliente puede elegir análisis debe aceptar también la pregunta abierta por ÁREA ("qué análisis de orina/sangre tienen") y responder con la lista, no solo el nombre exacto. Durante el ajuste de un perfil, esas opciones se marcan para AGREGAR al perfil base (`_test_menu_adds_to_profile`), nunca para reemplazarlo. Atender la intención COMPUESTA en un solo mensaje ("el perfil 152 al que le quiero agregar un análisis extra"): fijar el perfil y abrir el ajuste, sin saltar al pago descartando la segunda intención. Verificar contra la base real que el área se resuelve, no solo con mocks.

### L51 — En confirmación, un ajuste parcial gana sobre el cierre (RESUELTO-013)
**Problema:** `sí, pero agrégale glucosa` cerraba la orden porque el cierre determinístico veía el `sí` antes de procesar el ajuste del análisis.
**Regla:** en `fase_4_confirmacion`, detectar primero ajustes parciales del análisis (`agregar/quitar`). Si hay ajuste, modificar campos, recalcular resumen y conservar `fase_4_confirmacion`; solo cerrar cuando el mensaje sea confirmación limpia.

### L50 — El resumen debe combinar concepto y precio en una sola línea (RESUELTO-012)
**Problema:** B10 mostraba un perfil de catálogo dos veces: `Análisis: X` y `Perfil base: X ($Y)`, separando el precio del dato principal.
**Regla:** si el `exam_type` ya representa el perfil elegido, el precio base va en esa misma línea (`Análisis: X — $Y COP`). Las líneas extra (`Agregados`, `Quitados`, `Valor estimado`) solo explican ajustes reales, no repiten el perfil base.

### L49 — Una confirmación de perfil se resuelve por intención, no por frase exacta (ERR-044)
**Problema:** después de mostrar el detalle del `Perfil General`, `no asi esta bien` debía confirmar el perfil; pero el guard de catálogo corrió antes y rebuscó `Perfil General`, devolviendo varias coincidencias (`1339` y `151`).
**Regla:** cuando `_profile_detail_offered` está activo, el siguiente turno pertenece al contexto de ese perfil: confirmar, personalizar o repetir detalle por código. No volver a buscar `exam_type` por nombre/categoría antes de resolver esa respuesta pendiente. La confirmación/personalización se decide por `user_intent_signal` primero; tokens como `agregar` no ganan si la IA entendió `no quiero agregar nada` como `negate`.

### L48 — Los códigos del catálogo ganan sobre etiquetas diagnósticas (ERR-043)
**Problema:** `perfil 151` fue reinterpretado por el LLM como `Perfil General`; el guard de perfil diagnóstico corrió primero, encontró la etiqueta `GENERAL` y abrió un perfil personalizado, aunque el usuario había dado un código cerrado del catálogo.
**Regla:** cuando el usuario escribe un código de perfil (`151`, `504`, etc.), resolverlo por código desde el texto real del usuario ANTES de cualquier guard de etiqueta diagnóstica o recomendación genérica. El código es determinístico; la categoría/nombre que infiere el modelo es solo auxiliar.
Si después el usuario ajusta ese perfil (`agrégale X`, `quítale X`), la personalización gana sobre el paso de pago hasta que diga `cerramos así`.

### L47 — Banderas de estado deben reconciliarse con el avance real, no quedar pegadas (RESUELTO-010)
**Problema:** el cliente confirmó la dirección con "sisi"; el LLM entendió y avanzó al médico, pero el guardrail determinista `_confirms_address("sisi")` devolvió False (solo reconocía "si"/"sí"/"sip", no la forma pegada). La bandera `_address_confirmation_pending` quedó en True y, como `_missing_route_field` la trata como "falta la dirección" mientras esté encendida, el bot volvió a pedir la dirección turnos después, aunque `pickup_address` ya tenía valor.
**Regla:**
- Reconocer confirmaciones coloquiales tolerando variantes pegadas/alargadas ("sisi", "sisisi", "siii", "sí sí"), no solo el token exacto. Mismo espíritu que L46: entender el significado, no exigir la forma canónica.
- Toda bandera de "pendiente de confirmar" necesita una RED DE SEGURIDAD que la reconcilie con el avance real del flujo: si ya se capturó un campo posterior y el dato existe, darla por confirmada. Evaluar esa red sobre el estado ACTUAL del turno (los `fields` ya actualizados), no solo sobre el snapshot previo, o el desfase de un turno la deja pegada.
- Cuando el LLM avanza por una confirmación que el código no reconoce, el guardrail y el estado se desincronizan: ese es el patrón a cazar. Ver RESUELTO-010.

---

## Integración Alegra / precios

### L47 — Resolver perfiles por CÓDIGO, y llevar el NIT a facturación (ERR-041)
**Problema:** una orden con "Perfil Prequirúrgico I" cerró con precio $0 y no facturó en Alegra. (1) El `exam_type` venía como "152-Perfil Prequirúrgico I" (código+nombre); el backstop resolvía por nombre, que no matchea la cadena combinada y por nombre suelto devolvía un perfil de la misma familia con número distinto ($90k en vez de $24k). (2) Al identificar al cliente por NOMBRE, el NIT del cliente no se copiaba a `fields`, así que la facturación recibía `tax_id=None` y se saltaba en silencio.
**Regla:**
- Para resolver un perfil del catálogo, usar el CÓDIGO como fuente determinística (`_profile_codes_from_text` + `db.get_catalog_profiles_by_codes`). El match por nombre es ambiguo entre perfiles de la misma familia (I/II/X) — solo fallback.
- El precio del perfil debe quedar correcto en las TRES superficies a la vez: resumen al cliente, evento persistido (dashboard) y factura Alegra. El backstop en el resumen las cubre porque muta los `fields` que luego se persisten; verificar el valor en el evento real, no solo en el resumen.
- Facturar exige NIT: `_store_client_context` debe copiar `client.tax_id` a `fields` (un cliente identificado por nombre igual tiene NIT en la BD). Y un cliente sin `tax_id` en Supabase NO se puede facturar (DIAN) — es dato faltante, no bug.
- Verificar la integración contra la cuenta de pruebas real (`scripts/alegra_demo_invoice.py`): la factura se crea en BORRADOR (`create_invoice` sin `status`); se ve en Alegra filtrando por borradores, en la cuenta del token (`ALEGRA_EMAIL`), no en la vista de emitidas. Ver ERR-041, ERR-039.

## Del agente V1 (razón del reinicio)

### L1 — Schema excesivo rompe el modelo
**Problema:** El JSON schema tenía 14 campos obligatorios. El modelo OpenAI prestaba más
atención al formato que a la respuesta conversacional.
**Regla:** Schema máximo 7 campos. Solo lo que realmente se usa.

### L2 — Fases rígidas como puertas rompen el flujo
**Problema:** 8 fases internas que el modelo debía mantener en sync con la BD.
Cualquier desincronía rompía el flujo.
**Regla:** Las fases son tracking interno (`collecting | confirming | done | escalated`).
No son puertas rígidas. Si el usuario da múltiples datos, capturarlos todos y avanzar.

### L3 — Lógica fragmentada es imposible de depurar
**Problema:** `main.py` de 307 KB con lógica mezclada entre archivos.
**Regla:** Un archivo = una responsabilidad. Todos < 200 líneas.
`main.py` solo I/O. `rules.py` solo lógica pura. `services/` solo llamadas externas.

### L4 — El bot sonaba como formulario, no como persona
**Problema:** Preguntas estructuradas A→B→C predecibles. El cliente sentía que
llenaba un formulario.
**Regla:** Una sola pregunta por turno. Tono cercano, colombiano.
Verificar `captured_fields` antes de cada pregunta. No repetir.

### L5 — System prompt y schema mezclados confunden al modelo
**Problema:** El system prompt incluía instrucciones de tono Y de schema en el mismo texto.
**Regla:** `prompt.py` = tono e intenciones. `schema.py` = estructura JSON. Separados.

---

## De sesiones de trabajo futuras

### L6 — Heurísticas de "reintento de identificador" demasiado amplias causan bucles
**Problema:** Tras "No encuentro el cliente. ¿Eres cliente nuevo?", cualquier mensaje
corto del usuario ("Registrame", "Que hacemos", "Sal de ese ciclo") se interpretaba como
un nuevo nombre de veterinaria y se re-buscaba → bucle infinito de "Tampoco encuentro un
cliente registrado". `_confirms_new_client` era muy estrecho (solo "cliente nuevo" literal
o "sí" ≤4 palabras) y no captaba confirmaciones naturales.
**Regla:** Cuando el bot hace una pregunta sí/no (p. ej. "¿eres cliente nuevo?"), la
siguiente respuesta debe tratarse como respuesta a ESA pregunta, no reciclarse como dato
para re-buscar. Solo volver a buscar si el usuario da un identificador genuino (NIT nuevo o
nombre con palabra clave veterinaria/clínica/dr). Las heurísticas que convierten "texto
corto" en "intento de identificador" deben tener una salida clara hacia escalamiento.
**Cómo se detecta:** el último mensaje del bot (`_last_bot_message`) es la fuente de verdad
del contexto, no solo los flags de `captured_fields` (que persisten varios turnos).

### L6 — Revisar rutas externas indicadas por el usuario
**Problema:** Se asumió que el dashboard debía estar dentro de `A3 ULTIMO`, pero el usuario lo tenía en otra carpeta/ZIP.
**Regla:** Cuando el usuario mencione una ruta externa, verificar esa ubicación antes de concluir que una pieza no existe.

### L7 — Evitar `Start-Process` en OpenCode (Windows)
**Problema:** Al levantar procesos en segundo plano con `Start-Process` (Flask/ngrok), el runner puede fallar con `ChildProcess.kill`, dejar estados inconsistentes o parecer "trabado".
**Regla:** En OpenCode, priorizar ejecución controlada en un solo comando/script (inicio + verificación + cierre limpio). Evitar procesos detached persistentes durante la sesión.

### L8 — Limpiar identificación fallida antes de reintentar cliente
**Problema:** Una sesión con `_client_not_found` podía conservar un `clinic_name` o `tax_id` viejo y bloquear búsquedas posteriores de veterinarias existentes.
**Regla:** Si el usuario responde con un nuevo identificador después de una identificación fallida, limpiar los campos de identificación contaminados antes de volver a consultar la BD.

### L9 — No convertir datos de paciente en nombre de clínica
**Problema:** Si el bot esperaba NIT o nombre de veterinaria, una respuesta evasiva como "el paciente se llama Toby" podía quedar capturada como `clinic_name`.
**Regla:** Cuando se espera identificación de cliente, filtrar términos de paciente/análisis antes de buscar clínicas en la BD.

### L10 — Identificar clientes solo por nombre o NIT
**Problema:** Pedir teléfono como verificación de identidad confundía el flujo y podía asociar órdenes a sedes o clientes incorrectos.
**Regla:** Para identificar clientes usar solo NIT o nombre registrado. El teléfono, si se pide, es únicamente dato de contacto de la orden.

### L11 — El orden de recolección de la orden vive en DOS lugares sincronizados
**Problema:** El `clinic_phone` se pedía apenas se identificaba el cliente (posición 2), no junto a los datos del paciente. Para moverlo hubo que tocar `prompt.py` (lista del PASO 3 que sigue el AI) Y `agent.py` (tupla `_ROUTE_ORDER_FIELDS_BEFORE_PAYMENT` que fuerza el orden cuando el AI se desvía).
**Regla:** Al cambiar el orden o el conjunto de campos de la orden de servicio, actualizar SIEMPRE ambos: la lista numerada del PASO 3 en `prompt.py` y `_ROUTE_ORDER_FIELDS_BEFORE_PAYMENT` en `agent.py`. Si quedan desincronizados, el AI pregunta en un orden y los guardrails lo reescriben a otro.

### L12 — El guard anti-bucle no debe pisar la selección de análisis
**Problema:** Al armar un perfil (cardíaco, personalizado), repetir "¿agregás otro análisis?" comparte tokens con preguntas previas, y `_avoid_repeated_question` lo confundía con un bucle, reemplazándolo por el fallback genérico "Para avanzar, puedes decirme: 1) el análisis o perfil...", descarrilando la conversación un turno.
**Regla:** Los guards anti-repetición no aplican durante la selección activa de análisis (`selected_tests` no nulo con `exam_type` aún vacío, o `_profile_customizing`). En ese modo el bot solo itera sobre análisis y repetir la pregunta es esperado, no un bucle.

### L13 — Forzar términos en español en el prompt para evitar code-switching
**Problema:** El bot escribió "profiles" en inglés ("¿qué análisis/profiles están disponibles?") porque todo el código interno usa `profile/profiles` y el LLM se contagia.
**Regla:** Cuando un término técnico del código tiene una forma en inglés que el LLM puede filtrar a la respuesta, fijar la forma en español con una regla ortográfica explícita en `prompt.py` (como R18: usar "perfil/perfiles", nunca "profile/profiles").

### L14 — El "modo construcción de perfil" debe cerrarse cuando exam_type queda fijado
**Problema:** En `process_turn`, la inyección del catálogo de análisis individuales + el bloque "PERFIL PERSONALIZADO EN CONSTRUCCIÓN" se activaba con la sola condición `selected_tests is not None or removed is not None`. Como esos campos persisten tras cerrar el perfil, el sistema seguía inyectando el modo construcción INDEFINIDAMENTE aunque `exam_type` ya estuviera fijado. El AI quedaba en bucle pidiendo análisis ("¿agregás otro?" → fallback "Para avanzar, puedes decirme: 1) el análisis o perfil...") sin avanzar nunca a paciente/médico. El cierre del perfil ("cerramos así") no rompía el bucle.
**Regla:** El modo construcción/personalización de perfil sigue activo SOLO si `(selected_tests/removed no nulos) AND (not exam_type OR _profile_customizing)`. Misma condición que usa `_avoid_repeated_question` (L12). Una vez que `exam_type` queda fijado y no se está personalizando un perfil base, el perfil está cerrado: dejar de inyectar catálogo/resumen y avanzar a los datos del paciente. Mantener sincronizadas ambas condiciones (selección de contexto en `process_turn` y guard anti-repetición).

### L15 — La detección de confirmación debe tolerar lenguaje natural, no exigir palabras exactas
**Problema:** El gate de confirmación de dirección usaba `_is_affirmative_text`, que exige `len(words) <= 5` y un vocabulario cerrado (`sí/ok/dale/...`). En la práctica la gente confirma con deícticos ("sí es ese", "esa misma", "esa está bien") y a veces mezcla una pregunta en el mismo mensaje ("si es ese, ¿vienen igual si llueve?" = 9 palabras). Esas confirmaciones válidas se descartaban → el flag `_address_confirmation_pending` quedaba pegado y el bot repreguntaba la dirección 3-4 veces. Peor: con el flag pegado, un "no" posterior (a observaciones) se interpretaba como rechazo de la dirección, reseteándola. Verificado en el historial real del chat 4.
**Regla:** Para gates de confirmación, usar detectores tolerantes: incluir deícticos ("ese/esa/eso/correcta"), NO limitar la longitud cuando hay señal afirmativa clara, y dejar que una negación explícita gane. Crear funciones específicas del contexto (`_confirms_address`/`_rejects_address`) en vez de tocar la detección global. Además, todo flag de "confirmación pendiente" debe tener una salida segura: si el flujo ya avanzó más allá de ese paso, bajar el flag automáticamente para no reinterpretar respuestas posteriores. Un flag que solo se limpia con detección exacta termina pegado.

### L16 — Cada intent del menú necesita flujo o mensaje propio, si no el LLM arrastra el dominante
**Problema:** La opción 2 del menú (results) no tenía flujo en ningún lado: ni una sección en `prompt.py` ni lógica en `agent.py` (`route_scheduling` era el único con flujo real + ~12 `_enforce_*`). Al elegir "2", el modelo no tenía guía y arrastraba el único flujo detallado que conoce (route_scheduling): pedía NIT, dirección, etc. El usuario percibía que la opción 2 hacía "lo mismo" que la 1.
**Regla:** Toda intención ofrecida en el menú debe tener un comportamiento explícito y determinista, aunque sea un mensaje fijo. No basta con listarla en el prompt: el flujo dominante la "absorbe". Patrón: (1) sección breve en el prompt para clasificar bien, (2) enforcement determinista por intent en `agent.py` que garantice el comportamiento, (3) intercepción temprana para la elección directa del menú. Y al cortar un flujo, preservar siempre `pending_intents` (multi-intención): un usuario puede pedir resultados Y programar una ruta en el mismo mensaje.
**Refinamiento (robustez de la intercepción):** No detectar el "contexto de menú" comparando el último mensaje del bot con la constante por igualdad exacta de string (`== WELCOME_MESSAGE`): es frágil. Mejor detectar por marcadores de contenido ("Consultar resultados" + "número") O por estado de sesión al inicio (intent unknown + sin client_id + sin datos de orden). Esto cubre también sesiones reusadas donde el menú no fue el último mensaje. Y acotar el detector de la opción (len de tokens ≤ 4) para no confundir "2 años" (edad, en una orden activa) con la elección "2" del menú. Recordatorio operativo: Flask sin `--reload` sirve el código viejo en memoria — un cambio "que no se aplica" casi siempre es eso.

### L17 — Los enforcements que hacen I/O deben tener guard previo y ser defensivos
**Problema:** Al agregar `_enforce_test_category_help` (despliega análisis por área, ej. "orina"), llamaba `db.find_tests_by_area` (query a Supabase) en CADA turno de route_scheduling con exam_type. Esto: (1) rompió 30 tests con ConnectError, porque la función nueva no estaba mockeada y los tests usan una URL de Supabase falsa; (2) en producción haría una query pesada (5000 filas) en cada paso posterior (paciente, dirección, cierre) aunque exam_type no cambiara. Los enforcements existentes no rompían porque evitan I/O con guards previos (`_looks_like_catalog_profile`, `_looks_like_specific_profile_query`) o try/except (`list_diagnostic_labels`).
**Regla:** Un enforcement que consulta la BD debe (1) tener un guard que limite CUÁNDO hace I/O —idealmente solo cuando el dato relevante es nuevo en el turno (comparar con `prev_captured`), no en cada turno— y (2) la función de `db` debe ser defensiva (try/except → vacío) si su ausencia no debe romper el flujo. Patrón de guard "campo nuevo": `if not candidate or candidate == prev_fields.get(campo): return`. Además, toda función nueva de `db` que un enforcement invoque necesita su mock en los tests que ejercitan ese flujo.

### L18 — No capturar identificador a ciegas: detectar correcciones/confusión de opción
**Problema:** En el gate de identificación, `_extract_clinic_name_candidate` tomaba casi cualquier frase corta (con letras, ≤8 tokens) como nombre de veterinaria. Cuando el usuario respondía "Perdón me confundí de opción" (una corrección, no un dato), el sistema lo buscaba como cliente, no lo encontraba y respondía "No encuentro ningún cliente… ¿Eres cliente nuevo?". Verificado en el chat 4 (Chuck). La captura era determinista, así que el LLM ni siquiera podía "razonar" sobre la coherencia.
**Regla:** Antes de capturar un dato en un gate determinista, descartar mensajes que claramente NO son ese dato. Para el identificador: detectar señales de corrección/confusión de opción ("confundí", "me equivoqué", "otra opción", "volver al menú") con `_wants_to_reconsider_option` e interceptar ANTES de la extracción/búsqueda, reconduciendo al menú con calidez (`OPTION_RECONSIDER_MESSAGE`) y reseteando el estado de identificación. Defensa adicional: sumar esas palabras a `_NON_IDENTIFIER_TOKENS` para que la extracción de nombre las rechace por otros caminos. Y reforzar el prompt (R23) para los flujos que sí pasan por el LLM. Patrón general: los detectores de "esto no responde la pregunta" deben correr antes de la captura, no después.

### L19 — Robustez ante clientes que no siguen los pasos (testeo con lenguaje caótico)
**Problema:** Testeando como "cliente normal que no lee" salieron 3 fallas: (1) decir "tengo un perrito malito" hacía que el bot lo clasificara como particular y se trabara (escalaba y no se recuperaba aunque después diera el nombre real); (2) el nombre del cliente dentro de un mensaje largo ("…soy de adryvete") no se extraía (límite de tokens + palabras de pedido lo descartaban); (3) "el de siempre" pedido para el médico (sin médico recordado) hacía que el modelo reofreciera la dirección (el único dato disponible en "Datos ya capturados").
**Regla:**
- La barrera B2B NO es detectar "particular" por el lenguaje, sino la verificación contra la base: solo se atiende a quien tiene NIT/nombre en el registro. Mencionar una mascota NO convierte a alguien en particular (los veterinarios hablan de mascotas). Prompt: no escalar por eso; sí escalar solo si lo dicen explícito.
- Extraer el nombre del cliente tras un marcador claro ("soy de X", "somos la veterinaria X") aunque esté al final de un mensaje largo (`_extract_clinic_name_candidate` con búsqueda de marcador al final + `_has_client_marker` para correr la extracción aunque el bot no haya pedido el identificador todavía). Filtrar muletillas en la búsqueda de cliente (`_CLIENT_QUERY_STOPWORDS`).
- El reofrecimiento de memoria ("el de siempre") debe ser SIEMPRE del campo que se está pidiendo. Como el modelo agarra cualquier dato de "Datos ya capturados", el prompt no basta: intercepción determinista que, si se pide un campo sin dato recordado (ni en `_client_memory` ni en `_prev_order_snapshot`), pide ese dato y no deja que el modelo reofrezca otro. Y el hint de memoria solo se inyecta para el próximo campo faltante. Recordar incluir "siempre"/"de siempre" en los detectores de "reusar dato".
- Verificación: los fixes que dependen del prompt no se confirman sin re-testeo con el LLM (es no-determinista). Re-correr los escenarios que fallaron, no asumir que el cambio de prompt bastó.

### L20 — El fallback anti-bucle necesita un branch por CADA campo, y los enumerados, red de typos
**Problema:** Pidiendo la especie, el cliente respondía "Kanino"/"Kany" (variante/typo de canino). El modelo no lo capturaba y repetía la pregunta idéntica; `_avoid_repeated_question` lo detectaba como bucle y lo reemplazaba por `_rephrased_repeated_question`, pero esa función NO tenía branch para especie (ni sexo ni pago) → caía al `return` genérico robótico "Para avanzar, dime el dato que tengas a mano o escribe 'hablar con alguien'". El usuario lo encontró testeando una conversación real (Luciano); yo había declarado el flujo "funcionando" sin probar este camino.
**Regla:**
- `_rephrased_repeated_question` debe tener un branch con opciones cálidas y concretas para CADA campo que pueda repetirse (NIT, dirección, análisis, especie, sexo, pago, médico, resto). Si falta uno, ese campo cae al genérico robótico. El genérico final nunca debe sonar a "escribe 'hablar con alguien'": ofrecer retomar el dato y, suave, la opción de un humano.
- Los campos ENUMERADOS (especie, sexo) necesitan una red de recuperación determinista de variantes/typos (`_recover_enumerated_answer` + tablas `_RECOVERABLE_SPECIES`/`_RECOVERABLE_SEX`): si el modelo no captura "kanino"/"perrito"/"masho", lo normalizamos nosotros y dejamos que `_avoid_redundant_route_field_question` corrija el reply al siguiente campo. Así el bucle no llega a ocurrir. Lo genuinamente ambiguo ("Kany") queda para que el modelo confirme ("¿te refieres a canino?", reforzado en prompt R5b + PASO 3).
- No subir el umbral del anti-bucle globalmente: dos tests (identificación y perfil cerrado) dependen de que UNA repetición dispare el reemplazo. El arreglo es por-campo, no por-umbral.
**Proceso (corrección del usuario):** No declarar "el flujo funciona" sin recorrer los caminos del cliente que no sigue los pasos (typos, off-topic, respuestas ambiguas). Los tests unitarios con el modelo mockeado verifican los guardrails deterministas, pero la captura real del LLM solo se confirma en sesión local con la API. Testear esos caminos ANTES de cerrar, no esperar a que el usuario los encuentre.

### L21 — El cierre de ruta no puede prometer motorizado sin asignación real
**Problema:** La BD podía crear una solicitud con `status=error_pending_assignment` cuando el cliente no tenía motorizado, pero el reply de cierre seguía diciendo "Nuestro motorizado pasará a recoger la muestra". El estado operativo quedaba correcto, pero la conversación prometía algo falso.
**Regla:** El mensaje final de una ruta debe depender del courier real de `client_courier_assignment`. Si no hay courier, reemplazar cualquier promesa de recogida por coordinación manual de operaciones, dejar `requires_handoff=true` y `handoff_area=operaciones`. Los tests que no están probando falta de motorizado deben mockear un courier real para no ocultar el caso.

### L22 — Cliente nuevo no se captura en chat si la regla dice escalar
**Problema:** El bot tenia un Flujo B que pedia clinica, medico, direccion y telefono para clientes no registrados. Eso contradecia la regla base: alta de cliente siempre escala a recepcion/operaciones y el bot nunca registra ni toma datos extensos en chat.
**Regla:** Si una regla de negocio dice "siempre escala", no agregar subflujos de captura conversacional aunque parezcan utiles. La trazabilidad puede quedar en `requests`, pero los datos del alta se capturan desde recepcion/plataforma. Si existen sesiones persistidas a mitad de un flujo viejo, se pueden atender como compatibilidad, pero no deben existir nuevas entradas a ese flujo.

### L23 — La arquitectura documentada debe describir el sistema real
**Problema:** `docs/architecture.md` y los archivos de contexto para agentes seguian describiendo el diseño ideal inicial: solo Telegram, fases `collecting|done`, schema pequeno y limites de lineas que el agente ya no cumplia. Eso ocultaba deuda tecnica y confundia las pruebas esperadas.
**Regla:** Cuando el agente crece, actualizar la documentacion principal con el estado real antes de planear refactors. Separar "estado actual" de "objetivo/refactor pendiente" y anclar cada cambio a pruebas o decisiones vigentes.

### L24 — La forma de pago en una ruta no debe arrastrar el intent de contabilidad
**Problema:** En una ruta activa, el usuario respondia "pago en linea" cuando el bot pedia forma de pago y el modelo podia clasificarlo como `accounting`. Eso creaba una solicitud terminal incompleta o saltaba la confirmacion editable. Tambien podia descarrilar si el usuario decia la forma de pago antes de que tocara ese campo.
**Regla:** La fuente de verdad es el campo que el bot acaba de pedir. Si la pregunta activa es `payment_method`, normalizar la respuesta como dato de la ruta (`contraentrega`/`pago_linea`) y mantener `intent=route_scheduling`; si todavia falta otro campo, una forma de pago fuera de turno no cierra ni escala, se vuelve al campo faltante. Cubrir con test deterministico y revalidar con `validate_flows.py` usando modelo real.

### Formato de entrada

```
### L[N] — [Título del patrón]
**Problema:** [qué pasó]
**Regla:** [cómo evitarlo en el futuro]
```

### L[+] — Memoria de datos estables entre órdenes
**Problema:** al iniciar una orden de seguimiento, `_reset_order_fields` borraba médico/pago y el bot los repreguntaba en blanco; la memoria solo se reofrecía con la frase exacta "el de siempre". Los clientes que repiten veterinario/clínica se frustraban.
**Regla:** los datos estables (médico, dirección, pago) se conservan vía `_client_memory` + `_prev_order_snapshot` y se reofrecen en bloque al crear otra orden (`_carry_over_stable_fields`). NUNCA borrar memoria del cliente en los resets de orden; solo reiniciar datos del paciente. La resolución de "el mismo" debe caer a `_client_memory` aunque no exista snapshot.

### L[+] — Convertir entradas libres a catálogo solo con mapeo 1:1
**Problema:** capturar varios análisis de un mensaje como perfil personalizado es frágil porque `get_tests_by_codes_or_names` puede devolver varios tests por término ambiguo (ej. "química").
**Regla:** al auto-convertir texto libre a códigos de catálogo, exigir que cada ítem resuelva 1:1 (exactamente un test). Ante ambigüedad o ítem inexistente, hacer back-off y dejar el flujo normal/AI, nunca capturar a ciegas.

### L[+] — Backstops determinísticos para cerrar flujos que dependen del modelo
**Problema:** el cierre del perfil personalizado dependía 100% de que el modelo fijara `exam_type`; si no lo hacía, el bot repreguntaba "¿agregás otro?" sin fin.
**Regla:** todo paso de cierre crítico necesita un backstop determinístico. Si el estado (selected_tests no vacío, sin exam_type) más una señal clara del usuario (cerrar) bastan para avanzar, hacerlo en código, no confiar solo en el prompt.

### L[+] — Código muerto que contradice una regla de negocio = borrar, no tolerar
**Problema:** el "Flujo B" de cliente nuevo estaba definido pero nunca se invocaba, y registraba clínica/médico/dirección, violando "el bot nunca registra cliente nuevo".
**Regla:** el código muerto que además puede violar una invariante de negocio es un riesgo, no deuda inofensiva. Borrarlo, dejar que las sesiones legacy se auto-sanen, y cubrir con un test que pruebe que el flujo activo sigue escalando.

### L25 — El cierre tras confirmar debe ser determinístico (caso Luciano)
**Problema:** en `fase_4_confirmacion`, el "sí" del usuario solo cerraba la orden si el LLM emitía `fase_6_cierre`. El guardrail permitía cerrar pero no lo forzaba; en chats largos el modelo no siempre lo emitía y la orden quedaba trabada sin registrarse.
**Regla:** todo cierre crítico que dependa de una confirmación necesita un backstop determinístico. Si el estado (venimos de confirmación + orden completa) y la señal del usuario (confirma) bastan, cerrar en código, no confiar en que el modelo devuelva la fase terminal. Ver ERR-008.

### L26 — La IA interpreta el significado; las listas de tokens son fallback, no autoridad
**Problema:** ~52 detectores de tokens decidían la intención del usuario (confirma, es nuevo, "el mismo"). Cada forma nueva de decir algo rompía el flujo (caso Chuuck: "soy independiente" no estaba en la lista → bucle).
**Regla:** la interpretación del LENGUAJE se delega al LLM vía `user_intent_signal` (señal semántica), que los guardrails usan como FUENTE PRIMARIA; las listas de tokens quedan como FALLBACK. El código determinístico hace cumplir las REGLAS DE NEGOCIO, no interpreta lenguaje. Migrar por etapas, manteniendo los tests verdes. Ver ERR-011.

### L27 — Ante algo fuera de alcance: ofrecer derivar o seguir, nunca inventar ni clavarse
**Problema:** pedidos random o fuera de los 4 servicios (sucursal nueva, etc.) dejaban el bot clavado o intentando responder algo que no puede.
**Regla:** el bot tiene alcance cerrado (4 servicios). Todo lo demás cae a 3 destinos seguros: fuera de tema inofensivo → responder breve y retomar; no puede pero es legítimo → ofrecer "¿te derivo o seguimos?"; ininteligible → aclarar una vez y, si insiste, derivar. NUNCA inventar un dato ni responder como si pudiera hacer algo fuera de su alcance. Ver ERR-012, ERR-013.

### L29 — Los mocks ocultan bugs de integración: el cierre debe probarse contra la BD real
**Problema:** el cierre por Chatwoot no respondía nada. La suite (que mockea `db.create_request`) daba todo verde, pero el insert real violaba un CHECK constraint (`entry_channel="chatwoot"`) y lanzaba excepción, matando el turno. Los mocks probaban una "situación perfecta" que en producción no existía.
**Regla:** todo camino que ESCRIBE en la BD (sobre todo el cierre de orden) necesita al menos una prueba de integración contra la BD real (crear + verificar + borrar la fila), por cada canal (telegram y chatwoot). No declarar "funciona" un flujo end-to-end probado solo con mocks. Ante "no responde solo al final", sospechar primero de una excepción en el insert (constraints/columnas), no de la lógica conversacional.

### L28 — Red anti-bucle por estancamiento (corte duro universal)
**Problema:** distintas causas dejaban el bot dando vueltas (identificación, sedes); arreglar cada causa una por una no garantiza que no aparezca otra.
**Regla:** además de arreglar cada bucle, tener una red transversal: contar turnos consecutivos sin avanzar (`_offtrack_count` con señal `unclear`/`off_topic`) y derivar a una persona al 3º. Cualquier turno que encaja reinicia el contador. Es la garantía de "nunca se clava" independiente de la causa. Limitación actual: depende de la señal de la IA (ver ABIERTO-002).

### L30 — Verificar coherencia con el negocio y pedir OK ANTES de crear tests/flujos/cambios
**Problema:** al auditar, inventé un flujo de validación "cliente registrado sin motorizado" basándome solo en que el código lo contemplaba (ERR-003/L21), sin confirmar con el usuario si ese estado existe en su negocio. El usuario lo frenó: en su operación TODO cliente registrado tiene motorizado, así que ese caso no debe ocurrir y testearlo no tenía sentido. Corrección explícita del usuario: "verificá que tenga coherencia antes de hacer algo, o preguntame, o decime 'voy a hacer esto y esto por esta razón' y yo digo sí".
**Regla:** antes de crear flujos de prueba, tests o cambios que asuman una regla de negocio, validar que la regla sea real (preguntar o revisar datos), no deducirla de que el código "lo maneje". Que el código contemple un estado no significa que el negocio lo permita. Patrón obligatorio: enunciar "voy a hacer X, Y, Z por esta razón" y esperar el sí del usuario antes de ejecutar. El código que cubre un estado imposible según el negocio es deuda a revisar, no una feature a testear (ej. la rama "sin motorizado" si todo registrado tiene motorizado).

### L31 — Corregir un dato en la confirmación debe conservar la fase (caso Rocky, ERR-018)
**Problema:** al corregir un campo en `fase_4_confirmacion`, el handler usaba `_base_route_response`, que fija `phase=fase_2_recogida_datos`. Eso sacaba la conversación de la confirmación, y el "sí" posterior ya no cumplía `previous_phase == CONFIRMATION_PHASE`, así que el cierre determinístico no disparaba: re-mostraba el resumen y nunca registraba. Solo se vio con el modelo real (los tests mockeados no lo detectaban).
**Regla:** mientras el cliente edita el resumen sigue en la fase de confirmación. Todo handler que responda durante `fase_4` debe conservar `CONFIRMATION_PHASE` (no heredar la fase por defecto de un helper genérico), para que el "sí" cierre por el camino determinístico que ya existe. Más en general: un helper de respuesta con fase fija (`_base_route_response` → fase_2) no debe usarse tal cual dentro de un paso que requiere otra fase; sobreescribir la fase explícitamente. Ver ERR-018, emparentado con ERR-008 (cierre) y ERR-015 (entrada al resumen).

### L32 — El flujo MULTI-ORDEN debe aguantar turnos intermedios, herencia y "el mismo X" (ERR-023)
**Problema:** la primera orden funcionaba, pero la segunda en adelante fallaba: (1) el reset de la nueva orden solo se disparaba si la sesión estaba en fase terminal en ese turno EXACTO; un turno intermedio (charla) lo rompía y arrastraba los datos de la orden anterior; (2) el pago en línea heredado escalaba/registraba la orden de seguimiento VACÍA; (3) "el mismo propietario que el otro perro" (frase larga) caía al modelo y se confundía con el paciente; (4) la corrección no reconocía "la perra/se llama" como paciente → bucle.
**Regla:**
- El inicio de una orden de seguimiento NO debe depender de estar en fase terminal en ese turno: marcar que una orden ya se registró (`_order_registered` en `_finalize_request`) y detectar "otra orden" en cualquier turno posterior con un detector EXPLÍCITO (`_explicitly_wants_another_order`, no un "sí" suelto). Centralizar el inicio (`_begin_followup_order`) para que sea idéntico desde fase terminal o tras charla.
- Ninguna orden incompleta debe cerrarse/escalar: `_prevent_incomplete_route_closure` corre JUSTO antes de `_finalize_request`, después de TODOS los guardrails de cierre/handoff (incluido el escalado por `pago_linea` heredado).
- En la orden de seguimiento: datos del PACIENTE se piden de cero (no heredar, evita arrastre); los estables y el análisis se REOFRECEN para confirmar/cambiar (guardar el análisis en el snapshot).
- "El mismo X" debe priorizar el campo EXPLÍCITO (en `_SAME_AS_FIELD_KEYWORDS`, `owner_name` antes que `patient_name`, y sin keywords ambiguas como "perro/gato" en paciente) y resolver aunque la frase sea larga si hay campo explícito (no atarse al límite de 6 tokens). La corrección reconoce al animal ("perro/perra/gato…") como `patient_name`.
- Verificación: reproducir el multi-orden contra BD + modelo real (`diag_multiorden.py`), no solo la primera orden. Ver ERR-023.

### L33 — La comprensión del lenguaje es del LLM, no de detectores de tokens (ERR-024)
**Problema:** el agente "no entendía" sinónimos ("perra"=hembra canino), datos adelantados ni "el mismo X" porque short-circuits y ~40 detectores de tokens cortaban ANTES del LLM o reinterpretaban lo que el LLM ya entendía. Ej.: "el mismo, solo cambia el paciente" (al pedir propietario) → aplicado al paciente; "soy el Dr. X" en frase larga → médico no capturado.
**Regla:** el LLM interpreta QUÉ dijo el cliente (sinónimos, implícitos, intención, datos adelantados); el código SOLO hace cumplir reglas de negocio (cliente registrado, orden completa, escalar, corte horario). Principios concretos:
- Un short-circuit determinista NO debe cortar antes del LLM si la frase puede traer el dato: acotar "el de siempre / el mismo" a frases CORTAS (≤6 tokens); las largas siguen al LLM.
- Para "el mismo X" usar el campo PREGUNTADO (contexto) y recuperar su valor del snapshot, NO el campo mencionado en la frase. `_CHANGE_TOKENS` distingue "lo que cambia" de "el mismo".
- Reforzar la captura semántica en el prompt (R26 sinónimos/implícitos/datos en frases largas; R27 "el mismo X, cambia Y").
- Los detectores de tokens quedan como FALLBACK (rellenar huecos que el LLM dejó vacíos, p. ej. `_recover_doctor_from_text`, `_recover_enumerated_answer`), nunca pisan lo que el LLM ya capturó.
- Verificar con lenguaje NATURAL real (`diag_comprension.py`), no con las palabras exactas. El LLM no es 100% determinista: los fallbacks cubren los casos comunes. Ver ERR-024, L26.

### L34 — Preventa no es una orden: responder primero, identificar después
**Problema:** preguntas normales antes de comprar/probar el servicio (metodología, cobertura, si retiran muestras, casos post-mortem) se trataban como inicio de orden. El gate de identificación pisaba respuestas humanas con "dame NIT", y una explicación clínica corta podía capturarse como `clinic_name`.
**Regla:** antes de identificar cliente, distinguir preventa/metodología de una orden explícita. Si el usuario pregunta cómo funciona A3, responder breve y natural; solo pedir NIT cuando quiera programar. La extracción determinística de cliente debe aceptar nombres libres solo si el LLM marcó `provides_client_identifier`, hay marcador claro ("soy de X"), o parece un nombre corto real; nunca capturar motivos clínicos como clínica. Ver ERR-027.

### L35 — La señal de cliente no registrado gana antes del lookup
**Problema:** cuando el bot esperaba NIT/nombre, "No estoy registrado" se capturaba como `clinic_name` por ser una frase corta y terminaba en una búsqueda absurda contra la BD.
**Regla:** si la IA marca `new_or_unregistered_client` o el texto declara claramente que no está registrado, limpiar `clinic_name`/`tax_id` antes de consultar la BD y escalar directo a atención. Los fallbacks de nombre libre nunca deben pisar esa señal semántica. Ver ERR-030.

### L36 — Memoria multiorden no gana contra cambio explícito de cliente
**Problema:** después de cerrar una orden, frases como "otra veterinaria" u "otros clientes" podían quedar tratadas como otra orden del mismo cliente y heredar médico/dirección.
**Regla:** antes de reutilizar memoria o cerrar una confirmación, detectar cambio explícito de cliente en singular y plural (`otra veterinaria`, `otros clientes`) y reiniciar identificación. La memoria ayuda solo si el cliente sigue siendo el mismo. Ver ERR-031.

### L37 — Limpiar puentes del habla antes de buscar nombres de cliente
**Problema:** "Nombre de la clínica mía es Animal Pet" se buscaba como `Mía Es Animal Pet`, aunque `Animal Pet` sí existía.
**Regla:** al extraer nombre tras marcadores como veterinaria/clínica, quitar puentes conversacionales (`mía es`, `mi ... se llama`, `es`) antes del lookup. Si el nombre limpio matchea y la frase real no, el bug es extracción, no BD. Ver ERR-032.

### L38 — Post-cierre y memoria multiorden requieren señales explicitas y backstops
**Problema:** en retesteo real, un `sí` suelto o la palabra `orden` tras el cierre podia abrir una orden duplicada; frases compuestas como "el mismo médico y el mismo propietario" solo reutilizaban un campo; y pasos dependientes del LLM (especie ambigua, corrección con valor, perfil por etiqueta) podian repetir fallback o perder datos.
**Regla:** despues de cerrar una orden, solo iniciar seguimiento con señal explicita de nueva orden (`otra orden`, `quiero programar ruta`), no con afirmaciones ambiguas. Los datos compuestos y cierres criticos necesitan backstop deterministico que capture todos los campos del turno y retome el primer dato faltante. Ver ERR-033.

### L39 — Los guardrails de avance no deben pisar respuestas de lookup
**Problema:** un mensaje largo podia capturar datos de orden y tambien disparar lookup de cliente; si el lookup encontraba opciones, el guard de "primer faltante tras avance" reemplazaba esa respuesta por "dame NIT/nombre", ocultando las opciones.
**Regla:** cuando un paso deterministico ya produjo una respuesta especifica de identificacion (`_client_match_options` o `_client_not_found`), ningun guardrail generico de progreso debe sobrescribirla. Los extractores de cliente deben soportar marcadores naturales en frases largas (`la veterinaria ... es X`). Ver ERR-034.

### L40 — Toda frase real se procesa como paquete: datos + preguntas + BD
**Problema:** frases reales mezclan intencion, pregunta lateral, identificador de cliente y datos de orden. Si un guard de preventa corre antes del lookup, o si solo se escucha el campo que "tocaba", el bot responde humano un pedazo pero pierde datos utiles o se queda parado.
**Regla:** antes de devolver una respuesta lateral/preventa, verificar si la misma frase trae identificador (`NIT`, `soy de X`, `veterinaria ... es X`) y dejar que pase por lookup. Luego preservar la respuesta lateral y retomar con el primer dato faltante. Las conversaciones imperfectas deben vivir en `tools/scripts/diag_real_messy_flows.py`. Ver ERR-035.

### L41 — Catalogo generico no es analisis cerrado
**Problema:** `analisis de sangre` no existe como prueba unica con codigo/precio; guardarlo como `exam_type` cierra la orden con un texto libre y deja al cliente sin opciones reales. Preguntas como `que analisis hacen` tampoco deben caer en repregunta generica.
**Regla:** frases genericas de catalogo deben mostrar opciones concretas con codigo/precio y dejar `_test_menu_options` seleccionable. Si el usuario pregunta por especies/animales, responder esa duda antes de interpretar `analisis` como pedido de catalogo. Ver ERR-036.

### L42 — Una respuesta operativa fija solo aplica a PREGUNTAS, no a ordenes impacientes
**Problema:** la frase fija "Si, recogemos muestras con motorizado asignado..." se disparaba ante cualquier mencion de `recoger/recogida/motorizado`, sin distinguir una pregunta ("¿ustedes recogen?") de una orden impaciente ("programen la recogida ya", "recogela hoy"). Como la respuesta lateral no avanzaba el flujo, re-preguntaba el mismo campo → bucle; y antes de identificar, tapaba el escalado del cliente no registrado.
**Regla:** una respuesta operativa lateral solo debe dispararse si el mensaje es realmente una PREGUNTA por el servicio (signo `?`/`¿` o marcador interrogativo) y NO trae verbo imperativo de programar. Si el cliente ordena, no interceptar: dejar que el flujo capture/cierre o escale. Validar con el simulador adversarial `tools/scripts/sim_cliente.py`, no con respuestas del LLM hardcodeadas. Ver ERR-037.

### L45 — Agregar análisis a un perfil del catálogo no debe perder el precio base (ERR-039)
**Problema:** elegir un perfil del catálogo (504, $22k) y luego agregarle un análisis (1601, $16k) mostraba el total como $16k, ignorando el perfil base. La base se perdía porque el perfil quedaba en `exam_type` como texto (sin `_selected_profile_code/price`) y "agregar análisis" entraba al menú genérico de análisis sueltos, que reseteaba a "perfil a medida desde cero".
**Regla:** el total de una orden con perfil base + agregados se calcula con `calculate_profile_adjusted_total` (base + agregados − quitados), no con `calculate_custom_profile_total` (solo agregados). Si `exam_type` es un perfil del catálogo pero falta el `_selected_profile_code`, resolverlo (`_resolve_profile_base_if_missing`) ANTES de calcular el total, como backstop path-independent en `_order_summary_lines`. Excluir "Perfil personalizado…" (ese sí es desde cero). Ideal a futuro: agregar análisis a un perfil debe entrar a la personalización del base (`_profile_customizing`), no al menú de sueltos. Verificar el total reconstruyendo el estado real de la sesión, no solo el camino feliz. Ver ERR-039.

### L44 — "No sé qué pedir" necesita guard determinista; y distinguir cambio TOTAL vs PARCIAL del análisis (ERR-038)
**Problema:** el flujo "no sé / qué me recomiendas" lo resolvía el LLM: listaba perfiles amontonados en una línea, la selección quedaba sin código/precio (resumen sin valor), no respondía el precio al confirmar, y en multiorden arrastraba el perfil de otra especie. Además "no sé... perro" disparaba el detector de corrección ("no"=corregir, "perro"=paciente) y borraba el paciente.
**Regla:**
- Mostrar opciones (perfiles por especie) y capturar la selección debe ser DETERMINÍSTICO, con código y precio reales (`_store_selected_profile_fields`), para que el resumen muestre el valor. El LLM improvisa formato y pierde el código/precio.
- Un pedido de recomendación/"no sé" debe interceptarse ANTES de los detectores de corrección (que reaccionan a "no"/"perro") y ANTES de los otros guards de catálogo (que capturan el guess del modelo). Si no, el orden del pipeline gana y el guard real no dispara.
- Distinguir CAMBIO TOTAL ("otro análisis", "no sé recomiéndame" → limpiar y reofrecer desde cero por especie) de AJUSTE PARCIAL ("el mismo pero sin X", "igual más Y" → MANTENER el perfil base y solo agregar/quitar, preguntando lo que falte). Nunca limpiar todo ante un ajuste parcial: la gente dice "todo igual salvo esto". Nunca registrar un perfil de especie distinta a la del paciente.
- Validar con el modelo real reproduciendo la conversación del usuario (`diag_perfil_recomendacion.py`), no solo con tests mockeados. Ver ERR-038.

### L46 — Interpretar por contexto/intención, nunca por longitud del mensaje (ERR-040)
**Problema (corrección directa del usuario):** el cliente eligió una opción de la lista de coincidencias con una respuesta corta de confirmación ("exacto, es la primera" = opción 1) y el bot la tomó como cliente nuevo o como nombre de otra veterinaria. La causa: heurísticas que deciden por CANTIDAD de palabras (`_confirms_new_client` y `_looks_like_bare_client_name` usan "≤4 palabras"). El usuario fue explícito: "esa lógica de cuatro palabras es una mierda… mucha gente te dice cuatro palabras para decir sí; tenés que entender lo que dice, no por cuántas palabras tenga".
**Regla:**
- Nunca clasificar la intención por longitud (nº de palabras/letras). Una respuesta corta puede ser confirmación, selección, pregunta o dato — el largo no lo determina.
- Cuando hay un estado de respuesta pendiente (lista de opciones, pregunta concreta), interpretar el mensaje PRIMERO en ese contexto: si resuelve la pregunta abierta (p. ej. `_select_client_match` mapea "la primera"→opción 1), eso gana sobre reinterpretarlo como identificador/cliente nuevo. La IA interpreta el significado (`user_intent_signal`); el código hace cumplir la selección de forma determinista.
- Un "exacto/sí/dale" que acompaña una selección confirma esa selección; no es "soy cliente nuevo".
- Las heurísticas por longitud que quedan (corte de ≤4 palabras) son frágiles y deben migrarse a comprensión por contexto/señal del LLM, no parcharse con más frases. Ver ERR-040 y ERR-011.

### L43 — Testear con una IA-cliente adversarial, nunca con respuestas del LLM hardcodeadas
**Problema:** los tests que fijaban la salida del LLM (`_ai_reply(...)` con `confidence: 1.0`) siempre pasaban porque uno mismo escribia la respuesta "correcta"; afirmaban que el agente estaba bien cuando con datos reales se rompia (bucles, no escalar). Daban falsos positivos.
**Regla:** el agente conversacional se valida con modelo real respondiendo a inputs imperfectos. `tools/scripts/sim_cliente.py` pone una IA a actuar de cliente humano caotico (typos, datos en desorden, evasivo, impaciente, no registrado, particular) contra `process_turn` real, con un juez-IA que lee la transcripcion. Lo perfecto/mockeado del agente se elimino (ERR-037). Conservar solo tests de logica pura/infra (rules, db helpers, webhooks, dashboard).

### L47 — Una pregunta pendiente se re-pregunta al final del turno; nunca se asume por progreso del mismo turno (ERR-046)
**Problema (corrección directa del usuario):** con la confirmación de dirección pendiente ("¿Es correcta?"), el cliente respondió otra cosa ("quiero un análisis de orina") y el bot dio la dirección por confirmada en silencio y saltó a la siguiente pregunta. El usuario fue explícito: si el cliente no confirma y salta a otra cosa, hay que responderle a lo que dijo (sin perder el dato) pero SIEMPRE volver a la pregunta pendiente hasta obtenerla.
**Regla:**
- "El flujo ya avanzó" solo cuenta con datos de TURNOS ANTERIORES (`prev_captured`); lo capturado en el turno actual no da por respondida la pregunta que el bot acaba de hacer.
- Ante una respuesta esquiva: conservar todo lo que el cliente adelantó, dejar que el pipeline le responda (menú, dato, precio), y cerrar el turno re-preguntando lo pendiente. La inyección va DESPUÉS de la cadena de guardrails para que un menú/sugerencia no la pise (una respuesta puesta antes de la cadena puede ser sobrescrita).
- Mismo patrón que la identificación (lista de coincidencias): lo pendiente se resuelve explícito (confirmar / rechazar / corregir con un dato nuevo), no por inferencia.

### L48 — Los datos con plata viven en UNA estructura; el texto libre del modelo nunca es fuente de verdad (ERR-050)
**Problema (prueba real del usuario, chat 4, 2026-07-04):** el cliente agregó un análisis a un perfil ya elegido y el resumen final cobró solo el perfil base ($24.000 en vez de $40.000). El agregado existía únicamente como texto en `exam_type` ("Perfil X + Parcial de Orina $16k") escrito por el modelo; `selected_tests` (la estructura que alimenta el total y el payload) quedó vacío. Además, los fixes previos por detección de frase (RESUELTO-014) no cubrían las variantes nuevas ("agregarle un análisis más", "agregale un análisis de orina" en afirmativo) — cada frase nueva rompía por otro costado.
**Regla:**
- Todo dato que afecta dinero (análisis, precios, agregados/quitados) debe vivir en UNA estructura (`selected_tests` + `_selected_profile_*`) y el resumen/total se calcula SIEMPRE de ahí. Si el modelo lo anota como texto libre, un guardrail lo resuelve a la estructura o lo descarta — nunca queda "flotando" en un string (`_enforce_profile_exam_type_integrity`).
- Los fixes por detección de frase no cierran esta clase de bug; solo el invariante estructural lo cierra. Al arreglar un ruteo, preguntarse: "si el ruteo vuelve a fallar con otra frase, ¿el dinero sigue correcto?" — si la respuesta es no, falta el invariante.
- La mención de un ÁREA del catálogo ("orina", "sangre") en un pedido de agregar va SIEMPRE al menú del área; nunca se resuelve por parecido de nombre a un test suelto ("orina" → Cortisol en Orina = cobrarle $33k no pedidos).
- En los lookups difusos, el mensaje completo va primero; los términos sueltos son solo fallback. Y una selección de menú con palabras alrededor ("el parcial de orina está bien") debe matchear la opción antes de que otra heurística ("está bien" = seguir al pago) se la trague.

### L49 — El QA que encuentra bugs es adversarial, con datos reales y con doble lectura (ERR-051)
**Problema:** la suite unitaria (188 verdes) y los flujos guiados de validate_flows no encontraron ninguno de los 7 hallazgos del QA adversarial contra la BD real: precio inventado en una orden, un perfil de $130.000 que nadie pidió, payloads con precio 0. Todos aparecieron recién cuando una IA-cliente conversó libre contra el agente real con clientes/catálogo reales.
**Regla:**
- Antes de mostrar el agente al cliente, correr la batería adversarial contra la BD REAL (no mocks): personas-IA con objetivos realistas, `ALEGRA_ENABLED=false`, spies para capturar lo creado y limpieza selectiva al final. `create_pending_client_review` SIEMPRE bloqueada en QA (inserta en `clients` real).
- El juez-IA solo, no alcanza: marcó BIEN una orden con precio inventado y MAL un flujo correcto (contraentrega "debía escalar"). Toda transcripción se lee también con ojo humano/propio, y todo hallazgo de dinero se verifica contra el catálogo real antes de reportarlo.
- Patrón de diseño confirmado dos veces (ERR-050, ERR-051): el modelo puede ESCRIBIR lo que quiera, pero nada que afecte dinero puede FLUIR como texto libre — todo pasa por catálogo/estructura o se descarta. Los atajos deterministas que interceptan un turno deben verificar que el mensaje no traiga MÁS que lo que el atajo maneja (confirmación + datos en bloque + pago en un solo mensaje es normal en clientes reales).

### L50 — Resolver la LÓGICA del fallo, no la palabra que lo disparó (corrección directa del usuario, 2026-07-11)
**Problema:** los fixes venían atacando el fraseo puntual ("antes de cerrar quiero agregar" → detector de tokens) cuando el usuario señaló que ningún cliente repite las palabras exactas. Los dos patrones LÓGICOS reales detrás de sus tests que rompieron al agente:
1. **Retroceso de paso:** el flujo solo sabe avanzar. Cuando el cliente quiere volver a un paso anterior (agregar un análisis cuando ya se le pregunta el pago, corregir un dato en plena confirmación), el "empuje" del paso actual pisa la intención. La solución no es detectar la frase: es que el empuje de CUALQUIER paso ceda ante la señal semántica de cambio (`user_intent_signal=correction`) del modelo.
2. **Corrección puntual ≠ reinicio:** "quiero cambiar el cliente" (o cualquier dato puntual) NO significa "empezar de cero". La orden en curso se conserva completa; se re-verifica solo lo que el cambio afecta (identidad + dirección) y se re-confirma el resto — nunca re-preguntar dato por dato lo que el cliente ya dio.
**Regla:**
- Ante un bug conversacional, primero formular la LÓGICA del fallo en una frase sin citar palabras del chat ("el flujo no sabe retroceder", "corregir X borra Y"). Si el fix propuesto solo funciona con el fraseo del reporte, es parche de palabra: buscar el punto donde la INTENCIÓN debería mandar.
- Los "empujes" de paso (pago, confirmación, oferta) ceden ante `user_intent_signal` de cambio/corrección; los tokens quedan de red.
- Cambiar un dato conserva todos los demás. El reset total solo aplica cuando la orden anterior ya quedó registrada.

### L51 — Un test que finge la respuesta del modelo no detecta bugs reales (corrección del usuario, 2026-07-14)
**Problema:** teníamos ~14 tests que mockeaban `ai.generate_turn` con una respuesta hardcodeada (el reply y los `captured_fields` que el modelo "diría") y sobre esa realidad inventada validaban el guardrail. El usuario lo señaló: ninguna de las conversaciones donde encontramos bugs se parecía al dato mockeado. El bug real es JUSTAMENTE que el modelo, en vivo, interpreta un input inesperado distinto a como el mock supone; fijar la salida del modelo tapa la única parte que falla.
**Regla:**
- **Nunca** hardcodear la respuesta del LLM (`patch(generate_turn, return_value=...)`) para "probar el flujo". Eso no es una prueba, es una tautología: verifica el guardrail contra una realidad que vos inventaste.
- Hay tres tipos de "mock" y solo uno es inútil: (A) fingir la respuesta del modelo → **eliminar**; (B) lógica pura con el texto REAL del cliente (`_confirms_address("sisi")`, `resolve_tests("cuadro hematico")`, un validador con un código inválido) → **es la red buena, mantener**; (C) mock de infraestructura (Supabase/Telegram) → necesario, no es "dato de comportamiento".
- La cobertura de un escenario conversacional end-to-end va al **modelo real** (`validate_flows.py`, QA adversarial con OpenAI + Supabase real). Un test determinista solo prueba la función determinista, con el dato tal como se cuela.
- Al escribir un test, preguntar: "¿estoy fijando lo que el modelo devuelve?". Si sí, o lo paso a lógica pura sobre la función que hace cumplir la regla, o lo muevo al QA de modelo real. Refuerza [[feedback_real_model_validation]].

## L52 — Un campo del schema que nadie lee es cobertura falsa (ERR-076, 2026-07-21)

`pending_intents` está en el schema, lo llena el modelo, se persiste y se reinyecta al prompt…
y aparece **0 veces en `prompt.py`**: al modelo nunca se le explicó qué poner ahí. Su único
consumidor con efecto es `enforcers/resultados.py`. Lo mismo con 3 valores del enum
`user_intent_signal` (`provides_requested_data`, `same_as_previous`, `farewell`), que el código
resuelve por listas de tokens en atajos pre-LLM mientras descarta la señal que ya tiene.

**Regla:** un campo del schema necesita las tres patas — el prompt lo documenta, algún código lo
consume, y un test exige que siga consumiéndose. Sin las tres, es código muerto que aparenta
cobertura. `tests/test_pipeline_invariants.py` ahora lo hace cumplir.

## L53 — Ajustar el mock para que el test pase verde es fabricar el resultado (2026-07-21)

Al verificar ERR-076 el flujo E2E daba rojo porque la lista de análisis del validador estaba
hecha a mano y no tenía Sodio/Potasio, aunque el agente sí los registraba (resuelve contra
`list_catalog_tests`, que nunca estuvo mockeado). La salida fácil —agregarlos al mock— la frenó
el usuario: *"no tienes que hacer nada con datos mock, no sirven"*.

**Regla:** cuando un mock y la realidad se contradicen, el que se corrige es el mock, cargando
los datos reales — no ajustando valores a mano hasta que dé verde. `validate_flows.py` ahora
carga el catálogo real de análisis (159) y de razas (332), con la lista mínima solo como fallback
sin red. Es la misma lección que L51, un escalón más abajo: no alcanza con usar el modelo real
si los datos con los que se lo evalúa son inventados.

## L54 — Un docstring que declara una regla de negocio es una decisión, no una descripción (2026-07-21)

Tres bugs de la misma sesión, todos de DINERO o de datos, vivían en una línea de código cuyo
comentario los justificaba:

- `_select_profile_from_menu`: *"Un perfil es una sola elección: devuelve el primero que
  matchee"* → `picks[0]` tiraba el 3 y el 6 de "1, 3 y 6" (ERR-077). El parser ya los resolvía
  bien; la pérdida estaba una capa más arriba, escrita a propósito.
- `apply_implied_animal_fields`: *"sin pisar un dato que el cliente ya dio de forma explícita"*
  → la condición hacía exactamente lo contrario y "Jorge Toro" volvía Bovino a un Equino
  (ERR-078).
- El filtro `1 <= n <= len(options)` no distinguía cantidad de opción; con menús cortos el
  número caía fuera de rango y el bug quedaba tapado por casualidad (ERR-079).

**Regla:** cuando un docstring afirma una regla de negocio ("un perfil es una sola elección",
"una orden es de un paciente"), tratarla como una decisión que hay que VERIFICAR contra el
negocio, no como documentación de lo que el código hace. Dos de las tres se contradecían con su
propia implementación. Al leer el código de un bug, comparar SIEMPRE lo que promete el
comentario con lo que ejecuta la línea siguiente.

**Corolario de método (funcionó):** aislar la capa antes de fijar la causa. Correr el parser
solo, con las opciones reales del menú, mostró que devolvía los 3 códigos correctos y movió la
búsqueda a la capa de arriba en un paso. Y verificar contra la base ANTES de elegir el enfoque
evitó "arreglar" el bug metiendo códigos de perfil en `selected_tests`, donde no resuelven y el
total habría vuelto a quedar corto — el mismo bug con otra cara.

## L55 — Un flag pendiente de una fase debe morir cuando la conversación cambia de pregunta (2026-07-22)

ERR-080: `_awaiting_additional_test` quedó armado en la fase de análisis ("Si 3" → "¿qué
análisis quieres agregar?"), sobrevivió al paso de pago y al resumen, y cuando el cliente
confirmó con "Si" el handler del flag interceptó el turno ANTES del cierre determinístico.
Resultado: bucle infinito y una orden confirmada que nunca se registró (`request_id=None`).
El flag era legítimo cuando se armó; el bug fue que nadie lo bajó al cambiar de pregunta.

**Regla:** cada flag de "estoy esperando X" tiene que limpiarse en el punto donde el bot hace
una pregunta NUEVA que lo supersede (el resumen supersede "¿qué agrego?"; un menú nuevo
supersede el menú viejo — mismo patrón que `_store_test_menu_options` con menús mutuamente
excluyentes). Al agregar un flag de espera, buscar en el mismo commit TODOS los puntos del
flujo que cambian la pregunta activa y bajarlo ahí. Un flag pegado convierte la respuesta
correcta del cliente en un mensaje irresoluble.

**Corolario (ERR-081, mismo chat):** las ventanas donde el flujo espera UN dato ("la dirección
correcta") tienen que contemplar que el cliente responda con OTRO tipo de dato (un nombre de
sede). Si el modelo lo captura en un campo que el pipeline ya no mira (la identificación vive
tras `if not client_id`), el dato entra como texto suelto y cruza identidades. La señal de
alerta: un campo capturado por el modelo que ningún código vuelve a validar contra la base.

## L56 — Una carga de datos no está completa hasta que un verificador punta a punta dé cero (2026-07-22)

ERR-085: la carga del roster dejó los médicos en `professionals` pero 188 veterinarias sin
fila en `clients` — una decisión de diseño del script ("solo con NIT, e inactivas") que nadie
volvió a mirar desde lo que el BOT puede hacer: identificar al cliente. El usuario lo descubrió
en un test en vivo ("Agrocolombia no aparece"). Dos agravantes: la lectura de verificación
truncaba en 1.000 filas (tope de PostgREST) y daba números falsos, y el matching laxo de
1 token casi le asigna el NIT de otra veterinaria a "Tu Vet Friend".

**Regla:** cada actualización de "Documentos de actualizacion" termina con
`tools/scripts/verify_update_documents.py` en cero — el verificador compara el documento
contra lo que el BOT consulta (no contra tablas intermedias). Y en Supabase, TODA lectura
de tabla completa se pagina con `.range()`: un `.limit(10000)` devuelve 1.000 en silencio.

**Corolario de NITs:** un NIT es identidad de facturación (DIAN). Nunca se asigna por
parecido de 1 token, y nunca se pisa uno existente sin decisión del usuario (conflicto
Club Animals: quedó reportado, no adivinado).

## L57 — Un default que abre en vez de cerrar convierte la falta de configuración en un agujero (ERR-098, 2026-07-28)

`_auth_required` de `app/platform_api.py` exige el token **solo si `PLATFORM_API_TOKEN`
existe**. Como la variable no está en el `.env` y `.env.example` la rotula "opcional", la
API que expone los 992 clientes quedó abierta a internet — verificado por la URL pública de
ngrok durante el QA. Nada falla, nada avisa: la API responde 200 con normalidad. El fallo se
manifiesta **por ausencia**, que es el caso que más fácil llega a producción, porque desplegar
sin definir una variable "opcional" es lo normal.

**Regla:** un control de acceso nunca se condiciona a que su propia configuración exista. Si
falta el secreto, se cierra y se grita — no se abre en silencio. Al revisar un decorador de
auth, la pregunta es: *"¿qué pasa si la variable está vacía?"*; si la respuesta es "pasa
todo", está mal escrito.

**Corolario de QA:** los guardias de seguridad hay que medirlos con la configuración real,
no leyendo el código. Aquí el código "tiene autenticación" y la instalación no la tiene.

## L58 — Una pieza sin cobertura no es una pieza rota: hay que medirla antes de opinar (2026-07-28)

Entramos a este QA asumiendo que el portal y el dashboard eran la zona de riesgo, porque no
tenían ninguna cobertura de UI y `dashboard.py` son 2.364 líneas con 33 KB de JS sin probar.
El primer recorrido HTTP dio **10/10 en el portal y 14/14 en el dashboard**, sin un solo 500
ni una traza de Jinja. El riesgo real estaba en otro lado: en una variable de entorno
ausente y en el flujo conversacional, que sí tiene 537 tests.

**Regla:** "no está probado" y "está roto" son afirmaciones distintas; confundirlas hace
gastar el esfuerzo de QA en el lugar equivocado. Antes de priorizar por intuición, correr un
smoke barato sobre cada pieza — un recorrido de 35 rutas costó minutos y reordenó las
prioridades de toda la sesión.

**Corolario:** el mismo QA cometió el error en chico. Se marcó "/solicitudes no muestra la
orden" como fallo cuando la pestaña simplemente no tiene esa columna: el dato estaba ahí.
Antes de reportar una ausencia, verificar que el lugar donde se busca sea el correcto.

## L59 — El QA automático mide lo que alguien pensó en medir (ERR-099, 2026-07-28)

La sesión de QA end-to-end corrió 551 tests, 105 flujos contra el modelo real y 8
conversaciones del corpus de Chatwoot. El bug más grave del día —cambiar de cliente en la
confirmación dejaba el NIT, la dirección y el motorizado del cliente anterior, o sea factura
a uno y retiro en la puerta de otro— lo encontró **el usuario en los primeros diez minutos
de usar el bot por Telegram**.

No fue mala suerte. Los 35 flujos prueban corregir **datos de la orden** (paciente, raza,
edad, dirección); ninguno probaba corregir **la identidad del cliente**. El harness heredó el
punto ciego de quien lo escribió: se prueba lo que uno imagina que el cliente hará.

**Regla:** una batería verde acota el riesgo de lo que cubre, no del sistema. Antes de dar
por bueno un módulo, preguntarse **qué clase de cosa no está en la lista** — acá la
distinción era "datos de la orden" vs "identidad", y toda una mitad no existía. Y reservar
siempre una prueba con una persona usando el producto de verdad: encuentra la categoría que
falta, no el caso que falla.

**Corolario (repite L55 y ERR-081, por tercera vez):** si el modelo puede escribir un campo
que ningún código vuelve a validar contra la base, ahí hay un bug esperando. `clinic_name`
era exactamente eso. Cuando un campo identifica algo (cliente, NIT, sede), cambiarlo tiene
que **re-resolverlo contra la base**, nunca solo reescribir el texto.

---

## L60 — Un guion perfecto prueba el guion, no el producto (2026-08-12)

Para reproducir ERR-096 armé una conversación con el cliente mock "Veterinaria San Roque" y
respuestas ideales ("canino", "labrador", "macho"). Dio verde y casi cierro la ficha. El
usuario lo frenó: *"crea un perfil y vaya respondiendo como un ser humano normal, no con
datos moqueados que son respuestas perfectas a las preguntas, porque si no se va a
solucionar nunca nada"*.

Con un cliente real de la base y una IA respondiendo como persona apareció en el primer
intento un bug que el guion perfecto no mostraba (ERR-103: un perfil pedido por su código se
perdía). Y la diferencia de gravedad fue enorme: con el guion la orden cerraba mal —sin el
perfil—, con el cliente real **no cerraba ninguna orden**.

**Regla:** validar el agente exige las tres cosas juntas — **modelo real + datos reales de la
base + respuestas humanas imperfectas**. Falta una y la prueba mide otra cosa. Extiende L51
(que ya prohibía mockear la respuesta del modelo): el mock del DATO es tan engañoso como el
mock del modelo. Herramienta: `tools/scripts/sim_cliente_real.py` (lecturas contra Supabase,
solo escrituras mockeadas, cliente actuado por IA).

**Corolario sobre el juez-IA:** dos de los tres veredictos "MAL" de ese día eran del guion,
no del bot — la persona simulada tenía instrucciones de quejarse aunque el dato estuviera
bien. Un veredicto automático se lee, no se acata: hay que mirar la transcripción antes de
declarar un bug.

**Corolario de arqueología:** ERR-103 era ERR-080 arreglado a medias. El docstring del fix de
ERR-080 describía el agujero con precisión ("un código de PERFIL no resuelve como análisis")
pero el parche se aplicó a un solo carril. Cuando una ficha explica una causa de fondo,
buscar TODOS los lugares donde esa causa aplica, no solo donde se manifestó.

---

## L61 — Un QA que mide con lista de frases exactas miente igual que el bot (2026-08-12)

Escribí `qa_cobertura_catalogo.py` para verificar que el agente nunca niegue algo que está en
la base. Primera corrida: **16/16 verde**. Mientras tanto, en la misma pantalla, el bot decía
*"No ubico ese código"*, *"No tengo el 2211 en el catálogo"* y *"No alcanzo a identificar ese
código"*.

Mi detector buscaba frases exactas —"no encuentro", "no existe"— y esas tres no estaban en la
lista. **Cometí en la herramienta de medición el mismo error que venía corrigiendo en el
agente**, y por poco le reporto al usuario que estaba todo bien con el bug vivo.

Al cambiarlo por un patrón (un "no" cerca de un verbo de tener/hallar/identificar) aparecieron
4 fallos reales, y uno de ellos —el código 2110, etiquetado `ambos`— destapó que la causa
principal **no era la que veníamos persiguiendo**: al modelo no se le inyectaba el catálogo de
análisis, y eso fallaba para cualquier especie.

**Regla:** un verificador que busca coincidencias literales hereda el punto ciego de quien lo
escribió. Antes de confiar en un QA nuevo, **validarlo contra fallos conocidos**: darle de
comer respuestas que SÍ son fallas y confirmar que las marca. Un QA en verde que nunca vio un
rojo no prueba nada.

**Corolario:** el mismo día, tres atajos pre-LLM distintos y una cuarta pregunta lateral
tuvieron que ceder para que el bot entendiera al cliente. Cada uno estaba "protegiendo" algo
con una lista de palabras, y cada uno tapaba un problema real debajo. Cuando un atajo decide
por lista de tokens antes de que el modelo lea el turno, no está resolviendo: está escondiendo.

## L62 — Un feature flag apagado por defecto es una decisión de producto disfrazada de config (2026-08-14)

El usuario reportó que el bot le pedía la forma de pago orden por orden, cuando lo acordado
con A3 era una sola forma de pago y una sola factura por pedido. Su reacción fue exacta:
*"eso es una de las cosas que habíamos aclarado"*.

Tenía razón, y el flujo correcto **ya estaba escrito y funcionando** — detrás de
`PEDIDOS_ENABLED`, que nació en `false` y no estaba en el `.env`. Yo levanté el entorno sin él
y le dije que ese era "el flujo que va a producción". Le entregué a probar lo contrario de lo
acordado y lo presenté como lo definitivo.

**Lo que el flag escondía era peor que el flag.** Al encenderlo aparecieron cuatro bugs, uno
de ellos un bloqueo total: el cliente respondía "Sí" al *"¿Confirmas estos datos?"* y el bot
contestaba *"¿Qué análisis quieres agregar?"* — la orden no se registraba nunca. Los 656 tests
pasaban porque **todos corrían con el flag apagado**: existían tests de la capa de datos, del
dashboard y del barrido de pedidos, pero ninguno del carril conversacional. La ruta que decide
cuándo se cobra y cuántas facturas salen era la menos probada de las dos.

**Regla:** cuando algo está acordado con el cliente, el default del código es `true`. Un flag
en `false` no es "prudencia": es la garantía de que el comportamiento acordado no corre en
ningún lado y de que su código se pudre sin cobertura. Si el flag existe para poder apagar
algo en emergencia, el default sigue siendo `true` y el `false` es la emergencia.

**Corolario de medición:** la suite verde no significaba nada porque medía la rama que NO iba
a producción. Antes de dar por bueno un flag, correr la suite en **las dos** configuraciones y
mirar qué se rompe. Y si un QA sortea sus casos al azar (el de catálogo lo hacía), necesita
semilla fija: sin `--seed`, la caída de 5/5 a 2/5 parecía ruido en vez de una señal.

## L63 — Sacarle una instrucción al modelo sin darle el reemplazo es dejarlo improvisar (2026-08-14)

Reescribí el PASO 4 del prompt para que el bot dejara de pedir la forma de pago por orden.
Quité la instrucción vieja, expliqué que el pago es del pedido… y no le dije qué hacer en su
lugar. El modelo llenó el hueco solo: empezó a ofrecer *"¿quieres agregar otro análisis?"*
apenas se elegía uno, el flujo daba vueltas y **no llegaba nunca al resumen**.

Lo detecté con un guion en vivo contra el modelo real, y confirmé que era regresión MÍA
corriendo el mismo guion contra el código anterior (`git stash`). Sin esa comparación lo
habría atribuido a la variabilidad del modelo: los QA daban 8/10 y 7/10 en corridas seguidas,
y el ruido tapaba la señal.

Después cometí el segundo error: intenté arreglarlo **insistiendo en el prompt** ("no ofrezcas
agregar análisis por tu cuenta"). No alcanzó — el modelo lo siguió haciendo. Lo que funcionó
fue sacarle la decisión: el enforcer toma el turno en cuanto el análisis es nuevo, falte lo que
falte, y una función determinística decide si ofrecer, pedir el dato que falta o resumir.

**Regla:** una instrucción del prompt no se borra, se **reemplaza**. Y si el comportamiento
importa para el flujo, no se pide por prompt: se hace cumplir con un guardrail. El prompt
sugiere; el código garantiza.

**Corolario — comparar contra la línea base, no contra la memoria.** Ante un número que empeora
(25/25 → 23/25), la pregunta no es "¿será el modelo?" sino "¿qué da el código anterior con
ESTE mismo caso?". Aislar una variable por vez (restauré solo `prompt.py` y volví a medir)
convirtió una sospecha difusa en un diagnóstico en dos corridas. Es el mismo principio del
`--seed` de L62: sin reproducibilidad no hay diagnóstico, hay opinión.

## L64 — Una pregunta que ofrece dos cosas produce respuestas que no significan nada (2026-08-14)

Escribí el cierre del resumen así:

> ¿Confirmas estos datos? Si quieres, puedes cambiar algún dato o agregar otro análisis.

El cliente respondió **"Si"** y la orden no se registró. Y tenía razón el "Si": esa pregunta
ofrece dos cosas y termina con la segunda, así que un sí no dice a cuál responde. **Ni una
persona lo sabría.** No fue el modelo el que se equivocó: fue el texto el que hizo imposible
acertar.

Invertir el orden —oferta primero, pregunta al final— lo resuelve de raíz:

> Si quieres cambiar algún dato o agregar otro análisis, decímelo.
> ¿Confirmas estos datos?

**Regla:** una pregunta al cliente tiene UNA respuesta esperable. Si el texto ofrece dos
caminos, el último que se nombra es el que se va a contestar — así que la pregunta que
importa va última, y las alternativas antes. Antes de escribir un mensaje con dos opciones,
probar a responderlo con un "sí" y ver si se entiende.

**Corolario técnico:** el desambiguado del texto no alcanza, porque el estado también se
confunde. El "Si" caía en el carril de agregar análisis porque una marca de "te estoy
ofreciendo agregar" quedaba viva detrás del resumen. Cuando dos pasos pueden atender el mismo
turno, hay que decidir explícitamente cuál manda — y el que no manda **no puede dejar estado
encendido**. Es la tercera vez en dos días que el mismo flag suelto rompe el cierre
(ERR-107, ERR-109): la lección no es "acordate de limpiarlo", es que el paso que muestra el
resumen debe apagar todo lo que compita con él.

**Y el guard tiene que ser contextual.** Mi primera versión ("un sí pelado siempre confirma")
rompió 5 tests, con razón: cuando el bot acaba de preguntar *"¿querés agregar otro análisis?"*,
un "sí" significa exactamente eso. Lo que decide no es la palabra sino **a qué pregunta
responde**. Un guard que ignora el contexto no arregla la ambigüedad: la mueve de lugar.

## L65 — Un atajo determinístico no puede leer media oración y decidir por toda (2026-08-14)

El usuario lo dijo mejor que cualquier ficha: *"no tiene que entender una frase o una palabra
puntual, tiene que entender el contexto de toda la oración. A veces entiende una palabra
puntual y no entiende todo el resto, y por eso se confunde"*.

Caso: **"Si análisis quiero perfil 653"**. El bloque que atiende el reofrecimiento de datos
estables corre ANTES del modelo y decide con detectores de tokens. Vio el "Si" inicial,
respondió su plantilla y tiró el resto de la frase. El 653 se perdió y la orden siguió con el
perfil heredado que el cliente pedía cambiar — plata mal cobrada.

Lo irónico: el sistema tenía todo. `_profile_codes_from_text` devolvía `['653']` y
`_detect_correction_field` devolvía `exam_type`. Nada de eso se usó, porque otro detector
—el del "sí"— ganó la carrera y retornó.

**Mi primer plan fue agregarle detectores al atajo**, y era el error de nuevo: más listas para
tapar el agujero que dejan las listas. El usuario me corrigió a tiempo.

**Regla:** un atajo determinístico solo puede responder cuando el mensaje **no dice nada más**.
La pregunta correcta no es *"¿contiene un sí?"* sino **"¿queda algo si le sacamos el sí?"**. Se
mide por lo que SOBRA en el mensaje, no por lo que se reconoce — así funciona con cualquier
fraseo y no hay casos que ir agregando. Verificado con 4 formas distintas de pedir lo mismo:
4/4 contra el modelo real.

**Corolario — dónde SÍ va lo determinístico.** El segundo bug del mismo día se arregló mirando
**qué campo cambió en el estado**, no qué palabras usó el cliente. Esa es la división correcta:
el modelo interpreta la oración; el código verifica el resultado y hace cumplir la regla. Un
guardrail que intenta interpretar compite con el modelo y pierde; uno que verifica estado lo
complementa.

## L66 — Verificar el ESTADO, no el texto de la respuesta (2026-08-14)

El bot dijo *"Perfecto, agrego Sodio y Potasio al pedido"*. El estado guardado tenía
`selected_tests = None`. **Los análisis nunca se agregaron.** Si el cliente confirmaba, la
orden salía sin lo que pidió y facturada de menos — y no tenía forma de enterarse, porque la
conversación decía exactamente lo que él esperaba leer.

Ese bug sobrevivió a tres pruebas humanas y a toda la suite. Ninguna lo vio, porque todas
miraban lo mismo que el cliente: **el texto**. Apareció recién cuando consulté la sesión en la
base y comparé lo dicho contra lo guardado.

**Regla:** cuando un turno modifica la orden, el test verifica el CAMPO, no la frase. Un
`assert "agrego" in reply` no prueba nada: prueba que el bot sabe decir "agrego". Lo que hay
que afirmar es `selected_tests == [...]`. Y el código, además, no puede acusar un cambio sin
haber confirmado que quedó aplicado.

**Corolario — el arreglo parcial puede ser peor que el bug.** Con el guard corregido pero el
resto igual, la batería contra el modelo real dio **1 de 6**: ya no mentía, pero ahora
*"dale, añadime sodio y potasio"* **registraba la orden sin los análisis**. Cambié un fallo
visible (un acuse falso) por uno silencioso (una orden cerrada de menos). Sin medir el estado
con seis fraseos distintos, lo habría dado por arreglado y entregado.

**Corolario — quién debe decidir.** El carril dependía de que un detector reconociera el verbo
("agregar") o de que el modelo marcara la señal correcta. Con "agreagar" falló el detector; con
"dale, añadime…" falló la señal. La salida no fue mejorar ninguno de los dos, sino **cambiar
quién decide**: ahora el mensaje se resuelve contra el CATÁLOGO, que es la fuente de verdad y
no depende de cómo se escriba el verbo. 6/6, typos incluidos.

## L67 — Cuando el fantasma sobrevive a tres candados, el culpable no es el que mira el candado (2026-08-15)

Tres fixes seguidos apuntaron al MODELO (que re-emitía los análisis de la orden anterior
desde el historial), y el replay seguía fallando. La vía real era otra: una función
determinística re-escaneaba `_mixed_request_text` —el TEXTO del pedido original, guardado
por un fix legítimo (ERR-076)— y esa marca no estaba en la lista de reset de la frontera
entre órdenes. El residuo cruzaba de la orden 1 a la 2 por un camino "de confianza".

**Cómo se encontró en una pasada, tras tres intentos fallidos:** un wrapper sobre CADA
función del pipeline imprimiendo cuándo cambia el campo. `[] -> ['1404','1405']` con nombre
de función al lado. Diez minutos de instrumentación valen más que tres días de hipótesis.

**Regla 1:** cuando un valor reaparece tras limpiarlo, instrumentar la CADENA completa antes
de reforzar el guardia de una puerta: el que entra puede estar usando otra.

**Regla 2 — la de la frontera:** toda marca `_` que guarde CONTENIDO de la orden (texto del
pedido, colas de ambiguos, contadores) tiene que estar en `_ORDER_RESET_FIELDS`. Una marca
que arrastra contenido entre órdenes es dinero mal cobrado esperando turno. Al crear una
marca nueva, la pregunta obligatoria es: ¿qué pasa con esto cuando la orden cierra?

**Regla 3:** los "escritores de confianza" también necesitan provenancia. El re-escaneo de
ERR-076 era correcto dentro de la orden; nadie se preguntó qué pasaba si el insumo venía de
OTRA. Un dato sin dueño (¿de qué orden es este texto?) tarde o temprano se aplica donde no
corresponde.

## L68 — El cliente de QA debe ser de REGLAS, no otra IA (2026-08-17)
El cliente-IA del estrés rindió 7 bugs reales y después su ruido dominó el veredicto: los
fallos rotaban entre rondas por descarrilamientos del simulador, no del agente. El usuario
lo nombró exacto: "quiero resolver problemas que saltan realmente, no que la IA se invente
errores". Un cliente de reglas (fraseos fijos de conversaciones reales, respuesta por la
ÚLTIMA pregunta del texto del bot) hace que cada rojo sea un bug reproducible del agente.
En su primer día cazó 3 bugs que 9 rondas de estrés no aislaron (ERR-130/131/132, uno de
pérdida silenciosa de dinero). Regla: la IA explora; las reglas certifican.

## L69 — Si un fix testeado "no cambia nada" en vivo, verificá QUÉ proceso responde (2026-08-17)
ERR-134/135 estaban bien y en verde; dos pruebas humanas seguidas "fallaron igual" porque un
Flask huérfano de otra sesión seguía escuchando :5000 con código viejo (Windows permite el
doble bind). Se quemaron dos ciclos de reparación contra un proceso fantasma. Antes de tocar
más código ante un "sigue igual": netstat al puerto, contar listeners, confirmar el PID que
sirve. El verificador de sesión ahora lo chequea solo.


## L70 — Verificar el ESTADO REAL antes de listar pendientes (2026-08-25)
Al pedir la lista de lo que faltaba de una llamada, el primer impulso fue reconstruirla desde
los documentos de auditoría. El usuario cortó: "hice ya muchos de estos cambios, verifica el
estado actual del proyecto realmente". Y era cierto: de los 5 bloqueantes documentados, 4
estaban implementados y el quinto había cambiado de forma. Los documentos de estado envejecen
más rápido que el código. Regla: una lista de pendientes se arma leyendo el repo (flags,
migraciones aplicadas, tests), no releyendo el acta que la originó.

## L71 — Un sinónimo se SUSTITUYE, nunca se suma (2026-08-25)
Al mapear la jerga del gremio ("hemograma" → "hematico"), la primera versión agregaba el
término traducido a los del cliente. Con dos tokens en la frase, el resolvedor los leyó como
DOS análisis pedidos y "leishmaniasis" pasó a cotizar $189.000 en vez de $70.000. El barrido
lo cazó antes de tocar nada, pero la lección vale para cualquier expansión de texto: si el
motor de abajo interpreta "más tokens" como "más ítems pedidos", enriquecer la entrada
inventa pedidos. Y el diccionario nunca manda sobre el catálogo: si la palabra existe como
nombre real, esa gana.

## 2026-09-08 — Dos formularios para el mismo dato no pueden verse distinto

**Qué pasó.** El usuario notó que pedir un análisis desde el portal "se ve muy distinto"
a la plataforma. Era cierto y no era solo estético: el cliente elegía de un
`<select multiple>` con 275 análisis sin buscador y un solo perfil de 163; el personal
tenía buscador, casillas, chips y varios perfiles. El que usa la herramienta todos los
días tenía la buena; el que entra de vez en cuando, la mala.

**Patrón.** Cuando existan dos pantallas que capturan el MISMO dato para roles distintos
(staff y cliente), compartir el widget y el molde visual, no reescribirlo más pobre del
lado del cliente. Compartir la lógica de negocio (`resolve_catalog_selection` ya estaba
compartida, y ahí no hubo problema) no alcanza: la UI también se duplica y se degrada.

**Regla.** Antes de escribir un formulario nuevo, buscar si ya existe uno que capture lo
mismo y reutilizar su template/JS/CSS. Acá `new-request.js` y las clases de `app.css`
sirvieron sin tocar una línea: el JS ya tenía guardas para los campos que no existen en
el otro contexto.

## 2026-10-19 — Una prueba contra localhost deja producción desconectada si no se revierte

**Qué pasó.** Para probar el bot por WhatsApp/Telegram apunté el Agent Bot de Chatwoot (el
de PRODUCCIÓN, es uno solo) a ngrok. Terminó la prueba, se apagó Flask/ngrok y la URL quedó
ahí: los mensajes reales de clientes iban a un túnel muerto. Además, los tests y la demo
local mandaban avisos reales al Telegram de reportes porque leen el `.env` real.

**Regla.** Todo cambio temporal sobre un recurso compartido con producción (outgoing_url,
webhooks, flags del `.env`) se revierte en el MISMO bloque de trabajo en que termina la
prueba, y se verifica con una lectura. Cualquier proceso que no sea producción (tests, demo,
capturas) arranca con el bot de avisos apagado.

## 2026-10-19 — Un servicio caído puede estar apagado a propósito

**Qué pasó.** Render respondía 503 «Service Suspended» y lo reporté como un problema urgente
a resolver. El usuario lo había apagado él mismo mientras se terminan los cambios.

**Regla.** Ante un servicio de producción apagado, primero decir lo que se ve y preguntar si
es intencional, sin presentarlo como incidente. El estado vigente queda en la memoria
`project_produccion_render`.

## 2026-10-28 — Una lista de "escrituras simuladas" se desactualiza sola: la red va en el transporte

**Qué pasó.** Los arneses de QA simulan las escrituras parcheando funciones de `db` una por
una. Cada función nueva que se agrega después queda afuera sin que nadie lo note: el barrido
de pedidos abandonados (ERR-186) cerraba pedidos reales y avisaba a clientes reales desde el
estrés; `validate_flows.py` no simulaba la factura y con `ALEGRA_ENABLED=true` iba a la cuenta
real de Alegra; `record_custom_profile_use` modificaba perfiles reales de clientes. Se
detectó al poner `red_segura.py`: 962 escrituras bloqueadas en una sola tarde.

**Regla.** Todo arnés que corra contra la base real activa `tools/scripts/red_segura.py`
ANTES de importar la app, y al final mira `red_segura.bloqueos`. La lista de parches es para
que el flujo funcione; la red es para que nada salga si la lista quedó vieja. Una corrida con
bloqueos inesperados no se da por buena hasta saber quién intentó salir.

## 2026-10-29 — Un «no» pelado no es una corrección: si no se entiende, se repregunta

**Qué pasó.** Primera prueba real por WhatsApp. A «¿otra orden para otro paciente? … si eso
es todo, seguimos con la forma de pago» el cliente contestó «No» y el bot preguntó «¿qué dato
de la orden quieres corregir?»; al «Ninguno» siguiente mostró el menú de parasitología. La
rama de corrección post-cierre corre ANTES del cierre del pedido y la lista de palabras de
corrección incluye «no» a secas, así que cualquier negativa (hasta «no, eso es todo») se la
llevaba. Hubo que destrabar la sesión a mano.

**Regla (del usuario).** Si una respuesta corta no se entiende, el bot repregunta qué quiso
decir («¿cargamos otra orden o cerramos el pedido?»), nunca adivina ni salta a otra rama.
Con señal clara avanza; sin señal clara repregunta UNA vez; a la segunda toma la lectura más
probable (patrón ya existente para el «sí» pelado). Una lista de tokens compartida no puede
contener palabras que cambian de significado según la pregunta previa («no»): el contexto
lo da el estado, no la palabra.

## 2026-10-29 — El primer día real de un cron se mide, no se da por bueno

**Qué pasó.** Los crons de Render fallaban en silencio desde el 27/10 (exit 127). Los arreglé a
la mañana y a las 12:09 les sumé la sync de Alegra. A la tarde la base de Supabase (cómputo Nano,
0,5 GB) se saturó: refresco completo de la vista materializada de Anarvet cada hora aunque no
hubiera informes nuevos, reescritura de 11.700 analitos idénticos por hora, 2.500 facturas
reescritas por hora y el panel de sistema releyendo 30.000 filas cada 2 minutos. Plataforma y
bot caídos 80 minutos (ERR-196).

**Regla.** Cuando algo pasa a correr solo (cron, hilo, autorrefresco), el primer día se mira con
números: filas leídas y escritas, segundos, tuplas muertas, y el tamaño del cómputo que lo
recibe. Un proceso periódico escribe solo lo que cambió y refresca solo si escribió. Y antes de
poner una base en producción, mirar en qué cómputo está: «plan Pro» no quiere decir que el
proyecto no esté en Nano.

## 2026-11-09 — Un arreglo no puede depender de que el cliente diga la frase esperada

**Qué pasó.** Para el bucle del análisis propuesto (ERR-198) armé un atajo que aceptaba la propuesta
si el mensaje era «ese está bien», «dale» y parecidos. El usuario lo frenó: «no hagamos que sí o sí
tenga que decir una palabra mágica… el ser humano nunca va a decir lo mismo». Con el modelo real,
«Va, ese me sirve» ni siquiera llega como `affirm`: llega como `provides_requested_data`.

**Regla.** Aceptar o rechazar lo decide la señal del modelo, leída con el contexto de lo que el bot
acaba de preguntar; las listas de palabras solo cubren el turno sin señal. Antes de dar por bueno un
carril de comprensión, probarlo con el modelo real y cinco o seis fraseos que NO estén en ninguna
lista, incluidos los de rechazo.

## 2026-11-09 — Un pedido del cliente se repite con un ejemplo antes de proponer nada

**Qué pasó.** A3 escribió «qué forma hay, no para dar de baja sino para eliminar registros de
clientes». Lo leí como «borrar clientes» y propuse cambiar la regla de borrado de clientes. El usuario
me frenó dos veces («lee bien lo que te pasé»): lo que quieren es borrar un registro puntual DE un
cliente, una orden o un análisis que se cargó mal o de más.

**Regla.** Cuando el pedido viene en palabras del cliente y admite dos lecturas, antes de proponer se
le devuelve al usuario la lectura con un ejemplo concreto («¿es borrar a la veterinaria X, o borrar la
orden A3-2026-050 de la veterinaria X?»). La palabra que el cliente usa para sus datos («registros»,
«análisis») casi nunca es el nombre de una tabla: se traduce mirando qué ve él en pantalla.

## 2026-11-10 — El destino de un informe lo elige una persona; leer el PDF solo sirve para frenar

**Qué pasó.** A3 pidió subir 400–500 informes por día sin llenar un formulario por cada uno. Propuse
que la plataforma leyera cada PDF y decidiera sola a qué veterinaria iba. El usuario lo frenó: «no
puede llegar un análisis a un cliente equivocado… mínimamente tiene que seleccionar de qué clínica es».

**Regla.** En todo lo que llega a un cliente (informes, avisos, facturas) el destino lo decide una
persona con un dato explícito: la veterinaria elegida. Lo automático puede FRENAR (el NIT del PDF no
coincide, la orden es de otra clínica) pero nunca ELEGIR. Cuando el cliente pide «menos pasos», el
recorte va en los datos accesorios (paciente, análisis), no en la elección del destino.

## 2026-11-16 — Un fallo que solo se muestra en pantalla no existe para quien lo tiene que arreglar

**Qué pasó.** Dos pedidos con pago en línea quedaron sin borrador en Alegra. El motivo lo vio en un cartel
quien cargó la orden y se perdió: `facturar_pedido` devolvía el aviso pero no lo escribía en ningún lado.
Cuatro días después no se pudo saber si fue el medio de pago, un ítem inactivo o un contacto que faltaba.

**Regla.** Todo camino que termina en «no se pudo» escribe el motivo completo en el log y, si es de dinero,
también en la base. Y cuando se arregla algo con un valor que no se pudo probar (acá, el medio de pago en
línea), se anota qué mirar en el primer caso real y se mira: no alcanza con que el caso común funcione.

## 2026-11-16 — Lo que una API devuelve no es lo que acepta; y «el buscador encontró algo» no es identificar

**Qué pasó.** Dos errores de la prueba de A3 del 12/11 nacieron de dar por bueno un dato sin el caso que lo
desmiente. (1) ERR-199 copió los campos de pago como Alegra los DEVUELVE; al escribir van con los nombres al
revés y todo pago en línea rebotó. La prueba con contraentrega no lo mostró: los dos campos valen `CASH`.
(2) El bot reabría una conversación derivada si el buscador de clientes devolvía cualquier cosa: «Médico
veterinario» devuelve «Centro Medico Veterinario…» y el bot contestó encima de la asesora.

**Regla.** Un valor para ESCRIBIR en un servicio externo se prueba con el caso en que los campos difieren,
no con el simétrico; si no se puede probar, queda anotado qué mirar en el primer caso real. Y un buscador
difuso nunca decide solo: para dar a alguien por identificado hace falta una palabra propia del nombre o el
NIT (`nombre_concuerda`). Antes de dar por buena una regla de «silencio», probar las frases que dice el
asesor, no solo las del cliente.

## 2026-11-16 — Dos sesiones en la misma carpeta: mirar `git status` antes de editar y avisar

**Qué pasó.** Mientras arreglaba el PDF de A3, otra sesión trabajaba en el mismo repo sin commitear (cobro,
emisión, Alegra) y un script suyo truncó la bitácora de 5.400 líneas a 34. Se detectó por un `wc -l` y se
recuperó desde git.

**Regla.** Al retomar una sesión larga, `git status` y `ListAgents` antes de tocar nada. Si hay otra sesión
en el repo: avisarle qué archivos y funciones se van a editar, editar con cambios chicos (nunca reescribir
un archivo entero) y no restaurar ni commitear lo ajeno: se le avisa a quien lo cambió. Los archivos de
`tasks/` se agregan al final con append, y después se cuenta que no hayan perdido líneas.

## 2026-12-11 — Lo que el cliente eligió hacer a mano no es «falta automatizar»

**Qué pasó.** Al revisar qué quedaba por automatizar empecé a evaluar que el informe de Anarvet se
publicara solo en el portal. El usuario frenó: A3 decidió cargar los datos en Anarvet y subir el PDF a mano,
y el código ya lo decía (`dashboard_anarvet.py`: «La publicación la decide una persona»). En la misma charla
corrigió dos ideas más: el cobro de contraentrega no puede depender de que el motorizado apriete un botón
(«nunca lo va a apretar»), y la cobertura no puede limitarse a Bogotá ni a una lista (A3 ya se había quejado):
todo cliente se toma y se muestra, esté donde esté.

**Regla.** Antes de proponer automatizar un paso, buscar si es manual por decisión del cliente (comentario en
el código, decisión, bitácora) y, si lo es, sacarlo de la lista y nombrarlo así. Un botón solo automatiza si
quien lo tiene que apretar lo va a apretar: al motorizado no se le suman tareas administrativas. Y ninguna
regla geográfica rechaza ni esconde un cliente: lo que no se reconoce se suma como zona nueva y A3 decide el
motorizado.

## 2026-12-11 — Una cifra que se le promete al usuario se mide con la misma función que va a usar la pantalla
- La hoja de aprobación decía que la localidad aproximada acertaba «85-90 %». Esa mañana se había medido con
  etiquetas de `territory` (solo barrios y localidades). La pantalla usa `_localidad_cliente`, que también
  ubica por número de zona, y con esas etiquetas acertaba 68 % (3 de 5 vecinos) u 83 % (4 de 5).
- Regla: antes de poner un número en una propuesta, medirlo con el mismo código y los mismos datos que va a
  usar la implementación. Si al implementar el número cambia, decírselo al usuario con las dos cifras y
  elegir la opción que respeta lo prometido (acá: acertar antes que cubrir).

## 2026-12-11 — Un «antes y después» para el cliente no muestra el antes como falla
- Armé el antes/después con el «antes» al 9/11 y frases como «cada pago se confirmaba a mano», «el PDF no
  quedaba atado y el cliente no recibía aviso», más cifras de problemas (22 de 30 en «Asignada», 167 sin
  emparejar, 493 invisibles). El usuario: eso lo deja mal frente a A3 y además no era así como A3 conocía la
  plataforma (Wompi y el envío del PDF por chat ya existían).
- Regla: en un documento para el cliente, el «antes» es la plataforma tal como el cliente la conocía hasta la
  actualización, descrito en neutro («lo hace el equipo»), sin cifras de problemas ni culpas. El «después»
  cuenta lo que se agregó. Pocas palabras: estado por paso y una etiqueta corta con lo nuevo. Si algo
  depende de una configuración de A3, una nota al pie neutra, no un reproche. Ante la duda sobre cómo era
  un paso, no afirmarlo.

## 2026-12-14 — Lista de problemas de una llamada: estado real primero, y leer lo que se dijo
- Corrección del usuario: le sugerí arreglar el aviso al motorizado, las etapas y la asignación sin mirar
  el estado del proyecto, y eso ya estaba resuelto o demostrado en la llamada. Además leí como pedido
  («recibos de pago automáticos») lo que Sergio dio como ejemplo de lo que él armó.
- Regla: para cada queja de una transcripción, primero ver qué hay hoy (decisiones, todo.md, código,
  datos) y recién después decir qué falta. Separar el pedido del ejemplo o la queja general.
- Si la transcripción parece cortada (la duración del encabezado no coincide con el último minuto),
  decirlo y pedir el resto antes de dar la lista por completa.

## 2026-12-16 — «Al final» quiere decir después de cerrar lo demás con el usuario
- Corrección del usuario: había pedido dejar el chat para el final, para tratarlo aparte y con foco. Terminé los
  otros cuatro temas y seguí derecho con el chat, sin avisarle que lo demás estaba listo.
- Regla: cuando el usuario separa un tema «para después», al terminar lo anterior PARAR, mostrar qué quedó resuelto y
  qué falta, y esperar que él abra el tema siguiente. Vale más si ese tema toca el flujo conversacional.

## 2026-12-16 — Las reglas se pisan porque le creen a la etiqueta, no porque sobren
- Pedido del usuario: ordenar las reglas sin tirarlas («todas esas reglas las hicimos por algo») y leer todo el
  historial antes de tocar, para no repetir los bucles.
- Regla: ante reglas que se pisan, no moverlas ni sumar palabras. Buscar el dato del que dependen todas (acá, la
  etiqueta del modelo) y validarlo una sola vez, antes que ellas, contra lo que el cliente escribió.
- Regla: al sumar un paso a una charla, seguirla hasta el final. La falla de corregir desde el resumen (ERR-212) ya existía
  y solo apareció al continuar la charla después de «volver».

## 2026-12-16 — Al chat se lo prueba con clientes difíciles y mirando la orden, no el texto
- Pedido del usuario: nada de preguntas fáciles; romperlo como lo rompen los clientes y partir de sus conversaciones.
- Las pruebas simuladas daban todo en verde. Con el modelo real y clientes que escriben todo junto aparecieron órdenes
  perdidas y análisis cobrados de más que también están en el código desplegado.
- Regla: en cada prueba del chat contar las órdenes, los análisis y el total. Una charla puede sonar bien y cobrar mal.
- Regla: antes de agregar una regla para una respuesta corta, ver si el modelo sabía qué se le había preguntado al cliente.
- Regla: cada arreglo se vuelve a probar con charlas que no se usaron para hacerlo.

## 2026-12-16 — Subir a GitHub también cambia Render, aunque el deploy automático esté apagado
- Render aplica `render.yaml` cuando el push lo modifica: publica la versión y pisa toda variable que tenga `value:`.
  Así se apagó `ALEGRA_EMISSION_ENABLED`, encendida a mano el 11/12 con OK del usuario.
- Regla: antes de un push que toque `render.yaml`, comparar cada `value:` con lo que hay en Render, y aplicar las
  migraciones antes del push. Lo que se cambia a mano en Render no puede tener `value:` en ese archivo.

## 2026-12-16 — Una prueba que «salió bien» se relee y se suma
- El usuario dio la prueba por buena y la charla sonaba perfecta, pero la segunda orden se cobró $44.000 de menos.
- Regla: después de cada prueba real, comparar lo que el cliente pidió con lo que quedó registrado, análisis por análisis
  y peso por peso, antes de darla por cerrada.
- Regla: lo que el bot dice que registra sale de los datos guardados, nunca de lo que el modelo recuerda de la charla.
