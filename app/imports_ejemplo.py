"""Ejemplos en Excel de las cargas masivas (pedido del usuario, 2026-10-29).

Las plantillas CSV traen una sola fila y no muestran cómo se ve un archivo real. Acá va un
.xlsx por tipo con 20 filas verosímiles, encabezado con los colores de A3, anchos de columna
y una segunda hoja «Cómo usar», con los mismos encabezados que las plantillas: el ejemplo se
puede subir tal cual para ver el plan. Los datos son inventados. `libro_de_datos` arma también
la lista actual que se descarga para corregir (`app/imports_exportar.py`).
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

_VINO = "7A0D20"
_ZEBRA = "FBF3F4"

_MOTORIZADOS_A3 = ("Alexander", "Cesar", "Diego", "Gerardo", "Javier", "Jeeferson", "Luis", "Marlon")
_LOCALIDADES = ("Kennedy", "Suba", "Engativá", "Usaquén", "Chapinero", "Fontibón", "Bosa",
                "Teusaquillo", "Puente Aranda", "Ciudad Bolívar", "Soacha", "Chía", "Cajicá",
                "Mosquera", "Funza", "Rafael Uribe Uribe", "Tunjuelito", "Barrios Unidos", "Usme", "La Calera")
_NOMBRES = ("Veterinaria Los Alpes", "Clínica Veterinaria Patitas Felices", "Centro Veterinario San Martín",
            "Veterinaria El Bosque", "Clínica Animal Care Suba", "Veterinaria Huellitas del Norte",
            "Hospital Veterinario La Sabana", "Veterinaria Zoovet Kennedy", "Clínica Veterinaria Canes y Gatos",
            "Veterinaria Mi Mascota Fontibón", "Dra. Laura Gómez — Consultorio", "Veterinaria Amigos Fieles",
            "Clínica Veterinaria Santa Bárbara", "Veterinaria Pet Center Bosa", "Centro Médico Veterinario Vida",
            "Veterinaria Los Pinos", "Clínica Veterinaria Dog House", "Veterinaria Animalia Chía",
            "Dr. Andrés Rojas — Consultorio", "Veterinaria Colitas Alegres")
_CALLES = ("Cl 45 Sur # 78-12", "Cra 91 # 139-20", "Cl 80 # 70-15", "Cra 7 # 116-35", "Cl 63 # 11-40",
           "Cra 100 # 23-18", "Cl 59 Sur # 80-25", "Cra 24 # 39-16", "Cl 13 # 50-22", "Cra 18 Bis # 60 Sur-14",
           "Cl 3 # 10-45", "Cra 9 # 12-30", "Cl 125 # 19-60", "Cra 80 # 65 Sur-10", "Cl 72 # 20-33",
           "Cra 50 # 22-17", "Cl 134 # 55-28", "Cra 11 # 15-70", "Cl 100 # 8-25", "Cra 68 # 35-40")

# Código, nombre, precio, tipo, categoría, especie, muestra (análisis) y qué incluye (perfiles).
_PORTAFOLIO = [
    ("9901", "Ácido Fólico", 48000, "analisis", "Química", "ambos", "Tubo Rojo o Amarillo"),
    ("9902", "Vitamina B12", 52000, "analisis", "Química", "ambos", "Tubo Rojo o Amarillo"),
    ("9903", "Lipasa Pancreática Felina (fPL)", 95000, "analisis", "Inmunológico", "felino", "Tubo Rojo o Amarillo"),
    ("9904", "Lipasa Pancreática Canina (cPL)", 95000, "analisis", "Inmunológico", "canino", "Tubo Rojo o Amarillo"),
    ("9905", "Fructosamina", 38000, "analisis", "Química", "ambos", "Tubo Rojo o Amarillo"),
    ("9906", "Ácidos Biliares Pre y Post", 70000, "analisis", "Química", "ambos", "Tubo Rojo o Amarillo"),
    ("9907", "Cortisol Basal", 45000, "analisis", "Hormonas", "ambos", "Tubo Rojo o Amarillo"),
    ("9908", "Progesterona", 48000, "analisis", "Hormonas", "canino", "Tubo Rojo o Amarillo"),
    ("9909", "Urocultivo con Antibiograma", 42000, "analisis", "Microbiología", "ambos", "Orina estéril"),
    ("9910", "Cultivo de Piel y Antibiograma", 42000, "analisis", "Microbiología", "ambos", "Hisopo estéril"),
    ("9911", "Citología de Oído", 20000, "analisis", "Citología", "ambos", "2 láminas"),
    ("9912", "Citología de Masa", 35000, "analisis", "Citología", "ambos", "2 láminas"),
    ("9913", "Giardia (Antígeno)", 38000, "analisis", "Inmunológico", "ambos", "Materia Fecal"),
    ("9914", "Parvovirus (Antígeno)", 38000, "analisis", "Inmunológico", "canino", "Materia Fecal"),
    ("9915", "Fibrinógeno", 18000, "analisis", "Coagulación", "ambos", "Tubo Tapa Azul con 3/4 de sangre"),
    ("9916", "Relación Proteína/Creatinina en Orina", 30000, "analisis", "Uroanálisis", "ambos", "Orina"),
    ("9917", "Perfil Geriátrico Canino", 120000, "perfil", "Perfiles", "canino", "", "Cuadro Hemático, ALT, Creatinina, T4 Total"),
    ("9918", "Perfil Geriátrico Felino", 125000, "perfil", "Perfiles", "felino", "", "Cuadro Hemático, ALT, Creatinina, T4 Total"),
    ("9919", "Perfil Hepático Completo", 85000, "perfil", "Perfiles", "ambos", "", "ALT, AST, Fosfatasa Alcalina, Albúmina"),
    ("9920", "Perfil Tiroideo Felino", 90000, "perfil", "Perfiles", "felino", "", "T4 Total, TSH"),
]

_MOTORIZADOS = ("Camilo Andrés Torres", "Juan Pablo Ríos", "Oscar Mauricio Pérez", "Wilson Castañeda",
                "Édgar Mora", "Fabián Suárez", "Jhon Freddy Molina", "Néstor Guzmán", "Yeison Pardo",
                "Carlos Alberto Niño", "Hernán Darío Ortiz", "Miguel Ángel Cruz", "Sebastián Lozano",
                "Andrés Felipe Vargas", "Jorge Luis Peña", "Cristian Camilo Díaz", "Brayan Rodríguez",
                "Daniel Esteban Ruiz", "Julián Cárdenas", "Mauricio Hernández")


def _nit(i: int) -> str:
    base = 901_200_000 + i * 7_919
    digito = (base * 3) % 10
    return f"{base}-{digito}"


def _telefono(i: int) -> str:
    return f"31{i % 10}{(5_200_000 + i * 48_611) % 10_000_000:07d}"


def _correo(nombre: str, i: int) -> str:
    palabra = [p for p in nombre.lower().replace("—", " ").split() if p not in ("veterinaria", "clínica", "centro", "dra.", "dr.", "consultorio", "hospital")]
    return f"facturacion{i}@{(palabra[0] if palabra else 'clinica').replace('.', '')}.co"


_MUNICIPIOS = {"Soacha", "Chía", "Cajicá", "Mosquera", "Funza", "La Calera"}


def _clientes() -> list[list]:
    filas = []
    for i, nombre in enumerate(_NOMBRES, start=1):
        lugar = _LOCALIDADES[i - 1]
        zona, municipio = ("", lugar) if lugar in _MUNICIPIOS else (lugar, "Bogotá")
        filas.append([nombre, _nit(i), _telefono(i), _CALLES[i - 1], zona, municipio,
                      _correo(nombre, i), "si" if i % 3 else "no", _MOTORIZADOS_A3[i % len(_MOTORIZADOS_A3)], "si"])
    return filas


EJEMPLOS = {
    "clientes": (["nombre", "nit", "telefono", "direccion", "zona", "municipio", "correo", "factura electronica",
                  "motorizado", "activo"], _clientes),
    "portafolio": (["codigo", "nombre", "precio", "tipo", "categoria", "especie", "muestra", "incluye"],
                   lambda: [(list(f) + [""])[:8] for f in _PORTAFOLIO]),
    "motorizados": (["id", "nombre", "telefono", "activo"],
                    lambda: [["", n, _telefono(i + 40), "si"] for i, n in enumerate(_MOTORIZADOS)]),
}

_COMO_USAR = {
    "clientes": ("La llave es el NIT: identifica al cliente y no se cambia por carga. Todo lo demás se puede cambiar, "
                 "también el nombre. Sedes con el mismo NIT: se reconocen por su nombre o su teléfono. Un NIT que no está "
                 "se crea como cliente nuevo. Zona = localidad de Bogotá; municipio para los de afuera. Factura "
                 "electrónica y activo: si/no. El motorizado va con su nombre tal como está en la plataforma."),
    "portafolio": ("La llave es el CÓDIGO: identifica el análisis o el perfil y no se cambia por carga. Todo lo demás se "
                   "puede cambiar: nombre, precio, categoría, especie, muestra (análisis) y qué incluye (perfiles). Un "
                   "código que no está se crea: necesita nombre, precio y categoría. Tipo: analisis o perfil. Especie: "
                   "canino, felino o ambos."),
    "motorizados": ("La llave es el ID (1, 2, 3…): identifica al motorizado y no se cambia por carga. Con el ID puedes "
                    "cambiar el nombre, el teléfono y si está activo (si/no). Para agregar uno nuevo, deja el ID vacío."),
}
_PASOS = ("1. Cambia lo que necesites. Puedes borrar las filas y las columnas que no uses, menos la llave.",
          "2. En la plataforma: Herramientas → Cargas por archivo → elige el archivo → «Ver qué va a pasar».",
          "3. Revisa el antes y el después de cada cambio y recién ahí «Aplicar estos cambios».",
          "Una celda vacía no borra nada: deja el dato como está.",
          "Acepta también CSV con coma o punto y coma; las columnas se reconocen por su nombre y en cualquier orden.",
          "Una lista SIN encabezado (el código y al lado el precio desde la primera fila) también se reconoce; "
          "y si el código viene pegado al nombre («1101 - Cuadro Hemático»), se separa solo.")


def _estilizar(hoja, encabezados: list[str]) -> None:
    """Encabezado con los colores de A3, filas alternadas, precios con formato, anchos,
    encabezado fijo y filtro. Lo comparten el ejemplo y la plantilla."""
    cabecera = Font(bold=True, color="FFFFFF")
    relleno = PatternFill("solid", fgColor=_VINO)
    for celda in hoja[1]:
        celda.font, celda.fill = cabecera, relleno
        celda.alignment = Alignment(horizontal="center", vertical="center")
    zebra = PatternFill("solid", fgColor=_ZEBRA)
    for numero, fila in enumerate(hoja.iter_rows(min_row=2), start=2):
        for celda in fila:
            if numero % 2 == 0:
                celda.fill = zebra
            if encabezados[celda.column - 1] == "precio":
                celda.number_format = '"$"#,##0'
    for indice, nombre in enumerate(encabezados, start=1):
        ancho = max(len(str(c.value or "")) for c in hoja[get_column_letter(indice)])
        hoja.column_dimensions[get_column_letter(indice)].width = min(max(ancho + 3, 12), 46)
    # Todo como texto menos el precio: sin esto Excel convierte el código «2434-1» en una fecha,
    # también el que se escribe en una fila nueva (por eso el formato va en la columna entera).
    for indice, nombre in enumerate(encabezados, start=1):
        if nombre == "precio":
            continue
        hoja.column_dimensions[get_column_letter(indice)].number_format = "@"
        for celda in hoja[get_column_letter(indice)][1:]:
            celda.number_format = "@"
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions


def _hoja_como_usar(libro, tipo: str, titulo: str) -> None:
    ayuda = libro.create_sheet("Cómo usar")
    ayuda.column_dimensions["A"].width = 110
    celda = ayuda.cell(row=1, column=1, value=f"Carga masiva · {tipo} · {titulo}")
    celda.font = Font(bold=True, size=13, color=_VINO)
    ayuda.cell(row=3, column=1, value=_COMO_USAR[tipo]).alignment = Alignment(wrap_text=True, vertical="top")
    ayuda.row_dimensions[3].height = 60
    for n, paso in enumerate(_PASOS, start=5):
        ayuda.cell(row=n, column=1, value=paso).alignment = Alignment(wrap_text=True)


def libro_de_datos(tipo: str, encabezados: list[str], filas: list[list], titulo: str) -> bytes:
    """Hoja de datos (la que lee la carga) + hoja «Cómo usar»."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = tipo.capitalize()
    hoja.append(encabezados)
    precio = encabezados.index("precio") if "precio" in encabezados else None
    for fila in filas:
        hoja.append(["" if v is None else v if i == precio else str(v) for i, v in enumerate(fila)])
        for celda in hoja[hoja.max_row]:
            if celda.data_type == "f":  # un nombre que empieza con «=» es texto, no una fórmula
                celda.data_type = "s"
    _estilizar(hoja, encabezados)
    _hoja_como_usar(libro, tipo, titulo)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def ejemplo_xlsx(tipo: str) -> bytes:
    encabezados, filas = EJEMPLOS[tipo]
    return libro_de_datos(tipo, encabezados, filas(), f"ejemplo con {len(filas())} filas")
