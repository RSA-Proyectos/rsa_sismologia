---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kwtc.py
temas: [kinemetrics, evt, timecode, irig_e, irig_h, gps, checksum, frames, reloj, kwtc32]
generado: 2026-12-05
---

# `kwtc.py` — Contexto Técnico

> Replica `KWTC32.exe`: verifica checksums de cabecera y frames, decodifica el bloque GPS, extrae los 100 bits de timecode por frame y reporta el estado temporal del registro, incluido un intento de decodificación IRIG-E/H.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kwtc.py`
**LOC**: 243 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `datetime`, `pathlib`, `typing`, `kinemetrics_evt` (módulo local)
**Tipo**: CLI con `main()` usable como `python kwtc.py <archivo.EVT> [-I] [-M] [-C] [-D] [-E] [-o <archivo>]`

---

## 1. Propósito y alcance

Reimplementación de **`KWTC.EXE` / `KWTC32.exe`** (*Altus Frame Time & TimeCode Decode/Display Utility*), según el docstring, que cita la especificación `KWTC.TXT` y `KWHDRS.H`. Es la utilidad de **diagnóstico temporal**: responde si el reloj del instrumento, sus frames y su timecode son coherentes.

Alcance real:

- **Siempre** imprime la cabecera de archivo (instrumento, versión, estación, tiempos de inicio/disparo, versiones de firmware, duración, fuente de reloj y bloque GPS completo).
- **Siempre** recorre todos los frames de `registro.frames_info` para extraer los 100 bits de timecode y contar errores (checksum o salto de secuencia).
- Cuatro modos de presentación por frame: mapa de bits (`-M`), detalle (`-D`), solo errores (`-E`) o ninguno de ellos (silencio, solo resumen).
- Cierra con el recuento de errores y con el bloque de decodificación IRIG-E o el aviso de ausencia de señal.
- **No** corrige, no reescribe el `.EVT` y no valida contra `KWTC32.exe`.

---

## 2. Flujo

```mermaid
flowchart TD
    A["main()"] --> B["argparse: entrada + -I -M -C -D -E -o"]
    B --> C["leer_evt(entrada) — motor kw_re"]
    C --> D["generar_reporte_kwtc(reg, invertir, solo_mapa, mostrar_checksums, mostrar_detalle, solo_errores)"]
    D --> E["cabecera: archivo, versiones, tiempos, reloj, GPS"]
    E --> F{"¿mostrar_checksums?"}
    F -- "sí" --> G["línea Header Tag cksum tag/calc"]
    F -- "no" --> H["sin línea de checksum de cabecera"]
    G --> I["por cada frame de frames_info"]
    H --> I
    I --> J["extraer_bits_timecode(timecode_bytes, invertir)"]
    J --> K["tiene_error = not checksum_ok o salto de secuencia"]
    K --> L{"¿solo_mapa?"}
    L -- "sí" --> M["2 líneas Fnnnna / Fnnnnb con mapa . y -"]
    L -- "no" --> N{"¿detalle, o solo_errores con error?"}
    N -- "sí" --> O["bloque Frame/Seq/FrameTime + 2 líneas de 5 grupos de 10 bits + checksum si -C o error"]
    N -- "no" --> P["nada por frame"]
    M --> Q["siguiente frame"]
    O --> Q
    P --> Q
    Q --> I
    I --> R{"¿solo_mapa?"}
    R -- "no" --> S["resumen 'No errors found' o 'Error(s) found in N frame(s)'"]
    S --> T["_decodificar_irig_simple(concatenación de bits)"]
    T --> U{"¿decodificación?"}
    U -- "sí" --> V["'Times decoded from IRIG-E' + Sync Time"]
    U -- "no" --> W["'Timecode Info: No valid IRIG-E/H signal detected...'"]
    R -- "sí" --> X["sin resumen ni IRIG"]
    V --> Y["join + salto final"]
    W --> Y
    X --> Y
    Y --> Z{"¿-o?"}
    Z -- "sí" --> AA["write_text(ruta, encoding='latin-1')<br/>print('[OK] ruta')"]
    Z -- "no" --> AB["print(reporte)"]
    AA --> AC["return 0"]
    AB --> AC
```

---

## 3. Dependencias

| Módulo / paquete | Uso concreto | Nota |
| :--- | :--- | :--- |
| `argparse` | Parser de `main()` | Posicional + 5 banderas + `-o`. |
| `datetime.datetime` | `ahora` para la línea 1 | Hora local; salida no determinista. |
| `pathlib.Path` | `Path(args.salida)`, `mkdir`, `write_text` | `-o` es un **archivo**, no un directorio. |
| `typing.List`, `Optional`, `Tuple` | Anotaciones | `Tuple` en el retorno de la decodificación IRIG. |
| `kinemetrics_evt` | `FUENTES_RELOJ_ALTUS`, `InfoFrameEVT`, `RegistroEVT`, `_formatear_fecha_kw`, `leer_evt` | `InfoFrameEVT` se importa solo para tipado; `_formatear_fecha_kw` es privada del motor. |

---

## 4. Contratos de datos

### 4.1 Entrada

`.EVT` leído con `leer_evt(entrada)` (motor `kw_re`, **no configurable**). Campos usados de `RegistroEVT`: `ruta_archivo`, `instrumento`, `version_header`, `numero_serie`, `station_id`, `site_id`, `tiempo_inicio`, `tiempo_disparo`, `boot_version`, `app_version`, `dsp_version`, `num_frames`, `num_muestras`, `clock_source`, `gps_status_raw`, `gps_estado_texto`, `gps_update_rtc_count`, `gps_last_drift_ms[0..1]`, `gps_last_update[0..1]`, `gps_last_turnon[0..1]`, `gps_last_lock[0..1]`, `gps_lock_fail_count`, `checksum_header_ok/tag/calc`, `frames_info`.

De `InfoFrameEVT`: `timecode_bytes` (13 B), `checksum_ok`, `secuencia` (0..9), `indice_frame`, `tiempo_frame`, `num_canales`, `frecuencia_muestreo`, `tamano_datos_bytes`, `num_scans`, `checksum_tag`, `checksum_calculado`.

### 4.2 Salida

| Propiedad | Valor observado en el código |
| :--- | :--- |
| Destino | `stdout` (`print`) o **archivo indicado literalmente en `-o`** (no se añade extensión ni se usa `<stem>`). La ayuda sugiere `.TC/.TCM/.TCD/.TCE` pero el código no lo impone. |
| Codificación | `stdout` según consola; archivo con `encoding="latin-1"`. |
| Terminadores | Texto construido con `"\n"`, más un `"\n"` final añadido por el módulo; en disco Windows → CRLF. |
| Longitud de línea | Mapa: `F0001a:` + 50 caracteres = 57 columnas. Detalle: 2 líneas de bits de 59 columnas (5 grupos de 10 separados por espacio). |

Cabecera fija (16 líneas, en este orden):

1. `KWTC32: <ruta>   <MM/DD/YYYY HH:MM>`
2. ` <instrumento>  Header Version <v>    Serial number: <n>`
3. ` Station ID: <sid>   Site: <site>`
4. ` File Header:   Start time:  <M/D/YYYY (doy) HH:MM:SS.mmm>`
5. `              Trigger time:  <...>`
6. ` bootBlk <b>, appBlk <a>, dspBlk <d>`
7. ` Duration: <num_frames> frames, <num_muestras> scans`
8. ` Clock source: <FUENTES_RELOJ_ALTUS[clock_source]>`
9. ` GPS:`
10. `  Status byte (0xNN): <gps_estado_texto>`
11. `  Times updated RTC since last reset: <n>`
12. `  Drift at last two RTC updates: <d0> & <d1> msec`
13. `  Last Update times: <f0> & <f1>`
14. `  Last TurnOn times: <f0> & <f1>`
15. `  Last Lock times:   <f0> & <f1>`
16. `  Count of failed locks: <n>`
17. *(opcional, solo `-C`)* ` Header Tag cksum= $xxxx, calc= $xxxx ok|ERROR`
18. *(vacía)*

Cierre (solo si **no** hay `-M`):

- `KWTC32  No errors found in <N> frames.` **o** `KWTC32  Error(s) found in <E> frame(s) out of <N> frames.`
- `Times decoded from IRIG-E:` + `  Sync Time: DOY <doy> <hh>:<mm>:<ss>.000 at Frame <f>, Position <p> ms` **o** `Timecode Info: No valid IRIG-E/H signal detected in frame timeCode[13].`

### 4.3 Trazabilidad con `KWTC32.exe`

El docstring declara la especificación `KWTC.TXT` y `KWHDRS.H` como fuente. La correspondencia de los textos (`Status byte`, `Times updated RTC`, `Count of failed locks`, `Header Tag cksum`) sigue el vocabulario de esos documentos. **No verificado**: igualdad byte a byte con el `.EXE`, y en particular la semántica de la decodificación IRIG (ver §8).

---

## 5. API

### 5.1 Resumen

| # | Función | Firma literal | Retorno | Excepciones / efectos |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `extraer_bits_timecode` | `def extraer_bits_timecode(timecode_bytes: bytes, invertir: bool = False) -> str` | Cadena de **exactamente** 100 caracteres `'0'`/`'1'` | Ninguna previsible (`TypeError` si no es `bytes`). Sin efectos. |
| 2 | `_decodificar_irig_simple` | `def _decodificar_irig_simple(flujo_bits: str) -> Optional[Tuple[int, int, int, int, int]]` | `(doy, hora, minuto, seg, pos_ms)` o `None` | `TypeError` si `flujo_bits` es `None`. Sin E/S. Heurístico. |
| 3 | `_bcd` (anidada en `_decodificar_irig_simple`) | `def _bcd(indices: List[int], pesos: List[int]) -> int` | Suma de los pesos cuyo símbolo vale `1` | Sin excepciones: ignora índices fuera de rango (`if ix < len(simbolos)`). Cierra sobre `simbolos`; sin E/S. |
| 4 | `generar_reporte_kwtc` | `def generar_reporte_kwtc(registro: RegistroEVT, invertir: bool = False, solo_mapa: bool = False, mostrar_checksums: bool = False, mostrar_detalle: bool = False, solo_errores: bool = False) -> str` | Reporte completo (termina en `"\n"`) | `IndexError` si `gps_last_drift_ms`/`gps_last_*` tienen longitud < 2 (no ocurre con el lector `kw_re`); `KeyError` no aplicable (`dict.get`). Sin E/S. |
| 5 | `main` | `def main() -> int` | `0` | `SystemExit(2)` de argparse; `FileNotFoundError`/`ValueError` del motor y `OSError`/`UnicodeEncodeError` de escritura se propagan. Imprime en stdout. |

### 5.2 Detalle

**1. `extraer_bits_timecode(timecode_bytes, invertir=False)`**
- Recorre `timecode_bytes[:13]` (se ignoran bytes 13 en adelante) tomando 8 bits por byte, **MSB primero** (`range(7, -1, -1)`).
- Aplica XOR 1 por bit si `invertir` (bandera `-I`).
- Retorna en cuanto acumula 100 bits; si el buffer es más corto, **rellena con `'0'` a la derecha** (`ljust(100, "0")`). Un `timecode_bytes` vacío produce `"0" * 100`, indistinguible de un timecode real en cero.
- 13 B × 8 = 104 bits disponibles; los 4 últimos **se descartan** siempre.

**2. `_decodificar_irig_simple(flujo_bits)`** — privada.
- Descarta de inmediato flujos vacíos o sin mezcla de `'0'`/`'1'`.
- Detecta **pulsos** (rachas contiguas de `'1'`) y sus anchos en ms (1 carácter = 1 ms).
- Exige al menos **60 pulsos**.
- Busca una pareja de pulsos consecutivos con ancho en `[65, 95]` ms y separación entre inicios en `[85, 115]` ms (doble marcador de referencia de 10 pps); el segundo pulso se toma como posición 0 del frame.
- Clasifica los 49 pulsos siguientes por ancho: `[38, 64]` → `1`, `[10, 37]` → `0`, otro → marcador `2`.
- **Desfase de índice**: `simbolos[0]` es el pulso **posterior** al marcador (posición 1 del frame), aunque el comentario del código afirme que el marcador `p1` es la "posición 0". La tabla BCD de abajo está referida a `simbolos`, no al frame.
- Decodifica BCD con `_bcd(indices, pesos)` (función anidada) para segundos, minutos, hora y día del año, con posiciones/pesos **fijos**:

  | Campo | Índices en `simbolos` | Pesos |
  | :--- | :--- | :--- |
  | segundos | 0,1,2,3,5,6,7 | 1,2,4,8,10,20,40 |
  | minutos | 9,10,11,12,14,15,16 | 1,2,4,8,10,20,40 |
  | hora | 19,20,21,22,24,25 | 1,2,4,8,10,20 |
  | día del año | 29,30,31,32,34,35,36,37,39,40 | 1,2,4,8,10,20,40,80,100,200 |

- Retorna solo si `0<=seg<=59`, `0<=min<=59`, `0<=hora<=23`, `1<=doy<=366`; en cualquier otro caso `None`.
- `pos_ms` es la posición **absoluta** del marcador dentro del flujo concatenado, no un tiempo.
- **El mapeo de índices/pesos y los umbrales de ancho no están documentados en el código** más allá de los comentarios; no se contrastaron con `KWTC.TXT`.

**3. `_bcd(indices, pesos)`** — privada **anidada** dentro de `_decodificar_irig_simple`.
- `indices`: posiciones dentro de `simbolos` (0-based).
- `pesos`: peso BCD de cada posición (misma longitud; se recorre con `zip`, por lo que el excedente se ignora sin aviso).
- Acumula `peso` solo cuando el símbolo vale exactamente `1` (los marcadores `2` y los `0` no suman), e **ignora silenciosamente** índices fuera de `len(simbolos)`.
- No valida que el BCD resultante sea legal (p. ej. `seg = 65`); la validación de rangos la hace el llamador.

**4. `generar_reporte_kwtc(...)`**
- Arma la cabecera (16 líneas + checksum opcional + línea vacía).
- Itera `registro.frames_info` en orden; acumula **todos** los bits en `flujo_total_bits` (concatenación simple, sin separadores).
- `tiene_error = not fr.checksum_ok`; además marca error si `fr.secuencia != sec_esperada`, con `sec_esperada` iniciada en `None` (el primer frame nunca falla por secuencia) y actualizada a `(secuencia + 1) % 10`.
- `-M`: dos líneas por frame (`...` para 0, `-` para 1) y `continue` → **omite el resumen final y el bloque IRIG**.
- `-D` **o** (`-E` y frame con error): bloque de 4-5 líneas; la línea de checksum del frame se emite si `mostrar_checksums` **o** si el frame tiene error.
- `-E` sin `-D`: solo frames con error; los frames sanos no producen salida.
- Si `-D` y `-E` coinciden, `-D` gana (condición `mostrar_detalle or (...)`).
- Sin ninguna bandera de visualización: no se imprime ningún frame, pero **sí** se calculan errores y bits.
- Devuelve `"\n".join(lineas) + "\n"`.

**5. `main()`**
- `argv`: `entrada`, `-I/--invertir`, `-M/--mapa`, `-C/--checksums`, `-D/--detalle`, `-E/--errores`, `-o/--salida`.
- Con `-o`: `Path(args.salida)`, `mkdir(parents=True, exist_ok=True)` sobre el **directorio padre**, `write_text(..., encoding="latin-1")` y `print(f"[OK] {out}")`.
- Sin `-o`: `print(rep)` — el reporte ya termina en `\n`, así que se añade una línea en blanco final.

---

## 6. Interfaz de línea de comandos

Salida de `--help` **reconstruida del parser** (no capturada en esta sesión):

```text
usage: kwtc.py [-h] [-I] [-M] [-C] [-D] [-E] [-o SALIDA] entrada

Equivalente Python de KWTC32.exe: verifica checksums, GPS y decodifica timecode IRIG.

positional arguments:
  entrada               Archivo .EVT de entrada

options:
  -h, --help            show this help message and exit
  -I, --invertir        Invertir bits de timecode
  -M, --mapa            Mostrar solo mapa de bits (...---)
  -C, --checksums       Mostrar checksums de cabecera y frames
  -D, --detalle         Mostrar todos los frames con bits
  -E, --errores         Mostrar solo frames con error
  -o SALIDA, --salida SALIDA
                        Archivo de salida (.TC/.TCM/.TCD/.TCE)
```

| Aspecto | Comportamiento |
| :--- | :--- |
| Posicionales | `entrada` (obligatorio). |
| `-o` | **Ruta de archivo** (a diferencia de `kw2v1`, `kwsum`, `kwtrig`, donde es directorio). El padre se crea; si el valor es un directorio existente, `write_text` falla con `IsADirectoryError` (`OSError`). |
| Combinaciones | `-M` anula la salida por frame detallada, el resumen y el bloque IRIG; `-D` anula el filtrado de `-E`; `-C` sin `-D`/`-E` solo añade el checksum de cabecera. |
| `stdout` | Reporte completo o `[OK] <ruta>` si hay `-o`. |
| Código 0 | Reporte generado (aunque haya errores de checksum en el `.EVT`). |
| Código 1 | Excepción no capturada: archivo inexistente (`FileNotFoundError` del motor), `.EVT` truncado (`ValueError`), fallo de escritura. |
| Código 2 | Error de argparse (bandera desconocida, falta `entrada`). |
| Archivo inexistente | `leer_evt` lanza `FileNotFoundError("No se encontró el archivo EVT: ...")`: traceback, sin reporte, sin archivo de salida. |

---

## 7. Ejemplos de uso

```powershell
cd C:\Proyectos\rsa_sismologia\acel_rsa\src

# Reporte completo en consola (cabecera + resumen + IRIG)
python kwtc.py "D:\EVT\20230101_034512.EVT"

# Solo frames con error, con checksums de cabecera y de frame
python kwtc.py "D:\EVT\20230101_034512.EVT" -C -E

# Mapa visual de los 100 bits de cada frame, guardado en archivo
python kwtc.py "D:\EVT\20230101_034512.EVT" -M -o "D:\SALIDAS\20230101_034512.TCM"

# Detalle de todos los frames con bits invertidos (polaridad IRIG invertida)
python kwtc.py "D:\EVT\20230101_034512.EVT" -I -D -o "D:\SALIDAS\20230101_034512.TCD"
```

---

## 8. Riesgos, limitaciones y deuda técnica

1. **`-C` no cumple su ayuda**: promete "checksums de cabecera **y frames**", pero los de frame solo aparecen si además se usa `-D` o si el frame tiene error. Discrepancia entre ayuda y comportamiento.
2. **`-M` desactiva el diagnóstico**: con `-M` no se imprime el recuento de errores ni la decodificación IRIG; el operador pierde justo el veredicto que la utilidad debe dar.
3. **Decodificación IRIG heurística y no verificada**: umbrales de ancho (65–95 / 38–64 / 10–37 ms), exigencia de ≥ 60 pulsos, pareja de marcadores y tabla BCD son constantes mágicas sin cita de `KWTC.TXT`; el propio docstring reconoce que IRIG-E usa 10 pps y la sección de IRIG-H del encabezado **no tiene implementación específica** (solo IRIG-E).
4. **Concatenación de frames sin control de continuidad**: `"".join(flujo_total_bits)` une los 100 bits de cada frame como si fueran contiguos en el tiempo; con frames perdidos o `timecode_bytes` vacíos el `Frame`/`Position` reportado puede ser incorrecto sin ninguna advertencia.
5. **Relleno con ceros indistinguible**: `extraer_bits_timecode` devuelve `"0"*100` para buffers vacíos, por lo que "sin timecode" y "timecode en cero" son casos indistinguibles.
6. **Bits 100..103 descartados** de los 13 bytes; si el timecode real usa esos bits, se pierden silenciosamente.
7. **Índice de frame del IRIG**: `frame_sync = (pos_ms // 100) + 1` supone exactamente 100 bits por frame y arranque alineado; con 104 bits físicos por bloque la correspondencia es aproximada.
8. **Salida no reproducible**: `ahora` (hora local) en la línea 1.
9. **`-o` como archivo** rompe la convención del resto de la suite (los demás usan directorio) y no añade extensión: la sugerencia `.TC/.TCM/.TCD/.TCE` es solo documental.
10. **`gps_soh`, `restart_source`, `acq_delay_ms`, `user_codes`, `trigger_bitmap`** se decodifican en el motor pero **no se imprimen**: cobertura GPS parcial.
11. **Codificación `latin-1`** en archivo y consola: rutas o identificadores con caracteres fuera de Latin-1 fallan o se sustituyen.
12. **Coste O(frames) con cadenas**: se materializa una lista con 100 caracteres por frame más el flujo concatenado completo; en registros de horas (decenas de miles de frames) el consumo crece linealmente con el doble de copias.
13. **Sin `try/except`** en `main()`: cualquier `.EVT` corrupto aborta con traceback.

---

## 9. Checklist de verificación

- [ ] `python kwtc.py --help` lista las cinco banderas y `-o`, y termina con código 0.
- [ ] Sin banderas: cabecera de 16 líneas + línea vacía + resumen + bloque IRIG/aviso, sin bloques de frame.
- [ ] `-D`: aparece un bloque por frame con `Frame`, `Seq`, `FrameTime`, 2 líneas de bits y (con `-C`) checksum de frame.
- [ ] `-E` sin `-D`: solo aparecen frames con `checksum_ok == False` o salto de secuencia.
- [ ] `-M`: exactamente 2 líneas por frame con 50 caracteres cada una, y **ninguna** línea de resumen.
- [ ] `-I`: los bits del mapa están invertidos respecto a la corrida sin `-I`.
- [ ] `-o archivo`: el archivo contiene el mismo texto que `stdout` y `latin-1` es suficiente para todos sus caracteres.
- [ ] Archivo inexistente: traceback y código 1.
- [ ] `.EVT` con N frames: `F<n>` consecutivos desde `0001` en el mapa.
- [ ] Contraste con `KWTC32.exe` real (pendiente; el `.EXE` no se ejecutó) y validación del mapeo BCD IRIG contra `KWTC.TXT` (no disponible dentro del Scope Lock).
- [ ] Cobertura de definiciones: 5/5 verificada por grep (`extraer_bits_timecode`, `_decodificar_irig_simple`, `_bcd` —anidada—, `generar_reporte_kwtc`, `main`).
