# A3 Laboratorio Veterinario — Reglas de trabajo

> Leer este archivo PRIMERO antes de cualquier tarea.

---

## ⛔ Cuenta real de Alegra y datos (NO NEGOCIABLE)

> Leer `docs/guardrails-entorno-y-datos.md` antes de tocar facturación o datos.
> - **Alegra apunta a la CUENTA REAL del cliente** (desde 2026-08-27). **NADA emite solo a la
>   DIAN**: el bot, el portal y los crons solo crean BORRADORES (`ALEGRA_PRODUCTION=false`).
>   Emitir es un acto de una persona con el botón «Emitir a la DIAN» y solo con
>   `ALEGRA_EMISSION_ENABLED=true`, que nace apagado (decisión 016). Desde el 25/11 existe además
>   la emisión AUTOMÁTICA de pedidos confirmados (decisión 017): el modo (manual / algunos
>   clientes / todos) lo elige A3 en Facturación y nace en manual. **Nunca emitir para probar**
>   ni encender `ALEGRA_EMISSION_ENABLED` ni cambiar ese modo sin OK explícito. No crear facturas ni contactos sin avisar antes;
>   verificar en solo lectura. No borrar ni modificar lo que ya existe en la cuenta.
> - **A nombre de quién factura** lo decide `clients.electronic_invoice`: si es `false`, va a
>   Consumidor Final con el nombre en las notas (`app/billing.py::invoice_target`).
> - **La base ya existe y está completa** (Supabase, 861 clientes tras la limpieza del 29/10 —ERR-188—, catálogo con precios
>   reales, 41.296 informes de Anarvet en el espejo). Verificar antes de asumir que falta un dato. Los
>   datos transaccionales de prueba se limpiaron el 2026-08-27 (respaldo en `data/backups/`).
>   Credenciales solo en `.env`.

---

## Sesión local de desarrollo

> Al iniciar cualquier sesión de trabajo leer `docs/runbooks/sesion-local.md`.
> ngrok genera una URL nueva cada vez — hay que actualizar Telegram y Chatwoot
> antes de probar cualquier cosa. El runbook tiene todos los pasos y datos.

---

## Workflow de trabajo

### ⛔ No tocar el flujo conversacional sin avisar (NO NEGOCIABLE)
> El flujo conversacional ya funciona en su gran mayoría. Cada paso/proceso aprobado está
> documentado en `docs/contrato-flujo-conversacional.md` (fuente única de verdad).
> - **ANTES de modificar cualquier paso del flujo**, avisar al usuario: "voy a tocar X, por
>   esto", y esperar su OK explícito. No editar y después contar.
> - **Un paso marcado ✅ APROBADO no se toca** salvo pedido directo del usuario.
> - **No rediseñar un paso aprobado como efecto colateral de arreglar otro.** Si arreglar un
>   bug obliga a tocar un paso aprobado, PARAR y avisar primero.
> - **Cambios mínimos y localizados:** un fix toca el paso reportado, no encadena ediciones
>   en pasos vecinos que ya estaban bien.
> - Si no sabés si un paso está bien o mal, **preguntar** ("¿este paso está bien?") y marcar
>   el estado en el contrato antes de avanzar.

### Modo Plan por defecto
- Entrar en modo plan para cualquier tarea no trivial (3+ pasos o decisiones arquitectónicas)
- Si algo se descarrila, PARAR y re-planificar — no seguir empujando
- Escribir specs detallados antes de implementar para reducir ambigüedad

### Gestión de tareas
1. Escribir el plan en `tasks/todo.md` con ítems marcables
2. Verificar el plan antes de empezar la implementación
3. Marcar ítems completos a medida que avanza
4. Resumen de alto nivel en cada paso
5. Agregar sección de resultados al `tasks/todo.md`
6. Actualizar `tasks/lessons.md` después de cada corrección del usuario
7. Registrar TODO bug conversacional en `tasks/errores-soluciones.md` (bitácora central de errores): síntoma, causa raíz, solución, tests y estado. Es la fuente única; sin actualizarla el bug no se considera cerrado (ver `docs/decisions/007-error-solution-log.md`).

### Subagentes
- Usar subagentes para investigación, exploración y análisis paralelo
- Un subagente = una tarea enfocada
- Mantener limpia la ventana de contexto principal

### Verificación antes de marcar completo
- Nunca marcar una tarea como completa sin demostrar que funciona
- Preguntarse: "¿Un desarrollador senior aprobaría esto?"
- Correr tests, revisar logs, demostrar correctitud

### Auto-mejora
- Al INICIO de cada sesión: revisar `tasks/errores-soluciones.md` (bitácora central de errores) y `tasks/lessons.md` para no repetir errores ya resueltos ni reabrir los que están en monitoreo.
- Después de CUALQUIER corrección del usuario: actualizar `tasks/lessons.md` con el patrón
- Escribir reglas para prevenir el mismo error en el futuro
- Revisar lessons al inicio de cada sesión

### Corrección de bugs autónoma
- Cuando se reporta un bug: simplemente arreglarlo. No pedir orientación paso a paso.
- Señalar logs, errores, tests fallidos — luego resolverlos

### Elegancia balanceada
- Para cambios no triviales: pausar y preguntar "¿hay una forma más elegante?"
- Omitir esto para fixes simples y obvios — no sobre-ingeniería

---

## Reglas de colaboración

### Siempre responder en español
Todas las explicaciones, respuestas y mensajes al usuario deben ser en español claro.

### Pensar antes de codificar
Escribir 2–3 párrafos de razonamiento antes de empezar a implementar cualquier cosa.

### Código simple y pequeño
- Archivos < 200 líneas, una responsabilidad por archivo
- Empezar minimal, agregar complejidad solo si es estrictamente necesario
- Si el plan tiene más de 5 archivos, replantear

### Implementar en pasos pequeños
Construir y probar incrementalmente. Cada feature o fix debe funcionar antes de continuar.

### Cambios mínimos al corregir errores
Modificar la menor cantidad de líneas posible. Explicar el problema en español antes de tocar el código.

---

## Contexto del proyecto

**A3 Laboratorio Veterinario** — laboratorio de análisis clínico veterinario en Bogotá. Atiende clínicas y veterinarias por Telegram directo y por Telegram vía Chatwoot.

El agente hace exactamente 4 cosas:
1. Programar recogida de muestras
2. Consultar resultados
3. Pagos/facturación → **siempre escala a contabilidad**
4. Cliente nuevo → **siempre escala a recepción**

### Stack (no cambiar)
- Python 3.12+ + Flask
- Supabase (PostgreSQL) — modelo de datos existente, no modificar
- OpenAI API (gpt-6-luna, siempre con `reasoning_effort="none"` — decisión 027)
- Telegram Bot API + Chatwoot Agent Bot
- Render

### Arquitectura objetivo
```
app/main.py          — Flask + webhooks Telegram/Chatwoot
app/agent.py         — process_turn() como función central con guardrails determinísticos
app/prompt.py        — System prompt
app/schema.py        — JSON schema OpenAI amplio (estado actual)
app/rules.py         — Reglas de negocio
app/config.py        — Variables de entorno
app/services/        — ai.py, db.py, telegram.py, chatwoot.py
```

### Reglas de negocio invariantes
1. Corte a las 17:30 → siguiente día hábil + 1
2. Motorizado asignado determinista (tabla `client_courier_assignment`)
3. Alta de cliente: siempre escala, el bot nunca registra
4. Contabilidad: siempre escala
5. Identificar al cliente antes de registrar cualquier solicitud

### Alcance vigente (actualizado 2026-08-31)
Dentro y FUNCIONANDO: dashboard operativo completo (10 secciones; Solicitudes y Pedidos se unieron el 29/10, ERR-194), portal de clientes,
espejo de Anarvet (decisión 013), consulta de resultados por chat CON envío del PDF,
avisos automáticos (motorizado por Chatwoot, cliente por su canal) y facturación en
borradores por pedido. WhatsApp: el código está listo (migración 031, ERR-177); solo
falta la cuenta Business de A3 y conectar el número a Chatwoot.
Desde la propuesta del 28/09 (en curso, noviembre): autorización de datos por WhatsApp, pago en
línea con Wompi por pedido y emisión ante la DIAN con botón (decisión 016, apagada por defecto).
Fuera de alcance: emisión AUTOMÁTICA a la DIAN, adjuntos en el chat, audio/voz, roles
adicionales (acta data/acta-cierre-a3-20260831.pdf).

---

## Por qué se reinició el proyecto

El agente anterior falló por:
- Las fases rígidas rompían el flujo; el estado actual usa `fase_0_bienvenida` a `fase_7_escalado` con guardrails determinísticos.
- El JSON schema volvió a crecer por la orden de servicio; no ampliarlo sin pruebas de regresión.
- Lógica fragmentada en archivos de 307 KB → objetivo vigente: refactor por comportamiento probado, no por tamaño ideal.
- Sonaba como formulario/robot → debe sonar humano, colombiano, cercano

**La lección central: simplicidad técnica sobre completitud de schema.**
