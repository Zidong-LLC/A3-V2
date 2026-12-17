"""Turnos que se entienden por lo que el BOT acaba de preguntar, sin que el modelo adivine
(ERR-207/209). Si el cliente elige una opción de la lista, escribe la observación que se le
pidió o dice que no va otra orden, el estado ya dice qué significa. Cuando la respuesta no
encaja, se repregunta: nunca se salta a otra rama (regla del usuario, 2026-10-29).
"""
import re

from app import opciones_cerradas
from app.detectors import (
    _detect_which_field_is_being_asked,
    _es_negacion_pelada,
    _last_bot_message,
    _payment_method_from_text,
    _says_thats_all,
)
from app.flow import base_route_response, missing_route_field, missing_route_field_question
from app.state import BUSINESS_FIELDS
from app.text import tokenize

NO_ENTENDI = "Perdona, creo que no te entendí bien. "

_NADA = frozenset({"sin", "ninguna", "ninguno", "nada", "no", "observacion", "observaciones", "gracias"})
_FECHA = frozenset(
    "hoy ayer anteayer antier antes anoche ahora manana tarde mediodia noche recien reciente semana dia dias fecha "
    "lunes martes miercoles jueves viernes sabado domingo enero febrero marzo abril mayo junio julio "
    "agosto septiembre setiembre octubre noviembre diciembre".split())
_CERRAR = frozenset({"pagar", "pago", "pagamos", "cerrar", "cerramos", "cierra", "cierre", "terminar",
                     "terminamos", "finalizar", "cancelar", "cancela", "cancelo", "cancele"})
_ORDENES = frozenset({"orden", "ordenes", "paciente", "pacientes", "pedido", "pedidos"})


_DIRECCION = re.compile(r"(?i)^(?:cra|carrera|cr|kr|cl|cll|calle|av|avenida|ak|ac|dg|diag\w*|tv|transv\w*|autop\w*|km|vereda|finca)\b.*\d")


def respuesta_de_opcion(session: dict, prev: dict, texto: str, senal: str) -> dict:
    """Lo mismo que devolvería el modelo si leyera bien la opción elegida. El resto del turno
    sigue por el pipeline de siempre."""
    campos = {k: prev.get(k) for k in BUSINESS_FIELDS}
    if texto == opciones_cerradas.SIN_OBSERVACIONES:
        campos["observations"] = texto
    if texto == opciones_cerradas.PIDE_OBSERVACION:
        reply = opciones_cerradas.OBSERVACION_ABIERTA
    else:
        falta = missing_route_field(session, dict(prev, **campos))
        reply = missing_route_field_question(falta) if falta else "Perfecto."
    return {**base_route_response(reply, campos), "user_intent_signal": senal}


def opcion_del_menu(session: dict, prev: dict, history: list[dict], mensaje: str) -> dict | None:
    """«1» y «3» al menú de bienvenida. La 2 y la 4 ya no pasaban por el modelo; estas sí, y el
    28/11 un «1» recibió una respuesta distinta a la de siempre."""
    ultimo = _last_bot_message(history)
    if "Consultar resultados" not in ultimo or "número" not in ultimo:
        return None
    numero = opciones_cerradas.numero_en(mensaje)
    if numero == "1":
        pregunta = missing_route_field_question(missing_route_field(session, prev) or "patient_name")
        return {**base_route_response(f"Claro, con gusto. {pregunta}", dict(prev)),
                "user_intent_signal": "provides_requested_data"}
    if numero == "3":
        return {**base_route_response("", dict(prev)), "intent": "accounting", "service_area": "accounting",
                "requires_handoff": True, "handoff_area": "contabilidad",
                "user_intent_signal": "provides_requested_data"}
    return None


def repetir_pregunta(session: dict, prev: dict, history: list[dict]) -> dict | None:
    """El número no está en la lista: la misma pregunta, con el estado intacto."""
    pregunta = opciones_cerradas.pregunta_en(_last_bot_message(history))
    if not pregunta:
        return None
    if not pregunta.startswith("Perdona"):
        pregunta = NO_ENTENDI + pregunta
    return {**base_route_response(pregunta, dict(prev)),
            "phase": session.get("phase_current") or "fase_2_recogida_datos"}


def tomar_observacion(ai_response: dict, history: list[dict], mensaje: str) -> None:
    """Tras «¿Qué observación quieres dejar?», lo que el cliente escribe ES la observación,
    aunque el modelo lo haya leído como otra cosa. Una pregunta la responde el flujo normal."""
    if not _last_bot_message(history).rstrip().endswith(opciones_cerradas.OBSERVACION_ABIERTA):
        return
    tokens = set(tokenize(mensaje))
    if not tokens or "?" in mensaje or "¿" in mensaje:
        return
    campos = ai_response.setdefault("captured_fields", {})
    campos["observations"] = opciones_cerradas.SIN_OBSERVACIONES if tokens <= _NADA else mensaje.strip()
    ai_response.update(intent="route_scheduling", service_area="route_scheduling", requires_handoff=False,
                       handoff_area=None, phase="fase_2_recogida_datos", message_mode="flow_progress",
                       user_intent_signal="provides_requested_data")


def descartar_no_dicho(campos: dict, prev: dict, history: list[dict], mensaje: str) -> None:
    """La fecha de toma y la observación no se inventan: si el bot no las preguntó y el cliente
    no las escribió, se descartan y el flujo las pregunta. El 17/11 el modelo copió «Hoy» de la
    orden anterior y, en otra charla, puso «sin observaciones» por su cuenta."""
    tokens = set(tokenize(mensaje))
    preguntado = _detect_which_field_is_being_asked(history)
    fecha = campos.get("sample_taken_date")
    if (fecha and not prev.get("sample_taken_date") and preguntado != "sample_taken_date"
            and not tokens & _FECHA and not re.search(r"\d", mensaje)):
        campos["sample_taken_date"] = None
    obs = campos.get("observations")
    if obs and not prev.get("observations") and preguntado != "observations":
        dichas = {t for t in tokenize(str(obs)) if len(t) >= 4}
        if not (dichas & tokens or any(t.startswith("observaci") for t in tokens)):
            campos["observations"] = None


def tomar_direccion(session: dict, prev: dict, campos: dict, senal: str | None, mensaje: str) -> None:
    """Se le preguntó la dirección y la escribió. Si es la misma de antes, el modelo no la devuelve
    («ya está confirmada») y la pregunta se repetía; además «Apt 301» entraba como el perfil 301."""
    if (senal != "provides_requested_data" or prev.get("_address_confirmation_pending")
            or missing_route_field(session, prev) != "pickup_address"):
        return
    dicha, leida = (mensaje or "").strip(), str(campos.get("pickup_address") or "")
    if not leida and _DIRECCION.search(dicha) and "?" not in dicha and "\n" not in dicha:
        campos["pickup_address"] = leida = dicha
    if leida and tokenize(leida) == tokenize(dicha):  # el mensaje es solo la dirección
        campos["exam_type"] = campos["selected_tests"] = None


def numero_suelto(session: dict, prev: dict, ai_response: dict, mensaje: str) -> None:
    """Un «2» sin lista en pantalla no cambia de servicio en medio de una orden: el 17/11 pasó
    de cargar un paciente a consultar resultados."""
    if ai_response.get("intent") == "route_scheduling" or not re.fullmatch(r"\W*\d{1,2}\W*", mensaje or ""):
        return
    falta = missing_route_field(session, prev)
    if not falta or falta == "client":
        return
    ai_response.update({**base_route_response(NO_ENTENDI + missing_route_field_question(falta), dict(prev)),
                        "user_intent_signal": "unclear"})


def orden_vacia(prev: dict) -> bool:
    """Se abrió otra orden pero el cliente todavía no dio nada del paciente ni del análisis."""
    if any(prev.get(k) for k in ("patient_name", "species", "breed", "sex", "patient_age", "owner_name")):
        return False
    return bool(prev.get("_analysis_inherited")) or not any(
        prev.get(k) for k in ("exam_type", "selected_tests", "_selected_profile_code"))


def solo_paga(mensaje: str) -> str | None:
    """La forma de pago si el mensaje es solo eso. «nala, labrador 3 años, 1101, pago contraentrega»
    trae además una orden: cerrar el pedido ahí la perdía (ERR-213)."""
    return None if trae_una_orden(mensaje) else _payment_method_from_text(mensaje)


def trae_una_orden(mensaje: str) -> bool:
    return len(tokenize(mensaje)) > 8 or bool(re.search(r"\d", mensaje))


def sin_mas_ordenes(prev: dict, mensaje: str, senal: str | None) -> str | None:
    """Con la orden nueva vacía, ¿el cliente dice que no va otra? «cerrar» → al pago;
    «repreguntar» → un «no» pelado no dice cuál; None → sigue cargando la orden.

    El 17/11 A3 escribió «No agregar mas ordenes» y el bot siguió pidiendo el paciente: no
    había forma de salir de la orden recién abierta."""
    if prev.get("_order_registered") or prev.get("_pedido_awaiting_payment") or not orden_vacia(prev):
        return None
    tokens = set(tokenize(mensaje))
    if _es_negacion_pelada(mensaje):
        pendiente = prev.get("_stable_confirm_pending") or prev.get("_address_confirmation_pending")
        return None if pendiente else "repreguntar"
    no_van_mas = (tokens & {"no", "ninguna", "ninguno", "sin"} and tokens & {"mas", "otra", "otro", "ninguna", "ninguno"}
                  and tokens & _ORDENES)
    if (no_van_mas or _says_thats_all(mensaje) or (tokens & _CERRAR and not trae_una_orden(mensaje))
            or solo_paga(mensaje) or senal in ("farewell", "cancel")):
        return "cerrar"
    return None
