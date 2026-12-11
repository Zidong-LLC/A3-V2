"""El pago en línea queda registrado solo en Alegra (decisión 018, 2026-12-11).

Hasta hoy Wompi confirmaba el pago en la plataforma (aviso al cliente y nota para contabilidad),
pero contabilidad tenía que registrarlo a mano en Alegra para saldar la cartera. Ahora, cuando
el pago está aprobado y la factura ya está EMITIDA (un pago no se aplica a un borrador), se crea
el pago en Alegra contra esa factura, por lo que falta cobrar de ella.

Se dispara en los dos órdenes posibles: al aprobarse el pago (si la factura ya estaba emitida)
y al emitirse la factura (si el pago ya estaba aprobado). Solo actúa si el saldo de la factura
es mayor a cero, así nunca se registra dos veces. Apagado sin `ALEGRA_CUENTA_WOMPI` (la cuenta
de Alegra donde entra la plata). Corre en segundo plano y nunca lanza.
"""
import logging
import threading
from datetime import datetime

from app.alerts import notify_error
from app.config import ALEGRA_CUENTA_WOMPI, ALEGRA_ENABLED, APP_TIMEZONE
from app.services import alegra, audit_db, db, pagos_db

log = logging.getLogger(__name__)
_EN_CURSO: set[str] = set()
_CANDADO = threading.Lock()


def activo() -> bool:
    return bool(ALEGRA_ENABLED and ALEGRA_CUENTA_WOMPI)


def registrar(pedido_id: str) -> str:
    """Devuelve qué pasó: registrado, apagado, sin_factura, sin_pago, sin_emitir, ya_pagada o error."""
    if not activo():
        return "apagado"
    pedido = db.get_pedido(pedido_id) or {}
    factura_id = str(pedido.get("alegra_invoice_id") or "")
    if not factura_id:
        return "sin_factura"
    pago = pagos_db.por_pedidos([pedido_id]).get(str(pedido_id)) or {}
    if pago.get("status") != "approved":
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
        monto = min(saldo, int(pago.get("amount_in_cents") or 0) / 100)
        if saldo <= 0 or monto <= 0:
            return "ya_pagada"
        numero = pedido.get("pedido_number") or pedido_id
        alegra.create_payment({
            "date": datetime.now(APP_TIMEZONE).date().isoformat(), "type": "in", "paymentMethod": "transfer",
            "bankAccount": {"id": str(ALEGRA_CUENTA_WOMPI)}, "client": {"id": str((factura.get("client") or {}).get("id"))},
            "invoices": [{"id": factura_id, "amount": monto}],
            "observations": f"Pago en línea con Wompi · pedido {numero} (registrado por la plataforma)"})
        audit_db.registrar("invoice", factura_id, "payment_registered", {"pedido": numero, "monto": monto})
        log.info("pago_alegra: pago de %s registrado en la factura %s", numero, factura_id)
        return "registrado"
    except Exception as exc:  # noqa: BLE001 — queda para contabilidad, con aviso
        log.exception("pago_alegra: no se pudo registrar el pago del pedido %s", pedido_id)
        notify_error("registrar pago de Wompi en Alegra", exc, f"pedido {pedido_id}")
        audit_db.registrar("invoice", factura_id, "payment_failed", {"motivo": str(exc)[:300]})
        return "error"
    finally:
        with _CANDADO:
            _EN_CURSO.discard(factura_id)


def programar(pedido_id: str | None) -> None:
    if pedido_id and activo():
        threading.Thread(target=registrar, args=(str(pedido_id),), daemon=True,
                         name=f"pago-alegra-{pedido_id}").start()
