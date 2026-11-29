# ADR-010: Parametrización temporal del spline en `correccion()` ante cambios de frecuencia de muestreo

* **Estado**: Aceptado e implementado
* **Fecha**: 2026-11-27
* **Módulo afectado**: `procesamiento/src/librerias/rsa_dominio.py` (`correccion`)
* **Contexto técnico**: `procesamiento/src/librerias/rsa_dominio_contx.md`

---

## Contexto y Problema

La función `correccion(acelerograma, fondo_escala)` en `procesamiento/src/librerias/rsa_dominio.py` ejecuta la corrección de línea base e integración de acelerogramas mediante `Trace.detrend("spline", order=5, dspline=250)` en las tres etapas (aceleración, velocidad y desplazamiento) para garantizar señales centradas en cero sin las oscilaciones extremas del algoritmo polinomial cúbico heredado de MATLAB.

Sin embargo, el parámetro `dspline` de ObsPy está expresado en **número de muestras** y no en segundos. Ante el cambio planificado de frecuencias de muestreo (`fs`) en varios acelerómetros de la RSA (por ejemplo a `200 Hz`, `250 Hz` o `50 Hz`), dejar `dspline=250` fijo provocaría que la ventana física del spline cambiara según la estación:
* A `100 Hz`: `250 muestras = 2.50 s` (corte efectivo ~0.4 Hz)
* A `200 Hz`: `250 muestras = 1.25 s` (corte efectivo ~0.8 Hz — atenuaría frecuencias sísmicas importantes)
* A `50 Hz`: `250 muestras = 5.00 s` (corte efectivo ~0.2 Hz)

Esto haría que estaciones con distinta frecuencia de muestreo no fueran comparables en velocidad, desplazamiento, espectro de Fourier ni espectro de respuesta.

---

## Decisión

1. **Parametrizar `dspline` en tiempo físico constante** mediante `ventana_spline_s=2.5` (segundos):
   ```python
   dspline_muestras = max(10, int(round(float(ventana_spline_s) * fs)))
   ```
2. **Soportar dos métodos explícitos en `correccion(..., metodo='spline')`**:
   * **`metodo='spline'` (por defecto — reportes operativos diarios, de período y catálogo)**: conserva el esquema validado por la RSA (`detrend("spline", order=5)` en las 3 etapas con ventana fija de `2.5 s`), óptimo para operación masiva y frecuencias sísmicas/estructurales de interés ($f > 0.4\text{ Hz}$).
   * **`metodo='boore'` (reportes especiales sobre sismos específicos)**: implementa el protocolo estándar Boore & Bommer (2005) / PEER NGA (media pre-evento → *cosine taper* → *zero-padding* automático → Butterworth acausal `sosfiltfilt` → integración consistente sin re-detrend en velocidad ni desplazamiento), preservando períodos largos ($T > 2.5\text{ s}$) y la relación diferencial exacta entre $a(t)$, $v(t)$ y $d(t)$.
3. **Mandato para futuros módulos de reportes especiales**:
   * Cuando se diseñe o genere un **reporte especial de un sismo específico**, la interfaz y el generador PDF **DEBEN** permitir elegir el método de corrección (`spline` vs `boore`) y **declarar explícitamente en el documento** qué método y parámetros se utilizaron (`ventana_spline_s`, o `pre_evento_s` + `f_corte_inf_hz` + orden).
4. **Retrocompatibilidad y robustez**:
   * Se mantiene la firma retrocompatible `correccion(acelerograma, fondo_escala, ...)`.
   * Para trazas cortas donde `npts <= dspline_muestras`, se aplica respaldo seguro (`linear` o `demean`).
   * Se vectoriza la normalización (`np.asarray(..., dtype=np.float64) / float(fondo_escala)`).

---

## Consecuencias

* **Positivas**:
  * Consistencia física y espectral entre todos los acelerómetros de la red, sin importar su `fs` (`50`, `100`, `200`, `250 Hz`).
  * 100% retrocompatible con reportes históricos a `100 Hz` (`2.5 * 100 = 250`).
  * Ningún llamador en `rsa_pdf_graficos.py`, `ventana_aceleraciones.py` ni `reporte_acumulado.py` requiere cambios.
* **Consideración operativa**:
  * Al cambiar `fs` en un acelerómetro, también debe verificarse el `FACTOR_MUL` y `MUESTREO` en la tabla de estaciones y regenerar cualquier caché `.npz` antiguo si se re-procesan eventos con nueva `fs`.
