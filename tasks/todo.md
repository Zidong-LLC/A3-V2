# Tareas — A3 Laboratorio Veterinario V2

---

## Salida a producción (2026-10-26) — auditoría del 2026-10-25 (ERR-185)

Verificado: suite 1622 (con `.env` local y con los valores de `render.yaml`), imagen Docker
construida y arrancada en local (/health y /health/detalle OK), 33 tablas y columnas contra
Supabase, webhooks (Telegram → Chatwoot, bot → Render con token, bot en inbox 1 y 3), portal
con login real (8 pantallas), 5 perfiles × 17 pantallas del panel.

- [x] Infraestructura endurecida sin tocar el flujo (detalle en ERR-185): borrador explícito en
      Alegra, timeouts OpenAI/Telegram/Chatwoot/Alegra, mensajes largos partidos, debounce sin
      bloquear el webhook, avisos en fallos de envío, logging en Render, `.dockerignore`,
      `verificar_produccion.py`, runbook de deploy al día
- [x] Commit local con TODO lo pendiente (Render construye desde GitHub) — **falta el push (OK)**
- [ ] Decidir `FSM_ENFORCE` para producción: `render.yaml` dice `false` (así corrió sep–oct);
      el `.env` local dice `true` (así se probó en local). La suite pasa con ambos.
- [ ] **Pendientes con OK (tocan el flujo conversacional):**
  - [ ] Mensaje de contingencia cuando `process_turn` falla (hoy el cliente no recibe nada)
  - [ ] Candado por chat en el debounce (dos turnos simultáneos pisan la sesión; pueden duplicar la orden)
  - [ ] Adjunto/audio sin texto: hoy se ignora en silencio; contestar un texto fijo
  - [x] Barrido de pedidos abandonados (ERR-186, OK 26/10): cierra con lo confirmado, avisa al
        cliente, limpia la sesión; cron cada 15 min `POST /api/platform/pedidos/barrido`
- [x] **Panel de sistema (OK 26/10) — HECHO:** acceso APARTE de la plataforma (`/sistema/login`
      con `SISTEMA_USER`/`SISTEMA_PASSWORD`, sin menú del CRM; el admin de A3 no entra),
      `/sistema` y `/api/sistema/estado`: estado en vivo de 7 servicios (incluye Chatwoot y
      Telegram), errores por componente y por día (tabla `system_events`, migración 035 aplicada),
      conversaciones/turnos/fallidos/escaladas, tokens por llamada al modelo, gasto del mes
      (OpenAI real con `OPENAI_ADMIN_KEY`; el resto cargado a mano en `system_costs`).
      Suite 1642. Falta: crear la Admin key de OpenAI y cargarla en Render.
- [x] Mensajes en paralelo (C): el usuario decidió NO tocarlo (26/10).
- [ ] **Traspaso de cuentas al cliente (OK 26/10):** runbook `docs/runbooks/traspaso-cuentas-cliente.md`
      con el checklist para A3 y el orden (Supabase → OpenAI → Render → Chatwoot → Telegram → GitHub)
  - [ ] Handoff en Chatwoot: verificar en vivo que la escalada pase la conversación a «open»
- [ ] Después del deploy: `python tools/scripts/verificar_produccion.py https://a3-plataforma.onrender.com`,
      prueba en vivo del runbook (paso 6) y correr el sync de Anarvet (el espejo quedó en 07/09)
- [ ] Sin resolver: ¿repositorio privado? (tests y testsprite con NITs reales); documentos .docx/.pdf
      de la raíz quedaron fuera del commit a propósito

## Auditoría profunda y pulido (2026-10-19) — HECHO

Pedido del usuario: análisis profundo con skills y MCP, traer de otros repos lo que sirva,
pulir lo existente y que todo funcione. Regla: el flujo conversacional no se toca sin OK.

- [x] Carpeta `capacitacion/` (guía, guion, ejemplos, video, fuentes) con README
- [x] MCP: Supabase reparado (token en `.claude/settings.local.json` env) + Context7 agregado;
      skills de ZIDONG-OS/BIBLIOTECA instaladas antes (ponytail*, blueprint-blast, etc.)
- [x] 4 auditorías en paralelo (solo lectura): seguridad, rendimiento/BD, estructura,
      correctitud y cobertura
- [ ] Verificar hallazgos, arreglar los seguros con tests (fuera del flujo conversacional)
  - [x] Cartera por NIT exacto (se filtraban facturas de otros clientes) y fechas en hora de Bogotá
  - [x] Sesión: cookie SameSite=Lax/HttpOnly/Secure, ProxyFix; login con límite de 5 intentos
        en 10 min, hash de relleno y clave con tilde sin error 500; `/health/detalle` con sesión
        o token; secretos de webhooks en tiempo constante (Telegram sin secreto = cerrado)
  - [x] Permisos: facturar un pedido exige Facturación (+ candado anti doble clic y la sede
        exacta a Alegra); cartera de la ficha solo con Facturación; historial por módulo
  - [x] CSV/Excel: celdas que empiezan con = @ (o +/- con letras) neutralizadas
  - [x] Cargas: fila por fila con try, categoría y especie validadas (NOT NULL), precio en
        rango, lista blanca de columnas al aplicar, clientes repetidos, `iguales` exacto,
        detección por columnas propias, motorizado nuevo sin teléfono, historial por cliente
  - [x] Motorizado con clientes/zonas no se desactiva (409); zona del traslado sin tildes;
        el traslado dice cuántos avisos salieron de verdad
  - [x] ERR-184: tests y demo ya no mandan avisos reales; bot de Chatwoot devuelto a Render;
        `ALEGRA_ENABLED=true` restaurado en el `.env` local
  - [x] Rendimiento: lecturas del panel en paralelo (6,8 s → 1,4 s medido contra la base real),
        sin el N+1 de altas pendientes, knowledge solo con las columnas que se usan, Anarvet
        clientes 3,4 s → 1,6 s (`normalizar` memorizada), facturas en paralelo
  - [x] Truncado de 1000 filas: `fetch_rows` pagina y trae lo más nuevo (en orden cronológico);
        conteo de informes de Anarvet por cliente sumaba 1000 de 2.493 → ahora 2.493
  - [x] Limpieza: un solo `login_requerido` (6 copias), 4 funciones muertas, traba en
        `reset_test_data.py` (base de producción), `.gitignore` para datos reales de clientes
- [ ] Lo que toque el flujo o sea arquitectura: proponer y esperar OK (lista entregada al usuario)
- [x] Suite verde (1616) + recorrido HTTP real: 5 perfiles × 17 pantallas, 0 problemas
- **Render apagado a propósito** (el usuario, 2026-10-19) mientras se hacen los cambios; se
  vuelve a subir con el próximo deploy. Después: sitio web para cerrar la fase 1 de punta a punta.

---

## Cierre versión 1: perfiles, administración y cargas (2026-10-19) — HECHO (falta deploy)

Pedido de A3 (vía Laberit) para liberar el pago pendiente: `Perfiles Plataforma.docx`,
cargas con cualquier CSV, alta/baja de motorizados, edición/baja de clientes, más lo
comprometido para el 23/10 en `output/pdf/Pendientes_Cronograma_A3_2026-10-09.pdf`.
OK del usuario el 19/10 ("hacé todos estos cambios"). Sin tocar el flujo conversacional.

- [x] **1. Usuarios y perfiles**: tabla `dashboard_users` (migración 033), login por
      usuario (el admin del .env sigue como Administrador de respaldo), matriz del docx
      (Recepción, Digitación, Auxiliar administrativa, Procesamiento + Administrador)
      aplicada en servidor por módulo y lectura/escritura, menú según perfil, pantalla
      /usuarios. Precios: solo Administrador (mueven plata)
- [x] **2. Clientes y motorizados**: borrado seguro (con historia → se desactiva),
      edición desde la ficha, borrar motorizado sin historia, trasladar clientes,
      localidades y recogidas pendientes de un motorizado a otro (también por día/zona)
- [x] **3. Cargas con cualquier archivo**: CSV con cualquier separador y codificación,
      .xlsx, paso para elegir qué columna es cada dato, actualizar clientes existentes,
      plantillas y exportación
- [x] **4. Municipios e historial**: municipios como localidades en cobertura y mapa;
      registro de quién cambió qué en clientes, motorizados, precios y usuarios
- [x] **5. Verificación**: suite completa verde + prueba manual en local con Supabase real

**Resultados (19/10)**
- Migraciones 033 (`dashboard_users`, `audit_log`) y 034 (`coverage_municipalities`, 7 municipios)
  aplicadas en Supabase real. Solo agregan tablas.
- Código nuevo: `app/permissions.py`, `app/access.py`, `app/dashboard_users.py`,
  `app/dashboard_maestros.py`, `app/municipios.py`, `app/imports_archivo.py`,
  `app/imports_aplicar.py`, `app/imports_exportar.py`, `app/services/{users_db,audit_db,maestros_db}.py`.
- Suite 1524 → 1584 passed. Tests nuevos: test_perfiles_acceso (26), test_maestros (11),
  test_cargas_cualquier_archivo (15), test_municipios (7) + 1 de baja con historia.
- Verificado contra la base real (solo lectura + usuario de prueba en tabla nueva, borrado):
  matriz por perfil idéntica al docx; municipios con clientes reales (Soacha 40, Sibaté 4,
  Cota 2, Funza 1, Mosquera 1); exportación de 1013 clientes.
- Decisiones a confirmar con A3: precios y usuarios solo Administrador; cargar precios exige
  poder cambiar precios (Digitación/Procesamiento ven Cargas pero sin tipos habilitados).
- Verificación punta a punta en navegador contra localhost:5000 y base real (19/10): 45/45 OK con
  los 5 perfiles; datos QA borrados al final. Bug real encontrado y corregido: `create_client`
  fallaba con 23502 si la carga no traía dirección (`address` NOT NULL) → default "" + test.
- Enlace desde la web de A3: pasa a la fase 2 (decisión del usuario 19/10).
- Pendiente: commit, push y deploy a Render (requiere OK del usuario); reactivar el servicio.

---

## Refactor de raíz FASE 2: la IA entiende la oración (2026-08-21) — EN CURSO

Plan aprobado: `~/.claude/plans/lively-swimming-popcorn.md`. Pedido del usuario: que el
agente entienda la oración completa (typos, sin tildes, cualquier fraseo) y dejar de
parchear listas de tokens. Retoma ABIERTO-003/ERR-011 con el molde C1/C2/C3 ya validado.
Metas: `PRE_LLM_RETURNS_BASELINE` 44→≤14, `known_dead` vacío, validate_flows ≥18-20/24.

- [x] **Etapa 0 — PUNTO DE GUARDADO**: 4 commits temáticos locales (ea89c8e visual,
      e898759 fixes ERR-139…143, 8c4d47e catálogo 022, 70c27bd docs) + tag
      `punto-guardado-agente-2026-08-21` en 70c27bd + suite 859 verde sobre el tag
- [x] **Etapa N — Normalización de tildes**: `tokenize` normaliza SIEMPRE (ñ→n incluida,
      consistente en ambos lados); 7 entradas tilde-only completadas con su par llano;
      invariante nuevo `test_ningun_vocabulario_depende_de_tildes` (introspección de 17
      módulos). Suite 860 passed
- [x] **Etapa 2 — Confirmación y oferta señal-primero**: stable-confirm (5 returns),
      correcciones en confirmación (3) y la oferta (1) degradados a handlers post-modelo;
      `_handle_extra_analysis_answer` recibe `signal` (correction cede, negate/farewell
      cierran, affirm pregunta cuál). Baseline 44→35. Tests:
      test_etapa2_senal_confirmacion.py (8). Suite 868 passed
- [x] **Etapa 3 — Fase terminal y memoria**: post-cierre completo (despedida, saludo,
      lateral, "quedamos atentos", negativa, reptiles) + smalltalk + "el de siempre" en
      handlers post-modelo; `same_as_previous` REVIVIDA (known_dead vacío — ya sin tope
      de 6 tokens cuando la señal viene); "otra orden" terminal absorbida por C1 con red
      ampliada. Baseline 35→24. Tests: test_etapa3_terminal_memoria.py (6). Suite 874
- [ ] **Etapa 4 — Pre-identificación y catálogo**: 4a (info servicio/laterales/muestrario),
      4b (ramas lingüísticas de mixtos restantes)
- [ ] **Checkpoints con modelo real** (validate_flows, SOLO con OK del usuario): al cerrar
      Etapa 2 y Etapa 4, comparar contra baseline 18-20/24
- [ ] **Registro**: ABIERTO-003/ERR-011 actualizados por etapa; prueba en vivo final

---

## Catálogo completo + fixes del test en vivo (2026-08-21) — EN CURSO

Plan aprobado: `~/.claude/plans/lively-swimming-popcorn.md`. Del test en vivo del usuario
(chat EVI, 15:16–15:39): el 1903 SÍ existe (PDF pág. 9, Convenio SERVIPAT) — el seed
original nunca cargó las págs. 9 y 18-27. Decisiones: SERVIPAT+LMV entran ya; Mascolab
espera precio de A3 (doble precio); especie cruzada NO es bug (pedido del cliente).

- [x] **Fase 1 — Catálogo**: migración 022 EJECUTADA con OK del usuario (2026-08-21,
      status 201): 24/24 insertados, total 159→183, el 1903 resuelve por
      `get_tests_by_codes_or_names`. Seed 002 sincronizado;
      `docs/catalogo-mascolab-pendiente.md` con erratas 2407/2061 para A3
- [x] **Fix 1 — ERR-139 contaminación de análisis entre órdenes (DINERO)**: marca
      `_analysis_inherited`; declaración reemplaza, "agregale" suma; `_extra_profiles`
      sumado a la frontera de orden (tests: test_inherited_analysis_replacement.py)
- [x] **Fix 2 — ERR-140 código inexistente avisado**: `_unknown_catalog_codes` en oferta
      y confirmación, caso mixto incluido (tests: test_unknown_catalog_code.py)
- [x] **Fix 3 — ERR-142 fraseos de cierre**: "la dejamos así", "avanzamos", par dejar+así,
      exención del tope de 6 SOLO sin "pago" (protege ERR-093)
      (tests: test_close_offer_phrases.py)
- [x] **Fix 4 — ERR-141 carril quitar/cambiar**: `_remove_order_items_by_code` + swap
      sacar+poner en un turno + código pelado responde a "¿qué quitar?"
      (tests: test_remove_swap_in_confirmation.py)
- [x] **Fix 5 — ERR-143 "No ese sácalo" anafórico**: clíticos en tokens de quitar +
      detector `_is_anaphoric_removal` + resolución del referente (1 ítem → quita;
      varios → pregunta con lista); "saca el 653" por código ahora también en la oferta
      (tests: test_anaphoric_removal.py, 11)
- [x] **Registro**: ERR-139…143 en errores-soluciones.md; suite 859 passed, 0 regresiones;
      ERR-082 re-caracterizado (latencia local medida: mediana 0.2s — el problema es del
      entorno Render, no del agente)

---

## Lavado de cara visual — estilo ZIDONG OS (2026-08-18) — EN CURSO

Plan aprobado: `~/.claude/plans/lively-swimming-popcorn.md`. Decisiones del usuario:
acento **monocromo blanco fiel** (#f5f5f7, el naranja deja de ser acento), alcance
completo (dashboard + portal + logins), kit portado del original
`ZIDONG LLC OS/platform/app/assets/css/main.css`. `service_order_print.html` y la isla
clara `.service-order-sheet` NO se tocan; colores semánticos (danger/ok/status badges)
se conservan. Solo CSS/templates/JS visual — cero lógica Python.

- [x] **Fase A — Kit**: `app/static/os-kit.css` (tokens, springs `linear()`, clases `os-*`,
      orbes, reduced-motion) + `app/static/os-fx.js` (spotlight + blur-text vanilla)
- [x] **Fase B — Piel**: retokenizar `app.css` (alias de variables viejas → escalera
      `--os-space-*`), barrido de ~60 naranjas/grises hardcodeados, canvas flotante,
      sidebar oscuro con blur, receta zd-card, inputs/tablas/tabs/drawers
- [x] **Fase C — Movimiento**: clases `os-scene`/`os-stagger`/`os-lift-card` +
      `[data-spotlight]`/`[data-blur-text]` en dashboard.html; charts ApexCharts a
      monocromo (dashboard.js v6)
- [x] **Fase D — Resto de vistas**: dashboard_results, new_client, login staff
      (dashboard.css reescrito), portal/base + portal/login (portal.css)
- [x] **Fase E — Verificación y registro**

**Resultados (2026-08-18):** piel completa portada del main.css original de ZIDONG OS.
Suite completa: 824 passed, 4 skipped, 1 xfailed — 0 regresiones. Verificación visual
con Flask local + Edge headless (login por requests con CSRF): capturas de login, Panel
Ejecutivo, Muestras (kanban + tabs), Facturación y Motorizados — todas con el look
Linear/Circle (canvas flotante, sidebar con blur, acento blanco, orbes). Colores
semánticos intactos: pipeline por estado, paleta de motorizados, badge naranja
"en ruta", verde dinero (--zd-chart) en sparklines/totales; isla clara
`.service-order-sheet` y `service_order_print.html` sin tocar. 1 fix descubierto en la
verificación: las tablas anchas propagaban su min-width y rompían el borde del canvas —
resuelto con `min-width:0` en los ítems del grid del canvas (app.css, sección "Piel
ZIDONG OS"). Bumps: os-kit.css v1, app.css v8, portal.css v2, dashboard.css v2,
dashboard.js v6, os-fx.js v1 (+ se agregó `?v=` donde faltaba: new_client y logins).
Sin commit (pendiente de OK del usuario). Artefacto conocido del headless: con
virtual-time el blur-text puede capturarse a mitad de animación; en navegador real no
pasa (verificado en Muestras/Clientes/Facturación/Motorizados).

---

## Plataforma al 100% — 4 features (2026-08-18) — EN CURSO

Plan aprobado: `~/.claude/plans/wise-petting-wren.md`. Alcance decidido por el usuario:
descuentos editables, TAT/tendencias, asignación automática por zona, y login del portal
por **nombre de veterinaria + NIT** (reemplaza email/contraseña de Supabase Auth, nunca
configurado). Módulos de alcance agregado quedan afuera (material de negociación con A3).
1 commit local por fase, sin push.

- [x] **Fase 1 — Login portal veterinaria + NIT** (commit 839f9b7, 787 passed): reescribir `app/portal/auth.py` y
      `login.html`; eliminar `services/portal_auth.py` y `create_portal_user.py`; alias
      `client_name_matches` en db.py; conftest fuerza `PORTAL_DEMO_MODE=false`; reescribir
      `tests/test_portal_auth.py` (multi-sede, anti fuerza bruta, rate limit)
- [x] **Fase 2 — Auto-asignación por zona** (commit 09bbba8, 800 passed): `app/zone_routing.py` puro +
      `_auto_assign_courier` en db.py (persiste `assigned_by='auto_zone'`) + bugfix
      confirm-suggestions (dashboard.js:237) + `tests/test_zone_auto_assignment.py`
- [x] **Fase 3 — Descuentos editables** (commit 16ceca2, 815 passed; migración 021 SIN ejecutar en Supabase — pedir OK): migración 021 `discount_tiers` (avisar antes de
      ejecutar en Supabase) + `app/pricing.py` (cache TTL 60 s, fallback a constante) +
      provider en rules.py + endpoint/UI patrón catálogo + `tests/test_discount_tiers.py`
- [x] **Fase 4 — TAT y tendencias** (commit 52c3e2b, 824 passed; smoke /dashboard y /muestras OK)

**Resultados (2026-08-18):** 4 fases completas en 4 commits locales (839f9b7, 09bbba8,
16ceca2, 52c3e2b). Suite: 783 → 824 passed (41 tests nuevos), 0 regresiones; los 6
fallos por red pre-existentes de test_portal_auth/test_dashboard quedaron resueltos por
el fix del conftest. 2 bugs adyacentes reparados (confirm-suggestions 404 silencioso;
savePrefs de widgets rechazado por falta de `order`). Migración 021 EJECUTADA con OK del
usuario (2026-08-18, vía apply_supabase_migration.py, status 201): 14 tramos sembrados,
verificado en solo lectura que pricing lee la tabla y calculate_discount da idéntico
(12% para 2 pruebas). PENDIENTE: smoke manual en vivo — login del portal con NIT real
multi-sede, edición de tramos → cotización del agente, y fila `auto_zone` tras una
orden de un cliente sin asignación.

---

## Fix: ERR-080/081/082 — chat real 10, errores no registrados (2026-07-22) — EN CURSO

Plan aprobado: `~/.claude/plans/pod-s-detectar-qu-pas-replicated-cosmos.md`.
Del QA en vivo del 2026-07-21 (chat 10) quedaron 3 errores sin registrar además de
ERR-077/078/079: el "Si" final cayó en bucle y la orden nunca se registró
(`request_id=None`), la identidad quedó cruzada entre dos clientes (La Uribe con la
dirección del Centro Médico Veterinario), y el batch "1/1/2" solo atendió el último.

- [x] ERR-080: limpiar `_awaiting_additional_test` al mostrar el resumen + resolver
      perfiles al agregar en confirmación (`app/enforcers/confirmacion.py`)
- [x] ERR-080: tests `tests/test_confirmation_close_not_looped.py` (5 passed)
- [x] ERR-081: re-identificar cliente cuando responde con nombre de sede a la pregunta
      de dirección (`app/agent.py`, bloque de dirección)
- [x] ERR-081: tests `tests/test_address_reject_with_clinic_name.py` (4 passed)
- [x] ERR-082: registrar en bitácora (batch + latencia; sin cambio de código)
- [x] Suite completa verde + bitácora ERR-080/081/082 + lección L55

**Resultados (2026-07-22):** 483 passed, 2 skipped, 1 xfailed. Los 6 fallos restantes son
`test_dashboard`/`test_portal_auth` por red (`httpx.ConnectError`), pre-existentes.
Verificado con stash que el subconjunto del agente pasa 425/425 sin los tests nuevos → cero
regresiones. PENDIENTE: validación con modelo real (`validate_flows.py`/Telegram) replicando
el chat 10 punta a punta (junto con la de ERR-077/078/079, que sigue pendiente) y la
investigación de latencia de ERR-082.

---

## Refactor de raíz: atacar la causa core, no la fascia (2026-07-07) — EN CURSO

Plan aprobado: `~/.claude/plans/podemos-hacer-podemos-hacer-lively-waterfall.md`.
Diagnóstico: 70 bugs, ~90% parches localizados; los mismos escenarios reparados 5-6 veces.
Causa raíz (3 caras): (1) intención por listas de tokens, (2) resolución de catálogo por
string-matching duplicada (dinero), (3) máquina de estados implícita (~41 flags). Orden
elegido: **empezar por catálogo/dinero**, con **red de tests primero**.

**Fase 0 — Red de seguridad — HECHA**
- [x] `tests/test_catalog_resolution.py`: ejercita la resolución REAL (catálogo inyectado en
      `db._client`). 6 verde + el residual "sanguíneos"→Gases sanguíneos Plus como `xfail`
      estricto (se vuelve verde en Fase 1).
- [x] `tests/test_money_invariants.py`: harness end-to-end sobre `process_turn` (resolución de
      catálogo real dentro del turno) + invariantes reutilizables I1 (códigos válidos),
      I2 (sin precio inventado en exam_type), I4 (total = cálculo por códigos).
- [x] Suite: 180 passed, 1 xfailed (sin contar portal/dashboard, que fallan por red).

**Fase 1 — Resolvedor de catálogo unívoco — EJE COMPLETO (192 passed, 1 xfailed)**
- [x] `app/catalog.py`: `resolve_tests` puro (EXACT agrega / AMBIGUOUS ofrece / NONE pregunta).
- [x] Integrado en `_handle_extra_analysis_answer` → residual "sanguíneos" resuelto (ofrece, no agrega).
- [x] `_enforce_loose_exam_catalog_resolution` y `_enforce_multiple_tests_capture` migrados a `resolve_tests`.
- [x] Validador I1 `_enforce_selected_tests_are_catalog_codes` (red dura antes de registrar).
- [ ] Deuda (xfail estricto): retirar `get_tests_by_codes_or_names` de bajo nivel al migrar precios/remove.

**Fase 2 — Comprensión por IA — ARRANCADA (punto crítico)**
- [x] Cierre de orden migrado a `user_intent_signal` (`_confirms_order_now`): cierra confirmaciones fuera de lista.
- [ ] Resto de detectores: acoplados a Fase 3 (viven en la cascada PRE-LLM, sin señal disponible). Ver ABIERTO-003.

**Fase 3 — CIERRE 2026-07-18 (tandas A/B/C, plan `snug-dancing-tiger`)**
- [x] **3.4a — 21/21 enforcers en `app/enforcers/`** (commits `cee8ec7`+`f5e9a5f`): la capa de
      helpers de respuesta salió de agent.py (`app/laterales.py` NUEVO + text/menus/orders) y
      los 2 enforcers finales viven en `enforcers/confirmacion.py` y `enforcers/resultados.py`.
      agent.py: 3.582 → 3.181 líneas; ya no define ningún `_enforce_*`. Lint de referencias
      extendido a laterales.py. PENDIENTE (Tanda D, sesión aparte): partir `process_turn` en
      `app/turno/` — después de que el reorden C repose en vivo.
- [x] **3.2 — FSM en modo BLOQUEO de estado** (commit `86f7183`): `FSM_ENFORCE=true` en `.env`
      local; `heal()` probado end-to-end en el embudo (`_persist_turn` → `db.update_session`
      recibe el estado reparado). Flags fantasma NO se dropean en runtime (typo = fallo de
      suite: `test_catalog_covers_flags_used_in_whole_app` cubre app/**). Transiciones
      ilegales quedan en DETECCIÓN (grafo descriptivo). [ ] Flip del default en `config.py`
      tras la prueba en vivo del usuario con el enforce activo.
- [x] **3.3 — REORDEN pre-LLM completo** (commits `5fe8737`/`9c86290`/`ba5ee3a`): los 3 atajos
      de INTENCIÓN por tokens se degradaron a sus handlers post-modelo señal-primero con
      tokens de RED y guards portados: C1 otra-orden (+_stable_confirm_pending), C2 cambio
      cliente/sede (+rama sede, base prev_captured con menús limpios), C3 no-registrado
      (+bypass ERR-037 en el atajo de servicio). Trade-off aceptado: +1 llamada LLM en esos
      turnos raros (~1-3 s sobre el debounce de 5 s). Señales sin consumidor propio —
      `same_as_previous`, `farewell`, `cancel`, `provides_requested_data` — quedan cubiertas
      por otras vías (memoria pre-LLM, fases terminales, message_mode=cancellation, captura
      normal); documentado, sin acción.
- Validación: suite 325 passed (6 fallos de red ajenos); `validate_flows.py` (modelo real)
  18-20/24 — los flujos con problemas NO son regresión: A falla igual en el commit BASE
  (verificado con worktree en `784b799`) y F/M/M2/S/T varían entre corridas (flakiness del
  modelo); B/K/L/T (las áreas del reorden) pasan. [ ] Prueba en vivo del usuario.

**Fase 3 — histórico (estado previo al cierre)**
- [x] `app/state.py` ya tenía la FSM documentada (`Phase`, `LEGAL_TRANSITIONS`, `is_legal_transition`)
      y las invariantes de estado (`assert_valid`, `unknown_flags`).
- [x] `agent._observe_state_health` conectado al embudo `_persist_turn`: tras cada turno loggea
      (warning) las TRES señales de raíz de los bucles (clusters 3 y 6), SIN bloquear ni cambiar
      el flujo: (1) banderas incoherentes ("pegadas", `assert_valid`), (2) flags fantasma/typos
      (`unknown_flags`), (3) transiciones de fase fuera del grafo (`is_legal_transition`). La fase
      de entrada se pasa vía `ContextVar` de alcance de turno (sin drillear los ~20 return).
      5 tests nuevos en `test_state.py`. Suite: 280 passed, 1 xfailed (6 fallos de red ajenos).
- [ ] Paso 3.2 (BLOQUEO real de la transición/estado): recién cuando los logs en vivo confirmen
      que las señales de detección no dan falsos positivos. Validar en vivo primero.
- [~] Paso 3.4 (partir el monolito) — DETECTORES COMPLETOS como paquete (2026-07-16):
      - [x] `app/messages.py`: 22 textos fijos del agente.
      - [x] Paquete `app/detectors/` por tema (basico/perfil/direccion/orden/cliente, todos
            <200 líneas; `__init__` re-exporta = superficie de import idéntica): 30 detectores
            puros + su vocabulario movidos en 7 tandas verificadas.
      - agent.py: 5.729 → 5.485 líneas. Suite verde en cada tanda (290 passed al cierre).
      - [ ] Resto del 3.4: los 23 enforcers `_enforce_*` (NO son puros: llaman db y se
            encadenan) → moverlos por responsabilidad en sesión dedicada, con validación viva.
- [~] Paso 3.3 — señal→ACCIÓN (2026-07-17): `change_client` y `another_order` ya tienen
      manejador de acción post-modelo (mismas acciones determinísticas que los tokens:
      conservar orden / _begin_followup_order). change_client verificado EN VIVO con fraseo
      nuevo. `same_as_previous`/`farewell`/`cancel`: sin consumidor propio pero cubiertas por
      otras vías (memoria pre-LLM, fases terminales, message_mode=cancellation) — revisar si
      la prueba en vivo muestra huecos. Falta: reorden pre-LLM completo (sesión dedicada).
- [~] Paso 3.4 enforcers — ARRANCADO: paquete `app/enforcers/` (dinero.py: validador I1)
      + `as_text_items` movido a app/text.py. Los 22 restantes dependen de la capa de
      helpers de respuesta de agent.py: moverla primero (sesión dedicada).
- [ ] (histórico) Paso 3.3: los sitios POST-LLM ya son señal-primero
      (cierre, dirección, pago-corrección, handoff, sede, coincidencia única). Lo que FALTA
      es el REORDEN del pipeline: los detectores de cambio-de-cliente/otra-orden/etc. corren
      PRE-LLM (agent.py ~4600-5100), donde la señal no existe aún. Mover esas ramas a
      después del modelo = cirugía mayor → sesión dedicada con QA real entre pasos.
- Nota 3.2: logs del observador LIMPIOS en todas las pruebas en vivo del 2026-07-16 (cero
  falsas alarmas). El bloqueo duro queda diferido: los estados pegados encontrados
  (ERR-060/061) se arreglaron determinísticamente en su origen, mejor que bloquear.

> **Próximo paso: validación en vivo** del eje catálogo + cierre por señal antes de encarar Fase 3.

**Fases 2-3 (esbozadas):** completar comprensión por IA (Etapas 2-4 de ERR-011); formalizar FSM.

---

## Fix: ERR-051 — QA adversarial contra BD real (2026-07-05) — EN VERIFICACIÓN

**Metodología nueva:** batería de 10 personas-IA adversariales contra `process_turn` +
Supabase REAL (clientes/NITs/catálogo verdaderos), juez-IA + lectura manual de cada
transcripción, `ALEGRA_ENABLED=false`, spies para capturar/limpiar lo creado, y
`create_pending_client_review` bloqueada. Runner en scratchpad de la sesión.

**Hallazgos (7):** precio inventado en orden registrada (Coprológico $23k vs $12.000);
payloads de análisis suelto con code null/price 0; perfil de $130.000 capturado sin que
el cliente lo nombrara; "parcial de orina" cotizado como PTT+Cortisol; elección + precio
en el mismo mensaje perdía la elección; confirmación de dirección + datos en bloque +
pago pisada por el atajo de pago fuera de turno; edad sin unidad asumida como años.

**Fixes (app/agent.py):**
- [x] A. `_enforce_loose_exam_catalog_resolution` + `_strip_price_text`: análisis suelto
      SIEMPRE estructurado contra catálogo; cifras del modelo descartadas; categoría de
      perfiles → menú de armados (nunca al resumen sin precio).
- [x] B. `_enforce_exam_type_grounding`: exam_type nuevo sin anclaje en lo dicho por el
      cliente se descarta y se re-pregunta.
- [x] C. `_catalog_price_answer`: mensaje completo → área (opciones reales con precios,
      menú marcado AGREGAR si hay orden en curso) → términos como último fallback.
- [x] D. `_expresses_order_request`: pedido + precio en un mensaje captura la elección.
- [x] E. Atajo de pago fuera de turno: resuelve la dirección pendiente del mismo mensaje
      y no pisa turnos con datos en bloque.
- [x] F. `_enforce_age_unit_grounding`: unidad de edad no dicha por el cliente (mensaje
      o historial) → se guarda solo el número y se re-pregunta.
- [x] Ajustes post-re-test: descripción del perfil no se duplica como agregados
      ($23k→$50k); categoría al menú; tokens "confirmame"; edad por historial.
- [x] Tests: `tests/test_qa_realista_guardrails.py` (18) — suite 190 passed
      (4 dashboard preexistentes).
- [x] Verificación adversarial final: caotico_typos BIEN ($12.000 real estructurado),
      precios BIEN, perfil_agregado con dinero perfecto (155 · $36.000 · parcial de orina
      incluido; FAIL del juez solo por comunicación). Limpieza verificada (0 residuos).
- [x] Ajustes finales: "buen día" no cuenta como unidad de edad; multi-análisis en texto
      se estructura 1:1. Suite 192 passed.
- [x] Docs: ERR-051 en bitácora, lección L49.

**Pendiente:** re-prueba del usuario por Telegram (reiniciar Flask local) y residuo menor
de comunicación (explicitar qué incluye el perfil elegido) anotado como ABIERTO en ERR-051.

---

## Fix: ERR-050 — agregar análisis a un perfil elegido (prueba real 2026-07-04, chat 4) — COMPLETADO

**Problema (5 síntomas en la conversación real):** con el perfil 152 elegido, (1) "agregarle
un análisis más" mostraba perfiles Cachorros; (2) la insistencia repetía el mismo menú;
(3) "un análisis de orina" agregaba Cortisol ($33k) por fuzzy-match sin confirmar;
(4) "¿qué análisis de orina hacen?" daba un muestrario mixto que BORRABA la orden en curso;
(5) el agregado final quedó como texto en exam_type y el resumen cobró $24.000 en vez de $40.000.

**Solución (invariante + ruteo, aprobada por el usuario vía prompt):**
- [x] Invariante `_enforce_profile_exam_type_integrity`: agregados SIEMPRE en selected_tests;
      exam_type = nombre exacto del perfil; texto libre se resuelve a estructura o se descarta;
      exam_type vacío con perfil activo se restaura (mata el paso atrás post-pago).
- [x] Ruteo: agregar → ajuste del perfil (nunca menú de recomendación); área en afirmativo →
      menú del área (`require_question=False`, también en confirmación); pregunta de catálogo
      con análisis en curso no pisa la orden; lookup mensaje-completo primero; selección de
      menú tolera palabras alrededor (nombre sin paréntesis, mín. 5 chars); reemplazo total
      limpia el perfil base viejo.
- [x] Menor: concordancia de género (`_FIELD_GRAMMAR`) en "el mismo" + R19 del prompt.
- [x] Tests: `tests/test_profile_addition_invariant.py` (11 nuevos); suite 172 passed
      (4 fallos de test_dashboard preexistentes).
- [x] Modelo real (`ALEGRA_ENABLED=false`): caso X nuevo OK end-to-end (resumen con
      "Agregados: 1603-Urocultivo $52k / Valor estimado: $76,000 COP"); vecinos
      A/G/H/Q/R/U/W OK. El caso V es flaky por no-determinismo del modelo (preexistente,
      alterna OK/PROBLEMAS con código idéntico).
- [x] Docs: ERR-050 en errores-soluciones.md, B9/B11 del contrato, lección L48.

**Pendiente:** re-prueba conversacional del usuario por Telegram (Flask hay que reiniciarlo
para cargar este código).

---

## Fix: ERR-046 + ERR-047 (confirmación pendiente y selección de coincidencia) — COMPLETADO

**ERR-047 (ex ABIERTO-004):** "sí, esa está bien" ante la lista de coincidencia única no
seleccionaba al cliente y la identificación se descarrilaba. Fix: con 1 sola opción, una
afirmación la selecciona — `user_intent_signal == "affirm"` como fuente primaria, tokens
como fallback; no aplica si dice ser cliente nuevo. 4 tests nuevos en
`tests/test_client_match_selection.py`.

**ERR-046 (señalado por el usuario):** con la confirmación de dirección pendiente, una
respuesta esquiva ("quiero un análisis de orina") la daba por confirmada en silencio.
Fix (criterio del usuario: responder a lo que dijo, conservar el dato, re-preguntar lo
pendiente): el progreso solo cuenta turnos anteriores; otra dirección en el mensaje vale
como corrección; en cualquier otro caso el pipeline responde al mensaje y AL FINAL del
turno se re-pregunta la dirección (inyección post-guardrails para que un menú no la pise).
4 tests nuevos en `tests/test_address_pending_reask.py` + caso V en validate_flows.

**Verificación:** suite unitaria 122 passed; modelo real `validate_flows.py` con
`ALEGRA_ENABLED=false`: A, G, H, Q, R, U y V todos OK. Lección L47 en `tasks/lessons.md`.

---

## Fix: perfiles armados por categoría ignorados (prueba 2026-07-03, chat 4) — COMPLETADO

**Problema (prueba real de hoy):** cliente pidió "perfil prequirúrgico" y el bot:
(1) recomendó perfiles genéricos por especie (Cachorros para una perra de 2 años) aunque
el catálogo tiene 11 perfiles Prequirúrgicos armados (152–162); (2) con la etiqueta
PREQUIRURGICO activa, ante "¿No tienes perfiles armados?" re-preguntó la especie ya
capturada; (3) "Ya te dije q especie es" terminó saltando al pago con
`exam_type="PREQUIRURGICO CANINO"` (inexistente en catálogo, sin análisis ni valor).

**Plan:**
- [x] 1. `db.py`: nueva `list_catalog_profiles_matching_category(text, species, limit)` —
      matching por categoría normalizada (sin tildes/espacios), defensiva, con la
      lógica de filtrado en función pura testeable (`filter_profiles_by_category_mention`).
- [x] 2. `agent.py`: helper `_category_profiles_menu_response(fields, text)` que arma el
      menú seleccionable (`_profile_menu_options`) con los perfiles de la categoría
      nombrada, limpiando análisis previo y `_diagnostic_label`.
- [x] 3. Conectarlo (categoría primero, especie como fallback) en: rama pre-AI de
      recomendación, `_enforce_profile_recommendation_help`, `_enforce_diagnostic_label_help`
      (perfiles armados antes que pruebas sueltas) y `_diagnostic_label_profile_turn`
      (etiqueta activa + pide perfiles armados, detector `_asks_for_armed_profiles`).
      NOTA: NO se tocó `_handle_extra_analysis_answer` (paso 3) para limitar el radio
      del cambio; ahí sigue el menú por especie.
- [x] 4. Tests de regresión: `tests/test_category_profile_menu.py` (7 nuevos) + patch de
      la nueva función en `tests/test_analysis_options_restore.py`.
- [x] 5. Suite completa: 151 passed. Los 4 fallos de `test_dashboard.py`
      (`exec_alerts_count`) son preexistentes — verificado con git stash.
- [x] 6. ERR-045 registrado en `tasks/errores-soluciones.md`.

**Resultados:** verificado contra el catálogo real (solo lectura): el mensaje exacto de la
prueba fallida ("Cual me recomiendas pre quirúrgico q perfil tienen?") ahora devuelve el
menú con los 11 perfiles Prequirúrgicos (152–162) con precios reales, y "¿No tienes
perfiles armados?" con la etiqueta activa responde el menú sin re-preguntar la especie.
Validación con modelo REAL (caso U nuevo en `tools/scripts/validate_flows.py`, con
`ALEGRA_ENABLED=false` para no tocar Alegra): OK end-to-end — menú de armados, "el 1"
registra 701 con $24.000, resumen con valor estimado y orden cerrada. Q y R siguen OK.
Hallazgo colateral PREEXISTENTE (reproducido con git stash, no causado por este fix):
"sí, esa está bien" no selecciona la coincidencia única de cliente → registrado como
ABIERTO-004, fix propuesto pendiente de OK (toca el paso de identificación).
Pendiente: prueba conversacional real del usuario end-to-end.

---

## Módulo "Facturación" (Alegra) — Completado (falta aplicar migración 014)

**Objetivo:** centro de consulta de facturas de Alegra dentro del dashboard (Fase 4 de la
decisión 009, read-only), adaptado a Colombia/DIAN. Plan en
`C:\Users\Artel\.claude\plans\hidden-leaping-eclipse.md`.

**Decisiones del usuario:** sin roles (login admin actual) · arquitectura híbrida (tabla
cache + lectura directa para el detalle) · consulta + acciones con bloqueo de envío/emisión
en pruebas.

**Cambios realizados:**
- [x] `app/services/alegra.py`: `list_invoices`, `get_invoice`, `get_invoice_pdf_url` (solo lectura).
- [x] `app/billing.py`: `invoice_to_row()` (mapeo puro Alegra→fila) + tests en `tests/test_alegra_billing.py`.
- [x] Migración `db/migrations/014_invoices_cache.sql` (tabla `invoices_cache`, no toca esquema existente).
- [x] `app/services/db.py`: `upsert_invoices_cache`, `list_cached_invoices`, `list_all_cached_invoices`, `get_cached_invoice`.
- [x] `app/config.py` + `.env.example`: flag `ALEGRA_PRODUCTION` (false=pruebas → acciones de envío bloqueadas).
- [x] `app/dashboard.py`: ruta `/facturacion`, contexto (KPIs/métricas/paginación/filtros), endpoints
      `GET /api/dashboard/invoices`, `GET .../invoices/<id>` (read-through), `POST .../invoices/sync`,
      `GET .../invoices/export` (CSV/Excel).
- [x] UI: ítem en sidebar, pestaña con KPIs, filtros, buscador, orden por columna, paginación,
      tabla con **columnas configurables** (reusa `columns-config.js`), modal de detalle.
- [x] `app/static/invoices.js` (sync, export, orden, paginación, copiar, detalle) + estilos en `app.css`.

**Pendiente:**
- [ ] Aplicar `014_invoices_cache.sql` en Supabase. Sin esto, el módulo carga vacío con gracia
      ("No hay facturas en cache") — nada se rompe.
- [ ] Validar `alegra.list_invoices/get_invoice` contra la cuenta de pruebas con un smoke (solo lectura).

**Verificación hecha:** `pytest` (147 pasan) · render `/facturacion` 200 con test client (estado
vacío correcto) · rutas registradas · `node --check` y parseo Jinja OK.

**Guardrails respetados:** solo lectura; ninguna emisión/envío; IDs Alegra↔orden vía evento
`alegra_invoiced` en `request_events`; acciones de reenvío/XML deshabilitadas en pruebas.

---

## Personalización de columnas en tablas del CRM — Completado (falta aplicar migración)

**Objetivo:** que cada usuario elija qué columnas ver/ocultar y su orden, en todas las tablas
del dashboard, de forma reutilizable y persistente entre sesiones y dispositivos.

**Estado de partida:** la funcionalidad ya existía casi completa (sin commitear) en
`app/static/columns-config.js`, con atributos `data-column`/`data-mandatory` en los `<th>` y
botones "Columnas" en 6 tablas. Persistía solo en `localStorage` (por navegador).

**Decisión del usuario:** persistencia **híbrida** (localStorage instantáneo + servidor para
sincronizar entre dispositivos).

**Cambios realizados:**
- [x] Fix bug HTML: fragmento basura en el `<thead>` de la tabla de clientes
      (`app/templates/dashboard.html`) que rompía el encabezado.
- [x] Migración `db/migrations/013_dashboard_column_prefs.sql` (tabla `dashboard_column_prefs`,
      PK `user_key,table_id`, `prefs jsonb`).
- [x] `db.list_column_prefs()` y `db.upsert_column_prefs()` en `app/services/db.py`.
- [x] Endpoints GET/POST `/api/dashboard/column-prefs` en `app/dashboard.py` (mismo patrón
      JSON que el resto; exentos de CSRF por no usar `request.form`).
- [x] `columns-config.js`: sincronización híbrida (debounce POST al guardar, GET al cargar que
      sobrescribe lo local) + arreglo del cierre del panel al hacer clic afuera. Cache `?v=3`.

**Pendiente para que funcione el lado servidor:**
- [ ] Aplicar la migración `013` en el SQL Editor de Supabase (sin esto, el GET/POST devuelven
      error y el sistema cae con gracia a solo-localStorage; nada se rompe).

**Verificación:** levantar el dashboard, abrir cada tabla → botón "Columnas" abre panel lateral;
marcar/desmarcar actualiza al instante; buscador filtra; mostrar/ocultar/restablecer funcionan;
drag & drop reordena; recargar conserva la config. Tras aplicar la migración, cambiar de equipo
debe traer la misma configuración.

---

## Bug: agregar otro análisis/perfil se traba (chat 4 real) — En curso

Reportado por el usuario y reproducido en el historial real (`external_chat_id=4`):
1. **Intención compuesta ignorada:** "quiero el perfil 152 al cual le quiero agregar un
   analisis extra" → el bot captura el perfil y salta al pago, descartando el "agregar".
2. **Pregunta de catálogo durante el ajuste se traba:** estando en personalización/confirmación,
   "que analisis de orina tienen" → el bot repite el resumen sin listar opciones de orina.
   El usuario quedó sin respuesta.

Causa raíz: durante el ajuste de un perfil, el código solo resuelve nombre/código EXACTO de
análisis; una pregunta abierta por área no llega a `find_tests_by_area` y cae al resumen.

Plan (mínimo, avisado y aprobado por el usuario):
- [x] Helper `_area_options_for_profile_addition`: ante pregunta por área durante el ajuste,
      muestra el menú de esa área marcado para AGREGAR al perfil base (`_test_menu_adds_to_profile`).
- [x] `_enforce_profile_customization_changes`: si llega una pregunta por área, mostrar el menú.
- [x] `_confirmation_analysis_adjustment`: si no resuelve test exacto, intentar opciones por área.
- [x] Selección de menú en `process_turn`: si `_test_menu_adds_to_profile`, AGREGAR al
      perfil en vez de reemplazar (`_capture_menu_addition_to_profile`).
- [x] Fix intención compuesta: en `_enforce_catalog_profile_code_selection`, si el mismo mensaje
      pide agregar, tras fijar el perfil preguntar qué análisis agregar.
- [x] Tests de regresión (`tests/test_add_analysis_during_adjustment.py`, 5 casos).
- [x] Registrar en `errores-soluciones.md` (RESUELTO-014) y actualizar el contrato (B9/B11).

**Resultado:** suite 126/126 verde. Verificado contra base real (`find_tests_by_area` →
7 análisis de Uroanálisis; perfil 152 = $24.000). Pendiente: que el usuario reinicie el Flask
local y re-pruebe la conversación (el historial del chat 4 era de código anterior).

---

## Integración de Alegra (facturación electrónica DIAN) — Por fases — En curso

Decisión [009](../docs/decisions/009-alegra-integracion-por-fases.md) (supersede la 008).
Plan completo en el archivo de plan aprobado. Cubre las 4 capacidades (facturación DIAN,
link de pago en chat, consulta de facturas/saldo, sync de clientes), por fases. Se prueba
PRIMERO con una cuenta nueva detrás de `ALEGRA_ENABLED`; migrar a la del cliente = cambiar
solo `.env`.

### Fase 0 — Credenciales y feature flag ✅ COMPLETA
- [x] `config.py`: `ALEGRA_ENABLED` (default false), `ALEGRA_EMAIL`, `ALEGRA_API_TOKEN`, `ALEGRA_BASE_URL`.
- [x] `.env.example`: bloque Alegra documentado.
- [x] `docs/decisions/009-alegra-integracion-por-fases.md` (supersede 008).
- [x] `scripts/alegra_smoke.py`: ping de conectividad + get_or_create de contacto demo.

### Fase 1 — Cliente API + sync de contactos (backend) — Base validada
- [x] `app/services/alegra.py`: cliente Basic auth aislado, `ping`, `find_contact_by_nit`,
      `get_or_create_contact`. urllib (igual que chatwoot.py), errores re-lanzados como `AlegraError`.
- [x] Validado contra API real (cuenta Colombia, `applicationVersion="colombia"`):
      conectividad, lectura y **alta de contacto con NIT** OK. El NIT se guarda y la búsqueda
      lo encuentra → idempotencia confirmada (ver RESUELTO-009). Formato: `identificationObject`
      (NIT) + `regime` + `kindOfPerson`.
- [ ] Hook de sync: al identificar cliente, `get_or_create_contact` por NIT y guardar
      `alegra_contact_id` en `request_events.event_payload` (bajo `ALEGRA_ENABLED`).
      → Toca `agent.py`/`db.py`; siguiente paso.

### Fase 2 — Facturación (backend) — Base API validada
- [x] `app/services/alegra.py`: `find_item_by_reference`, `get_or_create_item` (idempotente
      por código), `create_invoice` (borrador por defecto). Validado contra cuenta Colombia:
      ítem idempotente, factura con total correcto (2×35000=70000), status `draft`.
- [x] Confirmado: la cuenta de pruebas tiene numeración de factura de venta `id=1`
      `electronic=false` → se factura en borrador/no-electrónico ahora; la emisión DIAN real
      (timbrado) se valida con la cuenta del cliente que sí tiene facturación electrónica.
- [x] Mapeo catálogo → ítems Alegra: `app/billing.py` (`build_invoice_lines` puro +
      `invoice_order`). El total cuadra con `price_adjustment.total` del event_payload
      (base ajustado por removidas + agregadas como líneas). `create_request` ahora devuelve
      `event_payload` (cambio aditivo) para no reconstruir la lógica de catálogo.
- [x] Hook al cerrar orden `route_scheduling`: `agent._try_invoice_in_alegra` tras
      `db.create_request`, bajo `ALEGRA_ENABLED`. Sync de contacto + factura borrador; guarda
      IDs como evento `alegra_invoiced` (sin tocar esquema Supabase). try/except: si Alegra
      falla, loggea y NO rompe el cierre ni la recogida.
- [x] Tests: `tests/test_alegra_billing.py` (7) — build_invoice_lines + hook (éxito, fallo
      no rompe, orden sin perfil no factura). Suite 84/84.
- [x] Validado end-to-end contra cuenta Colombia real: hook → factura con total correcto
      (95000) → evento guardado. Decisión del usuario: facturar TODA orden, automático.
- [ ] PENDIENTE emisión DIAN real (cuenta del cliente): IVA de análisis, régimen por cliente,
      numeración electrónica. Hoy se factura en borrador/no-electrónico.

### Fases 3–4 — Pendientes
- [ ] Fase 3: link de pago en chat para `pago_linea` (requiere activar pagos electrónicos / Mercado Pago).
- [ ] Fase 4: consulta de facturas/saldo (read-only) dentro del intent `accounting`.

---

## Bucle de especie/typos + fallback robótico (caso Luciano) ✅ COMPLETA

Bug reportado: pidiendo la especie, el cliente responde "Kanino"/"Kany"; el modelo
no lo captura, repregunta idéntico, y el anti-bucle lo reemplaza por la frase
robótica "Para avanzar, dime el dato que tengas a mano o escribe 'hablar con
alguien'…". Causa: `_rephrased_repeated_question` no tenía branch para especie
(ni sexo ni pago) → caía al genérico feo; y "Kanino" no se recuperaba de raíz.

Arreglo (preciso, sin tocar el umbral del anti-bucle):
- [x] `agent.py` `_rephrased_repeated_question`: branches cálidos para especie, sexo
      y pago; genérico final sin "hablar con alguien" seco.
- [x] `agent.py` `_recover_enumerated_answer` + `_RECOVERABLE_SPECIES`/`_RECOVERABLE_SEX`:
      recupera variantes/typos de los campos enumerados ANTES del anti-bucle.
      `_avoid_redundant_route_field_question` corrige el reply al siguiente campo.
- [x] `prompt.py`: PASO 3 especie (capturar variante / confirmar ambiguo) + R5b
      (nunca repetir pregunta idéntica; confirmar u ofrecer opciones).
- [x] Capa de coherencia afinada: detector `_looks_off_topic_smalltalk` ahora cubre
      conectores ("y", "ah", "pero"…) y frases sociales ("cómo vas", "qué más"), y se
      quitó la optimización que saltaba el verificador (hacía que el off-topic saliera
      con tono seco en vez de cálido). Off-topic → SIEMPRE reencauce cálido.
- [x] Tests: typo de especie se recupera y avanza a raza; typo de sexo → Macho;
      repregunta de especie/pago da opciones cálidas; off-topic con conectores → cálido.
- [x] Verificado: py_compile OK; suite 206 passed.

### Resultados (validado contra el modelo REAL, gpt-5.4-mini)
Script `tools/scripts/validate_coherence.py` (db mockeada, `ai.generate_turn` real):
- "Kanino" → "registro canino. ¿Cuál es la raza?" (Canino). Sin bucle.
- "es un gatito" → Felino.
- "Kany" (ambiguo) → "¿Te refieres a canino?" (el modelo confirma).
- "jaja, ¿y cómo vas?" (off-topic) → "Jajaja, bien por acá, gracias. ¿Me compartes
  el nombre del médico solicitante?" (cálido, no captura basura).
- "masho" → Macho, avanza.
El bug original (frase robótica "hablar con alguien" / bucle) quedó cerrado. Ver L20.

---

## Capa de coherencia en el flujo de datos del paciente ✅ COMPLETA

Problema: cuando el cliente no sigue los pasos (pido el médico/edad y responde
"hola, ¿cómo estás?" u otra cosa), la coherencia estaba 100% delegada al prompt
del LLM (sección "Coherencia antes de capturar" + R22/R23). El LLM a veces igual
capturaba basura. El flujo de cliente nuevo ya tenía una red de seguridad real
(`interpret_nc_step`), pero el flujo principal de datos del paciente no.

Decisión de diseño (confirmada con el usuario):
- Híbrido, replicando el patrón ya existente: chequeo barato determinista primero,
  verificador-LLM corto SOLO cuando la respuesta huele a off-topic. No agrega una
  segunda llamada en cada turno.
- Tono de reencauce: humano y cálido, breve (colombiano), no robótico.

Pasos:
- [x] `ai.py`: `interpret_route_field(question, user_message)` — gemelo de
      `interpret_nc_step`, devuelve `{action: save|clarify, value, reply}`.
- [x] `agent.py`: `_enforce_field_coherence(...)` + `_looks_off_topic_smalltalk`
      (normaliza acentos) + `_COHERENCE_GUARDED_FIELDS`. Solo actúa en
      route_scheduling con cliente identificado, fuera de fases terminales y del
      armado de perfil. Si el modelo ya manejó bien el off-topic (no capturó nada
      nuevo y su reply repregunta el mismo dato), no gasta la llamada extra.
- [x] Insertado tras `_clarify_captured_field`, antes de confirmación/cierre (frena
      antes de crear cualquier request).
- [x] Tests: off-topic se reencauza y NO captura; respuesta válida no gasta llamada
      extra; modelo que ya repreguntó no gasta llamada extra.
- [x] Verificado: py_compile OK; `test_agent_flows` 112 passed; suite 202 passed.

### Resultados
- Campos cubiertos: requesting_doctor, patient_name, species, breed, sex,
  patient_age, owner_name. Quedan fuera exam_type (lo gobierna catálogo/perfil) y
  cliente/dirección/pago/observaciones (tienen manejo dedicado).
- La red de seguridad solo se activa ante señales claras de off-topic (saludo,
  small talk, pregunta social), así no encarece el caso común.

---

## Forma de pago dentro de ruta activa ✅ COMPLETA

Bug detectado durante `validate_flows.py`: si el bot estaba pidiendo la forma de
pago, el modelo podía clasificar "pago en línea" como `accounting` y crear una
solicitud incompleta, o si el usuario decía "pago en línea" antes del turno de
pago podía descarrilar el campo faltante.

Arreglo:
- [x] `agent.py`: `_payment_method_from_text` normaliza `contraentrega` y
      `pago_linea` desde texto del usuario.
- [x] Si la ruta activa está esperando `payment_method`, se fuerza
      `intent=route_scheduling` y se muestra confirmación editable antes de crear
      la orden.
- [x] Si todavía falta otro campo, una forma de pago fuera de turno no cierra ni
      escala: se vuelve a preguntar el campo faltante.
- [x] Tests: pago clasificado erróneamente como contabilidad dentro de ruta y pago
      dicho antes del turno de pago.

### Resultados
- `pytest tests/test_agent_flows.py tests/test_db_identification.py` → 134 passed.
- `python tools/scripts/validate_flows.py` → 6/6 flujos OK con modelo real.

---

## Memoria del cliente + manejo de off-topic ✅ COMPLETA

Objetivo: que el agente recuerde datos estables del cliente a lo largo de la
conversación y los reofrezca con confirmación ("el mismo de siempre"), y que
responda con naturalidad a mensajes fuera de alcance sin abandonar el flujo.

Decisiones de diseño:
- Solo se recuerdan datos ESTABLES del cliente: `pickup_address`,
  `requesting_doctor`, `payment_method`. Los datos del paciente NO se recuerdan
  entre órdenes (riesgo de arrastre). Teléfono fuera (R11).
- Se persiste en `captured_fields._client_memory` (JSON existente, sin tocar
  Supabase). Sobrevive solo porque empieza con `_` (agent.py:2043-2046).
- La confirmación conversacional y el off-topic los maneja el LLM con reglas de
  prompt + memoria inyectada al contexto. NO se construye máquina de estados nueva.

Pasos:
- [x] `agent.py`: constante `_CLIENT_MEMORY_FIELDS`.
- [x] `agent.py` (`_persist_turn`): `_remember_client_fields` vuelca los campos estables a `_client_memory`.
- [x] `agent.py` (`process_turn`): arma `session["_client_memory_hint"]` antes de llamar al modelo.
- [x] `ai.py`: inyecta el hint de memoria en `state_parts`.
- [x] `prompt.py`: R21 (reofrecer dato estable recordado + confirmar) y R22 (off-topic: declinar breve + retomar flujo).
- [x] Verificar: `py_compile` OK; suite `tests/` 199 passed (2 fallos preexistentes y ajenos: cargan un Excel de otra máquina).
- [x] Prueba local con modelo real: `validate_flows.py` reofrece "el de siempre" como médico solicitante y continúa al paciente.

### Resultados
- Memoria persistente sin tocar Supabase ni el JSON schema (vive en `captured_fields._client_memory`).
- El LLM maneja la confirmación conversacional y el off-topic vía R21/R22 — sin máquina de estados nueva.
- El atajo determinista del otro dev (`_resolve_same_as_previous`, misma sesión) sigue intacto y no colisiona: corto plazo = atajo; largo plazo = LLM con memoria inyectada.
- Verificación final: tests determinísticos de memoria + `validate_flows.py` 6/6 OK con modelo real.

---

## Desplegar análisis por área/muestra (ej. "orina") ✅ COMPLETA

Bug: al pedir "análisis de orina" el bot no despliega opciones y cae en "Para
avanzar necesito el análisis o perfil exacto". Causa: "orina" no es perfil ni
etiqueta diagnóstica; es la categoría "Uroanálisis" / sample "Orina Fresca" de
los análisis individuales (`catalog_tests`), que el bot no consulta al elegir
examen. Las 3 búsquedas (find_catalog_profiles/profile/diagnostic_label) dan vacío.

Solución (elegida: completa, generaliza a todas las áreas):
- [x] `db.find_tests_by_area(query, species)`: matchea la query contra categoría
      o sample de `catalog_tests` y devuelve (área, tests). Resuelve orina vía sample.
      Defensiva (try/except → None,[] si la BD no responde).
- [x] `agent._test_area_suggestion_reply` + `_enforce_test_category_help`: réplica
      de `_enforce_diagnostic_label_help`. Despliega los análisis del área y arranca
      selección (selected_tests=[]), reusando el flujo de perfil personalizado.
      Usa el término del usuario en el mensaje (no la categoría interna).
- [x] Insertado en el pipeline después de `_enforce_catalog_profile_help`.
- [x] Guard "exam_type nuevo" (compara con prev_captured): solo evalúa el área en
      el turno donde se menciona el examen → evita I/O y re-disparos en pasos posteriores.
- [x] Verificado: py_compile + suite 199 passed + simulación end-to-end con "orina".
- [x] Tests agregados: enforcement de área en `agent.py` y matching por `sample` en `db.find_tests_by_area`.

### Resultados
- "quiero un análisis de orina" ahora despliega las 7 opciones de Uroanálisis con precio.
- Regresión detectada y corregida: sin el guard de "exam_type nuevo", el enforcement
  hacía I/O en cada turno y rompía 30 tests (ConnectError). Ver L17.

---

## Perfiles por necesidad diagnóstica (etiquetas) ✅ COMPLETA
Integra el sheet de etiquetas: cuando el cliente pide un perfil por motivo clínico, el sistema sugiere las pruebas y arma un perfil personalizado (con descuento por volumen).
- [x] Datos: `tools/data/diagnostic_labels.json` (31 etiquetas, 66 pruebas; códigos cruzan 100% con `catalog_tests`).
- [x] Migración `012_diagnostic_labels.sql`: tabla `diagnostic_label_tests (label, test_code)`.
- [x] Script `tools/scripts/import_diagnostic_labels.py` (idempotente, lee el JSON).
- [x] `db.py`: `list_diagnostic_labels`, `find_diagnostic_label`, `get_tests_for_label` (defensivas si la tabla no existe aún).
- [x] `agent.py`: `_enforce_diagnostic_label_help` sugiere pruebas y arranca perfil personalizado (`selected_tests=[]`); prioridad a perfiles de catálogo con precio fijo. Etiquetas inyectadas al contexto. Prompt con regla.
- [x] Tests: matching normalizado de etiqueta + sugerencia en el flujo. Suite verde (186).
- ⚠️ Pasos manuales en Supabase: aplicar migración `012` y luego `python tools/scripts/import_diagnostic_labels.py`.

---

## Alineación con spec v4.3 — Plan por fases (pendiente de aprobación)

### Alcance acordado
HACER: #2 (parcial), #3, #6, #8, #9, #10, #12, #13, #14, #15, #16, #17.
OMITIR por ahora: #1 (WhatsApp), #4 (consulta resultados), #5 (notificaciones), #7 (correo), #11 (foto/OCR).

### Decisiones tomadas
- Descuentos (#15): estructura de tramos parametrizable en `config.py`, valores vacíos → sigue 0.
- N° de orden (#16): reinicia por año → `A3-2026-001`.
- Pago en línea (#6): registra la orden + deriva a contabilidad ("te contactan en X min").
- Cliente final (#2): se detecta y se BLOQUEA la sesión; el agente deja de responder.

---

### FASE 1 — Ajustes de captura (bajo riesgo) ✅ COMPLETA
Archivos: `prompt.py`, `agent.py`, `schema.py`, `db.py`
- [x] #8 Quitar teléfono: eliminado `clinic_phone` del schema, de las tuplas de campos, del prompt, de los fallbacks y del resumen. El teléfono de la orden impresa se toma del cliente (`_client_phone` desde BD) vía `_service_order_event_payload`.
- [x] #9 Exámenes al final: orden ahora Médico → Paciente → Especie → Raza → Sexo → Edad → Propietario → Observaciones → **Exámenes** (en `prompt.py` y `_ROUTE_ORDER_FIELDS_BEFORE_PAYMENT`).
- [x] #10 Regla de edad: prompt con ejemplos; `_age_has_unit` + `_missing_route_field` tratan la edad sin unidad como faltante para repreguntar.
- [x] #17 Ortografía forzada: `_normalize_name_fields()`/`_titlecase_value()` aplican Mayúscula inicial a clinic_name, patient_name, species, breed, owner_name, requesting_doctor. No toca exam_type ni observations.
- Resultado: `tests/` verde (86 en test_agent_flows).

### FASE 2 — Menú y confirmación de cierre ✅ COMPLETA
Archivos: `prompt.py`, `agent.py`
- [x] #3 Menú numerado (Etapa 3): el `WELCOME_MESSAGE` ahora ofrece `1 Programar · 2 Resultados · 3 Pagos · 4 Otro` y el prompt mapea la respuesta numérica al intent (1→route, 2→results, 3→accounting, 4→unknown/derivar).
- [x] #12 Confirmación editable: nueva `_enforce_confirmation_step` intercepta el cierre y muestra el resumen "Antes de registrar… ¿Confirmas? (Sí / Corregir)" en `fase_4_confirmacion` sin registrar. Al confirmar, el pipeline cierra (fase_6/fase_7) y crea la request. "Corregir <campo>" se resuelve con short-circuit determinista (`_detect_correction_field`/`_clear_field_for_correction`) que limpia el campo y lo repregunta. Refactor: `_order_summary_lines` (compartido cierre/confirmación), `_finalize_request` y `_persist_turn`.
- Resultado: suite verde (176 pasan). Se reescribieron los tests de cierre al flujo de 2 turnos y se añadieron tests del mecanismo de corrección.

### FASE 3 — Pago en línea ✅ COMPLETA
Archivos: `schema.py`, `prompt.py`, `agent.py`, `dashboard.py`
- [x] #6 `payment_method` enum ahora `["contraentrega", "pago_linea"]` (reemplaza "contado"). `pago_linea` → registra la orden con su N°, `requires_handoff=true`, `handoff_area=contabilidad`, y reply `PAYMENT_ONLINE_HANDOFF_MESSAGE` ("contabilidad te contactará en breve para enviarte el link… la recogida sigue programada"). Ajustados `_enforce_payment_step`, `_apply_handoff_guardrails`, `PAYMENT_METHOD_QUESTION`, prompt PASO 4 y reglas de negocio. Etiquetas legibles (`PAYMENT_METHOD_LABELS`) en el dashboard/print.
- Resultado: suite verde (176 pasan). Nuevo `test_route_with_pago_linea_sets_accounting_handoff_and_creates_request`; tests de pago y dashboard actualizados.

### FASE 4 — Identificación ✅ COMPLETA
Archivos: `agent.py`, `db.py`, `main.py`, `prompt.py`
- [x] #2 Bloqueo de cliente final: al detectar `_is_final_user_text` se marca `captured_fields._blocked` y se persiste. `process_turn` retorna `None` si la sesión está bloqueada; `main.py` (telegram y chatwoot) no envía nada cuando el reply es `None`.
- [x] #13 Sucursales: nuevo `db.find_clients_by_tax_id` devuelve todas las sedes con ese NIT. Si hay >1 → se listan con `_client_match_options` y `_client_match_options_reply` detecta sedes del mismo cliente ("¿Desde cuál sede solicitas?"). Selección por número. Corregido el descarte de opciones para no perder las sedes cuando el NIT viene preservado.
- [x] #14 Cliente nuevo: regla vigente del chatbot = escalar inmediatamente a operaciones/recepción sin capturar datos en chat. El alta y la revisión pendiente se gestionan desde la plataforma/dashboard, no desde Telegram. Las sesiones legacy que ya estaban en Flujo B se siguen atendiendo para no dejarlas colgadas.
- Resultado: suite verde (181 pasan en ese momento). Tests de identificación migrados a `find_clients_by_tax_id`; el comportamiento vigente queda documentado en `tasks/errores-soluciones.md`.

### FASE 5 — Negocio / datos ✅ COMPLETA
Archivos: `config.py`, `rules.py`, `prompt.py`, nueva migración `011`
- [x] #15 Descuentos parametrizables: `DISCOUNT_TIERS: list[tuple[int, float]] = []` en `config.py`; `calculate_discount` aplica el porcentaje del mayor tramo alcanzado. Vacío → 0 (sin cambios de comportamiento hasta tener la tabla real).
- [x] #16 N° orden anual: migración `011_order_number_yearly.sql` con `order_number_counters` + función `next_order_number()` que genera `A3-<año>-<seq 3 díg>` reiniciando por año (zona America/Bogota) y cambia el DEFAULT de la columna. `create_request` ya lee el valor generado (sin cambio de código, defensivo). R17 del prompt actualizada al formato `A3-2026-001`.
- ⚠️ La migración `011` debe aplicarse manualmente en el SQL Editor de Supabase.
- Resultado: suite verde (183 pasan). Nuevos tests de `calculate_discount` (tramos vacíos y configurados).

### Verificación
- Correr `tests/` tras cada fase y actualizar los tests afectados (test_agent_flows, test_db_identification).
- Demostrar cada fase con un flujo de ejemplo antes de marcar completa.

---

## Número de orden legible (A3-00042) — Plan, pendiente de aprobación

### Objetivo
Al cerrar una orden de servicio, generar un número legible y secuencial
(`A3-00042`), guardarlo asociado al pedido en `requests`, mostrarlo al cliente
en el cierre y poder dárselo si lo pide por chat. El AI NUNCA inventa el número.

### Decisiones
- Formato: `A3-00042` (prefijo + secuencial continuo, 5 dígitos, sin año).
- Consulta por chat: devuelve la ÚLTIMA orden del cliente identificado.
- Migración DDL: la aplica el usuario en el SQL Editor de Supabase (no hay
  `SUPABASE_ACCESS_TOKEN` en `.env`).

### Diseño
1. **`db/migrations/010_order_number.sql`** (aplicar en Supabase):
   - `CREATE SEQUENCE request_order_seq`
   - `ALTER TABLE requests ADD COLUMN order_number text UNIQUE DEFAULT
     ('A3-' || lpad(nextval(...),5,'0'))` → cada INSERT genera el número solo.
2. **`app/services/db.py`**:
   - `create_request` devuelve `{request_id, order_number}` (lee el campo que la
     BD generó por DEFAULT). Defensivo: si la columna no existe → `order_number=None`.
   - `get_last_order_for_client(client_id)` → última request con su número.
3. **`app/agent.py`**:
   - Crear la request ANTES de armar el reply de cierre, capturar `order_number`
     y añadir "Número de orden: A3-00042" al mensaje (defensivo si es None).
   - Heurística `_is_order_number_query()` + short-circuit: si el cliente
     identificado pregunta su número, responder con el real de la BD (sin AI).
4. **`app/prompt.py`**: regla R17 — nunca inventar números de orden.
5. **Tests**: cierre incluye el número; consulta devuelve el número; la heurística
   no se dispara con "crear otra orden".

### Compatibilidad
- El cierre de órdenes es defensivo: si la migración aún no se aplicó, el insert
  no cambia y simplemente no se muestra número (no rompe producción).

### Items
- [x] Migración `010_order_number.sql`
- [x] `db.py`: create_request devuelve número + get_last_order_for_client + list_requests trae order_number (select defensivo `*`)
- [x] `agent.py`: número en cierre + consulta por chat (`_is_order_number_query` short-circuit)
- [x] `prompt.py`: R17
- [x] `dashboard.py`: order_number en service_order_rows, sample lanes y operation center
- [x] templates: dashboard.html (ficha) + service_order_print.html (título y cuerpo)
- [x] Tests + verificación: 176 passed (5 nuevos)

### Resultado (2026-06-01)
Número de orden `A3-00042` implementado punta a punta. El cliente lo recibe al
cerrar la orden y puede pedirlo por chat ("¿cuál es el número de mi orden?"); el
dashboard lo muestra en la ficha, la vista de impresión y el seguimiento de
muestras. Defensivo: si la migración no está aplicada, no rompe (no muestra número).
Sin fallos del agente en esa verificación.

**PENDIENTE DEL USUARIO:** aplicar `db/migrations/010_order_number.sql` en el SQL
Editor de Supabase (no hay SUPABASE_ACCESS_TOKEN para aplicarla por script).

---

## Mensaje "déjame revisar los registros" antes del lookup de cliente — En curso

### Objetivo
Cuando el usuario da NIT o nombre de veterinaria y el bot va a buscarlo en la BD,
mandar primero un mensaje intermedio ("Permíteme un momentico mientras reviso
nuestros registros 🔍") con indicador de "escribiendo…" y pausa de ~1.5s, antes de
decir si está registrado o no.

### Diseño
- `process_turn` recibe callback opcional `on_progress(msg)` (default None) → no
  rompe firma ni tests existentes.
- El agente llama `on_progress(...)` UNA sola vez, justo antes de tocar la BD para
  la primera búsqueda de cliente por NIT/nombre.
- El webhook (main.py) implementa `on_progress`: manda el mensaje, activa "escribiendo…"
  y espera ~1.5s. Respeta separación de capas (agent no importa telegram/chatwoot).
- El mensaje de progreso es efímero: NO se persiste en conversation_messages.

### Items
- [x] `app/services/telegram.py`: `send_typing(chat_id)` → sendChatAction typing
- [x] `app/services/chatwoot.py`: `send_typing(conversation_id)` → toggle_typing_status on
- [x] `app/agent.py`: constante + param `on_progress` + llamada antes del lookup
- [x] `app/main.py`: `on_progress` en ambos webhooks
- [x] Verificar: 171 passed (2 tests nuevos del callback) + Flask reiniciado y /health OK

### Resultado (2026-06-01)
Implementado con callback `on_progress`. El agente avisa "Permíteme un momentico
mientras reviso nuestros registros 🔍", activa "escribiendo…" y espera 1.5s antes
de confirmar si el cliente está registrado. Tests: 171 passed.

---

## Agente Conversacional — Completado

### Core (Bloques 1–4)
- [x] `schema.py` → 10 campos, intents en inglés, 8 fases nombradas, message_mode, pending_intents, confidence
- [x] `prompt.py` → system prompt limpio, sin JSON embebido
- [x] `rules.py` → INTENT_TO_SERVICE_AREA + TERMINAL_PHASES
- [x] `db.py` → get_or_create_session, update_session, create_request alineados con modelo real
- [x] `agent.py` → pending_intents entre turnos, transición a fase terminal
- [x] `ai.py` → recibe pending_intents, filtra campos internos

### Tests obligatorios — 11/11 ✓
- [x] Test 1: cliente con motorizado asignado → solicitud `assigned`
- [x] Test 2: cliente sin motorizado → `error_pending_assignment` + evento en `request_events`
- [x] Test 3: cliente nuevo → `fase_7_escalado` inmediato, sin recolectar datos
- [x] Test 4: solicitud post-17:30 → `scheduled_pickup_date` = siguiente día hábil
- [x] Test 5: múltiples intenciones en un mensaje → ambas procesadas en orden correcto
- [x] Test 6: usuario repite sin dar dato → agente ofrece opciones en vez de preguntar de nuevo
- [x] Test 7: usuario cancela solicitud en curso → cancelación confirmada, flujo limpio
- [x] Test 8: conversación interrumpida y retomada → sin saludo, continúa donde estaba
- [x] Test 9: gestión de pagos → derivación inmediata a contabilidad
- [x] Test 10: alta de cliente nuevo → derivación inmediata a operaciones
- [x] Test 11: toda solicitud de ruta → priority siempre "normal" en BD

### Modificaciones V2.1 (llamadas con cliente)
- [x] Preguntas conversacionales, una por turno (no formulario)
- [x] Búsqueda progresiva de cliente: NIT → nombre → escalada
- [x] Forma de pago: contado vs contraentrega (PASO 4 del flujo)
- [x] Recolección conversacional: exam_type → patient_name → species (patient_age/owner_name opcionales)
- [x] "Crear tu perfil": selected_tests, catálogo individual, cálculo de subtotal/total
- [x] Chat permanece abierto: solo cierra con despedida explícita del usuario
- [x] Notificación del motorizado al cerrar orden (`agent.py` → append a reply)
- [x] Múltiples órdenes en misma sesión: reset de campos de orden al retomar desde fase terminal

---

## Agente Conversacional — Pendiente

### Tests nuevos (V2.1)
- [x] Múltiples órdenes en misma sesión: segunda orden con cliente ya identificado
- [x] "Crear tu perfil": seleccionar análisis individuales, ver subtotal calculado
- [x] Notificación de motorizado: mensaje incluido en cierre de orden

---

## Plataforma Interna — Pendiente (NO es el agente conversacional)

Estas funciones se implementarán en la plataforma de gestión, no en el chatbot.

- [ ] **Descuentos por cantidad**: `calculate_discount()` en `rules.py` es placeholder (retorna 0). Las reglas de descuento las define el cliente y se configuran desde la plataforma. La BD las persiste; el agente solo las lee.
- [ ] **Asignación por zonas geográficas**: hoy el agente asigna por `client_courier_assignment` (tabla por cliente). La asignación por zona requiere la tabla de zonas que define el cliente; se gestiona desde la plataforma.
- [ ] **Integración ANARVET**: consulta de estado de análisis. La plataforma expone el estado; el agente lo consumirá vía endpoint interno cuando esté disponible.
- [ ] **Gestión de zonas y motoristas**: calendario de repartidores, asignación manual de override, edición de zonas.
- [ ] **Dashboard y reportes**: órdenes por día, por motorista, por zona, perfiles más solicitados.
- [ ] **Gestión de clientes**: alta manual, edición de datos, vinculación a zona.
- [ ] **Gestión de portafolio**: cargar nuevo catálogo, editar precios, definir perfiles predefinidos.

### Información pendiente del cliente (bloquea algunas de las anteriores)
- [ ] Números de teléfono para escalar contabilidad/pagos y PQRs
- [ ] Definición de zonas geográficas (número, descripción, motorista asignado)
- [ ] Tabla de descuentos por cantidad de parámetros
- [ ] Estructura de perfiles predefinidos en el catálogo
- [ ] API ANARVET: endpoint, autenticación, datos expuestos
- [ ] **PRÓXIMA REUNIÓN — Mascolab (PCR)**: cada ítem tiene DOS precios (Punto Final,
      el menor, y Tiempo Real, el mayor) y el catálogo admite uno solo. ¿Cuál cotiza el
      bot, o el médico elige la técnica en el chat? Sin esta respuesta las págs. 19-27
      del PDF no se cargan a la base (decisión 2026-08-21). De paso confirmar las 2
      erratas del PDF (código 2407 duplicado y 2061 duplicado). Detalle completo y
      tabla con ambos precios: `docs/catalogo-mascolab-pendiente.md`

---

## Resultados

**2026-04-27** — Bloques 1-4 completados.
**2026-04-30** — Tests obligatorios validados: 11/11 completados.
**2026-05-01** — Flujo de búsqueda progresiva + forma de pago cerrados para V2.1.
**2026-05-03** — Separación plataforma vs. agente documentada. Notificación de motorizado y múltiples órdenes en sesión implementadas en `agent.py`.
**2026-05-11** — Tests V2.1 pendientes cubiertos y suite validada: 64/64.
**2026-05-11** — Alta manual de clientes en dashboard afinada: validación de formulario, motorizado sugerido y contexto de motorizados cubiertos por tests. Suite validada: 68/68.
**2026-05-15** — Zonas territoriales A3 estructuradas: `data/barrios_zonas_a3.csv`, `app/territory.py`, migración `006_territorial_zones.sql` y scripts de carga. Supabase actual: 8 motorizados verificados y 282 asignaciones cliente→motorizado cargadas. Pendiente aplicar migración con credencial admin SQL para subir 1649 barrios.
**2026-05-15** — Alta manual de cliente ahora sugiere motorizado automaticamente por barrio/localidad/zona, con override manual del operador. Endpoint `GET /api/dashboard/courier-suggestion` y guardado de `courier_suggestion` en revisión. Suite validada: 83/83.
**2026-05-15** — Autocompletado de barrios agregado en alta manual: `GET /api/dashboard/neighborhood-search`, autollenado de localidad/zona y sugerencia de motorizado. Suite validada: 84/84.
**2026-06-13** — Allegra queda fuera de alcance por ahora: eliminados scripts/tests activos que dependían de Excel externo. `pytest` completo queda verde (214 passed). Auditoría Supabase read-only: core/catálogo/órdenes/etiquetas OK; tablas territoriales de migración `006` aún no están en Supabase (warning no bloqueante para el bot principal).
**2026-05-15** — Flujo de migracion territorial cerrado: script `apply_supabase_migration.py` para aplicar DDL con `SUPABASE_ACCESS_TOKEN`, seed territorial idempotente y runbook actualizado. Service role key no permite crear tablas.
**2026-05-15** — Proyecto autosuficiente con `.env` local protegido por `.gitignore`; seeds corren sin rutas antiguas. Operacion territorial funcional con fallback interno hasta que existan tablas territoriales en Supabase.
**2026-05-15** — Centro Operativo Diario agregado en `/operacion`: KPIs de rutas, aprobaciones, muestras abiertas, alertas, rutas por gestionar y clientes nuevos. Suite validada: 85/85.
**2026-05-15** — Agenda por motorizado agregada dentro de `/operacion`, agrupando rutas activas por mensajero y columna `Sin asignar`. Suite validada: 86/86.
**2026-05-24** — Orden de servicio conversacional alineada al PDF oficial: datos completos antes de pago/cierre, persistencia en `request_events.event_payload.service_order`, vista Supabase `service_orders` preparada y PDF guardado en `docs/forms/orden-de-servicio-2025.pdf`. Suite validada: 131/131.
**2026-05-24** — Plataforma muestra ordenes de servicio del agente en `/operacion` y `/muestras`, con ficha visual tipo formulario y tarjetas derivadas en proceso de muestras. Suite validada: 133/133.
**2026-05-24** — Agregada vista imprimible de orden de servicio en `/ordenes-servicio/<request_id>/imprimir`, accesible desde las fichas como `Imprimir PDF` para imprimir o guardar desde el navegador. Suite validada: 134/134.
**2026-05-24** — Flujo multiorden ajustado: al cerrar una orden el agente pregunta si necesita otra para otro paciente/animal; respuesta afirmativa inicia nueva orden sin reidentificar cliente y respuesta negativa cierra la conversacion. Suite validada: 137/137.

**2026-06-13** — Memoria entre órdenes mejorada + captura de varios análisis sin bucle. (1) Al crear una orden de seguimiento el agente reusa los datos estables (médico, dirección, pago) de la orden anterior y los confirma en bloque (`_carry_over_stable_fields` + flag `_stable_confirm_pending`), en vez de repreguntarlos en blanco; el reconocimiento de "el mismo" se amplió y ahora cae a `_client_memory` aunque no haya snapshot (resolución determinística sin AI). (2) Nuevo guardrail `_enforce_multiple_tests_capture`: si el cliente pide varios análisis en un mensaje y cada ítem mapea 1:1 al catálogo, los registra como perfil personalizado sin repreguntar el tipo (evita bucle); si hay ambigüedad, deja el flujo normal. Prompt R24 agregada. Suite validada: 221/221 + 6/6 flujos con modelo real.

**2026-06-13** — Tres mejoras de robustez del agente (ordenado y sin loops): (#1) backstop determinístico `_enforce_custom_profile_close`: el perfil personalizado armado desde cero se cierra y fija `exam_type` cuando el cliente lo pide, sin depender del modelo (evita el bucle "¿agregás otro o cerramos?"). (#6) Eliminado el "Flujo B" muerto de cliente nuevo (`_start_new_client_capture`, `_handle_new_client_capture`, `_save_new_client_pending`, constantes `_nc_*`/`NEW_CLIENT_*`, `ai.interpret_nc_step`): nunca se invocaba y contradecía la regla "el bot nunca registra cliente nuevo"; sesiones viejas con `_nc_capturing` se auto-sanan y escalan por el flujo normal. (#3) Resume determinístico de intenciones: "resultados + recogida" en un mensaje ya no pierde la ruta — entrega el mensaje fijo de resultados y retoma la recogida en el mismo turno (`_enforce_results_message`). Suite: 222/222 + 6/6 flujos con modelo real.

**2026-07-06** — Portal Web implementado (decisión 010): blueprint `/portal` con dos roles vía Supabase Auth (GoTrue, `app_metadata.portal_role` + `client_id`; alta solo por `tools/scripts/create_portal_user.py`). Staff: buscar/subir/publicar/descargar resultados PDF (bucket privado `lab-results`, signed URLs 5 min); compartir = publicar + notificación + aviso Telegram. Cliente: solicitar retiro (reutiliza `db.create_request` intacto: corte 17:30, motorizado determinista, order_number), historial con estados, resultados publicados propios, notificaciones y perfil solo lectura. Aislamiento estricto por `session["portal_client_id"]`. Dashboard y flujo conversacional intactos (main.py solo registra el blueprint). Migración `015_portal_results_notifications.sql` lista — PENDIENTE aplicarla (requiere `SUPABASE_ACCESS_TOKEN` o SQL Editor) y agregar `SUPABASE_ANON_KEY` al `.env`. Suite: 214 passed + 19 tests nuevos del portal (los 4 fallos de `test_dashboard.py` son preexistentes en HEAD).

**2026-07-06 (revisión)** — El usuario definió que el Portal Web es SOLO para clientes veterinarias: el personal ya tiene su plataforma (dashboard). Se eliminó la vista staff del portal (`app/portal/staff.py`, template y tests) y la carga/publicación de resultados se movió al dashboard como blueprint separado `app/dashboard_results.py` (ruta `/resultados`, usa la sesión/login del dashboard existente; `dashboard.py` NO se modificó — solo se agregó el enlace «Resultados» al menú de `dashboard.html` con OK explícito). Login del portal ahora solo acepta cuentas con `portal_role=client`; `create_portal_user.py` simplificado a solo clientes. Decisión 010 actualizada. Suite: 215 passed (los 4 fallos de `test_dashboard.py` son preexistentes).

**2026-07-06 (limpieza CRM)** — Borradas del CRM operativo las pestañas Flujo, Análisis y Aprobaciones (solo visualización read-only las dos primeras). Aprobaciones era la única vía para aprobar/rechazar clientes nuevos (activa cliente + asigna motorizado + auditoría) — antes de borrarla se movieron los botones Aprobar/Rechazar a la tabla de Clientes (nueva columna "Aprobación", visible solo si `row.pending_request_id` existe, mismo endpoint `POST /aprobaciones/decision`). Redirects de `new_client_page` y `approval_decision` ahora apuntan a `/clientes`; el aviso `notice`/`notice_type` se movió a un bloque global (ya no dependía de una pestaña). `_build_client_rows` recibe `pending_request_by_client` construido en `build_dashboard_context` reusando `db.list_pending_client_reviews` (sin doble consulta). Tests actualizados en `test_dashboard.py` (nuevo assert: Aprobar/Rechazar en /clientes + 404 en rutas eliminadas). Suite: 215 passed (los 4 fallos de siempre son preexistentes, no relacionados).

**2026-07-20** — Catálogo de RAZAS del cliente incorporado (323 razas / 14 especies, del Excel "Lista de Especies con Raza"). Antes `breed` era texto libre sin catálogo: lo único que le pasaba era un `capitalize()` por palabra que rompía tildes y camelCase, y nada relacionaba raza con especie. Ahora: tabla nueva `catalog_breeds` (migración `016` + seed `003`, 332 filas / 323 keys únicos, generada por `tools/scripts/build_breeds_seed.py`); `app/breeds.py` la lee UNA vez por proceso (`lru_cache`) y resuelve EXACT/AMBIGUOUS/NONE; `agent._recover_breed_and_species` normaliza la grafía ("pastor aleman" → `Pastor Alemán`) e infiere la especie cuando la raza pertenece a una sola ("Holstein" → Bovino), ahorrando la pregunta. **Las 8 razas ambiguas** (Criollo, Mestizo, Angora, Hampshire, Abisinio, Cruce, Siberiano, Unica) y **las 9 que son palabras de especie** (Conejo, Ave, Gallina, Canario, Cerdo, Cebú, Chinchilla, Degú, Axolote) NUNCA infieren: delegan en `species.py`. Fuzzy más estricto que el de clientes (ratio 0.87 desde 6 letras + margen 0.05) porque el mínimo de 4 de `db.py` confundía `boer`(Caprino) con `boxer`(Canino) @0.889. Nomenclatura: manda el código (Excel `Aviar/Lagomorfo/Cobayo/Hámster/Reptiles` → `Ave/Conejo/Roedor/Reptil`), el mapeo vive solo en el script. Las 5 exóticas (Erizo, Chinchilla, Sugar Glider, Degú, Axolote) se agregaron a `ANIMAL_DOMAIN` como especies propias — seguro para precios porque `catalog.py:199` solo filtra por especie en canino/felino. `flow.py` NO se tocó: una raza desconocida ("tobiano", "no sé") no bloquea nada. Suite: 401 passed + 70 tests nuevos (los 6 fallos de dashboard/portal son preexistentes por red). Flujos con modelo real: 21/26 — los 2 nuevos (Y raza infiere especie, Z raza ambigua sigue preguntando) en verde, y los 5 en rojo (A, F, M2, S, T) fallan idénticos en el baseline sin estos cambios.

**2026-07-20 (contactos, cartera y territorial)** — Los dos Excel restantes NO eran "datos por cargar": una importación previa ya los había ingresado (`clients_a3_professionals` traía 1.828 filas y entre sus `source_sheet` está `Alegra - Terceros`). El valor estaba en el vínculo y la calidad. **(A) Facturación:** se encontró un defecto real — `_client_email` estaba declarado en `state.py:74` y leído en `agent.py:1928`, pero NADIE lo escribía, así que todo contacto creado en Alegra iba SIN correo (y en facturación electrónica el correo es por donde la DIAN entrega la factura). Causa: `clients` no tenía columna de correo. Migración `017_clients_email.sql` (rompe deliberadamente la convención de no tocar `clients` de las decisiones 006/009: `clients_a3_knowledge` se indexa por nombre normalizado y el agente nunca la lee, así que era el único camino al flujo real). `tools/scripts/import_alegra_emails.py` cruza por NIT reusando `db._nit_candidates()` y cargó 218 filas / 197 clientes. Aclaración del usuario: varias sedes con el mismo NIT son la MISMA veterinaria y Alegra crea un contacto por NIT, así que el correo se carga en todas las sedes (antes se descartaban 53 por "ambiguas"). Cableado en `_store_client_context` + `email` agregado a los 3 selects explícitos de cliente. **(E) Territorial:** la migración `006` nunca se había aplicado desde mayo — `territorial_zones`/`territorial_neighborhoods`/`courier_locality_coverage` no existían y `app/territory.py` venía funcionando con el CSV como fallback, por eso nadie lo notó. Aplicada + seed: 8 zonas y 1.649 barrios, cero discrepancias contra el CSV. Además la `005` estaba aplicada A MEDIAS: faltaban `courier_locality_coverage` y 12 columnas de knowledge (entre ellas `electronic_invoicing` y `billing_email`); es idempotente, se aplicó completa. **(C) Calidad:** 241 de 1.083 valores del campo `email` de knowledge no eran correos (`"N/A"` x225, `"vet"`, hasta un nombre de persona); `clean_knowledge_emails.py` rescató 4 que traían el correo entre ruido y vació 237 → 846 válidos, 0 basura. Y se arregló un bug preexistente: `email` no estaba en `allowed_profile_fields` (`dashboard.py:1841`), así que el input existía y el endpoint devolvía 400 — el campo era imposible de corregir a mano. **(B) Cartera:** decisión del usuario — solo agregar y enriquecer, NUNCA dar de baja (la ausencia en una planilla no prueba nada y el match por nombre es débil). El matcher difuso (`db._name_match_score`, el mismo que usa el agente) subió los reconocidos de 397 a 443 sobre 664. De las 221 realmente nuevas: 4 con NIT → `clients` (is_active=False) + cola de aprobación; 217 solo con nombre → ficha en knowledge. Más 314 fichas para clínicas que ya eran clientes pero no tenían fila en knowledge (sin esa ficha no se les pueden cargar médicos: FK). **Clientes activos 654 antes y después.** **(D) Médicos:** `clients_a3_professionals` estaba muerta — `affiliation_rows` se pasaba al contexto como `[]` y NINGÚN template lo consumía (variable vestigial, eliminada). Nueva `db.list_client_professionals()`, agrupación por `clinic_key` en `_build_client_rows` y columna "Medicos" desplegable en la tabla de clientes, incluida en el buscador. Cargados 872 pares → 2.700 médicos. Suite: 411 passed + 11 tests nuevos (los 6 fallos de dashboard/portal son preexistentes por red, verificado con `git stash`). **El flujo conversacional no se tocó**: `flow.py`, `breeds.py`, `prompt.py`, `schema.py`, `detectors/` y `enforcers/` sin cambios; en `agent.py` solo 4 líneas en `_store_client_context`.

**2026-07-20 (auditoría de integridad)** — A pedido del usuario se verificó que las cargas no duplicaran ni pisaran datos previos. Nuevo `tools/scripts/audit_data_integrity.py` (SOLO LECTURA, sale con código 1 si hay problemas): distingue lo legítimo (varias sedes con el mismo NIT, una clínica con muchos médicos, un médico en varias clínicas) de lo que no (mismo nombre repetido, mismo NIT + mismo nombre, médico repetido en la misma clínica, huérfanos, correos/NIT inválidos). **Resultado en clientes y fichas: limpio** — 0 nombres repetidos, 0 teléfonos repetidos, 20 NITs multi-sede todos distinguibles por nombre, 197/197 correos válidos en `clients`, 850/850 en knowledge, `clinic_key` sin duplicados, 0 médicos huérfanos, 0 altas pendientes activas. **Bug encontrado y corregido en la carga de médicos:** `import_doctors.py` comparaba contra el `professional_key` guardado, pero las importaciones viejas lo escribieron con espacios y a veces con el número de tarjeta pegado ("jesus antonio correa orozco 4173 0") mientras el script usaba `_normalize_lookup_key` (guiones bajos) — el chequeo de existencia nunca los encontraba y **se crearon 24 filas duplicadas**. Se corrigió el script para comparar por NOMBRE normalizado y se borraron las 24 filas redundantes (2.700 → 2.676); re-corrido queda idempotente (910 ya cargados, 0 a insertar) y la auditoría confirma 0 duplicados atribuibles a esta carga. **Hallazgos PREEXISTENTES (no de esta carga, sin resolver):** (1) 488 pares clínica-médico duplicados, 414 de ellos por una doble carga histórica de la misma planilla (`Clientes` + `Copia de Clientes`) — son 537 filas redundantes que podrían borrarse sin perder ningún médico; (2) 13 clientes sin NIT, creados en marzo/mayo/junio, entre ellos `Dra Helen Dayana Villalobos Bonilla` que tiene **su propio nombre en el campo `tax_id`** (la misma ficha que tenía el nombre en el campo `email`); (3) 1 médico sin nombre, de la hoja `Clientes`.

**2026-07-20 (deduplicación de médicos preexistentes)** — Con OK del usuario se limpiaron las filas redundantes históricas de `clients_a3_professionals` (originadas en dobles cargas de las mismas planillas: `Clientes` + `Copia de Clientes` explicaban 414 de 488 casos). Nuevo `tools/scripts/dedupe_professionals.py` con `--dry-run` por defecto. Antes de borrar se detectó que las copias NO son idénticas: 7 pares tenían el número de tarjeta en una fila y no en la otra, y 23 tenían el nombre escrito distinto (con y sin tildes). Regla de conservación: se queda la fila (1) que tiene tarjeta, (2) con la grafía más completa —tildes—, (3) la más antigua por `synced_at`. Dos invariantes se verifican simuladas antes de escribir y reales después, y el script aborta si alguna falla: **el conjunto de pares (clínica, médico) debe ser idéntico** y **ninguna tarjeta puede perderse**. Resultado: 532 filas borradas (2.676 → 2.144), pares intactos 2.138 → 2.138, tarjetas 874 → 874. Pares duplicados: 488 → 2. **Los 2 restantes NO se tocaron a propósito**: tienen tarjetas en conflicto real (`adryvete` / Adriana Marcela Higuera: 43562 vs 43652, dígitos transpuestos; `animal consult` / Lizeth Paola Garzon: 333354 vs 33354) — elegir una sería inventar un dato, requieren decisión humana. **Pendientes preexistentes que siguen abiertos:** 13 clientes sin NIT (uno, `Dra Helen Dayana Villalobos Bonilla`, tiene su propio nombre en el campo `tax_id`), 1 médico sin nombre de la hoja `Clientes`, y los 2 conflictos de tarjeta.

**2026-07-20 (verificación integral + fix del límite de 500 clientes)** — Antes de commitear se verificó cada superficie contra el entorno real: **agente** 21-22/26 flujos con modelo real (idéntico al baseline; los rojos A/F/M2/S/T son los preexistentes documentados); **dashboard** `/`, `/clientes`, `/operacion`, `/muestras`, `/resultados`, `/facturacion` todos 200, con la columna nueva de médicos renderizando; **portal** las 6 rutas reales (`/portal/`, `/mis/solicitudes`, `/mis/solicitudes/nueva`, `/mis/resultados`, `/mis/notificaciones`, `/mis/perfil`) 200 en `PORTAL_DEMO_MODE` — OJO: el login real de clientes NO se probó porque falta `SUPABASE_ANON_KEY` en `.env`; **Alegra** conectado y autenticado (GET /contacts y GET /invoices OK, 4 contactos y 3 facturas todas en `draft`, guardrail respetado, no se creó ni modificó nada). **Bug preexistente encontrado y corregido:** `db.list_clients_with_assignment` se llamaba con `limit=500` sobre 804 clientes, así que el dashboard no mostraba a los 304 que caían después de la "L" por orden alfabético — y con ellos quedaban invisibles 2 de las 4 altas pendientes, que recepción no podía aprobar. La función ahora pagina de a 1000 (tope por request de Supabase) con `limit` como cota, y los 2 call sites de `dashboard.py` usan el default. Verificado end-to-end: 804 clientes distintos alcanzables por el paginador (15 por página, 54 páginas), los 4 botones Aprobar presentes, 279 celdas con médicos y 388 correos renderizados; `/clientes` tarda 5,4s y la query 1,07s. Dos tests nuevos: uno de que las 804 filas se construyen, otro que la query pide varias tandas cuando hay más de 1000 filas. Suite: 413 passed (los 6 fallos de dashboard/portal siguen siendo preexistentes por red).

**2026-07-20 (QA adversarial de razas/especies — 2 bugs cazados y resueltos)** — Se corrió un QA de estrés contra el MODELO REAL con el catálogo REAL de razas: `validate_flows.py` ahora carga las 332 filas de `catalog_breeds` desde Supabase (`_load_real_breeds`, con fallback a una muestra mínima si no hay red) en vez del mock de 6 razas, porque los casos que importan —las 8 ambiguas, las que chocan con palabras de especie, el par boer/boxer— solo existen en el catálogo completo. Se agregaron 6 flujos adversariales (QA1-QA6). **El catálogo aguantó todo lo que se le tiró:** QA2 "conejo" respondido a la pregunta de raza → `Pelusa (Conejo, Holland Lop, Hembra, 1 año)`; QA5 typo "doverman" → `Rocky (Canino, Doberman, Macho, 4 años)`; QA6 paciente completo en un mensaje → `Rocky (Canino, Pastor Alemán, Macho, 4 años)`; QA4 especie declarada Felino + raza bovina Holstein → `Michi (Felino, Holstein, Hembra, 3 años)`, es decir NO pisó la especie que dio el cliente. **Dos bugs preexistentes cazados y resueltos con OK del usuario:** ERR-074 ("no sé la raza" trababa la orden en bucle infinito — el más frecuente, afecta mestizos y rescatados) y ERR-075 (paciente llamado "Toro" nunca se capturaba). Ambos son la misma falla estructural: un campo obligatorio que el modelo decide no llenar y que `_enforce_first_missing_after_progress` re-pide sin fin, sin salida de emergencia. Detalle que costó el primer intento del ERR-074: `_detect_which_field_is_being_asked` hace match por substring y evalúa "especie" ANTES que "raza", así que un cierre como "anoto Axolote como especie. ¿Cuál es la raza del paciente?" resolvía a `species` y el guard no disparaba; se cambió a `_reply_asks_for_route_field(..., "breed")`, que exige la frase completa. Nuevo `tests/test_unknown_field_answers.py` (24 tests). Suite: 437 passed. **Queda abierto** el residual de QA1 (tres correcciones de raza encadenadas), que es la clase ya documentada en `docs/estado-agente-qa.md` — corrección con el valor nuevo en el mismo mensaje, pendiente de la reorganización de `process_turn`.

**2026-07-21 (QA real del usuario: 3 hallazgos)** — (1) **Bug propio, grave y repetido**: `list_client_professionals` usaba `.limit(5000)` sin paginar y Supabase corta cada request en 1000 → devolvía 1000 de 1554 filas EN SILENCIO, así que los médicos del último tramo no se encontraban nunca. El usuario lo cazó con "Paola Andrea Celis" (era `Paola Andrea Cardenas Celis`, de Animals Box, que sí es cliente activo y cuyo score de match era 1.4 — todo daba positivo pero la función devolvía []). Es EXACTAMENTE el mismo error de `limit=500` sobre 804 clientes que se había arreglado horas antes en la misma sesión; se repitió al escribir la función nueva. Se corrigió con paginación de a 1000 en `list_client_professionals` (1000→1554) y en `list_a3_knowledge_index` (1000→1427, al dashboard le faltaban 427 fichas sin ningún error visible). Test de regresión parametrizado que falla si alguna vuelve a truncar. (2) **ERR-074 ampliado**: el guard de "no sé la raza" no reconocía negar que TENGA raza ("Ni tiene raza", "no tiene raza", "ninguna", "sin determinar") — en el QA real funcionó por suerte porque el modelo capturó `breed='Sin Raza'` solo. Se ampliaron los fraseos, verificando que NO se coman razas reales (`mestizo`, `criollo`, `angora`, `boer`, `holstein` siguen guardándose como raza). (3) **R29 nueva en el prompt (con OK del usuario)**: al confirmar un dato normalizado el bot nombra el valor CANÓNICO, no la palabra del cliente. El usuario dijo "es una cabra" y el bot respondía "anoto Cabra como especie" aunque internamente guardaba `species='Caprino'` correctamente — el dato estaba bien pero no había forma de verificarlo en el momento. Verificado con MODELO REAL: ahora responde "Perfecto, anoto Caprino como especie y Hembra como sexo". Nuevo flujo E2E QA7. Suite: 446 passed. Flujos de raza: 8/9 (el único rojo, QA1 con tres correcciones encadenadas, es la clase ya documentada en `docs/estado-agente-qa.md`).

**2026-07-21 (ERR-076 de raíz: la regla general, no el caso puntual)** — El usuario objetó que el primer arreglo era puntual ("la idea era una solución general aplicada a la lógica, no a la palabra puntual"). Tenía razón y se comprobó: el mismo bug existía en el camino de ÁREA. Medido: `"un análisis de orina, sodio y potasio"` → tras el pedido mixto `selected_tests=['1405','1404']`, tras elegir del menú `['1601']` — sodio y potasio borrados. Causa de fondo: `_capture_test_menu_selection` (agent.py:549) hacía SIEMPRE `fields["selected_tests"] = [t["code"] for t in selected]`, o sea reemplazo incondicional. **Regla general implementada:** elegir de un menú REEMPLAZA si el menú fue una elección desde cero, pero AGREGA si el menú se abrió como residuo de un pedido mixto. La señal es DE DÓNDE VINO el menú (`_mixed_request_text`), no qué palabra se pidió — vale para áreas, categorías de perfiles y cualquier menú futuro, sin nada codificado sobre "prequirúrgico" ni "orina". Verificado en ambas direcciones: mixto `['1405','1404'] → ['1405','1404','1601']` (agrega); desde cero `['9999'] → ['1601']` (reemplaza). También se cazó un bug del propio fix (riesgo R3 del plan): al reaplicar el pedido original tras elegir el perfil se RE-ENCOLABA el término ya resuelto y el guard de cierre trababa la orden pidiendo algo ya elegido. **Nuevo flujo QA9** que mide SOLO el pedido mixto: QA8 arranca con una frase real enredada ("es una cabra que se llama a Luisa") que el modelo a veces no descompone, y cuando falla el flujo ni llega al turno de análisis — medía dos cosas a la vez y oscilaba. QA9: 3/3 corridas OK. Suite: 458 passed.

---

## 2026-08-24 — Checkpoint modelo real del refactor (harness reparado)

**Diagnóstico del 9/35:** la corrida del checkpoint (Etapas 0-3) salió 9/35 pero NO por el
refactor: `validate_flows.py` quedó pre-pedidos (decisión 011). `create_request` mockeado
sin `pedido_id` → TypeError en el cierre de casi todos los guiones; las funciones de
pedidos no mockeadas golpeaban Supabase real (uuid inválido — verificado: no escribió nada,
tabla `pedidos` limpia). Las transcripciones muestran el flujo conversacional impecable.

- [x] `create_request` acepta `pedido_id` y guarda **deepcopy** (la referencia viva se
      vaciaba con `_reset_order_fields` tras el cierre → falso negativo en QA8/QA9)
- [x] Pedidos in-memory en `_PATCHES`: create/get_open/get/close/mark_invoiced/
      profiles/requests/stale (estado en `_state["pedidos"]`)
- [x] Smoke QA9: 1/1 OK — commit `1349225`
- [x] Corrida completa 35 guiones: **22/35 OK**
- [x] Contraste de los 13 fallidos sobre el tag `punto-guardado-agente-2026-08-21`
      (worktree + harness reparado): el BASE da 3/13 OK con **10 fallos idénticos**
      (A, B, F, G, M, M2, T-bucle, U, QA1 → preexistentes, no regresión)
- [x] **Única regresión real: guion X** — la señal `correction` sin red secuestraba
      "quiero agregarle un analisis de orina al perfil" en el handler 2a, borraba
      exam_type y se comía turnos (0 órdenes). Fix commit `ddb4cb2` (+ test); re-validado
      con modelo real: el flujo endereza (menú de área, agregado 1601, resumen con
      Agregados) y los issues restantes son los MISMOS del BASE (deuda ERR-050 parcial)
- [x] V, QA2, QA4: repros mecánicos idénticos en ambos árboles → flakiness del modelo
      sobre debilidades compartidas, no regresión
- Anotados (compartidos con el BASE, no tocar sin OK): (1) "sí, confirmo" ambiguo tras
  la oferta del pedido cae al vacío (QA2/QA4); (2) la frontera multiorden dispara con
  "necesito un perfil renal para un paciente" sin orden previa (G); (3) el handoff
  anti-bucle en preventa crea una solicitud (T); (4) los checks del guion A siguen
  desfasados del contrato de pedidos (el cierre ya ocurre en el turno del pago)

**Veredicto del checkpoint:** el refactor de comprensión (Etapas 0-3) NO empeoró el
agente — mismos fallos que el BASE + 1 regresión cazada y corregida. Suite: 875 passed.


---

## 2026-08-24 — Etapa 4a del refactor de comprensión (catálogo y laterales)

- [x] Carriles 14 (info pre-identificación), 15 (precio), 16 (lateral operativa),
      17 (muestrario), 21 (recomendación) y 22 (etiqueta diagnóstica) movidos JUNTOS
      (ERR-072) a un handler post-modelo ANTES de la frontera de orden — misma
      precedencia que pre-LLM; gates con entry_intent. Commit `16463bd`.
- [x] `PRE_LLM_RETURNS_BASELINE` 24 → **13** — meta del plan (≤14) CUMPLIDA.
      `known_dead` ya estaba vacío desde la Etapa 3. Suite: **879 passed**.
- [x] 4 tests de mecánica nuevos (`test_etapa4_laterales_catalogo.py`); harness con
      `client_id` parametrizable.
- **Decisión 4b (registrada):** los carriles restantes (nº de orden, cliente final,
  opciones 2/4/reconsiderar del menú de bienvenida, "dije/dicho" con lista en
  pantalla) deciden por ESTADO + dato exacto — el criterio del propio plan los deja
  pre-LLM, como los menús 18/19. Argumentado en la nota del baseline.
- [ ] **Checkpoint con modelo real al cierre de Etapa 4** (validate_flows 35 guiones,
      ~$0.4-1.4) — SOLO con OK explícito del usuario (regla de tokens).
- [ ] Prueba en vivo del usuario por Telegram (reiniciar Flask antes: el proceso de
      fondo corre código pre-refactor).


---

## 2026-08-24 — Tanda pre-lanzamiento: cerrar los fallos restantes del checkpoint (OK del usuario)

Pedido: ajustar todos los errores que quedaron para lanzar al público; check final con
modelo real al terminar (autorizado).

- [x] 1. "sí, confirmo" ambiguo tras la oferta del pedido cae al vacío (QA2/QA4/A/F/U):
      con `_pedido_offer_pending` + afirmación pelada → re-pregunta determinística
      (¿otra orden o cerramos? forma de pago)
- [x] 2. M/M2: corrección post-cierre ("corrige el paciente: ahora se llama Rocky")
      responde "¿Qué análisis o perfil desean?" y la corrección se pierde
- [x] 3. G: la frontera multiorden dispara "¡Con gusto cargamos otra!" con "necesito un
      perfil renal para un paciente" SIN orden previa cargada
- [x] 4. T: el handoff anti-bucle en preventa crea una solicitud sin cliente identificado
- [x] 5. B: tras derivar cliente nuevo, respuestas duplicadas y silencio sin `_blocked`
- [x] 6. U: perfil elegido del menú por categoría queda sin código/precio real
- [x] 7. QA1: bucle de correcciones encadenadas de raza (residual documentado)
- [x] 8. F: revisar check "pago en línea no derivó a contabilidad"
- [x] 9. Checks del guion A al contrato de pedidos (harness, no producto)
- [x] **Check final: 35/35 flujos OK con modelo real** (corrida completa 33/35 +
      O y X en verde tras los últimos fixes; récord — el baseline histórico era
      18-20/24). Rondas en commits `38d7ef1`, `2391b8f`, `f952a66` y el fix de O.
      Ronda 2: escalera del re-ask (2ª afirmación → pago), silencio de cliente
      nuevo blindado ('sí' pelado no reabre), categoría por mención de perfil (W),
      corrección post-cierre robusta contra re-emisiones del historial (M2),
      re-preguntas de dirección (V), identificación (T) y comprensión (O) que
      alternan fraseo — nunca la misma plantilla dos veces seguidas.
- Resueltos en commits `38d7ef1` (1-2) y `2391b8f` (3-9). Suite 891 passed.
  Detalle: ítem 1 = _pedido_offer_pending sobrevive al reset B12 + re-pregunta
  determinística (3a y enforcer); ítem 2 = update_request_order_fields (UPDATE columnas
  + evento 'corrected') con flujo corregir→confirmar→aplicar; ítem 5 = era el CHECK
  (el silencio reversible ERR-088 funciona — repro mecánico con silencio en 3/3);
  ítems 8-9 y parte del 5 eran checks pre-pedidos, actualizados al contrato vigente.


---

## 2026-08-24 — Repro del test en vivo contra el código nuevo (pedido del usuario)

- [x] Conversación real del 21/08 recuperada de la BD y reproducida (5 pasadas)
- [x] Los 4 fallos del test original: RESUELTOS en la repro (bucle de la oferta,
      952+1903 juntos, heredado no secuestra, 1903 existe con precio)
- [x] 3 bugs de dinero nuevos cazados y corregidos (ERR-146)
- [x] Resultado final: 3/3 órdenes registradas (Joy con 952 + 1903, $90.000 íntegros
      + agregado), pedido listo para el pago
- [ ] Prueba en vivo del usuario por Telegram (reiniciar Flask antes)

---

## 2026-08-25 — Integración Anarvet Fase 1: espejo de solo lectura (decisión 013)

Credenciales entregadas por Anarvet (PostgreSQL, usuario restringido a
fn_reporte_examenes). Alcance aprobado: conexión + espejo en Supabase + sync manual
+ mapeo de clientes. El flujo conversacional del chat NO se tocó.

- [x] Config `ANARVET_*` con flag (default off) + `.env.example` + psycopg 3.2.9
- [x] `app/services/anarvet.py` — conexión read-only con timeouts (patrón alegra.py)
- [x] `tools/scripts/anarvet_smoke.py` — corrido contra el servidor real: tipos
      confirmados (todas las fechas `date`), ~3.900 analitos/día, SIN TLS
- [x] Migración 023 aplicada: `anarvet_results` + `anarvet_client_map` (RLS on)
- [x] `app/anarvet_sync.py` — sync con dedupe sha1 + lotes de 500; verificado con
      datos reales: 7.694 filas de 2 días, re-sync idempotente (0 duplicados)
- [x] Endpoints dashboard: sync / listar mapeo / asignar a mano + botón en Resultados
- [x] Matching por nombre (`anarvet_map_clients.py`): 84/103 auto (82%), 15 ambiguos
      y 4 sin match quedaron pending para asignación manual
- [x] Health check `anarvet` no crítico (ping real 1.3s; disabled con flag off)
- [x] Tests: `tests/test_anarvet_sync.py` (14) — suite completa 911 passed
- [x] Docs: decisión 013, deploy skill/runbook, CLAUDE.md/AGENTS.md
- [ ] Deploy a Render con flag OFF → encender y probar sync desde Render (riesgo IP)
- [ ] Revisar 2 mapeos auto sospechosos: cod 828 ('...San Francisco' → 'Centro
      Medico Veterinario') y cod 882 ('Danimal Planet Sede Roma' → 'Danimal Planet')
- [ ] Pedir TLS a Anarvet (hoy el tráfico va en claro)

Resultado: espejo operativo end-to-end en local. Fase 2 (consulta de resultados por
chat + PDF propio) queda para su propio plan con OK explícito.


---

## 2026-08-25 — Catálogo completo: cobertura y resolución por nombre (pedido del usuario)

Pedido tras la llamada 9: ordenar bien el catálogo, que no falte ningún producto y que
todo se detecte tanto por código como por nombre.

- [x] Tabla canónica del PDF "A3 - Catálogo 2025" (págs. 3-18) transcrita y versionada
      en `tools/scripts/audit_catalogo_pdf.py`
- [x] Cruce contra seeds: **316/316 códigos, precios idénticos** — sin faltantes
- [x] Cruce contra Supabase vivo (solo lectura): 183 tests + 133 perfiles, todo OK
- [x] Resolubilidad fila por fila (código + nombre + fraseo con muletillas): 4 huecos
      encontrados y corregidos (romanos XI/XII; muletillas 'me haces') — ERR-147
- [x] Verificado el caso de la llamada 9: 'citología' ofrece el 1903 del convenio
- [x] Invariante permanente: `test_cobertura_catalogo_seed.py` (317 casos, sin red)
- [x] Suite **1238 passed**
- [ ] **Mascolab** (págs. 19-27, 60 ítems): bloqueado por A3 — doble precio Punto Final /
      Tiempo Real, más 2 erratas de código (2407, 2061). Ver `docs/catalogo-mascolab-pendiente.md`
- [ ] **Anotado, requiere OK:** con `exam_type` fijado y sin oferta activa el modelo no
      recibe el catálogo (`agent.py:3371-3410`). Tocarlo roza la regla "perfil cerrado →
      avanzar a paciente" del flujo aprobado
- [x] **Segunda vuelta — cómo pide el veterinario** (ERR-147b): siglas del propio nombre
      (BUN, LDH, PIF, TVT, 4DX), jerga del gremio (hemograma, parvo, toxo, ionograma),
      'materia fecal' ya no agrega Tripsina, y el convenio no gana callado sobre la
      prueba propia de A3. Suite 1245 passed
- [ ] **Migración 025 pendiente de OK**: restaura "o Moquillo Canino" en los nombres del
      2004 y 2017 (el PDF lo trae, el seed lo recortó). Solo texto; sin precios ni códigos


---

## 2026-08-25 — Pendientes de la llamada 9 (OK del usuario)

- [x] **Fecha de toma de muestra en el chat** (ERR-148): posición 9, entre propietario y
      análisis; no bloquea; PDF corregido; contrato B4 re-aprobado. Suite 1255
- [x] **Repositorio publicado**: 117 commits a origin/fix/agente-robustez-multiorden
      (el remoto estaba en el 8 de junio). Nota: el repo se movió a Zidong-LLC — la URL
      del remote sigue apuntando a Zidong-IA y GitHub redirige
- [x] **Sección "Nueva orden" en el dashboard** (ERR-149): /solicitudes/nueva con menú
      y botón propios; resolve_catalog_selection movida a app/orders.py (una sola regla de
      dinero para portal y dashboard); verificada contra la base real sin escribir. Suite 1261
- [x] **Migración 026 APLICADA** (2026-08-25, status 201): la vista `service_orders` expone
      `sample_taken_date`. Las órdenes viejas devuelven NULL — nunca se preguntó
- [x] **Migración 025 APLICADA** (2026-08-25, status 201): el 2004 y el 2017 recuperaron el
      "o Moquillo Canino" del PDF. Verificado en vivo: 'moquillo' ya ofrece el de A3
      ($45.000) junto al del convenio ($124.000) en vez de cobrar el caro en silencio
- [x] **Remoto corregido** a https://github.com/Zidong-LLC/A3-V2.git


---

## 2026-08-25 — Anarvet Fase 2 (en curso)

Conexión revisada antes de empezar: ping 1.31s, 11.546 analitos en 3 días, credenciales OK.

- [x] **1/4 · Informe propio descargable** (ERR-150): plantilla A4 con identidad A3, nombres
      de examen legibles, observaciones fuera de la tabla, edad calculada y firma del
      validador real. Botón en el detalle y en el listado. Suite 1270
- [x] **2/4 · Publicar el resultado al portal** (ERR-155): PDF en el servidor con
      Playwright, reusando el publicar+notificar existente. Verificado end-to-end con un
      informe real de 93 analitos
- [x] **3/4 · Pantalla de mapeo de clientes** (ERR-151): 80 emparejados solos, informes
      con dueño de 58% a 87%. Quedan 20 para decisión humana, 8 de ellos por clientes
      DUPLICADOS en la base de A3
- [x] **4/4 · Sync incremental + endpoint para cron** (ERR-154): arranca donde quedó el
      espejo, no en 7 días ciegos. Verificado real: 11.665 analitos sin errores
- [ ] **A pedirle a Anarvet**: unidades y valores de referencia por analito, y el nombre
      largo del examen — sin eso el informe no es clínicamente completo. Además: función de
      ESTADO (hoy solo devuelve analitos ya validados), TLS y whitelist de IPs de Render


---

## 2026-08-25 — Anarvet Fase 2 COMPLETA

Los cuatro frentes cerrados (ERR-150 a ERR-155). Suite **1317 passed**.

- [ ] **Encender en producción**: cambiar el runtime de Render a Docker, desplegar con
      `PDF_ENABLED=false`, verificar `/health` y recién ahí encenderlo
- [ ] **Programar el cron** que llame a `POST /api/platform/anarvet/sync`
- [ ] **Resolver los 20 mapeos** que quedan en la pantalla nueva (8 son duplicados que A3
      debería unificar en su base)
- [ ] **A pedirle a Anarvet**: unidades y valores de referencia por analito (sin eso el
      informe no es clínicamente completo), por qué Albúmina y Proteínas nunca llevan
      validación, TLS y whitelist de IPs de Render
- [ ] **A decidir con A3**: desde qué fecha quieren ver resultados en el portal — el espejo
      hoy cubre una semana y traer el historial es repetir el sync por tramos

---

## Retema a la identidad A3 — plataforma y portal (2026-08-27) — EN CURSO

Plan aprobado: `~/.claude/plans/okey-mira-podriamos-adaptar-linear-tulip.md`. Pedido del
usuario: que la interfaz deje el oscuro monocromo y adopte la estética de las plantillas de
Nuxt con los colores de `https://a3laboratorio.co/`. Solo capa de presentación: ni lógica
Python, ni rutas, ni el flujo conversacional.

Identidad verificada en el sitio del cliente: marca `#7a0d20` (vinotinto del logo, y color
primario de su tema Divi), tipografías Nunito Sans / Open Sans, logo `A3` blanco sobre
círculo vinotinto. Decisiones del usuario: vinotinto de acento sobre neutros (no barra
lateral vinotinta), tema claro único, Nunito Sans, y maqueta aprobada antes de tocar código.

- [x] **Fase 1 — Maqueta de referencia**: `mockups/v1-nuxt.html` retemado a la identidad A3
      (portal de clientes) y `mockups/v4-dashboard-a3.html` nuevo (dashboard interno con
      kpi-card, filter-bar, cols-btn, approval-notice, service-order-sheet). Ambas usan los
      nombres de clase REALES del proyecto, así sirven de referencia 1:1 al retemar app.css.
      Publicadas como Artifacts. **Pendiente: visto bueno del usuario.**
- [x] **Fase 2 — Tokens**: `:root` de os-kit.css a paleta clara con los nombres `--os-space-*`
      intactos; acento `#7a0d20`; tokens nuevos `--os-space-hover/field/inset/tint/on-accent`
- [x] **Fase 3 — Barrido de hardcodes**: los 36 `rgba(255,255,255,…)` de app.css clasificados
      por rol (campo / hover / superficie tonal / marca) + 4 de dashboard.css + 3 de
      portal.css; sombras negras aligeradas; halo del spotlight a vinotinto; orbes apagados
      (`.os-shell-ambient{display:none}`), el markup queda intacto
- [x] **Fase 4 — Forma**: radios 14→10 / 10→6, `.card-head` y `.filter-bar` con tono propio,
      `.crm-main` al gris del lienzo, sidebar blanca, `th` con fondo y corte, `.menu-link.active`
      en tinte + texto vinotinto. **Estados corregidos**: había inventado nombres
      (`status-programada`…); los reales de `REQUEST_STATUS_LABELS` son received/assigned/
      on_route/picked_up/in_lab/processed/sent/cancelled/error_pending_assignment — los 9
      cubiertos y los 4 que tenían texto claro sobre tinte oscuro, corregidos
- [ ] **Fase 5 — Tipografía**: se mantiene Public Sans (decisión del usuario 2026-08-27: la
      estética de Nuxt queda intacta, solo cambia la paleta). Nada que tocar.
- [x] **Verificación**: 16 pantallas recorridas con Playwright sobre Flask local (11 del CRM
      + 5 del portal), todas responden; contraste medido con getComputedStyle: todos los
      textos ≥4.5:1 (el más bajo, `.hello-label`, 4.79:1); `rgba(255,255,255` en cero en los
      4 CSS; suite **1327 passed, 4 skipped, 1 xfailed**; las vistas de impresión llevan
      `<style>` propio y no dependen del tema
- [ ] **Pendiente ajeno al retema**: `/solicitudes/nueva` paso 3 tiene los rótulos «Análisis
      sueltos» y «Observaciones» encimados y el `select multiple` desbordado. **Verificado que
      ya ocurría con el tema oscuro** (captura comparativa), no es regresión. Requiere OK del
      usuario por tocar una plantilla del flujo de carga manual

---

## Paso a datos reales: Alegra del cliente, cartera, FE y Mascolab (2026-08-27) — EN CURSO

Plan aprobado: `~/.claude/plans/okey-mira-podriamos-adaptar-linear-tulip.md`. Cierre de la
etapa de pruebas: credenciales reales de Alegra, limpieza de lo transaccional, cartera en
portal y admin, factura electrónica vs Consumidor Final, PDF desde la ficha del cliente y
convenio Mascolab.

- [x] **Fase 0 — Respaldo y limpieza**: `tools/scripts/backup_transaccional.py` (81 filas a
      `data/backups/transaccional-20260827-103300/`) y `limpiar_transaccional.py --confirmar`.
      Borradas 8 tablas transaccionales + numeración reiniciada. **Intactos**: 992 clientes,
      183+133 catálogo, 332 razas, 8 motorizados, 320 asignaciones, 44 perfiles, 27.102
      Anarvet. Hallazgo: `requests.pedido_id` → `pedidos` obliga a borrar requests ANTES que
      pedidos (el orden inicial fallaba por FK)
- [x] **Fase 1 — Alegra real (solo borradores)**: `.env` → cuenta del cliente,
      `ALEGRA_COUNTRY=colombia`, `ALEGRA_PRODUCTION=false`. Verificado en solo lectura:
      empresa «A3 LABORATORIO CLINICO VETERINARIO SAS», NIT 900296338, Colombia, Responsable
      de IVA; el catálogo y los contactos YA estaban cargados en su cuenta; 660 facturas
      (126 open / 534 closed). Guardrail y CLAUDE.md reescritos: cuenta real, jamás DIAN
- [x] **Fase 2 — Factura electrónica vs Consumidor Final**: migración 028
      (`clients.electronic_invoice` + `invoice_note`); `import_factura_electronica.py` marcó
      **39 clientes** desde el Excel (los 29 «NO» del Excel, varios con sedes que comparten
      NIT). `billing.invoice_target` decide destino y nota; `alegra.create_invoice` acepta
      `anotation`. **Hallazgo**: ya existía `clients_a3_knowledge.electronic_invoicing` con
      UI y filtro pero **vacía en las 1427 fichas** — se reusó esa UI apuntándola a la
      columna real de `clients` en vez de crear un campo duplicado. 5 tests nuevos
- [x] **Fase 3 — Cartera**: migración 029 (`balance`, `total_paid` en `invoices_cache`);
      `db.list_cartera/cartera_totales/cartera_por_cliente`; vista en Facturación (KPIs +
      cartera por cliente con mora) y **nueva página del portal** `/portal/mis/cuenta`
      (`app/portal/client_cartera.py`). Datos reales: **$103.9M facturado, $80.2M cobrado,
      $20.9M por cobrar, 49 clientes con saldo**. Filtro `money` registrado en Jinja
- [x] **Fase 4 — PDF desde la ficha del cliente**: `_resolve_client` acepta `client_id`
      explícito (el NIT no sirve: hay sedes que lo comparten, ERR-157); enlace «Subir PDF»
      en cada fila de Clientes y precarga del destino. Probado de punta a punta: se subió,
      publicó, notificó y se limpió el rastro (incluido el bucket)
- [x] **Fase 5 — Mascolab**: `build_mascolab_migration.py` cruza el Excel con los precios de
      `docs/catalogo-mascolab-pendiente.md` → migración 030 con **122 entradas** (30 perfiles
      + 92 análisis): código base = Punto Final, `-1` = Tiempo Real, con la técnica en el
      nombre para poder cotizarlas por separado. El 2461 entró con la tarifa general
      ($157.000/$224.000) por decisión del usuario. Catálogo: 275 análisis + 163 perfiles
- [ ] **Pendiente de OK del usuario**: probar el camino de ESCRITURA en Alegra (crear un
      borrador real de punta a punta). La regla dura exige avisar antes: cada borrador queda
      en la cuenta del contador de A3
- [x] **Auditoría del catálogo nuevo** (`A3 - Catalogo 2025 (3) (4).pdf`): script nuevo
      `tools/scripts/audit_catalogo_pdf_vs_base.py` (lee el PDF y compara contra la BASE
      viva, no contra los seeds como el `audit_catalogo_pdf.py` existente).
      **Resultado: 311 códigos leídos, CERO precios distintos y CERO códigos del PDF que
      falten en la base.** Los 5 que el parser no pudo leer (1601, 1606, 2063, 2216, 2217)
      se verificaron a mano contra el PDF: también coinciden. **El catálogo nuevo no cambia
      ningún precio.**
      Aprendizajes del parseo, que costaron dos versiones del script: el PDF mezcla dos
      formatos de precio (`85.000$` y `$ 85.000`); las tablas de análisis solo se leen bien
      con `extraction_mode="layout"` y las de perfiles solo con la extracción normal (en
      layout salen desarmadas); y emparejar código→precio «por cercanía» produce disparates
      —la primera versión leyó el código 2301 como un precio de $2.301—, así que se lee
      estrictamente por línea y lo que no se puede leer se reporta en vez de adivinarse

---

## Portal del cliente fuera del modo demostración (2026-08-27) — COMPLETADO

Pedido: que el portal deje de ser demo y cada veterinaria entre con **nombre de la clínica +
NIT** y vea solo lo suyo. **Hallazgo: ya estaba construido y probado** (login real en
`app/portal/auth.py` desde el 2026-08-18, con 10 tests). El modo demo lo tapaba con un `if`.

- [x] `PORTAL_DEMO_MODE=false`. El código de demo queda, apagado (decisión del usuario)
- [x] Hueco que dejaba la demo: `session.portal_email` («demo@a3test.com») se borra en el
      login real, así que el menú lateral y «Correo de acceso» del perfil quedaban **vacíos**.
      Ahora la sesión guarda `portal_clinic_name`; el menú muestra la sede y el perfil, el
      correo real de `clients` + cómo se accede
- [x] `tools/scripts/export_clientes_sin_nit.py` → `data/clientes-sin-nit-20260827.csv` con
      los **161 activos sin NIT** (19% de 842) que no pueden entrar. Es el mismo dato que
      falta para facturarles
- [x] Verificación e2e contra clientes reales: sin sesión redirige al login; login correcto;
      nombre ajeno al NIT rechazado; NIT inexistente con el mismo mensaje; **NIT con dos sedes
      ofrece elegir y re-valida**; logout corta el acceso. **Aislamiento comprobado contra la
      base**: «Ama Tu Mascota» ve 6 facturas y 4 pendientes, «Zoomascotas Veraguas» 19 y 8
- [x] Suite **1332 passed**; decisión 010 actualizada
- Nota: durante las pruebas el **rate limit se disparó solo** (10 intentos/5 min por IP) y
      bloqueó mi propia batería. Funcionó como debía; se reinició Flask para limpiarlo
- [x] **PDF para A3** con las 161 (`tools/scripts/pdf_clientes_sin_nit.py` →
      `data/veterinarias-sin-nit.pdf`, 6 páginas). Al armarlo apareció el porqué: **154 de las
      161 entraron el 22/07 desde «Clientes y Doctores A3.xlsx»**, que solo traía nombre y
      médico — de ahí que no tengan NIT, ni teléfono real (son de relleno, 5700000xxxxx) ni
      dirección. El PDF cruza ese Excel para devolver el médico de cada una (157 de 161) y
      ordena por prioridad: primero las 8 con actividad real (informes en Anarvet, motorizado
      o dirección), que son las que hoy operan sin poder entrar al portal
- [x] **Herramienta para futuras listas de A3** (pedido del usuario, 27/08):
      `snapshot_clientes.py` (foto del padrón) + `conciliar_clientes.py` (compara una lista
      nueva contra la base: nuevos / datos que completa / ausentes) +
      `docs/runbooks/actualizar-padron-clientes.md`. Lee .xlsx y .csv y reconoce las columnas
      por alias; cruza por NIT y, si no hay, por nombre con `client_name_matches` — el mismo
      criterio del agente y del portal. **No escribe en la base**: deja 3 CSV para decidir.
      Probada con dos listas reales: la de Alegra (cubre 32%) y la de Clientes y Doctores
      (74%). Aviso incorporado: **si la lista cubre <60% del padrón, los «ausentes» NO son
      bajas** — sin eso, la de Alegra sugería dar de baja a 570 clientes activos.
      Hallazgo útil: la lista de Alegra aporta el NIT de «Club Animals» Marruecos y Venecia,
      dos de los 161 que hoy no pueden entrar al portal

---

## Ficha de la veterinaria en la plataforma (2026-08-27) — COMPLETADO

Pedido del usuario: poder **buscar y seleccionar la veterinaria** y ver su resumen —informes
subidos, solicitudes y qué falta cobrar— en un solo lugar. Nace de los 5 problemas detectados
en la pantalla de Resultados.

- [x] **Buscador de veterinaria** en Resultados: escribe nombre o NIT y abre la ficha.
      `db.search_clients_for_dashboard` (una consulta con `or_`, activos primero) +
      `GET /clientes/buscar` (JSON) + autocompletar sin dependencias
- [x] **Ficha del cliente** `GET /clientes/<id>` en **blueprint nuevo**
      `app/dashboard_client.py` (patrón de dashboard_results/anarvet: no agranda dashboard.py).
      Muestra KPIs, datos, subida con el destino ya resuelto, informes, solicitudes y estado
      de cuenta. Reusa `portal_db.list_client_requests/list_lab_results` y el `db.list_cartera`
      de hoy
- [x] **Deshacer, que era el problema más caro**: `POST /resultados/<id>/dejar-de-compartir`
      y `POST /resultados/<id>/eliminar`. Antes no había marcha atrás para un informe
      compartido con la veterinaria equivocada
- [x] **Compartir viene marcado** en la ficha: el caso normal deja de requerir acordarse
- [x] Las acciones **vuelven a donde estaba el usuario** (helper `_volver`)
- [x] 8 tests nuevos. Suite **1340 passed**

**Dos bugs que aparecieron al verificar, no antes:**
1. Al **dejar de compartir**, el aviso le quedaba al cliente apuntando a un informe que ya no
   podía abrir. Ahora `unpublish_lab_result` borra también la notificación.
2. `storage.delete_result_pdf` **nunca se había creado**: el `try/except` de `delete_result`
   se tragaba el `AttributeError` y **el archivo quedaba huérfano en el bucket** mientras la
   fila sí se borraba. Lo destapó un test, no la prueba manual — que había dado «OK».
   Se limpiaron 3 archivos huérfanos.

Pendiente menor de los 5 originales: **la carga sigue siendo de a un archivo**.

---

## Decisiones de alcance del 2026-08-28 (llamada con el usuario)

Recorte y confirmación de alcance sobre el balance del 25/08. Detalle y motivo en
`Auditoria Alcance/13-decisiones-alcance-2026-08-28.md`.

- [x] **Mascolab (migración 030): ya está aplicada en Supabase** — verificado contra la base
      viva, no contra el archivo: 30 perfiles + 92 análisis con categoría `Mascolab - Punto
      Final` / `Mascolab - Tiempo Real`, los 122 códigos de la migración presentes, cero
      faltantes. Catálogo total: 163 perfiles + 275 análisis. **El frente de catálogo y
      precios queda cerrado.**
- [x] **FUERA DE ALCANCE (decisión del usuario)**: adjuntos y fotos en el chat (el agente es
      de texto y no se contrató otra cosa); inventario en Alegra (Alegra ya descuenta las
      unidades al facturar, no hay nada que construir); pasarela de pago (cancelada, el pago
      se deriva a una persona); unidades y valores de referencia por analito de Anarvet (el
      documento lo carga el cliente, nosotros mostramos la información como llega hoy);
      historial anterior a la conexión con Anarvet (el espejo arranca donde nos conectamos).
- [x] **Roles: solo dos** — personal interno de A3 (todos con el usuario administrador) y
      cliente final en el portal. **El motorizado no se loguea a nada.** Elimina la tabla de
      usuarios y el rol de mensajero del pendiente.
- [x] **Consulta de resultados por chat — HECHA** (ERR-159, OK del usuario 28/08). El agente
      busca los resultados publicados del cliente por paciente o número de orden y manda el
      PDF por Telegram o Chatwoot. Piezas nuevas: `multipart.py`, `send_document` en los dos
      canales, `results_lookup.py`, `results_delivery.py`. Bloque B15 del contrato reescrito.
      16 tests nuevos, suite 1356. **Falta probarlo con un chat real de Telegram**
- [x] **Validación del médico veterinario: FUERA DE ALCANCE** (decisión del usuario 28/08).
      El agente sigue anotando el nombre que le den sin comprobar que esté registrado
- [x] **Los 17 mapeos de Anarvet: en manos de A3** (decisión del usuario 28/08). No se escribe
      nada en la base hasta que A3 conteste `docs/anarvet-consulta-clientes.html`. 88 informes
      quedan sin mostrarse mientras tanto
- [x] **Calendario de mensajeros: ENTRA COMPLETO** (decisión del usuario 28/08), con
      reasignación y reprogramación de recogidas desde la plataforma
- [x] **Resultados por chat: el agente manda el PDF por el chat** (decisión del usuario 28/08),
      no un enlace al portal. Obliga a agregar envío de documentos en Telegram y Chatwoot
- [ ] **Bloquear el cambio de cliente maestro**: se prueba antes de decidir, no se cierra hoy

---

## Tres pendientes de plataforma (2026-08-28) — COMPLETADOS

Detalle en `tasks/errores-soluciones.md` (ERR-160). Decisiones del usuario tomadas antes de
escribir: una fila por archivo, agenda semana por mensajero, y las tres cargas por CSV.

- [x] **Varios PDF de una vez** en la ficha del cliente y en Resultados: una fila por archivo
      con paciente, orden y análisis, precargados desde el nombre del archivo. Que uno falle
      no cancela los demás. 3 tests
- [x] **Agenda de recogidas** `/agenda`: fila por motorizado, columna por día, reasignar y
      reprogramar desde cada tarjeta. Reusa `/api/dashboard/request-operation` (validación y
      auditoría ya existentes). 10 tests
- [x] **Cargas por CSV** `/cargas`: precios, clientes y portafolio, siempre con vista previa
      antes de escribir y revalidación contra la base al confirmar. 18 tests
- [x] Suite **1387 passed**. Verificado en el navegador contra datos reales, con el rastro
      borrado en cada prueba

---

## Publicación del código y migraciones (2026-08-28) — COMPLETADO

- [x] **Migraciones 023 a 030: ya estaban aplicadas** en la base real. Verificado en solo
      lectura, una por una: tablas del espejo de Anarvet, vistas `anarvet_informes` y
      `service_orders` con fecha de toma, `clients.electronic_invoice`, `invoices_cache.balance`,
      los nombres del PDF y los 92 análisis de Mascolab. **Hay un solo proyecto de Supabase**
      (confirmado por el usuario): el de local es el mismo que usará Render
- [x] **Código publicado** (OK explícito del usuario). La rama de trabajo ya se venía
      publicando y solo le faltaban 3 commits; lo que estaba parado en el 8 de junio era
      `master`, que avanzó sin conflictos hasta el trabajo de hoy. `origin/master` quedó en
      `944e53f`, a cero de diferencia con local
- [ ] **Falta el despliegue**: Render todavía no corre este código. Runbook en
      `docs/runbooks/deploy.md` (runtime Docker, variables, primer arranque con el PDF apagado)

---

## Búsqueda de clientes arreglada (2026-08-28) — COMPLETADO

Reporte del usuario: buscar «animal pet» no encontraba al cliente entre los 992. Detalle y
causa raíz en `tasks/errores-soluciones.md` (ERR-161).

- [x] `app/client_filters.py`: búsqueda por todas las palabras en cualquier orden, sin tildes,
      sobre los mismos campos que muestra la fila; más los cuatro filtros
- [x] Se filtra ANTES de paginar (`_render_dashboard`), no en el navegador sobre 15 filas
- [x] La barra pasó a formulario GET; la paginación conserva búsqueda y filtros; el contador
      informa el total encontrado
- [x] Sugerencias mientras se escribe, reusando `GET /clientes/buscar`; las inactivas van
      marcadas (decisión del usuario)
- [x] `db.search_clients_for_dashboard`: espacios repetidos y palabras en otro orden
- [x] 17 tests nuevos. Suite **1420 passed**. Verificado en el navegador contra los 992 reales
- [ ] **Pendiente aparte**: la pantalla de Clientes tarda ~7 s porque el contexto arma todo el
      dashboard en cada request. Es previo a este cambio

---

## Vista de ejemplo: se usó para revisar el diseño y se retiró (2026-08-28)

Pedido del usuario: ver cómo quedaban las pantallas con movimiento y, una vez revisadas,
**sacar todos los datos falsos de la plataforma**.

- [x] Se revisaron con datos de ejemplo: Solicitudes, Pedidos (con órdenes de varios perfiles y
      hasta siete análisis, el peor caso) y la Agenda de motorizados (14 recogidas repartidas
      entre los 8 motorizados reales, con dos sin asignar)
- [x] **Retirado todo**: `app/demo_data.py` y sus tests, el `?demo=1` de Solicitudes, Pedidos y
      Agenda, y también el **modo demo de Muestras que existía desde antes**
      (`_demo_sample_process_lanes`, la marca `is_demo` de las tarjetas y su aviso)
- [x] Verificado en el navegador: ninguna de las ocho rutas muestra datos inventados, ni
      siquiera agregando `?demo=1`, que ya no hace nada. Suite **1460 passed**
- **Queda a propósito**: `PORTAL_DEMO_MODE` en el portal del cliente, apagado desde el 27/08 por
  decisión del usuario («el código de demo queda, apagado»). No genera datos falsos: entra al
  portal con un cliente real sin pedir credenciales, y hoy está en `false`

---

## Decisiones del usuario (2026-08-31)

- [x] **Unidades y valores de referencia de Anarvet: DESCARTADO para siempre.** Anarvet no va a
      compartir esa métrica. Por eso los informes NO se generan en nuestra plataforma: el equipo
      de A3 sube a mano el PDF que produce Anarvet (circuito de Resultados, ya funcionando).
      Se retira el pendiente «pedir unidades/valores de referencia a Anarvet».
- [x] **Mascolab doble precio: YA ESTABA RESUELTO** como el usuario lo pidió hoy (decisión
      original del 27/08, migración 030 aplicada): cada prueba PCR está DOS veces en el
      catálogo — «(Punto Final)» y «(Tiempo Real)» — cada una con su precio; el médico elige
      la técnica al pedir. 30 perfiles + 92 análisis verificados en la base.
- [x] **PDF de consulta para A3 generado**: `data/anarvet-consulta-20260831.pdf` — los 17
      códigos de Anarvet sin emparejar (3.658 informes esperando dueño), cada uno con sus
      candidatos para marcar con X. Antes se corrió el automatch: emparejó 22 solos.
- [x] Bajas por lista v3: si un cliente desaparece entre una entrega y la siguiente, es baja
      (criterio del usuario, aplicado a los 2 casos con cero movimiento verificado).

---

## Auditoría total pre-lanzamiento (2026-08-31) — plan aprobado

Cruce de 10 llamadas + 13 docs de alcance + bitácora contra el código real.
Plan completo en la conversación; secuencia acordada con A3 (llamada 9):
ajustes → Anarvet → WhatsApp → lanzamiento → semana de testeo.

- [ ] 1. Verificaciones dudosas: bug 1903 Citología, comando reset, PDF contraentrega, ERR-095
- [ ] 2. Los 3 tapones de WhatsApp (entry_channel, aviso de resultados, firma del webhook)
- [ ] 3. Seguridad: /setup-webhook, DASHBOARD_ADMIN_PASSWORD=admin123, PLATFORM_API_TOKEN
      en Render, rotar SERVICE_ROLE_KEY, revisar SUPABASE_ANON_KEY
- [ ] 4. ERR-099 (decisión del usuario) + estrés multi-orden ERR-117/118 + ERR-113
- [ ] 5. Decisiones con el usuario: aviso al motorizado, alertas por tiempo, descuentos del
      bot, números contabilidad/PQR, panel de cubos
- [ ] 6. Acta a A3 (prometida 2 veces) + 3 capturas a Adriana + enviar PDF de mapeos
- [ ] 7. Deploy Render + webhooks + cron + prueba Telegram real + semana de testeo
- [ ] 8. Documentación al día (CLAUDE.md, README, contrato, bitácora, ADRs)

- [x] **Estilo visual: CERRADO** (2026-08-31). Las capturas se le enviaron a Adriana y A3
      eligió el estilo actual de la plataforma: lo que está hoy ES la versión final visual.
      Se retira el pendiente de la llamada 9 y el «visto bueno de Fase 1» del retema.

- [x] **Rotación de SUPABASE_SERVICE_ROLE_KEY: NO HACE FALTA** (decisión del usuario
      2026-08-31). La clave solo circuló entre el dueño y el otro desarrollador del
      proyecto, ambos autorizados: no hubo exposición a terceros. Se retira el pendiente
      del runbook territorial-zones.

---

## Revisión de terceros de Anarvet aplicada (2026-08-31, "Revision Terceros Laberit.xlsx")

- [x] **15 mapeos aplicados** con la respuesta de A3 (match manual con auditoría) + 2 que el
      automatch ya tenía. De 3.658 informes sin dueño quedan **232**.
- [x] **3 bajas instruidas por A3**: los 2 Zoopecas con NIT 1094246715 (queda la SAS) y
      Veterinaria El Imperio NIT 1012403303 (queda la SAS).
- [x] **Piscis**: mapeado a la persona jurídica (Piscis Veterinaria SAS). A3 preguntó cómo
      manejar el paso de natural a jurídica → respuesta propuesta: el histórico queda en la
      natural, lo nuevo entra a la SAS; si quieren, la natural se desactiva.
- [ ] **Quedan 2 códigos sin respuesta de A3**: 907 Consultorio Veterinario Coral y
      842 Angie Lorena Galvis Ramirez (232 informes). Reclamarlos con el acta.
- [ ] **Anotación para el futuro**: cuando el espejo traiga el código "Centro Medico
      Veterinario Los Andes", corresponde al cliente "CMV Los Andes" (aclarado por A3;
      el automatch no lo va a emparejar solo porque la sigla no matchea).

---

## Portal: igualar el formulario de pedido al de la plataforma (2026-09-08)

Pedido del usuario: "cuando el cliente quiere hacer un pedido de análisis se ve muy
distinto a cómo se ve en la plataforma". Alcance elegido: igualar TODO (pasos numerados,
selector de catálogo buscable y los campos que faltaban). Deploy: solo local, el usuario
decide después si va a Render.

Diagnóstico: el portal usaba `<select multiple size=8>` para 275 análisis y un `<select>`
simple para 163 perfiles (uno solo). El admin ya tenía buscador + casillas + chips y
aceptaba varios perfiles. `resolve_catalog_selection` YA acepta lista de perfiles
(orders.py:802), así que el backend del portal solo tenía que mandarla.

- [x] Backend `app/portal/client_requests.py`: `profile_codes` con getlist, campos
      `breed`/`sex`/`sample_taken_date`, y re-marcar lo elegido cuando el POST falla
- [x] `app/templates/portal/base.html`: bloque `{% block scripts %}` para el JS de la página
- [x] `app/templates/portal/client_new_request.html`: 3 pasos (Paciente → Análisis →
      Retiro y pago) reutilizando `wizard-card`, `catalog-picker` y `new-request.js`
- [x] Verificar en local: GET 200, POST crea la orden con varios perfiles y campos nuevos
- [x] Tests de regresión del portal en verde

### Resultado (2026-09-08)

Hecho y verificado en local. El formulario del portal quedó con los mismos 3 pasos, el
mismo selector buscable y los mismos campos que la carga manual del laboratorio.

- `resolve_catalog_selection` ya aceptaba varios perfiles: el portal solo mandaba uno.
  Verificado con perfiles reales: el 2º viaja en `_extra_profiles` con su precio.
- Se reutilizan `new-request.js` y las clases de `app.css` (`wizard-card`, `catalog-picker`):
  no se escribió CSS ni JS nuevo. El JS ya traía guardas para cuando no hay selector de
  cliente, que es justo el caso del portal.
- Capturas revisadas en 1440px y 390px: en celular queda en una columna con casillas
  tocables (antes era `Ctrl+click`, gesto que no existe en celular).
- Suite completa: 1524 passed, 4 skipped, 1 xfailed. Tests nuevos en
  `tests/test_portal_new_request_form.py` (4).

PENDIENTE de decisión del usuario:
- No se hizo un POST real end-to-end: `db.create_request` avisa al motorizado por Chatwoot
  si el cliente tiene uno asignado (db.py:2341), y sería un mensaje real a una persona.
- Deploy a Render: el usuario revisa local y decide.

---

## Pruebas finales antes de entregar al cliente (2026-10-28) — HECHO (detalle en ERR-187)

Pedido del usuario: estrés + todos los tests que hagan falta antes de la entrega final.
Línea base: suite **1649 passed, 4 skipped, 1 xfailed** (77 s).

Reglas de la corrida (no negociables):
- Nada escribe en Supabase, Alegra, Chatwoot ni Telegram reales. El arnés trae una **red de
  seguridad de red**: bloquea toda escritura a Supabase y toda llamada externa no simulada;
  si algo se escapa, la corrida falla ruidosamente en vez de tocar datos.
- `process_turn` corre un barrido oportunista que **cierra pedidos reales y avisa a clientes
  reales**: en el arnés va neutralizado.
- Nada consume OpenAI sin OK explícito. No se toca ningún paso del flujo conversacional sin
  avisar y esperar OK.

Hallazgo previo: en la base no hay sesiones ni órdenes del bot desde el 20/10 y
`system_events` está vacío → producción todavía no procesó un turno real de punta a punta.

- [x] 0. Línea base de la suite
- [x] 1. Auditorías de solo lectura (en curso): concurrencia/resiliencia y seguridad HTTP
- [x] 2. Tests nuevos permanentes (pytest, mockeados): barrido de rutas sin sesión, IDOR del
      portal, fuzz de webhooks (nunca 500) + lo que salga de las auditorías
- [x] 3. Estrés del bot `tools/scripts/estres_bot.py` (sin tokens): 10/30/60 chats a la vez
      con ráfagas, por el webhook real + debounce + `process_turn` real; IA simulada con
      latencia realista y modo falla. Mide errores, 1 respuesta por ráfaga, aislamiento entre
      chats, hilos vivos, pool de Supabase, alertas disparadas
- [x] 4. Carga web `tools/scripts/estres_web.py`: servidor local con tope de 8 hilos (igual que
      gunicorn en Render), personal + portal recorriendo pantallas en solo lectura; p50/p95 y
      errores por pantalla, y `/health` bajo carga (riesgo de reinicio, ERR-182). Recorrido en
      navegador (Playwright) buscando errores de JavaScript en cada pantalla
- [x] 5. PDFs simultáneos: memoria pico frente a los 2 GB del plan
- [x] 6. Integridad de datos (solo lectura): scripts de auditoría y cobertura existentes
- [x] 7. Producción (con OK): `verificar_produccion.py` + recorrido de pantallas
- [x] 8. (con OK, consume tokens) guiones con el modelo real
- [ ] 9. Reparar lo que falle (bitácora ERR-187+), re-correr todo, informe final

### Resultado (2026-10-28)

- Suite 1649 → **1772 passed**. Guiones con modelo 33/35, multi-orden 17/20 (agosto 11/20).
- Bot: 40 veterinarias a la vez sin una falla ni un cruce entre chats. Web: aguanta ~3
  pedidos/s (≈45-60 personas reales); el cuello es que cada pestaña relee todo.
- 13 arreglos de infraestructura/seguridad sin tocar el flujo (lista en ERR-187).
- [x] **OK pendiente:** aplicar migración 037 (Resultados → Anarvet hoy se corta a los 8 s) — APLICADA + 038
- [x] **OK pendiente:** 6 puntos del flujo/acceso (PDFs por nombre, login del portal,
      confirmo_y_sigo, mensaje doble, guion V/QA8, candado del barrido) — HECHOS
- [ ] **Recomendado:** prueba humana de punta a punta en producción (no hubo tráfico real
      desde el 20/10); refactor para que cada pestaña del dashboard lea solo lo suyo
- [x] Commit + push + deploy (OK del usuario 2026-10-28)

## Arreglos con OK del usuario (2026-10-28, «si, soluciona todas esas cosas»)

Decisiones del usuario: PDFs por chat solo si nombre de la clínica Y NIT concuerdan (si falta
uno, se pide y se valida); la lista de sedes queda como hoy (nombre + dirección); duplicados de
Mascolab NO se tocan (se consultan a A3: la doble versión PF/TR es correcta, lo duplicado es
otro código para la MISMA versión).

- [x] 1. Mensaje del cliente guardado dos veces al cerrar el pedido (agent.py:3188)
- [x] 2. Candado en el barrido de pedidos abandonados (cron + turno → doble aviso)
- [x] 3. "Listo, agrego X" cuando X ya estaba en la orden → decir que ya está incluido
- [x] 4. Migración 037 en producción + verificar tiempos y el refresco desde el sync
- [x] 5. Resultados por chat: exigir nombre + NIT concordantes antes de mandar un PDF (B15)
- [x] 6. Portal: el nombre debe coincidir de verdad (no "veterinaria" + NIT)
- [x] 7. confirmo_y_sigo: "confirmo, y sigo…" + "ya está" duplica la orden anterior
- [x] 8. apurado_typos: "agreagar sodio y potasio" tras el perfil pierde los análisis
- [x] 9. Guion V: cumplir la promesa de mostrar las opciones tras confirmar la dirección
- [x] 10. QA8: acusar el dato que dio fuera de orden en vez de repetir idéntica la pregunta
- [x] 11. Suite + re-verificación con modelo de lo tocado + bitácora + contrato del flujo (1818)

## Revisión pantalla por pantalla con datos reales (2026-10-29, pedido del usuario)

> «Tengo que verlo yo físicamente… el panel tiene que mostrar datos reales, no todo en cero;
> Pedidos y Solicitudes es confuso; la carga masiva tiene plantillas pobres».

- [x] ERR-190 alerta «Cobertura pendiente» con zonas y clientes — pusheado y LIVE (a4e7062)
- [x] Cron de Anarvet: primera corrida OK (15:01 UTC); espejo al día
- [ ] ERR-191 panel en $0: cache de Alegra congelado el 26/08 (1200 facturas; Alegra tiene hasta hoy)
  - [x] sync con `desde` + puesta al día de 13 meses (en curso)
  - [x] métricas sobre 13 meses ordenados + 5 min en memoria (`app/facturas_panel.py`)
  - [x] cron horario refresca 60 días en un hilo; conftest bloquea la sync real en tests
  - [x] Motorizados: cobertura y pendientes cuentan municipios; «N de 861 ubicados»
  - [ ] panel: actividad real del laboratorio (Anarvet) y estados vacíos que nunca se activan
- [ ] 571 clientes sin zona (435 activos; 368 sin motorizado propio → el bot no puede asignarles) — DECIDIR
- [ ] Pedidos vs Solicitudes (misma tabla `requests` con 3 nombres; portal y «Nueva Orden» sin pedido ni factura) — DECIDIR
- [x] Carga masiva: ejemplos en Excel con 20 filas por tipo (clientes, precios, portafolio, motorizados),
      encabezado A3, hoja «Cómo usar», descarga desde la pantalla (`app/imports_ejemplo.py`, 29/10)

## Primera prueba humana por WhatsApp en producción (2026-10-29)

> «Explicó mal el no y quedó como en un bucle raro… todos estos bugs ya no tendrían que
> pasar». Regla nueva: si no se entiende una respuesta corta, el bot repregunta.

- [x] WhatsApp conectado al Chatwoot nuevo (webhook de Meta verificado; «Hola» → bot en 7 s)
- [x] Chat 1 destrabado a mano (pedido a «esperando pago») y chat 3 (selección reconstruida)
- [x] ERR-195: «No» a la oferta → corrección; códigos del modelo sin rótulo; «no más análisis»
      borraba el paquete; `_correction_pending` colgada en la orden nueva — con tests sobre los
      estados REALES de las dos sesiones (24 casos) y suite completa
- [x] Espera antes de contestar 5/20 → 8/30 s (render.yaml; aplicar en Render con el deploy)
- [x] Push + deploy con OK del usuario (6c7383c LIVE 29/10 13:23 Bogotá, blueprint sync); falta la prueba humana con números
- [x] Preguntas cerradas con opciones numeradas (pedido del usuario): agregar otro análisis,
      observación, otra orden/cerrar, forma de pago, datos heredados — mecanismo único
      (`app/opciones_cerradas.py`, 19 tests; 16 asserts de texto exacto pasados a startswith)
- [ ] Inventario de marcas de estado con un solo lugar donde muere cada una (post-lanzamiento)
- [ ] Al derivar, abrir la conversación en Chatwoot (hoy queda en «Pendiente») — esperando OK

## Caída de Supabase 29/10 15:35–16:54 (ERR-196)

- [x] Diagnóstico con la Management API (db/rest UNHEALTHY, Nano, sin incidente general) y reinicio
- [x] Mapeo de cargas (agente): refresco de la matview cada hora, upserts idénticos, Alegra 60 días/h, /sistema
- [x] Fix: Anarvet escribe solo lo que cambió y refresca solo si escribió; Alegra 7 d/h y 60 d/día; /sistema liviano
- [ ] Usuario: subir el cómputo a Micro en Supabase (Project Settings → Compute and Disk)
- [ ] Push + deploy de los fixes (esperando OK)
- [ ] Listas largas de a 100 con «cargar más» (Facturación, Cartera, informes); caché 60 s del contexto del dashboard
- [ ] `/health` de Render sin depender de Supabase (liveness) — hoy amplifica la caída

## Último test por WhatsApp (29/10, 13:25 UTC-3): OK de punta a punta

- [x] Formato de los mensajes largos (listas, líneas en blanco, opciones separadas) y «continuar» en
      vez de «cerrar» (`tests/test_formato_mensajes_whatsapp.py`)
- [ ] «Programar rita» (error de tipeo en la opción del menú) derivó a un asesor: tolerar typos en el menú

## Carga masiva en profundidad (29/10, pedido del usuario: «no detecta bien, templates pobres»)

Diagnóstico con la base real (solo lectura): exportar funcionaba (861/438/9 filas); el cruce de
clientes marcaba 140 filas por las sedes (122 NIT compartidos, 261 clientes); el lector fallaba con
título arriba del encabezado y con datos en la 2.ª hoja; nombre+teléfono se leía como motorizados;
zona y factura electrónica se ignoraban.

- [x] Lectura: fila del encabezado por reconocimiento (títulos/notas arriba) y hoja con más columnas reconocidas
- [x] Sedes: cruce por NIT + nombre; ida y vuelta del padrón real pasa de 140 filas marcadas a 1
- [x] Zona/localidad y factura electrónica (sí/no) en la carga y en la exportación de clientes
- [x] Solo nombre y teléfono en «detectar» → pregunta clientes o motorizados, no adivina
- [x] Plantillas en Excel con desplegables (especie, tipo, sí/no, motorizados reales) y hoja «Cómo usar»; CSV con ?formato=csv
- [x] Exportación del catálogo completo (portafolio) que vuelve a entrar sin cambios
- [x] Pregunta del cliente: lista sin encabezado («1101 | 14000») se reconoce por el contenido; «Vlr»/«precio
      público» son precio; «1101 - Cuadro Hemático» separa el código (`app/imports_contenido.py`, 10 tests)
- [ ] Push + deploy (esperando OK)

## Propuesta de evolución A3 (PDF 2026-09-28, 40 h) — estado al 2026-11-09

Pendientes que dependen de A3 o que se dejaron para más adelante:

- [ ] **Pedirle a A3 un correo para Chatwoot** (pedido del usuario: que no se olvide). Sin eso las invitaciones
      de agentes no llegan y hay que generar los enlaces a mano. Hace falta una cuenta y su contraseña de
      aplicación; se carga en el grupo `chatwoot-config` de Render: `MAILER_SENDER_EMAIL`, `SMTP_ADDRESS`
      (`smtp.gmail.com`), `SMTP_PORT` (587), `SMTP_USERNAME`, `SMTP_PASSWORD`, y se reinician web y worker.
- [ ] Emisión final en Alegra (3 h): la dejó para más adelante el usuario. Choca con la regla de solo borradores.
- [ ] A3 aprueba el texto de privacidad definitivo.
- [ ] A3 asigna motorizado a los municipios en Motorizados → Cobertura (hoy ninguno tiene; Cesar atiende a la mayoría).
- [ ] A3 completa el NIT de los 6 clientes activos que siguen sin él (la lista se saca de Clientes → filtro sin NIT).

Hecho:

- [x] Plantilla de carga masiva · perfiles y permisos · alta de usuarios · acceso desde el sitio A3
- [x] Formulario de orden («Nueva Orden», ERR-149): falta que A3 confirme que era este
- [x] Limpieza de clientes (ERR-188); Mascolab cerrado: son análisis distintos (decisión 014)
- [x] Municipios: Soacha, Chía y Sibaté en cobertura y mapa; el bot y el portal asignan por la misma cascada
- [x] Privacidad en WhatsApp: botones Sí/No, evidencia en `privacy_consents` (migración 040), contrato B0
- [x] Reasignación por clientes elegidos, con búsqueda y solo los que son de ese motorizado
- [x] ERR-197: los códigos con guion cobraban el análisis equivocado
- [ ] Push, migración 040 y deploy (esperando OK); prueba real de los botones por WhatsApp
- [ ] Pruebas integradas y salida (3 h): al final

### Wompi (11 h) — análisis, sin construir todavía

- **Modalidad:** link de pago por API (`POST /v1/payment_links`, `single_use`, `amount_in_cents`, `expires_at`).
  La URL es corta (`checkout.wompi.co/l/<id>`) y sirve para WhatsApp. El link no admite referencia propia: se
  cruza por `payment_link_id`, que llega en el evento, contra el número del pedido guardado de nuestro lado.
- **Webhook:** `POST /webhooks/wompi`, verifica el checksum con el secreto de eventos, responde 200 e ignora
  repetidos; Wompi reintenta a los 30 min, 3 h y 24 h. Estados: PENDING, APPROVED, DECLINED, VOIDED, ERROR.
- **Datos:** tabla nueva de pagos (pedido, link, monto, estado, transacción); estado visible en Pedidos.
- **Flujo:** toca el paso B13. «Pago en línea» genera el link y se lo manda al cliente; si Wompi falla, deriva a
  Contabilidad como hoy. Al aprobarse avisa al cliente y a Contabilidad. El borrador de Alegra sigue siendo borrador.
- **Falta:** llaves de prueba de comercios.wompi.co (`pub_test_`, `prv_test_`, `test_events_`) y dos definiciones:
  cobrar por pedido o por orden, y si se cobra el valor estimado.

### Avance del 09/11 (tarde)

- [x] Clientes sin NIT revisados en plataforma, Anarvet, facturas y contactos de Alegra: 4 borrados (inactivos,
      de prueba de junio, sin movimiento; respaldo en `data/backups/clientes-sin-nit-20261109/`), 1 completado
      desde su contacto de Alegra. Quedan 6 ACTIVOS con informes en Anarvet: pedir el NIT a A3.
- [x] Privacidad: modo prueba `WHATSAPP_PRIVACY_ONLY_NUMBERS` para probar con un número antes de abrirlo a todos
- [x] Wompi construido y apagado: `app/pagos.py`, `app/services/wompi.py`, migración 041, 13 tests
- [ ] Wompi: cargar llaves de prueba en Render, aplicar la 041, configurar la URL de eventos y probar en sandbox
- [ ] Wompi: mostrar el estado del pago en la pantalla de Pedidos

### Prueba del usuario por WhatsApp (09/11, tarde)

- [x] Privacidad con botones: funcionó en la prueba real (evidencia `asked` → `accepted «Sí 👍»`)
- [x] ERR-198: propuesta del modelo sin anclar → bucle en el análisis; corregido y verificado con replay real
- [ ] Push + deploy del fix (esperando OK) y seguir la prueba hasta el pago en línea con Wompi

### Pendientes tras la prueba del usuario (09/11, noche)

- [x] ERR-198 desplegado (commit 0c18778): la propuesta de análisis se acepta o rechaza por la señal del modelo
- [x] Link de Wompi enviado a mano al pedido de prueba P-2026-004 (el candado de modo prueba lo había descartado)
- [x] Fix del link desplegado (ad72a9d): NIT desde el cliente del pedido; «pago en línea» en el resumen
- [x] Pago de prueba en sandbox aprobado de punta a punta: firma válida, estado `approved`, aviso al cliente y nota interna
- [ ] Repetir un pedido corto para ver el link salir solo al cerrar
- [ ] ERR-199: Alegra rechaza los borradores sin forma de pago — decidir qué valores mandar y arreglar
- [x] Privacidad abierta a TODOS los contactos de WhatsApp (09/11 18:21 Bogotá): se quitó `WHATSAPP_PRIVACY_ONLY_NUMBERS` en Render. Wompi sigue en modo prueba.

## Pedidos de A3 sobre la plataforma (2026-11-09, noche) — OK del usuario, en construcción

Pedido del cliente: (1) que recepción programe recolecciones a mano —contramuestras que NO se facturan— y
registre la «recolección efectiva» cuando el motorizado recoge sin ruta programada, facturando a nombre del
cliente; (2) que la carga masiva también actualice NOMBRES; (3) eliminar registros puntuales de un cliente.

Decisiones del usuario (09/11): ERR-199 sí (contraentrega = efectivo; en línea = Wompi); recepción recibe el
botón «Facturar»; el punto 3 NO es borrar clientes: es borrar una ORDEN o UN ANÁLISIS de una orden que se
cargó mal o de más. La regla de borrado de clientes no se toca.

Qué hay hoy (verificado en el código, solo lectura):
- «Nueva Orden» (`dashboard.new_request_page`) ya la usa recepción: exige paciente y análisis, asigna
  motorizado, avisa y SIEMPRE abre pedido + borrador de factura. No hay «no facturar» ni «ya recolectada».
- El borrador sale a nombre del cliente si `electronic_invoice` es sí; hoy Alegra lo rechaza (ERR-199).
- Carga masiva: `CAMPOS_CLIENTE` no incluye el nombre; el nombre solo se usa para cruzar.
- No existe forma de borrar una orden ni de sacarle un análisis: solo se puede marcar «Cancelada».

Plan:
- [x] 1. ERR-199: el borrador lleva forma de pago (`paymentMethod` contado + `paymentForm` efectivo /
      transferencia / sin definir), con los valores que la cuenta real devuelve en sus facturas
- [x] 2. «Nueva Orden»: «Contramuestra: no se factura» → orden sin pedido ni borrador, sin precios, rotulada;
      el análisis es opcional. Sin migración: la marca va en el texto del análisis y en las observaciones
- [x] 3. «Nueva Orden»: «Ya recolectada, sin ruta programada» con fecha y motorizado → nace «Recogida»,
      no avisa al motorizado y se factura normal (salvo contramuestra)
- [x] 4. Recepción puede usar «Facturar» en Pedidos (arma el borrador; nunca emite)
- [x] 5. Carga masiva: casilla aparte «actualizar también los nombres». NIT que cruza con UN cliente y viene
      una vez en el archivo → renombra, con antes/después en la vista previa; la ficha de datos lo sigue
- [x] 6. Pedidos: «Eliminar» una orden y «Quitar análisis», con respaldo en el historial. Frena con
      muestras/resultados, pedido abierto en el chat, pago en línea aprobado o factura emitida; con borrador avisa
- [x] 7. Tests de cada punto + suite completa + bitácora (ERR-199), lección y decisión 015

### Resultado (2026-11-09, noche)

- Código nuevo: `app/orden_manual.py`, `app/orden_edicion.py`, `app/dashboard_ordenes.py`,
  `app/services/ordenes_db.py`, `app/static/ordenes.js`. Sin migraciones ni variables nuevas.
- Suite completa en verde. Verificado contra la base real en SOLO LECTURA: las consultas nuevas responden,
  Pedidos, Nueva Orden y Cargas renderizan, y la orden de prueba pagada en línea queda frenada (409).
- Decisión 015 con las reglas. La regla de borrado de CLIENTES no se tocó.

### Pendiente de este bloque

- [x] Push + deploy (09/11 19:24 Bogotá, commit 88db29a vivo en Render; /health ok y los JS nuevos servidos)
- [ ] ERR-199 contra Alegra: ver el primer borrador real, sobre todo uno con pago en línea
      (10/11: 9 borradores reales de contraentrega creados con forma de pago CASH y estado `draft`,
      verificados por GET; falta ver uno con pago en línea)
- [ ] Probar en producción una contramuestra, una recolección efectiva y borrar una orden de prueba
- [ ] Confirmar con A3 que «eliminar registros» era esto (órdenes y análisis) y no también clientes

## Prueba de A3 del 10/11: aviso al mensajero, carga de informes y resultados de Varvet — PROPUESTA, esperando OK

Reporte del cliente por WhatsApp (10/11): (1) creó una solicitud y al mensajero no le llegó nada, ni a su
propio celular cargado como mensajero, ni a Cesar; (2) «¿cada resultado necesita el formulario? subimos
400–500 por día»; (3) subió 6 resultados a Varvet y no aparecen en el portal de esa veterinaria.

Diagnóstico (solo lectura: base real, Chatwoot y Alegra por GET; no se modificó nada):

- **Mensajero:** el aviso solo sale si la tarjeta tiene «Chat de avisos» (n° de conversación de Chatwoot,
  ERR-179). Ninguno de los 11 motorizados lo tiene; el teléfono solo no dispara nada. Los 8 originales tienen
  teléfonos de relleno (Cesar = `0006ab874ea22`). El canal de WhatsApp en Chatwoot tiene 0 plantillas
  aprobadas: sin plantilla, WhatsApp no deja escribirle primero a nadie fuera de la ventana de 24 h.
- **Formulario:** la carga múltiple existe, pero es por veterinaria y el servidor corta en 64 MB (unos 20 PDFs
  de 3 MB). Los PDFs de A3 (impresos desde Anarvet) traen en texto el NIT y el nombre de la veterinaria, el
  n° de solicitud de Anarvet (8 dígitos, el `codigo` del espejo), paciente y propietario: se pueden
  identificar solos. El número del nombre del archivo («1109272288 Skay») NO es el de la solicitud.
- **Varvet:** los 6 informes están guardados y bien asignados, pero como BORRADOR (`published=false`): la
  casilla «Compartir con el cliente al subir» viene desmarcada. Además quedaron sin atar a las 6 solicitudes
  del portal (A3-2026-013 a 018, mismos pacientes), así que la solicitud no mostraría «Resultado disponible».
- **Efecto de probar en producción:** las 9 órdenes de hoy abrieron 9 borradores en la cuenta real de Alegra
  (11479–11481 y 11483–11488). Todos `draft`, sin sello DIAN. A3 los borra desde Alegra si eran prueba.
- **Capacidad:** cada PDF pesa 2–3 MB → 500 por día ≈ 1,2 GB diarios en Supabase Storage. Confirmar plan.

Decisión del usuario (10/11): NO asignar informes solos. La persona elige la veterinaria (obligatorio) y
sube todos sus PDFs de una; la clínica ve en su portal de quién es cada uno. «Compartir» marcado por
defecto. Motorizados: en espera, A3 está definiendo cómo lo quiere.

- [x] 1. Resultados: buscador de veterinaria obligatorio en el formulario (reemplaza el campo NIT); sin
      veterinaria elegida no se sube nada. «Compartir con el cliente al subir» marcado por defecto
- [x] 2. Subida en tandas (`app/static/upload-lote.js`): un PDF por envío, de a 2, con barra de progreso;
      que uno falle no frena al resto. Rompe el tope de 64 MB (~20 informes). Vale para Resultados y la ficha
- [x] 3. La tabla por archivo queda plegada y opcional (el paciente sale del nombre del archivo)
- [x] 4. Red de seguridad (`app/informe_pdf.py`): si el PDF muestra el NIT de OTRA veterinaria, no se
      sube; una orden de otra veterinaria tampoco. Sin NIT legible manda la elección de la persona
- [x] 5. Un solo aviso por chat a la clínica por tanda («N resultados nuevos»), no uno por informe
- [x] 6. Tests + suite completa + bitácora (ERR-200) y lección
- [x] Espacio de Supabase: plan Pro (cómputo Micro), 100 GB de archivos incluidos; hoy 16,5 MB (6 PDFs,
      2,8 MB promedio). Recomprimir las imágenes bajaría ~58 % (medido, no aplicado)

### Resultado (10/11)

- Suite completa: 2198 passed. 20 tests nuevos. Pantalla probada en Chromium con la red simulada.
- Dependencia nueva: `pypdf==6.16.2` (el deploy reconstruye la imagen).
- [x] Push (10/11, 254a7af en origin/master, OK del usuario)
- [x] Deploy en Render: 254a7af live (10/11 19:38 UTC, lo disparó el usuario). /health ok,
      upload-lote.js servido, rutas nuevas responden (con login)
- [ ] Compartir los 6 informes de Varvet que quedaron en borrador (A3 desde el Historial, o nosotros con OK)
- [ ] A3 borra desde Alegra los 9 borradores de prueba si no los quiere (11479–11481 y 11483–11488)
- [ ] Decidir: recomprimir los PDFs al subir (~58 % menos) y el formato A3-2026-013 en el chat (`results_lookup`)
- [ ] Motorizados: A3 está definiendo cómo quiere el aviso

## Motorizados por WhatsApp (pedido del usuario, 10/11) — HECHO (OK del usuario con decisiones)

Decisiones del usuario: sin autorización de datos para motorizados; ver Y marcar «recogida»; el
313 462 6834 de prueba queda como motorizado.

- [x] Construido: `app/motorizado_chat.py` + una línea en `main.py` + contrato B00. 19 tests, suite
      2217 passed. Mensaje real de Cesar armado en solo lectura (6 recogidas de Varvet para el 11/11)
- [ ] Push de e8b0fae (bloqueado por permisos en la sesión) + deploy manual en Render
- [ ] Prueba real: Cesar u otro motorizado escribe «hola» al WhatsApp de A3
- [ ] Idea para después: «Recogí todas las de Varvet» cuando hay varias órdenes en la misma dirección

Propuesta original:

Idea del usuario: el motorizado le escribe primero al WhatsApp de A3; si el número es de un motorizado, el
bot no lo atiende como cliente: le manda sus recogidas asignadas (o le dice que no tiene). Eso abre la
ventana de 24 h de WhatsApp, así los avisos de asignación le llegan sin plantilla de Meta.

- [ ] 1. `app/motorizado_chat.py` (nuevo): si el remitente de WhatsApp coincide con el celular de un
      motorizado activo → vincula la conversación en su tarjeta («Chat de avisos», automático) y responde
      con sus recogidas pendientes (reusa `maestros_db.recogidas_pendientes`), agrupadas por fecha
- [ ] 2. `app/main.py::_process_chatwoot`: una línea antes de B0; si es motorizado no entra al agente
- [ ] 3. Contrato: bloque nuevo antes de B0. Tests + suite + bitácora
- Ojo: el 313 462 6834 (el de prueba de A3) está cargado como motorizado: desde ese número ya no se
  probaría el flujo de cliente mientras siga en la lista

## Pruebas de A3 del 12/11 (PDF «PRUEBAS A3 LABORATORIO CLÍNICO VETERINARIO») — HECHO (OK del usuario el 16/11: «soluciona todos estos problemas»)

Verificado el 16/11 en solo lectura (base real, pantallas por GET, Alegra por GET). En la bitácora quedaron
como ERR-204 (bot y asesor) y ERR-205 (pantallas); el pago en línea es el ERR-203 de la otra sesión.

Errores reales:
- [x] ERR-204 · El bot se metió en la conversación que atendía la asesora: «Médico veterinario» (y también
      «Clínica o centro veterinario», las dos opciones del guion de A3) coinciden con clientes reales
      («Centro Medico Veterinario…») y `_reidentifies_after_escalation` reabre el silencio. No hay ningún
      temporizador. HECHO: `app/asesor.py` (contrato B000), palabra propia para reabrir y derivación que vence a las 12 h
- [x] ERR-203 · Alegra rechaza el borrador con «pago en línea» («La forma de pago no es válida»): P-2026-015 y
      P-2026-016 quedaron «cerrado» sin factura. Los dos campos de pago van cruzados al escribir; con
      contraentrega no se notaba (los dos son CASH). También fallaría el pedido abandonado («sin definir»).
      HECHO: constantes `_PAGO_*` corregidas. Falta la prueba real: «Facturar» en P-2026-016 tras el deploy

Existe pero no lo encontraron:
- [x] Cliente «en revisión»: se aprueba en Clientes → buscar → columna «Aprobación» (la n.º 21 de 26). No hay
      aviso ni bloque de pendientes. Hasta aprobarlo queda inactivo y por eso no entra al portal (el portal
      entra con nombre + NIT, no hay usuario que activar). HECHO: bloque «Clientes por aprobar» arriba
- [x] Contramuestra A3-2026-022: sí quedó con motorizado (Alexander) y está en la Agenda del viernes 13/11
      (miraron el jueves). HECHO: Motorizado y Fecha programada ya no se pueden ocultar en Pedidos

Preguntas para responderle a A3:
- [ ] 2.1 Costo de WhatsApp: desde el 01/10/2026 Meta cobra por mensaje también los de servicio (dentro de
      las 24 h), con 1.000 gratis por número al mes según varias fuentes. Afecta a TODO el bot, no solo a los
      motorizados. Confirmar en la tarifa oficial de Meta y que haya medio de pago cargado
- [ ] 2.2 Control del mensajero: Agenda + estado e historial de cada orden (quién y cuándo marcó «recogida»)
- Sin probar todavía por A3: la carga de resultados en tanda (siguen los 6 de Varvet en borrador) y ningún
  motorizado real escribió al WhatsApp (solo quedó vinculado el número de prueba)

### Resultado (16/11)

- Suite completa: 2305 passed. 26 tests nuevos (`tests/test_asesor.py`, forma de pago).
- Variable nueva opcional: `ASESOR_ACTIVO_HORAS` (12 por defecto). Sin migraciones.
- [x] Push + deploy (16/11 11:24 Bogotá: 8acafee vivo en Render (lleva también 038952f); /health ok, ordenes.js nuevo servido, rutas de cobro responden)
- [ ] «Facturar» en P-2026-016 después del deploy y mirar en el log que NO diga «se reintenta como efectivo»
- [ ] Prueba real del bot con asesor: derivar, que el asesor tome la conversación y conteste; el bot debe callar
- [ ] Aprobar o rechazar los 2 clientes pendientes (St. Francis y Dra. Adriana Milena Rodriguez): decide A3
- [ ] Responderle a A3 las preguntas 2.1 (costo de WhatsApp) y 2.2 (control del mensajero)

## Respuesta de A3 a las pruebas (2026-11-25): privacidad y prueba del 21/11

- [x] Diagnóstico de la prueba del sábado 21/11 (base real, solo lectura): conversación sin vencimiento → ERR-206
- [x] Conversación vieja (más de 12 h) arranca de cero en cualquier estado (OK del usuario). Contrato B000a
- [x] Solicitud fantasma A3-2026-033 borrada con respaldo (OK del usuario)
- [x] Suite completa: 2318 passed (8 tests nuevos)
- [x] Push + deploy de ERR-206 (ed931b5, OK del usuario el 25/11)
- [ ] Prueba real: escribir al WhatsApp de prueba después de 12 h sin mensajes → debe llegar el menú
- [x] Pantalla «Autorizaciones» en el dashboard (OK del usuario): `/autorizaciones`, solo Administrador,
      resumen (aceptaron / rechazaron / sin responder), buscador por número o cliente y CSV. Solo
      lectura. Verificada con la base real: los 4 números que aceptaron. 16 tests nuevos; suite 2334 passed
- [x] Push + deploy de la pantalla (f5d806c, 25/11)
- [x] Wompi desde el portal (queja de A3: había que copiar el link en otra ventana): ventanita «Pagar ahora
      con Wompi» al registrar la orden (abre en pestaña nueva; abrirla sola la bloquea el navegador),
      columna «Pago» en Solicitudes (Pagar / Pagado) y botón en Notificaciones. Verificado con datos reales
      (veterinaria de prueba: P-2026-023 pendiente con botón, P-2026-020 pagado). 5 tests; suite 2339 passed
- [x] Wompi en la base (25/11): 3 pagos aprobados el 17/11 (P-018, P-019 y P-020 por WhatsApp) → el primer
      pago real y el link saliendo solo por el chat quedan confirmados. 3 links sin pagar (P-021 a P-023)
- [x] Push + deploy del portal junto con la pantalla (f5d806c, 25/11)
- [x] Facturación (punto 3 de A3): verificado en la base que desde el arreglo del 16/11 los 6 pedidos
      con pago en línea (P-018 a P-023) tienen borrador automático; ningún rechazo de Alegra desde entonces
- [x] El cierre por inactividad arma el borrador (OK del usuario; anexo 2026-11-25 de la decisión 011).
      conftest bloquea la Alegra real en los tests. Suite 2343 passed
- [x] Borradores creados con OK del usuario (25/11): P-2026-015 → 30965 ($24.640), P-2026-016 → 30966
      ($48.000), P-2026-017 → 30967 ($183.780, forma «sin definir»). Leídos en Alegra: los tres `draft`, sin
      rechazo ni reintento como efectivo → ERR-203 confirmado en la cuenta real
- [x] Emisión automática de pedidos confirmados (decisión 017, OK del usuario): contraentrega al armar el
      borrador, pago en línea al aprobarse en Wompi; sin forma de pago queda en borrador
- [x] El modo lo elige A3 en Facturación (pedido del usuario): Manual / solo algunos clientes / todos,
      tabla `emision_ajustes` (migración 042), nace en Manual, solo perfiles de Facturación, `audit_log`.
      Reemplaza la variable `ALEGRA_AUTO_EMISSION`. 30 tests; suite 2374 passed. Verificado en local con
      la base real (Administrador lo ve; Recepción no entra a Facturación)
- [x] Migración 042 aplicada en Supabase (25/11): `emision_ajustes` con la fila en «manual»
- [x] Deploy de todo (25/11, f5d806c live en Render; /health ok; rutas nuevas responden y piden login)
- [ ] Encender `ALEGRA_EMISSION_ENABLED=true` en Render: el usuario decidió el 25/11 dejarlo APAGADO hasta
      coordinar con A3 la primera emisión (con una factura que quieran emitir; verificar el correo al
      cliente). Después A3 elige el modo en Facturación (hoy: Manual)
- [ ] A3: las pantallas de Facturación y Cartera «no aportan nada distinto a Alegra». Pendiente de hablar
- [ ] Revisar el enredo multi-orden de la prueba del 17/11 (ver ERR-206, «visto de paso»)
- Cierre automático de pedidos: queda a la hora (decisión 011). Se discutió pasarlo a fin del día; sin decidir

## Informe de A3 (25/11), punto 5: carga masiva y resultados

- Carga de resultados en tanda: A3 confirma que FUNCIONA (PDF, ver y descargar, notificación al cliente)
- [x] Carga masiva de clientes: «le cambié a 11 clientes el nombre, relaciona las filas pero no identifica
      cambios». Reproducido con la base real (exportar → renombrar 11 → subir): la casilla «Actualizar
      también los nombres» viene sin marcar y la vista previa decía «sin cambios» SIN avisar; con la casilla,
      10 de 11 y la sede (NIT compartido) se salteaba en silencio. Arreglo en `app/imports.py`:
      - sin la casilla, aviso aparte con la lista «antes → después» y botón «Volver a previsualizar
        cambiando los nombres» (marca la casilla y recalcula);
      - una sede que no se puede renombrar por carga ahora avisa;
      - entre sedes que se parecen («Animal House Bochica» / «… Modelia») decide el nombre EXACTO (antes, un
        archivo sin cambios con la casilla marcada daba 90 avisos falsos; ahora 0).
      6 tests nuevos; suite 2380 passed. Probado en local con la base real (solo vista previa, sin aplicar)
- [x] Push + deploy (353608d live, 25/11)

## Informe de A3 (25/11), punto 6: operación y mensajería (OK del usuario: «apliquemos las mejoras»)

Documento: `Downloads/Resumen con resultado de revision y conclusiones.pdf` (A3; trae además
conclusiones y brechas B1-B6 fuera de este punto).
- Asignación de motorizado: YA es automática (21 de 22 órdenes reales desde el 10/11 la tomaron solas)
- [x] Aviso automático al mensajero (brecha B1): ningún motorizado real tenía conversación vinculada, así que
      el aviso no le llegaba a nadie (ventana de 24 h de WhatsApp). Ahora usa la plantilla `recogida_asignada`
      si está APROBADA en Chatwoot (ventana abierta → texto normal; cerrada → plantilla; sin conversación →
      se abre una y se vincula). Sin plantilla, como antes. `app/services/chatwoot_plantillas.py`
- [ ] A3 crea la plantilla en su WhatsApp Manager: `docs/runbooks/plantilla-whatsapp-motorizado.md`
- [x] «Si la atención humana se demora, el bot se activa»: más de 60 min (`ASESOR_ESPERA_MINUTOS`) esperando a
      un asesor asignado → el bot retoma con disculpas y el menú, deja nota interna y libera la conversación.
      Contrato B000 actualizado
- [ ] Más equipos en Chatwoot: hoy solo contabilidad y operaciones; A3 tiene que decir cuáles
- [x] Tests: 25 nuevos; suite 2401 passed. Probado contra Chatwoot real en solo lectura (sin plantilla aún)
- [x] Push + deploy (353608d live, 25/11)

## Prueba del sistema y propuesta de automatización (2026-12-10) — HECHO 11/12 (falta lo de A3, ver abajo)

Documento: «A3 · Prueba del sistema y propuesta de automatización» (claude.ai, 10/12). Verificación en
producción, solo lectura, del 10/11 al 10/12 (suite 2401 passed):
- Funciona solo: entrada (30 órdenes), motorizado (27/30), espejo Anarvet (hoy 14:01; 09/12: 125 solicitudes,
  68 veterinarias, todas cruzadas), borradores (24/24), Wompi (10 links, 5 aprobados), privacidad
- Aviso al motorizado: 12 avisos fallaron en Chatwoot con «Template not found» → falta la plantilla de A3
- «Recogí» del mensajero: construido y probado, nadie lo usó; 9 cambios de estado, todos a mano por admin;
  22 de 30 órdenes quedaron en «Asignada»
- Resultados: 9 PDF, 0 atados a una orden, 3 publicados. Anarvet nombra el PDF «solicitud + paciente»
- Emisión: 0, interruptor apagado, modo Manual. Pago en Alegra: no existe (cuenta candidata: «Bancolombia
  ahorros», id 3)
- Hallazgos: Muestras marca «recogida» como «En ruta» y el mensajero como «Retirada»; todo aviso por WhatsApp
  fuera de 24 h falla (también el de resultado listo)

Prueba como usuario (11/12): evidencia en `docs/evidencia/prueba-2026-12-11/`; PDFs «Estado actual» y
«Propuesta» en Descargas. Borrador de prueba 32496 en Alegra: la API no puede borrarlo (403), a mano.

Plan de construcción (orden):
- [x] 1. `app/estados.py`: etapas únicas (Programada, Recogida, En laboratorio, Resultado listo, Resultado
      enviado) + `avanzar()` (solo hacia adelante, evento, aviso al cliente al recoger)
- [x] 2. Etiquetas unificadas en dashboard, portal, métricas y Muestras (se arregla «En ruta» vs «Retirada»)
- [x] 3. `app/estados_anarvet.py`: después de cada sync, cruza órdenes abiertas con la vista
      `anarvet_informes_mat` (veterinaria + paciente + 10 días) y avanza Recogida/En laboratorio/Resultado listo
- [x] 4. PDF atado solo a su orden por el paciente (nombre del archivo sin el número) y «Resultado enviado» al publicar
- [x] 5. `app/avisos_cliente.py`: aviso al recoger y al publicar (portal + chat; plantillas de WhatsApp si están)
- [x] 6. Botón «Recogí» para el mensajero: en el aviso y en su lista
- [x] 7. `app/pago_alegra.py`: pago de Wompi registrado en Alegra contra la factura emitida (apagado sin cuenta)
- [x] 8. Tests, suite completa, push + deploy (OK dado), prueba como usuario de nuevo + documento «después»
      40 tests nuevos (`tests/test_etapas_automaticas.py`) + 11 actualizados; suite 2441 passed. Cruce con
      Anarvet validado con 40 solicitudes reales (40/40). Decisión 018. Deploys vivos: 06fc6ed (etapas),
      0e5b829 (portal sin sexto paso), 309f169 (paso actual del portal se lee: era #f5f5f5 sobre blanco),
      a3d2905 (columna Estado de Pedidos ancha: «Resultado enviado» se cortaba como «Resultado»).
      Prueba como usuario repetida en copia local (envíos cortados): orden A3-2026-044 Programada → Recogida
      (botón) → Resultado enviado (PDF atado solo). Órdenes de prueba 043 y 044 borradas con respaldo en
      `data/backups/prueba-20261211/respaldo-despues*.json`. Capturas en `docs/evidencia/prueba-2026-12-11/despues/`.
      Documento «A3 · Automatización de etapas: antes y después» (claude.ai) + PDF en Descargas (7 páginas)

### Resultado y pendientes de A3 (11/12)

- Hallazgo: el cruce con Anarvet necesita la veterinaria emparejada (`anarvet_client_map.client_id`). En
  diciembre: 156 de 202 veterinarias de Anarvet emparejadas (963 de 1.087 solicitudes), pero NINGUNO de los
  5 clientes que pidieron por la plataforma en 60 días figura en Anarvet por nombre → sus órdenes saltan de
  Recogida a Resultado enviado sin etapas de laboratorio. A3 empareja en Resultados → Espejo Anarvet → Clientes
- [ ] A3: emparejar veterinarias con su código de Anarvet (empezar por los 5 clientes que usan la plataforma)
- [ ] A3: crear las plantillas `recogida_asignada`, `muestra_recogida` y `resultado_disponible` (runbook)
- [ ] A3: confirmar la cuenta de Wompi en Alegra («Bancolombia ahorros», id 3) → `ALEGRA_CUENTA_WOMPI` en Render
- [ ] Emisión: OK explícito del usuario para encender; el pago en Alegra solo se registra sobre facturas emitidas
- [ ] Usuario: borrar a mano el borrador de prueba 32496 en Alegra (la API devuelve 403)
- Nota: `sample_process_lanes` (carriles de Muestras) se calcula pero ninguna plantilla lo muestra

Propuesta (sin migración: usa los estados que ya existen):
- [x] Etapas automáticas: Programada (assigned) → Recogida (picked_up: «Recogí» o aparición en Anarvet) →
      En laboratorio (in_lab: solicitud en Anarvet) → Resultado listo (processed: fec_val) → Resultado
      enviado (sent: PDF publicado). Cruce con Anarvet: veterinaria + paciente (+ propietario) + ventana de
      −1 a +10 días; si hay más de una orden posible, no se mueve nada
- [x] El PDF se ata solo a su orden (paciente del nombre del archivo, veterinaria elegida, orden única)
- [x] Una sola lista de etapas para Pedidos, Agenda, Muestras, portal y métricas (módulo único)
- [x] Avisos al cliente al recoger y al publicar (portal + chat; WhatsApp con plantillas de A3)
- [ ] Emisión automática: encender con «algunos clientes» y luego «todos» (OK explícito)
- [x] Pago de Wompi registrado en Alegra contra la factura emitida (construido; apagado hasta tener la cuenta)
- Decisiones pendientes del usuario: variante de etapas, etapas con aviso, modo de emisión, pago en Alegra y
  cuenta, qué hacer con Muestras

## Cobro, emisión y errores menores (2026-11-16, OK del usuario)

Pedido del usuario sobre la lista de pendientes: pago en la pantalla de Pedidos, Chatwoot, Wompi a
producción, emisión de Alegra, errores menores y borrar la prueba del 09/11.

- [x] Prueba del 09/11 borrada (P-2026-004, su orden, el pago y la conversación de prueba), con respaldo en
      `data/backups/prueba-20261109/`. No se tocó nada de lo que cargó A3 del 10 al 12/11
- [x] Pedidos muestra el estado del pago en línea y deja copiar o generar el link
- [x] El portal y «Nueva Orden» piden el link de pago al crear una orden con pago en línea (antes solo el chat)
- [x] Chatwoot: una conversación derivada pasa a «abierta» además de asignarse al equipo
- [x] Emisión ante la DIAN construida y APAGADA (`ALEGRA_EMISSION_ENABLED=false`, decisión 016)
- [x] ERR-203: el motivo de un borrador fallido queda escrito; respaldo en efectivo si Alegra rechaza el medio
- [x] Facturación y Cartera de a 100 con Anterior/Siguiente; la lista ya no trae el JSON completo de Alegra
- [x] ERR-202: «Programar rita» ya no deriva a un asesor
- [x] Suite completa en verde; pantallas verificadas contra la base real en solo lectura

### Pendiente de este bloque

- [x] Push + deploy (16/11 11:24 Bogotá: 8acafee vivo en Render (lleva también 038952f); /health ok, ordenes.js nuevo servido, rutas de cobro responden)
- [ ] ERR-203: el rechazo fue «La forma de pago no es válida» (PDF de A3 del 12/11). Las constantes del medio
      de pago y la prueba real del borrador las lleva la sesión que trabaja ese PDF; no refacturar por fuera
- [x] Wompi EN PRODUCCIÓN (16/11 11:35 Bogotá): el usuario pasó las llaves como texto; validadas en solo lectura
      (comercio de A3 activo, llave privada OK), cargadas en Render junto con la URL de producción, se quitó el
      candado por NIT y se desplegó. /health ok; el webhook rechaza una firma falsa
- [ ] Wompi: primer pago REAL (lo ideal, A3 con un pedido de bajo valor): link, confirmación por el chat y
      «Pagado en línea» en Pedidos. Si no llega la confirmación, revisar que la URL de eventos quedó GUARDADA
- [x] Wompi: llaves — el usuario decidió el 25/11 que las actuales son las finales; no se rotan
- [ ] Wompi: no se llegó a ver EN VIVO el link saliendo solo al cerrar por el chat. Sí está cubierto de punta a
      punta sin red en `tests/test_integracion_pago_en_linea.py` (orden → link → aviso firmado → Pedidos)
- [ ] Emisión: A3 confirma quién emite; OK del usuario para encender la variable; primera emisión acompañada
- [x] Prueba integrada del pago en línea sin modelo (5 casos: recepción, chat, aviso falso, monto distinto, contraentrega)
- [ ] Pruebas finales integradas con el modelo real (no se corrieron: gastan tokens y requieren pedido explícito)
- [ ] Preguntar a A3 si se borran sus pruebas del 10 al 12/11 (pedidos P-2026-005 a 016) y los borradores de Alegra

## Automatizar lo que falta (2026-12-11, pedido del usuario tras la verificación)

La verificación del 11/12 confirmó que lo principal (etapas y avisos) ya está. El usuario confirmó que cargar
en Anarvet y subir el PDF quedan a mano por decisión de A3 (subido el PDF, lo demás es automático) y pidió:
emparejamiento automático, cobertura abierta, factura automática y un botón de cobro para administración.
WhatsApp queda del lado de A3 (plantillas de Meta).

### A. Emparejamiento automático con Anarvet — OK del usuario («podemos hacer el emparejamiento como vos decís»)
- [x] `app/anarvet_automatch.py`: el criterio del botón (`anarvet_map.planificar`: nombre único o duplicados
      del mismo NIT) en una función que nunca lanza; el botón pasa a usarla
- [x] Corre en cada sync (cron horario y botón) ANTES del cruce de etapas: lo recién emparejado avanza en la
      misma corrida. Solo mira códigos pendientes: nunca toca lo que decidió una persona
- [x] Pedidos: aviso «Sin código de Anarvet» en la fila de la orden mientras espera al laboratorio, con
      enlace a Clientes de Anarvet (Varvet lo va a mostrar: su código 75 está emparejado con otra ficha)
- [x] Tests + suite completa; commit local. 9 tests nuevos (`tests/test_emparejamiento_automatico.py`);
      suite 2450 passed. Simulado contra la base real sin escribir: de 167 pendientes, 121 se emparejan solos
      en la primera corrida, 3 ambiguos y 43 sin ficha quedan para A3. Decisión 019
- [x] Push + deploy (OK del usuario en la hoja de aprobación, 11/12): 93b2259 vivo en Render 11/12 ~09:25
      Bogotá (14:25 UTC), /health 200. Verificar el primer emparejamiento tras el cron de las 10:00 Bogotá (15:00 UTC)
- [x] Verificado tras el cron de las 15:00 UTC: automáticos 189 → 310 (+121, lo simulado), manuales 16,
      pendientes 167 → 46 (3 ambiguos + Varvet + los sin ficha, para A3)

### B. Cobertura abierta: todo cliente con zona — APROBADA (11/12, hoja de aprobación); 2b sin marcar → No
Re-medido con la pantalla real: Cobertura no muestra 493 de 887 (361 activos): 472 «Bogotá» o vacía, el resto
barrios escritos en «ciudad» y lugares nuevos (Pitalito, La Mesa, Chocontá, Charalá).
Medido el 11/12: 537 de 887 clientes (403 activos) no caen en ninguna zona y no aparecen en Cobertura, y
asignar motorizado a un lugar que no es localidad de Bogotá ni municipio cargado devuelve 400.
- [x] Ninguna regla de zona rechaza ni esconde: fila «Sin zona reconocida» (285) con enlace a Clientes «Sin zona»
- [x] Zona «7.0» = zona 7 y localidad dentro de la ciudad («Bosa Laureles» → Bosa), también para el bot.
      Medido: el bot resuelve 109 de 416 activos sin motorizado (antes 107): la ganancia es de visibilidad
- [x] Lugar nuevo → fila propia; al elegirle motorizado se crea el municipio (18 lugares, 19 clientes; 5
      parecen barrios de Bogotá y lo dicen: «¿Barrio de Bogotá?»)
- [x] Localidad aproximada por vecinos («+N aprox.», 187 clientes), sin asignar motorizado (2b = No).
      Re-medido: 4 de 5 vecinos → acierta 83 % (no 85-90 % como decía la hoja); 3 de 5 → 68 %
- [x] Sin escribir en las fichas y sin migración. Decisión 020; 29 tests; suite 2479 passed; pantalla
      renderizada contra la base real (solo GET)
- [x] Commit 9848221; push + deploy con OK del usuario (11/12, tras ver el diagrama antes/después):
      495f8f8 vivo en Render 11/12 11:26 Bogotá (después de la reunión), /health 200, /motorizados pide sesión (302)

### C. «Cobrado» de contraentrega por administración — APROBADA (11/12, hoja de aprobación)
- [x] «Marcar cobrado» en el encabezado de los pedidos contraentrega (solo quien gestiona Facturación;
      monto vacío = total del pedido); guarda monto, quién y cuándo. «Deshacer» mientras no entró en Alegra
- [x] Migración 043 aplicada en Supabase (11/12): 4 columnas nulas en `pedidos`, verificadas
- [x] Factura emitida + `ALEGRA_CUENTA_EFECTIVO` → pago `cash` en Alegra (mismo mecanismo que Wompi);
      borrador → entra al emitirse. Decisión 021; 20 tests; suite 2501 passed
- [x] El motorizado no hace nada nuevo
- [x] Recepción también marca y deshace (pedido del usuario, 11/12): c73d198 vivo en Render, /health 200
- [x] ~~A3: decir la cuenta de efectivo de Alegra~~ — el usuario (11/12): «la de los pagos estaba bien como
      estaba, no tenemos que tocar nada». Sin `ALEGRA_CUENTA_EFECTIVO` ni `ALEGRA_CUENTA_WOMPI`, contabilidad
      sigue registrando los pagos en Alegra como siempre y la marca de cobrado queda solo en la plataforma
- [x] Commit f5027e4; push + deploy junto con B (495f8f8). Rutas `pedido-cobrado` y `-deshacer` vivas
      (302 sin sesión) y `ordenes.js?v=3` servido con el botón

### D. Factura automática — necesita OK explícito (decisiones 016 y 017)
- El borrador ya se crea solo en cada pedido (24 de 24 en 90 días). Falta emitir: `ALEGRA_EMISSION_ENABLED`
  apagado en Render y modo «manual» en la base
- [x] OK del usuario (11/12, hoja de aprobación y chat): `ALEGRA_EMISSION_ENABLED=true` en Render, desplegado
      con 93b2259. Modo sigue «manual» (leído en la base): nada se emite solo, solo el botón
- [ ] Primera emisión acompañada (A3 emite una factura real con el botón); después A3 pasa a «algunos
      clientes» y a «todos»

### E. Documentos
- [ ] Corregir en «A3 · Automatización de etapas: antes y después» y su PDF la frase de los 5 clientes:
      Varvet está en Anarvet (código 75, emparejado con otra ficha); los otros 4 parecen cuentas de prueba
- [ ] Decisión 019; memoria

## Reunión con A3 del 11/12 (10:08 Bogotá) — lo que pidieron, contrastado el 15/12 (nada aplicado aún)

A3 trabaja hasta el jueves 17/12 y vuelve el 15/01. Fuente: transcripción en `video/` (no se sube al repo).
- [ ] 1. ERR-207: «Agregar otro análisis» cierra la orden (toca el flujo: OK del usuario)
- [ ] 2. Chat: salida visible para volver atrás o cancelar la orden (toca el flujo: OK)
- [ ] 3. Carga de resultados en tanda: propietario y orden vacíos en los 9 subidos. El n° de solicitud, la mascota y el
      propietario vienen impresos en el PDF y el espejo los tiene: leerlos solos. Muestra: 4 de 6 informes reales
      cruzaron con el espejo. Buscador del portal: sumar propietario; cambiar columna Análisis por Orden
- [ ] 4. Carga masiva de precios y portafolio: cambiar el nombre por código (hoy no lo cambia ni lo avisa)
- [ ] 5. Carga masiva de motorizados con ID (hoy la clave es el nombre: cambiarlo crea otro motorizado)
- [ ] 6. Portal: opción «la muestra se entrega en el laboratorio» (sin recogida ni aviso al motorizado)
- [ ] 7. Etapas: el selector lista 9 (7 + «Recibida» y «En ruta»); A3 pide menos y ver «Facturado»
- [ ] 8. Emisión a la DIAN para TODOS (38:10, «si es el caso hacemos nota de crédito»). Hoy «manual». OK explícito
      y encender recién al empezar a usarla: los pedidos de prueba también se emitirían
- [ ] 9. Reconocer al cliente por su número de WhatsApp (290 de 736 activos tienen celular válido; toca el flujo: OK)
- [ ] 10. Chat que ofrezca el link del portal (A3 prefiere la web; toca el flujo: OK)

### Plan de trabajo (15/12) — OK del usuario al orden; el chat queda para el final

Releída la transcripción completa (15/12). Lo que manda en cada punto, con su minuto:
cargas 57:56–1:01:27 · resultados en tanda 42:18–55:42 · estados 38:27–41:03 · DIAN 38:10 y 34:26.

**A. Cargas masivas — una llave por lista y todo lo demás modificable (regla de Johan, 1:00:59)**
- [x] A1. Portafolio por CÓDIGO: precio, nombre, categoría, especie, muestra e «incluye»; los códigos nuevos se
      crean. «Precios» y «Portafolio nuevo» pasan a ser UNA sola carga (Johan probó las dos y ninguna cambiaba
      el nombre). Alcanza con código + la columna que cambia
- [x] A2. Motorizados por ID (1, 2, 3…): nombre, teléfono y activo. Migración 044 (columna `numero`)
- [x] A3. Renombrar un motorizado no puede duplicarlo: la pantalla cruza las zonas por nombre → cruzar por ID
- [x] A4. Clientes por NIT: se actualiza todo lo que cambió (sin dos casillas); las sedes que comparten NIT
      (227 activos) se reconocen por nombre o teléfono; el NIT no se cambia por carga
- [x] A5. Exportar en Excel con los códigos como texto: hay 61 códigos «2434-1» que Excel convierte en fecha
- [x] A6. Pantalla simple: tres listas con su llave, «Descargar», «Subir», y el antes → después de cada cambio
- **Resultado A (15/12):** decisión 022. Con los datos reales, bajar y volver a subir sin tocar da 0 cambios y 0
  avisos en las tres listas; el archivo de Johan (solo código y nombre) detecta los nombres. Mirado en el navegador,
  escritorio y celular. De paso: el «Chat de avisos» de cada motorizado salía siempre vacío en pantalla, y el menú
  de Agenda, Cargas, Usuarios y Autorizaciones salía sin íconos. **Falta:** aplicar la migración 044 (con OK)

**B. Resultados en tanda** — propietario, paciente y orden solos; Orden en vez de Análisis; buscador por propietario
- [x] B1. Leer paciente, propietario, n° de solicitud y fecha del encabezado del PDF (`app/datos_informe.py`)
- [x] B2. Atar el informe a su orden solo si calzan también el propietario y la fecha
- [x] B3. Formulario sin casillas obligatorias; listas con Orden, Paciente y Propietario (sin Análisis)
- [x] B4. Portal: buscar por propietario (lista y ZIP). Nombres sin distinguir tildes ni espacios dobles
- [ ] B5. Completar los 6 informes reales que ya estaban subidos (escribe en la base: con OK y respaldo)
- **Resultado B (15/12):** decisión 023. Los 6 informes reales de Varvet, subidos en una copia local que no escribe,
  quedaron con sus tres datos y atados a A3-2026-013…018 (mismo paciente y propietario en las seis). Mirado en el
  navegador, escritorio y celular. Suite 2564
**C. Estados** — menos y automáticos, con «Facturado» a la vista
- [x] C1. Cuatro etapas en todas las pantallas (`app/estados.py`): Programada, Recogida, En laboratorio,
      Resultado en línea. Sin migración: los valores guardados no cambian
- [x] C2. «Sin motorizado» se pone y se saca sola al asignar o quitar el motorizado (queda con fecha)
- [x] C3. «Facturada» al lado de la etapa, solo con la factura emitida; con borrador, «Factura en borrador»
- [x] C4. Panel y Operación cuentan órdenes (sumaban altas de clientes y «Sin recoger» decía 0 con 21 pendientes)
- [x] C5. Portal: filtro, recorrido e historial con las cuatro etapas
- **Resultado C (15/12):** decisión 024. Mirado en el navegador sobre una copia que no escribe: Panel, Operación,
  Pedidos, ficha, portal y celular. Asignar y quitar el motorizado mueve la etapa en pantalla. Suite 2595
**D. Emisión DIAN para todos** — dejarla lista; encenderla es una decisión con fecha (A3: «hasta que realmente lo
vayamos a usar»)
- [x] D1. Comparar, en solo lectura, los borradores de la plataforma con lo que A3 emite de verdad
- [x] D2. ERR-208: IVA incluido en el precio, producto y NIT por coincidencia completa, NIT inventado frenado
- [x] D3. La emisión se niega con un análisis sin IVA (frena los 26 borradores viejos)
- [x] D4. El pedido cerrado por el chat también se programa; «Facturada» se ve apenas se emite
- [ ] D5. Con OK: desplegar, un pedido de prueba para ver el borrador, primera emisión acompañada, y A3 elige «todos»
- [ ] D6. A3 responde: más numeración, descuentos, Consumidor Final, tiquete POS y fichas con NIT inventado
- **Resultado D (15/12):** decisión 025. Los 25 pedidos reales que se pueden rearmar dan el total cotizado, el producto
  correcto y su IVA, sin enviar nada. Crear y emitir de verdad: sin probar. Suite 2613
**E. Chat** — ERR-207 y la causa de fondo (decisión 026)
- [x] E1. Leer las tres charlas guardadas completas y encontrar la causa común
- [x] E2. Simulador de charla completa con un modelo que se equivoca a propósito
- [x] E3. La opción elegida se ejecuta sin el modelo; un número fuera de la lista repregunta
- [x] E4. Las otras trabas (ERR-209): «ok», fecha copiada, observación inventada, salida de la orden vacía, «Hola»
- [x] E5. Reconocer a la veterinaria por el número de WhatsApp (migración 045, sin aplicar)
- [x] E6. Cada turno guarda cómo se entendió
- [ ] E7. Con OK: probar con el modelo real y por WhatsApp
- [ ] E8. Textos por aprobar: volver/cancelar, link al portal, agregar un análisis a una orden registrada
- **Resultado E (15/12):** las pruebas nuevas fallan con el código anterior. 300 charlas al azar terminan bien

## Chat: que las reglas no se pisen y siempre haya salida (2026-12-16, decisión 027)

Pedido: GPT-6 Luna, sin gastar en pruebas por ahora, mismo sistema pero ordenado, y leer todo el historial antes de tocar.

- [x] 1. Leer contrato, lecciones, bitácora (ERR-001 a ERR-209), decisiones y el turno completo
- [x] 2. Luna con `reasoning_effort="none"` (código, `render.yaml`, `.env.example`)
- [x] 3. Control «el dato manda sobre la etiqueta» (`app/coherencia.py`): de 110 desvíos en 272 a 0
- [x] 4. Salidas: cancelar, menú y volver en cada paso (`app/salidas.py`): de 154 en 294 guardadas como dato a 0
- [x] 5. Corregir desde el resumen (ERR-212) y no perder el dato que viene con una pregunta
- [x] 6. Textos nuevos aprobados por el usuario (16/12)
- [x] 7. Probar con Luna (hasta US$5): hecho el 16/12, ver la sección de la decisión 028
- [ ] 7b. Probar por WhatsApp
- [x] 8. Desplegado el 16/12 (1924ba5): migraciones 044 y 045 y `OPENAI_MODEL=gpt-6-luna`
- [ ] 9. Decidir: mensajes que llegan mientras el bot contesta (el 26/10 se decidió no tocarlo)
- [ ] 10. Después: botones de WhatsApp
- **Resultado (16/12):** suite 3415 y 300 charlas al azar, todo simulado. Sin modelo real.

## Chat: romperlo como lo rompen los clientes (2026-12-16, decisión 028)

- [x] 1. Leer las conversaciones reales de Chatwoot (6, con 210 mensajes de clientes): largo, formas y tiempos
- [x] 2. Decirle al modelo qué pregunta está abierta; el dato antes que la respuesta en el schema
- [x] 3. Medir Luna antes y después (examen de 166 respuestas, charlas con ruido, otra IA de cliente)
- [x] 4. Espera corta si contesta con el número de una opción
- [x] 5. Corregir lo que se rompió (ERR-213) con tests permanentes
- [x] 6. Textos nuevos de 027 y 028 aprobados por el usuario (16/12)
- [x] 7. Desplegado el 16/12 (1924ba5) con todo lo pendiente: cargas, resultados, estados, facturas y chat
- [x] 8. El usuario probó por WhatsApp el 16/12 (pedido P-2026-035) y quedó conforme. Borrador 33051 en Alegra: IVA y
      total exactos, primera comprobación real de la decisión 025
- [x] 8b. ERR-214, salió al releer esa charla: «los mismos análisis» perdía el agregado. Corregido en local
- [ ] 8c. Con OK: desplegar ERR-214 y limpiar la prueba (órdenes 047 y 048, borrador 33051, teléfono guardado)
- [x] 8d. ERR-215 y ERR-216 corregidos en local (17/12, decisión 029): mensajes nuevos con Luna 478 de 480 (dos tandas de 240)
- [x] 8e. Órdenes de prueba 047 y 048 canceladas
- [ ] 8f. Con OK: desplegar y probar por WhatsApp una orden con cambios y una corrección sobre una orden registrada
- [ ] 8g. Preguntar a A3: si piden un análisis que el perfil ya trae, ¿se cobra aparte? (hoy sí)
- [ ] 9. El push apagó `ALEGRA_EMISSION_ENABLED` (Render aplica `render.yaml`, que dice `false`): con OK, volver a
      encenderla y que `render.yaml` deje de pisarla
- **Resultado (16/12):** suite 3507; con Luna, 22 de 23 charlas difíciles sin tropiezos en la última ronda. Gasto: US$4,30.
