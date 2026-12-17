"""Preguntas cerradas con opciones numeradas (pedido de A3, 2026-10-29).

El personal de A3 pidió que las preguntas de sí/no del flujo de la orden («¿agregamos otro
análisis o la dejamos así?») se contesten con un número, como el menú de bienvenida. Un
número no tiene ambigüedad: «2» no puede caer en la rama de corrección ni leerse como otra
cosa.

Es UN mecanismo para todas las preguntas, sin lógica repetida por pregunta:
- Al salir, si la respuesta del bot contiene una pregunta cerrada conocida, se le anexan las
  opciones numeradas y se guarda qué significa cada número (`_opciones_cerradas`).
- Al entrar, si el cliente elige una opción (número, ordinal o su texto), el mensaje se
  traduce al texto que el flujo YA entiende. La marca vive un solo turno.
- La opción elegida trae su INTENCIÓN fija (`SENAL`) y el modelo no la interpreta: el 17/11 y
  el 11/12 leyó «agregar otro análisis» como «otra orden» y registró la orden (ERR-207/209).
"""
from app.messages import (
    EXTRA_ANALYSIS_OFFER,
    PAYMENT_METHOD_QUESTION,
    PEDIDO_CLOSING_PROMPT,
    PEDIDO_CLOSING_QUESTION,
    PEDIDO_OFFER_REASK,
)
from app.text import tokenize

CLAVE = "_opciones_cerradas"

OBSERVACION_PREGUNTA = (
    "Por último, ¿quieres dejar alguna observación para la orden o la registramos sin observaciones?"
)
# Respuesta a «Dejar una observación»: lo que el cliente escriba después se guarda tal cual.
OBSERVACION_ABIERTA = "Claro. ¿Qué observación quieres dejar?"
PIDE_OBSERVACION = "sí, quiero dejar una observación"
SIN_OBSERVACIONES = "sin observaciones"
# Antes de borrar una orden por una frase que no lo dice claro (decisión 027).
CONFIRMA_CANCELAR = "¿Quieres cancelar esta orden?"
SI_CANCELAR = "sí, cancela esta orden"
SIGUE_LA_ORDEN = "no, sigamos con esta orden"
# Cambiar los análisis de una orden ya registrada (decisión 029).
CONFIRMA_CAMBIO = "¿Confirmas el cambio?"
SI_CAMBIAR = "sí, confirmo el cambio"
NO_CAMBIAR = "no, dejarla como estaba"
REOFERTA_ESTABLES = "¿Confirmas o quieres cambiar alguno ("

_OTRA_ORDEN_O_CIERRE = [
    ("Otra orden para otro paciente", "otra orden para otro paciente"),
    ("Continuar con el pago", "no, eso es todo, cerramos el pedido"),
]
_FORMA_DE_PAGO = [
    ("Contraentrega con el motorizado", "contraentrega"),
    ("Pago en línea", "pago en línea"),
]

# (texto de la pregunta tal como la emite el bot, [(etiqueta, texto que el flujo entiende)]).
# El orden importa: se toma la PRIMERA pregunta que aparezca en la respuesta.
PREGUNTAS: list[tuple[str, list[tuple[str, str]]]] = [
    (EXTRA_ANALYSIS_OFFER, [
        ("Agregar otro análisis", "sí, quiero agregar otro análisis"),
        ("Dejarla así", "no, la dejamos así"),
    ]),
    (OBSERVACION_PREGUNTA, [
        ("Dejar una observación", PIDE_OBSERVACION),
        ("Sin observaciones", SIN_OBSERVACIONES),
    ]),
    (PEDIDO_CLOSING_PROMPT, _OTRA_ORDEN_O_CIERRE),
    (PEDIDO_OFFER_REASK, _OTRA_ORDEN_O_CIERRE),
    (PEDIDO_CLOSING_QUESTION, _FORMA_DE_PAGO),
    (PAYMENT_METHOD_QUESTION, _FORMA_DE_PAGO),
    (CONFIRMA_CANCELAR, [
        ("Sí, cancelar esta orden", SI_CANCELAR),
        ("No, seguir con la orden", SIGUE_LA_ORDEN),
    ]),
    (CONFIRMA_CAMBIO, [
        ("Sí, cambiarla", SI_CAMBIAR),
        ("No, dejarla como estaba", NO_CAMBIAR),
    ]),
]

# Reoferta de datos heredados: «¿Confirmas o quieres cambiar alguno (dirección, médico o
# análisis)?» — las opciones salen del paréntesis, que varía según lo que se heredó.
_CAMBIABLES = {
    "dirección": ("Cambiar la dirección", "quiero cambiar la dirección"),
    "médico": ("Cambiar el médico", "quiero cambiar el médico"),
    "análisis": ("Cambiar el análisis", "quiero cambiar el análisis"),
    "pago": ("Cambiar la forma de pago", "quiero cambiar la forma de pago"),
}

# Qué quiso decir el cliente al elegir cada opción (valores de `user_intent_signal`).
SENAL = {
    "sí, quiero agregar otro análisis": "affirm",
    "no, la dejamos así": "negate",
    PIDE_OBSERVACION: "affirm",
    SIN_OBSERVACIONES: "negate",
    "otra orden para otro paciente": "another_order",
    "no, eso es todo, cerramos el pedido": "farewell",
    "contraentrega": "provides_requested_data",
    "pago en línea": "provides_requested_data",
    "confirmo": "affirm",
    SI_CANCELAR: "cancel",
    SIGUE_LA_ORDEN: "negate",
    SI_CAMBIAR: "affirm",
    NO_CAMBIAR: "negate",
    **{texto: "correction" for _, texto in _CAMBIABLES.values()},
}
# El cliente escribió un número que no está en la lista: se repite la pregunta, no se adivina.
FUERA_DE_LISTA = "fuera_de_lista"

_ETIQUETA = {texto: tokenize(etiqueta) for etiqueta, texto in (
    [o for _, opciones in PREGUNTAS for o in opciones]
    + [("Confirmar estos datos", "confirmo")] + list(_CAMBIABLES.values()))}
_NUMERO = {"uno": "1", "una": "1", "primera": "1", "primero": "1", "dos": "2", "segunda": "2",
           "segundo": "2", "tres": "3", "tercera": "3", "tercero": "3", "cuatro": "4",
           "cuarta": "4", "cuarto": "4", "cinco": "5", "quinta": "5", "quinto": "5"}
_CORTESIA = {"por", "favor", "porfa", "porfavor", "gracias"}
_ANTES_DEL_NUMERO = {"opcion", "la", "el", "numero"}


def _opciones_de(reply: str) -> list[tuple[str, str]] | None:
    for pregunta, opciones in PREGUNTAS:
        if pregunta in reply:
            return opciones
    inicio = reply.find(REOFERTA_ESTABLES)
    if inicio < 0:
        return None
    dentro = reply[inicio + len(REOFERTA_ESTABLES):].split(")")[0]
    cambios = [_CAMBIABLES[c] for c in _CAMBIABLES if c in dentro]
    return [("Confirmar estos datos", "confirmo")] + cambios if cambios else None


def pregunta_en(texto: str) -> str | None:
    """La pregunta cerrada que contiene ese mensaje del bot, para poder repetirla."""
    for pregunta, _ in PREGUNTAS:
        if pregunta in texto:
            return pregunta
    inicio = texto.find(REOFERTA_ESTABLES)
    return texto[inicio:].split("?")[0] + "?" if inicio >= 0 else None


def _pregunta_de_siempre(reply: str, fields: dict) -> str:
    """El modelo a veces pregunta la observación con sus palabras: salía sin las opciones
    numeradas y el «1» siguiente no significaba nada. Se deja la pregunta fija."""
    pendiente = not fields.get("observations") and fields.get("patient_name") and any(
        fields.get(k) for k in ("exam_type", "selected_tests", "_selected_profile_code"))
    inicio = reply.rfind("¿")
    if not pendiente or inicio < 0 or "observaci" not in reply[inicio:] or OBSERVACION_PREGUNTA in reply:
        return reply
    fija = OBSERVACION_ABIERTA if reply[inicio:].startswith(("¿Qué", "¿Cuál")) else OBSERVACION_PREGUNTA
    return f"{reply[:inicio].rstrip().removesuffix('Claro.').rstrip()} {fija}".strip() if not reply.endswith(OBSERVACION_ABIERTA) else reply


def agregar(ai_response: dict) -> dict:
    """Anexa las opciones numeradas a la respuesta y guarda su significado para el turno
    siguiente. Con un menú de análisis/perfiles pendiente no hace nada: ahí los números ya
    son del menú."""
    fields = ai_response.get("captured_fields")
    reply = ai_response.get("reply") or ""
    if not isinstance(fields, dict) or CLAVE in fields:
        return ai_response
    if fields.get("_test_menu_options") or fields.get("_profile_menu_options"):
        return ai_response
    reply = ai_response["reply"] = _pregunta_de_siempre(reply, fields)
    opciones = _opciones_de(reply)
    if not opciones:
        return ai_response
    lineas = [f"{n}. {etiqueta}" for n, (etiqueta, _) in enumerate(opciones, start=1)]
    # Línea en blanco entre la pregunta y las opciones (pedido de A3, 29/10: «que se vea
    # bien separadito»).
    ai_response["reply"] = reply.rstrip() + "\n\n" + "\n".join(lineas)
    fields[CLAVE] = {str(n): texto for n, (_, texto) in enumerate(opciones, start=1)}
    return ai_response


def _tokens(mensaje: str) -> list[str]:
    return [t for t in tokenize(mensaje or "") if t not in _CORTESIA]


def _solo_numero(tokens: list[str]) -> list[str]:
    return [_NUMERO.get(t, t) for t in tokens if t not in _ANTES_DEL_NUMERO]


def numero_en(mensaje: str) -> str | None:
    """«2», «la dos», «opción 2» → «2». None si el mensaje dice algo más."""
    numero = _solo_numero(_tokens(mensaje))
    return numero[0] if len(numero) == 1 and numero[0].isdigit() else None


def leer(prev_captured: dict, user_message: str) -> tuple[str, str | None]:
    """(mensaje, intención): «2», «la segunda» o el texto de la opción → el texto que el flujo
    entiende y su `SENAL`. Con un número que no está en la lista, `FUERA_DE_LISTA`. Cualquier
    otra cosa queda intacta y sin intención: la lee el modelo.

    Borra la marca SIEMPRE: las opciones valen solo para la respuesta inmediata; un «2» dos
    turnos después ya no significa nada."""
    opciones = prev_captured.pop(CLAVE, None) if isinstance(prev_captured, dict) else None
    if not opciones:
        return user_message, None
    tokens, numero = _tokens(user_message), numero_en(user_message)
    for n, texto in opciones.items():
        etiqueta = _ETIQUETA.get(texto)
        if numero == n or (etiqueta and tokens in (etiqueta, [n, *etiqueta])):
            return texto, SENAL.get(texto)
    if numero and len(numero) <= 2:
        return user_message, FUERA_DE_LISTA
    return user_message, None


def traducir(prev_captured: dict, user_message: str) -> str:
    """Solo el texto de `leer`."""
    return leer(prev_captured, user_message)[0]
