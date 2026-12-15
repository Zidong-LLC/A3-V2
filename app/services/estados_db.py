"""Lecturas para avanzar las etapas solas (decisión 018): órdenes abiertas e informes de Anarvet."""
from app.services.db import _client

# Etapas en las que una orden todavía puede avanzar con lo que trae Anarvet.
ABIERTAS = ("received", "error_pending_assignment", "assigned", "on_route", "picked_up", "in_lab")


def ordenes_abiertas(desde: str) -> list[dict]:
    """Órdenes de recogida creadas desde `desde` (ISO) que todavía no tienen resultado."""
    return (_client.table("requests")
            .select("id, order_number, client_id, patient_name, owner_name, status, created_at")
            .eq("service_area", "route_scheduling").in_("status", list(ABIERTAS))
            .gte("created_at", desde).limit(2000).execute().data) or []


def informes_anarvet(cods: list[str], desde_fecha: str) -> list[dict]:
    """Una fila por solicitud de Anarvet (vista materializada, migración 037)."""
    if not cods:
        return []
    filas, inicio = [], 0
    while True:
        lote = (_client.table("anarvet_informes_mat")
                .select("codigo, fecha_solicitud, cod_cliente, mascota, nombre_propietario, analitos, analitos_validados")
                .in_("cod_cliente", cods).gte("fecha_solicitud", desde_fecha)
                .range(inicio, inicio + 999).execute().data) or []
        filas += lote
        if len(lote) < 1000:
            return filas
        inicio += 1000


def mapa_clientes() -> dict[str, list[str]]:
    """client_id → sus códigos de cliente en Anarvet (cruce ya hecho en anarvet_client_map)."""
    filas = _client.table("anarvet_client_map").select("cod_cliente, client_id").limit(5000).execute().data or []
    mapa: dict[str, list[str]] = {}
    for fila in filas:
        if fila.get("client_id"):
            mapa.setdefault(str(fila["client_id"]), []).append(str(fila["cod_cliente"]))
    return mapa


def orden(request_id: str) -> dict | None:
    filas = (_client.table("requests").select("id, order_number, client_id, patient_name, owner_name, status")
             .eq("id", request_id).limit(1).execute().data)
    return filas[0] if filas else None


def ordenes_sin_resultado(client_id: str, desde: str) -> list[dict]:
    """Órdenes del cliente que todavía esperan su resultado (para atarles el PDF que se sube)."""
    return (_client.table("requests")
            .select("id, order_number, client_id, patient_name, owner_name, status, exam_type, created_at")
            .eq("client_id", client_id).eq("service_area", "route_scheduling")
            .not_.in_("status", ["sent", "cancelled"]).gte("created_at", desde)
            .order("created_at", desc=True).limit(500).execute().data) or []
