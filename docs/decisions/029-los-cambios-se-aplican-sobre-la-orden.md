# 029 — Los cambios de análisis se aplican sobre la orden guardada

**Fecha:** 2026-12-17 · **Estado:** en commit local, sin desplegar · **Origen:** pedido del usuario («mejorémoslo» para
pedidos complejos, con US$5 más de GPT-6 Luna) · **Cierra:** ERR-215 y ERR-216

## Problema

Ante «agrega 1101» el modelo devuelve solo el cambio y las reglas lo tomaban como la lista completa: de 195 pedidos sobre
análisis quedaron bien 99 (ERR-215). Además, cada carril leía los nombres con sus propias palabras.

## Decisión

1. **Una sola lectura del mensaje** (`lectura_catalogo.py`): todos los análisis y perfiles que nombra, con su lugar. Un
   nombre con varias posibilidades no se elige: se muestra el menú.
2. **Entra o sale lo dice primero el modelo**, y la forma de la frase es la red (`sentido_analisis.py`).
3. **El cambio se aplica a la orden guardada** (`cambios_analisis.py`, `orden_analisis.py`). Lo que nadie nombró no se toca,
   salvo «solo X» o «cambia el perfil por Y». Del perfil solo se resta lo que el perfil trae.
4. **Qué se contesta** lo decide `turno_analisis.py`: una pregunta se contesta con el precio o la muestra del catálogo y no
   mueve la orden; si el mensaje trae además otro dato, se toman los dos.
5. **Una orden ya registrada del pedido abierto** se puede corregir (`cambio_registrada.py`): muestra cómo quedaría y
   guarda solo con el sí. Con varios pacientes nombrados, si no está claro, pregunta cuál.

## Medido con GPT-6 Luna

| | Antes | Después |
|---|---|---|
| Pedidos sobre análisis en charlas de 2 a 4 órdenes | 99 de 195 | 185 de 185 (las mismas 28 charlas); 188 de 189 (24 nuevas) |
| Órdenes con el total mal | 6 de 77 | 0 de 75; 0 de 71 (nuevas) |
| Bancos anteriores: charlas difíciles y respuestas cortas | — | 24 de 24 y 83 de 83 |
| Mensajes enredados escritos por otra IA, nunca vistos | — | 478 de 480 (dos tandas de 240) |
| Lecturas de la base al agregar un análisis | 7 | 3 |

Sobre lo grabado, el modelo solo acierta menos que la combinación: la red salvó unas 75 lecturas de más de 2.000.

## Descartado

- Creerle siempre al modelo: calla o repite la lista entera justo en los mensajes largos.
- Cobrar o no un análisis que el perfil ya trae: hoy se cobra aparte si lo piden. Es una decisión de precio de A3.

## Límites

- Guardar de verdad sobre una orden registrada se probó con las escrituras interceptadas, no en la base. Tampoco se probó
  por WhatsApp.
- Un mensaje que se contradice a sí mismo puede quedar mal; el resumen lo muestra antes de confirmar.
