"""Emparejamiento automático de veterinarias de Anarvet (decisión 019, 2026-12-11).

Sin su código de Anarvet emparejado, las órdenes de una veterinaria no pasan solas a «En
laboratorio» ni a «Resultado listo» (decisión 018). El botón «Emparejar automáticamente» existía,
pero dependía de que alguien lo apretara; ahora el mismo criterio corre también después de cada
sync, antes del cruce de etapas.

El criterio no cambia (`anarvet_map.planificar`): solo se asigna cuando el nombre apunta a UN
cliente activo, o a duplicados del mismo NIT. Con dos candidatos distintos no elige. Y solo mira
códigos pendientes: lo que una persona emparejó a mano o marcó como «no es cliente» no se toca.
"""
import logging

from app import anarvet_map
from app.services import db

log = logging.getLogger(__name__)


def aplicar() -> dict:
    """Empareja lo inequívoco y devuelve los conteos. Nunca lanza: es un extra del sync."""
    resultado = {"aplicados": 0, "ambiguos": 0, "sin_candidato": 0, "errores": []}
    try:
        pendientes = db.list_anarvet_client_map(status="pending")
        if pendientes:
            plan = anarvet_map.planificar(pendientes, db.list_clients_with_assignment())
            resultado.update(ambiguos=len(plan["ambiguos"]), sin_candidato=len(plan["sin_candidato"]))
            for entrada in plan["automaticos"]:
                cod = entrada["pendiente"].get("cod_cliente")
                try:
                    db.assign_anarvet_client(cod, entrada["cliente"]["id"], "auto")
                    resultado["aplicados"] += 1
                except Exception as exc:  # noqa: BLE001 — una fila que falla no aborta el resto
                    resultado["errores"].append(f"{cod}: {exc}")
    except Exception as exc:  # noqa: BLE001 — el sync ya terminó; esto no lo frena
        log.exception("anarvet_automatch: falló el emparejamiento automático")
        resultado["error"] = str(exc)[:200]
    log.info("anarvet_automatch: %s", resultado)
    return resultado
