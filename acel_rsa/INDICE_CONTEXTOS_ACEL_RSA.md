# Índice de Contextos Técnicos — `acel_rsa`

> Mapa de entrada al módulo `acel_rsa`: qué hace cada script, qué expone, cómo se invoca y dónde está su contexto técnico completo. Documentación de apoyo para agentes IA y para el equipo.

**Proyecto**: `rsa_sismologia` — Red Sísmica de Alerta (Universidad de Cuenca)
**Ámbito**: `C:\Proyectos\rsa_sismologia\acel_rsa` (módulo satélite, aún no integrado en `src/programa_integrado.py`)
**Generado**: 2026-12-05
**Base**: lectura estática del código; no se ejecutó Python en esta sesión.

---

## 1. Qué es `acel_rsa`

Réplica en Python de la suite MATLAB **Acel-RSA** y de las utilidades Kinemetrics (`KW2ASC`, `KW2CNTS`, `KWPHF`, `SSA2ASC`), sin dependencia de VirtualBox ni de `O:\KINEMETRICS`.

Contiene **dos aplicaciones PyQt5** y **un conjunto de librerías** que ambas comparten:

| Aplicación | Entrada | Salida |
|---|---|---|
| **Acel-RSA** | `.EVT` / `.mseed` (archivo, carpeta o lista CSV) | Clasificación sismo/ruido, MiniSEED, CSV/TXT, PEER `.AT2`, PDF |
| **QuickTalk RSA** | Equipo Altus por serial/TCP y archivos `.EVT`/`.PAR`/`.SSA` | Informes Kinemetrics (`.HDR`, `.SUM`, `.TC`, `.V1`), diálogo con el equipo |

**Entorno oficial**: `C:\entornos\sismologia_py39_v2` (Python 3.9 + PyQt5 + ObsPy + NumPy + SciPy + Matplotlib + ReportLab + pyserial).
**Lanzadores**: `lanzar_acel_rsa.bat` y `lanzar_quicktalk_rsa.bat`.

---

## 2. Mapa de dependencias

```mermaid
flowchart TD
    subgraph APPS["Aplicaciones"]
        APP["app_acel_rsa.py<br/>Acel-RSA"]
        QT["quicktalk_rsa.py<br/>QuickTalk RSA"]
    end
    subgraph NUCLEO["Núcleo Kinemetrics"]
        EVT["kinemetrics_evt.py<br/>.EVT / .PAR / .HDR"]
        SSA["kinemetrics_ssa.py<br/>.SSA"]
        COMM["kinemetrics_comm.py<br/>protocolo Altus"]
    end
    subgraph ANALISIS["Análisis y salidas"]
        GEST["gestor_lote_evt.py<br/>lotes, SHA-1, MiniSEED"]
        PROC["procesamiento_acel.py<br/>correcciones y espectros"]
        PDF["reporte_pdf_acel.py<br/>ReportLab"]
        LOTE["lote_evt.py<br/>catálogo Excel"]
    end
    subgraph CLI["Utilidades CLI heredadas"]
        C1["kw2v1 · kwsum · kwtc · kwtrig · kwpard"]
        C2["kwphf · kw2asc · kw2cnts · ssa2asc · ssa2evt"]
    end

    APP --> EVT
    APP --> GEST
    APP --> PROC
    APP --> PDF
    GEST --> EVT
    PDF --> PROC
    PROC --> EVT
    LOTE --> EVT
    QT --> COMM
    QT --> EVT
    QT --> SSA
    QT --> C1
    C1 --> EVT
    C2 --> EVT
    C2 --> SSA
    COMM --> EVT
    SSA --> EVT
```

---

## 3. Tabla maestra de módulos

| Módulo | Contexto | Tipo | Qué hace | Dependencias clave |
|---|---|---|---|---|
| `app_acel_rsa.py` | [`app_acel_rsa_contx.md`](src/app_acel_rsa_contx.md) | App PyQt5 | Ventana única de revisión de lotes, análisis y exportación | PyQt5, Matplotlib, ObsPy |
| `quicktalk_rsa.py` | [`quicktalk_rsa_contx.md`](src/quicktalk_rsa_contx.md) | App PyQt5 | Reemplazo de QuickTalk: equipo Altus + utilidades KW | PyQt5, `kinemetrics_comm` |
| `kinemetrics_evt.py` | [`kinemetrics_evt_contx.md`](src/kinemetrics_evt_contx.md) | Librería | Lector/escritor binario `.EVT`, `.PAR`, `.HDR`/`.SHD` | NumPy |
| `kinemetrics_ssa.py` | [`kinemetrics_ssa_contx.md`](src/kinemetrics_ssa_contx.md) | Librería | Lector `.SSA` y exportación a ASC/EVT/MiniSEED | NumPy, ObsPy (destino) |
| `kinemetrics_comm.py` | [`kinemetrics_comm_contx.md`](src/kinemetrics_comm_contx.md) | Librería | Protocolo Altus Block Mode, XMODEM, transportes | `socket`, `pyserial` (opcional) |
| `gestor_lote_evt.py` | [`gestor_lote_evt_contx.md`](src/gestor_lote_evt_contx.md) | Librería | Escaneo, SHA-1, homologación, log CSV, MiniSEED atómico | ObsPy, NumPy |
| `procesamiento_acel.py` | [`procesamiento_acel_contx.md`](src/procesamiento_acel_contx.md) | Librería | Correcciones ADR-010, Fourier, Newmark-Beta, métricas | NumPy, SciPy |
| `reporte_pdf_acel.py` | [`reporte_pdf_acel_contx.md`](src/reporte_pdf_acel_contx.md) | Librería | PDF de 2 páginas con metadatos y gráficos | ReportLab, Matplotlib |
| `lote_evt.py` | [`lote_evt_contx.md`](src/lote_evt_contx.md) | Librería (huérfana) | Lote contra `CatalogosRSA.xlsx`, renombrado de `.EVT`. Ningún módulo la importa hoy | pandas |
| `kw2v1.py` | [`kw2v1_contx.md`](src/kw2v1_contx.md) | CLI | Vuelca series a formato `.V1` | NumPy |
| `kwsum.py` | [`kwsum_contx.md`](src/kwsum_contx.md) | CLI | Resumen `.SUM` | — |
| `kwtc.py` | [`kwtc_contx.md`](src/kwtc_contx.md) | CLI | Informe de timecode IRIG | — |
| `kwtrig.py` | [`kwtrig_contx.md`](src/kwtrig_contx.md) | CLI | Reproducción del disparo (trigger) | NumPy, SciPy |
| `kwpard.py` | [`kwpard_contx.md`](src/kwpard_contx.md) | CLI | `.PAR` → `.FPR` y JSON | `json` |
| `kwphf.py` | [`kwphf_contx.md`](src/kwphf_contx.md) | CLI | Cabecera `.HDR` | — |
| `kw2asc.py` | [`kw2asc_contx.md`](src/kw2asc_contx.md) | CLI | Series en voltios (`.ASC`) | — |
| `kw2cnts.py` | [`kw2cnts_contx.md`](src/kw2cnts_contx.md) | CLI | Series en cuentas o gales | — |
| `ssa2asc.py` | [`ssa2asc_contx.md`](src/ssa2asc_contx.md) | CLI | `.SSA` → ASC | — |
| `ssa2evt.py` | [`ssa2evt_contx.md`](src/ssa2evt_contx.md) | CLI | `.SSA` → `.EVT` / MiniSEED | ObsPy |
| `__init__.py` | — | Paquete | Solo docstring del paquete | — |

> Los contextos viven **junto al script** (`.agents/rules/50-sesion-documentacion.md` §3). No hay contexto para `__init__.py` por carecer de lógica.

---

## 4. Recetas: «quiero…»

| Quiero… | Dónde |
|---|---|
| Leer un `.EVT` sin Kinemetrics | `kinemetrics_evt.leer_evt(ruta, motor="kw_re")` → `RegistroEVT` |
| Escanear una carpeta de `.EVT` con deduplicación | `gestor_lote_evt.escanear_carpeta_evt(...)` |
| Contrastar un evento contra el catálogo `DIA/` | `gestor_lote_evt.buscar_evento_en_directorio_dia(...)` |
| Escribir MiniSEED atómico | `gestor_lote_evt.escribir_mseed_atomico(stream, destino)` |
| Corregir línea base (método operativo RSA) | `procesamiento_acel.corregir_linea_base_spline_rsa(...)` |
| Calcular espectro de respuesta | `procesamiento_acel.espectro_respuesta_newmark(...)` |
| Obtener PGA/PGV/PGD/Arias/D5-95 | `procesamiento_acel.calcular_metricas_acelerograma(...)` |
| Exportar PEER `.AT2` | `procesamiento_acel.guardar_formato_peer_at2(...)` |
| Generar el PDF completo | `reporte_pdf_acel.generar_pdf_completo(...)` |
| Convertir un `.PAR` | `kinemetrics_evt.leer_par(...)` + `formatear_par_fpr(...)` |
| Exportar `.SSA` a `.EVT` | `kinemetrics_ssa.exportar_ssa_a_evt(...)` |
| Hablar con un Altus por serial | `kinemetrics_comm.TransporteSerial(...)` + `ClienteBlockModeAltus(...)` |
| Ver la cabecera de un `.EVT` desde consola | `python kwphf.py archivo.EVT` |

Cada `.md` documenta la firma literal, parámetros, retorno, excepciones y efectos secundarios de la función citada.

---

## 5. Contratos transversales

- **Gravedad**: `GRAVEDAD_CUENCA_GAL = 978.2158014` y `GRAVEDAD_KW_GAL = 981.0` coexisten (Δ ≈ 0.284 % en PGA). Elegir explícitamente la constante; no mezclar utilidades.
- **MiniSEED**: `reclen=512`, `STEIM1` para enteros, `FLOAT32`/`FLOAT64` para flotantes; escritura atómica con `.tmp` + `os.replace`.
- **Log de clasificación**: `clasificacion_evt.csv` en la raíz de cada carpeta, UTF-8, coma, `\r\n`, estados `Pendiente | Sismo | Ruido | Error | Duplicado`.
- **Contraste `DIA/`**: tolerancia cableada de **±5 min** con la matriz diaria.
- **Estaciones**: homologación a los códigos canónicos de 4 letras mediante `DICCIONARIO_ESTACIONES_EVT` / `DICCIONARIO_ESTACIONES_DIRECTORIO`.
- **Texto Kinemetrics**: `.HDR`/`.SHD`/`.SUM` en `latin-1`; las series numéricas usan `\n` (LF). No son byte a byte idénticas a los `.exe` originales.
- **Unidades**: aceleración en **gal** y **g** (`1 g = 978.2158014 gal` en Cuenca); los `.SSA` exportados a MiniSEED llevan **cuentas crudas de 12 bits**, no unidades físicas.

---

## 6. Riesgos abiertos (consolidados)

Detectados durante la documentación y **no corregidos** (cada `.md` da el detalle y la línea):

1. `gestor_lote_evt.corregir_tiempo_reset_1980()` **no corrige** la fecha: solo marca. Contradice el docstring del módulo; los MiniSEED de relojes reseteados conservan 1980.
2. `kinemetrics_comm.recibir_xmodem()` puede entrar en bucle infinito ante bytes basura (no incrementa errores ni envía `NAK`).
3. `kinemetrics_comm.descargar_archivo()` reporta éxito escribiendo 0 B si el archivo remoto no existe.
4. `kinemetrics_evt.escribir_evt_desde_series()` valida cantidad de canales pero no sus claves: `{20, 21}` corrompe el archivo sin excepción.
5. `kinemetrics_evt` mezcla escalas si los frames tienen distinto tamaño de muestra; `_leer_evt_obspy` confunde segundos con frames.
6. `kw2asc.py`: `generar_hdr=args.header or True` hace inerte la bandera `-H`.
7. `kw2cnts.py`: `parse_known_args` descarta banderas heredadas (`-N`, `-C1`, `-3`) sin error y el default de unidades está invertido respecto a la función de librería.
8. `gestor_lote_evt`: colisión de nombres `.mseed` ante estación + tiempo repetidos (sobrescritura silenciosa).
9. `procesamiento_acel`: la `Sa` es **absoluta** en Python y **relativa** en `response_spectra.m`, así que `sa_max` no es comparable con los reportes MATLAB históricos. `corregir_linea_base_cubica` no reproduce `Correccion.m` y no tiene llamadores.
10. `reporte_pdf_acel`: "vectorial" y "2 páginas" no están garantizados (figuras PNG a 160 dpi, `PageBreak` fijo) y el carácter `ζ` puede no renderizar en Helvetica/WinAnsi.

---

## 7. Estado de verificación

| Comprobación | Estado |
|---|---|
| Cobertura de símbolos (`class`/`def`) de cada `.py` en su `.md` | **100 %** — 19/19 módulos, 0 definiciones sin documentar (verificado por script) |
| Estructura de plantilla (front-matter, 9–10 secciones, Mermaid) | Conforme en los 19 documentos; fences balanceados; `archivo:` correcto |
| Enlaces internos del índice | 19/19 resuelven |
| Inventario de widgets `.ui` | `app_acel_rsa`: 75 `objectName`; `quicktalk_rsa`: 118 (incluye ayuda) |
| Integridad del código | 0 `.py` / 0 `.ui` modificados en la sesión |
| `py_compile` de los módulos | **No ejecutado en esta sesión** |
| Paridad byte a byte con `KW2ASC32.exe` / `KW2CNTS32.exe` / `SSA2ASC.EXE` | **No verificada** (sin vectores de referencia) |
| Comportamiento contra hardware Altus real | **No verificable sin equipo** |
| Validación funcional de la UI | Pendiente del usuario |

---

## 8. Mantenimiento

- Al modificar un módulo, actualizar **su** `_contx.md` en la misma sesión.
- Si cambia una firma, revisar los contextos de los módulos que la consumen (mapa §2).
- No duplicar aquí el detalle de cada API: este índice solo enlaza.
- Si se mueve o renombra un script, actualizar su enlace en §3 y el `_contx.md` afectado.
