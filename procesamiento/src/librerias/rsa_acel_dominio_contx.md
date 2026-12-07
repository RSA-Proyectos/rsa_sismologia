---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/procesamiento_acel.py
temas: [acelerograma, correccion_linea_base, spline_rsa, boore_bommer, butterworth, espectro_fourier, espectro_respuesta, newmark_beta, intensidad_arias, duracion_d5_95, peer_at2, exportadores]
generado: 2026-12-05
---
# `procesamiento_acel.py` — Contexto Técnico

> Motor numérico de acelerogramas de Acel-RSA: corrección de línea base, filtrado, espectros (Fourier y respuesta Newmark-Beta), métricas de intensidad y exportadores de texto/PEER.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\procesamiento_acel.py`
**LOC**: 653 | **Lenguaje**: Python 3.9 | **Dependencias**: `numpy`, `scipy.signal`, `obspy` (import diferido a `Trace`), `kinemetrics_evt` (`GRAVEDAD_CUENCA_GAL`, `GRAVEDAD_ESTANDAR_GAL`), `dataclasses`, `pathlib`, `typing`
**Tipo**: biblioteca importable

## 1. Propósito y alcance

El módulo concentra toda la matemática de procesamiento acelerográfico que en la suite original estaba repartida en scripts MATLAB (`IntegralNumerica.m`, `corregirlineabasecons` dentro de `GrafAcelFil.m`, `Correccion.m`, `FiltroButterworth.m`, `EspFourier.m`, `response_spectra.m`). Es una biblioteca pura de cómputo: **no** abre archivos `.EVT`/`.mseed`, **no** dibuja, **no** genera PDF y **no** decide qué método de corrección corresponde (esa política vive en `app_acel_rsa.py`, que implementa el `ADR-010`).

Cubre cinco responsabilidades:

1. **Integración numérica** trapezoidal acumulada, base de toda la cadena aceleración → velocidad → desplazamiento.
2. **Cuatro estrategias de línea base**: media constante, polinomial cúbica (algoritmo de tesis), Boore & Bommer (2005) y Spline RSA 2.5 s (método operativo por defecto).
3. **Filtrado Butterworth** con cinco modos y opción de fase cero.
4. **Análisis espectral**: espectro de amplitud unilateral de Fourier (más densidad espectral de energía) y espectro de respuesta elástico por Newmark-Beta.
5. **Métricas de intensidad** (PGA/PGV/PGD, Arias, D5-95, RMS) y **exportadores** CSV/TXT y PEER NGA `.AT2`.

Fuera de alcance (no lo hace este módulo): lectura binaria Kinemetrics, normalización de unidades de instrumento, conversión `cuentas → gal` (la hace `kinemetrics_evt.ChanEVT.obtener_en_unidades`), gráficos, paginación de reportes y validación de que el `fs` recibido sea el real de la instrumentación.

## 2. Arquitectura y flujo

El módulo es plano: 3 dataclasses de resultado y 13 funciones de nivel de módulo, sin estado global. El flujo típico lo orquesta `app_acel_rsa.py::_recalcular_y_dibujar` (`app_acel_rsa.py:583`).

```mermaid
flowchart TD
    A["Vector de aceleracion + dt"] --> B{"n >= 8 y dt > 0 solo spline y Boore"}
    B -- "No" --> C["corregir_linea_base_constante<br/>resta de media + doble integral"]
    B -- "Si" --> D{"Metodo de linea base"}
    D -- "Estandar RSA ADR-010" --> E["corregir_linea_base_spline_rsa<br/>Obspy detrend spline orden 5<br/>dspline = round 2.5 * fs en las 3 etapas"]
    D -- "Boore and Bommer" --> F["corregir_linea_base_boore<br/>media pre-evento + Tukey + zero-padding<br/>+ Butterworth sosfiltfilt + integral"]
    D -- "Sin correccion" --> G["integracion_numerica directa"]
    E --> H["a_proc, v_proc, d_proc"]
    F --> H
    G --> H
    C --> H
    H --> I["calcular_metricas_acelerograma"]
    H --> J["espectro_fourier"]
    H --> K["espectro_respuesta_newmark"]
    I --> L["MetricasAcelerograma"]
    J --> M["ResultadoEspectroFourier"]
    K --> N["ResultadoEspectroRespuesta"]
    L --> O["Exportadores"]
    M --> O
    N --> O
    O --> P["guardar_ascii_acelerograma<br/>CSV o TXT"]
    O --> Q["guardar_espectro_texto<br/>CSV o TXT"]
    O --> R["guardar_formato_peer_at2<br/>.AT2 en g"]
    O --> S["reporte_pdf_acel.generar_pdf_completo"]
    T["leer_ascii_acelerograma"] --> A
    U["filtro_butterworth<br/>no usado por la app"] -.-> H
    V["corregir_linea_base_cubica<br/>no usado por la app"] -.-> H
```

Notas del diagrama:

* Las aristas punteadas (`filtro_butterworth`, `corregir_linea_base_cubica`) son funciones **públicas pero sin llamadores** dentro de `acel_rsa/src` (verificado con grep: solo aparecen en este archivo). El `ADR-010` excluye el filtrado en la ruta operativa, por eso `filtro_butterworth` quedó fuera del flujo de la app.
* `corregir_linea_base_constante` **nunca** se invoca directamente desde la app: solo actúa como *fallback* interno de `corregir_linea_base_cubica`, `corregir_linea_base_boore` y `corregir_linea_base_spline_rsa` cuando la señal es demasiado corta o `dt <= 0`.
* La ruta "Sin corrección" del `ADR-010` no usa ninguna función de corrección: la app integra con `integracion_numerica` directamente (`app_acel_rsa.py:601`).

## 3. Dependencias

| Dependencia | Tipo | Uso concreto en el módulo |
| :--- | :--- | :--- |
| `numpy` (`np`) | externa obligatoria | Todo el álgebra: `asarray`, `arange`, `cumsum`, `trapz`, `fft`, `linalg.solve`, `clip`, `searchsorted`, `maximum`, `pad` |
| `scipy.signal` | externa obligatoria | `signal.windows.tukey`, `signal.butter`, `signal.sosfiltfilt`, `signal.lfilter` |
| `obspy` (`Trace`) | externa **diferida** | Importada **dentro** de `corregir_linea_base_spline_rsa` (`L215`), no en la cabecera. Si ObsPy no está instalado, el módulo importa igual y solo falla al llamar esa función |
| `kinemetrics_evt` | interna del proyecto | `GRAVEDAD_CUENCA_GAL = 978.2158014` y `GRAVEDAD_ESTANDAR_GAL = 980.665` (valores definidos en `kinemetrics_evt.py:36-37`) |
| `dataclasses.dataclass` | stdlib | Las 3 clases de resultado |
| `pathlib.Path` | stdlib | Entrada/salida de archivos en `leer_ascii_acelerograma` y los tres exportadores |
| `typing` (`Dict`, `Optional`, `Tuple`) | stdlib | Anotaciones; el módulo usa `from __future__ import annotations`, por lo que las anotaciones no se evalúan en runtime |

**Estilo de importación**: el módulo usa importación **plana** (`from kinemetrics_evt import ...`), no relativa de paquete. Funciona porque `app_acel_rsa.py` inserta `DIR_SRC` en `sys.path` (`app_acel_rsa.py:46-48`). Consecuencia: `procesamiento_acel` **no** se puede importar como `acel_rsa.src.procesamiento_acel` sin añadir `src` al `sys.path`.

**Dependientes** (quién lo importa):

* `acel_rsa/src/app_acel_rsa.py:73-87` → `MetricasAcelerograma`, `ResultadoEspectroFourier`, `ResultadoEspectroRespuesta`, `calcular_metricas_acelerograma`, `corregir_linea_base_boore`, `corregir_linea_base_spline_rsa`, `espectro_fourier`, `espectro_respuesta_newmark`, `guardar_ascii_acelerograma`, `guardar_espectro_texto`, `guardar_formato_peer_at2`, `integracion_numerica`, `leer_ascii_acelerograma`.
* `acel_rsa/src/reporte_pdf_acel.py:35-39` → solo las tres dataclasses.

## 4. Contratos de datos y unidades

### 4.1 Convenciones de entrada

* **Aceleración**: `np.ndarray` 1-D, se fuerza `np.asarray(..., dtype=np.float64).ravel()` en cada función (una matriz 2-D se aplana silenciosamente, en orden C). No hay validación de `NaN`/`Inf`: se propagan sin aviso.
* **Unidad de aceleración**: el módulo es **agnóstico**; opera en la unidad que reciba. En la práctica la app alimenta `gal` (cm/s²) por defecto, pero el combo `cmb_unidad` ofrece `gal`, `g`, `m/s2`, `V`, `cuentas` (`app_acel_rsa.ui:79-84`). `V` y `cuentas` son unidades de **instrumento**, no físicas: las métricas derivadas (PGV, PGD, Arias) pierden sentido físico en esos modos, y el código **no lo advierte**.
* **Tiempo**: siempre en **segundos**, siempre **uniforme**, siempre **base 0**: `integracion_numerica` genera `np.arange(n) * dt` (`L79`) e ignora cualquier eje de tiempo previo.
* **`dt`**: intervalo de muestreo en s; `fs = 1/dt`. Se asume `dt > 0` (varias funciones lo comprueban, `integracion_numerica` **no**).
* **Frecuencias**: Hz. **Períodos**: s. **Amortiguamiento**: en la API pública de este módulo es **fracción** (0.05 = 5 %); la UI captura **porcentaje** y divide por 100 (`app_acel_rsa.py:613`).
* **Salida de los integradores**: tuplas de `np.ndarray` `float64` 1-D de la **misma longitud** que la señal de entrada.
* **Archivos**: rutas `str | Path`; los exportadores aceptan cualquier extensión, pero solo `.csv` (case-insensitive) cambia el separador a coma.

### 4.2 Unidades reportadas por las métricas

`calcular_metricas_acelerograma` traduce la clave de unidad a etiquetas legibles (`L460-468`):

| Clave (`unidad_acel`, sin distinguir mayúsculas) | `unidad_acel` | `unidad_vel` | `unidad_desp` |
| :--- | :--- | :--- | :--- |
| `gal` | `gal (cm/s²)` | `cm/s` | `cm` |
| `g` | `g` | `g·s` | `g·s²` |
| `m/s2` | `m/s²` | `m/s` | `m` |
| `v` | `V` | `V·s` | `V·s²` |
| `cuentas` | `cuentas` | `cuentas·s` | `cuentas·s²` |
| cualquier otra | la clave tal cual | `<clave>·s` | `<clave>·s²` |

La **Intensidad de Arias** se reporta siempre en `m/s` (aceleración convertida a m/s², ver §7.7), independientemente de la unidad de entrada.

### 4.3 Constantes con su valor literal

| Constante / literal | Valor | Ubicación | Significado |
| :--- | :--- | :--- | :--- |
| `GRAVEDAD_CUENCA_GAL` | `978.2158014` | importada de `kinemetrics_evt.py:37` | Gravedad local de Cuenca (cm/s²), según `GRAVEDAD EN CUENCA.txt` |
| `GRAVEDAD_ESTANDAR_GAL` | `980.665` | importada de `kinemetrics_evt.py:36` | Gravedad estándar (cm/s²); solo se usa si `gravedad_gal <= 0` |
| `ventana_spline_s` | `2.5` | `L208` (default) | Ventana del spline en s (ADR-010) |
| `dspline` | `max(10, round(2.5 * fs))` | `L222` | Nodos del spline en muestras; **nunca** por debajo de 10 |
| orden del spline | `5` | `L227` | Grado del polinomio spline de ObsPy |
| `pre_evento_s` | `5.0` | `L161` (default) | Ventana pre-evento para la media DC de Boore |
| `f_corte_inf_hz` | `0.08` | `L162` (default) | Frecuencia de corte inferior Boore |
| `orden` (Boore y Butterworth) | `4` | `L164`, `L244` | Orden del Butterworth |
| `porcentaje_taper` | `0.05` | `L165` (default) | Fracción de taper **por extremo** → `alpha = 2*0.05 = 0.1` en `tukey` (`L185`) |
| factor de padding | `1.5 * orden / f_inf * fs` | `L191` | Muestras de zero-padding en Boore |
| tope de padding | `max(n, round(30*fs))` | `L191` | Cota superior del padding |
| `f_inf_hz` / `f_sup_hz` (Butterworth) | `0.1` / `25.0` | `L245-246` | Corte por defecto del pasa-banda |
| factor de amplitud P1 | `2.0` | `L324` | Duplicación de bins interiores |
| divisor de densidad espectral | `2π · fs · L` | `L328` | Denominador de `E` |
| `gamma` (Newmark) | `0.5` | `L383` | Coeficiente de integración, fijo (no parametrizable) |
| `beta` (Newmark) | `0.25` si `dt > 0.005`, si no `1/6` | `L384` | Aceleración promedio vs. lineal |
| umbral de `beta` | `0.005` s | `L384` | Frontera de 5 ms |
| malla de períodos | `0.05 … 3.0` paso `0.05` → **60 puntos** | `L353-355`, `L381` | Valores por defecto |
| paso mínimo de período | `0.005` s | `L380` | `paso = max(0.005, dt_periodo)` |
| `t_min` mínimo | `0.01` s | `L378` | Clamp inferior |
| umbrales D5-95 | `0.05` y `0.95` | `L501-502` | Fracciones de la curva de Husid |
| Arias | `π / (2 · g)` | `L497` | Con `g` en m/s² |
| columnas PEER | `5` por línea, `{val:15.7E}` | `L650-652` | Formato `.AT2` |
| precisión series | `{t:.5f}`, `{a:.6f}` | `L596` | TXT/CSV de series |
| precisión espectro | `{T:.4f}`, `{Sa:.6f}` | `L625` | TXT/CSV de espectro |

## 5. API — Clases

Las tres son `@dataclass` **sin** `__post_init__`, **sin** validaciones, **sin** propiedades y **sin** métodos propios: solo el `__init__`/`__repr__`/`__eq__` generados. No convierten unidades ni verifican longitudes coherentes.

### 5.1 `ResultadoEspectroFourier` (`L25-32`)

Contenedor del análisis espectral de Fourier (equivalente a `EspFourier.m`).

| Campo | Tipo | Unidad | Descripción |
| :--- | :--- | :--- | :--- |
| `frecuencias_hz` | `np.ndarray` | Hz | Eje de frecuencias unilaterales, **incluye DC** en el índice 0: `fs * arange(L//2 + 1) / L` |
| `amplitud_p1` | `np.ndarray` | unidad de la aceleración | Espectro de amplitud unilateral `P1` (`\|FFT\|/L`, bins interiores ×2) |
| `densidad_energia` | `np.ndarray` | (unidad·s)²/Hz, no normalizado | `2·\|FFT\|²/(2π·fs·L)` |
| `frecuencia_predominante_hz` | `float` | Hz | Frecuencia del máximo de `amplitud_p1` **excluyendo DC**; `0.0` si no hay datos |
| `amplitud_maxima` | `float` | unidad de la aceleración | `amplitud_p1` en `frecuencia_predominante_hz`; `0.0` si no hay datos |

### 5.2 `ResultadoEspectroRespuesta` (`L35-46`)

Contenedor del espectro de respuesta elástico Newmark-Beta.

| Campo | Tipo | Unidad | Descripción |
| :--- | :--- | :--- | :--- |
| `periodos_s` | `np.ndarray` | s | Malla de períodos naturales (60 puntos por defecto) |
| `spa` | `np.ndarray` | igual a `aceleracion` | Pseudo-aceleración `ω²·Sd` |
| `spv` | `np.ndarray` | igual a `aceleracion`·s | Pseudo-velocidad `ω·Sd` |
| `sd` | `np.ndarray` | igual a `aceleracion`·s² | Desplazamiento espectral `máx \|u\|` |
| `sa` | `np.ndarray` | igual a `aceleracion` | Aceleración espectral **absoluta** `máx \|ü + a_g\|` |
| `sv` | `np.ndarray` | igual a `aceleracion`·s | Velocidad espectral **relativa** `máx \|u̇\|` |
| `amortiguamiento` | `float` | fracción (0.05 = 5 %) | ζ eco del valor solicitado |
| `sa_max` | `float` | igual a `aceleracion` | `máx(sa)` |
| `periodo_sa_max_s` | `float` | s | Período donde ocurre `sa_max` |

> `sd`, `sv`, `sa` son los **máximos** de la respuesta en el tiempo, no las historias completas: el módulo no retiene las series de respuesta (ahorro de memoria deliberado, ver §9).

### 5.3 `MetricasAcelerograma` (`L49-65`)

Métricas de intensidad sobre la señal ya procesada.

| Campo | Tipo | Unidad | Descripción |
| :--- | :--- | :--- | :--- |
| `pga` | `float` | unidad de aceleración | Máximo valor absoluto de la aceleración |
| `tiempo_pga_s` | `float` | s | `índice_del_máximo · dt` (base 0) |
| `pgv` | `float` | unidad de velocidad | Máximo absoluto de la velocidad |
| `tiempo_pgv_s` | `float` | s | `índice · dt`; `0.0` si `len(vel) != n` |
| `pgd` | `float` | unidad de desplazamiento | Máximo absoluto del desplazamiento |
| `tiempo_pgd_s` | `float` | s | `índice · dt`; `0.0` si `len(desp) != n` |
| `intensidad_arias_ms` | `float` | m/s | Intensidad de Arias `(π/2g)∫a²dt` |
| `duracion_d5_95_s` | `float` | s | `t95 - t5` (nunca negativo) |
| `t5_s` | `float` | s | Tiempo en que la curva de Husid alcanza 5 % |
| `t95_s` | `float` | s | Tiempo en que la curva de Husid alcanza 95 % |
| `acel_rms` | `float` | unidad de aceleración | `sqrt(media(a²))` |
| `unidad_acel` | `str` | — | Etiqueta legible (ver §4.2) |
| `unidad_vel` | `str` | — | Etiqueta legible |
| `unidad_desp` | `str` | — | Etiqueta legible |

## 6. API — Funciones

### 6.1 Índice de definiciones (cobertura total: 13 funciones públicas + 1 anidada)

| # | Símbolo | Firma literal | Línea |
| :--- | :--- | :--- | :--- |
| 1 | `integracion_numerica` | `def integracion_numerica(senal: np.ndarray, dt: float) -> Tuple[np.ndarray, np.ndarray]:` | 68 |
| 2 | `corregir_linea_base_constante` | `def corregir_linea_base_constante(aceleracion: np.ndarray, dt: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:` | 86 |
| 3 | `corregir_linea_base_cubica` | `def corregir_linea_base_cubica(aceleracion: np.ndarray, dt: float,) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:` | 104 |
| 4 | `corregir_linea_base_boore` | `def corregir_linea_base_boore(aceleracion: np.ndarray, dt: float, pre_evento_s: float = 5.0, f_corte_inf_hz: float = 0.08, f_corte_sup_hz: Optional[float] = None, orden: int = 4, porcentaje_taper: float = 0.05,) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:` | 158 |
| 5 | `corregir_linea_base_spline_rsa` | `def corregir_linea_base_spline_rsa(aceleracion: np.ndarray, dt: float, ventana_spline_s: float = 2.5,) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:` | 205 |
| 6 | `_detrend_tr` (anidada en #5) | `def _detrend_tr(arr: np.ndarray) -> np.ndarray:` | 224 |
| 7 | `filtro_butterworth` | `def filtro_butterworth(aceleracion: np.ndarray, dt: float, tipo_filtro: str = "Pasa Banda", orden: int = 4, f_inf_hz: float = 0.1, f_sup_hz: float = 25.0, fase_cero: bool = False,) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:` | 240 |
| 8 | `espectro_fourier` | `def espectro_fourier(aceleracion: np.ndarray, fs: float) -> ResultadoEspectroFourier:` | 308 |
| 9 | `espectro_respuesta_newmark` | `def espectro_respuesta_newmark(aceleracion: np.ndarray, dt: float, amortiguamiento: float = 0.05, t_min: float = 0.05, t_max: float = 3.0, dt_periodo: float = 0.05,) -> ResultadoEspectroRespuesta:` | 349 |
| 10 | `calcular_metricas_acelerograma` | `def calcular_metricas_acelerograma(acel: np.ndarray, vel: np.ndarray, desp: np.ndarray, dt: float, unidad_acel: str = "gal", gravedad_gal: float = GRAVEDAD_CUENCA_GAL,) -> MetricasAcelerograma:` | 446 |
| 11 | `leer_ascii_acelerograma` | `def leer_ascii_acelerograma(ruta_archivo: str \| Path, fs_por_defecto: float = 100.0,) -> Tuple[np.ndarray, np.ndarray, float]:` | 527 |
| 12 | `guardar_ascii_acelerograma` | `def guardar_ascii_acelerograma(ruta_salida: str \| Path, tiempo: np.ndarray, acel: np.ndarray, vel: np.ndarray, desp: np.ndarray, metadatos: Optional[Dict[str, str]] = None,) -> Path:` | 576 |
| 13 | `guardar_espectro_texto` | `def guardar_espectro_texto(ruta_salida: str \| Path, espectro: ResultadoEspectroRespuesta, unidad_acel: str, metadatos: Optional[Dict[str, str]] = None,) -> Path:` | 600 |
| 14 | `guardar_formato_peer_at2` | `def guardar_formato_peer_at2(ruta_salida: str \| Path, aceleracion_g: np.ndarray, dt: float, estacion: str = "RSA", fecha_str: str = "", componente: str = "COMP",) -> Path:` | 629 |

### 6.2 `integracion_numerica`

```python
def integracion_numerica(
    senal: np.ndarray,
    dt: float,
) -> Tuple[np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `senal` | `np.ndarray` | cualquier unidad física | Vector a integrar (aceleración o velocidad). Cualquier forma: se aplana |
| `dt` | `float` | s, `> 0` esperado (**no validado**) | Intervalo de muestreo |

* **Retorna** `(tiempo, integral)`:
  * `tiempo = np.arange(n) * dt` — **regenerado**, base 0, no proviene del archivo (`L79`).
  * `integral` — longitud `n`, `integral[0] = 0.0`, `integral[k] = Σ_{i<k} 0.5·(y_i + y_{i+1})·dt` (`L82`). Con `n == 1` devuelve `[0.0]`. Con `n == 0` devuelve dos arrays vacíos (`L77-78`).
* **Excepciones**: ninguna explícita. Con `dt = 0` devuelve `integral` todo ceros sin avisar; con `dt < 0` devuelve una integral de signo invertido y un eje de tiempo decreciente.
* **Efectos secundarios**: ninguno (función pura).

### 6.3 `corregir_linea_base_constante`

```python
def corregir_linea_base_constante(
    aceleracion: np.ndarray,
    dt: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal cruda |
| `dt` | `float` | s | Intervalo de muestreo |

* **Retorna** `(acel_corregida, vel_corregida, desp_corregido)`, los tres de longitud `n`. Calcula `a - mean(a)` (`L98`) y encadena dos `integracion_numerica`. Con `n == 0` devuelve tres arrays vacíos (`L95-97`).
* **Excepciones**: ninguna.
* **Efectos secundarios**: ninguno. Es el *fallback* de #3, #4 y #5.
* **Fidelidad**: replica `corregirlineabasecons` (función local de `GrafAcelFil.m:437`): media aritmética simple, sin ventana pre-evento. Idéntico salvo que MATLAB conserva el eje de tiempo original y aquí se regenera.

### 6.4 `corregir_linea_base_cubica`

```python
def corregir_linea_base_cubica(
    aceleracion: np.ndarray,
    dt: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal cruda |
| `dt` | `float` | s, `> 0` | Intervalo de muestreo |

* **Retorna** `(acel_corregida, vel_corregida, desp_corregido, coefs)` — **4 elementos**, a diferencia de las otras correcciones:
  * `coefs = [c0, c1, c2, c3]` del polinomio de aceleración restado `p(t) = c0 + c1·t + c2·t² + c3·t³` (`L149`).
  * En los *fallbacks* (`n < 5` en `L122-124`; `t_total <= 0` en `L128-130`) devuelve `np.zeros(4)` como coeficientes y delega en `corregir_linea_base_constante`.
* **Excepciones**: `numpy.linalg.LinAlgError` si la matriz 4×4 fuera singular; en la práctica es una matriz de Gram constante y bien condicionada (nunca debería fallar). No valida `dt`.
* **Efectos secundarios**: ninguno. **No tiene llamadores** en el repo (código público sin uso).
* **Fidelidad**: **no es equivalente exacto** a `Correccion.m` pese a lo que afirma el docstring (`L110`). Ver §7.2 y §9 (D-01).

### 6.5 `corregir_linea_base_boore`

```python
def corregir_linea_base_boore(
    aceleracion: np.ndarray,
    dt: float,
    pre_evento_s: float = 5.0,
    f_corte_inf_hz: float = 0.08,
    f_corte_sup_hz: Optional[float] = None,
    orden: int = 4,
    porcentaje_taper: float = 0.05,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal cruda |
| `dt` | `float` | s, `> 0` | Intervalo de muestreo |
| `pre_evento_s` | `float` | s; la app lo limita a `0.5 … 30.0` (`app_acel_rsa.ui:177-178`); el código fuerza `max(0.5, valor)` | Ventana inicial para estimar la media DC |
| `f_corte_inf_hz` | `float` | Hz; UI `0.01 … 5.0`; el código lo recorta a `[0.01, 0.8·nyq]` | Corte inferior (paso alto o borde inferior del pasa-banda) |
| `f_corte_sup_hz` | `Optional[float]` | `None` o Hz **con `f_inf < f_sup < nyq`** | Si cumple, se usa pasa-banda; si no, pasa-alto |
| `orden` | `int` | entero ≥ 1; se fuerza `max(1, int(orden))` | Orden del Butterworth |
| `porcentaje_taper` | `float` | fracción por extremo, `alpha = clip(2·x, 0, 0.5)` | Taper coseno (Tukey) |

* **Retorna** `(a_filt, v_fil, d_fil)`, los tres de longitud `n`. Con `n < 8` o `dt <= 0` devuelve `corregir_linea_base_constante(a, dt)` (`L177-178`), es decir, sin taper ni filtro.
* **Excepciones**: `ValueError` de `scipy.signal.sosfiltfilt` si la señal (ya con padding) es más corta que `padlen`; `ValueError` de `signal.butter` si `f_inf/nyq` quedara fuera de `(0, 1)` (el recorte lo evita) o si `f_corte_sup_hz/nyq` fuese ≥ 1 (la condición `f_sup < nyq` lo evita).
* **Efectos secundarios**: ninguno sobre archivos. **Sí** modifica la señal: el taper **queda aplicado** en la salida (no se deshace), de modo que los extremos de `a_fil` están atenuados de forma permanente.
* **Fidelidad**: el docstring lo rotula "protocolo estándar Boore & Bommer (2005) / PEER NGA" (`L168`), pero implementa un subconjunto: 5 pasos, sin corrección instrumental, sin ajuste polinomial de línea base, sin segunda pasada ni criterios automáticos de selección de `f_corte`. Ver §7.3 y §9 (D-02).

### 6.6 `corregir_linea_base_spline_rsa`

```python
def corregir_linea_base_spline_rsa(
    aceleracion: np.ndarray,
    dt: float,
    ventana_spline_s: float = 2.5,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal cruda |
| `dt` | `float` | s, `> 0` | Intervalo de muestreo |
| `ventana_spline_s` | `float` | s; la app pasa `2.5` fijo (`app_acel_rsa.py:591`) | Ventana de nodos → `dspline = max(10, round(x·fs))` |

* **Retorna** `(a_c, v_c, d_c)`, los tres de longitud `n`, tras **tres** `detrend` spline consecutivos: aceleración → velocidad integrada → desplazamiento integrado (`L232-237`).
* **Excepciones**: `ImportError`/`ModuleNotFoundError` si ObsPy no está disponible (import diferido, `L215`); `ValueError` de ObsPy si `sampling_rate` fuese inválido (aquí `fs = 1/dt > 0` garantizado por el guardia). Con `n < 8` o `dt <= 0` cae a `corregir_linea_base_constante` (`L218-219`).
* **Efectos secundarios**: ninguno.
* **Fidelidad**: es el método del `ADR-010` (Spline orden 5, 2.5 s, sin filtro). El spline en sí **no está implementado aquí**: se delega en `obspy.Trace.detrend("spline", order=5, dspline=dspline)`; el docstring cita `procesamiento/rsa_dominio.py` (`L211`), archivo **externo a `acel_rsa/`** y por tanto no verificable dentro del Scope Lock de esta documentación.

### 6.7 `_detrend_tr` (anidada)

```python
def _detrend_tr(arr: np.ndarray) -> np.ndarray:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `arr` | `np.ndarray` | cualquier unidad | Copia local de la serie a detrendizar |

* **Retorna** `np.asarray(tr.data, dtype=np.float64)`. Si `npts > dspline` **y** `dspline >= 10` aplica `detrend("spline", order=5, dspline=dspline)`; en caso contrario aplica `detrend("linear")` (`L226-229`).
* **Excepciones**: las de ObsPy.
* **Efectos secundarios**: crea un `obspy.Trace` efímero con `sampling_rate=fs`; no escribe nada. Cerrada sobre `fs` y `dspline` del ámbito de #6.
* **Nota**: no es accesible desde fuera; existe una sola instancia por llamada a #6.

### 6.8 `filtro_butterworth`

```python
def filtro_butterworth(
    aceleracion: np.ndarray,
    dt: float,
    tipo_filtro: str = "Pasa Banda",
    orden: int = 4,
    f_inf_hz: float = 0.1,
    f_sup_hz: float = 25.0,
    fase_cero: bool = False,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal a filtrar |
| `dt` | `float` | s | Intervalo de muestreo (**no validado**: `dt <= 0` produce `fs <= 0`) |
| `tipo_filtro` | `str` | `"Ninguno"`/`"none"`/`""`, `"Pasa Bajos"`/`"low"`/`"lowpass"`, `"Pasa Altos"`/`"high"`/`"highpass"`, `"Pasa Banda"`/`"bandpass"`/`"band"`, `"Bandstop"`/`"rechaza banda"`/`"stop"` — comparación `strip().lower()` | Modo de filtrado |
| `orden` | `int` | ≥ 1 (`max(1, int(orden))`) | Orden del Butterworth |
| `f_inf_hz` | `float` | Hz | Corte inferior / borde inferior de la banda |
| `f_sup_hz` | `float` | Hz | Corte superior / borde superior de la banda |
| `fase_cero` | `bool` | `True`/`False` | `False` → `lfilter` causal (≈ `filter(b,a,A)` de MATLAB); `True` → `sosfiltfilt` acausal |

* **Retorna** `(a_fil, v_fil, d_fil)`. `"Ninguno"` devuelve `a.copy()` **sin filtrar** más las integrales de esa copia (`L268-271`). Con `n == 0` devuelve tres arrays vacíos.
* **Excepciones**: `ValueError(f"Tipo de filtro Butterworth no reconocido: {tipo_filtro}")` (`L294`) para cualquier otro modo; `ValueError` de SciPy si la banda queda degenerada (el recorte `w2 >= w1 + 1e-5` lo evita) o si `padlen` excede la señal en modo `fase_cero`.
* **Efectos secundarios**: ninguno. **No tiene llamadores** en el repo.
* **Normalización**: `wn = f / (fs/2)` recortado a `[1e-6, 0.9999]` (pasa-bajos/pasa-altos) y `[1e-6, 0.9998]` / `[w1+1e-5, 0.9999]` (banda) — evita `Wn` fuera de rango pero **silencia** un `f_sup_hz` superior a Nyquist en lugar de avisar.
* **Fidelidad**: corrige un defecto de `FiltroButterworth.m`, donde `'Pasa Altos'` usaba `W2` (la frecuencia **superior**) en vez de `W1`; aquí el pasa-altos usa `f_inf_hz` (`L280-282`).

### 6.9 `espectro_fourier`

```python
def espectro_fourier(
    aceleracion: np.ndarray,
    fs: float,
) -> ResultadoEspectroFourier:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal procesada |
| `fs` | `float` | Hz, `> 0` | Frecuencia de muestreo |

* **Retorna** `ResultadoEspectroFourier`. Con `n < 2` o `fs <= 0` devuelve la dataclass con los tres arrays **vacíos** y `frecuencia_predominante_hz = amplitud_maxima = 0.0` (`L315-317`).
* **Excepciones**: ninguna propia; `np.fft.fft` acepta cualquier longitud.
* **Efectos secundarios**: ninguno. Usa FFT compleja completa (no `rfft`).
* **Detalle**: `p1` es una **copia** (`L322`) y la duplicación `p1[1:-1] *= 2.0` se aplica solo si `n_mitad > 2`.

### 6.10 `espectro_respuesta_newmark`

```python
def espectro_respuesta_newmark(
    aceleracion: np.ndarray,
    dt: float,
    amortiguamiento: float = 0.05,
    t_min: float = 0.05,
    t_max: float = 3.0,
    dt_periodo: float = 0.05,
) -> ResultadoEspectroRespuesta:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `aceleracion` | `np.ndarray` | unidad de aceleración | Señal procesada |
| `dt` | `float` | s, `> 0` | Intervalo de muestreo (también el paso de integración) |
| `amortiguamiento` | `float` | **fracción**; UI 0.5 %…40 % → `0.005…0.40` | ζ del oscilador |
| `t_min` | `float` | s; se fuerza `max(0.01, x)` | Primer período |
| `t_max` | `float` | s; se fuerza `max(t_min + 0.01, x)` | Último período |
| `dt_periodo` | `float` | s; se fuerza `max(0.005, x)` | Paso de la malla de períodos |

* **Retorna** `ResultadoEspectroRespuesta`. Con `n < 2` o `dt <= 0` devuelve la dataclass con los seis arrays vacíos, `amortiguamiento` eco, `sa_max = 0.0` y `periodo_sa_max_s = 0.0` (`L374-376`). El número de períodos es `len(arange(t_min, t_max + paso*0.5, paso))` → **60** con los valores por defecto.
* **Excepciones**: ninguna explícita. `amortiguamiento` negativo se acepta (produce ganancia artificial); no hay validación de `0 ≤ ζ < 1`.
* **Efectos secundarios**: ninguno. Coste `O(n_muestras · n_períodos)` con bucle Python sobre muestras (vectorizado sobre períodos).
* **Fidelidad**: mismo método y mismos `γ`/`β` que `response_spectra.m`, pero **`sa` no coincide**: aquí es aceleración **absoluta**, en MATLAB es la **relativa**. Ver §7.6 y §9 (D-03).

### 6.11 `calcular_metricas_acelerograma`

```python
def calcular_metricas_acelerograma(
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    dt: float,
    unidad_acel: str = "gal",
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
) -> MetricasAcelerograma:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `acel` | `np.ndarray` | unidad indicada por `unidad_acel` | Aceleración procesada |
| `vel` | `np.ndarray` | unidad de velocidad coherente | Velocidad procesada; si `len != len(acel)` se ignora |
| `desp` | `np.ndarray` | unidad de desplazamiento coherente | Desplazamiento; si `len != len(acel)` se ignora |
| `dt` | `float` | s, `> 0` | Intervalo de muestreo |
| `unidad_acel` | `str` | `gal`/`g`/`m/s2`/`V`/`cuentas` + cualquier texto | Clave de unidad (ver §4.2) |
| `gravedad_gal` | `float` | cm/s²; default `978.2158014` | Gravedad usada para Arias; si `<= 0` cae a `980.665` |

* **Retorna** `MetricasAcelerograma`. Con `n == 0` o `dt <= 0` devuelve todas las métricas numéricas en `0` y las etiquetas de unidad ya resueltas (`L470-471`).
* **Excepciones**: ninguna.
* **Efectos secundarios**: ninguno.
* **Comportamiento silencioso**: si `vel`/`desp` tienen longitud distinta, `pgv`/`pgd` quedan en `0.0` y sus tiempos en `0.0` **sin aviso** (`L474-479`).

### 6.12 `leer_ascii_acelerograma`

```python
def leer_ascii_acelerograma(
    ruta_archivo: str | Path,
    fs_por_defecto: float = 100.0,
) -> Tuple[np.ndarray, np.ndarray, float]:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_archivo` | `str \| Path` | ruta existente | Archivo ASCII (`.001`, `.1g1`, `.txt`, `*-Acel.txt`…) |
| `fs_por_defecto` | `float` | Hz, `> 0` | `fs` cuando no hay columna de tiempo o sus diferencias no son positivas |

* **Retorna** `(tiempo, aceleracion, fs)`:
  * 1 columna → `acel = matriz[:,0]`, `fs = fs_por_defecto`, `tiempo = arange(n)/fs`.
  * ≥ 2 columnas → `tiempo = matriz[:,0]`, `acel = matriz[:,1]`, `fs = 1/median(Δtiempo > 0)` (o `fs_por_defecto` si no hay diferencias positivas) (`L566-571`).
* **Excepciones**:
  * `FileNotFoundError(f"No se encontró el archivo ASCII: {ruta}")` (`L540`).
  * `ValueError(f"El archivo no contiene datos numéricos legibles: {ruta}")` (`L556`).
* **Efectos secundarios**: lectura de disco con `encoding="latin-1", errors="replace"` (`L543`).
* **Reglas de parseo**: ignora líneas vacías y las que empiezan por `#`, `%`, `;`; sustituye `,` por espacio; descarta **la línea completa** si algún token no es numérico; trunca todas las filas al mínimo número de columnas (`L558`).
* **Nota**: no reconoce encabezados numéricos (una primera línea de enteros se interpreta como dato); no deduplica tiempos; no detecta huecos.

### 6.13 `guardar_ascii_acelerograma`

```python
def guardar_ascii_acelerograma(
    ruta_salida: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metadatos: Optional[Dict[str, str]] = None,
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_salida` | `str \| Path` | `.csv` → separador `,`; otro → tabulador | Destino |
| `tiempo` | `np.ndarray` | s | Eje de tiempo |
| `acel` / `vel` / `desp` | `np.ndarray` | unidades coherentes | Series a exportar |
| `metadatos` | `Optional[Dict[str, str]]` | `None` o pares clave→valor | Se escriben como comentarios `# clave: valor` |

* **Retorna** `Path` del archivo escrito (`L597`).
* **Excepciones**: `OSError`/`PermissionError` de `mkdir`/`open`; `UnicodeEncodeError` no ocurre porque el archivo es UTF-8.
* **Efectos secundarios**: crea los directorios padre (`parents=True, exist_ok=True`, `L586`) y **sobrescribe** el destino sin preguntar.
* **Formato**: cabecera `# Archivo generado por Acel-RSA Python ...`, comentarios de metadatos, encabezado `Tiempo_s<sep>Aceleracion<sep>Velocidad<sep>Desplazamiento` y filas `{t:.5f}{sep}{a:.6f}{sep}{v:.6f}{sep}{d:.6f}`. Si las longitudes difieren, `zip` **trunca** silenciosamente al mínimo.

### 6.14 `guardar_espectro_texto`

```python
def guardar_espectro_texto(
    ruta_salida: str | Path,
    espectro: ResultadoEspectroRespuesta,
    unidad_acel: str,
    metadatos: Optional[Dict[str, str]] = None,
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_salida` | `str \| Path` | `.csv` → `,`; otro → tabulador | Destino |
| `espectro` | `ResultadoEspectroRespuesta` | — | Debe tener los seis arrays de igual longitud |
| `unidad_acel` | `str` | texto libre | Solo se escribe como comentario `# Unidad_Aceleracion:`; **no** convierte nada |
| `metadatos` | `Optional[Dict[str, str]]` | `None` o pares | Comentarios adicionales |

* **Retorna** `Path` (`L626`).
* **Excepciones**: `OSError` de escritura. Con arrays vacíos genera solo cabecera (no falla).
* **Efectos secundarios**: crea directorios padre y sobrescribe el destino.
* **Formato**: comentarios `# Espectro de Respuesta Elástico (Newmark-Beta) — Acel-RSA Python`, `# Amortiguamiento_zeta:`, `# Unidad_Aceleracion:`, metadatos, encabezado `Periodo_s<sep>Sa<sep>Spa<sep>Sv<sep>Spv<sep>Sd` y filas `{T:.4f}` + cinco `{x:.6f}`. La columna `Spa` es la pseudo-aceleración y `Sa` la absoluta (ver D-03).

### 6.15 `guardar_formato_peer_at2`

```python
def guardar_formato_peer_at2(
    ruta_salida: str | Path,
    aceleracion_g: np.ndarray,
    dt: float,
    estacion: str = "RSA",
    fecha_str: str = "",
    componente: str = "COMP",
) -> Path:
```

| Parámetro | Tipo | Unidad / valores válidos | Descripción |
| :--- | :--- | :--- | :--- |
| `ruta_salida` | `str \| Path` | convención `.AT2` | Destino |
| `aceleracion_g` | `np.ndarray` | **g** (el módulo no convierte) | Serie a exportar |
| `dt` | `float` | s | Paso de muestreo, escrito con 6 decimales |
| `estacion` | `str` | código corto | Se escribe en la línea 2 |
| `fecha_str` | `str` | texto; vacío → `N/A` | Se escribe en la línea 2 |
| `componente` | `str` | texto | Se escribe en la línea 2 |

* **Retorna** `Path` (`L653`).
* **Excepciones**: `OSError` de escritura; `UnicodeEncodeError` improbable porque se usa `encoding="ascii", errors="replace"` (`L645`) — los caracteres no ASCII se sustituyen por `?`.
* **Efectos secundarios**: crea directorios padre y sobrescribe el destino.
* **Estructura**: 4 líneas de cabecera (`L646-649`) + bloques de 5 valores con `{val:15.7E}` (`L650-652`). npts se escribe con ancho 7 y `dt` con ancho 10/precisión 6.
* **Conversión de unidad**: la hace el llamador. `app_acel_rsa.py:886` divide por `GRAVEDAD_CUENCA_GAL` si la unidad es `gal`, por `GRAVEDAD_CUENCA_GAL/100` si es `m/s2`, y deja pasar `g`, `V` y `cuentas` **sin convertir** (un `.AT2` en voltios es un archivo formalmente válido pero sin significado físico).

## 7. Fundamento numérico

### 7.1 Integración trapezoidal acumulada

Es la primitiva de toda la cadena. Para `y_k`, `k = 0…n-1`:

```
I[0] = 0
I[k] = I[k-1] + 0.5 · (y_{k-1} + y_k) · dt        (k ≥ 1)
```

Implementado con `np.cumsum(0.5*(y[:-1]+y[1:])*dt)` (`L82`), es decir, **vectorizado** y sin bucle. Error local `O(dt³)` por intervalo, global `O(dt²)`. El eje de tiempo se **reconstruye** como `arange(n)·dt` y no se toma del archivo: para el módulo, todo registro empieza en `t = 0`.

**Límites de integración en el módulo (todos los casos)**:

| Integral | Límites reales | Dónde |
| :--- | :--- | :--- |
| Aceleración → velocidad | `0 … (n−1)·dt`, malla uniforme reconstruida | `L79-82` |
| Velocidad → desplazamiento | `0 … (n−1)·dt` | `L100`, `L153-154`, `L200-201`, `L233-236`, `L303-304` |
| Ajuste polinomial cúbico | `u ∈ [0, 1]` con `u = t/t_total` (equivale a `0 … t_total`) | `L134`, `L142`, `L146` |
| Curva de Husid / Arias | `0 … (n−1)·dt` sobre `a²` en m/s² | `L494-497` |
| Ventana de media pre-evento (Boore) | muestras `0 … n_pre−1`, con `n_pre = round(max(0.5, pre_evento_s)·fs)` | `L181-182` |
| Padding de Boore (no es integración) | `n_pad` muestras de ceros a cada lado | `L191-192` |

La doble integración (`a → v → d`) es la fuente principal de deriva de línea base: cualquier offset residual de aceleración se convierte en una rampa de velocidad y en una parábola de desplazamiento. De ahí las cuatro correcciones.

### 7.2 Corrección polinomial cúbica ("Algoritmo Tesis") — y su divergencia real

El código resuelve, en tiempo normalizado `u = t/T` con `T = t[-1]`, el problema de mínimos cuadrados

```
min_b  ∫₀¹ ( v_bruta(u) − T · Σ_{k=0..3} b_k · φ_k(u) )² du ,   φ_k(u) = u^(k+1)/(k+1)
```

cuyas ecuaciones normales son `M·b = (1/T)·∫ v_bruta(u)·φ(u) du`. La matriz de Gram se escribe **en forma analítica** `M[i,j] = 1/((i+1)(j+1)(i+j+3))` (`L146`) — no se integra numéricamente — y el término independiente se obtiene con `np.trapz(v_bruta·φ_i, u)` (`L142`). Luego `b_norm = M⁻¹·vector_b / T` (`L148`) y los coeficientes físicos son `c_k = b_k / T^k` (`L149`). La corrección resta el polinomio de **aceleración** `p(t) = Σ c_k t^k` y **reintegra** desde cero para obtener `v` y `d` (`L151-154`), en lugar de restar los polinomios de velocidad/desplazamiento. La normalización temporal existe para evitar el mal condicionamiento de potencias hasta `T^9` (comentario `L132-133`); es una decisión numérica consciente, no una copia literal del MATLAB.

**Contraste con `Correccion.m`** (que el docstring invoca como "equivalente exacto", `L110`):

| Aspecto | `Correccion.m` (MATLAB) | `corregir_linea_base_cubica` (Python) |
| :--- | :--- | :--- |
| Grados de libertad | **3** (`C0`, `C1`, `C2`) → aceleración **cuadrática**, velocidad cúbica, desplazamiento cuártico | **4** (`c0…c3`) → aceleración **cúbica**, velocidad cuártica, desplazamiento quíntico |
| Sistema | 3×3 resuelto con coeficientes cerrados `S11=300/T³`, `S12=-900/T⁴`, `S13=630/T⁵`, `S22=2880/T⁵`, `S23=-2100/T⁶`, `S33=1575/T⁷` | 4×4 resuelto con `np.linalg.solve` y Gram analítica |
| Integrales de momentos | fórmulas por intervalo con `vi`, `ai`, `ai1` (denominadores 24/60/120) | `np.trapz` sobre `v_bruta` ya integrada |
| Tiempo | absoluto (potencias de `t`, mal condicionadas para registros largos) | normalizado a `[0,1]` |
| Salida de velocidad/desplazamiento | resta polinomios `C0 t + C1 t² + C2 t³` y `½C0t² + ⅓C1t³ + ¼C2t⁴` de las integrales originales | reintegra desde la aceleración corregida |

Es decir: el Python **no** reproduce `Correccion.m`; resuelve un problema análogo con un parámetro más y con mejor acondicionamiento. El nombre "Algoritmo Tesis" y la afirmación de equivalencia son inexactas (D-01). Funcionalmente es irrelevante para la app porque **esta función no se usa** (el `ADR-010` adoptó el spline).

### 7.3 Protocolo Boore & Bommer implementado (5 pasos reales)

El orden exacto del código (`L175-202`):

1. **Guardia**: `n < 8` o `dt <= 0` → corrección constante y fin.
2. **Media DC pre-evento**: `n_pre = round(max(0.5, pre_evento_s) · fs)`; `media_dc = mean(a[:n_pre])` **solo si** `10 ≤ n_pre < n/2`; en cualquier otro caso se usa `mean(a)` completa (`L181-182`). Este detalle evita que un pre-evento que ocupe media señal contamine la media con el sismo, pero también significa que para registros cortos la media es global.
3. **Taper coseno (Tukey)**: `alpha = clip(2·porcentaje_taper, 0, 0.5)` → **0.1** por defecto, es decir 5 % de la señal en cada extremo (`L185-186`). Si `alpha == 0` no se aplica ventana.
4. **Zero-padding**: `n_pad = min(round(1.5·orden/f_inf·fs), max(n, round(30·fs)))` (`L191`); se rellena con ceros por ambos lados (`L192`). La cota superior `max(n, 30·fs)` evita que un `f_inf` muy bajo infle el arreglo.
5. **Filtro Butterworth acausal**: pasa-banda `[f_inf/nyq, f_sup/nyq]` solo si `f_inf < f_sup < nyq`; en cualquier otro caso **pasa-alto** en `f_inf/nyq` (`L194-197`). `sosfiltfilt` sobre la señal rellenada, y se recorta el padding (`L199`). Después se integra dos veces (`L200-201`).

Diferencias frente al protocolo publicado que el docstring sugiere: no hay corrección por respuesta instrumental, no se ajusta ni se resta un polinomio de línea base antes del filtro, no hay verificación de que la señal regrese a cero, no se itera el proceso y el **taper queda aplicado** en la salida. Es un "Boore-like" de una pasada.

### 7.4 Butterworth: normalización y fase

`fs = 1/dt`, `nyq = fs/2`, y las frecuencias de corte se **normalizan** a `wn = f/nyq` recortando a `[1e-6, 0.9999]` (una banda) o `[1e-6, 0.9998]` / `[w1+1e-5, 0.9999]` (dos bordes) (`L278-291`). `scipy.signal.butter(..., output="ba")` produce coeficientes `b`, `a` que se aplican con `signal.lfilter` (causal, con desfase, equivalente al `filter(b,a,A)` de MATLAB) cuando `fase_cero=False`, o `output="sos"` + `signal.sosfiltfilt` (fase cero, doble pasada, `padlen` por defecto de SciPy) cuando `fase_cero=True` (`L296-301`). El módulo **no** usa `sos` para el modo causal pese a que sería numéricamente preferible para órdenes altos: con orden 8 y `ba` puede aparecer inestabilidad en precisión simple, no en `float64`.

En los modos de banda, `w2` se fuerza a `w1 + 1e-5` como mínimo, de modo que invertir `f_inf` y `f_sup` produce una banda de 1e-5 normalizada (casi un notch) **sin error**.

### 7.5 Espectro de Fourier

Con `L = len(a)` y `Y = fft(a)`:

```
n_mitad = L//2 + 1
P2      = |Y| / L
P1[0..n_mitad-1] = P2[0..n_mitad-1] ,  P1[k] ← 2·P1[k]  para 1 ≤ k ≤ n_mitad-2
E[k]    = 2·|Y[k]|² / (2π·fs·L)        para k = 0 … n_mitad-1
f[k]    = fs·k / L
```

La duplicación de bins interiores (`L324`) es la convención unilateral estándar; **no** se duplica DC ni el bin de Nyquist para `L` par. `f_dom` es el argmax de `P1` **descartando el índice 0** (`L333`), por lo que una señal con offset grande no reporta 0 Hz como predominante.

**Contraste con `EspFourier.m`**: el MATLAB descarta el bin DC (`P1 = P2(2:L/2+1)`, `f = fs·(1:L/2)/L`), mientras que el Python **incluye** DC y la frecuencia 0. Por tanto `frecuencias_hz[0] = 0.0` y los vectores tienen un elemento más; el bin de una frecuencia dada está desplazado **un índice**. La fórmula de `E` es la misma (`2·|Y|²/(2π·fs·L)` con `T = fs·L`).

### 7.6 Espectro de respuesta Newmark-Beta

Para cada período `T` de la malla: `ω = 2π/T`, masa `m = 1`, `k = ω²`, `c = 2ζω`. Coeficientes de integración (`L393-396`, `L406-411`):

```
a1 = 1/(β·Δt²) + (γ/(β·Δt))·c
a2 = 1/(β·Δt)  + (γ/β − 1)·c
a3 = 1/(2β) − 1 + Δt·(γ/(2β) − 1)·c
k̂  = k + a1
c_v1 = γ/(β·Δt)      c_v2 = 1 − γ/β      c_v3 = Δt·(1 − γ/(2β))
c_a1 = 1/(β·Δt²)     c_a2 = 1/(β·Δt)     c_a3 = 1/(2β) − 1
```

con **γ = 0.5 fijo** y **β = 0.25 si `dt > 0.005` s, si no β = 1/6** (`L383-384`). Condiciones iniciales: `u₀ = v₀ = 0`, `a_rel₀ = −a_g[0]` (`L398-400`) — coherente con la ecuación de movimiento con excitación `p = −a_g`.

Recurrencia efectivamente implementada (`L413-427`), en su forma **absoluta** (no incremental):

```
p_eff  = −a_g[i+1] + a1·u_i + a2·v_i + a3·a_rel_i
u_{i+1} = p_eff / k̂
Δu      = u_{i+1} − u_i
v_{i+1} = c_v1·Δu + c_v2·v_i + c_v3·a_rel_i
a_rel_{i+1} = c_a1·Δu − c_a2·v_i − c_a3·a_rel_i
```

En cada paso se acumulan los máximos absolutos de `u`, `v` y de la aceleración **absoluta** `a_rel + a_g[i+1]` mediante `np.maximum(..., out=...)` (`L425-427`). Al final (`L429-430`):

```
Sd  = máx|u|          Sv  = máx|v|              Sa  = máx|a_rel + a_g|
Spv = ω·Sd            Spa = ω²·Sd
```

y `sa_max = máx(Sa)`, `periodo_sa_max_s = T[argmax(Sa)]` (`L432-442`).

**Sobre "integración exacta de excitación lineal"**: el código **no** interpola la excitación ni integra de forma exacta tramo a tramo; usa la formulación clásica de Newmark con excitación evaluada en el extremo derecho (`p_next = −a_g[i+1]`, `L414`). Lo que sí hace es elegir β = 1/6 (aceleración lineal) cuando `dt ≤ 0.005 s`, que es el esquema de aceleración lineal, condicionalmente estable (`Δt/T < 0.551`); con β = 1/4 (aceleración promedio) el esquema es incondicionalmente estable. La combinación de ambos criterios es afortunada: β = 1/6 solo se activa con `dt ≤ 0.005 s` y `t_min` está recortado a `≥ 0.01 s` (`L378`), de modo que el peor caso alcanzable es `Δt/T = 0.5 < 0.551` y el esquema queda siempre dentro del límite de estabilidad. Ese margen es **implícito**: no está documentado en el código ni se comprueba `dt/T` en tiempo de ejecución.

**Contraste con `response_spectra.m`**: mismos `γ`, `β`, misma malla (`Tmin:0.05:Tmax`), mismos `Sd/Sv/Spv/Spa`. Dos diferencias:

1. El MATLAB usa la forma **incremental** (`du = (Δp + a·u̇ + b·ü)/k̂`), matemáticamente equivalente para `u` y `v`.
2. El MATLAB define `Sa = max|ü|` (**relativa**); el Python define `sa = max|ü + a_g|` (**absoluta**). Los valores difieren, sobre todo en períodos cortos y en el pico de la señal; los PDF rotulan correctamente "Sa (Absoluta)" y "Spa (Pseudo)", pero la comparación con la suite MATLAB **no es 1:1** (D-03).

### 7.7 Métricas de intensidad

**PGA/PGV/PGD**: máximo del valor absoluto, sin interpolación submuestral; el tiempo asociado es `índice · dt` (`L473-479`, `L509-515`). No hay corrección por el eje de tiempo real ni búsqueda del pico por spline.

**Intensidad de Arias**: con `a` convertida a m/s² (`L483-491`) y `g` en m/s²,

```
Arias = (π / (2·g)) · ∫₀^T a(t)² dt ≈ (π / (2·g)) · Σ 0.5·(a_k² + a_{k+1}²)·Δt
```

(`L494-497`). La integral acumulada `a2_cum` se calcula **una sola vez** y se reutiliza como curva de Husid, lo que es correcto porque el denominador es el total.

**D5-95**: se normaliza `Husid = a2_cum / a2_cum[-1]` y se buscan los primeros índices con `Husid ≥ 0.05` y `≥ 0.95` con `np.searchsorted` (`'left'` por defecto, `L501-502`). `t5 = min(i5, n-1)·dt`, `t95 = min(i95, n-1)·dt`, `D5-95 = max(0, t95 − t5)` (`L503-505`). Si `a2_cum[-1] == 0` (señal nula) los tres valores son `0.0` (`L506-507`). Al usar `searchsorted` sobre la curva acumulada se obtiene el **primer índice** que cruza el umbral, no una interpolación lineal entre muestras: el error máximo es `dt`.

**RMS**: `sqrt(mean(a²))` en la unidad de entrada (`L480`).

## 8. Ejemplos de uso

### 8.1 Ruta operativa completa (la que ejecuta la app)

```python
import numpy as np
from pathlib import Path
from procesamiento_acel import (
    corregir_linea_base_spline_rsa, calcular_metricas_acelerograma,
    espectro_fourier, espectro_respuesta_newmark,
    guardar_ascii_acelerograma, guardar_espectro_texto, guardar_formato_peer_at2,
)

fs = 200.0
dt = 1.0 / fs
acel = np.loadtxt("IN001_canal1.txt")      # gal (cm/s2)

# 1) Linea base ADR-010: Spline RSA 2.5 s, SIN filtro
a, v, d = corregir_linea_base_spline_rsa(acel, dt, ventana_spline_s=2.5)

# 2) Metricas y espectros
metricas = calcular_metricas_acelerograma(a, v, d, dt, unidad_acel="gal")
fourier  = espectro_fourier(a, fs)
espectro = espectro_respuesta_newmark(a, dt, amortiguamiento=0.05,
                                      t_min=0.05, t_max=3.0, dt_periodo=0.05)

print(metricas.pga, metricas.unidad_acel, metricas.intensidad_arias_ms)
print(fourier.frecuencia_predominante_hz, espectro.sa_max, espectro.periodo_sa_max_s)

# 3) Exportadores
t = np.arange(a.size) / fs
guardar_ascii_acelerograma("salida/series.csv", t, a, v, d, {"Estacion": "CUENCA"})
guardar_espectro_texto("salida/espectro.txt", espectro, metricas.unidad_acel)
guardar_formato_peer_at2("salida/evento.AT2", a / 978.2158014, dt,
                         estacion="CUENCA", fecha_str="2026-12-05 13:48:53",
                         componente="Ch1")
```

### 8.2 Variante Boore & Bommer (períodos largos)

```python
from procesamiento_acel import corregir_linea_base_boore

a, v, d = corregir_linea_base_boore(
    acel, dt,
    pre_evento_s=5.0,       # ventana de media DC
    f_corte_inf_hz=0.08,    # 80 mHz
    orden=4,
)
# f_corte_sup_hz=None -> pasa-alto; pasar p.ej. 25.0 para pasa-banda
a_bp, v_bp, d_bp = corregir_linea_base_boore(acel, dt, f_corte_sup_hz=25.0)
```

### 8.3 Lectura de un ASCII de dos columnas

```python
from procesamiento_acel import leer_ascii_acelerograma

t, a, fs = leer_ascii_acelerograma(Path("registro.001"), fs_por_defecto=100.0)
dt = 1.0 / fs
```

### 8.4 Uso avanzado: filtrado explícito (hoy sin llamadores)

```python
from procesamiento_acel import filtro_butterworth

# Causal, equivalente al filter(b,a,A) de MATLAB
a_f, v_f, d_f = filtro_butterworth(acel, dt, "Pasa Banda", 4, 0.1, 25.0, False)
# Fase cero (sosfiltfilt)
a_z, v_z, d_z = filtro_butterworth(acel, dt, "Pasa Banda", 4, 0.1, 25.0, True)
# Sin filtro (solo integra)
a_n, v_n, d_n = filtro_butterworth(acel, dt, "Ninguno")
```

### 8.5 Corrección polinomial con coeficientes

```python
from procesamiento_acel import corregir_linea_base_cubica

a_c, v_c, d_c, coefs = corregir_linea_base_cubica(acel, dt)
print("c0..c3 =", coefs)   # polinomio de aceleracion restado
```

## 9. Riesgos, limitaciones y deuda técnica

### 9.1 Discrepancias detectadas (no corregidas)

* **D-01 — `corregir_linea_base_cubica` no es equivalente a `Correccion.m`.** El docstring afirma "equivalente exacto" (`L110`), pero el MATLAB ajusta 3 coeficientes (aceleración cuadrática) y el Python 4 (cúbica), con sistemas y bases distintas (§7.2). Además la función **no tiene llamadores**: es código público sin uso ni pruebas.
* **D-02 — `corregir_linea_base_boore` es un subconjunto del protocolo.** El docstring dice "Protocolo estándar Boore & Bommer (2005) / PEER NGA" (`L168`); el código hace 5 pasos sin corrección instrumental, sin polinomio de línea base, sin criterios de convergencia y dejando el taper aplicado (§7.3).
* **D-03 — `sa` es absoluta en Python y relativa en MATLAB**, pese a "equivalente exacto a response_spectra.m" (`L359`). Afecta a `sa`, `sa_max`, `periodo_sa_max_s`, al PDF y a la comparación con la suite original (§7.6).
* **D-04 — `espectro_fourier` incluye el bin DC** mientras `EspFourier.m` lo excluye; las frecuencias y amplitudes están desplazadas un índice respecto al MATLAB (§7.5).
* **D-05 — `corregirlineabasecons.m` no existe como archivo** en `original_matlab/`: es una función local dentro de `GrafAcelFil.m:437`. El docstring del módulo (`L7`) la cita como script independiente. La réplica funcional es correcta.
* **D-06 — el módulo se documenta como réplica de MATLAB pero no preserva el eje de tiempo**: `integracion_numerica` lo reconstruye como `arange(n)·dt` (`L79`), mientras `IntegralNumerica.m` propaga el vector `T` de entrada.
* **D-07 — `filtro_butterworth` corrige silenciosamente el bug de `FiltroButterworth.m`** (`'Pasa Altos'` usaba `W2`). Es una mejora, pero implica que los resultados del Python **no** reproducen los del MATLAB antiguo en modo pasa-altos.
* **D-08 — `Unidad` en el PDF/CSV**: `guardar_espectro_texto` escribe `unidad_acel` como comentario sin validar ni convertir; `guardar_formato_peer_at2` asume `g`. Ninguna función verifica la coherencia de unidades.

### 9.2 Riesgos numéricos

1. **`dt` no uniforme y huecos**: todo el módulo asume paso constante. `leer_ascii_acelerograma` toma la **mediana** de las diferencias positivas (`L570`) y descarta el resto; un registro con huecos se procesa como si fuera continuo, con `fs` falsa y sin aviso. La app no verifica `dt`.
2. **Supuesto de `fs`**: `fs = 1/dt` se propaga sin contraste. Si el `fs` del `.EVT` es erróneo (frames de duración variable, `fs_frame` tomada del primer frame en `kinemetrics_evt.py:647`), el espectro, los períodos y las duraciones quedan escalados de forma sistemática.
3. **Señales cortas**: `n < 8` cae a corrección constante en Boore y Spline; `n < 5` en la cúbica; `n < 2` devuelve resultados vacíos en Fourier y Newmark. Con pocas decenas de muestras, `filtro_butterworth(..., fase_cero=True)` puede fallar por `padlen` (en Boore no ocurre porque `sosfiltfilt` se aplica sobre la señal ya rellenada). No hay mensaje de degradación: el usuario no sabe que se aplicó el *fallback*.
4. **Spline con extrapolación**: `obspy.detrend("spline")` ajusta nodos cada `dspline` muestras; para registros más cortos que `dspline` el código cambia a `detrend("linear")` (`L228-229`), lo que **cambia el método sin avisar**. El comportamiento del spline en los extremos depende de ObsPy/SciPy y no está documentado en este módulo.
5. **Padding insuficiente en Boore con `f_inf` alta**: `n_pad = 1.5·orden/f_inf·fs`; con `f_inf = 5 Hz` y `fs = 100` son 120 muestras (1.2 s). Puede quedar un transitorio de borde en los primeros/últimos ciclos.
6. **`np.trapz` obsoleto en NumPy ≥ 2.0**: solo aparece en `corregir_linea_base_cubica` (`L142`); esa ruta se romperá o emitirá `DeprecationWarning` al actualizar NumPy (la alternativa es `np.trapezoid`).
7. **Estabilidad de Newmark**: el esquema es estable solo por la combinación implícita de dos clamps (β = 1/6 únicamente si `dt ≤ 0.005` y `t_min ≥ 0.01`), que deja `dt/T ≤ 0.5` frente al límite 0.551 del método de aceleración lineal. No hay ninguna comprobación de `dt/T`: si alguien relaja el clamp de `t_min` o el umbral de 0.005 s, los períodos cortos pueden volverse inestables y producir picos espectrales espurios.
8. **`amortiguamiento` fuera de rango**: no se valida `0 ≤ ζ < 1`; un valor negativo o ≥ 1 produce resultados sin sentido físico.
9. **`fase_cero=False` con órdenes altos**: `lfilter` con coeficientes `ba` puede ser numéricamente delicado en órdenes > 8 (`sos` sería preferible).
10. **`espectro_fourier` con señales muy cortas**: para `n_mitad == 3` la duplicación `p1[1:-1]` afecta al único bin interior; la convención unilateral deja de ser exacta por debajo de ~6 muestras.

### 9.3 Rendimiento y memoria

* **Newmark**: bucle Python de `n_muestras − 1` iteraciones con ~10 operaciones NumPy sobre `n_períodos` elementos (`L413-427`). Con 200 Hz durante 10 min (120 000 muestras) × 60 períodos son ~120 000 iteraciones: del orden de segundos, no milisegundos como sugiere el comentario (`L387-388`). Es el cuello de botella del reprocesado interactivo (`_recalcular_y_dibujar` se ejecuta en el hilo de UI, sin `QThread`).
* **Fourier**: se usa `np.fft.fft` compleja (no `rfft`), el doble de memoria del necesario, y se conserva `p2` completo además de `p1`.
* **Boore**: el padding puede multiplicar el tamaño del arreglo hasta `n + 2·max(n, 30·fs)`; para señales cortas con `f_inf` baja (e.g., `n = 500`, `fs = 100`, `f_inf = 0.08` → `n_pad = 3000`) el arreglo temporal es ~13× la señal.
* **`leer_ascii_acelerograma`**: construye una lista de listas de `float` de Python y luego la matriz; para archivos de millones de filas el consumo es varias veces el tamaño del archivo. No hay lectura por bloques ni `np.loadtxt`.
* **Copia de arreglos**: `guardar_ascii_acelerograma` y `guardar_espectro_texto` iteran con `zip` y `f-string` por fila: I/O de texto fila a fila, lento para registros largos.

### 9.4 Deuda técnica

* `ResultadoEspectroRespuesta` mezcla campos con unidades distintas (`sa`, `spa` en aceleración; `sd` en desplazamiento) sin metadatos de unidad: el consumidor debe inferirlas.
* Los docstrings prometen equivalencia "exacta" con MATLAB en varios puntos (D-01, D-03, D-04) y esa afirmación no está respaldada por pruebas.
* No existe ningún test en el repositorio para este módulo (no hay `tests/` dentro de `acel_rsa/`).
* `filtro_butterworth` y `corregir_linea_base_cubica` son código muerto desde la perspectiva de la app: o se integran en la UI (el `ADR-010` los excluye) o se retiran.
* El módulo no expone una función única "procesar todo": la app repite la orquestación (`app_acel_rsa.py:583-615`), lo que duplica la lógica si se añade un CLI o un procesamiento por lotes.
* No hay gestión de `NaN`/`Inf`: una muestra corrupta contamina integración, métricas, espectros y PDF sin diagnóstico.

## 10. Checklist de verificación

### 10.1 Cobertura de definiciones

```powershell
# 17 coincidencias esperadas: 3 clases + 13 funciones de modulo + 1 anidada
Select-String -Path 'C:\Proyectos\rsa_sismologia\acel_rsa\src\procesamiento_acel.py' `
  -Pattern '^(class |def )|^    def ' | ForEach-Object { "$($_.LineNumber): $($_.Line.Trim())" }
```

Resultado esperado (verificado en esta sesión):

```
26: class ResultadoEspectroFourier:
36: class ResultadoEspectroRespuesta:
50: class MetricasAcelerograma:
68: def integracion_numerica(...)
86: def corregir_linea_base_constante(...)
104: def corregir_linea_base_cubica(...)
158: def corregir_linea_base_boore(...)
205: def corregir_linea_base_spline_rsa(...)
224:     def _detrend_tr(arr: np.ndarray) -> np.ndarray:
240: def filtro_butterworth(...)
308: def espectro_fourier(...)
349: def espectro_respuesta_newmark(...)
446: def calcular_metricas_acelerograma(...)
527: def leer_ascii_acelerograma(...)
576: def guardar_ascii_acelerograma(...)
600: def guardar_espectro_texto(...)
629: def guardar_formato_peer_at2(...)
```

Los 17 símbolos están documentados en §5 (3 clases) y §6 (14 entradas de función, incluida la anidada).

### 10.2 Contratos y firmas

* [ ] `integracion_numerica` devuelve `(tiempo, integral)` y `integral[0] == 0.0`.
* [ ] `corregir_linea_base_*` devuelven **3** tuplas; `corregir_linea_base_cubica` devuelve **4** (con `coefs`).
* [ ] Todos los *fallbacks* de señal corta devuelven la misma aridad que el camino normal.
* [ ] `espectro_fourier` y `espectro_respuesta_newmark` devuelven dataclasses, no tuplas.
* [ ] `calcular_metricas_acelerograma` devuelve `intensidad_arias_ms` en **m/s** y `duracion_d5_95_s` nunca negativo.
* [ ] Los tres exportadores devuelven `Path` y crean el directorio padre.

### 10.3 Unidades y constantes

* [ ] `ventana_spline_s = 2.5` y `dspline = max(10, round(2.5*fs))`.
* [ ] `alpha` del Tukey = `2·porcentaje_taper` = 0.1 por defecto.
* [ ] Malla Newmark por defecto = 60 períodos entre 0.05 y 3.0 s.
* [ ] `beta = 0.25` con `dt = 0.01`; `beta = 1/6` con `dt = 0.004`.
* [ ] `GRAVEDAD_CUENCA_GAL = 978.2158014` y `GRAVEDAD_ESTANDAR_GAL = 980.665`.
* [ ] `.csv` usa `,` y `.txt` usa tabulador en ambos exportadores de texto.

### 10.4 Comportamiento degradado

* [ ] Señal vacía → tres arrays vacíos en las correcciones; dataclasses vacías en los espectros; métricas en cero.
* [ ] `n = 4` en `corregir_linea_base_cubica` → usa corrección constante y `coefs = zeros(4)`.
* [ ] `dt = 0` → `corregir_linea_base_boore` y `corregir_linea_base_spline_rsa` caen a corrección constante; `filtro_butterworth` **no** lo detecta.
* [ ] `tipo_filtro = "inventado"` → `ValueError` con el texto exacto.
* [ ] Archivo ASCII inexistente → `FileNotFoundError`; archivo sin números → `ValueError`.

### 10.5 Integración con la app

* [ ] `app_acel_rsa.py:591` llama `corregir_linea_base_spline_rsa(a, dt, ventana_spline_s=2.5)`.
* [ ] `app_acel_rsa.py:608` pasa `unidad_acel=cmb_unidad.currentText()` y `gravedad_gal=GRAVEDAD_CUENCA_GAL`.
* [ ] `app_acel_rsa.py:612-615` fija `t_min=0.05`, `t_max=3.0`, `dt_periodo=0.05`.
* [ ] `app_acel_rsa.py:886` convierte a `g` antes del `.AT2` solo para `gal` y `m/s2`.
* [ ] `reporte_pdf_acel.py:35-39` importa solo las tres dataclasses.

### 10.6 Verificación estática

* [ ] El diagrama Mermaid de §2 renderiza (4 espacios de indentación, labels entre comillas, sin paréntesis sin comillas).
* [ ] `python -c "import procesamiento_acel"` funciona con `src` en `sys.path` (requiere NumPy/SciPy; ObsPy **no** es necesario para importar).
* [ ] `python -c "from procesamiento_acel import corregir_linea_base_spline_rsa"` importa sin tocar ObsPy (import diferido).
