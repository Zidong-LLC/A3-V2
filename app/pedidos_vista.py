"""Una sola página de Pedidos: cada pedido con sus órdenes adentro (ERR-194).

Había dos pantallas con la misma tabla `requests` y tres nombres («Solicitudes», «Orden» y
«Orden de servicio») sin un número en común para cruzarlas; el usuario no entendía qué era
cada cosa. Ahora: un PEDIDO junta las órdenes que se cobran en una factura y cada ORDEN es
una recogida (un paciente) con su motorizado, estado y fecha editables, como en Solicitudes.

Solo recogidas: las altas de cliente nuevo y los escalados a contabilidad también viven en
`requests`, pero no son órdenes. Las órdenes anteriores a que el portal y «Nueva Orden»
abrieran pedido (29/10) quedan en un grupo «Órdenes sin pedido».
"""
from collections import Counter

from app import estados

CANALES = {"portal": "Portal del cliente", "manual": "Cargado en el laboratorio",
           "telegram": "Chat", "chatwoot": "Chat", "whatsapp": "WhatsApp"}
# «Facturado» solo con la factura emitida: `facturado` en la base quiere decir que ya tiene borrador.
ESTADOS = {"abierto": "Abierto", "cerrado": "Cerrado sin facturar", "facturado": "Factura en borrador"}
MAX_SUELTAS = 150
# Estado del pago en línea (tabla pedido_payments) → cómo se lee en el encabezado del pedido.
PAGOS = {"approved": "Pagado en línea", "pending": "Link enviado, sin pagar", "declined": "Pago rechazado",
         "error": "Pago con error", "voided": "Pago anulado", "mismatch": "Pagó un monto distinto"}
FACTURA_EMITIDA = ("open", "closed", "paid")
# Órdenes que todavía esperan al laboratorio. Si su cliente no tiene código de Anarvet emparejado,
# no pasan solas a «En laboratorio» (decisiones 018 y 019): se avisa en la fila.
ESPERAN_LABORATORIO = ("received", "error_pending_assignment", "assigned", "on_route", "picked_up", "in_lab")


def es_en_linea(forma) -> bool:
    return "linea" in str(forma or "").lower() or "línea" in str(forma or "").lower()


def _pago(pedido: dict, pago: dict | None) -> dict | None:
    """Lo que se muestra del cobro en línea, o None si el pedido no es de pago en línea."""
    if pago:
        estado = pago.get("status") or "pending"
        return {"estado": estado, "texto": PAGOS.get(estado, estado),
                "monto": int(pago.get("amount_in_cents") or 0) // 100,
                "url": pago.get("url") if estado != "approved" else None}
    if es_en_linea(pedido.get("payment_method")) and pedido.get("status") != "abierto":
        return {"estado": "sin_link", "texto": "Pago en línea sin link", "monto": 0, "url": None}
    return None


def _cobro_efectivo(pedido: dict) -> dict | None:
    """El cobro contraentrega que marca administración (decisión 021), o None si no aplica."""
    if str(pedido.get("payment_method") or "").lower() != "contraentrega" or pedido.get("status") == "abierto":
        return None
    return {"cobrado": bool(pedido.get("cobrado_at")), "monto": int(pedido.get("cobrado_monto") or 0),
            "por": pedido.get("cobrado_por") or "", "cuando": pedido.get("cobrado_at"),
            "en_alegra": bool(pedido.get("cobro_alegra_id"))}


def es_recogida(fila: dict) -> bool:
    return (fila.get("service_area") or "route_scheduling") == "route_scheduling"


def por_etapa(filas: list[dict]) -> Counter:
    """Cuántas órdenes hay en cada etapa visible. Un alta de cliente vive en la misma tabla pero
    no es una orden: contarla hacía que el Panel mostrara «Sin motorizado» de más."""
    return Counter(estados.visible(fila.get("status")) for fila in filas if es_recogida(fila))


def _marcar_sin_anarvet(filas: list[dict], emparejados: set | None) -> None:
    """`sin_anarvet` en cada orden que espera al laboratorio y cuyo cliente no tiene código de
    Anarvet. Sin el mapa (no se pudo leer) no se marca nada: mejor sin aviso que con uno falso."""
    if emparejados is None:
        return
    for fila in filas:
        cliente = str(fila.get("client_id") or "")
        fila["sin_anarvet"] = bool(cliente) and fila.get("status") in ESPERAN_LABORATORIO and cliente not in emparejados


def agrupar(pedidos: list[dict], filas: list[dict], pagos: dict | None = None,
            facturas: dict | None = None, emparejados: set | None = None) -> dict:
    """{pedidos: [... con `filas`, `canal`, `estado`], sueltas: [...], abiertos, sin_facturar}.
    `filas` son las órdenes completas (las mismas de la tabla de Solicitudes); si una orden de
    un pedido viejo no está entre ellas, la plantilla muestra el resumen de `orders`.
    `emparejados`: los client_id con código de Anarvet (None si no se pudo leer)."""
    recogidas = [f for f in filas if es_recogida(f)]
    _marcar_sin_anarvet(recogidas, emparejados)
    por_pedido: dict[str, list[dict]] = {}
    sueltas = []
    for fila in recogidas:
        if fila.get("pedido_id"):
            por_pedido.setdefault(str(fila["pedido_id"]), []).append(fila)
        else:
            sueltas.append(fila)
    for pedido in pedidos:
        pedido["filas"] = sorted(por_pedido.get(str(pedido.get("id")), []),
                                 key=lambda f: f.get("requested_at") or "")
        pedido["canal"] = CANALES.get(pedido.get("entry_channel") or "", "Chat")
        pedido["estado"] = ESTADOS.get(pedido.get("status"), pedido.get("status") or "-")
        pedido["pago"] = _pago(pedido, (pagos or {}).get(pedido.get("id")))
        pedido["cobro"] = _cobro_efectivo(pedido)
        factura = (facturas or {}).get(str(pedido.get("alegra_invoice_id") or "")) or {}
        pedido["emitida"] = bool(factura.get("is_stamped") or factura.get("status") in FACTURA_EMITIDA)
        pedido["factura_numero"] = factura.get("number") if pedido["emitida"] else None
        if pedido["emitida"]:
            pedido["estado"] = "Facturado"
        for fila in pedido["filas"]:  # decisión 024: «que se vea que está facturado», junto a la etapa
            fila["facturada"], fila["factura_numero"] = pedido["emitida"], pedido["factura_numero"]
    # Los abiertos primero (alguien tiene que mirarlos) y después del más nuevo al más viejo.
    ordenados = sorted(pedidos, key=lambda p: p.get("created_at") or "", reverse=True)
    ordenados.sort(key=lambda p: p.get("status") != "abierto")
    return {
        "pedidos": ordenados,
        "sueltas": sueltas[:MAX_SUELTAS],
        "sueltas_total": len(sueltas),
        "abiertos": sum(1 for p in pedidos if p.get("status") == "abierto"),
        "sin_facturar": sum(1 for p in pedidos if p.get("status") == "cerrado"),
    }
