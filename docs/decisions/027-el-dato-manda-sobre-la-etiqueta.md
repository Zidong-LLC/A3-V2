# 027 — El dato del cliente manda sobre la etiqueta del modelo, y de todo paso se puede salir

**Fecha:** 2026-12-16 · **Estado:** en local, sin desplegar; textos nuevos por aprobar · **Origen:** pedido del
usuario («no se van pisando», «que haya forma de cancelar», GPT-6 Luna) · **Cierra:** ERR-210, ERR-211 y ERR-212

## Problema

El modelo devuelve por turno los datos que captó y una etiqueta (intención + señal). Si se contradicen, las reglas
le creían a la etiqueta: el cliente contestaba «Persa» a «¿cuál es la raza?» y, si la etiqueta decía «cancelar», se
borraba la orden. Con un modelo simulado que capta bien y etiqueta mal, 110 de 272 combinaciones hacían algo que
nadie pidió. Y «cancelar», «menú» o «volver» quedaban guardados como el médico, el paciente o la raza: 154 de 294.

## Decisión

1. **Un control antes de todas las reglas** (`app/coherencia.py`), sin mover ni borrar ninguna. Si el cliente
   contestó lo que se le preguntó y no dijo nada de irse a otro lado, el turno vale como respuesta.
2. **«Cancelar» sin respaldo en el mensaje se pregunta antes de borrar.** Con respaldo, descarta como siempre.
3. **Otro servicio por una palabra suelta que no lo dice:** se repregunta una vez; a la segunda se le cree al modelo.
4. **Salidas en cualquier paso** (`app/salidas.py`), solo si el mensaje no dice nada más: *cancelar* descarta la
   orden y conserva cliente, médico y dirección; *menú* vuelve al menú; *volver* o *me equivoqué* retrocede un
   dato. Con la orden casi lista, «cancelar» a secas se confirma, porque en Colombia también es pagar. Con la orden
   registrada se repite la pregunta, y «anular» sigue yendo a operaciones.
5. **Corregir un dato desde el resumen vuelve a mostrar el resumen.**
6. **Un dato que viene con una pregunta no se pierde** («Persa, ¿a qué hora pasan?»).
7. **Modelo GPT-6 Luna** con `reasoning_effort="none"` (variable `OPENAI_REASONING_EFFORT`): sin ese parámetro razona
   en «medium» y rechaza `temperature` con error 400.

## Descartado

- Reordenar las reglas o unirlas: se intentó tres veces y trajo regresiones (ERR-070, 072, 144).
- Más listas de palabras para adivinar qué quiso el cliente (ERR-073, 198, 207). Las de `coherencia.py` solo
  comprueban si la etiqueta del modelo tiene algún respaldo en el mensaje.

## Límites

- Un control no arregla un dato mal captado: si el modelo entiende otra raza, queda esa raza hasta el resumen.
- No se probó con el modelo real ni por WhatsApp. No está demostrado que Luna entienda mejor o responda más rápido que
  el modelo anterior; sí que cuesta menos por token.
- Dos turnos de la misma charla en paralelo siguen sin candado (decisión del usuario, 26/10).

## Volver atrás

`OPENAI_MODEL=gpt-5.4-mini` en Render. El control y las salidas no dependen del modelo.

## Cómo se prueba

`tests/test_coherencia_y_salidas.py`: cada paso con la respuesta correcta y todas las etiquetas equivocadas, y cada
salida en cada paso con tres lecturas distintas.
