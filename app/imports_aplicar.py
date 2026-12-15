"""Aplicar un plan de carga masiva ya confirmado por una persona (clientes y motorizados; el
portafolio vive en `app/imports_catalogo.py`).

Cada fila va por separado: que una reviente (NIT o teléfono duplicado, restricción de
la tabla) no cancela las demás. Con la lista real de terceros v3, un teléfono repetido a
mitad de la carga dejó 17 altas hechas y todo lo demás sin aplicar.

El plan vuelve del navegador en un campo oculto: acá solo pasan las columnas que cada
carga puede tocar (auditoría 2026-10-19).
"""
from app.imports import CAMPOS_CLIENTE, norm, si_no, telefono_comparable
from app.services import audit_db, db, maestros_db

_CAMPOS_ALTA = ("clinic_name",) + CAMPOS_CLIENTE
_CAMPOS_MOTORIZADO = ("name", "phone", "is_active")


def _solo(datos: dict | None, campos) -> dict:
    return {k: v for k, v in (datos or {}).items() if k in campos}


def plan_motorizados(filas: list[dict], couriers: list[dict], a_cargo=lambda courier_id: False) -> dict:
    """Motorizados nuevos y lo que cambia en los que ya están. La llave es el ID (1, 2, 3…, la
    columna `numero`; decisión 022): con él se cambian el nombre, el teléfono y si está activo.
    Antes la llave era el nombre, así que corregirlo creaba otro motorizado.

    Sin ID se reconoce por el nombre exacto; si no es nadie, es uno nuevo. `a_cargo(id)` dice
    si tiene clientes o zonas: a ese no se lo desactiva por carga, igual que en la pantalla."""
    por_id = {str(c["numero"]): c for c in couriers if c.get("numero") is not None}
    por_nombre = {norm(c.get("name")): c for c in couriers if c.get("name")}
    por_telefono = {telefono_comparable(c.get("phone")): c for c in couriers if telefono_comparable(c.get("phone"))}
    nuevos, cambian, revisar, vistos, iguales = [], [], [], set(), 0
    for numero, fila in enumerate(filas, start=2):
        clave_id, nombre = (fila.get("id") or "").strip(), " ".join((fila.get("name") or "").split())[:80]
        celular = (fila.get("phone") or "").strip()
        telefono = telefono_comparable(celular) or celular
        if not clave_id and not nombre:
            revisar.append(f"Fila {numero}: sin ID ni nombre")
            continue
        if clave_id and clave_id not in por_id:
            revisar.append(f"Fila {numero}: no hay un motorizado con el ID {clave_id}. "
                           "Para agregar uno nuevo, deja el ID vacío")
            continue
        actual = por_id[clave_id] if clave_id else por_nombre.get(norm(nombre))
        unico = actual["id"] if actual else norm(nombre)
        if unico in vistos:
            revisar.append(f"Fila {numero}: «{nombre or clave_id}» viene repetido en el archivo")
            continue
        vistos.add(unico)

        tocayo, duenio = por_nombre.get(norm(nombre)), por_telefono.get(telefono)
        if duenio and duenio is not actual:  # un celular puede cambiar de manos: no se adivina
            revisar.append(f"Fila {numero}: el teléfono {celular} ya es de «{duenio.get('name')}»; "
                           + ("no se cambia" if actual else f"«{nombre}» no se crea. Si es la misma persona, pon su "
                              f"ID{(' (' + str(duenio['numero']) + ')') if duenio.get('numero') else ''} para cambiarle "
                              "el nombre"))
            telefono = ""
            if not actual:
                continue
        activo = si_no(fila.get("is_active"))
        if not actual:
            if activo is False:
                revisar.append(f"Fila {numero}: «{nombre}» es nuevo y viene como no activo: no se agrega")
            elif telefono:
                nuevos.append({"name": nombre, "phone": telefono})
            else:  # la tabla exige teléfono: el alta fallaba recién al aplicar
                revisar.append(f"Fila {numero}: «{nombre}» es nuevo y le falta el teléfono")
            continue

        cambios = {}
        if nombre and nombre != actual.get("name"):
            if tocayo and tocayo is not actual:
                revisar.append(f"Fila {numero}: ya hay otro motorizado llamado «{nombre}»; no se cambia el nombre")
            else:
                cambios["name"] = nombre
        if telefono and telefono != (telefono_comparable(actual.get("phone")) or (actual.get("phone") or "").strip()):
            cambios["phone"] = telefono
        if (fila.get("is_active") or "").strip() and activo is None:
            revisar.append(f"Fila {numero}: no se entiende «{fila['is_active']}» en Activo (usa sí o no)")
        elif activo is not None and activo is not bool(actual.get("is_active", True)):
            if not activo and a_cargo(actual["id"]):
                revisar.append(f"Fila {numero}: «{actual.get('name')}» tiene clientes o zonas a cargo: trasládalos a "
                               "otro motorizado antes de desactivarlo")
            else:
                cambios["is_active"] = activo
        if cambios:
            cambian.append({"id": actual["id"], "clinic_name": actual.get("name"), "cambios": cambios,
                            "antes": {c: actual.get(c) for c in cambios}})
        else:
            iguales += 1
    return {"tipo": "motorizados", "crear": nuevos, "actualizar": cambian, "iguales": iguales,
            "errores": revisar}


def motivo(exc: Exception) -> str:
    """El mensaje útil del error de la base, sin el JSON completo."""
    texto = str(getattr(exc, "message", "") or exc)
    if "clients_phone_key" in texto:
        return "el teléfono ya pertenece a otro cliente"
    if "duplicate key" in texto:
        return "ya existía un registro con esa clave"
    return texto[:120]


def aplicar_clientes(plan: dict) -> tuple[int, int, list[str]]:
    creados, actualizados, fallidos, historial = 0, 0, [], []
    for nuevo in plan.get("crear") or []:
        datos = _solo(nuevo, _CAMPOS_ALTA)
        try:
            hecho = db.create_client(datos)
        except Exception as exc:  # noqa: BLE001 — se informa por fila
            hecho = None
            fallidos.append(f"{nuevo.get('clinic_name')}: {motivo(exc)}")
        else:
            if not hecho:
                fallidos.append(f"{nuevo.get('clinic_name')}: no se pudo crear")
        if hecho and isinstance(hecho, dict) and hecho.get("id"):
            if nuevo.get("courier_id"):
                db.upsert_client_assignment(hecho["id"], nuevo["courier_id"], "carga_masiva")
            historial.append((hecho["id"], "create", {"origen": "carga masiva", **datos}))
        creados += 1 if hecho else 0
    for cambio in plan.get("actualizar") or []:
        client_id = cambio.get("id")
        bruto = dict(cambio.get("cambios") or {})
        courier_id = bruto.pop("courier_id", None)
        datos = _solo(bruto, _CAMPOS_ALTA)
        nombre = str(datos.pop("clinic_name", "") or "").strip()[:180]
        if nombre:  # renombrar (casilla aparte); un nombre vacío nunca pisa al que hay
            datos["clinic_name"] = nombre
        if not client_id:
            continue
        try:
            ok = db.update_client_profile(client_id, datos) if datos else True
            if ok and nombre:
                try:  # la ficha sigue al cliente; si falla, el cliente ya quedó renombrado
                    maestros_db.renombrar_ficha(cambio.get("clinic_name"), nombre)
                except Exception:  # noqa: BLE001
                    fallidos.append(f"{nombre}: renombrado, pero su ficha de datos quedó con el nombre anterior")
            if courier_id:
                db.upsert_client_assignment(client_id, courier_id, "carga_masiva")
            if ok:
                actualizados += 1
                antes = cambio.get("antes") or {}
                historial.append((client_id, "update", {
                    "origen": "carga masiva", **({"courier_id": courier_id} if courier_id else {}),
                    **{c: {"antes": antes.get(c), "despues": v} for c, v in datos.items()}}))
            else:
                fallidos.append(f"{cambio.get('clinic_name')}: el cliente ya no existe")
        except Exception as exc:  # noqa: BLE001
            fallidos.append(f"{cambio.get('clinic_name')}: {motivo(exc)}")
    audit_db.registrar_lote("client", historial)
    return creados, actualizados, fallidos


def tiene_a_cargo(courier_id: str) -> bool:
    """¿Tiene clientes, localidades o zonas? Desactivarlo dejaría esas recogidas sin nadie."""
    historia = maestros_db.historia_motorizado(courier_id)
    return bool(historia["clientes"] or historia["localidades"] or historia["zonas"])


def aplicar_motorizados(plan: dict) -> tuple[int, int, list[str]]:
    creados, actualizados, fallidos = 0, 0, []
    for nuevo in plan.get("crear") or []:
        datos = {"name": str(nuevo.get("name") or "").strip(), "phone": nuevo.get("phone"),
                 "availability": "available"}
        try:
            hecho = db.create_courier(datos)
        except Exception as exc:  # noqa: BLE001
            hecho = None
            fallidos.append(f"{nuevo.get('name')}: {motivo(exc)}")
        if hecho:
            creados += 1
            audit_db.registrar("courier", hecho.get("id") if isinstance(hecho, dict) else "", "create", datos)
    for cambio in plan.get("actualizar") or []:
        datos = {c: v for c, v in _solo(cambio.get("cambios"), _CAMPOS_MOTORIZADO).items()
                 if (isinstance(v, bool) if c == "is_active" else str(v or "").strip())}
        if not cambio.get("id") or not datos:
            continue
        try:
            if datos.get("is_active") is False and tiene_a_cargo(cambio["id"]):
                fallidos.append(f"{cambio.get('clinic_name')}: tiene clientes o zonas a cargo; no se desactivó")
                datos.pop("is_active")
                if not datos:
                    continue
            ok = db.update_courier(cambio["id"], datos)
        except Exception as exc:  # noqa: BLE001
            fallidos.append(f"{cambio.get('clinic_name')}: {motivo(exc)}")
            continue
        if ok:
            actualizados += 1
            audit_db.registrar("courier", cambio["id"], "update", datos)
        else:
            fallidos.append(f"{cambio.get('clinic_name')}: no se pudo actualizar")
    return creados, actualizados, fallidos
