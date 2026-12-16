# 026 — Lo que el bot acaba de preguntar manda sobre lo que el modelo interpreta

**Fecha:** 2026-12-15 · **Estado:** aceptada, sin desplegar · **Origen:** pedido del usuario tras la reunión
con A3 del 11/12 («no podemos dejar que siga fallando») · **Cierra:** ERR-207 y ERR-209

## Problema

Se leyeron las tres charlas guardadas (03/11 a 11/12). Cuando el cliente elegía «1», el bot convertía el
número en una frase y le pedía al modelo que adivinara qué quería decir. Después, reglas generales competían
por esa respuesta antes que la propia pregunta. Con un modelo simulado que lee mal a propósito, de 182
combinaciones de opción × intención, hasta 55 hacían algo distinto de lo elegido.

## Decisión

1. **Una opción elegida no pasa por el modelo.** Cada opción tiene su intención fija
   (`opciones_cerradas.SENAL`). Vale el número, «la primera», «uno», 1️⃣ o el texto de la opción. Un número que
   no está en la lista repite la pregunta.
2. **La señal del modelo sola no registra una orden** cuando se está hablando del análisis. Pedir otra orden
   con palabras sigue registrando la actual (ERR-117 no cambia).
3. **Siempre hay salida.** Con la orden nueva vacía, «no más órdenes», «eso es todo», «pagar» o «cancelar»
   llevan al pago; un «no» solo repregunta.
4. **La fecha de toma y la observación no se inventan:** si el bot no las preguntó y el cliente no las escribió,
   se descartan y se preguntan.
5. **El número de WhatsApp identifica a la veterinaria** para programar. Se guarda al registrar una orden
   (`client_phones`, migración 045); si no está, se usa el teléfono de la ficha cuando es de una sola. Para
   resultados se siguen pidiendo nombre y NIT.
6. Cada turno guarda cómo se entendió (fase, intención, señal, si eligió opción), sin texto del cliente.

## Descartado

- Otro ajuste de palabras solo para ERR-207: es lo que se venía haciendo y la falla reaparecía en otra pregunta.
- Sacar el modelo del flujo: sigue leyendo todo lo que el cliente escribe con sus palabras.

## Cómo se prueba

`tests/simulador_charla.py` corre la charla completa con memoria y un modelo que el test hace equivocarse.
`tests/test_opciones_sin_adivinar.py`, `tests/test_charlas_de_a3.py`, `tests/test_telefono_cliente.py`.
Falta la prueba con el modelo real y por WhatsApp.
