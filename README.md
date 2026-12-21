# Derivaciones: clasificar y priorizar con IA

Problema 6 del desafío técnico de Talento UC CHRISTUS. Datos 100 % ficticios.

## Cómo ejecutar
1. Descomprime el paquete del desafío en `datos/` (queda `datos/06_derivaciones/`). No se sube al repositorio.
2. `python -m pip install -r requirements.txt`
3. `python -m pytest test_componente.py`
4. Abre `01_analisis_datos.ipynb` (análisis de los datos) y `02_evaluacion.ipynb` (evaluación). La evaluación usa las respuestas guardadas en `resultados/modelo.jsonl` y genera `salida.csv`.

`entrada/` tiene lo que se publica: las derivaciones ya sin datos personales (`python ocultar_csv.py datos/06_derivaciones/derivaciones.csv entrada/derivaciones_ocultas.csv`) y la guía de urgencia.

## Consultar el modelo
En GitHub: guarda la API key como secreto `GEMINI_API_KEY` (Settings → Secrets and variables → Actions) y corre **Actions → Consultar modelo → Run workflow**.

En tu computador: crea un archivo `.env` con `GEMINI_API_KEY=tu_clave` y corre `python correr_modelo.py entrada/derivaciones_ocultas.csv`.

Las dos formas guardan en `resultados/modelo.jsonl` el texto enviado y la respuesta del modelo. Si se corta, se vuelve a correr y retoma donde quedó.
