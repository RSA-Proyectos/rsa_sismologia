---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kwphf.py
temas: [kinemetrics, evt, altus, kwphf, cabecera_hdr, cli, envoltorio, ingenieria_inversa]
generado: 2026-12-05
---

# `kwphf.py` — Contexto Técnico

> Envoltorio CLI mínimo que reproduce `KWPHF32.exe` / `KWPHF.EXE`: extrae la cabecera completa de un `.EVT` Kinemetrics y la escribe como `.HDR` legible.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kwphf.py`
**LOC**: 32 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `pathlib`, `sys` (stdlib) + `kinemetrics_evt` (local: `exportar_kwphf`)
**Tipo**: CLI con `main()`

---

## 1. Propósito y alcance

Traducir a Python la utilidad de consola Kinemetrics `KWPHF32.exe` (16 bits, MS-DOS/Win16), que imprime la cabecera Altus de un archivo de evento `.EVT`. El módulo **no implementa lógica de parsing**: delega todo en `kinemetrics_evt.exportar_kwphf()`, que a su vez usa el lector de ingeniería inversa `leer_evt()` (motor por defecto `"kw_re"`).

Alcance real del archivo:

* Define **una sola función**, `main()`, con 6 líneas efectivas de lógica.
* Declara dos argumentos: la ruta del `.EVT` (posicional, obligatorio) y `-O/--salida` (directorio de destino opcional).
* Genera exactamente **un** artefacto: `<stem>.HDR` en texto `latin-1`.
* No lee, no valida y no transforma muestras; no toca `.001`/`.002`/`.003` ni `.SHD`.

Fuera de alcance (no implementado aquí): selección de canales, modo verboso, lectura con motor `obspy`, impresión de la cabecera a `stdout` (el original la muestra en pantalla; esta versión solo escribe archivo y anuncia la ruta).

---

## 2. Flujo

```mermaid
flowchart TD
    A["argv o sys.argv"] --> B["argparse: archivo_evt, -O/--salida"]
    B --> C["parse_known_args: descarta desconocidos"]
    C --> D["Path(args.archivo_evt)"]
    D --> E["exportar_kwphf(ruta_evt, directorio_salida, motor='kw_re')"]
    E --> F["leer_evt: RegistroEVT en memoria"]
    F --> G["generar_texto_hdr(prefijo='KWPHF')"]
    G --> H["mkdir parents exist_ok del directorio destino"]
    H --> I["escritura stem.HDR en latin-1"]
    I --> J["print KWPHF-PY Generado: ruta"]
    J --> K["return 0"]
```

Secuencia exacta (líneas 18–28):

1. `argparse.ArgumentParser(description=...)`.
2. `add_argument("archivo_evt")` y `add_argument("-O", "--salida", default=None)`.
3. `args, _desconocidos = parser.parse_known_args(argv)` — **los argumentos no reconocidos se descartan en silencio**.
4. `exportar_kwphf(Path(args.archivo_evt), directorio_salida=args.salida)`.
5. `print(f"[KWPHF-PY] Generado: {archivo_hdr}")`.
6. `return 0`.

No hay `try/except`: cualquier fallo del lector sube como traza no capturada (ver §6).

---

## 3. Dependencias

| Dependencia | Tipo | Uso concreto |
|---|---|---|
| `argparse` | stdlib | Parseo de `argv`. |
| `pathlib.Path` | stdlib | Conversión del argumento a ruta. |
| `sys` | stdlib | `sys.exit(main())` en el bloque `__main__`. |
| `kinemetrics_evt.exportar_kwphf` | local (`acel_rsa/src/kinemetrics_evt.py:1190`) | Toda la conversión `.EVT` → `.HDR`. |

Dependencias transitivas relevantes (no importadas aquí): `kinemetrics_evt` importa `numpy` a nivel de módulo, y `leer_evt()` puede usar `obspy` solo si se le pasa `motor="obspy"` (este CLI nunca lo hace).

---

## 4. Contratos de datos

### Entrada

* Archivo binario Kinemetrics `.EVT` (Altus / Etna / K2 / Mt. Whitney / QDR).
* Cabecera de **12 canales** (2040 B / `0x7F8`, versiones 100/110/130/140) o de **18 canales** (2736 B / `0xAB0`, versiones 120/150). Cualquier otro tamaño de cabecera produce `ValueError` en `leer_evt()`.
* Endianness declarada por el byte de orden del TAG (`1` → big-endian, otro → little-endian).
* Puede ser un archivo *Header Only* (`solo_cabecera=True`): el `.HDR` se genera igual, porque `exportar_kwphf` no consulta ese indicador.

### Salida

* Un único archivo `<stem>.HDR`, donde `<stem>` es `reg.ruta_archivo.stem` (el nombre del `.EVT` sin extensión).
* Directorio: `-O/--salida` si se indica; si no, `reg.ruta_archivo.parent`. El directorio se crea con `mkdir(parents=True, exist_ok=True)`.
* Codificación `latin-1` (`write_text(..., encoding="latin-1")`); al no fijar `newline`, en Windows los `\n` se traducen a `CRLF`.
* Contenido (generado por `generar_texto_hdr`, líneas 975–1064 de `kinemetrics_evt.py`), en este orden:

| Bloque | Líneas / formato |
|---|---|
| Cabecera de procedencia | `KWPHF: <ruta_evt>   <MM/DD/YYYY HH:MM>` (hora de generación, `datetime.now()`) |
| Identificación | `Altus Header, Version. <v>,  S/N <serie>`, `<instrumento>  Stn: <station_id>  Site: <site_id>` |
| Canales | ` <max_canales>  channel unit, <num_canales_grabados> channel(s) selected:  <lista 2-espaciada>`, ` Channel(s) triggered:  <lista>`, `Comment: ...`, `UserCodes:   0  0  0  0` |
| Estado | `Main battery: X.XXV, charging/discharging, minimum alarm voltage: 12.0V`, `<bits_ad> bit A/D with group delay: 0 msec`, `Temperature:  X.X deg.C` |
| Tiempos | `Event Start Time:` / `Event Trigger Time:` con formato `M/D/YYYY (doy) HH:MM:SS.mmm` |
| Muestreo | `Samples per second:  <int(round(fs))>`, `Duration:  X.XXX seconds, N frames`, `Pre-event:  N seconds.`, `Post event:  N seconds.` |
| Geolocalización | `Instrument latitude: %.6f Degrees North`, `longitude: %.6f Degrees East`, `elevation: <int> Meters relative sea level.` |
| Estadísticas por canal | `Ch` + columnas `%20d`; `MaxPeak:` `%16.7fV` + `at seconds:` `%12.3f`; `MinPeak:` idem; `Mean:` `%16.7fV`; `AcqOffset:` `%14.7fV` |
| Metadatos por canal | `Chan ID:` `%>16s`, `Sensors:` `%>16s`, `Gain:` `%14d`, `Fullscale` `%13.2fV`, `Sensitivity:` `%11.4fV/g`, `Damping:` `%14.4f`, `NatFreq:` `%12.2fHz` |
| Advertencias | Bloque `Advertencias de lectura:` + una línea `  - <adv>` por elemento, **solo si `registro.advertencias` no está vacío** |
| Cierre | `GPS Status: <texto>`, `End Altus <instrumento> Header S/N <serie>, <ruta_evt>`, línea vacía |

* Unidades: `V` (voltios, convertidos con `factor_cuentas_a_voltios(bits_ad)`), `deg.C`, `Meters`, `seconds`, `Hz`, `V/g`.
* **Sin unidades**: se escribe `0.00V` y `0.00 V/g` cuando los campos de cabecera son cero, sin distinguir "dato ausente" de "dato real cero".

### Equivalencia con `KWPHF32.exe` / `KWPHF.EXE`

| Aspecto | `KWPHF32.exe` original | Este envoltorio |
|---|---|---|
| Artefacto | `.HDR` (y volcado de cabecera a pantalla) | Solo `.HDR`; `stdout` únicamente anuncia la ruta |
| Prefijo de la primera línea | `KWPHF` | `KWPHF` (fijado en `exportar_kwphf`, `prefijo="KWPHF"`) |
| Marca de tiempo | Hora de ejecución | `datetime.now()` con formato `%m/%d/%Y %H:%M` |
| Canales soportados | 12 y 18 según versión | 12 y 18 (heredado del lector) |
| Bloque `Advertencias de lectura` | No documentado en el código | Presente en Python; no se sabe si el original lo imprime — **no documentado en el código** |
| Byte a byte | Referencia | **No verificado en este repositorio**; el código declara "compatible con KWPHF32.exe" pero no incluye prueba de igualdad binaria |

---

## 5. API

Única definición del archivo (no hay clases, constantes ni funciones auxiliares):

| Firma literal | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|
| `def main(argv: list[str] | None = None) -> int:` (línea 18) | `argv`: lista de argumentos estilo `sys.argv[1:]`; `None` (defecto) hace que `argparse` lea `sys.argv[1:]`. | `0` siempre, si no hubo excepción. | No captura ninguna. Propagables desde `exportar_kwphf`/`leer_evt`: `FileNotFoundError` (archivo inexistente), `ValueError` (TAG truncado, cabecera de longitud ≠ 2040/2736, `dataLength != 0`), `OSError`/`PermissionError` de escritura. `SystemExit(2)` si `argparse` aborta (p. ej. falta el posicional). | Crea el directorio de salida si falta; **sobrescribe** `<stem>.HDR` sin aviso; escribe en `stdout` una línea. |

No existen funciones privadas, `dataclass`, ni constantes en `kwphf.py`. El bloque `if __name__ == "__main__": sys.exit(main())` no es una función y no altera el contrato.

---

## 6. Interfaz de línea de comandos

Uso declarado en el docstring del módulo (líneas 5–7):

```
python kwphf.py IN001.EVT [-O dir_salida]
```

Argumentos reales:

| Argumento | Tipo | Default | `help` literal |
|---|---|---|---|
| `archivo_evt` | posicional, `str` | — (obligatorio) | `Ruta al archivo .EVT de Kinemetrics.` |
| `-O`, `--salida` | opción, `str` | `None` | `Directorio de salida (por defecto el del .EVT).` |

Comportamiento del parser:

* `parse_known_args` → opciones/posicionales extra **se ignoran sin mensaje** (p. ej. `python kwphf.py A.EVT B.EVT` procesa solo `A.EVT`; `python kwphf.py A.EVT --salidaX` no falla).
* `-h/--help` sí funciona (lo añade `argparse`).

Salida por `stdout` (una sola línea, formato exacto):

```
[KWPHF-PY] Generado: <ruta absoluta o relativa del .HDR tal como la construye pathlib>
```

Códigos de salida:

| Código | Situación |
|---|---|
| `0` | `.HDR` escrito correctamente (`return 0`). |
| `1` | Traza no capturada (archivo inexistente, EVT inválido, error de E/S). Es el código que Python asigna a una excepción no controlada; el módulo **no** lo gestiona. |
| `2` | `argparse` aborta (falta `archivo_evt` u opción mal formada). |

No hay `logging`, ni `--quiet`, ni `--verbose`, ni bandera para elegir motor de lectura (`kw_re`/`obspy`).

---

## 7. Ejemplos de uso

```powershell
# Cabecera en el mismo directorio del .EVT
python kwphf.py C:\datos\IN001.EVT
# -> [KWPHF-PY] Generado: C:\datos\IN001.HDR

# Directorio de salida explícito (se crea si no existe)
python kwphf.py IN001.EVT -O C:\salidas\hdr
# -> [KWPHF-PY] Generado: C:\salidas\hdr\IN001.HDR

# Forma larga
python kwphf.py IN001.EVT --salida .\tmp

# Llamada programática (sin tocar sys.argv)
python -c "import kwphf; raise SystemExit(kwphf.main(['IN001.EVT','-O','out']))"
```

Uso típico en el flujo RSA: verificar versión de cabecera, `S/N`, número de canales y estado de batería/GPS antes de procesar un lote `.EVT`; y contrastar el `.HDR` generado por `KW2ASC32.exe -H` con el de este CLI.

---

## 8. Riesgos, limitaciones y deuda técnica

1. **`-O` no valida la ruta**: se acepta cualquier cadena; un `-O` que apunte a un archivo existente provoca `FileExistsError`/`NotADirectoryError` sin mensaje amigable (traza completa).
2. **Sin manejo de excepciones**: la ausencia de `try/except` implica trazas de varias líneas en `stderr` y código `1`. El envoltorio tampoco traduce los mensajes del lector al español ni al estilo de `KWPHF32.exe` (`No se encontró el archivo EVT: ...`).
3. **Sobrescritura silenciosa** de `<stem>.HDR` preexistente (sin `--force`, sin respaldo).
4. **Salida no determinista**: `generar_texto_hdr` inserta `datetime.now()`, por lo que dos ejecuciones sobre el mismo `.EVT` difieren en la primera línea. Impide comparaciones byte a byte en pruebas de regresión (habría que normalizar esa línea).
5. **`parse_known_args` silencia erratas**: `--salid` o `-o` (minúscula, usada por `ssa2asc.py`/`ssa2evt.py`) se ignoran y el `.HDR` cae en el directorio del `.EVT`, aparentando éxito.
6. **Bandera muerta vs. utilidad original**: `KWPHF32.exe` puede volcar la cabecera a pantalla; aquí solo se escribe archivo, sin opción `--stdout`.
7. **Motor no seleccionable**: no existe bandera para `motor="obspy"`, útil para diagnosticar discrepancias del lector `kw_re`.
8. **Acoplamiento a formato de texto**: el ancho de columnas está codificado en `generar_texto_hdr` (`%20d`, `%16.7f`, etc.); cualquier cambio ahí altera este CLI sin tocar `kwphf.py`. Los `.HDR` no son un formato de intercambio estable.
9. **Acentos y `latin-1`**: si en el futuro `generar_texto_hdr` emite caracteres fuera de `latin-1` (p. ej. `≥`, `°` sí entra), `write_text` lanzará `UnicodeEncodeError`. Hoy las cadenas son ASCII/latin-1.
10. **`return 0` incondicional**: un `.EVT` *Header Only* y un `.EVT` completo devuelven el mismo código; no hay señal para distinguirlos.
11. **Documentación**: el docstring promete "uso compatible" con `KWPHF32.exe`, pero no se documenta en el código el mapeo exacto de columnas ni se incluye un `.HDR` de referencia en el repositorio.

---

## 9. Checklist de verificación

- [ ] `grep -n "^\s*def " kwphf.py` → exactamente 1 coincidencia (`main`), cubierta en §5.
- [ ] `grep -n "import\|from " kwphf.py` → 4 imports, todos en §3.
- [ ] `python kwphf.py` sin argumentos → `argparse` muestra usage y termina con código `2`.
- [ ] `python kwphf.py NO_EXISTE.EVT` → `FileNotFoundError` con el texto `No se encontró el archivo EVT: ...`, código `1`.
- [ ] `python kwphf.py IN001.EVT` → imprime `[KWPHF-PY] Generado: ...\IN001.HDR` y el archivo existe, no vacío.
- [ ] `python kwphf.py IN001.EVT -O out_nuevo` → se crea `out_nuevo\` y el `.HDR` cae allí.
- [ ] El `.HDR` abre correctamente como `latin-1` y contiene las líneas `Event Start Time:`, `Samples per second:` y `End Altus ... Header`.
- [ ] Comparar el `.HDR` de `KW2ASC32.exe -H` contra este: diferencias esperadas solo en la marca de tiempo y, si aplica, en el bloque de advertencias.
- [ ] Repetir con un `.EVT` de 18 canales (cabecera 2736 B) y con un archivo *Header Only*: no debe lanzar excepción.
- [ ] Diagrama Mermaid de §2 renderiza sin errores (sin paréntesis ni comillas conflictivas).
