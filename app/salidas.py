"""Salir, cancelar o volver atrás en cualquier paso de la orden (decisión 027).

Hasta ahora «cancelar», «menú» o «volver atrás» se guardaban como el nombre del médico o del
paciente. Acá se leen ANTES que el modelo, solo cuando el mensaje no dice nada más: se mide lo
que SOBRA, no si contiene la palabra. «Cancela la de Nube y cárgame otra» la lee el modelo.
En Colombia «cancelar» también es PAGAR: con una orden registrada se repite la pregunta.
"""
from typing import Callable

from app import opciones_cerradas
from app.detectors import _es_negacion_pelada, _is_bare_confirmation, _last_bot_message
from app.flow import FIELD_LABELS, base_route_response, missing_route_field, missing_route_field_question
from app.lectura_directa import NO_ENTENDI, orden_vacia, repetir_pregunta
from app.messages import (
    CORRECTION_PROMPT,
    EXTRA_ANALYSIS_OFFER,
    OPTION_RECONSIDER_MESSAGE,
    ORDEN_SIN_REGISTRAR,
    PEDIDO_CLOSING_PROMPT,
    VOLVER_AL_MENU_MESSAGE,
)
from app.orders import _clear_field_for_correction, _route_confirmation_summary
from app.text import tokenize

CONFIRMACION = "fase_4_confirmacion"
_TERMINALES = ("fase_6_cierre", "fase_7_escalado")

# Palabras que acompañan sin cambiar el sentido. «no» queda afuera a propósito: lo invierte.
_RELLENO = frozenset(
    "por favor porfa quiero quisiera necesito deseo puedo podemos podria me nos al a la el lo los esta este "
    "esto orden ordenes pedido todo toda de del un una ya mejor perdon perdona disculpa ay hola gracias ir "
    "principal paso pregunta".split())
_CANCELAR = frozenset(
    "cancelar cancela cancelo cancele cancelen cancelemos cancelala cancelalo cancelarla cancelarlo anular anula "
    "anulen anulala anulalo borrar borra borrala borralo descartar descarta descartala".split())
_PUEDE_SER_PAGAR = frozenset({"cancelar", "cancelo", "cancele", "cancelemos"})
_MENU = frozenset({"menu", "inicio", "salir"})
_ATRAS = frozenset("atras volver vuelve regresar devolver devolverme devuelvete equivoque equivoco".split())
_DE_CERO = ("empezar de nuevo", "volver a empezar", "empezar de cero", "comenzar de nuevo", "comenzar de cero")
_DESISTE = frozenset("ya no quiero nada mas seguir gracias mejor hacerlo".split())

_ORDEN_DE_PASOS = ("pickup_address", "requesting_doctor", "patient_name", "species", "breed", "sex",
                   "patient_age", "owner_name", "sample_taken_date", "exam_type")


def que_pide(mensaje: str) -> str | None:
    """«cancelar», «menu», «atras» o «desiste» si el mensaje es SOLO eso; None si dice algo más."""
    tokens = tokenize(mensaje or "")
    palabras = set(tokens) - _RELLENO
    if any(frase in " ".join(tokens) for frase in _DE_CERO) and len(tokens) <= 6:
        return "menu"
    if palabras & _MENU and palabras <= _MENU | _ATRAS:
        return "menu"
    if palabras and palabras <= _CANCELAR:
        return "cancelar"
    if palabras and palabras <= _ATRAS:
        return "atras"
    if {"no", "quiero"} <= set(tokens) <= _DESISTE:
        return "desiste"
    return None


def pregunta_pendiente(session: dict, prev: dict, previo: str = "") -> dict:
    """La pregunta que está esperando respuesta, con el estado intacto."""
    if prev.get("_offering_extra_analysis"):
        return base_route_response(previo + EXTRA_ANALYSIS_OFFER, dict(prev))
    falta = missing_route_field(session, prev)
    if falta:
        direccion = prev.get("pickup_address") or prev.get("_client_address")
        if falta == "pickup_address" and prev.get("_address_confirmation_pending") and direccion:
            return base_route_response(
                f"{previo}Tenemos como domicilio de retiro: {direccion}. ¿Es correcta?", dict(prev))
        return base_route_response(previo + missing_route_field_question(falta), dict(prev))
    resumen = _route_confirmation_summary(prev) or CORRECTION_PROMPT
    return {**base_route_response(previo + resumen, dict(prev)), "phase": CONFIRMACION}


def al_menu(prev: dict, descartar: Callable[[dict], dict]) -> dict:
    """Vuelve al menú sin perder al cliente. Si había una orden a medio cargar, se dice que no
    quedó registrada; si ya hay órdenes en el pedido, se vuelve a la pregunta del pedido."""
    campos = descartar(prev)
    if prev.get("_pedido_id"):
        campos.update(_order_registered=True, _pedido_offer_pending=True)
        return base_route_response(PEDIDO_CLOSING_PROMPT, campos)
    aviso = ORDEN_SIN_REGISTRAR if prev.get("patient_name") else ""
    texto = (f"Listo, volvemos al menú. {aviso}{VOLVER_AL_MENU_MESSAGE}" if prev.get("_client_found")
             else OPTION_RECONSIDER_MESSAGE)
    return {**base_route_response(texto, campos),
            "phase": "fase_1_clasificacion", "intent": "unknown", "service_area": "unknown",
            "message_mode": "small_talk"}


def confirmar_cancelacion(prev: dict) -> dict:
    return base_route_response(opciones_cerradas.CONFIRMA_CANCELAR, dict(prev))


def _un_paso_atras(session: dict, prev: dict, descartar: Callable[[dict], dict]) -> dict:
    campos = dict(prev)
    falta = missing_route_field(session, campos)
    if prev.get("_offering_extra_analysis"):
        actual = "oferta"
    elif falta == "observations":
        campos["_offering_extra_analysis"] = True
        return base_route_response("Sin problema. " + EXTRA_ANALYSIS_OFFER, campos)
    elif falta is None:
        campos["_correction_pending"] = True
        return {**base_route_response(CORRECTION_PROMPT, campos), "phase": CONFIRMACION}
    else:
        actual = falta
    hasta = len(_ORDEN_DE_PASOS) if actual == "oferta" else _ORDEN_DE_PASOS.index(actual)
    if hasta == 0:
        return al_menu(prev, descartar)
    campo = _ORDEN_DE_PASOS[hasta - 1]
    anterior = campos.get(campo)
    if anterior and campo in ("species", "sex"):
        anterior = str(anterior).lower()  # «felino», como en la pregunta: no es un nombre propio
    _clear_field_for_correction(campos, campo)
    for marca in ("_offering_extra_analysis", "_test_menu_options", "_profile_menu_options",
                  "_test_menu_adds_to_profile"):
        campos.pop(marca, None)
    anotado = f"Tenía «{anterior}» como {FIELD_LABELS[campo]}. " if anterior else ""
    return base_route_response(f"Sin problema. {anotado}{missing_route_field_question(campo)}", campos)


def responder(session: dict, prev: dict, history: list[dict], mensaje: str,
              descartar: Callable[[dict], dict], anunciar_descarte: Callable[[dict], dict]) -> dict | None:
    """Qué contesta el bot a una salida. None: no es una salida, o ya la resuelve el flujo."""
    ultimo = _last_bot_message(history)
    registrada = any(prev.get(k) for k in ("_order_registered", "_pedido_offer_pending", "_pedido_awaiting_payment"))

    if opciones_cerradas.CONFIRMA_CANCELAR in ultimo and not registrada:
        if mensaje == opciones_cerradas.SI_CANCELAR or _is_bare_confirmation(mensaje) or que_pide(mensaje) == "cancelar":
            return anunciar_descarte(prev) if prev.get("patient_name") else al_menu(prev, descartar)
        if mensaje == opciones_cerradas.SIGUE_LA_ORDEN or _es_negacion_pelada(mensaje):
            return pregunta_pendiente(session, prev, "Listo, seguimos. ")

    pide = que_pide(mensaje)
    if not pide:
        return None
    if registrada:
        # La orden ya está tomada y el motorizado avisado: acá no se descarta nada. «anula»
        # sigue yendo a operaciones; «cancelar» a secas puede ser pagar: se repite la pregunta.
        tokens = set(tokenize(mensaje))
        if pide == "atras" and prev.get("_pedido_awaiting_payment"):
            campos = {**prev, "_pedido_awaiting_payment": False, "_pedido_offer_pending": True}
            return base_route_response(PEDIDO_CLOSING_PROMPT, campos)
        if (pide == "cancelar" and not (tokens & _PUEDE_SER_PAGAR and "orden" not in tokens)) or (
                pide == "atras" and tokens & {"equivoque", "equivoco"}):
            return None  # anular → operaciones; «me equivoqué» → corregir la orden
        return repetir_pregunta(session, prev, history) if NO_ENTENDI not in ultimo else None
    if session.get("phase_current") in _TERMINALES or prev.get("_handoff_offer_pending"):
        return None
    if not (session.get("client_id") or prev.get("_client_found")):
        esperando_nit = "nit" in tokenize(ultimo)
        return al_menu(prev, descartar) if esperando_nit and pide != "desiste" else None
    if session.get("intent_current") != "route_scheduling":
        return None
    if orden_vacia(prev) and prev.get("_pedido_id"):
        return al_menu(prev, descartar) if pide != "cancelar" else None  # 026 §3: «cancelar» va al pago
    if pide == "atras":
        return _un_paso_atras(session, prev, descartar)
    if pide == "desiste":
        # «no quiero» a secas contesta a «¿otro análisis?» y a «¿alguna observación?».
        contesta = prev.get("_offering_extra_analysis") or (
            missing_route_field(session, prev) == "observations" and not {"ya", "seguir"} & set(tokenize(mensaje)))
        return None if contesta else confirmar_cancelacion(prev)
    if pide == "menu" or not prev.get("patient_name"):
        return al_menu(prev, descartar)
    casi_lista = prev.get("_offering_extra_analysis") or missing_route_field(session, prev) in (None, "observations")
    if casi_lista and set(tokenize(mensaje)) & _PUEDE_SER_PAGAR and "orden" not in tokenize(mensaje):
        return confirmar_cancelacion(prev)
    return anunciar_descarte(prev)
