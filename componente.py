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
    (rf"(?:^|(?<=[.!?] )){PALABRA}{SIGUE}+", "[NOMBRE]"),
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


# Reintenta si el servicio pide esperar (429) o está saturado (503). La key nunca queda en el mensaje de error.
def consultar_con_reintentos(texto, cliente, pausa):
    for _ in range(3):
        try:
            return consultar_modelo(texto, cliente)
        except Exception as e:
            error = str(e)[:300].replace(os.environ.get("GEMINI_API_KEY") or "[KEY]", "[KEY]")
            if not re.search("429|503", error):
                break
            time.sleep(10 * pausa)
    return {"error": error}


# Consulta cada derivación una vez y guarda lo enviado y lo respondido. Si se corta, retoma donde quedó;
# si la primera consulta falla, se detiene para no gastar la cuota.
def procesar(filas, cliente, ruta, pausa=6.5):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    previos = [json.loads(linea) for linea in ruta.open(encoding="utf-8") if linea.strip()] if ruta.exists() else []
    hechos = {r["id"] for r in previos if "respuesta" in r and r["version"] == VERSION}
    exitos = 0
    for fila in filas:
        if fila["derivacion_id"] in hechos:
            continue
        texto = ocultar(fila["texto"])
        registro = {"id": fila["derivacion_id"], "modelo": MODELO, "version": VERSION}
        if not texto.strip():
            registro["error"] = "no enviado: texto vacío"
        elif tiene_datos_personales(texto):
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


# Una mención cuenta si nada la niega («sin», «no», «ni», «niega», «descarta») antes de ella, en su mismo tramo de frase.
def afirmado(patron, texto):
    for m in re.finditer(patron, texto, re.I):
        tramo = re.split(r"[.;,:]|\b(?:y|con|pero|aunque)\b", texto[:m.start()], flags=re.I)[-1]
        if "no se descarta" in tramo.lower() or not re.search(r"\b(?:sin|no|ni|niega|descarta)\b", tramo, re.I):
            return m.group(0)
    return None


# Regla simple de palabras clave, solo con términos de la guía: es la línea base y el respaldo si el modelo no responde.
REGLA = [
    ("Urgente", r"dolor de pecho|desmay\w*|sangrado digestivo|p[eé]rdida de fuerza|esf[ií]nter\w*|fractura expuesta|suicid\w*|ampollas"),
    ("Preferente", r"persistente|no mejora|lunar|baja de peso|tragar|hipertensi[oó]n"),
]
ESPECIALIDADES = {
    "Cardiología": r"pecho|tor[aá]cic\w*|palpitaci\w*|desmay\w*|presi[oó]n|hipertensi\w*|card[ií]\w*|soplo|infarto|arritmia",
    "Traumatología": r"fractura|esguince|rodilla|hombro|tobillo|lumbar|columna|espalda|cadera|tend[oó]n|menisco|ligamento|hueso",
    "Dermatología": r"piel|lunar|erupci[oó]n|ampolla\w*|psoriasis|acn[eé]|verruga\w*|dermat\w*|mancha\w*|picaz[oó]n",
    "Gastroenterología": r"abdom\w*|est[oó]mago|v[oó]mit\w*|deposicion\w*|reflujo|diarrea|colon\w*|h[ií]gado|tragar|gastr\w*",
    "Salud mental": r"[aá]nimo|ansiedad|depresi\w*|suicid\w*|sueño|estr[eé]s|angustia|psiqui\w*|psic[oó]l\w*",
}


def regla_simple(texto):
    urgencia, cita = "Regular", None
    for nivel, patron in REGLA:
        if cita := afirmado(patron, texto):
            urgencia = nivel
            break
    destino = re.search(r"derivar a ([^.;,]+)", texto, re.I)
    conteo = {e: len(re.findall(p, texto, re.I)) for e, p in ESPECIALIDADES.items()}
    mejor = max(conteo, key=conteo.get)
    if destino:
        especialidad = next((e for e in ESPECIALIDADES if e.lower() in destino.group(1).lower()), "Otra")
    else:
        especialidad = mejor if conteo[mejor] and list(conteo.values()).count(conteo[mejor]) == 1 else "Otra"
    datos = [cita, destino and destino.group(0)] + [m.group(0) for p in ESPECIALIDADES.values() if (m := re.search(p, texto, re.I))]
    cita = next((d for d in datos if d), " ".join(texto.split()[:8]))
    return {"especialidad": especialidad, "urgencia": urgencia, "cita": cita, "motivo": "Regla de palabras clave:", "duda": False}


# Red de seguridad: signos de alarma de la guía y sus sinónimos comunes, sin negar. Solo puede subir la precaución.
ALARMAS = (
    r"dolor (?:de pecho|tor[aá]cico)|opresi[oó]n (?:en el|del) pecho|desmay\w*|s[ií]ncope|p[eé]rdida de (?:la )?conciencia"
    r"|sangr\w*|hematemesis|melena|rectorragia|(?:deposicion\w*|heces) negras|p[eé]rdida de fuerza|esf[ií]nter\w*"
    r"|controlar la orina|incontinencia|fractura expuesta|hueso expuesto|suicid\w*|quitarse la vida|matarse"
    r"|hacerse daño|autolesi\w*|ampollas?|erupci[oó]n extensa"
)


def red_de_seguridad(texto):
    return afirmado(ALARMAS, texto)


# Devuelve la cita tal como aparece en el texto (sin importar mayúsculas), o None si no está.
def cita_literal(cita, texto):
    cita = " ".join(cita.strip(" .«»\"'").split()[:12])
    i = texto.lower().find(cita.lower()) if cita else -1
    return texto[i:i + len(cita)] if i >= 0 else None


# Arma la explicación con prefijo, motivo y la cita entre «», en 30 palabras o menos.
def explicar(prefijo, motivo, cita):
    cupo = 30 - len(prefijo.split()) - len(cita.split())
    return " ".join(filter(None, [prefijo, " ".join(motivo.split()[:max(cupo, 0)]), f"«{cita}»"]))


# Propuesta final: la del modelo, o la regla simple si no respondió, revisada por la red de seguridad.
def decidir(texto, registro):
    if not texto.strip():
        return {"especialidad": "Otra", "urgencia": "Revisión humana", "explicacion": "Revisión: la derivación no trae texto.", "confianza": "baja", "fuente": "sin texto", "propuesta": None}
    respaldo = "respuesta" not in registro
    p = regla_simple(texto) if respaldo else registro["respuesta"]
    alarma = red_de_seguridad(texto)
    cita, motivo = cita_literal(p["cita"], texto), p["motivo"]
    if p["urgencia"] == "Urgente":
        urgencia, confianza, prefijo = "Urgente", "alta" if alarma else "media", ""
    elif alarma:
        urgencia, confianza, prefijo = "Revisión humana", "baja", f"Revisión: se propuso {p['urgencia']}, pero hay señal de alarma:"
        cita, motivo = alarma, ""
    elif p["duda"] or not cita or respaldo:
        urgencia, confianza, prefijo = "Revisión humana", "baja", "Revisión: la propuesta no es segura."
    else:
        urgencia, confianza, prefijo = p["urgencia"], "alta", ""
    if respaldo:
        prefijo, confianza = f"Respaldo, sin respuesta del modelo. {prefijo}".strip(), "baja"
    cita = cita or regla_simple(texto)["cita"]
    fuente = "respaldo" if respaldo else "modelo"
    return {"especialidad": p["especialidad"], "urgencia": urgencia, "explicacion": explicar(prefijo, motivo, cita), "confianza": confianza, "fuente": fuente, "propuesta": p["urgencia"]}
