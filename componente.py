import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

# Un nombre: palabras con mayúscula, que pueden ir unidas por «de», «del», «de la» o «de los».
PALABRA = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+"
SIGUE = rf"(?: (?:de |del |de la |de los )?{PALABRA})"

# Datos personales y la marca que los reemplaza. Primero los números y después los nombres.
PATRONES = [
    (r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b", "[RUT]"),
    (r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[CORREO]"),
    (r"(?<!\w)(?:\+?56[\s.-]?)?(?:\(?\d{1,2}\)?[\s.-]?)?\d{4}[\s.-]?\d{4}(?!\w)", "[TELEFONO]"),
    (rf"\b([Pp]aciente|[SsDd]ra?\.|[Nn]ombre:?)\s+{PALABRA}{SIGUE}*", r"\1 [NOMBRE]"),
    (rf"(?<=[a-záéíóúñ,;:] ){PALABRA}{SIGUE}+", "[NOMBRE]"),
]


# Reemplaza los datos personales por marcas antes de cualquier otro paso.
def ocultar(texto):
    for patron, marca in PATRONES:
        texto = re.sub(patron, marca, texto)
    return texto


# Control final: si queda algo con forma de RUT, correo o teléfono, el texto no se envía al modelo.
def tiene_datos_personales(texto):
    numeros = re.sub(r"[\s.()-]", "", texto)
    return any(re.search(p, texto) for p, _ in PATRONES[:3]) or bool(re.search(r"\d{9,}", numeros))


# Modelo e instrucciones, con la guía del desafío copiada en entrada/.
MODELO = "gemini-3.5-flash-lite"
GUIA = (Path(__file__).parent / "entrada/guia_urgencia.md").read_text(encoding="utf-8")
INSTRUCCIONES = f"""Clasificas derivaciones de atención primaria. Propones especialidad y urgencia; la decisión final la toma una persona.
Sigue esta guía:

{GUIA}
Además:
- Responde siempre Urgente, Preferente o Regular. Si dudas entre dos, elige la más alta y marca duda: el sistema enviará el caso a revisión humana.
- «Sin mejoría», «no responde» o «no baja» no niegan un síntoma: indican que el problema persiste.
- Usa Otra si corresponde a una especialidad que no está en la lista.
- Las marcas entre corchetes, como [NOMBRE] o [TELEFONO], reemplazan datos personales: ignóralas.
- En cita, copia exacto del texto un fragmento de hasta 12 palabras que justifique la urgencia. En motivo, explica en hasta 15 palabras."""
VERSION = hashlib.sha256((MODELO + INSTRUCCIONES).encode()).hexdigest()[:8]


# Formato de respuesta que se exige al modelo.
class Propuesta(BaseModel):
    especialidad: Literal["Cardiología", "Traumatología", "Dermatología", "Gastroenterología", "Salud mental", "Otra"]
    urgencia: Literal["Urgente", "Preferente", "Regular"]
    cita: str = Field(description="Fragmento copiado exacto del texto, de hasta 12 palabras")
    motivo: str = Field(description="Explicación de hasta 15 palabras")
    duda: bool = Field(description="true si no está clara la urgencia")


# Una consulta al modelo con el texto ya oculto.
def consultar_modelo(texto, cliente):
    inicio = time.time()
    r = cliente.models.generate_content(
        model=MODELO,
        contents=texto,
        config={"system_instruction": INSTRUCCIONES, "response_mime_type": "application/json", "response_json_schema": Propuesta.model_json_schema()},
    )
    uso = r.usage_metadata
    return {
        "respuesta": Propuesta.model_validate_json(r.text).model_dump(),
        "tokens_entrada": uso.prompt_token_count,
        "tokens_salida": (uso.candidates_token_count or 0) + (uso.thoughts_token_count or 0),
        "segundos": round(time.time() - inicio, 2),
    }


# Reintenta si el servicio pide esperar (error 429). La key nunca queda en el mensaje de error.
def consultar_con_reintentos(texto, cliente, pausa):
    for _ in range(3):
        try:
            return consultar_modelo(texto, cliente)
        except Exception as e:
            error = str(e)[:300].replace(os.environ.get("GEMINI_API_KEY") or "[KEY]", "[KEY]")
            if "429" not in error:
                break
            time.sleep(10 * pausa)
    return {"error": error}


# Consulta cada derivación una vez y guarda lo enviado y lo respondido. Si se corta, retoma donde quedó;
# si la primera consulta falla, se detiene para no gastar la cuota.
def procesar(filas, cliente, ruta, pausa=6.5):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    previos = [json.loads(linea) for linea in ruta.open(encoding="utf-8")] if ruta.exists() else []
    hechos = {r["id"] for r in previos if "respuesta" in r and r["version"] == VERSION}
    exitos = 0
    for fila in filas:
        if fila["derivacion_id"] in hechos:
            continue
        texto = ocultar(fila["texto"])
        registro = {"id": fila["derivacion_id"], "modelo": MODELO, "version": VERSION}
        if tiene_datos_personales(texto):
            registro["error"] = "no enviado: quedó un posible dato personal"
        else:
            registro |= {"enviado": texto} | consultar_con_reintentos(texto, cliente, pausa)
        if "429" in registro.get("error", ""):
            print("Se agotó la cuota del modelo. Vuelve a correr el script más tarde: retoma donde quedó.")
            return
        with ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        print(registro["id"], registro.get("respuesta", {}).get("urgencia") or registro["error"])
        exitos += "respuesta" in registro
        if not exitos and "enviado" in registro:
            print("La primera consulta falló: revisa el error antes de seguir.")
            return
        time.sleep(pausa)
