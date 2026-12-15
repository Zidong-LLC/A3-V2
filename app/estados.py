"""Etapas de una orden: una sola lista para toda la plataforma (decisiones 018 y 024).

A3 (11/12): «resumir y dejar solo lo que necesitamos: es ilógico que haya nueve estados para 300
órdenes que lo hagamos manualmente». Una orden se ve en cuatro etapas y avanza sola:

  Programada →  Recogida  →  En laboratorio  →  Resultado en línea
  (tiene quién  («Recogí» del  (Anarvet registra  (se publica su PDF)
   la recoja)    mensajero)     la solicitud)

Fuera del recorrido quedan «Sin motorizado» (le falta quién la recoja) y «Cancelada».
«Facturada» no es una etapa: la factura se emite en cualquier momento, así que se ve como una
marca al lado (`app/pedidos_vista.py`). El cambio a mano queda para corregir o cancelar.

La base guarda los mismos valores de siempre, sin migración: los de `_SE_VE_COMO` se ven dentro
de otra etapa. `processed` (Anarvet ya validó el informe, falta publicarlo) sigue sirviendo por
dentro para elegir a qué orden va un PDF y para medir el tiempo de proceso.
"""
import logging
from datetime import datetime, timezone

from app import rules
from app.services import db

log = logging.getLogger(__name__)

ETIQUETAS = {
    "assigned": "Programada",
    "picked_up": "Recogida",
    "in_lab": "En laboratorio",
    "sent": "Resultado en línea",
    "error_pending_assignment": "Sin motorizado",
    "cancelled": "Cancelada",
}
_SE_VE_COMO = {"received": "assigned", "on_route": "assigned", "processed": "in_lab"}
ETIQUETAS.update({valor: ETIQUETAS[etapa] for valor, etapa in _SE_VE_COMO.items()})
RECORRIDO = ("assigned", "picked_up", "in_lab", "sent")
VISIBLES = RECORRIDO + ("error_pending_assignment", "cancelled")
_SIN_RECOGER = ("received", "error_pending_assignment", "assigned", "on_route")
_ORDEN = {"received": 0, "error_pending_assignment": 0, "assigned": 1, "on_route": 1,
          "picked_up": 2, "in_lab": 3, "processed": 4, "sent": 5}


def visible(estado: str | None) -> str:
    """La etapa en la que la gente ve la orden («processed» se ve como «in_lab»)."""
    valor = str(estado or "")
    return _SE_VE_COMO.get(valor, valor)


def valores(etapa: str) -> list[str]:
    """Los valores guardados que se ven como esa etapa, para filtrar en la base."""
    return [etapa, *(valor for valor, vista in _SE_VE_COMO.items() if vista == etapa)]


def etiqueta(estado: str | None) -> str:
    return ETIQUETAS.get(str(estado or ""), str(estado or ""))


def en_plural(etapa: str) -> str:
    """El nombre para un contador: «20 Programadas», «2 En laboratorio»."""
    nombre = etiqueta(etapa)
    return nombre if " " in nombre else f"{nombre}s"


def opciones() -> list[dict]:
    """El selector a mano: las cuatro etapas y «Cancelada». «Sin motorizado» no se elige: la pone
    y la saca la plataforma según la orden tenga quién la recoja (`segun_motorizado`)."""
    return [{"value": v, "label": ETIQUETAS[v]} for v in (*RECORRIDO, "cancelled")]


def segun_motorizado(orden: dict, courier_id: str | None) -> dict:
    """Lo que cambia en una orden sin recoger al ponerle o sacarle el motorizado: con uno queda
    «Programada» (con la fecha que le toca, si no tenía) y sin él, «Sin motorizado». Antes había
    que cambiar la etapa aparte, a mano. Una orden ya recogida no se mueve."""
    if orden.get("service_area") != "route_scheduling" or orden.get("status") not in _SIN_RECOGER:
        return {}
    if not courier_id:
        return {"status": "error_pending_assignment"}
    if orden.get("scheduled_pickup_date"):
        return {"status": "assigned"}
    return {"status": "assigned", "scheduled_pickup_date": rules.get_scheduled_pickup_date().isoformat()}


def es_avance(actual: str | None, nuevo: str) -> bool:
    """¿Pasar de `actual` a `nuevo` es ir hacia adelante? Una cancelada no se mueve sola."""
    if actual == "cancelled" or nuevo not in _ORDEN:
        return False
    return _ORDEN[nuevo] > _ORDEN.get(str(actual or ""), 0)


def avanzar(orden: dict, nuevo: str, origen: str, detalle: dict | None = None) -> bool:
    """Avanza la orden a `nuevo` si es un paso hacia adelante. Deja el evento en su historial
    y, al pasar a «Recogida» (o más allá) por primera vez, le avisa al cliente. Nunca lanza."""
    actual = orden.get("status")
    if not orden.get("id") or not es_avance(actual, nuevo):
        return False
    try:
        db.update_request(orden["id"], {"status": nuevo})
        db.create_request_event(orden["id"], "dashboard_status_update", {
            "status": nuevo, "status_label": ETIQUETAS[nuevo], "updated_by": origen,
            "source": "automatico", "updated_at": datetime.now(timezone.utc).isoformat(), **(detalle or {})})
    except Exception:  # noqa: BLE001 — una orden que falla no frena a las demás
        log.exception("estados: no se pudo pasar %s a %s", orden.get("order_number"), nuevo)
        return False
    if _ORDEN.get(str(actual or ""), 0) < _ORDEN["picked_up"] <= _ORDEN[nuevo] and nuevo != "sent":
        from app import avisos_cliente  # diferido: avisos importa servicios de chat

        avisos_cliente.muestra_recogida({**orden, "status": nuevo})
    log.info("estados: %s %s → %s (%s)", orden.get("order_number"), actual, nuevo, origen)
    return True
