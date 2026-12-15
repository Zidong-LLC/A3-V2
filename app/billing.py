"""Facturación de órdenes A3 en Alegra (capa de orquestación).

Traduce una orden cerrada (su `event_payload`, tal como lo arma `db.create_request`) a una
factura de Alegra. No hace I/O crudo (eso vive en `app/services/alegra.py`) ni importa
`app/agent.py`. El agente la invoca en el cierre de orden bajo `ALEGRA_ENABLED`.

Fuente de verdad del total: `event_payload["profile"]["price_adjustment"]["total"]`, el mismo
que A3 persiste y muestra en el dashboard. Las líneas se arman para que el total cuadre.
"""

import logging
import re

from app.rules import calculate_custom_profile_total, is_convenio_test
from app.services import alegra


logger = logging.getLogger(__name__)

# Contacto genérico de la cuenta real de A3 (id=1 en Alegra). A él salen las facturas de
# los clientes que NO llevan factura electrónica; su nombre va en las notas.
CONSUMIDOR_FINAL_NIT = "222222222222"
CONSUMIDOR_FINAL_NAME = "Consumidor Final"

# Estados de factura de Alegra → etiqueta en español para el dashboard.
INVOICE_STATUS_LABELS = {
    "draft": "Borrador",
    "open": "Abierta",
    "closed": "Pagada",
    "paid": "Pagada",
    "void": "Anulada",
    "cancelled": "Anulada",
    "canceled": "Anulada",
}


# Forma de pago del borrador (ERR-199, corregido en ERR-204). Al ESCRIBIR, Alegra espera
# `paymentForm` = la forma (CASH contado / CREDIT crédito) y `paymentMethod` = el medio
# (CASH, DEBIT_TRANSFER, INSTRUMENT_NOT_DEFINED…). Al LEER los devuelve con los nombres al
# revés (180 facturas reales, 2026-11-16): por copiar la lectura, el medio viajaba en
# `paymentForm` y Alegra contestaba «La forma de pago no es válida» en todo pago en línea
# (12/11). Con contraentrega no se notaba: los dos valen CASH.
# Decisión del usuario (2026-11-09): contraentrega es efectivo y «en línea» es el link de
# Wompi. Es un borrador: Contabilidad lo ajusta al revisarlo si el cliente pagó distinto.
_PAGO_EFECTIVO = {"paymentForm": "CASH", "paymentMethod": "CASH"}
_PAGO_EN_LINEA = {"paymentForm": "CASH", "paymentMethod": "DEBIT_TRANSFER"}
_PAGO_SIN_DEFINIR = {"paymentForm": "CASH", "paymentMethod": "INSTRUMENT_NOT_DEFINED"}


def invoice_payment(payment_method: str | None) -> dict:
    """Forma de pago de Alegra para lo que eligió el cliente al cerrar el pedido."""
    valor = (payment_method or "").strip().lower()
    if "linea" in valor or "línea" in valor or "transfer" in valor:
        return dict(_PAGO_EN_LINEA)
    if "contra" in valor or "efectivo" in valor:
        return dict(_PAGO_EFECTIVO)
    return dict(_PAGO_SIN_DEFINIR)


def _money(value) -> int:
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _client_nit(client: dict) -> str:
    """Extrae el NIT/identificación del contacto, con dígito de verificación si viene."""
    if not isinstance(client, dict):
        return ""
    obj = client.get("identificationObject")
    if isinstance(obj, dict):
        number = str(obj.get("number") or "").strip()
        dv = str(obj.get("dv") or "").strip()
        if number:
            return f"{number}-{dv}" if dv else number
    return str(client.get("identification") or "").strip()


def invoice_to_row(invoice: dict, request_id: str | None = None, origin: str | None = None) -> dict:
    """Mapea una factura cruda de Alegra a la fila que consume el dashboard. Puro y
    defensivo: la forma del objeto de Alegra varía según plan/estado. `request_id` y
    `origin` se cruzan desde nuestros `request_events` (la factura de Alegra no los trae)."""
    invoice = invoice or {}
    client = invoice.get("client") if isinstance(invoice.get("client"), dict) else {}
    number_template = invoice.get("numberTemplate") if isinstance(invoice.get("numberTemplate"), dict) else {}
    status = str(invoice.get("status") or "").strip().lower()
    stamp = invoice.get("stamp") if isinstance(invoice.get("stamp"), dict) else {}
    return {
        "invoice_id": str(invoice.get("id") or ""),
        "number": number_template.get("fullNumber") or invoice.get("number") or "-",
        "date": str(invoice.get("date") or "")[:10] or "-",
        "due_date": str(invoice.get("dueDate") or "")[:10] or "-",
        "client_name": client.get("name") or "Cliente sin nombre",
        "client_nit": _client_nit(client) or "-",
        "document_type": number_template.get("documentType") or invoice.get("documentType") or "Factura de venta",
        "number_template": number_template.get("prefix") or number_template.get("text") or "-",
        "subtotal": _money(invoice.get("subtotal")),
        "tax": _money(invoice.get("tax")),
        "total": _money(invoice.get("total")),
        # Cartera: lo que falta cobrar y lo ya abonado. Alegra los trae en cada factura.
        "balance": _money(invoice.get("balance")),
        "total_paid": _money(invoice.get("totalPaid")),
        "status": status or "draft",
        "status_label": INVOICE_STATUS_LABELS.get(status, status.capitalize() or "Borrador"),
        "is_stamped": bool(stamp.get("cufe") or stamp.get("legalStatus") == "STAMPED_AND_ACCEPTED"),
        "request_id": request_id or "",
        "origin": origin or "Agente",
        "pdf_url": alegra.get_invoice_pdf_url(invoice),
    }


def _slug(text: str) -> str:
    """Código de referencia estable a partir de un nombre, cuando no hay código de catálogo."""
    base = re.sub(r"[^a-z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return f"A3-{base[:40]}" if base else "A3-item"


def _line(code: str | None, name: str, price: int, patient: str | None = None) -> dict:
    line = {
        "reference": str(code).strip() if code else _slug(name),
        "name": name or "Análisis",
        "price": int(price or 0),
        "quantity": 1,
    }
    # El PACIENTE va en la descripción de la línea, como en las facturas que emite A3 hoy:
    # una factura de pedido junta varios pacientes, y sin esto la veterinaria recibe seis
    # análisis sin saber cuál es de cuál.
    if patient:
        line["description"] = str(patient).strip()[:200]
    return line


def build_invoice_lines(profile_payload: dict | None, patient: str | None = None) -> list[dict]:
    """Convierte el `profile` del event_payload en líneas de factura
    [{reference, name, price, quantity[, discount]}]. El perfil base se factura con su precio
    menos las pruebas removidas; cada prueba agregada es una línea aparte. Un perfil
    PERSONALIZADO (sin perfil base con precio) lleva el descuento por volumen como porcentaje
    por línea, para que el borrador facture EXACTAMENTE lo cotizado en el chat (2026-07-16:
    borrador $48.000 vs cotizado $41.280). Devuelve [] si no hay nada con precio."""
    if not profile_payload:
        return []

    base = profile_payload.get("base_profile") or {}
    added = profile_payload.get("added_tests") or []
    removed = profile_payload.get("removed_tests") or []

    removed_total = sum(int(t.get("price") or 0) for t in removed)
    base_price = max(int(base.get("price") or 0) - removed_total, 0)
    pure_custom = not base.get("code") and base_price <= 0

    lines: list[dict] = []
    # El "perfil" sintético sin código ni precio ('Perfil personalizado (N análisis)') no es
    # un ítem facturable: solo agregaría una línea de $0 como ruido en la factura.
    if not pure_custom and (base.get("name") or base.get("code")):
        lines.append(_line(base.get("code"), base.get("name") or "Perfil", base_price, patient))
    # Una línea por cada perfil adicional de la orden: sin esto, un pedido con tres
    # perfiles se facturaba solo con el primero.
    for extra in profile_payload.get("extra_profiles") or []:
        lines.append(_line(extra.get("code"), extra.get("name") or "Perfil", extra.get("price"), patient))
    for test in added:
        lines.append(_line(test.get("code"), test.get("name"), test.get("price"), patient))

    if pure_custom and added:
        totals = calculate_custom_profile_total(added)
        discountable = [t for t in added if not is_convenio_test(t)]
        discountable_subtotal = sum(int(t.get("price") or 0) for t in discountable)
        if totals.get("discount") and discountable_subtotal:
            pct = round(100.0 * totals["discount"] / discountable_subtotal, 4)
            for line, test in zip(lines, added):
                if not is_convenio_test(test):
                    line["discount"] = pct

    if not any(line["price"] for line in lines):
        return []
    return lines


def invoice_target(client_row: dict | None, client_nit: str, client_name: str) -> tuple[str, str, str | None]:
    """Decide a nombre de quién sale la factura. Devuelve (nit, nombre, nota).

    Regla acordada con A3 (2026-08-27): el cliente marcado SIN factura electrónica
    (`clients.electronic_invoice = false`) se factura al contacto genérico «Consumidor
    Final» y su nombre viaja en las notas de la factura — que es lo que A3 venía
    escribiendo a mano. El resto se factura a su propio NIT y razón social.

    Sin `client_row` (llamadores que solo tienen el NIT) se factura a nombre propio, que
    es el default de la columna."""
    if not client_row or client_row.get("electronic_invoice") is not False:
        return client_nit, client_name, None
    nota = (client_row.get("invoice_note") or client_row.get("clinic_name") or client_name or "").strip()
    return CONSUMIDOR_FINAL_NIT, CONSUMIDOR_FINAL_NAME, nota or None


def invoice_order(
    client_nit: str,
    client_name: str,
    lines: list[dict],
    date: str,
    client_extra: dict | None = None,
    client_row: dict | None = None,
    payment_method: str | None = None,
) -> dict | None:
    """Asegura el contacto y los ítems en Alegra y crea la factura (borrador). Devuelve
    {contact_id, invoice_id, number, total} o None si no hay líneas. Propaga AlegraError:
    el llamador (agente) la captura para no romper el cierre de la orden.

    `client_row` es la fila de `clients`: define si la factura sale a nombre propio o a
    Consumidor Final (ver `invoice_target`)."""
    if not lines or not client_nit:
        return None

    if client_row is None:
        # Import perezoso: billing no depende de la base en tiempo de import (los tests
        # de armado de líneas no tocan Supabase). Si la consulta falla se factura a
        # nombre propio, que es el default de la columna.
        try:
            from app.services import db

            client_row = db.identify_client(tax_id=client_nit)
        except Exception:  # noqa: BLE001 — nunca romper el cierre de la orden por esto
            client_row = None

    nit, nombre, nota = invoice_target(client_row, client_nit, client_name)
    # Los datos de contacto (email, teléfono) son del cliente real: no se le cuelgan al
    # contacto genérico Consumidor Final, que es compartido por muchas facturas.
    extra = client_extra if nit == client_nit else None
    contact = alegra.get_or_create_contact(nit, nombre, extra)
    contact_id = contact.get("id")

    invoice_items = []
    for line in lines:
        item = alegra.get_or_create_item(line["reference"], line["name"], line["price"])
        # El precio del catálogo trae el IVA adentro (decisión 025). El impuesto es el que A3 le
        # puso al producto en Alegra; si no tiene, la línea va sin él y la emisión se frena.
        impuestos = item.get("tax") or []
        invoice_item = {"id": item.get("id"), "quantity": line["quantity"],
                        "price": alegra.precio_base(line["price"], impuestos)}
        if impuestos:
            invoice_item["tax"] = [{"id": t.get("id")} for t in impuestos]
        if line.get("description"):
            invoice_item["description"] = line["description"]
        if line.get("discount"):
            invoice_item["discount"] = line["discount"]
        invoice_items.append(invoice_item)

    pago = invoice_payment(payment_method)
    try:
        invoice = alegra.create_invoice(contact_id, invoice_items, date, anotation=nota, pago=pago)
    except alegra.AlegraError as exc:
        # Solo ante un rechazo de validación (400: no se creó nada) y si el medio no era
        # efectivo. El 12/11 los dos pedidos con pago en línea quedaron sin borrador; el
        # efectivo es el par que la cuenta aceptó siempre. El medio real va en las notas
        # para que Contabilidad lo corrija al revisar. Un error de red NO se reintenta:
        # la factura pudo haberse creado.
        if "HTTP 400" not in str(exc) or pago == _PAGO_EFECTIVO:
            raise
        logger.warning("billing: Alegra rechazó el borrador con %s (%s); se reintenta como efectivo",
                       pago, str(exc)[:300])
        medio = "Pago en línea (Wompi)" if pago == _PAGO_EN_LINEA else "Medio de pago por definir"
        invoice = alegra.create_invoice(contact_id, invoice_items, date,
                                        anotation=" · ".join(t for t in (nota, medio) if t),
                                        pago=dict(_PAGO_EFECTIVO))
    return {
        "contact_id": contact_id,
        "invoice_id": invoice.get("id"),
        "number": (invoice.get("numberTemplate") or {}).get("fullNumber") or invoice.get("number"),
        "total": invoice.get("total"),
    }
