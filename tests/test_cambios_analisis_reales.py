"""Mensajes largos escritos por otra IA haciendo de recepcionista, que dejaban mal la orden (ERR-215 y 216).

Cada uno salió de una corrida con Luna; `modelo` es lo que Luna devolvió esa vez. Se mira el estado."""
import pytest

from tests import simulador_charla as sim
from tests.test_cambios_analisis import PERFILES, armada, catalogo, lleva  # noqa: F401 (fixture)

CASOS = [  # (tiene, dice, modelo, queda)
    ("1301 153", "Del Perfil Prequirúrgico II (153) quiten únicamente el sodio y dejen cuadro hemático, ALT y creatinina.",
     {"removed_tests": ["sodio"]}, "1301 153"),
    ("1701 153", "Retirar el potasio del Perfil Prequirúrgico II (código 153); dejar lo demás igual. Mantener Coprológico (1701).",
     {"removed_tests": ["potasio"]}, "1701 153"),
    ("1701 1505 1404 1302 152", "¿Podrían retirar de la orden ALT (GPT) (código 1302)? Los demás análisis quedan sin cambios: "
     "Coprológico (1701), Cortisol (1505), Potasio (1404) y Perfil Prequirúrgico I (152).", {"removed_tests": ["1302"]},
     "1701 1505 1404 152"),
    ("1702 1301 1321", "La orden ya incluye coproscópico (1702), ácido úrico (1301) y nitrógeno ureico (BUN, 1321). Por un error, "
     "quedó incluido el BUN y necesitamos cambiarlo por sodio (1405).",
     {"selected_tests": ["1405"], "removed_tests": ["1321"]}, "1702 1301 1405"),
    ("1601 1101", "Quiten el 1601. Perdón, me corrijo: el que hay que quitar es el cuadro hemático (1101).",
     {"removed_tests": ["1101"]}, "1601"),
    ("1601 1101", "queremos quitar el 1101 y agregar 1302. Perdón, corrijo: también debe quedar el 1101; no, mejor quítenlo",
     {"selected_tests": ["1302"], "removed_tests": ["1101"]}, "1601 1302"),
    ("1601 1701", "El parcial de orina debe quedarse; quiten únicamente el coprológico y agreguen sodio",
     {"selected_tests": ["1405"], "removed_tests": ["1701"]}, "1601 1405"),
    ("1404 153", "Quería quitarle el sodio al Perfil Prequirúrgico II (153). Dejar los demás análisis que incluye: cuadro hemático, ALT "
     "y creatinina. El potasio queda tal cual.", {"removed_tests": ["sodio"]}, "1404 153"),
    ("1405 153", "Déjenme el Sodio (1405) y el Perfil Prequirúrgico II (153). Perdón, corrijo: al perfil quítenle únicamente el potasio; "
     "que incluya cuadro hemático, ALT y creatinina.", {"removed_tests": ["potasio"]}, "1405 153"),
    ("1405 1316 1505", "Por error quedó incluido Cortisol (código 1505), pero ese examen no corresponde al caso. Por favor, quítenlo y "
     "agreguen el 1101.", {}, "1405 1316 1101"),
    ("1316 1702", "¿Me ayudan a agregar la ALT (1302)? Ya tiene Glucosa (1316) y Coproscópico (1702). Perdón, mejor dicho, que la orden "
     "quede con esos análisis y también la ALT (1302).", {"selected_tests": ["1302"]}, "1316 1702 1302"),
    ("1405 1601 1301", "Quisiera dejar solamente Sodio (código 1405); perdón, que no queden Parcial de Orina (código 1601) ni "
     "Ácido Úrico (código 1301).", {"removed_tests": ["1601", "1301"]}, "1405"),
    ("1301 1404 1302", "¿Me ayudan con la orden? Inicialmente estaba Ácido Úrico (código 1301), Potasio (código 1404) y ALT (código "
     "1302), pero corrijo: que quede solamente Potasio (código 1404). Gracias.", {"removed_tests": ["1301", "1302"]}, "1404"),
    ("1316 1321 1301", "Quisiera agregarle el Parcial de Orina (1601) y Potasio (1404). Perdón, corrijo: no es el parcial de orina solo, "
     "sino el Parcial de Orina (1601).", {"selected_tests": ["1601", "1404"]}, "1316 1321 1301 1601 1404"),
    ("1601 1301 1321", "Sí, confirmo la orden: Parcial de Orina (1601), Ácido Úrico (1301) y BUN (código 1321). Por el caso, por favor "
     "agreguen también Cortisol (código 1505).", {"selected_tests": ["1505"]}, "1601 1301 1321 1505"),
    ("1507 1702 1301 1101 153", "Por favor deja únicamente el Copro (1702) en la orden y elimina los demás análisis: Cortisol en orina "
     "(1507), ácido úrico (1301), cuadro hemático (1101) y perfil prequirúrgico II (153).",
     {"removed_tests": ["1507", "1301", "1101", "153"]}, "1702"),
    ("1319 1701 153", "En la orden de Triglicéridos (1319) y Coprológico (1701), no hagan cambios.\n\nAl Perfil Prequirúrgico II (153), "
     "por favor quítenle el sodio y dejen incluidos el cuadro hemático, ALT y creatinina.",
     {"selected_tests": ["cuadro hemático", "ALT", "creatinina"], "removed_tests": ["sodio"]}, "1319 1701 153"),
    ("1101 1507 1701", "¿Pueden retirar de la orden el Cortisol en Orina (código 1507)? Se incluyó el cortisol por error y no se "
     "requiere procesarlo. Gracias.", {"removed_tests": ["1507"]}, "1101 1701"),
    ("1302 1601", "Está bien. Se registraron dos análisis de orina por error, quiten el parcial de orina y agreguen el 1405",
     {"selected_tests": ["1405"], "removed_tests": ["1601"]}, "1302 1405"),
]


@pytest.mark.parametrize("donde", ("resumen", "oferta"))
@pytest.mark.parametrize("tiene,dice,modelo,queda", CASOS)
def test_mensajes_enredados(tiene, dice, modelo, queda, donde):
    c = armada(tiene, donde)
    c.dice(dice, "correction", capta=modelo)
    assert lleva(c) == sorted(queda.split()), c.ultimo
    assert not c.datos.get("removed_tests"), c.ultimo


def test_quitar_algo_que_el_perfil_si_trae_lo_resta_y_no_toca_lo_demas():
    c = armada("1301 153")
    c.dice("Al Perfil Prequirúrgico II quítenle el BUN; el cuadro hemático, la ALT y la creatinina quedan igual.",
           "correction", capta={"removed_tests": ["BUN"]})
    assert lleva(c) == ["1301", "153"] and c.datos["removed_tests"] == ["1321"], c.ultimo


@pytest.mark.parametrize("donde", ("resumen", "oferta"))
@pytest.mark.parametrize("dice,contesta", (
    ("¿cuánto vale el 1405?", "1405 Sodio vale $15.000"),
    ("¿me confirman cuánto vale Sodio, código 1405? Perdón, no es un cambio de la orden; solo quiero saber el precio.",
     "1405 Sodio vale $15.000"),
    ("Quería consultarles qué tipo de muestra necesitan para el Sodio (1405)", "la muestra es: Tubo Rojo"),
    ("Les escribo para consultar qué tipo de muestra se necesita para Sodio (1405). La orden ya está definida.", "la muestra es: Tubo Rojo"),
    ("La orden ya incluye Cuadro Hemático (1101). ¿Qué muestra necesitan para el Sodio, código 1405?", "la muestra es: Tubo Rojo"),
))
def test_preguntar_no_agrega_y_se_contesta_con_el_catalogo(dice, contesta, donde, monkeypatch):
    monkeypatch.setitem(sim.ANALISIS, "1405", {**sim.ANALISIS["1405"], "sample": "Tubo Rojo"})
    c = armada("1101 1601", donde)
    c.dice(dice, "unclear", capta={})
    assert lleva(c) == ["1101", "1601"] and contesta in c.ultimo, c.ultimo


@pytest.mark.parametrize("dice", (
    "Está bien, confirmo. Viene en ayunas y nos preocupa el riñón.",
    "Sí, está bien el resumen: 1101 y 1601. ¡Gracias por la ayuda!"))
def test_confirmar_contando_algo_no_agrega_ni_borra(dice):
    """«en ayunas» traía Colesterol Total (Ayunas) y «la ayuda» borraba los análisis para recomendar."""
    c = armada("1101 1601")
    c.dice(dice, "affirm", capta={})
    orden = c.ordenes[0] if c.ordenes else c.datos
    assert sorted(orden["selected_tests"]) == ["1101", "1601"], c.ultimo


def test_buen_dia_no_es_una_pregunta_por_los_dias_que_tarda():
    c = armada("1101 1601")
    c.dice("Buen día. Corrijan el propietario, es Mario Rivas, y agreguen el análisis de sodio", "correction",
           capta={"owner_name": "Mario Rivas", "selected_tests": ["1405"]})
    assert lleva(c) == ["1101", "1405", "1601"] and c.datos["owner_name"] == "Mario Rivas", c.ultimo


def test_una_palabra_clinica_no_cobra_el_panel_entero(monkeypatch):
    """«Revisar los electrolitos» sumaba el 1407, de $113.000. Si los pide, sí entra."""
    monkeypatch.setitem(sim.ANALISIS, "1407", {"code": "1407", "name": "Electrolitos (Ca, Cl, K, Mg, Na, P, tCO2)", "price": 113000})
    c = armada("1101 1601")
    c.dice("Queremos evaluar los electrolitos; por favor agreguen Sodio (1405)", "correction", capta={"selected_tests": ["1405"]})
    assert lleva(c) == ["1101", "1405", "1601"], c.ultimo
    c.dice("agrega electrolitos", "correction", capta={"selected_tests": ["1407"]})
    assert "1407" in lleva(c), c.ultimo


def test_valorar_la_funcion_renal_no_cobra_el_panel(monkeypatch):
    monkeypatch.setitem(sim.ANALISIS, "1332", {"code": "1332", "name": "Panel Función Renal", "price": 113000})
    c = armada("1101 1601")
    c.dice("Necesitamos completar el perfil para valorar su función renal. ¿Agregan Potasio (1404) y BUN (1321)?", "correction",
           capta={"selected_tests": ["1404", "1321"]})
    assert lleva(c) == ["1101", "1321", "1404", "1601"], c.ultimo
    c.dice("agrega el panel función renal", "correction", capta={"selected_tests": ["1332"]})
    assert "1332" in lleva(c), c.ultimo


def test_decir_la_especie_no_pide_un_analisis_de_esa_especie(monkeypatch):
    monkeypatch.setitem(sim.ANALISIS, "1520", {"code": "1520", "name": "TSH Canina", "price": 40000, "species": "canino"})
    c = armada("1101 1601")
    c.dice("Es una paciente canina en evaluación. Agreguen Potasio (1404)", "correction", capta={"selected_tests": ["1404"]})
    assert lleva(c) == ["1101", "1404", "1601"], c.ultimo


def _con_una_registrada(codigos="1101 1701"):
    c = armada(codigos)
    c.dice("si", "affirm", capta={})
    c.dice("1", capta={})
    return c


def test_los_mismos_datos_no_son_los_mismos_analisis():
    """A «mantengo veterinaria, dirección y médico, ¿seguimos con los mismos?», «los mismos» es eso."""
    c = _con_una_registrada()
    assert c.datos.get("_stable_confirm_pending"), c.ultimo
    c.dice("los mismos", "affirm", capta={})
    assert lleva(c) == [], c.ultimo


def test_lo_mismo_de_greta_si_son_los_analisis():
    c = _con_una_registrada()
    c.dice("los mismos de Greta", "affirm", capta={})
    assert lleva(c) == ["1101", "1701"], c.ultimo


def test_el_apartamento_no_es_un_perfil():
    c = sim.hasta_la_direccion()
    c.dice("no", "negate", capta={})
    c.dice("Cra 72C 23-13 Int 7 Apt 153", capta={"pickup_address": "Cra 72C 23-13 Int 7 Apt 153"})
    assert lleva(c) == [] and c.datos["pickup_address"].endswith("153"), c.ultimo


def test_repetir_la_misma_direccion_se_toma_y_no_se_vuelve_a_preguntar():
    """Luna, 16/12: la mandó tres veces; el modelo decía «ya está confirmada» sin devolverla."""
    c = sim.hasta_la_direccion()
    c.dice("no", "negate", capta={})
    c.dice("Cra 72C 23-13 Int 7 Apt 153", capta={})
    assert c.datos["pickup_address"] == "Cra 72C 23-13 Int 7 Apt 153" and lleva(c) == [], c.ultimo
    assert "médico" in c.ultimo


def test_un_renglon_ambiguo_de_la_lista_se_pregunta_aunque_el_modelo_lo_omita():
    c = armada("1101 1601")
    c.dice("¿pueden agregar a la orden estos análisis?\n\nCoprológico (código 1701)\ncolesterol\n\nGracias.", "correction",
           capta={"selected_tests": ["1701"]})
    assert "1701" in lleva(c) and "1308" in c.ultimo, c.ultimo


def test_otro_dato_y_un_perfil_nombrado_no_abren_el_menu_de_perfiles():
    c = armada("1301 1321 152")
    c.dice("Corrijan el propietario a Mario Rivas y agreguen sodio. Quedan ácido úrico, BUN y Perfil Prequirúrgico I (152).",
           "correction", capta={"owner_name": "Mario Rivas", "selected_tests": ["1405"]})
    assert lleva(c) == ["1301", "1321", "1405", "152"] and c.datos["owner_name"] == "Mario Rivas", c.ultimo


def test_analisis_de_sangre_abre_el_menu_aunque_el_modelo_invente_un_perfil(monkeypatch):
    monkeypatch.setitem(sim.ANALISIS, "1102", {"code": "1102", "name": "Hematocrito", "price": 9000, "category": "Hematología"})
    c = armada("", "oferta")
    c.db.find_tests_by_area.side_effect = lambda *_a, **_k: ("Hematología", [sim.ANALISIS["1101"], sim.ANALISIS["1102"]])
    c.dice("Análisis de sangre", capta={"exam_type": "HEPÁTICO FELINO"})
    assert "1101" in c.ultimo and "no te entendí" not in c.ultimo, c.ultimo


def test_quitar_con_una_lista_en_pantalla_no_es_elegir_de_la_lista():
    c = armada("1101 1505", "oferta")
    c.dice("agrega cortisol y colesterol", "correction", capta={})
    c.datos["_test_menu_options"] = [{"code": "1505", "name": "Cortisol", "price": 44000}]
    c.dice("Perdón, me corrijo: quiten el Cortisol (código 1505) de la orden", "correction", capta={"removed_tests": ["1505"]})
    assert lleva(c) == ["1101"], c.ultimo


@pytest.mark.parametrize("dice,modelo,queda", (
    ("Agréguenle a la orden ALT (1302) y colesterol. Perdón, corrijo: solo colesterol.",
     {"selected_tests": ["colesterol pendiente de confirmar"], "removed_tests": ["1302"]}, ["1101", "1601", "1701"]),
    ("Agreguen ALT (1302) y sodio (1405). Perdón, solo el sodio (1405).", {"selected_tests": ["1405"]}, ["1101", "1405", "1601", "1701"]),
    ("Agreguen sodio (1405) y dejen solo ese y el 1101", {"selected_tests": ["1405"], "removed_tests": ["1601", "1701"]}, ["1101", "1405"]),
))
def test_solo_en_lo_que_agrega_no_vacia_la_orden(dice, modelo, queda):
    c = armada("1101 1601 1701", "oferta")
    c.dice(dice, "correction", capta=modelo)
    assert lleva(c) == queda, c.ultimo


def test_si_el_modelo_lee_el_pedido_con_otro_codigo_vale_el_que_nombro_el_cliente():
    c = armada("1101 1601")
    c.dice("y también glucosa", "correction", capta={"selected_tests": ["1404"]})
    assert lleva(c) == ["1101", "1316", "1601"], c.ultimo


def test_lo_que_excluye_al_copiar_no_entra():
    c = _con_una_registrada()
    c.dice("los mismos análisis de Greta, sin incluir el Cuadro Hemático (1101)", "correction", capta={})
    assert lleva(c) == ["1701"], c.ultimo


def test_en_lugar_de_tambien_corrige_una_orden_registrada():
    c = armada("1101 1701")
    c.dice("si", "affirm", capta={})
    c.dice("¿Me ayudan a corregir la orden de Greta? En lugar de Coprológico (1701), debe llevar Sodio (1405).", "correction",
           capta={"exam_type": "Cuadro Hemático (1101) y Sodio (1405)", "patient_name": "Greta"})
    assert "Greta quedaría así" in c.ultimo and "1405" in c.ultimo and "1701" not in c.ultimo, c.ultimo
