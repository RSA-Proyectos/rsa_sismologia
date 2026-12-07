# Comparativa e integración: `Insercion de estaciones EVT.py` ⇄ `Acel-RSA`

> Análisis de los dos programas que hoy cubren el manejo de estaciones acelerográficas en la RSA, con las ventajas de cada uno y el diseño para fusionarlos en una sola aplicación que complete el ciclo hasta el registro sísmico.

**Fecha**: 2026-12-05
**Fuentes**: lectura completa de `procesamiento/modulos externos/Insercion de estaciones EVT.py` (1.204 líneas) y de `acel_rsa/src/` (20 archivos, 7.878 líneas).
**Método**: lectura estática del código. No se ejecutó ningún programa ni se tocaron datos operativos.

---

## 0. Resumen ejecutivo

**No son programas rivales: son las dos mitades de un mismo proceso que nunca se conectaron.**

| | `Insercion de estaciones EVT.py` | `Acel-RSA` (`acel_rsa/`) |
|---|---|---|
| **Llega hasta** | El registro sísmico: escribe el `.mseed` **y** marca la matriz `AAAAMMDD_estaciones.csv` con el token `EEEECBFFIISS` | El reporte de ingeniería: analiza, clasifica y exporta, pero **no escribe en el catálogo del día** |
| **Fortaleza central** | Cierra el flujo operativo de inserción y dice la verdad sobre lo que insertó | Motor propio de lectura `.EVT` (sin VM ni ObsPy), análisis acelerográfico completo y salidas estándar |
| **Debilidad central** | Monolítico (1.204 líneas, todo en un archivo), lectura dependiente de ObsPy/VM, sin análisis ni exportaciones de ingeniería | No inserta: el trabajo del analista termina en un CSV de clasificación que nadie consume aguas abajo |

**Conclusión operativa**: el programa unificado debe tomar de `Acel-RSA` el **núcleo de lectura y análisis** y de `Insercion...` el **escritor de catálogo y la lógica de sincronización temporal**. El obstáculo que parecía técnico —los dos escriben `.mseed` con unidades distintas— quedó resuelto con una regla de negocio: **la unidad la decide el equipo, según `procesamiento/datos/estaciones.csv`** (§6-A y §12).

---

## 1. Ficha técnica comparada

| Aspecto | `Insercion de estaciones EVT.py` | `Acel-RSA` |
|---|---|---|
| **Archivos** | 1 archivo de 1.204 líneas | 19 módulos con lógica en `src/` (20 archivos) + 2 `.ui` |
| **UI** | `src/ui/Insertar_evt.ui`, 3 `QRadioButton` de origen + 2 `QCheckBox` (verificación, inserción) | `src/ui/app_acel_rsa.ui`, ventana única con árbol de lote, visor y panel de parámetros |
| **Lector `.EVT`** | `obspy.read(format='KINEMETRICS_EVT')` (devuelve **m/s² calibrados**); fallback a `kw2asc.exe` en VM `O:\KINEMETRICS` (devuelve **cuentas**) | Lector propio `kinemetrics_evt.leer_evt()`: binario puro, 12 y 18 canales, EOF prematuro, sin VM ni ObsPy |
| **Canales soportados** | Los que entienda ObsPy (12 típicos); 18 no verificado | 12 y 18 canales, `frameSize` variable |
| **Dependencias** | `src/librerias/rsa_io.py` + `metodos_rsa` (`parametros_estaciones`, `obtener_directorios`, `recolectar_evt`, `clasificar_evento_sismico`, `ejecutar_en_vm`) | Autónomo: `numpy`, `obspy` (solo `Stream`), `matplotlib`, `PyQt5`, `scipy`, `reportlab` |
| **Salida MiniSEED** | `<EST|SERIAL>_<AAAAMMDD_HHMMSS>.mseed`, `reclen=512`, encoding adaptativo | `<EST>_<AAAAMMDD_HHMMSS>.mseed`, `reclen=512`, encoding adaptativo |
| **Unidades del MiniSEED** | **m/s²** (ruta nativa) o **cuentas** (ruta VM) | **cuentas `int32`** por defecto; admite `m/s²` con `en_unidades_fisicas_ms2=True` (nunca usado por la app) |
| **Escritura en catálogo** | **Sí**: token de 12 caracteres en la columna `idx_estacion+3` de la matriz del día | **No**: solo consulta la matriz para contrastar (±5 min) |
| **Sincronización temporal** | Ajusta el `starttime` al evento más cercano del catálogo (±5 min) | Solo marca el reset a 1980; **no** ajusta al evento |
| **Análisis** | Ninguno (solo gráfico de verificación) | Spline RSA 2.5 s (ADR-010), Boore & Bommer, Fourier, Newmark-Beta, PGA/PGV/PGD/Arias/D5-95 |
| **Exportaciones** | MiniSEED + CSV de reporte | MiniSEED, CSV/TXT de series y espectro, PEER `.AT2`, PDF 2 páginas |
| **Deduplicación** | SHA-1 + claves de organización/evento en inventario maestro | SHA-1 en el log de lote |
| **Reanudación** | No (reprocesa todo) | Sí: `clasificacion_evt.csv` por carpeta y salto al primer `Pendiente` |

---

## 2. Qué hace hoy cada uno

### 2.1 `Insercion de estaciones EVT.py` — el que cierra el ciclo

```mermaid
flowchart TD
    A["Origen: directorio con fecha · directorio completo · lista CSV"] --> B["Inventario SHA-1 (solo directorio completo)"]
    B --> C["obspy.read(KINEMETRICS_EVT)"]
    C -->|falla| D{"¿Existe O:\\KINEMETRICS?"}
    D -->|sí| E["kw2asc.exe en VM → cuentas ASCII"]
    D -->|no| F["No legible: se reporta"]
    C -->|ok| G["Corregir reset 1980 (ruta o mtime)"]
    E --> G
    G --> H["Ajuste al evento del catálogo (±5 min)"]
    H --> I["clasificar_evento_sismico()"]
    I --> J{"¿Verificación?"}
    J -->|sí| K["Figura + confirmación del analista"]
    J -->|no| L
    K --> L{"¿Inserta?"}
    L -->|sí| M["MiniSEED atómico adaptativo"]
    M --> N["Token en la matriz del día"]
    N --> O["Reescribe AAAAMMDD_estaciones.csv"]
    L -->|no| P["Reporte: motivo real"]
```

**Lo que aporta y nadie más tiene:**

1. **Escritura en el registro sísmico** (`insertar_evento_en_catalogo`, L348-434): valida estación en `estaciones.csv`, valida que el evento exista en la matriz del día, escribe el MiniSEED y marca la columna con `estacion + componente + '1000000'` (L413-420).
2. **Reporte de inserción veraz** (L358-361, L422-432): el diccionario `reporte` viaja con `insertado`, `motivo`, `ruta_mseed`, `encoding_mseed`, `token` y `columna`. La matriz **solo se reescribe si hubo inserción real** (L592-599).
3. **Sincronización con el catálogo** (`ajustar_tiempos_stream_con_catalogo`, L147-206): mueve el registro al evento real y deduce el tipo (`FF`, `FC`, `SISMO`).
4. **Corrección efectiva del reset a 1980** (L119-144): reconstruye la fecha con el nombre del directorio `AAAAMMDD` o con el `mtime`. Acel-RSA **no** hace esto (§6-G).
5. **Inventario maestro con claves de duplicado** (L740-841): 24 columnas con metadata del equipo (serial, modelo, instrumento), `clave_organizacion` (SERIAL/ESTACIÓN) y `clave_evento` para detectar **repeticiones no idénticas** (mismo evento descargado dos veces con distinto tamaño).
6. **Encoding adaptativo sin pérdida** (L209-345): evita aplanar a cero los registros calibrados en m/s²; política documentada y probada contra el error real de `STEIM1`.
7. **Salida por serial** (L367-373, L511-524): organiza los `.mseed` por número de serie del equipo, no por estación.

### 2.2 `Acel-RSA` — el que entiende la señal

```mermaid
flowchart TD
    A["Origen: archivo · carpeta SHA-1 · lista CSV"] --> B["gestor_lote_evt: homologar + log por carpeta"]
    B --> C["kinemetrics_evt.leer_evt (propio, 12/18 canales)"]
    C --> D["Visor embebido: trazas / series / espectros"]
    D --> E["Clasificación A=Sismo · D=Ruido persistida"]
    E --> F["Corrección ADR-010 o Boore & Bommer"]
    F --> G["Métricas + Fourier + Newmark-Beta"]
    G --> H["MiniSEED · CSV/TXT · PEER .AT2 · PDF"]
```

**Lo que aporta y nadie más tiene:**

1. **Independencia de la VM y de ObsPy para `.EVT`**: lector binario propio, con 18 canales y frames irregulares (`kinemetrics_evt.py`, 1.783 líneas). El flujo deja de depender de `O:\KINEMETRICS`.
2. **Clasificación persistente y reanudable** (`clasificacion_evt.csv` por carpeta, `gestor_lote_evt.guardar_item_en_log_carpeta`): el analista puede parar y retomar; hay filtros `Pendientes/Sismos/Ruido`.
3. **Análisis acelerográfico completo**: el método operativo de la RSA (spline 2.5 s, ADR-010) y la alternativa Boore & Bommer, con espectro de respuesta y métricas de ingeniería.
4. **Salidas que el gremio consume**: PEER NGA `.AT2`, series y espectros en CSV/TXT, PDF de 2 páginas con el método de corrección declarado.
5. **Visor embebido sin diálogos bloqueantes**: se clasifica con el teclado (`A`/`D`) mientras se ve la señal; nada de `plt.show()` por archivo.
6. **Modularidad**: 19 módulos con responsabilidades separadas y contextos técnicos escritos (§`acel_rsa/src/*_contx.md`).

---

## 3. Matriz de capacidades

| # | Capacidad | `Insercion...` | `Acel-RSA` | Comentario |
|---|---|:---:|:---:|---|
| 1 | Leer `.EVT` sin VM | ✗ (ObsPy) | ✓ | El nativo además soporta 18 canales |
| 2 | Leer `.EVT` con 18 canales | ? | ✓ | No verificado en ObsPy |
| 3 | Leer `.mseed` | ✗ | ✓ | Solo en modo archivo individual |
| 4 | Leer ASCII (`.001`, `.1g1`) | ✓ (vía VM) | ✓ | Acel-RSA también acepta `.txt`/`.csv` |
| 5 | Inventario de carpeta con SHA-1 | ✓ | ✓ | Inserción añade metadata + claves de evento |
| 6 | Hoja de ruta con árbol y filtros | ✗ | ✓ | |
| 7 | Clasificación sismo/ruido | ✓ (interna) | ✓ (persistida) | Ver §6-H |
| 8 | Reanudar trabajo previo | ✗ | ✓ | |
| 9 | Contraste con catálogo `DIA/` | ✓ (ajusta) | ✓ (solo informa) | |
| 10 | **Escribir en la matriz del día** | **✓** | **✗** | El hueco central de Acel-RSA |
| 11 | **Token `EEEECBFFIISS`** | **✓** | **✗** | |
| 12 | MiniSEED atómico `reclen=512` | ✓ | ✓ | Código duplicado, casi idéntico |
| 13 | Encoding adaptativo sin pérdida | ✓ | ✓ | `gestor` lo copió de aquí |
| 14 | Corrección reset 1980 **efectiva** | ✓ | ✗ | Acel-RSA solo marca |
| 15 | Ajuste al evento del catálogo | ✓ | ✗ | |
| 16 | Salida organizada por serial | ✓ | ✗ | |
| 17 | Análisis: spline RSA / Boore | ✗ | ✓ | |
| 18 | Métricas PGA/PGV/PGD/Arias/D5-95 | ✗ | ✓ | |
| 19 | Espectro de respuesta | ✗ | ✓ | |
| 20 | PEER `.AT2` | ✗ | ✓ | |
| 21 | PDF de ingeniería | ✗ | ✓ | |
| 22 | Reporte de lote CSV | ✓ | ✓ | Esquemas distintos |
| 23 | Dry-run / simulación de inserción | ✗ | — | Recomendado para la fusión |
| 24 | Ayuda integrada (`F1`/HTML) | ✓ | ✓ | |

---

## 4. Ventajas exclusivas, en una frase cada una

**De `Insercion de estaciones EVT.py`:**

- Es el único que **completa** el proceso: sin él, el `.mseed` queda huérfano y la matriz del día sin la marca de la estación.
- **Nunca miente**: el estado `insertado/motivo` viaja en un diccionario y la matriz se reescribe solo si hubo cambio real (corrige el falso positivo histórico).
- **Sincroniza con el evento** del catálogo en lugar de confiar en el reloj del equipo.
- **Corrige de verdad** el reset a 1980 usando la ruta o el `mtime`.
- **Inventario maestro** con metadata de equipo y detección de repetidos no idénticos.
- **Encoding sin pérdida** pensado desde un fallo real de producción.
- **Organización por serial**, útil cuando un equipo cambia de estación.

**De `Acel-RSA`:**

- **No depende de VirtualBox ni de ObsPy** para leer `.EVT`: el flujo es reproducible en cualquier PC.
- **Soporta 18 canales** y frames irregulares: los `.EVT` que ObsPy rechaza, este los lee.
- **Trabajo reanudable**: el analista no repite lo ya clasificado.
- **Análisis de ingeniería completo** en la misma ventana donde se ve la señal.
- **Salidas estándar** (PEER, PDF, espectros) listas para ETABS/SAP2000/OpenSees.
- **Modular y documentado**: 19 contextos técnicos y separación clara de responsabilidades.

---

## 5. Debilidades que la fusión debe resolver

| Programa | Debilidad | Evidencia |
|---|---|---|
| Inserción | Monolito de 1.204 líneas; UI, negocio y E/S en el mismo archivo | archivo único |
| Inserción | Lectura `.EVT` dependiente de ObsPy; si falla, depende de una VM con unidad `O:` | L468-479 |
| Inserción | `procesar_archivo_evt` hace `st.copy()` + `clasificar_evento_sismico` con el stream completo en memoria | L527-529 |
| Inserción | Sin filtros ni reanudación: reprocesa todo el lote | L1020-1062 |
| Inserción | Autotest `verificar_encoding_mseed` con datos sintéticos (el usuario ya pidió retirarlo) | L1076-1197 |
| Inserción | `except Exception` amplios que ocultan fallos de escritura | L475-477, L600-601 |
| Acel-RSA | **No inserta**: el CSV de clasificación no alimenta el catálogo | `acel_rsa` no escribe matrices |
| Acel-RSA | `corregir_tiempo_reset_1980()` es un no-op | `gestor_lote_evt.py:244-250` |
| Acel-RSA | Sin `QThread`: el análisis corre en el hilo de la UI | contx §2 |
| Acel-RSA | No organiza por serial ni ajusta al evento del catálogo | — |

---

## 6. Conflictos que bloquean la fusión

Estos no son "detalles a pulir": si se integran sin decidirlos, se producen `.mseed` incompatibles y matrices inconsistentes.

### A. Unidades del MiniSEED — **RESUELTO**: se deciden por equipo, con `estaciones.csv`

Regla acordada: **la unidad no se elige por preferencia del programa, sino por el equipo de la estación**, y el dato que manda está en `procesamiento/datos/estaciones.csv`.

Evidencia de que así es como funciona ya la cadena de producción:

| Pieza | Qué hace | Código |
|---|---|---|
| `estaciones.csv` | 101 estaciones, separador `;`, cabecera con índice de columna (`ESTACION(21)`, `SENSOR(2)`, `BITS(7)`, `CALIBRACION(8)`, `GANANCIA(9)`, `FACTOR_MUL(11)`…) | `procesamiento/datos/estaciones.csv` |
| `parametros_estaciones()` | Devuelve un diccionario por nombre de columna con una lista indexada por estación | `metodos_gestion.py:116-200` |
| MiniSEED diario | Se escribe **`STEIM1`** (enteros), no punto flotante | `rsa_io.py:140-148`, `rsa_utilidades.py:141`, `rsa_procesamiento.py:1349` |
| Reportes | Convierten a unidad física con `valor = GANANCIA × (dato − media) / FACTOR_MUL` | `metodos_rsa.py:210`; `rsa_pdf_reportes.py:347`; `rsa_pdf_catalogo.py:1985` |
| `correccion()` | Divide la señal por `FACTOR_MUL` (`fondo_escala`) | `rsa_dominio.py:108,177-179` |
| Comentario de contrato | *"Ganancia para obtener los datos reales… diferenciado entre estaciones de registro continuo en entero y los ETNA en punto flotante"* | `rsa_pdf_graficos.py:965` |

**Consecuencia para el programa unificado**: existe un solo contrato válido, y es el de la cadena de producción:

1. **Estación de registro continuo** (la mayoría): el MiniSEED guarda **cuentas enteras** (`STEIM1`); la unidad física se obtiene al multiplicar por `GANANCIA/FACTOR_MUL` de esa estación.
2. **Estación ETNA** (hoy `CHAB` y `CHAC`, nombre `ETNA CHANLUD BASE/CIMA` en el catálogo): el registro viaja en **punto flotante** (m/s², como entrega ObsPy); `FACTOR_MUL = 0.01` lo lleva a **gal** (`m/s² ÷ 0.01 = ×100`).

Es decir: **Acel-RSA ya produce lo correcto para las estaciones continuas** (cuentas `int32`) y **`Insercion...` produce lo correcto para las ETNA** (m/s² floats). El conflicto no es de filosofía: es que cada programa aplica la mitad de la regla a todas las estaciones.

**Lo que falta definir** (ver §12): cuál es el discriminador exacto de "es ETNA" y qué hacer con las familias de `FACTOR_MUL` que aparecen invertidas en el catálogo.

### B. Metadatos de traza

| | Red | Estación | Canal |
|---|---|---|---|
| Inserción | la de ObsPy | la del `.EVT` homologada | `"0"`, `"1"`, `"2"` |
| Acel-RSA | `"EC"` | `estacion[:5]` | `EN{n}` |

Mismo evento, dos identificadores distintos → dos trazas diferentes para el mismo dato.

### C. Diccionario de estaciones divergente

`DICCIONARIO_ESTACIONES_DIRECTORIO` es idéntico en los 41 pares **salvo uno**:

| Clave | `Insercion...:63` | `gestor_lote_evt.py:67` |
|---|---|---|
| `EEEBASE` | `EEAS` | `EEBA` |

El resto de claves coincide. Es un error de una línea, pero afecta la estación sugerida y, aguas abajo, la columna del catálogo.

### D. Nombres de archivo `.mseed`

- Inserción: `<SERIAL>_<fecha>.mseed` cuando se usa salida por serial (L367-368, L511-524).
- Acel-RSA: `<ESTACION>_<fecha>.mseed` siempre (`_nombre_base_estandar`, L824).
Dos políticas en el mismo repositorio; hay que elegir una y documentarla.

### E. Formatos de log

| Archivo | Quién | Separador / columnas |
|---|---|---|
| `clasificacion_evt.csv` | Acel-RSA | `,` · 11-12 columnas de revisión |
| `inventario_evt_directorio_completo.csv` | Inserción | `;` · 24 columnas con metadata y claves |
| `procesados_desde_csv.csv` | Inserción | según `rsa_io` · 12 columnas de resultado |
| `resumen_lote_*.csv` | Acel-RSA | `,` · 11 columnas |

Cuatro formatos para el mismo concepto ("qué pasó con este archivo").

### F. Dependencias y estructura

Inserción importa `rsa_io` y `metodos_rsa` de `procesamiento/src/librerias` (L10-27) y se apoya en `parametros_estaciones()` y `clasificar_evento_sismico()`. Acel-RSA es autónomo. La fusión debe decidir si el nuevo programa **absorbe** esas funciones (recomendado: portarlas como módulos de `acel_rsa`) o **depende** de `src/librerias` (más simple, pero acopla el módulo satélite al programa integrado).

### G. Corrección del reset a 1980

- Inserción **corrige** (L119-144).
- Acel-RSA **solo marca** (`gestor_lote_evt.py:244-250`).
La fusión debe adoptar la versión que corrige y dejar la marca como dato de auditoría.

### H. Clasificación automática

Inserción usa `metodos_rsa.clasificar_evento_sismico()` (L528) para decidir si el evento es sismo; Acel-RSA **no clasifica automáticamente**: el analista decide con `A`/`D`. Son cosas distintas y complementarias: conviene conservar la sugerencia automática como *preclasificación* y la decisión humana como *verdad*.

---

## 7. Arquitectura propuesta para el programa único

Principio: **`acel_rsa` como base** (ya es modular y tiene el lector propio), añadiendo la capa de catálogo que hoy vive en el monolito.

```mermaid
flowchart TD
    subgraph UI["UI única: app_acel_rsa.ui ampliada"]
        U1["1. Origen"] --> U2["2. Depuración visual"]
        U2 --> U3["3. Análisis"]
        U3 --> U4["4. Exportar"]
        U4 --> U5["5. Insertar en el registro sísmico (dry-run por defecto)"]
    end

    subgraph NUCLEO["Núcleo (ya existe)"]
        EVT["kinemetrics_evt: lector/escritor .EVT"]
        GEST["gestor_lote_evt: lote, SHA-1, log"]
        PROC["procesamiento_acel: ADR-010, espectros"]
        PDF["reporte_pdf_acel"]
    end

    subgraph NUEVO["Módulos nuevos (portados del monolito)"]
        CAT["catalogo_dia.py: leer/escribir matriz, token, búsqueda por evento"]
        SIN["sincronizacion_evt.py: reset 1980 efectivo + ajuste ±5 min"]
        INS["insercion_registro.py: orquesta escritura MiniSEED + token + reporte"]
    end

    subgraph DATOS["Datos"]
        M1["G:/Mi unidad/DIA/AAAAMMDD_estaciones.csv"]
        M2["datos/estaciones.csv"]
        M3["clasificacion_evt.csv"]
    end

    U5 --> INS
    INS --> CAT
    INS --> SIN
    INS --> GEST
    U2 --> GEST
    U3 --> PROC
    U4 --> PDF
    CAT --> M1
    CAT --> M2
    GEST --> M3
```

### Reparto de responsabilidades

| Módulo nuevo | Contenido portado de Inserción | Por qué separado |
|---|---|---|
| `catalogo_dia.py` | `insertar_evento_en_catalogo` (L348-434), búsqueda del evento por `AAAAMMDD_HHMMSS.sis`, token, columnas | Es el único que toca datos operativos: aislarlo permite probarlo con matrices de ejemplo y añadir dry-run |
| `sincronizacion_evt.py` | `corregir_tiempo_reset_1980` (L119-144), `ajustar_tiempos_stream_con_catalogo` (L147-206) | Corrige dos carencias de `gestor_lote_evt` y debe testearse aparte |
| `insercion_registro.py` | Orquestación de `procesar_archivo_evt` (L436-620) sin la parte de UI | Deja la GUI delgada y el flujo auditable |
| `calibracion_estaciones.py` | `parametros_estaciones()` + política de unidad por equipo | Es el contrato que decide cuentas vs m/s² (§12) |

### Cambios en lo existente

1. `gestor_lote_evt.escribir_mseed_atomico`: aceptar `unidades` y `metadatos_traza`; eliminar la duplicación con `escribir_atomico_mseed`.
2. `gestor_lote_evt.registro_evt_a_stream`: canal `EN{n}` y red `EC` pasan a ser parámetros (compatibilidad con lo ya archivado).
3. `gestor_lote_evt.corregir_tiempo_reset_1980`: sustituir el no-op por la versión de Inserción.
4. `DICCIONARIO_ESTACIONES_DIRECTORIO`: una sola fuente (corregir `EEEBASE → EEBA`, que es lo que dice el catálogo).
5. `app_acel_rsa.ui`: añadir un `QGroupBox` final "Insertar en el registro sísmico" con: casilla de activación, **modo simulación** por defecto, carpeta `DIA` destino, tolerancia y botón de ejecución.

---

## 8. Plan de integración por fases

| Fase | Entregable | Criterio de aceptación |
|---|---|---|
| **0. Contrato** | Documento de decisiones (§9) firmado | Unidades, nombres y diccionario únicos definidos |
| **1. Extraer el catálogo** | `catalogo_dia.py` + pruebas con matriz sintética | Insertar/marcar/no-insertar con el mismo resultado que hoy, sin tocar `G:` |
| **2. Sincronización** | `sincronizacion_evt.py` | Un `.EVT` con reloj en 1980 queda en la fecha real; el ajuste ±5 min coincide con el actual |
| **3. Escritor único** | `gestor_lote_evt` con `unidades` y metadatos parametrizados | Los `.mseed` antiguos se siguen leyendo igual |
| **4. UI** | Panel "Insertar" con dry-run y reporte | El analista ve antes de escribir qué se insertaría |
| **5. Validación en paralelo** | Lote real procesado por el programa nuevo **y** por el viejo | Mismas estaciones marcadas, mismos tokens, mismos `.mseed` (byte a byte si se fija el encoding) |
| **6. Retiro** | `Insercion de estaciones EVT.py` → `obsoletos/` con su `.bat` y su `_contx.md` | Nada del repositorio lo invoca |

> La fase 5 es la única que puede tocar `G:\Mi unidad\DIA`. Debe hacerse con una carpeta de destino de prueba y con el usuario presente.

---

## 9. Decisiones que necesito de ti antes de escribir código

1. ~~**Unidades del MiniSEED del programa unificado**~~ → **RESUELTO**: se deciden por equipo según `procesamiento/datos/estaciones.csv` (§6-A y §12). Discriminador: **lista/columna explícita**; el factor recíproco se verificará contra un reporte real antes de codificar (§12.4).
2. **¿Se conserva la salida por serial**, o se abandona en favor de `<ESTACION>_<fecha>.mseed`?
3. **¿El programa unificado reemplaza a `Insercion de estaciones EVT.py`**, o conviven un tiempo? (Recomiendo convivencia hasta validar la fase 5.)
4. **¿La inserción debe seguir exigiendo que el evento exista en la matriz del día**, o debe poder crearlo?
5. **¿La clasificación automática (`clasificar_evento_sismico`) se usa como preclasificación** en la nueva UI, o se mantiene solo la decisión del analista?
6. **Ubicación del programa final**: ¿nuevo módulo en `acel_rsa/` (p. ej. `app_registro_acel.py`), o integración en `src/programa_integrado.py`?

---

## 10. Anexo — Diferencias verificadas entre los dos diccionarios

```
$ diff conceptual (41 pares)
  EEEBASE : Insercion="EEAS"  |  gestor_lote_evt="EEBA"   ← única discrepancia

DICCIONARIO_ESTACIONES_EVT: idéntico en ambos (10 pares):
  ACC1→EEAS, CHB→CHAB, CHC→CHAC, MZB→MABA, MZC→MACI,
  MZD→MADE, PABA→DPBA, PACI→DPCI, UCET→UCET, UDEC→UCET
```

Ambos programas comparten además la misma política de nombre base `<ESTACION>_<AAAAMMDD_HHMMSS>` y el mismo `reclen=512`, lo que facilita la fusión.

---

## 11. Verificación realizada

| Comprobación | Estado |
|---|---|
| Lectura completa de `Insercion de estaciones EVT.py` (1.204 líneas) | ✅ |
| Lectura completa de los 19 módulos de `acel_rsa/src` (vía contextos + código clave) | ✅ |
| Contraste de diccionarios de estaciones | ✅ (una discrepancia) |
| Contraste de unidades MiniSEED | ✅ (m/s² vs cuentas) |
| Ejecución de cualquiera de los dos programas | ❌ **No ejecutado** |
| `procesamiento/datos/estaciones.csv` (101 estaciones) | ✅ Leído y analizado por familias |
| `metodos_gestion.parametros_estaciones()`, `rsa_dominio.correccion()`, `metodos_rsa.imprimir_plt()`, `rsa_pdf_reportes`, `rsa_pdf_catalogo`, `rsa_pdf_graficos` | ✅ Inspeccionados para fijar el contrato de unidades |
| `rsa_io.escritura_archivo` / `lectura_archivo` (E/S de las matrices) | ⚠️ Solo localizado su uso; **no inspeccionado** |
| Prueba de inserción real en `DIA/` | ❌ No realizada (datos operativos) |

---

## 12. Anexo B — Calibración por estación: lo que dice `estaciones.csv`

### 12.1 Familias reales de las estaciones acelerográficas

Extraído de las 101 filas del catálogo (solo `SENSOR = ACELEROGRAFICO`):

| `BITS` | `CALIBRACION` | `FACTOR_MUL` | n | Estaciones |
|---:|---:|---:|---:|---|
| 16 | 10 | 0.003738403 | 2 | `UCET`, `UCAO` |
| 16 | 10 | 0.01 | 3 | `UCHU`, `PIJL`, `OCAN` |
| 16 | 10 | 12 | 2 | `MINA`, `CHAU` |
| 16 | 10 | 535 | 3 | `KALU`, `TAMA`, `LAB2` |
| 20 | 0.25 | 0.01 | 1 | `FLAD` |
| 20 | 0.25 | 267.4938776 | 3 | `CHA2`, `CHA1`, `LAB1` |
| 20 | 10 | 20 | 13 | `YANT`, `AC32`…`AC42`, `OCAT` |
| 20 | 2 | 20 | 1 | `PRM1` |
| 24 | 10 | 0.003738403 | 16 | `CENT`, `ACHC`, `AHUA`, `UDAZ`, `MIRA`, `DPBA`, `DPCI`, `MADE`, `MACI`, `MABA`, `REGC`, `CICA`, `DPME`, `EEBA`, `EEAN`, `EEAS` |
| 24 | 10 | 0.01 | 2 | **`CHAB`, `CHAC`** (los ETNA) |

### 12.2 Inconsistencia detectada en el catálogo

`0.003738403 × 267.4938776 = 0.99999991`: **son recíprocos**. El catálogo guarda dos familias del mismo factor invertidas entre sí:

- 3 estaciones con `267.4938776` (probablemente **cuentas por unidad**),
- 18 estaciones con `0.003738403` (probablemente **unidad por cuenta**).

Si `correccion()` divide en todos los casos (`rsa_dominio.py:108`), una de las dos familias produce un error de ~71.000×. No puedo resolverlo sin un registro real de esas estaciones: **requiere tu confirmación** (o revisión de los reportes diarios de `DPBA`/`MABA`/`EEBA`, que son de la familia `0.003738403`).

### 12.3 Diseño propuesto para el programa unificado

Módulo nuevo `calibracion_estaciones.py`:

```python
def parametros_calibracion(codigo_estacion) -> dict:
    """Lee estaciones.csv una vez (caché) y devuelve:
       sensor, bits, calibracion, ganancia, factor_mul, muestreo,
       y la política de unidad: 'cuentas' | 'ms2'."""
```

Contrato que consumiría el escritor de MiniSEED:

| Equipo | dtype de salida | `encoding` | Unidad en el archivo | Factor a unidad física |
|---|---|---|---|---|
| Registro continuo (16/20/24 bits) | `int32` | `STEIM1` | cuentas | `GANANCIA / FACTOR_MUL` |
| ETNA (`CHAB`, `CHAC`) | `float32` | `FLOAT32` | m/s² | `×100` (→ gal) o `0.01` de `FACTOR_MUL` |

### 12.4 Decisiones tomadas y preguntas abiertas

**Decidido (2026-12-05):**

1. **Discriminador de ETNA**: **lista/columna explícita**, no heurísticos por nombre ni por `FACTOR_MUL`.
   - *Implementación inmediata sin tocar datos operativos*: constante en `calibracion_estaciones.py`, `ESTACIONES_ETNA = {"CHAB", "CHAC"}`, con comentario que remita a `estaciones.csv`.
   - *Implementación definitiva*: nueva columna `FORMATO_EVT` (`ETNA` | `CONTINUO`) en `procesamiento/datos/estaciones.csv`. Implica modificar un archivo que consume toda la cadena de producción (`parametros_estaciones()` recorre por posición, así que **debe ir al final** de la fila para no desplazar índices), y por tanto **requiere tu autorización explícita**.
2. **Familia recíproca de `FACTOR_MUL`**: **no se decide por deducción**. Se verificará contrastando un `.mseed` real de la familia `0.003738403` (p. ej. `DPBA` o `MABA`) con su reporte diario publicado: el factor correcto es el que reproduce el PGA del reporte. Queda como **deuda bloqueante** de la fase 2.

**Preguntas que siguen abiertas:**

1. **¿MiniSEED guarda cuentas también para las ETNA** (uniformando todo a `STEIM1`), o se mantiene la excepción float? Uniformar simplifica el consumo aguas abajo, pero obliga a recalcular el histórico.
2. **`CALIBRACION` y `GANANCIA`**: ¿entran en la fórmula de unidad física o son solo para las gráficas? Hoy el código las usa junto con `FACTOR_MUL` en `metodos_rsa.py:210`.
