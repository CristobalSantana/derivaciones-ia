import csv
import json
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types

from componente import ocultar, procesar, tiene_datos_personales

with open(Path(__file__).parent / "datos/06_derivaciones/derivaciones.csv", encoding="utf-8", newline="") as f:
    FILAS = list(csv.DictReader(f))
TEXTOS = [f["texto"] for f in FILAS]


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


# Reemplaza a Gemini en las pruebas: valida la configuración y guarda lo que recibe.
class ClienteFalso:
    def __init__(self, falla=False):
        self.models, self.falla, self.enviados = self, falla, []

    def generate_content(self, model, contents, config):
        types.GenerateContentConfig(**config)
        if self.falla:
            raise ConnectionError("sin respuesta")
        self.enviados.append(contents)
        texto = '{"especialidad": "Otra", "urgencia": "Regular", "cita": "x", "motivo": "y", "duda": false}'
        uso = SimpleNamespace(prompt_token_count=1, candidates_token_count=1, thoughts_token_count=None)
        return SimpleNamespace(text=texto, usage_metadata=uso)


# CA2: al modelo solo llegan textos ocultos, y una segunda corrida no repite consultas.
def test_ca2_lo_enviado_al_modelo(tmp_path):
    cliente = ClienteFalso()
    procesar(FILAS, cliente, tmp_path / "modelo.jsonl", pausa=0)
    procesar(FILAS, cliente, tmp_path / "modelo.jsonl", pausa=0)
    assert cliente.enviados == [ocultar(t) for t in TEXTOS]
    assert not any(tiene_datos_personales(t) for t in cliente.enviados)


# Si el modelo no responde desde la primera consulta, queda el error registrado y se detiene.
def test_modelo_sin_respuesta(tmp_path):
    procesar(FILAS[:3], ClienteFalso(falla=True), tmp_path / "modelo.jsonl", pausa=0)
    registros = (tmp_path / "modelo.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(registros) == 1
    registro = json.loads(registros[0])
    assert registro["error"] == "sin respuesta" and "respuesta" not in registro


# El archivo publicado en entrada/ está al día con ocultar, y ocultar dos veces no cambia nada.
def test_entrada_oculta_al_dia():
    with open(Path(__file__).parent / "entrada/derivaciones_ocultas.csv", encoding="utf-8", newline="") as f:
        publicados = [r["texto"] for r in csv.DictReader(f)]
    assert publicados == [ocultar(t) for t in TEXTOS]
    assert [ocultar(t) for t in publicados] == publicados
