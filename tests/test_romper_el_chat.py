"""Lo que rompía el chat con clientes difíciles (decisión 028, ERR-213).

Cada caso salió de una charla con GPT-6 Luna haciendo de cliente apurado, distraído o que
escribe todo junto. Acá van sin el modelo real: se le dicta la lectura que dio en esa charla.
Se mira el ESTADO (qué quedó en la orden, cuántas hay, si el pedido cerró), no solo el texto.
"""
import pytest

from app import catalog, coherencia
from app.messages import EXTRA_ANALYSIS_OFFER, PAYMENT_METHOD_QUESTION, PEDIDO_CLOSING_PROMPT
from app.services import db as db_real
from tests import simulador_charla as sim
from tests.test_coherencia_y_salidas import PASOS

DATO = "provides_requested_data"
NALA = {"patient_name": "Nala", "species": "Canino", "breed": "Labrador", "sex": "Hembra",
        "patient_age": "3 años", "owner_name": "Ana Gómez"}


def _en(paso):
    return PASOS[paso][0]()


def _lo_nombra(nombre, frase):
    return catalog._name_is_named_by(set(catalog._tokens(frase)), catalog._tokens(nombre), nombre)


# ── Dinero: nadie suma un análisis que el cliente no pidió ───────────────────────────


@pytest.mark.parametrize("numero", ("1", "2", "3", "7"))
def test_un_numero_suelto_no_nombra_ningun_analisis(numero):
    assert not [n for n in ("Cortisol (3 muestras)", "Infecciosas Felina 7") if _lo_nombra(n, numero)]
    assert db_real._numero_suelto(numero)
    assert not db_real._numero_suelto("1101")


@pytest.mark.parametrize("frase", ("viene en ayunas", "es macho", "¿dónde queda el laboratorio?",
                                   "¿en cuántos días entregan?", "un tubo de muestra"))
def test_una_palabra_de_todos_los_dias_no_nombra_un_analisis(frase):
    assert _lo_nombra("Glucosa (Ayunas)", "glucosa")  # el nombre de verdad sigue valiendo
    nombres = ("Glucosa (Ayunas)", "Perfil Macho", "PCR - consultar tipo de muestra con el laboratorio "
               "(entrega 5-8 días hábiles)")
    assert not [n for n in nombres if _lo_nombra(n, frase)]


@pytest.mark.parametrize("senal", (DATO, "affirm", "negate", "unclear"))
@pytest.mark.parametrize("frase", ("viene en ayunas", "tiene una lesión en la piel", "paciente con cortisol alto"))
def test_la_observacion_se_guarda_y_no_agrega_analisis(frase, senal):
    c = _en("observacion")
    c.dice(frase, senal, capta={"observations": frase})
    assert c.datos["observations"] == frase
    assert c.datos["selected_tests"] == ["1101"]


@pytest.mark.parametrize("numero", ("1", "3", "7"))
def test_un_numero_en_el_resumen_no_registra_ni_agrega(numero):
    c = _en("resumen")
    c.dice(numero, "affirm", capta={})
    assert c.ordenes == [] and c.datos["selected_tests"] == ["1101"]
    assert "¿Confirmas" in c.ultimo
    c.dice("si", "affirm", capta={})
    assert len(c.ordenes) == 1


# ── Ninguna orden dictada se pierde ──────────────────────────────────────────────────


@pytest.mark.parametrize("senal", ("another_order", DATO, "farewell"))
@pytest.mark.parametrize("paso", ("otra_orden", "reoferta"))
def test_una_orden_dictada_con_el_pago_no_cierra_el_pedido(paso, senal):
    c = _en(paso)
    c.dice("nala, ana gomez, canina labrador hembra 3 años, 1101, pago contraentrega", senal,
           capta={**NALA, "selected_tests": ["1101"], "exam_type": "1101", "payment_method": "contraentrega"})
    assert c.pedidos_cerrados == []


@pytest.mark.parametrize("senal", ("another_order", DATO))
def test_dictar_otro_paciente_abre_la_segunda_orden_con_sus_datos(senal):
    c = _en("otra_orden")
    c.dice("ahora nala, labrador hembra de 3 años, dueña ana gomez", senal, capta=NALA)
    for mensaje, s, capta in (("1", "affirm", {}), ("hoy", DATO, {"sample_taken_date": "hoy"}),
                              ("1101", DATO, {"selected_tests": ["1101"], "exam_type": "1101"}),
                              ("2", "negate", {}), ("2", "negate", {}), ("si", "affirm", {})):
        c.dice(mensaje, s, capta=capta)
    assert [(o["patient_name"], o["breed"]) for o in c.ordenes] == [("Nube", "Persa"), ("Nala", "Labrador")]
    assert c.pedidos_cerrados == []


def test_el_pago_con_el_paciente_a_medias_no_pierde_la_orden():
    c = _en("reoferta")
    c.dice("si", "affirm", capta={})
    c.dice("Max", capta={"patient_name": "Max"})
    c.dice("canino, pug macho 6 años, Rosa Niño, 1101, pago en linea",
           capta={"species": "Canino", "breed": "Pug", "sex": "Macho", "patient_age": "6 años",
                  "owner_name": "Rosa Niño", "selected_tests": ["1101"], "payment_method": "pago_linea"})
    assert c.pedidos_cerrados == []
    assert c.datos["patient_name"] == "Max" and c.datos["selected_tests"] == ["1101"]


# ── Una pregunta al costado se contesta y vuelve a lo que estaba pendiente ───────────


PENDIENTE = {"direccion": "¿Es correcta?", "oferta": EXTRA_ANALYSIS_OFFER, "resumen": "¿Confirmas estos datos?",
             "otra_orden": PEDIDO_CLOSING_PROMPT, "pago": PAYMENT_METHOD_QUESTION}


@pytest.mark.parametrize("paso", PENDIENTE)
def test_una_pregunta_al_costado_vuelve_a_la_pregunta_pendiente(paso):
    c = _en(paso)
    ordenes = len(c.ordenes)
    c.dice("¿dónde queda el laboratorio?", "off_topic", capta={}, texto="Estamos en Bogotá.")
    assert "Bogotá" in c.ultimo and PENDIENTE[paso] in c.ultimo
    assert "médico solicitante" not in c.ultimo
    assert len(c.ordenes) == ordenes


@pytest.mark.parametrize("mensaje,senal", (("espera un momento", "unclear"), ("jajaja", "off_topic"),
                                           ("¿a qué hora pasan?", "off_topic")))
def test_despues_de_un_desvio_el_si_del_resumen_registra(mensaje, senal):
    c = _en("resumen")
    c.dice(mensaje, senal, capta={}, texto="Claro, te espero.")
    c.dice("Si", "affirm", capta={})
    assert len(c.ordenes) == 1


# ── Lo que no se entiende se pregunta; lo que se corrige va a su campo ───────────────


@pytest.mark.parametrize("mensaje,nombres", (("roku y nala", "Roku y Nala"), ("mia, max", "Mia, Max")))
def test_dos_pacientes_son_dos_ordenes(mensaje, nombres):
    c = _en("paciente")
    c.dice(mensaje, capta={"patient_name": nombres})
    primero, segundo = nombres.replace(",", " y").split(" y ")
    assert c.datos["patient_name"] == primero
    assert "un solo paciente" in c.ultimo and segundo in c.ultimo


@pytest.mark.parametrize("nombre", ("Coco Chanel", "Roku", "Yeye"))
def test_un_nombre_solo_no_se_parte(nombre):
    assert coherencia._dos_pacientes({"patient_name": nombre}) is None


@pytest.mark.parametrize("paso,campo", (("medico", "requesting_doctor"), ("especie", "species"), ("raza", "breed"),
                                        ("sexo", "sex"), ("propietario", "owner_name")))
def test_un_numero_no_es_un_nombre(paso, campo):
    c = _en(paso)
    c.dice("7", capta={campo: "7"})
    assert not c.datos.get(campo)


@pytest.mark.parametrize("mensaje", ("listo", "confirmada"))
def test_listo_en_la_oferta_mal_leido_se_repregunta(mensaje):
    c = _en("oferta")
    c.dice(mensaje, "affirm", capta={})
    assert EXTRA_ANALYSIS_OFFER in c.ultimo and c.datos["selected_tests"] == ["1101"]


@pytest.mark.parametrize("senal", ("correction", DATO))
def test_la_correccion_despues_de_decir_que_no_vuelve_al_resumen(senal):
    c = _en("resumen")
    c.dice("No", "negate", capta={})
    c.dice("angora", senal, capta={"breed": "Angora"})
    assert c.datos["breed"] == "Angora" and c.datos["selected_tests"] == ["1101"]
    assert "¿Confirmas" in c.ultimo
    c.dice("si", "affirm", capta={})
    assert c.ordenes[0]["breed"] == "Angora"


@pytest.mark.parametrize("edad,escrita", (("5 A", "5 años"), ("5 alos", "5 años"), ("3 m", "3 meses")))
def test_la_edad_abreviada_o_mal_escrita_se_entiende(edad, escrita):
    c = _en("edad")
    c.dice(edad, capta={"patient_age": escrita})
    assert c.datos["patient_age"] == escrita


def test_una_edad_sin_unidad_se_sigue_preguntando():
    c = _en("edad")
    c.dice("5", capta={"patient_age": "5 años"})
    assert c.datos.get("patient_age") != "5 años"


@pytest.mark.parametrize("capta", ({"selected_tests": ["1101", "9999"]}, {"exam_type": "1101 y 9999"}))
def test_el_codigo_que_no_existe_se_avisa_y_el_bueno_queda(capta):
    c = _en("analisis")
    c.dice("1101 y 9999", capta=capta)
    assert c.datos["selected_tests"] == ["1101"]
    assert "9999 no está en el catálogo" in c.ultimo


def test_agregar_un_analisis_leido_como_correccion_se_agrega():
    c = _en("oferta")
    c.dice("Agregar coprologico", "correction", capta={"selected_tests": ["1101", "1701"]})
    assert c.datos["selected_tests"] == ["1101", "1701"]
