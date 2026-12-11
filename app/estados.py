"""Etapas de una orden: una sola lista para toda la plataforma (decisión 018, 2026-12-11).

A3 se quejaba de mover a mano, orden por orden, nueve estados con 250 órdenes por día. Ahora el
recorrido normal son cinco etapas que avanzan solas:

  Programada → Recogida → En laboratorio → Resultado listo → Resultado enviado
  (al crearse)  («Recogí» o   (Anarvet registra  (Anarvet valida)  (se publica el PDF)
                 Anarvet)      la solicitud)

«Recibida» y «En ruta» quedan solo para órdenes viejas. El cambio a mano sigue existiendo
para corregir o cancelar. Son los mismos valores que ya admite la base: sin migración.
"""
import logging
from datetime import datetime, timezone

from app.services import db

log = logging.getLogger(__name__)

ETIQUETAS = {
    "assigned": "Programada",
    "picked_up": "Recogida",
    "in_lab": "En laboratorio",
    "processed": "Resultado listo",
    "sent": "Resultado enviado",
    "error_pending_assignment": "Sin motorizado",
    "cancelled": "Cancelada",
    "received": "Recibida",
    "on_route": "En ruta",
}
RECORRIDO = ("assigned", "picked_up", "in_lab", "processed", "sent")
_MANUALES = RECORRIDO + ("error_pending_assignment", "cancelled")
_ORDEN = {"received": 0, "error_pending_assignment": 0, "assigned": 1, "on_route": 1,
          "picked_up": 2, "in_lab": 3, "processed": 4, "sent": 5}


def etiqueta(estado: str | None) -> str:
    return ETIQUETAS.get(str(estado or ""), str(estado or ""))


def opciones(actual: str | None = None) -> list[dict]:
    """Opciones del selector a mano: las del recorrido; una etapa vieja solo si la orden la tiene."""
    valores = list(_MANUALES)
    if actual and actual not in valores and actual in ETIQUETAS:
        valores.insert(0, actual)
    return [{"value": v, "label": ETIQUETAS[v]} for v in valores]


def opciones_todas() -> list[dict]:
    """Para un selector compartido por muchas filas: el recorrido primero y, al final, las
    etapas viejas («Recibida», «En ruta») para que una orden que las tenga se vea bien."""
    return [{"value": v, "label": ETIQUETAS[v]} for v in (*_MANUALES, "received", "on_route")]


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
