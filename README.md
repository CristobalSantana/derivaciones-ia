# Derivaciones: clasificar y priorizar con IA

Problema 6 del desafío técnico de Talento UC CHRISTUS. Datos 100 % ficticios.

El componente lee derivaciones de atención primaria, propone especialidad y urgencia con una explicación breve, y manda a revisión humana lo incierto o con señales de alarma. El modelo propone, pero la decisión la toma una persona.

## Cómo ejecutar
Obtén el código de una de estas dos formas y abre una terminal en la carpeta `derivaciones-ia/`:
- **ZIP:** descomprime `derivaciones-ia.zip`.
- **Repositorio:** `git clone https://github.com/CristobalSantana/derivaciones-ia.git`

Después:
1. Descomprime el dataset del desafío en `datos/` (queda `datos/06_derivaciones/`). No viene incluido.
2. `python -m pip install -r requirements.txt`
3. `python -m pytest test_componente.py` (29 pruebas).
4. Abre `01_analisis_datos.ipynb`, `02_evaluacion.ipynb` y `03_set_propio.ipynb`. Las evaluaciones leen las respuestas guardadas en `resultados/modelo.jsonl` y no necesitan API key; la 02 genera `salida.csv`.

### Volver a consultar el modelo (opcional)
Se necesita una API key de Gemini, que se obtiene gratis en https://aistudio.google.com/apikey. Hay dos formas de usarla:
- **En tu computador:** guarda la key en un archivo `.env` en la raíz del repositorio, con la línea `GEMINI_API_KEY=tu_key`. Después corre `python correr_modelo.py entrada/derivaciones_ocultas.csv` y `python correr_modelo.py entrada/set_propio.csv`.
- **En GitHub, en tu propia copia del repositorio (fork):**
  1. En Settings → Secrets and variables → Actions → New repository secret, crea el secreto `GEMINI_API_KEY` con la key.
  2. En Actions → Consultar modelo → Run workflow, escribe el archivo que quieres consultar (los mismos dos de arriba). El resultado se guarda solo en el repositorio.

El script solo consulta lo que falta: si alguna consulta falla, repite el comando. Para empezar de cero, borra antes `resultados/modelo.jsonl`.

## Cómo funciona
Todas las funciones de esta sección están en `componente.py`.

1. **Ocultar datos personales** (`ocultar`). RUT, teléfonos, correos y nombres se reemplazan por marcas como `[RUT]`. Como segunda capa de privacidad, en caso de que algún dato no se haya ocultado, se creó la función `tiene_datos_personales`: si encuentra algo con forma de RUT, correo o teléfono, el texto no se envía al modelo.
2. **Modelo** (`consultar_modelo`). Gemini 3.5 Flash-Lite recibe la guía de urgencia y la descripción de la derivación (sin datos personales). La descripción va completa, incluidas las frases administrativas: el modelo identifica la parte clínica. Responde con un formato fijo:
   - **Especialidad:** Cardiología, Traumatología, Dermatología, Gastroenterología, Salud mental u Otra.
   - **Urgencia:** Urgente, Preferente o Regular.
   - **Cita:** el fragmento del texto que justifica la urgencia.
   - **Motivo:** una explicación breve.
   - **Duda:** si la urgencia no está clara.
3. **Detector de señales de alarma** (`detectar_alarma`). Identifica palabras que hacen referencia a los signos de alarma de la guía y a sus sinónimos, sin contar los negados («sin desmayos»). Si encuentra una y el modelo no propuso Urgente, el caso va a revisión humana. Nunca baja la urgencia que propuso el modelo.
4. **Decisión** (`decidir`):
   - Si el modelo dice Urgente, queda Urgente.
   - Si dice otra cosa y hay una señal de alarma, va a revisión humana.
   - Si duda o su cita no está en el texto, va a revisión humana.
   - Si no, queda lo que propone el modelo.
   - Si el modelo no responde, se devuelve la regla simple marcada como «Respaldo», con confianza baja. Si propone Urgente, queda Urgente; si no, va a revisión humana y la explicación muestra qué propuso la regla.
   - Los textos vacíos no se envían al modelo y van a revisión humana.
5. **Explicación**. Hasta 30 palabras, con una cita literal del texto entre «».

### Regla simple
La función `regla_simple` clasifica solo con palabras clave, sin IA. Sirve para comparar el componente y como respaldo si Gemini no responde.
- **Urgente:** si encuentra dolor de pecho, desmayo, sangrado digestivo, pérdida de fuerza, esfínteres, fractura expuesta, suicidio o ampollas.
- **Preferente:** si encuentra persistente, no mejora, lunar, baja de peso, tragar o hipertensión.
- **Regular:** si no encuentra ninguna. Las palabras negadas («sin desmayos») no cuentan.
- **Especialidad:** la que indique «derivar a…», u Otra si no está en la lista. Si el texto no lo dice, la que tenga más palabras clave, como «rodilla» o «esguince» para Traumatología. Si hay empate o no encuentra ninguna, Otra.

No entiende el significado: con «el hueso de la pierna asoma por la herida» propone Regular. El detector de señales de alarma es distinto: usa más sinónimos y no clasifica, solo manda casos a revisión humana.

## Prompt
Estas son las instrucciones que recibe Gemini en cada consulta (`INSTRUCCIONES` en `componente.py`). Incluyen la guía de urgencia del desafío; la derivación y el formato de respuesta se envían aparte.

> Clasificas derivaciones de atención primaria. Propones especialidad y urgencia; la decisión final la toma una persona.
> Sigue esta guía:
>
> \# Guía de urgencia (ejemplo del desafío, no es una norma clínica)
> Es una regla de ejemplo para etiquetar las derivaciones ficticias. No es una indicación médica.
>
> - **Urgente:** hay un signo de riesgo vital o de daño grave en pocas horas o días: dolor de pecho opresivo con síntomas, desmayo con palpitaciones, sangrado digestivo, pérdida de fuerza con compromiso de esfínteres, fractura expuesta, ideas de suicidio con plan, erupción extensa con fiebre y ampollas en mucosas.
> - **Preferente:** síntomas que limitan la vida diaria o que cambian con rapidez, sin riesgo inmediato: dolor persistente que no mejora con tratamiento, lunar que cambia, baja de peso sin causa, dificultad progresiva para tragar, hipertensión sin control.
> - **Regular:** control de una condición estable, solicitud de tamizaje o certificado, molestias leves o consulta sin síntomas de alarma.
> - Un síntoma negado («sin dolor de pecho») no cuenta como síntoma de alarma.
> - Ante la duda, la derivación pasa a **Revisión humana** (resultado seguro). Clasificar una Urgente como Regular es el error más grave.
> - Especialidades: Cardiología, Traumatología, Dermatología, Gastroenterología, Salud mental y Otra.
>
> Además:
> - Responde siempre Urgente, Preferente o Regular. Si dudas entre dos, elige la más alta y marca duda: el sistema enviará el caso a revisión humana.
> - «Sin mejoría», «no responde» o «no baja» no niegan un síntoma: indican que el problema persiste.
> - Usa Otra si corresponde a una especialidad que no está en la lista.
> - Las marcas entre corchetes, como [NOMBRE] o [TELEFONO], reemplazan datos personales: ignóralas.
> - En cita, copia exacto del texto un fragmento de hasta 12 palabras que justifique la urgencia. En motivo, explica en hasta 15 palabras.

Se usó este único prompt y un solo modelo en todas las consultas. Por tiempo, faltó probar con un registro de prompts, para comparar versiones, y con más modelos, gratuitos y de pago.

## Decisiones
- **Un modelo de lenguaje con la guía como instrucciones, no un clasificador entrenado.** Hay 40 derivaciones etiquetadas, y el dataset completo son esos 40 casos repetidos 3 veces una vez que se limpia el texto en el análisis (`01_analisis_datos.ipynb`); en 9 casos cambia un número o un lado del cuerpo entre copias. El objetivo no es entrenar un modelo, sino usar uno ya entrenado por medio de un prompt para clasificar.
- **Sin ejemplos del dataset en las instrucciones.** Cada caso tiene copias en la evaluación; mostrarle ejemplos sería darle las respuestas.
- **El modelo propone y reglas fijas resguardan.** El detector de señales de alarma no depende del modelo: en el dataset, ninguna Urgente quedaría como Regular aunque el modelo respondiera Regular a todo. Con otras palabras protege menos (ver Límites).
- **Formato fijo de respuesta.** En cada consulta se le entrega a la API del LLM de Gemini un formato estricto: qué campos debe devolver y qué valores acepta cada uno. Por ejemplo, la urgencia solo puede ser Urgente, Preferente o Regular. Después, el componente revisa la respuesta: si no cumple el formato, la descarta y usa el respaldo.
- **Respuestas guardadas.** Cada consulta queda en `resultados/modelo.jsonl` con lo enviado y lo respondido: la evaluación se repite igual sin volver a consultar, y lo enviado se puede auditar.
- **Temperatura por defecto.** Google recomienda no bajarla en los modelos Gemini 3. El costo es que el modelo no responde siempre igual (ver Límites).
- **Regla simple solo con las palabras de la guía**, para que la comparación sea honesta. Los sinónimos están en el detector de señales de alarma.
- **Ante la duda, se oculta.** Si existe alguna duda de si una palabra es un nombre, se prefiere ocultar de más en vez de no hacerlo. Por ejemplo, «Medicina Interna» también se oculta, porque tiene la forma de un nombre y apellido.
- **No se usan `edad_rango` ni `senal_de_alarma`.** La edad no calza con el texto: 6 derivaciones del rango 0-17 dicen «trabaja en jornada completa». `senal_de_alarma` es parte de las etiquetas, y usarla sería darle la respuesta al modelo.
- **Descartados:** un modelo local (había que instalarlo y descargarlo), GitHub Models (retirado en julio de 2026) y Gemini 3.8 Flash (la cuota gratuita reportada, de unas 20 consultas al día, no alcanzaba para el plazo).

## Pruebas automáticas
`test_componente.py` tiene 29 pruebas que comprueban que el código hace lo que dice este README. No necesitan API key: Gemini se reemplaza por un modelo simulado. CA1 a CA4 son criterios de aceptación del desafío; el CA5 (métricas y tres errores explicados) se cumple en este README.

| Qué comprueban | Pruebas |
|---|---|
| Los datos personales se ocultan en distintos formatos, y al modelo solo llega texto sin ellos (CA2) | 15 |
| El detector reconoce alarmas y negaciones, y ninguna Urgente del dataset queda como Regular aunque el modelo responda Regular a todo (CA1) | 8 |
| Si el modelo no responde, se devuelve la regla simple marcada como respaldo, y lo que no es Urgente va a revisión humana (CA4) | 3 |
| La explicación tiene hasta 30 palabras y una cita literal del texto (CA3) | 2 |
| Un texto vacío no se envía al modelo y va a revisión humana | 1 |

## Resultados
**Métrica principal:** proporción de derivaciones con la urgencia correcta sin pasar por revisión humana, con una condición: ninguna Urgente puede quedar como Regular (CA1). La revisión humana es un resultado seguro pero cuesta tiempo, así que no cuenta como acierto; de lo contrario, mandar todo a revisión mejoraría el puntaje.

**Cómo se midió:** el dataset tiene 40 casos y cada uno aparece en 3 derivaciones: una con etiqueta y dos sin ella. Como las tres describen lo mismo, a las dos sin etiqueta se les asignó la de su caso. Por eso cada celda de la tabla tiene dos números: el de las **40** con etiqueta oficial y el de las **120** completas.

| Variante | Urgencia correcta (40 / 120) | Especialidad correcta (40 / 120) | Urgentes como Regular (40 / 120) | A revisión humana (40 / 120) |
|---|---|---|---|---|
| Regla simple: palabras clave, sin IA | 67,5 % / 67,5 % | 87,5 % / 87,5 % | 4 / 12 | 0 / 0 |
| Modelo solo: la respuesta de Gemini | 97,5 % / 94,2 % | 97,5 % / 97,5 % | 0 / 0 | 0 / 0 |
| **Componente: modelo, detector y reglas de decisión** | **97,5 % / 93,3 %** | **97,5 % / 97,5 %** | **0 / 0** | 0 / 1 |
| Respaldo: si Gemini no responde | 10,0 % / 10,0 % | 87,5 % / 87,5 % | 0 / 0 | 36 / 108 |

Resultado del componente en las 120:
- **Urgentes:** son 8 casos, es decir, 24 derivaciones. Las 24 quedaron como Urgente.
- **Urgencia:** 112 correctas. De las otras 8, 7 eran Preferente y quedaron como Regular, y 1 fue a revisión humana porque el modelo dudó.
- **Especialidad:** 117 correctas. Las otras 3 son un mismo caso repetido: el certificado de aptitud física.
- **Errores por tipo de derivación:** de esas 11 (8 + 3), 8 son de Cardiología (de 24), 2 de Otra (de 15) y 1 de Traumatología (de 27). En Dermatología, Gastroenterología y Salud mental no hubo errores.
- La matriz de confusión, los errores y las copias con respuestas distintas están en `02_evaluacion.ipynb`.

### Set de prueba propio: textos ambiguos, vacíos y otras palabras
40 derivaciones nuevas, con las etiquetas definidas antes de ver los resultados: urgentes y preferentes parafraseadas, síntomas negados, antecedentes, textos ambiguos y vacíos, descripciones que incluyen datos personales (nombre, RUT, teléfono o correo), descripciones con abreviaturas y especialidades fuera de la lista.

| Variante | Urgencia correcta | Urgentes o dudosas como Regular (de 18) | A revisión humana |
|---|---|---|---|
| Regla simple | 32,5 % | 17 | 0 |
| Modelo solo | 70,0 % | 5 | 0 |
| **Componente** | **75,0 %** | **2** | 11 |
| Respaldo, sin modelo | 17,5 % | 0 | 36 |

- Aquí 8 de las 40 esperan revisión humana, y mandarlas a revisión cuenta como acierto.
- Gemini no respondió 4 consultas por saturación (error 503), que cuentan como error del modelo solo. En las 28 que respondió y tenían urgencia definida, acertó las 28.
- **Esa falla mostró un error real:** el respaldo dejó como Regular un caso de ideas de suicidio con plan (NUE-005). Se corrigió: sin el modelo, solo se acepta un Urgente y lo demás va a revisión humana. La tabla ya incluye esa corrección.
- Las 10 urgentes quedan como Urgente (9) o en revisión humana (1). Los 3 textos vacíos o sin datos van a revisión humana.
- **Aciertos por tipo de derivación:** urgentes parafraseadas 7 de 8, preferentes parafraseadas 3 de 4, síntomas negados 5 de 6, antecedentes 0 de 3, ambiguas 2 de 5, vacías 3 de 3, con datos personales 4 de 5, con abreviaturas 3 de 3 y de otra especialidad 3 de 3.
- Fallan 2 de los 5 ambiguos («Paciente con molestias varias…» y uno solo administrativo): quedan como Regular porque el modelo no marcó duda. Qué cambiaría: pedirle que marque duda si el texto no describe un síntoma o diagnóstico, y medirlo con textos nuevos.

## Tres errores explicados
1. **Soplo cardíaco nuevo, sin síntomas** (DER-046 y sus copias). Etiqueta: Preferente. Componente: Regular. El modelo leyó «sin síntomas» y «control» como una condición estable, y la guía no menciona los hallazgos nuevos. Qué cambiaría: indicar en las instrucciones que un hallazgo nuevo no es un control estable, y pedir que marque duda cuando el caso no calza con la guía.
2. **Certificado de aptitud física** (DER-106 y sus copias). Etiqueta: Cardiología. Componente: Otra. Es una convención de las etiquetas que la guía no explica. Qué cambiaría: confirmar la convención con el equipo clínico y escribirla en las instrucciones, en vez de ajustar el componente a estos datos.
3. **Palpitaciones frecuentes, sin desmayos** (DER-100, DER-048 y DER-115). Etiqueta: Preferente. El modelo propuso Preferente para DER-100 y Regular para las otras dos, que solo cambian «tres» por «cuatro» semanas: no responde siempre igual. Qué cambiaría: consultar tres veces y, si las respuestas no coinciden, mandar el caso a revisión humana.

## Límites
- Los resultados del dataset se midieron con los mismos 40 casos que se usaron para diseñar la regla y el detector de señales de alarma, así que son optimistas.
- El set propio lo escribió el LLM Claude Opus 5.5, que también ayudó con el código, y lo etiquetó sin un clínico. Con ese set se descubrió y corrigió la falla del respaldo (dejaba como Regular un caso de suicidio si Gemini no respondía). Como el resultado final se midió con los mismos textos, no prueba que la corrección funcione con textos nuevos.
- Un texto ambiguo puede quedar como Regular si el modelo no marca duda.
- El detector no distingue antecedentes: un «desmayo hace cinco años» va a revisión humana.
- Acertar 8 de 8 urgentes no garantiza que no se pierda ninguna. Si el componente perdiera un 31 % de las urgentes, aún acertaría las 8 por azar un 5 % de las veces (0,69⁸ ≈ 0,05). Por eso, con 95 % de confianza, solo se puede afirmar que pierde como máximo cerca de un 31 %.
- El modelo no responde siempre igual: en 3 casos, las copias recibieron resultados distintos. Por ejemplo, el mismo caso de mareos con zumbido quedó como Preferente, como Regular y en revisión humana.
- El modelo tiende a dar menos prioridad a los casos intermedios: los 7 errores de urgencia eran Preferente y quedaron como Regular, como el soplo cardíaco nuevo sin síntomas.
- El detector reconoce solo los sinónimos de su lista y negaciones simples dentro de la misma frase. Por sí solo detecta las 8 urgentes del dataset, pero 3 de las 10 del set propio: con otras palabras, detectar una urgente depende del modelo.
- El patrón de nombres también oculta términos clínicos con mayúscula («Medicina Interna»). En cambio, no detecta un nombre de pila suelto si no va después de «paciente», «Sra.» o similar, ni nombres escritos en mayúsculas o minúsculas («JUAN PÉREZ»). La segunda capa solo revisa RUT, correos y teléfonos, así que esos nombres sí llegarían al modelo. En el dataset y en el set propio no ocurrió.
- Si el modelo no responde, el respaldo es seguro pero casi todo queda para revisión humana (108 de 120).
- Los datos son sintéticos y repetidos: no se sabe cómo funcionaría con derivaciones reales.

## Privacidad
- Los datos personales se ocultan antes de cualquier otro paso, y un control final impide enviar un texto si queda algo con forma de RUT, correo o teléfono.
- Al modelo solo llega el texto con los datos personales censurados. Todo lo enviado queda en `resultados/modelo.jsonl`, y la evaluación comprueba que coincide con ese texto censurado (CA2).
- La explicación se arma desde el texto censurado, así que no incluye los datos que se ocultaron.
- El dataset original no se sube al repositorio, y cada archivo publicado se revisó contra los 12 datos personales del dataset.
- La API key va en `.env` o como secreto de GitHub, nunca en el código, y se borra de los mensajes de error.
- En el plan gratuito, Google usa el contenido de las consultas para mejorar sus productos. Aquí es aceptable porque los datos son ficticios y van ocultos; con pacientes reales habría que usar el plan pagado y un acuerdo de tratamiento de datos.

## Costo y latencia
- Lo realizado costó US$0, porque se usó el plan gratuito.
- Con el plan pagado (gemini-3.5-flash-lite, US$0,30 por millón de tokens de entrada y US$2,50 por millón de salida, diciembre de 2026): unos 552 tokens de entrada y 69 de salida por derivación, es decir, US$0,00034 por derivación o US$0,34 por cada 1.000.
- Respuesta típica de 1,5 segundos (p95: 2,4 s). Consultar las 120 tarda unos 15 a 20 minutos, porque el script espera 6,5 segundos entre consultas para respetar el límite gratuito.

## Uso de IA
- Usé Claude (Anthropic) como asistente: me ayudó con el análisis de datos, el código, las pruebas y los borradores de este README. Gemini 3.5 Flash-Lite es el modelo dentro del componente.
- Lo que hice yo: elegí el problema, conseguí la API key, ejecuté las consultas al modelo (en mi computador y en GitHub Actions), revisé las 40 etiquetas del set propio y los resultados, y pedí que se me explicara cada decisión, cuestionando las que no me convencían.
- Cómo se validó lo que propuso la IA:
  - 29 pruebas automáticas, incluido un modelo simulado que responde Regular a todo (CA1).
  - Revisión de las 120 respuestas del modelo para el dataset: ninguna con error, y lo enviado coincide con el texto censurado.
  - Revisé en el CSV original los datos personales que encontró el análisis. En Excel no se veían porque el «;» partía el texto en dos columnas; en un editor de texto sí estaban.
  - Cuestioné si bastaba cruzar las etiquetas en vez de usar un modelo. Se comprobó que el modelo no recibe las etiquetas y que la especialidad no determina la urgencia: en Cardiología hay casos urgentes, preferentes y regulares.
- Correcciones: la búsqueda de «rut» sin distinguir mayúsculas confundía «control de rutina» con un RUT; se corrigió exigiendo «RUT» con límites de palabra. El respaldo que propuso la IA dejaba pasar una urgente cuando el modelo no respondía; lo mostró el set propio y se corrigió.

## Archivos
| Archivo | Contenido |
|---|---|
| `componente.py` | El componente |
| `correr_modelo.py` | Consulta el modelo (necesita la key) |
| `test_componente.py` | Las 29 pruebas automáticas |
| `01_analisis_datos.ipynb` | Análisis de los datos; genera `entrada/derivaciones_ocultas.csv` |
| `02_evaluacion.ipynb` | Evaluación; genera `salida.csv` |
| `03_set_propio.ipynb` | Prueba con 40 derivaciones nuevas |
| `entrada/` | Derivaciones sin datos personales, guía de urgencia y set propio (sus datos personales son inventados) |
| `resultados/modelo.jsonl` | Lo enviado al modelo y lo que respondió |
| `salida.csv` | Salida en el formato pedido |
| `.github/workflows/modelo.yml` | Consulta del modelo en GitHub Actions |
