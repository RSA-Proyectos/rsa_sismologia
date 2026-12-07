---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/app_acel_rsa.py
temas: [acelerogramas, revision_lotes_evt, sha1, kinemetrics_evt, mseed_atomico, spline_rsa, boore_bommer, newmark_beta, peer_at2, pdf_reportlab, pyqt5, uic_loadui, matplotlib_qt]
generado: 2026-12-05
---
# `app_acel_rsa.py` — Contexto Técnico

> Ventana única PyQt5 para depurar lotes `.EVT` (Sismo vs Ruido) con contraste contra catálogos `DIA/`, análisis acelerográfico ADR-010 y exportación a MiniSEED atómico, CSV/TXT, PEER `.AT2` y PDF.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\app_acel_rsa.py`
**UI**: `acel_rsa/src/ui/app_acel_rsa.ui` (cargada con `uic.loadUi`)
**LOC**: 984 | **Entorno**: Python 3.9 + PyQt5 (`C:\entornos\sismologia_py39_v2`)
**Lanzador**: `acel_rsa\lanzar_acel_rsa.bat`
**Proceso**: `"...\sismologia_py39_v2\Scripts\python.exe" "...\acel_rsa\src\app_acel_rsa.py"`; `main()` devuelve `app.exec_()` y `sys.exit(main())` propaga el código de salida. El `.bat` verifica la existencia del intérprete y hace `pause` si `errorlevel` ≥ 1. No acepta argumentos de línea de comandos.

---

## 1. Propósito y alcance

Aplicación de **ventana única** (estilo `Insercion de estaciones EVT.py`) que integra en un solo flujo:

1. **Origen**: archivo individual (`.EVT`, `.mseed`, texto ASCII), carpeta completa con deduplicación SHA-1, o lista CSV de respaldo.
2. **Depuración visual**: visor Matplotlib embebido (sin `plt.show()` ni diálogos por archivo) y clasificación `Sismo` (`A`) / `Ruido` (`D`) persistida al instante en `clasificacion_evt.csv` de cada carpeta.
3. **Análisis**: corrección de línea base `Estándar RSA` (spline orden 5, ventana 2.5 s, sin filtros — ADR-010), `Boore & Bommer (2005)` para períodos largos, o señal cruda; métricas PGA/PGV/PGD/Arias/D5-95; Fourier; espectro de respuesta Newmark-Beta.
4. **Salidas**: MiniSEED atómico (`reclen=512`), series y espectro `.csv`/`.txt`, PEER NGA `.AT2`, reporte PDF de 2 páginas y resumen de lote CSV.
5. **Herramientas secundarias** en el menú: visor de cabecera `.HDR`, exportadores Kinemetrics `KW2ASC` (voltios) y `KW2CNTS -G` (gales), manual de uso (`F1`) y *Acerca de*.

Fuera de alcance: comunicación con instrumentos, edición de `.PAR` (eso es `quicktalk_rsa.py`) y escritura de `.EVT`.

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    A["Origen: archivo .EVT/.mseed/ASCII, carpeta SHA-1 o lista CSV"] --> B{"Modo de apertura"}
    B -->|"Carpeta"| C["gestor_lote_evt.escanear_carpeta_evt()"]
    B -->|"Lista CSV"| D["gestor_lote_evt.cargar_lista_csv_evt()"]
    B -->|"Archivo"| E["cargar_archivo_unico() -> 1 ItemLoteEVT"]
    C --> F["items: ItemLoteEVT + clasificacion_evt.csv"]
    D --> F
    E --> F
    F --> G["_cargar_items_en_tabla(): QTreeWidget de 4 columnas"]
    G --> H["_abrir_evento_en_indice(idx)"]
    H --> I["kinemetrics_evt.leer_evt | obspy.read MSEED | leer_ascii_acelerograma"]
    I --> J["_recalcular_y_dibujar(): Spline RSA 2.5 s | Boore & Bommer | cruda"]
    J --> K["calcular_metricas_acelerograma + espectro_fourier + espectro_respuesta_newmark"]
    K --> L["FigureCanvasQTAgg: vista Trazas | Series | Espectros"]
    G --> M["_clasificar_y_avanzar('Sismo'|'Ruido')"]
    M --> N["guardar_item_en_log_carpeta() -> clasificacion_evt.csv"]
    L --> O["Exportaciones"]
    O --> P["MiniSEED reclen=512"]
    O --> Q["Series / Espectro CSV-TXT"]
    O --> R["PEER NGA .AT2"]
    O --> S["Reporte PDF ReportLab (2 pag.)"]
```

Ciclo de vida de la ventana:

1. `__init__` → `uic.loadUi` → estado vacío → `_configurar_visor_matplotlib` → `_configurar_tabla_eventos` → `_conectar_senales` → `_actualizar_controles_correccion` → `_actualizar_modo_lote(False)` → `_precargar_directorio_dia` → mensaje en `barra_estado`.
2. Todo el trabajo pesado (escaneo, lectura `.EVT`, recálculo espectral, exportación) ocurre **en el hilo de la GUI**; no existe `QThread` ni `threading` en el módulo (`grep QThread|threading` → sin coincidencias).
3. La única cesión de control al bucle de eventos es explícita: `QApplication.processEvents()` en el escaneo de carpeta (línea 261 y dentro del callback) y en la exportación MiniSEED (línea 800).

---

## 3. Dependencias

**Biblioteca estándar**: `datetime`, `gc`, `pathlib.Path`, `sys`, `typing` (`Dict`, `List`, `Optional`).

**Terceros**: `numpy` (como `np`), `obspy` (`Stream`, `read as obspy_read`), `PyQt5` (`uic`, `Qt`, `QColor`, `QFont`, `QIcon`, `QApplication`, `QDialog`, `QFileDialog`, `QHeaderView`, `QMainWindow`, `QMessageBox`, `QPlainTextEdit`, `QProgressDialog`, `QPushButton`, `QTextBrowser`, `QTreeWidgetItem`, `QVBoxLayout`), `matplotlib.backends.backend_qt5agg` (`FigureCanvasQTAgg`, `NavigationToolbar2QT`), `matplotlib.figure.Figure`.

**Módulos locales** (insertando `DIR_SRC` en `sys.path`):

| Módulo | Símbolos importados | Rol |
| :--- | :--- | :--- |
| `kinemetrics_evt` | `GRAVEDAD_CUENCA_GAL` = `978.2158014`, `RegistroEVT`, `exportar_kw2asc`, `exportar_kw2cnts`, `generar_texto_hdr`, `leer_evt` | Lector `.EVT` por ingeniería inversa (`motor='kw_re'`) u ObsPy; exportadores clásicos |
| `gestor_lote_evt` | `ItemLoteEVT`, `NOMBRE_LOG_CARPETA` = `"clasificacion_evt.csv"`, `buscar_evento_en_directorio_dia`, `cargar_lista_csv_evt`, `cargar_log_carpeta`, `corregir_tiempo_reset_1980`, `escanear_carpeta_evt`, `escribir_mseed_atomico`, `exportar_resumen_lote_csv`, `guardar_item_en_log_carpeta`, `normalizar_codigo_estacion_evt`, `registro_evt_a_stream`, `sugerir_estacion_desde_ruta` | Lote, SHA-1, homologación, log CSV, MiniSEED atómico |
| `procesamiento_acel` | `MetricasAcelerograma`, `ResultadoEspectroFourier`, `ResultadoEspectroRespuesta`, `calcular_metricas_acelerograma`, `corregir_linea_base_boore`, `corregir_linea_base_spline_rsa`, `espectro_fourier`, `espectro_respuesta_newmark`, `guardar_ascii_acelerograma`, `guardar_espectro_texto`, `guardar_formato_peer_at2`, `integracion_numerica`, `leer_ascii_acelerograma` | Correcciones, espectros, métricas y exportadores |
| `reporte_pdf_acel` | `generar_pdf_completo` | PDF ReportLab de 2 páginas |

**Constantes de módulo**

| Nombre | Valor real | Uso |
| :--- | :--- | :--- |
| `DIR_SRC` | `Path(__file__).resolve().parent` (→ `...\acel_rsa\src`) | Base de rutas y de `sys.path` |
| `RUTA_UI` | `DIR_SRC / "ui" / "app_acel_rsa.ui"` | Cargada por `uic.loadUi` |
| *(local en `__init__`)* `ruta_icono` | `DIR_SRC.parent.parent / "iconos" / "acel_rsa.ico"` → `C:\Proyectos\rsa_sismologia\iconos\acel_rsa.ico` | Icono de ventana (solo si existe) |
| *(local en `_precargar_directorio_dia`)* | `Path(r"G:\Mi unidad\DIA")` | Precarga del catálogo DIA |

**Estilos y colores literales embebidos** (no hay hoja QSS externa):

| Elemento | Valor |
| :--- | :--- |
| `lbl_banner_evento` | `background-color: #EEF3F8; border: 1px solid #C5D0DB; border-radius: 4px; padding: 6px; font-family: Consolas; font-size: 9pt;` |
| `btn_marcar_sismo` | `background-color: #1E7E34; color: white; font-weight: bold; padding: 5px;` |
| `btn_marcar_ruido` | `background-color: #6C757D; color: white; font-weight: bold; padding: 5px;` |
| Fila `Sismo` / `Ruido` / `Error` / resto | `#D4EDDA` / `#E9ECEF` / `#F8D7DA` / `#FFFFFF` (fondo de las 4 columnas) |
| Traza de aceleración / velocidad / desplazamiento | `#0B4F6C` / `#1B7F5C` / `#A83232` |
| Curva `Spa` (espectros) | `#D9534F` (línea discontinua) |

---

## 4. Contratos de datos

### 4.1 Estado interno de la ventana

| Atributo | Tipo | Significado |
| :--- | :--- | :--- |
| `items_lote` | `List[ItemLoteEVT]` | Cola activa (lote o un único elemento en modo individual) |
| `carpeta_raiz_lote` | `Optional[Path]` | Raíz de la carpeta escaneada; `None` si el origen fue un CSV o un archivo |
| `nodos_archivo_por_idx` | `Dict[int, QTreeWidgetItem]` | Nodo de árbol por índice de `items_lote` |
| `nodos_carpeta_por_ruta` | `Dict[Path, QTreeWidgetItem]` | Nodo de carpeta por ruta absoluta |
| `indice_actual` | `int` | Índice del evento activo (`-1` = ninguno) |
| `registro_evt` | `Optional[RegistroEVT]` | Registro `.EVT` en memoria del evento activo |
| `stream_mseed` | `Optional[Stream]` | `Stream` ObsPy cuando el origen es `.mseed` |
| `ruta_actual` | `Optional[Path]` | Archivo del evento activo |
| `tiempo_actual` | `np.ndarray` (`float64`) | Vector de tiempo en segundos (arranca en `np.array([], dtype=np.float64)`) |
| `acel_cruda` | `np.ndarray` (`float64`) | Aceleración en la unidad seleccionada, sin corrección |
| `acel_proc`, `vel_proc`, `desp_proc` | `np.ndarray` (`float64`) | Series corregidas (unidad de la UI, `unidad·s`, `unidad·s²`) |
| `fs_actual` | `float` | Frecuencia de muestreo en Hz (default `100.0`) |
| `metricas_actuales` | `Optional[MetricasAcelerograma]` | PGA/PGV/PGD/Arias/D5-95 + etiquetas de unidad |
| `fourier_actual` | `Optional[ResultadoEspectroFourier]` | `frecuencias_hz`, `amplitud_p1`, `densidad_energia`, `frecuencia_predominante_hz`, `amplitud_maxima` |
| `espectro_resp_actual` | `Optional[ResultadoEspectroRespuesta]` | `periodos_s`, `sa`, `spa`, `sv`, `spv`, `sd`, `amortiguamiento`, `sa_max`, `periodo_sa_max_s` |
| `figura`, `canvas`, `toolbar` | `Figure`, `FigureCanvasQTAgg`, `NavigationToolbar2QT` | Visor embebido en `layout_lienzo` |

### 4.2 Archivos que lee

| Entrada | Cómo | Notas |
| :--- | :--- | :--- |
| `.EVT` / `.evt` | `leer_evt(ruta, motor=...)` (`kw_re` \| `obspy`) | 12 y 18 canales, frames variables, EOF prematuro |
| `.mseed` | `obspy_read(str(ruta), format="MSEED")` | Solo en modo archivo individual (`escaneo` de lote busca únicamente `.evt`) |
| ASCII (`.001`, `.002`, `.003`, `.1g1`, `.2g2`, `.3g3`, `.txt`, `.csv`) | `leer_ascii_acelerograma(ruta, fs_por_defecto=100.0)` | `fs` inferida por la mediana de `Δt` si hay 2+ columnas |
| `clasificacion_evt.csv` | `cargar_log_carpeta(ruta.parent)` | Reanuda `estado_revision` y `fecha_revision` previas |
| Catálogo `DIA/` | `buscar_evento_en_directorio_dia(dt, dir_dia)` | ±5 min contra la matriz diaria |
| Lista CSV | `cargar_lista_csv_evt(ruta, motor=..., directorio_dia=...)` | Inventario de respaldo |
| `MANUAL_DE_USO_ACEL_RSA.md` | `Path.read_text(encoding="utf-8", errors="replace")` | Visor de ayuda (`F1`) |
| `ui/app_acel_rsa.ui`, `iconos\acel_rsa.ico` | `uic.loadUi` / `QIcon` | Recursos de interfaz |

### 4.3 Archivos que escribe

| Salida | Nombre por defecto | Contenido |
| :--- | :--- | :--- |
| MiniSEED | `{EST}_{AAAAMMDD}_{HHMMSS}.mseed` | Atómico `reclen=512`; cuentas `int32` (`STEIM1`) desde `registro_evt_a_stream(..., en_unidades_fisicas_ms2=False)` |
| Resumen de lote | `resumen_lote_{carpeta}.csv` o `resumen_lote_evt.csv` | 11 columnas: `estado_revision, estacion, serial, fecha_inicio, match_catalogo, aviso_reset_1980, archivo_evt, mseed_exportado, encoding_mseed, sha1, error` |
| Series | `{base}_series.csv` / `.txt` | `Tiempo_s, Aceleracion, Velocidad, Desplazamiento` + metadatos en comentarios `#` |
| Espectro | `{base}_espectro.csv` / `.txt` | `Periodo_s, Sa, Spa, Sv, Spv, Sd` |
| PEER | `{base}.AT2` | 4 líneas de cabecera + 5 columnas en notación científica, en `g` |
| PDF | `{base}_rep.pdf` | 2 páginas (metadatos, corrección, métricas, historias, Fourier, espectros) |
| Log de depuración | `clasificacion_evt.csv` (por carpeta) | Escrito por `guardar_item_en_log_carpeta` en cada clasificación y en cada MiniSEED exportado |
| Kinemetrics | `{stem}.###`, `{stem}.HDR`, `{stem}.SHD` / gales | Solo desde el menú **Herramientas** |

`{base}` = `_nombre_base_estandar()` → `<ESTACION>_AAAAMMDD_hhmmss` (o solo `AAAAMMDD_hhmmss` si no hay estación).

### 4.4 Unidades y parámetros de la UI

- `cmb_unidad`: `gal`, `g`, `m/s2`, `V`, `cuentas` (el texto se pasa tal cual a `InfoCanalEVT.obtener_en_unidades`).
- `GRAVEDAD_CUENCA_GAL = 978.2158014` para `V → gal` y para pasar a `g` en PEER.
- `spin_amortiguamiento` (ζ %): `0.5–40.0`, default `5.0` → se envía como `amortiguamiento = valor/100`.
- `spin_pre_evento`: `0.5–30.0` s, default `5.0` (solo visible en modo Boore).
- `spin_fcorte_boore`: `0.01–5.0` Hz, paso `0.02`, default `0.08` (solo visible en modo Boore).
- Rejilla espectral fija en código: `t_min=0.05`, `t_max=3.0`, `dt_periodo=0.05`, `orden=4` para Boore.
- Ventana spline fija: `ventana_spline_s=2.5` (ADR-010).

---

## 5. API — Clase principal

### 5.1 `class VentanaAcelRSA(QMainWindow)`

Hereda de `QMainWindow`; el nombre de clase debe coincidir con el `<class>` del `.ui` (`VentanaAcelRSA`).

#### `def __init__(self) -> None`

1. `super().__init__()` y `uic.loadUi(str(RUTA_UI), self)` (inyecta todos los widgets como atributos).
2. Aplica `QIcon` si `C:\Proyectos\rsa_sismologia\iconos\acel_rsa.ico` existe.
3. Inicializa el estado de §4.1 y tres estructuras de matplotlib vacías.
4. Secuencia de arranque: `_configurar_visor_matplotlib()` → `_configurar_tabla_eventos()` → `_conectar_senales()` → `_actualizar_controles_correccion()` → `_actualizar_modo_lote(False)` → `_precargar_directorio_dia()`.
5. `barra_estado.showMessage("Listo. Elija 'Abrir Carpeta (Lote)...' ...")`.

No escribe en disco. No bloquea (salvo el `is_dir()` de red de la precarga).

#### `def _configurar_visor_matplotlib(self) -> None`

- Crea `Figure(figsize=(8.5, 6.2), dpi=100)`, `FigureCanvasQTAgg` y `NavigationToolbar2QT(self.canvas, self)`.
- `layout_lienzo.addWidget(self.toolbar)` y luego `addWidget(self.canvas)` (atributo de layout, no widget: **no renombrar**).
- Fija los `setStyleSheet` del banner y de los botones A/D (valores en §3).

#### `def _configurar_tabla_eventos(self) -> None`

Ajusta el `header()` de `arbol_eventos`: columna 0 `QHeaderView.Stretch`, columnas 1–3 `ResizeToContents` (Estado, Est., Catálogo).

#### `def _precargar_directorio_dia(self) -> None`

Si `Path(r"G:\Mi unidad\DIA").is_dir()`, escribe esa ruta en `txt_dir_dia`. Es la única dependencia de unidad de red: si `G:` no responde, puede demorar el arranque.

#### `def _conectar_senales(self) -> None`

Registra **32 conexiones** (todas las señales del módulo):

| Señal | Slot | Efecto |
| :--- | :--- | :--- |
| `btn_abrir_carpeta.clicked` | `abrir_carpeta_dialogo` | Escaneo de lote |
| `btn_abrir_archivo.clicked` | `abrir_archivo_dialogo` | Archivo individual |
| `accion_abrir_carpeta.triggered` | `abrir_carpeta_dialogo` | Ídem (menú Archivo) |
| `accion_abrir_archivo.triggered` | `abrir_archivo_dialogo` | Ídem |
| `accion_abrir_lista.triggered` | `abrir_lista_csv_dialogo` | Lote desde CSV |
| `accion_salir.triggered` | `self.close` | Cierra la ventana |
| `btn_dir_dia.clicked` | `_seleccionar_dir_dia` | Examina carpeta DIA |
| `arbol_eventos.currentItemChanged` | `_al_seleccionar_nodo_arbol` | Abre el evento del nodo |
| `cmb_filtro_estado.currentIndexChanged` | `_aplicar_filtro_tabla` | Filtra `Pendiente`/`Sismo`/`Ruido` |
| `btn_marcar_sismo.clicked` | `lambda: _clasificar_y_avanzar("Sismo")` | Clasifica y avanza |
| `btn_marcar_ruido.clicked` | `lambda: _clasificar_y_avanzar("Ruido")` | Clasifica y avanza |
| `cmb_motor_evt.currentIndexChanged` | `_recargar_evento_actual` | Relée el `.EVT` con el otro motor |
| `cmb_unidad.currentIndexChanged` | `_reprocesar_canal_actual` | Reextrae el canal en la nueva unidad |
| `cmb_canal.currentIndexChanged` | `_reprocesar_canal_actual` | Cambia de componente |
| `cmb_linea_base.currentIndexChanged` | `_al_cambiar_metodo_correccion` | Muestra/oculta Boore y recalcula |
| `spin_amortiguamiento.valueChanged` | `_recalcular_y_dibujar` | Nuevo ζ |
| `spin_pre_evento.valueChanged` | `_recalcular_y_dibujar` | Nuevo pre-evento Boore |
| `spin_fcorte_boore.valueChanged` | `_recalcular_y_dibujar` | Nuevo `fc` Boore |
| `rb_vista_trazas.toggled` | `_dibujar_vista_activa` | Vista 1 |
| `rb_vista_series.toggled` | `_dibujar_vista_activa` | Vista 2 |
| `rb_vista_espectros.toggled` | `_dibujar_vista_activa` | Vista 3 |
| `btn_exportar_mseed.clicked` | `exportar_mseed_aceptados` | MiniSEED atómico |
| `btn_exportar_resumen_csv.clicked` | `exportar_resumen_csv` | Resumen de lote |
| `btn_exportar_series.clicked` | `exportar_series_texto` | Series CSV/TXT |
| `btn_exportar_espectro.clicked` | `exportar_espectro_texto` | Espectro CSV/TXT |
| `btn_exportar_at2.clicked` | `exportar_peer_at2` | PEER `.AT2` |
| `btn_pdf_completo.clicked` | `generar_reporte_pdf_completo` | PDF 2 páginas |
| `accion_ver_hdr.triggered` | `mostrar_visor_hdr` | Diálogo `.HDR` |
| `accion_exportar_kw2asc.triggered` | `lambda: _exportar_kinemetrics("kw2asc")` | Voltios |
| `accion_exportar_kw2cnts.triggered` | `lambda: _exportar_kinemetrics("kw2cnts")` | Gales |
| `accion_manual_uso.triggered` | `mostrar_manual_ayuda` | Manual (`F1`) |
| `accion_acerca_de.triggered` | `mostrar_acerca_de` | *Acerca de* |

Las señales con parámetro (`valueChanged`, `currentIndexChanged`, `toggled`) se conectan a slots sin argumentos: PyQt5 descarta el argumento extra.

#### `def _motor_seleccionado(self) -> str`

`"obspy"` si `cmb_motor_evt.currentIndex() == 1`; en cualquier otro caso `"kw_re"`.

#### `def _directorio_dia_activo(self) -> Optional[Path]`

Devuelve `Path(txt_dir_dia.text().strip())` solo si el texto no está vacío y `is_dir()`; si no, `None` (una ruta inválida se ignora en silencio).

#### `def _actualizar_modo_lote(self, es_lote: bool, nombre_lote: str = "") -> None`

- `grp_lote.setVisible(es_lote)` y `btn_exportar_resumen_csv.setVisible(es_lote)`.
- Título: `"2. Lote ({nombre_lote}) — Clasificar Sismo o Ruido"` o `"2. Lote — Clasificar Sismo o Ruido"`.
- `btn_exportar_mseed.setText("MiniSEED (Solo Sismos)")` en lote / `"Exportar MiniSEED"` en individual.

#### `def _actualizar_controles_correccion(self) -> None`

`es_boore = "boore" in cmb_linea_base.currentText().lower()`; muestra u oculta `lbl_pre_evento`, `spin_pre_evento`, `lbl_fcorte`, `spin_fcorte_boore`.

#### `def _al_cambiar_metodo_correccion(self) -> None`

`_actualizar_controles_correccion()` + `_recalcular_y_dibujar()`.

#### `def _seleccionar_dir_dia(self) -> None`

`QFileDialog.getExistingDirectory(self, "Seleccionar carpeta catálogo DIA/", txt_dir_dia.text() or str(DIR_SRC.parent))`; si el usuario acepta, escribe la ruta en `txt_dir_dia`.

#### `def abrir_archivo_dialogo(self) -> None`

`QFileDialog.getOpenFileName` con el filtro literal `"Archivos Kinemetrics EVT (*.EVT *.evt);;Texto ASCII (*.001 *.002 *.003 *.1g1 *.2g2 *.3g3 *.txt *.csv);;Todos (*.*)"` y directorio inicial `ruta_actual.parent` o `DIR_SRC.parent`. **No existe patrón `*.mseed`** en el filtro. Si hay ruta, llama `cargar_archivo_unico(Path(ruta_str))`.

#### `def abrir_carpeta_dialogo(self) -> None`

1. `getExistingDirectory(... "Abrir carpeta de archivos .EVT" ...)`; sin selección retorna.
2. Abre un `QProgressDialog` indeterminado (`0, 0`), `WindowModal`, título `"Escaneando lote: {nombre}"`, `setMinimumDuration(0)` y `QApplication.processEvents()`.
3. Define la clausura `_al_avanzar(actual: int, total: int, etiqueta: str) -> bool`: ajusta `maximum` a `max(1, total)`, `setValue`, etiqueta `"Procesando {actual} / {total}: {etiqueta}"`, mensaje en `barra_estado`, `processEvents()` y devuelve `not progreso.wasCanceled()`.
4. `try/finally` → `escanear_carpeta_evt(ruta_c, deduplicar_sha1=True, motor=self._motor_seleccionado(), directorio_dia=self._directorio_dia_activo(), callback_progreso=_al_avanzar)` → `(items, total, dups)`; el `finally` cierra el diálogo.
5. `_actualizar_modo_lote(True, ruta_c.name)`, `carpeta_raiz_lote = ruta_c`, `_cargar_items_en_tabla(items)`, mensaje final con `len(items)`, `total` y `dups`.

**Bloquea la UI** durante todo el escaneo (SHA-1 + `leer_evt` por archivo); solo el `processEvents` mantiene la ventana pintando. Si el usuario cancela, `escanear_carpeta_evt` retorna los `items` parciales acumulados y la ventana los carga **sin avisar** de que el lote está incompleto.

#### `def abrir_lista_csv_dialogo(self) -> None`

`getOpenFileName(..., "CSV (*.csv)")` → `cargar_lista_csv_evt(ruta_p, motor=..., directorio_dia=...)` → `_actualizar_modo_lote(True, ruta_p.name)`, `carpeta_raiz_lote = None`, `_cargar_items_en_tabla(items)`, mensaje `"Modo Lote (CSV): N archivo(s)."`.

#### `def cargar_archivo_unico(self, ruta: Path) -> None`

1. `_actualizar_modo_lote(False)` (oculta el panel de lote).
2. `log_prev = cargar_log_carpeta(ruta.parent).get(ruta.name, {})`.
3. Construye `ItemLoteEVT(ruta=..., tamano_bytes=... , estacion_sugerida=sugerir_estacion_desde_ruta(ruta), estado_revision=log_prev.get("estado_revision") or "Pendiente", fecha_revision=log_prev.get("fecha_revision", ""))`.
4. Si `.evt`: `leer_evt` → homologa estación, `numero_serie`, `corregir_tiempo_reset_1980`, `buscar_evento_en_directorio_dia` (si hay catálogo). En `except` marca `estado_revision="Error"` y `error=str(exc)` (no relanza).
5. Si no es `.evt`: `estacion_homologada = estacion_sugerida or ruta.stem[:4].upper()`.
6. `_cargar_items_en_tabla([item])`.

#### `def _cargar_items_en_tabla(self, items: List[ItemLoteEVT]) -> None`

- Guarda `items_lote`, limpia `nodos_archivo_por_idx` y `nodos_carpeta_por_ruta`, `blockSignals(True)` y `clear()` del árbol.
- Clausura recursiva `_obtener_nodo_carpeta(carpeta: Path) -> QTreeWidgetItem`: crea jerarquía relativa a `carpeta_raiz_lote` (o ruta absoluta si es `None`), fuente en negrita y `setData(0, Qt.UserRole, None)` para distinguir carpetas de archivos.
- Por cada item: nodo hijo con `[nombre, estado, estación, catálogo]`, `setData(0, Qt.UserRole, idx)` y `_refrescar_fila_tabla(idx, it)`.
- `_refrescar_resumenes_carpetas()`, `expandAll()`, `blockSignals(False)`, `_actualizar_barra_progreso()`, `_aplicar_filtro_tabla()`.
- Si hay items: selecciona el primer `Pendiente` (o el 0) con `setCurrentItem` y luego llama `_abrir_evento_en_indice(primer_pend)`. Si no hay: `indice_actual = -1`, banner `"No se encontraron archivos .EVT en la carpeta seleccionada."`, `figura.clear()` + `canvas.draw()`.

> `setCurrentItem` emite `currentItemChanged` (que ya abre el evento) y a continuación se abre otra vez de forma explícita: **el primer evento se lee dos veces**.

#### `def _refrescar_fila_tabla(self, idx: int, it: ItemLoteEVT) -> None`

Actualiza las 4 columnas del nodo y pinta el fondo según `estado_revision` (`Sismo` `#D4EDDA`, `Ruido` `#E9ECEF`, `Error` `#F8D7DA`, resto `#FFFFFF`).

#### `def _refrescar_resumenes_carpetas(self) -> None`

Cuenta por carpeta `[pend, sismo, ruido]` y escribe en la columna 1 `"P:{p} S:{s} R:{r}"`; en la columna 3 escribe `"CSV OK"` si existe `carpeta / NOMBRE_LOG_CARPETA`. No persiste nada.

#### `def _aplicar_filtro_tabla(self) -> None`

Lee `cmb_filtro_estado.currentText()` (`Todos`, `Solo Pendientes`, `Solo Sismos`, `Solo Ruido`) y oculta filas con `setHidden`. Luego, con la clausura recursiva `_visibilidad_carpeta(nodo)`, oculta las carpetas sin hijos visibles. El nodo actualmente seleccionado puede quedar oculto.

#### `def _actualizar_barra_progreso(self) -> None`

`setMaximum(max(1, total))`, `setValue(total - pendientes)`, `setFormat(f"Depurados: {revisados} / {total}")` y `lbl_contadores.setText(f"Pend: {n_pend} | Sismo: {n_sismo} | Ruido: {n_ruido}")`.

#### `def _al_seleccionar_nodo_arbol(self, nodo_actual: Optional[QTreeWidgetItem], _nodo_ant: Optional[QTreeWidgetItem]) -> None`

Lee `nodo_actual.data(0, Qt.UserRole)`; si es un índice válido, distinto de `indice_actual`, llama `_abrir_evento_en_indice(int(idx))`. Un nodo de carpeta (`None`) se ignora.

#### `def _clasificar_y_avanzar(self, estado: str) -> None`

1. Valida `0 <= indice_actual < len(items_lote)`; si no, retorna sin avisar.
2. `it.estado_revision = estado`, `it.fecha_revision = datetime.now().strftime("%Y-%m-%d %H:%M:%S")`.
3. `try: ruta_log = guardar_item_en_log_carpeta(it)` → `aviso_log = " (guardado en {nombre})"`; en `except` solo `aviso_log = " (aviso log: {exc})"` (**la clasificación queda solo en memoria**).
4. Refresca fila, resúmenes, barra y filtro.
5. Busca el siguiente `Pendiente` posterior: `setCurrentItem` + `_abrir_evento_en_indice(nxt)` + mensaje `"{archivo} -> {estado}{aviso_log}"`. Si ya no hay, mensaje `"... ¡Depuración del lote completada!"`.

**Escritura en disco**: `clasificacion_evt.csv` de la carpeta del archivo (vía `gestor_lote_evt`).

#### `def _recargar_evento_actual(self) -> None`

Si `indice_actual` es válido, `_abrir_evento_en_indice(self.indice_actual)` (usado al cambiar de motor de lectura).

#### `def _abrir_evento_en_indice(self, idx: int) -> None`

- Fija `indice_actual`, `ruta_actual`, limpia `registro_evt` y `stream_mseed`, y ejecuta `gc.collect()`.
- Bloquea señales de `cmb_canal` y lo vacía; después ramifica por extensión:
  - `.evt`: `leer_evt(ruta, motor=...)`, `fs_actual = frecuencia_muestreo`, ítems `"Ch {num_ch} ({chan_id})"` con `userData = num_ch`;
  - `.mseed`: `obspy_read`, `fs_actual` de la primera traza, ítems `"{station}.{channel}"` con `userData = índice de traza`;
  - otro: `leer_ascii_acelerograma(ruta, fs_por_defecto=100.0)`, ítem `"Texto ({ext})"`.
- Desbloquea señales, `_extraer_canal_activo()` y `_recalcular_y_dibujar()`.
- En `except`: desbloquea señales, marca el item `"Error"` con `it.error`, refresca la fila, escribe `"ERROR leyendo {archivo}: {exc}"` en el banner y limpia la figura. **No persiste el error en el log CSV**.

#### `def _extraer_canal_activo(self) -> None`

- Si `registro_evt`: toma `cmb_canal.currentData()`; si es inválido vacía `acel_cruda` y retorna. Si es válido: `tiempo_actual = registro_evt.vector_tiempo()`, `acel_cruda = ch.obtener_en_unidades(unidad=cmb_unidad.currentText(), bits_ad=registro_evt.bits_ad, gravedad_gal=GRAVEDAD_CUENCA_GAL)`, `fs_actual = registro_evt.frecuencia_muestreo`.
- Si `stream_mseed`: `fs_actual = tr.stats.sampling_rate`, `tiempo_actual = arange(npts)/fs`, `acel_cruda = tr.data`.
- Si el origen es ASCII: **no hace nada** (los arreglos ya los fijó `_abrir_evento_en_indice`).

#### `def _reprocesar_canal_actual(self) -> None`

`_extraer_canal_activo()` + `_recalcular_y_dibujar()`.

#### `def _recalcular_y_dibujar(self) -> None`

1. Guarda contra `acel_cruda.size == 0` o `fs_actual <= 0`.
2. `dt = 1/fs`; copia `acel_cruda`; lee `cmb_linea_base` en minúsculas:
   - `"estándar"` o `"spline"` → `corregir_linea_base_spline_rsa(a_trab, dt, ventana_spline_s=2.5)`;
   - `"boore"` → `corregir_linea_base_boore(a_trab, dt, pre_evento_s=spin_pre_evento.value(), f_corte_inf_hz=spin_fcorte_boore.value(), orden=4)`;
   - otro → señal cruda + `integracion_numerica` para `v` y `d`.
3. Guarda `acel_proc`/`vel_proc`/`desp_proc`.
4. `metricas_actuales = calcular_metricas_acelerograma(a, v, d, dt, unidad_acel=cmb_unidad.currentText(), gravedad_gal=GRAVEDAD_CUENCA_GAL)`.
5. `fourier_actual = espectro_fourier(a_proc, fs_actual)`.
6. `espectro_resp_actual = espectro_respuesta_newmark(a_proc, dt, amortiguamiento=spin_amortiguamiento/100, t_min=0.05, t_max=3.0, dt_periodo=0.05)`.
7. `_actualizar_banner()` + `_dibujar_vista_activa()`.

**Bloquea la UI**: se ejecuta completo en cada `valueChanged` de ζ, pre-evento o `fc`, y en cada cambio de canal/unidad/línea base. No escribe en disco.

#### `def _actualizar_banner(self) -> None`

Compone dos líneas en `lbl_banner_evento`:

- `Est: {estación} | Archivo: {nombre} | Inicio: {fecha} | Catálogo: {match}` (o `-` / `Sin catálogo`).
- `PGA ... | PGV ... | PGD ... | Arias ... m/s | D5-95 ... s | f_dom ... Hz | Sa_max ... (T=... s)`.

Requiere `metricas_actuales`, `fourier_actual` y `espectro_resp_actual` no nulos.

#### `def _dibujar_vista_activa(self) -> None`

Guarda contra `acel_proc` vacío o métricas nulas; `figura.clear()`; tres vistas excluyentes:

1. **`rb_vista_trazas`**: una subgráfica por componente. Con `.EVT` usa todos los `canales_seleccionados` menos DC (`y - mean(y)`), título `"Verificación Visual — {archivo} ({unidad}, sin DC)"`; con `.mseed` una por traza; con ASCII una sola con `acel_proc`.
2. **`rb_vista_series`**: 3 ejes compartiendo X (`Acel`, `Vel`, `Desp`) con colores de §3.
3. **`rb_vista_espectros`**: `add_gridspec(2, 2)` → Fourier (fila completa), Espectro en período `T` y en frecuencia `1/T` con curvas `Sa` y `Spa` y leyenda.

Termina con `figura.tight_layout()` y `canvas.draw()`.

#### `def _construir_metadatos_pdf(self) -> Dict[str, str]`

Devuelve el diccionario de metadatos con claves `"Archivo"`, `"Canal"`, `"Corrección Línea Base"` (`"Estándar RSA (Spline orden 5, 2.50 s, sin filtro)"`, `"Boore & Bommer (pre-ev X s, fc=Y Hz, ord 4 acausal)"` o `"Ninguna (señal cruda)"`) y, si hay `registro_evt`, además `"Estación"`, `"Instrumento"`, `"Ubicación"`, `"Coordenadas"`, `"Inicio Evento"`, `"Frecuencia / Duración"`. Se reutiliza en series, espectro y PDF.

#### `def exportar_mseed_aceptados(self) -> None`

1. `aceptados = [it for it in items_lote if it.estado_revision == "Sismo" and it.ruta.suffix.lower() == ".evt"]`.
2. Si la lista está vacía y hay evento activo `.evt`, usa solo ese archivo (fallback). Si sigue vacía: `QMessageBox.information` y retorna.
3. `getExistingDirectory(... "Carpeta destino para archivos MiniSEED (.mseed)" ...)`.
4. `QProgressDialog` determinado (`0..len(aceptados)`, `WindowModal`); por cada archivo: `wasCanceled()` → `break`; `setValue(idx-1)`; `processEvents()`; `leer_evt` → `registro_evt_a_stream(reg, en_unidades_fisicas_ms2=False)` → nombre `{est}_{YYYYmmdd_HHMMSS}.mseed` → `escribir_mseed_atomico(st, destino)` (atómico, `reclen=512`) → guarda `ruta_mseed_exportado`/`encoding_mseed` y `guardar_item_en_log_carpeta(it)`; `except` → `it.error = "Error MiniSEED: ..."` (sin diálogo).
5. `finally: progreso.close()`; mensaje en `barra_estado` y `QMessageBox.information` con el conteo.

Bloquea la UI; sobrescribe archivos existentes con el mismo nombre sin preguntar.

#### `def _nombre_base_estandar(self) -> str`

Devuelve `<ESTACION>_AAAAMMDD_hhmmss` usando, en orden: `items_lote[indice_actual].estacion_homologada` + `fecha_inicio`; `registro_evt.tiempo_inicio` + estación normalizada; `stream_mseed[0].stats.starttime` + estación; y como último recurso `datetime.now()`. Sin estación devuelve solo la marca temporal.

#### `def exportar_resumen_csv(self) -> None`

Si no hay items: `QMessageBox.information("Sin lote")`. Nombre por defecto `resumen_lote_{carpeta_raiz}.csv` o `resumen_lote_evt.csv`; `getSaveFileName(..., "CSV Estándar (*.csv)")`; `exportar_resumen_lote_csv(items_lote, Path(ruta_out))` y mensaje en `barra_estado`. Sin `try/except`.

#### `def exportar_series_texto(self) -> None`

Guarda contra `acel_proc` vacío (retorno silencioso). `getSaveFileName(f"{base}_series.csv", "CSV (*.csv);;Texto (*.txt)")` → `guardar_ascii_acelerograma(ruta, tiempo, acel, vel, desp, metadatos)` → mensaje en `barra_estado`. Sin `try/except`.

#### `def exportar_espectro_texto(self) -> None`

Guarda contra espectro/métricas nulos. `getSaveFileName(f"{base}_espectro.csv", ...)` → `guardar_espectro_texto(ruta, espectro, metricas.unidad_acel, metadatos)` → mensaje. Sin `try/except`.

#### `def exportar_peer_at2(self) -> None`

Guarda contra señal vacía o `fs_actual <= 0`. Convierte a `g`: `gal → /GRAVEDAD_CUENCA_GAL`, `m/s2 → /(GRAVEDAD_CUENCA_GAL/100)`; **cualquier otra unidad (`V`, `cuentas`) se escribe sin convertir** (queda etiquetada como `g`). `estacion` = estación normalizada del `.EVT` o `base`; `fecha` = `tiempo_inicio` del `.EVT` o vacía; llama `guardar_formato_peer_at2(ruta, acel_g, 1/fs, estacion=..., fecha_str=..., componente=cmb_canal.currentText())`. Sin `try/except`.

#### `def generar_reporte_pdf_completo(self) -> None`

Guarda contra métricas/Fourier/espectro nulos. `getSaveFileName(f"{base}_rep.pdf", "PDF (*.pdf)")` → `generar_pdf_completo(ruta_pdf, tiempo, acel, vel, desp, metricas, fourier, espectro, _construir_metadatos_pdf())` → mensaje + `QMessageBox.information`. Bloquea la UI (ReportLab + render de figuras). Sin `try/except`.

#### `def mostrar_visor_hdr(self) -> None`

Requiere `registro_evt` (si no, `QMessageBox.information`). Abre un `QDialog` modal (780×600) con un `QPlainTextEdit` de solo lectura en `Consolas` 9 pt con `generar_texto_hdr(self.registro_evt, prefijo="KWPHF")` y un `QPushButton("Cerrar")` conectado a `dlg.accept`; `dlg.exec_()`.

#### `def _exportar_kinemetrics(self, modo: str) -> None`

Requiere `registro_evt`. Pide carpeta de salida (inicio: `registro_evt.ruta_archivo.parent`). Si `modo == "kw2asc"`: `exportar_kw2asc(ruta, carpeta, motor=motor)` (`.###` en voltios + `.HDR` + `.SHD`); en otro caso `exportar_kw2cnts(ruta, carpeta, en_gales=True, motor=motor)`. Muestra las rutas generadas en `QMessageBox.information`. Sin `try/except`.

#### `def mostrar_manual_ayuda(self) -> None`

`ruta_manual = DIR_SRC.parent / "MANUAL_DE_USO_ACEL_RSA.md"`; si no existe, `QMessageBox.warning`. Abre `QDialog` modal (900×660) con `QTextBrowser` (`setOpenExternalLinks(True)`), lee el `.md` con `encoding="utf-8", errors="replace"` y usa `setMarkdown` si está disponible; si no, `setPlainText`. Botón `Cerrar` → `accept`. Bloquea la UI mientras el diálogo está abierto.

#### `def mostrar_acerca_de(self) -> None`

`QMessageBox.information` con créditos (RSA — Universidad de Cuenca) y descripción del reemplazo de `KW2ASC32`/`KW2CNTS32`.

#### `def main() -> int`

```python
def main() -> int:
    app = QApplication(sys.argv)
    ventana = VentanaAcelRSA()
    ventana.show()
    return app.exec_()
```

No fija estilo (`Fusion`) ni icono a nivel de `QApplication`; el icono se aplica por ventana en `__init__`.

### 5.2 Relación con los módulos del lote

| Función externa | Firma literal | Uso desde la app |
| :--- | :--- | :--- |
| `escanear_carpeta_evt` | `(carpeta_raiz: Path, deduplicar_sha1: bool = True, motor: str = "kw_re", directorio_dia: Optional[Path] = None, persistir_log_por_carpeta: bool = True, callback_progreso: Optional[Callable[[int, int, str], bool]] = None) -> Tuple[List[ItemLoteEVT], int, int]` | `abrir_carpeta_dialogo` |
| `cargar_lista_csv_evt` | `(ruta_csv: Path, motor: str = "kw_re", directorio_dia: Optional[Path] = None) -> List[ItemLoteEVT]` | `abrir_lista_csv_dialogo` |
| `registro_evt_a_stream` | `(registro: RegistroEVT, en_unidades_fisicas_ms2: bool = False, gravedad_gal: float = GRAVEDAD_CUENCA_GAL) -> Stream` | `exportar_mseed_aceptados` |
| `escribir_mseed_atomico` | `(stream: Stream, destino: Path) -> str` | `exportar_mseed_aceptados` |
| `guardar_item_en_log_carpeta` | `(item: ItemLoteEVT) -> Path` | `_clasificar_y_avanzar`, `exportar_mseed_aceptados` |
| `exportar_resumen_lote_csv` | `(items: List[ItemLoteEVT], ruta_csv: Path) -> Path` | `exportar_resumen_csv` |
| `generar_pdf_completo` | `(ruta_pdf: str \| Path, tiempo: np.ndarray, acel: np.ndarray, vel: np.ndarray, desp: np.ndarray, metricas: MetricasAcelerograma, fourier: ResultadoEspectroFourier, espectro: ResultadoEspectroRespuesta, metadatos_estacion: Dict[str, str]) -> Path` | `generar_reporte_pdf_completo` |

---

## 6. Inventario de widgets `.ui`

`app_acel_rsa.ui` define **51 nodos `QWidget`** (incluida la raíz `VentanaAcelRSA`) + **9 `QAction`** + **14 layouts** + **1 spacer** con `objectName` (75 nombres en total). De los 50 widgets no-raíz, **31 se referencian desde el código** y **19 no** (9 contenedores estructurales, 3 `QGroupBox` de agrupación y 7 etiquetas de texto fijo).

> ⚠️ **Ningún `objectName` de esta tabla debe renombrarse**: `uic.loadUi` inyecta los atributos por nombre y el código accede a ellos como `self.<objectName>`.

### 6.1 Zona Origen (`grp_origen`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `grp_origen` | `QGroupBox` | Contenedor "1. Abrir Carpeta o Archivo" | **No** (solo agrupación visual) |
| `btn_abrir_carpeta` | `QPushButton` | "Abrir Carpeta (Lote)..." → `abrir_carpeta_dialogo` | Sí (`clicked`) |
| `btn_abrir_archivo` | `QPushButton` | "Abrir Archivo Individual..." → `abrir_archivo_dialogo` | Sí (`clicked`) |
| `lbl_dir_dia` | `QLabel` | Rótulo "Catálogo DIA:" | **No** |
| `txt_dir_dia` | `QLineEdit` | Ruta del catálogo `DIA/` (placeholder "Opcional: carpeta DIA para contrastar sismos") | Sí (lectura/escritura) |
| `btn_dir_dia` | `QPushButton` | "..." examina carpeta → `_seleccionar_dir_dia` | Sí (`clicked`) |
| `lbl_motor` | `QLabel` | Rótulo "Lector EVT:" | **No** |
| `cmb_motor_evt` | `QComboBox` | Motor: ítem 0 "Propio Python (Kinemetrics)" → `kw_re`; ítem 1 "ObsPy (Comparación)" → `obspy` | Sí (`currentIndexChanged`) |
| `lbl_unidad` | `QLabel` | Rótulo "Unidad:" | **No** |
| `cmb_unidad` | `QComboBox` | `gal`, `g`, `m/s2`, `V`, `cuentas` | Sí (`currentIndexChanged`) |

### 6.2 Zona Lote (`grp_lote`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `grp_lote` | `QGroupBox` | "2. Clasificar Eventos (Sismo o Ruido)"; oculto al arrancar y retitulado en modo lote | Sí (`setVisible`/`setTitle`) |
| `lbl_filtro` | `QLabel` | Rótulo "Mostrar:" | **No** |
| `cmb_filtro_estado` | `QComboBox` | `Todos`, `Solo Pendientes`, `Solo Sismos`, `Solo Ruido` | Sí (`currentIndexChanged`) |
| `lbl_contadores` | `QLabel` | Contadores `Pend: 0 \| Sismo: 0 \| Ruido: 0` | Sí (`setText`) |
| `arbol_eventos` | `QTreeWidget` | Árbol carpeta→archivo con columnas `Carpeta / Archivo`, `Estado`, `Est.`, `Catálogo`; filas alternas; selección simple; sin edición | Sí (`currentItemChanged`, `header()`) |
| `btn_marcar_sismo` | `QPushButton` | "Aceptar: Sismo (A)" con `shortcut="A"` | Sí (`clicked`) |
| `btn_marcar_ruido` | `QPushButton` | "Descartar: Ruido (D)" con `shortcut="D"` | Sí (`clicked`) |
| `barra_progreso` | `QProgressBar` | Progreso de depuración (`Depurados: n / total`) | Sí |

### 6.3 Zona Análisis (`grp_analisis`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `grp_analisis` | `QGroupBox` | "3. Opciones de Análisis" | **No** (agrupación) |
| `lbl_canal` | `QLabel` | Rótulo "Canal:" | **No** |
| `cmb_canal` | `QComboBox` | Canales del evento activo; `userData` = nº de canal (`.EVT`) o índice de traza (`.mseed`) | Sí (`currentIndexChanged`) |
| `lbl_amort` | `QLabel` | Rótulo "ζ (%)" | **No** |
| `spin_amortiguamiento` | `QDoubleSpinBox` | Amortiguamiento 0.5–40.0 %, 1 decimal, default 5.0 | Sí (`valueChanged`) |
| `lbl_correccion` | `QLabel` | Rótulo "Línea Base:" | **No** |
| `cmb_linea_base` | `QComboBox` | `Estándar RSA`, `Sismos grandes / Períodos largos (Boore)`, `Sin corrección (señal cruda)` | Sí (`currentIndexChanged`) |
| `lbl_pre_evento` | `QLabel` | Rótulo "Pre-ev (s):" (visible solo en Boore) | Sí (`setVisible`) |
| `spin_pre_evento` | `QDoubleSpinBox` | Pre-evento 0.5–30.0 s, default 5.0 | Sí (`valueChanged`) |
| `lbl_fcorte` | `QLabel` | Rótulo "fc inf (Hz):" (visible solo en Boore) | Sí (`setVisible`) |
| `spin_fcorte_boore` | `QDoubleSpinBox` | `fc` 0.01–5.0 Hz, paso 0.02, default 0.08 | Sí (`valueChanged`) |

### 6.4 Zona Salidas (`grp_salidas`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `grp_salidas` | `QGroupBox` | "4. Exportar Aceptados (MiniSEED / Texto Estándar / PDF)" | **No** (agrupación) |
| `btn_exportar_mseed` | `QPushButton` | "MiniSEED (Sismos)" → `exportar_mseed_aceptados`; el texto cambia a "MiniSEED (Solo Sismos)" en modo lote | Sí (`clicked` + `setText`) |
| `btn_exportar_resumen_csv` | `QPushButton` | "Resumen Lote (.csv)" → `exportar_resumen_csv`; oculto fuera de modo lote | Sí (`clicked` + `setVisible`) |
| `btn_exportar_series` | `QPushButton` | "Series (.csv / .txt)" → `exportar_series_texto` | Sí (`clicked`) |
| `btn_exportar_espectro` | `QPushButton` | "Espectro (.csv / .txt)" → `exportar_espectro_texto` | Sí (`clicked`) |
| `btn_exportar_at2` | `QPushButton` | "PEER (.AT2)" → `exportar_peer_at2` | Sí (`clicked`) |
| `btn_pdf_completo` | `QPushButton` | "Reporte PDF Completo" → `generar_reporte_pdf_completo` | Sí (`clicked`) |

### 6.5 Zona Visor derecho (`panel_derecho`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `panel_derecho` | `QWidget` | Contenedor con `sizePolicy` `Expanding` | **No** (estructural) |
| `rb_vista_trazas` | `QRadioButton` | "1. Verificación (Todas las trazas)"; `checked=true` por defecto | Sí (`toggled`, `isChecked`) |
| `rb_vista_series` | `QRadioButton` | "2. Acel / Vel / Desp" | Sí (`toggled`, `isChecked`) |
| `rb_vista_espectros` | `QRadioButton` | "3. Fourier y Espectro" | Sí (`toggled`) |
| `lbl_banner_evento` | `QLabel` | Banner de 2 líneas (metadatos + métricas); `wordWrap=true`; recibe el `styleSheet` | Sí (`setText`) |
| `widget_lienzo` | `QWidget` | Contenedor del canvas Matplotlib | **No** el widget, **sí** su layout `layout_lienzo` (`addWidget`) |

> `layout_lienzo` (nombre de layout, no de widget) es crítico: `_configurar_visor_matplotlib` hace `self.layout_lienzo.addWidget(...)`. Renombrarlo rompe el visor.

### 6.6 Menú, barra de estado y contenedores estructurales

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `widget_central` | `QWidget` | Contenedor raíz del `QMainWindow` | **No** (estructural) |
| `splitter_principal` | `QSplitter` | Divide panel izquierdo (410–480 px) y derecho | **No** (estructural) |
| `panel_izquierdo` | `QWidget` | Flujo lineal de 4 pasos | **No** (estructural) |
| `barra_menu` | `QMenuBar` | Barra superior | **No** |
| `menu_archivo` | `QMenu` | `accion_abrir_carpeta`, `accion_abrir_archivo`, `accion_abrir_lista`, separador, `accion_salir` | **No** |
| `menu_herramientas` | `QMenu` | `accion_ver_hdr`, `accion_exportar_kw2asc`, `accion_exportar_kw2cnts` | **No** |
| `menu_ayuda` | `QMenu` | `accion_manual_uso`, `accion_acerca_de` | **No** |
| `barra_estado` | `QStatusBar` | Mensajes de progreso/estado | Sí (`showMessage`) |

### 6.7 `QAction` (todas conectadas)

| `objectName` | Texto | Atajo | Slot |
| :--- | :--- | :--- | :--- |
| `accion_abrir_carpeta` | Abrir Carpeta... | `Ctrl+Shift+O` | `abrir_carpeta_dialogo` |
| `accion_abrir_archivo` | Abrir Archivo... | `Ctrl+O` | `abrir_archivo_dialogo` |
| `accion_abrir_lista` | Abrir Lista CSV... | — | `abrir_lista_csv_dialogo` |
| `accion_salir` | Salir | — | `self.close` |
| `accion_ver_hdr` | Ver Cabecera .HDR del EVT actual | — | `mostrar_visor_hdr` |
| `accion_exportar_kw2asc` | Exportar formato Kinemetrics Voltios (equivalente KW2ASC) | — | `_exportar_kinemetrics("kw2asc")` |
| `accion_exportar_kw2cnts` | Exportar formato Kinemetrics Gales (equivalente KW2CNTS -G) | — | `_exportar_kinemetrics("kw2cnts")` |
| `accion_manual_uso` | Manual de Uso Completo (F1) | `F1` | `mostrar_manual_ayuda` |
| `accion_acerca_de` | Acerca de Acel-RSA Python | — | `mostrar_acerca_de` |

### 6.8 Layouts y spacers del `.ui` (sin referencia en código, salvo `layout_lienzo`)

Nombres existentes en `app_acel_rsa.ui` que **no son widgets** y que el código no usa; se listan para completar el inventario de `objectName` y evitar renombrados que rompan `uic.loadUi` o el orden del XML:

`layout_central`, `layout_izquierdo`, `layout_derecho`, `layout_grp_origen`, `layout_botones_abrir`, `layout_dir_dia`, `layout_motor_unidad`, `layout_filtro_lote`, `layout_grp_lote`, `layout_botones_revision`, `grid_analisis`, `grid_salidas`, `layout_selector_vista`, `spacer_vista`.

El único layout que el código manipula es **`layout_lienzo`** (contenedor del toolbar y del canvas Matplotlib, §6.5).

---

## 7. Flujo de usuario

1. **Abrir** (paso 1): `Abrir Carpeta (Lote)...` (`Ctrl+Shift+O`), `Abrir Archivo Individual...` (`Ctrl+O`) o `Archivo ▸ Abrir Lista CSV...`. Opcionalmente fijar el `Catálogo DIA:` con `...` (se precarga `G:\Mi unidad\DIA` si existe) y el `Lector EVT:`.
2. **Depurar** (paso 2, solo en modo lote): recorrer el árbol, ver la traza en la vista 1, pulsar `A` (`Aceptar: Sismo`) o `D` (`Descartar: Ruido`). La decisión se guarda al instante en `clasificacion_evt.csv` y la app salta al siguiente `Pendiente`. El filtro `Mostrar:` permite pasar luego a `Solo Sismos`.
3. **Ajustar** (paso 3): `Canal`, `ζ (%)`, `Línea Base` (`Estándar RSA` → spline 2.5 s; `Sismos grandes / Períodos largos (Boore)` → habilita `Pre-ev (s)` y `fc inf (Hz)`; `Sin corrección`). Cada cambio recalcula métricas, Fourier y espectro.
4. **Verificar** (visor derecho): `1. Verificación (Todas las trazas)` para sismo vs ruido, `2. Acel / Vel / Desp` para las series corregidas, `3. Fourier y Espectro` para los espectros en `T` y en `1/T`. La barra `NavigationToolbar2QT` (zoom, pan, guardar imagen, restaurar) está embebida sobre el canvas.
5. **Exportar** (paso 4): `MiniSEED (Sismos)` (solo `.EVT` marcados como `Sismo`, o el activo como respaldo), `Resumen Lote (.csv)`, `Series (.csv / .txt)`, `Espectro (.csv / .txt)`, `PEER (.AT2)`, `Reporte PDF Completo`.
6. **Herramientas**: `Herramientas ▸ Ver Cabecera .HDR` (diálogo modal), `KW2ASC` (voltios), `KW2CNTS -G` (gales).
7. **Ayuda**: `F1` o `Ayuda ▸ Manual de Uso Completo`; `Ayuda ▸ Acerca de`.

**Atajos de teclado** (definidos en el `.ui`, no en Python):

| Atajo | Acción |
| :--- | :--- |
| `A` | Marcar `Sismo` y avanzar (shortcut del botón) |
| `D` | Marcar `Ruido` y avanzar (shortcut del botón) |
| `Ctrl+Shift+O` | Abrir carpeta (lote) |
| `Ctrl+O` | Abrir archivo individual |
| `F1` | Manual de uso |

---

## 8. Ejemplos de uso / invocación

```bat
REM Lanzador oficial (verifica el intérprete y hace pause si falla)
C:\Proyectos\rsa_sismologia\acel_rsa\lanzar_acel_rsa.bat
```

```powershell
# Invocación directa con el entorno oficial
& "C:\entornos\sismologia_py39_v2\Scripts\python.exe" `
  "C:\Proyectos\rsa_sismologia\acel_rsa\src\app_acel_rsa.py"
```

```python
# Uso programático (requiere un QApplication existente)
from pathlib import Path
from PyQt5.QtWidgets import QApplication
from app_acel_rsa import VentanaAcelRSA

app = QApplication([])
ventana = VentanaAcelRSA()
ventana.cargar_archivo_unico(Path(r"G:\Mi unidad\DIA\2024\ETNA\ARCHIVO.EVT"))
ventana.exportar_series_texto()   # abre su propio QFileDialog
ventana.show()
app.exec_()
```

No hay subcomandos ni argumentos: todas las entradas se piden con diálogos Qt.

---

## 9. Riesgos, limitaciones y deuda técnica

### 9.1 Concurrencia y bloqueo de la UI

1. **No hay `QThread`**. Escaneo de carpeta (SHA-1 + lectura binaria de cada `.EVT`), recálculo espectral (detrend spline de 3 etapas + Newmark-Beta), generación de PDF y exportación MiniSEED corren en el hilo de la GUI. El único paliativo es `QProgressDialog` + `QApplication.processEvents()`; la ventana se congela y Windows puede marcarla como "no responde" en lotes grandes.
2. **Reentrancia por `processEvents()`**: durante el escaneo y la exportación el usuario puede disparar otros slots (abrir otro lote, cambiar de canal, exportar). No hay bandera de "operación en curso" ni deshabilitado de controles.
3. `spin_amortiguamiento.valueChanged` recalcula el espectro completo por cada paso del cuadro numérico: con archivos largos el *scroll* del spinbox encadena decenas de recálculos.
4. `_registrar`/`gc.collect()` en `_abrir_evento_en_indice` fuerza una recolección completa por cada evento abierto (coste perceptible en lotes grandes).

### 9.2 Excepciones silenciadas o no capturadas

5. Las exportaciones `exportar_resumen_csv`, `exportar_series_texto`, `exportar_espectro_texto`, `exportar_peer_at2`, `generar_reporte_pdf_completo` y `_exportar_kinemetrics` **no tienen `try/except`**: un `PermissionError` (archivo abierto en Excel/Acrobat), ruta no escribible o PDF bloqueado produce una excepción no capturada dentro de un slot (en PyQt5 moderno, `qFatal` → cierre abrupto del proceso).
6. `_clasificar_y_avanzar` captura cualquier error del log CSV y continúa: la clasificación queda **solo en memoria** y se pierde al cerrar.
7. `_abrir_evento_en_indice` marca `"Error"` en el item pero **no** lo escribe en `clasificacion_evt.csv`; reabrir el lote vuelve a intentar leer el archivo roto.
8. `_directorio_dia_activo` ignora en silencio una ruta inválida (sin aviso al usuario).

### 9.3 Rutas y dependencias externas

9. `_precargar_directorio_dia` codifica `G:\Mi unidad\DIA`: si la unidad de red/Drive no responde, `is_dir()` puede bloquear el arranque varios segundos. No es configurable ni persiste.
10. Diálogos con directorio inicial `DIR_SRC.parent` (`...\acel_rsa`) o `ruta_actual.parent`; nombres por defecto relativos.
11. El filtro de apertura de archivo **no incluye `*.mseed`** aunque el código sí soporta `.mseed` (solo accesible vía `Todos (*.*)`); el escaneo de lote busca únicamente `.evt` (`gestor_lote_evt`).
12. `_precargar_directorio_dia` y el catálogo `DIA/` dependen del formato de matriz diaria de la RSA; no hay validación previa de la carpeta.

### 9.4 Semántica de datos y exportaciones

13. **PEER `.AT2`**: si la unidad activa es `V` o `cuentas`, la señal se escribe sin convertir a `g` (el encabezado declara `g`). Error semántico silencioso.
14. En modo individual el botón MiniSEED exporta el archivo activo aunque no esté marcado como `Sismo` (fallback): la etiqueta "Solo Sismos" únicamente aparece en modo lote.
15. `exportar_mseed_aceptados` sobrescribe `.mseed` existentes sin confirmar.
16. `_nombre_base_estandar` usa la fecha corregida (reset 1980) para `.EVT`, pero `datetime.now()` si la lectura falló: nombres inconsistentes para archivos dañados.
17. El cancelar el escaneo devuelve un lote **parcial sin advertencia** (`escanear_carpeta_evt` corta con `cancelado` y retorna lo acumulado); la UI lo presenta como lote completo.
18. `setCurrentItem` + `_abrir_evento_en_indice` duplican la lectura del primer evento de cada lote.
19. `_aplicar_filtro_tabla` puede ocultar el nodo seleccionado, dejando la selección en un item invisible.

### 9.5 Recursos gráficos

20. Se reutiliza una sola `Figure` con `clear()` por redibujo (no hay fuga de figuras Matplotlib), pero cada llamada añade entradas al historial de `NavigationToolbar2QT` y no se llama `figura.clf()`/`close()` explícitamente; sesiones muy largas acumulan estado del toolbar.
21. `_actualizar_banner` fuerza `font-family: Consolas` en el `styleSheet` del banner: en equipos sin esa fuente Qt sustituye por la monoespaciada por defecto (no es error, sí diferencia visual).

### 9.6 Discrepancias código ↔ UI ↔ manual

| # | Manual (`MANUAL_DE_USO_ACEL_RSA.md`) | UI / código real |
| :--- | :--- | :--- |
| D1 | "Paso 1 — `1. Origen de Datos`" con **radios** `Archivo`, `Carpeta (SHA-1)`, `Lista CSV` | No existen radios: dos `QPushButton` (`btn_abrir_carpeta`, `btn_abrir_archivo`) + `Archivo ▸ Abrir Lista CSV...` |
| D2 | `Lector EVT: KW-RE Python (Recomendado)` | Ítems reales: `Propio Python (Kinemetrics)` y `ObsPy (Comparación)` |
| D3 | Línea Base: `Estándar RSA (Operativo — Spline 2.5 s)`, `Especial (Boore & Bommer — Períodos largos)`, `Ninguna (señal cruda)` | `Estándar RSA`, `Sismos grandes / Períodos largos (Boore)`, `Sin corrección (señal cruda)` |
| D4 | Paso 2 titulado "2. Depuración Visual (Guardado automático: clasificacion_evt.csv)" | Título real del grupo: "2. Clasificar Eventos (Sismo o Ruido)"; en modo lote se reescribe a "2. Lote (<carpeta>) — Clasificar Sismo o Ruido" |
| D5 | Acepta `.EVT`, `.mseed`, `.txt`, `.csv` en "Archivo individual" | El filtro de diálogo no lista `*.mseed` (solo `Todos (*.*)`) |
| D6 | `MiniSEED (Sismos)`: "de todos los `.EVT` marcados como `Sismo`" | Además exporta el evento activo como respaldo si no hay ninguno marcado |
| D7 | Manual no menciona el respaldo de nombre `resumen_lote_evt.csv` | El CSV se llama `resumen_lote_{carpeta}.csv` o `resumen_lote_evt.csv` |

---

## 10. Checklist de verificación

**Verificado estáticamente en esta sesión (solo lectura del código/UI/manuales):**

- [x] Cobertura total de definiciones: **1 clase + 42 `def`** (41 métodos + `main`) documentadas una por una.
- [x] Las **32** conexiones `señal.connect(slot)` de `_conectar_senales` están tabuladas.
- [x] Los **31** `objectName` referenciados por el código existen literalmente en `app_acel_rsa.ui`; los 19 restantes están marcados como no referenciados.
- [x] `layout_lienzo` (layout usado por `addWidget`) identificado como nombre crítico.
- [x] Constantes y colores con valor real (§3), unidades y rangos de la UI (§4.4).
- [x] Firmas literales verificadas contra `gestor_lote_evt.py`, `procesamiento_acel.py`, `reporte_pdf_acel.py`, `kinemetrics_evt.py`.
- [x] Diagrama Mermaid revisado (solo nodos entre comillas, sin paréntesis sin escapar, sin palabras reservadas).
- [x] Discrepancias manual ↔ UI/código listadas en §9.6.

**Pendiente de verificación en ejecución (no ejecutado en esta sesión, por restricción):**

- [ ] `py_compile` limpio del módulo (reportado como verificado en la versión previa de este contexto).
- [ ] `.EVT` con 12 y 18 canales abren sin excepción y `cmb_canal` se llena con los canales seleccionados.
- [ ] Lectura `.mseed` vía `Todos (*.*)` y conmutación de motor `kw_re` ↔ `obspy`.
- [ ] Escaneo de carpeta > 100 `.EVT`: medir congelamiento y comportamiento del `QProgressDialog` al cancelar.
- [ ] Clasificación `A`/`D`: verificar escritura inmediata en `clasificacion_evt.csv` y salto al siguiente `Pendiente`.
- [ ] Reapertura de la misma carpeta: reanudación desde el primer `Pendiente` sin releer clasificaciones.
- [ ] MiniSEED exportado legible con `obspy.read` (`reclen=512`, `STEIM1`) y sin sobreescrituras accidentales.
- [ ] `resumen_lote_*.csv` UTF-8 con las 11 columnas esperadas.
- [ ] Series/espectro: cabeceras y separadores correctos en `.csv` y `.txt`.
- [ ] PEER `.AT2` en `gal` y en `g` (numérico correcto en `g`); confirmar el caso `V`/`cuentas` (riesgo §9.4-13).
- [ ] PDF de 2 páginas con metadatos, método de corrección declarado y espectros.
- [ ] `F1` muestra el manual y `Herramientas ▸ Ver Cabecera .HDR` abre el diálogo.
- [ ] Exportación a carpeta sin permisos: confirmar el comportamiento actual (riesgo de cierre, §9.2-5).
- [ ] Icono `C:\Proyectos\rsa_sismologia\iconos\acel_rsa.ico` presente (si falta, la ventana usa el icono por defecto).
