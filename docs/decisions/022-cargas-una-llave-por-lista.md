# 022 — Cargas masivas: una llave por lista y todo lo demás modificable

**Fecha:** 2026-12-15 · **Pide:** A3 (Johan), reunión del 11/12, 57:56 a 1:01:27: «todos los campos
deberían ser modificables y el único parámetro… para el motorizado sea el ID, para el portafolio sea el
código y para los clientes… su cédula». **Decide:** el usuario, 15/12: «que la carga masiva funcione bien y
funcione simple».

## Por qué

Johan bajó la lista, borró las columnas que no usaba, cambió un nombre por código y lo subió como «Precios»
y como «Portafolio nuevo». Ninguna lo detectó: la primera solo miraba el precio y la segunda solo creaba
códigos nuevos. En clientes, el nombre y los datos cambiados dependían de dos casillas que nacían sin marcar.
En motorizados la llave era el nombre, así que corregirlo creaba otro motorizado.

## Qué cambia

| Lista | Llave (no se cambia) | Se cambia con la carga | Para agregar |
|---|---|---|---|
| Portafolio | Código | nombre, precio, categoría, especie, muestra, qué incluye (perfiles) | código nuevo con nombre, precio y categoría |
| Clientes | NIT | nombre, teléfono, dirección, zona, municipio, correo, factura electrónica, motorizado, activo | NIT nuevo con nombre |
| Motorizados | ID (1, 2, 3…) | nombre, teléfono, activo | nombre y teléfono con el ID vacío |

- «Precios» y «Portafolio nuevo» son **una sola carga** (`app/imports_catalogo.py`).
- Alcanza con la llave y la columna que cambia. Una celda vacía o una columna borrada **nunca borra** un dato.
- Todo lo distinto se cambia, sin casillas. La vista previa muestra una línea por dato con su antes y su
  después; si no hay nada que cambiar lo dice, y lo que no se pudo usar sale en «Para revisar» con el motivo.
  Queda una opción para el caso contrario («Solo completar los datos vacíos»), dentro de «Columnas del archivo».
- **La lista actual se descarga en Excel** con la llave como texto: al abrir un CSV, Excel convierte en fecha
  los códigos como «2434-1» (hay 61) y al guardarlo se pierden. Si igual llega una fecha en el código, se
  devuelve a su forma. `?formato=csv` sigue disponible.
- **Migración 044**: `couriers.numero`, entero único que pone la base (GENERATED ALWAYS). Se ve en cada tarjeta
  de Motorizados como «ID n». Sin la migración la carga funciona por nombre exacto, como antes.
- El motorizado de una zona se busca por su id (`zone_routing.courier_de_zona`), no por el nombre: al
  renombrarlo aparecía un segundo motorizado con el nombre viejo y la zona a su cargo.

## Lo que la carga no adivina

- **Sedes con el mismo NIT** (227 clientes activos): decide el nombre exacto y, si cambió, el teléfono. Si el
  nombre es de una sede y el teléfono de otra, o no alcanza para saber cuál es, avisa y no toca nada (el correo
  sí se completa: es del NIT). Con la columna teléfono en el archivo se reconocen 869 de 888 al cambiar todos
  los nombres; sin ella, 621.
- **Mismo nombre con otro NIT**: el NIT no se pisa, se corrige en la ficha.
- **Sin NIT y solo parecido**: completa lo vacío y avisa.
- **Teléfono de otro** (cliente o motorizado): no se guarda ni crea un duplicado.
- **Desactivar a un motorizado con clientes o zonas**: avisa, igual que la pantalla.

## Verificado

Con los datos reales, en solo lectura: descargar y volver a subir sin tocar da 0 cambios y 0 avisos en las
tres listas (450 códigos, 888 clientes, 11 motorizados), en Excel y en CSV. El caso de Johan (solo `codigo` y
`nombre`) detecta los nombres cambiados.

## Para tener en cuenta

- Alegra busca los productos por el código: cambiar un nombre no rompe facturas, pero un producto que ya existe
  en Alegra **conserva allá su nombre anterior**.
- Desactivar un cliente lo saca del bot y del portal.
- El límite de Flask para un campo de formulario (500 KB) se subió a 4 MB: con los 888 clientes, confirmar una
  carga grande daba error 413.
