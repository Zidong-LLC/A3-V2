# 019 — Emparejamiento automático con Anarvet y aviso en la orden

**Fecha:** 2026-12-11 · **Decide:** el usuario («podemos hacer el emparejamiento como vos decís»,
«lo de actualización, emparejamiento automático y demás también me parece bien»), tras la
verificación de qué quedaba por automatizar.

## Por qué

Las etapas «En laboratorio» y «Resultado listo» (decisión 018) solo avanzan si el código de
cliente de Anarvet está emparejado con su ficha (`anarvet_client_map.client_id`). El emparejamiento
automático existía, pero solo corría cuando alguien apretaba el botón en Clientes de Anarvet. El
11/12 había 167 códigos pendientes, y 121 tenían el mismo nombre exacto que una ficha nuestra: nadie
había vuelto a apretar el botón desde que esos códigos aparecieron.

Además, Varvet (el único cliente real que pidió por la plataforma en los últimos dos meses) figura en
Anarvet con el código 75 «Emergencias Veterinarias Integrales», que está emparejado con OTRA ficha de
ese nombre. Sus órdenes no avanzan solas hasta que A3 resuelva la ficha duplicada.

## Qué cambia

- **`app/anarvet_automatch.py`**: el criterio del botón (`anarvet_map.planificar`) en una función que
  nunca lanza. El criterio no cambia: solo asigna cuando el nombre normalizado apunta a UN cliente
  activo, o a duplicados del mismo NIT; con dos candidatos distintos no elige. Solo mira códigos
  pendientes: lo que una persona emparejó a mano o marcó como «no es cliente» no se toca.
- **Corre en cada sync** (cron horario y botón «Sincronizar»), ANTES del cruce de etapas: una
  veterinaria recién emparejada avanza sus órdenes en la misma corrida. La respuesta del sync trae
  `emparejamiento` con los conteos.
- **Aviso en Pedidos**: una orden que todavía espera al laboratorio (de «Recibida» a «En
  laboratorio») cuyo cliente no tiene código de Anarvet muestra «Sin código de Anarvet», con enlace a
  Clientes de Anarvet. Si el mapa no se puede leer, no se marca nada.
- El botón «Emparejar automáticamente» sigue existiendo, para no esperar a la próxima hora.

## Lo que sigue a mano

- Los ambiguos (dos fichas posibles, 3 el 11/12) y las fichas duplicadas como la de Varvet: las
  decide A3 en Clientes de Anarvet.
- Cargar la orden en Anarvet y subir el PDF: a mano por decisión de A3. Subido el PDF, lo demás es
  automático (decisión 018).

## Riesgo

Un emparejamiento errado mostraría los resultados de un paciente a la veterinaria equivocada. Por
eso se reusa el mismo criterio estricto del botón, ya en uso desde la Fase 2: el cambio es cuándo
corre, no qué decide. Publicar un informe sigue siendo una decisión de una persona.
