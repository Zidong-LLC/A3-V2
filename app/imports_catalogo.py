"""Carga masiva del portafolio (análisis y perfiles): el CÓDIGO es la única llave.

Pedido de A3 (reunión del 11/12, decisión 022): «todos los campos deberían ser modificables y el
único parámetro de referencia, para el portafolio, el código». Johan probó cambiar un nombre con
las dos cargas que había —precios y portafolio nuevo— y ninguna lo detectaba. Ahora es una sola:
un código que existe se actualiza con lo que el archivo traiga distinto, y uno que no existe se
crea si trae lo necesario. Alcanza con el código y la columna que cambia; una celda vacía o una
columna que no viene nunca borra.

`plan_catalogo` es lógica pura. `aplicar_catalogo` escribe y vuelve a validar todo, porque el
plan viaja por el navegador.
"""
from app.imports import especie, norm, precio, precio_valido
from app.imports_aplicar import motivo
from app.services import audit_db, db

TABLAS = {"catalog_tests": "análisis", "catalog_profiles": "perfil"}
# La muestra es solo de los análisis y la composición («incluye») solo de los perfiles.
_SOLO_DE = {"sample": "catalog_tests", "description": "catalog_profiles"}
_NOMBRES = {"name": "el nombre", "price": "el precio", "category": "la categoría"}


def _texto(valor) -> str:
    return " ".join(str(valor or "").split())


def _igual(campo: str, celda: str, actual) -> bool:
    """¿La celda dice lo mismo que ya está? Se mira ANTES de validar: lo que no cambia no
    puede dar error (una especie cargada a mano, por ejemplo, no está entre las de la carga)."""
    if campo == "price":
        return precio(celda) is not None and precio(celda) == int(actual or 0)
    if campo == "species":
        return norm(celda) == norm(actual)
    return celda == _texto(actual)


def _valor(campo: str, celda: str, categorias: dict) -> tuple[object, str | None]:
    """(valor para la tabla, problema). Lo usan la vista previa y, de nuevo, el guardado."""
    if campo == "price":
        numero = precio_valido(celda)
        return numero, None if numero else f"precio ilegible o fuera de rango («{celda}»)"
    if campo == "species":
        clave = especie(celda)
        return clave, None if clave else f"especie «{celda}» no reconocida (canino, felino o ambos)"
    if campo == "category":  # «hematologia» es la «Hematología» que ya existe, no una nueva
        return categorias.get(norm(celda), celda), None
    return celda, None


def plan_catalogo(filas: list[dict], tests: list[dict], profiles: list[dict]) -> dict:
    """Qué cambia en cada código que ya existe y qué códigos se crean."""
    catalogo = {str(fila.get("code") or "").strip(): {"tabla": tabla, **fila}
                for tabla, lista in (("catalog_tests", tests), ("catalog_profiles", profiles)) for fila in lista}
    categorias = {norm(i.get("category")): i["category"] for i in catalogo.values() if i.get("category")}
    crear, actualizar, revisar, vistos, iguales = [], [], [], set(), 0
    for numero, fila in enumerate(filas, start=2):
        code = _texto(fila.get("code"))
        if not code:
            revisar.append(f"Fila {numero}: sin código")
            continue
        if code in vistos:
            revisar.append(f"Fila {numero}: el código {code} viene repetido en el archivo")
            continue
        vistos.add(code)
        item = catalogo.get(code)
        es_perfil = norm(fila.get("kind")).startswith("perfil")
        tabla = item["tabla"] if item else ("catalog_profiles" if es_perfil else "catalog_tests")
        if item and _texto(fila.get("kind")) and es_perfil != (tabla == "catalog_profiles"):
            revisar.append(f"Fila {numero}: {code} ya existe como {TABLAS[tabla]}; el tipo no se cambia por carga")

        cambios, problemas = {}, []
        for campo in ("name", "price", "category", "species", "sample", "description"):
            celda = _texto(fila.get(campo))
            if not celda or (item and _igual(campo, celda, item.get(campo))):
                continue
            if _SOLO_DE.get(campo, tabla) != tabla:
                revisar.append(f"Fila {numero}: {code} es un {TABLAS[tabla]}; no guarda "
                               + ("muestra" if campo == "sample" else "qué incluye"))
                continue
            valor, problema = _valor(campo, celda, categorias)
            if problema:
                problemas.append(problema)
            elif not item or valor != item.get(campo):
                cambios[campo] = valor
        if problemas:
            revisar.append(f"Fila {numero}, código {code}: {'; '.join(problemas)}")
            continue
        if item:
            if cambios:
                actualizar.append({"tabla": tabla, "code": code, "titulo": f"{code} · {item.get('name')}",
                                   "cambios": cambios, "antes": {c: item.get(c) for c in cambios}})
            else:
                iguales += 1
            continue
        falta = [texto for campo, texto in _NOMBRES.items() if not cambios.get(campo)]
        if falta:
            revisar.append(f"Fila {numero}: el código {code} no existe en el catálogo; para crearlo falta "
                           + " y ".join(filter(None, [", ".join(falta[:-1]), falta[-1]])))
            continue
        crear.append({"tabla": tabla, "code": code, "species": "ambos", **cambios})
    return {"tipo": "portafolio", "crear": crear, "actualizar": actualizar, "iguales": iguales,
            "errores": revisar}


def _revalidar(tabla: str, datos: dict | None) -> tuple[dict, str | None]:
    """Solo las columnas que la carga puede tocar en esa tabla, validadas otra vez."""
    limpio = {}
    for campo in ("name", "price", "category", "species", "sample", "description"):
        celda = _texto((datos or {}).get(campo))
        if not celda or _SOLO_DE.get(campo, tabla) != tabla:
            continue
        valor, problema = _valor(campo, celda, {})
        if problema:
            return {}, problema
        limpio[campo] = valor
    return limpio, None


def aplicar_catalogo(plan: dict, quien: str) -> tuple[int, int, list[str]]:
    """Escribe el plan confirmado. Cada código va por separado: que uno falle no corta los demás."""
    creados, actualizados, fallidos, historial = 0, 0, [], []
    pendientes = [("update", c, c.get("cambios")) for c in plan.get("actualizar") or []]
    pendientes += [("create", c, c) for c in plan.get("crear") or []]
    for accion, item, crudo in pendientes:
        tabla, code = item.get("tabla"), _texto(item.get("code"))
        datos, problema = _revalidar(tabla, crudo) if tabla in TABLAS else ({}, "tabla no permitida")
        if not problema and not datos:
            problema = "sin datos para guardar"
        if not problema and accion == "create":
            falta = [texto for campo, texto in _NOMBRES.items() if not datos.get(campo)]
            problema = f"falta {', '.join(falta)}" if falta else None
        if problema:
            fallidos.append(f"{code}: {problema}")
            continue
        try:
            antes = db.get_catalog_item(tabla, code)
            if accion == "update" and not antes:
                fallidos.append(f"{code}: ya no existe en el catálogo")
                continue
            if accion == "create" and antes:
                fallidos.append(f"{code}: ya existía, no se pisa")
                continue
            despues = (db.update_catalog_item(tabla, code, datos) if accion == "update"
                       else db.create_catalog_item(tabla, {"code": code, "species": "ambos", **datos}))
            if not despues:
                fallidos.append(f"{code}: no se pudo guardar")
                continue
            db.log_catalog_change(tabla, code, antes or {}, despues, quien)
        except Exception as exc:  # noqa: BLE001 — se informa por fila
            fallidos.append(f"{code}: {motivo(exc)}")
            continue
        clase = "perfil" if tabla == "catalog_profiles" else "analisis"
        historial.append((f"{clase}:{code}", accion,
                          {"origen": "carga masiva",
                           **{c: {"antes": (antes or {}).get(c), "despues": v} for c, v in datos.items()}}))
        creados += accion == "create"
        actualizados += accion == "update"
    audit_db.registrar_lote("catalog", historial)
    return creados, actualizados, fallidos
