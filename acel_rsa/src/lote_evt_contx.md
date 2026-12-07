---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/lote_evt.py
temas: [lote_evt, evt, catalogos_rsa, excel, pandas, renombrado, inventario_estaciones, pga, procesamiento_batch, matlab]
generado: 2026-12-05
---

# `lote_evt.py` — Contexto Técnico

> Procesamiento en lote de archivos `.EVT`: calcula PGA por canal, cruza cada evento contra el catálogo sísmico `CatalogosRSA.xlsx`, produce el inventario de estaciones y propone (o aplica) el renombrado estandarizado `<STN>_<YYYYMMDD_HHMMSS>.EVT`.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\lote_evt.py`
**LOC**: 265 | **Lenguaje**: Python 3.9 | **Dependencias**: `dataclasses`, `datetime`, `pathlib`, `typing`, `pandas`; `kinemetrics_evt` (`GRAVEDAD_CUENCA_GAL`, `RegistroEVT`, `leer_evt`); `openpyxl` (implícita al escribir `.xlsx`)
**Tipo**: biblioteca importable (sin `main()` ni CLI propio)

---

## 1. Propósito y alcance

El módulo es la traducción a Python puro de tres utilidades MATLAB del flujo histórico de la RSA (declaradas en el *docstring*, líneas 5-8):

| Origen MATLAB | Función Python |
|---|---|
| `ProcesaAcel.m` / `Read_Data_File_evt.m` | `procesar_lote_evt()` |
| `ref_id_estacion_evt.m` | `generar_diccionario_estaciones()` |
| `RenombrarEVT.m` | `renombrar_archivos_evt()` |

Sustituye la dependencia de `KW2ASC32.exe` / `KWPHF32.exe` por `leer_evt()` de `kinemetrics_evt.py`.

**Dentro del alcance**: recorrido recursivo de un árbol de directorios, lectura de cada `.EVT`, cálculo de un pico de aceleración por archivo, emparejamiento temporal con un catálogo Excel/CSV, exportación tabular (`.xlsx`/`.csv`), inventario de estaciones y renombrado.

**Fuera del alcance (no implementado)**: corrección de línea base o de respuesta instrumental, filtrado, deduplicación por SHA-1, corrección de *reset* a 1980, homologación de códigos de estación, escritura de MiniSEED, validación de estación contra catálogo oficial y contraste con los directorios `DIA/`. Esas responsabilidades viven en `gestor_lote_evt.py`.

**Estado de integración**: `lote_evt.py` **no es importado por ningún otro módulo** de `acel_rsa/src` (grep de `lote_evt` en el paquete solo devuelve coincidencias dentro del propio archivo, su nombre y `app_acel_rsa.py` línea 852, que es un literal `"resumen_lote_evt.csv"`). La aplicación `app_acel_rsa.py` importa `gestor_lote_evt`, no este módulo: `lote_evt.py` es hoy una **biblioteca huérfana de uso manual/CLI externo**. Ver §8.

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    A["directorio_raiz"] --> B["rglob('*') filtrando sufijo .evt"]
    A2["ruta_catalogo_rsa"] --> C["cargar_catalogo_rsa()"]
    C --> D["_extraer_timestamps_catalogo()"]
    D --> E["eventos_cat: List[Tuple[datetime, str, float]]"]
    B --> F["procesar_lote_evt()"]
    F --> G["leer_evt() (kinemetrics_evt.py)"]
    G --> H["RegistroEVT"]
    H --> I["PGA por canal: max(abs(gales - media))"]
    E --> J["_buscar_en_catalogo()"]
    I --> K["FilaEventoProcesado"]
    J --> K
    K --> L["pandas.DataFrame"]
    L --> M["EventosProcesados.xlsx o .csv"]
    L --> N["generar_diccionario_estaciones()"]
    N --> O["Estaciones.xlsx o .csv"]
    B --> P["renombrar_archivos_evt()"]
    P --> Q["plan List[Tuple[origen, destino]]"]
    Q --> R["rename() solo si ejecutar=True"]
```

**Flujo de `procesar_lote_evt` (líneas 118-205)**

1. Valida `raiz.is_dir()` → `NotADirectoryError`.
2. `sorted(raiz.rglob("*"))` filtrando `is_file()` y `suffix.lower() == ".evt"` (case-insensitive).
3. Si `ruta_catalogo_rsa` es verdadero: carga el catálogo y extrae las tuplas de tiempo. Si la ruta no existe, `cargar_catalogo_rsa` devuelve un `DataFrame` vacío y **no se informa nada**.
4. Itera los archivos invocando `callback_progreso(idx, total, nombre)` **antes** de leer (idx 1-based).
5. Por archivo, dentro de `try/except Exception`: `leer_evt`, cálculo de PGA multicanal, búsqueda en catálogo, construcción de `FilaEventoProcesado` y `filas.append(fila.__dict__)`.
6. Al final: `pd.DataFrame(filas)` y escritura opcional (solo si el DataFrame no está vacío).

**Flujo de `renombrar_archivos_evt` (líneas 241-265)**

1. **No** valida que `directorio_raiz` sea un directorio (a diferencia de `procesar_lote_evt`).
2. Por cada `.evt` ordenado: `leer_evt`, deriva `stn` y `ts`, calcula `destino`.
3. Si `destino != ruta_evt`, añade el par al plan y, solo con `ejecutar=True` y `not destino.exists()`, ejecuta `ruta_evt.rename(destino)`.
4. Cualquier excepción por archivo se descarta con `except Exception: continue`.
5. Retorna **el plan**, no el conjunto realmente renombrado.

---

## 3. Dependencias

| Dependencia | Uso concreto | Acoplamiento |
|---|---|---|
| `pandas` | `read_excel`/`read_csv`, `to_datetime`, `to_numeric`, `DataFrame`, `to_excel`/`to_csv` | Obligatoria a nivel de import; sin *fallback*. |
| `openpyxl` | Motor de `read_excel` y `to_excel` para `.xlsx` | **Implícita**: no se declara ni se captura su `ImportError`; `read_excel` sin `engine=` deja que pandas lo resuelva. |
| `kinemetrics_evt.leer_evt` | Lectura binaria de cada `.EVT` (`motor="kw_re"` por defecto) | Contrato: devuelve `RegistroEVT` con `canales: Dict[int, InfoCanalEVT]`. |
| `kinemetrics_evt.RegistroEVT` | Anotación de tipo local (`reg: RegistroEVT = leer_evt(...)`) | Solo *type hint*; no se instancia. |
| `kinemetrics_evt.GRAVEDAD_CUENCA_GAL` | Default de `gravedad_gal` en `procesar_lote_evt` (978.2158014 gal) | **Distinto** del default de `InfoCanalEVT.obtener_gales()` (981.0 gal). Ver §8. |
| `dataclasses` / `pathlib` / `datetime` / `typing` | Estructura de la fila, rutas, marcas de tiempo, tipos | Estándar. |

**Nota de empaquetado**: imports absolutos (`from kinemetrics_evt import ...`), por lo que requiere `acel_rsa/src` en `sys.path`. No hay imports relativos ni uso de `src/__init__.py`.

---

## 4. Contratos de datos

### 4.1 Catálogo `CatalogosRSA.xlsx` — esquema detectado heurísticamente

No existe un esquema fijo ni constantes con nombres de columna: la localización de campos es **por coincidencia de subcadena** sobre el nombre en minúsculas y recortado (`cols_lower = {str(c).lower().strip(): c}`), tomando **la primera columna en el orden del DataFrame** que cumpla la condición.

| Rol | Condición de detección (en este orden de evaluación) | Comportamiento si falta |
|---|---|---|
| Fecha | primera columna cuyo nombre contenga `"fecha"`, `"date"` o `"time"` | Sin columna de fecha → `_extraer_timestamps_catalogo` devuelve `[]` y el cruce queda desactivado en silencio. |
| Hora | primera columna cuyo nombre contenga `"hora"` o `"hour"` | Se usa la columna de fecha sola. |
| Magnitud | primera columna cuyo nombre contenga `"mag"`, `"ml"` o `"mw"` | `magnitud_catalogo = None` para todos los eventos. |
| Identificador / etiqueta | primera columna cuyo nombre contenga `"id"`, `"evento"` o `"codigo"` | Se sintetiza `CAT-{índice+1}`. |

**Reglas de combinación fecha+hora** (líneas 70-74):

```text
si existe col_hora y col_hora != col_fecha:
    texto = str(df[col_fecha]).strip() + " " + str(df[col_hora]).strip()
    fechas = pd.to_datetime(texto, errors="coerce")
si no:
    fechas = pd.to_datetime(df[col_fecha], errors="coerce")
```

- No se pasa `dayfirst`, `format` ni `utc`: la interpretación `dd/mm/aaaa` vs `mm/dd/aaaa` queda a criterio heurístico de pandas.
- Las filas con `NaT` se descartan (`validos = fechas.notna()`).
- El resultado es una lista de tuplas `(datetime_naive, etiqueta_str, magnitud_float_o_None)`.
- Si la columna de magnitud no es numérica, `pd.to_numeric(..., errors="coerce")` produce `NaN` → `None` por fila, sin aviso.

**Formatos de archivo aceptados por `cargar_catalogo_rsa`**

| Extensión | Lector | Codificación / hoja |
|---|---|---|
| `.csv` (cualquier caso) | `pd.read_csv(ruta, encoding="latin-1")` | latin-1 fija |
| cualquier otra | `pd.read_excel(ruta)` | **solo la primera hoja** (no se pasa `sheet_name`) |

Si el archivo **no existe**, retorna `pd.DataFrame()` vacío (no lanza excepción).

### 4.2 `FilaEventoProcesado` — 19 campos (16 obligatorios + 3 con default)

| # | Campo | Tipo | Origen en `RegistroEVT` | Transformación |
|---|---|---|---|---|
| 1 | `archivo` | `str` | — | `ruta_evt.name` |
| 2 | `ruta_completa` | `str` | — | `str(ruta_evt)` |
| 3 | `station_id` | `str` | `station_id` | directo |
| 4 | `numero_serie` | `int` | `numero_serie` | directo |
| 5 | `instrumento` | `str` | `instrumento` | directo |
| 6 | `comentario` | `str` | `comentario` | directo |
| 7 | `fecha_inicio` | `str` | `tiempo_inicio` | `strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]` (ms) |
| 8 | `fecha_disparo` | `str` | `tiempo_disparo` | idem |
| 9 | `frecuencia_hz` | `float` | `frecuencia_muestreo` | directo |
| 10 | `duracion_s` | `float` | `duracion_seg` | `round(..., 3)` |
| 11 | `canales` | `str` | `canales_seleccionados` | `",".join(str(c))` |
| 12 | `pga_max_gal` | `float` | calculado | `round(..., 5)` |
| 13 | `canal_pga_max` | `str` | calculado | `f"Ch{num} ({chan_id})"` |
| 14 | `latitud` | `float` | `latitud` | `round(..., 6)` |
| 15 | `longitud` | `float` | `longitud` | `round(..., 6)` |
| 16 | `elevacion_m` | `float` | `elevacion_m` | `round(..., 1)` |
| 17 | `evento_catalogo_match` | `str` | catálogo | default `""` |
| 18 | `magnitud_catalogo` | `Optional[float]` | catálogo | default `None` |
| 19 | `diferencia_tiempo_s` | `Optional[float]` | catálogo | default `None`; `round(diff, 2)` |

Al serializar con `fila.__dict__`, el orden de columnas del DataFrame/Excel es exactamente el de la tabla.

### 4.3 Regla de cálculo del PGA (líneas 154-163)

```text
para cada canal ch de reg.canales:
    gales = ch.obtener_gales(bits_ad=reg.bits_ad, gravedad_gal=gravedad_gal)
    gales_sin_media = gales - mean(gales)
    pico = max(abs(gales_sin_media))
    si pico >= pga_max: pga_max = pico ; ch_max = f"Ch{n} ({chan_id})"
```

- Es un **pico de la señal con la media removida** (equivalente a PGA instrumental), **no** el máximo de cuentas crudas que reporta `KW2CNTS32 -G`.
- `bits_ad` se toma de la cabecera del `.EVT` (normalmente 24) y la gravedad del default de la función (**978.2158014 gal**, Cuenca).
- En empates gana **el último** canal evaluado (`>=`), por lo que el `canal_pga_max` reportado no es necesariamente el primero con ese valor.
- Canales con `gales.size == 0` se omiten; si ninguno tiene datos, `pga_max = 0.0` y `canal_pga_max = ""`.

### 4.4 Reglas de búsqueda temporal (`_buscar_en_catalogo`, líneas 98-115)

| Aspecto | Comportamiento |
|---|---|
| Consulta | `dt_evt = reg.tiempo_disparo` (instante de *trigger*, no de inicio de registro) |
| Métrica | `abs((dt_evt - dt_c).total_seconds())` sobre `datetime` **naive** |
| Selección | mínimo global sobre toda la lista; empate → primera ocurrencia (`<` estricto) |
| Tolerancia | inclusiva: `mejor_diff <= tolerancia_seg` (default `120.0` s) |
| Retorno | `(etiqueta, magnitud, round(diff, 2))` si hay match; `("", None, None)` si no |
| Coste | O(n) por evento → O(archivos × eventos_cat) |
| Filtros adicionales | **ninguno**: no se filtra por estación, profundidad, magnitud ni región |

### 4.5 Reglas de renombrado (`renombrar_archivos_evt`, líneas 241-265)

| Regla | Detalle |
|---|---|
| Patrón | `<STN>_<YYYYMMDD_HHMMSS>.EVT` |
| Marca de tiempo | `reg.tiempo_inicio.strftime("%Y%m%d_%H%M%S")` — **inicio de registro**, no `tiempo_disparo` |
| `STN` | `(reg.station_id or "SIN_STN").strip().replace(" ", "_")` (sin límite de longitud, sin sanitizar caracteres inválidos de Windows) |
| Directorio destino | el mismo del origen (`ruta_evt.with_name(...)`), sin crear carpetas |
| Extensión | forzada a `.EVT` en mayúsculas |
| Idempotencia | si `destino == ruta_evt` no se añade al plan → una segunda ejecución no produce cambios |
| Colisión | si `destino.exists()` el renombrado **se omite en silencio** (no se registra en el plan ni en ningún log) |
| Modo | `ejecutar=False` por defecto → *dry-run*: solo devuelve el plan |
| Errores | cualquier excepción durante `leer_evt` o `rename` se traga con `continue` |

### 4.6 Salidas en disco

| Artefacto | Condición | Formato |
|---|---|---|
| `archivo_excel_salida` con sufijo `.xlsx` | `df` no vacío | `to_excel(index=False, sheet_name="EventosProcesados")` |
| `archivo_excel_salida` con otro sufijo | `df` no vacío | `to_csv(index=False, encoding="utf-8")` |
| `archivo_salida` del diccionario, `.xlsx` | `df` no vacío | `to_excel(index=False, sheet_name="Estaciones")` |
| `archivo_salida` del diccionario, otro sufijo | `df` no vacío | `to_csv(index=False, encoding="utf-8")` |

Ambas funciones crean el directorio padre con `mkdir(parents=True, exist_ok=True)` y **sobrescriben** el archivo si ya existe. Si `df` está vacío, **no se escribe nada** y no se informa.

---

## 5. API — Clases

### 5.1 `FilaEventoProcesado` (`@dataclass`, línea 22)

DTO plano (sin métodos, sin propiedades, sin validación) que representa una fila del reporte de lote. Sus 19 campos se describen en §4.2. Se serializa vía `__dict__`, por lo que **añadir, quitar o reordenar campos cambia el esquema del Excel/CSV de salida** que consumen los operadores.

- No hay `__post_init__`: no se valida coherencia (p. ej. `pga_max_gal` negativo, fechas vacías).
- No hay defaults para los 16 primeros campos → la construcción exige los 16 argumentos posicionales o por nombre.

---

## 6. API — Funciones

### 6.1 Firmas literales (verbatim, líneas 46-265)

```python
def cargar_catalogo_rsa(ruta_catalogo: str | Path) -> pd.DataFrame:
def _extraer_timestamps_catalogo(df_cat: pd.DataFrame) -> List[Tuple[datetime, str, Optional[float]]]:
def _buscar_en_catalogo(
    dt_evt: datetime,
    eventos_cat: List[Tuple[datetime, str, Optional[float]]],
    tolerancia_seg: float = 120.0,
) -> Tuple[str, Optional[float], Optional[float]]:
def procesar_lote_evt(
    directorio_raiz: str | Path,
    archivo_excel_salida: Optional[str | Path] = None,
    ruta_catalogo_rsa: Optional[str | Path] = None,
    tolerancia_catalogo_seg: float = 120.0,
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
    callback_progreso: Optional[Callable[[int, int, str], None]] = None,
) -> Tuple[pd.DataFrame, List[str]]:
def generar_diccionario_estaciones(
    directorio_raiz: str | Path,
    archivo_salida: Optional[str | Path] = None,
) -> pd.DataFrame:
def renombrar_archivos_evt(
    directorio_raiz: str | Path,
    ejecutar: bool = False,
) -> List[Tuple[Path, Path]]:
```

### 6.2 Tabla de funciones

| # | Función | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| 1 | `cargar_catalogo_rsa` | `ruta_catalogo: str \| Path` | `pd.DataFrame` (vacío si no existe el archivo) | `ImportError` si falta `openpyxl`; `pandas.errors.*` (p. ej. `ParserError`) en CSV malformado; `ValueError`/`OSError` de Excel corrupto | Lectura de disco; ninguno de escritura |
| 2 | `_extraer_timestamps_catalogo` | `df_cat: pd.DataFrame` | `List[Tuple[datetime, str, Optional[float]]]`; `[]` si `df_cat` es `None`, vacío o sin columna de fecha | `TypeError` si alguna celda de fecha es un objeto no convertible e `errors="coerce"` no lo cubre (caso raro); `ValueError` en `pd.to_datetime` con formatos mezclados | Ninguno (puro sobre el DataFrame) |
| 3 | `_buscar_en_catalogo` | `dt_evt: datetime`, `eventos_cat: List[Tuple[datetime, str, Optional[float]]]`, `tolerancia_seg: float = 120.0` | `Tuple[str, Optional[float], Optional[float]]` | `TypeError` si `dt_evt` y `dt_c` mezclan *naive* y *aware* | Ninguno (puro) |
| 4 | `procesar_lote_evt` | `directorio_raiz`, `archivo_excel_salida=None`, `ruta_catalogo_rsa=None`, `tolerancia_catalogo_seg=120.0`, `gravedad_gal=GRAVEDAD_CUENCA_GAL`, `callback_progreso=None` | `Tuple[pd.DataFrame, List[str]]` (`errores` con `"archivo: mensaje"`) | `NotADirectoryError` si la raíz no es directorio; **excepciones por archivo se capturan** y van a `errores`; `OSError`/`PermissionError` al escribir la salida | Recorre y lee todos los `.EVT`; invoca el callback N veces; escribe `.xlsx`/`.csv` si se indica y hay filas |
| 5 | `generar_diccionario_estaciones` | `directorio_raiz`, `archivo_salida=None` | `pd.DataFrame` con 7 columnas únicas | Las de `procesar_lote_evt` (llamada interna) | **Relee todo el árbol** (llama a `procesar_lote_evt` completo) y descarta la lista de errores; escribe la salida |
| 6 | `renombrar_archivos_evt` | `directorio_raiz`, `ejecutar: bool = False` | `List[Tuple[Path, Path]]` (plan origen→destino) | **Ninguna propagada**: todo error por archivo se ignora con `continue`; una raíz inexistente devuelve `[]` | Con `ejecutar=True` renombra archivos en disco (operación **no transaccional**) |

### 6.3 Detalle del callback de progreso

`callback_progreso(idx: int, total: int, nombre: str)` se invoca al inicio de cada iteración, con `idx` 1-based (el último vale `total`) y `nombre` = `ruta_evt.name`. Si el callback lanza una excepción, **no** está protegido: aborta todo el lote (la llamada está fuera del `try`).

### 6.4 Composición interna

- `generar_diccionario_estaciones` → `procesar_lote_evt(directorio_raiz)` con valores por defecto (sin catálogo, sin salida): **lee el árbol dos veces** si el llamador ya había procesado el lote.
- `procesar_lote_evt` → `cargar_catalogo_rsa` → `_extraer_timestamps_catalogo` (una sola vez, antes del bucle).
- `procesar_lote_evt` → `_buscar_en_catalogo` (una vez por archivo, solo si `eventos_cat` no está vacía).
- `renombrar_archivos_evt` **no** reutiliza `procesar_lote_evt`: hace su propio `rglob` + `leer_evt`.

---

## 7. Ejemplos de uso

**7.1 Procesar un lote completo con catálogo y salida Excel**

```python
from lote_evt import procesar_lote_evt

df, errores = procesar_lote_evt(
    r"D:\RSA\lotes\2024-01-15",
    archivo_excel_salida=r"D:\RSA\salidas\EventosProcesados.xlsx",
    ruta_catalogo_rsa=r"D:\RSA\catalogos\CatalogosRSA.xlsx",
    tolerancia_catalogo_seg=120.0,
)
print(df.shape)
for e in errores:
    print("ERROR:", e)
```

**7.2 Con callback de progreso para una GUI o consola**

```python
def progreso(idx, total, nombre):
    print(f"[{idx}/{total}] {nombre}")

df, errores = procesar_lote_evt(r"D:\RSA\lotes\2024-01-15", callback_progreso=progreso)
```

**7.3 Inventario de estaciones (diccionario)**

```python
from lote_evt import generar_diccionario_estaciones

df_est = generar_diccionario_estaciones(
    r"D:\RSA\lotes\2024-01-15",
    archivo_salida=r"D:\RSA\salidas\Estaciones.xlsx",
)
print(df_est.columns.tolist())  # station_id, numero_serie, instrumento, comentario, latitud, longitud, elevacion_m
```

**7.4 Renombrado en dos fases (recomendado: revisar el plan antes de aplicar)**

```python
from lote_evt import renombrar_archivos_evt

plan = renombrar_archivos_evt(r"D:\RSA\lotes\2024-01-15")           # dry-run
for origen, destino in plan:
    print(origen.name, "->", destino.name)

renombrar_archivos_evt(r"D:\RSA\lotes\2024-01-15", ejecutar=True)    # aplica
```

**7.5 Uso mínimo sobre un catálogo ya cargado**

```python
from lote_evt import _buscar_en_catalogo
from kinemetrics_evt import leer_evt
from datetime import datetime

reg = leer_evt(r"D:\RSA\lotes\2024-01-15\CUEN_20240115_103500.EVT")
etq, mag, dif = _buscar_en_catalogo(
    reg.tiempo_disparo,
    [(datetime(2024, 1, 15, 10, 35, 12), "EV-2024-001", 4.2)],
    tolerancia_seg=120.0,
)
```

---

## 8. Riesgos, limitaciones y deuda técnica

**Catálogo y emparejamiento temporal**

1. **Detección de columnas por subcadena** (líneas 61-65): cualquier columna cuyo nombre contenga `"id"` puede ganar el rol de identificador. Ejemplo real: `"profundidad"` contiene la subcadena `"id"` (`profun**did**ad`), igual que `"Epicentral_ID"`; como se toma **la primera en el orden del archivo**, un catálogo con `Profundidad` antes de `Evento` etiquetaría cada sismo con su profundidad. Lo mismo con `"time"` en `"Runtime"` o `"Tiempo_llegada"`, y con `"ml"` en `"Ml_tipo"` (columna de texto → todo `None`).
2. **Sin `dayfirst` ni `format`**: un catálogo en `dd/mm/aaaa` puede interpretarse como `mm/dd/aaaa` cuando el día es ≤ 12, produciendo desfases de hasta 11 meses y **matches falsos** dentro de la tolerancia o, más probablemente, ausencia de match. No hay diagnóstico.
3. **Sin zona horaria**: `leer_evt` devuelve `datetime` *naive* en la época Altus (que se asume UTC) y el catálogo se parsea también *naive*, en la hora local del Excel. Si `CatalogosRSA.xlsx` está en hora local de Ecuador (UTC−5) y el `.EVT` en UTC, el desfase es de 18 000 s y **ningún evento empata** (tolerancia 120 s); el operador ve una columna de match vacía sin saber por qué. Si además se mezclan tipos *aware*/*naive*, `_buscar_en_catalogo` lanza `TypeError` por archivo, que se captura y se convierte en una lista de errores de una línea por archivo.
4. **Solo primera hoja**: `pd.read_excel(ruta)` sin `sheet_name` ignora el resto. Un libro con portada (`Portada`) o con la hoja de datos llamada `Eventos 2024` en segunda posición devuelve un DataFrame sin columna de fecha → `[]` → **cruce desactivado sin aviso**.
5. **Catálogo inexistente = fallo silencioso**: `cargar_catalogo_rsa` retorna vacío; `procesar_lote_evt` no distingue "sin catálogo" de "catálogo no encontrado". El Excel de salida aparece con las tres columnas de catálogo vacías y parece un resultado válido.
6. **Número de eventos**: la búsqueda es lineal y global; en catálogos de miles de eventos y lotes de cientos de archivos es O(n·m) en Python puro. No hay indexación por día ni `bisect`.
7. **Sin desambiguación**: dos eventos del catálogo dentro de la tolerancia se resuelven por el más cercano, pero no se comprueba magnitud, distancia epicentral ni estación, por lo que un sismo lejano puede "explicar" un registro local.

**Cálculo del PGA**

8. **Definición no obvia**: `max(abs(gales - media))` es un PGA con la media removida. Si el operador compara con `KW2CNTS32 -G` (que no remueve la media) o con `procesamiento_acel.py` (que aplica corrección de línea base por *spline*), los valores **no coinciden** y no hay columna que declare el método.
9. **Gravedad inconsistente en el paquete**: aquí el default es `GRAVEDAD_CUENCA_GAL = 978.2158014`, mientras `InfoCanalEVT.obtener_gales()` usa `GRAVEDAD_KW_GAL = 981.0` y `kinemetrics_ssa.generar_texto_ssa_hdr()` usa 978.2158014 pero `InfoCanalSSA.obtener_gales()` usa 981.0. El mismo registro puede reportar PGA distinto (≈0.28 %) según la ruta de cálculo.
10. **Empates**: `pico >= pga_max` hace que el canal reportado sea el último con el máximo; el orden depende de `reg.canales` (dict de `leer_evt`), no de un criterio documentado.
11. **`pga_max_gal` = 0.0** si todos los canales están vacíos (archivo *Header Only*); no se distingue de un evento con señal nula.

**Renombrado**

12. **No idempotente ante colisiones**: dos `.EVT` distintos con el mismo `station_id` y el mismo `tiempo_inicio` (p. ej. dos disparos en el mismo segundo, o relojes reseteados a 1980-01-01) apuntan al mismo destino; el segundo se omite **en silencio** y el plan reportado incluye ambos pares, por lo que el retorno sugiere que se hará más de lo que realmente ocurre.
13. **El retorno no es el resultado**: `renombrar_archivos_evt` devuelve el **plan**, no los renombrados efectivos. Un `rename` fallido (archivo bloqueado por `KW2ASC32`, permisos, ruta larga) queda indistinguible de un éxito y ni siquiera aparece en un log.
14. **`except Exception: continue`**: oculta `.EVT` corruptos, cabeceras inválidas y errores de E/S. En un lote de 500 archivos, el operador no sabe cuántos quedaron fuera.
15. **`station_id` sin sanitizar**: se sustituyen espacios por `_`, pero no `\ / : * ? " < > |` ni puntos finales (nombres inválidos en Windows) ni se acota la longitud; `station_id` basura puede generar un `OSError` que se traga el `except`.
16. **`SIN_STN` como fallback**: todos los archivos sin `station_id` colapsan en el mismo prefijo → colisión masiva silenciosa.
17. **Marca de tiempo = `tiempo_inicio`** (no `tiempo_disparo`), mientras el emparejamiento de catálogo usa `tiempo_disparo`: el nombre del archivo y la fila del reporte pueden referirse a instantes distintos separados por el pre-evento.
18. **Sin validación de raíz**: `renombrar_archivos_evt` no comprueba `is_dir()`; una ruta mal escrita devuelve `[]` (parece "no hay nada que renombrar").
19. **No transaccional**: si el proceso se interrumpe a mitad, el lote queda con nombres mezclados; no hay archivo de *journal* ni reversión.

**Arquitectura y deuda**

20. **Módulo huérfano**: `lote_evt.py` no lo importa nadie en `acel_rsa/src`; la aplicación real usa `gestor_lote_evt.py`, que añade SHA-1, homologación de estaciones, corrección de reset y MiniSEED atómico. Mantener dos rutas de procesamiento de lotes duplica criterios (PGA, gravedad, tolerancias) y aumenta el riesgo de divergencia.
21. **Doble lectura del árbol**: `generar_diccionario_estaciones` vuelve a leer todos los `.EVT` (I/O y CPU duplicados) y descarta `errores` con `df, _ = ...`, perdiendo los fallos.
22. **`drop_duplicates()` sobre 7 columnas**: la misma estación con coordenadas redondeadas de forma distinta (p. ej. 2.9 vs 2.90) genera dos filas; a la inversa, dos instrumentos distintos con igual `station_id`, `numero_serie`, `instrumento`, `comentario` y coordenadas se colapsan en una.
23. **CSV en UTF-8, Excel en latin-1 (al leer)**: `to_csv(..., encoding="utf-8")` sin BOM se abre con caracteres corruptos en Excel en español; el catálogo se lee en latin-1 pero la salida es UTF-8.
24. **`openpyxl` no declarado**: la escritura `.xlsx` depende de un paquete que no se importa explícitamente ni se valida; en un entorno sin él, `procesar_lote_evt` falla **después** de haber leído todo el lote.
25. **Sin `main()` ni CLI**: no hay `argparse`, ni `if __name__ == "__main__"`, ni registro (*logging*). Todo uso es mediante importación desde un script externo.
26. **Docstring desactualizado**: promete réplica de `ProcesaAcel.m`/`Read_Data_File_evt.m`, pero no hay salidas `.mat`, ni gráficos, ni la estructura de carpetas del flujo MATLAB.
27. **`callback_progreso` fuera del `try`**: una excepción en la GUI (p. ej. widget destruido) aborta el lote completo sin dejar registro de los archivos ya procesados.

**Otros detalles menores (sin numerar)**

- El identificador sintético `CAT-{i + 1}` se genera con la **etiqueta de índice** del DataFrame filtrado (`for i in fechas_ok.index`), no con la posición: con un índice no correlativo (CSV con índice propio, filas descartadas por `NaT`) la numeración salta (`CAT-4`, `CAT-9`, …). No afecta al emparejamiento, solo a la trazabilidad del reporte.
- `magnitud_catalogo` y `diferencia_tiempo_s` son `None` en Python pero se materializan como `NaN` al pasar por `pd.DataFrame`, por lo que el tipo real de la columna es `float64` y una comparación `== None` en un consumidor aguas abajo falla.
- `df.to_csv(..., encoding="utf-8")` no lleva BOM: correcto para pipelines, pero Excel en Windows mostrará mal los acentos que sí viajan en `comentario`/`instrumento`.

---

## 9. Checklist de verificación

**Estructura y cobertura documental**

- [ ] `grep -nE '^class |^def ' lote_evt.py` devuelve exactamente **1 clase** (`FilaEventoProcesado`) y **6 funciones** (`cargar_catalogo_rsa`, `_extraer_timestamps_catalogo`, `_buscar_en_catalogo`, `procesar_lote_evt`, `generar_diccionario_estaciones`, `renombrar_archivos_evt`), todas presentes en §5/§6.
- [ ] Las 6 firmas de §6.1 coinciden carácter a carácter con las líneas 46-265 (incluidos defaults `tolerancia_seg=120.0`, `gravedad_gal=GRAVEDAD_CUENCA_GAL`, `ejecutar=False`).
- [ ] `len(FilaEventoProcesado.__dataclass_fields__) == 19` y las 3 últimas tienen default (`""`, `None`, `None`).

**Catálogo**

- [ ] Un catálogo con columnas `Fecha`, `Hora`, `Evento`, `Magnitud` produce 4 tuplas con magnitud `float` y etiqueta no vacía.
- [ ] Renombrar la hoja de datos a un segundo lugar del libro (con portada delante) → `_extraer_timestamps_catalogo` devuelve `[]` y el lote termina sin error (comportamiento actual, documentado en §8.4).
- [ ] Ruta de catálogo inexistente → `cargar_catalogo_rsa` retorna `DataFrame` vacío y `procesar_lote_evt` no lanza excepción.
- [ ] Catálogo con `dd/mm/aaaa` y días > 12 → las fechas conservan el día (verificar que pandas no las invierte); con días ≤ 12 comprobar el resultado real antes de confiar en el match.

**Lote**

- [ ] `procesar_lote_evt` sobre un directorio con subcarpetas encuentra los `.EVT` recursivamente y en orden alfabético estable.
- [ ] Un `.EVT` corrupto aparece en `errores` como `"nombre.EVT: <mensaje>"` y **no** en el DataFrame.
- [ ] `callback_progreso` recibe `(1..total, total, nombre)` y el último `idx == total`.
- [ ] `df["pga_max_gal"]` > 0 en archivos con señal y `canal_pga_max` coincide con el canal de mayor pico tras remover la media.
- [ ] Ruta raíz inexistente → `NotADirectoryError` (esto **no** se cumple en `renombrar_archivos_evt`, que devuelve `[]`).
- [ ] Salida `.xlsx` contiene la hoja `EventosProcesados` con exactamente 19 columnas en el orden de §4.2; salida `.csv` sin BOM.

**Renombrado**

- [ ] `renombrar_archivos_evt(ruta)` con `ejecutar=False` no modifica ningún archivo (`Get-ChildItem` antes/después idéntico).
- [ ] `ejecutar=True` produce nombres `<STN>_<YYYYMMDD_HHMMSS>.EVT` y una segunda ejecución devuelve `[]` (idempotencia).
- [ ] Dos archivos con igual `station_id` y `tiempo_inicio`: el plan lista dos pares y solo se renombra uno (comportamiento actual, ver §8.12).
- [ ] Un archivo bloqueado por otro proceso no genera excepción ni aparece reportado (comportamiento actual, ver §8.13).

**Mermaid**

- [ ] El diagrama de §2 renderiza: etiquetas con `()`, `[]`, `:` y `.` entre comillas dobles; sin `;`, `#` ni `<`/`>` sin escapar.

**Pendientes de verificación (no comprobables solo con el código)**

- [ ] Confirmar el nombre y la hoja reales de `CatalogosRSA.xlsx` usados por la RSA (el módulo no fija ruta ni hoja).
- [ ] Confirmar si las fechas del catálogo están en UTC o en hora local de Ecuador (define la utilidad de la tolerancia de 120 s).
- [ ] Confirmar con el equipo si `pga_max_gal` (con media removida) es la definición aceptada para los reportes de lote, o si debe alinearse con `procesamiento_acel.py`.
- [ ] Confirmar si `lote_evt.py` sigue en uso manual o puede declararse obsoleto frente a `gestor_lote_evt.py`.
