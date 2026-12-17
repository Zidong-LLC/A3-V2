"""Qué pregunta está esperando respuesta, dicho al modelo con todas las letras (decisión 028).

El modelo recibía la fase y los datos, pero nunca QUÉ se le había preguntado al cliente: lo tenía
que deducir del historial. Por eso «5 A» no era una edad, «Agregar coprológico» era una corrección
y «ok» dependía de la suerte. Acá se arma ese dato a partir del ESTADO, junto con las formas cortas
en que contestan los clientes reales. No decide nada: solo se lo cuenta al modelo.
"""
from app import opciones_cerradas, orden_analisis
from app.detectors import _last_bot_message
from app.flow import missing_route_field, missing_route_field_question
from app.messages import EXTRA_ANALYSIS_OFFER, PEDIDO_CLOSING_PROMPT, PEDIDO_CLOSING_QUESTION

_OFERTA = (
    "Si quiere sumar un análisis, lo nombre o no, es affirm: NUNCA correction ni another_order (la orden es la "
    "misma). Si lo nombra o da el código, es provides_requested_data y va en selected_tests. Si la quiere como "
    "está («no», «ninguno», «con ese está bien», «déjalo así», «confirmada», «listo», «ok») es negate. "
    "another_order es SOLO si pide otra orden o describe a otro paciente.")
_RESUMEN = (
    "Si está de acuerdo («ok», «sí», «confirmada», «está bien eso») es affirm. Si trae un dato distinto es "
    "correction y el valor NUEVO va en su campo (no en otro). Si pide sumar un análisis es correction y el "
    "análisis va en selected_tests. Un «no» solo no dice qué cambiar: negate.")
_PEDIDO = (
    "La orden ya está registrada. Otra orden u otro paciente es another_order. «No», «ninguna más», «con eso», "
    "«listo» o hablar del pago es farewell: ya no carga más.")
_CAMPO = {
    "client": "El NIT, el nombre de la veterinaria o el del médico es provides_client_identifier.",
    "requesting_doctor": "Lo que escriba es el nombre del médico.",
    "patient_name": "Una palabra suelta es el nombre del paciente, aunque parezca nombre de persona. Si "
                    "nombra dos pacientes, escribe los dos tal cual («Roku y Nala»).",
    "species": "Suele mandar varios datos juntos («Felino, Hembra, Persa»): captura todos.",
    "breed": "Una palabra suelta es la raza («Persa», «criollo», «mestizo»).",
    "sex": "«H» es Hembra y «M» es Macho.",
    "patient_age": "La unidad puede venir abreviada o con un error de tipeo: «5 A» o «5 alos» es 5 años, «3 m» es "
                   "3 meses. Guárdala escrita completa. Un número SIN nada más no dice la unidad: ahí pregúntala.",
    "owner_name": "Lo que escriba es el nombre del propietario.",
    "sample_taken_date": "Cualquier fecha o momento vale tal cual («hoy», «17 octubre»).",
    "exam_type": "Un número de 3 o 4 cifras es un código del catálogo; puede dar varios.",
    "observations": "«No», «sin», «ninguna», «no gracias» es negate con observations = «sin observaciones». "
                    "Cualquier otra cosa que cuente ES la observación.",
}


def _cargados(prev: dict) -> str:
    """Lo que la orden ya tiene, y cómo contar un cambio: solo lo que cambia (ERR-215)."""
    codigos = [] if prev.get("_order_registered") else orden_analisis.codigos(prev)
    if not codigos:
        return ""
    return (f"ANÁLISIS YA CARGADOS EN ESTA ORDEN: {', '.join(codigos)}. Si el cliente pide un cambio, devuelve SOLO el "
            "cambio, con los códigos del catálogo: en selected_tests lo que se AGREGA, en removed_tests lo que se QUITA. "
            "«Cambia X por Y», «en vez de X, Y» y «era Y, no X» llenan los dos. «Solo X» o «mejor X» dejan en "
            "removed_tests lo que ya no va. Si no pide ningún cambio de análisis, los dos van en null.\n")


def describir(session: dict, prev: dict, history: list[dict]) -> str | None:
    """El bloque «PREGUNTA ABIERTA» para el estado del modelo, o None si no hay ninguna."""
    ultimo = _last_bot_message(history)
    if "¿Cargamos otra orden, o cerramos el pedido?" in ultimo and not prev.get("patient_name"):
        pregunta = "¿Cargamos otra orden, o cerramos el pedido?"
        guia = ("Se acaba de descartar una orden. Si da el nombre o los datos de un paciente, aunque sea el mismo, es "
                "provides_requested_data: captúralos. «Otra» es another_order; cerrar o pagar es farewell.")
    elif opciones_cerradas.CONFIRMA_CANCELAR in ultimo:
        pregunta, guia = opciones_cerradas.CONFIRMA_CANCELAR, "Sí es cancel; no es negate (sigue con la orden)."
    elif prev.get("_pedido_awaiting_payment"):
        pregunta, guia = PEDIDO_CLOSING_QUESTION, "La forma de pago va en payment_method."
    elif prev.get("_pedido_offer_pending") or prev.get("_order_registered"):
        pregunta, guia = PEDIDO_CLOSING_PROMPT, _PEDIDO
    elif session.get("intent_current") != "route_scheduling" or prev.get("_handoff_offer_pending"):
        return None
    elif prev.get("_stable_confirm_pending"):
        pregunta = "¿Confirmas estos datos de la orden anterior o quieres cambiar alguno?"
        guia = "«Ok», «sí», «los mismos» es affirm. Otra dirección u otro médico para la misma veterinaria es correction."
    elif prev.get("_offering_extra_analysis"):
        pregunta, guia = EXTRA_ANALYSIS_OFFER, _OFERTA
    elif prev.get("_address_confirmation_pending"):
        pregunta = "¿Es correcta la dirección de retiro?"
        guia = "«Ok» o «sí» es affirm. Si escribe otra dirección es correction y va en pickup_address."
    else:
        falta = missing_route_field(session, prev)
        if falta is None:
            pregunta, guia = "¿Confirmas estos datos? (el resumen de la orden)", _RESUMEN
        elif falta in _CAMPO:
            pregunta, guia = missing_route_field_question(falta), _CAMPO[falta] + " Si contesta eso, es provides_requested_data."
            if falta in ("client", "observations"):
                guia = _CAMPO[falta]
        else:
            return None
    return (f"{_cargados(prev)}PREGUNTA ABIERTA (lo último que se le preguntó; su mensaje casi siempre la responde): {pregunta}\n"
            f"Cómo leer la respuesta: {guia}\n"
            "Todo dato que nombres en tu respuesta TIENE que estar en captured_fields: si dices que lo registras, "
            "guárdalo. Si el mensaje trae varios datos, van todos. "
            "Responde SOLO a este último mensaje: lo que preguntó antes ya se le contestó.")
