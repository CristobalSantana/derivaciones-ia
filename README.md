# Derivaciones: clasificar y priorizar con IA

Problema 6 del desafío técnico de Talento UC CHRISTUS. Datos 100 % ficticios.

## Cómo ejecutar
1. Descomprime el paquete del desafío en `datos/` (queda `datos/06_derivaciones/`).
2. `python -m pip install -r requirements.txt`
3. `python -m pytest test_componente.py`
4. Abre `01_analisis_datos.ipynb`.

## Consultar el modelo
1. Crea un archivo `.env` con la línea `GEMINI_API_KEY=tu_clave`. No se sube al repositorio.
2. `python correr_modelo.py datos/06_derivaciones/derivaciones.csv`

Guarda en `resultados/modelo.jsonl` el texto enviado, ya sin datos personales, y la respuesta del modelo. Si se corta, se vuelve a correr y retoma donde quedó.
