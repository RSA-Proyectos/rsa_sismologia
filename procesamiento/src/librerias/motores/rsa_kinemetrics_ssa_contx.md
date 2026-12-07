---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kinemetrics_ssa.py
temas: [ssa, kinemetrics, ssa1, ssa2, binario, struct, cabecera_256b, bloques_datos, ascii, hed, evt, altus, mseed, steim1, acelerogramas, pga]
generado: 2026-12-05
---

# `kinemetrics_ssa.py` — Contexto Técnico

> Lector binario puro Python de archivos Kinemetrics SSA-1/SSA-2 (`.SSA`) que materializa en memoria `RegistroSSA`/`InfoCanalSSA` y exporta a ASC (`.001..004` + `.HED` + `.HDR`), a `.EVT` Altus de 16 bits y a MiniSEED STEIM1.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kinemetrics_ssa.py`
**LOC**: 442 | **Lenguaje**: Python 3.9 | **Dependencias**: `dataclasses`, `datetime`, `pathlib`, `struct` (`unpack`), `typing`, `numpy`; `kinemetrics_evt` (`GRAVEDAD_CUENCA_GAL`, `GRAVEDAD_KW_GAL`, `escribir_evt_desde_series`); `obspy` (import diferido dentro de `exportar_ssa_a_mseed`)
**Tipo**: biblioteca importable (sin `main()`; los CLI son `ssa2asc.py` y `ssa2evt.py`)

---

## 1. Propósito y alcance

El módulo sustituye a las utilidades Win16 de Kinemetrics (`SSA2ASC.EXE`, `SSA2PHF`, `ConverSSAtoEVT`) por una implementación Python que lee el formato binario propietario `.SSA` y lo proyecta a tres destinos:

1. **ASC (texto)**: un archivo por canal con una muestra por línea en voltios (`%12.9f`), más la cabecera cruda de 256 B (`.HED`) y, opcionalmente, un resumen legible (`.HDR`).
2. **EVT Altus**: conversión 12 bits → 16 bits (`cuentas << 4`) delegando la escritura binaria en `kinemetrics_evt.escribir_evt_desde_series()`, lo que preserva exactamente la relación cuentas→voltios.
3. **MiniSEED**: `reclen=512`, `encoding='STEIM1'`, con los conteos crudos de 12 bits como `int32`.

**Dentro del alcance**: cabecera de 256 B, lectura de bloques de datos de tamaño fijo, decodificación de coordenadas/ganancias/rangos, y las tres exportaciones.

**Fuera del alcance (no implementado)**: decodificación de los *timecodes* de bloque (solo se almacenan), lectura de SSA comprimidos (`comprimido_flag` se guarda pero no se interpreta), verificación de checksum (el formato SSA no expone uno en el código), escritura de `.SSA`, y cualquier forma de remuestreo o corrección de línea base.

**Consumidores verificados** (grep en `acel_rsa/src`): `quicktalk_rsa.py` (líneas 37-40, 525-539), `ssa2evt.py` (línea 12, 36-43) y `ssa2asc.py` (línea 9, 21-26). No se detectaron importadores fuera de ese conjunto.

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    A["Archivo .SSA binario (LE, cabecera 256 B)"] --> B["leer_ssa()"]
    B --> C["RegistroSSA"]
    B --> D["InfoCanalSSA x N (N = 1..4)"]
    C --> E["exportar_ssa2asc()"]
    E --> E1["stem.001 .. stem.004 (ASCII, CRLF)"]
    E --> E2["stem.HED (256 B crudos)"]
    E --> E3["stem.HDR (texto latino-1, opcional)"]
    C --> K["generar_texto_ssa_hdr()"]
    K --> E3
    C --> F["exportar_ssa_a_evt()"]
    F --> G["escribir_evt_desde_series() (kinemetrics_evt.py)"]
    G --> H["stem.EVT (16 bits, cabecera 2040 B, big-endian)"]
    C --> I["exportar_ssa_a_mseed()"]
    I --> J["stem.mseed (STEIM1, reclen=512)"]
```

Flujo interno de `leer_ssa()`:

1. `Path(ruta_archivo).is_file()` → `FileNotFoundError` si falta; `read_bytes()` completo a memoria (no hay lectura por streaming).
2. Valida `len(raw) >= 256`; `struct.unpack(SSA_HEADER_FMT, raw[:256])` → tupla de 109 valores.
3. Selecciona por **índice posicional** los campos usados (`v[0]`, `v[3]`, … `v[108]`), sin nombres simbólicos: el acoplamiento al layout es total.
4. Valida `1 <= hnchan <= 4`; construye `tiempo_inicio` con *clamping* de cada componente y `try/except ValueError` que degrada a `1980-01-01`.
5. Calcula `fs = 1000.0 / hsper`, `rango_g` y `sensibilidad_nom = 2.5 / rango_g`.
6. Calcula bloques: `tam_bloque = 32 + hnchan*512`; `n_bloques = min(declarados_en_cabecera, disponibles_por_tamaño)`.
7. Itera bloques: guarda los 32 B de timecode en crudo, lee `hnchan*512` B, `np.frombuffer(..., '<u2') - 0x800`, `reshape(256, hnchan).T` y apila con `np.hstack`.
8. Materializa un `InfoCanalSSA` por canal y retorna `RegistroSSA`.

---

## 3. Dependencias

| Dependencia | Uso concreto | Acoplamiento |
|---|---|---|
| `struct.unpack` | Decodificación de la cabecera de 256 B con `SSA_HEADER_FMT` | Crítico: cualquier divergencia del layout real rompe la lectura con `struct.error` (no capturado). |
| `numpy` | `frombuffer`, `reshape`, `hstack`, conversiones a `float64`/`int32` | Obligatoria incluso para leer solo la cabecera (import a nivel de módulo). |
| `dataclasses` | `@dataclass` en `InfoCanalSSA` y `RegistroSSA` | `field(default_factory=...)` para arrays y listas. |
| `pathlib.Path` | Rutas, `stem`, `with_suffix`, `resolve`, `mkdir` | Convención Windows/Linux. |
| `datetime`/`timedelta` | Época de los archivos SSA (`1980 + hyear`) y cálculo de `tiempo_disparo` | Sin zona horaria (*naive*). |
| `kinemetrics_evt.GRAVEDAD_KW_GAL` | Default de `InfoCanalSSA.obtener_gales()` (981.0 gal) | Constante de ingeniería inversa de `KW2CNTS32.exe`. |
| `kinemetrics_evt.GRAVEDAD_CUENCA_GAL` | Default usado en `generar_texto_ssa_hdr()` para la columna PGA (978.2158014 gal) | **Inconsistente** con el default de `obtener_gales()`. Ver §8. |
| `kinemetrics_evt.escribir_evt_desde_series` | Serialización binaria del `.EVT` | Contrato de 15 parámetros; el módulo SSA no escribe EVT por sí mismo. |
| `obspy` (`Stream`, `Trace`, `UTCDateTime`) | Solo dentro de `exportar_ssa_a_mseed` | Import diferido: `ImportError` en tiempo de llamada, no de importación. |

**Nota de empaquetado**: los imports son absolutos (`from kinemetrics_evt import ...`), por lo que el módulo requiere que `acel_rsa/src` esté en `sys.path` (layout plano). No se usan imports relativos ni `src/__init__.py`.

---

## 4. Contratos de datos

### 4.1 Cabecera `.SSA` — 256 B (`0x000`–`0x0FF`)

- **Endianness**: *little-endian* (prefijo `<` del formato).
- **Alineación**: ninguna (struct de C empaquetado, `int` = 16 bits).
- **Formato literal**: `SSA_HEADER_FMT = "<9h2B4h9B10B17B8h6Bhh4Bh4Bh12h4B4h16s32s8s54s8B"` → 256 B exactos.
- **Cadenas**: bytes *NUL-terminated* decodificados con `_decodificar_str_ssa()` → corte en el primer `\x00`, `latin-1` con `errors="replace"` y `strip()`.

| Campo (struct `hdrs`) | Índice `v[i]` | Offset | Tamaño | Tipo | Uso en el código |
|---|---|---|---|---|---|
| `iopevtnum` (nº de evento) | 0 | 0x000 | 2 | `int16` | `numero_evento` |
| — (reservado) | 1–2 | 0x002 | 4 | `int16` | no usado |
| `drcbegblk` (bloque inicial) | 3 | 0x006 | 2 | `int16` | recuento de bloques |
| `drcendblk` (bloque final) | 4 | 0x008 | 2 | `int16` | recuento de bloques |
| — (reservado) | 5–8 | 0x00A | 8 | `int16` | no usado |
| *canales instalados* | 9 | 0x012 | 1 | `uint8` | `max_canales` (con fallback a `hnchan`) |
| — (reservado) | 10 | 0x013 | 1 | `uint8` | no usado |
| `snum` (nº de serie) | 11 | 0x014 | 2 | `int16` | `numero_serie` |
| `vmbatt` (batería principal) | 12 | 0x016 | 2 | `int16` | `bateria_principal_raw` (crudo) |
| `vrbatt` (batería RAM) | 13 | 0x018 | 2 | `int16` | `bateria_ram_raw` (crudo) |
| — (reservado) | 14 | 0x01A | 2 | `int16` | no usado |
| — (reservado) | 15–23 | 0x01C | 9 | `uint8` | no usado |
| `gain[0..3]` (código de ganancia) | 28–31 | 0x029–0x02C | 1 c/u | `uint8` | `codigo_ganancia` → `GANANCIAS_SSA` |
| — (reservado) | 32–33 | 0x02D | 2 | `uint8` | no usado |
| `nchan` (canales grabados) | 34 | 0x02F | 1 | `uint8` | `num_canales`; validado 1..4 |
| `sper` (periodo de muestreo) | 35 | 0x030 | 1 | `uint8` | `periodo_muestreo_ms`; 0 → forzado a 5 |
| — (reservado) | 36–45 | 0x031 | 10 | `uint8` | no usado |
| `pemcd` (código pre-evento) | 46 | 0x03B | 1 | `uint8` | `PEM_SCANS_SSA` → `pre_evento_seg` |
| `cflag` (comprimido) | 47 | 0x03C | 1 | `uint8` | `comprimido_flag` (no interpretado) |
| — (reservado) | 48 | 0x03D | 1 | `uint8` | no usado |
| `mincd` (runtime mínimo) | 49 | 0x03E | 1 | `uint8` | `MIN_RUNTIME_SSA` |
| `peccd` (código post-evento) | 50 | 0x03F | 1 | `uint8` | `POST_EVENT_SSA` |
| `max[0..3]` (cuentas máx. cab.) | 51–54 | 0x040–0x046 | 2 c/u | `int16` | `max_cuentas_hdr` (informativo) |
| `min[0..3]` (cuentas mín. cab.) | 55–58 | 0x048–0x04E | 2 c/u | `int16` | `min_cuentas_hdr` (informativo) |
| `fscd` (código de fondo de escala) | 59 | 0x050 | 1 | `uint8` | `FONDOS_ESCALA_G_SSA` → `rango_g` |
| — (reservado) | 60–64 | 0x051 | 5 | `uint8` | no usado |
| — (reservado) | 65 | 0x056 | 2 | `int16` | no usado |
| `ltdeg` (latitud, grados+90) | 66 | 0x058 | 2 | `int16` | `latitud` |
| `ltmin` | 67 | 0x05A | 1 | `uint8` | `latitud` |
| `ltsec` | 68 | 0x05B | 1 | `uint8` | `latitud` |
| `ltfsec` (centésimas de s) | 69 | 0x05C | 1 | `uint8` | `latitud` |
| — (reservado) | 70 | 0x05D | 1 | `uint8` | no usado |
| `lgdeg` (longitud, grados+180) | 71 | 0x05E | 2 | `int16` | `longitud` |
| `lgmin` | 72 | 0x060 | 1 | `uint8` | `longitud` |
| `lgsec` | 73 | 0x061 | 1 | `uint8` | `longitud` |
| `lgfsec` | 74 | 0x062 | 1 | `uint8` | `longitud` |
| — (reservado) | 75 | 0x063 | 1 | `uint8` | no usado |
| `elv` (elevación en pies) | 76 | 0x064 | 2 | `int16` | `elevacion_pies` / `elevacion_m` |
| `dn/de/du` por canal (12 valores) | 77–88 | 0x066–0x07C | 2 c/u | `int16` | `desplazamiento_n/e/u` |
| `alt[0..3]` (altitud, valor−90) | 89–92 | 0x07E–0x081 | 1 c/u | `uint8` | `altitud_deg` |
| `az[0..3]` (azimut) | 93–96 | 0x082–0x088 | 2 c/u | `int16` | `azimut` |
| `id` (4 cadenas de 4 caracteres) | 97 | 0x08A–0x099 | 16 | `char[4][4]` | `chan_id` por canal (latin-1) |
| `cmnt` (comentario) | 98 | 0x09A–0x0B9 | 32 | `char[32]` | `comentario` |
| `tofs` (reservado, 8 B) | 99 | 0x0BA–0x0C1 | 8 | `char[8]` | **no usado** |
| — (reservado, 54 B) | 100 | 0x0C2–0x0F7 | 54 | `uint8` | **no usado** |
| `hsec` (centésimas de segundo) | 101 | 0x0F8 | 1 | `uint8` | `tiempo_inicio` |
| `hour` | 102 | 0x0F9 | 1 | `uint8` | `tiempo_inicio` |
| `minute` | 103 | 0x0FA | 1 | `uint8` | `tiempo_inicio` |
| `second` | 104 | 0x0FB | 1 | `uint8` | `tiempo_inicio` |
| `month` | 105 | 0x0FC | 1 | `uint8` | `tiempo_inicio` |
| `day` | 106 | 0x0FD | 1 | `uint8` | `tiempo_inicio` |
| `year` (años desde 1980) | 107 | 0x0FE | 1 | `uint8` | `tiempo_inicio` |
| `_htofs` | 108 | 0x0FF | 1 | `uint8` | no usado (asignado a `_htofs`) |

> **Nota de fidelidad**: el código **no nombra** los campos de la cabecera; accede por índice (`v[0]`…`v[108]`). Los nombres de la primera columna son la convención de `SSA2ASC.H` citada en el docstring y **deben confirmarse** contra un archivo real (ver §9); los offsets, tamaños y tipos sí se derivan mecánicamente de `SSA_HEADER_FMT`.

### 4.2 Bloques de datos (a partir del offset 256)

| Segmento | Tamaño | Contenido |
|---|---|---|
| Timecode de bloque | 32 B | Se almacena **crudo** en `RegistroSSA.timecodes_bloques`; nunca se decodifica ni se valida. |
| Muestras | `hnchan * 512` B | `256 scans` × `hnchan` canales × 2 B. |
| **Tamaño de bloque** | `32 + hnchan*512` | `tam_bloque`: 544 B con 1 canal, 1056 B con 2, 1568 B con 3, 2080 B con 4. |

- **Tipo de muestra**: `uint16` little-endian (`dtype="<u2"`) en **offset binary**; la conversión es `cuentas = raw - 0x800` (2048). Rango nominal 12 bits: `−2048..+2047`.
- **Orden**: `muestras.reshape((256, hnchan)).T` → **intercalado por scan** en disco (scan 0: ch1..chN, scan 1: ch1..chN, …); en memoria cada canal queda contiguo de 256 muestras; los bloques se concatenan con `np.hstack`.
- **Escala física**:
  - Voltios: `V = cuentas * (5.0/4096) / ganancia`, con `SSA_WEIGHT_V_PER_COUNT = 5.0/4096 = 2.5/2048` (±2.5 V sobre 12 bits).
  - g: `g = V / sensibilidad_vg`, con `sensibilidad_vg = 2.5 / rango_g`.
  - gales: `gal = g * gravedad_gal` (default `GRAVEDAD_KW_GAL = 981.0`).

### 4.3 Tablas de decodificación (constantes de módulo)

| Tabla | Claves → valor | Efecto |
|---|---|---|
| `GANANCIAS_SSA` | `0→1.0`, `1→2.0`, `2→4.0`, `4→8.0` | Códigos no listados (p. ej. 3) caen a `1.0` por `.get(..., 1.0)`. |
| `FONDOS_ESCALA_G_SSA` | `0→2.0`, `1→1.0`, `2→0.5`, `3→0.25`, `4→0.1` g | Códigos no listados caen a `2.0`. |
| `PEM_SCANS_SSA` | `0→0`, `1→256`, `2→512`, `3→1024`, `4→2048`, `5→3072` scans | `pre_evento_seg = scans / fs`. |
| `MIN_RUNTIME_SSA` | `0→12`, `1→17`, `2→32`, `3→62` s | Metadato informativo. |
| `POST_EVENT_SSA` | `0→10`, `1→15`, `2→30`, `3→60` s | Se propaga a `post_evento_seg` del EVT. |
| `SSA_HEADER_SIZE` | 256 | Validación de tamaño mínimo. |
| `SSA_TIME_SIZE` | 32 | Timecode por bloque. |
| `SSA_DATA_SIZE_PER_CH` | 512 (256 muestras × 2 B) | Tamaño de datos por canal y bloque. |

### 4.4 `InfoCanalSSA` (15 campos)

| Campo | Tipo | Default | Origen |
|---|---|---|---|
| `numero_canal` | `int` | — (requerido) | índice 1-based |
| `chan_id` | `str` | `""` | `id[idx*4:(idx+1)*4]`; fallback `f"Ch{num_ch}"` |
| `codigo_ganancia` | `int` | `0` | `gain[idx]` |
| `ganancia` | `float` | `1.0` | `GANANCIAS_SSA` |
| `fullscale_v` | `float` | `2.5` | constante |
| `rango_g` | `float` | `2.0` | `FONDOS_ESCALA_G_SSA` |
| `sensibilidad_vg` | `float` | `1.25` | `2.5 / rango_g` |
| `azimut` | `int` | `0` | `az[idx]` |
| `altitud_deg` | `int` | `0` | `alt[idx] - 90` |
| `desplazamiento_n/e/u` | `int` | `0` | `dn/de/du` |
| `max_cuentas_hdr` / `min_cuentas_hdr` | `int` | `0` | `max[idx]` / `min[idx]` |
| `cuentas_crudas` | `np.ndarray[int32]` | `array([], int32)` | matriz de bloques |

### 4.5 `RegistroSSA` (25 campos + 1 propiedad)

`ruta_archivo` (`Path`, requerido), `numero_evento`, `numero_serie`, `num_canales`, `max_canales`, `periodo_muestreo_ms`, `frecuencia_muestreo`, `num_bloques`, `duracion_seg`, `pre_evento_seg` (`float`), `post_evento_seg` (`int`), `tiempo_minimo_seg` (`int`), `tiempo_inicio` (`datetime`, default `1980-01-01`), `comentario`, `latitud`, `longitud`, `elevacion_pies` (`int`), `elevacion_m` (`float`), `rango_g`, `bateria_principal_raw`, `bateria_ram_raw`, `comprimido_flag`, `cabecera_cruda` (`bytes`, 256 B), `timecodes_bloques` (`List[bytes]`, 32 B por bloque), `canales` (`Dict[int, InfoCanalSSA]`), más la propiedad `num_muestras`.

### 4.6 Salidas en disco

| Artefacto | Formato | Regla de nombre |
|---|---|---|
| ASC por canal | Texto ASCII, `f"{voltios:12.9f}"` + fin de línea, `newline="\r\n"` (CRLF) | `<stem>.001`, `<stem>.002`, … (un archivo por canal, `num_ch` con 3 dígitos) |
| `.HED` | Binario, 256 B idénticos a la cabecera leída | `<stem>.HED` (si `generar_hed=True`) |
| `.HDR` | Texto `latin-1` de 10+`N` líneas | `<stem>.HDR` (si `generar_hdr_texto=True`) |
| `.EVT` | Binario Altus de 16 bits, cabecera 2040 B big-endian, frames de `fs//10` scans | `<stem>.EVT` o `ruta_evt_salida` |
| `.mseed` | MiniSEED `reclen=512`, `STEIM1` | `<stem>.mseed` o `ruta_mseed_salida` |

---

## 5. API — Clases

### 5.1 `InfoCanalSSA` (`@dataclass`, línea 68)

Metadatos y serie temporal de un canal. Sin lógica de lectura: es un contenedor pasivo que recibe los valores ya decodificados.

| Método | Firma literal | Retorno | Notas |
|---|---|---|---|
| `obtener_voltios` | `def obtener_voltios(self) -> np.ndarray:` | `float64` | `cuentas * (SSA_WEIGHT_V_PER_COUNT / max(ganancia, ε))`; protege `ganancia <= 0` con `1.0`. |
| `obtener_g` | `def obtener_g(self) -> np.ndarray:` | `float64` | `voltios / sensibilidad_vg`; protege `sensibilidad_vg <= 0` con `1.25`. |
| `obtener_gales` | `def obtener_gales(self, gravedad_gal: float = GRAVEDAD_KW_GAL) -> np.ndarray:` | `float64` | `g * gravedad_gal`; **default 981.0 gal** (no la gravedad de Cuenca). |

### 5.2 `RegistroSSA` (`@dataclass`, línea 102)

Representación completa del archivo. No tiene métodos de negocio; la única lógica es la propiedad `num_muestras`.

| Miembro | Firma literal | Retorno | Notas |
|---|---|---|---|
| `num_muestras` | `def num_muestras(self) -> int:` (`@property`) | `int` | Tamaño del array del **primer** canal (`next(iter(canales.values()))`); `0` si no hay canales. Asume igual longitud en todos los canales. |

---

## 6. API — Funciones

### 6.1 Firmas literales (verbatim, líneas 138–442)

```python
def _decodificar_str_ssa(raw: bytes) -> str:
def leer_ssa(ruta_archivo: str | Path) -> RegistroSSA:
def generar_texto_ssa_hdr(reg: RegistroSSA) -> str:
def exportar_ssa2asc(
    ruta_ssa: str | Path,
    directorio_salida: Optional[str | Path] = None,
    generar_hed: bool = True,
    generar_hdr_texto: bool = False,
) -> Dict[str, Path]:
def exportar_ssa_a_evt(
    ruta_ssa: str | Path,
    ruta_evt_salida: Optional[str | Path] = None,
    station_id: Optional[str] = None,
) -> Path:
def exportar_ssa_a_mseed(
    ruta_ssa: str | Path,
    ruta_mseed_salida: Optional[str | Path] = None,
    red: str = "RS",
    estacion: Optional[str] = None,
) -> Path:
```

### 6.2 Tabla de funciones

| # | Función | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| 1 | `_decodificar_str_ssa` | `raw: bytes` (campo de cadena de la cabecera) | `str` sin NUL final, `strip()` aplicado | Ninguna: `latin-1` con `errors="replace"` no falla | Ninguno (función pura) |
| 2 | `leer_ssa` | `ruta_archivo: str \| Path` | `RegistroSSA` con `ruta_archivo` resuelta (`Path.resolve()`) | `FileNotFoundError` (no existe o no es fichero); `ValueError` (tamaño < 256 B o `nchan` fuera de 1..4). **No valida el contenido**: un archivo ajeno ≥ 256 B se decodifica igual y produce valores absurdos | Lee el archivo completo en memoria (`read_bytes`); no escribe nada |
| 3 | `generar_texto_ssa_hdr` | `reg: RegistroSSA` | `str` con 10 líneas de cabecera + 1 por canal, terminado en `\n` | `AttributeError`/`TypeError` si `reg` no es `RegistroSSA`; `ValueError` de formato si `chan_id` excede el ancho `:4s` | Ninguno (puro); **usa `GRAVEDAD_CUENCA_GAL`** para el PGA del reporte |
| 4 | `exportar_ssa2asc` | `ruta_ssa`, `directorio_salida=None`, `generar_hed=True`, `generar_hdr_texto=False` | `Dict[str, Path]` con claves `ch_001..ch_00N`, `hed`, `hdr` | Las de `leer_ssa`; `OSError`/`PermissionError` al escribir | Crea `directorio_salida` (`mkdir(parents=True, exist_ok=True)`); **sobrescribe** `.001..004`, `.HED`, `.HDR` existentes sin aviso |
| 5 | `exportar_ssa_a_evt` | `ruta_ssa`, `ruta_evt_salida=None`, `station_id=None` | `Path` del `.EVT` escrito | Las de `leer_ssa`; `ValueError` de `escribir_evt_desde_series` (0 canales o >12); `OSError` de escritura | Crea el directorio de salida; escribe/reemplaza el `.EVT` |
| 6 | `exportar_ssa_a_mseed` | `ruta_ssa`, `ruta_mseed_salida=None`, `red="RS"`, `estacion=None` | `Path` del `.mseed` escrito | Las de `leer_ssa`; `ImportError` si `obspy` no está instalado; errores de `Stream.write` | Crea el directorio de salida; escribe/reemplaza el `.mseed` |

### 6.3 Detalle de los algoritmos clave

**`leer_ssa` — duración y bloques**

```text
tam_bloque   = 32 + hnchan * 512
n_hdr        = max(0, hdrcendblk - hdrcbegblk + 1)
n_disp       = (len(raw) - 256) // tam_bloque
n_bloques    = min(n_hdr, n_disp) si n_hdr > 0, si no n_disp
fs           = 1000.0 / hsper
duracion_seg = n_muestras / fs
```

**`exportar_ssa_a_evt` — equivalencia de escala**

```text
SSA (12 bits): V = cuentas12 * (2.5 / 2048) / ganancia
EVT (16 bits): V = cuentas16 * (2.5 / 32768) / ganancia
⇒ cuentas16 = cuentas12 * 16   (equivalente a << 4)
```

Metadatos de canal inyectados en el EVT: `chan_id`, `azimut`, `n/e/u`, `ganancia` (redondeada a `int`), `fullscale_v`, `sensibilidad_vg`, `amortiguamiento=0.7`, `frecuencia_natural_hz=50.0` y `rango_g = 2 si rango_g >= 2.0 else 3`. Fijos fuera del contrato: `codigo_instrumento=9`, `site_id=f"SSA-{numero_serie}"`, `bits_ad=16`, `tiempo_disparo = tiempo_inicio + pre_evento_seg`.

**`exportar_ssa_a_mseed` — mapeo de canales**

```text
prefijo_banda = "HN" si fs >= 80.0, si no "EN"
orientaciones = {1: "N", 2: "Z", 3: "E", 4: "1"}
network       = red[:2].upper()
station       = (estacion o f"S{numero_serie % 1000:03d}")[:5].upper()
location      = "00"
```

---

## 7. Ejemplos de uso

**7.1 Inspección de cabecera y canales**

```python
from kinemetrics_ssa import leer_ssa

reg = leer_ssa(r"C:\datos\20240115_SSA\EVT_0001.SSA")
print(reg.tiempo_inicio, reg.frecuencia_muestreo, reg.num_canales)
print(reg.comentario, reg.latitud, reg.longitud, reg.elevacion_m)
for num, ch in sorted(reg.canales.items()):
    print(num, ch.chan_id, ch.ganancia, ch.rango_g, ch.obtener_gales().max())
```

**7.2 Exportación ASC + HED + HDR (equivalente a `SSA2ASC.EXE`)**

```python
from kinemetrics_ssa import exportar_ssa2asc

generados = exportar_ssa2asc(
    r"EVT_0001.SSA",
    directorio_salida=r"C:\salidas\asc",
    generar_hed=True,
    generar_hdr_texto=True,
)
for clave, ruta in generados.items():
    print(clave, ruta)   # ch_001.., hed, hdr
```

**7.3 Conversión a EVT Altus y MiniSEED**

```python
from kinemetrics_ssa import exportar_ssa_a_evt, exportar_ssa_a_mseed

evt = exportar_ssa_a_evt(r"EVT_0001.SSA", station_id="CUEN")
mseed = exportar_ssa_a_mseed(r"EVT_0001.SSA", estacion="CUEN", red="RS")
```

**7.4 Uso real desde los CLI del paquete** (`ssa2evt.py`, líneas 36-43)

```python
out_evt = exportar_ssa_a_evt(arch, dir_out / f"{arch.stem}.EVT", station_id=args.estacion)
out_ms  = exportar_ssa_a_mseed(arch, dir_out / f"{arch.stem}.mseed", estacion=args.estacion)
```

---

## 8. Riesgos, limitaciones y deuda técnica

**Formato binario**

1. **Layout acoplado por índice posicional**: `leer_ssa` accede a `v[0]..v[108]` sin nombres. Un cambio de firmware SSA-1 vs SSA-2 en un campo intermedio desplaza todos los siguientes y produce valores absurdos **sin error** (excepto el rango de `hnchan`). No hay diagnóstico de plausibilidad (fechas, lat/lon, `fs`).
2. **Sin enmascarado a 12 bits**: `np.frombuffer(..., "<u2") - 0x800` acepta los 16 bits. Si la palabra trae basura en el nibble alto, las cuentas llegan a 63487 y los voltios/PGA resultantes son irreales. No hay `& 0x0FFF`.
3. **Timecodes de bloque no decodificados**: `timecodes_bloques` guarda 32 B por bloque pero nadie los interpreta. Un desfase de reloj intra-archivo (reset del SSA) no se detecta; el EVT/MiniSEED se escribe con una base de tiempo uniforme.
4. **Bloques sobrantes descartados en silencio**: si el archivo tiene más bloques que los declarados en cabecera, o un bloque final parcial, se descartan (`min(...)` y división entera) sin advertencia ni campo de diagnóstico (el `RegistroSSA` no tiene `advertencias`, a diferencia de `RegistroEVT`).
5. **Sin firma mágica ni validación de contenido**: un `.EVT` renombrado a `.SSA` (≥ 256 B) se decodifica sin error y produce `hnchan`, `hsper` y fechas absurdas; el único filtro real es `1 <= hnchan <= 4` y la fecha se degrada a 1980-01-01. No se comprueba `iopevtnum`, ni coherencia entre `nchan` y el tamaño del archivo, ni la plausibilidad de las coordenadas.

**Tiempo y coordenadas**

6. **Fecha degradada a la época sin aviso**: `datetime(...)` con `try/except ValueError: datetime(1980, 1, 1)`. Días imposibles (p. ej. `hday=30` en febrero) o meses inválidos hacen que el evento se feche en **1980-01-01** perdiendo la fecha real, sin log. Lo mismo con `hhsec > 99`, que se satura a `.999` en vez de fallar.
7. **`hsper == 0 → 5 ms`**: cualquier otro valor (1 → 1000 sps, 255 → 3.92 sps) se acepta tal cual; no se valida contra un conjunto de periodos soportados por el instrumento.
8. **Sentinelas de coordenadas**: `lat = ... if hltdeg != 0 else 0.0` y `lon = ... if hlgdeg != 0 else 0.0`. El centinela `0` corresponde a la codificación extrema (latitud −90° / longitud −180°), prácticamente inalcanzable en campo; el riesgo real es el inverso: una cabecera truncada o con basura en esos bytes produce **`lat=0.0, lon=0.0`** (golfo de Guinea), indistinguible de una posición válida. No existe valor "sin dato" (`None`/`NaN`) en `RegistroSSA`.
9. **Centésimas de segundo asumidas**: `ltfsec/100.0` y `lgfsec/100.0` dentro de `(seg + fsec/100)/3600`. Si el firmware guardara milésimas, cada unidad se interpretaría 10× mayor y el error de posición llegaría a ~28 m (99 × 0.009″ × ~31 m/″). No documentado en el código.

**Escalas y metadatos**

10. **Doble gravedad**: `obtener_gales()` usa `GRAVEDAD_KW_GAL = 981.0` por defecto, mientras `generar_texto_ssa_hdr()` pasa explícitamente `GRAVEDAD_CUENCA_GAL = 978.2158014`. Un mismo archivo reporta PGA distinto (≈0.28 %) según la ruta. La elección no está justificada en el código.
11. **Sensibilidad nominal, no real**: `sensibilidad_vg = 2.5 / rango_g` es una sensibilidad *de placa*, no la calibración del sensor. El `.EVT` generado hereda ese valor, por lo que `KW2ASC32`/`leer_evt` calcularán voltios/g distintas de las del SSA original si el sensor tiene sensibilidad certificada distinta.
12. **`rango_g → código EVT` sospechoso**: `"rango_g": 2 if ch.rango_g >= 2.0 else 3`. En `kinemetrics_evt.RANGOS_EPISENSOR` el código 2 es "2g" y el 3 es "1g"; por tanto un SSA con fondo de escala 0.5 g, 0.25 g o 0.1 g se etiqueta como **1 g** (y el de 2 g como 2 g). Pérdida/etiquetado erróneo de metadato en todos los casos ≠ 2 g.
13. **`codigo_instrumento=9` fijo** ("Etna") aunque el origen sea un SSA-1/SSA-2; el EVT declara un instrumento que no es el que grabó.
14. **Códigos desconocidos con default silencioso**: ganancia 3 → `1.0`; fondo de escala 5+ → `2.0` g. No hay `KeyError` ni advertencia.

**Exportaciones**

15. **Sobrescritura sin comprobación**: `exportar_ssa2asc`, `exportar_ssa_a_evt` y `exportar_ssa_a_mseed` reemplazan archivos existentes (`open("w")`, `write_bytes`, `Stream.write`) sin preguntar ni comparar contenido.
16. **`.HDR` con ancho fijo**: `f"{ch.chan_id:4s}"` lanza `ValueError` si un `chan_id` (decodificado de 4 B) excede 4 caracteres; no puede ocurrir con el layout actual, pero queda como contrato implícito.
17. **`encoding="ascii"` en ASC**: correcto para números, pero incompatible con cualquier extensión futura de encabezado textual en esos archivos.
18. **MiniSEED con conteos crudos**: `Trace(data=cuentas_crudas)` escribe los 12 bits como cuentas `int32` sin `calib`, `gain` ni respuesta instrumental. Un consumidor que no conozca la escala (`2.5/2048/ganancia`) obtendrá amplitudes sin sentido físico. Además `prefijo_banda` ("HN" vs "EN") depende solo de `fs >= 80`.
19. **Mapeo de orientaciones no verificado**: `{1:"N", 2:"Z", 3:"E", 4:"1"}` no está justificado ni contrastado con la convención del instrumento (habitual Z,N,E). Si el SSA graba Z en el canal 1, el MiniSEED queda con componentes cruzadas. **No documentado en el código**.
20. **`obspy` es dependencia oculta** de una función pública: el import está dentro de `exportar_ssa_a_mseed`, así que el fallo aparece en tiempo de ejecución, no al importar el módulo.
21. **`station_id` derivado de `comentario[:4]`**: puede contener espacios internos o caracteres no alfanuméricos; `escribir_evt_desde_series` trunca a 4 y rellena con NUL a 5 B, sin validación de código de estación.

---

## 9. Checklist de verificación

**Estructura y cobertura documental**

- [ ] `grep -nE '^class |^def ' kinemetrics_ssa.py` devuelve exactamente **2 clases** (`InfoCanalSSA`, `RegistroSSA`) y **6 funciones** de módulo (`_decodificar_str_ssa`, `leer_ssa`, `generar_texto_ssa_hdr`, `exportar_ssa2asc`, `exportar_ssa_a_evt`, `exportar_ssa_a_mseed`), todas presentes en §5/§6.
- [ ] Las 3 firmas de §6.1 coinciden carácter a carácter con las líneas 138-442 del módulo (incluidos defaults `generar_hed=True`, `red="RS"`).
- [ ] `len(unpack(SSA_HEADER_FMT, bytes(256))) == 109` y la suma de tamaños del formato es 256 (verificable con `struct.calcsize("<9h2B4h9B10B17B8h6Bhh4Bh4Bh12h4B4h16s32s8s54s8B")`).

**Lectura binaria**

- [ ] Un `.SSA` de 3 canales produce `tam_bloque == 32 + 3*512 == 1568` y `n_muestras % 256 == 0`.
- [ ] `reg.duracion_seg == reg.num_muestras / reg.frecuencia_muestreo` (tolerancia 1e-9).
- [ ] `reg.cabecera_cruda` mide 256 B y es idéntica a los primeros 256 B del archivo (comparación `bytes`).
- [ ] `reg.canales[k].cuentas_crudas.dtype == np.int32` y `abs().max() <= 2048` en un registro real (si se supera, aplicar §8.2).
- [ ] Archivo de 100 B → `ValueError` con el mensaje `demasiado pequeño`; ruta inexistente → `FileNotFoundError`.

**Exportaciones**

- [ ] `.001..00N` contienen `num_muestras` líneas cada uno y terminan en `\r\n` (verificar con editor hexadecimal o `Get-Content -Raw`).
- [ ] `.HED` == `reg.cabecera_cruda` byte a byte.
- [ ] `.EVT` generado se relee con `kinemetrics_evt.leer_evt()` sin excepciones, con `bits_ad == 16`, `num_canales == reg.num_canales` y `tiempo_inicio` igual al del SSA.
- [ ] Equivalencia de escala: `leer_evt(evt).canales[k].obtener_voltios(bits_ad=16) ≈ leer_ssa(ssa).canales[k].obtener_voltios()` (diferencia esperada 0, salvo redondeo de `ganancia` a entero).
- [ ] `.mseed` se lee con `obspy.read()`: `reclen == 512`, `encoding == "STEIM1"`, `stats.sampling_rate == reg.frecuencia_muestreo` y `stats.starttime` igual a `reg.tiempo_inicio`.

**Mermaid**

- [ ] El bloque de §2 renderiza sin errores: todas las etiquetas con paréntesis, puntos o `:` están entre comillas dobles; no hay `;` ni `#` dentro de las etiquetas.

**Pendientes de verificación (no comprobables solo con el código)**

- [ ] Confirmar contra un `.SSA` real de la RSA que `gain` está en `v[28..31]`, que `nchan` está en `v[34]`, y que `hfscd` está en `v[59]` (la documentación `SSA2ASC.H` no está en el repositorio dentro de `acel_rsa`).
- [ ] Confirmar la semántica de `drcbegblk`/`drcendblk` (¿inclusivo?, ¿numeración 0-based?).
- [ ] Confirmar si el nibble alto de las muestras es siempre 0.
- [ ] Confirmar el orden físico de canales (Z/N/E) para el mapeo MiniSEED.
