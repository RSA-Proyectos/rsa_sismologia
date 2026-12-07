---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kwsum.py
temas: [kinemetrics, evt, sum, resumen_formateado, picos_max_min, pga_gales, lote_directorio, altus, kwsum]
generado: 2026-12-05
---

# `kwsum.py` — Contexto Técnico

> Genera el resumen formateado `.SUM` de uno o varios `.EVT` replicando `KWSUM.EXE`: tiempos de inicio/disparo, duración, frames, scans y picos Max/Min por canal en voltios y opcionalmente en gales.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kwsum.py`
**LOC**: 146 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `datetime`, `pathlib`, `typing`, `kinemetrics_evt` (módulo local)
**Tipo**: CLI con `main()` usable como `python kwsum.py <archivo.EVT|carpeta> [-S] [-o <dir>] [--gales]`

---

## 1. Propósito y alcance

Reimplementación de **`KWSUM.EXE`** (*Altus Print Formatted Summary Utility*), según el docstring del módulo. Es la utilidad de **consulta rápida de metadatos y picos** del ecosistema Kinemetrics: no convierte series ni escribe formatos de intercambio, solo presenta un resumen legible.

Alcance real:

- Acepta **un archivo `.EVT` o una carpeta**; en modo carpeta recorre `*.evt` y `*.EVT`, deduplica por ruta resuelta y ordena.
- **Sin `-S` ni `-o`**: imprime el resumen por `stdout` y no escribe nada (modo visor, por defecto).
- **Con `-S` o con `-o`**: escribe `<stem>.SUM` en `-o` o junto al `.EVT`. `-o` implica guardado.
- No consolida varios archivos en un único `.SUM`: escribe (o imprime) un resumen **por archivo**.
- Los picos se leen de la cabecera (campos `max_peak_*`/`min_peak_*` del `CHANNEL_RO_PARMS`), **no** se recalculan sobre la serie, salvo la PGA en gales que sí se calcula sobre los datos.

---

## 2. Flujo

```mermaid
flowchart TD
    A["main()"] --> B["argparse: entrada, -S, -o, --gales"]
    B --> C{"ruta.is_dir()"}
    C -- "sí" --> D["glob('*.evt') + glob('*.EVT')"]
    C -- "no" --> E["lista de un elemento"]
    D --> F["set de rutas .resolve() con is_file()"]
    E --> F
    F --> G{"¿lista vacía?"}
    G -- "sí" --> H["print('No se encontraron archivos .EVT en: ...')<br/>return 1"]
    G -- "no" --> I["por cada archivo"]
    I --> J["leer_evt(arch) — motor kw_re por defecto"]
    J --> K["generar_texto_sum(reg, incluir_gales)"]
    K --> L{"¿-S o -o?"}
    L -- "no" --> M["print(texto)"]
    L -- "sí" --> N["exportar_kwsum() — relee el .EVT"]
    N --> O["write_text({stem}.SUM, encoding='latin-1')<br/>print('[OK] ruta')"]
    M --> P{"¿más archivos?"}
    O --> P
    P -- "sí" --> I
    P -- "no" --> Q["return 0"]
```

---

## 3. Dependencias

| Módulo / paquete | Uso concreto | Nota |
| :--- | :--- | :--- |
| `argparse` | Parser de `main()` | Posicional + `-S`, `-o`, `--gales`. |
| `datetime.datetime` | Marca de tiempo `ahora` (`%m/%d/%Y %H:%M`) | Hora local de la máquina; hace la salida no determinista. |
| `pathlib.Path` | `is_dir`, `glob`, `resolve`, `is_file`, `mkdir`, `write_text` | — |
| `typing.List`, `typing.Optional` | Anotaciones | — |
| `kinemetrics_evt` | `GRAVEDAD_CUENCA_GAL`, `RegistroEVT`, `_formatear_fecha_kw`, `leer_evt` | Importa una función **privada** del motor (`_formatear_fecha_kw`). |

`GRAVEDAD_CUENCA_GAL = 978.2158014` (cm/s²) es el valor por defecto de `gravedad_gal`, según `GRAVEDAD EN CUENCA.txt` documentado en el motor.

---

## 4. Contratos de datos

### 4.1 Entrada

- `.EVT` (o carpeta con `.EVT`) leído con `leer_evt(arch)` → **motor por defecto `kw_re`**, sin opción `motor` en la CLI.
- Campos de `RegistroEVT` consumidos: `ruta_archivo`, `instrumento`, `numero_serie`, `station_id`, `site_id`, `tiempo_inicio`, `tiempo_disparo`, `duracion_seg`, `num_frames`, `num_muestras`, `nscans_hdr`, `max_canales`, `num_canales_grabados`, `canales_seleccionados`, `canales`, `es_srt`, `es_functional_test`, `es_trigger_data`, `bits_ad`, `frecuencia_muestreo`.
- De cada `InfoCanalEVT`: `numero_canal`, `max_peak_cuentas`, `max_peak_muestra`, `min_peak_cuentas`, `min_peak_muestra`, `factor_cuentas_a_voltios(bits_ad)`, y para `--gales` → `obtener_gales(bits_ad, gravedad_gal)`.
- `max_peak_muestra` / `min_peak_muestra` son **índices de muestra** (provienen de `CHANNEL_RO_PARMS` en el lector); el módulo los convierte a segundos dividiendo por `fs`.

### 4.2 Salida `.SUM`

| Propiedad | Valor observado en el código |
| :--- | :--- |
| Nombre | `<stem del .EVT>.SUM` (mayúsculas), en `-o` o junto al `.EVT`. |
| Codificación | `encoding="latin-1"`. |
| Terminadores | Construido con `"\n"`; en disco Windows queda CRLF. |
| Nº de columnas | Anchos fijos por formato: `Ch` + `{numero_canal:18d}` por canal; valores `{v:15.7f}V  `; instantes `{t:14.3f}    `; PGA `{v:13.4f}gal  `. |
| Agrupación | **Bloques de hasta 3 canales** (se repiten las cabeceras `Ch`, `MaxPeak`, `at seconds`, `MinPeak`, `at seconds` y, con `--gales`, `PGA (gal)`). |
| Fin | El último elemento de la lista es `""` → el texto termina en `"\n"`. |

Estructura literal de líneas:

1. `KWSUM:  <ruta>   <MM/DD/YYYY HH:MM>`
2. `Altus <instrumento>  Serial number: <serie>[   [SRT|FT, TRIG_DATA]]`
3. `Station ID: <sid>  Site: <site>`
4. *(vacía)*
5. `Start time:    <M/D/YYYY (doy) HH:MM:SS.mmm>`
6. `Trigger time:  <...>` (mismo formato, vía `_formatear_fecha_kw`)
7. `Duration:      <duracion:0.3f> seconds, <num_frames> frames, <n_scans> scans.`
8. ` <max_canales:2d> channel unit,`
9. ` <num_canales_grabados:2d> channel(s) selected:  <nums separados por espacio>`
10. *(vacía)*
11. …bloques de canal… (cada bloque cierra con línea vacía)

Reglas de las etiquetas de bandera: `SRT` **excluye** `FT` (`if/elif`); `TRIG_DATA` se añade aparte y solo entonces se emite `   [ ... ]`. `n_scans` usa `num_muestras` si es > 0 y cae a `nscans_hdr` en caso contrario.

### 4.3 Trazabilidad con `KWSUM.EXE`

El docstring declara equivalencia con la utilidad original. La estructura de líneas y los formatos `V`/`gal` están calcados del estilo de los reportes Kinemetrics (compárese con `generar_texto_hdr` del motor, que usa `16.7f`/`12.3f` frente al `15.7f`/`14.3f` de este módulo). **La igualdad byte a byte con la salida del `.EXE` no está verificada** (el binario no se ejecutó y la marca de tiempo `ahora` cambia en cada corrida).

---

## 5. API

### 5.1 Resumen

| # | Función | Firma literal | Retorno | Excepciones / efectos |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `generar_texto_sum` | `def generar_texto_sum(registro: RegistroEVT, incluir_gales: bool = False, gravedad_gal: float = GRAVEDAD_CUENCA_GAL) -> str` | Texto `.SUM` (termina en `\n`) | `ValueError` si `max()`/`min()` reciben arrays vacíos (mitigado por la guarda `size > 0`); `KeyError` si un canal seleccionado no existe. Sin E/S. |
| 2 | `exportar_kwsum` | `def exportar_kwsum(ruta_evt: str \| Path, directorio_salida: Optional[str \| Path] = None, incluir_gales: bool = False, motor: str = "kw_re") -> Path` | `Path` del `.SUM` | `FileNotFoundError`, `ValueError`, `OSError`, `UnicodeEncodeError`. Escribe en disco y crea directorios. **Relee el `.EVT`.** |
| 3 | `main` | `def main() -> int` | `0` éxito / `1` sin archivos | `SystemExit(2)` de argparse; excepciones del motor no capturadas. Imprime en stdout. |

### 5.2 Detalle

**1. `generar_texto_sum(registro, incluir_gales=False, gravedad_gal=GRAVEDAD_CUENCA_GAL)`**
- `registro`: `RegistroEVT` ya leído.
- `incluir_gales`: añade la línea `PGA (gal)` por bloque.
- `gravedad_gal`: gravedad usada para convertir g → gal (default Cuenca `978.2158014`). **No expuesta por CLI**.
- Calcula `ahora` (hora local), `ch_sel_txt` (números separados por espacio), `fs` con fallback `100.0` y `n_scans`.
- `chs_orden` **descarta silenciosamente** los números de `canales_seleccionados` ausentes de `registro.canales` (`if c in registro.canales`), por lo que un bitmap inconsistente acorta el reporte sin aviso.
- PGA en gales: `max(abs(gales.max()), abs(gales.min()))` por canal; `0.0` si la serie está vacía.
- No muta el registro; no escribe.

**2. `exportar_kwsum(ruta_evt, directorio_salida=None, incluir_gales=False, motor="kw_re")`**
- Vuelve a llamar a `leer_evt` (segundo parseo del mismo archivo si el llamador ya tenía el registro).
- `directorio_salida=None` → directorio del `.EVT`; `mkdir(parents=True, exist_ok=True)`; **sobrescribe** el `.SUM`.
- Escribe con `generar_texto_sum(reg, incluir_gales=incluir_gales)` — **no** propaga `gravedad_gal` (siempre Cuenca).

**3. `main()`**
- Reconstruye la lista de archivos: `sorted(ruta.glob("*.evt")) + sorted(ruta.glob("*.EVT")) if ruta.is_dir() else [ruta]` (la expresión condicional envuelve la suma completa por precedencia).
- Deduplica con `{a.resolve() for a in archivos if a.is_file()}` y ordena.
- Si la lista queda vacía → mensaje y `return 1`.
- En el bucle calcula `texto` **siempre** y, si `-S`/`-o`, lo descarta y llama a `exportar_kwsum` (parseo y formateo duplicados).

---

## 6. Interfaz de línea de comandos

Salida de `--help` **reconstruida del parser** (no capturada en esta sesión):

```text
usage: kwsum.py [-h] [-S] [-o SALIDA] [--gales] entrada

Equivalente Python de KWSUM.EXE: genera resumen formateado (.SUM) de archivos .EVT.

positional arguments:
  entrada               Archivo .EVT o carpeta con archivos .EVT

options:
  -h, --help            show this help message and exit
  -S, --guardar         Guardar archivo .SUM en disco
  -o SALIDA, --salida SALIDA
                        Directorio de salida opcional
  --gales               Incluir PGA en gales (cm/s^2)
```

| Aspecto | Comportamiento |
| :--- | :--- |
| Posicionales | `entrada`: archivo **o** carpeta. |
| `-S`, `--guardar` | `store_true`; escribe `.SUM`. |
| `-o`, `--salida` | Directorio; **implica guardar** aunque no se pase `-S`. |
| `--gales` | Añade la línea `PGA (gal)`; no cambia el resto del reporte. |
| `stdout` visor | El texto completo del `.SUM`, seguido de un salto extra de `print` (el texto ya termina en `\n`). |
| `stdout` guardado | `[OK] <ruta del .SUM>` por archivo. |
| Código 0 | Todos los archivos procesados. |
| Código 1 | `archivos_unicos` vacío (carpeta sin `.EVT`, ruta inexistente o ruta que no es archivo). |
| Código 2 | Error de argparse. |
| Archivo inexistente | `ruta.is_dir()` es `False` → lista `[ruta]` → filtrada por `is_file()` → vacía → imprime `No se encontraron archivos .EVT en: <ruta>` y retorna 1 (**no** lanza `FileNotFoundError`). |
| Carpeta válida con archivos corruptos | `leer_evt` lanza `ValueError`/`struct.error` **sin capturar**: el lote se interrumpe a mitad y el código de salida es 1 por traceback. |
| `.EVT` sin canales | Genera un resumen con la cabecera y devuelve 0 (sin bloques de canal). |

---

## 7. Ejemplos de uso

```powershell
cd C:\Proyectos\rsa_sismologia\acel_rsa\src

# Visor: imprime el resumen en consola, no escribe nada
python kwsum.py "D:\EVT\20230101_034512.EVT"

# Guardar el .SUM junto al .EVT
python kwsum.py "D:\EVT\20230101_034512.EVT" -S

# Lote de una carpeta a otro directorio, con PGA en gales
python kwsum.py "D:\EVT\2023_01" -o "D:\SALIDAS\SUM" --gales

# Revisar los picos de todos los .SUM generados
Select-String -Path "D:\SALIDAS\SUM\*.SUM" -Pattern "MaxPeak|PGA" | Select-Object -First 20
```

---

## 8. Riesgos, limitaciones y deuda técnica

1. **Doble parseo**: con `-S`/`-o` el `.EVT` se lee dos veces (una en `main`, otra en `exportar_kwsum`) y el texto calculado en `main` se descarta. Coste O(2N) en archivos grandes.
2. **`--gales` solo por CLI no controla la gravedad**: `main` nunca pasa `gravedad_gal`; siempre se usa la de Cuenca. Para otra estación no hay forma de cambiarla sin editar código.
3. **Picos de cabecera, no recalculados**: si el `.EVT` fue truncado, `MaxPeak`/`MinPeak` pueden referirse a muestras ausentes de la serie leída; el módulo no lo detecta ni avisa.
4. **Anchos fijos y desbordes**: `{v:15.7f}` desborda con |V| ≥ 10⁸ y `{numero_canal:18d}` desborda con números de canal de 19+ dígitos (imposible en la práctica); el ancho de línea se mantiene constante porque los bloques son siempre de 3 canales como máximo.
5. **`-o` sin `-S` guarda**: comportamiento intencional pero contraintuitivo; documentado en la ayuda de forma parcial (`-S` dice "guardar", `-o` no lo dice).
6. **Un archivo corrupto aborta el lote** (sin `try/except` por archivo) y deja los `.SUM` previos ya escritos.
7. **Salida no reproducible**: `ahora` (hora local) entra en la primera línea; dos corridas difieren.
8. **Codificación `latin-1`**: rutas o `site_id` con caracteres fuera de Latin-1 (p. ej. alfabeto cirílico, emoji) provocan `UnicodeEncodeError`; en cambio `print` a consola puede fallar con `UnicodeEncodeError` según la página de códigos de Windows.
9. **Acoplamiento a función privada**: importa `_formatear_fecha_kw` de `kinemetrics_evt`; un refactor del motor rompe este módulo sin aviso de API pública.
10. **Canales ausentes silenciados** (`if c in registro.canales`) y **sin aviso** de discrepancias entre `canales_seleccionados` y `num_canales_grabados`.
11. **`main()` no informa recuento total** al final del lote (solo `[OK]` por archivo).

---

## 9. Checklist de verificación

- [ ] `python kwsum.py --help` lista `entrada`, `-S`, `-o`, `--gales` y termina con código 0.
- [ ] Sin banderas: `stdout` contiene el reporte y **no** aparece ningún `.SUM` en disco.
- [ ] Con `-o` (sin `-S`): el `.SUM` se escribe en el directorio indicado.
- [ ] Reporte: 10 líneas de cabecera, bloques de 3 canales, línea final vacía.
- [ ] `--gales` añade exactamente una línea `PGA (gal):` por bloque y no altera `MaxPeak`/`MinPeak`.
- [ ] `-o` sobre carpeta inexistente: se crea y contiene un `.SUM` por `.EVT`.
- [ ] Ruta inexistente: mensaje `No se encontraron archivos .EVT en: ...` y código 1.
- [ ] `.EVT` con `es_srt=True` no muestra `FT` (verifica el `elif`).
- [ ] Contraste de `MaxPeak` frente a `KWSUM.EXE` real (pendiente; el `.EXE` no se ejecutó).
- [ ] Cobertura de definiciones: 3/3 verificada por grep (`generar_texto_sum`, `exportar_kwsum`, `main`).
