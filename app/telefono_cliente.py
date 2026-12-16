"""Reconocer a la veterinaria por el número de WhatsApp (pedido de A3, reunión del 11/12).

Primero el número que ya registró una orden; si no, el teléfono de la ficha del cliente, solo
cuando es de UNA veterinaria. El bot igual muestra el nombre y pregunta la dirección, así que
un número prestado se corrige en ese paso. No abre resultados: para eso se sigue pidiendo
nombre y NIT (regla del usuario, 2026-10-28).

Si algo falla, el bot pide el NIT como siempre y queda el aviso en el registro.
"""
import logging
import re

from app.services import db, telefonos_db

logger = logging.getLogger(__name__)


def _ultimos10(telefono) -> str:
    digitos = re.sub(r"\D", "", str(telefono or ""))
    return digitos[-10:] if len(digitos) >= 10 else ""


def buscar(telefono: str) -> dict | None:
    """La veterinaria activa de ese número, o None."""
    numero = _ultimos10(telefono)
    if not numero:
        return None
    try:
        guardado = telefonos_db.cliente_guardado(numero)
        cliente = db.get_client_by_id(guardado) if guardado else None
        if cliente:
            return cliente
    except Exception as exc:  # noqa: BLE001 — sin la tabla queda el teléfono de la ficha
        logger.warning("teléfono del cliente: no se pudo leer lo guardado: %s", exc)
    try:
        ids = {c["id"] for c in telefonos_db.telefonos_de_clientes() if _ultimos10(c.get("phone")) == numero}
        return db.get_client_by_id(ids.pop()) if len(ids) == 1 else None
    except Exception as exc:  # noqa: BLE001
        logger.warning("teléfono del cliente: no se pudo buscar en las fichas: %s", exc)
        return None


def recordar(telefono: str, client_id: str | None) -> None:
    """Ese número registró una orden de esa veterinaria. Nunca interrumpe el registro."""
    numero = _ultimos10(telefono)
    if not numero or not client_id:
        return
    try:
        telefonos_db.guardar(numero, client_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("teléfono del cliente: no se pudo guardar: %s", exc)
