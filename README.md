# SecopClaro

SecopClaro responde preguntas de proveedores sobre el registro, la presentación de ofertas y la gestión contractual en SECOP II. Consulta primero los documentos de Colombia Compra Eficiente. Cuando falta evidencia sobre un dato del dominio, puede consultarlo con Tavily e identificar su origen externo. Cada turno expone su traza.

**Integrantes:** Kevin Cepeda y Dayana Bustamante.  
Universidad Pedagógica y Tecnológica de Colombia · Especialización en Programación para Ciencia de Datos · Aprendizaje Automático I.

## Colección documental

| PDF | Páginas | Tema | Fuente oficial |
| --- | ---: | --- | --- |
| [Registro de proveedores](docs/registro.pdf) | 28 | Cuenta del proveedor y usuarios asociados | [CCE · Registro de proveedores](https://www.colombiacompra.gov.co/base-conocimiento/registro-de-proveedores-secop-ii/) |
| [Presentar ofertas](docs/ofertas.pdf) | 30 | Suscripción, envío, retiro y modificación | [CCE · Presentación de ofertas](https://www.colombiacompra.gov.co/base-conocimiento/presentar-ofertas-secop-ii/) |
| [Gestión contractual](docs/contratos.pdf) | 43 | Aprobación, garantías y seguimiento | [CCE · Gestión contractual](https://www.colombiacompra.gov.co/archivos/manual/proceso-de-contratacion-gestion-contractual-en-el-secop-ii/) |
| **Total** | **101** | | |

La página citada corresponde a la posición física en el PDF, contando la portada como página 1.

## Arquitectura

```mermaid
flowchart LR
    PDF[PDF por página] --> CH[Fragmentos y metadatos]
    CH --> V[TF-IDF y SVD]
    V --> DB[(SQLite persistente)]
    DB <--> D[buscar_en_documentos]
    DB <--> P[leer_pagina]
    UI[Streamlit o consola] --> L[LLM en Groq]
    L <--> D
    L <--> P
    L <-->|Si falta evidencia| T[buscar_en_web · Tavily]
    L --> R[Respuesta con citas y traza]
```

| Componente | Archivo |
| --- | --- |
| Páginas, fragmentos, embeddings y persistencia | [indice.py](secop_claro/indice.py) |
| Prompt, herramientas, llamadas y citas | [asistente.py](secop_claro/asistente.py) |
| Interfaz y ciclo de preguntas | [app.py](app.py) y [consultar.py](consultar.py) |
| Batería reproducible | [evaluar.py](evaluar.py) y [preguntas.json](informe/preguntas.json) |

Los fragmentos de hasta 850 caracteres mantienen juntos pasos breves y los 150 caracteres de solapamiento ayudan a conservar contexto en el corte. El texto se separa por página para evitar citas ambiguas. La proyección SVD de TF‑IDF (unigramas y bigramas) genera un vector de 96 dimensiones para este corpus, tanto para los fragmentos como para la pregunta. La búsqueda ordena por similitud coseno. SQLite conserva vectores y metadatos. La huella de los PDF y de la configuración permite reutilizar el índice y regenerarlo si la colección cambia.

## Ejecutar en Windows

En PowerShell, desde la carpeta del proyecto:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python.exe -m secop_claro.indice
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Llena `GROQ_API_KEY` y `TAVILY_API_KEY` en `.env`. Usa cuentas de [Groq](https://console.groq.com/keys) y [Tavily](https://app.tavily.com/). Si prefieres la consola, ejecuta `.\.venv\Scripts\python.exe consultar.py`. Escribe `salir` para finalizar.

En Streamlit Community Cloud, selecciona el repositorio y `app.py` como archivo principal. Configura ambas claves en **Secrets**. La aplicación también admite `GROQ_MODEL` en Secrets. El índice se crea en el servidor durante la primera consulta.

## Consultas de ejemplo

- ¿Qué estado debe tener una oferta después de que la envío?
- Si soy persona natural y quiero ofertar, ¿puedo crear la cuenta con un solo usuario y qué estado confirma el envío de la oferta?
- Abre la página 17 de Gestión contractual. ¿Qué hace el proveedor con las garantías después de firmar?
- ¿Cuál es el enlace oficial del conjunto de datos SECOP II – Contratos Electrónicos en Datos Abiertos de Colombia?

## Evaluación

El [informe técnico](informe/Informe_tecnico.pdf) documenta el diseño y los resultados observados. `python evaluar.py` comprueba la recuperación y la lectura de páginas con la colección real. Con las claves configuradas, `python evaluar.py --vivo` ejecuta la conversación completa y guarda las respuestas, herramientas, argumentos y citas en `resultados/conversacion.json`. `--caso 4 --caso 8` permite acotar una ejecución. Si Groq informa un límite, el programa guarda el avance y detiene la corrida. Usa `python evaluar.py --vivo --reanudar` para continuar los casos pendientes sin repetir los que ya respondieron. Los criterios de corrección están en [la batería](informe/preguntas.json).

Se usó ChatGPT como apoyo para desarrollar y revisar el código.

