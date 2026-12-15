# 024 — Cuatro etapas a la vista, «Facturada» al lado y «Sin motorizado» automático

**Fecha:** 2026-12-15 · **Estado:** aceptada · **Origen:** reunión con A3 del 11/12 (38:27–41:03) ·
**Enmienda:** 018

## Problema

El selector de Pedidos ofrecía nueve estados y A3 pidió quedarse solo con lo que necesita: que se
recogió, que llegó al laboratorio, que está facturado y que el resultado está en la web, sin
marcarlo a mano en 300 órdenes por día. Además tres cosas no se movían solas: una orden a la que se
le asignaba motorizado seguía «Sin motorizado», una que lo perdía seguía «Programada», y el Panel y
Operación contaban las altas de clientes como órdenes.

## Decisión

| Etapa que se ve | Valores guardados | Cambia sola cuando |
|---|---|---|
| Programada | `assigned`, `received`, `on_route` | Se crea la orden con motorizado, o se le asigna uno |
| Recogida | `picked_up` | El motorizado toca «Recogí» en su chat |
| En laboratorio | `in_lab`, `processed` | Anarvet registra la muestra (lectura cada hora) |
| Resultado en línea | `sent` | Se comparte el PDF de la orden |

1. Los valores de la base no cambian (sin migración). `app/estados.py` dice en qué etapa se ve cada
   uno; todas las pantallas, los filtros y el portal leen de ahí. `processed` se sigue guardando:
   ata el PDF a su orden y mide los tiempos.
2. «Sin motorizado» es un aviso que se pone y se saca solo: con motorizado la orden queda
   «Programada» y con fecha; sin él, vuelve al aviso. Lo ya recogido no se mueve.
3. **«Facturada» es una marca al lado de la etapa, no una etapa:** la factura se puede emitir antes
   o después de recoger. Sale solo con la factura emitida. Con borrador, el pedido dice «Factura en
   borrador» (antes decía «Facturado»).
4. El selector queda para corregir o cancelar: las cuatro etapas y «Cancelada».
5. Los números del Panel y de Operación cuentan órdenes, no altas de clientes, y hay una tarjeta por
   etapa.
6. En el historial del portal no se repite la misma etapa dos veces seguidas.

## Consecuencias

- Para que pase sola a «En laboratorio», la veterinaria tiene que tener su código de Anarvet
  emparejado (decisión 019). La fila lo avisa.
- Quien guardó su propio orden de columnas en Pedidos lo conserva: no verá «Estado» en segundo lugar
  hasta que lo restablezca.
