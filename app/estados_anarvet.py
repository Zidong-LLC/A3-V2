"""Las etapas del laboratorio avanzan solas con lo que trae Anarvet (decisión 018, 2026-12-11).

La plataforma ya lee Anarvet cada hora (cron de Render). Después de cada lectura se cruzan las
órdenes abiertas con las solicitudes de Anarvet:

- misma veterinaria (cruce ya hecho en anarvet_client_map),
- mismo paciente (sin tildes, mayúsculas ni signos) y, si los dos lo tienen, propietario compatible,
- solicitud dentro de los VENTANA_DIAS siguientes a la orden (un día antes también cuenta).

Si la solicitud existe, la orden está «En laboratorio» (y por eso también fue recogida); cuando
Anarvet valida todos sus analitos se guarda `processed`, que se ve igual (decisión 024). Si una
solicitud calza con más de una orden, no se mueve ninguna: nunca se adivina. Solo avanza.
"""
import logging
import re
import unicodedata
from datetime import date, datetime, timedelta

from app import estados
from app.config import APP_TIMEZONE
from app.services import estados_db

log = logging.getLogger(__name__)
VENTANA_DIAS = 10
DIAS_ATRAS = 30  # órdenes abiertas más viejas que esto no se miran


def norm(texto) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", sin_tildes.lower()).split())


def _compatibles(a, b) -> bool:
    """Propietarios: si falta alguno no se descarta; si están los dos, comparten una palabra."""
    pa = {p for p in norm(a).split() if len(p) > 2}
    pb = {p for p in norm(b).split() if len(p) > 2}
    return not pa or not pb or bool(pa & pb)


def calza(orden: dict, propietario, fecha: date | None) -> bool:
    """¿La orden puede ser la de esa solicitud? Propietario compatible y fecha dentro de la ventana."""
    creada = _dia(orden.get("created_at"))
    return bool(creada and fecha and creada - timedelta(days=1) <= fecha <= creada + timedelta(days=VENTANA_DIAS)
                and _compatibles(orden.get("owner_name"), propietario))


def _dia(valor) -> date | None:
    try:
        texto = str(valor or "")
        if "T" in texto:
            return datetime.fromisoformat(texto.replace("Z", "+00:00")).astimezone(APP_TIMEZONE).date()
        return date.fromisoformat(texto[:10])
    except ValueError:
        return None


def etapa(informe: dict) -> str:
    analitos = int(informe.get("analitos") or 0)
    validados = int(informe.get("analitos_validados") or 0)
    return "processed" if analitos and validados >= analitos else "in_lab"


def cruzar(ordenes: list[dict], informes: list[dict], mapa: dict[str, list[str]]) -> list[tuple[dict, dict]]:
    """Pares (orden, informe) sin ambigüedad. Función pura: no lee ni escribe nada."""
    cliente_de = {cod: cid for cid, cods in mapa.items() for cod in cods}
    indice: dict[tuple[str, str], list[dict]] = {}  # (cliente, paciente) → sus solicitudes
    for inf in informes:
        cid = cliente_de.get(str(inf.get("cod_cliente")))
        if cid:
            indice.setdefault((cid, norm(inf.get("mascota"))), []).append(inf)
    candidatos: dict[str, list[dict]] = {}
    ordenes_de: dict[str, set[str]] = {}
    for orden in ordenes:
        paciente = norm(orden.get("patient_name"))
        if not paciente:
            continue
        for inf in indice.get((str(orden.get("client_id")), paciente), []):
            if calza(orden, inf.get("nombre_propietario"), _dia(inf.get("fecha_solicitud"))):
                candidatos.setdefault(orden["id"], []).append(inf)
                ordenes_de.setdefault(str(inf["codigo"]), set()).add(orden["id"])
    pares = []
    for orden in ordenes:
        opciones = sorted(candidatos.get(orden["id"], []), key=lambda i: str(i.get("fecha_solicitud")))
        if opciones and len(ordenes_de[str(opciones[0]["codigo"])]) == 1:
            pares.append((orden, opciones[0]))
    return pares


def aplicar(hoy: date | None = None) -> dict:
    """Lee, cruza y avanza. Devuelve cuántas órdenes miró y cuántas movió. Nunca lanza."""
    resultado = {"ordenes": 0, "cruzadas": 0, "avanzadas": 0}
    try:
        hoy = hoy or datetime.now(APP_TIMEZONE).date()
        desde = hoy - timedelta(days=DIAS_ATRAS)
        ordenes = estados_db.ordenes_abiertas(desde.isoformat())
        mapa = estados_db.mapa_clientes()
        cods = sorted({cod for o in ordenes for cod in mapa.get(str(o.get("client_id")), [])})
        informes = estados_db.informes_anarvet(cods, (desde - timedelta(days=1)).isoformat())
        pares = cruzar(ordenes, informes, mapa)
        resultado.update(ordenes=len(ordenes), cruzadas=len(pares))
        for orden, inf in pares:
            resultado["avanzadas"] += estados.avanzar(orden, etapa(inf), "Anarvet",
                                                      {"anarvet_codigo": str(inf.get("codigo"))})
    except Exception as exc:  # noqa: BLE001 — el sync de Anarvet ya terminó; esto no lo frena
        log.exception("estados_anarvet: falló el cruce")
        resultado["error"] = str(exc)[:200]
    log.info("estados_anarvet: %s", resultado)
    return resultado
