---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kw2asc.py
temas: [kinemetrics, evt, altus, kw2asc, ascii_voltios, cabecera_hdr, shd, cli, envoltorio]
generado: 2026-12-05
---

# `kw2asc.py` — Contexto Técnico

> Envoltorio CLI de `KW2ASC32.exe` / `KW2ASC.EXE`: convierte un `.EVT` Kinemetrics a series ASCII en voltios (`.001/.002/...`) más cabecera completa (`.HDR`) y cabecera corta (`.SHD`).

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kw2asc.py`
**LOC**: 41 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib`, `sys` (stdlib) + `kinemetrics_evt` (local: `exportar_kw2asc`)
**Tipo**: CLI con `main()`

---

## 1. Propósito y alcance

Sustituir la utilidad Win16 `KW2ASC32.exe` en Windows 11 con un CLI Python que produzca los mismos artefactos de texto: una columna ASCII de **voltios** por canal seleccionado, un `.HDR` con la cabecera completa y un `.SHD` con la cabecera corta. Toda la conversión binaria → texto vive en `kinemetrics_evt.exportar_kw2asc()` (línea 1103) y en el lector `leer_evt()` (motor `"kw_re"`); este archivo solo:

* Declara 4 argumentos (`archivo_evt`, `-H/--header`, `--sin-shd`, `-O/--salida`).
* Llama una vez a `exportar_kw2asc()`.
* Itera el `dict` devuelto e imprime una línea `[KW2ASC-PY] Generado (<clave>): <ruta>` por artefacto.
* Devuelve `0` siempre que no haya excepción.

Fuera de alcance: selección/renombrado de canales, conversión a gales o cuentas (eso es `kw2cnts.py`), recorte temporal, salida a `stdout`, y cualquier opción de formato numérico.

---

## 2. Flujo

```mermaid
flowchart TD
    A["argv o sys.argv"] --> B["argparse: archivo_evt, -H/--header, --sin-shd, -O/--salida"]
    B --> C["parse_known_args: descarta desconocidos"]
    C --> D["ruta = Path(archivo_evt)"]
    D --> E["exportar_kw2asc(ruta, directorio_salida, generar_hdr=header or True, generar_shd=not sin_shd)"]
    E --> F["leer_evt: RegistroEVT"]
    F --> G{"solo_cabecera?"}
    G -->|no| H["por canal: stem.NNN en voltios"]
    G -->|si| I["omite canales"]
    H --> J["stem.HDR latin-1"]
    I --> J
    J --> K["stem.SHD latin-1 si generar_shd"]
    K --> L["dict clave a ruta"]
    L --> M["print una linea por clave"]
    M --> N["return 0"]
```

Secuencia exacta (líneas 18–37):

1. Construcción del parser con `description` (`Equivalente Python de KW2ASC32.exe: convierte archivos .EVT a ASCII en Voltios (.001/.002/.003), .HDR y .SHD.`).
2. `add_argument("archivo_evt")`, `-H/--header` (`store_true`), `--sin-shd` (`store_true`), `-O/--salida` (`default=None`).
3. `args, _desconocidos = parser.parse_known_args(argv)`.
4. `generados = exportar_kw2asc(ruta, directorio_salida=args.salida, generar_hdr=args.header or True, generar_shd=not args.sin_shd)`.
5. `for clave, path_out in generados.items(): print(f"[KW2ASC-PY] Generado ({clave}): {path_out}")`.
6. `return 0`.

Punto crítico: `generar_hdr=args.header or True` es **siempre `True`** (ver §8, defecto 1). El argumento `-H` no cambia nada.

---

## 3. Dependencias

| Dependencia | Tipo | Uso concreto |
|---|---|---|
| `argparse` | stdlib | Parseo de `argv`. |
| `pathlib.Path` | stdlib | `Path(args.archivo_evt)`. |
| `sys` | stdlib | `sys.exit(main())`. |
| `kinemetrics_evt.exportar_kw2asc` | local (`kinemetrics_evt.py:1103`) | Lectura `.EVT` y escritura de canales, `.HDR` y `.SHD`. |

Transitivas (no importadas aquí): `numpy` (import de módulo en `kinemetrics_evt`); `obspy` solo si se usara `motor="obspy"`, cosa que este CLI no permite.

---

## 4. Contratos de datos

### Entrada

* `.EVT` binario Kinemetrics (12 canales / 2040 B o 18 canales / 2736 B de cabecera). Puede ser *Header Only*.
* Canales exportados: los de `reg.canales_seleccionados` (los `channel(s) selected` de cabecera), no los 18 slots físicos.

### Salida — artefactos y claves del `dict`

`exportar_kw2asc()` devuelve `Dict[str, Path]` con este orden de inserción, que es el orden de impresión:

| Clave | Archivo | Contenido | Formato numérico | Codificación / fin de línea |
|---|---|---|---|---|
| `ch_001`, `ch_002`, ... (`ch_{num_ch:03d}`) | `<stem>.001`, `<stem>.002`, ... | Una muestra por línea, **voltios** (`ch.obtener_voltios(bits_ad=reg.bits_ad)`) | `f"{val:.9f}"` (sin ancho fijo) | `ascii`, `newline="\n"` → **LF puro** |
| `hdr` | `<stem>.HDR` | Cabecera completa (`generar_texto_hdr(reg, prefijo="KW2ASC32")`) | texto | `latin-1`, `write_text` → en Windows `CRLF` |
| `shd` | `<stem>.SHD` | Cabecera corta (`generar_texto_shd(reg, prefijo="KW2ASC32")`) | texto | `latin-1`, `write_text` → en Windows `CRLF` |

Detalles del contrato:

* Extensiones de canal: `{num_ch:03d}` → `.001` … `.008`, `.009`, `.010`…`.018`. **No** se usa el esquema alfanumérico `a`–`i` que sí aplica `kw2cnts.py` (`_codigo_canal_kw`), de modo que para canales ≥ 10 las extensiones de `kw2asc` y `kw2cnts` no coinciden (`.010` vs `.aga`).
* Unidades: voltios, calculados como `cuentas * factor_cuentas_a_voltios(bits_ad)` con `2^-23` para 24 bits y `2^-15` para 16 bits (constantes verificadas en `KW2ASC32.exe`, según el docstring de `kinemetrics_evt`).
* Si `reg.solo_cabecera` es `True`, no se escribe ningún `.001…`; solo `.HDR`/`.SHD`. El CLI no lo advierte.
* Si no hay canales seleccionados, el `dict` solo contiene `hdr`/`shd`.
* Directorio: `-O` si se indica; si no, `reg.ruta_archivo.parent`. Se crea con `mkdir(parents=True, exist_ok=True)`.
* El kit no escribe `.SHD` distinto en contenido de `.SHG`: `generar_texto_shd` es la misma función que usa `kw2cnts` para `.SHG`/`.SHC`.

### Equivalencia con `KW2ASC32.exe` / `KW2ASC.EXE`

| Aspecto | `KW2ASC32.exe` | Este envoltorio |
|---|---|---|
| Series ASCII en voltios | `.001`, `.002`, `.003`, ... | Igual convención `NNN`, pero con `%03d` fijo (incluye `.010`+ en vez del esquema C original, **no documentado en el código**) |
| Formato de columna | `%13.9f` (según la cabecera documental del proyecto; no verificable aquí) | `f"{val:.9f}"` — **sin ancho**, difiere del supuesto `%13.9f` |
| Fin de línea | CRLF (MS-DOS) | **LF puro** (`newline="\n"`), decisión deliberada del autor |
| `.HDR` completo | Sí, con `-H` | Sí, **siempre** (bandera `-H` inerte) |
| `.SHD` corto | Sí, por defecto | Sí por defecto; se desactiva con `--sin-shd` (opción **no** existente en el original) |
| Header Only | Escribe solo cabeceras | Idéntico comportamiento (heredado del lector) |
| Prefijo de cabecera | `KW2ASC32` | `KW2ASC32` (`prefijo="KW2ASC32"` en `exportar_kw2asc`) |
| Igualdad byte a byte | Referencia | **No verificada en el repositorio**; el `docstring` del módulo solo afirma "equivalente" |

---

## 5. API

Única definición del archivo:

| Firma literal | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|
| `def main(argv: list[str] | None = None) -> int:` (línea 18) | `argv`: `list[str]` o `None` (defecto → `sys.argv[1:]`). | `0` siempre, si no hubo excepción. | No captura. Propagables: `FileNotFoundError` (`.EVT` ausente), `ValueError` (TAG truncado, longitud de cabecera inválida, `dataLength != 0`, tamaño de muestra no soportado), `OSError`/`PermissionError` al escribir; `SystemExit(2)` de `argparse`. | Crea directorio de salida; **sobrescribe** `.001…`, `.HDR` y `.SHD` existentes; imprime N líneas en `stdout` (una por clave del `dict`). |

No hay helpers, constantes ni clases en `kw2asc.py`. Las claves del `dict` y el formato de impresión son el único contrato propio del módulo.

---

## 6. Interfaz de línea de comandos

Uso declarado en el docstring (líneas 5–7):

```
python kw2asc.py IN001.EVT [-H] [-O dir_salida]
```

Argumentos reales:

| Argumento | Tipo | Default | `help` literal |
|---|---|---|---|
| `archivo_evt` | posicional, `str` | — (obligatorio) | `Ruta al archivo .EVT de Kinemetrics.` |
| `-H`, `--header` | flag `store_true` | `False` | `Genera archivo de cabecera completa (.HDR).` |
| `--sin-shd` | flag `store_true` | `False` | `No genera archivo de cabecera corta (.SHD).` |
| `-O`, `--salida` | opción `str` | `None` | `Directorio de salida (por defecto el del .EVT).` |

Notas de comportamiento:

* `-H` se documenta en el docstring del módulo y en el `help`, pero su efecto es nulo: `args.header or True` siempre evalúa `True`. Con o sin `-H`, el `.HDR` se genera.
* `parse_known_args` descarta en silencio opciones desconocidas (no hay error por `-hdr`, `-o` minúscula, etc.).
* `-h/--help` funciona.

Salida por `stdout`: una línea por artefacto, en el orden del `dict` (primero canales, luego `hdr`, luego `shd`):

```
[KW2ASC-PY] Generado (ch_001): <ruta>\IN001.001
[KW2ASC-PY] Generado (ch_002): <ruta>\IN001.002
[KW2ASC-PY] Generado (ch_003): <ruta>\IN001.003
[KW2ASC-PY] Generado (hdr): <ruta>\IN001.HDR
[KW2ASC-PY] Generado (shd): <ruta>\IN001.SHD
```

Códigos de salida:

| Código | Situación |
|---|---|
| `0` | Todos los artefactos escritos (`return 0` incondicional). |
| `1` | Excepción no capturada (archivo inexistente, `.EVT` inválido, error de E/S). |
| `2` | `argparse` aborta (falta el posicional). |

No hay `--estacion`, `--canales`, `--motor`, ni opción de formato decimal.

---

## 7. Ejemplos de uso

```powershell
# Conversión completa (canales + HDR + SHD) en el directorio del .EVT
python kw2asc.py C:\datos\IN001.EVT

# Salida a otro directorio
python kw2asc.py IN001.EVT -O C:\salidas\ascii

# Sin cabecera corta
python kw2asc.py IN001.EVT --sin-shd

# -H es admitido pero inerte (el .HDR se genera igual)
python kw2asc.py IN001.EVT -H

# Uso programático, sin depender de sys.argv
python -c "import kw2asc; raise SystemExit(kw2asc.main(['IN001.EVT','-O','out']))"
```

Consumo típico en el flujo RSA: cargar `<stem>.001/.002/.003` en herramientas de ingeniería (Excel, MATLAB, Python) como series de voltios, y usar `<stem>.HDR` para metadatos de instrumento/sensor y `<stem>.SHD` como resumen de una página.

---

## 8. Riesgos, limitaciones y deuda técnica

1. **Defecto: bandera `-H` inerte**. `generar_hdr=args.header or True` (línea 32) es una expresión redundante: siempre `True`. Consecuencias: (a) no existe forma de omitir el `.HDR`; (b) el `help` y el docstring mienten sobre el efecto de `-H`; (c) si en el futuro se corrige a `args.header`, se rompería la compatibilidad de facto (usuarios sin `-H` dejarían de obtener `.HDR`). Decisión pendiente del equipo; **no corregido aquí**.
2. **Formato numérico sin ancho**: `f"{val:.9f}"` produce, p. ej., `-0.000123456`, sin el alineado a 13 caracteres que suele usar `KW2ASC32.exe`. Consumidores con parser posicional por columnas pueden romperse.
3. **Mezcla de fin de línea en un mismo conjunto de salida**: canales en LF puro (`.001…`) y `.HDR`/`.SHD` en CRLF (por `write_text` en Windows). Un `diff` contra la salida del `.exe` marcará todas las líneas de canal.
4. **Sobrescritura silenciosa**: no existe `--force`/`--no-overwrite`; se pisan `.001…`, `.HDR`, `.SHD` previos.
5. **`parse_known_args` oculta errores de tipeo** (`--sin_shd`, `-Hdr`, `-o`): el usuario cree aplicar una opción y no se aplica, sin advertencia ni código de error.
6. **Sin `try/except`**: un `.EVT` inválido en medio de un lote detiene todo con traza completa; no hay resumen por archivo ni código de error diferenciado.
7. **Canales ≥ 10**: extensión `.010` (no `a`) — inconsistente con `kw2cnts.py` y con `_codigo_canal_kw` del lector; si el usuario espera `.010`…`.018` o el esquema alfanumérico original, hay ambigüedad **no documentada en el código**.
8. **Header Only sin señal**: si el `.EVT` es solo cabecera, `stdout` solo muestra `hdr`/`shd`; el código de salida sigue siendo `0` y no hay advertencia.
9. **Acoplamiento oculto**: el ancho de columnas, el prefijo `KW2ASC32` y el encoding viven en `kinemetrics_evt.exportar_kw2asc`/`generar_texto_*`; cambios allí alteran este CLI sin tocar `kw2asc.py`.
10. **Sin selección de motor** (`kw_re`/`obspy`): no se puede contrastar el lector por ingeniería inversa contra ObsPy desde el CLI.
11. **Documentación vs. código**: el docstring menciona solo `.001/.002/.003`; el lector soporta hasta 18 canales y el CLI generará `.010`…`.018` sin que esté documentado.

---

## 9. Checklist de verificación

- [ ] `grep -n "^\s*def " kw2asc.py` → 1 coincidencia (`main`), cubierta en §5.
- [ ] `grep -n "import\|from " kw2asc.py` → 4 imports, todos en §3.
- [ ] `python kw2asc.py` sin argumentos → usage y código `2`.
- [ ] `python kw2asc.py IN001.EVT` → aparecen `ch_00N` por canal, `hdr` y `shd`; los archivos existen y no están vacíos.
- [ ] Verificar que `.001` tiene una línea por muestra y que el valor medio es ≈ `0.0` V (offset eliminado) en un canal sin señal.
- [ ] `python kw2asc.py IN001.EVT --sin-shd` → **no** se crea `.SHD` y el `dict` no imprime `shd`.
- [ ] `python kw2asc.py IN001.EVT -H` y sin `-H` producen el mismo conjunto de archivos (demuestra el defecto §8.1).
- [ ] Comprobar bytes de fin de línea: `.001` con `0x0A`, `.HDR` con `0x0D 0x0A` en Windows.
- [ ] `python kw2asc.py FALTANTE.EVT` → `FileNotFoundError`, código `1`.
- [ ] Probar con `.EVT` de 18 canales: extensiones `.010`… y ausencia de colisión con `.HDR`/`.SHD`.
- [ ] Diagrama Mermaid de §2 renderiza sin errores (etiquetas con `?`/`:` entre comillas).
