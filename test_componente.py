import csv
import re
from collections import Counter
from pathlib import Path

import pytest

from componente import ocultar, tiene_datos_personales

with open(Path(__file__).parent / "datos/06_derivaciones/derivaciones.csv", encoding="utf-8", newline="") as f:
    TEXTOS = [r["texto"] for r in csv.DictReader(f)]


# CA2: en el paquete se ocultan 5 teléfonos, 3 correos, 2 RUT y 2 nombres, sin tocar los otros 110 textos.
def test_ca2_paquete():
    ocultos = [ocultar(t) for t in TEXTOS]
    marcas = Counter(re.findall(r"\[[A-Z]+\]", " ".join(ocultos)))
    assert marcas == {"[TELEFONO]": 5, "[CORREO]": 3, "[RUT]": 2, "[NOMBRE]": 2}
    assert sum(o != t for o, t in zip(ocultos, TEXTOS)) == 10
    assert not any(tiene_datos_personales(o) for o in ocultos)


# Formatos que no aparecen en el paquete: el dato no debe quedar en el texto.
@pytest.mark.parametrize("texto, dato", [
    ("Contacto: 9 8765 4321.", "8765"),
    ("Fono (2) 2345 6789.", "2345"),
    ("RUT 12.345.678-k.", "345"),
    ("rut 9876543-2", "9876543"),
    ("Escribir a ana.perez@mail.com.", "ana.perez"),
    ("Sra. Rosa Pérez consulta por dolor.", "Rosa"),
    ("Paciente Juan, sin antecedentes.", "Juan"),
    ("Viene con su hija Ana María Soto.", "Soto"),
    ("Llamar a su hijo Juan del Río.", "Juan"),
    ("Paciente María de la Luz Pérez, 70 años.", "Luz"),
])
def test_otros_formatos(texto, dato):
    assert dato not in ocultar(texto)


# Los números clínicos no se tocan.
def test_no_toca_datos_clinicos():
    texto = "Presión 170/100, baja de 4 kg en 2 meses, hemoglobina 8,5 a los 50 años, control el 16-12-2026."
    assert ocultar(texto) == texto
    assert not tiene_datos_personales(texto)
