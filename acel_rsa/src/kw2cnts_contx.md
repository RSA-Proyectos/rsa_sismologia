---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kw2cnts.py
temas: [kinemetrics, evt, altus, kw2cnts, cuentas, gales, gravedad, shg, cli, envoltorio]
generado: 2026-12-05
---

# `kw2cnts.py` — Contexto Técnico

> Envoltorio CLI de `KW2CNTS32.exe` / `KW2CNTS.EXE`: convierte un `.EVT` Kinemetrics a cuentas crudas (`.1c1`) o a gales (`.1g1` con `-G`), más cabecera corta `.SHG`/`.SHC`.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kw2cnts.py`
**LOC**: 41 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib`, `sys` (stdlib) + `kinemetrics_evt` (local: `exportar_kw2cnts`, `GRAVEDAD_KW_GAL`)
**Tipo**: CLI con `main()`

---

## 1. Propósito y alcance

Reemplazar en Windows 11 la utilidad Win16 `KW2CNTS32.exe`, que exporta cada canal de un `.EVT` como una columna ASCII de enteros (cuentas ADC) o de aceleración en gales (`cm/s²`). El archivo es un envoltorio fino:

* Importa `GRAVEDAD_KW_GAL` (constante `981.0`, verificada por ingeniería inversa en `KW2CNTS32.exe`) y `exportar_kw2cnts`.
* Declara 4 argumentos: `archivo_evt`, `-G/--gales`, `--gravedad`, `-O/--salida`.
* Llama una vez a `exportar_kw2cnts()` y anuncia cada artefacto.
* Devuelve `0` si no hay excepción.

Alcance: conversión de unidades y volcado, nada más. **No** implementa las banderas `-N`, `-C1` ni `-3` que el docstring anuncia como "uso compatible" (ver §6, §8).

---

## 2. Flujo

```mermaid
flowchart TD
    A["argv o sys.argv"] --> B["argparse: archivo_evt, -G/--gales, --gravedad, -O/--salida"]
    B --> C["parse_known_args: descarta -N, -C1, -3 y desconocidos"]
    C --> D["ruta = Path(archivo_evt)"]
    D --> E["exportar_kw2cnts(ruta, directorio_salida, en_gales=gales, gravedad_gal=gravedad)"]
    E --> F["leer_evt: RegistroEVT"]
    F --> G{"en_gales"}
    G -->|True| H["stem.1g1 ... con %13.5f"]
    G -->|False| I["stem.1c1 ... con %12d"]
    H --> J["stem.SHG latin-1"]
    I --> K["stem.SHC latin-1"]
    J --> L["dict clave a ruta"]
    K --> L
    L --> M["print una linea por clave"]
    M --> N["return 0"]
```

Secuencia exacta (líneas 18–37):

1. Parser con `description` (`...convierte .EVT a gales (.1g1/.2g2/.3g3 con -G) o cuentas crudas (.1c1/.2c2/.3c3).`).
2. `add_argument("archivo_evt")`, `-G/--gales` (`store_true`), `--gravedad` (`type=float`, `default=GRAVEDAD_KW_GAL`), `-O/--salida` (`default=None`).
3. `args, _desconocidos = parser.parse_known_args(argv)`.
4. `generados = exportar_kw2cnts(ruta, directorio_salida=args.salida, en_gales=args.gales, gravedad_gal=args.gravedad)`.
5. `for clave, path_out in generados.items(): print(f"[KW2CNTS-PY] Generado ({clave}): {path_out}")`.
6. `return 0`.

Diferencia semántica importante: sin `-G`, `args.gales` es `False`, así que **el CLI exporta cuentas** aunque `exportar_kw2cnts()` tenga `en_gales: bool = True` por defecto. El default de la librería y el del CLI están invertidos.

---

## 3. Dependencias

| Dependencia | Tipo | Uso concreto |
|---|---|---|
| `argparse` | stdlib | Parseo de `argv`. |
| `pathlib.Path` | stdlib | `Path(args.archivo_evt)`. |
| `sys` | stdlib | `sys.exit(main())`. |
| `kinemetrics_evt.exportar_kw2cnts` | local (`kinemetrics_evt.py:1141`) | Lectura `.EVT`, cálculo de gales/cuentas y escritura. |
| `kinemetrics_evt.GRAVEDAD_KW_GAL` | local (`kinemetrics_evt.py:35`, valor `981.0`) | Default de `--gravedad`. |

Transitivas: `numpy` (import de módulo en `kinemetrics_evt`); `InfoCanalEVT.obtener_gales()` aplica `cuentas → voltios → g → gal` con la gravedad recibida.

---

## 4. Contratos de datos

### Entrada

* `.EVT` binario Kinemetrics (12 canales / 2040 B o 18 canales / 2736 B). Puede ser *Header Only*.
* Canales exportados: `reg.canales_seleccionados`.
* Constantes de conversión (en `kinemetrics_evt`): `2^-23` (24 bits), `2^-15` (16 bits), `g = 981.0 gal` por defecto, sensibilidad `V/g` de cabecera.

### Salida — artefactos y claves

| Clave (`generados`) | Archivo | Contenido | Formato numérico | Codificación / fin de línea |
|---|---|---|---|---|
| `ch_1g1`, `ch_2g2`, `ch_3g3`, ... (gales) | `<stem>.1g1`, `<stem>.2g2`, ... | Aceleración en **gal** (`cm/s²`), `ch.obtener_gales(bits_ad, gravedad_gal, sumar_acq_offset=False)` | `f"{val:13.5f}"` (ancho 13, 5 decimales) | `ascii`, `newline="\n"` → **LF puro** |
| `ch_1c1`, `ch_2c2`, ... (cuentas) | `<stem>.1c1`, `<stem>.2c2`, ... | **Cuentas crudas** ADC (`ch.cuentas_crudas`), entero por línea | `f"{int(val):12d}"` (ancho 12) | `ascii`, `newline="\n"` → **LF puro** |
| `shg` | `<stem>.SHG` | Cabecera corta (`generar_texto_shd(reg, prefijo="KW2CNTS32")`) | texto | `latin-1`, `write_text` → CRLF en Windows |
| `shc` | `<stem>.SHC` | **Mismo texto** que `.SHG` (misma función, solo cambia la extensión) | texto | `latin-1`, CRLF en Windows |

Extensión por canal: `_codigo_canal_kw(num_ch)` → `1..9` para canales 1–9 y `a..i` para 10–18; el nombre se arma como `f"{cod}g{cod}"` (gales) o `f"{cod}c{cod}"` (cuentas). Ejemplos: canal 1 → `.1g1` / `.1c1`; canal 10 → `.aga` / `.aca`; canal 18 → `.igi` / `.ici`.

Otras reglas:

* Si `reg.solo_cabecera` es `True`, no se escriben canales; solo `.SHG`/`.SHC` (el CLI no lo advierte y retorna `0`).
* Directorio: `-O` si se indica; si no, `reg.ruta_archivo.parent`; se crea con `mkdir(parents=True, exist_ok=True)`.
* `sumar_acq_offset` queda en su default `False`: el offset de adquisición **no** se suma (fijado por el original `KW2CNTS32.exe`, según el docstring de la librería).
* Unidades: `gal = cm/s²`. El nombre de archivo no declara la unidad; la unidad se infiere de la letra `g`/`c` y de la presencia de `-G`.

### Equivalencia con `KW2CNTS32.exe` / `KW2CNTS.EXE`

| Aspecto | `KW2CNTS32.exe` | Este envoltorio |
|---|---|---|
| Gales | `-G` → `.1g1`, `.2g2`, `.3g3` | `-G` → mismas extensiones (coincide) |
| Cuentas | Por defecto → `.1c1`, `.2c2`, `.3c3` | Por defecto, mismas extensiones (coincide) |
| Canales ≥ 10 | Esquema alfanumérico heredado del C (`a`…`i`) | `_codigo_canal_kw` lo reproduce en el nombre de archivo |
| `g` | `981.0` gal (float32 exacto) | `981.0`; sobreescribible con `--gravedad` (extensión nueva) |
| Cabecera corta | `.SHG` en gales / `.SHC` en cuentas | Igual, pero **el texto es idéntico** en ambos casos |
| Banderas `-N`, `-C1`, `-3` | Existen en el original | **No implementadas** y descartadas en silencio por `parse_known_args` |
| Fin de línea | CRLF (MS-DOS) | **LF puro** en los canales; CRLF en `.SHG`/`.SHC` |
| Igualdad byte a byte | Referencia | **No verificada en el repositorio**; no hay prueba de paridad numérica incluida |

---

## 5. API

Única definición del archivo:

| Firma literal | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|
| `def main(argv: list[str] | None = None) -> int:` (línea 18) | `argv`: `list[str]` o `None` (defecto → `sys.argv[1:]`). | `0` siempre, si no hubo excepción. | No captura. Propagables: `FileNotFoundError` (`.EVT` ausente), `ValueError` (cabecera/TAG inválidos, tamaño de muestra no soportado), `OSError`/`PermissionError` de escritura; `SystemExit(2)` de `argparse`. | Crea el directorio de salida; **sobrescribe** `.1c1`/`.1g1`/`.SHG`/`.SHC`; imprime una línea por artefacto. |

No hay constantes propias ni helpers. La única referencia externa a nivel de módulo es `GRAVEDAD_KW_GAL` (usada como `default`).

---

## 6. Interfaz de línea de comandos

Uso declarado en el docstring (líneas 5–7):

```
python kw2cnts.py IN001.EVT [-G] [-N] [-C1] [-3] [-O dir_salida]
```

Argumentos **realmente** definidos:

| Argumento | Tipo | Default | `help` literal |
|---|---|---|---|
| `archivo_evt` | posicional, `str` | — (obligatorio) | `Ruta al archivo .EVT de Kinemetrics.` |
| `-G`, `--gales` | flag `store_true` | `False` | `Exporta aceleración en gales (cm/s^2) en vez de cuentas.` |
| `--gravedad` | opción `float` | `GRAVEDAD_KW_GAL` = `981.0` | `Valor de g en gal (defecto: 981.0 como KW2CNTS32).` |
| `-O`, `--salida` | opción `str` | `None` | `Directorio de salida (por defecto el del .EVT).` |

Discrepancia documental: `-N`, `-C1` y `-3` figuran en el docstring pero **no** están en el parser. Al usar `parse_known_args`, se aceptan y descartan sin error; el usuario cree haber activado un modo que no existe.

Salida por `stdout` (una línea por clave del `dict`, en orden: canales y luego cabecera):

```
[KW2CNTS-PY] Generado (ch_1c1): <ruta>\IN001.1c1
[KW2CNTS-PY] Generado (ch_2c2): <ruta>\IN001.2c2
[KW2CNTS-PY] Generado (ch_3c3): <ruta>\IN001.3c3
[KW2CNTS-PY] Generado (shc): <ruta>\IN001.SHC
```

Con `-G` cambian las claves (`ch_1g1`, ...) y la cabecera (`shg`, `.SHG`).

Códigos de salida:

| Código | Situación |
|---|---|
| `0` | Artefactos escritos (`return 0` incondicional). |
| `1` | Excepción no capturada (archivo inexistente, `.EVT` inválido, error de E/S). |
| `2` | `argparse` aborta (falta el posicional). |

No hay `--sumar-offset`, `--sin-shg`, `--motor`, ni validación del rango de `--gravedad`.

---

## 7. Ejemplos de uso

```powershell
# Cuentas crudas (default del CLI, equivale a .1c1/.2c2/.3c3 + .SHC)
python kw2cnts.py C:\datos\IN001.EVT

# Gales con la gravedad de KW2CNTS32 (981.0 gal)
python kw2cnts.py IN001.EVT -G

# Gales con la gravedad local de Cuenca (978.2158014 gal, constante GRAVEDAD_CUENCA_GAL)
python kw2cnts.py IN001.EVT -G --gravedad 978.2158014

# Directorio de salida
python kw2cnts.py IN001.EVT -G -O C:\salidas\cnts

# Llamada programática
python -c "import kw2cnts; raise SystemExit(kw2cnts.main(['IN001.EVT','-G']))"
```

Consumo típico: obtener cuentas crudas para auditar la cadena ADC o comparar contra el `.exe` original; obtener gales para cálculos de PGA sin volver a aplicar la sensibilidad.

---

## 8. Riesgos, limitaciones y deuda técnica

1. **Banderas fantasma del docstring**: `-N`, `-C1` y `-3` no existen en el parser y, por `parse_known_args`, **no producen error**. Es la discrepancia más peligrosa del módulo: scripts heredados de `KW2CNTS32` "funcionan" pero con comportamiento distinto. No documentado qué hacen esas banderas en el original → **no documentado en el código**.
2. **Defaults invertidos respecto a la librería**: `exportar_kw2cnts(..., en_gales=True)` por defecto vs. CLI que pasa `False` sin `-G`. Cualquier llamada programática que omita el parámetro obtiene gales, mientras el CLI obtiene cuentas. Fuente segura de confusión.
3. **`.SHG` y `.SHC` con contenido idéntico**: solo cambia la extensión (`generar_texto_shd` no distingue unidades). Un consumidor que espere que `.SHC` declare "cuentas" en el texto se equivoca.
4. **Riesgo numérico en `--gravedad`**: no se valida (`0`, negativos o `9.81` —confundiendo `g` con `m/s²`— se aceptan). Un `--gravedad 9.81` produce gales 100× menores sin advertencia.
5. **Sobrescritura silenciosa** de `.1c1`/`.1g1`/`.SHG`/`.SHC` previos; sin `--force`.
6. **`parse_known_args` oculta erratas** (`--gale`, `-g`, `-o`): la conversión cae al modo cuentas/directorio por defecto y el usuario no lo sabe.
7. **Sin `try/except`**: un archivo inválido en un lote detiene todo con traza; sin resumen ni código diferenciado.
8. **Header Only sin señal**: solo `.SHG`/`.SHC`, salida `0`, sin advertencia.
9. **Extensión alfanumérica opaca**: `.aga` (canal 10 en gales) no es evidente; no hay tabla de correspondencia en el `--help` ni en la salida.
10. **Mezcla de fin de línea**: canales LF, cabeceras CRLF. Diferencias garantizadas contra la salida del `.exe`.
11. **Sin `--sin-shg`**: `exportar_kw2cnts` lo soporta, el CLI no lo expone; no se puede evitar la cabecera corta.
12. **`sumar_acq_offset` inaccesible**: quien necesite reproducir el offset de adquisición no tiene bandera.
13. **Precisión**: `%13.5f` en gal trunca a 5 decimales (~1e-5 gal); suficiente para PGA, insuficiente si se pretende reconstruir voltios por división.

---

## 9. Checklist de verificación

- [ ] `grep -n "^\s*def " kw2cnts.py` → 1 coincidencia (`main`), cubierta en §5.
- [ ] `grep -n "import\|from " kw2cnts.py` → 4 imports (incluye `GRAVEDAD_KW_GAL`), listados en §3.
- [ ] `grep -n "add_argument" kw2cnts.py` → 4 argumentos; contrastar con el docstring (`-N`, `-C1`, `-3` ausentes → §8.1).
- [ ] `python kw2cnts.py IN001.EVT` → genera `.1c1`, `.2c2`, `.3c3` **y** `.SHC`; cada `.NcN` contiene enteros.
- [ ] `python kw2cnts.py IN001.EVT -G` → genera `.1g1`, `.2g2`, `.3g3` **y** `.SHG`; valores en gal con 5 decimales.
- [ ] `python kw2cnts.py IN001.EVT -G --gravedad 981.0` reproduce exactamente la salida de `-G` sin `--gravedad` (mismo default).
- [ ] Comparar cuentas con `KW2CNTS32.exe` sobre el mismo `.EVT`: enteros idénticos; documentar diferencias de fin de línea.
- [ ] `python kw2cnts.py IN001.EVT -N -C1 -3` → **no** falla y produce salida idéntica a sin banderas (evidencia del silencio de `parse_known_args`).
- [ ] Un `.EVT` de 18 canales produce `.aga`/`.igi` (gales) y `.aca`/`.ici` (cuentas) sin colisión con `.SHG`/`.SHC`.
- [ ] Diagrama Mermaid de §2 renderiza sin errores.
