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
import os
from pathlib import Path
import sys
from typing import Dict, List, Optional
import numpy as np
from obspy import Stream, read as obspy_read

from PyQt5 import uic
from PyQt5.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QFont, QIcon
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QTextBrowser,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + "/"
    return ""


DIR_SRC = Path(__file__).resolve().parent
ruta_proyecto = extraer_hasta_directorio(str(DIR_SRC), "procesamiento") or str(DIR_SRC.parent.parent)
DIR_LIBRERIAS_PROC = Path(ruta_proyecto) / "src" / "librerias"
DIR_DATOS_PROC = Path(ruta_proyecto) / "datos"
for _ruta_sys in (str(DIR_LIBRERIAS_PROC), str(DIR_DATOS_PROC), str(DIR_SRC)):
    if _ruta_sys not in sys.path:
        sys.path.insert(0, _ruta_sys)

from motores.rsa_kinemetrics_evt import (
    GRAVEDAD_CUENCA_GAL,
    RegistroEVT,
    exportar_kw2asc,
    exportar_kw2cnts,
    generar_texto_hdr,
    leer_evt,
)
from rsa_lote_evt import (
    CARPETAS_EXCLUIDAS_ACEL,
    ItemLoteEVT,
    NOMBRE_CARPETA_REFERENCIA,
    NOMBRE_INDICE_MAESTRO,
    NOMBRE_LOG_CARPETA,
    RUTA_ACEL_DEFECTO,
    ResultadoInsercionDIA,
    actualizar_indice_maestro_incremental,
    analizar_evento,
    buscar_evento_en_directorio_dia,
    cargar_indice_maestro,
    cargar_lista_csv_evt,
    cargar_log_carpeta,
    cargar_referencia_y_externos,
    corregir_tiempo_reset_1980,
    es_ruta_en_referencia,
    escanear_carpeta_evt,
    escribir_mseed_atomico,
    exportar_reporte_insercion_dia_csv,
    exportar_resumen_lote_csv,
    guardar_indice_maestro,
    guardar_item_en_log_carpeta,
    insertar_evt_en_dia,
    leer_traza_y_fft_mseed,
    listar_estaciones_evento_en_dia,
    normalizar_codigo_estacion_evt,
    obtener_coordenadas_estacion,
    obtener_ubicacion_sismo_en_dia,
    recolectar_sismos_pendientes_en_carpeta,
    registro_evt_a_stream,
    reparar_duplicados_huerfanos_carpeta,
    sincronizar_estado_catalogo_dia,
    sugerir_estacion_desde_ruta,
    texto_resumen,
    validar_estructura_por_fecha,
    vincular_seleccion_con_dia,
)
from rsa_acel_dominio import (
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
from rsa_pdf_acelerograma import generar_pdf_completo


RUTA_UI = DIR_SRC.parent / "ui" / "app_acel_rsa.ui"
RUTA_UI_COMPARAR = DIR_SRC.parent / "ui" / "comparar_evento_dia.ui"


class DialogoCompararEventoDIA(QDialog):
    """
    Ventana emergente (`comparar_evento_dia.ui`) para comparar visualmente
    el evento acelerográfico `.EVT` (Tiempo + FFT) frente a cualquier estación
    disponible en el catálogo `DIA/` para ese mismo evento `AAAAMMDD_hhmmss.sis`,
    junto con el mapa del Ecuador mostrando el epicentro (si existe) y las estaciones.
    """

    def __init__(
        self,
        evento_sis: str,
        estaciones_mseed: Dict[str, Path],
        estacion_inicial: str,
        titulo_evt: str,
        tiempo_evt: np.ndarray,
        senal_evt: np.ndarray,
        freqs_evt: np.ndarray,
        fft_evt: np.ndarray,
        unidad_evt: str,
        codigo_estacion_evt: str = "",
        ubicacion_sismo: Optional[Dict[str, object]] = None,
        canales_evt: Optional[Dict[str, tuple]] = None,
        canal_evt_inicial: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI_COMPARAR), self)
        self._evento_sis = evento_sis
        self._estaciones_mseed = estaciones_mseed
        self._titulo_evt = titulo_evt
        self._tiempo_evt = tiempo_evt
        self._senal_evt = senal_evt
        self._freqs_evt = freqs_evt
        self._fft_evt = fft_evt
        self._unidad_evt = unidad_evt
        self._codigo_estacion_evt = codigo_estacion_evt
        self._ubicacion_sismo = ubicacion_sismo
        self._coord_evt = obtener_coordenadas_estacion(codigo_estacion_evt) if codigo_estacion_evt else None
        self._canales_evt: Dict[str, tuple] = dict(canales_evt or {})
        if not self._canales_evt:
            etq_def = canal_evt_inicial or "Canal activo"
            self._canales_evt[etq_def] = (tiempo_evt, senal_evt, freqs_evt, fft_evt)

        self.figura = Figure(figsize=(12.2, 6.2), dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figura)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.layout_canvas_comparacion.addWidget(self.toolbar)
        self.layout_canvas_comparacion.addWidget(self.canvas)

        if hasattr(self, "cmb_canal_evt_dialog"):
            self.cmb_canal_evt_dialog.blockSignals(True)
            self.cmb_canal_evt_dialog.addItems(list(self._canales_evt.keys()))
            idx_ch = self.cmb_canal_evt_dialog.findText(canal_evt_inicial)
            if idx_ch >= 0:
                self.cmb_canal_evt_dialog.setCurrentIndex(idx_ch)
            self.cmb_canal_evt_dialog.blockSignals(False)
            self.cmb_canal_evt_dialog.currentTextChanged.connect(
                lambda _c: self._dibujar_comparacion(self.cmb_estacion_dialog.currentText())
            )

        self.cmb_estacion_dialog.addItems(sorted(estaciones_mseed.keys()))
        idx_ini = self.cmb_estacion_dialog.findText(estacion_inicial)
        if idx_ini >= 0:
            self.cmb_estacion_dialog.setCurrentIndex(idx_ini)

        self.cmb_estacion_dialog.currentTextChanged.connect(self._dibujar_comparacion)
        self.btn_cerrar_comp.clicked.connect(self.accept)
        self._dibujar_comparacion(self.cmb_estacion_dialog.currentText())

    @staticmethod
    def _distancia_haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        import math

        r_tierra = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (
            math.sin(dlat / 2.0) ** 2
            + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
        )
        return 2.0 * r_tierra * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))

    def _dibujar_mapa_ecuador(self, ax, cod_est_ref: str) -> None:
        """Renderiza el mapa base del Ecuador con el epicentro del sismo (si existe) y las estaciones."""
        g_ec, g_prov = None, None
        try:
            from metodos_gis_rsa import _obtener_capas_base_gis

            g_ec, g_prov = _obtener_capas_base_gis()
        except Exception:
            g_ec, g_prov = None, None

        ax.set_facecolor("#EAF4FC")
        if g_ec is not None:
            try:
                g_ec.plot(ax=ax, color="#F8F9FA", edgecolor="#334155", linewidth=0.9, zorder=1)
            except Exception:
                pass
        if g_prov is not None:
            try:
                g_prov.boundary.plot(ax=ax, color="#94A3B8", linewidth=0.45, alpha=0.8, zorder=2)
            except Exception:
                pass

        # Encuadre Ecuador continental (se expande si el epicentro está ligeramente fuera)
        lon_min, lon_max = -81.4, -75.0
        lat_min, lat_max = -5.2, 1.6

        ub = self._ubicacion_sismo
        lat_s = float(ub["latitud"]) if (ub and ub.get("latitud") is not None) else None
        lon_s = float(ub["longitud"]) if (ub and ub.get("longitud") is not None) else None
        if lat_s is not None and lon_s is not None:
            lon_min = min(lon_min, lon_s - 0.6)
            lon_max = max(lon_max, lon_s + 0.6)
            lat_min = min(lat_min, lat_s - 0.6)
            lat_max = max(lat_max, lat_s + 0.6)

        # Estación acelerográfica (.EVT)
        dist_evt_txt = ""
        if self._coord_evt is not None:
            lat_e, lon_e, _nom_e = self._coord_evt
            ax.scatter(
                [lon_e], [lat_e], marker="^", s=70, color="#1D4ED8",
                edgecolors="white", linewidths=0.8, zorder=5,
                label=f"EVT: {self._codigo_estacion_evt}",
            )
            ax.annotate(
                self._codigo_estacion_evt, (lon_e, lat_e),
                xytext=(4, 4), textcoords="offset points",
                fontsize=7.5, fontweight="bold", color="#1E3A8A", zorder=6,
            )
            if lat_s is not None and lon_s is not None:
                d_km = self._distancia_haversine_km(lat_s, lon_s, lat_e, lon_e)
                dist_evt_txt = f"\nDist. a {self._codigo_estacion_evt}: {d_km:.1f} km"
                ax.plot([lon_s, lon_e], [lat_s, lat_e], color="#1D4ED8", ls="--", lw=0.8, alpha=0.65, zorder=4)

        # Estación de referencia en DIA/
        coord_ref = obtener_coordenadas_estacion(cod_est_ref) if cod_est_ref else None
        if coord_ref is not None and cod_est_ref != self._codigo_estacion_evt:
            lat_r, lon_r, _nom_r = coord_ref
            ax.scatter(
                [lon_r], [lat_r], marker="^", s=60, color="#D97706",
                edgecolors="white", linewidths=0.8, zorder=5,
                label=f"Ref DIA: {cod_est_ref}",
            )
            ax.annotate(
                cod_est_ref, (lon_r, lat_r),
                xytext=(4, -10), textcoords="offset points",
                fontsize=7.5, fontweight="bold", color="#92400E", zorder=6,
            )

        # Epicentro del sismo (si existe localización en el catálogo)
        if lat_s is not None and lon_s is not None:
            mag = ub.get("magnitud")
            u_mag = ub.get("unidad_mag") or ""
            prof = ub.get("profundidad_km")
            fuente = ub.get("fuente") or "RSA"
            lugar = ub.get("lugar") or ""
            ax.scatter(
                [lon_s], [lat_s], marker="*", s=190, color="#DC2626",
                edgecolors="#7F1D1D", linewidths=0.9, zorder=7,
                label="Epicentro",
            )
            mag_txt = f"M={mag:.1f} {u_mag}".strip() if isinstance(mag, (int, float)) else "M=—"
            prof_txt = f"Prof={prof:.1f} km" if isinstance(prof, (int, float)) else "Prof=—"
            info_box = (
                f"{mag_txt} | {prof_txt} ({fuente})\n"
                f"Lat: {lat_s:.3f}°  Lon: {lon_s:.3f}°"
                + (f"\n{lugar}" if lugar else "")
                + dist_evt_txt
            )
            ax.text(
                0.03, 0.03, info_box, transform=ax.transAxes,
                fontsize=7.5, verticalalignment="bottom",
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": "#DC2626", "alpha": 0.92},
                zorder=8,
            )
            ax.set_title("Ubicación del Sismo — Ecuador", fontsize=9, fontweight="bold", color="#991B1B")
        else:
            ax.text(
                0.5, 0.05, "Sismo sin localización registrada\nen el catálogo DIA/",
                transform=ax.transAxes, ha="center", va="bottom", fontsize=7.5,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FEF3C7", "edgecolor": "#F59E0B", "alpha": 0.92},
                zorder=8,
            )
            ax.set_title("Mapa del Ecuador (sin epicentro)", fontsize=9, fontweight="bold", color="#475569")

        ax.set_xlim(lon_min, lon_max)
        ax.set_ylim(lat_min, lat_max)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("Longitud (°)", fontsize=7.5)
        ax.set_ylabel("Latitud (°)", fontsize=7.5)
        ax.tick_params(labelsize=7)
        ax.grid(True, linestyle=":", alpha=0.4)
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(loc="upper right", fontsize=7, framealpha=0.88)

    def _dibujar_comparacion(self, cod_est: str) -> None:
        self.figura.clear()
        ruta_ms = self._estaciones_mseed.get(cod_est)
        if ruta_ms is None or not ruta_ms.is_file():
            self.canvas.draw()
            return

        try:
            t_ref, y_ref, f_ref, fft_ref, tr_id, fs_ref, ini_ref = leer_traza_y_fft_mseed(ruta_ms)
        except Exception as exc:
            self.lbl_info_comparacion.setText(f"Error leyendo {ruta_ms.name}: {exc}")
            self.canvas.draw()
            return

        ub_txt = ""
        if self._ubicacion_sismo and self._ubicacion_sismo.get("latitud") is not None:
            m_v = self._ubicacion_sismo.get("magnitud")
            p_v = self._ubicacion_sismo.get("profundidad_km")
            ub_txt = (
                f"  |  <b>Epicentro:</b> ({self._ubicacion_sismo['latitud']:.3f}°, "
                f"{self._ubicacion_sismo['longitud']:.3f}°)"
                + (f" M={m_v:.1f}" if isinstance(m_v, (int, float)) else "")
                + (f" Prof={p_v:.0f}km" if isinstance(p_v, (int, float)) else "")
            )

        self.lbl_info_comparacion.setText(
            f"<b>Evento:</b> {self._evento_sis}  |  <b>Referencia:</b> {tr_id} ({fs_ref:.0f} sps, inicio {ini_ref}){ub_txt}"
        )

        # Grilla 2x3: izquierda (cols 0-1) Tiempo + FFT; derecha (col 2 completa) Mapa del Ecuador
        gs = self.figura.add_gridspec(2, 3, width_ratios=[1.15, 1.0, 0.95])
        ax1 = self.figura.add_subplot(gs[0, 0])
        ax2 = self.figura.add_subplot(gs[0, 1])
        ax3 = self.figura.add_subplot(gs[1, 0])
        ax4 = self.figura.add_subplot(gs[1, 1])
        ax_map = self.figura.add_subplot(gs[:, 2])

        # Seleccionar canal activo del .EVT desde el combo del diálogo
        canal_sel = self.cmb_canal_evt_dialog.currentText() if hasattr(self, "cmb_canal_evt_dialog") else ""
        t_evt, y_evt, f_evt, fft_evt = self._canales_evt.get(
            canal_sel, (self._tiempo_evt, self._senal_evt, self._freqs_evt, self._fft_evt)
        )
        etq_canal = f" ({canal_sel})" if canal_sel else ""

        # Fila superior: Acelerógrafo .EVT (Tiempo y FFT)
        ax1.plot(t_evt, y_evt, color="#1D4ED8", lw=0.8)
        ax1.set_title(f"Acelerógrafo (.EVT): {self._titulo_evt}{etq_canal}", fontsize=8.5, fontweight="bold")
        ax1.set_xlabel("Tiempo (s)", fontsize=8)
        ax1.set_ylabel(f"Amplitud ({self._unidad_evt})", fontsize=8)
        ax1.grid(True, alpha=0.3)

        ax2.plot(f_evt, fft_evt, color="#0F766E", lw=0.9)
        ax2.set_title(f"FFT — Acelerógrafo (.EVT){etq_canal}", fontsize=8.5, fontweight="bold")
        ax2.set_xlabel("Frecuencia (Hz)", fontsize=8)
        ax2.set_ylabel("Amplitud FFT", fontsize=8)
        ax2.set_xlim(0, min(35.0, float(f_evt[-1]) if f_evt.size else 25.0))
        ax2.grid(True, alpha=0.3)

        # Fila inferior: Estación de referencia del catálogo DIA/ (Tiempo y FFT)
        ax3.plot(t_ref, y_ref, color="#B45309", lw=0.8)
        ax3.set_title(f"Catálogo DIA/ — {cod_est} ({tr_id})", fontsize=8.5, fontweight="bold")
        ax3.set_xlabel("Tiempo (s)", fontsize=8)
        ax3.set_ylabel("Amplitud (sin media)", fontsize=8)
        ax3.grid(True, alpha=0.3)

        ax4.plot(f_ref, fft_ref, color="#9333EA", lw=0.9)
        ax4.set_title(f"FFT — Catálogo DIA/ ({cod_est})", fontsize=8.5, fontweight="bold")
        ax4.set_xlabel("Frecuencia (Hz)", fontsize=8)
        ax4.set_ylabel("Amplitud FFT", fontsize=8)
        ax4.set_xlim(0, min(35.0, float(f_ref[-1]) if f_ref.size else 25.0))
        ax4.grid(True, alpha=0.3)

        # Panel derecho: Mapa del Ecuador con epicentro y estaciones
        self._dibujar_mapa_ecuador(ax_map, cod_est)

        self.figura.tight_layout()
        self.canvas.draw()


class HiloActualizarIndiceMaestro(QThread):
    """Construye o actualiza `indice_maestro_evt.csv` en segundo plano sin congelar la GUI."""

    progreso = pyqtSignal(int, int, str)
    finalizado = pyqtSignal(object, dict)
    error = pyqtSignal(str)

    def __init__(self, raiz_acel: Path, motor: str = "kw_re", parent=None) -> None:
        super().__init__(parent)
        self.raiz_acel = Path(raiz_acel)
        self.motor = motor
        self._cancelado = False

    def cancelar(self) -> None:
        self._cancelado = True

    def run(self) -> None:
        try:
            def _cb(actual: int, total: int, texto: str) -> bool:
                if self._cancelado:
                    return False
                self.progreso.emit(actual, total, texto)
                return True

            items, stats = actualizar_indice_maestro_incremental(
                self.raiz_acel,
                motor=self.motor,
                escanear_evt_nuevos=True,
                callback_progreso=_cb,
            )
            self.finalizado.emit(items, stats)
        except Exception as exc:
            self.error.emit(str(exc))


class HiloVerificarCatalogoDIA(QThread):
    """Vincula en segundo plano la carpeta o .EVT seleccionado contra las matrices diarias de DIA/."""

    progreso = pyqtSignal(int, int, str)
    finalizado = pyqtSignal(object, dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        ruta_objetivo: Path,
        directorio_dia: Path,
        items_existentes: Optional[List[ItemLoteEVT]] = None,
        tolerancia_min: int = 5,
        corregir_1980: bool = True,
        motor: str = "kw_re",
        solo_sismos: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.ruta_objetivo = Path(ruta_objetivo)
        self.directorio_dia = Path(directorio_dia)
        self.items_existentes = list(items_existentes or [])
        self.tolerancia_min = int(tolerancia_min)
        self.corregir_1980 = bool(corregir_1980)
        self.motor = motor
        self.solo_sismos = bool(solo_sismos)
        self._cancelado = False

    def cancelar(self) -> None:
        self._cancelado = True

    def run(self) -> None:
        try:
            def _cb(actual: int, total: int, texto: str) -> bool:
                if self._cancelado:
                    return False
                self.progreso.emit(actual, total, texto)
                return True

            items_vinc, resumen = vincular_seleccion_con_dia(
                self.ruta_objetivo,
                self.directorio_dia,
                items_existentes=self.items_existentes,
                tolerancia_min=self.tolerancia_min,
                corregir_1980=self.corregir_1980,
                motor=self.motor,
                solo_sismos=self.solo_sismos,
                persistir_logs_locales=True,
                callback_progreso=_cb,
            )
            self.finalizado.emit(items_vinc, resumen)
        except Exception as exc:
            self.error.emit(str(exc))


class VentanaAcelRSA(QMainWindow):
    """Ventana única de revisión de lotes .EVT/.mseed, análisis acelerográfico e inserción en DIA/."""

    cerrado = pyqtSignal()

    def __init__(
        self,
        directorio_dia_inicial: Optional[str] = None,
        modo_integrado: bool = False,
    ) -> None:
        super().__init__()
        uic.loadUi(str(RUTA_UI), self)
        ruta_icono = DIR_SRC.parent.parent.parent / "iconos" / "acel_rsa.ico"
        if ruta_icono.is_file():
            self.setWindowIcon(QIcon(str(ruta_icono)))

        self._modo_integrado = bool(modo_integrado)
        self._directorio_dia_inicial = directorio_dia_inicial
        self._cerrando = False

        # Estado del lote y del evento activo
        self.items_lote: List[ItemLoteEVT] = []
        self.carpeta_raiz_lote: Optional[Path] = RUTA_ACEL_DEFECTO if RUTA_ACEL_DEFECTO.is_dir() else None
        self.carpeta_seleccionada_explorador: Optional[Path] = self.carpeta_raiz_lote
        self._mapa_maestro_por_ruta: Dict[str, ItemLoteEVT] = {}
        self._indice_por_ruta: Dict[str, int] = {}
        self._conteos_por_carpeta: Dict[str, List[int]] = {}
        self._mapa_externos_por_ruta: Dict[str, Dict[str, str]] = {}
        self._sha1_en_referencia: set = set()
        self._conteos_externos_por_carpeta: Dict[str, List[int]] = {}
        self._indice_maestro_sucio: bool = False
        self._acciones_solo_archivo: List[object] = []
        self._hilo_activo: Optional[QThread] = None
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
        self._precargar_directorio_dia()
        if self._modo_integrado:
            self.txt_dir_dia.setReadOnly(True)
            self.btn_dir_dia.setVisible(False)
            if hasattr(self, "widget_fila_dia"):
                self.widget_fila_dia.setVisible(False)
        if hasattr(self, "splitter_principal"):
            self.splitter_principal.setSizes([470, 830])
        if hasattr(self, "btn_volver_menu"):
            self.btn_volver_menu.setVisible(self._modo_integrado)
        self.grp_lote.setVisible(True)
        self._cargar_explorador_raiz(self.carpeta_raiz_lote)
        self.barra_estado.showMessage("Explorador listo. Seleccione una carpeta (acciones de lote) o un archivo .EVT (análisis individual).")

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
        hdr.setStretchLastSection(False)
        for col in range(4):
            hdr.setSectionResizeMode(col, QHeaderView.Interactive)
        self.arbol_eventos.setColumnWidth(0, 240)
        self.arbol_eventos.setColumnWidth(1, 78)
        self.arbol_eventos.setColumnWidth(2, 108)
        self.arbol_eventos.setColumnWidth(3, 130)
        if self.arbol_eventos.headerItem() is not None:
            self.arbol_eventos.headerItem().setText(2, "Est / Serial")
        self.arbol_eventos.setIndentation(14)
        self.arbol_eventos.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def _precargar_directorio_dia(self) -> None:
        if self._directorio_dia_inicial and Path(self._directorio_dia_inicial).is_dir():
            self.txt_dir_dia.setText(str(Path(self._directorio_dia_inicial)))
            return
        for cand in (Path(r"C:\DIA"), Path(r"G:\Mi unidad\DIA")):
            if cand.is_dir():
                self.txt_dir_dia.setText(str(cand))
                return

    def _conectar_senales(self) -> None:
        self.accion_abrir_carpeta.triggered.connect(self._cambiar_raiz_explorador)
        self.accion_abrir_archivo.triggered.connect(self.abrir_archivo_dialogo)
        self.accion_abrir_lista.triggered.connect(self.abrir_lista_csv_dialogo)
        self.accion_salir.triggered.connect(self.close)
        self.btn_dir_dia.clicked.connect(self._seleccionar_dir_dia)
        self.btn_cambiar_raiz_evt.clicked.connect(self._cambiar_raiz_explorador)
        self.btn_abrir_dir_evt_explorador.clicked.connect(self._abrir_carpeta_evt_explorador)
        self.btn_abrir_clasificatorio_csv.clicked.connect(self._abrir_clasificatorio_actual)
        self.btn_actualizar_indice.clicked.connect(self.actualizar_indice_maestro_dialogo)
        self.btn_verificar_dia.clicked.connect(self.verificar_lote_en_dia)
        self.btn_volver_menu.clicked.connect(self._solicitar_volver_menu)
        self.btn_insertar_actual_dia.clicked.connect(self.insertar_actual_en_dia)
        self.btn_insertar_lote_dia.clicked.connect(self.insertar_lote_en_dia)
        self.btn_comparar_evento_dia.clicked.connect(self.abrir_comparacion_evento_dia)
        self._configurar_menu_herramientas_evt()

        self.arbol_eventos.currentItemChanged.connect(self._al_seleccionar_nodo_arbol)
        self.arbol_eventos.itemExpanded.connect(self._al_expandir_carpeta_explorador)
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

        self._reconstruir_indices_memoria()
        self._refrescar_resumenes_carpetas()
        self.arbol_eventos.expandAll()
        self.arbol_eventos.blockSignals(False)
        self._actualizar_barra_progreso()
        self._aplicar_filtro_tabla()
        self._actualizar_banner_contexto()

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

    @staticmethod
    def _formatear_estacion_serial(est_cod: str, serial: str = "") -> str:
        est = str(est_cod or "").strip()
        ser = str(serial or "").strip()
        if ser and ser != "0":
            return f"{est} (#{ser})" if est and est != "-" else f"#{ser}"
        return est or "-"

    def _aplicar_estilo_nodo_archivo(
        self,
        nodo: QTreeWidgetItem,
        nombre_arch: str,
        est_rev: str,
        est_cod: str,
        en_dia: bool,
        ev_dia: str,
        match_cat: str,
        estado_ins: str = "",
        serial: str = "",
    ) -> None:
        """Formatea un nodo de archivo en el árbol para que Sismo/Ruido/Pendiente y DIA sean muy notorios."""
        est_norm = est_rev or "Pendiente"
        if en_dia:
            prefijo = "[S·DIA]"
            etiqueta_est = "SISMO · DIA"
            fg = QColor("#1D4ED8")
            bg = QColor("#DBEAFE")
            negrita = True
        elif est_norm == "Sismo":
            prefijo = "[S]"
            etiqueta_est = "SISMO"
            fg = QColor("#15803D")
            bg = QColor("#DCFCE7")
            negrita = True
        elif est_norm == "Ruido":
            prefijo = "[R]"
            etiqueta_est = "RUIDO"
            fg = QColor("#475569")
            bg = QColor("#E2E8F0")
            negrita = False
        elif est_norm == "Error":
            prefijo = "[E]"
            etiqueta_est = "ERROR"
            fg = QColor("#B91C1C")
            bg = QColor("#FEE2E2")
            negrita = True
        else:
            prefijo = "[P]"
            etiqueta_est = "PENDIENTE"
            fg = QColor("#B45309")
            bg = QColor("#FEF3C7")
            negrita = False

        if en_dia:
            col3 = f"[DIA OK] {ev_dia or match_cat}"
        elif ev_dia:
            col3 = ev_dia
        elif estado_ins and estado_ins != "Pendiente":
            col3 = f"[{estado_ins}] {match_cat or '-'}"
        else:
            col3 = match_cat or "-"

        nodo.setText(0, f"{prefijo} {nombre_arch}")
        nodo.setText(1, etiqueta_est)
        nodo.setText(2, self._formatear_estacion_serial(est_cod, serial))
        nodo.setText(3, col3)

        fuente = QFont()
        fuente.setBold(negrita)
        for col in range(4):
            nodo.setBackground(col, bg)
            nodo.setForeground(col, fg)
            if col in (0, 1):
                nodo.setFont(col, fuente)

    def _aplicar_estilo_nodo_archivo_externo(
        self,
        nodo: QTreeWidgetItem,
        nombre_arch: str,
        est_rev: str,
        est_cod: str,
        es_copia_ref: bool,
        ruta_en_ref: str = "",
        serial: str = "",
    ) -> None:
        """
        Estilo para archivos FUERA del directorio de referencia (`Acel-Reg todos`):
        muestra ÚNICAMENTE si es Sismo/Ruido/Pendiente y si es copia o no de un
        registro en el directorio de referencia (sin estado de catálogo DIA/).
        """
        est_norm = est_rev or "Pendiente"
        if est_norm == "Sismo":
            prefijo = "[S]"
            etiqueta_est = "SISMO"
            fg = QColor("#15803D")
            bg = QColor("#DCFCE7")
            negrita = True
        elif est_norm == "Ruido":
            prefijo = "[R]"
            etiqueta_est = "RUIDO"
            fg = QColor("#475569")
            bg = QColor("#E2E8F0")
            negrita = False
        elif est_norm == "Error":
            prefijo = "[E]"
            etiqueta_est = "ERROR"
            fg = QColor("#B91C1C")
            bg = QColor("#FEE2E2")
            negrita = True
        else:
            prefijo = "[P]"
            etiqueta_est = "PENDIENTE"
            fg = QColor("#B45309")
            bg = QColor("#FEF3C7")
            negrita = False

        col3 = "COPIA EN REF" if es_copia_ref else "NUEVO (fuera ref.)"
        nodo.setText(0, f"{prefijo} {nombre_arch}")
        nodo.setText(1, etiqueta_est)
        nodo.setText(2, self._formatear_estacion_serial(est_cod, serial))
        nodo.setText(3, col3)
        if es_copia_ref and ruta_en_ref:
            nodo.setToolTip(3, f"Copia de: {ruta_en_ref}")
        else:
            nodo.setToolTip(3, "No existe en el directorio de referencia (Acel-Reg todos).")

        fuente = QFont()
        fuente.setBold(negrita)
        for col in range(4):
            nodo.setBackground(col, bg)
            nodo.setForeground(col, fg)
            if col in (0, 1):
                nodo.setFont(col, fuente)

    def _es_en_referencia(self, ruta: Optional[Path]) -> bool:
        if ruta is None:
            return False
        return es_ruta_en_referencia(ruta, self.carpeta_raiz_lote)

    def _actualizar_badges_estado_archivo(self, it: Optional[ItemLoteEVT]) -> None:
        """Actualiza las insignias externas prominentes sobre el gráfico para el .EVT seleccionado."""
        if not hasattr(self, "lbl_badge_clasificacion") or not hasattr(self, "lbl_badge_catalogo_dia"):
            return
        if it is None:
            self.lbl_badge_clasificacion.setText("SIN SELECCIÓN")
            self.lbl_badge_clasificacion.setStyleSheet(
                "background-color: #E2E8F0; color: #334155; font-weight: bold; "
                "border-radius: 5px; padding: 4px 12px; font-size: 10pt;"
            )
            self.lbl_badge_catalogo_dia.setText("CATÁLOGO DIA/: —")
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #F1F5F9; color: #475569; font-weight: bold; "
                "border: 1px solid #CBD5E1; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
            )
            return

        est = it.estado_revision or "Pendiente"
        if est == "Sismo":
            self.lbl_badge_clasificacion.setText("● CLASIFICACIÓN: SISMO")
            self.lbl_badge_clasificacion.setStyleSheet(
                "background-color: #15803D; color: white; font-weight: bold; "
                "border-radius: 5px; padding: 4px 14px; font-size: 10pt;"
            )
        elif est == "Ruido":
            self.lbl_badge_clasificacion.setText("● CLASIFICACIÓN: RUIDO")
            self.lbl_badge_clasificacion.setStyleSheet(
                "background-color: #475569; color: white; font-weight: bold; "
                "border-radius: 5px; padding: 4px 14px; font-size: 10pt;"
            )
        elif est == "Error":
            self.lbl_badge_clasificacion.setText("● CLASIFICACIÓN: ERROR")
            self.lbl_badge_clasificacion.setStyleSheet(
                "background-color: #DC2626; color: white; font-weight: bold; "
                "border-radius: 5px; padding: 4px 14px; font-size: 10pt;"
            )
        else:
            self.lbl_badge_clasificacion.setText("● PENDIENTE DE CLASIFICAR")
            self.lbl_badge_clasificacion.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; font-weight: bold; "
                "border: 1px solid #F59E0B; border-radius: 5px; padding: 4px 14px; font-size: 10pt;"
            )

        # FUERA del directorio de referencia: mostrar solo si es copia o nuevo (sin estado DIA/)
        if not self._es_en_referencia(it.ruta):
            if it.es_copia_en_referencia or (it.sha1 and it.sha1 in self._sha1_en_referencia):
                ref_txt = Path(it.ruta_en_referencia).name if it.ruta_en_referencia else NOMBRE_CARPETA_REFERENCIA
                self.lbl_badge_catalogo_dia.setText(f"✔ COPIA EN REFERENCIA ({ref_txt})")
                self.lbl_badge_catalogo_dia.setStyleSheet(
                    "background-color: #0F766E; color: white; font-weight: bold; "
                    "border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
                )
            else:
                self.lbl_badge_catalogo_dia.setText(f"★ NUEVO — NO ESTÁ EN {NOMBRE_CARPETA_REFERENCIA}")
                self.lbl_badge_catalogo_dia.setStyleSheet(
                    "background-color: #FEF3C7; color: #92400E; font-weight: bold; "
                    "border: 1px solid #F59E0B; border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
                )
            return

        en_dia = (it.en_catalogo_dia == "SI") or (it.estado_insercion_dia == "Insertado")
        en_cat = (it.en_catalogo_dia or "").strip().upper()
        ev_sis = it.evento_dia_asociado or ""
        if en_dia:
            txt_dia = f"✔ EN CATÁLOGO DIA/: {ev_sis}" if ev_sis else "✔ EN CATÁLOGO DIA/"
            self.lbl_badge_catalogo_dia.setText(txt_dia)
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #1D4ED8; color: white; font-weight: bold; "
                "border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
            )
        elif en_cat == "CRUZADA":
            self.lbl_badge_catalogo_dia.setText(f"⚠ ESTACIÓN CRUZADA EN DIA/ ({ev_sis})")
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #DC2626; color: white; font-weight: bold; "
                "border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
            )
        elif en_cat == "SIN_MARCAR" or ev_sis:
            self.lbl_badge_catalogo_dia.setText(f"◷ LISTO PARA INSERTAR ({ev_sis})" if ev_sis else "◷ LISTO PARA INSERTAR EN DIA/")
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #DBEAFE; color: #1E40AF; font-weight: bold; "
                "border: 1px solid #60A5FA; border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
            )
        elif en_cat == "RESET_1980":
            self.lbl_badge_catalogo_dia.setText("⏱ RELOJ 1980 — REQUIERE AJUSTE TEMPORAL")
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; font-weight: bold; "
                "border: 1px solid #F59E0B; border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
            )
        else:
            self.lbl_badge_catalogo_dia.setText("○ SIN VÍNCULO EN CATÁLOGO DIA/")
            self.lbl_badge_catalogo_dia.setStyleSheet(
                "background-color: #F1F5F9; color: #475569; font-weight: bold; "
                "border: 1px solid #CBD5E1; border-radius: 5px; padding: 4px 14px; font-size: 9.5pt;"
            )

    def _refrescar_fila_tabla(self, idx: int, it: ItemLoteEVT) -> None:
        nodo = self.nodos_archivo_por_idx.get(idx)
        if nodo is None:
            return
        if not self._es_en_referencia(it.ruta):
            self._aplicar_estilo_nodo_archivo_externo(
                nodo=nodo,
                nombre_arch=it.ruta.name,
                est_rev=it.estado_revision,
                est_cod=it.estacion_homologada or "-",
                es_copia_ref=it.es_copia_en_referencia or (bool(it.sha1) and it.sha1 in self._sha1_en_referencia),
                ruta_en_ref=it.ruta_en_referencia,
                serial=it.numero_serie,
            )
        else:
            en_dia = (it.en_catalogo_dia == "SI") or (it.estado_insercion_dia == "Insertado")
            self._aplicar_estilo_nodo_archivo(
                nodo=nodo,
                nombre_arch=it.ruta.name,
                est_rev=it.estado_revision,
                est_cod=it.estacion_homologada or "-",
                en_dia=en_dia,
                ev_dia=it.evento_dia_asociado or "",
                match_cat=it.match_catalogo or "",
                estado_ins=it.estado_insercion_dia or "",
                serial=it.numero_serie,
            )
        if idx == self.indice_actual:
            self._actualizar_badges_estado_archivo(it)

    @staticmethod
    def _clave_ruta(ruta: Path | str) -> str:
        """Clave canónica sin syscalls de disco (evita `Path.resolve()` en Google Drive)."""
        return os.path.normcase(os.path.abspath(str(ruta)))

    def _reconstruir_indices_memoria(self) -> None:
        """Reconstruye índices O(1) en memoria (ruta->idx y conteos jerárquicos por carpeta) sin tocar el disco."""
        self._mapa_maestro_por_ruta.clear()
        self._indice_por_ruta.clear()
        self._conteos_por_carpeta.clear()
        clave_raiz = self._clave_ruta(self.carpeta_raiz_lote) if self.carpeta_raiz_lote else ""
        for idx, it in enumerate(self.items_lote):
            cl = self._clave_ruta(it.ruta)
            self._mapa_maestro_por_ruta[cl] = it
            self._indice_por_ruta[cl] = idx
            if not self._es_en_referencia(it.ruta):
                continue
            dp = 1 if it.estado_revision == "Pendiente" else 0
            ds = 1 if it.estado_revision == "Sismo" else 0
            dr = 1 if it.estado_revision == "Ruido" else 0
            dd = 1 if (it.en_catalogo_dia == "SI" or it.estado_insercion_dia == "Insertado") else 0
            carp = os.path.dirname(cl)
            while carp:
                c = self._conteos_por_carpeta.get(carp)
                if c is None:
                    self._conteos_por_carpeta[carp] = [dp, ds, dr, dd]
                else:
                    c[0] += dp
                    c[1] += ds
                    c[2] += dr
                    c[3] += dd
                if clave_raiz and carp == clave_raiz:
                    break
                padre = os.path.dirname(carp)
                if padre == carp:
                    break
                carp = padre

        self._reconstruir_conteos_externos()

    def _reconstruir_conteos_externos(self) -> None:
        """Calcula en O(N) conteos `[pend, sismo, ruido, copias_en_ref, nuevos]` para carpetas fuera de referencia."""
        self._conteos_externos_por_carpeta.clear()
        clave_raiz = self._clave_ruta(self.carpeta_raiz_lote) if self.carpeta_raiz_lote else ""
        for cl, info in self._mapa_externos_por_ruta.items():
            est = info.get("estado_revision") or "Pendiente"
            dp = 1 if est == "Pendiente" else 0
            ds = 1 if est == "Sismo" else 0
            dr = 1 if est == "Ruido" else 0
            es_cop = info.get("en_referencia") == "SI"
            dcop = 1 if es_cop else 0
            dnue = 0 if es_cop else 1
            carp = os.path.dirname(cl)
            while carp:
                c = self._conteos_externos_por_carpeta.get(carp)
                if c is None:
                    self._conteos_externos_por_carpeta[carp] = [dp, ds, dr, dcop, dnue]
                else:
                    c[0] += dp
                    c[1] += ds
                    c[2] += dr
                    c[3] += dcop
                    c[4] += dnue
                if clave_raiz and carp == clave_raiz:
                    break
                padre = os.path.dirname(carp)
                if padre == carp:
                    break
                carp = padre

    def _contar_estados_externos_carpeta(self, carpeta: Path) -> Tuple[int, int, int, int, int]:
        """Devuelve `(pend, sismo, ruido, copias_en_ref, nuevos)` en O(1) para carpetas fuera de referencia."""
        c_cl = self._clave_ruta(carpeta)
        c = self._conteos_externos_por_carpeta.get(c_cl)
        if c is not None:
            return c[0], c[1], c[2], c[3], c[4]
        return 0, 0, 0, 0, 0

    def _contar_estados_carpeta(self, carpeta: Path) -> Tuple[int, int, int, int]:
        """Devuelve `(pend, sismo, ruido, en_dia)` en O(1) desde el caché en memoria (o CSV local si no indexada)."""
        c_cl = self._clave_ruta(carpeta)
        c = self._conteos_por_carpeta.get(c_cl)
        if c is not None:
            return c[0], c[1], c[2], c[3]
        log_loc = cargar_log_carpeta(carpeta)
        if log_loc:
            p = sum(1 for v in log_loc.values() if (v.get("estado_revision") or "Pendiente") == "Pendiente")
            s = sum(1 for v in log_loc.values() if v.get("estado_revision") == "Sismo")
            r = sum(1 for v in log_loc.values() if v.get("estado_revision") == "Ruido")
            d = sum(1 for v in log_loc.values() if v.get("estado_insercion_dia") == "Insertado")
            self._conteos_por_carpeta[c_cl] = [p, s, r, d]
            return p, s, r, d
        return 0, 0, 0, 0

    def _refrescar_resumenes_carpetas(self, solo_carpeta: Optional[Path] = None) -> None:
        """Actualiza el resumen `S:x R:y P:z` en las carpetas visibles (o solo ancestros de `solo_carpeta`)."""
        if solo_carpeta is not None:
            # Actualizar solo los nodos ancestros de `solo_carpeta` -> O(profundidad)
            claves_anc: set = set()
            c_cur = self._clave_ruta(solo_carpeta)
            while c_cur:
                claves_anc.add(c_cur)
                p_cur = os.path.dirname(c_cur)
                if p_cur == c_cur:
                    break
                c_cur = p_cur
            objetivos = [
                (carp, nodo)
                for carp, nodo in self.nodos_carpeta_por_ruta.items()
                if self._clave_ruta(carp) in claves_anc
            ]
        else:
            objetivos = list(self.nodos_carpeta_por_ruta.items())

        for carpeta, nodo in objetivos:
            if self._es_en_referencia(carpeta) or (
                self.carpeta_raiz_lote is not None and self._clave_ruta(carpeta) == self._clave_ruta(self.carpeta_raiz_lote)
            ):
                p, s, r, d = self._contar_estados_carpeta(carpeta)
                if (p + s + r) > 0:
                    nodo.setText(1, f"S:{s} R:{r} P:{p}")
                else:
                    nodo.setText(1, "Carpeta")
                if d > 0:
                    nodo.setText(3, f"DIA:{d}")
                elif nodo.text(3) == "":
                    if (carpeta / NOMBRE_LOG_CARPETA).is_file():
                        nodo.setText(3, "CSV OK")
            else:
                ep, es, er, ecop, enue = self._contar_estados_externos_carpeta(carpeta)
                if (ep + es + er) > 0:
                    nodo.setText(1, f"S:{es} R:{er} P:{ep}")
                else:
                    nodo.setText(1, "Carpeta")
                nodo.setText(3, f"Copias:{ecop} · Nuevos:{enue}" if (ecop + enue) > 0 else "")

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
            elif filtro == "Solo Sismos sin insertar en DIA":
                ocultar = (
                    it.estado_revision != "Sismo"
                    or it.en_catalogo_dia == "SI"
                    or it.estado_insercion_dia == "Insertado"
                )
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
            self._actualizar_estado_botones_por_seleccion(es_archivo=False, ruta_sel=None)
            return
        dato = nodo_actual.data(0, Qt.UserRole)
        if isinstance(dato, tuple) and len(dato) == 2:
            tipo, ruta_sel = dato
            if tipo == "dir":
                self.carpeta_seleccionada_explorador = ruta_sel
                self.ruta_actual = None
                self.indice_actual = -1
                self._actualizar_estado_botones_por_seleccion(es_archivo=False, ruta_sel=ruta_sel)
                self._mostrar_resumen_carpeta_en_visor(ruta_sel)
                return
            if tipo == "file":
                idx = self._asegurar_item_en_lote(ruta_sel, nodo_actual)
                self.carpeta_seleccionada_explorador = ruta_sel.parent
                self._actualizar_estado_botones_por_seleccion(es_archivo=True, ruta_sel=ruta_sel)
                if idx != self.indice_actual:
                    self._abrir_evento_en_indice(idx)
                return
        if isinstance(dato, int) and 0 <= dato < len(self.items_lote):
            self._actualizar_estado_botones_por_seleccion(es_archivo=True, ruta_sel=self.items_lote[dato].ruta)
            if dato != self.indice_actual:
                self._abrir_evento_en_indice(dato)

    def _cambiar_raiz_explorador(self) -> None:
        ini = str(self.carpeta_raiz_lote or (RUTA_ACEL_DEFECTO if RUTA_ACEL_DEFECTO.is_dir() else Path.home()))
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta raíz del explorador EVT", ini)
        if not carpeta:
            return
        self.carpeta_raiz_lote = Path(carpeta).resolve()
        self._cargar_explorador_raiz(self.carpeta_raiz_lote)

    def _cargar_explorador_raiz(self, raiz: Optional[Path]) -> None:
        """
        Carga el árbol explorador de `raiz` con carga bajo demanda (lazy loading),
        instantáneo incluso con miles de subcarpetas, cruzando con `indice_maestro_evt.csv`.
        """
        self.arbol_eventos.blockSignals(True)
        self.arbol_eventos.clear()
        self.nodos_archivo_por_idx.clear()
        self.nodos_carpeta_por_ruta.clear()
        self._mapa_maestro_por_ruta.clear()
        self.items_lote = []
        self.indice_actual = -1

        if raiz is None or not raiz.is_dir():
            self.arbol_eventos.blockSignals(False)
            self._actualizar_estado_botones_por_seleccion(es_archivo=False, ruta_sel=None)
            self._actualizar_banner_contexto()
            return

        raiz_res = raiz.resolve()
        self.carpeta_raiz_lote = raiz_res
        self.carpeta_seleccionada_explorador = raiz_res

        # Cargar reporte aislado de referencia (`Acel-Reg todos`) + cruce liviano de externos
        self.items_lote, self._mapa_externos_por_ruta, self._sha1_en_referencia = cargar_referencia_y_externos(raiz_res)
        self._reconstruir_indices_memoria()

        fuente_dir = QFont()
        fuente_dir.setBold(True)
        nodo_raiz = QTreeWidgetItem(self.arbol_eventos, [raiz_res.name or str(raiz_res), "Carpeta", "", ""])
        nodo_raiz.setFont(0, fuente_dir)
        nodo_raiz.setData(0, Qt.UserRole, ("dir", raiz_res))
        self.nodos_carpeta_por_ruta[raiz_res] = nodo_raiz

        self._poblar_hijos_carpeta_explorador(nodo_raiz, raiz_res)
        nodo_raiz.setExpanded(True)
        self.arbol_eventos.setCurrentItem(nodo_raiz)
        self.arbol_eventos.blockSignals(False)

        self._actualizar_barra_progreso()
        self._actualizar_banner_contexto()
        self._actualizar_estado_botones_por_seleccion(es_archivo=False, ruta_sel=raiz_res)
        self._mostrar_resumen_carpeta_en_visor(raiz_res)

    def _poblar_hijos_carpeta_explorador(self, nodo_padre: QTreeWidgetItem, carpeta: Path) -> None:
        """Puebla subcarpetas operativas (con placeholder lazy) y archivos .EVT/.mseed de `carpeta`."""
        fuente_dir = QFont()
        fuente_dir.setBold(True)
        log_local = cargar_log_carpeta(carpeta)

        try:
            entradas = sorted(carpeta.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return

        for p in entradas:
            if p.is_dir():
                if p.name.lower() in CARPETAS_EXCLUIDAS_ACEL or p.name.startswith("."):
                    continue
                p_res = p.resolve()
                en_ref_dir = self._es_en_referencia(p_res)
                if en_ref_dir:
                    tiene_csv = (p_res / NOMBRE_LOG_CARPETA).is_file()
                    cp, cs, cr, cd = self._contar_estados_carpeta(p_res)
                    col1_dir = f"S:{cs} R:{cr} P:{cp}" if (cp + cs + cr) > 0 else "Carpeta"
                    col3_dir = f"DIA:{cd}" + (" · CSV" if tiene_csv else "") if cd > 0 else ("CSV OK" if tiene_csv else "")
                    etq_dir = f"{p.name} [REFERENCIA]" if p.name.lower() == NOMBRE_CARPETA_REFERENCIA.lower() else p.name
                else:
                    ep, es, er, ecop, enue = self._contar_estados_externos_carpeta(p_res)
                    col1_dir = f"S:{es} R:{er} P:{ep}" if (ep + es + er) > 0 else "Carpeta"
                    col3_dir = f"Copias:{ecop} · Nuevos:{enue}" if (ecop + enue) > 0 else ""
                    etq_dir = p.name
                nodo_dir = QTreeWidgetItem(nodo_padre, [etq_dir, col1_dir, "", col3_dir])
                nodo_dir.setFont(0, fuente_dir)
                if en_ref_dir and p.name.lower() == NOMBRE_CARPETA_REFERENCIA.lower():
                    nodo_dir.setForeground(0, QColor("#1D4ED8"))
                nodo_dir.setData(0, Qt.UserRole, ("dir", p_res))
                self.nodos_carpeta_por_ruta[p_res] = nodo_dir
                # Placeholder lazy: evita recorrer recursivamente todo el disco al abrir
                ph = QTreeWidgetItem(nodo_dir, ["...", "", "", ""])
                ph.setData(0, Qt.UserRole, "__PLACEHOLDER__")
            elif p.is_file() and p.suffix.lower() in (".evt", ".mseed"):
                p_res = p.resolve()
                cl_p = self._clave_ruta(p_res)
                en_ref_arch = self._es_en_referencia(p_res)
                nodo_arch = QTreeWidgetItem(nodo_padre, [p.name, "", "", ""])
                nodo_arch.setData(0, Qt.UserRole, ("file", p_res))

                if en_ref_arch:
                    it = self._mapa_maestro_por_ruta.get(cl_p)
                    if it is not None:
                        est_rev = it.estado_revision
                        est_cod = it.estacion_homologada or "-"
                        ser_cod = it.numero_serie or ""
                        en_dia = (it.en_catalogo_dia == "SI") or (it.estado_insercion_dia == "Insertado")
                        ev_dia = it.evento_dia_asociado or ""
                        match_cat = it.match_catalogo or ""
                        est_ins = it.estado_insercion_dia or ""
                    else:
                        fila = log_local.get(p.name, {})
                        est_rev = fila.get("estado_revision") or "Pendiente"
                        est_cod = fila.get("estacion") or sugerir_estacion_desde_ruta(p_res) or "-"
                        ser_cod = (fila.get("serial") or "").strip()
                        est_ins = fila.get("estado_insercion_dia", "")
                        en_dia = est_ins == "Insertado"
                        ev_dia = fila.get("evento_dia_asociado", "")
                        match_cat = fila.get("match_catalogo") or ""

                    self._aplicar_estilo_nodo_archivo(
                        nodo=nodo_arch,
                        nombre_arch=p.name,
                        est_rev=est_rev,
                        est_cod=est_cod,
                        en_dia=en_dia,
                        ev_dia=ev_dia,
                        match_cat=match_cat,
                        estado_ins=est_ins,
                        serial=ser_cod,
                    )
                else:
                    ext = self._mapa_externos_por_ruta.get(cl_p)
                    if ext is not None:
                        est_rev = ext.get("estado_revision") or "Pendiente"
                        est_cod = ext.get("estacion") or sugerir_estacion_desde_ruta(p_res) or "-"
                        ser_cod = ext.get("serial") or ""
                        es_copia_ref = ext.get("en_referencia") == "SI"
                        ruta_en_ref = ext.get("ruta_en_referencia") or ""
                    else:
                        fila = log_local.get(p.name, {})
                        est_rev = fila.get("estado_revision") or "Pendiente"
                        est_cod = fila.get("estacion") or sugerir_estacion_desde_ruta(p_res) or "-"
                        ser_cod = (fila.get("serial") or "").strip()
                        sha_loc = (fila.get("sha1") or "").strip()
                        es_copia_ref = bool(sha_loc and sha_loc in self._sha1_en_referencia)
                        ruta_en_ref = ""
                    self._aplicar_estilo_nodo_archivo_externo(
                        nodo=nodo_arch,
                        nombre_arch=p.name,
                        est_rev=est_rev,
                        est_cod=est_cod,
                        es_copia_ref=es_copia_ref,
                        ruta_en_ref=ruta_en_ref,
                        serial=ser_cod,
                    )

    def _al_expandir_carpeta_explorador(self, nodo: QTreeWidgetItem) -> None:
        """Carga los hijos reales de una subcarpeta solo cuando el usuario la expande."""
        if nodo.childCount() == 1 and nodo.child(0).data(0, Qt.UserRole) == "__PLACEHOLDER__":
            dato = nodo.data(0, Qt.UserRole)
            if isinstance(dato, tuple) and dato[0] == "dir":
                nodo.takeChild(0)
                self._poblar_hijos_carpeta_explorador(nodo, dato[1])

    def _asegurar_item_en_lote(self, ruta_arch: Path, nodo_arch: QTreeWidgetItem) -> int:
        """Garantiza que el archivo seleccionado tenga su `ItemLoteEVT` indexado en O(1) sin syscalls."""
        cl = self._clave_ruta(ruta_arch)
        idx_ex = self._indice_por_ruta.get(cl)
        if idx_ex is not None and 0 <= idx_ex < len(self.items_lote):
            self.nodos_archivo_por_idx[idx_ex] = nodo_arch
            return idx_ex

        log_prev = cargar_log_carpeta(ruta_arch.parent).get(ruta_arch.name, {})
        ext_info = self._mapa_externos_por_ruta.get(cl)
        en_ref = self._es_en_referencia(ruta_arch)
        if not en_ref and ext_info is not None:
            est_cod = ext_info.get("estacion") or sugerir_estacion_desde_ruta(ruta_arch)
            sha_val = ext_info.get("sha1") or log_prev.get("sha1", "")
            est_rev_val = ext_info.get("estado_revision") or log_prev.get("estado_revision") or "Pendiente"
            es_cop_ref = ext_info.get("en_referencia") == "SI"
            ruta_en_ref = ext_info.get("ruta_en_referencia") or ""
            it_nuevo = ItemLoteEVT(
                ruta=ruta_arch,
                sha1=sha_val,
                tamano_bytes=ruta_arch.stat().st_size if ruta_arch.is_file() else 0,
                estacion_sugerida=sugerir_estacion_desde_ruta(ruta_arch),
                estacion_homologada=est_cod,
                numero_serie=ext_info.get("serial") or log_prev.get("serial", ""),
                estado_revision=est_rev_val,
                fecha_revision=log_prev.get("fecha_revision", ""),
                es_copia_en_referencia=es_cop_ref,
                ruta_en_referencia=ruta_en_ref,
            )
        else:
            est_cod = normalizar_codigo_estacion_evt(log_prev.get("estacion", "")) or sugerir_estacion_desde_ruta(ruta_arch)
            sha_val = log_prev.get("sha1", "")
            it_nuevo = ItemLoteEVT(
                ruta=ruta_arch,
                sha1=sha_val,
                tamano_bytes=ruta_arch.stat().st_size if ruta_arch.is_file() else 0,
                estacion_sugerida=sugerir_estacion_desde_ruta(ruta_arch),
                estacion_homologada=est_cod,
                estado_revision=log_prev.get("estado_revision") or "Pendiente",
                fecha_revision=log_prev.get("fecha_revision", ""),
                estado_insercion_dia=log_prev.get("estado_insercion_dia", "") if en_ref else "",
                en_catalogo_dia=("SI" if log_prev.get("estado_insercion_dia") == "Insertado" else "") if en_ref else "",
                evento_dia_asociado=log_prev.get("evento_dia_asociado", "") if en_ref else "",
                ruta_mseed_dia=log_prev.get("ruta_mseed_dia", "") if en_ref else "",
                encoding_mseed=log_prev.get("encoding_mseed", ""),
                es_copia_en_referencia=(not en_ref) and bool(sha_val and sha_val in self._sha1_en_referencia),
            )
        self.items_lote.append(it_nuevo)
        idx = len(self.items_lote) - 1
        self._mapa_maestro_por_ruta[cl] = it_nuevo
        self._indice_por_ruta[cl] = idx
        self.nodos_archivo_por_idx[idx] = nodo_arch
        return idx

    def _actualizar_estado_botones_por_seleccion(self, es_archivo: bool, ruta_sel: Optional[Path]) -> None:
        """
        Habilita y deshabilita automáticamente las acciones según lo marcado en el explorador:
        - Las acciones de catálogo DIA/ solo se habilitan dentro del directorio de referencia
          (`Acel-Reg todos`). Fuera de él, solo se permite visualizar y clasificar Sismo/Ruido.
        """
        hay_sel = ruta_sel is not None
        es_carpeta = hay_sel and (not es_archivo)
        en_ref = self._es_en_referencia(ruta_sel) if hay_sel else False

        # Acciones exclusivas de archivo individual (análisis y clasificación)
        for w in (
            self.btn_marcar_sismo,
            self.btn_marcar_ruido,
            self.btn_exportar_series,
            self.btn_exportar_espectro,
            self.btn_exportar_at2,
            self.btn_pdf_completo,
            self.grp_analisis,
        ):
            w.setEnabled(es_archivo)
        for act in self._acciones_solo_archivo:
            act.setEnabled(es_archivo)

        # Acciones de estructura de datos DIA/ (EXCLUSIVAS del directorio de referencia)
        permite_dia_arch = es_archivo and en_ref
        permite_dia_carp = es_carpeta and en_ref
        tip_solo_ref = f"Disponible solo dentro del directorio de referencia '{NOMBRE_CARPETA_REFERENCIA}'."
        for w in (self.btn_insertar_actual_dia, self.btn_comparar_evento_dia, self.cmb_estacion_ref_dia):
            w.setEnabled(permite_dia_arch)
            w.setToolTip("" if en_ref or not hay_sel else tip_solo_ref)

        self.btn_insertar_lote_dia.setEnabled(permite_dia_carp)
        self.btn_insertar_lote_dia.setToolTip("" if en_ref or not hay_sel else tip_solo_ref)
        self.btn_exportar_resumen_csv.setEnabled(es_carpeta)

        self.btn_actualizar_indice.setEnabled(hay_sel)
        self.btn_verificar_dia.setEnabled(hay_sel and en_ref)
        self.btn_verificar_dia.setToolTip("" if en_ref or not hay_sel else tip_solo_ref)
        nom_sel = ruta_sel.name if ruta_sel else ""
        if es_archivo:
            self.btn_verificar_dia.setText(f"1. Relacionar {nom_sel} con DIA/" if nom_sel else "1. Relacionar EVT con DIA/")
            self.btn_insertar_actual_dia.setText("3. Insertar EVT en DIA")
            if hasattr(self, "chk_vincular_solo_sismos"):
                self.chk_vincular_solo_sismos.setEnabled(False)
        else:
            self.btn_verificar_dia.setText(f"1. Relacionar '{nom_sel}' con DIA/" if nom_sel else "1. Relacionar carpeta con DIA/")
            self.btn_insertar_lote_dia.setText(f"3. Insertar '{nom_sel}' (Sismos)" if nom_sel else "3. Insertar Carpeta (Sismos)")
            if hasattr(self, "chk_vincular_solo_sismos"):
                self.chk_vincular_solo_sismos.setEnabled(hay_sel and en_ref)
        self.btn_exportar_mseed.setEnabled(hay_sel)
        self.btn_exportar_mseed.setText("Exportar MiniSEED" if es_archivo else "MiniSEED (Sismos carpeta)")
        self.btn_abrir_dir_evt_explorador.setEnabled(hay_sel)

    def _mostrar_resumen_carpeta_en_visor(self, carpeta: Path) -> None:
        """Muestra en los badges y el banner del visor derecho el resumen de la carpeta marcada."""
        es_raiz = self.carpeta_raiz_lote is not None and self._clave_ruta(carpeta) == self._clave_ruta(self.carpeta_raiz_lote)
        if self._es_en_referencia(carpeta) or es_raiz:
            n_p, n_s, n_r, n_d = self._contar_estados_carpeta(carpeta)
            tot = n_p + n_s + n_r
            etq_carp = f"{NOMBRE_CARPETA_REFERENCIA} (REFERENCIA)" if es_raiz else carpeta.name
            if hasattr(self, "lbl_badge_clasificacion") and hasattr(self, "lbl_badge_catalogo_dia"):
                self.lbl_badge_clasificacion.setText(
                    f"REFERENCIA: {etq_carp}  |  Sismos: {n_s} · Ruido: {n_r} · Pend: {n_p}"
                )
                self.lbl_badge_clasificacion.setStyleSheet(
                    "background-color: #DBEAFE; color: #1E3A8A; font-weight: bold; "
                    "border: 1px solid #93C5FD; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
                )
                self.lbl_badge_catalogo_dia.setText(f"EN CATÁLOGO DIA/: {n_d} / {tot}")
                if n_d > 0:
                    self.lbl_badge_catalogo_dia.setStyleSheet(
                        "background-color: #D1FAE5; color: #065F46; font-weight: bold; "
                        "border: 1px solid #34D399; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
                    )
                else:
                    self.lbl_badge_catalogo_dia.setStyleSheet(
                        "background-color: #F1F5F9; color: #475569; font-weight: bold; "
                        "border: 1px solid #CBD5E1; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
                    )
            self.lbl_banner_evento.setText(
                f"CARPETA DE REFERENCIA SELECCIONADA: {carpeta}\n"
                f"Referencia ({NOMBRE_CARPETA_REFERENCIA}): {tot} EVT  |  "
                f"Sismos: {n_s}  |  Ruido: {n_r}  |  Pendientes: {n_p}  |  En catálogo DIA/: {n_d}\n"
                f"Solo el directorio '{NOMBRE_CARPETA_REFERENCIA}' muestra y vincula información con la estructura DIA/."
            )
        else:
            ep, es, er, ecop, enue = self._contar_estados_externos_carpeta(carpeta)
            tot_ext = ep + es + er
            if hasattr(self, "lbl_badge_clasificacion") and hasattr(self, "lbl_badge_catalogo_dia"):
                self.lbl_badge_clasificacion.setText(
                    f"EXTERNO ({carpeta.name})  |  Sismos: {es} · Ruido: {er} · Pend: {ep}"
                )
                self.lbl_badge_clasificacion.setStyleSheet(
                    "background-color: #F1F5F9; color: #334155; font-weight: bold; "
                    "border: 1px solid #CBD5E1; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
                )
                self.lbl_badge_catalogo_dia.setText(
                    f"CRUCE REF ({NOMBRE_CARPETA_REFERENCIA}): {ecop} copias · {enue} nuevos"
                )
                self.lbl_badge_catalogo_dia.setStyleSheet(
                    "background-color: #FEF3C7; color: #92400E; font-weight: bold; "
                    "border: 1px solid #F59E0B; border-radius: 5px; padding: 4px 12px; font-size: 9.5pt;"
                )
            self.lbl_banner_evento.setText(
                f"CARPETA EXTERNA (FUERA DE REFERENCIA): {carpeta}\n"
                f"Total archivos: {tot_ext}  |  Sismos: {es}  |  Ruido: {er}  |  Pendientes: {ep}\n"
                f"Cruce contra '{NOMBRE_CARPETA_REFERENCIA}': {ecop} copias ya en referencia  |  {enue} registros nuevos (no están en referencia)."
            )
        self.figura.clear()
        self.canvas.draw()

    def _actualizar_delta_conteos_carpeta(
        self,
        carpeta: Path,
        est_ant: str,
        est_nuevo: str,
        en_dia_ant: bool = False,
        en_dia_nuevo: bool = False,
    ) -> None:
        """Ajusta en O(profundidad) el caché de conteos de las carpetas ancestro tras reclasificar un .EVT."""
        dp = (1 if est_nuevo == "Pendiente" else 0) - (1 if est_ant == "Pendiente" else 0)
        ds = (1 if est_nuevo == "Sismo" else 0) - (1 if est_ant == "Sismo" else 0)
        dr = (1 if est_nuevo == "Ruido" else 0) - (1 if est_ant == "Ruido" else 0)
        dd = (1 if en_dia_nuevo else 0) - (1 if en_dia_ant else 0)
        if dp == 0 and ds == 0 and dr == 0 and dd == 0:
            return
        clave_raiz = self._clave_ruta(self.carpeta_raiz_lote) if self.carpeta_raiz_lote else ""
        carp = self._clave_ruta(carpeta)
        while carp:
            c = self._conteos_por_carpeta.get(carp)
            if c is not None:
                c[0] = max(0, c[0] + dp)
                c[1] = max(0, c[1] + ds)
                c[2] = max(0, c[2] + dr)
                c[3] = max(0, c[3] + dd)
            if clave_raiz and carp == clave_raiz:
                break
            padre = os.path.dirname(carp)
            if padre == carp:
                break
            carp = padre

    def _clasificar_y_avanzar(self, estado: str) -> None:
        if not (0 <= self.indice_actual < len(self.items_lote)):
            return
        it = self.items_lote[self.indice_actual]
        est_anterior = it.estado_revision
        it.estado_revision = estado
        it.fecha_revision = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            ruta_log = guardar_item_en_log_carpeta(it)
            # Diferir reescritura del índice maestro completo (se guarda al cerrar o sincronizar)
            self._indice_maestro_sucio = True
            aviso_log = f" (guardado en {ruta_log.name})"
        except Exception as exc:
            aviso_log = f" (aviso log: {exc})"

        if self._es_en_referencia(it.ruta):
            self._actualizar_delta_conteos_carpeta(it.ruta.parent, est_anterior, estado)
        else:
            cl_ext = self._clave_ruta(it.ruta)
            if cl_ext in self._mapa_externos_por_ruta:
                self._mapa_externos_por_ruta[cl_ext]["estado_revision"] = estado
            dp = (1 if estado == "Pendiente" else 0) - (1 if est_anterior == "Pendiente" else 0)
            ds = (1 if estado == "Sismo" else 0) - (1 if est_anterior == "Sismo" else 0)
            dr = (1 if estado == "Ruido" else 0) - (1 if est_anterior == "Ruido" else 0)
            if dp != 0 or ds != 0 or dr != 0:
                clave_raiz = self._clave_ruta(self.carpeta_raiz_lote) if self.carpeta_raiz_lote else ""
                carp = self._clave_ruta(it.ruta.parent)
                while carp:
                    c = self._conteos_externos_por_carpeta.get(carp)
                    if c is not None:
                        c[0] = max(0, c[0] + dp)
                        c[1] = max(0, c[1] + ds)
                        c[2] = max(0, c[2] + dr)
                    if clave_raiz and carp == clave_raiz:
                        break
                    padre = os.path.dirname(carp)
                    if padre == carp:
                        break
                    carp = padre
        self._refrescar_fila_tabla(self.indice_actual, it)
        self._refrescar_resumenes_carpetas(solo_carpeta=it.ruta.parent)
        self._actualizar_barra_progreso()
        if self.cmb_filtro_estado.currentText() != "Todos":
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
                if not it.estacion_homologada:
                    it.estacion_homologada = normalizar_codigo_estacion_evt(self.registro_evt.station_id) or it.estacion_sugerida
                if not it.numero_serie:
                    it.numero_serie = str(self.registro_evt.numero_serie)
                if it.fecha_inicio is None:
                    dt_ok, aviso = corregir_tiempo_reset_1980(self.registro_evt.tiempo_inicio, ruta)
                    it.fecha_inicio = dt_ok
                    it.aviso_reset_1980 = aviso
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

    def _asegurar_espectro_respuesta(self) -> Optional[ResultadoEspectroRespuesta]:
        """Calcula el espectro de respuesta Newmark solo bajo demanda (evita frenar el clic en Vista 1)."""
        if self.espectro_resp_actual is not None:
            return self.espectro_resp_actual
        if self.acel_proc.size == 0 or self.fs_actual <= 0:
            return None
        dt = 1.0 / float(self.fs_actual)
        self.espectro_resp_actual = espectro_respuesta_newmark(
            self.acel_proc,
            dt,
            amortiguamiento=float(self.spin_amortiguamiento.value()) / 100.0,
            t_min=0.05,
            t_max=3.0,
            dt_periodo=0.05,
        )
        return self.espectro_resp_actual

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
        self.espectro_resp_actual = None
        if self.rb_vista_espectros.isChecked():
            self._asegurar_espectro_respuesta()

        self._actualizar_banner()
        self._actualizar_clasificacion_automatica()
        self._poblar_estaciones_referencia_dia(forzar_busqueda=False)
        self._dibujar_vista_activa()

    def _poblar_estaciones_referencia_dia(self, forzar_busqueda: bool = False) -> None:
        """Llena `cmb_estacion_ref_dia` con las estaciones disponibles en DIA/ sin bloquear cada clic."""
        if not hasattr(self, "cmb_estacion_ref_dia"):
            return
        self._mapa_est_ref_dia: Dict[str, Path] = {}
        self._evento_sis_ref_actual: str = ""
        self.cmb_estacion_ref_dia.clear()

        dir_dia = self._directorio_dia_activo()
        if dir_dia is None or not (0 <= self.indice_actual < len(self.items_lote)):
            return

        it = self.items_lote[self.indice_actual]
        ev_sis = it.evento_dia_asociado
        if not ev_sis and forzar_busqueda and it.fecha_inicio is not None and it.fecha_inicio.year > 1995:
            match_txt, _tipo, dt_cat = buscar_evento_en_directorio_dia(
                it.fecha_inicio, dir_dia, tolerancia_min=int(self.spn_tolerancia_dia.value())
            )
            if dt_cat is not None:
                ev_sis = f"{dt_cat.strftime('%Y%m%d_%H%M%S')}.sis"
                it.evento_dia_asociado = ev_sis
                if not it.match_catalogo:
                    it.match_catalogo = match_txt

        if not ev_sis:
            return
        est_map = listar_estaciones_evento_en_dia(dir_dia, ev_sis)
        if est_map:
            self._evento_sis_ref_actual = ev_sis
            self._mapa_est_ref_dia = est_map
            self.cmb_estacion_ref_dia.addItems(sorted(est_map.keys()))

    def abrir_comparacion_evento_dia(self) -> None:
        """Abre la ventana emergente de comparación Tiempo + FFT contra una estación del catálogo DIA/."""
        if self.acel_proc.size == 0 or self.fourier_actual is None:
            QMessageBox.information(self, "Sin evento cargado", "Seleccione primero un archivo .EVT válido.")
            return
        if not getattr(self, "_mapa_est_ref_dia", None):
            self._poblar_estaciones_referencia_dia(forzar_busqueda=True)
        if not getattr(self, "_mapa_est_ref_dia", None):
            QMessageBox.information(
                self,
                "Sin estación de referencia en DIA/",
                "No se encontraron archivos MiniSEED de referencia en DIA/ para el evento coincidente "
                f"(tolerancia ±{self.spn_tolerancia_dia.value()} min).",
            )
            return

        est_sel = self.cmb_estacion_ref_dia.currentText()
        est_evt = self.items_lote[self.indice_actual].estacion_homologada if 0 <= self.indice_actual < len(self.items_lote) else ""
        nom_evt = self.ruta_actual.name if self.ruta_actual else ""
        dir_dia = self._directorio_dia_activo()
        ubicacion_sismo = (
            obtener_ubicacion_sismo_en_dia(dir_dia, self._evento_sis_ref_actual)
            if (dir_dia is not None and self._evento_sis_ref_actual)
            else None
        )

        # Preparar todos los canales disponibles del .EVT para conmutar dentro del diálogo
        canales_evt_map: Dict[str, tuple] = {}
        canal_ini = self.cmb_canal.currentText()
        unidad_act = self.cmb_unidad.currentText()
        if self.registro_evt is not None and self.registro_evt.canales_seleccionados:
            t_vec = self.registro_evt.vector_tiempo()
            fs_ev = float(self.registro_evt.frecuencia_muestreo)
            for num_ch in self.registro_evt.canales_seleccionados:
                ch = self.registro_evt.canales.get(num_ch)
                if ch is None:
                    continue
                etq = f"Ch {num_ch} ({ch.chan_id})"
                if etq == canal_ini and self.acel_proc.size > 0 and self.fourier_actual is not None:
                    canales_evt_map[etq] = (
                        self.tiempo_actual,
                        self.acel_proc,
                        self.fourier_actual.frecuencias_hz,
                        self.fourier_actual.amplitud_p1,
                    )
                else:
                    y_ch = ch.obtener_en_unidades(
                        unidad=unidad_act,
                        bits_ad=self.registro_evt.bits_ad,
                        gravedad_gal=GRAVEDAD_CUENCA_GAL,
                    )
                    if y_ch.size > 0:
                        y_ch = y_ch - float(np.mean(y_ch))
                    f_ch = espectro_fourier(y_ch, fs_ev)
                    canales_evt_map[etq] = (t_vec, y_ch, f_ch.frecuencias_hz, f_ch.amplitud_p1)
        elif self.stream_mseed is not None and len(self.stream_mseed) > 0:
            for tr in self.stream_mseed:
                etq = f"{tr.stats.station}.{tr.stats.channel}"
                fs_tr = float(tr.stats.sampling_rate) if tr.stats.sampling_rate > 0 else 100.0
                y_tr = np.asarray(tr.data, dtype=np.float64)
                if y_tr.size > 0:
                    y_tr = y_tr - float(np.mean(y_tr))
                t_tr = np.arange(y_tr.size, dtype=np.float64) / fs_tr
                f_tr = espectro_fourier(y_tr, fs_tr)
                canales_evt_map[etq] = (t_tr, y_tr, f_tr.frecuencias_hz, f_tr.amplitud_p1)

        dlg = DialogoCompararEventoDIA(
            evento_sis=self._evento_sis_ref_actual,
            estaciones_mseed=self._mapa_est_ref_dia,
            estacion_inicial=est_sel,
            titulo_evt=f"{est_evt} — {nom_evt}",
            tiempo_evt=self.tiempo_actual,
            senal_evt=self.acel_proc,
            freqs_evt=self.fourier_actual.frecuencias_hz,
            fft_evt=self.fourier_actual.amplitud_p1,
            unidad_evt=unidad_act,
            codigo_estacion_evt=est_evt,
            ubicacion_sismo=ubicacion_sismo,
            canales_evt=canales_evt_map,
            canal_evt_inicial=canal_ini,
            parent=self,
        )
        dlg.exec_()

    def _actualizar_clasificacion_automatica(self) -> None:
        """Muestra las métricas del clasificador para el evento actual (solo referencia)."""
        if not hasattr(self, "lbl_clasificacion"):
            return
        if self.acel_cruda.size == 0 or self.fs_actual <= 0:
            self.lbl_clasificacion.setText("Sin evento analizado.")
            return
        try:
            metricas = analizar_evento(self.acel_cruda, float(self.fs_actual))
        except Exception as error:  # noqa: BLE001 - se informa en el panel
            self.lbl_clasificacion.setText(f"No se pudo analizar la señal: {error}")
            return
        if metricas is None:
            self.lbl_clasificacion.setText("Señal demasiado corta para analizar.")
            return
        self.lbl_clasificacion.setText(texto_resumen(metricas))

    def _actualizar_banner(self) -> None:
        m = self.metricas_actuales
        f = self.fourier_actual
        er = self.espectro_resp_actual
        if m is None or f is None:
            return
        it = self.items_lote[self.indice_actual] if 0 <= self.indice_actual < len(self.items_lote) else None
        est = it.estacion_homologada if it else "-"
        ser = (it.numero_serie if it and it.numero_serie else "") or (
            str(self.registro_evt.numero_serie) if (self.registro_evt is not None and self.registro_evt.numero_serie) else "-"
        )
        clasif = (it.estado_revision if it else "Pendiente").upper()
        fecha = it.fecha_inicio.strftime("%Y-%m-%d %H:%M:%S") if (it and it.fecha_inicio) else "-"
        fecha_desc = ""
        if self.ruta_actual is not None:
            for parte in reversed(self.ruta_actual.parts[:-1]):
                if len(parte) == 8 and parte.isdigit() and parte.startswith(("19", "20")):
                    fecha_desc = parte
                    break
        desc_txt = f" | Descarga: {fecha_desc}" if fecha_desc else ""
        if it is not None and not self._es_en_referencia(it.ruta):
            cruce_txt = "COPIA EN REF" if (it.es_copia_en_referencia or (it.sha1 and it.sha1 in self._sha1_en_referencia)) else "NUEVO (fuera ref.)"
            linea1 = f"[{clasif}] Serial: #{ser} | Est: {est} | Archivo: {self.ruta_actual.name if self.ruta_actual else '-'}{desc_txt} | Equipo: {fecha} | Ref: {cruce_txt}"
        else:
            match = it.match_catalogo if (it and it.match_catalogo) else "Sin catálogo"
            linea1 = f"[{clasif}] Serial: #{ser} | Est: {est} | Archivo: {self.ruta_actual.name if self.ruta_actual else '-'}{desc_txt} | Equipo: {fecha} | Catálogo: {match}"
        sa_txt = f" | Sa_max: {er.sa_max:.3f} (T={er.periodo_sa_max_s:.2f} s)" if er is not None else ""
        linea2 = (
            f"PGA: {m.pga:.3f} {m.unidad_acel} | PGV: {m.pgv:.3f} {m.unidad_vel} | "
            f"PGD: {m.pgd:.4f} {m.unidad_desp} | Arias: {m.intensidad_arias_ms:.5f} m/s | "
            f"D5-95: {m.duracion_d5_95_s:.2f} s | f_dom: {f.frecuencia_predominante_hz:.2f} Hz{sa_txt}"
        )
        self.lbl_banner_evento.setText(f"{linea1}\n{linea2}")
        self._actualizar_badges_estado_archivo(it)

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
            er = self._asegurar_espectro_respuesta()
            if er is not None:
                self._actualizar_banner()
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
        self._asegurar_espectro_respuesta()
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
        self._asegurar_espectro_respuesta()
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
        ruta_manual = DIR_SRC.parent.parent.parent / "acel_rsa" / "MANUAL_DE_USO_ACEL_RSA.md"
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
            "ingeniería inversa de KW2ASC32/KW2CNTS32, sin VirtualBox), inserción\n"
            "atómica en catálogo DIA/ y análisis acelerográfico con salidas estándar\n"
            "MiniSEED / CSV / PEER .AT2 / PDF.",
        )

    # ------------------------------------------------------------------
    # BANNER DE CONTEXTO (DIRECTORIO EVT + CLASIFICATORIO) E INSERCIÓN DIA/
    # ------------------------------------------------------------------
    def _actualizar_banner_contexto(self) -> None:
        """Hace notorio en la cabecera el directorio de EVT y el clasificatorio existente."""
        if not hasattr(self, "lbl_banner_dir_evt"):
            return

        carpeta_mostrar: Optional[Path] = self.carpeta_raiz_lote
        if carpeta_mostrar is None and self.ruta_actual is not None:
            carpeta_mostrar = self.ruta_actual.parent

        if carpeta_mostrar is not None:
            self.lbl_banner_dir_evt.setText(
                f"<b>Directorio EVT:</b> <span style='color:#1E3A8A;'>{carpeta_mostrar}</span>"
            )
            self.btn_abrir_dir_evt_explorador.setEnabled(carpeta_mostrar.is_dir())
        else:
            self.lbl_banner_dir_evt.setText(
                "<b>Directorio EVT:</b> (Ninguna carpeta abierta — elija 'Abrir Carpeta (Lote)...')"
            )
            self.btn_abrir_dir_evt_explorador.setEnabled(False)

        if not self.items_lote:
            self.lbl_banner_clasificatorio.setText(
                "<b>Clasificatorio (clasificacion_evt.csv):</b> Sin lote cargado."
            )
            self.btn_abrir_clasificatorio_csv.setEnabled(False)
            return

        carpetas_unicas = sorted({it.ruta.parent for it in self.items_lote})
        logs_existentes = [c / NOMBRE_LOG_CARPETA for c in carpetas_unicas if (c / NOMBRE_LOG_CARPETA).is_file()]
        ruta_maestro = (self.carpeta_raiz_lote / NOMBRE_INDICE_MAESTRO) if self.carpeta_raiz_lote else None
        tiene_maestro = bool(ruta_maestro and ruta_maestro.is_file())
        n_sismo = sum(1 for it in self.items_lote if it.estado_revision == "Sismo")
        n_ruido = sum(1 for it in self.items_lote if it.estado_revision == "Ruido")
        n_pend = sum(1 for it in self.items_lote if it.estado_revision == "Pendiente")
        n_ins = sum(
            1 for it in self.items_lote
            if it.en_catalogo_dia == "SI" or it.estado_insercion_dia == "Insertado"
        )

        if tiene_maestro:
            self.lbl_banner_clasificatorio.setText(
                f"<b>Índice Maestro ({NOMBRE_INDICE_MAESTRO}):</b> "
                f"<span style='color:#166534; font-weight:bold;'>ACTIVO ({len(self.items_lote)} únicos)</span> "
                f"| Sismos: <b>{n_sismo}</b> · Ruido: <b>{n_ruido}</b> · Pendientes: <b>{n_pend}</b> · "
                f"<span style='color:#1D4ED8;'>En DIA: <b>{n_ins}</b></span>"
            )
            self.btn_abrir_clasificatorio_csv.setEnabled(True)
        elif logs_existentes:
            self.lbl_banner_clasificatorio.setText(
                f"<b>Clasificatorio existente ({NOMBRE_LOG_CARPETA}):</b> "
                f"<span style='color:#166534; font-weight:bold;'>{len(logs_existentes)}/{len(carpetas_unicas)} carpeta(s) con registro</span> "
                f"| Sismos: <b>{n_sismo}</b> · Ruido: <b>{n_ruido}</b> · Pendientes: <b>{n_pend}</b> · "
                f"<span style='color:#1D4ED8;'>En DIA: <b>{n_ins}</b></span>"
            )
            self.btn_abrir_clasificatorio_csv.setEnabled(True)
        else:
            self.lbl_banner_clasificatorio.setText(
                f"<b>Clasificatorio ({NOMBRE_INDICE_MAESTRO}):</b> "
                f"<span style='color:#92400E;'>Sin índice previo (pulse 'Actualizar Índice Maestro')</span> "
                f"| Eventos cargados: <b>{len(self.items_lote)}</b>"
            )
            self.btn_abrir_clasificatorio_csv.setEnabled(False)

    def _abrir_carpeta_evt_explorador(self) -> None:
        carpeta = self.carpeta_raiz_lote or (self.ruta_actual.parent if self.ruta_actual else None)
        if carpeta and carpeta.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def _abrir_clasificatorio_actual(self) -> None:
        candidatos: List[Path] = []
        if self.carpeta_raiz_lote is not None:
            candidatos.append(self.carpeta_raiz_lote / NOMBRE_INDICE_MAESTRO)
            candidatos.append(self.carpeta_raiz_lote / NOMBRE_LOG_CARPETA)
        if 0 <= self.indice_actual < len(self.items_lote):
            candidatos.append(self.items_lote[self.indice_actual].ruta.parent / NOMBRE_LOG_CARPETA)
        for it in self.items_lote:
            p = it.ruta.parent / NOMBRE_LOG_CARPETA
            if p not in candidatos:
                candidatos.append(p)
        ruta_log = next((p for p in candidatos if p.is_file()), None)
        if ruta_log is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta_log)))
        else:
            QMessageBox.information(self, "Clasificatorio", "Aún no existe un archivo clasificacion_evt.csv en la carpeta.")

    def _configurar_menu_herramientas_evt(self) -> None:
        """Expone en el banner superior los comandos del menú Herramientas/Manual del programa independiente."""
        if not hasattr(self, "btn_herramientas_evt"):
            return
        menu_herr = QMenu(self.btn_herramientas_evt)
        act_hdr = menu_herr.addAction("Ver Cabecera .HDR del EVT actual", self.mostrar_visor_hdr)
        menu_herr.addSeparator()
        act_asc = menu_herr.addAction(
            "Exportar formato Kinemetrics Voltios (KW2ASC)",
            lambda: self._exportar_kinemetrics("kw2asc"),
        )
        act_cnts = menu_herr.addAction(
            "Exportar formato Kinemetrics Gales (KW2CNTS -G)",
            lambda: self._exportar_kinemetrics("kw2cnts"),
        )
        menu_herr.addSeparator()
        menu_herr.addAction("Reparar duplicados huérfanos en carpeta actual", self._reparar_duplicados_carpeta_actual)
        menu_herr.addAction("Cargar Lista CSV externa...", self.abrir_lista_csv_dialogo)
        menu_herr.addAction("Manual Completo Acel-RSA (.md)", self.mostrar_manual_ayuda)
        self._acciones_solo_archivo = [act_hdr, act_asc, act_cnts]
        self.btn_herramientas_evt.setMenu(menu_herr)

    def _reparar_duplicados_carpeta_actual(self) -> None:
        """Rehabilita en disco los registros `Duplicado` cuyo archivo original fue borrado."""
        carp = self.carpeta_seleccionada_explorador or self.carpeta_raiz_lote
        if carp is None or not carp.is_dir():
            QMessageBox.information(self, "Sin carpeta", "Seleccione primero una carpeta en el explorador.")
            return
        n_carp, n_filas = reparar_duplicados_huerfanos_carpeta(carp)
        if n_filas > 0:
            self._cargar_explorador_raiz(self.carpeta_raiz_lote or carp)
            QMessageBox.information(
                self,
                "Duplicados huérfanos reparados",
                f"Se rehabilitaron {n_filas} archivo(s) .EVT en {n_carp} subcarpeta(s) bajo:\n{carp}\n\n"
                "Ahora figuran como 'Pendiente' y puede clasificarlos y vincularlos con normalidad.",
            )
        else:
            QMessageBox.information(
                self,
                "Sin duplicados huérfanos",
                f"No se encontraron registros 'Duplicado' huérfanos bajo:\n{carp}",
            )

    def _solicitar_volver_menu(self) -> None:
        if self._cerrando:
            return
        self._cerrando = True
        self.limpiar_estado()
        self.cerrado.emit()

    def limpiar_estado(self) -> None:
        """Guarda cambios diferidos del índice maestro, limpia figuras y detiene hilos activos."""
        if getattr(self, "_indice_maestro_sucio", False):
            try:
                if self.carpeta_raiz_lote and (self.carpeta_raiz_lote / NOMBRE_INDICE_MAESTRO).is_file():
                    guardar_indice_maestro(self.carpeta_raiz_lote, self.items_lote)
                self._indice_maestro_sucio = False
            except Exception:
                pass
        if self._hilo_activo is not None and self._hilo_activo.isRunning():
            try:
                if hasattr(self._hilo_activo, "cancelar"):
                    self._hilo_activo.cancelar()
                self._hilo_activo.wait(2000)
            except Exception:
                pass
        try:
            self.figura.clear()
            self.canvas.draw()
        except Exception:
            pass
        if self.stream_mseed is not None:
            try:
                self.stream_mseed.clear()
            except Exception:
                pass
            self.stream_mseed = None
        gc.collect()

    def _obtener_directorio_dia_o_avisar(self) -> Optional[Path]:
        dir_dia = self._directorio_dia_activo()
        if dir_dia is None:
            QMessageBox.warning(
                self,
                "Catálogo DIA/ no definido",
                "Seleccione primero una carpeta válida en 'Catálogo DIA:' antes de insertar eventos.",
            )
            return None
        return dir_dia

    def _aplicar_resultado_insercion_a_item(self, idx: int, res: ResultadoInsercionDIA) -> None:
        if not (0 <= idx < len(self.items_lote)):
            return
        it = self.items_lote[idx]
        it.estado_insercion_dia = res.estado
        if res.archivo_evento_sis:
            it.evento_dia_asociado = res.archivo_evento_sis
        if res.ruta_mseed:
            it.ruta_mseed_dia = res.ruta_mseed
            it.ruta_mseed_exportado = Path(res.ruta_mseed).name
        if res.encoding_mseed:
            it.encoding_mseed = res.encoding_mseed
        if res.insertado:
            it.en_catalogo_dia = "SI"
            it.match_catalogo = f"{res.tipo_evento} ({res.archivo_evento_sis})"
            if it.estado_revision == "Pendiente":
                it.estado_revision = "Sismo"
                it.fecha_revision = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        elif res.estado == "No encontrado":
            it.en_catalogo_dia = "NO"
        elif res.estado in ("Descartado", "Error"):
            it.en_catalogo_dia = "DESCARTADO"
        guardar_item_en_log_carpeta(it)
        if self.carpeta_raiz_lote and (self.carpeta_raiz_lote / NOMBRE_INDICE_MAESTRO).is_file():
            guardar_indice_maestro(self.carpeta_raiz_lote, self.items_lote)
        self._refrescar_fila_tabla(idx, it)
        self._reconstruir_indices_memoria()
        self._refrescar_resumenes_carpetas()
        self._actualizar_banner_contexto()

    # ------------------------------------------------------------------
    # ESTRUCTURA POR FECHA (VALIDADA), ÍNDICE MAESTRO (QThread) Y CRUCE DIA/
    # ------------------------------------------------------------------
    def abrir_por_estructura_fecha(self) -> None:
        """Valida que la carpeta elegida cumpla la estructura por años (AAAA) antes de cargar."""
        base_ini = str(self.carpeta_raiz_lote or RUTA_ACEL_DEFECTO if RUTA_ACEL_DEFECTO.is_dir() else Path.home())
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta de estación (estructura por año AAAA)", base_ini)
        if not carpeta:
            return
        ruta = Path(carpeta)
        valida, mensaje, anios, mapa_subs = validar_estructura_por_fecha(ruta)
        if not valida:
            QMessageBox.warning(self, "Estructura por fecha no válida", mensaje)
            self.widget_filtro_fecha.setVisible(False)
            return

        self._dir_por_fecha_raiz = ruta
        self._mapa_anios_fecha = mapa_subs
        self.cmb_anio_evt.blockSignals(True)
        self.cmb_anio_evt.clear()
        self.cmb_anio_evt.addItems(anios)
        self.cmb_anio_evt.blockSignals(False)
        self._actualizar_subdirs_fecha(anios[0])
        self.widget_filtro_fecha.setVisible(True)
        self.barra_estado.showMessage(mensaje, 6000)

    def _actualizar_subdirs_fecha(self, anio: str) -> None:
        self.cmb_subdir_evt.clear()
        self.cmb_subdir_evt.addItem("Todos")
        if anio and anio in self._mapa_anios_fecha:
            self.cmb_subdir_evt.addItems(self._mapa_anios_fecha[anio])

    def _cargar_lote_por_fecha(self) -> None:
        if self._dir_por_fecha_raiz is None:
            return
        anio = self.cmb_anio_evt.currentText().strip()
        subdir = self.cmb_subdir_evt.currentText().strip()
        if not anio:
            return
        objetivo = self._dir_por_fecha_raiz / anio
        if subdir and subdir != "Todos":
            objetivo = objetivo / subdir
        if not objetivo.is_dir():
            QMessageBox.warning(self, "Carpeta inválida", f"No existe: {objetivo}")
            return

        self.carpeta_raiz_lote = objetivo
        self._actualizar_modo_lote(True, f"{self._dir_por_fecha_raiz.name}/{anio}" + (f"/{subdir}" if subdir != "Todos" else ""))
        prog = QProgressDialog(f"Cargando estructura por fecha ({objetivo.name})...", "Cancelar", 0, 100, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.show()

        def _cb(actual: int, total: int, nombre: str) -> bool:
            prog.setMaximum(max(1, total))
            prog.setValue(actual)
            prog.setLabelText(f"({actual}/{total}) {nombre}")
            QApplication.processEvents()
            return not prog.wasCanceled()

        items, _tot, dups = escanear_carpeta_evt(
            objetivo,
            deduplicar_sha1=True,
            motor=self._motor_seleccionado(),
            directorio_dia=self._directorio_dia_activo(),
            persistir_log_por_carpeta=True,
            callback_progreso=_cb,
        )
        prog.close()
        self._cargar_items_en_tabla(items)
        self.barra_estado.showMessage(f"Estructura por fecha cargada: {len(items)} únicos ({dups} duplicados omitidos).", 6000)

    def actualizar_indice_maestro_dialogo(self) -> None:
        """Genera o actualiza `indice_maestro_evt.csv` en segundo plano (QThread) y lo carga ahí mismo."""
        raiz = self.carpeta_raiz_lote
        if raiz is None or not raiz.is_dir():
            ini = str(RUTA_ACEL_DEFECTO if RUTA_ACEL_DEFECTO.is_dir() else Path.home())
            sel = QFileDialog.getExistingDirectory(self, "Seleccionar directorio raíz de EVT (ej. E:\\Mi unidad\\ACEL)", ini)
            if not sel:
                return
            raiz = Path(sel)
            self.carpeta_raiz_lote = raiz

        prog = QProgressDialog(f"Actualizando {NOMBRE_INDICE_MAESTRO} en {raiz}...", "Cancelar", 0, 100, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.show()

        hilo = HiloActualizarIndiceMaestro(raiz, motor=self._motor_seleccionado(), parent=self)
        self._hilo_activo = hilo
        self.btn_actualizar_indice.setEnabled(False)
        self.btn_verificar_dia.setEnabled(False)

        def _on_prog(act: int, tot: int, txt: str) -> None:
            prog.setMaximum(max(1, tot))
            prog.setValue(act)
            prog.setLabelText(f"({act}/{tot}) {txt}")

        def _on_fin(items_res: List[ItemLoteEVT], stats: Dict[str, int]) -> None:
            prog.close()
            self.btn_actualizar_indice.setEnabled(True)
            self.btn_verificar_dia.setEnabled(True)
            self._hilo_activo = None
            self._cargar_explorador_raiz(raiz)
            QMessageBox.information(
                self,
                "Índice Maestro actualizado",
                f"Archivo maestro guardado en:\n{raiz / NOMBRE_INDICE_MAESTRO}\n\n"
                f"Clasificatorios leídos: {stats.get('logs_leidos', 0)}\n"
                f"EVT desde clasificatorios: {stats.get('evt_desde_logs', 0)}\n"
                f"EVT nuevos escaneados: {stats.get('evt_nuevos_leidos', 0)}\n"
                f"Duplicados omitidos (SHA-1): {stats.get('duplicados_omitidos', 0)}\n"
                f"Total eventos únicos en índice: {stats.get('total_unicos', 0)}",
            )

        def _on_err(msg: str) -> None:
            prog.close()
            self.btn_actualizar_indice.setEnabled(True)
            self.btn_verificar_dia.setEnabled(True)
            self._hilo_activo = None
            QMessageBox.critical(self, "Error actualizando índice maestro", msg)

        prog.canceled.connect(hilo.cancelar)
        hilo.progreso.connect(_on_prog)
        hilo.finalizado.connect(_on_fin)
        hilo.error.connect(_on_err)
        hilo.start()

    def _integrar_items_vinculados(self, items_vinc: List[ItemLoteEVT]) -> None:
        """Fusiona los `ItemLoteEVT` vinculados en `self.items_lote` y refresca nodos visibles sin syscalls."""
        for it_v in items_vinc:
            cl = self._clave_ruta(it_v.ruta)
            idx = self._indice_por_ruta.get(cl)
            if idx is not None and 0 <= idx < len(self.items_lote):
                self.items_lote[idx] = it_v
            else:
                self.items_lote.append(it_v)
                idx = len(self.items_lote) - 1
                self._indice_por_ruta[cl] = idx
            self._mapa_maestro_por_ruta[cl] = it_v
            self._refrescar_fila_tabla(idx, it_v)

        self._reconstruir_indices_memoria()

        # Refrescar también nodos ya desplegados en el árbol que aún no estuvieran en nodos_archivo_por_idx
        def _refrescar_nodos_arbol(nodo: QTreeWidgetItem) -> None:
            dato = nodo.data(0, Qt.UserRole)
            if isinstance(dato, tuple) and dato[0] == "file":
                cl = self._clave_ruta(dato[1])
                it_m = self._mapa_maestro_por_ruta.get(cl)
                if it_m is not None:
                    en_dia = (it_m.en_catalogo_dia == "SI") or (it_m.estado_insercion_dia == "Insertado")
                    self._aplicar_estilo_nodo_archivo(
                        nodo=nodo,
                        nombre_arch=it_m.ruta.name,
                        est_rev=it_m.estado_revision,
                        est_cod=it_m.estacion_homologada or "-",
                        en_dia=en_dia,
                        ev_dia=it_m.evento_dia_asociado or "",
                        match_cat=it_m.match_catalogo or "",
                        estado_ins=it_m.estado_insercion_dia or "",
                    )
            for j in range(nodo.childCount()):
                _refrescar_nodos_arbol(nodo.child(j))

        for top_i in range(self.arbol_eventos.topLevelItemCount()):
            _refrescar_nodos_arbol(self.arbol_eventos.topLevelItem(top_i))

        self._reconstruir_indices_memoria()
        self._refrescar_resumenes_carpetas()
        self._actualizar_barra_progreso()
        if self.cmb_filtro_estado.currentText() != "Todos":
            self._aplicar_filtro_tabla()
        self._actualizar_banner_contexto()

    def verificar_lote_en_dia(self) -> None:
        """
        Vincula la selección actual del explorador (archivo `.EVT` individual o directorio)
        contra las matrices diarias del catálogo `DIA/`, detectando `AAAAMMDD_hhmmss.sis`
        y `en_catalogo_dia` (`SI`/`NO`) y actualizando `clasificacion_evt.csv` e índice maestro.
        """
        dir_dia = self._obtener_directorio_dia_o_avisar()
        if dir_dia is None:
            return

        objetivo: Optional[Path] = None
        if self.ruta_actual is not None and self.ruta_actual.is_file():
            objetivo = self.ruta_actual.resolve()
        elif self.carpeta_seleccionada_explorador is not None and self.carpeta_seleccionada_explorador.is_dir():
            objetivo = self.carpeta_seleccionada_explorador.resolve()
        elif self.carpeta_raiz_lote is not None and self.carpeta_raiz_lote.is_dir():
            objetivo = self.carpeta_raiz_lote.resolve()

        if objetivo is None:
            QMessageBox.information(self, "Sin selección", "Seleccione una carpeta o un archivo .EVT en el explorador.")
            return

        tol = int(self.spn_tolerancia_dia.value())
        corr_1980 = bool(self.chk_corregir_1980.isChecked())
        motor = self._motor_seleccionado()

        # Caso 1: Archivo .EVT individual (respuesta inmediata sin QThread)
        if objetivo.is_file():
            items_vinc, res = vincular_seleccion_con_dia(
                objetivo,
                dir_dia,
                items_existentes=self.items_lote,
                tolerancia_min=tol,
                corregir_1980=corr_1980,
                motor=motor,
                persistir_logs_locales=True,
            )
            self._integrar_items_vinculados(items_vinc)
            if self.carpeta_raiz_lote and (self.carpeta_raiz_lote / NOMBRE_INDICE_MAESTRO).is_file():
                guardar_indice_maestro(self.carpeta_raiz_lote, self.items_lote)
            if items_vinc:
                it_u = items_vinc[0]
                self._actualizar_banner()
                self._poblar_estaciones_referencia_dia()
                estado_txt = (
                    f"Evento vinculado: {it_u.evento_dia_asociado or 'Sin coincidencia'}\n"
                    f"En catálogo DIA/: {it_u.en_catalogo_dia or 'NO'}\n"
                    f"Clasificación: {it_u.estado_revision}  |  Estación: {it_u.estacion_homologada or '-'}"
                )
                QMessageBox.information(self, f"Vínculo DIA/ — {objetivo.name}", estado_txt)
            else:
                QMessageBox.information(self, "Vínculo DIA/", f"No se pudo vincular el archivo: {objetivo.name}")
            return

        # Caso 2: Carpeta seleccionada (ejecución en segundo plano con QThread)
        solo_sismos = bool(self.chk_vincular_solo_sismos.isChecked()) if hasattr(self, "chk_vincular_solo_sismos") else True
        prog = QProgressDialog(f"Relacionando carpeta '{objetivo.name}' contra {dir_dia}...", "Cancelar", 0, 100, self)
        prog.setWindowModality(Qt.WindowModal)
        prog.show()

        hilo = HiloVerificarCatalogoDIA(
            ruta_objetivo=objetivo,
            directorio_dia=dir_dia,
            items_existentes=self.items_lote,
            tolerancia_min=tol,
            corregir_1980=corr_1980,
            motor=motor,
            solo_sismos=solo_sismos,
            parent=self,
        )
        self._hilo_activo = hilo
        self.btn_verificar_dia.setEnabled(False)
        self.btn_actualizar_indice.setEnabled(False)

        def _on_prog(act: int, tot: int, txt: str) -> None:
            prog.setMaximum(max(1, tot))
            prog.setValue(act)
            prog.setLabelText(f"({act}/{tot}) {txt}")

        def _on_fin(items_vinc: List[ItemLoteEVT], resumen: Dict[str, int]) -> None:
            prog.close()
            self.btn_verificar_dia.setEnabled(True)
            self.btn_actualizar_indice.setEnabled(True)
            self._hilo_activo = None
            self._integrar_items_vinculados(items_vinc)
            if self.carpeta_raiz_lote and self.carpeta_raiz_lote.is_dir():
                guardar_indice_maestro(self.carpeta_raiz_lote, self.items_lote)
            if self.carpeta_seleccionada_explorador and self.ruta_actual is None:
                self._mostrar_resumen_carpeta_en_visor(self.carpeta_seleccionada_explorador)
            QMessageBox.information(
                self,
                f"Vínculo contra DIA/ completado ({objetivo.name})",
                f"EVT procesados en la carpeta: {resumen.get('total_procesados', 0)}\n"
                f"Vinculados a evento AAAAMMDD_hhmmss.sis: {resumen.get('vinculados_evento', 0)}\n"
                f"Ya considerados en DIA/ (SI): {resumen.get('ya_en_dia', 0)}\n"
                f"Faltan en DIA/ (NO): {resumen.get('faltan_en_dia', 0)}\n"
                f"Sin CSV diario encontrado: {resumen.get('sin_csv_dia', 0)}\n"
                f"Sin fecha / Reloj 1980: {resumen.get('sin_fecha_o_reset', 0)}",
            )

        def _on_err(msg: str) -> None:
            prog.close()
            self.btn_verificar_dia.setEnabled(True)
            self.btn_actualizar_indice.setEnabled(True)
            self._hilo_activo = None
            QMessageBox.critical(self, "Error vinculando contra DIA/", msg)

        prog.canceled.connect(hilo.cancelar)
        hilo.progreso.connect(_on_prog)
        hilo.finalizado.connect(_on_fin)
        hilo.error.connect(_on_err)
        hilo.start()

    def insertar_actual_en_dia(self) -> None:
        """Inserta el archivo .EVT actualmente seleccionado en el catálogo DIA/."""
        if self.ruta_actual is None or self.ruta_actual.suffix.lower() != ".evt":
            QMessageBox.information(self, "Sin archivo .EVT", "Seleccione primero un archivo .EVT para insertar en DIA/.")
            return
        dir_dia = self._obtener_directorio_dia_o_avisar()
        if dir_dia is None:
            return

        dir_serial: Optional[str] = None
        if self.chk_destino_serial.isChecked():
            dir_serial = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta destino por serial")
            if not dir_serial:
                return

        est_forzada = None
        if 0 <= self.indice_actual < len(self.items_lote):
            est_forzada = self.items_lote[self.indice_actual].estacion_homologada or None

        res = insertar_evt_en_dia(
            self.ruta_actual,
            directorio_dia=dir_dia,
            tolerancia_minutos=int(self.spn_tolerancia_dia.value()),
            corregir_reset_1980_activo=self.chk_corregir_1980.isChecked(),
            motor=self._motor_seleccionado(),
            estacion_forzada=est_forzada,
            directorio_destino_serial=dir_serial,
        )
        self._aplicar_resultado_insercion_a_item(self.indice_actual, res)

        if res.insertado:
            QMessageBox.information(
                self,
                "Evento insertado en DIA/",
                f"Estación: {res.estacion}  |  Token: {res.token_estacion} (col {res.columna_matriz})\n"
                f"Evento: {res.archivo_evento_sis} ({res.tipo_evento})\n"
                f"Encoding: {res.encoding_mseed}\n"
                f"MiniSEED: {res.ruta_mseed}\n"
                f"Matriz actualizada: {res.ruta_csv_dia}",
            )
        else:
            QMessageBox.warning(
                self,
                f"No insertado ({res.estado})",
                f"Archivo: {self.ruta_actual.name}\nMotivo: {res.motivo}",
            )

    def insertar_lote_en_dia(self) -> None:
        """Inserta en lote en DIA/ todos los .EVT clasificados como 'Sismo' aún no insertados."""
        dir_dia = self._obtener_directorio_dia_o_avisar()
        if dir_dia is None:
            return

        carp_alcance = self.carpeta_seleccionada_explorador or self.carpeta_raiz_lote
        if carp_alcance is None or not carp_alcance.is_dir():
            QMessageBox.information(self, "Sin carpeta", "Seleccione una carpeta en el explorador para insertar en lote.")
            return

        # Recolectar Sismos pendientes tanto de memoria como de clasificacion_evt.csv locales (cualquier estructura)
        items_sismos = recolectar_sismos_pendientes_en_carpeta(carp_alcance, items_existentes=self.items_lote)
        mapa_idx = {str(it.ruta.resolve()): i for i, it in enumerate(self.items_lote)}
        candidatos: List[Tuple[int, ItemLoteEVT]] = []
        for it_s in items_sismos:
            r_str = str(it_s.ruta.resolve())
            if r_str in mapa_idx:
                idx = mapa_idx[r_str]
            else:
                self.items_lote.append(it_s)
                idx = len(self.items_lote) - 1
                mapa_idx[r_str] = idx
                self._mapa_maestro_por_ruta[r_str] = it_s
            candidatos.append((idx, self.items_lote[idx]))
        if not candidatos:
            QMessageBox.information(
                self,
                "Inserción en lote",
                f"No hay eventos .EVT marcados como 'Sismo' pendientes de insertar en DIA/ bajo:\n{carp_alcance}",
            )
            return

        resp = QMessageBox.question(
            self,
            "Confirmar inserción en catálogo DIA/",
            f"Se procesarán {len(candidatos)} archivo(s) .EVT clasificados como 'Sismo'\n"
            f"hacia el catálogo DIA/:\n{dir_dia}\n\n"
            f"Tolerancia: ±{self.spn_tolerancia_dia.value()} min  |  "
            f"Corregir 1980: {'Sí' if self.chk_corregir_1980.isChecked() else 'No'}\n\n"
            "¿Desea continuar?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return

        dir_serial: Optional[str] = None
        if self.chk_destino_serial.isChecked():
            dir_serial = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta destino por serial")
            if not dir_serial:
                return

        prog = QProgressDialog("Insertando eventos en catálogo DIA/...", "Cancelar", 0, len(candidatos), self)
        prog.setWindowModality(Qt.WindowModal)
        prog.show()

        resultados: List[ResultadoInsercionDIA] = []
        insertados = 0
        for k, (idx, it) in enumerate(candidatos, start=1):
            if prog.wasCanceled():
                break
            prog.setValue(k - 1)
            prog.setLabelText(f"({k}/{len(candidatos)}) {it.ruta.name}...")
            QApplication.processEvents()

            res = insertar_evt_en_dia(
                it.ruta,
                directorio_dia=dir_dia,
                tolerancia_minutos=int(self.spn_tolerancia_dia.value()),
                corregir_reset_1980_activo=self.chk_corregir_1980.isChecked(),
                motor=self._motor_seleccionado(),
                estacion_forzada=it.estacion_homologada or None,
                directorio_destino_serial=dir_serial,
            )
            resultados.append(res)
            if res.insertado:
                insertados += 1
            self._aplicar_resultado_insercion_a_item(idx, res)
        prog.setValue(len(candidatos))

        carp_rep = self.carpeta_raiz_lote or dir_dia
        ruta_rep = exportar_reporte_insercion_dia_csv(resultados, carp_rep / "procesados_insercion_dia.csv")
        QMessageBox.information(
            self,
            "Inserción en DIA/ finalizada",
            f"Procesados: {len(resultados)}\n"
            f"Insertados correctamente: {insertados}\n"
            f"No insertados / descartados: {len(resultados) - insertados}\n\n"
            f"Reporte guardado en:\n{ruta_rep}",
        )


class Ingresar_evt(QWidget):
    """
    Subprograma estándar `QWidget` integrado en `procesamiento/src/programa_integrado.py`
    (menú Ingreso de Datos -> Ingresar eventos de estaciones acelerográficas),
    siguiendo la firma estándar `(archivo, directorio_trabajo, responsable, periodo)`
    de todos los subprogramas del sistema (ADR-003 / ADR-004).
    """

    cerrado = pyqtSignal()

    def __init__(
        self,
        archivo: Optional[str] = None,
        directorio_trabajo: Optional[str] = None,
        responsable: str = "RSA",
        periodo: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.periodo = periodo
        self._cerrando = False
        self._ventana_interna = VentanaAcelRSA(
            directorio_dia_inicial=directorio_trabajo,
            modo_integrado=True,
        )
        self._ventana_interna.cerrado.connect(self._propagar_cierre)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        cuerpo = self._ventana_interna.takeCentralWidget()
        if cuerpo is not None:
            layout.addWidget(cuerpo)

    def _propagar_cierre(self) -> None:
        if self._cerrando:
            return
        self._cerrando = True
        self.limpiar_estado()
        self.cerrado.emit()

    def limpiar_estado(self) -> None:
        if self._ventana_interna is not None:
            self._ventana_interna.limpiar_estado()

    def closeEvent(self, event) -> None:
        self._propagar_cierre()
        super().closeEvent(event)


# Alias de compatibilidad
WidgetAcelRSAIntegrado = Ingresar_evt


def main() -> int:
    app = QApplication(sys.argv)
    ventana = VentanaAcelRSA()
    ventana.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
