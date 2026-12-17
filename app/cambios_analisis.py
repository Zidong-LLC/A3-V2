"""Agregar, quitar, cambiar y copiar análisis: lo que el cliente dijo, aplicado sobre lo que ya había.

ERR-215: el modelo entendía «quita los triglicéridos» y devolvía SOLO el cambio, pero las reglas lo
tomaban como la lista completa y la orden quedaba mal (99 de 195 pedidos bien). Acá el cambio se
aplica a la orden guardada: qué se nombró lo dice el catálogo, si entra o sale lo dice el modelo, y
la forma de la frase es la red. Nada sale ni entra sin que el cliente lo haya nombrado.

Este módulo calcula; qué se contesta lo deciden `turno_analisis` y `cambio_registrada`.
"""
import re
from dataclasses import dataclass, field

from app import orden_analisis, sentido_analisis
from app.flow import format_test_items
from app.lectura_catalogo import Lectura, completar, leer, normalizar
from app.sentido_analisis import ENTRA, QUEDA, SALE
from app.services import db
from app.text import as_text_items


_DE_DONDE = re.compile(r"\b(?:del?|al|a|en|de este|a este)(?: el| mi| este)?(?: perfil| paquete)?\s*$")


class Catalogo:
    """El catálogo de un turno: se lee una vez y solo si hace falta."""

    def __init__(self) -> None:
        self.tests, self.perfiles = db.list_catalog_tests(limit=5000), db.list_catalog_profiles(limit=1000)
        self.filas = {str(f["code"]): f for f in [*self.perfiles, *self.tests]}
        self.de_perfil = {str(p["code"]) for p in self.perfiles}


@dataclass
class Cambio:
    orden: dict                                            # los análisis como quedan
    intro: str = ""                                        # «Listo, quito X y agrego Y.»
    aviso: str = ""                                        # lo que NO se pudo hacer, para no perderlo
    nombro: bool = False                                   # el mensaje nombra algo del catálogo
    cambia: bool = False                                   # hay algo para hacer o para contestar
    entran: int = 0
    salen: int = 0
    dudas: list = field(default_factory=list)              # «orina»: hay que mostrarle opciones
    cual_sale: list = field(default_factory=list)          # «saca el de orina» y hay dos
    desconocidos: list = field(default_factory=list)
    coincide_con_el_modelo: bool = False
    menciones: list = field(default_factory=list)          # lo que nombró, con su lugar en el mensaje


def calcular(orden: dict, mensaje: str, modelo: dict, catalogo: Catalogo, especie: str | None = None,
             copia: bool = False, sacando: bool = False) -> Cambio:
    """`orden`: los análisis guardados. `sacando`: se le preguntó cuál quitar."""
    tests, perfiles, filas, texto = catalogo.tests, catalogo.perfiles, catalogo.filas, normalizar(mensaje)
    antes = dict(orden)
    orden = dict(orden)
    orden_analisis.sembrar(orden)
    tenia, dentro = orden_analisis.codigos(orden), orden_analisis.incluidos(orden, tests)
    hay_codigos = {*tenia, *dentro}

    del_modelo = {k: " , ".join(as_text_items(modelo.get(k))) for k in ("selected_tests", "removed_tests")}
    pone = f"{modelo.get('exam_type') or ''} , {del_modelo['selected_tests']}"
    visto = completar(leer(mensaje, tests, perfiles, especie), mensaje, f"{pone} , {del_modelo['removed_tests']}",
                      tests, perfiles, especie)
    sacados = leer(del_modelo["removed_tests"], tests, perfiles, especie).codigos() & hay_codigos
    puestos = leer(pone, tests, perfiles, especie).codigos()
    # Lo que sale se busca en lo que HAY: «saca el parcial de orina» no abre un menú.
    el_resto = sentido_analisis.saca_el_resto(texto)
    propio = Lectura() if el_resto else leer(mensaje, [t for t in tests if str(t["code"]) in hay_codigos],
                                             [p for p in perfiles if str(p["code"]) in hay_codigos], especie)
    if el_resto:
        sacados = set()  # «quita todos menos el 1101»: lo nombrado es lo que queda

    hay = {lugar: m for m in propio.menciones for lugar in m.lugares()}
    sentido = sentido_analisis.sentidos(
        texto, [p for m in visto.menciones + propio.menciones for p in m.lugares()] + [p for _, p in visto.opciones + propio.opciones],
        set(hay))
    if el_resto:
        sentido = dict.fromkeys(sentido, ENTRA)

    # «Quítenle el BUN al perfil 153»: el perfil es de dónde se quita, no lo que se quita.
    for m in propio.menciones:
        if m.es_perfil and any(sentido.get(p) == SALE and _DE_DONDE.search(texto[:p]) for p in m.lugares()) and any(
                sentido.get(o.lugar) == SALE for o in visto.menciones + propio.menciones if o.codigo != m.codigo):
            sentido.update(dict.fromkeys(m.lugares(), QUEDA))
            sacados.discard(m.codigo)

    nuevos_del_modelo = puestos - set(tenia)  # a veces repite la lista entera: eso no es un pedido
    if puestos or sacados:  # «queremos revisar los electrolitos»: cuenta el caso, si el modelo no lo leyó como pedido
        for lectura in (visto, propio):
            lectura.menciones = [m for m in lectura.menciones if not m.de_pasada or m.codigo in puestos | sacados]
    corrige = sentido_analisis.donde_se_corrige(texto) if any(v.strip() for v in del_modelo.values()) else 0
    if corrige and (any(p > corrige for m in visto.menciones for p in m.lugares()) or any(p > corrige for _, p in visto.opciones)):
        for lectura in (visto, propio):
            lectura.menciones = [m for m in lectura.menciones if m.codigo in sacados | nuevos_del_modelo
                                 or any(p > corrige for p in m.lugares())]

    salen, entran, no_estaban, siguen, pedidos = [], [], [], set(), set()
    for m in {m.codigo: m for m in visto.menciones + propio.menciones}.values():
        # Si lo nombró más de una vez, vale lo último que dijo que hiciera con él.
        dice = next((sentido[p] for p in sorted(m.lugares(), reverse=True) if sentido.get(p)), None)
        if dice == QUEDA and m.codigo in sacados and (
                not sentido.get(max(m.lugares())) or SALE in [sentido.get(p) for p in m.lugares()]):
            dice = SALE  # «la orden incluye el BUN… por error quedó el BUN, cámbienlo»: lo último lo leyó el modelo
        elif dice == QUEDA and m.codigo not in tenia and (
                ENTRA in [sentido.get(p) for p in m.lugares()]
                or (m.codigo in nuevos_del_modelo and sentido_analisis.cambia_uno_por_otro(texto))):
            dice = ENTRA
        otro_ahi = m.lugar in hay and hay[m.lugar].codigo != m.codigo
        if dice == QUEDA and m.codigo in hay_codigos:
            siguen.add(m.codigo)  # «mantengan el cortisol»: aunque el modelo lo dé de baja
        elif m.codigo in hay_codigos and (m.codigo in sacados or dice == SALE or (sacando and dice is None)):
            salen.append(m.codigo)
        elif dice == SALE and m.codigo not in puestos:
            no_estaban += [] if otro_ahi else [m.fila]
        elif not (otro_ahi and dice == SALE):
            entran.append(m)
            pedidos |= {m.codigo} if dice == ENTRA else set()
    if any(c not in tenia for c in salen) or no_estaban:
        # «Quítenle el BUN y dejen el hemograma»: lo que el perfil ya trae sigue ahí, no entra aparte.
        entran = [m for m in entran if m.codigo not in dentro or m.codigo in pedidos]
    if puestos or sacados:
        # «Retiren el Cortisol en Orina (1507); el cortisol se incluyó por error»: es el mismo, dicho corto.
        largos = [set(normalizar(m.fila["name"]).split()) for m in visto.menciones + propio.menciones]
        entran = [m for m in entran if m.codigo in {*hay_codigos, *puestos} or m.codigo in texto
                  or not any(set(normalizar(m.fila["name"]).split()) < largo for largo in largos)]
    entran = [m for m in entran if m.codigo not in salen]
    nombrados = {m.codigo for m in entran} | set(salen) | siguen
    if not nombrados and sacados and sentido_analisis.pide_quitar(texto):
        salen = [c for c in tenia if c in sacados] or sorted(sacados)  # «quítame el del azúcar»: lo entendió el modelo
    salen += _reemplazados(texto, tenia, nombrados, salen, entran, sacados, catalogo.de_perfil, copia)
    salen = list(dict.fromkeys(salen))

    def cubierto(termino: str, lugar: int) -> bool:
        return any(lugar <= otro < lugar + len(termino) for otro in hay)

    # Si en todo el catálogo se lee un solo análisis («ALT… 1302»), no hay duda aunque se parezca a otro de la orden.
    claros = [(p, p + len(m.fila.get("name") or "")) for m in visto.menciones for p in m.lugares()]
    en_duda = [t for t, p in propio.opciones if (sentido.get(p) == SALE or sacando)
               and not any(p <= desde < p + len(t) or desde <= p < hasta for desde, hasta in claros)]
    dudas = [t for t, p in visto.opciones if sentido.get(p) != SALE and not cubierto(t, p)
             and not ((t in visto.al_pasar or (sentido.get(p) is None and len(t.split()) > 3)) and (puestos or sacados) and not any(len(w) > 4 and w in normalizar(pone) for w in t.split()))]
    ajenos = [t for t, p in visto.opciones if sentido.get(p) == SALE and not cubierto(t, p)
              and p not in {q for _, q in propio.opciones}]

    for codigo in salen:
        orden_analisis.quitar(orden, codigo)
    nuevos = [m.fila for m in entran if orden_analisis.poner(orden, m.fila, m.es_perfil)]
    # Lo que nombró de pasada («la orden tiene…») solo se contesta si no hubo nada más que hacer.
    hubo = bool(salen or nuevos or no_estaban or ajenos)
    repetidos = [m.fila for m in entran if m.fila not in nuevos and m.codigo in tenia and (not hubo or m.codigo in pedidos)]
    orden_analisis.rotular(orden, filas)
    cambio = Cambio(orden=orden, dudas=list(dict.fromkeys(dudas)), desconocidos=visto.desconocidos, entran=len(entran), salen=len(salen),
                    nombro=bool(visto.menciones or visto.opciones or (sacados and sentido_analisis.pide_quitar(texto))),
                    cambia=bool(salen or entran or no_estaban or en_duda or ajenos or copia or (dudas and corrige)),
                    # «y también glucosa», y el modelo devuelve otro código: los dos leyeron que pide algo.
                    coincide_con_el_modelo=bool(visto.codigos() & sacados or (visto.menciones and nuevos_del_modelo)), menciones=visto.menciones)
    if en_duda and not salen:
        raices = [p for p in en_duda[0].split() if len(p) > 3]
        cambio.orden = antes
        cambio.cual_sale = [filas[c] for c in tenia if any(p in normalizar(filas[c]["name"]) for p in raices)]
    cambio.aviso = _aviso(no_estaban, ajenos, visto.desconocidos)
    cambio.intro = _acuse(orden, filas, copia, tenia, [filas[c] for c in salen if c in filas], nuevos, repetidos, cambio.aviso)
    return cambio


def _reemplazados(texto, tenia, nombrados, salen, entran, sacados, de_perfil, copia) -> list[str]:
    """Lo que sale sin que lo nombren: «solo el 1101», «cambia el perfil por el 155», «mejor el 155»."""
    otros = [c for c in tenia if c not in nombrados]
    if not entran and not sentido_analisis.solo_estos(texto):
        return []
    if sentido_analisis.solo_estos(texto) and nombrados and not salen:
        return otros
    if copia or salen or not sentido_analisis.reemplaza(texto):
        return []
    # Un perfil por otro no se lleva los sueltos, aunque el modelo los dé de baja: nadie los nombró.
    son_perfil = [c for c in otros if c in de_perfil]
    if len(son_perfil) == 1 and not sentido_analisis.habla_de_todo(texto) and (
            "perfil" in texto or any(m.es_perfil for m in entran)):
        return son_perfil
    if sacados & set(otros):
        return [c for c in otros if c in sacados]
    return otros if len(otros) == 1 or sentido_analisis.habla_de_todo(texto) else []


def _acuse(orden, filas, copia, tenia, salen, nuevos, repetidos, aviso) -> str:
    partes = []
    if copia:
        quedan = [filas.get(c) or {"code": c} for c in orden_analisis.codigos(orden)]
        partes.append(f"Listo, registro {'los mismos' if not (salen or nuevos) else 'lo mismo con ese cambio'}: "
                      f"{format_test_items([f for f in quedan if f.get('name')])}.")
    elif not tenia and nuevos:
        partes.append("Listo, registro:\n" + "\n".join(f"- {format_test_items([f])}" for f in nuevos))
    else:
        hechos = ([f"quito {_lista(salen)}"] if salen else []) + ([f"agrego {format_test_items(nuevos)}"] if nuevos else [])
        if hechos:
            partes.append(f"Listo, {' y '.join(hechos)}.")
    if repetidos:
        partes.append(f"{_lista(repetidos)} ya {'está incluido' if len(repetidos) == 1 else 'están incluidos'} en la orden.")
    partes += [aviso] if aviso else []
    return ("\n" if "\n" in partes[0] else " ").join(partes) if partes else "Listo."


def _aviso(no_estaban, ajenos, desconocidos) -> str:
    partes = []
    if no_estaban:
        partes.append(f"{_lista(no_estaban)} no {'está' if len(no_estaban) == 1 else 'están'} en esta orden.")
    partes += [f"«{t}» no está en esta orden." for t in ajenos]
    if desconocidos:
        partes.append(f"El código {' y el '.join(desconocidos)} no está en el catálogo.")
    return " ".join(partes)


def _lista(filas: list[dict]) -> str:
    return ", ".join(f"{f['code']} {f.get('name') or ''}".strip() for f in filas)
