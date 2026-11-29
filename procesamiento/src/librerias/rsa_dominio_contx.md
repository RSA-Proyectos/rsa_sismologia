---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: procesamiento/src/librerias/rsa_dominio.py
temas: [correccion_linea_base, acelerogramas, spline_obspy, frecuencia_muestreo, calidad_estacion, trazas_obspy]
generado: 2026-11-27
---

# `procesamiento/src/librerias/rsa_dominio.py` — Contexto Técnico para Agentes IA

> Módulo de funciones de dominio sismológico: corrección de línea base e integración de acelerogramas (`correccion`), evaluación de calidad de estaciones, construcción de trazas ObsPy (`obtenerTraza`), conversiones de punto fijo y cálculo de intervalos de reporte.

**Ruta**: `procesamiento/src/librerias/rsa_dominio.py`  
**Lenguaje**: Python 3.9 (ObsPy, NumPy, Matplotlib)  
**Dependencias**: `obspy`, `numpy`, `calendar`, `librerias.metodos_gestion`  
**Llamadores de `correccion()`**:
- `procesamiento/src/librerias/rsa_pdf_graficos.py` (reportes diarios y caché `.npz`)
- `procesamiento/src/librerias/ventana_aceleraciones.py` (`Subventana_aceleraciones`)
- `procesamiento/src/subprogramas/reporte_acumulado.py` (reportes de período)

---

## 1. Arquitectura y Flujo de `correccion()`

```mermaid
flowchart TD
    A[Trace ObsPy: acelerograma] --> B[Leer fs = stats.sampling_rate]
    B --> C["Calcular dspline = max(10, round(2.5 * fs))"]
    C --> D["detrend('spline', order=5, dspline)"]
    D --> E[Integración trapezoidal -> Velocidad]
    E --> F["detrend('spline', order=5, dspline)"]
    F --> G[Integración trapezoidal -> Desplazamiento]
    G --> H["detrend('spline', order=5, dspline)"]
    H --> I["Normalización vectorizada (/ fondo_escala)"]
    I --> J["Retorna (Acorreg_, Vcorreg_, Dcorreg_)"]
```

---

## 2. Contratos de Datos y E/S

* **`correccion(acelerograma, fondo_escala, ventana_spline_s=2.5, metodo='spline', pre_evento_s=5.0, f_corte_inf_hz=0.08, f_corte_sup_hz=None, orden_filtro=4, porcentaje_taper=0.05) -> tuple[np.ndarray, np.ndarray, np.ndarray]`**
  * **Entrada**:
    * `acelerograma`: `obspy.Trace` con `stats.sampling_rate` y `stats.delta` válidos.
    * `fondo_escala`: factor divisor numérico (en cuentas/gal o equivalente según la estación).
    * `metodo`:
      * `'spline'` (**defecto obligatorio para reportes operativos diarios, semanales, mensuales y catálogo**): aplica `detrend("spline", order=5, dspline=round(ventana_spline_s * fs))` en las 3 etapas (aceleración, velocidad, desplazamiento).
      * `'boore'` (**opción para reportes especiales de sismos específicos / períodos largos $T > 2.5\text{ s}$**): media pre-evento (`pre_evento_s`) → *cosine taper* (`porcentaje_taper`) → *zero-padding* automático → Butterworth acausal (`sosfiltfilt`) → integración consistente ($a = dv/dt$, $v = dd/dt$).
    * `ventana_spline_s`: separación física entre nodos del spline en segundos (defecto `2.5` s).
  * **Salida**: tupla `(Acorreg_, Vcorreg_, Dcorreg_)` de 3 `np.ndarray` `float64` de igual longitud `npts`.
  * **Regla para reportes futuros (especiales vs operativos)**: todo generador de **reporte especial sobre un sismo específico** debe ofrecer al usuario la selección explícita entre `metodo='spline'` y `metodo='boore'` e **imprimir en el PDF/encabezado el método y parámetros de corrección utilizados** para trazabilidad técnica.
  * **Retrocompatibilidad**: todos los llamadores existentes invocan `correccion(traza, factor)` con 2 argumentos, ejecutando automáticamente `metodo='spline'` con `ventana_spline_s=2.5` (`dspline=250` a `100 Hz`).

---

## 3. Componentes y Métodos Clave

| Función | Firma | Propósito |
|---|---|---|
| `correccion` | `(acelerograma, fondo_escala, ventana_spline_s=2.5)` | Corrección de línea base por spline quíntico invariante a `fs` e integración a velocidad y desplazamiento centrados en cero. |
| `calidad_estacion` | `(stLeido)` | Evalúa el porcentaje de muestras por debajo del umbral de ruido tras diezmar por 8. |
| `obtenerTraza` | `(nombreCanal, num_canal, data, anio, mes, dia, horas, minutos, segundos, microsegundos)` | Construye un `obspy.Trace` con código SEED (`EL`/`SL`/`EN`/`SN`). |
| `punto_fijo_a_punto_flotante` | `(data)` | Convierte entero big-endian de 32 bits en formato Q8.23 (`/ 2**23`). |
| `intervalo_reporte` | `(fecha_inicio, fecha_final)` | Descompone un rango de fechas en días, semanas ISO, meses y años. |

---

## 4. Decisiones de Diseño Fundamentales (Ver ADR-010)

1. **Invarianza temporal de `dspline` ante cambios de frecuencia de muestreo (`dspline = round(2.5 * fs)`)**:
   * **Motivo**: `obspy.Trace.detrend("spline", order=5, dspline=N)` interpreta `dspline` en **muestras**, no en segundos. Mantener `dspline=250` fijo alteraba la frecuencia efectiva de corte al cambiar `fs` en los acelerómetros (`1.25 s` a `200 Hz` vs `5.0 s` a `50 Hz`).
   * **Solución**: fijar la ventana física en `ventana_spline_s = 2.5` s (`dspline = max(10, int(round(2.5 * fs)))`), garantizando el mismo comportamiento espectral ($\sim 0.4\text{ Hz}$) independientemente de la frecuencia de muestreo de cada estación.
2. **Centrado en cero en las 3 etapas (Aceleración → Velocidad → Desplazamiento)**:
   * Decisión operativa de la RSA para evitar derivas crecientes/decrecientes al integrar y descartar las oscilaciones extremas del polinomio cúbico heredado de MATLAB (`Correccion.m`), priorizando las frecuencias sísmicas/estructurales de interés.
3. **Protección para trazas cortas**:
   * Si `npts <= dspline_muestras`, cae de forma segura a `detrend("linear")` (o `detrend("demean")` si `npts <= 6`) para evitar excepciones de ObsPy.

---

## 5. Riesgos Técnicos

* Si se requiere estudiar desplazamiento tectónico permanente (*fling-step*) o períodos muy largos ($T > 2.5\text{ s}$), el `detrend("spline")` con ventana de `2.5 s` atenuará dichas componentes; para esos casos específicos usar un análisis dedicado en `acel_rsa/` con corrección de media pre-evento + filtro pasa-altos de baja frecuencia de corte.

---

## 6. Checklist de Verificación y Regresión

- [x] A `100 Hz`, `dspline_muestras == 250` (idéntico al comportamiento histórico).
- [x] A `50 Hz`, `200 Hz` y `250 Hz`, `dspline_muestras` escala proporcionalmente (`125`, `500`, `625`) conservando `2.5 s`.
- [x] Trazas muy cortas (`npts <= dspline`) no lanzan excepción en ObsPy.
- [x] Firma retrocompatible `correccion(acelerograma, fondo_escala)` preservada para todos los llamadores.
