"""Qué análisis y perfiles del catálogo nombra un mensaje, TODOS y en orden (ERR-215).

Hasta ahora cada carril leía una parte: unos veían solo análisis, otros solo perfiles por código, y
si el mensaje traía un código se ignoraban los nombres de al lado. «Prequirúrgico II, prequirúrgico
IV y 1316» registraba uno y los demás se perdían sin aviso. Acá se lee el mensaje entero una vez.
Función pura: recibe las filas del catálogo. Un nombre con varias posibilidades no se elige: se
devuelve en `opciones` para que el cliente decida (regla de dinero de `catalog.py`).
"""
import difflib
import re
from dataclasses import dataclass, field

from app import catalog, sentido_analisis

_SIN_TILDES = str.maketrans("áéíóúüñ", "aeiouun")
_SEPARA = re.compile(
    r"[,;:?!¿¡\n+•·/]|(?:^|\s)[-*–]\s|\.(?=\s|$)|\ben (?:vez|lugar|cambio) del?\b"
    r"|\b(?:y|e|mas|con|tambien|ademas|pero|por|menos|sin|el|la|los|las|un|una|unos|unas)\b")
_CODIGO = re.compile(r"(?<![\d.$-])\d{3,4}(?:-\d{1,2})?(?![\d-]|\.\d)")
_ROMANOS = ("", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
_DICE_PERFIL = frozenset({"perfil", "perfile", "panel", "panele"})
_RUIDO = catalog.STRUCTURAL_TOKENS | {"codigo", "codigos", "numero", "el", "los", "es", "seria", "serian", "ya", "no", "si",
                                       "son", "otro", "otra", "otros", "otras"}
_MUDAS = frozenset(r[:-1] if len(r) > 4 and r.endswith("s") else r for r in _RUIDO)
_AREAS = frozenset({"orina", "urinario", "urinaria", "hece", "fecal", "fecale"})  # «sangre» o «suero» no eligen nada

# «Revisar los electrolitos», «valorar la función renal»: cuenta el caso, no siempre pide el panel.
_DE_PASADA = re.compile(r"(?:electrolitos?|funcion)\b")


@dataclass
class Mencion:
    codigo: str
    fila: dict
    es_perfil: bool
    lugar: int
    otros_lugares: list = field(default_factory=list)  # «tiene BUN… cambien BUN por sodio»
    de_pasada: bool = False                            # lo nombró solo con una palabra clínica («electrolitos»)

    def lugares(self) -> list[int]:
        return [self.lugar, *self.otros_lugares]


@dataclass
class Lectura:
    menciones: list = field(default_factory=list)
    opciones: list = field(default_factory=list)      # (texto, lugar) que abren varias posibilidades
    desconocidos: list = field(default_factory=list)  # códigos que no existen
    al_pasar: set = field(default_factory=set)        # de `opciones`: «función hepática», sin decir perfil

    def codigos(self) -> set:
        return {m.codigo for m in self.menciones}


def plano(texto: str) -> str:
    """Minúsculas y sin tildes, letra por letra: las posiciones del original se conservan."""
    return str(texto or "").lower().translate(_SIN_TILDES)


def normalizar(mensaje: str) -> str:
    """El texto sobre el que se miden los lugares. Los números de orden (A3-2026-025) no son códigos."""
    texto = re.sub(r"\ba3-\d{4}-\d+", lambda m: " " * len(m[0]), plano(mensaje))
    texto = re.sub(r"\bpre[\s-](?=quirurgic|operatori)", "pre", texto)
    return re.sub(r"(?<=\d)\s*-\s*(?=\d{3,4}\b)", ",", texto)  # «1101-1601-1701»


def _raiz(token: str) -> str:
    return token[:-1] if len(token) > 4 and token.endswith("s") else token


def _palabras(texto: str) -> list[str]:
    return [_raiz(t) for t in re.findall(r"[a-z0-9]+", plano(texto))]


def _sin_parentesis(nombre: str) -> str:
    return re.sub(r"\([^)]*\)", " ", str(nombre or ""))


def _numeral(palabras: list[str]) -> set[str]:
    """Las palabras con «prequirúrgico 2» leído como «prequirúrgico II»."""
    return {_ROMANOS[int(p)] if i and p.isdigit() and 0 < int(p) < len(_ROMANOS) else p
            for i, p in enumerate(palabras)}


_VAGAS = frozenset({"general", "generale", "salud", "control", "funcion", "basico", "completo"})
_ESPECIES = frozenset(_raiz(s) for s in catalog.SPECIES_WORDS)


def _clave(texto: str) -> frozenset:
    return frozenset(p for p in _palabras(texto) if p not in _MUDAS)


def _perfiles(palabras: list[str], perfiles: list[dict], especie: str | None) -> tuple[list[dict], set, bool]:
    """(perfiles que nombra, palabras que usó, si nombró una CATEGORÍA sin decir cuál)."""
    dichas = _numeral(palabras)
    nombra_perfil = bool(_DICE_PERFIL & dichas)
    especie = plano(especie or "")
    candidatos, categoria = [], False
    for fila in perfiles:
        nombre = [p for p in _palabras(_sin_parentesis(fila.get("name"))) if p not in _DICE_PERFIL and p != "de"]
        numero = nombre[-1] if len(nombre) > 1 and nombre[-1] in _ROMANOS else None
        familia = set(nombre[:-1] if numero else nombre)
        propias = familia - _ESPECIES - catalog.GENERIC_DESCRIPTORS
        faltan = familia - dichas
        if not familia or faltan - _ESPECIES or (not propias and not nombra_perfil):
            continue
        if faltan and especie and plano(fila.get("species")) not in ("", "ambos", especie):
            continue
        if numero and numero not in dichas:
            categoria = categoria or bool(propias)
            continue
        if not nombra_perfil and propias <= _VAGAS:
            continue  # «su estado general» no pide el Perfil General
        if not numero and not nombra_perfil:
            categoria = categoria or (len(familia) > 1 and not dichas - _RUIDO - familia)
            continue
        candidatos.append((len(propias), len(familia - faltan), "(" not in str(fila.get("name")), fila, familia | {numero}))
    if not candidatos:
        return [], set(), categoria
    mejor = max(c[:3] for c in candidatos)
    ganan = [c for c in candidatos if c[:3] == mejor]
    return [c[3] for c in ganan], ganan[0][4], False


def _tramos(texto: str, filas: list[dict]):
    """Pedazos del mensaje con su posición. Los nombres que llevan «y», «con», «/» o paréntesis
    («PT y PTT», «Coproscópico con flotación») se sacan enteros antes de partir."""
    enteros = {}
    for fila in filas:
        completo, corto = (" ".join(plano(n).split()) for n in (fila.get("name"), _sin_parentesis(fila.get("name"))))
        if completo != corto:
            enteros.setdefault(completo, fila)
        if _SEPARA.search(corto):
            enteros.setdefault(corto, fila)
    for nombre, fila in sorted(enteros.items(), key=lambda e: -len(e[0])):
        hallado = re.search(rf"(?<!\w){re.escape(nombre)}(?!\w)", texto)
        if hallado:
            yield hallado.start(), "", fila
            texto = texto[:hallado.start()] + "," * len(hallado[0]) + texto[hallado.end():]
    inicio = 0
    for corte in [*_SEPARA.finditer(texto), None]:
        fin = corte.start() if corte else len(texto)
        tramo = texto[inicio:fin]
        if tramo.strip():
            yield inicio + len(tramo) - len(tramo.lstrip()), tramo.strip(), None
        inicio = corte.end() if corte else fin


def _lugar(inicio: int, tramo: str, fila: dict) -> int:
    """Dónde está el nombre dentro del tramo: «era triglicéridos no ácido úrico» nombra dos."""
    propias = set(_palabras(fila.get("name"))) - catalog.GENERIC_DESCRIPTORS
    for palabra in re.finditer(r"[a-z0-9]+", tramo):
        if _raiz(palabra[0]) in propias:
            return inicio + palabra.start()
    return inicio


def _es_el_del_codigo(fila: dict, con_codigo: list[dict]) -> bool:
    """«T4 total canina (1503)»: el código al lado dice cuál es, aunque el nombre se parezca más a otro."""
    if len(con_codigo) != 1 or str(con_codigo[0]["code"]) == str(fila.get("code")):
        return False
    propias = set(_palabras(con_codigo[0].get("name"))) - catalog.GENERIC_DESCRIPTORS - _ESPECIES
    return bool(propias & set(_palabras(fila.get("name"))))


def _solo_la_especie(fila: dict, palabras: list[str]) -> bool:
    """«Es una paciente canina en evaluación» no pide la TSH Canina."""
    comunes = set(palabras) & set(_palabras(fila.get("name")))
    return bool(comunes) and comunes <= _ESPECIES


def leer(mensaje: str, tests: list[dict], perfiles: list[dict], especie: str | None = None) -> Lectura:
    salida, vistos = Lectura(), {}
    por_test = {str(t.get("code")): t for t in tests}
    por_perfil = {str(p.get("code")): p for p in perfiles}

    def sumar(fila: dict, es_perfil: bool, lugar: int) -> None:
        codigo = str(fila.get("code"))
        if codigo in vistos:
            vistos[codigo].otros_lugares.append(lugar)
            return
        vistos[codigo] = Mencion(codigo, fila, es_perfil, lugar)
        salida.menciones.append(vistos[codigo])

    # Los verbos («quita», «ponme», «ya no») dicen qué hacer, no qué análisis es: no son parte del nombre.
    texto = sentido_analisis.sin_verbos(normalizar(mensaje))
    por_base: dict = {}
    for fila in tests:
        por_base.setdefault(_clave(_sin_parentesis(fila.get("name"))), []).append(fila)
    for lugar, tramo, fila in _tramos(texto, [*tests, *perfiles]):
        if fila:
            sumar(fila, str(fila.get("code")) not in por_test, lugar)
            continue
        codigos = list(_CODIGO.finditer(tramo))
        resto = _CODIGO.sub(" ", tramo)
        palabras = _palabras(resto)
        for c in codigos:
            if c[0] in por_test or c[0] in por_perfil:
                sumar(por_test.get(c[0]) or por_perfil[c[0]], c[0] not in por_test, lugar + c.start())
            elif not set(palabras) - _MUDAS:
                salida.desconocidos.append(c[0])
        hallados, usadas, categoria = _perfiles(palabras, perfiles, especie)
        if len(hallados) == 1:
            sumar(hallados[0], True, _lugar(lugar, tramo, hallados[0]))
            resto = " ".join(p for p in re.findall(r"[a-z0-9]+", resto)
                             if _raiz(p) not in usadas and _raiz(p) not in _DICE_PERFIL)
        if len(hallados) > 1:
            salida.opciones.append((tramo, lugar))
            continue
        # «parcial de orina» es el nombre completo de uno solo: no es un área, no abre un menú.
        exacto = por_base.get(_clave(resto)) if _clave(resto) else None
        con_codigo = [por_test[c[0]] for c in codigos if c[0] in por_test]
        if exacto and len(exacto) == 1 and not _es_el_del_codigo(exacto[0], con_codigo):
            sumar(exacto[0], False, _lugar(lugar, tramo, exacto[0]))
            continue
        resuelto = catalog.resolve_tests(resto, tests, especie) if resto.strip() else None
        if resuelto and resuelto.status == catalog.EXACT:
            for t in resuelto.tests:
                if _es_el_del_codigo(t, con_codigo) or _solo_la_especie(t, palabras):
                    continue
                sumar(t, False, _lugar(lugar, tramo, t))
        elif not codigos and not hallados and not re.match(r"no (?:es|era|son|eran)\b", tramo) and (
                categoria or (set(palabras) - _MUDAS and set(palabras) - _MUDAS <= _AREAS) or (resuelto and set(palabras) - _MUDAS and resuelto.status == catalog.AMBIGUOUS
                                          and (resuelto.area or len(set(palabras) - _MUDAS) <= 3))):
            if re.match(r"\s*: *\w", texto[lugar + len(tramo):]) and not categoria:
                continue  # «química: alt, bun, creatinina»: es el título de lo que sigue
            salida.opciones.append((tramo, lugar))
            if categoria and not _DICE_PERFIL & set(palabras):
                salida.al_pasar.add(tramo)
    for m in salida.menciones:
        m.de_pasada = all(_DE_PASADA.match(texto, p) or texto[:p].endswith("funcion ") for p in m.lugares())
    salida.menciones.sort(key=lambda m: m.lugar)
    return salida


def _se_parece(fila: dict, palabras: list[str]) -> str | None:
    """La palabra mal escrita del mensaje que corresponde a esta fila («coproloico»), o None."""
    propias = [p for p in _palabras(_sin_parentesis(fila.get("name"))) if len(p) >= 5
               and p not in catalog.GENERIC_DESCRIPTORS and p not in catalog.STRUCTURAL_TOKENS and p not in _ESPECIES]
    for propia in propias:
        cerca = difflib.get_close_matches(propia, palabras, n=1, cutoff=0.8)
        if cerca:
            return cerca[0]
    return None


def completar(lectura: Lectura, mensaje: str, del_modelo: str, tests: list[dict], perfiles: list[dict],
              especie: str | None = None) -> Lectura:
    """Suma lo que el modelo entendió de una palabra mal escrita. Solo si el mensaje trae algo
    parecido: un análisis que el cliente no nombró nunca entra por acá (ERR-114)."""
    if not del_modelo.strip():
        return lectura
    texto, usadas = normalizar(mensaje), {p for m in lectura.menciones for p in _palabras(m.fila.get("name"))}
    palabras = [p for p in _palabras(mensaje) if len(p) >= 5 and p not in usadas]
    for m in leer(del_modelo, tests, perfiles, especie).menciones:
        palabra = None if m.codigo in lectura.codigos() or m.es_perfil else _se_parece(m.fila, palabras)
        if palabra:
            lectura.menciones.append(Mencion(m.codigo, m.fila, False, texto.find(palabra)))
            lectura.opciones = [o for o in lectura.opciones if palabra not in o[0]]
    lectura.menciones.sort(key=lambda m: m.lugar)
    return lectura
