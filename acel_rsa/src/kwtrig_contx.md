---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kwtrig.py
temas: [kinemetrics, evt, trigger, sta_lta, umbral_threshold, filtro_iir, butterworth, scipy, pga_filtrado, kwtrig]
generado: 2026-12-05
---

# `kwtrig.py` — Contexto Técnico

> Replica `KWTRIG32.exe` (*Altus Trigger Scan Calculator*): filtra cada canal con el IIR de disparo A/B/C, asienta el filtro con el primer segundo y evalúa el algoritmo configurado (Threshold o STA/LTA) para informar picos, disparo y primer instante de disparo.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kwtrig.py`
**LOC**: 229 | **Lenguaje**: Python 3.9 | **Dependencias**: `argparse`, `dataclasses`, `pathlib`, `typing`, `numpy`, `scipy.signal` (`butter`, `lfilter`, `lfilter_zi`), `kinemetrics_evt` (módulo local)
**Tipo**: CLI con `main()` usable como `python kwtrig.py <archivo.EVT> [-D A|B|C] [-F] [-o <directorio>]`

---

## 1. Propósito y alcance

Reimplementación de **`KWTRIG.EXE` / `KWTRIG32.exe`** (*Altus Trigger Scan Calculator*). Es la utilidad de **verificación del criterio de disparo**: reproduce el camino de señal que usa el instrumento para decidir si un evento se registra.

Alcance real:

- Procesa **todos los canales de `registro.canales_seleccionados`** presentes en `registro.canales`.
- Convierte cuentas → voltios (`obtener_voltios`, sin sumar offset de adquisición), filtra y detecta.
- Algoritmo por canal según `ch.trigger_type`: `1` → **STA/LTA**; cualquier otro valor → **Threshold**.
- `-F/--solo-filtro` aplica el filtro y reporta el pico, pero **no** evalúa umbral (salida `Filter-Only`, `disparado=False`).
- Con `-o` escribe `<stem>.TRG`; sin `-o` solo imprime por consola.
- **No** escribe CSVs, no dibuja series, no reprocesa el `.EVT`, no recalcula votos ni ventanas de pre/post-evento. El docstring anuncia "opcionalmente una tabla CSV" que **no existe en el código** (ver §8).

---

## 2. Flujo

```mermaid
flowchart TD
    A["main()"] --> B["argparse: entrada, -D A|B|C, -F, -o"]
    B --> C["ejecutar_kwtrig(entrada, filtro_forzado, solo_filtro, directorio_salida)"]
    C --> D["leer_evt(ruta_evt) — motor kw_re"]
    D --> E["por cada num_ch de canales_seleccionados"]
    E --> F["evaluar_disparo_canal(ch, fs, bits_ad, filtro_forzado, solo_filtro)"]
    F --> G["cod_filt = forzado o mapa de ch.iir_filter (0=A,1=B,2=C)"]
    G --> H["ch.obtener_voltios(bits_ad) → serie en V"]
    H --> I["aplicar_filtro_disparo(serie, fs, cod_filt, asentar_con_10_frames=True)"]
    I --> J{"¿serie menor de 8 muestras o fs <= 0?"}
    J -- "sí" --> K["devuelve copia SIN filtrar"]
    J -- "no" --> L["butter(2, banda del filtro) + lfilter con zi escalado por DC inicial"]
    K --> M{"¿solo_filtro?"}
    L --> M
    M -- "sí" --> N["ResultadoDisparoCanal Filter-Only<br/>disparado=False, mascara todo False"]
    M -- "no" --> O{"¿ch.trigger_type == 1?"}
    O -- "sí" --> P["STA/LTA por suma acumulada<br/>mascara = ratio >= umbral_ratio<br/>primer segundo anulado"]
    O -- "no" --> Q["Threshold = frac * fullscale_v<br/>mascara = abs(filtrada) >= umbral"]
    P --> R["ResultadoDisparoCanal<br/>pico, disparado, t primero, n muestras"]
    Q --> R
    N --> R
    R --> S{"¿más canales?"}
    S -- "sí" --> E
    S -- "no" --> T{"¿directorio_salida?"}
    T -- "sí" --> U["mkdir + write_text(stem.TRG, latin-1)"]
    T -- "no" --> V["archivo_trg = None"]
    U --> W["return resultados, ruta"]
    V --> W
    W --> X["main imprime una línea por canal<br/>y [OK] si hay .TRG"]
    X --> Y["return 0"]
```

---

## 3. Dependencias

| Módulo / paquete | Uso concreto | Nota |
| :--- | :--- | :--- |
| `argparse` | Parser de `main()` | `-D` con `choices=["A","B","C"]`, `-F`, `-o`. |
| `dataclasses.dataclass` | `ResultadoDisparoCanal` | Contenedor por canal; incluye la serie filtrada y la máscara completas. |
| `pathlib.Path` | `mkdir`, directorio de salida, `write_text` | — |
| `typing.Dict`, `List`, `Optional`, `Tuple` | Anotaciones | `Dict` en `BANDAS_FILTRO_TRIG_HZ`. |
| `numpy` | `asarray`, `abs`, `max`, `mean`, `cumsum`, `arange`, `maximum`, `where`, `flatnonzero`, `zeros` | — |
| `scipy.signal` | `butter`, `lfilter`, `lfilter_zi` | Butterworth pasa-banda de **orden 2** en todos los casos. |
| `kinemetrics_evt` | `FILTROS_IIR_TRIGGER`, `InfoCanalEVT`, `RegistroEVT`, `leer_evt` | `FILTROS_IIR_TRIGGER` se importa pero **no se usa** (import muerto). |

Constante de módulo:

```python
BANDAS_FILTRO_TRIG_HZ: Dict[str, Tuple[float, float]] = {
    "A": (0.1, 12.5),
    "B": (0.1, 12.5),
    "C": (1.0, 25.0),
}
```

---

## 4. Contratos de datos

### 4.1 Entrada

`.EVT` leído con `leer_evt(ruta_evt)` (motor `kw_re` fijo). De `RegistroEVT`: `canales_seleccionados`, `canales`, `frecuencia_muestreo`, `bits_ad`, `ruta_archivo`, `station_id`, `numero_serie`.

De cada `InfoCanalEVT`: `numero_canal`, `chan_id`, `trigger_type`, `iir_filter`, `sta_seg`, `lta_seg`, `sta_lta_ratio`, `trigger_threshold`, `fullscale_v`, `cuentas_crudas`, `obtener_voltios(bits_ad)`.

### 4.2 Procesamiento

| Etapa | Regla exacta del código |
| :--- | :--- |
| Conversión | `cuentas * fullscale_v / (2^(bits_ad-1) * ganancia)` vía `obtener_voltios`; **sin** `offset_adq_cuentas`. |
| Guarda | Si `len(serie) < 8` **o** `fs <= 0`: se devuelve copia **sin filtrar** (el disparo se evalúa sobre la señal cruda). |
| Banda | `f_hi_eff = min(f_hi, 0.95*nyq)`; `f_lo_eff = max(0.01, min(f_lo, 0.5*f_hi_eff))`; `nyq = fs/2`. |
| Filtro | `butter(2, [f_lo_eff/nyq, f_hi_eff/nyq], btype="bandpass")` — orden 2, sin `fs=`, normalizado por Nyquist. |
| Asentamiento | `n_settle = min(len, max(1, round(fs)))` (1 s ≈ 10 frames de 0.1 s); `zi = lfilter_zi(b,a) * mean(serie[:n_settle])`. |
| Threshold | `frac = trigger_threshold` si > 0, si no `0.002`; `umbral_v = frac * fullscale_v`; `mascara = abs(filtrada) >= umbral_v`. |
| STA/LTA | `n_sta = max(1, round(sta_seg*fs))`, `n_lta = max(n_sta+1, round(lta_seg*fs))`; medias por suma acumulada; `ratio = sta/lta` (0 si `lta <= 1e-12`); `umbral_ratio = sta_lta_ratio` si > 0, si no `4.0`; `mascara = ratio >= umbral_ratio`; **primer segundo forzado a `False`**. |
| Disparo | `disparado = mascara.any()`; `t_primero = idx[0]/fs` (o `None` si `fs <= 0` aunque `disparado` sea `True`). |

### 4.3 Salida `.TRG`

| Propiedad | Valor observado en el código |
| :--- | :--- |
| Nombre | `<stem del .EVT>.TRG` en el directorio `-o`. |
| Codificación | `encoding="latin-1"`. |
| Terminadores | `"\n"`; en disco Windows → CRLF. |
| Cabecera | `KWTRIG32 (Python): <ruta>`, `Station: <sid>  S/N: <n>  Fs: <fs:0f> sps`, línea vacía. |
| Línea por canal | `Ch {n:2d} ({chan_id:4s}) \| Filtro={A\|B\|C} \| {algoritmo} \| Pico={pico:.6f} V \| Disparo={SI\|NO} (t={t:.3f} s\|N/A, n={muestras})` |
| `algoritmo` | Threshold: `Threshold ({frac*100:.3f}% FS = {umbral_v:.6f} V)`; STA/LTA: `STA/LTA ({sta:.1f}s/{lta:.0f}s, R={ratio:.1f})`; `-F`: `Filter-Only`. |

### 4.4 Trazabilidad con `KWTRIG32.exe`

Fuente declarada en el docstring: `KWHDRS.H` y `302219p.pdf` (bandas oficiales A/B/C y parámetros de disparo). El módulo reproduce la estructura del reporte de disparos, pero **no se verificó** la igualdad con el `.EXE` ni la equivalencia numérica de la salida filtrada (no se ejecutó ni el binario ni Python).

---

## 5. API

### 5.1 Resumen

| # | Símbolo | Firma literal | Retorno | Excepciones / efectos |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `ResultadoDisparoCanal` | `@dataclass class ResultadoDisparoCanal` con 11 campos (ver §5.2) | — | Construcción sin validación; expone `np.ndarray` mutables. |
| 2 | `aplicar_filtro_disparo` | `def aplicar_filtro_disparo(serie_v: np.ndarray, fs: float, codigo_filtro: str = "B", asentar_con_10_frames: bool = True) -> np.ndarray` | nueva `ndarray` float64 (filtrada, o copia si no aplica) | `ValueError` de `butter` si la banda calculada sale de `(0,1)`; `TypeError` si `serie_v` no es convertible. Sin E/S. |
| 3 | `evaluar_disparo_canal` | `def evaluar_disparo_canal(ch: InfoCanalEVT, fs: float, bits_ad: int = 24, filtro_forzado: Optional[str] = None, solo_filtro: bool = False) -> ResultadoDisparoCanal` | `ResultadoDisparoCanal` | Propaga las de `aplicar_filtro_disparo`; `KeyError`/`AttributeError` si `ch` no es `InfoCanalEVT`. Sin E/S. |
| 4 | `ejecutar_kwtrig` | `def ejecutar_kwtrig(ruta_evt: str \| Path, filtro_forzado: Optional[str] = None, solo_filtro: bool = False, directorio_salida: Optional[str \| Path] = None) -> Tuple[List[ResultadoDisparoCanal], Optional[Path]]` | `(resultados, ruta .TRG o None)` | `FileNotFoundError`, `ValueError` de `leer_evt`; `OSError`/`UnicodeEncodeError` al escribir. Escribe en disco si `directorio_salida` no es `None`. |
| 5 | `main` | `def main() -> int` | `0` | `SystemExit(2)` de argparse (choices); excepciones de `ejecutar_kwtrig` no capturadas. Imprime en stdout. |

### 5.2 Detalle

**1. `ResultadoDisparoCanal`** (`@dataclass`)
Campos y tipos: `numero_canal: int`, `chan_id: str`, `algoritmo: str`, `filtro: str`, `umbral_v: float`, `pico_filtrado_v: float`, `disparado: bool`, `tiempo_primer_disparo_s: Optional[float]`, `muestras_sobre_umbral: int`, `serie_filtrada_v: np.ndarray`, `mascara_disparo: np.ndarray`.
Retiene **la serie completa** filtrada y la máscara por canal: es el principal consumidor de memoria del módulo.

**2. `aplicar_filtro_disparo(serie_v, fs, codigo_filtro="B", asentar_con_10_frames=True)`
- `serie_v`: cualquier secuencia convertible a `float64`; se copia con `asarray` solo si hace falta.
- `codigo_filtro`: `A`, `B` o `C` (se aplica `.upper()`); cualquier otro valor cae a `(0.1, 12.5)`.
- `asentar_con_10_frames`: si `False`, `lfilter` sin condiciones iniciales.
- Devuelve siempre un array **nuevo** (nunca la vista original) — salvo en la guarda de tamaño, donde devuelve `datos.copy()`.
- No muta la entrada.

**3. `evaluar_disparo_canal(ch, fs, bits_ad=24, filtro_forzado=None, solo_filtro=False)`
- `mapa_cod = {0: "A", 1: "B", 2: "C"}`; `cod_filt = (filtro_forzado or mapa_cod.get(ch.iir_filter, "B")).upper()`.
- `pico_filtrado_v = max(|filtrada|)`; `0.0` si la serie está vacía.
- `solo_filtro=True`: retorno temprano con `mascara` de `False`, `umbral_v=0.0`, `disparado=False`.
- Threshold usa `umbral_ref = umbral_v` (voltios), **STA/LTA usa `umbral_ref = umbral_ratio` (adimensional)**: el campo `umbral_v` cambia de unidad según el algoritmo.

**4. `ejecutar_kwtrig(ruta_evt, filtro_forzado=None, solo_filtro=False, directorio_salida=None)`
- Itera `reg.canales_seleccionados`, saltando los que no existan en `reg.canales` (sin aviso).
- `fs=reg.frecuencia_muestreo`, `bits_ad=reg.bits_ad` (no configurables).
- Si `directorio_salida is not None`: `mkdir(parents=True, exist_ok=True)` y `write_text(..., encoding="latin-1")` en `<stem>.TRG` (sobrescritura silenciosa).
- Devuelve `(resultados, archivo_trg)`; `archivo_trg` es `None` cuando no se pidió archivo.

**5. `main()`**
- `argv`: `entrada`, `-D/--filtro {A,B,C}`, `-F/--solo-filtro`, `-o/--salida` (directorio).
- Reimprime por `stdout` **exactamente** el mismo formato de línea que el `.TRG`, y al final `[OK] <ruta>` si se escribió archivo.
- No hay línea de totales ni resumen de canales disparados.

---

## 6. Interfaz de línea de comandos

Salida de `--help` **reconstruida del parser** (no capturada en esta sesión):

```text
usage: kwtrig.py [-h] [-D {A,B,C}] [-F] [-o SALIDA] entrada

Equivalente Python de KWTRIG32.exe: filtros IIR A/B/C y detector Threshold / STA-LTA.

positional arguments:
  entrada               Archivo .EVT de entrada

options:
  -h, --help            show this help message and exit
  -D {A,B,C}, --filtro {A,B,C}
                        Forzar filtro IIR A/B/C
  -F, --solo-filtro     Solo aplicar filtro sin evaluar umbral
  -o SALIDA, --salida SALIDA
                        Directorio para guardar archivo .TRG
```

| Aspecto | Comportamiento |
| :--- | :--- |
| Posicionales | `entrada` (obligatorio). |
| `-D` | `choices` en **mayúsculas**: `-d b` o `-D b` son rechazados por argparse (código 2). |
| `-F` | Omite la evaluación de umbral; `algoritmo="Filter-Only"`. |
| `-o` | Directorio (se crea); el archivo es `<stem>.TRG`. Sin `-o` no hay archivo. |
| `stdout` | Una línea por canal con el mismo formato del `.TRG`; `[OK]` solo si hubo archivo. |
| Código 0 | Análisis completado (haya o no disparos). |
| Código 1 | Excepción no capturada: `.EVT` inexistente (`FileNotFoundError`), `.EVT` corrupto (`ValueError`), fallo de escritura. |
| Código 2 | Error de argparse (valor de `-D` fuera de `{A,B,C}`, bandera desconocida, falta `entrada`). |
| Archivo inexistente | `leer_evt` lanza `FileNotFoundError("No se encontró el archivo EVT: ...")`; traceback, sin `.TRG`. |
| `.EVT` sin canales | `resultados` vacío: `stdout` sin líneas y código 0 (sin aviso). |

---

## 7. Ejemplos de uso

```powershell
cd C:\Proyectos\rsa_sismologia\acel_rsa\src

# Deteccion con el filtro configurado en la cabecera del .EVT
python kwtrig.py "D:\EVT\20230101_034512.EVT"

# Forzar el filtro IIR C (1.0 - 25.0 Hz) y guardar el reporte junto al .EVT
python kwtrig.py "D:\EVT\20230101_034512.EVT" -D C -o "D:\EVT"

# Solo respuesta del filtro, sin umbral (pico filtrado por canal)
python kwtrig.py "D:\EVT\20230101_034512.EVT" -F

# Lote: un .TRG por archivo con el filtro B, en un directorio aparte
Get-ChildItem "D:\EVT\2023_01\*.EVT" | ForEach-Object { python kwtrig.py $_.FullName -D B -o "D:\SALIDAS\TRG" }

# Revisar canales que dispararon
Select-String -Path "D:\SALIDAS\TRG\*.TRG" -Pattern "Disparo=SI"
```

---

## 8. Riesgos, limitaciones y deuda técnica

1. **CSV inexistente**: el docstring anuncia "opcionalmente una tabla CSV" que el código no implementa. Deuda o documentación desactualizada.
2. **A y B son indistinguibles**: `BANDAS_FILTRO_TRIG_HZ["A"] == ["B"] == (0.1, 12.5)` y ambos usan el mismo `butter(2, ...)`. El módulo **no** reproduce la diferencia indicada en el docstring ("IIR B/CSM"), por lo que forzar `-D A` o `-D B` produce resultados idénticos.
3. **`umbral_v` polimórfico**: en STA/LTA guarda una **relación adimensional**, no voltios. Cualquier consumidor que use `ResultadoDisparoCanal.umbral_v` como tensión obtendrá un valor erróneo sin excepción.
4. **Guarda de tamaño silenciosa**: con `len(serie) < 8` o `fs <= 0` se evalúa el disparo sobre la señal **sin filtrar** y el reporte no lo advierte.
5. **`titulo` de filtro por defecto "B"**: si `ch.iir_filter` trae un código fuera de `{0,1,2}`, se usa silenciosamente `B`.
6. **Doble filtrado conceptual**: el filtro se aplica en Python al canal completo, no se replica el procesamiento por frames del firmware; la equivalencia con el disparo real del instrumento **no está verificada**.
7. **Asentamiento ≠ 10 frames**: `n_settle` es 1 s (`round(fs)`), no literalmente 10 frames; coincide solo si el frame Altus es de 0.1 s. Con frames distintos el comentario del código es inexacto.
8. **Umbral por defecto 0.002** (0.2 % FS) cuando `trigger_threshold <= 0`: valor mágico sin cita documental en el código.
9. **`mascara[:round(fs)] = False`** descarta el primer segundo de STA/LTA, pero ese primer segundo **sí** cuenta en `n` y en el pico; el reporte no separa ambos efectos.
10. **`fs = 0`**: `disparado` puede ser `True` con `tiempo_primer_disparo_s = None` y `t=N/A` en el reporte, situación no señalizada.
11. **Memoria**: `ResultadoDisparoCanal` retiene serie filtrada + máscara por canal; en 18 canales × cientos de miles de muestras el consumo es alto y los resultados se guardan todos antes de escribir el `.TRG`.
12. **`FILTROS_IIR_TRIGGER` importado y no usado** (import muerto); el nombre del filtro se codifica con un `dict` local duplicado.
13. **Sin `try/except`** en `main()`: un `.EVT` corrupto aborta el lote completo de un `ForEach-Object`.
14. **`chan_id:4s` y `numero_canal:2d`** son anchos mínimos: identificadores largos desalinean las columnas del `.TRG` y de la consola.
15. **Codificación `latin-1`** en el `.TRG`: identificadores fuera de Latin-1 fallan al escribir.

---

## 9. Checklist de verificación

- [ ] `python kwtrig.py --help` lista `-D {A,B,C}`, `-F`, `-o` y termina con código 0.
- [ ] Sin `-o`: `stdout` contiene una línea `Ch` por canal y **no** aparece ningún `.TRG`.
- [ ] Con `-o`: el `.TRG` contiene las 3 líneas de cabecera + una línea por canal, idénticas a las de consola.
- [ ] `-D C` cambia `Filtro=` a `C` y `-D A` produce resultados **idénticos** a `-D B` (confirma el hallazgo §8.2).
- [ ] `-F`: todas las líneas muestran `Filter-Only` y `Disparo=NO`.
- [ ] Canal `trigger_type=1`: línea `STA/LTA (x.xs/yy s, R=n.n)`.
- [ ] Canal `trigger_type=0`: línea `Threshold (x.xxx% FS = n.nnnnnn V)`.
- [ ] Serie de menos de 8 muestras: no hay excepción y el pico corresponde a la señal sin filtrar.
- [ ] `.EVT` inexistente: traceback y código 1.
- [ ] `-D b` (minúscula) → código 2 de argparse.
- [ ] Contraste numérico contra `KWTRIG32.exe` (pendiente; el `.EXE` no se ejecutó) y contra el umbral grabado por el instrumento.
- [ ] Cobertura de definiciones: 5/5 símbolos (4 `def` + `ResultadoDisparoCanal`; 6 coincidencias de grep por el decorador `@dataclass`).
