# Contrato del flujo conversacional — A3 Laboratorio Veterinario

> **Propósito:** este documento es la fuente única de verdad sobre QUÉ pasos del flujo
> están APROBADOS por el cliente y NO se deben tocar. Antes de modificar cualquier paso,
> Claude debe avisar ("voy a tocar X, por esto") y esperar OK explícito. Si un paso está
> marcado ✅ APROBADO, no se modifica salvo pedido directo del usuario.
>
> **Regla de oro:** un paso aprobado no se rediseña como efecto colateral de arreglar otro.
> Si arreglar un bug obliga a tocar un paso aprobado, PARAR y avisar primero.

**Última actualización:** 2026-08-31
**Rama:** `fix/agente-robustez-multiorden`

---

## Leyenda de estado

| Símbolo | Significado |
|---|---|
| ✅ APROBADO | El usuario confirmó que funciona bien. No tocar. |
| ⚠️ A CORREGIR | El usuario reportó que funciona mal. Hay que arreglarlo (avisando antes). |
| 🔴 REGRESIÓN | Funcionaba y se rompió en una edición reciente. Revertir/arreglar con prioridad. |
| ⏳ POR CONFIRMAR | Falta que el usuario diga si está bien o mal. |

---

## Mapa de fases

```
fase_0_bienvenida → fase_1_clasificacion → fase_2_recogida_datos
   → fase_4_confirmacion (CONFIRMATION_PHASE) → fase_6_cierre  (contraentrega)
                                              → fase_7_escalado (pago en línea / cliente nuevo / pagos)
```

---

## Bloques del flujo

### B00 · Motorizados por WhatsApp (antes de todo)
- **Qué hace:** si el número que escribe al WhatsApp de A3 es el celular de un motorizado activo
  (tarjeta en Motorizados), el bot no lo atiende como cliente ni le pide la autorización de datos.
  Le manda sus recogidas pendientes (atrasadas, hoy, mañana, próximas: orden, veterinaria, dirección)
  o le dice que no tiene. Su conversación queda guardada sola como «Chat de avisos» de la tarjeta,
  así los avisos de asignación le llegan ahí (WhatsApp solo deja escribirle 24 h después de su
  último mensaje: se le pide que escriba cada mañana).
- **Marcar recogida:** nombra la orden («la 13» o «A3-2026-013») → el bot pregunta con el botón
  «Recogí A3-2026-013» → con ese botón la orden pasa a `picked_up` (evento con `source:
  whatsapp_motorizado`). Una orden nombrada al pasar nunca cambia de estado sin el botón. No le
  avisa nada al cliente.
- **Dónde:** `app/motorizado_chat.py`, llamado desde `_process_chatwoot` antes de B0.
- **Reglas:** se comparan los 10 últimos dígitos del celular. Si no se puede consultar la base, el
  mensaje sigue el flujo de siempre; si falla después de reconocerlo, se disculpa y no cae al flujo
  de clientes. Un número cargado como motorizado ya no puede probar el flujo de cliente.
- **Estado:** pedido directo del usuario (2026-11-10): sin autorización de datos, ver y marcar
  recogida, el número de prueba de A3 queda como motorizado. ⏳ POR CONFIRMAR en la prueba real.

### B00a · Botón «Recogí» del mensajero y avisos de etapa al cliente (decisión 018)
- **Mensajero:** el aviso de asignación llega con el botón «Recogí A3-…»; cuando escribe, recibe su
  lista y un botón por recogida pendiente (hasta 10). Tocarlo pasa la orden a «Recogida» por
  `estados.avanzar` (historial con su nombre). Escribir el número sigue funcionando.
- **Cliente:** al recogerse la muestra y al publicarse el resultado le llega un aviso al portal y a
  su chat confiable (`app/avisos_cliente.py`); por WhatsApp fuera de 24 h, solo con plantilla.
- **Estado:** OK del usuario (2026-12-11). ⏳ POR CONFIRMAR en la prueba real.

### B000 · Un asesor está atendiendo: el bot no habla (Chatwoot)
- **Qué hace:** si la conversación de Chatwoot está **abierta**, **asignada a un asesor** y alguien de
  A3 la miró en las últimas 12 h (`ASESOR_ACTIVO_HORAS`), el bot no responde nada: ni autorización de
  datos ni agente. Lo lee del mismo aviso de Chatwoot que trae el mensaje del cliente (`status`,
  `meta.assignee`, `agent_last_seen_at`); no consulta nada.
- **Cuándo vuelve el bot:** cuando el asesor marca la conversación como **resuelta** (el próximo
  mensaje del cliente abre una conversación nueva, sin asesor) o cuando pasan las 12 h sin que nadie
  de A3 la mire. Derivar a un EQUIPO no silencia: hasta que una persona la toma, nadie atiende.
- **Si el asesor se demora (2026-11-25, informe de A3, OK del usuario):** si el cliente lleva más de
  60 min (`ASESOR_ESPERA_MINUTOS`) esperando respuesta de una persona (`waiting_since` de Chatwoot),
  el bot retoma: «Perdón la demora 🙏 Nuestros asesores están ocupados en este momento. Mientras
  tanto, te ayudo por acá:» + el menú, con la sesión desde cero. En Chatwoot deja una nota interna,
  desasigna al asesor y pone la conversación en «pending». `asesor.demorado`,
  `agent.retomar_tras_demora`, `chatwoot.liberar_asesor`.
- **Dónde:** `app/asesor.py`, llamado desde `chatwoot_webhook` / `_process_chatwoot`, después de B00
  (el motorizado siempre recibe su lista) y antes de B0.
- **Estado:** OK del usuario (2026-11-16) tras la prueba de A3 del 12/11, donde el bot contestó encima
  de la asesora (ERR-204). ⏳ POR CONFIRMAR en la prueba real.

### B000a · Conversación vieja: arranca de cero (cualquier canal)
- **Qué hace:** si el último mensaje guardado de la conversación tiene más de 12 h
  (`ASESOR_ACTIVO_HORAS`), el mensaje que llega recibe el saludo con el menú y la sesión queda limpia:
  sin fase, sin datos a medias, sin marcas («recién cerré una orden», «te pedí el NIT», derivaciones)
  y sin cliente identificado (se vuelve a identificar). No llama al modelo ni crea solicitudes.
  Las órdenes ya confirmadas no se tocan: están en la base y el pedido abierto lo cierra el barrido
  de la hora (decisión 011). El cliente final bloqueado (`_blocked`) sigue callado.
- **Dónde:** `app/agent.py::process_turn`, apenas después del chequeo de `_blocked`
  (`_conversacion_vencida` + `_reinicio_por_inactividad`). Si un asesor atiende (B000), ni llega.
- **Estado:** OK del usuario (2026-11-25) tras la prueba de A3 del 21/11: un «hola» cuatro días
  después de un cierre automático derivó a un asesor, dejó mudo al bot y creó una solicitud
  fantasma (ERR-206). Reemplaza el vencimiento que ERR-204 aplicaba solo a una derivación.
  ⏳ POR CONFIRMAR en la prueba real.

### B0 · Autorización de datos (solo WhatsApp)
- **Qué hace:** antes del menú, un mensaje con la política de tratamiento de datos de A3 y los
  botones «Sí» y «No». Con «Sí» sigue todo como siempre: el saludo con las 4 opciones. Con «No» avisa
  que no puede seguir y, si la persona vuelve a escribir, pregunta otra vez.
- **Dónde:** `app/privacidad.py`, llamado desde `_process_chatwoot` antes del agente. Evidencia en
  `privacy_consents` (migración 040): se le preguntó, aceptó o rechazó, con la respuesta, la versión y
  el enlace de la política.
- **Reglas:** la autorización es por número, no por conversación. Un «sí» sin pregunta previa no
  autoriza. Lo que no se entienda se vuelve a preguntar. Estos mensajes no entran al historial del
  agente, así el primer turno real sigue viendo una conversación vacía. Si la verificación falla, el
  bot sigue atendiendo y llega el aviso técnico.
- **Estado:** pedido directo del usuario (2026-11-09, propuesta del 28/09). Pendiente de la prueba
  real por WhatsApp y de que A3 apruebe el texto.

### B1 · Bienvenida y clasificación de intención
- **Qué hace:** saluda como A3 (tono colombiano cercano), ofrece las 4 opciones y clasifica
  qué quiere el usuario (recogida / resultados / pagos / cliente nuevo).
- **Dónde:** `WELCOME_MESSAGE`, `process_turn` (fase_0 → fase_1).
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) — andaba bien; falta re-verificar en el último test.
- **Ajuste 2026-11-16 (ERR-202, pedido del usuario):** si el cliente escribe la opción 1 con un
  error de tipeo («Programar rita») y el modelo no la clasifica (`unknown`), el bot sigue como si
  hubiera elegido la 1 y pide la identificación, en vez de derivar a un asesor. Es una red para
  cuando el modelo no entendió; lo que el modelo sí clasifica no cambia (`app/menu_opcion.py`).

### B2 · Identificación del cliente (por nombre o NIT)
- **Qué hace:** pide NIT o nombre, busca en la base, y si hay varias coincidencias muestra
  una lista seleccionable (número / ordinal "la primera" / nombre). Resuelve la selección
  de forma determinística (`_select_client_match`).
- **Dónde:** `_apply_identification_fallbacks`, `_select_client_match`, bloque
  `_client_match_options` en `process_turn`.
- **Regla de negocio:** identificar al cliente ANTES de registrar cualquier solicitud.
- **Ajuste 2026-12-15 (pedido de A3 del 11/12, OK del usuario):** en WhatsApp, si el número ya registró una orden (o es
  el teléfono de una sola ficha), se saltea la pregunta del NIT y sigue el mensaje aprobado «Perfecto, encontramos X.
  Tenemos como domicilio de retiro…». No aplica a resultados (`app/telefono_cliente.py`, migración 045).
- **Estado:** ✅ APROBADO (usuario, 2026-06-22)

### B3 · Cliente no registrado → escala a Recepción
- **Qué hace:** si no está en la base, el bot NUNCA da de alta; escala a una persona.
- **Dónde:** `_apply_handoff_guardrails` (intent `new_client`).
- **Regla de negocio:** el alta de cliente siempre la hace una persona.
- **El escalado es REVERSIBLE (ERR-088, 2026-08-12):** el escalado por "no encuentro tu
  registro" usa su propio flag `_escalated_unfound_client`, no `_blocked`. Si en el turno
  siguiente el cliente se corrige con un identificador que **existe en la base** ("ah no, sí
  estamos, somos Animal Pets"), la conversación se reabre y sigue con normalidad. Cualquier
  otro mensaje mantiene el silencio, para no pisar al humano que ya tomó el caso.
  `_blocked` queda reservado al cliente particular/final, donde el silencio sí es definitivo.
  Antes ambos compartían flag y el bot no volvía a hablar NUNCA: en el corpus real hay
  rachas de 9, 6 y 10 turnos al vacío, con el cliente escribiendo "El bot no esta activo".
- **Ajuste 2026-11-16 (ERR-204, OK del usuario):** (1) para reabrir, el mensaje tiene que nombrar a
  la clínica con una palabra PROPIA de su nombre (`nombre_concuerda`, la vara de ERR-187): «Médico
  veterinario» o «Clínica o centro veterinario» —las respuestas a la pregunta de la asesora— ya no
  reabren, aunque el buscador devuelva «Centro Medico Veterinario…». (2) La derivación **vence**:
  pasadas 12 h desde el último mensaje guardado, el siguiente mensaje recibe el saludo con el menú y
  la conversación arranca de cero (antes seguía muda para siempre).
- **Ajuste 2026-11-25 (ERR-206, OK del usuario):** el vencimiento de las 12 h ya no es solo de esta
  derivación: vale para **cualquier estado** (ver B000a). La comprobación se movió al inicio del turno.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) · recuperación tras escalar autorizada
  explícitamente por el usuario el 2026-08-12 y verificada con cliente simulado sobre datos
  reales. Tests: `tests/test_unfound_client_escalation_is_reversible.py`.

### B4 · Recolección de datos de la orden de recogida
- **Qué hace:** pide en orden los campos faltantes: dirección de retiro, médico solicitante,
  paciente (nombre, especie, raza, sexo, edad), propietario, **fecha de toma de muestra,
  análisis/perfil, observaciones**, forma de pago. Pregunta de a un dato por turno.
- **Dónde:** `_ROUTE_REQUIRED_FIELDS`, `_missing_route_field`,
  `_enforce_first_missing_after_progress`, `_merge_existing_route_fields`.
- **Orden de análisis y observaciones (2026-08-12):** el análisis va ANTES que las
  observaciones. A3 lo pidió en la reunión del 28/07: la observación suele referirse al
  análisis pedido ("el hemograma que sea en ayunas"), y preguntarla antes obligaba al
  cliente a anticiparse a algo que todavía no había elegido. El "Por último…" se movió del
  análisis a las observaciones. Se sincronizó `app/prompt.py` (pasos 8-9, PASO 4 y R12) para
  que el modelo no empuje el orden viejo.
- **Fecha de toma de muestra (2026-08-25):** campo NUEVO, entre el propietario y el análisis.
  A3 lo pidió en la llamada del 21/08 — *"el que define eso es el cliente"* — al notar que la
  orden impresa mostraba el campo pero nadie lo preguntaba: el PDF rellenaba
  `scheduled_pickup_date` (cuándo pasa el motorizado) bajo la etiqueta "Fecha toma de
  muestras". Va en esa posición porque es el orden de la orden física y deja intacto el par
  análisis → observaciones. **No bloquea:** si el cliente no la sabe se registra
  `"no informada"` y el flujo sigue. Se acepta lenguaje natural ("hoy", "ayer", "20/08") sin
  convertir. Persiste en `event_payload.service_order` (migración 026 recrea la vista).
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) · reordenamiento de análisis/observaciones
  autorizado por el usuario el 2026-08-12, verificado con la secuencia determinística y con
  cliente simulado sobre datos reales · fecha de toma de muestra autorizada por el usuario
  el 2026-08-25 (posición y no-bloqueo elegidos por él), tests en
  `tests/test_fecha_toma_muestra.py`.
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** si el cliente responde OTRO dato que el pedido
  (QA8: una observación cuando se preguntaba la fecha) y el texto del bot saldría idéntico al anterior,
  se nombra lo anotado («Listo, anoto la observación. ¿Qué día…?») — `_acusar_dato_fuera_de_orden`.

### B4b · Raza reconocida contra el catálogo (aporta la especie)
- **Qué hace:** normaliza la grafía de la raza contra `catalog_breeds` (323 razas del cliente)
  y, si la raza pertenece a una sola especie, **llena la especie y no la pregunta**
  ("pastor aleman" → raza `Pastor Alemán`, especie `Canino`, y sigue al sexo).
  Si la raza es ambigua entre especies (Criollo, Mestizo, Angora, Hampshire…), es una palabra
  de especie (Conejo, Gallina, Cebú) o no está en el catálogo ("tobiano", "no sé"), **no infiere
  nada y el flujo pregunta la especie igual que antes**. Nunca vacía la raza ni toca la respuesta.
- **Dónde:** `app/breeds.py` (`resolve_breed`), `agent._recover_breed_and_species`, invocado en
  el pipeline después de `_clarify_ambiguous_species`.
- **Estado:** ✅ APROBADO (usuario, 2026-07-20)

### B5 · Confirmación de dirección de retiro
- **Qué hace:** si el cliente tiene dirección registrada, la propone y pide confirmar
  ("¿esa dirección está bien?"). Acepta confirmaciones coloquiales ("sí", "esa", "sisi").
- **Dónde:** `_confirms_address`, `_address_confirmation_pending`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22)
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** si con la dirección pendiente el cliente pide un área
  («un análisis de orina»), la promesa «te las muestro apenas confirmemos la dirección» se cumple: al
  confirmarla salen las opciones de esa área (`_area_tras_direccion`, `_cumplir_promesa_de_area`).

### B6 · Selección de análisis — perfil de catálogo por código/nombre
- **Qué hace:** si el usuario nombra un perfil del catálogo (p. ej. "perfil 152"), lo
  resuelve por código, guarda nombre/precio reales y avanza.
- **Dónde:** `_enforce_catalog_profile_code_selection`, `_capture_profile_menu_selection`,
  `_store_selected_profile_fields`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) — andaba bien; falta re-verificar en el último test.
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** «perfl 152 y agreagar sodio y potasio» (sin verbo
  reconocible) ya no pierde los análisis nombrados: se tratan como pedido mixto y se re-leen del catálogo.

### B7 · Selección de análisis — recomendación de perfiles por especie
- **Qué hace:** si el cliente no sabe qué pedir, pide recomendación, o responde algo vago que
  no mapea a área ni etiqueta, lista perfiles de la especie con código y precio, seleccionables.
- **Dónde:** `_enforce_profile_recommendation_help`, `_enforce_analysis_help_fallback`,
  `_format_profile_recommendation`, `_profile_menu_options`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22). Restaurado + reforzado 2026-06-22 (RESUELTO-016):
  el catch-all garantiza lista seleccionable real aunque el modelo no capture el término.

### B8 · Selección de análisis — etiqueta diagnóstica y perfil personalizado
- **Qué hace:** entiende necesidades clínicas genéricas ("función renal") y arma un perfil a
  medida con análisis individuales del catálogo, mostrando precios y total.
- **Dónde:** `_enforce_diagnostic_label_help`, `find_diagnostic_label`,
  `_capture_test_menu_selection`, `calculate_custom_profile_total`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) — andaba bien; falta re-verificar en el último test.

### B9 · Personalización del perfil base (agregar / quitar pruebas)
- **Qué hace:** sobre un perfil base elegido, permite "agregale X" / "sacale Y" sin empezar
  de cero, recalculando el total. Si el cliente pregunta por opciones de un ÁREA mientras ajusta
  ("qué análisis de orina tienen"), lista esas opciones y las suma al perfil base al elegir.
- **Dónde:** `_enforce_profile_detail_step`, `_enforce_profile_customization_changes`,
  `_profile_customizing`, `calculate_profile_adjusted_total`, `_area_options_for_profile_addition`,
  `_capture_menu_addition_to_profile`, `_add_tests_to_order`, `_enforce_profile_exam_type_integrity`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22). Extensión 2026-06-22 (RESUELTO-014): pregunta
  por área durante el ajuste ya no se traba — pendiente re-prueba conversacional del usuario.
- **Extensión 2026-07-04 (ERR-050), garantías nuevas con perfil elegido:**
  1. Intención de AGREGAR ("agregale un análisis más") nunca lleva al menú de recomendación
     de perfiles; abre el ajuste del perfil base y pregunta cuál.
  2. Mención de un ÁREA en el pedido (pregunta O afirmación: "agregale un análisis de orina")
     → menú de esa área marcado para AGREGAR; jamás se resuelve el área a un test suelto por
     parecido de nombre.
  3. INVARIANTE: todo agregado vive en `selected_tests` (código y precio reales); con perfil
     base, `exam_type` es exactamente el nombre del perfil (lo anotado como texto libre se
     resuelve a la estructura o se descarta). El resumen y el total salen SIEMPRE de la
     estructura — un agregado no puede perderse del valor estimado.
  4. Una pregunta de catálogo con análisis en curso no pisa la orden (menú marcado AGREGAR).

### B9.5 · Oferta de agregar otro análisis antes del resumen
- **Qué hace:** una vez fijado el análisis y cuando solo falta el pago, ofrece "¿agregar otro
  análisis o perfil, o personalizar? Si ya está, seguimos con el pago". Se repite tras CADA
  agregado hasta que el cliente decida seguir. Acepta nombrar un análisis, pedir opciones por
  área (suma al perfil), pedir recomendación, o dar el método de pago directo (salta al resumen).
- **Dónde:** `_analysis_settled_response`, `_handle_extra_analysis_answer`,
  `_enforce_extra_analysis_offer`, `_wants_to_proceed_to_payment`, `EXTRA_ANALYSIS_OFFER`,
  flag `_offering_extra_analysis`.
- **Acepta también un PERFIL por su CÓDIGO (2026-08-12):** "perfil 903", "903" o mezclado con
  un análisis ("el 1101 y el perfil 701"). Los perfiles viven en `catalog_profiles` y el
  resolvedor de este carril solo miraba `catalog_tests`, así que el código no resolvía nada
  y el perfil se perdía en silencio: en la simulación con datos reales el cliente lo pidió
  dos veces y la orden cerró sin él. El código explícito se resuelve ANTES que la heurística
  de recomendación ("otro/más"), que lo tapaba con una lista genérica. Si el perfil ya está
  en la orden, se acusa ("Ese ya está en la orden: …") en vez de re-ofrecer.
  `_attach_profiles_by_code` en `app/enforcers/orden.py`; con perfil base ya elegido el nuevo
  se suma como adicional (mecanismo de ERR-077). Es el mismo agujero que ERR-080 cerró para
  la confirmación, en el carril que había quedado sin cubrir.
- **Estado:** ✅ IMPLEMENTADO Y VERIFICADO (2026-06-22, RESUELTO-017) — pedido del usuario;
  pendiente aprobación visual. Salida robusta para no reabrir el bucle histórico.
  Ajuste del perfil por código autorizado por el usuario el 2026-08-12; verificado con
  cliente simulado sobre datos reales (orden A3-2026-901: perfil $55.000 + análisis $14.000).
  Tests: `tests/test_profile_by_code_in_offer.py`.
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** pedir un análisis que YA está en la orden responde
  «… ya está incluido en la orden» en vez de «Listo, agrego…» (nunca se duplicó el cobro).

> **Ajuste 2026-11-09 (ERR-198, pedido del usuario tras su prueba por WhatsApp):** mientras el análisis
> sea el dato que falta, lo que el bot nombra del catálogo queda anclado. Si el modelo propone un
> análisis, queda como opción y un «ese está bien» lo elige; si dice que lo registró, se registra de
> verdad y la respuesta sale del código con la oferta numerada (`app/propuesta_analisis.py`).

### B10 · Resumen de la orden y confirmación (fase_4_confirmacion)
- **Qué hace:** con la orden completa, muestra SIEMPRE un resumen determinístico
  (veterinaria, dirección, médico, paciente, propietario, análisis con precio,
  observaciones, forma de pago) y pide "¿Confirmas? (Sí / Corregir)".
- **Dónde:** `_enforce_confirmation_step`, `_route_confirmation_summary`,
  `_order_summary_lines`.
- **Estado del resumen en general:** ⏳ POR CONFIRMAR por el usuario.
- **Puntos reportados como mal por el usuario:**
  - ✅ CORREGIDO TÉCNICAMENTE (2026-06-22, RESUELTO-012) — perfiles de catálogo muestran el
    precio en la línea `- Análisis: X — $Y COP`.
  - ✅ CORREGIDO TÉCNICAMENTE (2026-06-22, RESUELTO-012) — ya no se duplica el perfil como
    `- Análisis: X` + `- Perfil base: X ($Y)`.

### B11 · Agregar otro análisis durante la confirmación
- **Qué hace (deseado):** si en la confirmación el usuario dice "sí, pero agregale otro
  análisis", el bot NO debe cerrar; debe preguntar qué agregar, sumarlo y re-mostrar el
  resumen.
- **Dónde:** guardas en `_enforce_confirmation_step` + Sección 7.0 de `process_turn`
  (`_awaiting_additional_test`).
- **Estado:** ✅ CORREGIDO TÉCNICAMENTE (2026-06-22, RESUELTO-013) — pendiente aprobación
  visual del usuario. El guard corre antes del cierre determinístico y mantiene
  `fase_4_confirmacion`. Extensión RESUELTO-014: si en vez de nombrar el análisis el usuario
  pregunta por un área ("qué análisis de orina tienen"), se listan las opciones para agregar.
  Extensión ERR-050 (2026-07-04): la mención de área también aplica en AFIRMATIVO ("agregale
  un análisis de orina") — va al menú del área antes que cualquier match difuso por nombre.

### B12 · Corrección de datos en la confirmación
- **Qué hace:** si el usuario pide cambiar un dato ("cambiá el médico"), limpia ese campo,
  repregunta y re-muestra el resumen, manteniendo la fase de confirmación.
- **Dónde:** Sección 7.1 de `process_turn`, `_detect_correction_field`,
  `_clear_field_for_correction`, `_correction_pending`.
- **Estado:** ⏳ POR CONFIRMAR

### B13 · Cierre de la orden y forma de pago
- **Qué hace:**
  - **Contraentrega** → `fase_6_cierre`: registra la orden, genera N° (A3-2026-001) y asigna
    el motorizado determinista.
  - **Pago en línea** → `fase_7_escalado`: registra la orden igual y escala a Contabilidad
    para enviar el link.
- **Dónde:** `_enforce_payment_step`, `_enforce_confirmation_step` (cierre determinístico),
  `_finalize_request`, `PAYMENT_ONLINE_HANDOFF_MESSAGE`.
- **Regla de negocio:** pagos siempre escalan a Contabilidad.
- **Estado:** ✅ APROBADO / regresión RESUELTA (2026-06-22). Tras revertir los 3 cambios,
  verificado con modelo real (validate_flows 20/20 + repro perfil-por-código): "pago en
  línea" muestra el resumen (fase_4) y el cierre escala a Contabilidad recién al confirmar.
- ~~🔴 REGRESIÓN ACTIVA~~ → RESUELTA (revert de los 3 cambios). Detalle histórico:
  - Al elegir "pago en línea", el bot **escala a Contabilidad SIN mostrar antes el resumen**
    de confirmación.
  - Los campos del paciente (especie, raza, sexo, nombre, edad, médico) **quedan en NULL**
    tras el turno del perfil + pago.
  - El bot reinicia la recolección preguntando "¿Cuál es el médico solicitante?".
  - **Causa probable:** los tres cambios encadenados de la última sesión
    (`_order_summary_lines`, guarda de `_wants_partial_analysis_change` en
    `_enforce_confirmation_step`, y la Sección 7.0 `_awaiting_additional_test`).
  - **Decisión (usuario, 2026-06-22):** revertir los 3 cambios y dejar el cierre como
    estaba (resumen → confirmación → cierre). Re-implementar B11 después, mínimo y avisando.
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** el cierre determinístico del pedido guardaba dos veces
  el mensaje del cliente; y el barrido de pedidos abandonados tiene candado (cron + turno a la vez
  avisaban dos veces).
- **Ajuste 2026-10-29 (ERR-195, OK del usuario, primera prueba real por WhatsApp):** a la oferta
  «¿otra orden… o cerramos el pedido?», un «no» / «no gracias» / «no, eso es todo» ya no cae en la
  corrección post-cierre. Con señal clara (negate/farewell) → pregunta de cierre y pago; sin señal
  clara → repregunta UNA vez (`PEDIDO_OFFER_REASK`, igual que el «sí» pelado) y a la segunda cierra.
  **Regla del usuario:** si una respuesta corta no se entiende, el bot repregunta; nunca adivina ni
  salta a otra rama. Frente al resumen, «no más análisis» re-muestra el resumen (no borra el paquete);
  los códigos que captura el modelo sin rótulo reciben «Perfil personalizado (N análisis)».
  Tests con los estados reales: `tests/test_prueba_real_whatsapp_20261029.py`.
- **Ajuste 2026-10-29 (pedido de A3, OK del usuario): preguntas cerradas con opciones numeradas.**
  Las cinco preguntas cerradas del flujo de la orden salen con «1. … 2. …» debajo y el número se
  traduce al texto que el flujo ya entiende ANTES de interpretar (`app/opciones_cerradas.py`, un
  solo mecanismo, sin lógica por pregunta): ¿agregamos otro análisis? · ¿observación o sin
  observaciones? · ¿otra orden o cerramos el pedido? (y su repregunta) · ¿contraentrega o pago en
  línea? · «Mantengo estos datos… ¿confirmas o cambias alguno?». Con un menú de análisis/perfiles
  pendiente no se numeran (los números son del menú). La marca `_opciones_cerradas` vive un turno.
  «Eso es todo» a la oferta cierra y pide el pago lea lo que lea el modelo.
  Tests: `tests/test_opciones_cerradas.py`.
- **Ajuste 2026-12-15 (pedido del usuario tras la reunión con A3 del 11/12, ERR-207/209, decisión 026):** la opción
  elegida se ejecuta sin pasar por el modelo; vale el número, «la primera», «uno» o el texto de la opción. Un número
  que no está en la lista repite la pregunta. «Dejar una observación» pregunta «Claro. ¿Qué observación quieres
  dejar?» y guarda lo que el cliente escriba. Con la orden nueva todavía vacía, «no más órdenes», «eso es todo»,
  «pagar» o «cancelar» llevan al pago, y un «no» solo repregunta. La reoferta ofrece cambiar solo lo que muestra.
- **Ajuste 2026-10-29 (pedido de A3 tras el último test por WhatsApp, OK del usuario): formato de los
  mensajes largos.** Los análisis registrados van uno por línea con el total en su propio bloque; el
  resumen y el registro llevan línea en blanco antes de «Si quieres cambiar…», «¿Confirmas estos
  datos?» y «Nuestro motorizado pasará…»; las opciones numeradas van separadas de la pregunta por una
  línea en blanco; la oferta del pedido dice «¿Deseas cargar otra orden para otro paciente, o
  continuamos con el pago?» (opción 2: «Continuar con el pago») y la pregunta del pago va en dos
  líneas. Tests: `tests/test_formato_mensajes_whatsapp.py`.

- **Ajuste 2026-11-09 (propuesta del 28/09, OK del usuario): pago en línea con Wompi.** Al cerrar el
  pedido con «pago en línea», el mismo mensaje del resumen lleva un link de un solo uso por el total
  (`app/pagos.py`). Wompi confirma por `/webhooks/wompi` y el bot avisa al cliente; Contabilidad lo ve
  como nota interna. Apagado (`WOMPI_ENABLED=false`) o si Wompi falla, el cierre queda como antes.
  Estado: construido y con tests, sin probar contra Wompi (faltan las llaves).

### B14 · Multi-orden (otra orden en la misma conversación)
- **Qué hace:** tras registrar una orden, si el usuario pide "otra orden", arrastra datos
  estables del cliente (dirección, médico, pago) y limpia los datos del paciente anterior.
  Permite cambiar de cliente.
- **Dónde:** `_begin_followup_order`, `_prev_order_snapshot`, `_restart_identification_for_new_client`,
  bloques de fase terminal en `process_turn`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) — andaba bien; falta re-verificar en el último test.
- **Ajuste 2026-10-28 (ERR-187, OK del usuario):** el modelo copiaba del historial los datos del animal
  anterior al paciente nuevo, y ante «ya está, no tengo más» re-registraba la orden anterior.
  `_candado_provenancia_paciente`: un dato del animal idéntico al de la orden anterior, nuevo en el turno
  y ausente del mensaje se descarta (salvo «el mismo»/«el de siempre» o que el cliente nombre al MISMO
  paciente). Lo que el cliente da explícitamente sigue mandando (memoria multi-orden).
- **Ajuste 2026-10-28 (ERR-187, decisión del usuario):** «cancelá todo» con la orden YA registrada
  cierra el pedido SIN factura y deriva a operaciones (`_cancelacion_a_operaciones`); antes de
  registrar se descarta como siempre. «lo hacemos otro día» ya no se lee como «otra orden».

### B15 · Opción 2 · Consultar resultados
- **Qué hace:** busca en los resultados publicados de la plataforma los del cliente que
  escribe y le manda el PDF por el mismo chat. Si no sabe quién es, pide el nombre de la
  veterinaria o el NIT: sin cliente identificado no se busca nada. Si el pedido no coincide
  con nada cargado, ofrece los últimos resultados de esa clínica. Con más de tres
  coincidencias los lista y pregunta cuál, en vez de mandar todo. Si la búsqueda falla,
  cae al mensaje de "todavía no está disponible" de antes.
- **Dónde:** `_enforce_results_message`, `app/results_lookup.py`, `app/results_delivery.py`,
  `telegram.send_document`, `chatwoot.send_document`.
- **Regla dura:** el `client_id` sale SIEMPRE de la sesión, nunca del mensaje. Se verifica dos
  veces, al buscar y antes de enviar: el cliente solo recibe lo suyo, y solo lo publicado.
- **Estado:** ⏳ POR CONFIRMAR (aprobación del usuario) — reescrito el 2026-08-28 con OK
  explícito. Validado E2E el 2026-08-31 contra datos reales: el cliente pidió su resultado,
  el bot lo encontró y el PDF salió por el chat (ERR-170); falta la prueba por Telegram real.
- **Ajuste 2026-10-28 (ERR-187, decisión del usuario):** los PDF solo salen si en el chat el nombre de
  la clínica Y el NIT concuerdan; si dio uno solo, se le pide el otro y tiene que ser el correcto (3
  intentos). Se mira lo que ESCRIBIÓ el usuario (`app/verificacion_cliente.py`). El aviso automático de
  «resultado disponible» va solo al chat que verificó o al de su último pedido (`chat_for_client`).

### B16 · Opción 3 · Pagos → Contabilidad
- **Qué hace:** deriva siempre a Contabilidad.
- **Dónde:** `_apply_handoff_guardrails` (intent `accounting`).
- **Estado:** ✅ APROBADO (usuario, 2026-06-22)

### B17 · Preguntas laterales (precio, tiempos de recogida, especies)
- **Qué hace:** responde dudas operativas o de precio en medio del flujo y retoma el dato
  pendiente sin perder el hilo.
- **Dónde:** `_operational_side_question_answer`, `_catalog_price_answer`,
  `_resume_route_after_lateral_turn`.
- **Estado:** ✅ APROBADO (usuario, 2026-06-22) — andaba bien; falta re-verificar en el último test.

### B18 · Facturación en Alegra (borrador, cuenta de pruebas)
- **Qué hace:** al cerrar una orden, intenta crear un borrador en Alegra. Complementario:
  cualquier fallo se loggea y no rompe el cierre.
- **Dónde:** `_try_invoice_in_alegra`, `app/billing.py`, `app/services/alegra.py`.
- **Regla de negocio dura:** TODO es prueba; solo borradores en cuenta de pruebas; nunca
  emitir facturas reales a la DIAN; avisar antes de escribir en Alegra.
- **Estado:** ⏳ POR CONFIRMAR (fuera de la queja actual de flujo conversacional)

---

## Pendientes priorizados

1. 🔴 **B13 — Revertir los 3 cambios y restaurar el cierre que funcionaba** (resumen →
   confirmación → cierre). _En curso._
2. ⏳ **B10 — Precios y estructura del resumen** corregido técnicamente; pendiente aprobación
   visual del usuario.
3. ⏳ **B11 — Agregar otro análisis durante la confirmación** corregido técnicamente; pendiente
   aprobación visual del usuario.

> Nada de los bloques marcados ✅ APROBADO se toca para resolver estos pendientes. Si hace
> falta, se avisa primero.

---

## Verificación en vivo — QA pre-presentación (2026-07-26)

Corrida de `validate_flows.py` contra el modelo real y catálogo real, más replay de
conversaciones reales de Chatwoot. Informe completo: `tasks/qa-pre-presentacion-2026-07-26.md`.
**No se modificó ningún bloque del flujo en esta sesión** — todo se documentó.

| Bloque | Qué se verificó | Resultado |
|---|---|---|
| B2 · Identificación | nombres reales del roster ("Agrocolombia", "VeroPets", "Citycan", "Maxivet") | ✅ identifican bien (cierra la duda de ERR-085) |
| B4b · Raza infiere especie | typos severos, "Nose" junto, raza desconocida | ✅ (QA5, ERR-083/074) |
| B6/B9 · Perfiles y personalización | selección múltiple, perfil + análisis sueltos, área en afirmativo | ✅ (P, Q, R, X, QA8, QA9) — **los 3 bugs de dinero ERR-077/079/087 pasan en vivo** |
| B13 · Cierre y pago | cierre con número de orden | ✅ en los flujos de cierre |
| B16 · Pagos → Contabilidad | derivación determinista | ✅ |
| B17 · Preguntas laterales | 5 preguntas reales del corpus | ⚠️ 3 de 5 bien; fallan las de metainformación del proceso → **ERR-090** |
| B3 · Cliente no registrado | recuperación tras escalar | ⚠️ irreversible si el cliente *declara* no estar registrado → **ERR-088** (fix NO aplicado: tocaría este bloque aprobado) |

**Dos corridas idénticas (33/35 y 30/35) separan dos cosas distintas:**

- **Consistente en ambas → bug real:** QA1 (correcciones encadenadas de raza) y QA4 (especie
  declarada + raza de otra especie). Ambos son de la familia **raza ↔ especie**, que ya
  acumula ERR-074/075/078/083/084. Es hoy el punto más frágil del flujo.
- **Solo en una corrida → no determinista:** F, T, V. Un bloque que pasa una vez no está
  probado; conviene re-verificar dos veces antes de dar por bueno cualquier cambio.

---

## Verificación en vivo — QA end-to-end (2026-07-28)

Dos corridas nuevas de `validate_flows.py` (32/35 y 32/35), replay de 8 conversaciones
reales, más el primer recorrido HTTP del portal y del dashboard. Informe completo:
`tasks/qa-e2e-2026-07-28.md`. **Ningún bloque del flujo cambió de estado ni se tocó código
de `app/` en esta sesión** — todo se documentó.

Se validó el árbol de trabajo **con los fixes ERR-091 a ERR-094 aún sin commitear**, que el
QA del 26-07 no alcanzó a cubrir.

| Bloque | Qué se verificó | Resultado |
|---|---|---|
| B4 · Recolección de datos | el propietario acusado sobrevive al resumen (ERR-092) | ✅ "Propietario: Luciano" en el resumen; "Sin propietario" 0 veces |
| B12 · Corrección en la confirmación | corregir con el valor en el mismo mensaje (ERR-094) | ✅ M y M2 verdes en ambas corridas |
| B9/B9.5 · Personalización y oferta extra | sin regresión tras el fix de ERR-093 | ✅ P, Q, R, X, QA9 verdes en las dos corridas |
| B5 · Confirmación de dirección | placeholder "sin dirección registrada" (ERR-091) | ⚠️ **no probado en vivo**: el harness usa un cliente con dirección. `is_placeholder_address()` resuelve los casos reales pero **no detecta `"-"` ni `"n/a"`** |
| B4b · Raza infiere especie | correcciones encadenadas y raza de otra especie | ⚠️ QA1 y QA4 pasaron de rojo **consistente** (26-07) a **intermitente**: ✅ en la corrida 1, 🔴 en la 2. Mejoró, no está cerrado |
| B1/B2 · Bienvenida e identificación | preguntas de preventa sin dar el NIT | 🔴 **rojo en las dos corridas** → **ERR-095**. Es hoy el único fallo consistente del flujo |
| B6 · Selección de análisis | corpus real de Chatwoot | ⚠️ bucle en "¿qué análisis o perfil desean?" — **16 apariciones**, el más frecuente del corpus → **ERR-096** |
| B3 · Cliente no registrado | recuperación tras escalar | ⚠️ sigue igual: 4 casos de SILENCIO en el replay (ERR-088, sin cambios) |

**Lo que cambió respecto del 26-07:** QA1/QA4 dejaron de ser el fallo consistente y pasó a
serlo el flujo T (preventa). El punto frágil se movió del final del flujo (raza ↔ especie) al
principio (identificación cuando el cliente pregunta antes de dar el NIT).

### Cambio con autorización explícita — B2 y B12 (ERR-099, 2026-07-28)

La prueba en vivo por Telegram encontró que **corregir el CLIENTE en la confirmación
reescribía solo el nombre**: el `client_id`, el NIT, la dirección y el motorizado quedaban
los del cliente anterior. La orden se habría facturado a uno y el retiro habría ido a la
dirección de otro. Ficha completa en `tasks/errores-soluciones.md` (ERR-099).

Se paró antes de tocar, se avisó y **el usuario dio OK explícito** para el arreglo completo.

| Bloque | Qué cambió | Qué NO cambió |
|---|---|---|
| **B12 · Corrección en la confirmación** | `cliente / veterinaria / clínica / sede` pasa a ser un campo corregible que deriva a `_restart_identification_for_new_client` | Los otros 11 campos corregibles resuelven exactamente igual (test parametrizado que lo fija) |
| **B2 · Identificación** ✅ APROBADO | Se **conecta** al carril de corrección: ahora se puede re-abrir desde el resumen | **Su lógica no se tocó.** No se escribió identificación nueva: se reusa `_restart_identification_for_new_client` / `_switch_client_keep_order`, que ya existían |

**Invariante nuevo:** `tests/test_client_change_in_confirmation.py` — `clinic_name` no puede
quedar junto a `pickup_address` tras un cambio de cliente, y el orden de las palabras clave
(dirección → cliente → paciente) queda fijado por test.

**Verificado:** 551 tests en verde; 32/35 con modelo real, el mismo puntaje que las dos
corridas previas al fix. **Pendiente:** validación en vivo por Telegram.


---

## Cambio aprobado 2026-08-31 — Bloqueo del cliente maestro (ERR-178)

Decisión del usuario (pedido de A3 en la llamada 7): con una orden en curso o un pedido
abierto, cambiar de veterinaria se BLOQUEA con un mensaje claro («cerramos primero este
pedido…») y nada se descarta. Sin nada cargado, el cambio re-identifica como siempre.
El cambio de SEDE (B-L) no se tocó. Toca B2/B12; implementado en
`_restart_identification_for_new_client` con 3 tests nuevos y 6 actualizados.


## Cambio 2026-12-16 — Coherencia del turno y salidas en cualquier paso (decisión 027)

- **Pedido del usuario (16/12):** que las reglas no se pisen, que la IA no entienda cosas raras y que se pueda cancelar.
- **Qué cambia:** el dato que el cliente da manda sobre la etiqueta del modelo; «cancelar», «menú» y «volver» funcionan en
  todos los pasos de B2 a B14. El orden de los pasos, las preguntas y las reglas de antes no cambian.
- **Textos nuevos, ✅ APROBADOS por el usuario (16/12):** «¿Quieres cancelar esta orden?» (1. Sí, cancelar esta orden / 2. No, seguir con la
  orden); «Listo, seguimos.» antes de repetir la pregunta; «Listo, volvemos al menú. La orden que estabas cargando no quedó
  registrada. ¿Con qué te ayudo?»; «Sin problema. Tenía «felino» como especie. ¿Es canino, felino u otra especie?».
- **Estado:** ⏳ POR CONFIRMAR con el modelo real y por WhatsApp.

## Cambio 2026-12-16 — Pregunta abierta, espera corta y clientes difíciles (decisión 028)

- **Pedido del usuario (16/12):** las tres mejoras aprobadas y probar el chat como lo rompen los clientes reales.
- **Qué cambia en la charla:** si contesta con el número de una opción, el bot responde unos 6 segundos antes; una
  pregunta al costado se contesta y se vuelve a lo pendiente, **también con la orden ya registrada** (antes pasaba a
  un asesor); dos pacientes en un mensaje se cargan de a uno. El orden de los pasos no cambia.
- **Textos nuevos, ✅ APROBADOS por el usuario (16/12):** «Cada orden es para un solo paciente. Empecemos con Roku; al terminar cargamos la de
  Nala.»; «El código 9999 no está en el catálogo.»; «Perdona, creo que no te entendí bien.» antes de repetir la pregunta
  cuando contesta un número donde va un nombre.
- **Estado:** probado con GPT-6 Luna; ✅ el usuario lo probó por WhatsApp el 16/12 y quedó conforme.
- **«Los mismos análisis» (ERR-214, en local):** copia todo lo de la orden anterior del pedido. Sin textos nuevos.

## Cambio 2026-12-17 — Agregar, quitar, cambiar y copiar análisis (decisión 029; toca B9, B9.5 y B11)

- **Pedido del usuario (16/12):** mejorar los pedidos complejos, «que es lo que normalmente pasará».
- **Qué cambia en la charla:** en cualquier paso se pueden pedir varios cambios juntos; el bot dice qué quita y qué agrega, y
  lo demás queda igual. «Los mismos de Greta menos el 1101» funciona. Un precio o una muestra se contestan sin tocar la orden.
- **Orden ya registrada, pedido abierto:** «agrégale un coprológico a Greta» muestra cómo quedaría y pide el sí.
- **Textos nuevos, ⏳ POR APROBAR:** «Listo, quito X y agrego Y.»; «X no está en esta orden.»; «¿Cuál quito: A o B?»; «La
  orden de Greta quedaría así: … ¿Confirmas el cambio?»; «Listo, la orden … de Greta quedó actualizada.»; «¿En cuál orden
  hago el cambio: Greta o Nala?»; «Listo, dejo la orden como estaba.»; «Si quito eso, la orden de Greta queda sin análisis.
  ¿Qué análisis le dejamos?»; «1405 Sodio vale $15.000.»; «Para 1405 Sodio la muestra es: Tubo Rojo.»; «No pude cambiar esa
  orden: quedó como estaba. Escríbele al laboratorio para que la ajusten antes de la recogida.»
- **Fuera de los análisis (ERR-216):** «buen día», «gracias por la ayuda», «viene en ayunas» y el número de apartamento ya
  no disparan otra cosa, y una dirección repetida se toma.
- **Estado:** probado con GPT-6 Luna; falta por WhatsApp.
