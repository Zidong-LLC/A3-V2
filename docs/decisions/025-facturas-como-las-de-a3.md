# 025 — Las facturas de la plataforma salen como las que hace A3, listas para emitirse solas

**Fecha:** 2026-12-15 · **Estado:** aceptada, sin desplegar · **Origen:** reunión con A3 del 11/12
(38:10: «automático para todos. Y si es el caso, nosotros hacemos nota de crédito»; 34:26: «no lo
quisimos activar hasta que realmente lo vayamos a usar») · **Completa:** 009, 016 y 017

## Problema

Antes de encender la emisión automática se comparó, en solo lectura, lo que arma la plataforma con
lo que A3 emite de verdad (7.272 documentos desde el 01/10). Los borradores no se podían emitir:

1. **Iban sin IVA.** A3 factura todos los análisis con IVA del 19 % incluido en el precio.
2. **13 de 33 líneas apuntaban a otro producto de Alegra** (ERR-208).
3. Un pedido cerrado por el chat no llamaba a la emisión automática: solo lo hacían el portal, el
   dashboard y el cierre por inactividad.
4. Una factura recién emitida seguía viéndose como borrador hasta la sincronización de cada hora.

## Decisión

1. **El precio del catálogo es con IVA incluido.** La línea va con el precio base (precio ÷ 1,19, con
   seis decimales) y el impuesto que ese producto ya tiene en Alegra. El total es el mismo que se le
   cotizó al cliente. Un producto que en Alegra no lleva IVA va sin IVA.
2. **Los productos y los contactos se buscan por coincidencia completa.** Alegra busca «contiene»: se
   recorren sus páginas y solo vale el código o el NIT idéntico; primero el activo.
3. **Un NIT que no es un NIT** («1-R», con letras o de menos de seis dígitos) no crea un contacto: el
   pedido queda sin factura y el aviso dice qué corregir.
4. **La emisión relee el borrador y se niega si algún análisis va sin IVA.** Eso frena también los
   26 borradores anteriores a esta decisión: los corrige o los borra una persona en Alegra.
5. El pedido cerrado por el chat también programa la emisión. Ningún mensaje del chat cambia.
6. Al emitir se guarda la copia local en el momento: «Facturada» se ve enseguida.

## Comprobado

- La fórmula reproduce el total de los 7.272 documentos reales con 0 de diferencia.
- Los 26 pedidos reales, rearmados sin enviar nada: 25 dan el mismo total, el producto correcto y el
  IVA; el otro es una prueba del 17/11 cuya solicitud ya no existe.
- **Sin probar:** crear un borrador nuevo y emitir de verdad. Es la primera emisión acompañada.

## Para pasar a «Automática para todos»

1. Desplegar. 2. Un pedido de prueba y mirar el borrador en Alegra. 3. Primera emisión acompañada
(confirmar que el correo le llega al cliente). 4. A3 elige «todos» en Facturación el día que empiece
a usar la plataforma. Cambiar el modo no emite los borradores viejos.

Lo que A3 tiene que resolver antes:

- **Numeración:** cada borrador ocupa un consecutivo. Quedan unos 3.000 de la resolución vigente: con
  300 órdenes por día alcanzan para unos 10 días.
- **Descuentos:** A3 factura con 8 % o 10 % menos a un grupo de clientes; la plataforma cobra el precio
  del catálogo.
- **Consumidor Final:** hay clientes que A3 factura así y en la plataforma figuran con su NIT. Lo decide
  la casilla «Factura electrónica» de cada ficha.
- **Tiquete POS:** hoy casi todo lo de contraentrega sale como tiquete POS; la plataforma hace factura
  electrónica para todos.
- **Fichas con NIT inventado o vacío:** no se pueden facturar hasta corregirlas.
