# Manual Completo de Uso — Acel-RSA Python
**Red Sísmica de Alerta (RSA) — Universidad de Cuenca**

---

## 1. ¿Qué es Acel-RSA Python?

Es una aplicación de **una sola ventana** diseñada al estilo de `Insercion de estaciones EVT.py` para:
1. **Revisar visualmente lotes de archivos `.EVT` (o `.mseed`)** sin depender de VirtualBox (`O:\KINEMETRICS`), usando nuestro lector en Python puro construido por **ingeniería inversa directa de `KW2ASC32.exe` y `KW2CNTS32.exe`**.
2. **Distinguir rápidamente sismos reales de ruido**, contrastándolos automáticamente contra los catálogos diarios de `DIA/` y corrigiendo relojes reseteados a 1980.
3. **Exportar los eventos aceptados** a formatos estándar de ingeniería: **MiniSEED atómico (`reclen=512`, `STEIM1`/`FLOAT32`/`FLOAT64`)**, **Series `.csv`/`.txt`**, **Espectro de Respuesta `.csv`/`.txt`**, **PEER `.AT2`** y **Reporte PDF completo**.

* **Acceso directo en el Escritorio**: `Escritorio\RSA_Programacion\1_Sismologia\Acel-RSA Python.lnk`
* **Ayuda rápida**: presione **`F1`** en cualquier momento dentro de la aplicación.

---

## 2. Flujo de trabajo en 4 pasos (Panel Izquierdo → Visor Derecho)

### Paso 1 — `1. Origen de Datos`
* **Radio `Archivo`**: abre un archivo individual (`.EVT`, `.mseed`, `.txt`, `.csv`).
* **Radio `Carpeta (SHA-1)`**: escanea recursivamente una carpeta entera de `.EVT`/`.mseed`, calcula **SHA-1** para omitir duplicados exactos, homologa los 18 códigos de estaciones RSA y corrige resets de reloj a 1980.
* **Radio `Lista CSV`**: carga un inventario CSV previo (`ruta_evt` / `procesar`).
* **`Catálogo DIA:`**: carpeta `G:\Mi unidad\DIA` (opcional) para contrastar automáticamente cada `.EVT` contra la matriz diaria (±5 min).
* **`Lector EVT:`**:
  * **`KW-RE Python (Recomendado)`**: lector por ingeniería inversa de `KW2ASC32.exe` (soporta 12 y 18 canales, frames variables `!= 0.1 s`, fin prematuro EOF y solo-cabecera).
  * **`ObsPy (Comparación)`**: opción de ejercicio para comparar la lectura de ObsPy frente a `KW-RE`.

### Paso 2 — `2. Depuración Visual (Guardado automático: clasificacion_evt.csv)`
* En la **raíz de cada carpeta** con `.EVT`/`.mseed` se crea y actualiza automáticamente el archivo **`clasificacion_evt.csv`**.
* **Si ya existe** cuando abres la carpeta, el programa **carga automáticamente tu clasificación previa** (`Sismo`, `Ruido`, `Error`, `Pendiente`) y salta directo al primer archivo `Pendiente` para no repetir nunca el trabajo.
* **Guardado en tiempo real**: cada vez que pulsas **`Aceptar: Sismo (A)`** o **`Descartar: Ruido (D)`**, la decisión queda grabada al instante en el `clasificacion_evt.csv` de la carpeta propia de ese archivo.
* Usa el filtro **`Mostrar:`** (`Todos`, `Solo Pendientes`, `Solo Sismos`, `Solo Ruido`) para depurar rápido los pendientes y luego trabajar únicamente con **`Solo Sismos`**.

### Paso 3 — `3. Parámetros de Análisis Acelerográfico (ADR-010)`
* **`Canal`** y **`ζ (%)`**: canal activo y amortiguamiento del espectro de respuesta (defecto `5.0 %`, editable para estudios especiales).
* **`Línea Base`**:
  * **`Estándar RSA (Operativo — Spline 2.5 s)`** *(por defecto)*: idéntico a `procesamiento/src/librerias/rsa_dominio.py` (invariante a `fs`, sin filtros).
  * **`Especial (Boore & Bommer — Períodos largos)`**: para sismos grandes o $T > 2.5\text{ s}$ (muestra `Pre-ev (s)` y `fc inf (Hz)`).
  * **`Ninguna (señal cruda)`**: solo inspección del *offset* DC original.

### Paso 4 — `4. Exportar Aceptados`
* **`MiniSEED (Sismos)`**: escribe `.mseed` atómico (`reclen=512`, `STEIM1`/`FLOAT32`/`FLOAT64`) de todos los `.EVT` marcados como `Sismo`.
* **`Resumen Lote (.csv)`**: guarda el inventario/resumen completo en CSV estándar UTF-8.
* **`Series (.csv / .txt)`**: exporta `Tiempo_s, Aceleracion, Velocidad, Desplazamiento`.
* **`Espectro (.csv / .txt)`**: exporta `Periodo_s, Sa, Spa, Sv, Spv, Sd` (listo para ETABS / SAP2000 / OpenSees).
* **`PEER (.AT2)`**: exporta en formato internacional PEER NGA (en `g`).
* **`Reporte PDF Completo`**: PDF de 2 páginas con metadatos, método de corrección ADR-010, métricas (PGA, PGV, PGD, Arias, $D_{5-95}$, $S_{a,\max}$), historias temporales, Fourier y Espectros de Respuesta.

---

## 3. Visor Derecho (3 vistas rápidas) y Menú `Herramientas`
* **`1. Verificación (Todas las trazas)`**: muestra todas las componentes del archivo para distinguir sismo vs ruido al instante.
* **`2. Acel / Vel / Desp`**: muestra las 3 historias temporales tras aplicar la corrección de línea base seleccionada.
* **`3. Fourier y Espectro`**: muestra el espectro de amplitud de Fourier (`Hz`) y los dos gráficos del espectro de respuesta/diseño en aceleración (`Sa/Spa`): en **Período `T (s)`** y en **Frecuencia `f = 1/T (Hz)`**.
* **Menú `Herramientas`** (arriba): contiene el **Visor de Cabecera `.HDR`** y los exportadores Kinemetrics antiguos (`KW2ASC` Voltios y `KW2CNTS -G` Gales) cuando excepcionalmente los necesite.
