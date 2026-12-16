"""El dato que el cliente acaba de dar manda sobre la ETIQUETA que le puso el modelo (decisión 027).

El modelo devuelve dos cosas por turno: los datos que captó y una etiqueta (intención + señal).
Cuando se contradicen —contestó «Persa» a «¿cuál es la raza?» y la etiqueta dice «cancelar»— las
reglas de más abajo le creían a la etiqueta y la orden se perdía. Acá, ANTES de cualquier regla:

- Contestó lo que se le preguntó y no dijo nada de irse a otro lado → vale como respuesta.
- La etiqueta dice «cancelar» y el mensaje no → se pregunta antes de borrar la orden.
- Corrigió un dato desde el resumen → se vuelve a mostrar el resumen con el cambio.
- Lo manda a otro servicio por una palabra suelta que no lo dice → se repregunta una vez.

Las palabras de acá no deciden qué quiso el cliente: solo comprueban que la etiqueta tenga algún
respaldo en el mensaje. Si lo tiene, o si no hubo respuesta, todo sigue como siempre.
"""
import re

from app import salidas
from app.detectors import (
    _claims_unregistered_client,
    _confirms_address,
    _es_negacion_pelada,
    _is_bare_confirmation,
    _is_same_as_previous,
    _last_bot_message,
    _says_thats_all,
    _wants_new_order_strict,
)
from app.detectors.analisis import _proceed_phrase_in_text
from app.flow import base_route_response, missing_route_field, missing_route_field_question
from app.lectura_directa import NO_ENTENDI
from app.text import as_text_items, tokenize

_SALTOS = frozenset({"cancel", "another_order", "change_client", "new_branch", "same_as_previous",
                     "new_or_unregistered_client", "farewell"})
_OTRO_SERVICIO = frozenset({"results", "accounting", "new_client"})
_CORTO = 3  # hasta tres palabras se repregunta; una frase entera la entiende el modelo

# Raíces que respaldan cada etiqueta, buscadas en el mensaje normalizado (sin tildes).
_RESPALDO = {
    "cancel": r"\b(cancel|anul|borr|elimin|descart|olvid|suspend)|\b(ya|mejor|esa|ese) no\b|\bno (quier|va|sig|lo |la |hag|mand|env)",
    "change_client": r"\b(veterinari|clinic|consultori|hospital|client|sede|sucursal|nit\b|local)",
    "new_branch": r"\b(sede|sucursal|local)",
    "farewell": r"\b(chao|adios|hasta luego|es todo|seria todo|nada mas)\b",
    "results": r"\b(result|informe|report)",
    "accounting": r"\b(pag|factur|contab|cuent|carter|sald|recib|deud|deb|cobr)",
    "new_client": r"\b(nuev|registr|inscri)",
}


def _respalda(etiqueta: str, mensaje: str) -> bool:
    """¿El mensaje dice algo de eso?"""
    if etiqueta == "another_order":
        return _wants_new_order_strict(mensaje)
    if etiqueta == "same_as_previous":
        return _is_same_as_previous(mensaje)
    if etiqueta == "new_or_unregistered_client":
        return _claims_unregistered_client(mensaje) or _respalda("new_client", mensaje)
    patron = _RESPALDO.get(etiqueta)
    return bool(patron and re.search(patron, " ".join(tokenize(mensaje))))


def _cambio(campo: str, campos: dict, prev: dict) -> bool:
    if campo == "exam_type":
        return bool(set(as_text_items(campos.get("selected_tests"))) - set(as_text_items(prev.get("selected_tests")))
                    or any(campos.get(k) and campos.get(k) != prev.get(k)
                           for k in ("exam_type", "_selected_profile_code")))
    return bool(campos.get(campo) and campos.get(campo) != prev.get(campo))


def _respuesta(session: dict, prev: dict, campos: dict, history: list[dict], mensaje: str) -> str | None:
    """La señal que corresponde si el cliente contestó lo que se le preguntó; None si no."""
    confirma = _is_bare_confirmation(mensaje)
    if prev.get("_stable_confirm_pending"):
        return "affirm" if confirma or (_is_same_as_previous(mensaje) and len(tokenize(mensaje)) <= 4) else None
    if prev.get("_offering_extra_analysis"):
        if _says_thats_all(mensaje) or _proceed_phrase_in_text(mensaje) or _es_negacion_pelada(mensaje):
            return "negate"
        if confirma:
            return "negate" if "asi" in tokenize(mensaje) else "affirm"
        return "provides_requested_data" if _cambio("exam_type", campos, prev) else None
    falta = missing_route_field(session, prev)
    if falta is None:
        return "affirm" if confirma and "¿Confirmas" in _last_bot_message(history) else None
    if falta == "pickup_address" and prev.get("_address_confirmation_pending"):
        if confirma and _confirms_address(mensaje):
            return "affirm"
    return "provides_requested_data" if _cambio(falta, campos, prev) else None


def con_lo_captado(session: dict, prev: dict, campos: dict) -> dict:
    """El estado anterior más el dato que se preguntó, si vino en este mensaje. Para las respuestas
    laterales: «Persa, ¿a qué hora pasan?» contestaba la hora y volvía a preguntar la raza."""
    estado, falta = dict(prev), missing_route_field(session, prev)
    if falta not in (None, "client", "pickup_address", "exam_type") and _cambio(falta, campos, prev):
        estado[falta] = campos[falta]
    return estado


def revisar(session: dict, prev: dict, ai_response: dict, history: list[dict], mensaje: str) -> dict | None:
    """Corrige la etiqueta en el lugar, o devuelve la pregunta que hay que hacer antes de seguir."""
    if any(prev.get(k) for k in ("_order_registered", "_pedido_offer_pending", "_pedido_awaiting_payment",
                                 "_handoff_offer_pending", "_post_close_correction", "_post_close_correction_field")):
        return None
    campos = ai_response.get("captured_fields") or {}
    intencion, senal = ai_response.get("intent"), ai_response.get("user_intent_signal")
    falta = missing_route_field(session, prev)
    if falta == "client":
        return None
    etiquetas = [e for e in (senal if senal in _SALTOS else None, intencion if intencion in _OTRO_SERVICIO else None) if e]
    otra_identidad = any(_cambio(k, campos, prev) for k in ("clinic_name", "tax_id"))
    otro_paciente = bool(prev.get("patient_name")) and _cambio("patient_name", campos, prev)
    if otra_identidad or otro_paciente or any(_respalda(e, mensaje) for e in etiquetas):
        return None

    contesto = _respuesta(session, prev, campos, history, mensaje)
    if contesto and prev.get("_correction_pending") and falta not in (None, "exam_type"):
        # Corrigió un dato desde el resumen: se vuelve a mostrar el resumen. Antes «Siamés» caía
        # en el carril de agregar análisis, o la orden se registraba sin mostrar el cambio.
        corregida = {**prev, **{k: v for k, v in campos.items() if v}}
        corregida.pop("_correction_pending", None)
        if not missing_route_field(session, corregida):
            return salidas.pregunta_pendiente(session, corregida)
    # Un «sí» pelado al resumen o a la dirección tampoco es una corrección ni un rechazo.
    contradice = bool(etiquetas) or intencion != "route_scheduling" or (
        contesto == "affirm" and senal != "affirm") or (
        contesto == "negate" and senal == "correction")
    if contesto and contradice:
        sigue = {**prev, **{k: v for k, v in campos.items() if v}}
        if contesto == "affirm":
            sigue["_address_confirmation_pending"] = False
        proximo = missing_route_field(session, sigue)
        texto = f"Perfecto. {missing_route_field_question(proximo)}" if proximo else "Perfecto."
        if "?" in mensaje and intencion not in _OTRO_SERVICIO:
            texto = ai_response.get("reply") or texto  # además preguntó algo: no se pierde la respuesta
        ai_response.update({**base_route_response(texto, campos), "user_intent_signal": contesto})
        return None
    if contesto:
        return None
    if senal == "cancel" and prev.get("patient_name"):
        return salidas.confirmar_cancelacion(prev)
    if (intencion in _OTRO_SERVICIO and len(tokenize(mensaje)) <= _CORTO
            and NO_ENTENDI not in _last_bot_message(history)):
        return salidas.pregunta_pendiente(session, prev, NO_ENTENDI)
    return None
