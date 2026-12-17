"""El dato que el cliente acaba de dar manda sobre la ETIQUETA que le puso el modelo (decisión 027).

El modelo devuelve dos cosas por turno: los datos que captó y una etiqueta (intención + señal).
Cuando se contradicen —contestó «Persa» a «¿cuál es la raza?» y la etiqueta dice «cancelar»— las
reglas de más abajo le creían a la etiqueta y la orden se perdía. Acá, ANTES de cualquier regla:

- Contestó lo que se le preguntó y no dijo nada de irse a otro lado → vale como respuesta.
- La etiqueta dice «cancelar» y el mensaje no → se pregunta antes de borrar la orden.
- Corrigió un dato desde el resumen → se vuelve a mostrar el resumen con el cambio, en el campo
  que leyó el modelo («el paciente es macho» quedaba como NOMBRE del paciente; decisión 028).
- Lo manda a otro servicio por una palabra suelta que no lo dice → se repregunta una vez.

Las palabras de acá no deciden qué quiso el cliente: solo comprueban que la etiqueta tenga algún
respaldo en el mensaje. Si lo tiene, o si no hubo respuesta, todo sigue como siempre.
"""
import re

from app import opciones_cerradas, salidas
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
from app.detectors.analisis import _is_generic_blood_analysis, _proceed_phrase_in_text
from app.flow import base_route_response, missing_route_field, missing_route_field_question
from app.lectura_directa import _NADA, NO_ENTENDI
from app.messages import CORRECTION_PROMPT
from app.opciones_cerradas import SIN_OBSERVACIONES
from app.text import as_text_items, tokenize

_SALTOS = frozenset({"cancel", "another_order", "change_client", "new_branch", "same_as_previous",
                     "new_or_unregistered_client", "farewell"})
_OTRO_SERVICIO = frozenset({"results", "accounting", "new_client"})
_CORREGIBLES = ("pickup_address", "requesting_doctor", "species", "breed", "sex", "patient_age",
                "owner_name", "sample_taken_date", "observations")
_DE_TEXTO_LIBRE = frozenset({"requesting_doctor", "patient_name", "breed", "owner_name", "sample_taken_date"})
_CON_LETRAS = frozenset({"requesting_doctor", "patient_name", "species", "breed", "sex", "owner_name"})
_SI_CLARO = frozenset({"si", "sí", "claro", "dale", "asi", "así"})
_OTRA_PREGUNTA = ("_offering_extra_analysis", "_test_menu_options", "_profile_menu_options", "_awaiting_additional_test")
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


def paciente_dictado(campos: dict, prev: dict, mensaje: str) -> dict:
    """Los datos del paciente NUEVO que el cliente dictó en este mensaje («ahora Nala, perra labrador
    de 3 años»); vacío si no nombró a nadie o es un paciente que ya está en el pedido."""
    nombre, dichas = tokenize(str(campos.get("patient_name") or "")), set(tokenize(mensaje))
    if not nombre or not set(nombre) <= dichas or not _cambio("patient_name", campos, prev) or _dos_pacientes(campos):
        return {}
    cargados = {" ".join(tokenize(str(o.get("patient_name") or ""))) for o in prev.get("_pedido_ordenes") or []
                if isinstance(o, dict)}
    if " ".join(nombre) in cargados:
        return {}
    return {k: campos[k] for k in ("patient_name", "species", "breed", "sex", "patient_age", "owner_name")
            if campos.get(k) and (campos[k] != prev.get(k) or set(tokenize(str(campos[k]))) & dichas)}


def _dos_pacientes(campos: dict) -> tuple[str, str] | None:
    """«Roku y Nala» → («Roku», «Nala»). Solo con nombres: «la perra Luna y el gato» lo lee el modelo."""
    partes = re.split(r"\s*(?:,|/|&|\n|\s[ye]\s)\s*", str(campos.get("patient_name") or "").strip(), maxsplit=1)
    if len(partes) != 2 or not all(0 < len(p.split()) <= 3 for p in partes) or {"no", "orden", "ordenes"} & set(tokenize(" ".join(partes))):
        return None
    return partes[0], partes[1]


def _uno_por_orden(session: dict, prev: dict, campos: dict, nombres: tuple[str, str]) -> dict:
    """Cada orden es de UN paciente. «roku y nala» quedaba como un solo paciente, «Felino y Canino»,
    con los análisis de los dos sumados, y desde el resumen no había forma de separarlos (ERR-213)."""
    propios = {k: v for k, v in campos.items() if v and not re.search(r"\s[ye]\s|,|;", str(v))}
    sigue = {**prev, **propios, "patient_name": nombres[0]}
    aviso = (f"Cada orden es para un solo paciente. Empecemos con {nombres[0]}; al terminar cargamos la de "
             f"{nombres[1]}. ")
    return salidas.pregunta_pendiente(session, sigue, aviso)


def _cambio(campo: str, campos: dict, prev: dict) -> bool:
    if campo == "exam_type":
        return bool(set(as_text_items(campos.get("selected_tests"))) - set(as_text_items(prev.get("selected_tests")))
                    or any(campos.get(k) and campos.get(k) != prev.get(k)
                           for k in ("exam_type", "_selected_profile_code")))
    return bool(campos.get(campo) and campos.get(campo) != prev.get(campo))


def _corregidos(prev: dict, campos: dict, mensaje: str) -> dict:
    """Los datos que cambiaron Y que el cliente escribió en este mensaje. Que el modelo reescriba
    «Dra Ruiz» como «Dra. Ruiz» no es una corrección."""
    dichas = {t[:4] for t in tokenize(mensaje)}
    return {c: campos[c] for c in _CORREGIBLES if _cambio(c, campos, prev)
            and {t[:4] for t in set(tokenize(str(campos[c]))) - set(tokenize(str(prev.get(c) or "")))} & dichas}


def _tomar_lo_anunciado(falta: str | None, campos: dict, prev: dict, ai_response: dict, mensaje: str) -> None:
    """El modelo contestó «registro a Miguel Ángel Rojas como propietario» y dejó el campo vacío:
    el bot volvía a preguntar lo mismo. Solo si repite el mensaje ENTERO del cliente."""
    if (falta in _DE_TEXTO_LIBRE and not campos.get(falta) and "?" not in mensaje
            and ai_response.get("user_intent_signal") == "provides_requested_data" and tokenize(mensaje)
            and " ".join(tokenize(mensaje)) in " ".join(tokenize(ai_response.get("reply") or ""))):
        campos[falta] = mensaje.strip()


def _respuesta(session: dict, prev: dict, campos: dict, history: list[dict], mensaje: str,
               senal: str | None = None) -> str | None:
    """La señal que corresponde si el cliente contestó lo que se le preguntó; None si no."""
    confirma = _is_bare_confirmation(mensaje)
    if prev.get("_stable_confirm_pending"):
        return "affirm" if confirma or (_is_same_as_previous(mensaje) and len(tokenize(mensaje)) <= 4) else None
    if prev.get("_offering_extra_analysis"):
        if _says_thats_all(mensaje) or _proceed_phrase_in_text(mensaje) or _es_negacion_pelada(mensaje):
            return "negate"
        if confirma:
            # «sí» pide agregar; «ok» o «confirmada» no dicen cuál de las dos: ahí vale la lectura.
            if "asi" in tokenize(mensaje):
                return "negate"
            return senal if senal == "negate" and "si" not in tokenize(mensaje) else "affirm"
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
    if falta == "exam_type" and _is_generic_blood_analysis(mensaje) and len(tokenize(mensaje)) <= 6:
        campos["exam_type"] = mensaje.strip()  # el modelo a veces inventaba un perfil y no se abría el menú
    etiquetas = [e for e in (senal if senal in _SALTOS else None, intencion if intencion in _OTRO_SERVICIO else None) if e]
    otra_identidad = any(_cambio(k, campos, prev) for k in ("clinic_name", "tax_id"))
    otro_paciente = bool(prev.get("patient_name")) and _cambio("patient_name", campos, prev)
    if otra_identidad or otro_paciente or any(_respalda(e, mensaje) for e in etiquetas):
        return None

    if falta == "patient_name":
        dos = _dos_pacientes(campos)
        if dos:
            return _uno_por_orden(session, prev, campos, dos)
    if (falta == "observations" and not any(prev.get(k) for k in _OTRA_PREGUNTA) and tokenize(mensaje) and set(tokenize(mensaje)) <= _NADA):
        campos["observations"] = SIN_OBSERVACIONES
    if falta in _CON_LETRAS and re.fullmatch(r"\W*\d{1,3}\W*", mensaje or ""):
        return salidas.pregunta_pendiente(session, prev, NO_ENTENDI)  # «7» no es el propietario
    _tomar_lo_anunciado(falta, campos, prev, ai_response, mensaje)
    if falta is None and opciones_cerradas.numero_en(mensaje) and not prev.get("_awaiting_additional_test"):
        # El resumen no tiene opciones numeradas: un «1» no dice si confirma o si cambia algo.
        return salidas.pregunta_pendiente(session, prev, NO_ENTENDI)
    ultimo = _last_bot_message(history)
    if falta is None and ("¿Confirmas" in ultimo or CORRECTION_PROMPT in ultimo) and not any(
            prev.get(k) for k in ("_offering_extra_analysis", "_stable_confirm_pending", "_awaiting_additional_test")):
        corregidos = _corregidos(prev, campos, mensaje)
        prev.update(corregidos)
        if corregidos and not _cambio("exam_type", campos, prev):
            return salidas.pregunta_pendiente(session, prev)
    if (prev.get("_offering_extra_analysis") and senal == "affirm" and _is_bare_confirmation(mensaje)
            and not set(tokenize(mensaje)) & _SI_CLARO and not _says_thats_all(mensaje)
            and not _proceed_phrase_in_text(mensaje)):
        # «confirmada» o «listo» no dicen si agrega otro o la deja así: se pregunta, no se adivina.
        return salidas.pregunta_pendiente(session, prev, NO_ENTENDI)
    contesto = _respuesta(session, prev, campos, history, mensaje, senal)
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
        contesto == "negate" and senal == "correction") or (
        prev.get("_offering_extra_analysis") and contesto == "provides_requested_data" and senal == "correction")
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
