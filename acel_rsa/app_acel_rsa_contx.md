---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/app_acel_rsa.py
temas: [acelerogramas, kinemetrics_evt, ingenieria_inversa, revision_lotes, sha1, mseed_atomico, boore_bommer, spline_rsa, newmark_beta, pyqt5]
generado: 2026-11-28
---

# `acel_rsa/src/app_acel_rsa.py` — Contexto Técnico para Agentes IA

> Aplicación PyQt5 de ventana única (estilo `Insercion de estaciones EVT.py`) para revisión visual de lotes `.EVT`/`.mseed` (sismo vs ruido), contraste con catálogos `DIA/`, análisis acelerográfico conforme a `ADR-010` y exportación a formatos estándar de ingeniería (MiniSEED atómico `reclen=512`, CSV/TXT, PEER `.AT2` y PDF completo).

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\app_acel_rsa.py`  
**UI**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\ui\app_acel_rsa.ui` (`uic.loadUi`)  
**Entorno**: `C:\entornos\sismologia_py39_v2` (Python 3.9, PyQt5, ObsPy, NumPy, SciPy, Matplotlib, ReportLab)  
**Lanzador Escritorio**: `Desktop\RSA_Programacion\1_Sismologia\Acel-RSA Python.lnk` (`iconos\acel_rsa.ico`)

---

## 1. Arquitectura Modular

```mermaid
flowchart TD
    A[Origen: Archivo / Carpeta SHA-1 / Lista CSV] --> B[gestor_lote_evt.py]
    B --> C["kinemetrics_evt.py (motor kw_re por RE de KW2ASC32.exe o obspy)"]
    C --> D[Homologación 18 estaciones + Reset 1980 + Contraste DIA/]
    D --> E[VentanaAcelRSA: Visor embebido + Sismo/Ruido A/D]
    E --> F[procesamiento_acel.py: Spline RSA 2.5s / Boore & Bommer + Newmark-Beta]
    F --> G[Salidas: MiniSEED reclen=512 / CSV / PEER .AT2 / PDF ReportLab]
```

---

## 2. Módulos y Contratos

* **`kinemetrics_evt.py`**: lector binario puro Python basado en desensamblado x86 de `KW2ASC32.exe` (`0x410381–0x412304`) y `KW2CNTS32.exe`. Soporta 12 canales (`2040 B`) y 18 canales (`2736 B`), frames `!= 0.1 s` por `frameSize - 32`, recuperación ante EOF prematuro, archivos `Header Only` y validación `Fullscale in [2.5, 40.0]`. Acepta `motor='kw_re' | 'obspy'`.
* **`gestor_lote_evt.py`**: deduplicación SHA-1, homologación canónica RSA (18 estaciones), corrección reset 1980, contraste con matrices diarias `DIA/`, conversión a `Stream` y escritura atómica MiniSEED (`reclen=512`, `STEIM1`/`FLOAT32`/`FLOAT64`).
* **`procesamiento_acel.py`**: corrección `Spline RSA (2.5 s)` (`ADR-010`), `Boore & Bommer (2005)`, Fourier, Newmark-Beta vectorizado, métricas (PGA, PGV, PGD, Arias, $D_{5-95}$) y exportadores `.csv`/`.txt`/`.AT2`.
* **`reporte_pdf_acel.py`**: genera Reporte PDF completo de 2 páginas declarando el método de corrección aplicado.

---

## 3. Decisiones de Diseño Clave

1. **Interfaz de ventana única sin pestañas principales**: adopta el flujo lineal de `Insercion de estaciones EVT.py` pero incrustando el visor Matplotlib en el panel derecho (sin ventanas flotantes `plt.show()` ni diálogos bloqueantes por archivo).
2. **Eliminación de VirtualBox y Excel**: lectura `.EVT` nativa sin `O:\KINEMETRICS` y todas las salidas en formatos estándar de texto plano (`.csv`/`.txt`/`.AT2`), MiniSEED y PDF.
3. **Alineación con `ADR-010`**: método por defecto `Spline RSA (2.5 s)` sin filtros, más opción `Boore & Bommer` para reportes especiales de períodos largos.

---

## 4. Checklist de Verificación

- [x] `py_compile` limpio en todos los módulos de `acel_rsa/src/`.
- [x] `kinemetrics_evt.py` validado con diferencia `0.000e+00` contra `KW2ASC32.exe` (completo y truncado `TRUNC.EVT`).
- [x] Exportación MiniSEED atómica (`reclen=512`, `STEIM1`) legible por `obspy.read`.
- [x] Exportaciones `series.csv`, `espectro.csv`, `.AT2`, `resumen_lote_evt.csv` y `Reporte PDF` verificadas.
