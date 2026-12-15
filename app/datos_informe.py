"""Paciente, propietario y número de solicitud, leídos del propio informe (pedido de A3, 11/12).

Al subir informes en tanda nadie escribe los datos de cada uno: propietario y orden quedaban con
rayita y el buscador no encontraba nada. El encabezado que imprime Anarvet es siempre el mismo:

    Especie      Canino             Solicitud            20103078
    Paciente     Kookie             Medico Veterinario   Dr. …
    Propietario  Leidy  Cifuentes   Fecha de Ingreso     09/11/2026

Sin ese encabezado (escaneado, de otro laboratorio) queda el nombre del archivo, que A3 guarda
como «número + paciente». Lo que no se puede leer queda vacío: nunca se inventa.
"""
import io
import logging
import re
from datetime import date

log = logging.getLogger(__name__)

# El rótulo de la columna derecha marca dónde termina el valor de la izquierda.
_PACIENTE = re.compile(r"^\s*paciente\b:?(.*?)(?:m[eé]dico veterinario\b.*)?$", re.IGNORECASE)
_PROPIETARIO = re.compile(r"^\s*propietario\b:?(.*?)(?:fecha de ingreso\b.*)?$", re.IGNORECASE)
_SOLICITUD = re.compile(r"\bsolicitud\b:?\s*(\d{6,12})\b", re.IGNORECASE)
_INGRESO = re.compile(r"\bfecha de ingreso\b:?\s*(\d{2})/(\d{2})/(\d{4})\b", re.IGNORECASE)
# Donde empieza la tabla termina el encabezado: más abajo «Paciente…» puede ser una observación.
_TABLA = re.compile(r"\ban[aá]lisis\b.*\bresultado\b", re.IGNORECASE)
_RENGLONES = 30
# Formato actual (A3-2026-013) y el viejo (A3-00042).
_ORDEN_A3 = re.compile(r"\bA3[-\s]?(\d{4}[-\s]\d{3,6}|\d{3,6})\b", re.IGNORECASE)


def limpiar(nombre: str | None) -> str | None:
    """El nombre como la gente lo busca: sin los espacios dobles de Anarvet («Leidy  Cifuentes»)
    ni los puntos con que rellena lo que falta («. .», «Laura .»)."""
    return " ".join(str(nombre or "").split()).strip(" .,-") or None


def _encabezado(pdf: bytes) -> list[str]:
    """Los renglones de la primera página, como se ven, hasta donde empieza la tabla."""
    try:
        from pypdf import PdfReader

        paginas = PdfReader(io.BytesIO(pdf)).pages
        texto = paginas[0].extract_text(extraction_mode="layout") if len(paginas) else ""
    except Exception as exc:  # noqa: BLE001 — un PDF raro no frena la carga: queda el nombre del archivo
        log.warning("No se pudieron leer los datos del informe: %s", exc)
        return []
    renglones = (texto or "").splitlines()
    fin = next((i for i, r in enumerate(renglones) if _TABLA.search(r)), _RENGLONES)
    return renglones[:fin]


def _nombre(patron: re.Pattern, renglones: list[str]) -> str | None:
    for renglon in renglones:
        hallado = patron.match(renglon)
        if hallado:
            # Tres espacios o más son otra columna; dos es un nombre de Anarvet.
            return limpiar(re.split(r"\s{3,}", hallado.group(1).strip())[0])
    return None


def del_pdf(pdf: bytes) -> dict:
    """Los datos del encabezado de Anarvet; todo vacío si el PDF no lo trae."""
    datos = {"paciente": None, "propietario": None, "solicitud": None, "ingreso": None}
    renglones = _encabezado(pdf)
    solicitud = next((m.group(1) for r in renglones if (m := _SOLICITUD.search(r))), None)
    if not solicitud:
        return datos  # no es un informe de Anarvet: no se adivina con otro formato
    ingreso = next((m for r in renglones if (m := _INGRESO.search(r))), None)
    try:
        dia, mes, anio = (int(n) for n in ingreso.groups()) if ingreso else (0, 0, 0)
        datos["ingreso"] = date(anio, mes, dia) if anio else None
    except ValueError:
        pass
    datos.update(solicitud=solicitud, paciente=_nombre(_PACIENTE, renglones),
                 propietario=_nombre(_PROPIETARIO, renglones))
    return datos


def del_archivo(nombre: str | None) -> dict:
    """Lo que dice el nombre del archivo: «1109272279 Kookie.pdf» → Kookie; «A3-2026-013 Luna.pdf»
    → la orden de la plataforma y Luna."""
    texto = re.sub(r"\.pdf$", "", str(nombre or ""), flags=re.IGNORECASE).replace("_", " ")
    orden = _ORDEN_A3.search(texto)
    if orden:
        texto = texto.replace(orden.group(0), " ")
    paciente = re.sub(r"^[\d\s.-]+|\s*\(\d+\)\s*$", "", texto)  # el número adelante y el « (1)» de la copia
    return {"orden": "A3-" + re.sub(r"\s", "-", orden.group(1)) if orden else None,
            "paciente": limpiar(paciente)}


def numero(orden: str | None, solicitud: str | None) -> str | None:
    """Lo que se ve y se busca como «Orden»: la de la plataforma, si el informe es de una, y el
    número de solicitud impreso en el PDF. Van los dos para encontrarlo con cualquiera."""
    return " · ".join(dict.fromkeys(n for n in (orden, solicitud) if n)) or None
