---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kinemetrics_evt.py
temas: [evt, kinemetrics, altus, k2, etna, mt-whitney, qdr, formato-binario, ingenieria-inversa, kw2asc, kw2cnts, kwphf, parametros-par, escritura-evt, checksum, endianness, 12-canales, 18-canales]
generado: 2026-12-05
---
# `kinemetrics_evt.py` — Contexto Técnico

> Lector/escritor binario puro Python del formato Kinemetrics Altus (`.EVT`, `.PAR`) reconstruido por ingeniería inversa de `KW2ASC32.exe` / `KW2CNTS32.exe` / `KWPHF32.exe`, con exportadores de texto equivalentes y conversión a gal/g/m/s²/V/cuentas.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kinemetrics_evt.py`
**LOC**: 1783 (1619 líneas no vacías) | **Lenguaje**: Python 3.9 | **Dependencias**: `dataclasses`, `datetime`, `math`, `pathlib`, `struct`, `typing`, `numpy` ; opcional `obspy` (import diferido)
**Tipo**: biblioteca importable (no tiene `main`)

## 1. Propósito y alcance

El módulo implementa, sin dependencia obligatoria de ObsPy, el parseo y la generación de los contenedores binarios del ecosistema Kinemetrics Altus:

1. **Lectura de `.EVT`** (registro de evento con frames de datos) mediante `leer_evt()`, con dos motores: `"kw_re"` (por defecto, ingeniería inversa) y `"obspy"` (delegación a `obspy.io.kinemetrics.evt.Evt`, sólo para comparación).
2. **Soporte dual de cabecera**: 12 canales (2040 B = `0x7F8`, versiones 100/110/130/140) y 18 canales (2736 B = `0xAB0`, versiones 120/150, tabla de canales en `0x3A0`).
3. **Parseo de `.PAR`** (archivo de parámetros del instrumento) con `leer_par()`, aceptando ruta a archivo o buffer crudo, con o sin TAG de 16 B.
4. **Generación de reportes de cabecera** tipo `KWPHF` (`.HDR`), `KW2ASC32` (`.SHD`) y `KWPARD` (`.FPR`).
5. **Exportadores de datos** equivalentes a las utilidades oficiales: `exportar_kw2asc()` (un `.NNN` por canal en voltios), `exportar_kw2cnts()` (`.1g1`… en gal o `.1c1`… en cuentas) y `exportar_kwphf()`.
6. **Escritura binaria**: `escribir_par()` (reescritura de campos editables preservando el resto del `.PAR`) y `escribir_evt_desde_series()` (construcción de un `.EVT` de 12 canales big-endian v1.30 a partir de arreglos NumPy; usado por `ssa2evt.py`).

Fuera de alcance (no implementado): escritura de `.EVT` de 18 canales, votantes (`VOTER`), módem (`MODEM_RW_PARMS`), compresión de frames (el flag se detecta pero no se descomprime) y corrección/applicación de `local_offset`.

Consumidores conocidos dentro de `acel_rsa/src`: `app_acel_rsa.py`, `gestor_lote_evt.py`, `lote_evt.py`, `kwpard.py`, `kw2v1.py`, `kw2asc.py`, `kw2cnts.py`, `kwphf.py`, `kwtc.py`, `kwtrig.py`, `kwsum.py`, `quicktalk_rsa.py`, `kinemetrics_comm.py`, `kinemetrics_ssa.py`, `procesamiento_acel.py`.

## 2. Arquitectura y flujo

El módulo se organiza en cuatro capas: constantes/estructuras `struct`, dataclasses de contrato, helpers de decodificación y funciones públicas de E/S.

```mermaid
flowchart TD
    A["leer_evt(ruta, motor)"] --> B{"ruta.is_file()?"}
    B -- "no" --> C["FileNotFoundError"]
    B -- "si" --> D{"motor == 'obspy'?"}
    D -- "si" --> E["_leer_evt_obspy: Evt + Stream"]
    D -- "no" --> F["_leer_evt_kw_re"]

    F --> G["TAG 16 B: endianness + length"]
    G --> H{"length in 2040/2736 y dataLength == 0?"}
    H -- "no" --> I["ValueError cabecera invalida"]
    H -- "si" --> J["head_buff 2040/2736 B + checksum"]
    J --> K["FILE_DESC / MISC_RO / TIMING_RO"]
    K --> L["CHANNEL_RO n*36 / STREAM_RO / MISC_RW / TIMING_RW / CHANNEL_RW n*76 / STREAM_RW 48 B"]

    L --> M["Bucle de frames: TAG 16 B + FRAME_STRUCT 32 B"]
    M --> N{"sync == 0x00 o EOF?"}
    N -- "si" --> P["fin de lectura"]
    N -- "no" --> O["frameStatus: ssize 2/3/4, bitmap canales"]
    O --> Q["data_bytes = frameSize - 32 con respaldo dataLength"]
    Q --> R{"2 <= data_bytes <= 7200?"}
    R -- "no" --> P
    R -- "si" --> S["_decodificar_muestras_por_scans"]
    S --> T["checksum + InfoFrameEVT + append bloque"]
    T --> M

    P --> U["np.hstack de bloques"]
    U --> V["CANALES: CHANNEL_RO por idx_dato, CHANNEL_RW por idx0"]
    V --> W["RegistroEVT"]

    W --> X["generar_texto_hdr / generar_texto_shd"]
    W --> Y["exportar_kw2asc / exportar_kw2cnts / exportar_kwphf"]
    W --> Z["InfoCanalEVT.obtener_voltios / obtener_g / obtener_gales / obtener_ms2 / obtener_en_unidades"]

    AA["leer_par(ruta_o_bytes)"] --> AB["detecta TAG 16 B o KMI directo"]
    AB --> AC["ParametrosAltusPAR"]
    AC --> AD["formatear_par_fpr"]
    AC --> AE["escribir_par: parchea cabecera_cruda"]

    AF["escribir_evt_desde_series"] --> AG["cabecera K2 2040 B + frames 0.1 s"]
```

Flujo de lectura de un `.EVT` (motor `kw_re`), en orden:

1. `fp.read(16)` → TAG; si `<16` bytes ⇒ `ValueError`. El **segundo byte** (`byteOrder`) fija el endianness de todo el archivo (`1` ⇒ `>` big-endian, cualquier otro ⇒ `<` little-endian).
2. `TAG_STRUCT` → `length` (índice 5), `dataLength` (índice 6), `checksum` (índice 8). Se exige `dataLength == 0` y `length ∈ {2040, 2736}`.
3. `head_buff = fp.read(length)`; si es corto ⇒ `ValueError`. Se calcula `calcular_checksum_tag(head_buff)` y se compara con el del TAG (guardado en `checksum_header_ok`, **no es fatal**).
4. Se calculan offsets derivados: `off_cro = 0x07C`, `off_sro = off_cro + n*36`, `off_mrw = off_sro + 32`, `off_trw = off_mrw + 92`, `off_crw = off_trw + 32`, `off_srw = off_crw + n*76`.
5. Bucle de frames: por cada frame se lee TAG de 16 B y luego `fbuff = fp.read(max(32, flen))`; de `fbuff[:32]` se desempaqueta `FRAME_STRUCT`. Luego se leen `data_bytes` de muestras.
6. Se decodifica con `_decodificar_muestras_por_scans()` a una matriz `(n_ch, n_scans)`.
7. Se concatenan los bloques con `np.hstack` y se reparten filas a los canales (`idx_dato` para `CHANNEL_RO`, `idx0 = num_ch - 1` para `CHANNEL_RW`).

## 3. Dependencias

| Módulo | Tipo (stdlib / terceros / interno) | Para qué se usa | ¿Obligatoria? |
|---|---|---|---|
| `__future__.annotations` | stdlib | Postergar evaluación de anotaciones (`str \| Path` en Python 3.9) | Sí |
| `dataclasses` (`dataclass`, `field`) | stdlib | Definición de `InfoFrameEVT`, `InfoCanalEVT`, `RegistroEVT`, `ParametrosAltusPAR` | Sí |
| `datetime` (`datetime`, `timedelta`) | stdlib | Época Altus 1980, aritmética de timecode, `datetime.now()` para sellos de tiempo en los encabezados de texto | Sí |
| `math` | stdlib | `math.isnan()` en la validación de `Fullscale` y `Sensitivity` | Sí |
| `pathlib.Path` | stdlib | Manejo de rutas Windows, `resolve()`, `mkdir()`, `write_text()`, `write_bytes()` | Sí |
| `struct` (`pack`, `unpack`) | stdlib | Desempaquetado/empaquetado binario de todas las estructuras `KWHDRS.H` | Sí |
| `typing` (`Any`, `Dict`, `List`, `Optional`, `Tuple`) | stdlib | Anotaciones de tipo | Sí |
| `numpy` (`np`) | terceros | Series temporales `int32`, decodificación de 24 bits, conversiones vectorizadas | Sí |
| `obspy.io.kinemetrics.evt.Evt` | terceros | Sólo dentro de `_leer_evt_obspy()`; import diferido | No (opcional, motor `"obspy"`) |

No hay dependencias internas del paquete: el módulo no importa ningún otro archivo del repositorio (`gestor_lote_evt.py` y `app_acel_rsa.py` lo importan a él, no al revés).

## 4. Contratos de datos

### 4.1 Constantes numéricas (valor literal)

| Constante | Valor literal | Significado / uso |
|---|---|---|
| `GRAVEDAD_KW_GAL` | `981.0` | Gravedad usada por `KW2CNTS32.exe` (float32 exacto); default de `obtener_gales()` y `exportar_kw2cnts()` |
| `GRAVEDAD_ESTANDAR_GAL` | `980.665` | Gravedad estándar internacional (cm/s²); no se usa internamente (sólo se exporta) |
| `GRAVEDAD_CUENCA_GAL` | `978.2158014` | Gravedad local de Cuenca; default de `obtener_en_unidades()` y consumida por `app_acel_rsa.py` / `gestor_lote_evt.py` |
| `GRAVEDAD_CUENCA_MS2` | `9.782158014` | Equivalente en m/s²; no se usa internamente |
| `EPOCA_ALTUS` | `datetime(1980, 1, 1, 0, 0, 0)` | Época de los timecodes Altus (segundos desde 1980) y valor centinela de "tiempo inválido" |
| `MIN_FRAME_DATA_BYTES` | `2` | Mínimo de bytes de datos por frame (comprobación `frameSize - 32`) |
| `MAX_FRAME_DATA_BYTES` | `0x1C20` = `7200` | Máximo de bytes de datos por frame (comentado como límite de `KW2ASC32.exe`) |

Valores implicados en el código (no constantes nombradas): `0xFFFF` (máscara de checksum), `0xC0` (máscara de bytes por muestra), `0x20` (bit de frame comprimido), `0x0FFF` (máscara de `sps` en `stream_par`), `0x80` (bit de inversión de canal), `0x03` (bits 16-17 del bitmap), `0x02` (bit `auto_ft`), `0x01/0x03/0x04` (flags de `STREAM_RO`).

### 4.2 Tablas de decodificación

| Tabla | Claves → valor |
|---|---|
| `FUENTES_RELOJ_ALTUS` | `0` RTC (cold start), `1` Keyboard, `2` External ref. pulse, `3` Internal GPS — *definida pero no usada en el módulo* |
| `FUENTES_REINICIO_ALTUS` | `0` Unknown, `1` Power switch, `2` User command, `3` Software watchdog, `4` DSP failure, `5` Battery failure, `6` Memory error — *definida pero no usada* |
| `RANGOS_EPISENSOR` | `1` 4g, `2` 2g, `3` 1g, `4` 1/2g, `5` 1/4g, `6` 1/10g (FBA) — *definida pero no usada* |
| `FILTROS_IIR_TRIGGER` | `0` "A (0.1 - 12.5 Hz)", `1` "B (0.1 - 12.5 Hz CSM)", `2` "C (1.0 - 25.0 Hz)" — usada en `formatear_par_fpr()` |
| `INSTRUMENTOS_KINEMETRICS` | `0` K2, `1` Etna, `2` Etna-SI, `3` Etna-2, `4` Makalu, `5` New Etna, `9` Etna, `10` K2, `20` Mt. Whitney, `30` Etna-SI, `40` QDR |
| `SENSORES_KINEMETRICS` | `0` Unknown, `1` FBA-11, `2` FBA-13, `3` FBA-23, `4` FBA-23DH, `5` FBA-4, `10` Ranger SS-1, `20` Episensor, `30` EpiSensor, `32` EpiSensor |

Códigos no presentes en la tabla se resuelven como `f"Altus({codigo})"` / `f"Sensor({codigo})"`.

### 4.3 Estructuras binarias `struct` (literal del código)

Todas se desempaquetan con un prefijo de endianness añadido en tiempo de ejecución (`b">"` o `b"<"`), por lo que **el `struct` es siempre "packed"** (sin alineación).

| Constante | Formato literal | Tamaño | Offsets en la cabecera |
|---|---|---|---|
| `TAG_STRUCT` | `b"cBBBLHHHH"` | 16 B | Bloque TAG que precede a la cabecera y a cada frame |
| `FRAME_STRUCT` | `b"BBHHLHHBBHB13s"` | 32 B | Cabecera de frame (tras su TAG de 16 B) |
| `STRUCT_FILE_DESC` | `b"3sBHH"` | 8 B | `0x000..0x008` |
| `STRUCT_MISC_RO` | `b"3B3x6HhHHh3h4l"` | 48 B | `0x008..0x038` |
| `STRUCT_TIMING_RO` | `b"3B5x2H4hHh2h2L2L2L4l"` | 68 B | `0x038..0x07C` |
| `STRUCT_CHAN_RO_1CH` | `b"lLlL2lB3x2l"` | 36 B por canal | `0x07C..+n*36` |
| `STRUCT_STREAM_RO` | `b"3L4H3L"` | 32 B | Tras `CHANNEL_RO` |
| `STRUCT_MISC_RW` | `b"2H5s33sh2f4h4B2LB17s2B"` | 92 B | Tras `STREAM_RO` |
| `STRUCT_TIMING_RW` | `b"3B5xh3h4l"` | 32 B | Tras `MISC_RW` |
| `STRUCT_CHAN_RW_1CH` | `b"5sbH5h3H4BHBx8f2B10x"` | 76 B por canal | Tras `TIMING_RW` |
| `STRUCT_STREAM_RW_HDR` | `b"3B2xBh6H2hb2Bbh3HL7sb"` | 48 B (cabecera) | Tras `CHANNEL_RW` |
| `STRUCT_VOTER_1` | `b"BBh"` | 4 B por votante | Tras `STREAM_RW` (15 votantes = 60 B en K2, 21 = 84 B en MW) — *definida, nunca usada* |
| `STRUCT_MODEM_RW` | `b"64s16s16s16s16s16s96s3B2bB5h2B2xH46s"` | 308 B | Al final de la cabecera — *definida, nunca usada* |
| `HEADER_STRUCT1` | `b"3sB2H3B3x6Hh2Hh22x3B5x2H4hH2x2h6L16x"` | alias heredado | *Definida, nunca usada* |
| `HEADER_STRUCT2_1CH` | `b"lLlL2l12x"` | alias heredado | *Definida, nunca usada* |
| `HEADER_STRUCT3` | `b"3L4H2L4x2H5s33sh2f4h4B2LB17s2B2B6xh22x"` | alias heredado | *Definida, nunca usada* |
| `HEADER_STRUCT4_1CH` | `= STRUCT_CHAN_RW_1CH` | alias heredado | *Definida, nunca usada* |

Reparto exacto de la cabecera (12 canales, 2040 B; y 18 canales, 2736 B):

```
0x000  FILE_DESC                 8 B
0x008  MISC_RO                  48 B
0x038  TIMING_RO                68 B
0x07C  CHANNEL_RO[n]       n*36 B   (n=12 -> 432 B ; n=18 -> 648 B)
       STREAM_RO               32 B
       MISC_RW                 92 B
       TIMING_RW               32 B
       CHANNEL_RW[n]       n*76 B   (n=12 -> 912 B ; n=18 -> 1368 B)
       STREAM_RW_HDR           48 B  (+ 60 B votantes K2 / 84 B MW)
       MODEM_RW               308 B
```

Comprobación aritmética: 124 + 432 + 32 + 92 + 32 + 912 + 48 + 60 + 308 = **2040**; 124 + 648 + 32 + 92 + 32 + 1368 + 48 + 84 + 308 = **2736**. El módulo **sólo lee los 48 B de cabecera de `STREAM_RW_HDR`** y no toca votantes ni módem.

### 4.4 Campos por estructura (índices que usa el código)

**TAG (`TAG_STRUCT`, 16 B)** — el lector usa sólo los índices 5, 6 y 8; el escritor rellena todos:

| Índice | Tipo | Uso en el código |
|---|---|---|
| 0 | `c` | Carácter de sincronismo (`b"K"` al escribir). **El lector NO lo valida** (`_sync` se descarta) |
| 1 | `B` | `byteOrder`: `1` = big-endian, otro = little-endian |
| 2 | `B` | Constante `1` al escribir; propósito no documentado en el código |
| 3 | `B` | `1` en cabecera, `2` en frame de datos (convención del escritor); el lector lo ignora |
| 4 | `L` | Número de serie |
| 5 | `H` | Longitud del bloque siguiente (2040/2736 en cabecera, `32` en frame) |
| 6 | `H` | `dataLength` (0 en cabecera, bytes de datos en frame) |
| 7 | `H` | Constante `1` al escribir; propósito no documentado en el código |
| 8 | `H` | Checksum de 16 bits (suma de bytes mód 65536) |

**`FRAME_STRUCT` (32 B)** — desempaquetado desde `fbuff[:32]`:

| Índice | Tipo | Offset | Campo | Uso |
|---|---|---|---|---|
| 0 | `B` | 0x00 | `frame_type` | Guardado en `InfoFrameEVT.tipo_frame` (escritor emite `3`) |
| 1 | `B` | 0x01 | `seq_no` | `0..9` = décimas de segundo; se usa para `tiempo_frame` (`seq_no % 10 * 100 ms`) |
| 2 | `H` | 0x02 | — | No usado |
| 3 | `H` | 0x04 | `frame_size` | `frameSize`, total del frame (cabecera 32 + datos); comentario del código: "uint16 en offset 0x04" |
| 4 | `L` | 0x06 | `frame_time_sec` | Segundos desde 1980 |
| 5 | `H` | 0x0A | `chan_bitmap` | Bits 0..15 = canales 1..16 activos |
| 6 | `H` | 0x0C | `stream_par` | `sps = stream_par & 0x0FFF` |
| 7 | `B` | 0x0E | `frame_status` | Bits 6..7 = bytes por muestra; bit 5 = comprimido |
| 8 | `B` | 0x0F | — | No usado |
| 9 | `H` | 0x10 | — | No usado |
| 10 | `B` | 0x12 | `chan_bitmap1` | Bits 16..17 (canales 17-18, unidades de 18 canales) |
| 11 | `13s` | 0x13 | `timecode_bytes` | 13 B = 100 bits de timecode IRIG @ 1 ms; se preserva tal cual |

### 4.5 Semántica de `frame_status` y tamaño de muestra

`bits_ss = frame_status & 0xC0`:

| `bits_ss` | `ssize` (bytes/muestra) | Resolución nominal |
|---|---|---|
| `0x40` | 2 | 16 bits |
| `0x80` | 3 | 24 bits |
| `0xC0` | 4 | 32 bits |
| otro | 3 | 24 bits (por defecto) |

`comprimido = bool(frame_status & 0x20)` — **se detecta y se reporta, pero el código no descomprime**: decodifica los bytes tal cual.

### 4.6 Metadatos por canal

**`STRUCT_CHAN_RO_1CH` (36 B, un registro por *canal grabado*, índice `idx_dato`)**

| Índice | Tipo | Campo del dataclass | Notas |
|---|---|---|---|
| 0 | `l` | `max_peak_cuentas` | Cuentas |
| 1 | `L` | `max_peak_muestra` | Índice de muestra (0-based) |
| 2 | `l` | `min_peak_cuentas` | Cuentas |
| 3 | `L` | `min_peak_muestra` | Índice de muestra |
| 4 | `l` | `media_cuentas` | Media en cuentas |
| 5 | `l` | `offset_adq_cuentas` | Offset de adquisición en cuentas |
| 6 | `B` | `sensed_range` | Rango sensado |
| 7, 8 | `2l` | — | No usados |

**`STRUCT_CHAN_RW_1CH` (76 B, un registro por *canal físico*, índice `idx0 = num_ch - 1`)**

| Índice | Tipo | Campo | Tratamiento en el código |
|---|---|---|---|
| 0 | `5s` | `chan_id` | `latin-1`, cortado en NUL; si vacío ⇒ `f"Ch{num_ch}"` |
| 1 | `b` | `invertido` | Sólo se lee el bit `0x80` |
| 2 | `H` | `sensor_serial` (parte alta) | `(hi << 16) \| lo` |
| 3 | `h` | `desplazamiento_n` | |
| 4 | `h` | `desplazamiento_e` | |
| 5 | `h` | `desplazamiento_u` | |
| 6 | `h` | — | No usado |
| 7 | `h` | `azimut` | Grados |
| 8 | `H` | `tipo_sensor` | Clave de `SENSORES_KINEMETRICS` |
| 9 | `H` | `sensor_serial` (parte baja) | |
| 10 | `H` | `ganancia` | `>0` si no ⇒ `1` |
| 11 | `B` | `trigger_type` | `0`=Threshold, `1`=STA/LTA |
| 12 | `B` | `iir_filter` | `0`=A, `1`=B, `2`=C |
| 13 | `B` | `sta_seg` | Se divide por `10.0`; si `<=0` ⇒ `1.0` |
| 14 | `B` | `lta_seg` | Si `<=0` ⇒ `60.0` |
| 15 | `H` | `sta_lta_ratio` | Se divide por `10.0`; si `<=0` ⇒ `4.0` |
| 16 | `B` | `sta_lta_percent` | Si `<=0` ⇒ `40` |
| 17 | `f` | `fullscale_v` | Validación `2.5 <= fs <= 40.0` y no-NaN, si no ⇒ `2.5` |
| 18 | `f` | `sensibilidad_vg` | V/g; `>0` y no-NaN si no ⇒ `1.25` |
| 19 | `f` | `amortiguamiento` | Sin validación (default del dataclass `0.7`) |
| 20 | `f` | `frecuencia_natural_hz` | Sin validación (default `200.0`) |
| 21 | `f` | `trigger_threshold` | Sin validación; se interpreta como fracción (`0.01` ⇒ 1 %) |
| 22 | `f` | `detrigger_threshold` | Ídem |
| 23 | `f` | `alarm_threshold` | Ídem |
| 24 | `f` | `cal_coil` | Sensibilidad de bobina de calibración |
| 25 | `B` | `rango_g` | Rango del sensor en g |
| 26 | `B` | `sensor_gain` | `>0` si no ⇒ `1` |

**`STRUCT_MISC_RW` (92 B)**

| Índice | Tipo | Campo | Escala |
|---|---|---|---|
| 0 | `H` | `numero_serie` | — |
| 1 | `H` | `num_canales_grabados` (cabecera) | Se usa para contrastar con el bitmap |
| 2 | `5s` | `station_id` | `latin-1` |
| 3 | `33s` | `comentario` | `latin-1` |
| 4 | `h` | `elevacion_m` | Metros |
| 5 | `f` | `latitud` | Grados |
| 6 | `f` | `longitud` | Grados |
| 7..10 | `4h` | `user_codes` | 4 enteros |
| 12 | `B` | `min_battery_v` | Décimas de voltio (`/10.0`); `<=0` ⇒ `12.0` |
| 16 | `L` | `channel_bitmap` | 18 bits útiles (`lo16` + 2 bits altos) |
| 18 | `17s` | `site_id` | `latin-1` |
| 19 | `B` | `external_trigger` | Booleano |
| 20 | `B` | `block_buf_256` | Booleano ("Fixed 256 bytes") |

**`STRUCT_MISC_RO` (48 B)**

| Índice | Tipo | Campo | Escala / validación |
|---|---|---|---|
| 0 | `B` | `bits_ad` | Sólo acepta `16`, `24`, `32`; si no ⇒ `24` |
| 1 | `B` | `bytes_muestra` | Sólo acepta `2`, `3`, `4`; si no ⇒ `2` si 16 bits, si no `3` |
| 2 | `B` | `restart_source` | Clave de `FUENTES_REINICIO_ALTUS` |
| 3 | `B` | `canales_instalados` | |
| 4 | `H` | `max_canales` | `>0` si no ⇒ `n_slots` (12/18) |
| 5 | `H` | `sys_version` | `/100.0` con formato `.2f` |
| 6 | `H` | `boot_version` | `/100.0` |
| 7 | `H` | `app_version` | `/100.0` |
| 8 | `H` | `dsp_version` | `/100.0` |
| 9 | `h` | `bateria_v` | Décimas de voltio; **negativo ⇒ `bateria_cargando = True`** y se usa `abs()` |
| 12 | `h` | `temperatura_c` | Décimas de grado Celsius (`/10.0`) |

**`STRUCT_TIMING_RO` (68 B)**

| Índice | Tipo | Campo |
|---|---|---|
| 0 | `B` | `clock_source` (clave de `FUENTES_RELOJ_ALTUS`) |
| 1 | `B` | `gps_status_raw` → `_decodificar_gps_status()` |
| 2 | `B` | `gps_soh` |
| 3 | `H` | `gps_lock_fail_count` |
| 4 | `H` | `gps_update_rtc_count` |
| 5 | `h` | `acq_delay_ms` |
| 11, 12 | `2h` | `gps_last_drift_ms` (tupla) |
| 13, 14 | `2L` | `gps_last_turnon` (tupla de 2 `datetime`) |
| 15, 16 | `2L` | `gps_last_update` |
| 17, 18 | `2L` | `gps_last_lock` |

**`STRUCT_TIMING_RW` (32 B)**: `[0]` `gps_turn_on_interval_min`, `[1]` `gps_max_turn_on_min`, `[2]` `gps_master_slave` (los tres `B`), `[3]` `local_offset` (`h`). `local_offset` se lee pero **nunca se aplica** a los tiempos.

**`STRUCT_STREAM_RO` (32 B)**: `[0]` `start_sec` (`L`), `[1]` `trig_sec` (`L`), `[2]` `num_frames` (`L`), `[4]` `stream_flags` (`H`), `[5]` `start_ms` (`H`), `[6]` `trig_ms` (`H`), `[7]` `nscans` (`L`), `[8]` `trigger_bitmap` (`L`, 18 bits útiles), `[9]` no usado.

**`STRUCT_STREAM_RW_HDR` (48 B)**: `[0]` flags (`B`; bit `0x02` ⇒ `auto_ft`), `[6]` `sps` (`H`), `[7]` `apw_seg`, `[8]` `pre_evento_seg`, `[9]` `post_evento_seg`, `[10]` `min_runtime_seg`, `[11]` `votes_to_trigger` (`h`), `[12]` `votes_to_detrigger` (`h`), `[14]` `filter_type` (`B`).

### 4.7 Unidades, conversiones y tolerancias

Cadena de conversión (equivalente a `KW2ASC32.exe @ 0x419d81` y `KW2CNTS32 -G`):

```
factor_V   = fullscale_v / (2^(bits_ad-1) * ganancia)     # 24 bits -> 2^-23 ; 16 bits -> 1/32768
voltios    = (cuentas + offset_adq_cuentas si se pide) * factor_V
g          = voltios / sensibilidad_vg
gal        = g * gravedad_gal                              # default 981.0 (KW)
m/s2       = g * (gravedad_gal / 100.0)                    # default 9.81
```

Detalles numéricos exactos:

- `factor_cuentas_a_voltios()`: `bits_ad == 16` ⇒ divisor `32768.0`; `bits_ad > 1` ⇒ `float(2 ** (bits_ad - 1))`; en otro caso (0 o 1) ⇒ `8388608.0` (2²³).
- La ganancia `0` o `None` se fuerza a `1.0` para evitar división por cero.
- `obtener_g()`: `sensibilidad_vg == 0` se fuerza a `1.0`.
- `obtener_ms2()`: el default es `GRAVEDAD_KW_GAL / 100.0` = `9.81`, **no** la gravedad de Cuenca.
- `obtener_en_unidades()`: alias aceptados — gal: `gal`, `gales`, `cm/s2`, `cm/s^2`; g: `g`; m/s²: `m/s2`, `m/s^2`, `ms2`; voltios: `v`, `volt`, `voltios`, `volts`; cuentas: `cuentas`, `counts`, `cnts`. Cualquier otro valor ⇒ `ValueError`. La comparación es `strip().lower()`, insensible a mayúsculas y espacios.
- **Inconsistencia de default**: `obtener_gales()` usa `GRAVEDAD_KW_GAL = 981.0` mientras que `obtener_en_unidades()` usa `GRAVEDAD_CUENCA_GAL = 978.2158014` (diferencia ≈ 0.284 %).
- Tolerancias / validaciones: `Fullscale` en `[2.5, 40.0]` V (fuera de rango o NaN ⇒ `2.5`) idéntica a `KW2ASC32.exe @ 0x411ce4..0x411d1b`; `Sensitivity > 0` (si no ⇒ `1.25` V/g); `frameSize - 32` en `[2, 7200]`; `length ∈ {2040, 2736}`; `dataLength == 0` en el TAG de cabecera.
- Checksum: `sum(datos) & 0xFFFF`, suma de bytes sin signo módulo 65536. En frames se calcula como `(checksum(fbuff) + checksum(dbuff)) & 0xFFFF`.

### 4.8 Timecode y fechas

- `_decodificar_tiempo_altus(seg, ms)`: válido si `0 <= seg <= 3_000_000_000`; si no ⇒ `EPOCA_ALTUS` (centinela 1980-01-01). `ms` válido en `[0, 1000)`, si no ⇒ `0`.
- `tiempo_inicio = EPOCA + start_sec + start_ms`; `tiempo_disparo = EPOCA + trig_sec + trig_ms`.
- `InfoFrameEVT.tiempo_frame = EPOCA + frame_time_sec + (seq_no % 10) * 100 ms` (asume `seq_no` = décimas).
- `_formatear_fecha_kw()` → `"M/D/YYYY (DOY) HH:MM:SS.mmm"` (mes/día sin cero a la izquierda, día del año en paréntesis).
- El centinela 1980 es el que `gestor_lote_evt.corregir_tiempo_reset_1980()` usa para detectar relojes reseteados.

### 4.9 Contratos de escritura

- `escribir_par()`: preserva `par.cabecera_cruda` byte a byte y sólo re-empaqueta `MISC_RW`, `TIMING_RW`, `STREAM_RW_HDR` y `CHANNEL_RW`. **No toca** `CHANNEL_RO` (picos/media/offset), votantes ni módem. Con `incluir_tag=True` antepone el TAG de 16 B con checksum.
- `escribir_evt_desde_series()`: cabecera K2 de **2040 B / 12 slots / big-endian** siempre (`b"KMI"`, versión `130`, `dataLength = 2032`), frames de `scans_por_frame = max(1, fs // 10)` muestras, `frameSize = 32 + len(dbuff)`, `frame_status` = `0x40` (16 bits) o `0x80` (24 bits), `seq_no = idx_f % 10` y timecode de 13 B a ceros.

## 5. API — Clases

### 5.1 `InfoFrameEVT` (`@dataclass`, 16 campos)

| Campo | Tipo | Default | Unidades / rango |
|---|---|---|---|
| `indice_frame` | `int` | — (obligatorio) | 1-based |
| `secuencia` | `int` | `0` | 0..9 (décimas de segundo) |
| `tipo_frame` | `int` | `0` | Tipo de frame del byte 0 |
| `tiempo_frame` | `datetime` | `EPOCA_ALTUS` | UTC |
| `tiempo_seg_1980` | `int` | `0` | s desde 1980-01-01 |
| `frecuencia_muestreo` | `int` | `0` | Hz (`stream_par & 0x0FFF`) |
| `num_canales` | `int` | `0` | Canales activos del frame |
| `tamano_datos_bytes` | `int` | `0` | Bytes de datos efectivamente leídos |
| `num_scans` | `int` | `0` | Muestras por canal |
| `bytes_muestra` | `int` | `3` | 2, 3 o 4 |
| `frame_status` | `int` | `0` | Byte crudo |
| `comprimido` | `bool` | `False` | `frame_status & 0x20` |
| `checksum_tag` | `int` | `0` | Checksum del TAG (0..65535) |
| `checksum_calculado` | `int` | `0` | Checksum recalculado |
| `checksum_ok` | `bool` | `True` | `checksum_tag == checksum_calculado` |
| `timecode_bytes` | `bytes` | `b""` | 13 B IRIG |

Sin métodos.

### 5.2 `InfoCanalEVT` (`@dataclass`, 36 campos + 6 métodos)

| Campo | Tipo | Default | Unidades / notas |
|---|---|---|---|
| `numero_canal` | `int` | — (obligatorio) | 1-based, 1..18 |
| `indice_dato` | `int` | — (obligatorio) | 0-based, fila en la matriz de datos |
| `chan_id` | `str` | `""` | Máx. 4 caracteres útiles |
| `tipo_sensor` | `int` | `0` | Clave de `SENSORES_KINEMETRICS` |
| `nombre_sensor` | `str` | `"Unknown"` | Resuelto de la tabla |
| `desplazamiento_n/e/u` | `int` | `0` | Metros (sin escala aplicada) |
| `azimut` | `int` | `0` | Grados |
| `ganancia` | `int` | `1` | Adimensional |
| `fullscale_v` | `float` | `2.5` | Voltios |
| `sensibilidad_vg` | `float` | `1.25` | V/g |
| `amortiguamiento` | `float` | `0.7` | Adimensional |
| `frecuencia_natural_hz` | `float` | `200.0` | Hz |
| `cal_coil` | `float` | `0.0` | V/(g·A) |
| `rango_g` | `int` | `2` | g |
| `sensor_gain` | `int` | `1` | Adimensional |
| `max_peak_cuentas` / `max_peak_muestra` | `int` | `0` | Cuentas / índice 0-based |
| `min_peak_cuentas` / `min_peak_muestra` | `int` | `0` | Cuentas / índice 0-based |
| `media_cuentas` | `int` | `0` | Cuentas |
| `offset_adq_cuentas` | `int` | `0` | Cuentas |
| `sensed_range` | `int` | `0` | Código |
| `sensor_serial` | `int` | `0` | `(hi << 16) \| lo` |
| `invertido` | `bool` | `False` | Bit `0x80` del byte físico |
| `trigger_type` | `int` | `0` | `0`=Threshold, `1`=STA/LTA |
| `iir_filter` | `int` | `1` | `0`=A, `1`=B, `2`=C |
| `sta_seg` | `float` | `1.0` | Segundos |
| `lta_seg` | `float` | `60.0` | Segundos |
| `sta_lta_ratio` | `float` | `4.0` | Adimensional |
| `sta_lta_percent` | `int` | `40` | Porcentaje |
| `trigger_threshold` | `float` | `0.0` | Fracción (`0.01` = 1 %) |
| `detrigger_threshold` | `float` | `0.0` | Fracción |
| `alarm_threshold` | `float` | `0.0` | Fracción |
| `cuentas_crudas` | `np.ndarray` | `np.array([], dtype=np.int32)` | Cuentas enteras |

Métodos (firmas literales):

```python
def factor_cuentas_a_voltios(self, bits_ad: int = 24) -> float
def obtener_voltios(self, bits_ad: int = 24, sumar_acq_offset: bool = False) -> np.ndarray
def obtener_g(self, bits_ad: int = 24, sumar_acq_offset: bool = False) -> np.ndarray
def obtener_gales(
        self,
        bits_ad: int = 24,
        gravedad_gal: float = GRAVEDAD_KW_GAL,
        sumar_acq_offset: bool = False,
    ) -> np.ndarray
def obtener_ms2(
        self,
        bits_ad: int = 24,
        gravedad_ms2: float = GRAVEDAD_KW_GAL / 100.0,
        sumar_acq_offset: bool = False,
    ) -> np.ndarray
def obtener_en_unidades(
        self,
        unidad: str,
        bits_ad: int = 24,
        gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
    ) -> np.ndarray
```

- `numero_canal` e `indice_dato` son los dos únicos campos sin default (posicionales obligatorios).
- Todos los getters devuelven `np.ndarray` de `float64` (`obtener_en_unidades("cuentas")` devuelve `float64` de las cuentas, no `int32`).

### 5.3 `RegistroEVT` (`@dataclass`, 69 campos + 1 propiedad + 1 método)

Campos de identificación y geometría:

| Campo | Tipo | Default | Notas |
|---|---|---|---|
| `ruta_archivo` | `Path` | — (obligatorio) | Se guarda con `.resolve()` |
| `version_header` | `str` | `"1.30"` | `f"{version_num/100:.2f}"` |
| `instrumento` | `str` | `"Etna"` | De `INSTRUMENTOS_KINEMETRICS` |
| `codigo_instrumento` | `int` | `9` | `FILE_DESC[1]` |
| `numero_serie` | `int` | `0` | `MISC_RW[0]` |
| `station_id` / `site_id` | `str` | `""` | `latin-1`, sin NUL |
| `comentario` | `str` | `""` | `latin-1` |
| `bits_ad` | `int` | `24` | 16/24/32; forzado a 16 si el último frame fue de 2 B |
| `bytes_muestra` | `int` | `3` | Del **último** frame leído |
| `canales_instalados` | `int` | `3` | `MISC_RO[3]` |
| `max_canales` | `int` | `12` | `MISC_RO[4]` (default `n_slots`) |
| `num_canales_grabados` | `int` | `0` | `len(canales)` |
| `canales_seleccionados` | `List[int]` | `[]` | 1-based, del **primer** frame o del bitmap de cabecera |
| `canales_disparados` | `List[int]` | `[]` | Del `trigger_bitmap`; si vacío se copia `canales_seleccionados` |

Tiempo y muestreo:

| Campo | Tipo | Default | Notas |
|---|---|---|---|
| `frecuencia_muestreo` | `float` | `100.0` | Del primer frame con `sps > 0`, si no `sps_hdr`, si no `100.0` |
| `num_frames` | `int` | `0` | Frames leídos; si 0 se usa el contador de cabecera |
| `duracion_seg` | `float` | `0.0` | `muestras / fs`; si no hay muestras ⇒ `num_frames / 10.0` |
| `pre_evento_seg` / `post_evento_seg` | `int` | `0` | `STREAM_RW[8]` / `[9]` |
| `tiempo_minimo_seg` | `int` | `0` | `STREAM_RW[10]` (minimum runtime) |
| `tiempo_inicio` / `tiempo_disparo` | `datetime` | `EPOCA_ALTUS` | UTC |
| `solo_cabecera` | `bool` | `False` | `True` si no se acumuló ningún bloque de datos |
| `motor_lectura` | `str` | `"kw_re"` | `"kw_re"` u `"obspy"` |
| `advertencias` | `List[str]` | `[]` | Se imprimen en el `.HDR` generado |

Estado del instrumento:

| Campo | Tipo | Default |
|---|---|---|
| `bateria_v` | `float` | `0.0` |
| `bateria_cargando` | `bool` | `False` |
| `temperatura_c` | `float` | `0.0` |
| `latitud` / `longitud` | `float` | `0.0` |
| `elevacion_m` | `float` | `0.0` |
| `gps_estado_texto` | `str` | `""` |
| `min_battery_v` | `float` | `12.0` |
| `user_codes` | `Tuple[int,int,int,int]` | `(0,0,0,0)` |

Campos extendidos (KWHDRS.H):

| Campo | Tipo | Default | Notas |
|---|---|---|---|
| `endian` | `str` | `">"` | Del TAG de cabecera |
| `checksum_header_tag` / `checksum_header_calc` | `int` | `0` | Checksums de cabecera |
| `checksum_header_ok` | `bool` | `True` | Nunca aborta la lectura |
| `sys_version` / `boot_version` / `app_version` / `dsp_version` | `str` | `"0.00"` | `/100.0` |
| `restart_source` | `int` | `0` | Clave de `FUENTES_REINICIO_ALTUS` |
| `clock_source` | `int` | `0` | Clave de `FUENTES_RELOJ_ALTUS` |
| `gps_status_raw` / `gps_soh` | `int` | `0` | Bytes crudos |
| `gps_lock_fail_count` / `gps_update_rtc_count` | `int` | `0` | Contadores |
| `acq_delay_ms` | `int` | `0` | ms |
| `gps_last_drift_ms` | `Tuple[int,int]` | `(0, 0)` | ms |
| `gps_last_turnon` / `gps_last_update` / `gps_last_lock` | `Tuple[datetime, datetime]` | `(EPOCA_ALTUS, EPOCA_ALTUS)` | Par primario/respaldo |
| `local_offset` | `int` | `0` | Leído, nunca aplicado |
| `stream_flags` | `int` | `0` | `STREAM_RO[4]` |
| `es_functional_test` | `bool` | `False` | `stream_flags & 0x01` |
| `es_srt` | `bool` | `False` | `(stream_flags & 0x03) == 0x03` |
| `es_trigger_data` | `bool` | `False` | `stream_flags & 0x04` |
| `nscans_hdr` | `int` | `0` | `STREAM_RO[7]` |
| `trigger_bitmap` | `int` | `0` | `STREAM_RO[8]`, 18 bits |
| `apw_seg` | `int` | `0` | Array Propagation Window |
| `votes_to_trigger` / `votes_to_detrigger` | `int` | `0` | `STREAM_RW[11]` / `[12]` |
| `filter_type` | `int` | `0` | `STREAM_RW[14]` |
| `auto_ft` | `bool` | `False` | `STREAM_RW[0] & 0x02` |
| `frames_info` | `List[InfoFrameEVT]` | `[]` | Un elemento por frame leído |
| `canales` | `Dict[int, InfoCanalEVT]` | `{}` | Clave = número de canal 1-based |
| `cabecera_cruda` | `bytes` | `b""` | 2040 o 2736 B de cabecera |

Firmas literales:

```python
@property
def num_muestras(self) -> int

def vector_tiempo(self) -> np.ndarray
```

- `num_muestras` devuelve `0` sin canales; si hay, el `size` del **primer** canal del dict (`next(iter(...))`), no el mínimo.
- `vector_tiempo()` devuelve `np.arange(n) / fs` (`float64`, empieza en 0, sin offset de tiempo absoluto); si `n == 0` o `fs <= 0` devuelve `np.array([], dtype=np.float64)`.

### 5.4 `ParametrosAltusPAR` (`@dataclass`, 35 campos)

| Campo | Tipo | Default | Origen |
|---|---|---|---|
| `ruta_archivo` | `Optional[Path]` | — (obligatorio) | `None` si se leyó de `bytes` |
| `es_18ch` | `bool` | `False` | `len(cabecera) == 2736` |
| `endian` | `str` | `">"` | Detección por TAG o por `KMI` |
| `con_tag` | `bool` | `True` | `False` si el archivo empieza por `b"KMI"` |
| `version_header` | `str` | `"1.30"` | `FILE_DESC[2] / 100` |
| `instrumento` | `str` | `"Etna"` | `INSTRUMENTOS_KINEMETRICS` |
| `codigo_instrumento` | `int` | `9` | `FILE_DESC[1]` |
| `numero_serie` | `int` | `0` | `MISC_RW[0]` |
| `station_id` / `site_id` / `comentario` | `str` | `""` | `MISC_RW[2]` / `[18]` / `[3]` |
| `elevacion_m` | `int` | `0` | `MISC_RW[4]` |
| `latitud` / `longitud` | `float` | `0.0` | `MISC_RW[5]` / `[6]` |
| `user_codes` | `Tuple[int,int,int,int]` | `(0,0,0,0)` | `MISC_RW[7..10]` |
| `min_battery_v` | `float` | `12.0` | `MISC_RW[12] / 10` |
| `block_buf_256` | `bool` | `False` | `MISC_RW[20]` |
| `external_trigger` | `bool` | `False` | `MISC_RW[19]` |
| `channel_bitmap` | `int` | `0` | `MISC_RW[16]` crudo |
| `canales_seleccionados` | `List[int]` | `[]` | Bits activos del bitmap; si vacío, `1..mrw[1]` |
| `sps` | `int` | `200` | `STREAM_RW[6]`; `<=0` ⇒ `200` |
| `pre_evento_seg` / `post_evento_seg` | `int` | `10` | `STREAM_RW[8]` / `[9]` |
| `min_runtime_seg` | `int` | `0` | `STREAM_RW[10]` |
| `apw_seg` | `int` | `0` | `STREAM_RW[7]` |
| `votes_to_trigger` | `int` | `1` | `STREAM_RW[11]` |
| `votes_to_detrigger` | `int` | `0` | `STREAM_RW[12]` |
| `auto_ft` | `bool` | `False` | `STREAM_RW[0] & 0x02` |
| `filter_type` | `int` | `0` | `STREAM_RW[14]` |
| `gps_turn_on_interval_min` / `gps_max_turn_on_min` / `gps_master_slave` | `int` | `0` | `TIMING_RW[0..2]` |
| `local_offset` | `int` | `0` | `TIMING_RW[3]` |
| `canales` | `Dict[int, InfoCanalEVT]` | `{}` | **Todos** los slots (12 o 18), sin `cuentas_crudas` |
| `cabecera_cruda` | `bytes` | `b""` | Cabecera completa (sin TAG) |

Sin métodos.

## 6. API — Funciones

Firmas literales y contrato completo de las 20 funciones de nivel superior.

### 6.1 Helpers privados de decodificación

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def _decodificar_cadena_nula(raw: bytes) -> str` | Corta en el primer `b"\x00"`, decodifica `latin-1` con `errors="replace"` y aplica `strip()` | `raw`: bytes crudos del campo | `str` (posiblemente vacío) | Ninguna | Ninguno |
| `def _decodificar_tiempo_altus(segundos_desde_1980: int, milisegundos: int = 0) -> datetime` | Convierte s desde 1980 a `datetime` | `segundos_desde_1980`: 0..3e9; `milisegundos`: 0..999 | `datetime` o `EPOCA_ALTUS` si está fuera de rango | Ninguna | Ninguno |
| `def _decodificar_gps_status(valor: int) -> str` | Decodifica bitmask GPS | `valor`: byte de estado | `str` con nombres separados por `", "`, o `"Unknown"` si 0 | Ninguna | Ninguno. Bits: 1 Checking, 2 Present, 4 Error, 8 Failed, 16 Not Locked, 32 ON |
| `def _bits_activos_18(bitmap_lo16: int, bitmap_hi2: int = 0, max_canales: int = 12) -> List[int]` | Lista 1-based de canales activos | `bitmap_lo16` (16 bits), `bitmap_hi2` (2 bits), `max_canales` | `List[int]`; `limite = min(18, max(12, max_canales))` | Ninguna | Ninguno |
| `def _decodificar_muestras_por_scans(buff: bytes, endian: str, n_scans: int, bytes_muestra: int, num_canales: int) -> np.ndarray` | Decodifica exactamente `n_scans * num_canales` muestras de 2/3/4 B y devuelve matriz `(num_canales, n_scans)` | `buff`: bytes de datos; `endian`: `">"`/`"<"`; `n_scans >= 1`; `bytes_muestra ∈ {2,3,4}`; `num_canales >= 1` | `np.ndarray` `int32` de forma `(num_canales, n_scans)`; `(num_canales, 0)` si `len(buff) < esperado` o argumentos inválidos | `ValueError` si `bytes_muestra ∉ {2,3,4}` | Ninguno. Para 3 B: desplaza 8 bits y hace `>> 8` para extender signo |
| `def _formatear_fecha_kw(dt: datetime) -> str` | Formatea a `"M/D/YYYY (DOY) HH:MM:SS.mmm"` | `dt` | `str` | Ninguna (si `dt` no es `datetime`, `AttributeError`) | Ninguno |
| `def _codigo_canal_kw(num_ch: int) -> str` | Código de extensión de `KW2CNTS32` | `num_ch` 1..18 | `"1".."9"` para 1..9, `"a".."i"` para 10..18; fuera de rango, `str(num_ch)` | Ninguna | Ninguno |

### 6.2 Lectura

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def leer_evt(ruta_archivo: str | Path, motor: str = "kw_re") -> RegistroEVT` | Punto de entrada de lectura `.EVT`; despacha al motor indicado | `ruta_archivo`: ruta existente; `motor`: `"kw_re"` (default) u `"obspy"`; **cualquier otro valor cae silenciosamente en `kw_re`** | `RegistroEVT` | `FileNotFoundError` si no es archivo; `ValueError` (TAG corto, cabecera inválida/incompleta) desde `kw_re` | Abre el archivo en modo `rb` (sólo lectura) |
| `def calcular_checksum_tag(datos: bytes) -> int` | Checksum Altus de 16 bits | `datos`: bytes | `int` en `[0, 65535]` | Ninguna | Ninguno |
| `def _leer_evt_kw_re(ruta: Path) -> RegistroEVT` | Implementación principal (≈470 líneas) | `ruta`: `Path` existente | `RegistroEVT` completo | `ValueError` (TAG < 16 B, `length` fuera de {2040,2736}, `dataLength != 0`, cabecera incompleta); `struct.error` si un offset quedara fuera del buffer | Sólo lee; acumula `advertencias` en el registro |
| `def _leer_evt_obspy(ruta: Path) -> RegistroEVT` | Lector alternativo vía `obspy.io.kinemetrics.evt.Evt` | `ruta`: `Path` | `RegistroEVT` parcial | `ImportError` si ObsPy no está instalado; excepciones de ObsPy en archivos corruptos | Sólo lee |

### 6.3 Generación de texto de cabecera

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def generar_texto_hdr(registro: RegistroEVT, prefijo: str = "KWPHF") -> str` | Genera el texto `.HDR` estilo `KWPHF32.exe` / `KW2ASC32 -H` (~90 líneas, con bloques de picos, sensores, trigger y advertencias) | `registro`: `RegistroEVT`; `prefijo`: cadena que encabeza la primera línea | `str` con saltos `\n` (sin BOM, sin `\r\n`) | Ninguna: los canales ausentes se filtran con `if c in registro.canales` (líneas 1011 y 1082) y `fs <= 0` se sustituye por `100.0` | **Llama a `datetime.now()`**: el texto no es reproducible byte a byte |
| `def generar_texto_shd(registro: RegistroEVT, prefijo: str = "KW2ASC32") -> str` | Genera la cabecera corta `.SHD`/`.SHG` (una línea por canal) | `registro`, `prefijo` | `str` | Ninguna relevante | Llama a `datetime.now()` |

### 6.4 Exportadores (escriben archivos en disco)

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def exportar_kw2asc(ruta_evt: str | Path, directorio_salida: Optional[str | Path] = None, generar_hdr: bool = True, generar_shd: bool = True, generar_canales: bool = True, motor: str = "kw_re") -> Dict[str, Path]` | Equivalente a `KW2ASC32.exe`: un archivo `{stem}.{num_ch:03d}` por canal en voltios (`%0.9f`), más `.HDR` y `.SHD` | `ruta_evt`; `directorio_salida` (default: carpeta del `.EVT`); flags de generación; `motor` | `Dict[str, Path]` con claves `"ch_001"`…, `"hdr"`, `"shd"` | `FileNotFoundError`, `ValueError` de `leer_evt`; `KeyError` si un canal de `canales_seleccionados` no está en `canales` (no alcanzable con el motor `kw_re`, sí con un `RegistroEVT` construido a mano); `OSError`/`PermissionError` de escritura | Crea el directorio (`mkdir(parents=True, exist_ok=True)`); escribe N archivos ASCII (`ascii`, `newline="\n"`), `.HDR` y `.SHD` en `latin-1` |
| `def exportar_kw2cnts(ruta_evt: str | Path, directorio_salida: Optional[str | Path] = None, en_gales: bool = True, generar_shg: bool = True, gravedad_gal: float = GRAVEDAD_KW_GAL, sumar_acq_offset: bool = False, motor: str = "kw_re") -> Dict[str, Path]` | Equivalente a `KW2CNTS32.exe`: un archivo `{stem}.{cod}g{cod}` en gal (`%13.5f`) o `{stem}.{cod}c{cod}` en cuentas (`%12d`), más `.SHG`/`.SHC` | `en_gales`: si `False` escribe cuentas crudas; `gravedad_gal`: default `981.0`; `sumar_acq_offset`: sólo aplica a la rama gal | `Dict[str, Path]` con claves `"ch_1g1"`… o `"shg"`/`"shc"` | Igual que `exportar_kw2asc` | Crea directorio; escribe archivos de texto |
| `def exportar_kwphf(ruta_evt: str | Path, directorio_salida: Optional[str | Path] = None, motor: str = "kw_re") -> Path` | Equivalente a `KWPHF32.exe`: escribe `{stem}.HDR` con prefijo `KWPHF` | `ruta_evt`, `directorio_salida`, `motor` | `Path` del `.HDR` escrito | Igual que arriba | Crea directorio; **sobrescribe** `{stem}.HDR` si existe |

### 6.5 Parámetros `.PAR`

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def leer_par(ruta_o_bytes: str | Path | bytes) -> ParametrosAltusPAR` | Lee un `.PAR` (o un buffer de cabecera) con o sin TAG de 16 B | `ruta_o_bytes`: ruta o buffer `bytes`/`bytearray` de ≥ 2040 B | `ParametrosAltusPAR` | `FileNotFoundError` si la ruta no existe; `ValueError` si `len(raw) < 2040`, si la longitud del TAG no es 2040/2736, o si la cabecera queda truncada | Sólo lectura (`read_bytes()`) |
| `def formatear_par_fpr(par: ParametrosAltusPAR) -> str` | Genera el texto `.FPR` equivalente a `KWPARD.EXE`, en bloques de 3 canales | `par` | `str` | `KeyError` si `canales_seleccionados` referencia canales ausentes (mitigado por `if c in par.canales`) | `datetime.now()` |
| `def escribir_par(par: ParametrosAltusPAR, ruta_salida: str | Path, incluir_tag: bool = True) -> Path` | Escribe un `.PAR` binario parcheando `par.cabecera_cruda` | `par`; `ruta_salida`; `incluir_tag` (anteponer TAG de 16 B) | `Path` de salida | `struct.error` si alguna tupla re-empaquetada quedara mal dimensionada; `OSError` de escritura | Crea el directorio padre; **sobrescribe** el destino; recalcula el checksum del TAG sobre la cabecera resultante |

### 6.6 Escritura de `.EVT`

| Firma literal | Qué hace | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| `def escribir_evt_desde_series(ruta_salida: str | Path, series_por_canal: Dict[int, np.ndarray], frecuencia_muestreo: int, tiempo_inicio: datetime, tiempo_disparo: Optional[datetime] = None, station_id: str = "RSA", site_id: str = "", comentario: str = "", numero_serie: int = 0, codigo_instrumento: int = 9, latitud: float = 0.0, longitud: float = 0.0, elevacion_m: int = 0, pre_evento_seg: int = 0, post_evento_seg: int = 0, metadatos_canales: Optional[Dict[int, Dict[str, Any]]] = None, bits_ad: int = 24) -> Path` | Construye un `.EVT` K2 de 12 canales, big-endian, versión 1.30 | `series_por_canal`: claves 1..12, arrays de cuentas; `frecuencia_muestreo`: Hz; `tiempo_inicio`/`tiempo_disparo`: `datetime` ≥ 1980; `metadatos_canales`: dicts con claves `chan_id`, `n`, `e`, `u`, `azimut`, `tipo_sensor`, `ganancia`, `fullscale_v`, `sensibilidad_vg`, `amortiguamiento`, `frecuencia_natural_hz`, `cal_coil`, `rango_g`, `sensor_gain`; `bits_ad`: 16 ⇒ 2 B/muestra, otro ⇒ 3 B | `Path` del archivo escrito | `ValueError` si `len(series_por_canal)` no está en 1..12 | Crea el directorio padre; **sobrescribe** el destino; escribe TAG + 2040 B de cabecera + N frames |

### 6.7 Cobertura de definiciones (verificación con `grep`)

`grep -c '^class '` = **4**; `grep -c '^def '` = **20**; `grep -c '^\s\+def '` = **8**; total **32** definiciones, todas documentadas en las secciones 5 y 6:

- Clases: `InfoFrameEVT`, `InfoCanalEVT`, `RegistroEVT`, `ParametrosAltusPAR`.
- Métodos: `InfoCanalEVT.factor_cuentas_a_voltios`, `.obtener_voltios`, `.obtener_g`, `.obtener_gales`, `.obtener_ms2`, `.obtener_en_unidades`; `RegistroEVT.num_muestras` (`@property`), `.vector_tiempo`.
- Funciones: `_decodificar_cadena_nula`, `_decodificar_tiempo_altus`, `_decodificar_gps_status`, `_bits_activos_18`, `_decodificar_muestras_por_scans`, `leer_evt`, `calcular_checksum_tag`, `_leer_evt_kw_re`, `_leer_evt_obspy`, `_formatear_fecha_kw`, `generar_texto_hdr`, `generar_texto_shd`, `_codigo_canal_kw`, `exportar_kw2asc`, `exportar_kw2cnts`, `exportar_kwphf`, `leer_par`, `formatear_par_fpr`, `escribir_par`, `escribir_evt_desde_series`.

## 7. Ejemplos de uso

Lectura y conversión a unidades físicas:

```python
from pathlib import Path
from kinemetrics_evt import leer_evt, GRAVEDAD_CUENCA_GAL

reg = leer_evt(Path(r"C:\datos\20240115_EEAS.EVT"))
print(reg.instrumento, reg.version_header, reg.endian)      # p.ej. "Etna 1.30 >"
print(reg.tiempo_inicio, reg.frecuencia_muestreo, reg.solo_cabecera)
print(reg.canales_seleccionados, reg.num_muestras, reg.duracion_seg)
for adv in reg.advertencias:
    print("AVISO:", adv)

canal = reg.canales[reg.canales_seleccionados[0]]
gales = canal.obtener_gales(bits_ad=reg.bits_ad, gravedad_gal=GRAVEDAD_CUENCA_GAL)
ms2 = canal.obtener_ms2(bits_ad=reg.bits_ad)
t = reg.vector_tiempo()
# Resultado esperado: gales/ms2 con len == reg.num_muestras y t[0] == 0.0
```

Lectura con el motor ObsPy para contraste:

```python
from kinemetrics_evt import leer_evt

reg_obspy = leer_evt(r"C:\datos\20240115_EEAS.EVT", motor="obspy")
print(reg_obspy.motor_lectura)      # "obspy"
print(reg_obspy.frecuencia_muestreo, reg_obspy.num_canales_grabados)
```

Exportación estilo `KW2ASC32` / `KW2CNTS32`:

```python
from kinemetrics_evt import exportar_kw2asc, exportar_kw2cnts, exportar_kwphf

res_asc = exportar_kw2asc(r"C:\datos\20240115_EEAS.EVT", r"C:\salida\asc")
print(sorted(res_asc))   # ['ch_001', 'ch_002', 'ch_003', 'hdr', 'shd']

res_cnts = exportar_kw2cnts(r"C:\datos\20240115_EEAS.EVT", r"C:\salida\cnts", en_gales=True)
print(sorted(res_cnts))  # ['ch_1g1', 'ch_2g2', 'ch_3g3', 'shg']

ruta_hdr = exportar_kwphf(r"C:\datos\20240115_EEAS.EVT", r"C:\salida\phf")
print(ruta_hdr)          # C:\salida\phf\20240115_EEAS.HDR
```

Generación del texto de cabecera sin escribir archivos:

```python
from kinemetrics_evt import generar_texto_hdr, generar_texto_shd, leer_evt

reg = leer_evt(r"C:\datos\20240115_EEAS.EVT")
texto = generar_texto_hdr(reg, prefijo="KWPHF")
print(texto.splitlines()[2])    # "Altus Header, Version. 1.30,  S/N <serie>"
print(generar_texto_shd(reg).splitlines()[0][:40])
```

Lectura de un `.PAR` y generación del `.FPR`:

```python
from kinemetrics_evt import leer_par, formatear_par_fpr, escribir_par

par = leer_par(r"C:\datos\estacion.PAR")
print(par.es_18ch, par.endian, par.con_tag, par.instrumento, par.sps)
print(par.canales_seleccionados)
print(formatear_par_fpr(par).splitlines()[0])   # "KWPARD: ... "

par.sps = 200
par.station_id = "EEAS"
ruta = escribir_par(par, r"C:\salida\estacion_editado.PAR")   # preserva el resto de campos
```

Lectura de un `.PAR` desde buffer (las cabeceras extraídas de un `.EVT` también sirven):

```python
from kinemetrics_evt import leer_par, leer_evt

reg = leer_evt(r"C:\datos\20240115_EEAS.EVT")
par = leer_par(reg.cabecera_cruda)      # 2040/2736 B sin TAG
print(par.numero_serie, par.station_id, par.channel_bitmap)
```

Escritura de un `.EVT` sintético desde arreglos:

```python
import numpy as np
from datetime import datetime
from kinemetrics_evt import escribir_evt_desde_series, leer_evt

fs = 100
n = fs * 5
series = {1: np.zeros(n, dtype=np.int32),
          2: np.arange(n, dtype=np.int32),
          3: -np.arange(n, dtype=np.int32)}
ruta = escribir_evt_desde_series(
    r"C:\salida\prueba.EVT",
    series,
    frecuencia_muestreo=fs,
    tiempo_inicio=datetime(2024, 1, 15, 12, 0, 0),
    station_id="EEAS",
    site_id="EEAS-01",
    comentario="prueba",
    metadatos_canales={1: {"chan_id": "HNE", "n": 0, "e": 0, "u": 0}},
)
ida = leer_evt(ruta)     # round-trip
print(ida.num_frames, ida.frecuencia_muestreo, ida.num_muestras)   # 5 100 500
```

## 8. Riesgos, limitaciones y deuda técnica

Todos los puntos siguientes están observados en el código actual.

**Validación de entrada**

1. **El carácter de sincronismo nunca se valida.** En la cabecera se hace `_sync, orden_bytes = unpack(b"cB", ...)` y `_sync` se descarta; en frames, `fsync` sólo se usa para detectar `b"\x00"`. Un archivo que no sea Kinemetrics pero tenga el byte 1 en la posición 1 se interpreta como big-endian y se intenta parsear; el error resultante puede ser un `struct.error` o datos basura sin diagnóstico.
2. **El endianness depende de un único byte** (`orden_bytes == 1` ⇒ big, cualquier otro ⇒ little). No hay comprobación cruzada con el checksum ni con `KMI` en el lector `.EVT`; un byte corrupto invierte toda la interpretación.
3. **`data_length_tag != 0` aborta la lectura** de la cabecera con `ValueError`. Un `.EVT` cuyo TAG de cabecera tenga `dataLength` distinto de 0 (o un layout de 1024/1520 B de otras versiones) es rechazado aunque el resto del archivo sea válido.
4. **`leer_evt(motor=...)` no valida el motor**: cualquier cadena distinta de `"obspy"` se trata como `"kw_re"` (un typo como `"obspi"` lee silenciosamente con el motor equivocado).
5. **El checksum de cabecera no es fatal y no genera advertencia**: se guarda en `checksum_header_ok` pero `advertencias` no recibe ninguna entrada. Una cabecera corrupta pasa desapercibida salvo que el consumidor consulte el flag. Lo mismo con `checksum_ok` de cada frame (`InfoFrameEVT.checksum_ok`).
6. **`leer_par()` con `KMI` directo puede asumir big-endian por defecto**: si el entero en `raw[6:8]` no coincide con 2032/2728 en **ninguna** de las dos lecturas, no se lanza error: `head_len` conserva el valor inicial y `endian` queda en `">"` silenciosamente. Además, la línea `head_len = 2736 if len(raw) >= 2736 and unpack("<H", raw[6:8])[0] == 2728 else 2040` es **código muerto**: su resultado siempre se sobrescribe en las dos ramas siguientes.
7. **`leer_par()` no valida ni el sincronismo `b"K"` ni el checksum del TAG**, a diferencia de lo que sí hace `_leer_evt_kw_re` para la longitud.

**Bucle de frames y EOF**

8. **`fbuff = fp.read(max(32, flen))` usa la longitud del TAG como longitud de cabecera de frame.** Si `flen > 32` (TAG corrupto o layout distinto), se consumen bytes de datos como cabecera y luego se vuelven a leer `data_bytes` desde el desplazamiento equivocado ⇒ desalineación total del archivo, sin advertencia. Sólo se desempaqueta `fbuff[:32]`.
9. **Frame truncado silencioso**: si `0 < len(dbuff) < data_bytes`, no se añade advertencia; `n_scans` se calcula con `len(dbuff) // bytes_por_scan` y se aceptan menos muestras. Sólo `len(dbuff) == 0` genera aviso.
10. **`fsync == b"\x00"` termina la lectura sin advertencia**: el relleno a ceros en medio del archivo se interpreta como fin normal, aunque `num_frames_leidos < num_frames_hdr`.
11. **Datos después del último frame se ignoran**; no hay validación de tamaño total del archivo frente a `num_frames × frameSize`.
12. **`solo_cabecera` se deduce de `len(bloques_datos) == 0`**, no de la ausencia real de frames. Si hubo frames pero todos se descartaron (por cambio de número de canales o tamaño inválido), el registro se marca `solo_cabecera=True` y se emite el mensaje "Archivo solo cabecera (Header Only)", que es engañoso.
13. **`duracion_seg` cae a `num_frames / 10.0`** cuando no hay muestras, asumiendo 0.1 s por frame; en instrumentos con `sps` bajo (< 10) esa suposición es falsa.

**Muestreo, canales y escalas**

14. **`frecuencia_muestreo` se congela con el primer frame con `sps > 0`.** Si `stream_par` cambia entre frames (posible en archivos concatenados), el muestreo reportado es el del primero y los datos se concatenan igualmente; sólo se emite un aviso comparando `n_scans` con `fs // 10`.
15. **`bytes_muestra` del registro es el del ÚLTIMO frame**, mientras cada bloque se decodificó con su propio `ssize`. Un archivo con frames de distinta resolución produce `np.hstack` de bloques con escalas distintas sin ningún aviso, y luego `factor_cuentas_a_voltios(bits_ad)` aplica una sola escala a todo.
16. **`bits_ad = 16 if bytes_muestra_final == 2 else bits_ad`**: un frame de 2 B fuerza 16 bits, pero un frame de 3 B con cabecera que declare 32 bits deja `bits_ad = 32` ⇒ factor `2^31` para datos de 24 bits (error de 256×). La corrección sólo va en un sentido.
17. **Desalineación silenciosa de canales si el primer frame no trae bitmap.** Si `chan_bitmap` del primer frame es 0, `canales_frame` queda vacío y `n_ch_frame = max(1, len(canales_sel)) = 1`: los datos se decodifican con 1 canal, pero luego `canales_sel` se reconstruye del bitmap de cabecera (o de `1..num_canales_hdr`) y las filas de `matriz_datos` se reparten en ese nuevo orden ⇒ los canales pueden quedar intercambiados o vacíos. El único guardia es `if idx_dato < matriz_datos.shape[0]`, que produce series vacías en vez de error.
18. **Frame con número de canales distinto al primero: se descarta entero** (`advertencias.append("Frame N omitido por cambio de # canales.")`), perdiendo datos sin intentar remapear.
19. **`_bits_activos_18` fuerza un mínimo de 12** (`min(18, max(12, max_canales))`): un instrumento con 6 canales activos sigue barriendo 12 bits; si el bitmap tuviera bits altos espurios (basura), se declararían canales inexistentes.
20. **La tabla `CHANNEL_RO` se indexa por `idx_dato` (posición de grabación) y `CHANNEL_RW` por `idx0` (canal físico)**, con la corrección `cro = cro_all[idx_dato] if idx_dato < n_slots else cro_all[idx0]`. Para archivos donde el bitmap no empieza en el canal 1 (p. ej. sólo canales 4-6), la correspondencia pico↔canal depende de que el instrumento haya escrito los `CHANNEL_RO` compactos; el código lo asume pero no lo verifica.
21. **Inconsistencia de gravedad por defecto**: `obtener_gales()` usa `981.0` (`KW2CNTS32`) y `obtener_en_unidades('gal')` usa `978.2158014` (Cuenca). Dos llamadas "equivalentes" difieren ~0.284 %. Además `obtener_en_unidades('V')` y `('cuentas')` **no** aceptan `sumar_acq_offset`, así que no pueden reproducir exactamente `obtener_voltios(sumar_acq_offset=True)`.
22. **`factor_cuentas_a_voltios` acepta cualquier `bits_ad`**: valores `0` o `1` caen al fallback de 24 bits (`8388608.0`) sin aviso; `bits_ad = 12` produce `2^11`, que no corresponde a ningún formato del `.EVT`.
23. **`comprimido` se detecta pero no se descomprime**: se marca el flag en `InfoFrameEVT` y los bytes se decodifican como si no lo estuvieran. Un `.EVT` con frames comprimidos producirá datos basura con `checksum_ok` potencialmente correcto.

**Escritura**

24. **`escribir_par()` con `cabecera_cruda` inválida destruye la información**: si `len(par.cabecera_cruda) != 2040/2736`, construye un buffer **de ceros** y sólo rellena `FILE_DESC`; todos los `MISC_RO`, `TIMING_RO`, `CHANNEL_RO`, votantes y módem quedan a cero. Al releer, `fullscale` vuelve a `2.5`, `sensitivity` a `1.25` y los metadatos de estación se pierden. No hay advertencia.
25. **Desbordes silenciosos por `& 0xFF`/`& 0xFFFF`** en `escribir_par()`: `min_battery_v*10 & 0xFF` (máx. 25.5 V), `sta_seg*10 & 0xFF` (máx. 25.5 s), `lta_seg & 0xFF` (máx. 255 s), `sps & 0xFFFF`, `apw/pre/post/min_runtime & 0xFFFF`, `rango_g/sensor_gain & 0xFF`. Un `lta_seg = 300` se guarda como 44 s sin error.
26. **`escribir_par()` trunca identificadores**: `station_id` a 4 caracteres (`[:4].ljust(5)`), `chan_id` a 4 (`[:4].ljust(5)`), `site_id` a 16 (`[:16].ljust(17)`), `comentario` a 32 (`[:32].ljust(33)`). El 5.º byte del campo `5s` se sacrifica como terminador NUL, perdiendo un carácter respecto a la capacidad del campo.
27. **`escribir_par()` no actualiza `par.cabecera_cruda`** tras escribir, ni recalcula los campos derivados; un segundo `escribir_par(par, ...)` parte del buffer original.
28. **`escribir_evt_desde_series()` no valida las claves de canal, sólo su cantidad**: `if len(canales_ord) > 12: raise`. Un dict con claves `{20, 21}` pasa la validación, `idx0 = 19` desborda la posición en el `bytearray` (la asignación de slice se inserta al final y **cambia el tamaño de la cabecera**), y `chan_bitmap` los ignora. Resultado: archivo corrupto sin excepción.
29. **`escribir_evt_desde_series()` trunca canales más largos** a `n_muestras = min(...)` sin advertencia; y `canales_ord = sorted(series_por_canal.keys())` fija el orden de las filas, por lo que un dict con huecos (p. ej. `{1, 3}`) escribe 2 canales con bitmap de 2 bits pero `n_ch = 2`, no 3.
30. **Marcas de tiempo de frame potencialmente erróneas**: `f_sec = start_sec + (idx_f // 10)` asume 10 frames por segundo. Con `fs < 10`, `scans_por_frame = max(1, fs // 10) = 1`, cada frame dura `1/fs > 0.1 s`, pero el sello avanza 0.1 s por frame ⇒ deriva temporal.
31. **Timecode IRIG a ceros** en `escribir_evt_desde_series` (`b"\x00" * 13`): cualquier lector que dependa del timecode obtiene ceros.
32. **No hay escritura de 18 canales** ni de frames con `ssize == 4`; `bits_ad` distinto de 16 siempre usa 3 B/muestra (un `bits_ad=32` se escribe como 24 bits, con `np.clip` a `±2^23`).
33. **`escribir_evt_desde_series` no escribe `TIMING_RO`, `TIMING_RW` ni `CHANNEL_RO` de canales no presentes** (quedan a cero) y hardcodea `version=130`, `max_canales=12`, `sys/boot/app/dsp = 100` (1.00), `local_offset` a cero.

**Exportadores y texto**

34. **`generar_texto_hdr()` ignora datos del registro**: escribe `"UserCodes:   0  0  0  0"` en lugar de `registro.user_codes` y `"minimum alarm voltage: 12.0V"` en lugar de `registro.min_battery_v` (el `.HDR` puede mentir sobre los parámetros reales).
35. **`generar_texto_hdr()` usa `canales_seleccionados` también para `"Channel(s) triggered:"`**, ignorando `registro.canales_disparados` (los canales disparados pueden ser un subconjunto).
36. **Los textos generados no son reproducibles**: incorporan `datetime.now()` en la primera línea ⇒ cualquier comparación byte a byte (tests de regresión, diffs) falla por diseño.
37. **`exportar_kw2*` escriben muestra a muestra desde Python** (`for val in voltios: fp.write(f"{val:.9f}\n")`). En eventos largos (p. ej. 100 Hz × 3 canales × 10 min = 180 000 líneas) es uno o dos órdenes de magnitud más lento que `np.savetxt`. No hay escritura vectorizada.
38. **Nombres de archivo no verificados contra las utilidades originales**: `exportar_kw2asc` usa `{stem}.{num_ch:03d}` (`.010` para el canal 10) y `exportar_kw2cnts` usa `{cod}g{cod}` (`aga` para el canal 10); `_codigo_canal_kw` devuelve `str(num_ch)` fuera de 1..18 (`.0g0`, `.19g19`). No hay evidencia en el código de que coincidan con `KW2ASC32.exe`/`KW2CNTS32.exe`.
39. **`exportar_kw2cnts(en_gales=False)` escribe cuentas sin `sumar_acq_offset`** mientras la rama gal sí lo soporta: las dos ramas no son coherentes entre sí.
40. **`exportar_*` sobrescriben sin comprobar** (`generar_hdr=True` por defecto) y crean el directorio de salida incluso si es el mismo del `.EVT` de entrada, mezclando salidas con originales.
41. **`_leer_evt_obspy()` guarda `num_frames=int(getattr(hdr, "duration", 0))`**: asigna una **duración en segundos** al campo `num_frames` (unidades incoherentes). Además no marca `solo_cabecera`, no rellena `canales_disparados` con los disparados reales y usa `hdr.starttime.datetime` sin comprobar que no sea `None`.
42. **`formatear_par_fpr()` muestra sólo 3 canales** cuando `canales_seleccionados` está vacío (`list(sorted(par.canales.keys()))[:3]`), y multiplica los umbrales por 100 asumiendo que el binario guarda fracciones; ese supuesto no está documentado en el código.

**Rendimiento y memoria**

43. **`np.hstack(bloques_datos)`** copia toda la matriz al final: un `.EVT` grande se materializa dos veces (lista de bloques + matriz concatenada). Sin preasignación ni lectura por bloques.
44. **`_leer_evt_kw_re` guarda `cabecera_cruda` completa** (2040/2736 B) en cada `RegistroEVT`; en procesos de lote con miles de archivos el costo es acotado (~2.7 KB/registro) pero no despreciable si se retienen los registros.
45. **`frames_info` retiene un `InfoFrameEVT` por frame**, incluyendo 13 B de timecode; en archivos de horas con `fs` alto el número de frames es grande.

**Deuda técnica menor**

46. Constantes definidas y nunca usadas: `FUENTES_RELOJ_ALTUS`, `FUENTES_REINICIO_ALTUS`, `RANGOS_EPISENSOR`, `GRAVEDAD_ESTANDAR_GAL`, `GRAVEDAD_CUENCA_MS2`, `STRUCT_VOTER_1`, `STRUCT_MODEM_RW`, `HEADER_STRUCT1..4` (sólo `HEADER_STRUCT4_1CH` referencia a `STRUCT_CHAN_RW_1CH`).
47. Variables sin uso dentro de `_leer_evt_kw_re`: `_sync`, `es_18ch` (se usa sólo para derivar `n_slots_ch`), `bytes_muestra_hdr` (sólo para el fallback de `bytes_muestra_final`), `sro[3]`, `sro[9]`, `mrw[11]`, `mrw[13..15]`, `mrw[17]`, `tro[6..10]`, `tro[19..22]`.
48. El nombre `HEADER_STRUCT*` sugiere layouts antiguos alternativos, pero **no hay ninguna rama del código que los use**; mantenerlos da una falsa impresión de compatibilidad con versiones no soportadas.
49. `local_offset` se lee y se reescribe pero **nunca se aplica** a `tiempo_inicio`/`tiempo_disparo`/`tiempo_frame`; el consumidor que necesite hora local debe aplicarlo por su cuenta.
50. Los docstrings del módulo afirman "100 % compatible con KW2ASC32.exe, ObsPy" en `escribir_evt_desde_series`; el alcance real es 12 canales, big-endian, v1.30 y timecode a ceros (ver punto 31), por lo que la afirmación es más fuerte que lo verificado.

## 9. Checklist de verificación

- [ ] `grep -c '^class '` = 4 y `grep -c '^def '` = 20 y `grep -c '^\s\+def '` = 8 (32 definiciones) y todas aparecen en las secciones 5 y 6.
- [ ] `leer_evt()` sobre un `.EVT` real de 12 canales devuelve `version_header`, `endian`, `numero_serie`, `station_id` y `tiempo_inicio` coherentes con `KW2ASC32.exe -H`.
- [ ] `leer_evt()` sobre un `.EVT` de 18 canales (Mt. Whitney) acepta `length == 2736` y devuelve `max_canales == 18` y canales 17-18 desde `chan_bitmap1`.
- [ ] `len(reg.canales_seleccionados) == reg.num_canales_grabados == len(reg.canales)` y `reg.canales_seleccionados == sorted(reg.canales)`.
- [ ] `reg.frecuencia_muestreo` coincide con `sps` de cabecera en archivos no re-muestreados, y `reg.num_muestras == len(reg.canales[c].cuentas_crudas)` para todo `c`.
- [ ] `reg.vector_tiempo()` tiene longitud `reg.num_muestras`, empieza en `0.0` y su paso es `1/fs`.
- [ ] Archivo sólo-cabecera: no lanza excepción, `solo_cabecera is True`, `advertencias` contiene el mensaje "Header Only" y `num_muestras == 0`.
- [ ] Archivo truncado a mitad de frame: la lectura termina sin excepción, `advertencias` reporta el fin prematuro y `num_frames < num_frames_hdr` (o el contador lo refleja).
- [ ] `checksum_header_ok` es `True` en archivos íntegros y `False` cuando se altera un byte de la cabecera (sin abortar).
- [ ] `calcular_checksum_tag(b"\xff\xff") == 510` y `calcular_checksum_tag(b"") == 0`.
- [ ] `InfoCanalEVT.factor_cuentas_a_voltios(24)` con `fullscale=2.5`, `ganancia=1` da exactamente `2.5 / 8388608.0`; con `bits_ad=16` da `2.5 / 32768.0`.
- [ ] `obtener_gales()` con `gravedad_gal=GRAVEDAD_KW_GAL` y `obtener_g()*981.0` son idénticos; documentar que `obtener_en_unidades("gal")` difiere por usar la gravedad de Cuenca.
- [ ] `obtener_en_unidades()` lanza `ValueError` con una unidad desconocida y acepta los 11 alias listados en 4.7.
- [ ] `exportar_kw2asc()` genera `stem.001..stem.00N`, `.HDR` y `.SHD`; el número de archivos de canal es `len(canales_seleccionados)` y ninguno se genera si `solo_cabecera` (pero `.HDR`/`.SHD` sí).
- [ ] `exportar_kw2cnts(en_gales=False)` produce `stem.1c1` con enteros y `en_gales=True` produce `stem.1g1` con 5 decimales.
- [ ] `generar_texto_hdr()` contiene "Altus Header, Version.", la línea de `Samples per second` y el bloque "Advertencias de lectura" cuando `advertencias` no está vacío.
- [ ] `leer_par()` funciona con (a) `.PAR` con TAG, (b) `.PAR` sin TAG que empieza por `KMI`, (c) `bytes` de 2040 B y (d) `bytes` de 2736 B; en los cuatro casos `es_18ch` y `endian` son correctos.
- [ ] `leer_par()` lanza `ValueError` con buffers menores de 2040 B y con longitudes de TAG distintas de 2040/2736.
- [ ] `escribir_par()` sobre un `.PAR` leído y re-leído preserva `numero_serie`, `station_id`, `site_id`, `sps`, `pre/post` y `canales_seleccionados`.
- [ ] `escribir_evt_desde_series()` → `leer_evt()` (round-trip) conserva `n_muestras`, `frecuencia_muestreo`, `chan_bitmap`, `tiempo_inicio` (a precisión de ms) y los valores de las series.
- [ ] `escribir_evt_desde_series()` lanza `ValueError` con 0 canales y con 13 canales; probar además que claves fuera de 1..12 **no** lanzan excepción (riesgo 28) para decidir si se corrige.
- [ ] El bloque Mermaid del apartado 2 renderiza sin errores y todas las etiquetas con paréntesis están entre comillas dobles.
- [ ] Ningún consumidor (`app_acel_rsa.py`, `gestor_lote_evt.py`, `lote_evt.py`, `kwpard.py`, `kw2asc.py`, `kw2cnts.py`, `kwphf.py`, `kwtc.py`, `kwtrig.py`, `kwsum.py`, `quicktalk_rsa.py`, `kinemetrics_comm.py`, `kinemetrics_ssa.py`, `kw2v1.py`, `procesamiento_acel.py`) rompe por cambios de firma: `leer_evt`, `exportar_kw2asc`, `exportar_kw2cnts`, `exportar_kwphf`, `generar_texto_hdr`, `leer_par`, `formatear_par_fpr`, `RegistroEVT`, `InfoCanalEVT`, `FILTROS_IIR_TRIGGER`, `GRAVEDAD_KW_GAL`, `GRAVEDAD_CUENCA_GAL`, `GRAVEDAD_ESTANDAR_GAL` son contrato público.
