---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/gestor_lote_evt.py
temas: [lotes_evt, deduplicacion_sha1, homologacion_estaciones, reset_1980, catalogo_dia, clasificacion_evt_csv, miniseed_atomico, obspy, kinemetrics_evt, reclen_512]
generado: 2026-12-05
---
# `gestor_lote_evt.py` — Contexto Técnico

> Biblioteca de lógica de lote para `.EVT`: inventaría carpetas, deduplica por SHA-1, homologa códigos de estación RSA, marca relojes reseteados, contrasta con `DIA/`, persiste `clasificacion_evt.csv` y exporta MiniSEED atómico (`reclen=512`) desde `obspy.Stream`.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\gestor_lote_evt.py`
**LOC**: 776 | **Lenguaje**: Python 3.9 | **Dependencias**: `dataclasses`, `datetime`, `csv`, `hashlib`, `os`, `pathlib`, `time`, `typing` (stdlib); `numpy`; `obspy` (`Stream`, `Trace`, `UTCDateTime`); local `kinemetrics_evt` (`GRAVEDAD_CUENCA_GAL`, `RegistroEVT`, `leer_evt`)
**Tipo**: biblioteca importable

---

## 1. Propósito y alcance

El módulo concentra toda la **lógica de lote sin interfaz gráfica** del flujo Acel-RSA. No abre ventanas, no lee argumentos de línea de comandos y no ejecuta nada al importarse (solo define constantes, diccionarios, una dataclass y funciones). Su consumidor real es `acel_rsa/src/app_acel_rsa.py` (importa 9 símbolos en su bloque `from gestor_lote_evt import (...)`).

Responsabilidades, tal como están implementadas:

1. **Escaneo de carpetas**: `escanear_carpeta_evt()` recorre recursivamente (`Path.rglob("*")`), filtra `.evt` (case-insensitive), agrupa por carpeta y ordena.
2. **Deduplicación SHA-1**: `calcular_sha1()` + un índice en memoria `sha1 -> ItemLoteEVT` que marca repeticiones como `estado_revision = 'Duplicado'` con `duplicado_de = <ruta original>`.
3. **Homologación de códigos de estación**: `DICCIONARIO_ESTACIONES_EVT` (10 claves, códigos internos del `.EVT`), `DICCIONARIO_ESTACIONES_DIRECTORIO` (44 claves, nombres de carpeta/sitio) y validación contra `procesamiento/datos/estaciones.csv`.
4. **Corrección de reset de reloj a 1980**: **solo detecta y marca**; no reescribe fechas (ver §8, discrepancia D1).
5. **Contraste con catálogo diario `DIA/`**: `buscar_evento_en_directorio_dia()` con tolerancia ±5 min por defecto.
6. **Log `clasificacion_evt.csv`**: lectura/escritura por carpeta (`cargar_log_carpeta`, `guardar_log_carpeta`, `guardar_item_en_log_carpeta`).
7. **Conversión a `obspy.Stream`**: `registro_evt_a_stream()` desde `RegistroEVT`.
8. **Escritura atómica MiniSEED**: `escribir_mseed_atomico()` con `reclen=512` y codificación adaptativa (`STEIM1` / `FLOAT32` / `FLOAT64`).
9. **Resumen de lote**: `exportar_resumen_lote_csv()` (11 columnas, **no atómica**).

**Fuera de alcance**: análisis acelerográfico (PGA/PGV/Arias, `procesamiento_acel.py`), reportes PDF, PEER `.AT2`, GUI y cualquier decisión de clasificación sismo/ruido (la toma el analista en `app_acel_rsa.py`).

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    A["Origen: archivo .EVT / carpeta / lista CSV"] --> B{"¿Tipo de entrada?"}
    B -->|"Carpeta"| C["escanear_carpeta_evt()"]
    B -->|"Lista CSV"| D["cargar_lista_csv_evt()"]

    C --> C1["rglob('*') + filtro suffix .evt + stat()"]
    C1 --> C2["SHA-1: reutiliza log previo si tamano_bytes coincide; si no calcular_sha1()"]
    C2 --> C3{"sha1 ya en indice_unicos_sha1"}
    C3 -->|"Sí"| C4["ItemLoteEVT estado='Duplicado' + duplicado_de"]
    C3 -->|"No"| C5{"¿Log previo con mismo tamaño y estado Pendiente/Sismo/Ruido/Error?"}
    C5 -->|"Sí"| C6["Reutiliza metadatos del clasificacion_evt.csv"]
    C5 -->|"No"| C7["leer_evt(ruta, motor) -> RegistroEVT"]
    C7 --> C8["normalizar_codigo_estacion_evt(station_id) + validar_estacion_en_catalogo()"]
    C8 --> C9["corregir_tiempo_reset_1980() -> (datetime, aviso)"]
    C9 --> C10["buscar_evento_en_directorio_dia() tolerancia ±5 min"]
    C10 --> C11["ItemLoteEVT en memoria (items)"]
    C6 --> C11
    C4 --> C11
    D --> C11

    C11 --> E["guardar_log_carpeta() -> clasificacion_evt.csv (tmp + os.replace)"]
    C11 --> F["registro_evt_a_stream() -> obspy.Stream"]
    F --> G["escribir_mseed_atomico() -> .mseed reclen=512 (tmp + os.replace)"]
    G --> E
    C11 --> H["exportar_resumen_lote_csv() -> resumen_lote_evt.csv (escritura directa, NO atómica)"]
    C11 --> I["Retorno: (items, total_encontrados, duplicados)"]
```

### 2.1 Secuencia real de `escanear_carpeta_evt()` (líneas 398–601)

1. `sorted(p for p in carpeta_raiz.rglob("*") if p.is_file() and p.suffix.lower() == ".evt")` (l.427–430).
2. Agrupación `por_carpeta: Dict[Path, List[Path]]` y recorrido `sorted(por_carpeta.items())` (l.435–439).
3. Por carpeta: `cargar_log_carpeta()` una sola vez; `necesita_guardar_log = not (carpeta / NOMBRE_LOG_CARPETA).is_file()` (l.442–444).
4. Por archivo: `stat().st_size`, callback de progreso (cancelable con `False`), SHA-1 cacheado o calculado (l.446–460).
5. Rama **duplicado** (l.463–495): incrementa contador, hereda estado previo al original si este estaba `Pendiente` y la copia tenía `Sismo`/`Ruido`, registra `carpetas_a_repersistir`, y hace `continue`.
6. Rama **reutilización** (l.498–552): solo si el tamaño no cambió y el estado previo es `Pendiente|Sismo|Ruido|Error`; reconstruye `ItemLoteEVT` desde el CSV, completando `mseed_exportado` (`{COD}_{AAAAMMDD_HHMMSS}.mseed`) y `encoding_mseed='STEIM1'` si faltaban.
7. Rama **archivo nuevo** (l.554–591): `leer_evt()`, homologación, `corregir_tiempo_reset_1980()`, contraste de catálogo, y captura de excepción → `estado_revision='Error'`, `error=str(exc)`.
8. Cierre de carpeta: `guardar_log_carpeta()` solo si `persistir_log_por_carpeta and items_de_esta_carpeta and necesita_guardar_log` (l.593–594).
9. Re-persistencia de originales que heredaron clasificación (l.597–599).
10. `return items, total_encontrados, duplicados` (l.601). Si se canceló, devuelve lo procesado hasta el corte.

---

## 3. Dependencias

| Dependencia | Uso concreto | Notas |
|---|---|---|
| `from __future__ import annotations` | l.16 | Anotaciones como cadenas; el código usa `typing` clásico, no PEP 604. |
| `dataclasses.dataclass, field` | `ItemLoteEVT` (l.177) | `field` se importa pero **no se usa** en este módulo (vestigial). |
| `datetime.datetime, timedelta` | Comparaciones y `strptime`/`strftime` | `timedelta` se importa y **no se usa** (vestigial). |
| `csv` | Lectura/escritura de `estaciones.csv`, `DIA/*.csv`, `clasificacion_evt.csv`, resumen | Delimitador `;` para insumos externos, coma para los CSV propios. |
| `hashlib` | `sha1()` en bloques de 1 MiB | — |
| `os` | `os.replace()` (renombrado atómico), `os.fsync()` | — |
| `pathlib.Path` | Todas las rutas; `Path(__file__).resolve()` para la ruta del catálogo | — |
| `time.sleep` | Reintentos de `os.replace` (0.05 s en CSV, 0.1 s en MiniSEED) | — |
| `typing.Callable, Dict, List, Optional, Tuple` | Firmas | — |
| `numpy as np` | `dtype`/`issubdtype`/`rint`/`isfinite`/`int32`/`float32`/`float64` | — |
| `obspy.Stream, Trace, UTCDateTime` | `registro_evt_a_stream`, `escribir_mseed_atomico` | ObsPy es dependencia **dura** del import: sin ObsPy el módulo no importa. |
| `kinemetrics_evt.GRAVEDAD_CUENCA_GAL` | Default de `registro_evt_a_stream(gravedad_gal=...)` | Valor `978.2158014` gal (gravedad de Cuenca). |
| `kinemetrics_evt.RegistroEVT` | Tipo del parámetro de `registro_evt_a_stream` | — |
| `kinemetrics_evt.leer_evt` | Lectura binaria `.EVT` (motores `kw_re` / `obspy`) | — |

**Dependencia de datos externa al paquete** (l.99):

```python
RUTA_ESTACIONES_CSV = Path(__file__).resolve().parent.parent.parent / "procesamiento" / "datos" / "estaciones.csv"
```

Resuelve a `C:\Proyectos\rsa_sismologia\procesamiento\datos\estaciones.csv`. **No verificado** por Scope Lock (queda fuera de `acel_rsa/`); el código tolera su ausencia (`if archivo.is_file()`, si no existe devuelve `{}` y `en_estaciones_csv` queda `False` para todos).

---

## 4. Contratos de datos

### 4.1 `ItemLoteEVT` (dataclass, l.177–197) — 18 campos

| # | Campo | Tipo | Default | Valores válidos / origen |
|---|---|---|---|---|
| 1 | `ruta` | `Path` | — (obligatorio) | Ruta absoluta o relativa al `.EVT`/`.mseed`. |
| 2 | `sha1` | `str` | `""` | 40 hex minúsculas, o `""` si `deduplicar_sha1=False`. |
| 3 | `tamano_bytes` | `int` | `0` | `ruta.stat().st_size`. |
| 4 | `duplicado_de` | `str` | `""` | `str(ruta_original)` cuando es duplicado; `""` si es único. |
| 5 | `estacion_sugerida` | `str` | `""` | Salida de `sugerir_estacion_desde_ruta()` (heurística por carpeta). |
| 6 | `estacion_homologada` | `str` | `""` | Uno de los **18 códigos canónicos** (ver §4.4), `"RSA"` como fallback en `registro_evt_a_stream`. |
| 7 | `nombre_estacion_oficial` | `str` | `""` | Columna `nombre` de `estaciones.csv`, o `""`. |
| 8 | `en_estaciones_csv` | `bool` | `False` | `True` si el código existe en `estaciones.csv`; se serializa como `SI`/`NO`. |
| 9 | `numero_serie` | `str` | `""` | `str(reg.numero_serie)` (entero del `.EVT` convertido a texto). |
| 10 | `fecha_inicio` | `Optional[datetime]` | `None` | `RegistroEVT.tiempo_inicio` (sin corrección); `None` si el `.EVT` no se pudo leer. |
| 11 | `aviso_reset_1980` | `str` | `""` | `"RELOJ_RESET (AAAA-MM-DD HH:MM:SS)"` o `""`. |
| 12 | `match_catalogo` | `str` | `""` | Texto libre: `"SISMO (20240101_123456, Δ=12s)"`, `"Sin coincidencia en catálogo"`, `"Duplicado de <carpeta>/<archivo>"`, `"RELOJ RESETEADO (comparar catálogo)"`, `"Estación '<COD>' NO está en estaciones.csv"`, o `""`. |
| 13 | `tipo_catalogo` | `str` | `""` | `"SISMO"` \| `"FF"` \| `"FC"` \| `""`. **No se persiste en el CSV** (§8, D3). |
| 14 | `estado_revision` | `str` | `"Pendiente"` | `"Pendiente"` \| `"Sismo"` \| `"Ruido"` \| `"Error"` \| `"Duplicado"` (ver §4.2). |
| 15 | `fecha_revision` | `str` | `""` | `"%Y-%m-%d %H:%M:%S"`. **Este módulo no la asigna**; la fija `app_acel_rsa.py:486` con `datetime.now()`. |
| 16 | `error` | `str` | `""` | Mensaje de excepción de `leer_evt()` o `"Error MiniSEED: ..."` (este último lo pone el llamador). |
| 17 | `ruta_mseed_exportado` | `str` | `""` | Nombre de archivo precalculado (`{COD}_{AAAAMMDD_HHMMSS}.mseed`) o ruta absoluta escrita por el llamador. |
| 18 | `encoding_mseed` | `str` | `""` | `"STEIM1"` \| `"FLOAT32"` \| `"FLOAT64"`. |

La dataclass **no define métodos**, no es `frozen` ni `slots`, y todos los campos posteriores a `ruta` tienen default → es construible con `ItemLoteEVT(ruta=...)`.

### 4.2 Estados `estado_revision`

| Estado | Quién lo asigna | Significado operativo |
|---|---|---|
| `Pendiente` | default de la dataclass / CSV sin clasificar | Archivo único aún no revisado por el analista. |
| `Sismo` | GUI (`app_acel_rsa.py:485`) | Marcado como evento; elegible para exportar MiniSEED (`app_acel_rsa.py:772`). |
| `Ruido` | GUI (`app_acel_rsa.py:485`) | Descartado como evento. |
| `Error` | `escanear_carpeta_evt()` (l.585) y `cargar_lista_csv_evt()` (l.654) | Falló `leer_evt()`; `error` contiene el mensaje. |
| `Duplicado` | `escanear_carpeta_evt()` (l.487) | **Quinto estado no contemplado en la documentación del módulo**; copia con idéntico SHA-1, no re-leída, no ofrecida al analista. |

> El docstring del módulo y el comentario de la dataclass (`l.193`: `# Pendiente | Sismo | Ruido | Error`) **omiten** el estado `Duplicado`, que sí se escribe en disco.

### 4.3 Esquema EXACTO del CSV `clasificacion_evt.csv`

* **Nombre**: constante `NOMBRE_LOG_CARPETA = "clasificacion_evt.csv"` (l.155).
* **Ubicación**: uno por carpeta que contenga `.EVT`, en la **raíz de esa misma carpeta** (no en la raíz del lote).
* **Codificación**: `utf-8`, sin BOM (escritura, l.372).
* **Separador**: `,` (coma; `csv.DictWriter` con defaults: `delimiter=","`, `quotechar='"'`, `quoting=QUOTE_MINIMAL`, `lineterminator="\r\n"`).
* **Saltos de línea**: `newline=""` en la apertura → `\r\n` reales en disco (estilo Excel/Windows).
* **Orden de columnas**: exactamente `COLUMNAS_LOG_CARPETA` (l.157–174), 16 columnas:

| # | Columna | Origen / valores |
|---|---|---|
| 1 | `archivo` | `it.ruta.name` (nombre, no ruta). **Clave primaria del log** (clave de `DictReader`). |
| 2 | `estado_revision` | §4.2. |
| 3 | `fecha_revision` | `"%Y-%m-%d %H:%M:%S"` o `""`. |
| 4 | `estacion` | `estacion_homologada`. |
| 5 | `nombre_estacion` | `nombre_estacion_oficial`. |
| 6 | `en_estaciones_csv` | `"SI"` \| `"NO"`. |
| 7 | `serial` | `numero_serie`. |
| 8 | `fecha_inicio` | `"%Y-%m-%d %H:%M:%S"` o `""` si `None`. |
| 9 | `match_catalogo` | Texto libre (§4.1 #12). |
| 10 | `aviso_reset_1980` | `"RELOJ_RESET (...)"` o `""`. |
| 11 | `tamano_bytes` | Entero en texto; `""` si es `0`. |
| 12 | `sha1` | 40 hex o `""`. |
| 13 | `duplicado_de` | Ruta original o `""`. |
| 14 | `mseed_exportado` | Ruta o nombre del `.mseed` o `""`. |
| 15 | `encoding_mseed` | `STEIM1`/`FLOAT32`/`FLOAT64`/`""`. |
| 16 | `error` | Mensaje o `""`. |

* **Orden de filas**: `sorted(existentes.keys())` → orden lexicográfico por nombre de archivo (sensible a mayúsculas/acentos, no natural).
* **Merge**: `guardar_log_carpeta()` lee el log previo, reemplaza/inserta por clave `archivo` los ítems recibidos y reescribe **todo** el archivo. Los registros de archivos de otras carpetas o ya desaparecidos se **preservan** (nunca se purgan).
* **Campos del CSV que no existen como columna**: `estacion_sugerida`, `tipo_catalogo` → se pierden entre sesiones.

### 4.4 Reglas de homologación de códigos de estación

**A) Desde el `.EVT`** — `normalizar_codigo_estacion_evt()` (l.200–202): `strip().upper()` y `DICCIONARIO_ESTACIONES_EVT.get(cod, cod)`; si no hay match, devuelve el código tal cual (sin validar longitud SEED).

`DICCIONARIO_ESTACIONES_EVT` (l.37–48, 10 entradas):

| Clave `.EVT` | Canónico |
|---|---|
| `ACC1` | `EEAS` |
| `CHB` | `CHAB` |
| `CHC` | `CHAC` |
| `MZB` | `MABA` |
| `MZC` | `MACI` |
| `MZD` | `MADE` |
| `PABA` | `DPBA` |
| `PACI` | `DPCI` |
| `UCET` | `UCET` |
| `UDEC` | `UCET` |

**B) Desde carpeta/sitio** — `normalizar_codigo_estacion_directorio()` (l.205–213): match exacto (`strip()`, case-sensitive) y, si falla, segundo barrido comparando `k.lower()` contra `texto.lower()`; si no hay match devuelve el texto original.

`DICCIONARIO_ESTACIONES_DIRECTORIO` (l.50–95, 44 entradas) → **18 códigos canónicos únicos**:

| Canónico | Alias de carpeta aceptados |
|---|---|
| `AHUA` | `HUAJIBAM`, `Huajibam`, `Huajibamba`, `Huajibamba-SSA` |
| `CICA` | `Azogues`, `CICA` |
| `CHAB` | `ChaBase`, `Chanlbas`, `ChanludBase` |
| `CHAC` | `ChaCima`, `Chanlcim`, `ChanludCima` |
| `DPBA` | `PauteBas`, `PauteBase` |
| `DPCI` | `PauteCim`, `PauteCima` |
| `DPME` | `PauMed` |
| `EEAN` | `EEAlNor`, `EEALNor`, `EEE-AltNort` |
| `EEAS` | `EEAlSur`, `EEAltSur`, `EEE-AltSur` |
| `EEBA` | `EEBase`, `EEE-Base`, `EEEBASE` |
| `MABA` | `MABA`, `MazarBas`, `MazarBase` |
| `MACI` | `MACI`, `MazarCim`, `MazarCima` |
| `MADE` | `MADE`, `MazarDer` |
| `MIRA` | `Miraflo`, `Miraflor`, `Miraflores` |
| `REGC` | `Regcivil` |
| `UCAO` | `UCoficin` |
| `UDAZ` | `UAzuay` |
| `UCET` | `UCCamp`, `UCcamp`, `UCET`, `UDEC` |

**C) Precedencia efectiva** en `escanear_carpeta_evt()` (rama archivo nuevo, l.562):

```python
cod_hom = normalizar_codigo_estacion_evt(reg.station_id) or est_sug
```

1. Diccionario del `.EVT` (mayúsculas) — gana si produce algo.
2. Si `station_id` viene vacío → heurística de carpeta (`sugerir_estacion_desde_ruta`).
3. `estaciones.csv` **no decide el código**: solo valida existencia y aporta `nombre`.

**D) Validación contra catálogo** — `validar_estacion_en_catalogo(codigo)` → `(existe, nombre)`. `cargar_estaciones_oficiales()` lee `estaciones.csv` con `delimiter=";"`, salta encabezado, exige `len(fila) >= 18` y toma índices fijos: `0=indice`, `1=nombre`, `2=CODIGO` (clave, upper), `3=sensor`, `6=componente`, `15=canal`, `16=red` (default `"EC"`), `17=muestreo`. Codificaciones probadas: `utf-8` y, si `UnicodeDecodeError`, `latin-1`. Cache global `_CACHE_ESTACIONES` (solo cuando `ruta_csv is None`).

### 4.5 Reglas de reset de reloj a 1980

* `detectar_reloj_reseteado(dt_inicio)` (l.232–241): si `dt_inicio.year <= 1995` devuelve `f"RELOJ_RESET ({dt:%Y-%m-%d %H:%M:%S})"`; si no, `""`.
* `corregir_tiempo_reset_1980(dt_inicio, ruta_archivo)` (l.244–250): **`return dt_inicio, detectar_reloj_reseteado(dt_inicio)`**. Es decir: **no corrige nada**, no usa `ruta_archivo` ni `mtime` (parámetro recibido e ignorado), y solo añade la marca textual.
* Consecuencia: `fecha_inicio`, `ruta_mseed_exportado` y `Trace.stats.starttime` conservan la fecha 1980 del binario. El nombre del `.mseed` sale como `EEAS_19800101_000000.mseed`.
* Si hay aviso, `match_catalogo` se fuerza a `"RELOJ RESETEADO (comparar catálogo)"` y **se omite** el contraste con `DIA/` (l.576–577), porque comparar 1980 contra el catálogo diario no tiene sentido.
* La época base del lector es `EPOCA_ALTUS = datetime(1980, 1, 1, 0, 0, 0)` (`kinemetrics_evt.py:40`).

### 4.6 Márgenes de contraste con `DIA/`

`buscar_evento_en_directorio_dia(dt_evento, directorio_dia, tolerancia_min=5)` (l.253–312):

* **Tolerancia**: `tol_seg = int(tolerancia_min) * 60` → **±300 s por defecto**. Es el **único** margen; `escanear_carpeta_evt()` y `cargar_lista_csv_evt()` **no lo exponen**, siempre usan ±5 min (§8, D4).
* **Candidatos de archivo** (en este orden, primero existente gana; l.267–272):
  1. `directorio_dia / AAAA / MM / AAAAMMDD000000.csv` (layout año/mes)
  2. `directorio_dia / AAAAMMDD000000.csv` (layout plano)
  3. `directorio_dia / AAAAMMDD_estaciones.csv`
* **Día consultado**: `dt_evento.strftime("%Y%m%d")` → solo el día del `.EVT`; **no** se prueban días vecinos (un evento a las 23:58 con origen a las 00:01 del día siguiente no se encuentra).
* **Formato de fila**: separador `;`, sin cabecera asumida, mínimo 3 columnas; `fila[2].upper()` debe ser `SISMO`, `FF` o `FC`; `fila[1]` debe contener `_` y los primeros 15 caracteres se parsean con `"%Y%m%d_%H%M%S"` (p. ej. `20240101_123456_...`).
* **Selección**: el de menor `|dt_evento - dt_cat|` que cumpla `diff <= 300 s` (no el primero).
* **Retorno**: `(texto, tipo, datetime)`:
  * match → `("SISMO (20240101_123456, Δ=12s)", "SISMO", datetime(...))`
  * sin match → `("Sin coincidencia en catálogo", "", None)`
  * carpeta inexistente / CSV inexistente → `("", "", None)` (**distinto** de "sin coincidencia": string vacío).
* Codificaciones: `utf-8`, fallback `latin-1`.

### 4.7 Esquema del `resumen_lote_evt.csv`

* **Escrito por**: `exportar_resumen_lote_csv(items, ruta_csv)` (l.751–776).
* **Ruta**: la decide el llamador (GUI: `QFileDialog.getSaveFileName`, nombre sugerido `resumen_lote_evt.csv`).
* **Codificación**: `utf-8`, sin BOM, `newline=""`.
* **Separador**: `,`. **Atómico**: **NO** (apertura directa `"w"`, sin `tmp` + `os.replace`).
* **Orden de columnas** (11), copiado del encabezado literal l.754–758:

| # | Columna | Origen |
|---|---|---|
| 1 | `estado_revision` | `it.estado_revision` |
| 2 | `estacion` | `it.estacion_homologada` |
| 3 | `serial` | `it.numero_serie` |
| 4 | `fecha_inicio` | `"%Y-%m-%d %H:%M:%S"` o `""` |
| 5 | `match_catalogo` | `it.match_catalogo` |
| 6 | `aviso_reset_1980` | `it.aviso_reset_1980` |
| 7 | `archivo_evt` | `str(it.ruta)` (ruta completa, a diferencia del log por carpeta) |
| 8 | `mseed_exportado` | `it.ruta_mseed_exportado` |
| 9 | `encoding_mseed` | `it.encoding_mseed` |
| 10 | `sha1` | `it.sha1` |
| 11 | `error` | `it.error` |

* **Orden de filas**: el orden de la lista `items` recibida (sin ordenar). No incluye `tipo_catalogo`, `estacion_sugerida`, `tamano_bytes`, `duplicado_de`, `nombre_estacion`, `en_estaciones_csv`, `fecha_revision`.

### 4.8 Contratos consumidos de `kinemetrics_evt.py`

| Símbolo | Campos/métodos usados por `gestor_lote_evt.py` |
|---|---|
| `RegistroEVT` (dataclass, l.254) | `.ruta_archivo: Path`, `.station_id: str`, `.numero_serie: int`, `.tiempo_inicio: datetime`, `.bits_ad: int = 24`, `.frecuencia_muestreo: float = 100.0`, `.canales_seleccionados: List[int]`, `.canales: Dict[int, InfoCanalEVT]`. **No** se usan `.canales_disparados`, `.tiempo_disparo`, `.frames_info`, GPS ni batería. |
| `InfoCanalEVT` (dataclass, l.148) | `.cuentas_crudas: np.ndarray (int32)`, `.obtener_ms2(bits_ad, gravedad_ms2, sumar_acq_offset)` → `obtener_g(...) * gravedad_ms2` con `obtener_g = voltios / sensibilidad_vg` (default `sensibilidad_vg = 1.25`). |
| `InfoFrameEVT` (dataclass, l.127) | **No se usa en este módulo** (ni importado). Su `tiempo_frame`, `secuencia` y `checksum_ok` no participan del flujo de lote. |
| `leer_evt(ruta_archivo: str \| Path, motor: str = "kw_re") -> RegistroEVT` | Motores válidos en la práctica: `"kw_re"` (default, ingeniería inversa de `KW2ASC32.exe`) y `"obspy"`. |
| `GRAVEDAD_CUENCA_GAL = 978.2158014` | Default de `registro_evt_a_stream(gravedad_gal=...)`. |

---

## 5. API — Clases

### 5.1 `ItemLoteEVT`

```python
@dataclass
class ItemLoteEVT:
    """Representa un archivo dentro de la cola de depuración y análisis."""
    ruta: Path
    sha1: str = ""
    tamano_bytes: int = 0
    duplicado_de: str = ""
    estacion_sugerida: str = ""
    estacion_homologada: str = ""
    nombre_estacion_oficial: str = ""
    en_estaciones_csv: bool = False
    numero_serie: str = ""
    fecha_inicio: Optional[datetime] = None
    aviso_reset_1980: str = ""
    match_catalogo: str = ""
    tipo_catalogo: str = ""
    estado_revision: str = "Pendiente"  # Pendiente | Sismo | Ruido | Error
    fecha_revision: str = ""
    error: str = ""
    ruta_mseed_exportado: str = ""
    encoding_mseed: str = ""
```

* **Ubicación**: l.177–197. Sin métodos, sin validación de campos, sin `__post_init__`.
* **Mutabilidad**: total; `escanear_carpeta_evt()` reescribe `estado_revision`/`fecha_revision` en instancias ya insertadas en `items` (herencia de clasificación desde duplicados, l.469–471).
* **Uso como clave**: no es `hashable` (dataclass con `eq=True` y sin `frozen`); el índice de deduplicación se lleva por separado (`Dict[str, ItemLoteEVT]`).

---

## 6. API — Funciones

17 funciones en total (5 de homologación/rutas, 1 de hash, 2 de reset, 1 de catálogo DIA, 3 de log CSV, 2 de carga de lote, 3 de exportación).

### 6.1 Tabla resumen

| # | Firma literal | Línea | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| 1 | `cargar_estaciones_oficiales(ruta_csv: Optional[Path] = None) -> Dict[str, Dict[str, str]]` | 103 | `{CODIGO: {indice,nombre,codigo,sensor,componente,canal,red,muestreo}}` | Ninguna propagada (`is_file()` previo; `UnicodeDecodeError` capturado) | Actualiza global `_CACHE_ESTACIONES` si `ruta_csv is None`. Solo lectura. |
| 2 | `validar_estacion_en_catalogo(codigo: str) -> Tuple[bool, str]` | 145 | `(existe, nombre_oficial_o_"")` | Ninguna | Lectura (posible cacheo global). |
| 3 | `normalizar_codigo_estacion_evt(codigo: str) -> str` | 200 | Código canónico o el original en mayúsculas | Ninguna | Ninguno (puro). |
| 4 | `normalizar_codigo_estacion_directorio(nombre: str) -> str` | 205 | Código canónico o el texto original | Ninguna | Ninguno (puro). |
| 5 | `sugerir_estacion_desde_ruta(ruta_archivo: Path) -> str` | 216 | Código o `""` | Ninguna | Ninguno (puro). |
| 6 | `calcular_sha1(ruta_archivo: Path) -> str` | 224 | 40 hex | `FileNotFoundError`, `PermissionError`, `OSError` (no capturadas) | Lee el archivo completo en bloques de 1 MiB. |
| 7 | `detectar_reloj_reseteado(dt_inicio: datetime) -> str` | 232 | `"RELOJ_RESET (...)"` o `""` | Ninguna | Ninguno (puro). |
| 8 | `corregir_tiempo_reset_1980(dt_inicio: datetime, ruta_archivo: Path) -> Tuple[datetime, str]` | 244 | `(dt_inicio, aviso)` — **fecha intacta** | Ninguna | Ninguno (puro; `ruta_archivo` no se usa). |
| 9 | `buscar_evento_en_directorio_dia(dt_evento: datetime, directorio_dia: Optional[Path], tolerancia_min: int = 5) -> Tuple[str, str, Optional[datetime]]` | 253 | `(texto, tipo, dt)` | Ninguna (`UnicodeDecodeError` capturado; `ValueError` de `strptime` capturado por fila) | Lectura de un CSV de `DIA/`. |
| 10 | `cargar_log_carpeta(carpeta: Path) -> Dict[str, Dict[str, str]]` | 315 | `{nombre_archivo: {columna: valor}}`; `{}` si no existe | Ninguna (`except Exception: return {}`) | Solo lectura. |
| 11 | `guardar_log_carpeta(carpeta: Path, items_carpeta: List[ItemLoteEVT]) -> Path` | 340 | Ruta del `clasificacion_evt.csv` | `OSError`/`PermissionError` del 3.er intento **no** capturado; `os.replace` final puede propagar | **Crea** `carpeta` (`mkdir(parents=True, exist_ok=True)`), **escribe** `.<nombre>.tmp` y lo **renombra** al CSV. Reescribe el log completo. |
| 12 | `guardar_item_en_log_carpeta(item: ItemLoteEVT) -> Path` | 393 | Ruta del CSV | Las de #11 | Igual que #11 sobre `item.ruta.parent` con una sola fila. |
| 13 | `escanear_carpeta_evt(carpeta_raiz: Path, deduplicar_sha1: bool = True, motor: str = "kw_re", directorio_dia: Optional[Path] = None, persistir_log_por_carpeta: bool = True, callback_progreso: Optional[Callable[[int, int, str], bool]] = None) -> Tuple[List[ItemLoteEVT], int, int]` | 398 | `(items, total_encontrados, duplicados)` | `leer_evt` capturada por archivo; `stat()`/`calcular_sha1()` **no** capturadas (abortan el escaneo); `guardar_log_carpeta` puede propagar al final | Lee `.EVT` (SHA-1 + `leer_evt`), **crea/reemplaza** `clasificacion_evt.csv` por carpeta (hasta 2 pasadas), llama al callback de progreso. |
| 14 | `cargar_lista_csv_evt(ruta_csv: Path, motor: str = "kw_re", directorio_dia: Optional[Path] = None) -> List[ItemLoteEVT]` | 604 | Lista de `ItemLoteEVT` | `leer_evt` capturada por archivo; `open` del CSV puede propagar `OSError` | Solo lectura (CSV de entrada + `.EVT`). **No escribe** log. |
| 15 | `registro_evt_a_stream(registro: RegistroEVT, en_unidades_fisicas_ms2: bool = False, gravedad_gal: float = GRAVEDAD_CUENCA_GAL) -> Stream` | 660 | `obspy.Stream` (1 `Trace` por canal seleccionado; puede ser vacío) | No lanza explícitamente; errores de `RegistroEVT`/NumPy propagan | Ninguno en disco. |
| 16 | `escribir_mseed_atomico(stream: Stream, destino: Path) -> str` | 690 | `"STEIM1"` \| `"FLOAT64"` \| `"FLOAT32"` | `ValueError("Stream vacío: no se puede escribir MiniSEED.")` si `stream` es `None`/vacío; `OSError`/`PermissionError` del 3.er intento propagan | **Crea** `destino.parent`, **escribe** `.<nombre>.tmp.mseed`-style `.<nombre>.tmp` y lo renombra; `os.fsync` best-effort; **muta `tr.data` in-place**. |
| 17 | `exportar_resumen_lote_csv(items: List[ItemLoteEVT], ruta_csv: Path) -> Path` | 751 | `ruta_csv` | `OSError`/`PermissionError` de `open("w")` | **Crea** `ruta_csv.parent`, **trunca y escribe** el CSV directamente (**no atómico**). |

### 6.2 Detalle por función

#### `cargar_estaciones_oficiales(ruta_csv: Optional[Path] = None) -> Dict[str, Dict[str, str]]` (l.103–142)
Lee `estaciones.csv` (solo lectura). Cache global: si `ruta_csv is None` y `_CACHE_ESTACIONES` ya existe, retorna el cache sin tocar disco. Si el archivo no existe → `{}` (sin excepción). Probado con `utf-8` y luego `latin-1`; **el `break` está dentro del `try`**, así que una lectura exitosa corta el bucle de codificaciones. Filas con `< 18` columnas o código vacío se descartan silenciosamente.

#### `validar_estacion_en_catalogo(codigo: str) -> Tuple[bool, str]` (l.145–151)
Normaliza a `strip().upper()`; `None`/`""` → `(False, "")`.

#### `normalizar_codigo_estacion_evt(codigo: str) -> str` (l.200–202)
Idempotente para los canónicos; **no** trunca a 5 caracteres (el truncado ocurre en `registro_evt_a_stream` con `estacion[:5]`).

#### `normalizar_codigo_estacion_directorio(nombre: str) -> str` (l.205–213)
Primera pasada exacta, segunda pasada case-insensitive (O(44)). No recorta sufijos tipo `-SSA` salvo que estén como clave literal (`Huajibamba-SSA`).

#### `sugerir_estacion_desde_ruta(ruta_archivo: Path) -> str` (l.216–221)
Recorre `ruta_archivo.parts[:-1]` **en reverso** (de la carpeta más cercana a la raíz) y retorna la primera parte cuya homologación **cambie** el texto (`hom != parte`). Devuelve `""` si ninguna cambia. Ver §8 (D2): las claves identidad (`CICA`, `MABA`, `MACI`, `MADE`, `UCET`) nunca disparan la sugerencia.

#### `calcular_sha1(ruta_archivo: Path) -> str` (l.224–229)
`iter(lambda: fp.read(1024*1024), b"")`; digest hexadecimal en minúsculas. Sin caché propia: el cacheo lo hace `escanear_carpeta_evt()` reutilizando `sha1` del CSV cuando `tamano_bytes` coincide.

#### `detectar_reloj_reseteado(dt_inicio: datetime) -> str` (l.232–241)
Umbral `dt_inicio.year <= 1995`. No distingue reset real de equipo apagado años atrás.

#### `corregir_tiempo_reset_1980(dt_inicio: datetime, ruta_archivo: Path) -> Tuple[datetime, str]` (l.244–250)
Devuelve la fecha **sin cambios** más la marca. `ruta_archivo` es parte de la firma pero **no se lee** (no hay `mtime` ni parseo del nombre de carpeta).

#### `buscar_evento_en_directorio_dia(dt_evento, directorio_dia, tolerancia_min=5)` (l.253–312)
Ver §4.6. Detalle de implementación: variables `mejor_diff/mejor_dt/mejor_tipo/mejor_nombre`; `float("inf")` inicial; comparación estricta `diff < mejor_diff`; `fila[1]` con `"_"` obligatorio; se aceptan filas sin cabecera y se ignora cualquier `tipo` distinto de `SISMO|FF|FC`.

#### `cargar_log_carpeta(carpeta: Path) -> Dict[str, Dict[str, str]]` (l.315–337)
`csv.DictReader` (coma implícita), normaliza cada valor con `str(v or "").strip()`, indexa por `archivo`. Si el log no existe → `{}`. Cualquier `Exception` distinta de `UnicodeDecodeError` → `{}` (fallo silencioso: un CSV corrupto se trata como "sin log" y se **sobrescribe** en la siguiente escritura).

#### `guardar_log_carpeta(carpeta: Path, items_carpeta: List[ItemLoteEVT]) -> Path` (l.340–390) — **escritura de archivo**
* **Dónde**: `carpeta / "clasificacion_evt.csv"`.
* **Codificación**: `utf-8`, `newline=""`.
* **Atómica**: **SÍ**, patrón `tmp` + `os.replace`: escribe `carpeta / ".clasificacion_evt.csv.tmp"`, y `os.replace(tmp, ruta_log)`.
* **Reintentos**: 3 intentos; espera `0.05 s` entre ellos ante `PermissionError`/`OSError`; en el **último** intento hace `ruta_log.unlink()` antes de `os.replace()` (rompe la atomicidad y abre una ventana sin log si el replace falla → excepción sin log en disco). El `.tmp` **no se borra** si todos los intentos fallan.
* **Filtro**: solo acepta ítems con `it.ruta.parent.resolve() == carpeta.resolve()` (comparación de rutas resueltas; símbolos de enlace/junctions pueden resolverse distinto).
* **Merge**: preserva todas las claves previas; inserta/actualiza por `ruta.name`. Nunca elimina filas.
* **Orden**: `sorted(existentes.keys())`.

#### `guardar_item_en_log_carpeta(item: ItemLoteEVT) -> Path` (l.393–395)
Azúcar de `guardar_log_carpeta(item.ruta.parent, [item])`. Usado por la GUI tras cada exportación MiniSEED (`app_acel_rsa.py:811`). Costo O(n) por ítem: reescribe todo el CSV de la carpeta en cada llamada (en un bucle de exportación → O(n²)).

#### `escanear_carpeta_evt(...)` (l.398–601)
* Parámetros: `carpeta_raiz` (no se valida que exista: `rglob` sobre ruta inexistente devuelve vacío), `deduplicar_sha1=True` (si `False`, `sha=""` y el índice queda vacío → sin deduplicación), `motor="kw_re"`, `directorio_dia=None` (sin contraste), `persistir_log_por_carpeta=True`, `callback_progreso(total, total_archivos, "carpeta/archivo")` → `False` cancela.
* **Contrato del callback**: se invoca **antes** de procesar cada archivo, con contador 1-based; devolver `False` corta el bucle interno y luego el externo; los ítems ya procesados se conservan y el log de la carpeta en curso **sí** se guarda.
* Retorno `(items, total_encontrados, duplicados)`: `total_encontrados` cuenta **todos** los archivos recorridos (incluidos los que quedaron tras la cancelación no), `duplicados` cuenta solo repeticiones SHA-1 detectadas.
* Persistencia: por carpeta, condicionada a `necesita_guardar_log` (se activa si no existía el CSV, si hubo archivo nuevo, si faltaban metadatos, o si un duplicado no estaba registrado como tal).

#### `cargar_lista_csv_evt(ruta_csv: Path, motor: str = "kw_re", directorio_dia: Optional[Path] = None) -> List[ItemLoteEVT]` (l.604–657)
* Detecta delimitador leyendo 2048 caracteres: `";"` si `count(";") >= count(",")`, si no `","` (`fp.seek(0)` después).
* Cabecera: busca `ruta_evt` (case-insensitive); columna `procesar` opcional; filas con `procesar` en `("0","no","false","duplicado")` se omiten.
* Sin cabecera `ruta_evt`: toma la primera celda que termine en `.evt`/`.mseed`.
* Solo admite archivos existentes (`Path(val).is_file()`), descarta el resto en silencio.
* Para `.evt`: `leer_evt()` + homologación + reset + contraste `DIA/`. **No** rellena `nombre_estacion_oficial`, `en_estaciones_csv`, `sha1`, `tamano_bytes`, `ruta_mseed_exportado` ni `encoding_mseed` (a diferencia del escaneo de carpetas).
* Para `.mseed`: el ítem queda con `estacion_homologada` de la heurística de carpeta y `fecha_inicio=None`.
* **No escribe** ningún CSV.

#### `registro_evt_a_stream(registro, en_unidades_fisicas_ms2=False, gravedad_gal=GRAVEDAD_CUENCA_GAL) -> Stream` (l.660–687)
* Itera `registro.canales_seleccionados` (orden del archivo), omite canales ausentes en `registro.canales`.
* `en_unidades_fisicas_ms2=False` (default) → `ch.cuentas_crudas.astype(np.int32)` (cuentas crudas, sin offset de adquisición).
* `en_unidades_fisicas_ms2=True` → `ch.obtener_ms2(bits_ad=registro.bits_ad, gravedad_ms2=gravedad_gal / 100.0).astype(np.float64)`; **no** suma `offset_adq_cuentas`.
* Metadatos fijos: `network="EC"`, `station=estacion[:5]`, `channel=f"EN{num_ch}"` (p. ej. `EN1`…`EN18`), `sampling_rate=float(registro.frecuencia_muestreo)`, `starttime=UTCDateTime(dt_inicio)`. **No** se asigna `location` (queda `""`), ni `delta`, ni `calib`.
* Un solo `starttime` para todas las trazas (no usa `frames_info` ni `tiempo_frame`).
* Si `canales_seleccionados` está vacío → `Stream(traces=[])` (vacío); el error lo lanza después `escribir_mseed_atomico`.

#### `escribir_mseed_atomico(stream: Stream, destino: Path) -> str` (l.690–748) — **escritura de archivo**
* **Dónde**: `destino` (ruta completa decidida por el llamador).
* **Atómica**: **SÍ** en lo esencial: `tmp = destino.with_name("." + destino.name + ".tmp")`, `stream.write(str(tmp), format="MSEED", encoding=..., reclen=512)`, `fsync` best-effort, y `os.replace(tmp, destino)` con 3 intentos (0.1 s de espera); el último intento hace `destino.unlink()` antes del replace (misma pérdida de atomicidad que el CSV).
* **`reclen=512`** fijo; **`encoding`** decidido así (l.698–721):
  1. Recorre las trazas: `hay_enteros` si el `dtype` es entero; `requiere_float` si algún entero supera `2147483647` en valor absoluto, o si hay `float` con `NaN/Inf` o con algún valor no entero (`arr != np.rint(arr)`); `hay_float64` si el `dtype` es `float64`.
  2. `not requiere_float` → `STEIM1` + `np.int32` (aplica `np.rint(...).astype(np.int32)` a las trazas que no sean ya `int32`).
  3. `requiere_float and (hay_enteros or hay_float64)` → `FLOAT64`.
  4. En otro caso (todo `float32` fraccionario finito) → `FLOAT32`.
* **`fsync`**: se abre `tmp` en modo `"rb"` y se hace `os.fsync(fp.fileno())`; cualquier excepción se ignora (`except Exception: pass`). Sobre un descriptor de solo lectura en Windows `fsync` no garantiza el volcado de los datos ya escritos y cerrados por ObsPy.
* **Muta la entrada**: `tr.data = ...` modifica el `Stream` recibido (el llamador no puede reutilizarlo con el `dtype` original).
* **Lanza** `ValueError` si `stream` es `None` o `len(stream) == 0` (antes de crear carpetas).
* **Retorna** el `encoding` aplicado, para que el llamador lo guarde en `ItemLoteEVT.encoding_mseed`.

#### `exportar_resumen_lote_csv(items: List[ItemLoteEVT], ruta_csv: Path) -> Path` (l.751–776) — **escritura de archivo**
* **Dónde**: `ruta_csv` (arbitraria, típicamente elegida por el usuario).
* **Codificación**: `utf-8`, sin BOM, `newline=""`, separador `,`.
* **Atómica**: **NO**. `ruta_csv.open("w", ...)` trunca el archivo antes de escribir; una excepción a mitad deja un resumen parcial. No hay `fsync` ni `os.replace`.
* Crea `ruta_csv.parent` con `mkdir(parents=True, exist_ok=True)`.
* Sin ordenamiento de filas; columnas en el orden de §4.7.

---

## 7. Ejemplos de uso

### 7.1 Escaneo de carpeta con progreso (uso real en `app_acel_rsa.py:273`)

```python
from pathlib import Path
from gestor_lote_evt import escanear_carpeta_evt

def _al_avanzar(actual: int, total: int, etiqueta: str) -> bool:
    progreso.setValue(actual)
    progreso.setLabelText(f"{actual}/{total} — {etiqueta}")
    return not progreso.wasCanceled()

items, total, duplicados = escanear_carpeta_evt(
    Path(r"C:\datos\lote_2024_01"),
    deduplicar_sha1=True,
    motor="kw_re",
    directorio_dia=Path(r"G:\Mi unidad\DIA"),   # solo lectura
    callback_progreso=_al_avanzar,
)
```

### 7.2 Exportación MiniSEED de un ítem clasificado

```python
from pathlib import Path
from kinemetrics_evt import leer_evt
from gestor_lote_evt import (
    registro_evt_a_stream, escribir_mseed_atomico, guardar_item_en_log_carpeta,
)

reg = leer_evt(item.ruta, motor="kw_re")
st = registro_evt_a_stream(reg, en_unidades_fisicas_ms2=False)   # cuentas int32
destino = Path(r"D:\mseed") / item.ruta_mseed_exportado
item.encoding_mseed = escribir_mseed_atomico(st, destino)
item.ruta_mseed_exportado = str(destino)
guardar_item_en_log_carpeta(item)   # reescribe el clasificacion_evt.csv de su carpeta
```

### 7.3 Consulta puntual de catálogo `DIA/`

```python
from datetime import datetime
from pathlib import Path
from gestor_lote_evt import buscar_evento_en_directorio_dia

texto, tipo, dt_cat = buscar_evento_en_directorio_dia(
    datetime(2024, 1, 1, 12, 34, 56), Path(r"G:\Mi unidad\DIA"), tolerancia_min=5
)
# texto -> "SISMO (20240101_123430, Δ=26s)" | "Sin coincidencia en catálogo" | ""
```

### 7.4 Resumen de lote

```python
from pathlib import Path
from gestor_lote_evt import exportar_resumen_lote_csv

exportar_resumen_lote_csv(items, Path(r"D:\salidas\resumen_lote_evt.csv"))
```

### 7.5 Homologación manual y validación

```python
from gestor_lote_evt import (
    normalizar_codigo_estacion_evt, normalizar_codigo_estacion_directorio,
    validar_estacion_en_catalogo,
)

normalizar_codigo_estacion_evt("mzc")              # -> "MACI"
normalizar_codigo_estacion_directorio("MazarCima")  # -> "MACI"
validar_estacion_en_catalogo("MACI")                # -> (True, "<nombre en estaciones.csv>")
```

---

## 8. Riesgos, limitaciones y deuda técnica

### Discrepancias código ↔ documentación (no corregidas)

* **D1. El módulo no corrige el reset a 1980.** El docstring de cabecera (l.10) promete «Corrección automática de relojes reseteados a 1980 (por ruta o mtime)», pero `corregir_tiempo_reset_1980()` devuelve `dt_inicio` intacto e ignora `ruta_archivo`. Solo **marca** el aviso. Consecuencia funcional: nombres `*.mseed` con fecha 1980 y `Trace.stats.starttime` en 1980.
* **D2. Umbral 1995 vs. "1980".** `detectar_reloj_reseteado()` usa `year <= 1995` mientras el nombre de la función y el aviso hablan de 1980; además el docstring dice «anterior a 1995» cuando el código incluye 1995.
* **D3. `tipo_catalogo` se pierde.** Se calcula en `escanear_carpeta_evt()`/`cargar_lista_csv_evt()` pero **no** está en `COLUMNAS_LOG_CARPETA` ni en el resumen: tras reiniciar la GUI se pierde el tipo (`SISMO/FF/FC`).
* **D4. Tolerancia de catálogo no configurable.** `escanear_carpeta_evt()` y `cargar_lista_csv_evt()` no exponen `tolerancia_min`; ±5 min queda cableado.
* **D5. Estado `Duplicado` no documentado** en el comentario de la dataclass (l.193) ni en el docstring del módulo, aunque se escribe en el CSV.
* **D6. `estacion_sugerida` no se persiste**, así que en el arranque siguiente la heurística de carpeta se recalcula y puede diferir de `estacion` (homologada) sin traza de la discrepancia.
* **D7. Claves identidad inertes en la heurística de ruta.** `sugerir_estacion_desde_ruta()` exige `hom != parte`; por eso las entradas `CICA→CICA`, `MABA→MABA`, `MACI→MACI`, `MADE→MADE`, `UCET→UCET` nunca producen sugerencia. Un lote organizado en carpetas llamadas exactamente `MABA`/`UCET`/`CICA` devuelve `""`.
* **D8. `RegistroEVT.tiempo_disparo` ignorado.** El código usa `tiempo_inicio`; si el `.EVT` está recortado con pre-evento, el `starttime` del MiniSEED no coincide con el origen.

### Riesgos de I/O y sistema de archivos

* **R1. Escritura no atómica del resumen.** `exportar_resumen_lote_csv()` trunca con `open("w")`; un corte deja `resumen_lote_evt.csv` incompleto.
* **R2. Ventana destructiva en los reintentos.** Tanto `guardar_log_carpeta()` como `escribir_mseed_atomico()`, al agotar los 3 intentos, hacen `unlink()` del destino antes del `os.replace()` final: si ese último replace falla, **se pierde el archivo previo** y queda un `.tmp` huérfano (`.clasificacion_evt.csv.tmp`, `.<nombre>.tmp`). Además, la excepción del tercer intento **se propaga**.
* **R3. I/O parcial en el log.** `guardar_log_carpeta()` reescribe el CSV completo; si el proceso muere después del `unlink` y antes del `replace`, la carpeta queda sin log y la siguiente ejecución pierde clasificaciones (`cargar_log_carpeta` devuelve `{}` y todo vuelve a `Pendiente`).
* **R4. CSV corrupto silencioso.** Cualquier `Exception` en `cargar_log_carpeta()` se traga con `return {}`; un log dañado se sobrescribe con lo que haya en memoria, perdiendo las filas no re-descubiertas.
* **R5. Permisos y carpetas de red.** Los `os.replace` sobre unidades de red (`G:\Mi unidad\DIA\`, SMB) pueden fallar de forma intermitente; el reintento de 0.05/0.1 s es muy corto para SMB y no hay reintento exponencial.
* **R6. Rutas con acentos y espacios.** Todo el manejo es `pathlib` + `utf-8`, pero el catálogo `estaciones.csv` y los CSV de `DIA/` se leen con fallback `latin-1`; una fila con acentos en `latin-1` entra como texto distinto y `nombre_estacion_oficial` puede quedar mal mostrado. Los nombres de archivo con acentos se ordenan por bytes (`sorted`), no de forma natural.
* **R7. Rendimiento: doble lectura.** Cada `.EVT` se lee dos veces en la primera pasada (SHA-1 sobre el archivo completo + `leer_evt`). En lotes de varios miles de archivos sobre red es el cuello de botella principal.
* **R8. `rglob` sin control de ciclos.** En Python 3.9 `Path.rglob("*")` sigue directorios enlazados (junctions/symlinks de Windows) sin límite de profundidad ni detección de ciclos; una unidad con acceso directo circular puede colgar el escaneo.
* **R9. `stat()`/`calcular_sha1()` sin `try`.** Un archivo borrado o bloqueado entre el `rglob` y el `stat`/hash aborta el escaneo completo (no hay captura por archivo, a diferencia de `leer_evt`).
* **R10. Colisión de nombres MiniSEED.** El nombre `{COD}_{AAAAMMDD_HHMMSS}.mseed` depende solo de estación y tiempo de inicio: dos `.EVT` distintos (p. ej. dos disparos con la misma marca de reloj reseteada a 1980) **colisionan** y el segundo sobrescribe al primero vía `os.replace`. No hay verificación de existencia previa ni sufijo de unicidad.
* **R11. Log indexado por nombre, no por ruta.** La clave es `ruta.name`: dos archivos homónimos en carpetas distintas están en CSVs distintos (correcto), pero renombrar un archivo crea una fila nueva y deja la vieja huérfana para siempre (nunca se purga).
* **R12. `guardar_item_en_log_carpeta()` en bucle es O(n²).** La GUI lo llama por cada evento exportado y cada llamada relee y reescribe el CSV completo de la carpeta.
* **R13. `_CACHE_ESTACIONES` nunca se invalida.** Editar `estaciones.csv` en caliente no surte efecto hasta reiniciar el proceso.

### Deuda técnica y dependencias

* **T1. Dependencia dura de ObsPy en el import.** `from obspy import Stream, Trace, UTCDateTime` (l.27) impide usar el escaneo/CSV en un entorno sin ObsPy, aunque esas funciones no lo necesiten.
* **T2. Ruta del catálogo fuera del paquete.** `RUTA_ESTACIONES_CSV` depende del layout del repositorio (`.../procesamiento/datos/estaciones.csv`); mover `acel_rsa` rompe la ruta en silencio (devuelve `{}`, todos `en_estaciones_csv=False`).
* **T3. Imports vestigiales**: `field` (l.18) y `timedelta` (l.19) no se usan.
* **T4. Duplicación de lógica** entre la rama "archivo nuevo" (l.559–586) y `cargar_lista_csv_evt()` (l.641–655): dos copias de la secuencia `leer_evt → homologar → reset → catálogo`, con campos rellenados de forma distinta.
* **T5. Encodings y formatos mágicos dispersos.** `"%Y-%m-%d %H:%M:%S"`, `"%Y%m%d_%H%M%S"`, `"%Y%m%d"` y la coma/`;` están repetidos como literales sin constantes.
* **T6. `fsync` inefectivo.** Se hace sobre un descriptor de lectura y con `except: pass`: no garantiza durabilidad, aunque el `os.replace` sí da atomicidad lógica.
* **T7. Sin tests en el paquete.** No hay archivos de prueba junto al módulo; la verificación es manual vía GUI.
* **T8. `estado_revision` es `str` libre.** No hay `Enum` ni validación: un CSV editado a mano con `"sismo"` (minúsculas) no coincide con ninguna comparación (`== "Sismo"`).

---

## 9. Checklist de verificación

- [ ] `python -m py_compile acel_rsa/src/gestor_lote_evt.py` limpio (no ejecutado en esta sesión: prohibido ejecutar Python).
- [ ] Cobertura documental: 18 definiciones de nivel superior (`^class ` + `^def `) = **1 clase + 17 funciones**, todas presentes en §5/§6.
- [ ] Firmas del §6 copiadas literalmente del código, con anotaciones y defaults (`deduplicar_sha1=True`, `motor="kw_re"`, `directorio_dia=None`, `persistir_log_por_carpeta=True`, `callback_progreso=None`, `tolerancia_min=5`, `en_unidades_fisicas_ms2=False`, `gravedad_gal=GRAVEDAD_CUENCA_GAL`).
- [ ] `clasificacion_evt.csv`: 16 columnas en el orden de `COLUMNAS_LOG_CARPETA`, `utf-8`, coma, `\r\n`, filas `sorted()`.
- [ ] `resumen_lote_evt.csv`: 11 columnas en el orden de l.754–758, `utf-8`, coma, sin ordenar, **no atómico**.
- [ ] `ItemLoteEVT`: 18 campos con default correcto y `estado_revision="Pendiente"`.
- [ ] Los 18 códigos canónicos de §4.4 coinciden con la unión de ambos diccionarios.
- [ ] MiniSEED: `reclen=512`, `encoding` en `{STEIM1, FLOAT32, FLOAT64}`, `tmp` + `os.replace`, `ValueError` con stream vacío.
- [ ] Reset 1980: confirmar que la fecha **no se altera** (D1) antes de asumir cualquier "corrección".
- [ ] Contraste `DIA/`: tolerancia ±300 s y solo el día del `.EVT` (no días vecinos).
- [ ] Mermaid de §2 renderiza sin nodos rotos (todos los labels con caracteres especiales van entre comillas).
- [ ] Ningún archivo fuera de `acel_rsa/` fue modificado; `gestor_lote_evt.py` intacto.

---

### Pendientes de verificación (no comprobables en esta sesión)

1. Existencia y contenido real de `C:\Proyectos\rsa_sismologia\procesamiento\datos\estaciones.csv` (fuera del Scope Lock) y de su separador `;` con ≥18 columnas.
2. Layout real de `G:\Mi unidad\DIA\`: se asume `AAAA/MM/AAAAMMDD000000.csv`, `AAAAMMDD000000.csv` o `AAAAMMDD_estaciones.csv`; no verificado (prohibido tocar `G:`).
3. Comportamiento real de `os.replace` sobre la unidad de red usada en producción.
4. Compatibilidad exacta de ObsPy instalado con `encoding="FLOAT64"` y `reclen=512` (no ejecutado).
5. Si el motor `"obspy"` de `leer_evt` rellena `canales_seleccionados` con el mismo criterio que `"kw_re"` (afecta a cuántas trazas genera `registro_evt_a_stream`).
