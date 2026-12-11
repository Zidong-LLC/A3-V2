# 021 — «Marcar cobrado» de contraentrega por administración

**Fecha:** 2026-12-11 · **Decide:** el usuario, en la hoja de aprobación «Proceso A3 y propuestas»
(propuesta 3: Sí). Antes, de viva voz: «con algún botón de que cobré… pero no se lo pongas a cargo del
motorizado porque nunca va a apretar el botón… que lo gestionen ellos en la plataforma manualmente.
La administración».

## Por qué

En los últimos 90 días, 11 de 24 pedidos fueron contraentrega. El efectivo que cobra el motorizado
no quedaba registrado en ningún lado: ni en la plataforma ni en Alegra (contabilidad lo cargaba a
mano). El pago en línea ya entra solo en Alegra desde la decisión 018.

## Qué cambia

- **Migración 043**: `pedidos.cobrado_at`, `cobrado_por`, `cobrado_monto` (pesos) y `cobro_alegra_id`.
  Solo columnas nulas; aplicada el 11/12.
- **Pedidos**: cada pedido contraentrega cerrado muestra «Sin cobrar» o «✓ Cobrado $X · quién ·
  cuándo». Quien gestiona Facturación ve un campo de monto (vacío = el total del pedido) y «Marcar
  cobrado»; los demás perfiles solo ven el estado. El motorizado no hace nada nuevo.
- **Endpoints** (`app/dashboard_cobro.py`): `pedido-cobrado` (marca; si dos personas marcan a la vez
  gana una) y `pedido-cobrado-deshacer` (solo mientras el pago no entró en Alegra; después se anula
  allá). Los dos quedan en el historial.
- **Alegra** (`app/pago_alegra.py`): el mismo mecanismo del pago de Wompi. Con la factura EMITIDA y
  `ALEGRA_CUENTA_EFECTIVO` configurada, crea el pago en efectivo (`paymentMethod: cash`) contra la
  factura por lo que falte cobrar, y guarda su id en el pedido. Si la factura todavía es borrador, el
  pago entra al emitirse. Nunca registra dos veces (saldo > 0 y el id guardado).

## Qué falta de A3

`ALEGRA_CUENTA_EFECTIVO`: en qué cuenta de Alegra entra ese efectivo. En la cuenta real hay «Caja
general», «Caja chica» y diez «Efectivo POS - Terminal …», y los pagos en efectivo que A3 registra a
mano hoy están repartidos entre las terminales, así que no se puede adivinar. Sin la variable, la
marca queda solo en la plataforma y contabilidad sigue registrando en Alegra como hoy.
