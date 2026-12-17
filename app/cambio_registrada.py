"""Agregar, quitar o cambiar análisis de una orden YA registrada del pedido abierto (decisión 029).

«Me faltó, agrégale un coprológico a Greta», dicho justo después de registrar: el bot contestaba
«Listo, registro…» y no guardaba nada. Acá se propone el cambio, se muestra cómo queda y cuánto vale, y
solo con el sí se guarda en la orden y en lo que se va a facturar al cerrar el pedido.
"""
import logging
import re

from app import mismos_analisis, opciones_cerradas, orden_analisis
from app.cambios_analisis import Catalogo, calcular
from app.detectors import _es_negacion_pelada, _is_bare_confirmation
from app.flow import base_route_response, format_test_items
from app.lectura_catalogo import normalizar
from app.messages import PEDIDO_CLOSING_PROMPT, PEDIDO_CLOSING_QUESTION
from app.orders import lineas_de_analisis, opciones_de
from app.sentido_analisis import cambia_uno_por_otro
from app.services import db

log = logging.getLogger(__name__)
CLAVE = "_cambio_registrada"
_OTRA_ORDEN = re.compile(r"\b(?:otr[oa]|nuev[oa]|siguiente) (?:orden|paciente|muestra|perr\w+|gat\w+|mascota)\b")
_NO_ESA = re.compile(r"\bno (?:(?:la|es|a) |se )?(?:la de|de|modif|toc|cambi|requier|es)|\bigual\b|\bsin cambios?\b|\btal como\b")
_PIDE = re.compile(r"\b(?:agreg|adicion|sum(?:a|e)|anad|pon(?:le|er|me|ga)|inclu|quit|sac(?:a|o|ar)|elimin|borr|cambi|falt|retir)")


def _sigue(prev: dict) -> str:
    return PEDIDO_CLOSING_QUESTION if prev.get("_pedido_awaiting_payment") else PEDIDO_CLOSING_PROMPT


def _cuales(prev: dict, campos: dict, mensaje: str) -> list[int]:
    """Las órdenes de los pacientes que nombró; si no nombró a ninguno del pedido, la última.

    «Corrijan la de Greta, no la de Nala» nombra dos: manda el paciente que leyó el modelo y, si no
    leyó ninguno, se descartan los que nombra para decir que siguen igual."""
    fichas = prev.get("_pedido_ordenes") or []
    if not fichas or len(fichas) != len(prev.get("_pedido_profiles") or []):
        return []
    frases = re.split(r"[.,;:\n]", normalizar(mensaje))
    leido, nombradas, en_juego = normalizar(campos.get("patient_name") or ""), [], []
    for i, ficha in enumerate(fichas):
        nombre = normalizar(ficha.get("patient_name") or "")
        donde = [f for f in frases if nombre and re.search(rf"\b{re.escape(nombre)}\b", f)]
        if donde:
            nombradas.append(i)
            en_juego += [i] if any(not _NO_ESA.search(f) for f in donde) else []
    del_modelo = [i for i in nombradas if normalizar(fichas[i].get("patient_name") or "") == leido]
    return (del_modelo[-1:] if len(nombradas) > 1 else []) or en_juego or nombradas or [len(fichas) - 1]


def responder(prev: dict, campos: dict, modelo: dict, senal: str | None, mensaje: str) -> dict | None:
    if not (prev.get("_pedido_offer_pending") or prev.get("_pedido_awaiting_payment")):
        return None
    propuesta = prev.get(CLAVE)
    if propuesta and "campos" in propuesta:
        if mensaje == opciones_cerradas.SI_CAMBIAR or senal == "affirm" or _is_bare_confirmation(mensaje):
            return _guardar(prev, propuesta)
        if mensaje == opciones_cerradas.NO_CAMBIAR or senal == "negate" or _es_negacion_pelada(mensaje):
            return base_route_response(f"Listo, dejo la orden como estaba.\n\n{_sigue(prev)}", _sin(prev))
    texto = normalizar(mensaje)
    lo_leyo = senal != "another_order" and (modelo.get("selected_tests") or modelo.get("removed_tests"))
    if not (_PIDE.search(texto) or cambia_uno_por_otro(texto) or lo_leyo or propuesta) or _OTRA_ORDEN.search(texto):
        return None
    if propuesta and "elige" in propuesta:  # se le preguntó de cuál orden hablaba
        mensaje, modelo, candidatas = propuesta["mensaje"], propuesta["modelo"], _cuales(prev, campos, mensaje)
        propuesta = None
    else:
        candidatas = [propuesta["indice"]] if propuesta else _cuales(prev, campos, mensaje)
    if not candidatas or _es_otro_paciente(prev, campos):
        return None
    if len(candidatas) > 1:
        nombres = " o ".join(str(prev["_pedido_ordenes"][i].get("patient_name")) for i in candidatas)
        return base_route_response(f"¿En cuál orden hago el cambio: {nombres}?",
                                   {**prev, CLAVE: {"elige": candidatas, "mensaje": mensaje, "modelo": modelo}})
    indice = candidatas[0]
    ficha = prev["_pedido_ordenes"][indice]
    request_id = ficha.get("request_id") or (prev.get("_last_request_id") if indice == len(prev["_pedido_ordenes"]) - 1 else None)
    actual = propuesta["campos"] if propuesta else mismos_analisis.desde_el_pedido(prev["_pedido_profiles"][indice])
    if not request_id or not actual:
        return None
    cambio = calcular({k: v for k, v in actual.items() if v}, mensaje, modelo, Catalogo(), ficha.get("species"))
    if not cambio.nombro or not cambio.cambia:
        return None
    de_quien = f"la orden de {ficha.get('patient_name') or ficha.get('order_number')}"
    if cambio.dudas or cambio.cual_sale:
        opciones = cambio.cual_sale or opciones_de(cambio.dudas[0], ficha.get("species"))
        lista = "\n".join(f"- {f['code']} {f['name']}" for f in opciones[:12])
        return base_route_response(f"Para {de_quien}, dime cuál con el código o el nombre completo:\n{lista}".rstrip(":\n"),
                                   {**prev, CLAVE: {"indice": indice, "request_id": request_id, "campos": actual}})
    if not orden_analisis.codigos(cambio.orden):
        return base_route_response(f"Si quito eso, {de_quien} queda sin análisis. ¿Qué análisis le dejamos?", dict(prev))
    if all((cambio.orden.get(k) or None) == (actual.get(k) or None) for k in orden_analisis.LO_QUE_SE_COBRA):
        return base_route_response(f"{cambio.intro}\n\n{_sigue(prev)}", _sin(prev))
    nueva = {"indice": indice, "request_id": request_id, "campos": cambio.orden}
    base = orden_analisis.perfiles(cambio.orden)[:1] if cambio.orden.get("_selected_profile_code") else []
    detalle = "\n".join([f"- Perfil: {format_test_items(base)}" for _ in base] + lineas_de_analisis(dict(cambio.orden)))
    return base_route_response(f"{cambio.aviso}\n{de_quien[0].upper()}{de_quien[1:]} quedaría así:\n{detalle}\n\n"
                               f"{opciones_cerradas.CONFIRMA_CAMBIO}".strip(), {**prev, CLAVE: nueva})


def _es_otro_paciente(prev: dict, campos: dict) -> bool:
    cargados = {normalizar(o.get("patient_name") or "") for o in prev.get("_pedido_ordenes") or []}
    nombre = normalizar(campos.get("patient_name") or "")
    return bool(nombre) and nombre not in cargados


def _sin(prev: dict) -> dict:
    return {k: v for k, v in prev.items() if k != CLAVE}


def _guardar(prev: dict, propuesta: dict) -> dict:
    campos, indice = _sin(prev), propuesta["indice"]
    try:
        perfil = db.update_request_analysis(propuesta["request_id"], propuesta["campos"])
    except Exception:  # noqa: BLE001 — si no se guardó, no se dice que sí
        log.exception("no se pudo cambiar el análisis de la orden %s", propuesta["request_id"])
        perfil = None
    if not perfil:
        return base_route_response("No pude cambiar esa orden: quedó como estaba. Escríbele al laboratorio para que la "
                                   f"ajusten antes de la recogida.\n\n{_sigue(prev)}", campos)
    perfiles, fichas = list(campos["_pedido_profiles"]), [dict(f) for f in campos["_pedido_ordenes"]]
    perfiles[indice] = perfil
    fichas[indice].update(exam_type=propuesta["campos"].get("exam_type"), total=int(perfil.get("total_estimated") or 0))
    campos.update(_pedido_profiles=perfiles, _pedido_ordenes=fichas)
    numero = fichas[indice].get("order_number")
    return base_route_response(f"Listo, la orden {numero or ''} de {fichas[indice].get('patient_name')} quedó "
                               f"actualizada.\n\n{_sigue(prev)}".replace("  ", " "), campos)
