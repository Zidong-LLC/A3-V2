"""Qué veterinaria usa cada número de WhatsApp (tabla `client_phones`, migración 045)."""
from datetime import datetime, timezone

from app.services.db import _client

_PAGINA = 1000


def cliente_guardado(telefono: str) -> str | None:
    filas = _client.table("client_phones").select("client_id").eq("phone", telefono).execute().data
    return filas[0]["client_id"] if filas else None


def guardar(telefono: str, client_id: str) -> None:
    _client.table("client_phones").upsert({
        "phone": telefono, "client_id": client_id, "updated_at": datetime.now(timezone.utc).isoformat(),
    }, on_conflict="phone").execute()


def telefonos_de_clientes() -> list[dict]:
    """`id` y `phone` de los clientes activos."""
    filas, desde = [], 0
    while True:
        tanda = (_client.table("clients").select("id, phone").eq("is_active", True).order("id")
                 .range(desde, desde + _PAGINA - 1).execute().data) or []
        filas += tanda
        if len(tanda) < _PAGINA:
            return filas
        desde += _PAGINA
