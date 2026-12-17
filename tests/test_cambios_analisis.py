"""Agregar, quitar, cambiar y copiar análisis en pedidos con varios (ERR-215, decisión 029).

Con Luna, 96 de 195 cambios dejaban la orden mal: el modelo devolvía SOLO el cambio y se tomaba como
la lista completa. Se mira el ESTADO guardado, no el texto. Acá el «modelo» no ayuda en nada
(`unclear`, sin datos): lo que pasa estas pruebas lo resuelve la red, y Luna solo puede sumar.
"""
import pytest

from app import orden_analisis, sentido_analisis
from app.lectura_catalogo import leer, normalizar
from app.services import db as db_real
from tests import simulador_charla as sim

MAS_ANALISIS = {c: {"code": c, "name": n, "price": p, "category": "Química", "species": "ambos"} for c, n, p in (
    ("1301", "Ácido Úrico", 14500), ("1302", "ALT (GPT) - Alanino Aminotransferasa", 14500),
    ("1316", "Glucosa (Ayunas)", 14500), ("1317", "Glucosa Pre y Pos", 20000), ("1319", "Triglicéridos", 14500),
    ("1321", "Nitrógeno Ureico (BUN)", 14500), ("1308", "Colesterol Total (Ayunas)", 14500),
    ("1325", "Colesterol HDL (Ayunas)", 21000), ("1404", "Potasio", 15000), ("1405", "Sodio", 15000),
    ("1505", "Cortisol", 40000), ("1507", "Cortisol en Orina", 44000), ("1205", "PT y PTT", 30000))}
PERFILES = {c: {"code": c, "name": f"Perfil Prequirúrgico {n}", "price": p, "species": "ambos", "category": "Prequirúrgico",
                "description": d} for c, n, p, d in (
    ("152", "I", 27000, "Cuadro Hemático, BUN, ALT"), ("153", "II", 45000, "Cuadro Hemático, BUN, ALT, Creatinina"),
    ("155", "IV", 45000, "Cuadro Hemático, ALT, Glucosa"))}


@pytest.fixture(autouse=True)
def catalogo(monkeypatch):
    for codigo, fila in MAS_ANALISIS.items():
        monkeypatch.setitem(sim.ANALISIS, codigo, fila)
    for codigo, fila in PERFILES.items():
        monkeypatch.setitem(sim.PERFILES, codigo, fila)
    monkeypatch.setattr(db_real, "_event_test_rows", sim._por_codigo)


def lleva(c) -> list[str]:
    return sorted(orden_analisis.codigos(c.datos))


def armada(codigos: str, donde: str = "resumen"):
    c = sim.hasta_la_direccion()
    c.dice("si", "affirm")
    c.dice("Dra Prueba")
    sim.cargar_paciente(c, nombre="Greta")
    if codigos:
        c.dice(codigos, capta={})
        assert lleva(c) == sorted(codigos.split()), c.ultimo
    if donde == "resumen":
        c.dice("2", capta={})
        c.dice("2", capta={})
        assert "¿Confirmas estos datos?" in c.ultimo
    return c


CAMBIOS = [  # (tiene, dice, queda)
    ("1101 1601", "agrega 1701", "1101 1601 1701"),
    ("1101 1601", "súmale sodio, potasio y el 152", "1101 1601 1404 1405 152"),
    ("1101 1601", "si, y súmale 1701", "1101 1601 1701"),
    ("1101 1601", "agrega 1302\n1319\npotasio", "1101 1601 1302 1319 1404"),
    ("1101 1601 1701", "quita el coprológico", "1101 1601"),
    ("1101 1601 1701", "perdón me equivoqué, el coprologico no va", "1101 1601"),
    ("1101 1601 1701", "el 1701 sácalo", "1101 1601"),
    ("1101 1601 1701", "ay no, el parcial de orina quítamelo porfa", "1101 1701"),
    ("1101 1601 1404 1405", "sodio y potasio ya no", "1101 1601"),
    ("1101 1601 1404 1405", "ya no necesito sodio ni potasio", "1101 1601"),
    ("1101 1601", "el doctor dice que mejor no le haga el hemograma", "1601"),
    ("1101 1601", "el del hemograma no lo necesito", "1601"),
    ("1101 1505 1507", "saca el cortisol en orina", "1101 1505"),
    ("1101 1505 1507", "quita cortisol", "1101 1507"),
    ("1101 1601", "quita el 1702", "1101 1601"),
    ("1101 1301", "cambia 1301 por 1319", "1101 1319"),
    ("1101 1301", "era triglicéridos no ácido úrico", "1101 1319"),
    ("1101 1301", "en lugar del ácido úrico poneme triglicéridos", "1101 1319"),
    ("1101 1301", "me confundí, no es 1301 es 1319", "1101 1319"),
    ("1101 1301", "1301 por 1319", "1101 1319"),
    ("1101 1601", "cambia el hemograma por el perfil 152 y agrega coprologico", "152 1601 1701"),
    ("1101 1601 1701", "quita el hemograma, el parcial de orina, y en vez del coprologico el coproscopico", "1702"),
    ("152 1601", "cámbiame el perfil por el 155", "155 1601"),
    ("152 153", "saca el prequirurgico I", "153"),
    ("152 153 1101", "quita el 153 y el hemograma", "152"),
    ("155 1601", "no quiero el perfil, solo el parcial de orina", "1601"),
    ("1101 1601 1701", "deja solo el hemograma", "1101"),
    ("1101 1601 1701", "quita todos menos el 1101", "1101"),
    ("1101 1601 1701", "cambia todos los analisis por el 155", "155"),
    ("1101 1601", "agrega 1101", "1101 1601"),
    # Escritas por otra IA haciendo de recepcionista (16/12): formas que no se nos habían ocurrido.
    ("1302 1505", "Hola, por favor quiten de la orden ALT (código 1302). Mantengan Cortisol, código 1505. Gracias.", "1505"),
    ("1601 1702 1302 1701", "quiten el Coproscópico (1702). Quedan el Parcial de Orina (1601), el ALT y el Coprológico. Gracias", "1601 1302 1701"),
    ("1321 1701 152", "Quisiera cambiar BUN (código 1321) por Cuadro Hemático (código 1101), y dejar sin cambios Coprológico "
                      "(código 1701) y Perfil Prequirúrgico I", "1101 1701 152"),
    ("1301 1321 152", "Tiene Ácido Úrico, BUN (1321) y Perfil Prequirúrgico I. Perdón, me di cuenta tarde: por favor cambien "
                      "BUN (1321) por Sodio (1405).", "1301 1405 152"),
    ("1101 1601", "¿pueden retirar de la orden el hemograma, código 1101? Gracias", "1601"),
]


@pytest.mark.parametrize("donde", ("resumen", "oferta"))
@pytest.mark.parametrize("tiene,dice,queda", CAMBIOS)
def test_el_cambio_se_aplica_sobre_lo_que_ya_habia(tiene, dice, queda, donde):
    c = armada(tiene, donde)
    c.dice(dice, "unclear", capta={})
    assert lleva(c) == sorted(queda.split()) and not c.datos.get("removed_tests"), c.ultimo
    assert not c.ordenes, "un cambio no registra la orden"


@pytest.mark.parametrize("dice,queda", (
    ("1101, 1302 y 1601 pero sin el 1701", "1101 1302 1601"),
    ("155 - Perfil Prequirúrgico IV\n1101 - Cuadro Hemático\n1601 - Parcial de orina", "155 1101 1601"),
    ("prequirúrgico II y prequirurgico 4 y además glucosa ayunas y 1404", "153 155 1316 1404"),
    ("bun\n1507\n1101", "1321 1507 1101"),
    ("pt y ptt, sodio", "1205 1405"),
    ("1101-1601-1701", "1101 1601 1701")))
def test_la_lista_inicial_entra_entera(dice, queda):
    c = armada("", "analisis")
    c.dice(dice, "unclear", capta={})
    assert lleva(c) == sorted(queda.split()), c.ultimo


def test_lo_que_devuelve_el_modelo_es_el_cambio_no_la_lista():
    c = armada("1101 1601 1701")
    c.dice("agrega un sodio y quítale el coprológico", "correction",
           capta={"selected_tests": ["1405"], "removed_tests": ["1701"], "exam_type": None})
    assert lleva(c) == ["1101", "1405", "1601"]


def test_una_pregunta_no_mueve_la_orden_aunque_el_modelo_devuelva_otra_lista():
    c = armada("1101 1601")
    c.dice("¿cuánto vale el 1701?", "correction", capta={"selected_tests": ["1701"]})
    assert lleva(c) == ["1101", "1601"]


def test_el_modelo_entiende_una_palabra_mal_escrita():
    c = armada("1101 1601")
    c.dice("sumale coproloico", "correction", capta={"selected_tests": ["1701"]})
    assert lleva(c) == ["1101", "1601", "1701"]


def test_el_modelo_no_agrega_lo_que_nadie_nombro():
    c = armada("1101 1601")
    c.dice("agrega coprológico", "correction", capta={"selected_tests": ["1701", "1404"]})
    assert lleva(c) == ["1101", "1601", "1701"]


def test_cambiar_un_perfil_no_se_lleva_los_sueltos():
    c = armada("152 1601")
    c.dice("cámbiame el perfil por el 155", "correction",
           capta={"exam_type": "155", "selected_tests": ["155"], "removed_tests": ["152", "1601"]})
    assert lleva(c) == ["155", "1601"]


def test_mantener_lo_que_el_modelo_dio_de_baja():
    c = armada("1101 1321 152")
    c.dice("cambien el Prequirúrgico I (152) por el Prequirúrgico IV (155). Se mantienen hemograma (1101) y BUN (1321).",
           "correction", capta={"selected_tests": ["155"], "removed_tests": ["152", "1101", "1321"]})
    assert lleva(c) == ["1101", "1321", "155"]


def test_una_frase_que_cuenta_el_caso_no_agrega_un_perfil():
    c = armada("", "analisis")
    c.dice("queremos evaluar su estado general antes de la cirugía: ALT (1302), BUN (1321) y 152", "unclear", capta={})
    assert lleva(c) == ["1302", "1321", "152"] and "Agregamos otro" in c.ultimo


def test_un_nombre_con_varias_opciones_se_pregunta_y_no_se_pierde():
    c = armada("1101 1601")
    c.dice("agrega sodio y colesterol", "unclear", capta={})
    assert lleva(c) == ["1101", "1405", "1601"] and "1308" in c.ultimo and "1325" in c.ultimo
    c.dice("1", capta={})
    assert lleva(c) == ["1101", "1308", "1405", "1601"]


def test_al_decir_que_ninguno_de_esos_no_se_vuelve_a_preguntar():
    c = armada("1101 1601")
    c.dice("agrega sodio y colesterol", "unclear", capta={})
    c.dice("ninguno de esos", "negate", capta={})
    assert lleva(c) == ["1101", "1405", "1601"]
    for _ in range(3):
        if c.ordenes:
            break
        c.dice("2" if "1. " in c.ultimo else "si", "affirm", capta={})
        assert "pendiente" not in c.ultimo
    assert len(c.ordenes) == 1


def test_quitar_algo_del_perfil_resta_y_quitar_un_agregado_no():
    c = armada("155 1601")
    c.dice("quita la glucosa", "unclear", capta={})
    assert c.datos["removed_tests"] == ["1316"] and "$44.500" in c.ultimo  # 45.000 + 14.000 - 14.500
    c.dice("quita el parcial de orina", "unclear", capta={})
    assert lleva(c) == ["155"] and c.datos["removed_tests"] == ["1316"] and "$30.500" in c.ultimo


def test_no_se_resta_de_un_perfil_lo_que_no_trae():
    """La orden que quedó en $1.000: un agregado restado del precio del perfil."""
    c = armada("155")
    c.sesion["captured_fields"]["removed_tests"] = ["1507"]
    c.dice("agrega sodio", "unclear", capta={})
    assert "$60.000" in c.ultimo and not c.datos["removed_tests"]


def test_codigo_que_no_existe_se_avisa():
    c = armada("1101 1601")
    c.dice("agrega el 9999 y el 1701", "unclear", capta={})
    assert lleva(c) == ["1101", "1601", "1701"] and "9999 no está en el catálogo" in c.ultimo


# ── Copiar con cambios y órdenes ya registradas ───────────────────────────────────────


def con_greta(codigos: str = "155 1601"):
    c = armada(codigos)
    c.dice("si", "affirm", capta={})
    assert len(c.ordenes) == 1
    return c


@pytest.mark.parametrize("dice,queda", (
    ("los mismos", "155 1601"), ("los mismos de Greta", "155 1601"), ("igual que la anterior", "155 1601"),
    ("los mismos menos el parcial de orina", "155"), ("¿me cargan lo mismo que a Greta? Muchas gracias", "155 1601"),
    ("¿me ayudan cargando los mismos análisis que ya quedaron en la orden de Greta?", "155 1601"), ("los mismos y un sodio", "155 1601 1405"),
    ("los mismos análisis pero cambia el parcial de orina por potasio", "155 1404")))
def test_los_mismos_con_cambios(dice, queda):
    c = con_greta()
    c.dice("1", capta={})
    c.dice("1", capta={})
    sim.cargar_paciente(c, nombre="Toto")
    c.dice(dice, "same_as_previous", capta={})
    assert lleva(c) == sorted(queda.split()), c.ultimo


@pytest.mark.parametrize("senal", ("provides_requested_data", "correction", "another_order", "unclear"))
def test_agregar_a_una_orden_ya_registrada_pide_confirmar_y_llega_a_la_factura(senal):
    c = con_greta("1101")
    c.dice("me faltó, agrégale un coprológico a Greta", senal, capta={"selected_tests": ["1701"]})
    assert "¿Confirmas el cambio?" in c.ultimo and "1701" in c.ultimo
    assert c.ordenes[0].get("selected_tests") == ["1101"] and len(c.ordenes) == 1, "sin el sí no se guarda"
    c.dice("1", "unclear", capta={})
    assert sorted(c.ordenes[0]["selected_tests"]) == ["1101", "1701"] and "actualizada" in c.ultimo
    assert "¿Deseas cargar otra orden" in c.ultimo
    perfil = c.datos["_pedido_profiles"][0]
    assert sorted(t["code"] for t in perfil["added_tests"]) == ["1101", "1701"]
    assert c.datos["_pedido_ordenes"][0]["total"] == perfil["total_estimated"]


@pytest.mark.parametrize("dice,queda", (
    ("Buen día. ¿pueden retirar de la orden de Greta el hemograma, código 1101? Gracias.", "152"),
    ("a la orden de Greta cámbienle el hemograma por sodio", "152 1405")))
def test_cambios_pedidos_tarde(dice, queda):
    c = con_greta("152 1101")
    c.dice(dice, "correction", capta={})
    assert "152-Perfil Prequirúrgico I" in c.ultimo, "la propuesta muestra la orden entera"
    c.dice("sí, por favor", "affirm", capta={})
    orden = c.ordenes[0]
    assert sorted([orden["perfil"]] + list(orden["selected_tests"] or [])) == sorted(queda.split())


def test_decir_que_no_deja_la_orden_registrada_como_estaba():
    c = con_greta("1101")
    c.dice("agrégale un coprológico a Greta", capta={})
    c.dice("2", "unclear", capta={})
    assert c.ordenes[0]["selected_tests"] == ["1101"] and "como estaba" in c.ultimo and len(c.ordenes) == 1


def test_si_no_se_pudo_guardar_no_dice_que_si():
    c = con_greta("1101")
    c.db.update_request_analysis.side_effect = RuntimeError("sin base")
    c.dice("quítale el hemograma y ponle un coprológico", capta={})
    c.dice("1", capta={})
    assert "quedó como estaba" in c.ultimo
    assert [t["code"] for t in c.datos["_pedido_profiles"][0]["added_tests"]] == ["1101"]


@pytest.mark.parametrize("dice", ("agrega otra orden para Toto con 1101", "otra orden", "contraentrega", "no, eso es todo"))
def test_lo_demas_sigue_siendo_otra_orden_o_el_pago(dice):
    c = con_greta("1101")
    c.dice(dice, "another_order" if "orden" in dice else "farewell", capta={})
    assert "¿Confirmas el cambio?" not in c.ultimo and not c.datos.get("_cambio_registrada")


# ── Piezas puras ──────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("texto", ("la perra tiene 3 años y viene en ayunas", "calle 100 # 15-20 barrio sur", "Ya",
                                   "agregar a la orden A3-2026-025", "muestra de sangre", "gracias"))
def test_lo_que_no_nombra_un_analisis_no_lo_inventa(texto):
    leido = leer(texto, [*sim.ANALISIS.values()], [*sim.PERFILES.values()])
    assert not (leido.menciones or leido.opciones or leido.desconocidos)


@pytest.mark.parametrize("texto,solo", (("solo el 1101", True), ("solo me falta el 1101", False), ("agrega solo el 1101", False),
                                        ("quita todo menos el 1101", True), ("quita el 1101 por favor", False)))
def test_cuando_lo_demas_sale(texto, solo):
    assert sentido_analisis.solo_estos(normalizar(texto)) is solo
