---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kw2v1.py
temas: [kinemetrics, evt, vol1, v1, reproduccion_formato_ascii, bloque_icor, bloque_rcor, fortran_e13_6, altus, kw2v1]
generado: 2026-12-05
---

# `kw2v1.py` — Contexto Técnico

> Convierte un archivo Kinemetrics `.EVT` al formato de tarjetas VOL1 (`.V1`) replicando `KW2V1.EXE`: 13 líneas ASCII de cabecera, 100 enteros `ICOR`, 50 reales `RCOR` y la serie temporal en g/10, un bloque por canal grabado.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kw2v1.py`
**LOC**: 168 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib`, `typing`, `numpy`, `kinemetrics_evt` (módulo local)
**Tipo**: CLI con `main()` usable como `python kw2v1.py <archivo.EVT> [-o <directorio>]`

---

## 1. Propósito y alcance

Reimplementación en Python puro de la utilidad Kinemetrics **`KW2V1.EXE`** (*Altus VOL1 File Converter*), declarada como tal en el docstring del módulo. Su función es materializar el contenido binario de un `.EVT` como texto de ancho fijo consumible por la cadena heredada VOL1 (`VOL1FMT.TXT`).

Alcance real del código:

- **Una invocación = un `.EVT` = un `.V1`**. No itera carpetas ni lotes (a diferencia de `kwsum.py`, que sí acepta un directorio).
- Convierte **solo los canales listados en `registro.canales_seleccionados`**, en el orden de esa lista; el índice de orden (`idx_ch`, base 1) se usa como *tape file number* y *part number*.
- Emite **un bloque por canal**, concatenados sin línea en blanco intermedia; cada bloque termina en línea vacía + `/&` y el archivo termina con `/&\n`.
- **No** escribe cabeceras `.HDR`, `.SHD` ni MiniSEED; no modifica ni reescribe el `.EVT`; no valida el `.V1` contra un parser externo.

---

## 2. Flujo

```mermaid
flowchart TD
    A["main()"] --> B["argparse: entrada + -o/--salida"]
    B --> C["exportar_kw2v1(entrada, directorio_salida, motor='kw_re')"]
    C --> D["leer_evt(ruta_evt, motor) — kinemetrics_evt"]
    D --> E{"¿archivo .EVT legible?"}
    E -- "no" --> X["FileNotFoundError / ValueError<br/>traceback · exit 1 · sin archivo de salida"]
    E -- "sí" --> F["dir_out = -o o parent del .EVT<br/>mkdir(parents=True, exist_ok=True)"]
    F --> G["generar_texto_v1(registro)"]
    G --> H["13 líneas ASCII de cabecera del canal"]
    H --> I["ICOR: 100 enteros en 7 líneas de ancho 5"]
    I --> J["RCOR: 50 reales en 7 líneas de ancho 13"]
    J --> K["serie g/10: 10 valores por línea, ancho 13"]
    K --> L["línea vacía + '/&'"]
    L --> M{"¿quedan canales seleccionados?"}
    M -- "sí" --> H
    M -- "no" --> N["write_text(encoding='ascii')<br/>ruta stem .V1"]
    N --> O["print('[OK] ' + ruta)"]
    O --> P["return 0"]
```

---

## 3. Dependencias

| Módulo / paquete | Uso concreto | Nota |
| :--- | :--- | :--- |
| `argparse` | Parser de `main()` | Un posicional y una bandera `-o/--salida`. |
| `pathlib.Path` | Resolución de rutas y escritura | `write_text` en modo texto. |
| `typing.List`, `typing.Optional` | Anotaciones | `List` en los formateadores, `Optional` en `directorio_salida`. |
| `numpy` (`as np`) | `np.mean`, `np.sqrt` para `RMS OF DATA` | Único uso numérico del módulo. |
| `kinemetrics_evt` | `RegistroEVT`, `leer_evt` | Import **absoluto** (no relativo): requiere que `acel_rsa\src` esté en `sys.path`. |

Constante de módulo: `MESES_ING` (12 abreviaturas en inglés, `"JAN".."DEC"`) usada para la fecha de la cabecera.

> `from __future__ import annotations` está presente y es **imprescindible**: las firmas usan PEP 604 (`str | Path`) que Python 3.9 solo admite como anotación no evaluada. Cualquier `typing.get_type_hints()` sobre estas funciones fallaría en 3.9 con `TypeError`.

---

## 4. Contratos de datos

### 4.1 Entrada

`.EVT` Kinemetrics Altus/Etna/K2/Mt. Whitney/QDR leído por `kinemetrics_evt.leer_evt(ruta, motor="kw_re")`. Campos consumidos de `RegistroEVT`: `tiempo_inicio`, `latitud`, `longitud`, `comentario`, `station_id`, `site_id`, `numero_serie`, `ruta_archivo`, `bits_ad`, `frecuencia_muestreo`, `canales_seleccionados`, `canales`. De cada `InfoCanalEVT`: `chan_id`, `azimut`, `amortiguamiento`, `sensibilidad_vg`, `frecuencia_natural_hz`, `cuentas_crudas.size`, `obtener_g(bits_ad=...)`.

### 4.2 Salida `.V1`

| Propiedad | Valor observado en el código |
| :--- | :--- |
| Nombre | `<stem del .EVT>.V1` (extensión en mayúsculas), en `-o` o en el directorio del `.EVT`. |
| Codificación | `encoding="ascii"` estricto. |
| Terminadores | El texto se construye con `"\n"`; `Path.write_text` abre en modo texto con `newline=None`, por lo que **en Windows se materializa CRLF (`\r\n`)**. |
| Unidades | Segundos y **g/10** (`g * 10.0`), declarado en la línea `UNITS ARE SECONDS AND G/10`. |
| Fin de canal | Línea vacía + línea `"/&"`; el archivo cierra con `"/&\n"`. |
| Separación entre canales | Un único `\n` entre el `/&` de un canal y la primera línea del siguiente. |

#### Bloque de 13 líneas ASCII (por canal)

| # | Contenido | Formato |
| :--- | :--- | :--- |
| 1 | Ruta completa del `.EVT` | truncada a 79 caracteres |
| 2 | Título = `comentario` o `station_id` o `"ALTUS EVENT"` | truncado a 79 |
| 3 | Fecha/hora: `MMM dd, aaaa (doy) hh:mm:ss.mmm` | mes inglés; `dd` y `hh` con ancho 2 alineados a espacio; `mm/ss` a cero; `doy` a 3 dígitos; `ms` a 3 |
| 4 | `VOL 1  REC <stem>` | — |
| 5 | `      STN <id>  <lat:6.3f><N/S>  <lon:7.3f><E/W>            S/N <serie:5d>` | `id` = `station_id` o `str(num_ch).zfill(5)`, con formato `>5s` (mínimo 5, sin truncar) |
| 6 | `site_id` | truncado a 79 |
| 7 | `COMP <num_ch> (<chan_id>) AZ=<azimut>` | — |
| 8 | Título (40) + 2 espacios + fecha | `titulo[:40]` |
| 9 | `HYPOCENTER:   0.000N    0.000E  H=   0.0KM  ML= 0.00` | literal, sin datos reales |
| 10 | `INSTR PERIOD = %6.3f SEC  DAMPING = %5.3f  SENSITIVITY = %5.3f` | `nat_period = 1/f_n` o `0.02` si `f_n <= 0` |
| 11 | `NO. OF POINTS = %7d  DURATION = %6.3f` | `dur = npts / fs` |
| 12 | `UNITS ARE SECONDS AND G/10` | literal |
| 13 | `RMS OF DATA = %12.6e` | RMS de la serie ya en g/10 |

#### Bloque `ICOR` — 100 enteros, 7 líneas (`16I5` ×6 + `4I5`)

`_formatear_bloque_enteros` rellena a 100 con ceros y emite `f"{int(v):5d}"` por valor.

| Índice | Valor asignado |
| :--- | :--- |
| 0 | `idx_ch` (*tape file number*) |
| 1 | `1` (*volume stage*) |
| 2 | `idx_ch` (*part number*) |
| 4,5,6 | año, mes, día del `tiempo_inicio` |
| 7 | año (repetido) |
| 8 | `numero_serie % 10000` |
| 9,10 | grados y minutos de latitud |
| 11,12 | grados y minutos de longitud |
| 27 | `npts` |
| 28 | `17` (*source code* = Altus digital) |
| resto | `0` (semántica **no documentada en el código**) |

#### Bloque `RCOR` — 50 reales, 7 líneas (`8E13.6` ×6 + `2E13.6`)

| Índice | Valor |
| :--- | :--- |
| 0 | periodo natural (s) |
| 1 | amortiguamiento |
| 2 | duración (s) |
| 4 | `0.1` (*units scale*, comentario: "0.1 g") |
| 5 | sensibilidad V/g |
| 8 | frecuencia de muestreo (sps) |
| resto | `0.0` |

#### Serie temporal

`10` valores por línea, `f"{float(v):13.6e}"` (13 columnas exactas para mantisa normalizada `1.xxxxxxe±nn`, 12 caracteres + 1 de relleno).

### 4.3 Trazabilidad con la utilidad original

El docstring declara equivalencia con `KW2V1.EXE` y con `VOL1FMT.TXT` (13 líneas ASCII, `16I5`, `8E13.6`, `10E13.6`, terminador `/&`). **Las diferencias textuales frente a la salida real del `.EXE` no están verificadas** (no se ejecutó el binario ni Python en esta sesión); en particular:

- Python `:13.6e` produce mantisa `1.250000e+00` (13 columnas, `e` minúscula, exponente de 2 dígitos), mientras la convención Fortran `E13.6` escribe `0.125000E+01` (`0.x`, `E` mayúscula, signo explícito). El **valor numérico** coincide; la **representación textual** difiere.
- Las líneas del bloque `RCOR` resultan de **104 columnas**, superando las 80 que el propio comentario del código solo acota para las líneas ASCII. El contraste con `VOL1FMT.TXT` queda pendiente.

---

## 5. API

### 5.1 Resumen

| # | Función | Firma literal | Retorno | Excepciones / efectos |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `_formatear_bloque_enteros` | `def _formatear_bloque_enteros(icor: List[int]) -> List[str]` | 7 cadenas (6×80 + 20 columnas) | `ValueError`/`TypeError` si un elemento no es convertible a `int`. Sin efectos. |
| 2 | `_formatear_bloque_reales` | `def _formatear_bloque_reales(rcor: List[float]) -> List[str]` | 7 cadenas (6×104 + 26 columnas) | `ValueError`/`TypeError` si no es convertible a `float`. Sin efectos. |
| 3 | `generar_texto_v1` | `def generar_texto_v1(registro: RegistroEVT) -> str` | Texto `.V1` completo, terminado en `"\n"` | `KeyError` si un número de `canales_seleccionados` no existe en `registro.canales`; `TypeError`/`AttributeError` si `tiempo_inicio` no es `datetime`. Sin E/S. |
| 4 | `exportar_kw2v1` | `def exportar_kw2v1(ruta_evt: str \| Path, directorio_salida: Optional[str \| Path] = None, motor: str = "kw_re") -> Path` | `Path` del `.V1` escrito | `FileNotFoundError`, `ValueError`, `UnicodeEncodeError`, `OSError`. Escribe en disco y crea directorios. |
| 5 | `main` | `def main() -> int` | `0` | `SystemExit(2)` de argparse; cualquier excepción de las anteriores se propaga sin capturar. Imprime en stdout. |

### 5.2 Detalle

**1. `_formatear_bloque_enteros(icor)`** — privada.
- `icor`: lista de enteros; se rellena/trunca a exactamente 100 (`(icor + [0]*100)[:100]`).
- Agrupa en tramos de 16: 6 líneas de 80 columnas y una séptima de 20 (4 valores).
- Efecto secundario: ninguno (no muta `icor`).

**2. `_formatear_bloque_reales(rcor)`** — privada.
- `rcor`: lista de reales; rellena/trunca a 50.
- Agrupa en tramos de 8: 6 líneas de 104 columnas y una séptima de 26 (2 valores).

**3. `generar_texto_v1(registro)`** — núcleo de formato.
- Calcula `fecha_str`, hemisferios (`N`/`S`, `E`/`W` por signo), grados/minutos por truncamiento + redondeo de la fracción, `fs` (fallback `100.0`) y `nat_period` (fallback `0.02`).
- Por canal: convierte a g (`obtener_g`), multiplica por `10.0`, calcula RMS, arma las 13 líneas, `ICOR`, `RCOR`, la serie y el cierre `["", "/&"]`.
- Devuelve `"\n".join(bloques) + "\n"`.
- **No** usa `elevacion_m`, `bateria_v`, `temperatura_c`, `gps_*`, `version_header`, `instrumento`, `num_frames`: no aparecen en el `.V1` generado.

**4. `exportar_kw2v1(ruta_evt, directorio_salida=None, motor="kw_re")`**
- `ruta_evt`: ruta al `.EVT`.
- `directorio_salida`: si es `None`, usa `reg.ruta_archivo.parent` (el `.V1` queda junto al `.EVT`).
- `motor`: se reenvía a `leer_evt`; `"obspy"` es la alternativa soportada por el motor, pero **no se expone por CLI**.
- Crea el directorio con `mkdir(parents=True, exist_ok=True)` y **sobrescribe** el `.V1` si existe (sin comprobación previa).

**5. `main()`**
- `argv` esperado: `entrada` (posicional, obligatorio) y opcional `-o/--salida`.
- `print(f"[OK] {out}")` y `return 0`.
- No captura excepciones: un `.EVT` inexistente produce traceback y salida del intérprete con código 1.

---

## 6. Interfaz de línea de comandos

Salida de `--help` **reconstruida del parser** (no capturada; no se ejecutó Python en esta sesión):

```text
usage: kw2v1.py [-h] [-o SALIDA] entrada

Equivalente Python de KW2V1.EXE: convierte archivos .EVT al formato VOL1 (.V1).

positional arguments:
  entrada               Archivo .EVT de entrada

options:
  -h, --help            show this help message and exit
  -o SALIDA, --salida SALIDA
                        Directorio de salida opcional
```

| Aspecto | Comportamiento |
| :--- | :--- |
| Posicionales | `entrada` (obligatorio). |
| Banderas | `-o` / `--salida` (directorio, no archivo). |
| `stdout` éxito | `[OK] <ruta absoluta del .V1>` |
| Código 0 | Conversión completada. |
| Código 1 | Producido por el intérprete ante excepción no capturada (`FileNotFoundError`, `ValueError`, `UnicodeEncodeError`, `OSError`). |
| Código 2 | Error de argparse (falta `entrada`, opción desconocida). |
| Archivo inexistente | `leer_evt` lanza `FileNotFoundError("No se encontró el archivo EVT: ...")`; **no hay mensaje de cortesía ni `return 1`**: traceback en stderr, sin `.V1`. |
| Ruta que es directorio | Mismo camino: `FileNotFoundError`. |
| `.EVT` truncado | `ValueError("Archivo EVT truncado en cabecera TAG: ...")` del motor. |

Invocación: al importar `kinemetrics_evt` de forma absoluta, funciona `python <ruta>\kw2v1.py` (el directorio del script entra en `sys.path`) o `python -m kw2v1` desde `src`. **No** funciona `python -m acel_rsa.src.kw2v1` desde la raíz del repositorio (`ModuleNotFoundError`).

---

## 7. Ejemplos de uso

```powershell
# Situarse en el directorio de los módulos (recomendado)
cd C:\Proyectos\rsa_sismologia\acel_rsa\src

# Conversion simple: el .V1 queda junto al .EVT
python kw2v1.py "D:\EVT\20230101_034512.EVT"

# Salida a un directorio distinto (se crea si no existe)
python kw2v1.py "D:\EVT\20230101_034512.EVT" -o "D:\SALIDAS\V1"

# Verificacion rapida del tamano de cabecera (sin ejecutar el conversor)
Get-Content "D:\SALIDAS\V1\20230101_034512.V1" -TotalCount 20
```

---

## 8. Riesgos, limitaciones y deuda técnica

1. **Codificación ASCII estricta**: cualquier carácter no ASCII en `comentario`, `station_id`, `site_id`, `chan_id` o en la **ruta** del `.EVT` provoca `UnicodeEncodeError` y aborta la conversión sin `.V1`. Ruta típica de fallo: perfiles de usuario o carpetas con tildes/eñes.
2. **Desbordamiento de columnas**: `ICOR` usa `%5d`; valores > 99999 (p. ej. `NO. OF POINTS` con `npts` grande) ensanchan el campo y **desalinean el bloque**, sin el `*****` que emitiría Fortran. Riesgo real: 200 sps y > 500 s de registro.
3. **Minutos = 60**: `lat_min = int(round(...*60))` no normaliza el acarreo; una latitud `2.99999` produce `2° 60'` en lugar de `3° 00'`.
4. **`ICOR[3]`, `RCOR[3,6,7,9..49]` quedan en cero** y su significado no está documentado en el código: no se puede afirmar equivalencia con `VOL1FMT.TXT` sin contrastar la especificación.
5. **Convención de exponente**: mantisa `1.x` minúscula vs `0.x` mayúscula de Fortran (ver §4.3). Equivalencia byte a byte **no verificada**.
6. **`/&` y separación entre canales**: el código no inserta línea en blanco entre el `/&` de un canal y el inicio del siguiente; si el formato VOL1 exige una, es un defecto latente no detectable sin la especificación.
7. **`motor` no expuesto**: `exportar_kw2v1` acepta `motor="obspy"` pero `main()` nunca lo ofrece; el `main` de `kwsum.py` tampoco. Deuda de interfaz.
8. **Sobrescritura silenciosa** del `.V1` y ausencia de `try/except` en `main()`: frente a lotes, un solo archivo corrupto aborta el proceso con traceback.
9. **Coste de memoria**: se materializa el archivo completo como lista de cadenas antes de escribir; para series largas (cientos de miles de muestras) el pico es varias veces el tamaño final.
10. **Fecha de generación**: la línea 1 incluye la ruta absoluta y la 3 la hora; dos ejecuciones del mismo `.EVT` no son reproducibles byte a byte si cambia la ruta.
11. **`main()` siempre retorna 0** en éxito y no informa recuento ni canales convertidos.

---

## 9. Checklist de verificación

- [ ] `python kw2v1.py --help` muestra los dos argumentos y termina con código 0.
- [ ] `.V1` generado: 13 líneas de cabecera + 7 de `ICOR` + 7 de `RCOR` + `ceil(npts/10)` de datos + línea vacía + `/&`.
- [ ] Archivo termina exactamente en `/&\n` (CRLF en disco bajo Windows).
- [ ] Cada línea de `ICOR` mide 80 columnas salvo la séptima (20); cada línea de `RCOR` mide 104 salvo la séptima (26).
- [ ] Un `.EVT` en ruta con acentos falla con `UnicodeEncodeError` (comportamiento conocido, no corregido).
- [ ] `.EVT` inexistente: traceback + código 1, **sin** `.V1` creado.
- [ ] `-o` sobre un directorio inexistente: se crea y el `.V1` aparece dentro.
- [ ] Serie de salida en g/10: `max(|V1|) ≈ 10 × max(|g|)` del mismo canal en `kinemetrics_evt`.
- [ ] Contraste con `KW2V1.EXE` real sobre el mismo `.EVT` (pendiente; el `.EXE` no se ejecutó).
- [ ] Cobertura de definiciones: 5/5 verificada por grep (`_formatear_bloque_enteros`, `_formatear_bloque_reales`, `generar_texto_v1`, `exportar_kw2v1`, `main`).
