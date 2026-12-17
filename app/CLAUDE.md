# Módulo: app/

## Responsabilidad

Contiene la lógica del agente conversacional A3. El estado actual prioriza estabilidad de flujos; el refactor debe hacerse por comportamiento probado.

## Mapa de archivos

| Archivo | Responsabilidad | Límite |
|---|---|---|
| `main.py` | Flask app, webhooks Telegram/Chatwoot, `/health` | ~120 líneas |
| `agent.py` | `process_turn()` — orquesta un turno completo y guardrails | grande; refactor pendiente |
| `prompt.py` | System prompt de OpenAI (tono, intenciones y reglas) | grande; mantener sincronizado con guardrails |
| `schema.py` | JSON schema amplio para structured output de OpenAI | ~95 líneas |
| `rules.py` | Lógica de negocio pura sin I/O (corte, motorizado) | < 100 líneas |
| `coherencia.py` | Antes de las reglas: el dato del cliente manda sobre la etiqueta del modelo (decisión 027) | ~230 líneas |
| `pregunta_abierta.py` | Le dice al modelo qué pregunta está contestando el cliente (decisión 028) | < 200 líneas |
| `mismos_analisis.py` | «Los mismos análisis»: copia la orden anterior del pedido, sin pasar por el modelo (ERR-214) | < 150 líneas |
| `turno_analisis.py` | El turno que agrega, quita, cambia o copia análisis: si lo es y qué se contesta (decisión 029) | < 200 líneas |
| `cambios_analisis.py` | El cálculo: lo que dijo el cliente aplicado sobre la orden guardada | ~210 líneas |
| `lectura_catalogo.py` | Qué análisis y perfiles nombra un mensaje, todos y en orden | ~260 líneas |
| `sentido_analisis.py` | Si cada uno entra, sale o queda, por la frase: red del modelo | < 200 líneas |
| `orden_analisis.py` | Leer y mover los análisis de una orden (sueltos, perfil, adicionales) | ~110 líneas |
| `cambio_registrada.py` | Corregir análisis de una orden ya registrada del pedido abierto, con el sí del cliente | < 200 líneas |
| `espera.py` | Cuánto esperar antes de contestar: menos si eligió una opción numerada | < 50 líneas |
| `salidas.py` | Cancelar, menú y volver en cualquier paso | < 200 líneas |
| `config.py` | Lee y valida variables de entorno | < 50 líneas |

## Invariantes

- `main.py` no importa `openai`, `supabase` ni lógica de negocio directamente
- `rules.py` no hace I/O — funciones puras, testeables sin mocks
- `schema.py` no debe ampliarse sin prueba de regresión; el schema actual ya es amplio
- `prompt.py` no incluye la definición del JSON schema (eso va en `schema.py`)

## Dependencias entre archivos

```
main.py → agent.py
agent.py → prompt.py, schema.py, rules.py, services/*
rules.py → config.py (solo constantes, no queries)
config.py → (solo os.environ)
```

## Convenciones

- Variables de dominio de negocio: nombres en español cuando es natural
  (`clinic_name`, `motorizado`, no `messenger`)
- Errores de servicios externos: loggear y propagar — nunca fallar silenciosamente
- Timezone: siempre `America/Bogota` (UTC-5). Nunca datetime naïve.
