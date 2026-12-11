"""Cobertura abierta (decisión 020): ningún cliente queda afuera de la pantalla de Cobertura.

A3 (11/12): «si lo tienen como cliente, sea cual sea la dirección, está bajo su jurisdicción»;
la plataforma no puede negar, rechazar ni esconder a un cliente por dónde está. Hasta hoy la
pantalla solo contaba a quien caía en una localidad de Bogotá o en un municipio cargado: 493 de
887 clientes no aparecían. Este módulo reparte a los que la cascada de zonas no ubicó:

- Ciudad que no es Bogotá (Pitalito, otro país): un lugar nuevo, con su fila. Cuando A3 le elige
  motorizado se crea solo como municipio y los pedidos siguientes de ahí salen solos.
- Bogotá con dirección de nomenclatura y sin barrio: localidad APROXIMADA por los clientes
  vecinos ya ubicados. Solo se muestra; nunca asigna motorizado (el primero lo elige A3).
- El resto: «Sin zona reconocida», con enlace a sus fichas para completarlas.

Lógica pura, sin I/O: no escribe en las fichas de los clientes.
"""
import re
from collections import Counter

from app import municipios
from app.territory import normalize_key, search_neighborhoods

VECINOS = 5
# Medido el 11/12 dejando afuera a cada uno de los 320 clientes ubicados con dirección legible:
# con 4 de 5 vecinos de acuerdo se aproxima al 47 % y acierta la localidad 83 % (la zona 86 %);
# con 3 de 5 se aproxima al 76 % pero acierta solo 68 %. Se prefiere acertar a cubrir.
CONFIANZA_MINIMA = 0.8
DISTANCIA_MAXIMA = 10    # en cuadras de la grilla: más lejos, los vecinos no dicen nada
SIN_CIUDAD = {"", "no_aplica", "n_a", "na", "ninguna", "sin_ciudad", "colombia", "cundinamarca"}

_CALLE = r"(?:avenida calle|av calle|ac|calle|clle|cll|cl|diagonal|diag|dg)"
_CARRERA = r"(?:avenida carrera|av carrera|ak|kra|kr|cra|carrera|cr|transversal|transv|trans|tv|tr)"
_NUM = r"(\d{1,3})\s?([a-h])?(?:\s?bis)?\s?([a-h](?![a-z]))?"
_DIRECCION = re.compile(rf"^\s*(?:av\s)?({_CALLE}|{_CARRERA})\s?{_NUM}\s?(sur|este)?\s+{_NUM}")


def es_bogota(ciudad: str | None) -> bool:
    """Bogotá o ciudad vacía: ahí sirve la grilla de calles y carreras."""
    clave = normalize_key(ciudad)
    return clave in SIN_CIUDAD or "bogota" in clave


def _valor(numero: str, letra1: str | None, letra2: str | None) -> float:
    valor = float(numero)
    for letra in (letra1, letra2):
        if letra:
            valor += (ord(letra) - 96) * 0.1
    return valor


def punto(direccion: str | None) -> tuple[float, float] | None:
    """(carrera, calle) de una dirección de nomenclatura de Bogotá; sur y este en negativo.
    «Cra 72C # 23-13 sur» → (72.3, -23.0). None si no se puede leer."""
    texto = normalize_key(direccion).replace("_", " ")
    texto = re.sub(r"\bno\b|\bn\b", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    encontrado = _DIRECCION.match(texto)
    if not encontrado:
        return None
    via, n1, a1, b1, _sentido, n2, a2, b2 = encontrado.groups()
    primero, segundo = _valor(n1, a1, b1), _valor(n2, a2, b2)
    es_calle = re.fullmatch(_CALLE, via) is not None
    x, y = (segundo, primero) if es_calle else (primero, segundo)
    if re.search(r"\bsur\b|\dsur\b", texto):
        y = -y
    if re.search(r"\beste\b|\deste\b", texto):
        x = -x
    return (x, y)


def localidad_aproximada(p: tuple[float, float], conocidos: list[tuple[tuple[float, float], str]],
                         k: int = VECINOS) -> tuple[str | None, float]:
    """La localidad que más se repite entre los k clientes ubicados más cercanos y qué parte
    de ellos la comparte. En empate gana la del vecino más cercano."""
    cercanos = sorted(((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2, codigo) for q, codigo in conocidos)[:k]
    if not cercanos or cercanos[0][0] ** 0.5 > DISTANCIA_MAXIMA:
        return None, 0.0
    codigo, votos = Counter(codigo for _, codigo in cercanos).most_common(1)[0]
    return codigo, votos / len(cercanos)


def nombre_lugar(ciudad: str | None) -> str:
    """Cómo se llama el lugar nuevo en la pantalla: lo escrito antes de la primera coma."""
    nombre = re.sub(r"\s+", " ", str(ciudad or "").split(",")[0]).strip()
    return nombre.title() if nombre.islower() or nombre.isupper() else nombre


def _parece_barrio(nombre: str) -> str | None:
    """«Américas» o «Tintal» escritos en «ciudad» son barrios de Bogotá, no lugares nuevos: la
    pantalla lo sugiere para que A3 corrija la ficha en vez de crear un municipio."""
    parecidos = search_neighborhoods(nombre, limit=1)
    return f"{parecidos[0]['neighborhood_name']} ({parecidos[0]['locality_name']})" if parecidos else None


def repartir(sin_ubicar: list[dict], ubicados: list[tuple[dict, str]]) -> dict:
    """Reparte los clientes que la cascada de zonas no ubicó.

    `ubicados`: (cliente, código de localidad) de los que sí están en Bogotá, para los vecinos.
    Devuelve {"aproximados": {localidad: [clientes]}, "nuevos": {código: {"name", "clientes"}},
    "sin_zona": [clientes]}."""
    conocidos = [(p, codigo) for cliente, codigo in ubicados if (p := punto(cliente.get("address")))]
    aproximados: dict[str, list[dict]] = {}
    nuevos: dict[str, dict] = {}
    sin_zona: list[dict] = []
    for cliente in sin_ubicar:
        ciudad = cliente.get("city")
        if not es_bogota(ciudad):
            nombre = nombre_lugar(ciudad)
            lugar = nuevos.setdefault(municipios.codigo(nombre),
                                      {"name": nombre, "clientes": [], "parece_barrio": _parece_barrio(nombre)})
            lugar["clientes"].append(cliente)
            continue
        p = punto(cliente.get("address"))
        codigo, confianza = localidad_aproximada(p, conocidos) if p else (None, 0.0)
        if codigo and confianza >= CONFIANZA_MINIMA:
            aproximados.setdefault(codigo, []).append(cliente)
        else:
            sin_zona.append(cliente)
    return {"aproximados": aproximados, "nuevos": nuevos, "sin_zona": sin_zona}
