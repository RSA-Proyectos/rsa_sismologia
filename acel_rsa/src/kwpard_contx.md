---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kwpard.py
temas: [kinemetrics, par, fpr, parametros_altus, json, cabecera_binaria, k2, etna, mt_whitney, kwpard]
generado: 2026-12-05
---

# `kwpard.py` — Contexto Técnico

> Replica `KWPARD.EXE`: decodifica la cabecera de parámetros binaria de un `.PAR` (o la sección de parámetros de un `.EVT`) y la presenta como texto legible `.FPR`, con exportación JSON opcional.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kwpard.py`
**LOC**: 67 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `dataclasses.asdict`, `json`, `pathlib`, `typing`, `kinemetrics_evt` (módulo local)
**Tipo**: CLI con `main()` usable como `python kwpard.py <archivo.PAR|.EVT> [-H] [-o <directorio>] [--json]`

---

## 1. Propósito y alcance

Reimplementación de **`KWPARD.EXE`** (*Altus Print Formatted Parameters Utility*), según el docstring. Es la utilidad de **inspección de configuración**: traduce la estructura binaria `CHANNEL_RW_PARMS` / `MISC_RW` / `TIMING_RW` / `STREAM_RW` de un instrumento Altus a un listado legible.

Alcance real:

- Acepta `.PAR` (con o sin TAG) **y también un `.EVT`**, porque el lector `leer_par` interpreta los primeros 2040/2736 B como cabecera.
- **Por defecto** (`sin -H`, `sin -o`, `sin --json`) imprime el `.FPR` por `stdout` y **no escribe archivo**.
- `-H`, `-o` o `--json` (cualquiera de los tres) activan el guardado en disco `<stem>.FPR`; `--json` añade además `<stem>_par.json`.
- **No** edita parámetros ni reescribe el `.PAR` (esa capacidad existe en el motor como `escribir_par`, pero no se expone aquí).
- No procesa carpetas ni lotes.

---

## 2. Flujo

```mermaid
flowchart TD
    A["main()"] --> B["argparse: entrada, -H, -o, --json"]
    B --> C{"¿-H o -o o --json?"}
    C -- "no" --> D["leer_par(ruta) — kinemetrics_evt"]
    D --> E["formatear_par_fpr(par)"]
    E --> F["print(texto) — solo consola"]
    F --> G["return 0"]
    C -- "sí" --> H["exportar_kwpard(ruta, directorio_salida, exportar_json)"]
    H --> I["leer_par(ruta)"]
    I --> J{"¿entrada válida?"}
    J -- "no" --> X["FileNotFoundError / ValueError<br/>traceback · exit 1"]
    J -- "sí" --> K["dir_out = -o o parent de la entrada<br/>mkdir(parents=True, exist_ok=True)"]
    K --> L["write_text(stem.FPR, encoding='latin-1')"]
    L --> M{"¿exportar_json?"}
    M -- "no" --> N["return ruta .FPR"]
    M -- "sí" --> O["asdict(par)<br/>pop cabecera_cruda<br/>ruta_archivo a str<br/>pop cuentas_crudas por canal"]
    O --> P["write_text(stem_par.json, utf-8, indent=2, ensure_ascii=False)"]
    P --> N
    N --> Q["main: print('[OK] ' + ruta .FPR)"]
    Q --> G
```

---

## 3. Dependencias

| Módulo / paquete | Uso concreto | Nota |
| :--- | :--- | :--- |
| `argparse` | Parser de `main()` | Posicional + `-H`, `-o`, `--json`. |
| `dataclasses.asdict` | Serialización del dataclass a `dict` para JSON | Copia profunda; recorre también las series temporales antes de eliminarlas. |
| `json` | `json.dumps` del resumen | `indent=2`, `ensure_ascii=False`. |
| `pathlib.Path` | Rutas, `mkdir`, `write_text` | — |
| `typing.Optional` | Anotaciones | — |
| `kinemetrics_evt` | `formatear_par_fpr`, `leer_par` | Import **absoluto**; ambos son API pública del motor. |

---

## 4. Contratos de datos

### 4.1 Entrada

`leer_par(ruta)` (firma en el motor: `leer_par(ruta_o_bytes: str | Path | bytes) -> ParametrosAltusPAR`) acepta:

- `.PAR` **con TAG** de 16 B (`TAG_STRUCT`): `byteOrder` 1 → big-endian, 0 → little-endian; `head_len` del TAG debe ser 2040 o 2736, si no `ValueError`.
- `.PAR` **sin TAG** (empieza por `KMI`): longitud de cabecera inferida de `raw[6:8]` (`2032` → 12 canales / 2040 B; `2728` → 18 canales / 2736 B), con detección de endianness.
- `.EVT` completo: como empieza por TAG (`'K'` + byte de orden), se toma `raw[16:16+head_len]` como cabecera de parámetros.
- Mínimo exigido: **2040 B**; menos → `ValueError`.
- Canales: 12 (`es_18ch=False`) o 18 (`es_18ch=True`); se instancian **siempre todos los slots**, no solo los seleccionados.

### 4.2 Salida `.FPR`

| Propiedad | Valor observado en el código |
| :--- | :--- |
| Nombre | `<stem>.FPR` (mayúsculas) en `-o` o junto a la entrada. |
| Codificación | `encoding="latin-1"`. |
| Terminadores | Texto con `"\n"`; en disco Windows → CRLF. |
| Contenido | Generado íntegramente por `formatear_par_fpr(par)` del motor; este módulo no altera ni una línea. |

Estructura (según `formatear_par_fpr`):

1. `KWPARD: <ruta o "<buffer .PAR>">   <MM/DD/YYYY HH:MM>`
2. `Altus Header, Version. <ver>,  S/N <n>`
3. `<instrumento>  Stn: <sid>  Site: <site>`
4. ` <n> channel(s) selected:  <nums>`
5. `Comment: <comentario>`
6. `UserCodes:  <a> <b> <c> <d>`
7. *(vacía)*
8. `Minimum alarm voltage: <v:.1f>V`
9. `Block File Transfer Buffer: Fixed 256 bytes | Dynamic 256 - 2048 bytes`
10. `External Trigger: ON|OFF`
11. *(vacía)*
12. `Samples per second:  <sps>`
13. `   Auto FT after event | No Auto FT after event`
14. `   DSP Filter: Causal | Regular (Non-causal)`
15. `Pre-event:  <n> seconds.`
16. `Minimum runtime:  <n> seconds.`
17. `Post event:  <n> seconds.`
18. `Array Propagation Window:  <n> seconds.`
19. `Votes to Trigger: <n>,  Votes to Detrigger: <n>`
20. *(vacía)*
21. `Instrument latitude:  <:.6f> Degrees North`
22. `Instrument longitude: <:.6f> Degrees East`
23. `Instrument elevation: <n> Meters relative sea level`
24. `GPS Turn-On Interval: <n> min,  Max Turn-On: <n> min,  LocalOffset: <n>`
25. *(vacía)*
26. …bloques de canal de **3 en 3**… (14 líneas de contenido + 1 línea vacía por bloque)

Bloque de canal (etiqueta + 3 columnas de ancho fijo):

| Línea | Ancho por columna |
| :--- | :--- |
| `Ch` + nº de canal | `20d` |
| `Chan ID` | `>16s` + 4 espacios |
| `Sensor` | `>16s` + 4 espacios |
| `Gain` | `16d` + 4 espacios |
| `Fullscale` | `15.2f` + `V` |
| `Sensitivity` | `13.4f` + `V/g` |
| `Damping` | `16.4f` |
| `NatFreq` | `14.2f` + `Hz` |
| `Trigger Type` | `>16s` (`STA/LTA` o `Threshold`) |
| `IIR Filter` | `>16s` (texto de `FILTROS_IIR_TRIGGER`) |
| `Trig Thresh` / `Detrig Thresh` (dos líneas) | `15.3f` + `%` (fracción × 100) |
| `STA / LTA (s)` | `sta:7.1f` + `/` + `lta:<7.0f` |
| `STA/LTA Ratio` | `16.1f` |

Canales mostrados: `par.canales_seleccionados` o, si está vacío, los **3 primeros** slots (`sorted(par.canales)[:3]`).

### 4.3 Salida JSON (opcional)

| Propiedad | Valor |
| :--- | :--- |
| Nombre | `<stem>_par.json` (sufijo `_par`, minúsculas). |
| Codificación | `utf-8`, `ensure_ascii=False`, `indent=2`. |
| Contenido | `dataclasses.asdict(ParametrosAltusPAR)` con tres transformaciones: se elimina `cabecera_cruda` (bytes no serializables), `ruta_archivo` pasa a `str` (o `null`), y se elimina `cuentas_crudas` de cada canal. |
| Claves de canal | `asdict` convierte el `Dict[int, InfoCanalEVT]` en objeto con claves **string** (`"1"`, `"2"`, …), no enteros. |
| Serializabilidad | El resto de campos son `int`, `float`, `str`, `bool`, `list` y tuplas de enteros → serializables. |

### 4.4 Trazabilidad con `KWPARD.EXE`

El docstring declara equivalencia con `KWPARD.EXE` para instrumentos Altus (K2, Etna, Mt. Whitney, Makalu, QDR, ROCK). La estructura del `.FPR` está delegada en el motor; **la igualdad byte a byte con el `.EXE` no está verificada** en esta sesión (§8).

---

## 5. API

### 5.1 Resumen

| # | Función | Firma literal | Retorno | Excepciones / efectos |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `exportar_kwpard` | `def exportar_kwpard(ruta_par_o_evt: str \| Path, directorio_salida: Optional[str \| Path] = None, exportar_json: bool = False) -> Path` | `Path` del **`.FPR`** (no del JSON) | `FileNotFoundError`, `ValueError`, `OSError`, `UnicodeEncodeError`, `TypeError` de `json.dumps` si apareciera un tipo no serializable. Escribe 1 o 2 archivos y crea directorios. |
| 2 | `main` | `def main() -> int` | `0` | `SystemExit(2)` de argparse; excepciones de `leer_par`/`exportar_kwpard` no capturadas. Imprime en stdout. |

### 5.2 Detalle

**1. `exportar_kwpard(ruta_par_o_evt, directorio_salida=None, exportar_json=False)`**
- `ruta_par_o_evt`: `.PAR` o `.EVT`; se convierte a `Path` **sin validar existencia** (la valida `leer_par`).
- `directorio_salida=None` → `ruta.parent`; en ambos casos `mkdir(parents=True, exist_ok=True)`.
- Escribe siempre `<stem>.FPR` con `formatear_par_fpr(par)` en `latin-1` (sobrescritura silenciosa).
- Si `exportar_json`: `datos = asdict(par)` (copia profunda de todo el dataclass, incluidas las series), `datos.pop("cabecera_cruda", None)`, `datos["ruta_archivo"] = str(par.ruta_archivo) if par.ruta_archivo else None`, y `for ch in datos.get("canales", {}).values(): ch.pop("cuentas_crudas", None)`.
- `json.dumps(datos, indent=2, ensure_ascii=False)` → `<stem>_par.json` en `utf-8`.
- **Retorna solo el `.FPR`**: el llamador no recibe la ruta del JSON.
- Efectos secundarios: 1 o 2 escrituras, creación de directorios.

**2. `main()`**
- `argv`: `entrada` (posicional), `-H/--guardar`, `-o/--salida` (directorio), `--json`.
- Condición de guardado: `if args.guardar or args.salida or args.json:` — cualquiera de los tres.
- Modo consola: `leer_par(ruta)` + `print(formatear_par_fpr(par))` (el texto no termina en `\n`, `print` lo añade).
- Modo guardado: `print(f"[OK] {out}")` con la ruta del `.FPR` únicamente.
- `--json` **sin** `-H`/`-o` también escribe el `.FPR` (no existe modo "solo JSON").

---

## 6. Interfaz de línea de comandos

Salida de `--help` **reconstruida del parser** (no capturada en esta sesión):

```text
usage: kwpard.py [-h] [-H] [-o SALIDA] [--json] entrada

Equivalente Python de KWPARD.EXE: decodifica archivos binarios .PAR/.EVT a .FPR.

positional arguments:
  entrada               Archivo .PAR o .EVT de entrada

options:
  -h, --help            show this help message and exit
  -H, --guardar         Escribir archivo .FPR en disco
  -o SALIDA, --salida SALIDA
                        Directorio de salida opcional
  --json                Exportar también resumen en JSON
```

| Aspecto | Comportamiento |
| :--- | :--- |
| Posicionales | `entrada`: `.PAR` o `.EVT`. |
| `-H` | `store_true`; mayúscula (no colisiona con `-h`). Activa el guardado. |
| `-o` | Directorio; **implica guardar** aunque no se pase `-H`. |
| `--json` | Activa guardado y añade `<stem>_par.json`; **no** existe salida JSON por `stdout`. |
| `stdout` consola | El `.FPR` completo. |
| `stdout` guardado | `[OK] <ruta del .FPR>`. |
| Código 0 | Lectura y, si aplica, escritura correctas. |
| Código 1 | Excepción no capturada (archivo inexistente, `.PAR` < 2040 B, cabecera inválida, fallo de escritura). |
| Código 2 | Error de argparse. |
| Archivo inexistente | `leer_par` lanza `FileNotFoundError("No se encontró el archivo PAR/EVT: ...")`: traceback, sin `.FPR` ni JSON. |
| Archivo < 2040 B | `ValueError("Archivo PAR demasiado pequeño (N bytes; mínimo 2040).")`. |
| `.EVT`/`.PAR` con TAG de longitud distinta de 2040/2736 | `ValueError("Longitud de cabecera PAR inválida en TAG: N")`. |

---

## 7. Ejemplos de uso

```powershell
cd C:\Proyectos\rsa_sismologia\acel_rsa\src

# Visor: imprime los parametros en consola, no escribe nada
python kwpard.py "D:\PAR\ETNA_1234.PAR"

# Guardar el .FPR junto al archivo de entrada
python kwpard.py "D:\PAR\ETNA_1234.PAR" -H

# Guardar .FPR + JSON en otro directorio
python kwpard.py "D:\PAR\ETNA_1234.PAR" -o "D:\SALIDAS\PAR" --json

# Extraer la configuracion de disparo desde la cabecera de un .EVT
python kwpard.py "D:\EVT\20230101_034512.EVT" --json
Get-Content "D:\EVT\20230101_034512_par.json" | Select-String "trigger_threshold|sta_seg|fullscale_v"

# Revisar canales seleccionados de varios .PAR
Get-ChildItem "D:\PAR\*.PAR" | ForEach-Object { python kwpard.py $_.FullName } | Select-String "channel\(s\) selected"
```

---

## 8. Riesgos, limitaciones y deuda técnica

1. **`exportar_kwpard` no devuelve la ruta del JSON**: quien necesite el `.json` debe reconstruirla (`<stem>_par.json`) o listar el directorio. Retorno incompleto para uso programático.
2. **`--json` siempre escribe también el `.FPR`**: no hay modo "solo JSON"; y `-o` sin `-H` guarda, comportamiento contraintuitivo respecto a la ayuda.
3. **`asdict` sobre un dataclass con `np.ndarray`**: copia profunda de `cuentas_crudas` de todos los canales antes de eliminarlas. Con `leer_par` las series están vacías (coste nulo en la práctica), pero si el motor cambiara a poblarlas el consumo se dispararía y la copia sería inútil.
4. **`canales` con claves int → str en JSON**: `{"1": {...}}`. Un consumidor que espere claves enteras falla; no está documentado en el propio módulo.
5. **Dependencia total del motor**: el formato `.FPR` vive en `kinemetrics_evt.formatear_par_fpr`. Un cambio allí altera este módulo sin tocar su código (bajo acoplamiento de forma, alto de comportamiento).
6. **Sin validación previa de extensión**: un `.txt` de más de 2040 B se intenta interpretar como cabecera y puede producir un `.FPR` con valores basura en lugar de un error explícito.
7. **Sobrescritura silenciosa** de `.FPR` y `.json`.
8. **`-H` como bandera de guardado** es herencia de la CLI original y choca con la convención `-h`; es correcta en argparse (case-sensitive) pero frágil en documentación y scripts.
9. **Sin `try/except`** en `main()`: un `.PAR` corrupto en un `ForEach-Object` aborta el lote.
10. **Codificación**: `.FPR` en `latin-1` (identificadores fuera de Latin-1 fallan); JSON en `utf-8` con `ensure_ascii=False` (correcto, pero distinto del `.FPR`).
11. **No se imprimen** `es_18ch`, `endian`, `con_tag`, `channel_bitmap`, `codigo_instrumento` ni `sensor_serial`, aunque el dataclass los expone. Cobertura del `.FPR` parcial respecto a los datos leídos.
12. **Sin edición**: `escribir_par` del motor no se usa; la utilidad es solo de lectura, aunque el nombre "parámetros" sugiera edición.
13. **Equivalencia con `KWPARD.EXE` no verificada** (el binario no se ejecutó).

---

## 9. Checklist de verificación

- [ ] `python kwpard.py --help` lista `-H`, `-o`, `--json` y termina con código 0.
- [ ] Sin banderas: `stdout` contiene el `.FPR` y **no** se crea ningún archivo.
- [ ] `-H`: se crea `<stem>.FPR` junto a la entrada y `stdout` muestra `[OK] ...`.
- [ ] `-o` sin `-H`: el `.FPR` aparece en el directorio indicado (creado si no existe).
- [ ] `--json`: se crean `.FPR` y `<stem>_par.json`; el JSON no contiene `cabecera_cruda` ni `cuentas_crudas`, y `ruta_archivo` es una cadena.
- [ ] `.PAR` de 12 canales: 4 bloques de canal de 3 en 3 (12 canales) si están todos seleccionados.
- [ ] `.PAR` de 18 canales: 6 bloques; `sps`, `pre_evento_seg` y `post_evento_seg` coherentes con el instrumento.
- [ ] `.EVT` como entrada: cabecera interpretada sin error y `S/N` igual al del `.EVT`.
- [ ] Archivo inexistente: traceback y código 1, sin `.FPR`.
- [ ] Archivo de 100 B: `ValueError` con el mensaje "demasiado pequeño".
- [ ] Contraste del `.FPR` con `KWPARD.EXE` real (pendiente; el `.EXE` no se ejecutó).
- [ ] Cobertura de definiciones: 2/2 verificada por grep (`exportar_kwpard`, `main`).
