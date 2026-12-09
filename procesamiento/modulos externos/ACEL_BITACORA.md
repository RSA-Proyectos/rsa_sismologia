# Bitácora técnica — archivo acelerográfico RSA

> **Documento vivo. NO es el informe final.** Aquí se acumula todo lo que se descubre, se decide y se produce. El informe para la dirección se redactará al final, cuando el archivo esté ordenado. Las secciones 1–8 son **evidencia acumulada**; las secciones 9–13 son el estado de la investigación.

**Ámbito**: `E:\Mi unidad\ACEL` — archivo de registros `.EVT` de las estaciones acelerográficas
**Volumen**: 42.010 archivos · 4.887 carpetas · 4 raíces de organización · 1998–2026
**Inicio de la auditoría**: 2026-12-05
**Naturaleza**: solo lectura sobre los datos. No se modificó ni un solo archivo del archivo original.

---

## 1. Resumen ejecutivo (borrador, para uso interno)

El archivo acelerográfico **existe y está completo**, pero **no es trazable**: no permite responder con certeza qué evento es cada archivo, cuándo ocurrió, de qué estación proviene ni si ya fue clasificado.

Cinco conclusiones para la dirección:

1. **Dos tercios del archivo están clasificados por el nombre de la carpeta**, no por un registro formal. Hay 27.861 archivos dentro de carpetas llamadas a mano `sismo`, `sismos`, `ruido` o `ruidos`.
2. **El 53 % del archivo son copias.** 42.010 archivos contienen solo **19.735 registros distintos**; el resto son duplicados exactos del mismo contenido, repartidos en cuatro árboles paralelos.
3. **Uno de cada ocho registros tiene la fecha rota.** 4.910 archivos declaran 1980 porque el equipo se reseteó, y la fecha real solo puede reconstruirse por inferencia.
4. **La estación declarada por el equipo no es confiable.** Un mismo número de serie (identidad física del instrumento) aparece asociado a hasta **seis códigos de estación distintos**, y uno de esos códigos (`EEAS`) es en realidad un valor por defecto grabado en **9 equipos**.
5. **La clasificación real está hecha sobre el 8 % del material.** De 19.735 registros únicos, solo 1.644 (8,3 %) tienen decisión de analista; 18.088 están pendientes.

**Consecuencia institucional**: hoy no es posible demostrar, con el archivo en la mano, que un sismo determinado fue revisado, ni que un registro corresponde al evento que se le atribuye. Cualquier publicación, peritaje o informe técnico basado en estos datos arrastra esa incertidumbre.

---

## 2. Qué se auditó y cómo

| Elemento | Detalle |
|---|---|
| Archivos `.EVT` | 42.010 |
| Carpetas | 4.887 (profundidad 1 a 8 niveles) |
| Registros de clasificación (`clasificacion_evt.csv`) | 3.522, uno por carpeta con `.EVT` |
| Catálogo de estaciones | `procesamiento\datos\estaciones.csv` (101 códigos) |
| Catálogo sísmico | `E:\Mi unidad\DIA` (no modificado) |
| Método | Lectura completa y cruce automatizado; sin edición de datos |

Los 3.522 archivos de clasificación **existen y son homogéneos** (una sola estructura de 16 columnas). El problema no es su ausencia, sino su contenido y su relación con la realidad del archivo.

---

## 3. Hallazgos

### H1. Cuatro archivos paralelos del mismo material

| Raíz | Archivos | Función aparente |
|---|---:|---|
| `Reg-Acel` | 34.734 | Depósito principal (83 % del total) |
| `Acel-Reg todos` | 2.679 | Revisión reciente |
| `Acel-Reg` | 2.592 | Organización antigua por año |
| `Acel-Reg-Eventos` | 2.005 | Eventos separados manualmente |

El mismo registro puede estar en dos o tres de estas raíces, sin marca de cuál es el original.

### H2. Duplicación masiva

- 42.010 archivos → **19.735 contenidos distintos**.
- **22.275 archivos (53 %)** son copias exactas (mismo `sha1`), hasta **15 copias** del mismo registro.
- Los duplicados se producen por: bajadas repetidas del mismo equipo en fechas distintas, y reorganizaciones manuales del árbol.

**Impacto**: el trabajo de revisión se multiplica; la clasificación hecha en una copia no se propaga a las demás.

### H3. La identidad de la estación no es confiable

- Los equipos declaran en su cabecera un código de estación que **no corresponde** a donde están archivados.
- **22 equipos** (número de serie) para 42.010 archivos; **10 de ellos** aparecen con más de un código de estación a lo largo del tiempo.
- El código `EEAS` aparece en **9 equipos distintos y 14 carpetas**: es un valor por defecto del instrumento, no una asignación real. Afecta a **18.081 archivos (43 %)**.
- **12 códigos** usados en los registros (`SSA`, `UC`, `BEE`, `ACC2`, `UCLA`, `VICT`, `ROTA`, `UDCU`, `UDCC`, `SSA2`, `OBSI`, `2783`) **no existen en el catálogo institucional**; suman 5.138 archivos.

### H4. Las fechas no son verificables

| Situación | Archivos | % |
|---|---:|---:|
| Fecha del equipo válida (≥ 1990) | 36.949 | 87,9 % |
| **Fecha en 1980 (reloj reseteado)** | **4.910** | **11,7 %** |
| Fecha anterior a 1990 distinta de 1980 | 144 | 0,3 % |
| Sin fecha | 7 | 0,02 % |

La estructura de carpetas no permite recuperarlas de forma directa:

| Elemento de la ruta | Archivos que lo tienen | Fiabilidad |
|---|---:|---|
| Carpeta de **evento** (`AAMMDD`, la escribe el equipo) | 4.362 (10,4 %) | **96,6 %** coincide con la fecha del registro cuando el reloj está bien |
| Carpeta de **descarga** (`AAAAMMDD`, la escribe el usuario) | 27.631 (65,8 %) | Es la fecha de bajada, **no** la del sismo; admite errores de tipeo y formatos distintos |
| Ninguna fecha en la ruta | 13.912 (33,1 %) | — |

Además aparecen **dos formatos de carpeta incompatibles** (`AAMMDD` y `AAAAMM`), y en 865 casos la carpeta de evento quedó también en 1980.

### H5. Descargas tardías y múltiples reseteos por periodo

- Se identificaron **586 periodos de descarga**. La mediana entre descargas es de **80 días**, pero **65 periodos superan el año** y **37 superan los dos años**.
- Cuanto más largo el periodo, más reseteos del equipo quedan dentro del mismo intervalo, y más difícil es ubicar cada evento en el tiempo.
- Casos documentados de **varios reseteos dentro de un mismo periodo de descarga**.

### H6. Intervención manual sin registro

- **27.861 archivos (66 %)** están dentro de carpetas nombradas a mano como `sismo`, `sismos`, `ruido` o `ruidos`. Esa clasificación **no tiene registro de quién, cuándo ni con qué criterio** la hizo.
- Hay carpetas con fechas imposibles, formatos mezclados y nombres de estación escritos de formas distintas para la misma estación.
- No existe bitácora de movimientos: no se puede saber si un archivo fue movido, renombrado o convertido.

### H7. Estado real de la clasificación

| Estado | Registros únicos | % |
|---|---:|---:|
| Pendiente | 18.088 | 91,7 % |
| Ruido | 1.418 | 7,2 % |
| Sismo | 226 | 1,1 % |
| Error | 3 | 0,0 % |

Sobre 42.010 archivos, la decisión de analista cubre **1.644 registros únicos (8,3 %)**.

---

## 4. Riesgos institucionales

| Riesgo | Descripción |
|---|---|
| **Trazabilidad** | No se puede demostrar la cadena archivo → evento → revisión. |
| **Reproducibilidad** | Dos personas que ordenen el mismo material obtendrían resultados distintos. |
| **Pérdida silenciosa** | Un registro puede estar solo como copia dentro de una carpeta manual, sin original identificado. |
| **Error científico** | Un sismo clasificado por nombre de carpeta puede no serlo; y viceversa. |
| **Continuidad** | El conocimiento de qué se hizo y por qué vive en la memoria de las personas, no en el archivo. |

---

## 5. Qué es recuperable y qué no

**Recuperable con certeza (solo lectura y cruce de datos):**

- Una lista de **19.735 registros únicos** con su contenido identificado por huella digital (`sha1`).
- La **estación correcta** por número de serie y periodo, para el 85 % de los registros.
- La **fecha** de los registros cuyo reloj está bien (87,9 %).
- Las **copias**: qué archivo es copia de cuál, y en qué carpetas está cada registro.

**Recuperable por inferencia (requiere método y validación):**

- La fecha de **2.235 registros** con reloj reseteado, combinando: carpeta de descarga (techo), descarga anterior (piso), el avance relativo del reloj desde 1980 y el anclaje con un sismo del catálogo.

**No recuperable:**

- La fecha exacta de los registros que no tienen ni carpeta de evento ni descarga fechada (parte de los 13.912 sin fecha en ruta).
- El criterio con que se clasificaron los 27.861 archivos de carpetas manuales.
- La garantía de que ningún archivo fue alterado antes de esta auditoría.

---

## 6. Esfuerzo estimado de recuperación

| Tarea | Volumen |
|---|---:|
| Revisar y clasificar registros únicos pendientes | 18.088 |
| Verificar registros con evidencia contradictoria | 1.537 |
| Fechar registros con reloj reseteado | 2.235 |
| Resolver intervalos dudosos de equipo/estación | 18 |

El trabajo es acotado porque **se hace una vez por registro**, no por archivo.

---

## 7. Recomendaciones

**Inmediatas (sin costo tecnológico):**

1. **No mover ni renombrar nada más** hasta cerrar la recuperación.
2. **Descarga periódica obligatoria**: máximo mensual. Con periodos de un año, un reset dentro del periodo es indistinguible.
3. **Registrar cada descarga** en una bitácora: fecha, equipo (serial), estación, responsable, carpeta creada.

**De proceso:**

4. Un solo árbol de datos; los otros tres se congelan como respaldo de solo lectura.
5. La clasificación se registra en el sistema, no en el nombre de la carpeta.
6. La carpeta de descarga es solo un contenedor; la fecha del evento manda.

**Técnicas (ya disponibles):**

7. Generar y mantener un **registro único por registro** que diga estación, fecha, estado y ubicación de todas las copias.
8. Validar el catálogo de estaciones contra la realidad física (serial ↔ estación).

---

## 8. Anexo: cómo se obtuvo cada número

| Dato | Fuente | Método |
|---|---|---|
| 42.010 archivos, 3.522 logs | Recorrido del árbol | Conteo directo |
| 19.735 registros únicos | Huella `sha1` | Agrupación exacta |
| 22.275 duplicados | Huella `sha1` | Resto de archivos menos registros únicos |
| 4.910 con fecha 1980 | Cabecera del `.EVT` | Lectura de metadatos |
| Carpeta de evento 96,6 % | Cruz carpeta ↔ fecha del `.EVT` | Solo registros con reloj válido |
| 586 periodos de descarga | Fechas `AAAAMMDD` en las rutas | Diferencia entre descargas consecutivas por estación |
| 27.861 en carpetas manuales | Nombre de carpeta | Coincidencia exacta `sismo(s)`/`ruido(s)` |
| 12 códigos fuera de catálogo | Cruce con `estaciones.csv` | Comparación con los 101 códigos |

**Los datos de soporte están disponibles en `E:\Mi unidad\ACEL\REPORTE\`** (registro único, maestro de equipos, resúmenes y particiones por estación y por año), generados sin modificar el archivo original.

---

## 9. Contexto declarado por el usuario (reglas del archivo)

Reglas que explican cómo se genera y se archiva el material. **Son la base de todo lo demás.**

| # | Regla |
|---|---|
| 1 | Ruta típica: `... / AAAA (a veces) / AAAAMMDD / AAMMDD / *.EVT` |
| 2 | `AAMMDD` (6 dígitos) = **día del evento**. Lo escribe el equipo. |
| 3 | `AAAAMMDD` (8 dígitos) = **día de la descarga**. Lo escribe el usuario a mano; puede faltar o estar mal. |
| 4 | Por encima de eso: a veces año, a veces estación. Los nombres de estación son poco confiables. |
| 5 | Al resetearse, el equipo se va a **1980**: fecha **y** hora del `.EVT`, y la carpeta de evento pasa a `800101`, `800404`… (el reloj avanza desde 1980). |
| 6 | El identificador del evento incrementa el número dentro de la sesión (`AB001`, `AB002`…). El prefijo de dos letras **solo cambia al apagarse el equipo** (corte de energía o descarga). |
| 7 | Puede haber **varios reseteos dentro de un mismo periodo de descarga**, sobre todo porque la descarga se demora. |
| 8 | El archivo fue manipulado por el responsable anterior intentando "arreglarlo". Se pidió el material tal cual sale del equipo, pero **no hay certeza** de que se haya respetado. |

---

## 10. Decisiones tomadas

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-05 | **«Mismo evento» = mismo `sha1`.** Descartadas la agrupación por serial+hora y por hora entre estaciones | El usuario eligió la huella estricta; las otras dos se descartaron |
| 2026-12-05 | La **fecha de carpeta `AAAAMMDD` es de descarga**, no del evento | Verificado: no coincide con la fecha del EVT en el 71 % de los casos |
| 2026-12-05 | El **serial es la identidad** del equipo; la carpeta y la cabecera son evidencia secundaria | Los equipos se mueven entre estaciones; los nombres los pone el personal |
| 2026-12-05 | **Unidades por equipo** según `estaciones.csv` (ETNA en m/s²; resto en cuentas) | Decisión del usuario |
| 2026-12-05 | **No se modifica nada en `E:`** sin autorización expresa | Protección de datos operativos |
| 2026-12-05 | El **informe para la dirección se redacta al final**, no ahora | Instrucción del usuario |
| 2026-12-05 | **La clasificación se propaga por `sha1`** a todas las copias; solo se toca `estado_revision` y se respalda cada log | Evitar repetir el trabajo; el nombre de la carpeta no se renombra |
| 2026-12-05 | Se revisa **primero el bloque sugerido como sismo** (3.736), en lotes de 400 | Son los valiosos y son pocos; el catálogo no sirve como juez (2 de cada 3 fechas sin archivo) |

---

## 11. Artefactos generados

### En los datos (`E:\Mi unidad\ACEL\REPORTE\`)

| Archivo | Contenido |
|---|---|
| `indice_evt.csv` | 42.010 filas, una por `.EVT`, con estación resuelta y banderas |
| `maestro_seriales.csv` | 92 intervalos `serial + año → estación` (22 seriales) |
| `registros_unicos.csv` | **19.735 registros únicos** (lista de trabajo para clasificar) |
| `rangos_reset.csv` | **4.910 archivos reseteados**, cada uno con su rango o su fecha del nombre (3.432 por descarga · 402 por nombre · 1.076 sin dato) |
| `sin_fecha.csv` | **1.076 archivos marcados** sin ninguna fuente de fecha |
| `casos_raros.csv` | **113 casos en conflicto**: 106 en carpetas de sismo y ruido a la vez · 7 clasificados como sismo pero archivados en ruido |
| `casos_raros_para_clasificar.csv` | Los 113 casos en el formato que carga la app (`ruta_evt`, `procesar`); verificado: 113/113 cargan sin error |
| `respaldos/` | Copia previa de cada `clasificacion_evt.csv` modificado (propagación y reparación) |
| `resumen_estado.csv`, `resumen_estaciones.csv`, `resumen_anios.csv` | Conteos |
| `por_estacion/`, `por_anio/` | Particiones de lectura rápida |
| `README.md` | Esquema y reglas de los índices |

### En el repositorio

| Archivo | Función |
|---|---|
| `acel_rsa/src/indice_acel.py` | Genera el índice, el maestro y los resúmenes |
| `acel_rsa/src/registros_unicos.py` | Genera la lista de eventos únicos por `sha1` |
| `procesamiento/modulos externos/NORMALIZACION_ACEL_CRITERIOS.md` | Criterios de nombres, estados e índices |
| `procesamiento/modulos externos/COMPARATIVA_INSERCION_EVT_VS_ACEL_RSA.md` | Comparativa de los dos programas de inserción |

---

## 12. Preguntas abiertas

| # | Pregunta | Impacto |
|---|---|---|
| 1 | ¿Existe el formato de carpeta `AAAAMM` (año-mes)? Aparece en 381 archivos | Confunde la lectura de `AAMMDD` |
| 2 | En carpetas `800404`, `800107`…: ¿el día es el avance del reloj desde el reset? | **Respondida**: la carpeta 1980 es copia de la fecha del EVT (863 de 865 coinciden al día). No aporta nada nuevo: el reloj relativo ya está en el EVT |
| 3 | Los 13.912 archivos **sin fecha en la ruta**: ¿de dónde se obtiene la fecha? | ¿`mtime`? ¿nombre del archivo? ¿bitácora? |
| 4 | ¿Se alteró algún archivo antes de esta auditoría? | No verificable sin originales |
| 5 | Los 12 códigos fuera de catálogo (`SSA`, `UC`, `BEE`, `ACC2`, `UCLA`, `VICT`, `ROTA`, `UDCU`, `UDCC`, `SSA2`, `OBSI`, `2783`): ¿a qué equipos corresponden? | 5.138 archivos |
| 6 | ¿Existe una bitácora de descargas (papel, otra carpeta, correo)? | Permitiría fechar sin inferencia |

---

## 13. Registro cronológico

| Fecha | Qué se hizo | Resultado |
|---|---|---|
| 2026-12-05 | Auditoría inicial del árbol | 42.010 `.EVT`, 3.522 logs, 4 raíces |
| 2026-12-05 | Índice por archivo + maestro `serial + año` | 42.010 filas · 92 intervalos · 18 a revisar |
| 2026-12-05 | Lista de eventos únicos | 19.735 registros · 18.088 pendientes |
| 2026-12-05 | Verificación de fechas de carpeta | 96,6 % de acierto donde hay `AAMMDD`; el `AAAAMMDD` es descarga |
| 2026-12-05 | Medición de periodos de descarga | 586 periodos · mediana 80 días · 65 superan el año |
| 2026-12-05 | **A. Mapa de fuentes de fecha** | 88,0 % con fecha del EVT · 8,3 % solo techo de descarga · 3,2 % sin fecha · 0,4 % con fecha en el nombre · 0,1 % solo carpeta de evento |
| 2026-12-05 | **B. Prueba de carpetas 1980** | 863 de 865 coinciden con el EVT al día: la carpeta 1980 no aporta información adicional |
| 2026-12-05 | Prueba de fechado por `mtime` y catálogo (caso ChaBase 20251204) | **Falla**: los archivos se copiaron en el mismo segundo y el catálogo no registra `CHAB`/`CHAC` |
| 2026-12-05 | Rangos de fecha para los 4.910 reseteados | 3.432 con rango por descarga · 402 con fecha recuperada del nombre (`AAAAMMDDHHMM`, `MMDDHHMM`) · 1.076 sin dato · 1.857 marcados dudosos |
| 2026-12-05 | Marca de los archivos sin fecha | `sin_fecha.csv` con 1.076 archivos |
| 2026-12-05 | Pre-clasificación por carpetas manuales | 15.327 pendientes con sugerencia (3.736 sismo · 11.486 ruido · 105 conflicto) · 2.761 sin evidencia |
| 2026-12-05 | Lista de casos raros para revisión | 113 casos (106 en ambas carpetas, 7 contradicen su estado) · concentrados en DPBA (38), UCET (31), EEBA (16) |
| 2026-12-05 | Verificación de carga de listas en Acel-RSA | `cargar_lista_csv_evt` acepta el CSV: 113/113 ítems, 0 errores de lectura |
| 2026-12-05 | Clasificación de los 113 casos por el analista | 31 sismo · 82 ruido |
| 2026-12-05 | Propagación a todas las copias | **345 filas en 122 carpetas** (solo `estado_revision`), con respaldo |
| 2026-12-05 | Reparación de 113 `sha1` vacíos | La app, al guardar el log, dejó sin huella los 113 archivos revisados; se recalcularon desde el archivo |
| 2026-12-05 | Totales tras la clasificación | 19.735 únicos · 17.983 pendientes · sismo 250 · ruido 1.499 · error 3 |
| 2026-12-05 | Prueba del catálogo como segunda opinión | En 240 registros, 161 (67 %) no tienen archivo de catálogo; no sirve como juez |
| 2026-12-05 | Lote 01 de revisión | 400 sugeridos como sismo, fechas 1998-08-04 a 2006-04-22 → `lote_01_sismo.csv` |
| 2026-12-05 | Resultado del lote 01 | **341 sismo · 59 ruido** (15 % de la sugerencia de carpeta era falsa) · propagado a 915 filas en 112 carpetas |
| 2026-12-05 | Totales tras el lote 01 | Pendientes 17.583 · sismo 591 · ruido 1.558 · únicos 19.735 |
| 2026-12-05 | Lote 02 preparado | 400 sugeridos como sismo, fechas 2006-06-21 a 2012-06-15 |
| 2026-12-05 | Resultado del lote 02 | **282 sismo · 118 ruido** (30 % de la sugerencia era falsa) · propagado a 1.015 filas en 246 carpetas |
| 2026-12-05 | Totales tras el lote 02 | Pendientes 17.183 · sismo 873 · ruido 1.676 |
| 2026-12-05 | Incidente de proceso | El script de preparación sobrescribió `lote_02_sismo.csv` con el contenido del lote 03. El archivo se renombró a `lote_03_sismo.csv`; las clasificaciones del lote 02 están intactas en los logs. Se creó `preparar_lote.py` (no sobrescribe) para evitarlo |
| 2026-12-05 | Resultado del lote 03 | **219 sismo · 181 ruido** (45 % de la sugerencia era falsa) · propagado a 857 filas en 82 carpetas |
| 2026-12-05 | Totales tras el lote 03 | Pendientes 16.783 · sismo 1.092 · ruido 1.857 |
| 2026-12-05 | Lote 04 preparado | 400 sugeridos como sismo, fechas 2015-02-09 a 2017-01-02 |
| 2026-12-05 | Resultado del lote 04 | **284 sismo · 116 ruido** (29 % de la sugerencia era falsa) · propagado a 937 filas en 128 carpetas |
| 2026-12-05 | Totales tras el lote 04 | Pendientes 16.383 · sismo 1.376 · ruido 1.973 |
| 2026-12-05 | Lote 05 preparado | 400 sugeridos como sismo, fechas 2017-01-02 a 2019-01-31 |
| 2026-12-05 | Resultado del lote 05 | **363 sismo · 37 ruido** (9 % de la sugerencia era falsa) · propagado a 667 filas en 98 carpetas |
| 2026-12-05 | Totales tras el lote 05 | Pendientes 15.983 · sismo 1.739 · ruido 2.010 |
| 2026-12-05 | Lote 06 preparado | 400 sugeridos como sismo, fechas 2019-01-31 a 2021-04-06 |
| 2026-12-05 | Resultado del lote 06 | **358 sismo · 42 ruido** (10 % de la sugerencia era falsa) · propagado a 827 filas en 133 carpetas |
| 2026-12-05 | Totales tras el lote 06 | Pendientes 15.583 · sismo 2.097 · ruido 2.052 |
| 2026-12-05 | Lote 07 preparado | 400 sugeridos como sismo, fechas 2021-04-06 a 2023-01-28 |
| 2026-12-05 | Resultado del lote 07 | **314 sismo · 86 ruido** (21 % de la sugerencia era falsa) · propagado a 445 filas en 29 carpetas |
| 2026-12-05 | Totales tras el lote 07 | Pendientes 15.183 · sismo 2.411 · ruido 2.138 |
| 2026-12-05 | Lote 08 preparado | 400 sugeridos como sismo, fechas 2023-01-29 a 2024-07-07 |
| 2026-12-05 | Resultado del lote 08 | **364 sismo · 36 ruido** (9 % de la sugerencia era falsa) · propagado a 380 filas en 9 carpetas |
| 2026-12-05 | Totales tras el lote 08 | Pendientes 14.783 · sismo 2.775 · ruido 2.174 |
| 2026-12-05 | Lotes 09 y 10 preparados | Se separan los 536 restantes: 104 con fecha confiable (`lote_09`) y 432 con reloj 1980 (`lote_10`) |
| 2026-12-06 | Resultado del lote 09 | **97 sismo · 7 ruido** (7 % de error) · 102 filas en 4 carpetas |
| 2026-12-06 | Resultado del lote 10 (reloj 1980) | **402 sismo · 30 ruido** (7 % de error) · 777 filas en 117 carpetas |
| 2026-12-06 | Bloque «sugerido sismo» cerrado | 3.274 sismo clasificados de 3.736 sugeridos |
| 2026-12-06 | Totales al cerrar el bloque | Pendientes 14.247 · sismo 3.274 · ruido 2.211 |
| 2026-12-06 | Lote 11 preparado (bloque ruido) | 500 registros con fecha confiable, 1998-11-20 a 2005-04-27 |
| 2026-12-06 | Validación del clasificador heredado (`clasificar_evento_sismico`) | Contra 4.705 registros etiquetados: precisión 0,69 · exhaustividad 0,70 · **exactitud 0,63** |
| 2026-12-06 | Recalibración con los datos etiquetados | Regresión logística sobre duración, RMS, curtosis y frecuencia: exactitud 0,74 · especificidad 0,55 (marca como sismo la mitad del ruido) → **no sirve para decidir solo** |
| 2026-12-06 | Bloque de ruido marcado como **heredado** | 11.486 registros únicos → 11.432 filas en 514 logs; estado `ruido` sin `fecha_revision` (así se distingue de lo revisado) |
| 2026-12-06 | Pendientes tras la herencia | **2.761**, todos sin evidencia de carpeta |
| 2026-12-06 | Extracción de métricas de **envolvente** | Se inicia sobre los 4.705 etiquetados para validar la idea de P/S antes de usarla |
| 2026-12-06 | Corrección del usuario sobre P/S | La S **no siempre es mayor** que la P (depende de la profundidad); se mide "dos llegadas separadas" sin suponer tamaño |
| 2026-12-06 | Validación de la envolvente | Sola: exactitud 0,77 · especificidad 0,59. **Combinada** con amplitud y RMS normalizado por estación: **exactitud 0,85 · especificidad 0,78** |
| 2026-12-06 | Uso acordado del modelo | Solo para **ordenar** la revisión de los 2.761 pendientes, nunca para decidir |
| 2026-12-06 | Puntaje de los 2.761 pendientes | 2.759 puntuados · **861 con puntaje ≥ 0,5** · 295 con ≥ 0,9 · mediana 0,21 |
| 2026-12-06 | Lote 12 (priorizado) | 400 registros con puntaje ≥ 0,86 → `lote_12_prioridad.csv` |
| 2026-12-06 | Resultado del lote 12 | **306 sismo · 94 ruido** → el modelo acierta **76 %** en la franja alta (en prueba decía 86 %) |
| 2026-12-06 | Totales tras el lote 12 | Pendientes 2.361 · sismo 3.580 · ruido 13.791 |
| 2026-12-06 | Lote 13 (priorizado) | 400 registros con puntaje 0,86 → 0,58 |
| 2026-12-06 | Resultado del lote 13 | **116 sismo · 284 ruido** → el acierto cae a **29 %** por debajo de 0,86 |
| 2026-12-06 | Totales tras el lote 13 | Pendientes 1.961 · sismo 3.696 · ruido 14.075 |
| 2026-12-06 | Lote 14 (priorizado) | 400 registros con puntaje 0,58 → 0,28 |
| 2026-12-06 | Muestra del lote 14 revisada por el analista | **0 sismos en 20 intentos** → la franja < 0,58 tiene menos del 10 % de sismos |
| 2026-12-06 | **Decisión de cierre** | Los 1.961 pendientes **se dejan como pendientes** (no se marcan como ruido) y quedan para revisión del encargado anterior → `pendientes_para_revision.csv` |
| 2026-12-06 | Cruce con el catálogo sísmico (paso previo al informe) | Se indexan los eventos de `DIA` solo para los días con sismos clasificados (`catalogo_eventos.csv`) y se cruzan con tolerancia ±60 s (`sismos_catalogo.csv`) |
| 2026-12-06 | Resultado del cruce | 3.222 sismos con fecha confiable · **1.929 coinciden (±60 s, 59,9 %)** · 1.056 sin coincidencia · 237 días sin catálogo · mediana de diferencia 22 s |
| 2026-12-06 | Reorganización de artefactos | Todo el material generado se movió a `E:\Mi unidad\ACEL\REPORTE` (33 elementos); los 12 scripts se actualizaron a la ruta nueva |
| 2026-12-06 | Análisis de desfases por estación | No hay desfases constantes de reloj: las estaciones con reloj sano (CHAB, CHAC, MABA, MADE, PIJL, UCHU) coinciden en ±60 s con el catálogo en el 75–100 % de sus registros; el resto no muestra patrón, lo que indica **eventos no catalogados**, no error de reloj |
| 2026-12-06 | Separación por fecha | `grupo_fechas_reales.csv` (5.083: 3.222 sismos + 1.861 pendientes) y `grupo_reseteados.csv` (574, apartados sin procesar) |
| 2026-12-06 | Evidencia de almacenamiento | `eventos_almacenamiento.csv` (5.083 eventos con todos sus contenedores) y `eventos_copias.csv` (10.928 copias) · 2.526 eventos en 2+ raíces · 3.019 en 2+ carpetas · 23 en sismo y ruido a la vez · 1.985 solo en contenedores sin clasificar |
| 2026-12-06 | **Relación con el catálogo** (eje principal) | `relacion_catalogo.csv` con los 5.083: **1.984 coinciden (±60 s)**, 229 cerca (≤5 min), 1.146 sin coincidencia, 1.724 sin catálogo del día · 1.917 eventos de catálogo distintos |
| 2026-12-06 | Relación en los pendientes | 55 coinciden con un evento catalogado y 51 quedan "cerca" → 106 pendientes con evidencia de sismo; 1.487 no tienen matriz de catálogo de su día |
| 2026-12-06 | Clasificación por catálogo | Los **106 pendientes con evidencia** se marcaron como sismo, dejando el evento y la diferencia en `match_catalogo` · 106 filas en 70 logs, con respaldo |
| 2026-12-06 | Totales tras la clasificación por catálogo | Sismo **3.802** · pendientes **1.855** · ruido 14.075 · error 3 · duplicado 6 |
| 2026-12-06 | Verificación de estaciones por mes | `serial_mes_estaciones.csv` y `estacion_mes_seriales.csv` · **107 contradicciones** (68 seriales en 2+ estaciones, 39 estaciones con 2+ seriales), concentradas en 2010–2014 y en los seriales 3197, 3200, 812, 3783 |
| 2026-12-06 | Verificación de lo insertado en el catálogo | `insercion_catalogo.csv`: de 2.213 registros con evento, **1.615 tienen su propia estación marcada**, 250 tienen marcada otra estación y 348 no tienen ninguna |
| 2026-12-06 | Cambios en la app Acel-RSA | Tercer botón **Abrir Lista CSV** junto a los otros dos (antes solo estaba en el menú) y panel **5. Clasificación automática** con los criterios originales y las métricas de envolvente |
| 2026-12-08 | **Cierre de sesión** | Transición técnica en [`docs/transiciones/transicion_20261208_1535.md`](../../docs/transiciones/transicion_20261208_1535.md): estado, archivos, pendientes y reglas aprendidas |

> Las siguientes entradas se añaden al final de esta tabla, sin borrar las anteriores.
