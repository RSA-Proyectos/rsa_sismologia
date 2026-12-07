# Manual Completo de Uso — Ingreso y Análisis de Estaciones Acelerográficas (Acel-RSA)
**Red Sísmica de Alerta (RSA) — Universidad de Cuenca**

---

## 1. ¿Qué es este módulo?

**Acel-RSA** (`procesamiento/src/subprogramas/acel_rsa.py`) es el subprograma unificado dentro de **Procesamiento Integrado** (**`Ingreso de Datos -> Ingresar eventos de estaciones acelerográficas`**) —también ejecutable de forma independiente desde el escritorio (`Acel-RSA Python.lnk`)— que reúne en una sola ventana:

1. **Explorador directo sobre `E:\Mi unidad\ACEL`**: navega por estaciones, años y subcarpetas con carga bajo demanda (*lazy loading*), sin depender de VirtualBox (`O:\KINEMETRICS`), usando el lector binario puro Python (`procesamiento/src/librerias/motores/rsa_kinemetrics_evt.py`, 12 y 18 canales).
2. **Índice Maestro Compacto (`indice_maestro_evt.csv`)**: centraliza en la raíz de `E:\Mi unidad\ACEL` todos los `.EVT` únicos (deduplicados por SHA-1), su clasificación (`Sismo` / `Ruido` / `Pendiente`) y el campo **`en_catalogo_dia`** (`SI` / `NO`), evitando recorrer miles de subcarpetas cada vez.
3. **Inserción operativa en `DIA/`**: empareja cada sismo con la matriz diaria `AAAAMMDD000000.csv`, escribe el MiniSEED atómico (`reclen=512`) con las unidades correctas por estación según `estaciones.csv` y marca el token **`EEEECBFFIISS`** en la columna `idx_est + 3`.
4. **Análisis acelerográfico y exportaciones estándar**: corrección de línea base (*Estándar RSA Spline 2.5 s* o *Boore & Bommer*), historias temporales (*Acel / Vel / Desp*), Fourier, Espectro de Respuesta (*Newmark-Beta*), PEER `.AT2`, Series/Espectro `.csv`/`.txt` y Reporte PDF de 2 páginas.

* **Ayuda rápida contextual**: presione **`F1`** o el botón **`? Ayuda de esta pantalla`** en cualquier momento (o abra este manual desde **`Herramientas EVT ▾ -> Manual Completo Acel-RSA (.md)`**).

---

## 2. Banner Superior (Contexto de Trabajo)

En la parte superior de la ventana se muestra siempre:

* **Fila 1 — Raíz EVT y Herramientas**:
  * **Raíz EVT**: por defecto **`E:\Mi unidad\ACEL`** (si existe en el equipo).
  * **`Cambiar raíz...`**: permite apuntar el explorador a otra carpeta o disco si se requiere.
  * **`Ver en Explorador`**: abre en el Explorador de Windows la carpeta marcada actualmente.
  * **`Herramientas EVT ▾`**: menú desplegable con:
    * *Ver Cabecera `.HDR` del EVT actual*
    * *Exportar formato Kinemetrics Voltios (`KW2ASC`)*
    * *Exportar formato Kinemetrics Gales (`KW2CNTS -G`)*
    * *Cargar Lista CSV externa...* (para inventarios previos con columna `ruta_evt`)
    * *Manual Completo Acel-RSA (`.md`)*
  * **`Volver al Menú Principal`** *(visible cuando se abre desde `programa_integrado.py`)*: detiene hilos activos, limpia memoria y retorna a la sesión principal.
* **Fila 2 — Índice Maestro y Verificación `DIA/`**:
  * **Indicador de estado**: muestra si `indice_maestro_evt.csv` está activo y los contadores de *Sismos, Ruido, Pendientes y En DIA*.
  * **`Abrir Índice / CSV`**: abre `indice_maestro_evt.csv` (o `clasificacion_evt.csv` local).
  * **`Actualizar Índice Maestro`**: ejecuta en segundo plano (`QThread`, cancelable) la consolidación incremental desde todos los `clasificacion_evt.csv` existentes y `.EVT` nuevos, excluyendo automáticamente carpetas no operativas (`SoftwareKinemetrics`, `REPORTE`, `obsoletos`) y omitiendo duplicados exactos por SHA-1.
  * **`Verificar en DIA/`**: auditoría en **solo lectura** (`QThread`, cancelable) contra las matrices diarias de la sesión activa (`self.directorio_trabajo`) para marcar automáticamente qué eventos ya figuran en `DIA/` (`en_catalogo_dia = SI` / `NO`).

---

## 3. Panel Izquierdo: Explorador Unificado y Acciones Inteligentes

### 1. Lectura
* **`Lector EVT`**: **`Propio Python (Kinemetrics)`** (recomendado: 12 y 18 canales, frames irregulares y recuperación ante EOF) u **`ObsPy (Comparación)`**.
* **`Unidad`**: `gal` (cm/s²), `g`, `m/s2`, `V` o `cuentas`.
* *(En modo integrado, el directorio `DIA/` viene heredado automáticamente de `programa_integrado.py` y su selector permanece oculto; en modo independiente aparece la fila `Catálogo DIA:` para elegirlo.)*

### 2. Explorador de Carpetas y Eventos (`.EVT`)
* Muestra el árbol completo de la raíz EVT con **carga perezosa al expandir**, **columnas redimensionables manualmente** (puedes ensanchar *Carpeta / Archivo* arrastrando el encabezado), sangría compacta y barra de desplazamiento horizontal.
* **Habilitación automática según lo que marques en el explorador**:

| Si marcas en el explorador... | Botones habilitados automáticamente | Botones deshabilitados |
| :--- | :--- | :--- |
| **Una carpeta** *(raíz, estación, año o descarga)* | `Actualizar Índice Maestro`, `Verificar en DIA/`, `Insertar Lote (Sismos) en DIA`, `MiniSEED (Sismos carpeta)`, `Resumen Lote (.csv)` | `Aceptar: Sismo (A)`, `Descartar: Ruido (D)`, `Insertar Actual en DIA`, `Análisis`, `Series`, `Espectro`, `PEER .AT2`, `Reporte PDF`, `.HDR`/`KW2ASC`/`KW2CNTS` |
| **Un archivo `.EVT` (o `.mseed`)** | Se grafica al instante y habilita `Aceptar: Sismo (A)`, `Descartar: Ruido (D)`, `Insertar Actual en DIA`, `Análisis`, `Series`, `Espectro`, `PEER .AT2`, `Reporte PDF`, `.HDR`/`KW2ASC`/`KW2CNTS` | `Insertar Lote (Sismos) en DIA`, `Resumen Lote (.csv)` |

* **Debajo del árbol**:
  1. **Filtro `Mostrar:`** (`Todos`, `Solo Pendientes`, `Solo Sismos`, `Solo Sismos sin insertar en DIA`, `Solo Ruido`) + contadores en vivo.
  2. **Botones de clasificación**: **`Aceptar: Sismo (A)`** y **`Descartar: Ruido (D)`** (guardan al instante en el `clasificacion_evt.csv` local y actualizan `indice_maestro_evt.csv`).
  3. **Barra de progreso** de depuración.
* **Colores en el árbol**: blanco = `Pendiente`, verde claro = `Sismo`, **azul claro (`[DIA OK]`)** = ya insertado en `DIA/`, gris = `Ruido`, amarillo = `Duplicado`, rojo = `Error`.

### 3. Panel Compacto de Acciones (3 Pestañas Inferiores)

#### Pestaña `Insertar DIA/`
* **`Tol. (±min)`**: ventana temporal de emparejamiento contra los eventos `SISMO`/`FF`/`FC` de `AAAAMMDD000000.csv` (por defecto `±5 min`).
* **`Corregir 1980`**: si el reloj del acelerógrafo vino reseteado a 1980, infiere la fecha desde la subcarpeta `AAAAMMDD` o `mtime` manteniendo hora/minuto/segundo exactos. Si está desactivada, los archivos de 1980 se descartan de forma segura sin alterar la matriz.
* **`Por Serial`**: opcional; guarda el MiniSEED organizado en `<destino>/<SERIAL>/<SERIAL>_AAAAMMDD_HHMMSS.mseed`.
* **`Insertar Actual en DIA`** / **`Insertar Lote (Sismos) en DIA`**:
  * Valida que la estación exista en `procesamiento/datos/estaciones.csv` y que el evento figure en la matriz del día.
  * Aplica la **regla de unidades por estación**: estaciones acelerográficas/ETNA con `FACTOR_MUL = 0.01` (`CHAB`, `CHAC`, `PIJL`, etc.) se escriben en **m/s² (`FLOAT64`/`FLOAT32`)**; estaciones continuas se escriben en **cuentas (`STEIM1`)**, siempre atómicamente con `reclen=512`.
  * Escribe el token **`EEEECBFFIISS`** en la columna `idx_est + 3` **únicamente si hubo inserción real**, marca `[DIA OK]`, actualiza `clasificacion_evt.csv` + `indice_maestro_evt.csv` y genera `procesados_insercion_dia.csv`.
* Incluye debajo la **Clasificación automática (referencia)** del evento seleccionado.

#### Pestaña `Análisis`
* **`Canal`** y **`ζ (%)`**: canal activo y amortiguamiento del espectro de respuesta (defecto `5.0 %`).
* **`Línea Base`**:
  * **`Estándar RSA`** *(operativo, Spline 2.5 s invariante a `fs`, ADR-010)*.
  * **`Sismos grandes / Períodos largos (Boore)`** (habilita `Pre-ev (s)` y `fc inf (Hz)`).
  * **`Sin corrección (señal cruda)`**.

#### Pestaña `Exportar`
* **`MiniSEED (Sismos carpeta)` / `Exportar MiniSEED`**: escritura atómica `reclen=512`.
* **`Resumen Lote (.csv)`**: exporta `resumen_lote_<carpeta>.csv`.
* **`Series (.csv / .txt)`**: `Tiempo_s, Aceleracion, Velocidad, Desplazamiento`.
* **`Espectro (.csv / .txt)`**: `Periodo_s, Sa, Spa, Sv, Spv, Sd` (listo para ETABS / SAP2000 / OpenSees).
* **`PEER (.AT2)`**: formato internacional PEER NGA en `g`.
* **`Reporte PDF Completo`**: PDF de 2 páginas (Pág. 1: metadatos, método ADR-010, PGA/PGV/PGD/Arias/$D_{5-95}$, Acel/Vel/Desp y Fourier; Pág. 2: Espectro de Respuesta en Período `T` y Frecuencia `f`).

---

## 4. Panel Derecho: Visor Embebido (3 Vistas)
1. **`1. Verificación (Todas las trazas)`**: muestra todas las componentes simultáneamente para distinguir sismo vs ruido al instante.
2. **`2. Acel / Vel / Desp`**: historias temporales tras la corrección de línea base seleccionada.
3. **`3. Fourier y Espectro`**: espectro de amplitud de Fourier (`Hz`) y espectro de respuesta/diseño en aceleración (`Sa / Spa`) en Período `T (s)` y Frecuencia `f (Hz)`.

*(El ancho del explorador frente al visor de gráficos puede ajustarse libremente arrastrando el divisor vertical central.)*
