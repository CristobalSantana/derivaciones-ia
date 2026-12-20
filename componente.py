import re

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
