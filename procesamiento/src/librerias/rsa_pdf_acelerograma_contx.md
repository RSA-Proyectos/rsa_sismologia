---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/reporte_pdf_acel.py
temas: [reporte_pdf, reportlab, matplotlib, acelerograma, espectro_respuesta, encabezado_institucional, logos, a4, tablas]
generado: 2026-12-05
---
# `reporte_pdf_acel.py` — Contexto Técnico

> Generador de reportes PDF A4 de Acel-RSA (acelerograma, espectro de respuesta y reporte completo de 2 páginas) sobre ReportLab + figuras Matplotlib rasterizadas.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\reporte_pdf_acel.py`
**LOC**: 440 | **Lenguaje**: Python 3.9 | **Dependencias**: `reportlab` (`colors`, `pagesizes.A4`, `styles`, `units.cm`, `platypus`), `matplotlib` (`Figure`, `FigureCanvasAgg`), `numpy`, `procesamiento_acel` (dataclasses), `datetime`, `io.BytesIO`, `pathlib`, `typing`
**Tipo**: biblioteca importable

## 1. Propósito y alcance

El módulo compone documentos PDF institucionales con los resultados del análisis acelerográfico. Es la capa de presentación final del flujo: recibe **datos ya calculados** (series temporales procesadas, `MetricasAcelerograma`, `ResultadoEspectroFourier`, `ResultadoEspectroRespuesta` y un diccionario de metadatos) y produce un archivo en disco. No calcula ninguna magnitud física, no corrige línea base, no filtra y no lee registros.

Replica dos reportes de la suite MATLAB:

* `ReporteAcel.m` → `generar_pdf_acelerograma`
* `RepSpecAcel.m` → `generar_pdf_espectro_respuesta`

y añade una tercera variante integrada, `generar_pdf_completo`, que es la **única** que consume la aplicación (`app_acel_rsa.py:88`).

Alcance concreto:

1. **Encabezado institucional** con logos UdeC y RSA (con degradación a texto si faltan), título y subtítulo.
2. **Tabla de metadatos** de 4 columnas (dos pares clave/valor por fila).
3. **Figuras**: historias temporales Acel/Vel/Desp, espectro de amplitud de Fourier, y espectros de respuesta (Sa/Spa, Sv/Spv, Sd) en período y en frecuencia.
4. **Composición A4** con márgenes fijos, saltos de página explícitos y pie de página.

Fuera de alcance: cálculo de métricas, paginación numerada, metadatos del documento PDF (título/autor), exportación vectorial de las figuras, internacionalización y firma digital.

## 2. Arquitectura y flujo

El módulo no define clases: son 4 ayudantes privadas y 3 funciones públicas. La composición se hace con la lista `elementos` (flowables de ReportLab) que se pasa a `SimpleDocTemplate.build`.

```mermaid
flowchart TD
    A["app_acel_rsa.generar_reporte_pdf_completo"] --> B["generar_pdf_completo"]
    A2["Llamada directa de terceros"] --> C["generar_pdf_acelerograma"]
    A2 --> D["generar_pdf_espectro_respuesta"]
    B --> E["SimpleDocTemplate A4 margenes 1.8 y 1.4 cm"]
    C --> E
    D --> E
    E --> F["_crear_encabezado_pdf titulo subtitulo"]
    F --> G["_buscar_logos_rsa"]
    G --> H{"existe acel_rsa/original_matlab"}
    H -- "Si y hay JPG" --> I["Image LogoUdeC-H.jpg 3.2 x 1.35 cm<br/>Image LogoRSA.jpg 2.2 x 1.35 cm"]
    H -- "No o falta el JPG" --> J["Paragraph U. Cuenca / RSA<br/>en estilo SubRSA"]
    I --> K["Tabla de encabezado 3 columnas<br/>3.4 + 11.2 + 2.8 cm<br/>linea inferior azul 1.2 pt"]
    J --> K
    K --> L["_tabla_metadatos pares<br/>4 columnas 3.5 + 5.2 + 3.5 + 5.2 cm"]
    L --> M["Figuras Matplotlib<br/>Figure 7.2 in de ancho dpi 150"]
    M --> N["_renderizar_figura_png<br/>FigureCanvasAgg savefig png dpi 160 tight"]
    N --> O["Image con ancho 17.2 cm y alto fijo"]
    O --> P["PageBreak solo en generar_pdf_completo"]
    P --> Q["doc.build escribe el PDF"]
    Q --> R["Retorna Path del PDF"]
```

Puntos clave del flujo:

* `generar_pdf_completo` es el único que intercala `PageBreak` (`L386`); las otras dos funciones producen un documento de extensión libre (normalmente 1 página) **sin** salto explícito.
* El encabezado se reconstruye en cada página del reporte completo (se invoca dos veces: `L333` y `L388`), y cada invocación vuelve a recorrer el árbol de `original_matlab` con `rglob`.
* Todas las figuras son **objetos `Figure` creados directamente** (`Figure(...)`, no `pyplot.figure`), por lo que no se registran en el estado global de Matplotlib ni se acumulan entre llamadas; tampoco se cierran explícitamente (no hace falta: no hay registro global que liberar).
* Las tres funciones públicas son independientes entre sí: no comparten estado ni caché.

## 3. Dependencias

| Dependencia | Tipo | Uso concreto en el módulo |
| :--- | :--- | :--- |
| `reportlab.lib.colors` | externa obligatoria | `HexColor` para las tres constantes de color |
| `reportlab.lib.pagesizes.A4` | externa obligatoria | Tamaño de página 21.0 × 29.7 cm |
| `reportlab.lib.styles` | externa obligatoria | `getSampleStyleSheet`, `ParagraphStyle` |
| `reportlab.lib.units.cm` | externa obligatoria | Todas las medidas (márgenes, anchos, `Spacer`, tamaños de imagen) |
| `reportlab.platypus` | externa obligatoria | `Image`, `PageBreak`, `Paragraph`, `SimpleDocTemplate`, `Spacer`, `Table`, `TableStyle` |
| `matplotlib.figure.Figure` | externa obligatoria | Creación de las figuras (backend-agnóstico, sin `pyplot`) |
| `matplotlib.backends.backend_agg.FigureCanvasAgg` | externa obligatoria | Render a PNG en memoria |
| `numpy` (`np`) | externa obligatoria | `np.max`, `np.maximum` y `np.argsort` en las tablas/figuras de espectro |
| `procesamiento_acel` | interna del proyecto | `MetricasAcelerograma`, `ResultadoEspectroFourier`, `ResultadoEspectroRespuesta` (solo tipado y lectura de campos) |
| `datetime.datetime` | stdlib | Marca de tiempo del subtítulo (`datetime.now()`) |
| `io.BytesIO` | stdlib | Buffer PNG en memoria, nunca se escribe a disco |
| `pathlib.Path` | stdlib | Rutas de salida y localización de logos |
| `typing` (`Dict`, `Optional`, `Tuple`) | stdlib | Anotaciones; hay `from __future__ import annotations` |

**Estilo de importación**: plano (`from procesamiento_acel import ...`, `L35`), igual que el resto del paquete; requiere `src` en `sys.path` (lo garantiza `app_acel_rsa.py:46-48`). El módulo **no** importa PyQt5: es usable desde un CLI o un script de lote.

**Dependientes**: solo `acel_rsa/src/app_acel_rsa.py:88`, que importa **únicamente** `generar_pdf_completo`. `generar_pdf_acelerograma` y `generar_pdf_espectro_respuesta` no tienen llamadores en el repositorio.

**Recursos externos**: los JPG de `acel_rsa/original_matlab/` (ver §6.1). No hay archivos de configuración, plantillas ni fuentes TTF.

## 4. Contratos de datos y unidades

### 4.1 Entradas

| Entrada | Tipo | Unidad / convención | Observaciones |
| :--- | :--- | :--- | :--- |
| `ruta_pdf` | `str \| Path` | ruta de archivo, normalmente `.pdf` | El módulo **no** valida ni añade la extensión |
| `tiempo` | `np.ndarray` | s | Se usa tal cual en el eje X; no se regenera |
| `acel`, `vel`, `desp` | `np.ndarray` | unidades coherentes con `metricas.unidad_*` | Longitudes no verificadas |
| `metricas` | `MetricasAcelerograma` | — | Ya contiene las etiquetas de unidad |
| `fourier` | `ResultadoEspectroFourier` | Hz / unidad de aceleración | Puede venir vacío (se dibuja un eje sin datos) |
| `espectro` | `ResultadoEspectroRespuesta` | s / aceleración | **No** puede venir vacío: se indexa `[0]`, `[-1]` y se aplica `np.max` |
| `unidad_acel` | `str` | texto libre | Solo se imprime; no convierte |
| `metadatos_estacion` | `Dict[str, str]` | pares clave→valor ya formateados | Se copia con `dict(...)` antes de añadir métricas |

### 4.2 Claves de metadatos que produce la aplicación

`app_acel_rsa.py:739-768` (`_construir_metadatos_pdf`) entrega siempre:

* `Archivo`, `Canal`, `Corrección Línea Base`.

Y, solo si el origen es un `.EVT`: `Estación`, `Instrumento`, `Ubicación`, `Coordenadas`, `Inicio Evento`, `Frecuencia / Duración`. Total: 9 claves → 9 + 6 métricas = 15 ítems → 8 filas de tabla.

`generar_pdf_completo` lee además, en la página 2, las claves `Archivo`, `Estación` y `Canal` (con `"-"` por defecto, `L390`, `L397`) y `Corrección Línea Base` (`L398`). Si el llamador usa otros nombres, esas filas muestran `"-"` sin error.

### 4.3 Unidades y medidas del documento

| Parámetro | Valor literal | Dónde |
| :--- | :--- | :--- |
| Tamaño de página | `A4` = 21.0 × 29.7 cm | `L157`, `L247`, `L325` |
| Márgenes | izq. 1.8, der. 1.8, sup. 1.4, inf. 1.4 cm | `L158-161`, `L248-251`, `L326-329` |
| Ancho útil resultante | **17.4 cm** (21.0 − 3.6) | — |
| Alto útil resultante | **26.9 cm** (29.7 − 2.8) | — |
| Columnas del encabezado | 3.4 + 11.2 + 2.8 = 17.4 cm | `L93` |
| Columnas de metadatos | 3.5 + 5.2 + 3.5 + 5.2 = 17.4 cm | `L120` |
| Logo UdeC | 3.2 × 1.35 cm | `L86` |
| Logo RSA | 2.2 × 1.35 cm | `L87` |
| Línea inferior del encabezado | 1.2 pt, color `#10375C` | `L100` |
| Color azul RSA | `#10375C` | `L42` |
| Color gris claro | `#F2F5F8` | `L43` |
| Color de borde | `#C5D0DB` | `L44` |
| Grosor de rejilla de metadatos | 0.4 pt | `L131` |
| Fuente del título | Helvetica-Bold 12.5, `leading` 15, centrado | `L69-74` |
| Fuente del subtítulo | Helvetica 8.5, color `#3A4A5A`, centrado | `L77-83` |
| Fuente de la tabla | 8.2 pt; claves en Helvetica-Bold, valores en Helvetica | `L124-128` |
| Padding de la tabla | 3.5 pt arriba/abajo, 5 pt izquierda | `L132-134` |
| Figura 1 (series) | `figsize=(7.2, 5.4)` in, `dpi=150` → imagen 17.2 × 11.5 cm | `L187`, `L207` |
| Figura 2 (Fourier) | `figsize=(7.2, 2.5)` in → imagen 17.2 × 5.5 cm | `L211`, `L221` |
| Figura del espectro | `figsize=(7.2, 6.8)` in → imagen 17.2 × 15.0 cm | `L275`, `L299` |
| Figura 1 del completo | `figsize=(7.2, 5.2)` in → imagen 17.2 × 11.0 cm | `L354`, `L372` |
| Figura 2 del completo | `figsize=(7.2, 2.4)` in → imagen 17.2 × 5.3 cm | `L375`, `L383` |
| Figura 3 del completo | `figsize=(7.2, 6.4)` in → imagen 17.2 × 14.8 cm | `L410`, `L429` |
| DPI de exportación PNG | `160` (default de `_renderizar_figura_png`) | `L55` |
| Precisión de métricas en tabla | PGA/PGV/PGD `:.4f`, Arias `:.5f`, D5-95 `:.2f`, f `:.2f`, T `:.2f` | `L175-181`, `L343-349`, `L401-402` |
| Precisión de ζ | `%.2f %%` en tabla, `%.1f%%` en subtítulo | `L256`, `L264`, `L399` |
| Espaciadores | 0.2 / 0.25 / 0.3 / 0.35 / 0.4 cm | `L169`, `L184`, `L208`, `L223`, `L258`, `L273`, `L337`, `L352`, `L373`, `L393`, `L405`, `L431` |
| Pie de página | 7.5 pt, color `#555555` | `L226-228`, `L434-436` |
| Colores de las series | acel `#0B4F6C`, vel `#1B7F5C`, desp `#A83232`, Fourier `#10375C`, Spa `#D9534F`, Spv `#E67E22`, Sd `#6C3483` | `L189-213`, `L277-292`, `L356-377`, `L412-422` |

## 5. API — Clases

**Este módulo no define clases.** No hay `class` en las 440 líneas (verificado con grep en §10.1). Toda la API son funciones de nivel de módulo más tres constantes de color (`COLOR_AZUL_RSA`, `COLOR_GRIS_CLARO`, `COLOR_BORDE`, `L42-44`).

Los tipos que aparecen en las firmas (`MetricasAcelerograma`, `ResultadoEspectroFourier`, `ResultadoEspectroRespuesta`) provienen de `procesamiento_acel.py` y están documentados en `procesamiento_acel_contx.md` §5.

## 6. API — Funciones

### 6.1 Índice de definiciones (cobertura total: 4 privadas + 3 públicas)

| # | Símbolo | Firma literal | Línea |
| :--- | :--- | :--- | :--- |
| 1 | `_buscar_logos_rsa` | `def _buscar_logos_rsa() -> Tuple[Optional[Path], Optional[Path]]:` | 47 |
| 2 | `_renderizar_figura_png` | `def _renderizar_figura_png(fig: Figure, dpi: int = 160) -> BytesIO:` | 55 |
| 3 | `_crear_encabezado_pdf` | `def _crear_encabezado_pdf(titulo: str, subtitulo: str) -> Table:` | 64 |
| 4 | `_tabla_metadatos` | `def _tabla_metadatos(pares: Dict[str, str]) -> Table:` | 108 |
| 5 | `generar_pdf_acelerograma` | `def generar_pdf_acelerograma(ruta_pdf: str \| Path, tiempo: np.ndarray, acel: np.ndarray, vel: np.ndarray, desp: np.ndarray, metricas: MetricasAcelerograma, fourier: ResultadoEspectroFourier, metadatos_estacion: Dict[str, str],) -> Path:` | 141 |
| 6 | `generar_pdf_espectro_respuesta` | `def generar_pdf_espectro_respuesta(ruta_pdf: str \| Path, espectro: ResultadoEspectroRespuesta, unidad_acel: str, metadatos_estacion: Dict[str, str],) -> Path:` | 235 |
| 7 | `generar_pdf_completo` | `def generar_pdf_completo(ruta_pdf: str \| Path, tiempo: np.ndarray, acel: np.ndarray, vel: np.ndarray, desp: np.ndarray, metricas: MetricasAcelerograma, fourier: ResultadoEspectroFourier, espectro: ResultadoEspectroRespuesta, metadatos_estacion: Dict[str, str],) -> Path:` | 304 |

### 6.2 `_buscar_logos_rsa`

```python
def _buscar_logos_rsa() -> Tuple[Optional[Path], Optional[Path]]:
```

| Parámetro | Tipo | Valores | Descripción |
| :--- | :--- | :--- | :--- |
| — | — | — | Sin argumentos |

* **Retorna** `(logo_udec, logo_rsa)`:
  * Base: `Path(__file__).resolve().parent.parent / "original_matlab"` (`L49`) → `C:\Proyectos\rsa_sismologia\acel_rsa\original_matlab`.
  * Busca con `rglob` (recursivo en subdirectorios) los nombres **exactos** `LogoUdeC-H.jpg` y `LogoRSA.jpg` (`L50-51`).
  * `(None, None)` si `original_matlab` no existe o si no encuentra el archivo; `None` **solo en el lado que falte** (`L50-51` usan `next(..., None)`, no lanzan `StopIteration`).
* **Excepciones**: `OSError`/`PermissionError` si el árbol no es legible.
* **Efectos secundarios**: recorrido de disco (dos `rglob` completos por llamada). Se invoca una vez por encabezado; en `generar_pdf_completo`, dos veces por documento.
* **Estado real en este checkout**: ambos JPG existen en `acel_rsa/original_matlab/` (`LogoUdeC-H.jpg` 19 394 bytes, `LogoRSA.jpg` 38 971 bytes), por lo que hoy se usan las imágenes y **no** el texto de reserva. Nota: hay además `LogoUdeC.jpg`, `LogoUdeC-H-2022.jpg` y `LogoRSA-2022.jpg`, que **no** se buscan por nombre exacto.

### 6.3 `_renderizar_figura_png`

```python
def _renderizar_figura_png(fig: Figure, dpi: int = 160) -> BytesIO:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `fig` | `matplotlib.figure.Figure` | figura ya construida | Se renderiza con `FigureCanvasAgg(fig)` |
| `dpi` | `int` | puntos por pulgada; default `160` | Resolución del PNG embebido |

* **Retorna** `BytesIO` posicionado en 0 (`L60`), con el PNG generado por `fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")` (`L59`).
* **Excepciones**: las de Matplotlib al guardar (backend ausente, figura inválida).
* **Efectos secundarios**: **ninguno en disco** (todo en memoria). `bbox_inches="tight"` **recorta** el PNG al contenido, de modo que la relación de aspecto del buffer **no** coincide necesariamente con `figsize`.

### 6.4 `_crear_encabezado_pdf`

```python
def _crear_encabezado_pdf(titulo: str, subtitulo: str) -> Table:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `titulo` | `str` | texto plano (admite marcado `Paragraph`) | Línea principal, Helvetica-Bold 12.5 azul, centrada |
| `subtitulo` | `str` | texto plano (admite marcado `Paragraph`) | Línea secundaria, Helvetica 8.5, centrada |

* **Retorna** un `Table` de **una fila y tres columnas** (3.4 / 11.2 / 2.8 cm) con: logo UdeC a la izquierda, bloque título+subtítulo centrado, logo RSA a la derecha; alineación vertical `MIDDLE`, línea inferior azul de 1.2 pt y `BOTTOMPADDING` 6 (`L94-104`).
* **Comportamiento cuando faltan los logos**: la celda se sustituye por un `Paragraph` con texto en negrita — `"<b>U. Cuenca</b>"` y `"<b>RSA</b>"` (`L86-87`) — usando el estilo del subtítulo. **No** se lanza excepción, no se avisa al usuario y el layout no cambia de tamaño.
* **Excepciones**: `OSError`/`IOError` de ReportLab al abrir un JPG existente pero corrupto. El punto exacto del fallo (al instanciar el `Image` o al hacer `doc.build`) **no está documentado en el código** ni se verificó en ejecución; ReportLab suele diferir la lectura de la imagen hasta el dibujado.
* **Efectos secundarios**: ninguno (crea flowables en memoria). Cada llamada vuelve a resolver los logos.
* **Nota**: ambos `Image` fijan `width` y `height` explícitos y **no** activan `preserveAspectRatio`, por lo que la imagen se estira al rectángulo 3.2×1.35 cm (UdeC) y 2.2×1.35 cm (RSA) **sin respetar** su relación de aspecto original.

### 6.5 `_tabla_metadatos`

```python
def _tabla_metadatos(pares: Dict[str, str]) -> Table:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `pares` | `Dict[str, str]` | diccionario ordenado (Python 3.7+ preserva inserción) | Claves y valores **ya formateados como texto**; no se convierten ni se truncan |

* **Retorna** un `Table` de 4 columnas (3.5 / 5.2 / 3.5 / 5.2 cm) con **dos pares por fila**, rellenando la segunda mitad con `("", "")` si el número de ítems es impar (`L111-118`). Estilo: claves en negrita con fondo `#F2F5F8`, rejilla 0.4 pt, fuente 8.2 pt, paddings 3.5/3.5/5 (`L121-137`).
* **Excepciones**: con `pares` vacío la tabla queda sin filas; el comportamiento exacto de ReportLab en ese caso **no está documentado en el código** y no se verificó en ejecución (una tabla sin filas no es un caso soportado por `Table`). En la práctica **no ocurre** desde las tres funciones públicas, que siempre añaden al menos 6 métricas.
* **Efectos secundarios**: ninguno.
* **Limitación de layout**: las celdas contienen **cadenas planas, no `Paragraph`**, así que ReportLab **no las envuelve**: un valor más ancho que 5.2 cm (por ejemplo `Ubicación` o `Coordenadas` largas, o `Frecuencia / Duración`) **desborda** la celda en lugar de partirse en varias líneas.

### 6.6 `generar_pdf_acelerograma`

```python
def generar_pdf_acelerograma(
    ruta_pdf: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metricas: MetricasAcelerograma,
    fourier: ResultadoEspectroFourier,
    metadatos_estacion: Dict[str, str],
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_pdf` | `str \| Path` | ruta destino | Se crea el directorio padre; el archivo se sobrescribe |
| `tiempo` | `np.ndarray` | s | Eje X de la figura 1 |
| `acel` | `np.ndarray` | `metricas.unidad_acel` | Primera traza |
| `vel` | `np.ndarray` | `metricas.unidad_vel` | Segunda traza |
| `desp` | `np.ndarray` | `metricas.unidad_desp` | Tercera traza |
| `metricas` | `MetricasAcelerograma` | — | PGA/PGV/PGD/Arias/D5-95 + etiquetas |
| `fourier` | `ResultadoEspectroFourier` | — | Curva P1 vs frecuencia |
| `metadatos_estacion` | `Dict[str, str]` | pares texto | Se copia y se le añaden 6 métricas |

* **Retorna** `Path` del PDF escrito (`L232`).
* **Excepciones**: `OSError`/`PermissionError` al crear el directorio o al escribir (archivo abierto en Acrobat, por ejemplo); excepciones de ReportLab si algún flowable es inválido.
* **Efectos secundarios**: crea directorios padre (`L153`) y **sobrescribe** el PDF destino.
* **Estructura del PDF (1 página esperada, no verificada en ejecución)**:
  1. Encabezado institucional: `"RED SÍSMICA DE ALERTA (RSA) — REPORTE DE ACELEROGRAMA"` + `"Generado el AAAA-MM-DD HH:MM:SS | Acel-RSA Python"` (`L165-168`).
  2. `Spacer` 0.35 cm.
  3. Tabla de metadatos: metadatos de estación (en su orden) + `PGA`, `PGV`, `PGD`, `Intensidad de Arias`, `Duración D5-95`, `Frec. Predominante` (`L172-183`).
  4. `Spacer` 0.35 cm.
  5. Figura 1: 3 ejes apilados con eje X compartido (Aceleración, Velocidad, Desplazamiento), título `"Historias en el Tiempo: Aceleración, Velocidad y Desplazamiento"` (`L187-207`) → imagen 17.2 × 11.5 cm.
  6. `Spacer` 0.25 cm.
  7. Figura 2: `"Espectro de Amplitud de Fourier (Unilateral)"`, X en Hz, Y `|P1(f)|` (`L211-221`) → imagen 17.2 × 5.5 cm.
  8. `Spacer` 0.2 cm + pie de página en 7.5 pt (`L224-230`).
* **Sin** salto de página explícito: si los metadatos crecen, el contenido fluye a una segunda página **sin encabezado ni pie**.
* **No tiene llamadores** en el repositorio.

### 6.7 `generar_pdf_espectro_respuesta`

```python
def generar_pdf_espectro_respuesta(
    ruta_pdf: str | Path,
    espectro: ResultadoEspectroRespuesta,
    unidad_acel: str,
    metadatos_estacion: Dict[str, str],
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_pdf` | `str \| Path` | ruta destino | Se crea el directorio padre |
| `espectro` | `ResultadoEspectroRespuesta` | **no vacío** | Se indexa `periodos_s[0]`, `[-1]` y se aplica `np.max` |
| `unidad_acel` | `str` | texto libre | Se imprime tal cual; **no** se usa para convertir |
| `metadatos_estacion` | `Dict[str, str]` | pares texto | Se copia y se le añaden 6 filas de espectro |

* **Retorna** `Path` del PDF (`L301`).
* **Excepciones**: `IndexError` si `espectro.periodos_s` está vacío (`L265`); `ValueError` de `np.max` sobre arreglo vacío (`L267-269`); `OSError` de escritura.
* **Efectos secundarios**: crea directorios padre y sobrescribe el destino.
* **Estructura (1 página esperada)**:
  1. Encabezado: `"RED SÍSMICA DE ALERTA (RSA) — ESPECTRO DE RESPUESTA ELÁSTICO"` + `"Integración Newmark-Beta (ζ = X.X%) | fecha"` (`L254-257`).
  2. `Spacer` 0.35 cm.
  3. Tabla: metadatos + `Amortiguamiento (ζ)`, `Rango de Períodos`, `Sa Máxima`, `Spa Máxima`, `Sv Máxima`, `Sd Máximo` (`L261-271`).
  4. `Spacer` 0.4 cm.
  5. Figura única con 3 ejes apilados: (a) `Sa` sólida y `Spa` discontinua; (b) `Sv` y `Spv`; (c) `Sd`; X = período natural en s (`L275-296`) → imagen 17.2 × 15.0 cm.
  6. **Sin pie de página.**
* **No tiene llamadores** en el repositorio.

### 6.8 `generar_pdf_completo`

```python
def generar_pdf_completo(
    ruta_pdf: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metricas: MetricasAcelerograma,
    fourier: ResultadoEspectroFourier,
    espectro: ResultadoEspectroRespuesta,
    metadatos_estacion: Dict[str, str],
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_pdf` | `str \| Path` | ruta destino | Se crea el directorio padre |
| `tiempo`, `acel`, `vel`, `desp` | `np.ndarray` | s + unidades de las métricas | Página 1 |
| `metricas` | `MetricasAcelerograma` | — | Tabla de página 1 y unidades de página 2 |
| `fourier` | `ResultadoEspectroFourier` | — | Figura 2 |
| `espectro` | `ResultadoEspectroRespuesta` | **no vacío** | Página 2; se indexa y se aplica `np.max` |
| `metadatos_estacion` | `Dict[str, str]` | pares texto | Página 1 completa; página 2 usa 3 claves |

* **Retorna** `Path` del PDF (`L440`).
* **Excepciones**: las mismas que §6.7 (`IndexError`/`ValueError` si `espectro` está vacío, `OSError` de escritura).
* **Efectos secundarios**: crea directorios padre y sobrescribe el destino.
* **Estructura del PDF — 2 páginas**:
  * **Página 1** (`L332-383`):
    1. Encabezado: `"RED SÍSMICA DE ALERTA (RSA) — REPORTE ACELEROGRÁFICO COMPLETO"` + `"Generado el ... | Acel-RSA Python"`.
    2. `Spacer` 0.3 cm.
    3. Tabla de metadatos: estación + `PGA`, `PGV`, `PGD`, `Intensidad de Arias`, `Duración D5-95`, `Frec. Predominante`.
    4. `Spacer` 0.3 cm.
    5. Figura 1 (3 ejes Acel/Vel/Desp, `figsize` 7.2 × 5.2) → 17.2 × 11.0 cm.
    6. `Spacer` 0.25 cm.
    7. Figura 2 (Fourier, `figsize` 7.2 × 2.4) → 17.2 × 5.3 cm.
    8. `PageBreak()` (`L386`).
  * **Página 2** (`L387-438`):
    9. Encabezado **repetido**: mismo título de espectro que §6.7 + `"Integración Newmark-Beta (ζ = X.X%) | Archivo: <nombre>"` (`L388-392`).
    10. `Spacer` 0.35 cm.
    11. Tabla de **3 filas / 6 pares**: `Estación / Canal`, `Corrección Aplicada`, `Amortiguamiento (ζ)`, `Rango de Períodos`, `Sa Máxima` (con `T` y `f = 1/T`), `Spa Máxima` (`L396-404`). **No** repite ni `Sv` ni `Sd` (a diferencia de §6.7).
    12. `Spacer` 0.35 cm.
    13. Figura 3 con 2 ejes: (a) `Sa`/`Spa` vs **período**; (b) `Sa`/`Spa` vs **frecuencia** `f = 1/T` reordenada ascendentemente con `np.argsort` (`L407-428`) → imagen 17.2 × 14.8 cm.
    14. `Spacer` 0.2 cm + pie de página 7.5 pt (`L431-438`).
* **Presupuesto de altura (estimación, no ejecutada)**: página 1 ≈ 1.5 + 0.3 + ~4.8 (8 filas) + 0.3 + 11.0 + 0.25 + 5.3 ≈ **23.4 cm** sobre 26.9 cm disponibles; página 2 ≈ 1.5 + 0.35 + ~1.8 + 0.35 + 14.8 + 0.2 + 0.5 ≈ **19.5 cm**. Cabe en 2 páginas con ~3 cm de holgura en la página 1.
* **Es la única función usada por la app** (`app_acel_rsa.py:899-903`).

## 7. Fundamento numérico y de composición

Este módulo no resuelve ecuaciones; su "fundamento" es de **composición tipográfica y trazado**. Lo relevante:

### 7.1 Rasterizado de las figuras

Cada figura se dibuja con la API orientada a objetos de Matplotlib (`Figure` + `add_subplot`), se renderiza con `FigureCanvasAgg` y se guarda en un `BytesIO` como **PNG** con `dpi=160` y `bbox_inches="tight"` (`L55-61`). No hay `savefig(..., format="pdf"|"svg")`: el PDF contiene **texto y líneas vectoriales de ReportLab** pero las gráficas son **imágenes de mapa de bits**. El docstring del módulo afirma "formato vectorial de alta calidad" (`L5`); eso es cierto solo para la capa ReportLab (D-01).

Resolución efectiva: una figura de 7.2 in de ancho renderizada a 160 dpi produce ~1152 px; al colocarla en 17.2 cm (6.77 in) la resolución impresa es ≈ 170 dpi. Suficiente para pantalla e impresión normal, insuficiente para ampliación.

### 7.2 Escalado de las imágenes y distorsión de aspecto

`Image(buf, width=..., height=...)` fija **ambas** dimensiones; ReportLab escala el PNG para llenar ese rectángulo. Como `bbox_inches="tight"` recorta el lienzo, la relación de aspecto del PNG no coincide con la del rectángulo destino:

| Imagen | `figsize` (in) | Aspecto origen | Rectángulo destino | Aspecto destino | Distorsión horizontal |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Figura 1 (acelerograma) | 7.2 × 5.4 | 1.333 | 17.2 × 11.5 cm | 1.496 | ≈ +12 % de estiramiento |
| Figura 2 (Fourier) | 7.2 × 2.5 | 2.880 | 17.2 × 5.5 cm | 3.127 | ≈ +9 % |
| Figura del espectro | 7.2 × 6.8 | 1.059 | 17.2 × 15.0 cm | 1.147 | ≈ +8 % |
| Figura 1 del completo | 7.2 × 5.2 | 1.385 | 17.2 × 11.0 cm | 1.564 | ≈ +13 % |
| Figura 3 del completo | 7.2 × 6.4 | 1.125 | 17.2 × 14.8 cm | 1.162 | ≈ +3 % |

Las cifras de "aspecto destino" son exactas (ancho/alto en cm); la distorsión real depende además de cuánto recorte `tight`, por lo que las cifras de la última columna son **estimaciones** (no verificadas en ejecución, prohibido ejecutar Python en esta sesión).

### 7.3 Orden y fusión de los metadatos

En las tres funciones se hace `datos = dict(metadatos_estacion)` y luego `datos.update({...})` con las métricas calculadas (`L172-182`, `L261-271`, `L340-350`). Consecuencias:

* Se preserva el **orden de inserción** del diccionario del llamador y las métricas quedan al final.
* Si el llamador entrega una clave con el mismo nombre que una métrica (`"PGA"`, `"PGV"`, `"PGD"`, `"Intensidad de Arias"`, `"Duración D5-95"`, `"Frec. Predominante"`, `"Amortiguamiento (ζ)"`, `"Rango de Períodos"`, `"Sa Máxima"`, `"Spa Máxima"`), **la métrica pisa el valor del llamador** sin aviso.
* La tabla no ordena alfabéticamente ni agrupa: el resultado depende del orden de inserción.

### 7.4 Conversión período ↔ frecuencia (página 2 del completo)

`frec_resp = 1.0 / np.maximum(espectro.periodos_s, 1e-6)` (`L407`) evita la división por cero, y `orden_f = np.argsort(frec_resp)` (`L408`) reordena para que el eje de frecuencia sea ascendente. El pico se reporta como `frec_sa_max = 1.0 / espectro.periodo_sa_max_s` **solo si** `periodo_sa_max_s > 0`, y `0.0` en caso contrario (`L395`).

### 7.5 Ausencia de cálculo

No hay promediado, suavizado, decimación ni interpolación de las series: se grafican los arreglos tal como llegan. Un registro de 200 000 muestras se dibuja completo en 17.2 cm (≈ 11 600 muestras por cm de ancho), lo que produce un trazo denso pero no altera los datos.

## 8. Ejemplos de uso

### 8.1 Uso real desde la aplicación

```python
# app_acel_rsa.py:892-905
if self.metricas_actuales is None or self.fourier_actual is None or self.espectro_resp_actual is None:
    return
base = self._nombre_base_estandar()                 # <ESTACION>_AAAAMMDD_hhmmss
ruta_pdf, _ = QFileDialog.getSaveFileName(
    self, "Guardar Reporte PDF Completo", f"{base}_rep.pdf", "PDF (*.pdf)")
if not ruta_pdf:
    return
generar_pdf_completo(
    ruta_pdf,
    self.tiempo_actual, self.acel_proc, self.vel_proc, self.desp_proc,
    self.metricas_actuales, self.fourier_actual, self.espectro_resp_actual,
    self._construir_metadatos_pdf(),
)
```

### 8.2 Generación por script (sin PyQt5)

```python
from pathlib import Path
import numpy as np
from procesamiento_acel import (
    corregir_linea_base_spline_rsa, calcular_metricas_acelerograma,
    espectro_fourier, espectro_respuesta_newmark,
)
from reporte_pdf_acel import generar_pdf_completo

fs, dt = 200.0, 1.0 / 200.0
acel = np.loadtxt("evento.001")                      # gal
a, v, d = corregir_linea_base_spline_rsa(acel, dt)
t = np.arange(a.size) / fs

metricas = calcular_metricas_acelerograma(a, v, d, dt, unidad_acel="gal")
fourier  = espectro_fourier(a, fs)
espectro = espectro_respuesta_newmark(a, dt, amortiguamiento=0.05)

meta = {
    "Archivo": "evento.001",
    "Canal": "Ch 1 (EZ)",
    "Corrección Línea Base": "Estándar RSA (Spline orden 5, 2.50 s, sin filtro)",
    "Estación": "CUENCA (S/N 1234)",
    "Inicio Evento": "2026-12-05 13:48:53",
}

ruta = generar_pdf_completo(
    Path("salida/evento_rep.pdf"), t, a, v, d, metricas, fourier, espectro, meta)
print(ruta)
```

### 8.3 Reportes individuales

```python
from reporte_pdf_acel import generar_pdf_acelerograma, generar_pdf_espectro_respuesta

generar_pdf_acelerograma("salida/acel.pdf", t, a, v, d, metricas, fourier, meta)
generar_pdf_espectro_respuesta("salida/espectro.pdf", espectro, "gal", meta)
```

### 8.4 Ayudantes por separado (composición de un reporte propio)

```python
from reportlab.platypus import SimpleDocTemplate, Spacer
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reporte_pdf_acel import _crear_encabezado_pdf, _tabla_metadatos

doc = SimpleDocTemplate("salida/custom.pdf", pagesize=A4,
                        leftMargin=1.8*cm, rightMargin=1.8*cm,
                        topMargin=1.4*cm, bottomMargin=1.4*cm)
elementos = [
    _crear_encabezado_pdf("MI TÍTULO", "subtítulo"),
    Spacer(1, 0.3*cm),
    _tabla_metadatos({"Clave": "Valor", "Otra": "123"}),
]
doc.build(elementos)
```

## 9. Riesgos, limitaciones y deuda técnica

### 9.1 Discrepancias detectadas (no corregidas)

* **D-01 — "formato vectorial" no es exacto.** El docstring (`L5`) promete "formato vectorial de alta calidad"; las gráficas se embeben como **PNG raster** a 160 dpi (`L55-61`). Texto, tablas y líneas del encabezado sí son vectoriales.
* **D-02 — distorsión de aspecto silenciosa.** `Image(..., width=..., height=...)` con PNG recortado por `bbox_inches="tight"` estira las figuras entre 3 % y 13 % (§7.2). No hay `preserveAspectRatio` ni cálculo de alto a partir del ancho.
* **D-03 — las dos funciones públicas "individuales" no son las que usa la app.** `generar_pdf_acelerograma` y `generar_pdf_espectro_respuesta` son código sin llamadores; la app solo consume `generar_pdf_completo`. Se mantienen como réplica de `ReporteAcel.m`/`RepSpecAcel.m`.
* **D-04 — "2 páginas" no está garantizado.** El docstring de `generar_pdf_completo` (`L316`) promete 2 páginas, pero el paginado depende de la altura real de la tabla de metadatos: con un diccionario de estación grande, la página 1 desborda y el `PageBreak` fijo empuja el espectro a la página 3. No hay control de `KeepTogether` ni de número de páginas.
* **D-05 — `ζ` puede no representarse.** Los textos incluyen el carácter griego `ζ` (`L256`, `L264`, `L390`, `L399`) y se dibujan con las fuentes estándar Helvetica (WinAnsiEncoding), que **no** incluye letras griegas. ReportLab no carga ninguna TTF con griego en este módulo. *No verificable sin ejecutar (prohibido en esta sesión): verificar visualmente que "ζ" no aparece como recuadro/glifo ausente.*
* **D-06 — inconsistencia de parámetros entre las tres funciones.** `generar_pdf_espectro_respuesta` recibe `unidad_acel` explícito; `generar_pdf_completo` no lo recibe y toma `metricas.unidad_acel`. Dos formas de hacer lo mismo.
* **D-07 — contenido de la página 2 incompleto respecto de §6.7.** El reporte completo no incluye `Sv`, `Spv` ni `Sd` en la tabla de la página 2 (solo `Sa` y `Spa`), aunque sí los dibuja; §6.7 sí los tabula. Divergencia de información entre ambos reportes.
* **D-08 — metadatos del PDF ausentes.** No se pasan `title`, `author`, `subject` ni `creator` a `SimpleDocTemplate`; el PDF queda con metadatos vacíos o genéricos de ReportLab. Tampoco hay numeración de páginas ni `onPage`/`onFirstPage`.

### 9.2 Riesgos de ejecución

1. **`espectro` vacío** → `IndexError` en `periodos_s[0]` (`L265`, `L400`) y `ValueError` en `np.max` (`L267-269`, `L402`). La app no lo comprueba: solo verifica que el objeto no sea `None` (`app_acel_rsa.py:893`). Si `espectro_respuesta_newmark` devolvió la dataclass vacía (señal con `n < 2`), el PDF falla con una excepción no capturada en `generar_reporte_pdf_completo`.
2. **Arreglos de longitudes distintas** entre `tiempo`, `acel`, `vel`, `desp`: Matplotlib lanza `ValueError` si `x` e `y` no coinciden. No hay validación previa.
3. **Logos corruptos**: si `LogoUdeC-H.jpg` o `LogoRSA.jpg` existieran pero estuvieran dañados, el fallo se manifiesta durante la construcción del documento y se propaga fuera de la función (la lectura de la imagen no está envuelta en `try`). El punto exacto (al instanciar el flowable o en `doc.build`) **no está documentado en el código** ni se verificó en ejecución.
4. **Logos con selección no determinista**: `rglob` devuelve los archivos en orden del sistema de archivos; si en el futuro hubiera **dos** copias con el mismo nombre en subcarpetas distintas de `original_matlab`, se usaría la primera encontrada, sin criterio documentado.
5. **Búsqueda de logos en cada encabezado**: dos recorridos completos del árbol por documento en `generar_pdf_completo`; en un lote de cientos de PDF esto añade E/S evitable (no hay caché).
6. **Desbordamiento de texto en la tabla**: valores largos en celdas de 5.2 cm no se envuelven (§6.5) y pueden solaparse con la columna siguiente. `Ubicación` y `Coordenadas` del `.EVT` son los candidatos más probables.
7. **Archivo destino abierto** (Adobe Acrobat en Windows) → `PermissionError` al escribir; no hay reintento ni mensaje específico en el módulo (la app tampoco lo captura).
8. **Reproducibilidad**: el subtítulo incluye `datetime.now()` (`L167`, `L256`, `L335`), por lo que dos ejecuciones con los mismos datos producen PDFs distintos (hash diferente). Impide comparaciones byte a byte en pruebas.
9. **Zona horaria**: se usa la hora local del sistema sin indicar zona ni `UTC`; el texto "Generado el ..." no lo aclara.
10. **Memoria**: cada figura se rasteriza a un `BytesIO` que queda vivo hasta que `doc.build` termina de consumirlo; con 3 figuras de 7.2 in a 160 dpi son unos pocos MB, aceptable.
11. **Fuentes**: Helvetica no cubre `ζ` (D-05) y tampoco garantiza otros símbolos no latinos que pudieran llegar desde `metadatos_estacion` (p. ej. nombres con alfabeto no latino): se renderizarían mal sin aviso.
12. **Sin paginación ni cabecera repetida**: si un reporte se parte en 2 páginas, la segunda no tiene encabezado institucional (en las funciones individuales) ni número de página.

### 9.3 Deuda técnica

* Tres constructores de documento con bloques de `SimpleDocTemplate`, tabla de metadatos y figuras **duplicados** (`L155-232`, `L245-301`, `L323-440`): no hay una función interna que arme el "esqueleto" del reporte. Cualquier cambio de márgenes o de estilo debe replicarse en tres sitios.
* Las etiquetas de las métricas están **hardcodeadas en español** en tres lugares distintos (`L175-181`, `L343-349`, `L399-402`).
* No hay pruebas ni *golden files*: el módulo no tiene `tests/` dentro de `acel_rsa/` y la generación de PDF no se puede comparar byte a byte por el timestamp.
* Los ayudantes `_crear_encabezado_pdf` y `_tabla_metadatos` aceptan marcado `Paragraph` en los textos pero no lo advierten; pasar `<` o `&` sin escapar desde metadatos de estación rompería el parseo de ReportLab (no hay escapado de `metadatos_estacion`).
* El módulo depende de que `original_matlab/` exista en el árbol de instalación; si la app se distribuye sin esa carpeta, los reportes salen con texto en lugar de logos y nadie lo nota (no hay log ni aviso).

## 10. Checklist de verificación

### 10.1 Cobertura de definiciones

```powershell
# 7 coincidencias esperadas: 4 funciones privadas + 3 publicas; 0 clases
Select-String -Path 'C:\Proyectos\rsa_sismologia\acel_rsa\src\reporte_pdf_acel.py' `
  -Pattern '^(class |def )|^    def ' | ForEach-Object { "$($_.LineNumber): $($_.Line.Trim())" }
```

Resultado esperado (verificado en esta sesión):

```
47: def _buscar_logos_rsa(...)
55: def _renderizar_figura_png(...)
64: def _crear_encabezado_pdf(...)
108: def _tabla_metadatos(...)
141: def generar_pdf_acelerograma(...)
235: def generar_pdf_espectro_respuesta(...)
304: def generar_pdf_completo(...)
```

Sin coincidencias para `^class ` (el módulo no define clases). Los 7 símbolos están documentados en §6.

### 10.2 Contratos

* [ ] Las tres funciones públicas devuelven `Path` y crean el directorio padre.
* [ ] `generar_pdf_completo` emite **un** `PageBreak` (entre página 1 y 2).
* [ ] Los encabezados se construyen con `_crear_encabezado_pdf` y reciben título + subtítulo.
* [ ] La tabla de metadatos tiene siempre 4 columnas y pares completos (relleno `("", "")`).
* [ ] El orden de las claves es el del diccionario de entrada + las métricas al final.

### 10.3 Estructura del PDF

* [ ] Página 1 del completo: encabezado, tabla, figura de 3 trazas, figura de Fourier.
* [ ] Página 2 del completo: encabezado repetido, tabla de 6 pares, figura Sa/Spa vs T y vs f, pie de página.
* [ ] `generar_pdf_acelerograma`: encabezado, tabla, 3 trazas, Fourier, pie; **sin** salto forzado.
* [ ] `generar_pdf_espectro_respuesta`: encabezado, tabla, 3 ejes de espectros; **sin** pie.
* [ ] Ningún documento lleva numeración de páginas ni metadatos PDF.

### 10.4 Logos y degradación

* [ ] Con `original_matlab/LogoUdeC-H.jpg` y `LogoRSA.jpg` presentes → se insertan las imágenes (estado actual del checkout).
* [ ] Renombrando ambos archivos → aparecen los textos `U. Cuenca` y `RSA`, sin excepción.
* [ ] Eliminando o renombrando `original_matlab/` → `_buscar_logos_rsa` devuelve `(None, None)` y el PDF se genera igual.
* [ ] Los `Image` fuerzan 3.2×1.35 cm y 2.2×1.35 cm (aspecto no preservado).

### 10.5 Manejo de errores

* [ ] `espectro` con `periodos_s` vacío → `IndexError` en §6.7/§6.8 (no capturado).
* [ ] `tiempo` y `acel` de longitudes distintas → `ValueError` de Matplotlib.
* [ ] `ruta_pdf` en carpeta inexistente → se crea; en carpeta protegida → `PermissionError`.
* [ ] `metadatos_estacion` vacío → la tabla sigue teniendo 3 filas (solo métricas).

### 10.6 Verificación estática

* [ ] El diagrama Mermaid de §2 renderiza (labels entre comillas, sin paréntesis ni `#` sin comillas).
* [ ] `import reporte_pdf_acel` funciona con `src` en `sys.path` (requiere ReportLab y Matplotlib; **no** requiere PyQt5).
* [ ] Las tres constantes de color existen y son `reportlab.lib.colors.HexColor`.
* [ ] No se usa `pyplot` en ningún punto (no hay estado global de Matplotlib).
