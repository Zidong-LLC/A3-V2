# 018 — Etapas automáticas, PDF atado a su orden, avisos por etapa y pago en Alegra

> Enmendada por la 024 (15/12): las etapas se ven en cuatro y con otros nombres. Lo automático sigue igual.

**Fecha:** 2026-12-11 · **Decide:** el usuario («hagamos esos procesos de forma automática»,
«dale, hacelo»), tras la prueba de procesos del 11/12 (`docs/evidencia/prueba-2026-12-11/`).

## Por qué

A3: «no tiene mucha utilidad tener que cambiar el estado de la orden manualmente donde hay 9
posibles estados, teniendo en cuenta que al día hay más de 250 órdenes». La prueba lo confirmó:
22 de 30 órdenes quedaron en «Asignada», ningún resultado estaba atado a su orden y el cliente no
recibía avisos de etapa.

## Qué cambia

**Una sola lista de etapas** (`app/estados.py`), usada por Pedidos, Agenda, Muestras, el portal y
las métricas. Mismos valores que ya admite la base (sin migración):

| Etapa | Valor | Avanza sola cuando |
|---|---|---|
| Programada | assigned | Se crea la orden con su motorizado |
| Recogida | picked_up | El mensajero toca «Recogí A3-…» (aviso o lista), o la orden aparece en Anarvet |
| En laboratorio | in_lab | Anarvet registra la solicitud del mismo cliente y paciente |
| Resultado listo | processed | Anarvet validó todos los analitos de esa solicitud |
| Resultado enviado | sent | Se publica el PDF atado a la orden |

- Solo hacia adelante (`estados.avanzar`); el cambio a mano queda para corregir o cancelar.
  «Recibida» y «En ruta» quedan solo para órdenes viejas.
- **Anarvet** (`app/estados_anarvet.py`): después de cada sync (cron horario y botón) se cruzan
  las órdenes abiertas de los últimos 30 días con `anarvet_informes_mat`: misma veterinaria
  (`anarvet_client_map`), mismo paciente normalizado, propietario compatible, solicitud entre un
  día antes y 10 días después de la orden. Una solicitud que calza con dos órdenes no mueve
  ninguna. Validado con 40 solicitudes reales del 10/12: 40 de 40 correctas.
- **PDF atado** (`app/vincular_resultado.py`): sin número de orden, se toma el paciente del nombre
  del archivo (sin el número de solicitud de Anarvet) y se busca su orden sin resultado en la
  veterinaria elegida; con varias, gana la «Resultado listo»; si sigue la duda, no se ata.
- **Avisos al cliente** (`app/avisos_cliente.py`): al recoger la muestra y al publicar el
  resultado, en el portal siempre y por su chat. Por WhatsApp fuera de 24 h, con las plantillas
  `muestra_recogida` y `resultado_disponible` (las crea A3; sin ellas, solo el portal).
- **Botón para el mensajero:** el aviso de asignación llega con «Recogí A3-…» y su lista trae un
  botón por recogida pendiente (hasta 10).
- **Muestras** usa las mismas etapas: antes «recogida» desde ahí dejaba la orden en «En ruta».
- **Pago en Alegra** (`app/pago_alegra.py`): pago de Wompi aprobado + factura emitida → se crea el
  pago en Alegra (`POST /payments`) por el saldo. Apagado sin `ALEGRA_CUENTA_WOMPI`.

## Lo que sigue en manos de una persona

Subir el PDF (pedido de A3 del 10/11), el análisis en el laboratorio, aprobar clientes nuevos y
atender consultas de pago (reglas del negocio), digitar la orden en Anarvet (Anarvet no deja
escribir) y el cobro contraentrega en efectivo.

## Para que todo quede encendido

1. A3 crea en Meta las plantillas `recogida_asignada`, `muestra_recogida` y `resultado_disponible`
   (`docs/runbooks/plantilla-whatsapp-motorizado.md`).
2. Emisión: primera emisión acompañada y modo en Facturación (decisión 017).
3. A3 confirma la cuenta de Alegra de Wompi y se carga `ALEGRA_CUENTA_WOMPI` en Render.
