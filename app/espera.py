"""Cuánto esperar antes de contestar (decisión 028).

El bot espera varios segundos por si el cliente sigue escribiendo. Si contestó con el número de
una opción que el bot acaba de mostrar, no hay nada más que esperar: se contesta enseguida. No es
cero porque hay quien manda «1», «1» y «2» seguidos para corregirse (ERR-082). Un «5» a «¿qué edad
tiene?» no es una opción: ahí puede faltar el «años» y se espera lo de siempre.
"""
import logging
import re

from app.config import MESSAGE_DEBOUNCE_OPTION_SECONDS
from app.opciones_cerradas import numero_en
from app.services import db


def espera_corta(chat_id: str, texto: str) -> float | None:
    """Los segundos a esperar si es una opción numerada; None para la espera de siempre."""
    numero = numero_en(texto)
    if not numero or len(numero) > 2 or MESSAGE_DEBOUNCE_OPTION_SECONDS <= 0:
        return None
    try:
        ultimo = db.get_recent_messages(chat_id, limit=1)
    except Exception:  # sin base se espera lo de siempre: es solo una optimización
        logging.getLogger(__name__).warning("espera_corta: no se pudo leer el último mensaje", exc_info=True)
        return None
    if not ultimo or ultimo[-1].get("role") == "user":
        return None
    opcion = re.search(rf"^\s*{numero}[.)]\s", ultimo[-1].get("content") or "", re.M)
    return MESSAGE_DEBOUNCE_OPTION_SECONDS if opcion else None
