"""Resolución de motorizado por zona territorial — pura, sin I/O.

Recibe los datos del cliente (dirección y zona en texto libre) y las filas ya
leídas de Supabase; devuelve el motorizado que cubre esa ubicación o None.
Precedencia espejo del mapa del dashboard: la cobertura manual por localidad
(courier_locality_coverage) pisa al motorizado base de la zona
(territorial_zones). Sin geocoding: solo la cascada determinista de
territory.suggest_zone_for_location (barrio → dirección → localidad → zona) y, si
no reconoce nada, la localidad escrita en el campo «ciudad».
"""
from functools import lru_cache

from app import municipios as municipios_mod
from app import territory


@lru_cache(maxsize=4096)
def sugerencia_por_ciudad(city: str | None) -> dict:
    """Muchos clientes traen la localidad en el campo «ciudad» y no en «zona»: «Timiza,
    Kennedy», «Castilla», «Suba». Sin leerlo, 95 clientes quedaban sin zona y el bot no les
    podía asignar motorizado (ERR-193). Acepta «Barrio, Localidad», un barrio o una
    localidad; «Bogotá, D.C.» no ubica nada. En caché: el dashboard lo pide por cada cliente."""
    partes = [p.strip() for p in str(city or "").split(",") if p.strip()]
    if not partes:
        return {"match_type": "none"}
    localidad = partes[-1] if len(partes) > 1 else None
    sugerencia = territory.suggest_zone_for_location(neighborhood=partes[0], locality=localidad)
    if sugerencia.get("match_type") == "none":
        sugerencia = territory.suggest_zone_for_location(locality=partes[-1])
    if sugerencia.get("match_type") == "none":
        sugerencia = _localidad_dentro(city)
    return sugerencia


_LOCALIDADES = sorted({(codigo, nombre) for filas in territory.ZONE_LOCALITIES.values()
                       for codigo, nombre, _ in filas}, key=lambda par: -len(par[0]))


def _localidad_dentro(texto: str | None) -> dict:
    """La localidad escrita como palabra dentro de la ciudad: «Bosa Laureles», «Roma Kennedy»
    (decisión 020). «Santa Fe de Bogotá» es Bogotá, no la localidad Santa Fe."""
    clave = f"_{territory.normalize_key(texto).replace('santa_fe_de_bogota', 'bogota')}_"
    for codigo, nombre in _LOCALIDADES:
        if f"_{codigo}_" in clave:
            return territory.suggest_zone_for_location(locality=nombre)
    return {"match_type": "none"}


def _courier_id_from_coverage(locality_code: str | None, coverage_rows: list[dict]) -> str | None:
    if not locality_code:
        return None
    for row in coverage_rows or []:
        if str(row.get("locality_code") or "") == str(locality_code):
            payload = row.get("couriers") if isinstance(row.get("couriers"), dict) else {}
            courier_id = str(row.get("courier_id") or payload.get("id") or "").strip()
            return courier_id or None
    return None


def _courier_id_from_zone(zone_number: int | None, zone_rows: list[dict]) -> str | None:
    if not zone_number:
        return None
    for row in zone_rows or []:
        if row.get("zone_number") == zone_number:
            courier_id = str(row.get("courier_id") or "").strip()
            return courier_id or None
    return None


def courier_de_zona(zone_number: int | None, couriers: list[dict], zone_rows: list[dict]) -> dict | None:
    """El motorizado a cargo de una zona, por su id. Buscarlo por el nombre fallaba al cambiarle
    el nombre (la zona quedaba a cargo de alguien que no existe) o al trasladar la zona a otro
    (seguía saliendo el anterior). El nombre queda de respaldo para una zona sin id (decisión 022)."""
    courier_id = _courier_id_from_zone(zone_number, zone_rows)
    if courier_id:
        return next((c for c in couriers or [] if str(c.get("id") or "") == courier_id), None)
    nombre = territory.normalize_key(territory.ZONE_COURIERS.get(zone_number))
    return next((c for c in couriers or [] if nombre and territory.normalize_key(c.get("name")) == nombre), None)


def resolve_zone_courier(
    *,
    address: str | None,
    zone_text: str | None,
    coverage_rows: list[dict],
    zone_rows: list[dict],
    city: str | None = None,
    municipios: list[dict] | None = None,
) -> dict | None:
    """Devuelve {courier_id, zone_number, locality_code, match_type, confidence,
    source} o None si la ubicación no se reconoce o la zona no tiene motorizado.
    Municipios cercanos (cierre v1): primero el campo municipio del cliente; la dirección
    solo si los barrios de Bogotá no reconocieron nada."""
    municipio = municipios_mod.coincide(city, municipios or [])
    suggestion = territory.suggest_zone_for_location(
        locality=zone_text, zone=zone_text, address=address
    )
    if suggestion.get("match_type") == "none":
        suggestion = sugerencia_por_ciudad(city)
    if not municipio and suggestion.get("match_type") == "none":
        municipio = municipios_mod.coincide(address, municipios or [])
    if municipio:
        courier_id = _courier_id_from_coverage(municipio["code"], coverage_rows)
        if courier_id:
            return {"courier_id": courier_id, "zone_number": None, "locality_code": municipio["code"],
                    "match_type": "municipio", "confidence": "high", "source": "municipio"}
    if suggestion.get("match_type") == "none":
        return None

    locality_code = suggestion.get("locality_code")
    zone_number = suggestion.get("zone_number")

    courier_id = _courier_id_from_coverage(locality_code, coverage_rows)
    source = "coverage"
    if not courier_id:
        courier_id = _courier_id_from_zone(zone_number, zone_rows)
        source = "zone"
    if not courier_id:
        return None

    return {
        "courier_id": courier_id,
        "zone_number": zone_number,
        "locality_code": locality_code,
        "match_type": suggestion.get("match_type"),
        "confidence": suggestion.get("confidence"),
        "source": source,
    }
