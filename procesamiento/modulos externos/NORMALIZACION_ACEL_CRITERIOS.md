# Normalización de nombres, estados e índices — ACEL (`E:\Mi unidad\ACEL`)

> Criterios propuestos para poner orden en la información acelerográfica: cómo se nombra una estación, qué significa cada estado, dónde vive cada índice y cómo se lee rápido sin reescribir los datos de campo.

**Fecha**: 2026-12-05
**Ámbito auditado**: `E:\Mi unidad\ACEL` (solo lectura; **no se ha escrito ni modificado nada**)
**Alcance**: 4.887 directorios, 42.010 archivos `.EVT`, 3.522 archivos `clasificacion_evt.csv`

---

## 0. Veredicto del diagnóstico

**La forma está bien; el fondo está mal.**

Los 3.522 `clasificacion_evt.csv` son **uniformes** (una sola firma de 16 columnas en los 3.522) y **completos** (hay exactamente un log por cada directorio con `.EVT`, y ninguno huérfano). Es decir: no falta formato ni faltan logs de hoja.

Lo que está mal es el **contenido semántico** y la **falta de agregación**:

1. El código de estación del log sale de la cabecera del `.EVT`, y esa cabecera **no es confiable**.
2. La columna `match_catalogo` mezcla tres significados distintos.
3. `Duplicado` se usa como estado de revisión, y tapa la clasificación real del evento.
4. Solo existen logs de hoja: no hay vista de estación, de año ni global.

---

## 1. Lo que medí

| Métrica | Valor |
|---|---|
| Directorios bajo `ACEL` | 4.887 (profundidad 1–8; el nivel 5 concentra 1.818) |
| Archivos `.EVT` | **42.010** |
| Logs `clasificacion_evt.csv` | **3.522** |
| Directorios con `.EVT` sin log | **0** |
| Logs sin `.EVT` en su carpeta | **0** |
| Filas totales en los logs | **42.010** (1 fila por `.EVT`, sin excepción) |
| Firmas de cabecera distintas | **1** (16 columnas, idénticas en todo el árbol) |

### Estados actuales

| `estado_revision` | Filas | % |
|---|---:|---:|
| `Duplicado` | 22.275 | 53,0 % |
| `Pendiente` | 18.088 | 43,1 % |
| `Ruido` | 1.418 | 3,4 % |
| `Sismo` | 226 | 0,5 % |
| `Error` | 3 | 0,0 % |

### Reparto por raíz (los cuatro árboles no son equivalentes)

| Raíz | EVT | Revisado | Situación |
|---|---:|---|---|
| `Reg-Acel` | 34.734 | 0 `Sismo`, 0 `Ruido`, 13.616 `Pendiente`, 21.117 `Duplicado` | Archivo histórico **nunca revisado**; más de la mitad marcada como duplicada |
| `Acel-Reg todos` | 2.679 | 175 `Sismo`, 1.417 `Ruido` | **Aquí está el trabajo real de revisión** |
| `Acel-Reg` | 2.592 | 51 `Sismo`, 1 `Ruido`, 2.327 `Pendiente` | Legado por año (1999–2021) |
| `Acel-Reg-Eventos` | 2.005 | 1.176 `Pendiente`, 829 `Duplicado` | Intermedio |

### Años de inicio (señal de alerta)

| Año | Filas |
|---|---:|
| **1980** | **4.910** (11,7 %) |
| 2011 | 3.433 |
| 2010 | 2.893 |
| 2016 | 2.564 |
| 2007 | 2.085 |

---

## 2. Los cuatro problemas reales

### 2.1 La estación sale de la cabecera, y la cabecera miente

`estacion` toma el código de la cabecera binaria del `.EVT`. Resultado: **29 valores distintos**, de los cuales **12 no existen en `estaciones.csv`** (5.138 filas = 12,2 %).

| Código en log | Filas | ¿En catálogo? |
|---|---:|---|
| `SSA` | 1.491 | ❌ |
| `UC` | 1.204 | ❌ |
| `BEE` | 960 | ❌ |
| `ACC2` | 615 | ❌ |
| `UCLA` | 612 | ❌ |
| `VICT` | 116 | ❌ |
| `ROTA` | 56 | ❌ |
| `UDCU` | 23 | ❌ |
| `UDCC` | 22 | ❌ |
| `SSA2` | 20 | ❌ |
| `OBSI` | 9 | ❌ |
| `2783` | 3 | ❌ |
| *(vacío)* | 7 | — |

**Prueba de que la cabecera no sirve como identidad**: agrupando los 42.010 registros por `serial` aparecen solo **22 equipos**, y **10 de ellos** aparecen con más de un código de estación:

| Serial | Códigos que declara |
|---:|---|
| 3197 | `EEAS`(2914), `UCET`(1592), `UCLA`(612), `DPCI`(474), `VICT`(116), `ROTA`(56) |
| 3783 | `EEAS`(3473), `DPCI`(1879), `UDCU`(23), `UDCC`(22), `2783`(3) |
| 812 | `UC`(1204), `BEE`(960), `MIRA`(552), `FLAD`(545) |
| 793 | `CHAB`(2808), `ACC2`(615), `OCAN`(162), `EEAS`(112) |
| 794 | `CHAC`(4556), `EEAS`(485), `UCHU`(139) |
| 3198 | `EEAS`(3432), `OCAN`(270), `NABN`(15) |
| 3199 | `MIRA`(1386), `EEAS`(646), `PIJL`(93) |
| 3781 | `EEAS`(4688), `DPBA`(922) |
| 6709 | `MADE`(762), `CHAD`(6), `DPBA`(3) |
| 2451 | `SSA`(663), `SSA2`(20) |

Un mismo instrumento no puede ser seis estaciones. **La carpeta sí lo sabe**; la cabecera no.

### 2.2 `match_catalogo` tiene tres significados en una sola columna

Los valores reales de esa columna son de tres tipos incompatibles:

| Valor observado | Qué significa realmente |
|---|---|
| `Estación 'UC' NO está en estaciones.csv` | **error de identidad** |
| `Duplicado de EEE-Base/04162358.EVT` | **resultado de deduplicación** |
| *(vacío)* | no se intentó o no hubo coincidencia |

Con ese diseño no se puede filtrar "sismos que casaron con el catálogo" sin analizar texto libre.

### 2.3 `Duplicado` como estado oculta la clasificación

Un archivo puede ser **duplicado** *y* **sismo**. Al ponerlo en `estado_revision`, el 53 % de los registros pierde su clasificación: hoy es imposible responder "¿cuántos sismos hay en total?" sin mirar la copia canónica, que ni siquiera está declarada como tal.

Además `duplicado_de` guarda una **ruta absoluta** (`E:\Mi unidad\ACEL\...`), que se rompe si el árbol se mueve o se sincroniza a otra unidad.

### 2.4 Solo hay logs de hoja

El log existe donde hay `.EVT`. No hay nada en `ACEL\`, ni por estación, ni por año. Para saber "cuántos sismos tiene CHAB" hay que abrir 3.522 archivos.

---

## 3. Criterios de diseño (los que propongo)

1. **La carpeta manda, la cabecera informa.** La estación se resuelve por la ruta normalizada; el código de cabecera se conserva como *dato de origen*, nunca como identidad.
2. **El equipo se identifica por `serial`.** Un serial ↔ una estación, mantenido en una tabla maestra explícita. Si un serial aparece en dos estaciones, es un **conflicto a resolver**, no un dato válido.
3. **Un campo, un significado.** Nada de columnas multiuso: identidad, catálogo, duplicado y error van en columnas distintas.
4. **El estado es la revisión humana, no la deduplicación.** `Duplicado` deja de ser estado y pasa a ser atributo booleano con su referencia.
5. **Vocabularios cerrados.** Todo estado, tipo o resultado sale de una lista definida y documentada; lo desconocido se marca, no se inventa.
6. **Rutas relativas.** Todo lo que referencie otro archivo se guarda relativo a `ACEL\`.
7. **Los datos de hoja son la fuente; los índices son derivados y desechables.** Se regeneran siempre; nunca se editan a mano.
8. **Idempotencia y trazabilidad.** Reescribir un índice dos veces da el mismo byte; cada fila sabe de qué archivo, con qué `sha1` y con qué versión de esquema.
9. **No se renombra ni se mueve nada sin autorización explícita.** Primero se documenta y se genera el índice; el movimiento es un paso aparte y reversible.
10. **Lectura rápida = un archivo grande y bien tipado**, no mil pequeños. Un índice global de 42.010 filas pesa poco y se abre al instante.

---

## 4. Modelo propuesto

### 4.1 Vocabularios cerrados

**`estado_revision`** (decisión humana):

| Valor | Definición |
|---|---|
| `pendiente` | nadie lo ha escuchado todavía |
| `sismo` | el analista lo confirmó como evento sísmico |
| `ruido` | el analista lo descartó |
| `error` | el archivo no es legible o está corrupto |
| `dudoso` | revisado, sin decisión firme (nuevo; opcional) |

**`match_tipo`** (resultado automático, separado del estado):

| Valor | Definición |
|---|---|
| `catalogo` | coincidió con un evento del catálogo del día (±5 min) |
| `sin_match` | se buscó y no había evento |
| `sin_catalogo` | no había matriz del día disponible |
| `no_evaluado` | no se intentó |

**`identidad_estado`**:

| Valor | Definición |
|---|---|
| `confirmada` | carpeta, serial y catálogo coinciden |
| `resuelta_por_carpeta` | la cabecera discrepaba; manda la carpeta |
| `conflicto_serial` | el serial figura en dos estaciones |
| `desconocida` | no se pudo resolver (cuarentena) |

**`es_duplicado`**: `si` / `no`, con `duplicado_de` en ruta **relativa**.

### 4.2 Esquema v2 del registro (columnas)

```text
esquema_version, archivo, ruta_relativa, estacion_codigo, estacion_origen,
nombre_estacion, serial, identidad_estado, estado_revision, fecha_revision,
revisor, fecha_inicio, inicio_corregido, reset_1980, match_tipo, match_ref,
es_duplicado, duplicado_de, sha1, tamano_bytes, mseed_exportado,
encoding_mseed, unidad, factor_calibracion, error
```

Diferencias clave frente al actual:

| Hoy | Propuesto | Motivo |
|---|---|---|
| `estacion` (cabecera) | `estacion_codigo` + `estacion_origen` + `identidad_estado` | Separar verdad de origen |
| `match_catalogo` (texto libre) | `match_tipo` + `match_ref` | Poder filtrar y contar |
| `estado_revision = Duplicado` | `es_duplicado` + `duplicado_de` | No perder la clasificación |
| `aviso_reset_1980` | `reset_1980` + `inicio_corregido` | ¿Se corrigió o solo se detectó? |
| — | `unidad` + `factor_calibracion` | Cerrar el contrato de unidades (§12 de la comparativa) |
| — | `esquema_version` | Migraciones sin adivinar |

### 4.3 Tabla maestra estación ↔ serial ↔ carpeta

Es el eslabón que hoy no existe en ningún archivo (ni en `estaciones.csv`, que no tiene columna de serial). Propuesta: `ACEL\00_INDICES\maestro_estaciones.csv`

```text
codigo, nombre, serial, carpeta_canonica, carpetas_alias, sensor, bits,
factor_mul, unidad_mseed, activa, notas
```

Se construye **una vez, con revisión humana de los 22 seriales**, y desde entonces es la única fuente de verdad de identidad.

---

## 5. Árbol e índices propuestos

```text
E:\Mi unidad\ACEL\
├── 00_INDICES\                      ← todo derivado, regenerable
│   ├── maestro_estaciones.csv       (revisado a mano, versionado)
│   ├── indice_global.csv            (42.010 filas, una por EVT)
│   ├── resumen_estado.csv           (conteos por estado/estación/año)
│   ├── resumen_estaciones.csv       (una fila por estación)
│   └── por_anio\AAAA.csv
├── Acel-Reg todos\ …                ← datos (no se tocan)
├── Reg-Acel\ …
└── …
```

| Nivel | Archivo | Quién lo escribe | Se puede editar a mano |
|---|---|---|---|
| Hoja (evento) | `clasificacion_evt.csv` | la app (fuente) | ❌ solo la app |
| Estación | `00_INDICES\por_estacion\<COD>.csv` | regenerado | ❌ |
| Año | `00_INDICES\por_anio\AAAA.csv` | regenerado | ❌ |
| Global | `00_INDICES\indice_global.csv` | regenerado | ❌ |

**Regla de oro**: si un índice y un log de hoja discrepan, gana el log de hoja; el índice se regenera.

---

## 6. Formato de lectura rápida

| Regla | Valor |
|---|---|
| Codificación | UTF-8 **sin BOM** |
| Separador | `,` (coma) — el `;` actual obliga a configurar Excel |
| Fin de línea | `\n` |
| Fechas | ISO 8601 `AAAA-MM-DD hh:mm:ss` (sin zona) + columna `tz` si algún día hay varias |
| Nulos | celda vacía (nunca `-`, `NA`, `NULL`) |
| Booleanos | `si`/`no` |
| Orden de filas | por `ruta_relativa`, estable |
| Tamaño | global ≈ 8–12 MB: abre en Excel y en pandas en segundos |

Opcional para consultas: `ACEL\00_INDICES\acel_indice.sqlite`, generado desde el CSV (solo lectura, descartable).

---

## 7. Casos raros y su tratamiento

| Caso | Tratamiento propuesto |
|---|---|
| `SSA`, `SSA2`, `UC`, `BEE`, `ACC2`, `UCLA`, `VICT`, `ROTA`, `UDCU`, `UDCC`, `OBSI`, `2783`, vacío | `estacion_codigo = DESCONOCIDA`, `identidad_estado = desconocida`, `estacion_origen` conserva el texto crudo. Se resuelven al construir el maestro; nunca se inventa un código |
| Serial en dos estaciones | `identidad_estado = conflicto_serial`; se resuelve con la carpeta y se anota en `notas` del maestro |
| Año 1980 (4.910 filas) | `reset_1980 = si`; `inicio_corregido` con la fecha de carpeta/`mtime`; no se borra la original |
| Duplicados (22.275) | `es_duplicado = si`, `duplicado_de` relativo; se elige **copia canónica** por regla explícita (raíz prioritaria) y se documenta |
| `Error` (3) | se conserva; el índice los lista aparte para reintento |
| Carpetas con nombre de estación ambiguo (`ChaBase`, `ChanNBas`, `EEEBase`…) | tabla `carpetas_alias` en el maestro |

---

## 8. Plan de migración (sin tocar datos al principio)

| Fase | Acción | Escribe en `E:` |
|---|---|---|
| **A** | Construir `maestro_estaciones.csv` a partir de carpetas + seriales + catálogo; revisión humana de los 22 seriales | Solo `00_INDICES\` (nuevo) |
| **B** | Generar `indice_global.csv`, `resumen_estado.csv` y particiones, sin modificar los logs de hoja | Solo `00_INDICES\` |
| **C** | Reescribir los 3.522 logs de hoja al esquema v2, **con respaldo** y dry-run previo | Sí, requiere autorización |
| **D** | Regenerar índices y comparar conteos con el estado previo (debe coincidir fila a fila) | Solo `00_INDICES\` |
| **E** | Dejar el generador como script del repo (`acel_rsa/` o `procesamiento/`) e integrarlo al menú de la app | Repo, no `E:` |

La fase **C** es la única delicada: 3.522 archivos, 42.010 filas. Se haría con `.bak` por archivo y verificación de que el número de filas y los `sha1` no cambian.

---

## 9. Decisiones que necesito de ti

1. **¿Autorizas escritura en `E:\Mi unidad\ACEL`?** Propongo empezar por la fase A+B, que solo crea `00_INDICES\` y no toca ningún log.
2. **¿La verdad de la estación es la carpeta o el serial?** Mi recomendación: carpeta para identificar, serial para detectar conflictos.
3. **¿Redefinimos `Duplicado` como atributo separado?** Implica migrar los 3.522 logs (fase C).
4. **¿Índices dentro de `ACEL\` o en el repo?** Recomiendo dentro de `ACEL\00_INDICES\` (viajan con los datos) y el *script* en el repo.
5. **¿Separador `,` o `;`?** El actual es `,`; si trabajas en Excel con configuración regional española, `;` puede ser más cómodo, pero rompe el formato v1.

---

## 10. Verificación realizada

| Comprobación | Estado |
|---|---|
| Lectura de la estructura completa de `E:\Mi unidad\ACEL` | ✅ 4.887 directorios |
| Inventario de los 3.522 logs y su firma de cabecera | ✅ una sola firma, 16 columnas |
| Correspondencia log ↔ carpeta con `.EVT` | ✅ 1:1, sin huérfanos |
| Agregación de las 42.010 filas | ✅ estados, columnas pobladas, estaciones, años |
| Cruce serial ↔ código de estación | ✅ 22 seriales, 10 ambiguos |
| Cruce de códigos contra `estaciones.csv` | ✅ 12 códigos inexistentes (5.138 filas) |
| Modificación de cualquier archivo en `E:` | ❌ **ninguna** |

---

## 11. Estado de implementación (2026-12-05)

Con autorización del usuario se ejecutó la **fase A+B** sobre `E:\Mi unidad\ACEL`:

| Artefacto | Estado |
|---|---|
| `00_INDICES\indice_evt.csv` | ✅ **42.010 filas**, una por `.EVT`, esquema v2 |
| `00_INDICES\maestro_seriales.csv` | ✅ 92 intervalos (22 seriales), 18 marcados para revisión |
| `00_INDICES\resumen_estado.csv` / `resumen_estaciones.csv` / `resumen_anios.csv` | ✅ |
| `00_INDICES\por_estacion\` / `por_anio\` | ✅ 27 y 38 particiones |
| `00_INDICES\README.md` | ✅ esquema y reglas documentados |
| Generador | ✅ `acel_rsa/src/indice_acel.py` (comandos `evidencia`, `indice`, `resumen`, `todo`) |
| Logs de hoja (`clasificacion_evt.csv`) | ⛔ **intactos**: la migración al esquema v2 (fase C) queda pendiente de decisión |

### Resultado de la resolución de identidad

| `identidad_estado` | Filas | % |
|---|---:|---:|
| `confirmada` | 35.774 | 85,2 % |
| `resuelta_por_carpeta` | 4.705 | 11,2 % |
| `resuelta_por_serial` | 677 | 1,6 % |
| `desconocida` | 448 | 1,1 % |
| `resuelta_por_cabecera` | 269 | 0,6 % |
| `conflicto_serial` | 137 | 0,3 % |

**1.537 registros (3,7 %)** quedan con `revisar = si` para criterio humano.

### Hallazgo que obligó a cambiar la heurística

`EEAS` aparecía como código de cabecera en **9 seriales y 14 carpetas**: es un valor por defecto grabado en los equipos, no una asignación. El generador lo detecta automáticamente (código usado por ≥3 seriales) y lo **descarta como evidencia**; queda solo en `estacion_cabecera` y en `notas` como `cabecera_generica=EEAS`.

### Lo que sigue sin hacerse

1. Validar a mano los **18 intervalos** dudosos del maestro (`requiere_revision = si`).
2. Revisar los **1.537** registros marcados.
3. Decidir si se migran los 3.522 logs de hoja al esquema v2 (fase C) o si el índice basta.
4. Construir la tabla maestra con `carpetas_alias` (hoy el diccionario de homologación vive en el código).
