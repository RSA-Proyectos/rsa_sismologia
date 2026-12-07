---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/ssa2asc.py
temas: [kinemetrics, ssa, ssa1, ssa2, ssa2asc, ascii_voltios, hed, hdr, cli, envoltorio]
generado: 2026-12-05
---

# `ssa2asc.py` — Contexto Técnico

> Envoltorio CLI de `SSA2ASC.EXE`: convierte un archivo Kinemetrics `.SSA` (SSA-1/SSA-2) a series ASCII en voltios (`.001…004`) y cabecera binaria cruda (`.HED`), con `.HDR` legible opcional.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\ssa2asc.py`
**LOC**: 33 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib` (stdlib) + `kinemetrics_ssa` (local: `exportar_ssa2asc`)
**Tipo**: CLI con `main()`

---

## 1. Propósito y alcance

Traducir a Python la utilidad de consola `SSA2ASC.EXE` (fuentes C `SSA2ASC.C` / `SSA2ASC.H`, Doc 302006) para extraer las series de un archivo Kinemetrics SSA-1/SSA-2 (12 bits) en voltios. El archivo **no implementa parsing binario**: delega en `kinemetrics_ssa.exportar_ssa2asc()` (línea 319), que usa `leer_ssa()`.

Alcance real:

* Una única función, `main()`, de 17 líneas efectivas.
* Tres argumentos: `entrada` (posicional), `-o/--salida`, `--hdr`.
* Genera `.001…004` (un archivo por canal presente en el registro), `.HED` **siempre** y `.HDR` solo con `--hdr`.
* Imprime una línea `[OK] <clave>: <ruta>` por artefacto y devuelve `0`.

Fuera de alcance: conversión a `.EVT` o MiniSEED (eso es `ssa2evt.py`), selección de canales, recorte, unidades distintas de voltios, `stdout` como destino.

---

## 2. Flujo

```mermaid
flowchart TD
    A["sys.argv"] --> B["argparse: entrada, -o/--salida, --hdr"]
    B --> C["parse_args estricto: falla con codigo 2"]
    C --> D["exportar_ssa2asc(entrada, directorio_salida=salida, generar_hed=True, generar_hdr_texto=hdr)"]
    D --> E["leer_ssa: RegistroSSA"]
    E --> F["validacion: existe, tamano minimo 256 B, 1 a 4 canales"]
    F --> G["por canal ordenado: stem.NNN con %12.9f en voltios"]
    G --> H["stem.HED con los 256 B crudos"]
    H --> I{"hdr"}
    I -->|si| J["stem.HDR latin-1 con generar_texto_ssa_hdr"]
    I -->|no| K["sin HDR"]
    J --> L["dict clave a ruta"]
    K --> L
    L --> M["print OK por clave"]
    M --> N["return 0"]
```

Secuencia exacta (líneas 12–29):

1. `parser = argparse.ArgumentParser(description="...")`.
2. `add_argument("entrada")`, `-o/--salida` (`default=None`), `--hdr` (`store_true`).
3. `args = parser.parse_args()` — **sin parámetro `argv`** y en modo estricto.
4. `generados = exportar_ssa2asc(args.entrada, directorio_salida=args.salida, generar_hed=True, generar_hdr_texto=args.hdr)`.
5. `for k, p in generados.items(): print(f"[OK] {k}: {p}")`.
6. `return 0`; el bloque final usa `raise SystemExit(main())` (no `sys.exit`).

Nótese que `main()` no acepta `argv`, a diferencia de `kwphf.py`, `kw2asc.py` y `kw2cnts.py`: siempre lee `sys.argv`.

---

## 3. Dependencias

| Dependencia | Tipo | Uso concreto |
|---|---|---|
| `argparse` | stdlib | Parseo de `sys.argv`. |
| `pathlib.Path` | stdlib | **Importado pero no usado** en el cuerpo (ver §8, defecto 1). |
| `kinemetrics_ssa.exportar_ssa2asc` | local (`kinemetrics_ssa.py:319`) | Lectura `.SSA` y escritura de `.001…`, `.HED`, `.HDR`. |

Transitivas (no importadas aquí): `numpy` y `kinemetrics_evt` (importados por `kinemetrics_ssa`). **No** requiere `obspy`: `leer_ssa` y `exportar_ssa2asc` no lo usan (solo `exportar_ssa_a_mseed` lo hace, y no se invoca desde este módulo).

---

## 4. Contratos de datos

### Entrada

* Archivo binario Kinemetrics SSA-1 / SSA-2, `.SSA`.
* Cabecera `struct hdrs` de **256 bytes**, little-endian (`SSA_HEADER_FMT = "<9h2B4h9B10B17B8h6Bhh4Bh4Bh12h4B4h16s32s8s54s8B"`).
* Cuerpo por bloques: 32 B de timecode + `nchans × 512 B` (256 scans × `uint16` offset-binary de 12 bits, sesgo `0x800`).
* Validaciones del lector: `FileNotFoundError` si no existe; `ValueError` si `len(raw) < 256` o si `hnchan` ∉ `[1, 4]`.
* Canales: `hnchan` de cabecera (1 a 4). El CLI no permite elegir subconjunto.

### Salida — artefactos y claves

| Clave (`generados`) | Archivo | Contenido | Formato numérico | Codificación / fin de línea |
|---|---|---|---|---|
| `ch_001`, `ch_002`, ... | `<stem>.001` … `<stem>.004` (solo canales presentes) | Voltios: `ch.obtener_voltios()` = `cuentas × (5.0/4096.0) / ganancia` | `f"{val:12.9f}"` → ancho 12, 9 decimales, permite negativos | `ascii`, `newline="\r\n"` → **CRLF en todas las líneas** |
| `hed` | `<stem>.HED` | **256 bytes crudos** de cabecera (`reg.cabecera_cruda`), copiados con `write_bytes` | binario | sin transformación |
| `hdr` | `<stem>.HDR` | Resumen legible (`generar_texto_ssa_hdr(reg)`) | texto | `latin-1`, `write_text` → CRLF en Windows |

Detalle del `.HDR` (`generar_texto_ssa_hdr`, líneas 292–316 de `kinemetrics_ssa.py`):

| Bloque | Contenido |
|---|---|
| Procedencia | `SSA_PHF (Python): <ruta_ssa>` |
| Identificación | `Kinemetrics SSA-1/SSA-2   Serial Number: <n>   Event #: <m>`, `Comment: ...` |
| Tiempo | `Start Time:` en `%Y-%m-%d %H:%M:%S.%f` truncado a milisegundos |
| Muestreo | `Channels: <n> (installed: <m>)   Sample Rate: X.X sps (<periodo> ms)` |
| Volumen | `Blocks: <n>   Samples/ch: <n>   Duration: X.XXX s` |
| Ventanas | `Pre-event: X.XX s   Post-event: X s   Min runtime: X s` |
| Escala | `Fullscale: +/-X g (+/-2.5 V, 12-bit ADC)` |
| Ubicación | `Location: Lat=…, Lon=…, Elev=… m (… ft)` |
| Por canal | `  Ch N (ID): Gain=…x, Az=…°, Sens=… V/g | Max=+X.XXXXXX V, Min=+X.XXXXXX V, PGA=X.XXXX gal` |

**Unidades**: `.001…004` en **voltios**; `PGA` del `.HDR` en **gal**, calculado con `GRAVEDAD_CUENCA_GAL = 978.2158014` (constante de `kinemetrics_evt` importada por `kinemetrics_ssa`). Esta elección no está justificada en `ssa2asc.py` ni en la firma de `generar_texto_ssa_hdr` → **no documentado en el código**.

### Equivalencia con `SSA2ASC.EXE`

| Aspecto | `SSA2ASC.EXE` (`SSA2ASC.C`) | Este envoltorio |
|---|---|---|
| Series ASCII | `.001`, `.002`, `.003`, `.004` en voltios | Igual; se emiten solo los canales realmente presentes |
| Formato de columna | `%12.9f` con CRLF (declarado en el `docstring` de `exportar_ssa2asc`) | `f"{val:12.9f}"` + `newline="\r\n"` → coincide |
| `.HED` | 256 B crudos de `struct hdrs` | Igual (`write_bytes(reg.cabecera_cruda)`) |
| `.HDR` legible | No forma parte del original (es utilidad aparte) | **Extensión nueva**, activada con `--hdr` |
| Conversión 12 bits | `(raw - 0x800) × (5.0/4096.0) / gain` | Idéntica (`SSA_WEIGHT_V_PER_COUNT = 5.0/4096.0`) |
| Igualdad byte a byte | Referencia | **No verificada en el repositorio**; no hay vector de prueba `.SSA` con salida esperada |

---

## 5. API

Única definición del archivo:

| Firma literal | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|
| `def main() -> int:` (línea 12) | Ninguno. **Lee `sys.argv` directamente** (no acepta `argv` inyectable). | `0` siempre, si no hubo excepción. | No captura. Propagables: `FileNotFoundError` (SSA ausente), `ValueError` (`< 256 B`, canales inválidos 1..4), `OSError`/`PermissionError` de escritura; `SystemExit(2)` de `argparse` por argumento desconocido o falta del posicional. | Crea el directorio de salida; **sobrescribe** `.001…`, `.HED` y `.HDR`; imprime una línea `[OK]` por artefacto. |

No hay helpers ni constantes propias. `Path` se importa pero no se usa (deuda técnica, §8.1).

---

## 6. Interfaz de línea de comandos

Uso (según `description` y `add_argument`):

```
python ssa2asc.py archivo.ssa [-o DIR] [--hdr]
```

Argumentos reales:

| Argumento | Tipo | Default | `help` literal |
|---|---|---|---|
| `entrada` | posicional, `str` | — (obligatorio) | `Archivo .SSA de entrada` |
| `-o`, `--salida` | opción `str` | `None` | `Directorio de salida opcional` |
| `--hdr` | flag `store_true` | `False` | `Generar también resumen legible .HDR` |

Notas:

* `parse_args()` **estricto**: una opción desconocida aborta con código `2` (contrasta con los envoltorios `.EVT`, que usan `parse_known_args`).
* La opción de salida es `-o` **minúscula**, mientras `kwphf.py`, `kw2asc.py` y `kw2cnts.py` usan `-O` mayúscula y `ssa2evt.py` usa `-o`. Inconsistencia de interfaz entre módulos gemelos.
* No hay `--force`, `--canales`, `--estacion`, `--mseed`, `--motor`.
* No se valida la extensión `.SSA` del argumento (un `.EVT` pasado aquí fallará en `leer_ssa` con mensaje de tamaño/canales).

Salida por `stdout` (una línea por artefacto, en orden de inserción del `dict`):

```
[OK] ch_001: <ruta>\IN001.001
[OK] ch_002: <ruta>\IN001.002
[OK] ch_003: <ruta>\IN001.003
[OK] hed: <ruta>\IN001.HED
[OK] hdr: <ruta>\IN001.HDR        (solo con --hdr)
```

Códigos de salida:

| Código | Situación |
|---|---|
| `0` | Artefactos escritos (`return 0` incondicional). |
| `1` | Excepción no capturada (SSA ausente/inválido, error de E/S) — asignado por Python, no por el módulo. |
| `2` | `argparse`: falta `entrada` u opción desconocida. |

---

## 7. Ejemplos de uso

```powershell
# Conversión base: canales .001..004 + .HED
python ssa2asc.py C:\datos\EVT001.SSA

# A otro directorio (se crea si no existe)
python ssa2asc.py EVT001.SSA -o C:\salidas\ssa

# Con resumen legible .HDR
python ssa2asc.py EVT001.SSA --hdr

# Equivalente en una línea
python ssa2asc.py EVT001.SSA -o .\out --hdr
```

No es posible invocar `main(['EVT001.SSA'])` desde Python: el argumento se ignora y `argparse` lee `sys.argv` real. Para pruebas automatizadas hay que parchear `sys.argv` o llamar directamente a `kinemetrics_ssa.exportar_ssa2asc()`.

---

## 8. Riesgos, limitaciones y deuda técnica

1. **`Path` importado sin uso** (línea 7): import muerto; sugiere una versión previa que convertía `args.entrada` a `Path` (la conversión la hace la librería). No afecta la ejecución.
2. **`main()` sin parámetro `argv`**: rompe el patrón de los otros tres envoltorios `.EVT`; impide pruebas unitarias sin manipular `sys.argv`. Deuda de testabilidad.
3. **`.HED` siempre, sin opción de omisión**: `generar_hed=True` está codificado; la librería permite `generar_hed=False` pero el CLI no lo expone. Simétrico al problema de `-H` en `kw2asc.py`, aunque aquí al menos es coherente con el original.
4. **Asimetría de bandera de salida**: `ssa2evt.py` usa `-o/--salida` y `ssa2asc.py` también, pero `kwphf/kw2asc/kw2cnts` usan `-O`. Un script unificado que pase `-O` a `ssa2asc` recibe error de `argparse` (código `2`), no un aviso claro de "opción equivocada".
5. **Sin `try/except`**: un `.SSA` con `hnchan` fuera de `1..4` aborta con traza; en un bucle de lote, el proceso entero se detiene sin resumen.
6. **Sobrescritura silenciosa** de `.001…`, `.HED`, `.HDR`.
7. **Gravedad del `.HDR` fija a Cuenca** (`978.2158014`) mientras `kw2cnts` usa `981.0`: dos utilidades del mismo paquete reportan PGA distintos para la misma señal si el usuario mezcla salidas. Sin bandera para cambiarla → **no documentado**.
8. **Sin validación de extensión ni de «Header Only»**: un archivo de 256 B exactos produce `canales` con cero muestras; `.001` se crea vacío y el CLI imprime `[OK]` (falso positivo de éxito).
9. **Formato no parametrizable**: `%12.9f` está dentro de `exportar_ssa2asc`; no se puede pedir más/menos precisión.
10. **Encoding `latin-1` en `.HDR`**: contiene `°` (`U+00B0`) y `±` (`U+00B1`), ambos representables; cualquier símbolo futuro fuera de `latin-1` provocaría `UnicodeEncodeError`.
11. **Documentación**: el docstring menciona `.001..004, .HED y .HDR`, pero no aclara que `.HDR` es una extensión respecto al `SSA2ASC.EXE` original ni que el `.HED` es copia literal de la cabecera.

---

## 9. Checklist de verificación

- [ ] `grep -n "^\s*def " ssa2asc.py` → 1 coincidencia (`main`), cubierta en §5.
- [ ] `grep -n "import\|from " ssa2asc.py` → 3 imports (`argparse`, `Path`, `exportar_ssa2asc`), listados en §3, con la nota de `Path` sin uso.
- [ ] `grep -n "add_argument" ssa2asc.py` → 3 argumentos; coinciden con §6.
- [ ] `python ssa2asc.py` sin argumentos → usage y código `2`.
- [ ] `python ssa2asc.py NO_EXISTE.SSA` → `FileNotFoundError`, código `1`.
- [ ] `python ssa2asc.py EVT001.SSA` → se crean `.001…` por canal y `.HED`; `.HDR` **no** aparece.
- [ ] `python ssa2asc.py EVT001.SSA --hdr` → además `.HDR`, legible en `latin-1`.
- [ ] `python ssa2asc.py EVT001.SSA -o out_nuevo` → `out_nuevo\` creado con todos los artefactos.
- [ ] `.HED` mide exactamente **256 bytes** y coincide con los primeros 256 B del `.SSA`.
- [ ] `.001` tiene una línea por muestra, termina en `CRLF` y sus valores son coherentes con `cuentas × 2.5/2048 / ganancia`.
- [ ] Comparar `.001…004` con `SSA2ASC.EXE`: valores idénticos dígito a dígito (documentar si hay diferencias de redondeo).
- [ ] `python ssa2asc.py EVT001.SSA --bandera-inventada` → error de `argparse` con código `2` (contraste con los `.EVT`).
- [ ] Diagrama Mermaid de §2 renderiza sin errores.
