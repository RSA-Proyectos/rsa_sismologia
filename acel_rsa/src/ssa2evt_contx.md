---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/ssa2evt.py
temas: [kinemetrics, ssa, ssa1, ssa2, evt, altus, mseed, steim1, lote, cli, converSStoevt]
generado: 2026-12-05
---

# `ssa2evt.py` — Contexto Técnico

> Reemplazo Windows 11 de `ConverSSAtoEVT` (Win16): convierte uno o varios `.SSA` (SSA-1/SSA-2, 12 bits) a `.EVT` Altus de 16 bits y, opcionalmente, a MiniSEED y `.HDR`.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\ssa2evt.py`
**LOC**: 49 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib` (stdlib) + `kinemetrics_ssa` (local: `exportar_ssa_a_evt`, `exportar_ssa_a_mseed`, `generar_texto_ssa_hdr`, `leer_ssa`)
**Tipo**: CLI con `main()`

---

## 1. Propósito y alcance

Sustituir la herramienta Win16 `ConverSSAtoEVT`, que ya no corre en Windows 11, por un CLI Python que acepte **un archivo o una carpeta completa** de `.SSA` y produzca `.EVT` Altus. Además ofrece dos salidas opcionales no presentes en el original: MiniSEED (`reclen=512`, `STEIM1`) y un resumen `.HDR`.

Lógica propia del archivo (el resto está en `kinemetrics_ssa`):

* Descubrimiento de archivos: glob `*.ssa` + `*.SSA` si la entrada es directorio, o la ruta tal cual si es archivo.
* Deduplicación por `Path.resolve()` y ordenamiento determinista.
* Creación del directorio de salida y bucle **sin aislamiento de errores** por archivo.
* Impresión de una línea `[OK] EVT|MiniSEED|HDR: <ruta>` por artefacto.
* Código de salida `1` cuando no se encuentra ningún `.SSA`.

No hay paralelismo, ni recursión en subcarpetas, ni reanudación, ni `--force`.

---

## 2. Flujo

```mermaid
flowchart TD
    A["sys.argv"] --> B["argparse: entrada, -o/--salida, --estacion, --mseed, --hdr"]
    B --> C["parse_args estricto"]
    C --> D["ruta = Path(entrada)"]
    D --> E{"ruta.is_dir"}
    E -->|si| F["glob *.ssa + glob *.SSA, ambos sorted"]
    E -->|no| G["lista con la ruta unica"]
    F --> H["set de resolve para archivos is_file, sorted"]
    G --> H
    H --> I{"lista vacia"}
    I -->|si| J["print No se encontraron archivos .SSA en: ruta"]
    J --> K["return 1"]
    I -->|no| L["por archivo: dir_out y mkdir parents"]
    L --> M["exportar_ssa_a_evt a stem.EVT con station_id"]
    M --> N["print OK EVT"]
    N --> O{"mseed"}
    O -->|si| P["exportar_ssa_a_mseed a stem.mseed"]
    P --> Q["print OK MiniSEED"]
    O -->|no| R{"hdr"}
    Q --> R
    R -->|si| S["leer_ssa otra vez y escribir generar_texto_ssa_hdr en latin-1"]
    S --> T["print OK HDR"]
    R -->|no| U["siguiente archivo"]
    T --> U
    U --> V["return 0"]
```

Secuencia exacta (líneas 15–45):

1. Parser con `description` (`Convierte archivos Kinemetrics .SSA (SSA-1/SSA-2) a Altus .EVT y/o MiniSEED (reclen=512, STEIM1).`).
2. `add_argument("entrada")`, `-o/--salida`, `--estacion`, `--mseed`, `--hdr`.
3. `args = parser.parse_args()` (estricto, sin `argv` inyectable).
4. `archivos = sorted(ruta.glob("*.ssa")) + sorted(ruta.glob("*.SSA")) if ruta.is_dir() else [ruta]`.
5. `archivos_unicos = sorted({a.resolve() for a in archivos if a.is_file()})`.
6. Si está vacío → `print(f"No se encontraron archivos .SSA en: {ruta}")` y `return 1`.
7. Bucle: `dir_out = Path(args.salida) if args.salida else arch.parent`; `dir_out.mkdir(parents=True, exist_ok=True)`.
8. `out_evt = exportar_ssa_a_evt(arch, dir_out / f"{arch.stem}.EVT", station_id=args.estacion)` → `print(f"[OK] EVT: {out_evt}")`.
9. Si `--mseed`: `out_ms = exportar_ssa_a_mseed(arch, dir_out / f"{arch.stem}.mseed", estacion=args.estacion)` → `print(f"[OK] MiniSEED: {out_ms}")`.
10. Si `--hdr`: `out_hdr = dir_out / f"{arch.stem}.HDR"`; `out_hdr.write_text(generar_texto_ssa_hdr(leer_ssa(arch)), encoding="latin-1")` → `print(f"[OK] HDR: {out_hdr}")`.
11. `return 0`; bloque final con `raise SystemExit(main())`.

Detalle de precedencia en la línea 27: la expresión se evalúa como `(sorted(glob *.ssa) + sorted(glob *.SSA)) if ruta.is_dir() else [ruta]`; los `glob` **no** se ejecutan cuando la entrada es un archivo.

---

## 3. Dependencias

| Dependencia | Tipo | Uso concreto |
|---|---|---|
| `argparse` | stdlib | Parseo de `sys.argv`. |
| `pathlib.Path` | stdlib | `Path(args.entrada)` y `Path(args.salida)`, `glob`, `resolve`, `is_dir`, `is_file`, `mkdir`, `write_text`. |
| `kinemetrics_ssa.exportar_ssa_a_evt` | local (`kinemetrics_ssa.py:357`) | `.SSA` → `.EVT` Altus 16 bits. |
| `kinemetrics_ssa.exportar_ssa_a_mseed` | local (`kinemetrics_ssa.py:413`) | `.SSA` → MiniSEED; **importa `obspy` de forma diferida** dentro de la función. |
| `kinemetrics_ssa.generar_texto_ssa_hdr` | local (`kinemetrics_ssa.py:292`) | Texto del `.HDR`. |
| `kinemetrics_ssa.leer_ssa` | local (`kinemetrics_ssa.py:142`) | Relectura del `.SSA` para el `.HDR`. |

Transitivas: `numpy`; `kinemetrics_evt.escribir_evt_desde_series` (usada por `exportar_ssa_a_evt`); `obspy` **solo** si se pasa `--mseed`.

---

## 4. Contratos de datos

### Entrada

* Un archivo `.SSA` o un directorio que lo contenga (sin recursión). Se aceptan ambas capitalizaciones de extensión; en Windows el sistema de archivos es case-insensitive, por lo que ambos `glob` devuelven el mismo conjunto y la deduplicación por `resolve()` es la que evita procesar dos veces.
* Formato: SSA-1/SSA-2, cabecera `struct hdrs` de 256 B little-endian, 1–4 canales, 12 bits offset-binary (`0x800`).
* Si la ruta no existe y no es directorio: se trata como archivo único y `leer_ssa` lanza `FileNotFoundError`.

### Salida — artefactos por archivo

| Artefacto | Nombre | Generado por | Contrato |
|---|---|---|---|
| `.EVT` | `<dir_out>/<stem>.EVT` | `exportar_ssa_a_evt` → `escribir_evt_desde_series` | Altus **12 canales**, **big-endian**, versión `1.30`, **16 bits** (`bits_ad=16`, `bytes_muestra=2`). Cuentas `cuentas_12 × 16` (`<< 4`) para preservar el voltaje exacto con `2^-15`. `station_id` truncado a **4** caracteres; `site_id = f"SSA-{numero_serie}"`; `codigo_instrumento=9` (Etna); `tiempo_disparo = tiempo_inicio + pre_evento_seg`; frames de `max(1, fs//10)` scans; sin `tag` de checksum verificable aquí. |
| MiniSEED | `<dir_out>/<stem>.mseed` (solo con `--mseed`) | `exportar_ssa_a_mseed` | `network="RS"`, `station` = `--estacion` en mayúsculas truncado a **5** o `S<serie % 1000:03d>`, `location="00"`, `channel` = `HN?` si `fs ≥ 80` sps o `EN?` si no, con orientación `{1:"N", 2:"Z", 3:"E", 4:"1"}`; `sampling_rate` float de cabecera; `reclen=512`, `encoding="STEIM1"`; datos en **cuentas crudas** de 12 bits (sin reescalar). |
| `.HDR` | `<dir_out>/<stem>.HDR` (solo con `--hdr`) | `generar_texto_ssa_hdr(leer_ssa(arch))` | Texto `latin-1`, CRLF en Windows. Contiene identificación, tiempo de inicio, muestreo, bloques, pre/post, fullscale, geolocalización y, por canal, `Gain`, `Az`, `Sens`, `Max`/`Min` en V y `PGA` en **gal** calculada con `GRAVEDAD_CUENCA_GAL = 978.2158014`. |

Reglas adicionales:

* Directorio de salida: `-o/--salida` o, por defecto, el directorio del `.SSA` de entrada. Se crea con `mkdir(parents=True, exist_ok=True)` **antes** de exportar.
* El nombre de salida **siempre** deriva de `arch.stem`; `--salida` solo cambia el directorio, nunca el nombre.
* `dir_out.mkdir` se ejecuta una vez por archivo (no se reutiliza el `Path` calculado fuera del bucle).
* No existe aislamiento por archivo: el primer error detiene el bucle y deja los artefactos ya escritos (parcialidad no declarada).
* `--estacion` **no** afecta al `.HDR`: `generar_texto_ssa_hdr` no acepta estación, usa solo datos de cabecera.

### Equivalencia con `ConverSSAtoEVT` (Win16)

| Aspecto | `ConverSSAtoEVT` | Este envoltorio |
|---|---|---|
| Entrada | Un `.SSA` | Archivo **o carpeta** (lote) |
| Salida | `.EVT` Altus | `.EVT` + opcional `.mseed` y `.HDR` |
| Escalado | 12 → 16 bits | `cuentas << 4` (preserva voltaje exacto, comentado en el código) |
| Estación | Derivada de cabecera | `--estacion` (4 chars en EVT, 5 en MiniSEED); fallback comentario/serie |
| Progreso en pantalla | Texto Win16 | Una línea `[OK] ...` por artefacto |
| Código de error | No documentado | `0` éxito, `1` sin archivos, `2` error de `argparse`, `1` por traza |
| Igualdad byte a byte con el original | Referencia | **No verificada en el repositorio**; tampoco es exigible (el `.EVT` lo escribe `kinemetrics_evt`, no el código Win16) |

---

## 5. API

Única definición del archivo:

| Firma literal | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|
| `def main() -> int:` (línea 15) | Ninguno. **Lee `sys.argv` directamente** (sin `argv` inyectable). | `0` si procesó al menos un archivo y todo fue bien; `1` si `archivos_unicos` quedó vacío. | No captura. Propagables: `FileNotFoundError` (`leer_ssa`), `ValueError` (`< 256 B`, `hnchan` fuera de `1..4`, `escribir_evt_desde_series` con 0 o >12 canales), `ImportError` de `obspy` con `--mseed`, `OSError`/`PermissionError`; `SystemExit(2)` de `argparse`. | Crea directorios; **sobrescribe** `.EVT`, `.mseed` y `.HDR`; escribe en `stdout` entre 1 y 3 líneas por archivo; deja salidas parciales si falla a mitad del lote. |

No hay helpers, constantes ni clases propias. Toda la semántica de conversión reside en `kinemetrics_ssa.py`.

---

## 6. Interfaz de línea de comandos

Uso:

```
python ssa2evt.py entrada [-o DIR] [--estacion COD] [--mseed] [--hdr]
```

Argumentos reales:

| Argumento | Tipo | Default | `help` literal |
|---|---|---|---|
| `entrada` | posicional, `str` | — (obligatorio) | `Archivo .SSA o carpeta con archivos .SSA` |
| `-o`, `--salida` | opción `str` | `None` | `Directorio de salida opcional` |
| `--estacion` | opción `str` | `None` | `Código de estación (hasta 4-5 chars)` |
| `--mseed` | flag `store_true` | `False` | `Exportar también a MiniSEED (reclen=512, STEIM1)` |
| `--hdr` | flag `store_true` | `False` | `Exportar también resumen .HDR` |

Comportamiento:

* `parse_args()` estricto: opción desconocida o falta de `entrada` → `argparse` aborta con código `2`.
* `--estacion` se trunca de forma **distinta** según el destino: `[:4]` en `.EVT` (`exportar_ssa_a_evt`) y `[:5]` en MiniSEED (`exportar_ssa_a_mseed`), este último además en mayúsculas. El `help` dice "hasta 4-5 chars" sin avisar del truncado ni de la diferencia.
* `-o` es minúscula (coherente con `ssa2asc.py`, incoherente con `-O` de los tres envoltorios `.EVT`).

Salida por `stdout` (por archivo, en este orden):

```
[OK] EVT: <dir_out>\EVT001.EVT
[OK] MiniSEED: <dir_out>\EVT001.mseed      (solo con --mseed)
[OK] HDR: <dir_out>\EVT001.HDR             (solo con --hdr)
```

Mensaje de fallo por lote vacío (texto exacto, línea 30):

```
No se encontraron archivos .SSA en: <ruta tal como se pasó>
```

Códigos de salida:

| Código | Situación |
|---|---|
| `0` | Todos los archivos procesados. |
| `1` | (a) `archivos_unicos` vacío → mensaje explícito y `return 1`; (b) excepción no capturada en cualquier punto del bucle. |
| `2` | `argparse`: falta `entrada` u opción desconocida. |

No hay `--recursivo`, `--force`, `--red`, `--canales`, `--motor` ni `--verbose`.

---

## 7. Ejemplos de uso

```powershell
# Un archivo -> .EVT junto al .SSA
python ssa2evt.py C:\datos\EVT001.SSA
# -> [OK] EVT: C:\datos\EVT001.EVT

# Carpeta completa (no recursiva) -> un .EVT por archivo
python ssa2evt.py C:\datos\ssa_2024 -o C:\salidas\evt

# Lote con estación explícita y MiniSEED
python ssa2evt.py C:\datos\ssa -o C:\salidas --estacion CUEN --mseed

# Lote con las tres salidas
python ssa2evt.py C:\datos\ssa -o C:\salidas --estacion CUEN --mseed --hdr

# Carpeta sin .SSA -> mensaje y código 1
python ssa2evt.py C:\vacia
# -> No se encontraron archivos .SSA en: C:\vacia
```

Integración típica con el flujo RSA: convertir lotes históricos SSA-1/SSA-2 a `.EVT` para que `kinemetrics_evt.leer_evt()` (o `obsypy.io.kinemetrics`) los lea sin el ejecutable Win16, y usar `--mseed` cuando el consumidor es ObsPy directamente.

---

## 8. Riesgos, limitaciones y deuda técnica

1. **Sin aislamiento de errores por archivo**: el `for` no tiene `try/except`. Un `.SSA` corrupto en el archivo N aborta el lote; los N−1 anteriores quedan escritos y el usuario no recibe resumen de lo hecho ni de lo pendiente. En lotes grandes es el riesgo operativo principal.
2. **Salidas parciales sin marca**: un `.EVT` escrito seguido de un fallo en `--mseed` (p. ej. `obspy` no instalado) deja el `.EVT` en disco y código `1`, sin indicar que la conversión quedó incompleta.
3. **`--estacion` con semántica doble**: 4 caracteres en `.EVT` vs 5 en MiniSEED, y ninguno en `.HDR`. El `help` ("hasta 4-5 chars") no documenta el truncado. Además `station_id` en Altus es un campo corto: un código de 4 caracteres puede no caber en el campo real del `.EVT` (comportamiento de truncado en `escribir_evt_desde_series` **no documentado en el código**).
4. **Doble lectura del `.SSA`** con `--hdr`: `exportar_ssa_a_evt` ya leyó el archivo y luego `leer_ssa(arch)` lo vuelve a leer completo. Coste O(2·N) de E/S; en lotes de cientos de MB es notable. Se podría reutilizar el `RegistroSSA`.
5. **`site_id = f"SSA-{numero_serie}"`** puede exceder el ancho de sitio de Altus; el truncado efectivo no está documentado ni probado.
6. **Desbordamiento en el borde de 16 bits**: `cuentas_12 ∈ [-2048, 2047]` → `×16 ∈ [-32768, 32752]`. El valor `-32768` es exactamente `INT16_MIN`; se almacena como `int32` y se escribe en 2 bytes, por lo que funciona, pero **sin margen**: cualquier cambio futuro del sesgo (`0x800`) o del factor produciría wrap silencioso.
7. **`archivos_unicos` depende de `resolve()`**: enlaces simbólicos/junctions que apunten al mismo archivo se deduplican (deseable), pero una ruta UNC lenta puede penalizar; además el orden final es lexicográfico sobre la ruta resuelta, no sobre el nombre, lo que cambia el orden de proceso si se mezclan mayúsculas y minúsculas.
8. **`glob` no recursivo**: subcarpetas con `.SSA` se ignoran en silencio; el mensaje "No se encontraron archivos .SSA en: ..." aparece aunque existan en subdirectorios.
9. **`main()` sin `argv`**: no testeable sin parchear `sys.argv`; rompe el patrón de los otros envoltorios.
10. **Sobrescritura silenciosa** de `.EVT`/`.mseed`/`.HDR` (sin `--force` ni numeración).
11. **Gravedad inconsistente entre artefactos**: el `.HDR` reporta `PGA` con `GRAVEDAD_CUENCA_GAL = 978.2158014`, mientras `kw2cnts` usa `981.0`. Dos utilidades del mismo paquete dan PGA distintos para la misma señal. No hay bandera ni justificación en el código.
12. **`--mseed` con datos en cuentas, no en unidades físicas**: el MiniSEED conserva `int32` de 12 bits sin aplicar sensibilidad; un consumidor que asuma `m/s²` obtendrá valores erróneos. El `--help` no lo advierte.
13. **`--hdr` codifica en `latin-1`**: admite `°` y `±`, pero cualquier carácter nuevo fuera de `latin-1` (p. ej. `≥`) provocaría `UnicodeEncodeError` a mitad del lote.
14. **Código `1` ambiguo**: significa tanto "carpeta sin `.SSA`" como "excepción"; scripts que distingan ambos casos no pueden hacerlo.

---

## 9. Checklist de verificación

- [ ] `grep -n "^\s*def " ssa2evt.py` → 1 coincidencia (`main`), cubierta en §5.
- [ ] `grep -n "import\|from " ssa2evt.py` → 2 imports (stdlib) + 1 `from kinemetrics_ssa import ...` con 4 nombres, todos en §3.
- [ ] `grep -n "add_argument" ssa2evt.py` → 5 argumentos; coinciden con §6.
- [ ] `grep -n "print" ssa2evt.py` → 4 puntos de impresión (`No se encontraron...`, `[OK] EVT`, `[OK] MiniSEED`, `[OK] HDR`).
- [ ] `python ssa2evt.py` sin argumentos → usage y código `2`.
- [ ] `python ssa2evt.py C:\vacia` → imprime `No se encontraron archivos .SSA en: C:\vacia` y código `1`.
- [ ] `python ssa2evt.py EVT001.SSA` → crea `EVT001.EVT`; `kinemetrics_evt.leer_evt` lo lee sin error y `bits_ad == 16`.
- [ ] Verificar que los voltajes del `.EVT` coinciden con los del `.SSA` (`cuentas × 2.5/2048/gain`): debe haber igualdad dentro del redondeo de 16 bits.
- [ ] `python ssa2evt.py EVT001.SSA --mseed` → `.mseed` legible por `obspy.read`, `reclen=512`, `encoding` STEIM1, 1 traza por canal, `station` de 5 caracteres en mayúsculas.
- [ ] `python ssa2evt.py EVT001.SSA --hdr` → `.HDR` legible en `latin-1`, con bloque `Ch 1 ... PGA=... gal`.
- [ ] `python ssa2evt.py CARPETA -o out` → un `.EVT` por cada `.SSA` de primer nivel; las subcarpetas se ignoran (§8.8).
- [ ] Carpeta con el mismo archivo accesible por dos rutas (junction) → se procesa una sola vez (dedupe `resolve`).
- [ ] `--estacion ABCDE`: comprobar `station_id` resultante en `.EVT` (`ABCD`) y en `.mseed` (`ABCDE`), evidencia de §8.3.
- [ ] Corromper un `.SSA` del lote y comprobar que el bucle se detiene y deja salidas parciales (evidencia de §8.1-8.2).
- [ ] Diagrama Mermaid de §2 renderiza sin errores (etiquetas con llaves y comillas).
