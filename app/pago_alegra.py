"""El pago del pedido queda registrado solo en Alegra (decisiones 018 y 021, 2026-12-11).

Hasta hoy contabilidad tenía que registrar a mano en Alegra cada pago para saldar la cartera.
Ahora, cuando el pedido está pagado y la factura ya está EMITIDA (un pago no se aplica a un
borrador), se crea el pago en Alegra contra esa factura, por lo que falta cobrar de ella:
- Pago en línea: el de Wompi aprobado, en `ALEGRA_CUENTA_WOMPI` (decisión 018).
- Contraentrega: el efectivo que administración marcó «cobrado» en Pedidos, en
  `ALEGRA_CUENTA_EFECTIVO` (decisión 021). Guarda el id del pago en el pedido: desde ahí la
  marca ya no se deshace en la plataforma.

Se dispara en los dos órdenes posibles: al pagarse (si la factura ya estaba emitida) y al
emitirse la factura (si ya estaba pagado). Solo actúa si el saldo de la factura es mayor a cero,
así nunca se registra dos veces. Cada medio se apaga sin su cuenta. Corre en segundo plano y
nunca lanza.
"""
import logging
import threading
from datetime import datetime

from app.alerts import notify_error
from app.config import ALEGRA_CUENTA_EFECTIVO, ALEGRA_CUENTA_WOMPI, ALEGRA_ENABLED, APP_TIMEZONE
from app.services import alegra, audit_db, db, pagos_db

log = logging.getLogger(__name__)
_EN_CURSO: set[str] = set()
_CANDADO = threading.Lock()


def activo() -> bool:
    return bool(ALEGRA_ENABLED and (ALEGRA_CUENTA_WOMPI or ALEGRA_CUENTA_EFECTIVO))


def _cobro(pedido_id: str, pedido: dict) -> dict | None:
    """El pago a registrar: el efectivo que marcó administración o el de Wompi aprobado."""
    if pedido.get("cobrado_at"):
        if not ALEGRA_CUENTA_EFECTIVO or pedido.get("cobro_alegra_id"):
            return None
        quien = pedido.get("cobrado_por") or "administración"
        return {"monto": int(pedido.get("cobrado_monto") or 0), "cuenta": ALEGRA_CUENTA_EFECTIVO,
                "medio": "cash", "efectivo": True, "texto": f"Cobro contraentrega marcado por {quien}"}
    pago = pagos_db.por_pedidos([pedido_id]).get(str(pedido_id)) or {}
    if pago.get("status") != "approved" or not ALEGRA_CUENTA_WOMPI:
        return None
    return {"monto": int(pago.get("amount_in_cents") or 0) / 100, "cuenta": ALEGRA_CUENTA_WOMPI,
            "medio": "transfer", "efectivo": False, "texto": "Pago en línea con Wompi"}


def registrar(pedido_id: str) -> str:
    """Devuelve qué pasó: registrado, apagado, sin_factura, sin_pago, sin_emitir, ya_pagada o error."""
    if not activo():
        return "apagado"
    pedido = db.get_pedido(pedido_id) or {}
    factura_id = str(pedido.get("alegra_invoice_id") or "")
    if not factura_id:
        return "sin_factura"
    cobro = _cobro(pedido_id, pedido)
    if not cobro:
        return "sin_pago"
    with _CANDADO:
        if factura_id in _EN_CURSO:
            return "en_curso"
        _EN_CURSO.add(factura_id)
    try:
        factura = alegra.get_invoice(factura_id)
        if str(factura.get("status") or "").lower() != "open":
            return "sin_emitir"  # borrador: se reintenta solo cuando se emita
        saldo = float(factura.get("balance") if factura.get("balance") is not None else factura.get("total") or 0)
        monto = min(saldo, cobro["monto"])
        if saldo <= 0 or monto <= 0:
            return "ya_pagada"
        numero = pedido.get("pedido_number") or pedido_id
        creado = alegra.create_payment({
            "date": datetime.now(APP_TIMEZONE).date().isoformat(), "type": "in", "paymentMethod": cobro["medio"],
            "bankAccount": {"id": str(cobro["cuenta"])}, "client": {"id": str((factura.get("client") or {}).get("id"))},
            "invoices": [{"id": factura_id, "amount": monto}],
            "observations": f"{cobro['texto']} · pedido {numero} (registrado por la plataforma)"})
        if cobro["efectivo"]:
            pagos_db.guardar_cobro_alegra(pedido_id, str(creado.get("id") or "registrado"))
        audit_db.registrar("invoice", factura_id, "payment_registered",
                           {"pedido": numero, "monto": monto, "medio": cobro["medio"]})
        log.info("pago_alegra: pago de %s registrado en la factura %s", numero, factura_id)
        return "registrado"
    except Exception as exc:  # noqa: BLE001 — queda para contabilidad, con aviso
        log.exception("pago_alegra: no se pudo registrar el pago del pedido %s", pedido_id)
        notify_error("registrar pago en Alegra", exc, f"pedido {pedido_id}")
        audit_db.registrar("invoice", factura_id, "payment_failed", {"motivo": str(exc)[:300]})
        return "error"
    finally:
        with _CANDADO:
            _EN_CURSO.discard(factura_id)


def programar(pedido_id: str | None) -> None:
    if pedido_id and activo():
        threading.Thread(target=registrar, args=(str(pedido_id),), daemon=True,
                         name=f"pago-alegra-{pedido_id}").start()
