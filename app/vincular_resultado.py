"""El PDF del resultado se ata solo a su orden (decisión 018, 2026-12-11).

En la prueba del 11/12 ninguno de los 9 resultados subidos estaba atado a su orden: quien
sube no escribe el número. Anarvet nombra el archivo «número de solicitud + paciente»
(«1109272279 Kookie.pdf») y la carga ya pone ese nombre en la fila; acá se le saca el número
y se busca, entre las órdenes de la veterinaria elegida que esperan resultado, la de ese
paciente. Si hay una sola, queda atada; si hay varias, gana la que ya está «Resultado
listo» (Anarvet la validó); si sigue habiendo dudas, no se ata: nunca se adivina.

Desde el 15/12 el paciente, el propietario y la fecha salen del propio informe
(app/datos_informe.py): con la fecha impresa, la orden además tiene que calzar como la exige el
cruce con Anarvet. Así el informe de otra «Luna» no termina en la orden equivocada.
"""
import logging
import re
from datetime import date, datetime, timedelta

from app.config import APP_TIMEZONE
from app.estados_anarvet import calza, norm
from app.services import estados_db

DIAS_ATRAS = 45
log = logging.getLogger(__name__)


def paciente_de(texto: str | None) -> str:
    """«1109272279 Kookie» → «kookie»: sin el número de solicitud de Anarvet."""
    return norm(re.sub(r"^[\d\s._-]+", "", str(texto or "")))


def orden_para(client_id: str | None, texto_paciente: str | None,
               propietario: str | None = None, ingreso: date | None = None) -> dict | None:
    paciente = paciente_de(texto_paciente)
    if not client_id or not paciente:
        return None
    desde = (datetime.now(APP_TIMEZONE) - timedelta(days=DIAS_ATRAS)).isoformat()
    try:
        ordenes = estados_db.ordenes_sin_resultado(client_id, desde)
    except Exception:  # noqa: BLE001 — sin poder buscar, el PDF se sube igual, suelto como antes
        log.warning("vincular_resultado: no se pudo buscar la orden de %s", client_id, exc_info=True)
        return None
    candidatas = [o for o in ordenes if norm(o.get("patient_name")) == paciente
                  and (not ingreso or calza(o, propietario, ingreso))]
    if len(candidatas) > 1:
        candidatas = [o for o in candidatas if o.get("status") == "processed"] or candidatas
    return candidatas[0] if len(candidatas) == 1 else None
