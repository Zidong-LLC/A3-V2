# 020 — Cobertura abierta: ningún cliente queda afuera de la pantalla

**Fecha:** 2026-12-11 · **Decide:** el usuario, en la hoja de aprobación «Proceso A3 y propuestas»
(propuesta 2: Sí; 2b sin marcar, se toma la recomendada: No). Antes lo había pedido de viva voz: «si lo
tienen como cliente, sea cual sea la dirección, está bajo su jurisdicción»; «que la plataforma no lo
niegue, no lo rechace ni deje de mostrarlo»; A3 elige el motorizado «al menos la primera vez».

## Por qué

La pantalla de Cobertura (Motorizados) solo contaba a quien caía en una localidad de Bogotá o en un
municipio cargado. El 11/12 no mostraba a 493 de 887 clientes (361 activos): 472 dicen «Bogotá» o no
tienen ciudad y su dirección es solo nomenclatura, sin barrio; el resto trae un barrio escrito en la
ciudad o es de un lugar que nadie cargó (Pitalito, La Mesa, Chocontá, Charalá). Y elegir motorizado
para un lugar así devolvía 400.

## Qué cambia

- **`app/cobertura_abierta.py`** (puro, sin I/O) reparte a los que la cascada de zonas no ubicó:
  - **Lugar nuevo**: ciudad que no es Bogotá → fila propia con el nombre como está escrito. Al
    elegirle motorizado, el endpoint de asignación crea el municipio (`coverage_municipalities`) y la
    cobertura: desde ahí el bot lo reconoce y los pedidos siguientes salen solos. Si el nombre parece
    un barrio de Bogotá («Américas», «Tintal»), la fila dice «¿Barrio de Bogotá?» para que A3 corrija
    la ficha en vez de crear un municipio.
  - **Localidad aproximada**: Bogotá con dirección legible → la localidad de los clientes vecinos ya
    ubicados (grilla calle × carrera). Se muestra como «+N aprox.» y **nunca asigna motorizado** (2b).
  - **Sin zona reconocida**: el resto, con enlace a Clientes «Sin zona» para completar la ficha.
- **El bot** (`zone_routing`/`territory`) lee también la zona «7.0» como zona 7 y la localidad escrita
  dentro de la ciudad («Bosa Laureles», «Roma Kennedy»). Medido: resuelve 109 de los 416 activos sin
  motorizado propio (antes 107). La ganancia grande es de visibilidad, no de asignación.
- No escribe en las fichas de los clientes ni necesita migración.

## Medición honesta de la aproximación

Dejando afuera a cada uno de los 320 clientes ubicados con dirección legible: con 4 de 5 vecinos de
acuerdo se aproxima al 47 % y acierta la localidad 83 % (la zona 86 %); con 3 de 5 se aproxima al 76 %
pero acierta 68 %. Se eligió 4 de 5. En la hoja de aprobación se había dicho «85-90 %»: la medición
de esa mañana usaba otras etiquetas; la de esta decisión es la de la pantalla real.

Resultado en la base real (11/12): 187 aproximados, 19 en 18 lugares nuevos (5 parecen barrios),
285 sin zona reconocida.

## Riesgos

- Un lugar nuevo con motorizado se vuelve municipio: si su nombre aparece en la dirección de otro
  cliente que Bogotá no reconoce, ese cliente también va a ese motorizado (misma regla que los
  municipios de hoy).
- La aproximación se equivoca 1 de cada 6 veces: por eso solo se muestra.
