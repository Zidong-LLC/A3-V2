# 023 — Los datos de cada resultado salen del propio PDF

**Fecha:** 2026-12-15 · **Estado:** aceptada · **Origen:** reunión con A3 del 11/12 (42:18–55:42)

## Problema

La carga en tanda guardaba el paciente con el nombre del archivo («1109272279 Kookie») y dejaba
propietario y orden con rayita. Con 300 órdenes por día nadie los escribe uno por uno, así que el
buscador (paciente, propietario, orden) no encontraba nada. Los 9 informes subidos estaban así.

## Decisión

1. `app/datos_informe.py` lee del encabezado que imprime Anarvet: paciente, propietario, número de
   solicitud y fecha de ingreso. Se lee por renglones (rótulo → valor), no por el orden interno del
   archivo. Sin ese encabezado no se adivina: el paciente sale del nombre del archivo y lo demás
   queda vacío.
2. Orden de prioridad: lo que la persona escribió → el PDF → la orden de la plataforma → el nombre
   del archivo.
3. «Orden» muestra el número de solicitud impreso en el PDF. Si el informe es de una orden de la
   plataforma van los dos («A3-2026-013 · 20103078»), para encontrarla con cualquiera. Al cliente se
   le nombra el suyo en los avisos.
4. El informe se ata a su orden solo si además calzan el propietario y la fecha impresa (la misma
   regla del cruce con Anarvet, decisión 018): el de otra «Luna» no termina en la orden equivocada.
5. La columna «Análisis» sale de las listas (pedido de A3: un PDF trae varios análisis) y el portal
   suma el buscador por propietario.
6. Los nombres se buscan sin distinguir tildes, ñ, mayúsculas ni espacios dobles.

## Consecuencias

- Verificado con los seis informes reales: los seis quedaron con sus tres datos y atados a su orden.
- Un informe escaneado o de otro laboratorio queda con el paciente del nombre del archivo y sin
  propietario: se puede escribir a mano al subirlo.
- `lab_results.order_number` es texto para mostrar y buscar; el enlace con la orden es `request_id`.
