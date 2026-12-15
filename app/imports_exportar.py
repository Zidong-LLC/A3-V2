"""Plantillas y exportaciones de las cargas masivas (cierre v1).

Los encabezados son los mismos que reconoce la carga: se exporta la lista, se corrige en Excel
(borrando las columnas que no se usan, menos la llave) y se vuelve a cargar.

La lista actual sale en Excel y no en CSV: al abrir un CSV, Excel convierte en fecha los códigos
como «2434-1» (hay 61) y, al guardarlo, el código se pierde y la carga no lo encuentra. En el
.xlsx la llave y los demás datos van como texto, y así quedan aunque se editen.
"""
import csv
import io

from app.services import db, maestros_db
from app.text import celda_csv

_PLANTILLAS = {
    "portafolio": (["codigo", "nombre", "precio", "tipo", "categoria", "especie", "muestra", "incluye"],
                   ["9999", "Análisis de ejemplo", "45000", "analisis", "Hematología", "ambos", "Sangre EDTA", ""]),
    "clientes": (["nombre", "nit", "telefono", "direccion", "municipio", "correo", "motorizado"],
                 ["Veterinaria Ejemplo", "900123456-1", "3001234567", "Cl 1 # 2-3", "Soacha",
                  "facturas@ejemplo.co", "Javier"]),
    "motorizados": (["id", "nombre", "telefono"], ["", "Nombre Apellido", "3001234567"]),
}


def _a_texto(encabezados: list[str], filas: list[list]) -> str:
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(encabezados)
    escritor.writerows([["" if v is None else celda_csv(v) for v in fila] for fila in filas])
    return salida.getvalue()


def plantilla(tipo: str) -> str:
    encabezados, ejemplo = _PLANTILLAS[tipo]
    return _a_texto(encabezados, [ejemplo])


def _si_no(valor) -> str:
    return "" if valor is None else "si" if valor else "no"  # sin dato es vacío, no «no»


def lista_actual(tipo: str) -> tuple[list[str], list[list]]:
    """Encabezados y filas de la lista tal como está hoy en la plataforma."""
    if tipo == "motorizados":
        couriers = sorted(db.list_couriers(), key=lambda c: (c.get("numero") or 10**6, c.get("name") or ""))
        return (["id", "nombre", "telefono", "activo"],
                [[c.get("numero"), c.get("name"), c.get("phone"), _si_no(c.get("is_active"))] for c in couriers])
    if tipo == "portafolio":
        filas = [[t.get("code"), t.get("name"), t.get("price"), "analisis", t.get("category"), t.get("species"),
                  t.get("sample"), ""] for t in db.list_catalog_tests(limit=5000)]
        filas += [[p.get("code"), p.get("name"), p.get("price"), "perfil", p.get("category"), p.get("species"),
                   "", p.get("description")] for p in db.list_catalog_profiles(limit=5000)]
        return ["codigo", "nombre", "precio", "tipo", "categoria", "especie", "muestra", "incluye"], filas
    nombres = {c["id"]: c.get("name") for c in db.list_couriers()}
    asignados = maestros_db.asignaciones()
    filas = [[c.get("clinic_name"), c.get("tax_id"), c.get("phone"), c.get("address"), c.get("zone"), c.get("city"),
              c.get("email"), _si_no(c.get("electronic_invoice")), nombres.get(asignados.get(c["id"]), ""),
              _si_no(c.get("is_active"))] for c in db.list_clients_basic()]
    return ["nombre", "nit", "telefono", "direccion", "zona", "municipio", "correo", "factura electronica",
            "motorizado", "activo"], filas


def exportar(tipo: str) -> str:
    """La lista actual en CSV (`?formato=csv`)."""
    return _a_texto(*lista_actual(tipo))


def exportar_xlsx(tipo: str) -> bytes:
    """La lista actual en Excel, lista para corregir y volver a subir."""
    from app.imports_ejemplo import libro_de_datos

    encabezados, filas = lista_actual(tipo)
    return libro_de_datos(tipo, encabezados, filas, f"lista actual, {len(filas)} filas")
