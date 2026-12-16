# 028 — Decirle al modelo qué se preguntó, y contestar más rápido

**Fecha:** 2026-12-16 · **Estado:** desplegado el 16/12 (1924ba5); textos aprobados · **Origen:** pedido del usuario
(«romperlo como lo rompen estos clientes», con hasta US$5 de GPT-6 Luna) · **Cierra:** ERR-213

## Problema

La decisión 027 se probó sin el modelo real. Con Luna aparecieron tres cosas:

1. El modelo recibía la fase y los datos, pero no **qué se le acababa de preguntar** al cliente. Los clientes
   contestan con una palabra (mediana real: 1; 90 % con 3 o menos), y «5 A», «ok» o «Agregar coprológico» sin la
   pregunta no dicen nada. La etiqueta salía bien el 77 % de las veces.
2. Reglas antiguas, también en producción, sumaban análisis que nadie pidió o perdían una orden (ERR-213).
3. La espera: 8 de los 10 segundos que tarda el bot son para ver si el cliente sigue escribiendo, aunque haya
   contestado «1» a una pregunta con opciones.

## Decisión

1. **Pregunta abierta** (`app/pregunta_abierta.py`): se arma desde el ESTADO y va pegada al mensaje del cliente, con
   la forma corta en que se contesta cada paso. No decide nada: solo se lo cuenta al modelo.
2. **Espera corta** (`app/espera.py`): 1,5 s si contesta con el número de una opción que el bot acaba de mostrar. No es
   cero por ERR-082 («1 / 1 / 2»). Si hay una ráfaga abierta o un turno en curso, se espera lo de siempre.
3. **Instrucciones marcadas para reutilizar** (`app/services/ai.py`): desde GPT-5.6 solo se reutiliza lo marcado. El
   turno cuesta unas 8 veces menos; no lo hace más rápido.
4. **Respuesta prioritaria** (`OPENAI_SERVICE_TIER=priority`): cuesta el doble y baja la mediana de unos 4 a 2 s.
5. **Dos pacientes en un mensaje son dos órdenes:** se empieza por el primero y se le dice.
6. **Una pregunta al costado se contesta y se vuelve a lo que estaba pendiente**, en todos los pasos. Antes, con la
   orden registrada, se derivaba a un asesor o se pedía otra vez el médico.

## Medido con GPT-6 Luna (16/12, clientes inventados, unos US$4,30)

| | Antes (027) | Después (028) |
|---|---|---|
| Lectura de la etiqueta | 77 % | 244 de 246 |
| Resultado final del turno | 146 de 166 (88 %) | 248 de 249 |
| Las mismas 6 charlas difíciles, perfectas | 1 | 6 |
| Respuesta del modelo (mediana) | 2,7 s | 1,9 s |
| Costo por mensaje | — | unos US$0,0007 |

El examen se usó para corregir, así que no es independiente. Sí lo es la última ronda, con charlas nuevas sobre el código
final: 22 de 23 sin ningún tropiezo, 826 mensajes y 45 órdenes. En la otra el bot contestó bien y se trabó el cliente
simulado.

## Descartado

- Cambiar el orden del schema para que el dato salga antes que la etiqueta: se dejó, pero no midió diferencia.
- Contestar al instante a toda opción numerada: volvería ERR-082.

## Límites

- No se probó por WhatsApp ni con personas de A3: los clientes difíciles son guiones y otra IA.
- «Ya» suelto puede quedar como nombre del paciente; se ve y se corrige en el resumen.
- Después de derivar a un cliente nuevo, el bot sigue callado hasta que lo atiende una persona.
- Dos mensajes de la misma charla en paralelo siguen sin candado (decisión del 26/10).

## Volver atrás

`MESSAGE_DEBOUNCE_OPTION_SECONDS=0` apaga la espera corta y `OPENAI_SERVICE_TIER=default` la respuesta prioritaria.

## Cómo se prueba

`tests/test_romper_el_chat.py` (41 de sus 62 casos fallan en la versión anterior) y
`tests/test_pregunta_abierta_y_espera.py`.
