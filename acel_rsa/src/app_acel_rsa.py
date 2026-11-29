# -*- coding: utf-8 -*-
"""
Aplicación principal PyQt5 de Acel-RSA Python (Ventana única estilo Insercion EVT).

Carga la interfaz estrictamente desde src/ui/app_acel_rsa.ui (uic.loadUi):
- Flujo lineal de una sola ventana (sin pestañas principales ni botones KW*):
  1. Origen: Archivo (.EVT / .mseed / .txt), Carpeta completa (SHA-1) o Lista CSV,
     contraste opcional con Catálogo DIA/ y selector de lector EVT (KW-RE vs ObsPy).
  2. Revisión visual embebida en la misma ventana (Aceptar: Sismo [A] / Descartar: Ruido [D]).
  3. Análisis acelerográfico (ADR-010: Estándar RSA Spline 2.5 s o Boore & Bommer).
  4. Salidas estándar: MiniSEED atómico (reclen=512), Series CSV/TXT, Espectro CSV/TXT,
     PEER .AT2, Reporte PDF completo y Resumen de Lote CSV.
"""

from __future__ import annotations

from datetime import datetime
import gc
from pathlib import Path
import sys
from typing import Dict, List, Optional
import numpy as np
from obspy import Stream, read as obspy_read

from PyQt5 import uic
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QIcon
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QTextBrowser,
    QTreeWidgetItem,
    QVBoxLayout,
)

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

DIR_SRC = Path(__file__).resolve().parent
if str(DIR_SRC) not in sys.path:
    sys.path.insert(0, str(DIR_SRC))

from kinemetrics_evt import (
    GRAVEDAD_CUENCA_GAL,
    RegistroEVT,
    exportar_kw2asc,
    exportar_kw2cnts,
    generar_texto_hdr,
    leer_evt,
)
from gestor_lote_evt import (
    ItemLoteEVT,
    NOMBRE_LOG_CARPETA,
    buscar_evento_en_directorio_dia,
    cargar_lista_csv_evt,
    cargar_log_carpeta,
    corregir_tiempo_reset_1980,
    escanear_carpeta_evt,
    escribir_mseed_atomico,
    exportar_resumen_lote_csv,
    guardar_item_en_log_carpeta,
    normalizar_codigo_estacion_evt,
    registro_evt_a_stream,
    sugerir_estacion_desde_ruta,
)
from procesamiento_acel import (
    MetricasAcelerograma,
    ResultadoEspectroFourier,
    ResultadoEspectroRespuesta,
    calcular_metricas_acelerograma,
    corregir_linea_base_boore,
    corregir_linea_base_spline_rsa,
    espectro_fourier,
    espectro_respuesta_newmark,
    guardar_ascii_acelerograma,
    guardar_espectro_texto,
    guardar_formato_peer_at2,
    integracion_numerica,
    leer_ascii_acelerograma,
)
from reporte_pdf_acel import generar_pdf_completo


RUTA_UI = DIR_SRC / "ui" / "app_acel_rsa.ui"


class VentanaAcelRSA(QMainWindow):
    """Ventana única de revisión de lotes .EVT/.mseed y análisis acelerográfico."""

    def __init__(self) -> None:
        super().__init__()
        uic.loadUi(str(RUTA_UI), self)
        ruta_icono = DIR_SRC.parent.parent / "iconos" / "acel_rsa.ico"
        if ruta_icono.is_file():
            self.setWindowIcon(QIcon(str(ruta_icono)))

        # Estado del lote y del evento activo
        self.items_lote: List[ItemLoteEVT] = []
        self.carpeta_raiz_lote: Optional[Path] = None
        self.nodos_archivo_por_idx: Dict[int, QTreeWidgetItem] = {}
        self.nodos_carpeta_por_ruta: Dict[Path, QTreeWidgetItem] = {}
        self.indice_actual: int = -1
        self.registro_evt: Optional[RegistroEVT] = None
        self.stream_mseed: Optional[Stream] = None
        self.ruta_actual: Optional[Path] = None

        self.tiempo_actual: np.ndarray = np.array([], dtype=np.float64)
        self.acel_cruda: np.ndarray = np.array([], dtype=np.float64)
        self.acel_proc: np.ndarray = np.array([], dtype=np.float64)
        self.vel_proc: np.ndarray = np.array([], dtype=np.float64)
        self.desp_proc: np.ndarray = np.array([], dtype=np.float64)
        self.fs_actual: float = 100.0
        self.metricas_actuales: Optional[MetricasAcelerograma] = None
        self.fourier_actual: Optional[ResultadoEspectroFourier] = None
        self.espectro_resp_actual: Optional[ResultadoEspectroRespuesta] = None

        self._configurar_visor_matplotlib()
        self._configurar_tabla_eventos()
        self._conectar_senales()
        self._actualizar_controles_correccion()
        self._actualizar_modo_lote(False)
        self._precargar_directorio_dia()
        self.barra_estado.showMessage("Listo. Elija 'Abrir Carpeta (Lote)...' para depurar o 'Abrir Archivo Individual...' para analizar un evento.")

    def _configurar_visor_matplotlib(self) -> None:
        self.figura = Figure(figsize=(8.5, 6.2), dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figura)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.layout_lienzo.addWidget(self.toolbar)
        self.layout_lienzo.addWidget(self.canvas)

        self.lbl_banner_evento.setStyleSheet(
            "background-color: #EEF3F8; border: 1px solid #C5D0DB; "
            "border-radius: 4px; padding: 6px; font-family: Consolas; font-size: 9pt;"
        )
        self.btn_marcar_sismo.setStyleSheet("background-color: #1E7E34; color: white; font-weight: bold; padding: 5px;")
        self.btn_marcar_ruido.setStyleSheet("background-color: #6C757D; color: white; font-weight: bold; padding: 5px;")

    def _configurar_tabla_eventos(self) -> None:
        hdr = self.arbol_eventos.header()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)

    def _precargar_directorio_dia(self) -> None:
        ruta_dia = Path(r"G:\Mi unidad\DIA")
        if ruta_dia.is_dir():
            self.txt_dir_dia.setText(str(ruta_dia))

    def _conectar_senales(self) -> None:
        self.btn_abrir_carpeta.clicked.connect(self.abrir_carpeta_dialogo)
        self.btn_abrir_archivo.clicked.connect(self.abrir_archivo_dialogo)
        self.accion_abrir_carpeta.triggered.connect(self.abrir_carpeta_dialogo)
        self.accion_abrir_archivo.triggered.connect(self.abrir_archivo_dialogo)
        self.accion_abrir_lista.triggered.connect(self.abrir_lista_csv_dialogo)
        self.accion_salir.triggered.connect(self.close)
        self.btn_dir_dia.clicked.connect(self._seleccionar_dir_dia)

        self.arbol_eventos.currentItemChanged.connect(self._al_seleccionar_nodo_arbol)
        self.cmb_filtro_estado.currentIndexChanged.connect(self._aplicar_filtro_tabla)
        self.btn_marcar_sismo.clicked.connect(lambda: self._clasificar_y_avanzar("Sismo"))
        self.btn_marcar_ruido.clicked.connect(lambda: self._clasificar_y_avanzar("Ruido"))

        self.cmb_motor_evt.currentIndexChanged.connect(self._recargar_evento_actual)
        self.cmb_unidad.currentIndexChanged.connect(self._reprocesar_canal_actual)
        self.cmb_canal.currentIndexChanged.connect(self._reprocesar_canal_actual)
        self.cmb_linea_base.currentIndexChanged.connect(self._al_cambiar_metodo_correccion)
        self.spin_amortiguamiento.valueChanged.connect(self._recalcular_y_dibujar)
        self.spin_pre_evento.valueChanged.connect(self._recalcular_y_dibujar)
        self.spin_fcorte_boore.valueChanged.connect(self._recalcular_y_dibujar)

        self.rb_vista_trazas.toggled.connect(self._dibujar_vista_activa)
        self.rb_vista_series.toggled.connect(self._dibujar_vista_activa)
        self.rb_vista_espectros.toggled.connect(self._dibujar_vista_activa)

        # Salidas estándar
        self.btn_exportar_mseed.clicked.connect(self.exportar_mseed_aceptados)
        self.btn_exportar_resumen_csv.clicked.connect(self.exportar_resumen_csv)
        self.btn_exportar_series.clicked.connect(self.exportar_series_texto)
        self.btn_exportar_espectro.clicked.connect(self.exportar_espectro_texto)
        self.btn_exportar_at2.clicked.connect(self.exportar_peer_at2)
        self.btn_pdf_completo.clicked.connect(self.generar_reporte_pdf_completo)

        # Menú Herramientas y Ayuda
        self.accion_ver_hdr.triggered.connect(self.mostrar_visor_hdr)
        self.accion_exportar_kw2asc.triggered.connect(lambda: self._exportar_kinemetrics("kw2asc"))
        self.accion_exportar_kw2cnts.triggered.connect(lambda: self._exportar_kinemetrics("kw2cnts"))
        self.accion_manual_uso.triggered.connect(self.mostrar_manual_ayuda)
        self.accion_acerca_de.triggered.connect(self.mostrar_acerca_de)

    def _motor_seleccionado(self) -> str:
        return "obspy" if self.cmb_motor_evt.currentIndex() == 1 else "kw_re"

    def _directorio_dia_activo(self) -> Optional[Path]:
        txt = self.txt_dir_dia.text().strip()
        if txt and Path(txt).is_dir():
            return Path(txt)
        return None

    def _actualizar_modo_lote(self, es_lote: bool, nombre_lote: str = "") -> None:
        """Muestra la sección de depuración de lote únicamente cuando se abrió una carpeta o lista."""
        self.grp_lote.setVisible(es_lote)
        self.btn_exportar_resumen_csv.setVisible(es_lote)
        if es_lote:
            titulo = f"2. Lote ({nombre_lote}) — Clasificar Sismo o Ruido" if nombre_lote else "2. Lote — Clasificar Sismo o Ruido"
            self.grp_lote.setTitle(titulo)
            self.btn_exportar_mseed.setText("MiniSEED (Solo Sismos)")
        else:
            self.btn_exportar_mseed.setText("Exportar MiniSEED")

    def _actualizar_controles_correccion(self) -> None:
        es_boore = "boore" in self.cmb_linea_base.currentText().lower()
        self.lbl_pre_evento.setVisible(es_boore)
        self.spin_pre_evento.setVisible(es_boore)
        self.lbl_fcorte.setVisible(es_boore)
        self.spin_fcorte_boore.setVisible(es_boore)

    def _al_cambiar_metodo_correccion(self) -> None:
        self._actualizar_controles_correccion()
        self._recalcular_y_dibujar()

    def _seleccionar_dir_dia(self) -> None:
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta catálogo DIA/", self.txt_dir_dia.text() or str(DIR_SRC.parent))
        if carpeta:
            self.txt_dir_dia.setText(carpeta)

    # ------------------------------------------------------------------
    # 1. APERTURA DIRECTA (CARPETA / ARCHIVO / LISTA CSV)
    # ------------------------------------------------------------------
    def abrir_archivo_dialogo(self) -> None:
        base_ini = str(self.ruta_actual.parent) if self.ruta_actual else str(DIR_SRC.parent)
        ruta_str, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir acelerograma (.EVT o texto ASCII)",
            base_ini,
            "Archivos Kinemetrics EVT (*.EVT *.evt);;Texto ASCII (*.001 *.002 *.003 *.1g1 *.2g2 *.3g3 *.txt *.csv);;Todos (*.*)",
        )
        if ruta_str:
            self.cargar_archivo_unico(Path(ruta_str))

    def abrir_carpeta_dialogo(self) -> None:
        base_ini = str(self.ruta_actual.parent) if self.ruta_actual else str(DIR_SRC.parent)
        carpeta = QFileDialog.getExistingDirectory(self, "Abrir carpeta de archivos .EVT", base_ini)
        if not carpeta:
            return
        ruta_c = Path(carpeta)

        progreso = QProgressDialog("Buscando archivos .EVT en subcarpetas...", "Cancelar", 0, 0, self)
        progreso.setWindowTitle(f"Escaneando lote: {ruta_c.name}")
        progreso.setWindowModality(Qt.WindowModal)
        progreso.setMinimumDuration(0)
        progreso.setValue(0)
        QApplication.processEvents()

        def _al_avanzar(actual: int, total: int, etiqueta: str) -> bool:
            if progreso.maximum() != total:
                progreso.setMaximum(max(1, total))
            progreso.setValue(actual)
            progreso.setLabelText(f"Procesando {actual} / {total}: {etiqueta}")
            self.barra_estado.showMessage(f"Escaneando {actual}/{total}: {etiqueta}")
            QApplication.processEvents()
            return not progreso.wasCanceled()

        try:
            items, total, dups = escanear_carpeta_evt(
                ruta_c,
                deduplicar_sha1=True,
                motor=self._motor_seleccionado(),
                directorio_dia=self._directorio_dia_activo(),
                callback_progreso=_al_avanzar,
            )
        finally:
            progreso.close()

        self._actualizar_modo_lote(True, ruta_c.name)
        self.carpeta_raiz_lote = ruta_c
        self._cargar_items_en_tabla(items)
        self.barra_estado.showMessage(
            f"Modo Lote ({ruta_c.name}): {len(items)} archivo(s) únicos de {total} ({dups} copias repetidas omitidas)."
        )

    def abrir_lista_csv_dialogo(self) -> None:
        base_ini = str(self.ruta_actual.parent) if self.ruta_actual else str(DIR_SRC.parent)
        ruta_csv, _ = QFileDialog.getOpenFileName(self, "Abrir lista CSV de .EVT", base_ini, "CSV (*.csv)")
        if not ruta_csv:
            return
        ruta_p = Path(ruta_csv)
        items = cargar_lista_csv_evt(
            ruta_p,
            motor=self._motor_seleccionado(),
            directorio_dia=self._directorio_dia_activo(),
        )
        self._actualizar_modo_lote(True, ruta_p.name)
        self.carpeta_raiz_lote = None
        self._cargar_items_en_tabla(items)
        self.barra_estado.showMessage(f"Modo Lote (CSV): {len(items)} archivo(s).")

    def cargar_archivo_unico(self, ruta: Path) -> None:
        """Carga un archivo individual (.EVT, .mseed o ASCII) en modo individual limpio (oculta panel de lote)."""
        self._actualizar_modo_lote(False)
        motor = self._motor_seleccionado()
        dir_dia = self._directorio_dia_activo()
        log_prev = cargar_log_carpeta(ruta.parent).get(ruta.name, {})
        item = ItemLoteEVT(
            ruta=ruta,
            tamano_bytes=ruta.stat().st_size if ruta.is_file() else 0,
            estacion_sugerida=sugerir_estacion_desde_ruta(ruta),
            estado_revision=log_prev.get("estado_revision") or "Pendiente",
            fecha_revision=log_prev.get("fecha_revision", ""),
        )
        if ruta.suffix.lower() == ".evt":
            try:
                reg = leer_evt(ruta, motor=motor)
                item.estacion_homologada = normalizar_codigo_estacion_evt(reg.station_id) or item.estacion_sugerida
                item.numero_serie = str(reg.numero_serie)
                dt_ok, aviso = corregir_tiempo_reset_1980(reg.tiempo_inicio, ruta)
                item.fecha_inicio = dt_ok
                item.aviso_reset_1980 = aviso
                if dir_dia:
                    item.match_catalogo, item.tipo_catalogo, _ = buscar_evento_en_directorio_dia(dt_ok, dir_dia)
            except Exception as exc:
                item.estado_revision = "Error"
                item.error = str(exc)
        else:
            item.estacion_homologada = item.estacion_sugerida or ruta.stem[:4].upper()
        self._cargar_items_en_tabla([item])

    def _cargar_items_en_tabla(self, items: List[ItemLoteEVT]) -> None:
        """Construye el árbol jerárquico de carpetas -> archivos .EVT con contadores por carpeta."""
        self.items_lote = items
        self.nodos_archivo_por_idx.clear()
        self.nodos_carpeta_por_ruta.clear()

        self.arbol_eventos.blockSignals(True)
        self.arbol_eventos.clear()

        fuente_carpeta = QFont()
        fuente_carpeta.setBold(True)

        def _obtener_nodo_carpeta(carpeta: Path) -> QTreeWidgetItem:
            if carpeta in self.nodos_carpeta_por_ruta:
                return self.nodos_carpeta_por_ruta[carpeta]
            if self.carpeta_raiz_lote is not None:
                try:
                    rel = carpeta.relative_to(self.carpeta_raiz_lote)
                    partes = rel.parts
                except ValueError:
                    partes = ()
                if partes:
                    padre = _obtener_nodo_carpeta(carpeta.parent)
                    etiqueta = carpeta.name
                    nodo = QTreeWidgetItem(padre, [etiqueta, "", "", ""])
                else:
                    nodo = QTreeWidgetItem(self.arbol_eventos, [carpeta.name, "", "", ""])
            else:
                nodo = QTreeWidgetItem(self.arbol_eventos, [str(carpeta), "", "", ""])
            nodo.setFont(0, fuente_carpeta)
            nodo.setData(0, Qt.UserRole, None)  # Nodo de carpeta (no archivo)
            self.nodos_carpeta_por_ruta[carpeta] = nodo
            return nodo

        for idx, it in enumerate(items):
            nodo_padre = _obtener_nodo_carpeta(it.ruta.parent)
            nodo_archivo = QTreeWidgetItem(nodo_padre, [it.ruta.name, it.estado_revision, it.estacion_homologada or "-", it.match_catalogo or "-"])
            nodo_archivo.setData(0, Qt.UserRole, idx)
            self.nodos_archivo_por_idx[idx] = nodo_archivo
            self._refrescar_fila_tabla(idx, it)

        self._refrescar_resumenes_carpetas()
        self.arbol_eventos.expandAll()
        self.arbol_eventos.blockSignals(False)
        self._actualizar_barra_progreso()
        self._aplicar_filtro_tabla()

        if items:
            primer_pend = next((i for i, it in enumerate(items) if it.estado_revision == "Pendiente"), 0)
            nodo_ini = self.nodos_archivo_por_idx.get(primer_pend)
            if nodo_ini is not None:
                self.arbol_eventos.setCurrentItem(nodo_ini)
            self._abrir_evento_en_indice(primer_pend)
        else:
            self.indice_actual = -1
            self.lbl_banner_evento.setText("No se encontraron archivos .EVT en la carpeta seleccionada.")
            self.figura.clear()
            self.canvas.draw()

    def _refrescar_fila_tabla(self, idx: int, it: ItemLoteEVT) -> None:
        nodo = self.nodos_archivo_por_idx.get(idx)
        if nodo is None:
            return
        nodo.setText(0, it.ruta.name)
        nodo.setText(1, it.estado_revision)
        nodo.setText(2, it.estacion_homologada or "-")
        nodo.setText(3, it.match_catalogo or "-")
        color_map = {
            "Sismo": QColor("#D4EDDA"),
            "Ruido": QColor("#E9ECEF"),
            "Error": QColor("#F8D7DA"),
        }
        fondo = color_map.get(it.estado_revision, QColor("#FFFFFF"))
        for col in range(4):
            nodo.setBackground(col, fondo)

    def _refrescar_resumenes_carpetas(self) -> None:
        """Actualiza el resumen [P/S/R] en cada nodo de carpeta según sus .EVT hijos."""
        conteos: Dict[Path, List[int]] = {}
        for it in self.items_lote:
            carpeta = it.ruta.parent
            c = conteos.setdefault(carpeta, [0, 0, 0])  # [pend, sismo, ruido]
            if it.estado_revision == "Pendiente":
                c[0] += 1
            elif it.estado_revision == "Sismo":
                c[1] += 1
            elif it.estado_revision == "Ruido":
                c[2] += 1
        for carpeta, nodo in self.nodos_carpeta_por_ruta.items():
            if carpeta in conteos:
                p, s, r = conteos[carpeta]
                nodo.setText(1, f"P:{p} S:{s} R:{r}")
                tiene_log = (carpeta / NOMBRE_LOG_CARPETA).is_file()
                nodo.setText(3, "CSV OK" if tiene_log else "")

    def _aplicar_filtro_tabla(self) -> None:
        filtro = self.cmb_filtro_estado.currentText()
        for idx, it in enumerate(self.items_lote):
            nodo = self.nodos_archivo_por_idx.get(idx)
            if nodo is None:
                continue
            if filtro == "Solo Pendientes":
                ocultar = it.estado_revision != "Pendiente"
            elif filtro == "Solo Sismos":
                ocultar = it.estado_revision != "Sismo"
            elif filtro == "Solo Ruido":
                ocultar = it.estado_revision != "Ruido"
            else:
                ocultar = False
            nodo.setHidden(ocultar)

        # Ocultar carpetas que no tengan ningún hijo visible bajo el filtro activo
        def _visibilidad_carpeta(nodo: QTreeWidgetItem) -> bool:
            tiene_visible = False
            for j in range(nodo.childCount()):
                hijo = nodo.child(j)
                if hijo.data(0, Qt.UserRole) is None:
                    if _visibilidad_carpeta(hijo):
                        tiene_visible = True
                elif not hijo.isHidden():
                    tiene_visible = True
            nodo.setHidden(not tiene_visible)
            return tiene_visible

        for top_i in range(self.arbol_eventos.topLevelItemCount()):
            _visibilidad_carpeta(self.arbol_eventos.topLevelItem(top_i))

    def _actualizar_barra_progreso(self) -> None:
        total = len(self.items_lote)
        n_pend = sum(1 for it in self.items_lote if it.estado_revision == "Pendiente")
        n_sismo = sum(1 for it in self.items_lote if it.estado_revision == "Sismo")
        n_ruido = sum(1 for it in self.items_lote if it.estado_revision == "Ruido")
        revisados = total - n_pend
        self.barra_progreso.setMaximum(max(1, total))
        self.barra_progreso.setValue(revisados)
        self.barra_progreso.setFormat(f"Depurados: {revisados} / {total}")
        self.lbl_contadores.setText(f"Pend: {n_pend} | Sismo: {n_sismo} | Ruido: {n_ruido}")

    def _al_seleccionar_nodo_arbol(self, nodo_actual: Optional[QTreeWidgetItem], _nodo_ant: Optional[QTreeWidgetItem]) -> None:
        if nodo_actual is None:
            return
        idx = nodo_actual.data(0, Qt.UserRole)
        if idx is not None and 0 <= int(idx) < len(self.items_lote) and int(idx) != self.indice_actual:
            self._abrir_evento_en_indice(int(idx))

    def _clasificar_y_avanzar(self, estado: str) -> None:
        if not (0 <= self.indice_actual < len(self.items_lote)):
            return
        it = self.items_lote[self.indice_actual]
        it.estado_revision = estado
        it.fecha_revision = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            ruta_log = guardar_item_en_log_carpeta(it)
            aviso_log = f" (guardado en {ruta_log.name})"
        except Exception as exc:
            aviso_log = f" (aviso log: {exc})"

        self._refrescar_fila_tabla(self.indice_actual, it)
        self._refrescar_resumenes_carpetas()
        self._actualizar_barra_progreso()
        self._aplicar_filtro_tabla()

        for nxt in range(self.indice_actual + 1, len(self.items_lote)):
            if self.items_lote[nxt].estado_revision == "Pendiente":
                nodo_nxt = self.nodos_archivo_por_idx.get(nxt)
                if nodo_nxt is not None:
                    self.arbol_eventos.setCurrentItem(nodo_nxt)
                self._abrir_evento_en_indice(nxt)
                self.barra_estado.showMessage(f"{it.ruta.name} -> {estado}{aviso_log}")
                return
        self.barra_estado.showMessage(f"{it.ruta.name} -> {estado}{aviso_log}. ¡Depuración del lote completada!")

    # ------------------------------------------------------------------
    # 2. LECTURA Y PROCESAMIENTO DEL EVENTO ACTIVO
    # ------------------------------------------------------------------
    def _recargar_evento_actual(self) -> None:
        if 0 <= self.indice_actual < len(self.items_lote):
            self._abrir_evento_en_indice(self.indice_actual)

    def _abrir_evento_en_indice(self, idx: int) -> None:
        self.indice_actual = idx
        it = self.items_lote[idx]
        ruta = it.ruta
        self.ruta_actual = ruta
        self.registro_evt = None
        self.stream_mseed = None
        gc.collect()

        self.cmb_canal.blockSignals(True)
        self.cmb_canal.clear()
        try:
            ext = ruta.suffix.lower()
            if ext == ".evt":
                self.registro_evt = leer_evt(ruta, motor=self._motor_seleccionado())
                self.fs_actual = self.registro_evt.frecuencia_muestreo
                for num_ch in self.registro_evt.canales_seleccionados:
                    ch = self.registro_evt.canales[num_ch]
                    self.cmb_canal.addItem(f"Ch {num_ch} ({ch.chan_id})", num_ch)
            elif ext == ".mseed":
                self.stream_mseed = obspy_read(str(ruta), format="MSEED")
                self.fs_actual = float(self.stream_mseed[0].stats.sampling_rate) if len(self.stream_mseed) else 100.0
                for i, tr in enumerate(self.stream_mseed):
                    self.cmb_canal.addItem(f"{tr.stats.station}.{tr.stats.channel}", i)
            else:
                t, a, fs = leer_ascii_acelerograma(ruta, fs_por_defecto=100.0)
                self.tiempo_actual = t
                self.acel_cruda = a
                self.fs_actual = fs
                self.cmb_canal.addItem(f"Texto ({ext})", 0)

            self.cmb_canal.blockSignals(False)
            self._extraer_canal_activo()
            self._recalcular_y_dibujar()
        except Exception as exc:
            self.cmb_canal.blockSignals(False)
            it.estado_revision = "Error"
            it.error = str(exc)
            self._refrescar_fila_tabla(idx, it)
            self.lbl_banner_evento.setText(f"ERROR leyendo {ruta.name}: {exc}")
            self.figura.clear()
            self.canvas.draw()

    def _extraer_canal_activo(self) -> None:
        if self.registro_evt is not None:
            num_ch = self.cmb_canal.currentData()
            if num_ch is None or int(num_ch) not in self.registro_evt.canales:
                self.acel_cruda = np.array([], dtype=np.float64)
                return
            ch = self.registro_evt.canales[int(num_ch)]
            self.tiempo_actual = self.registro_evt.vector_tiempo()
            self.acel_cruda = ch.obtener_en_unidades(
                unidad=self.cmb_unidad.currentText(),
                bits_ad=self.registro_evt.bits_ad,
                gravedad_gal=GRAVEDAD_CUENCA_GAL,
            )
            self.fs_actual = self.registro_evt.frecuencia_muestreo
        elif self.stream_mseed is not None and len(self.stream_mseed) > 0:
            idx_tr = int(self.cmb_canal.currentData() or 0)
            tr = self.stream_mseed[idx_tr]
            self.fs_actual = float(tr.stats.sampling_rate)
            self.tiempo_actual = np.arange(tr.stats.npts, dtype=np.float64) / self.fs_actual
            self.acel_cruda = np.asarray(tr.data, dtype=np.float64)

    def _reprocesar_canal_actual(self) -> None:
        self._extraer_canal_activo()
        self._recalcular_y_dibujar()

    def _recalcular_y_dibujar(self) -> None:
        if self.acel_cruda.size == 0 or self.fs_actual <= 0:
            return
        dt = 1.0 / float(self.fs_actual)
        a_trab = self.acel_cruda.copy()
        lb = self.cmb_linea_base.currentText().lower()

        if "estándar" in lb or "spline" in lb:
            a_proc, v_proc, d_proc = corregir_linea_base_spline_rsa(a_trab, dt, ventana_spline_s=2.5)
        elif "boore" in lb:
            a_proc, v_proc, d_proc = corregir_linea_base_boore(
                a_trab, dt,
                pre_evento_s=float(self.spin_pre_evento.value()),
                f_corte_inf_hz=float(self.spin_fcorte_boore.value()),
                orden=4,
            )
        else:
            a_proc = a_trab
            _, v_proc = integracion_numerica(a_proc, dt)
            _, d_proc = integracion_numerica(v_proc, dt)

        self.acel_proc = a_proc
        self.vel_proc = v_proc
        self.desp_proc = d_proc
        unidad = self.cmb_unidad.currentText()
        self.metricas_actuales = calcular_metricas_acelerograma(
            a_proc, v_proc, d_proc, dt, unidad_acel=unidad, gravedad_gal=GRAVEDAD_CUENCA_GAL
        )
        self.fourier_actual = espectro_fourier(a_proc, self.fs_actual)
        self.espectro_resp_actual = espectro_respuesta_newmark(
            a_proc, dt, amortiguamiento=float(self.spin_amortiguamiento.value()) / 100.0,
            t_min=0.05, t_max=3.0, dt_periodo=0.05,
        )

        self._actualizar_banner()
        self._dibujar_vista_activa()

    def _actualizar_banner(self) -> None:
        m = self.metricas_actuales
        f = self.fourier_actual
        er = self.espectro_resp_actual
        if m is None or f is None or er is None:
            return
        it = self.items_lote[self.indice_actual] if 0 <= self.indice_actual < len(self.items_lote) else None
        est = it.estacion_homologada if it else "-"
        fecha = it.fecha_inicio.strftime("%Y-%m-%d %H:%M:%S") if (it and it.fecha_inicio) else "-"
        match = it.match_catalogo if (it and it.match_catalogo) else "Sin catálogo"
        linea1 = f"Est: {est} | Archivo: {self.ruta_actual.name if self.ruta_actual else '-'} | Inicio: {fecha} | Catálogo: {match}"
        linea2 = (
            f"PGA: {m.pga:.3f} {m.unidad_acel} | PGV: {m.pgv:.3f} {m.unidad_vel} | "
            f"PGD: {m.pgd:.4f} {m.unidad_desp} | Arias: {m.intensidad_arias_ms:.5f} m/s | "
            f"D5-95: {m.duracion_d5_95_s:.2f} s | f_dom: {f.frecuencia_predominante_hz:.2f} Hz | "
            f"Sa_max: {er.sa_max:.3f} (T={er.periodo_sa_max_s:.2f} s)"
        )
        self.lbl_banner_evento.setText(f"{linea1}\n{linea2}")

    def _dibujar_vista_activa(self) -> None:
        if self.acel_proc.size == 0 or self.metricas_actuales is None:
            return
        self.figura.clear()
        m = self.metricas_actuales

        if self.rb_vista_trazas.isChecked():
            # Vista 1: Todas las componentes disponibles para verificación visual Sismo vs Ruido
            if self.registro_evt is not None and self.registro_evt.canales_seleccionados:
                chs = [self.registro_evt.canales[c] for c in self.registro_evt.canales_seleccionados if c in self.registro_evt.canales]
                t = self.registro_evt.vector_tiempo()
                n_ax = len(chs)
                for idx, ch in enumerate(chs, start=1):
                    ax = self.figura.add_subplot(n_ax, 1, idx)
                    y = ch.obtener_en_unidades(self.cmb_unidad.currentText(), bits_ad=self.registro_evt.bits_ad, gravedad_gal=GRAVEDAD_CUENCA_GAL)
                    y = y - float(np.mean(y)) if y.size else y
                    ax.plot(t, y, color="#0B4F6C", linewidth=0.8)
                    ax.set_ylabel(f"Ch{ch.numero_canal} ({ch.chan_id})", fontsize=8.5)
                    ax.grid(True, linestyle="--", alpha=0.4)
                    if idx == 1:
                        ax.set_title(f"Verificación Visual — {self.ruta_actual.name} ({self.cmb_unidad.currentText()}, sin DC)", fontsize=10, fontweight="bold")
                    if idx == n_ax:
                        ax.set_xlabel("Tiempo (s)", fontsize=9)
            elif self.stream_mseed is not None and len(self.stream_mseed) > 0:
                n_ax = len(self.stream_mseed)
                for idx, tr in enumerate(self.stream_mseed, start=1):
                    ax = self.figura.add_subplot(n_ax, 1, idx)
                    t = np.arange(tr.stats.npts) / float(tr.stats.sampling_rate)
                    ax.plot(t, tr.data, color="#0B4F6C", linewidth=0.8)
                    ax.set_ylabel(tr.stats.channel, fontsize=8.5)
                    ax.grid(True, linestyle="--", alpha=0.4)
                    if idx == 1:
                        ax.set_title(f"Verificación Visual — {self.ruta_actual.name}", fontsize=10, fontweight="bold")
                    if idx == n_ax:
                        ax.set_xlabel("Tiempo (s)", fontsize=9)
            else:
                ax = self.figura.add_subplot(1, 1, 1)
                ax.plot(self.tiempo_actual, self.acel_proc, color="#0B4F6C", linewidth=0.85)
                ax.set_xlabel("Tiempo (s)")
                ax.set_ylabel(m.unidad_acel)
                ax.grid(True, linestyle="--", alpha=0.4)

        elif self.rb_vista_series.isChecked():
            # Vista 2: Aceleración, Velocidad y Desplazamiento corregidos
            ax1 = self.figura.add_subplot(3, 1, 1)
            ax1.plot(self.tiempo_actual, self.acel_proc, color="#0B4F6C", linewidth=0.85)
            ax1.set_ylabel(f"Acel ({m.unidad_acel})", fontsize=8.5)
            ax1.set_title(f"{self.ruta_actual.name} — {self.cmb_canal.currentText()}", fontsize=10, fontweight="bold")
            ax1.grid(True, linestyle="--", alpha=0.4)

            ax2 = self.figura.add_subplot(3, 1, 2, sharex=ax1)
            ax2.plot(self.tiempo_actual, self.vel_proc, color="#1B7F5C", linewidth=0.85)
            ax2.set_ylabel(f"Vel ({m.unidad_vel})", fontsize=8.5)
            ax2.grid(True, linestyle="--", alpha=0.4)

            ax3 = self.figura.add_subplot(3, 1, 3, sharex=ax1)
            ax3.plot(self.tiempo_actual, self.desp_proc, color="#A83232", linewidth=0.85)
            ax3.set_ylabel(f"Desp ({m.unidad_desp})", fontsize=8.5)
            ax3.set_xlabel("Tiempo (s)", fontsize=9)
            ax3.grid(True, linestyle="--", alpha=0.4)

        else:
            # Vista 3: Fourier + Espectro de Respuesta en Período (s) y Frecuencia (Hz)
            f = self.fourier_actual
            er = self.espectro_resp_actual
            if f and er:
                gs = self.figura.add_gridspec(2, 2)
                ax1 = self.figura.add_subplot(gs[0, :])
                ax1.plot(f.frecuencias_hz, f.amplitud_p1, color="#0B4F6C", linewidth=1.0)
                ax1.set_title(f"Espectro de Amplitud de Fourier | f_dom = {f.frecuencia_predominante_hz:.2f} Hz", fontsize=9.5, fontweight="bold")
                ax1.set_xlabel("Frecuencia (Hz)", fontsize=8.5)
                ax1.set_ylabel("|P1(f)|", fontsize=8.5)
                ax1.grid(True, linestyle="--", alpha=0.4)

                ax2 = self.figura.add_subplot(gs[1, 0])
                ax2.plot(er.periodos_s, er.sa, color="#0B4F6C", linewidth=1.3, label="Sa")
                ax2.plot(er.periodos_s, er.spa, color="#D9534F", linewidth=1.0, linestyle="--", label="Spa")
                ax2.set_title(f"Espectro de Respuesta — Período (ζ={er.amortiguamiento*100:.1f}%)", fontsize=9.5, fontweight="bold")
                ax2.set_xlabel("Período T (s)", fontsize=8.5)
                ax2.set_ylabel(f"Aceleración ({m.unidad_acel})", fontsize=8.5)
                ax2.legend(fontsize=8)
                ax2.grid(True, linestyle="--", alpha=0.4)

                frec_resp = 1.0 / np.maximum(er.periodos_s, 1e-6)
                orden_f = np.argsort(frec_resp)
                ax3 = self.figura.add_subplot(gs[1, 1])
                ax3.plot(frec_resp[orden_f], er.sa[orden_f], color="#0B4F6C", linewidth=1.3, label="Sa")
                ax3.plot(frec_resp[orden_f], er.spa[orden_f], color="#D9534F", linewidth=1.0, linestyle="--", label="Spa")
                ax3.set_title(f"Espectro de Respuesta — Frecuencia (ζ={er.amortiguamiento*100:.1f}%)", fontsize=9.5, fontweight="bold")
                ax3.set_xlabel("Frecuencia f = 1/T (Hz)", fontsize=8.5)
                ax3.set_ylabel(f"Aceleración ({m.unidad_acel})", fontsize=8.5)
                ax3.legend(fontsize=8)
                ax3.grid(True, linestyle="--", alpha=0.4)

        self.figura.tight_layout()
        self.canvas.draw()

    # ------------------------------------------------------------------
    # 3. SALIDAS ESTÁNDAR (MINISEED ATÓMICO, CSV/TXT, PEER .AT2, PDF)
    # ------------------------------------------------------------------
    def _construir_metadatos_pdf(self) -> Dict[str, str]:
        lb = self.cmb_linea_base.currentText().lower()
        if "estándar" in lb or "spline" in lb:
            detalle_corr = "Estándar RSA (Spline orden 5, 2.50 s, sin filtro)"
        elif "boore" in lb:
            detalle_corr = (
                f"Boore & Bommer (pre-ev {self.spin_pre_evento.value():.1f} s, "
                f"fc={self.spin_fcorte_boore.value():.3f} Hz, ord 4 acausal)"
            )
        else:
            detalle_corr = "Ninguna (señal cruda)"

        meta: Dict[str, str] = {
            "Archivo": self.ruta_actual.name if self.ruta_actual else "-",
            "Canal": self.cmb_canal.currentText(),
            "Corrección Línea Base": detalle_corr,
        }
        if self.registro_evt is not None:
            r = self.registro_evt
            meta.update(
                {
                    "Estación": f"{normalizar_codigo_estacion_evt(r.station_id)} ({r.station_id}, S/N {r.numero_serie})",
                    "Instrumento": r.instrumento,
                    "Ubicación": r.comentario or "-",
                    "Coordenadas": f"{r.latitud:.5f}, {r.longitud:.5f} ({r.elevacion_m:.0f} m)",
                    "Inicio Evento": r.tiempo_inicio.strftime("%Y-%m-%d %H:%M:%S"),
                    "Frecuencia / Duración": f"{r.frecuencia_muestreo:.0f} Hz / {r.duracion_seg:.1f} s",
                }
            )
        return meta

    def exportar_mseed_aceptados(self) -> None:
        """Exporta a MiniSEED atómico (reclen=512) todos los eventos marcados como 'Sismo' (o el actual)."""
        aceptados = [it for it in self.items_lote if it.estado_revision == "Sismo" and it.ruta.suffix.lower() == ".evt"]
        if not aceptados and 0 <= self.indice_actual < len(self.items_lote):
            actual = self.items_lote[self.indice_actual]
            if actual.ruta.suffix.lower() == ".evt":
                aceptados = [actual]

        if not aceptados:
            QMessageBox.information(self, "Sin eventos .EVT", "Marque al menos un .EVT como 'Sismo' (tecla A) para exportar a MiniSEED.")
            return

        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta destino para archivos MiniSEED (.mseed)", str(DIR_SRC.parent))
        if not carpeta:
            return
        dir_dest = Path(carpeta)
        motor = self._motor_seleccionado()
        escritos = 0

        progreso = QProgressDialog("Exportando archivos MiniSEED...", "Cancelar", 0, len(aceptados), self)
        progreso.setWindowTitle("Exportando MiniSEED")
        progreso.setWindowModality(Qt.WindowModal)
        progreso.setMinimumDuration(0)

        try:
            for idx_e, it in enumerate(aceptados, start=1):
                if progreso.wasCanceled():
                    break
                progreso.setValue(idx_e - 1)
                progreso.setLabelText(f"Convirtiendo {idx_e} / {len(aceptados)}: {it.ruta.name}")
                QApplication.processEvents()
                try:
                    reg = leer_evt(it.ruta, motor=motor)
                    st = registro_evt_a_stream(reg, en_unidades_fisicas_ms2=False)
                    est = it.estacion_homologada or normalizar_codigo_estacion_evt(reg.station_id) or "RSA"
                    dt_ok = it.fecha_inicio or reg.tiempo_inicio
                    nombre_ms = f"{est}_{dt_ok.strftime('%Y%m%d_%H%M%S')}.mseed"
                    destino = dir_dest / nombre_ms
                    enc = escribir_mseed_atomico(st, destino)
                    it.ruta_mseed_exportado = str(destino)
                    it.encoding_mseed = enc
                    guardar_item_en_log_carpeta(it)
                    escritos += 1
                except Exception as exc:
                    it.error = f"Error MiniSEED: {exc}"
            progreso.setValue(len(aceptados))
        finally:
            progreso.close()

        self.barra_estado.showMessage(f"Exportados {escritos}/{len(aceptados)} MiniSEED atómicos (reclen=512) en {dir_dest}")
        QMessageBox.information(self, "MiniSEED exportados", f"Se exportaron {escritos} archivo(s) MiniSEED en:\n{dir_dest}")

    def _nombre_base_estandar(self) -> str:
        """
        Genera el nombre estándar RSA `<ESTACION>_AAAAMMDD_hhmmss` (o `AAAAMMDD_hhmmss`
        si no hay estación) usando directamente la fecha/hora de la metadata del evento.
        """
        est = ""
        dt_ev = None
        if 0 <= self.indice_actual < len(self.items_lote):
            it = self.items_lote[self.indice_actual]
            est = (it.estacion_homologada or "").strip().upper()
            dt_ev = it.fecha_inicio
        if dt_ev is None and self.registro_evt is not None:
            dt_ev = self.registro_evt.tiempo_inicio
            if not est:
                est = normalizar_codigo_estacion_evt(self.registro_evt.station_id)
        if dt_ev is None and self.stream_mseed is not None and len(self.stream_mseed) > 0:
            dt_ev = self.stream_mseed[0].stats.starttime.datetime
            if not est:
                est = str(self.stream_mseed[0].stats.station).strip().upper()

        ts = dt_ev.strftime("%Y%m%d_%H%M%S") if dt_ev is not None else datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{est}_{ts}" if est else ts

    def exportar_resumen_csv(self) -> None:
        if not self.items_lote:
            QMessageBox.information(self, "Sin lote", "Primero cargue un archivo o carpeta.")
            return
        nombre_def = (
            f"resumen_lote_{self.carpeta_raiz_lote.name}.csv"
            if self.carpeta_raiz_lote is not None
            else "resumen_lote_evt.csv"
        )
        ruta_out, _ = QFileDialog.getSaveFileName(self, "Guardar resumen de lote (CSV)", nombre_def, "CSV Estándar (*.csv)")
        if not ruta_out:
            return
        exportar_resumen_lote_csv(self.items_lote, Path(ruta_out))
        self.barra_estado.showMessage(f"Resumen CSV guardado: {ruta_out}")

    def exportar_series_texto(self) -> None:
        if self.acel_proc.size == 0:
            return
        base = self._nombre_base_estandar()
        ruta_out, _ = QFileDialog.getSaveFileName(self, "Exportar series (.csv / .txt)", f"{base}_series.csv", "CSV (*.csv);;Texto (*.txt)")
        if ruta_out:
            guardar_ascii_acelerograma(ruta_out, self.tiempo_actual, self.acel_proc, self.vel_proc, self.desp_proc, self._construir_metadatos_pdf())
            self.barra_estado.showMessage(f"Series exportadas: {ruta_out}")

    def exportar_espectro_texto(self) -> None:
        if self.espectro_resp_actual is None or self.metricas_actuales is None:
            return
        base = self._nombre_base_estandar()
        ruta_out, _ = QFileDialog.getSaveFileName(self, "Exportar espectro (.csv / .txt)", f"{base}_espectro.csv", "CSV (*.csv);;Texto (*.txt)")
        if ruta_out:
            guardar_espectro_texto(ruta_out, self.espectro_resp_actual, self.metricas_actuales.unidad_acel, self._construir_metadatos_pdf())
            self.barra_estado.showMessage(f"Espectro exportado: {ruta_out}")

    def exportar_peer_at2(self) -> None:
        if self.acel_proc.size == 0 or self.fs_actual <= 0:
            return
        base = self._nombre_base_estandar()
        ruta_out, _ = QFileDialog.getSaveFileName(self, "Exportar PEER (.AT2)", f"{base}.AT2", "PEER AT2 (*.AT2 *.at2)")
        if not ruta_out:
            return
        u = self.cmb_unidad.currentText().strip().lower()
        acel_g = self.acel_proc / GRAVEDAD_CUENCA_GAL if u == "gal" else (self.acel_proc / (GRAVEDAD_CUENCA_GAL / 100.0) if u == "m/s2" else self.acel_proc)
        est = normalizar_codigo_estacion_evt(self.registro_evt.station_id) if self.registro_evt else base
        fecha = self.registro_evt.tiempo_inicio.strftime("%Y-%m-%d %H:%M:%S") if self.registro_evt else ""
        guardar_formato_peer_at2(ruta_out, acel_g, 1.0 / float(self.fs_actual), estacion=est, fecha_str=fecha, componente=self.cmb_canal.currentText())
        self.barra_estado.showMessage(f"Archivo PEER .AT2 guardado: {ruta_out}")

    def generar_reporte_pdf_completo(self) -> None:
        if self.metricas_actuales is None or self.fourier_actual is None or self.espectro_resp_actual is None:
            return
        base = self._nombre_base_estandar()
        ruta_pdf, _ = QFileDialog.getSaveFileName(self, "Guardar Reporte PDF Completo", f"{base}_rep.pdf", "PDF (*.pdf)")
        if not ruta_pdf:
            return
        generar_pdf_completo(
            ruta_pdf, self.tiempo_actual, self.acel_proc, self.vel_proc, self.desp_proc,
            self.metricas_actuales, self.fourier_actual, self.espectro_resp_actual,
            self._construir_metadatos_pdf(),
        )
        self.barra_estado.showMessage(f"Reporte PDF guardado: {ruta_pdf}")
        QMessageBox.information(self, "Reporte generado", f"Se guardó el reporte PDF completo:\n{ruta_pdf}")

    # ------------------------------------------------------------------
    # 4. HERRAMIENTAS SECUNDARIAS (MENÚ SUPERIOR) Y AYUDA (F1)
    # ------------------------------------------------------------------
    def mostrar_visor_hdr(self) -> None:
        if self.registro_evt is None:
            QMessageBox.information(self, "Sin archivo .EVT", "Seleccione un archivo .EVT para inspeccionar su cabecera .HDR.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Cabecera .HDR — {self.registro_evt.ruta_archivo.name}")
        dlg.resize(780, 600)
        lay = QVBoxLayout(dlg)
        txt = QPlainTextEdit(dlg)
        txt.setReadOnly(True)
        txt.setFont(QFont("Consolas", 9))
        txt.setPlainText(generar_texto_hdr(self.registro_evt, prefijo="KWPHF"))
        lay.addWidget(txt)
        btn = QPushButton("Cerrar", dlg)
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn)
        dlg.exec_()

    def _exportar_kinemetrics(self, modo: str) -> None:
        if self.registro_evt is None:
            QMessageBox.information(self, "Sin archivo .EVT", "Seleccione primero un archivo .EVT.")
            return
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta de salida", str(self.registro_evt.ruta_archivo.parent))
        if not carpeta:
            return
        motor = self._motor_seleccionado()
        if modo == "kw2asc":
            res = exportar_kw2asc(self.registro_evt.ruta_archivo, carpeta, motor=motor)
        else:
            res = exportar_kw2cnts(self.registro_evt.ruta_archivo, carpeta, en_gales=True, motor=motor)
        QMessageBox.information(self, "Exportación Kinemetrics", "Archivos generados:\n" + "\n".join(str(p) for p in res.values()))

    def mostrar_manual_ayuda(self) -> None:
        ruta_manual = DIR_SRC.parent / "MANUAL_DE_USO_ACEL_RSA.md"
        if not ruta_manual.is_file():
            QMessageBox.warning(self, "Manual no encontrado", f"No se encontró:\n{ruta_manual}")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Manual Completo de Uso — Acel-RSA Python")
        dlg.resize(900, 660)
        lay = QVBoxLayout(dlg)
        visor = QTextBrowser(dlg)
        visor.setOpenExternalLinks(True)
        md_txt = ruta_manual.read_text(encoding="utf-8", errors="replace")
        if hasattr(visor, "setMarkdown"):
            visor.setMarkdown(md_txt)
        else:
            visor.setPlainText(md_txt)
        lay.addWidget(visor)
        btn = QPushButton("Cerrar", dlg)
        btn.clicked.connect(dlg.accept)
        lay.addWidget(btn)
        dlg.exec_()

    def mostrar_acerca_de(self) -> None:
        QMessageBox.information(
            self,
            "Acerca de Acel-RSA Python",
            "Acel-RSA Python — Red Sísmica de Alerta (RSA)\n"
            "Universidad de Cuenca\n\n"
            "Revisión visual de lotes .EVT/.mseed (con lector puro Python por\n"
            "ingeniería inversa de KW2ASC32/KW2CNTS32, sin VirtualBox) y análisis\n"
            "acelerográfico con salidas estándar MiniSEED / CSV / PEER .AT2 / PDF.",
        )


def main() -> int:
    app = QApplication(sys.argv)
    ventana = VentanaAcelRSA()
    ventana.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
