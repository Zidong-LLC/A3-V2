"""La factura de la plataforma tiene que ser igual a la que arma A3 (decisión 025, ERR-208).

El 15/12, antes de encender la emisión automática, se compararon los 26 borradores de la
plataforma con las facturas que A3 emite: ninguno tenía IVA y 13 de 33 líneas apuntaban a otro
producto («Perfil Parasitológico I» salía como «Cuadro Hemático Completo»). La búsqueda de
Alegra es «contiene» y el código tomaba el primer resultado.
"""
import pytest

from app import agent, billing
from app.services import alegra

IVA = {"id": "4", "name": "IVA", "percentage": "19.00", "type": "IVA", "status": "active"}


def _producto(pid, codigo, nombre, **extra):
    return {"id": pid, "reference": codigo, "name": nombre, "status": "active", "tax": [dict(IVA)], **extra}


# Lo que contesta la cuenta real a GET /items?reference=101, en ese orden.
BUSCAR_101 = [_producto("361", "1101", "Cuadro Hemático Completo"), _producto("481", "2101", "Cultivo"),
              _producto("84", "19101", "Insumo - Calcio Arsenazo III"), _producto("505", "101", "Perfil Parasitológico I"),
              _producto("176", "5101", "Tubo pequeño")]


@pytest.fixture
def cuenta(monkeypatch):
    """Una cuenta de Alegra en memoria: `get` contesta las búsquedas, `creado` junta lo que se crea."""
    estado = {"get": {}, "creado": []}

    def _request(metodo, ruta, cuerpo=None):
        if metodo == "GET":
            return next((v for k, v in estado["get"].items() if ruta.startswith(k)), [])
        estado["creado"].append((ruta, cuerpo))
        return {"id": "900", **cuerpo}

    monkeypatch.setattr(alegra, "_request", _request)
    monkeypatch.setattr(alegra, "_iva", None)
    monkeypatch.setattr(alegra, "account_country", lambda: "colombia")
    monkeypatch.setattr(alegra, "ALEGRA_PRODUCTION", False)
    return estado


# ── El producto es el que pidió la orden ────────────────────────────────────

def test_el_codigo_101_es_el_perfil_y_no_el_1101(cuenta):
    cuenta["get"]["/items?reference=101"] = BUSCAR_101

    assert alegra.get_or_create_item("101", "Perfil Parasitológico I", 40000)["id"] == "505"
    assert cuenta["creado"] == []


def test_busca_en_todas_las_paginas(cuenta):
    parecidos = [_producto(str(n), f"{n}101", "Otro") for n in range(30)]
    cuenta["get"]["/items?reference=101&start=30"] = [_producto("505", "101", "Perfil Parasitológico I")]
    cuenta["get"]["/items?reference=101"] = parecidos

    assert alegra.find_item_by_reference("101")["id"] == "505"


def test_un_producto_inactivo_solo_si_no_hay_otro(cuenta):
    viejo = _producto("1", "101", "Viejo", status="inactive")
    cuenta["get"]["/items?reference=101"] = [viejo, _producto("505", "101", "Perfil")]
    assert alegra.find_item_by_reference("101")["id"] == "505"
    cuenta["get"]["/items?reference=101"] = [viejo]
    assert alegra.find_item_by_reference("101")["id"] == "1"


def test_un_codigo_nuevo_se_crea_con_su_iva(cuenta):
    cuenta["get"]["/items?reference=140"] = [_producto("7", "1407", "Otro")]
    cuenta["get"]["/taxes"] = [{**IVA, "id": "1", "percentage": "0.00"}, {**IVA, "id": "3", "percentage": "5.00"}, IVA]

    item = alegra.get_or_create_item("140", "Análisis nuevo", 11900)

    assert cuenta["creado"] == [("/items", {"name": "Análisis nuevo", "reference": "140", "price": 10000.0,
                                            "tax": [{"id": "4"}]})]
    assert item["tax"] == [IVA]


def test_sin_saber_el_iva_no_se_crea_el_producto(cuenta):
    cuenta["get"]["/taxes"] = [{**IVA, "status": "inactive"}]

    with pytest.raises(alegra.AlegraError, match="IVA"):
        alegra.get_or_create_item("140", "Análisis nuevo", 11900)
    assert cuenta["creado"] == []


# ── El cliente es el suyo ───────────────────────────────────────────────────

def test_un_nit_contenido_en_el_de_otro_no_le_factura_al_otro(cuenta):
    otro = {"id": "33", "identificationObject": {"number": "1012345678", "dv": "1"}}
    cuenta["get"]["/contacts?identification=234567"] = [otro]

    contacto = alegra.get_or_create_contact("234567", "Vet Nueva")

    assert contacto["id"] == "900"
    assert cuenta["creado"][0][1]["identificationObject"] == {"number": "234567", "type": "NIT"}


def test_el_contacto_se_encuentra_aunque_el_digito_venga_aparte(cuenta):
    cuenta["get"]["/contacts?identification=900123456"] = [
        {"id": "8", "identificationObject": {"number": "900123456", "dv": "7"}}]

    assert alegra.get_or_create_contact("900123456-7", "Vet")["id"] == "8"


@pytest.mark.parametrize("nit", ["1-R", "11111-W", "1234567-L"])
def test_una_identificacion_de_relleno_no_crea_un_contacto(cuenta, nit):
    with pytest.raises(alegra.AlegraError, match="no es válido"):
        alegra.get_or_create_contact(nit, "Vet")
    assert cuenta["creado"] == []


# ── El IVA va adentro del precio, como en las facturas de A3 ────────────────

def _facturar(cuenta, lineas):
    cuenta["get"]["/items?reference=101"] = BUSCAR_101
    cuenta["get"]["/items?reference=1101"] = BUSCAR_101[:1]
    cuenta["get"]["/contacts"] = [{"id": "8", "identification": "900123456"}]
    billing.invoice_order("900123456", "Vet", lineas, "2026-12-15", client_row={}, payment_method="contraentrega")
    return cuenta["creado"][-1][1]


def _total(factura):
    return sum(i["price"] * i["quantity"] * (1 - i.get("discount", 0) / 100) * 1.19 for i in factura["items"])


def test_el_precio_del_catalogo_se_separa_en_base_e_iva(cuenta):
    factura = _facturar(cuenta, [{"reference": "1101", "name": "Cuadro Hemático", "price": 16000, "quantity": 1}])

    assert factura["items"] == [{"id": "361", "quantity": 1, "price": 13445.378151, "tax": [{"id": "4"}]}]
    assert factura["status"] == "draft"


def test_el_total_sigue_siendo_lo_que_se_le_cotizo_al_cliente(cuenta):
    factura = _facturar(cuenta, [
        {"reference": "101", "name": "Perfil Parasitológico I", "price": 40000, "quantity": 1, "description": "Luna"},
        {"reference": "1101", "name": "Cuadro Hemático", "price": 16000, "quantity": 1, "discount": 14.0}])

    assert [i["id"] for i in factura["items"]] == ["505", "361"]
    assert round(_total(factura), 2) == 40000 + 13760


def test_un_producto_sin_impuesto_en_alegra_va_sin_el_y_la_emision_lo_frena(cuenta):
    cuenta["get"]["/items?reference=9"] = [_producto("1", "9", "Transporte de muestras", tax=[])]
    factura = _facturar(cuenta, [{"reference": "9", "name": "Transporte", "price": 5000, "quantity": 1}])

    assert factura["items"] == [{"id": "1", "quantity": 1, "price": 5000}]


# ── El chat también emite lo que el cliente confirmó ────────────────────────

@pytest.mark.parametrize("factura, emitir", [({"invoice_id": "8812"}, ["ped-1"]), (None, [])])
def test_un_pedido_cerrado_por_el_chat_tambien_se_programa(monkeypatch, factura, emitir):
    """Solo el portal y «Nueva Orden» lo hacían: con «todos», los del chat quedaban en borrador."""
    orden = []
    monkeypatch.setattr(agent.billing, "build_invoice_lines", lambda perfil, paciente=None: [{"price": 16000}])
    monkeypatch.setattr(agent.billing, "invoice_order", lambda *a, **k: factura)
    monkeypatch.setattr(agent.db, "mark_pedido_invoiced", lambda pid, fid: orden.append("marcado"))
    monkeypatch.setattr(agent.emision_automatica, "programar", lambda pid, origen: orden.append(pid))

    agent._try_invoice_pedido("ped-1", {"tax_id": "900123456", "payment_method": "contraentrega",
                                        "_pedido_profiles": [{"total_estimated": 16000}], "_pedido_ordenes": [{}]})

    assert [x for x in orden if x != "marcado"] == emitir
    assert orden[:1] == (["marcado"] if emitir else [])  # primero queda facturado, después se emite
