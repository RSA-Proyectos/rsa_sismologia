"""
================================================================================
Aplicación: app_resistividad_ert.py
Propósito:  Interfaz gráfica PyQt5 unificada (2D y 3D) para inversión de
            resistividad eléctrica (ERT) a partir de archivos .dat (RES2DINV /
            RES3DINV) usando ResIPy (R2/cR2 y R3t/cR3t) y exportación exacta
            a formato .xyz, PNG y VTK.
UI Base:    geotecnia/src/ui/app_resistividad_ert.ui (editable en Qt Designer)
================================================================================
"""

import os
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.colors import LogNorm
from matplotlib.figure import Figure
from PyQt5 import uic
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QTableWidgetItem,
    QVBoxLayout,
)

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_UI = RUTA_SRC / "ui" / "app_resistividad_ert.ui"
RUTA_UI_CONFIG = RUTA_SRC / "ui" / "config_rutas_ert.ui"
RUTA_DATOS_RES = RUTA_GEOTECNIA / "datos" / "resistividad"

if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from exportador_xyz_res import (
    exportar_inv_res2dinv,
    exportar_vtk,
    exportar_xyz,
)
from graficos_ert import (
    agregar_colorbar_ert,
    dibujar_ajuste_convergencia,
    dibujar_corte_planta_3d,
    dibujar_triple_res2dinv,
    extraer_cortina_desde_3d,
    obtener_config_escala,
)
from inversor_ert import (
    ParametrosInversionERT,
    ResultadoInversionERT,
    ejecutar_inversion_ert,
)
from lector_dat_res import (
    MetadatosArchivoDAT,
    cargar_topografia_archivo,
    inspeccionar_archivo_dat,
)
from gestor_campanas_ert import (
    RUTA_CAMPANAS_DEFAULT,
    RUTA_INFORMES_DEFAULT,
    RUTA_MEDICIONES_DEFAULT,
    cargar_rutas_trabajo_ert,
    guardar_campana_para_reporte,
    guardar_rutas_trabajo_ert,
    obtener_ruta_campanas,
    obtener_ruta_mediciones,
)
from reporte_pdf_ert import generar_reporte_pdf_ert


class DialogoConfigRutasERT(QDialog):
    """Diálogo de configuración persistente de carpetas de trabajo y salida ERT."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI_CONFIG), self)
        rutas = cargar_rutas_trabajo_ert()
        self.txt_dir_mediciones.setText(str(rutas["mediciones"]))
        self.txt_dir_campanas.setText(str(rutas["campanas"]))
        self.txt_dir_informes.setText(str(rutas["informes"]))

        self.btn_buscar_mediciones.clicked.connect(
            lambda: self._elegir_carpeta(self.txt_dir_mediciones, "Carpeta de Mediciones (.dat)")
        )
        self.btn_buscar_campanas.clicked.connect(
            lambda: self._elegir_carpeta(self.txt_dir_campanas, "Carpeta de Campañas y Salidas")
        )
        self.btn_buscar_informes.clicked.connect(
            lambda: self._elegir_carpeta(self.txt_dir_informes, "Carpeta de Informes Trimestrales")
        )
        self.btn_restaurar_defecto.clicked.connect(self._restaurar_defecto)
        self.btn_cancelar.clicked.connect(self.reject)
        self.btn_guardar.clicked.connect(self._guardar)

    def _elegir_carpeta(self, campo, titulo: str) -> None:
        ini = campo.text().strip() or str(RUTA_CAMPANAS_DEFAULT)
        carp = QFileDialog.getExistingDirectory(self, titulo, ini)
        if carp:
            campo.setText(carp)

    def _restaurar_defecto(self) -> None:
        self.txt_dir_mediciones.setText(str(RUTA_MEDICIONES_DEFAULT))
        self.txt_dir_campanas.setText(str(RUTA_CAMPANAS_DEFAULT))
        self.txt_dir_informes.setText(str(RUTA_INFORMES_DEFAULT))

    def _guardar(self) -> None:
        guardar_rutas_trabajo_ert(
            self.txt_dir_mediciones.text().strip(),
            self.txt_dir_campanas.text().strip(),
            self.txt_dir_informes.text().strip(),
        )
        self.accept()


class HiloInversionERT(QThread):
    """Hilo de trabajo para ejecutar la inversión ResIPy sin bloquear la interfaz."""

    log_emitido = pyqtSignal(str)
    iteracion_lista = pyqtSignal(int, int, object)
    finalizado_ok = pyqtSignal(object)
    error_ocurrido = pyqtSignal(str)

    def __init__(self, ruta_dat: str, params: ParametrosInversionERT, parent=None):
        super().__init__(parent)
        self.ruta_dat = ruta_dat
        self.params = params

    def run(self) -> None:
        try:
            res = ejecutar_inversion_ert(
                self.ruta_dat,
                params=self.params,
                callback_log=self.log_emitido.emit,
                callback_iteracion=self.iteracion_lista.emit,
            )
            self.finalizado_ok.emit(res)
        except Exception as e:
            self.error_ocurrido.emit(f"{type(e).__name__}: {e}")


class VentanaResistividadERT(QMainWindow):
    """Ventana principal de inversión ERT 2D / 3D cargada desde app_resistividad_ert.ui."""

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI), self)

        self.ruta_dat_actual: str = ""
        self.ruta_topo_actual: str = ""
        self.metadatos_actual: MetadatosArchivoDAT = None
        self.resultado_actual: ResultadoInversionERT = None
        self.resultado_final_ref: ResultadoInversionERT = None
        self.historial_iteraciones = []
        self.hilo_inversion: HiloInversionERT = None
        self._ventana_timelapse = None
        self._ventana_reporte_trimestral = None

        self._inicializar_visores()
        self._conectar_seniales()
        self.barra_estado.showMessage("Listo. Abra un archivo .dat (2D o 3D) para iniciar.")

    def _inicializar_visores(self) -> None:
        # Visor Tab 1: Modelo Invertido
        lay_mod = QVBoxLayout(self.contenedor_grafico_modelo)
        lay_mod.setContentsMargins(2, 2, 2, 2)
        self.fig_modelo = Figure(figsize=(8.0, 5.2), dpi=105)
        self.ax_modelo = self.fig_modelo.add_subplot(111)
        self.canvas_modelo = FigureCanvasQTAgg(self.fig_modelo)
        self.toolbar_modelo = NavigationToolbar2QT(self.canvas_modelo, self)
        lay_mod.addWidget(self.toolbar_modelo)
        lay_mod.addWidget(self.canvas_modelo, 1)

        # Visor Tab 2: Pseudosección / Ajuste de Datos
        lay_pse = QVBoxLayout(self.contenedor_grafico_pseudo)
        lay_pse.setContentsMargins(2, 2, 2, 2)
        self.fig_pseudo = Figure(figsize=(8.0, 5.2), dpi=105)
        self.ax_pseudo = self.fig_pseudo.add_subplot(111)
        self.canvas_pseudo = FigureCanvasQTAgg(self.fig_pseudo)
        self.toolbar_pseudo = NavigationToolbar2QT(self.canvas_pseudo, self)
        lay_pse.addWidget(self.toolbar_pseudo)
        lay_pse.addWidget(self.canvas_pseudo, 1)

        # Tabla Tab 3: Vista previa XYZ
        self.tabla_preview_xyz.setColumnCount(6)
        self.tabla_preview_xyz.setHorizontalHeaderLabels(
            ["X (m)", "Y (m)", "Z / Prof (m)", "Resistividad (Ω·m)", "Conductividad (S/m)", "Sensibilidad rel."]
        )
        self.tabla_preview_xyz.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla_preview_xyz.setAlternatingRowColors(True)

        self.splitter_principal.setSizes([410, 870])
        self.widget_barra_vista_3d.setVisible(False)
        self._ventana_timelapse = None

    def _conectar_seniales(self) -> None:
        self.btn_abrir_dat.clicked.connect(self.seleccionar_archivo_dat)
        self.btn_abrir_topo.clicked.connect(self.seleccionar_archivo_topo)
        self.btn_ayuda_topo.clicked.connect(self.mostrar_ayuda_topografia)
        self.btn_limpiar_topo.clicked.connect(self.limpiar_archivo_topo)
        self.btn_ejecutar_inversion.clicked.connect(self.lanzar_inversion)
        self.btn_exportar_xyz.clicked.connect(self.guardar_archivo_xyz)
        self.btn_exportar_inv.clicked.connect(self.guardar_archivo_inv)
        self.btn_exportar_imagen.clicked.connect(self.guardar_imagen_o_vtk)
        if hasattr(self, "btn_exportar_pdf"):
            self.btn_exportar_pdf.clicked.connect(self.guardar_reporte_pdf)
        if hasattr(self, "btn_guardar_campana"):
            self.btn_guardar_campana.clicked.connect(self.guardar_campana_actual)
        self.combo_iteracion.currentIndexChanged.connect(self._al_cambiar_iteracion)
        self.btn_iter_anterior.clicked.connect(self._ir_iteracion_anterior)
        self.btn_iter_siguiente.clicked.connect(self._ir_iteracion_siguiente)
        if hasattr(self, "combo_modo_grafico_2d"):
            self.combo_modo_grafico_2d.currentIndexChanged.connect(self._redibujar_modelo_actual)
        if hasattr(self, "combo_escala_color"):
            self.combo_escala_color.currentIndexChanged.connect(self._redibujar_modelo_actual)
        self.combo_vista_3d.currentIndexChanged.connect(self._redibujar_modelo_actual)
        self.slider_prof_3d.valueChanged.connect(self._al_cambiar_prof_3d)
        self.btn_abrir_pyvista.clicked.connect(self.abrir_visor_pyvista_3d)
        if hasattr(self, "accion_abrir_timelapse"):
            self.accion_abrir_timelapse.triggered.connect(self.abrir_modulo_timelapse)
        if hasattr(self, "accion_abrir_reporte_trimestral"):
            self.accion_abrir_reporte_trimestral.triggered.connect(self.abrir_modulo_reporte_trimestral)
        if hasattr(self, "btn_configurar_rutas"):
            self.btn_configurar_rutas.clicked.connect(self.abrir_configuracion_rutas)
        if hasattr(self, "accion_configurar_rutas"):
            self.accion_configurar_rutas.triggered.connect(self.abrir_configuracion_rutas)

    def abrir_configuracion_rutas(self) -> None:
        dlg = DialogoConfigRutasERT(self)
        if dlg.exec_() == QDialog.Accepted:
            r = cargar_rutas_trabajo_ert()
            self._agregar_log(
                f"Carpetas actualizadas | Mediciones: {r['mediciones']} | Campañas: {r['campanas']} | Informes: {r['informes']}"
            )
            self.barra_estado.showMessage(f"Carpeta de salidas configurada: {r['campanas']}")

    def abrir_modulo_timelapse(self) -> None:
        """Abre la ventana independiente del módulo Time-Lapse / Embalse."""
        from app_timelapse_ert import VentanaTimeLapseERT

        if self._ventana_timelapse is None or not self._ventana_timelapse.isVisible():
            self._ventana_timelapse = VentanaTimeLapseERT(parent=self)
            self._ventana_timelapse.show()
        else:
            self._ventana_timelapse.raise_()
            self._ventana_timelapse.activateWindow()

    def abrir_modulo_reporte_trimestral(self) -> None:
        """Abre la ventana independiente del Módulo de Reporte Trimestral / Acumulado."""
        from app_reporte_trimestral_ert import VentanaReporteTrimestralERT

        if self._ventana_reporte_trimestral is None or not self._ventana_reporte_trimestral.isVisible():
            self._ventana_reporte_trimestral = VentanaReporteTrimestralERT(parent=self)
            self._ventana_reporte_trimestral.show()
        else:
            self._ventana_reporte_trimestral.raise_()
            self._ventana_reporte_trimestral.activateWindow()

    def _agregar_log(self, texto: str) -> None:
        self.txt_log.appendPlainText(texto)

    def seleccionar_archivo_dat(self) -> None:
        dir_ini = obtener_ruta_mediciones()
        if not dir_ini.exists():
            dir_ini = RUTA_DATOS_RES / "2d" / "entradas"
        if not dir_ini.exists():
            dir_ini = RUTA_GEOTECNIA
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar archivo .dat (RES2DINV / RES3DINV)",
            str(dir_ini),
            "Archivos de Resistividad (*.dat *.DAT);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            meta = inspeccionar_archivo_dat(ruta)
            self.ruta_dat_actual = ruta
            self.metadatos_actual = meta
            self.txt_ruta_dat.setText(ruta)
            self.lbl_resumen_dat.setText(meta.resumen_corto())
            self._agregar_log(f"Cargado: {meta.ruta.name} ({meta.dimension}, {meta.n_datos} datos)")
            self.barra_estado.showMessage(f"Archivo listo: {meta.ruta.name} ({meta.dimension})")
        except Exception as e:
            QMessageBox.critical(self, "Error leyendo .dat", f"No se pudo interpretar el archivo:\n{e}")

    def mostrar_ayuda_topografia(self) -> None:
        """Muestra la guía rápida del formato estándar de archivo de topografía (punto;x;y;z)."""
        QMessageBox.information(
            self,
            "Formato de Archivo de Topografía",
            "<b>Formato estándar esperado (CSV / TXT separado por ';'):</b><br><br>"
            "<pre style='background:#f1f5f9; padding:8px; border-radius:4px;'>"
            "punto;x;y;z\n"
            "1;714313.066;9698066.341;3000\n"
            "2;714317.617;9698064.27;3000\n"
            "3;714322.168;9698062.2;3000\n"
            "...</pre>"
            "• <b>punto</b>: número correlativo del electrodo o vértice (1, 2, 3, ...).<br>"
            "• <b>x, y</b>: coordenadas Este y Norte en <b>UTM (m)</b> o <b>relativas (m)</b>.<br>"
            "• <b>z</b>: elevación / cota en metros.<br><br>"
            "<i>Notas:</i> también se aceptan archivos de 3 columnas (<code>x;y;z</code>), "
            "2 columnas (<code>dist;z</code>) o separados por coma/espacios. "
            "Al cargar el archivo, el sistema evalúa automáticamente el ángulo de quiebre "
            "para sugerir 2D o 3D real (R3t).",
        )

    def seleccionar_archivo_topo(self) -> None:
        dir_ini = Path(self.ruta_dat_actual).parent if self.ruta_dat_actual else obtener_ruta_mediciones()
        self.barra_estado.showMessage(
            "Formato de topografía esperado: punto;x;y;z  (ej. 1;714313.066;9698066.341;3000)"
        )
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar Topografía — Formato: punto;x;y;z (UTM o Relativas)",
            str(dir_ini),
            "Topografía (*.csv *.txt *.xyz *.dat);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            sist = self._obtener_sistema_topo()
            topo = cargar_topografia_archivo(ruta, sistema=sist)
            self.ruta_topo_actual = ruta
            self.txt_ruta_topo.setText(ruta)
            # Selección automática del modo según curvatura / sinuosidad (editable por el usuario)
            self.chk_linea_curva_3d.setChecked(topo.recomienda_3d)
            self._agregar_log(f"Topografía lista: {topo.resumen_corto()}")
            if topo.recomienda_3d:
                self._agregar_log(
                    f"  → Curvatura pronunciada detectada (quiebre {topo.angulo_max_deg:.1f}°, "
                    f"sinuosidad {topo.sinuosidad:.3f}): se activó automáticamente 3D real (R3t). "
                    f"Puede desmarcarlo si prefiere 2D + cortina .xyz."
                )
            else:
                self._agregar_log(
                    f"  → Geometría apta para 2D con topografía + cortina .xyz georreferenciada "
                    f"(quiebre {topo.angulo_max_deg:.1f}°, sinuosidad {topo.sinuosidad:.3f})."
                )
            self.barra_estado.showMessage(topo.resumen_corto())
        except Exception as e:
            QMessageBox.critical(self, "Error leyendo topografía", f"No se pudo leer la topografía:\n{e}")

    def limpiar_archivo_topo(self) -> None:
        self.ruta_topo_actual = ""
        self.txt_ruta_topo.clear()
        self.chk_linea_curva_3d.setChecked(False)
        self.barra_estado.showMessage("Sin topografía: el arreglo se asumirá coplanar (2D recto).")

    def _obtener_sistema_topo(self) -> str:
        idx = self.combo_sistema_topo.currentIndex()
        return "AUTO" if idx == 0 else ("UTM" if idx == 1 else "Relativas")

    def _leer_parametros_ui(self) -> ParametrosInversionERT:
        idx_mod = self.combo_modalidad.currentIndex()
        modalidad = "AUTO" if idx_mod == 0 else ("2D" if idx_mod == 1 else "3D")
        reg = "L1" if self.combo_regularizacion.currentIndex() == 1 else "L2"
        malla = "quad" if self.combo_tipo_malla.currentIndex() == 0 else "trian"
        return ParametrosInversionERT(
            modalidad=modalidad,
            regularizacion=reg,
            max_iter=self.spin_max_iter.value(),
            error_pct=self.spin_error_pct.value(),
            tipo_malla=malla,
            usar_topografia=self.chk_usar_topografia.isChecked(),
            recorte_trapezoidal=self.chk_recorte_trapezoidal.isChecked(),
            ruta_topografia=self.ruta_topo_actual,
            sistema_topografia=self._obtener_sistema_topo(),
            linea_curva_3d=self.chk_linea_curva_3d.isChecked(),
            alpha_aniso=self.spin_alpha_aniso.value(),
            rho_min=self.spin_rho_min.value(),
            rho_max=self.spin_rho_max.value(),
            a_wgt=self.spin_a_wgt.value(),
            tolerance=self.spin_tolerance.value(),
            alpha_s_tl=self.spin_alpha_s_tl.value(),
        )

    def lanzar_inversion(self) -> None:
        if not self.ruta_dat_actual or not os.path.isfile(self.ruta_dat_actual):
            QMessageBox.warning(self, "Sin archivo", "Primero seleccione un archivo .dat válido.")
            return
        if self.hilo_inversion is not None and self.hilo_inversion.isRunning():
            return

        # Liberar directorio temporal de corrida anterior si existía
        if self.resultado_final_ref is not None and self.resultado_final_ref.dir_temporal is not None:
            try:
                self.resultado_final_ref.dir_temporal.cleanup()
            except Exception:
                pass
            self.resultado_final_ref = None
        self.resultado_actual = None
        self.historial_iteraciones = []

        self.txt_log.clear()
        self.combo_iteracion.blockSignals(True)
        self.combo_iteracion.clear()
        self.combo_iteracion.setEnabled(False)
        self.combo_iteracion.blockSignals(False)
        self.btn_iter_anterior.setEnabled(False)
        self.btn_iter_siguiente.setEnabled(False)
        self.lbl_info_iteracion.setText("Ejecutando inversión...")

        self.btn_ejecutar_inversion.setEnabled(False)
        self.btn_exportar_xyz.setEnabled(False)
        self.btn_exportar_inv.setEnabled(False)
        self.btn_exportar_imagen.setEnabled(False)
        if hasattr(self, "btn_exportar_pdf"):
            self.btn_exportar_pdf.setEnabled(False)
        if hasattr(self, "btn_guardar_campana"):
            self.btn_guardar_campana.setEnabled(False)

        params = self._leer_parametros_ui()
        self.barra_progreso.setRange(0, params.max_iter)
        self.barra_progreso.setValue(0)
        self.barra_estado.showMessage("Ejecutando inversión ERT iteración por iteración...")

        self.hilo_inversion = HiloInversionERT(self.ruta_dat_actual, params, self)
        self.hilo_inversion.log_emitido.connect(self._agregar_log)
        self.hilo_inversion.iteracion_lista.connect(self._al_recibir_iteracion)
        self.hilo_inversion.finalizado_ok.connect(self._al_finalizar_inversion)
        self.hilo_inversion.error_ocurrido.connect(self._al_fallar_inversion)
        self.hilo_inversion.start()

    def _al_recibir_iteracion(self, k_iter: int, max_iter: int, res_k: ResultadoInversionERT) -> None:
        """Grafica en vivo cada iteración conforme termina de calcularse."""
        self.historial_iteraciones.append(res_k)
        self.barra_progreso.setRange(0, max_iter)
        self.barra_progreso.setValue(k_iter)

        self.combo_iteracion.blockSignals(True)
        self.combo_iteracion.addItem(f"Iteración {res_k.n_iteraciones} — RMS {res_k.rms_pct:.2f}%")
        self.combo_iteracion.setCurrentIndex(len(self.historial_iteraciones) - 1)
        self.combo_iteracion.blockSignals(False)

        self._mostrar_iteracion(res_k)
        self.barra_estado.showMessage(
            f"Iteración {res_k.n_iteraciones}/{max_iter} graficada en vivo | RMS: {res_k.rms_pct:.2f}%"
        )

    def _al_finalizar_inversion(self, resultado: ResultadoInversionERT) -> None:
        self.resultado_final_ref = resultado
        if resultado.historial_iteraciones and not self.historial_iteraciones:
            self.historial_iteraciones = list(resultado.historial_iteraciones)
            self.combo_iteracion.blockSignals(True)
            self.combo_iteracion.clear()
            for r in self.historial_iteraciones:
                self.combo_iteracion.addItem(f"Iteración {r.n_iteraciones} — RMS {r.rms_pct:.2f}%")
            self.combo_iteracion.setCurrentIndex(len(self.historial_iteraciones) - 1)
            self.combo_iteracion.blockSignals(False)

        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(100)
        self.btn_ejecutar_inversion.setEnabled(True)
        self.btn_exportar_xyz.setEnabled(True)
        self.btn_exportar_inv.setEnabled(True)
        self.btn_exportar_imagen.setEnabled(True)
        if hasattr(self, "btn_exportar_pdf"):
            self.btn_exportar_pdf.setEnabled(True)
        if hasattr(self, "btn_guardar_campana"):
            self.btn_guardar_campana.setEnabled(True)
        self.combo_iteracion.setEnabled(len(self.historial_iteraciones) > 0)
        self._actualizar_botones_iteracion()

        self._mostrar_iteracion(self.historial_iteraciones[-1] if self.historial_iteraciones else resultado)

        self.barra_estado.showMessage(
            f"Inversión {resultado.dimension} completada ({len(self.historial_iteraciones)} iteraciones) | "
            f"RMS final: {resultado.rms_pct:.2f}% | Seleccione la iteración deseada para exportar .xyz"
        )

    def _mostrar_iteracion(self, res: ResultadoInversionERT) -> None:
        self.resultado_actual = res
        rho = res.df_bloques["Resistivity"]
        self.lbl_info_iteracion.setText(
            f"Iter {res.n_iteraciones} | RMS: {res.rms_pct:.2f}% | "
            f"Bloques: {len(res.df_bloques)} | ρ: {rho.min():.1f}–{rho.max():.1f} Ω·m"
        )
        self._graficar_modelo(res)
        self._graficar_ajuste(res)
        self._poblar_tabla_xyz(res)
        self._actualizar_botones_iteracion()

    def _actualizar_botones_iteracion(self) -> None:
        n = len(self.historial_iteraciones)
        idx = self.combo_iteracion.currentIndex()
        activo = self.combo_iteracion.isEnabled() and n > 1
        self.btn_iter_anterior.setEnabled(activo and idx > 0)
        self.btn_iter_siguiente.setEnabled(activo and idx < n - 1)

    def _al_cambiar_iteracion(self, idx: int) -> None:
        if 0 <= idx < len(self.historial_iteraciones):
            self._mostrar_iteracion(self.historial_iteraciones[idx])

    def _ir_iteracion_anterior(self) -> None:
        idx = self.combo_iteracion.currentIndex()
        if idx > 0:
            self.combo_iteracion.setCurrentIndex(idx - 1)

    def _ir_iteracion_siguiente(self) -> None:
        idx = self.combo_iteracion.currentIndex()
        if idx < self.combo_iteracion.count() - 1:
            self.combo_iteracion.setCurrentIndex(idx + 1)

    def _al_fallar_inversion(self, mensaje_error: str) -> None:
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(0)
        self.btn_ejecutar_inversion.setEnabled(True)
        self._agregar_log(f"[ERROR] {mensaje_error}")
        self.barra_estado.showMessage("Error durante la inversión.")
        QMessageBox.critical(self, "Error en Inversión ERT", mensaje_error)

    def _al_cambiar_prof_3d(self, valor: int) -> None:
        self.lbl_prof_3d.setText(f"-{valor:.1f} m")
        self._redibujar_modelo_actual()

    def _redibujar_modelo_actual(self) -> None:
        if self.resultado_actual is not None:
            self._graficar_modelo(self.resultado_actual)

    def _extraer_cortina_desde_3d(self, res: ResultadoInversionERT):
        """
        Extrae una cortina vertical 2D (distancia acumulada s vs elevación/profundidad Z)
        a lo largo de la traza curva de electrodos a partir del volumen 3D invertido por R3t.
        """
        elec = res.electrodos
        ex = elec["x"].to_numpy(dtype=float)
        ey = elec["y"].to_numpy(dtype=float)
        ez = elec["z"].to_numpy(dtype=float)
        ds = np.hypot(np.diff(ex), np.diff(ey))
        s_elec = np.concatenate([[0.0], np.cumsum(ds)])
        largo = float(s_elec[-1])
        if largo <= 1e-3:
            return None

        prof_max = max(12.0, min(largo * 0.25, float(ez.max() - res.df_bloques["Z"].min())))
        s_grid = np.linspace(0.0, largo, 96)
        p_grid = np.linspace(0.6, prof_max, 36)
        S, P = np.meshgrid(s_grid, p_grid)

        X_traza = np.interp(S, s_elec, ex)
        Y_traza = np.interp(S, s_elec, ey)
        Z_sup = np.interp(S, s_elec, ez)
        Z_eval = Z_sup - P

        # Interpolación IDW sobre los k vecinos más cercanos del volumen 3D en log10(rho)
        pts_3d = res.df_bloques[["X", "Y", "Z"]].to_numpy(dtype=float)
        log_rho = np.log10(np.maximum(1e-4, res.df_bloques["Resistivity"].to_numpy(dtype=float)))
        tree = cKDTree(pts_3d)
        q_pts = np.column_stack([X_traza.ravel(), Y_traza.ravel(), Z_eval.ravel()])
        k_vec = min(8, len(pts_3d))
        dists, idxs = tree.query(q_pts, k=k_vec)
        if k_vec == 1:
            dists = dists[:, None]
            idxs = idxs[:, None]
        pesos = 1.0 / np.maximum(0.25, dists) ** 2
        val_log = np.sum(pesos * log_rho[idxs], axis=1) / np.sum(pesos, axis=1)
        RHO = np.power(10.0, val_log).reshape(S.shape)

        # Máscara trapezoidal por cobertura a lo largo de la traza
        if self.chk_recorte_trapezoidal.isChecked():
            esp_base = max(0.5, float(res.metadatos.espaciamiento_x or 1.0))
            margen = np.maximum(0.0, 1.55 * (P - 0.8 * esp_base))
            fuera = (S < margen) | (S > largo - margen)
            RHO = np.ma.masked_where(fuera, RHO)

        return S, Z_eval, RHO, s_elec, ez

    def _dibujar_corte_planta_3d(self, ax, res: ResultadoInversionERT, prof_corte: float, vmin: float, vmax: float):
        """Dibuja un corte horizontal (planta Este-Norte) del volumen 3D con la traza de electrodos encima."""
        df = res.df_bloques
        elec = res.electrodos
        z_sup_med = float(elec["z"].mean())
        z_obj = z_sup_med - prof_corte
        dz = max(2.5, prof_corte * 0.22)
        corte = df[np.abs(df["Z"] - z_obj) <= dz]
        if len(corte) < 6:
            idx_cerca = np.argsort(np.abs(df["Z"].to_numpy() - z_obj))[: min(400, len(df))]
            corte = df.iloc[idx_cerca]

        try:
            sc = ax.tricontourf(
                corte["X"].to_numpy(),
                corte["Y"].to_numpy(),
                corte["Resistivity"].to_numpy(),
                levels=np.geomspace(vmin, vmax, 20),
                norm=LogNorm(vmin=vmin, vmax=vmax),
                cmap="jet",
                extend="both",
            )
        except Exception:
            sc = ax.scatter(
                corte["X"],
                corte["Y"],
                c=corte["Resistivity"],
                norm=LogNorm(vmin=vmin, vmax=vmax),
                cmap="jet",
                s=32,
            )

        # Dibujar la polilínea real de los electrodos sobre la planta
        ex = elec["x"].to_numpy(dtype=float)
        ey = elec["y"].to_numpy(dtype=float)
        ax.plot(ex, ey, "-", color="black", linewidth=2.0, zorder=6)
        ax.scatter(ex, ey, s=16, color="white", edgecolor="black", linewidth=0.7, zorder=7)
        if len(ex) >= 2:
            ax.annotate("P1", (ex[0], ey[0]), xytext=(5, 5), textcoords="offset points", fontsize=8, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.85))
            ax.annotate(f"P{len(ex)}", (ex[-1], ey[-1]), xytext=(5, 5), textcoords="offset points", fontsize=8, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.85))

        ax.set_xlabel("Este / X (m)")
        ax.set_ylabel("Norte / Y (m)")
        ax.set_title(f"Planta a -{prof_corte:.1f} m (Z ≈ {z_obj:.1f} m)", fontsize=9.5, fontweight="bold")
        ax.set_aspect("equal", adjustable="box")
        ax.grid(True, linestyle=":", alpha=0.45)
        return sc

    def abrir_visor_pyvista_3d(self) -> None:
        """Abre el volumen 3D invertido y la línea de electrodos en una ventana interactiva PyVista."""
        if self.resultado_actual is None or self.resultado_actual.dimension != "3D":
            return
        try:
            import pyvista as pv
        except ImportError:
            QMessageBox.warning(self, "PyVista no disponible", "No se encontró pyvista en el entorno actual.")
            return
        try:
            res = self.resultado_actual
            df = res.df_bloques
            pts = df[["X", "Y", "Z"]].to_numpy(dtype=float)
            nube = pv.PolyData(pts)
            nube["Resistividad (Ohm.m)"] = df["Resistivity"].to_numpy(dtype=float)

            elec = res.electrodos
            pts_e = elec[["x", "y", "z"]].to_numpy(dtype=float)
            linea_e = pv.lines_from_points(pts_e)

            plotter = pv.Plotter(title=f"Modelo 3D ERT — {res.metadatos.nombre_linea} (Iter {res.n_iteraciones})")
            plotter.set_background("white")
            plotter.add_mesh(
                nube,
                scalars="Resistividad (Ohm.m)",
                cmap="jet",
                log_scale=True,
                point_size=9,
                render_points_as_spheres=True,
                scalar_bar_args={"title": "Resistividad (Ohm.m)"},
            )
            plotter.add_mesh(linea_e, color="black", line_width=4)
            plotter.add_points(pts_e, color="red", point_size=10, render_points_as_spheres=True)
            plotter.add_axes()
            plotter.show(auto_close=False)
        except Exception as e:
            QMessageBox.critical(self, "Error en Visor 3D PyVista", str(e))

    def _agregar_colorbar_log(self, mappable, ax, vmin: float, vmax: float):
        """Agrega una barra de color logarítmica con etiquetas numéricas legibles en Ω·m (estilo RES2DINV)."""
        from matplotlib.ticker import FixedFormatter, FixedLocator

        candidatos = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000]
        ticks = [t for t in candidatos if vmin * 0.95 <= t <= vmax * 1.05]
        if len(ticks) < 3:
            ticks = list(np.geomspace(vmin, vmax, 6))
        etiquetas = [f"{t:.0f}" if t >= 10 else f"{t:.1f}" for t in ticks]
        cbar = self.fig_modelo.colorbar(mappable, ax=ax, pad=0.02, shrink=0.88)
        cbar.locator = FixedLocator(ticks)
        cbar.formatter = FixedFormatter(etiquetas)
        cbar.minorticks_off()
        cbar.update_ticks()
        cbar.set_label("Resistividad (Ω·m)")
        return cbar

    def _obtener_escala_color_actual(self) -> str:
        if hasattr(self, "combo_escala_color"):
            return self.combo_escala_color.currentText()
        return "RES2DINV Clásica (discreta)"

    def _graficar_modelo(self, res: ResultadoInversionERT) -> None:
        self.fig_modelo.clear()
        df = res.df_bloques
        rho = df["Resistivity"].to_numpy(dtype=float)
        vmin = max(0.5, float(np.percentile(rho, 2)))
        vmax = max(vmin * 2.0, float(np.percentile(rho, 98)))
        nombre_escala = self._obtener_escala_color_actual()
        cmap, norm, niveles, ticks = obtener_config_escala(nombre_escala, vmin, vmax)

        es_3d = res.dimension == "3D"
        self.widget_barra_vista_3d.setVisible(es_3d)
        modo_triple = hasattr(self, "combo_modo_grafico_2d") and (self.combo_modo_grafico_2d.currentIndex() == 0)

        if not es_3d:
            if modo_triple:
                dibujar_triple_res2dinv(
                    self.fig_modelo,
                    res,
                    nombre_escala=nombre_escala,
                    recorte_trapezoidal=self.chk_recorte_trapezoidal.isChecked(),
                )
            else:
                ax = self.fig_modelo.add_subplot(111)
                sc = ax.tricontourf(
                    df["X"].to_numpy(),
                    df["Z"].to_numpy(),
                    rho,
                    levels=niveles,
                    norm=norm,
                    cmap=cmap,
                    extend="both",
                )
                ax.scatter(
                    res.electrodos["x"],
                    res.electrodos["z"],
                    marker="v",
                    s=22,
                    color="black",
                    zorder=5,
                    label="Electrodos",
                )
                ax.set_xlabel("Distancia X (m)")
                ax.set_ylabel("Elevación / Profundidad Z (m)")
                ax.set_title(
                    f"Modelo Invertido 2D — Iteración {res.n_iteraciones} | {res.metadatos.nombre_linea} | RMS: {res.rms_pct:.2f}%",
                    fontsize=10,
                    fontweight="bold",
                )
                ax.set_aspect(1.25, adjustable="box")
                agregar_colorbar_ert(self.fig_modelo, sc, ax, ticks)
                ax.grid(True, linestyle=":", alpha=0.4)
                self.fig_modelo.tight_layout()
        else:
            # Ajustar rango del slider según profundidad real del volumen 3D
            z_sup = float(res.electrodos["z"].max())
            prof_max_3d = max(5, int(round(z_sup - float(df["Z"].min()))))
            self.slider_prof_3d.blockSignals(True)
            self.slider_prof_3d.setMaximum(max(6, prof_max_3d))
            if self.slider_prof_3d.value() > prof_max_3d:
                self.slider_prof_3d.setValue(max(2, prof_max_3d // 3))
            self.slider_prof_3d.blockSignals(False)
            prof_corte = float(self.slider_prof_3d.value())
            self.lbl_prof_3d.setText(f"-{prof_corte:.1f} m")

            modo_vista = self.combo_vista_3d.currentIndex()  # 0=Dual, 1=Cortina, 2=Planta
            cortina = extraer_cortina_desde_3d(res, recorte_trapezoidal=self.chk_recorte_trapezoidal.isChecked())

            if modo_vista == 0 and cortina is not None:
                ax_c = self.fig_modelo.add_subplot(121)
                ax_p = self.fig_modelo.add_subplot(122)
                S, Z_ev, RHO_c, s_el, ez_el = cortina
                sc1 = ax_c.contourf(S, Z_ev, RHO_c, levels=niveles, norm=norm, cmap=cmap, extend="both")
                ax_c.scatter(s_el, ez_el, marker="v", s=16, color="black", zorder=5)
                ax_c.axhline(float(ez_el.mean()) - prof_corte, color="white", linestyle="--", linewidth=1.1)
                ax_c.set_xlabel("Distancia a lo largo de la traza (m)")
                ax_c.set_ylabel("Elevación Z (m)")
                ax_c.set_title(f"Cortina Vertical desde 3D (Iter {res.n_iteraciones} | RMS {res.rms_pct:.2f}%)", fontsize=9.5, fontweight="bold")
                ax_c.set_aspect(1.25, adjustable="box")
                ax_c.grid(True, linestyle=":", alpha=0.4)
                agregar_colorbar_ert(self.fig_modelo, sc1, ax_c, ticks)

                sc2 = dibujar_corte_planta_3d(ax_p, res, prof_corte, cmap, norm, niveles)
                agregar_colorbar_ert(self.fig_modelo, sc2, ax_p, ticks)
                self.fig_modelo.tight_layout()

            elif modo_vista == 1 and cortina is not None:
                if modo_triple:
                    dibujar_triple_res2dinv(
                        self.fig_modelo,
                        res,
                        nombre_escala=nombre_escala,
                        recorte_trapezoidal=self.chk_recorte_trapezoidal.isChecked(),
                    )
                else:
                    ax_c = self.fig_modelo.add_subplot(111)
                    S, Z_ev, RHO_c, s_el, ez_el = cortina
                    sc1 = ax_c.contourf(S, Z_ev, RHO_c, levels=niveles, norm=norm, cmap=cmap, extend="both")
                    ax_c.scatter(s_el, ez_el, marker="v", s=20, color="black", zorder=5)
                    ax_c.set_xlabel("Distancia a lo largo de la traza (m)")
                    ax_c.set_ylabel("Elevación Z (m)")
                    ax_c.set_title(
                        f"Cortina Vertical Extraída del Volumen 3D — Iter {res.n_iteraciones} | RMS: {res.rms_pct:.2f}%",
                        fontsize=10,
                        fontweight="bold",
                    )
                    ax_c.set_aspect(1.25, adjustable="box")
                    ax_c.grid(True, linestyle=":", alpha=0.4)
                    agregar_colorbar_ert(self.fig_modelo, sc1, ax_c, ticks)
                    self.fig_modelo.tight_layout()
            else:
                ax_p = self.fig_modelo.add_subplot(111)
                sc2 = dibujar_corte_planta_3d(ax_p, res, prof_corte, cmap, norm, niveles)
                agregar_colorbar_ert(self.fig_modelo, sc2, ax_p, ticks)
                self.fig_modelo.tight_layout()

        self.canvas_modelo.draw_idle()

    def _graficar_ajuste(self, res: ResultadoInversionERT) -> None:
        dibujar_ajuste_convergencia(self.fig_pseudo, res, self.historial_iteraciones)
        self.canvas_pseudo.draw_idle()

    def _poblar_tabla_xyz(self, res: ResultadoInversionERT) -> None:
        df = res.df_bloques.head(500)  # Vista previa rápida de los primeros 500 bloques
        prof_neg = self.chk_profundidad_negativa.isChecked()
        con_topo = bool(res.metadatos.tiene_topografia)
        con_geo = ("X_geo" in df.columns) and ("Y_geo" in df.columns)
        self.tabla_preview_xyz.setRowCount(len(df))
        for i, (_, row) in enumerate(df.iterrows()):
            z_v = float(row["Z"])
            if not con_topo:
                z_v = -abs(z_v) if prof_neg else abs(z_v)
            x_mostrar = row["X_geo"] if con_geo else row["X"]
            y_mostrar = row["Y_geo"] if con_geo else row["Y"]
            vals = [
                f"{x_mostrar:.3f}",
                f"{y_mostrar:.3f}",
                f"{z_v:.3f}",
                f"{row['Resistivity']:.3f}",
                f"{row['Conductivity']:.6f}",
                f"{row['RelSens']:.4f}",
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter)
                self.tabla_preview_xyz.setItem(i, c, it)

    def guardar_archivo_xyz(self) -> None:
        if self.resultado_actual is None:
            return
        sub = "3d" if self.resultado_actual.dimension == "3D" else "2d"
        dir_sal = obtener_ruta_campanas()
        dir_sal.mkdir(parents=True, exist_ok=True)
        sugerido = dir_sal / f"{self.resultado_actual.metadatos.ruta.stem}_iter{self.resultado_actual.n_iteraciones}.xyz"
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar modelo en formato .xyz (RES2DINV / RES3DINV)",
            str(sugerido),
            "Archivo XYZ (*.xyz);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            ruta_ok = exportar_xyz(
                self.resultado_actual,
                ruta,
                profundidad_negativa=self.chk_profundidad_negativa.isChecked(),
            )
            self._agregar_log(f"Exportado .xyz: {ruta_ok}")
            self.barra_estado.showMessage(f"Archivo .xyz guardado en: {ruta_ok}")
            QMessageBox.information(self, "Exportación Exitosa", f"Archivo .xyz guardado en:\n{ruta_ok}")
        except Exception as e:
            QMessageBox.critical(self, "Error al exportar .xyz", str(e))

    def guardar_archivo_inv(self) -> None:
        ref_inv = self.resultado_final_ref or self.resultado_actual
        if ref_inv is None:
            return
        sub = "3d" if ref_inv.dimension == "3D" else "2d"
        dir_sal = obtener_ruta_campanas()
        dir_sal.mkdir(parents=True, exist_ok=True)
        sugerido = dir_sal / f"{ref_inv.metadatos.ruta.stem}.INV"
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar archivo .INV (compatible RES2DINV)",
            str(sugerido),
            "Archivo INV (*.INV *.inv);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            ruta_ok = exportar_inv_res2dinv(ref_inv, ruta)
            self._agregar_log(f"Exportado .INV: {ruta_ok}")
            self.barra_estado.showMessage(f"Archivo .INV guardado en: {ruta_ok}")
            QMessageBox.information(self, "Exportación .INV Exitosa", f"Archivo .INV guardado en:\n{ruta_ok}")
        except Exception as e:
            QMessageBox.critical(self, "Error al exportar .INV", str(e))

    def guardar_imagen_o_vtk(self) -> None:
        if self.resultado_actual is None:
            return
        sub = "3d" if self.resultado_actual.dimension == "3D" else "2d"
        dir_sal = obtener_ruta_campanas()
        dir_sal.mkdir(parents=True, exist_ok=True)
        sugerido = dir_sal / f"{self.resultado_actual.metadatos.ruta.stem}.png"
        ruta, filtro = QFileDialog.getSaveFileName(
            self,
            "Guardar Imagen PNG o Malla VTK",
            str(sugerido),
            "Imagen PNG (*.png);;Malla VTK 3D (*.vtk)",
        )
        if not ruta:
            return
        try:
            if ruta.lower().endswith(".vtk") or "VTK" in filtro:
                exportar_vtk(self.resultado_actual, ruta)
            else:
                self.fig_modelo.savefig(ruta, dpi=220, bbox_inches="tight")
            self._agregar_log(f"Guardado: {ruta}")
            QMessageBox.information(self, "Archivo Guardado", f"Guardado correctamente en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error al guardar", str(e))

    def guardar_reporte_pdf(self) -> None:
        """Genera y guarda el reporte técnico completo en PDF (ReportLab) con membrete y marca de agua RSA."""
        if self.resultado_actual is None:
            return
        sub = "3d" if self.resultado_actual.dimension == "3D" else "2d"
        dir_sal = obtener_ruta_campanas()
        dir_sal.mkdir(parents=True, exist_ok=True)
        sugerido = dir_sal / f"Reporte_ERT_{self.resultado_actual.metadatos.ruta.stem}_iter{self.resultado_actual.n_iteraciones}.pdf"
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Reporte Técnico PDF (Membrete RSA)",
            str(sugerido),
            "Documento PDF (*.pdf);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            params = self._leer_parametros_ui()
            ruta_ok = generar_reporte_pdf_ert(
                resultado=self.resultado_actual,
                ruta_pdf=ruta,
                historial_iteraciones=self.historial_iteraciones or [self.resultado_actual],
                params=params,
                nombre_escala=self._obtener_escala_color_actual(),
                prof_planta_3d=float(self.slider_prof_3d.value()),
            )
            self._agregar_log(f"Reporte PDF RSA generado: {ruta_ok}")
            self.barra_estado.showMessage(f"Reporte PDF guardado en: {ruta_ok}")
            QMessageBox.information(self, "Reporte PDF Generado", f"Reporte técnico PDF guardado en:\n{ruta_ok}")
        except Exception as e:
            QMessageBox.critical(self, "Error al generar PDF", str(e))

    def guardar_campana_actual(self) -> None:
        """Guarda el paquete estándar de campaña (campana.json + gráficos + .xyz + PDF individual) para el Informe Trimestral."""
        if self.resultado_actual is None:
            return
        try:
            params = self._leer_parametros_ui()
            ruta_json = guardar_campana_para_reporte(
                resultado=self.resultado_actual,
                params=params,
                nombre_escala=self._obtener_escala_color_actual(),
                historial_iteraciones=self.historial_iteraciones or [self.resultado_actual],
                prof_planta_3d=float(self.slider_prof_3d.value()),
            )
            self._agregar_log(f"Campaña guardada (con PDF técnico individual): {ruta_json}")
            self.barra_estado.showMessage(f"Campaña guardada: {ruta_json}")
            QMessageBox.information(
                self,
                "Campaña Guardada",
                f"Paquete de campaña (modelo .xyz, gráficos PNG, PDF técnico y ficha JSON) guardado en:\n{ruta_json.parent}\n\n"
                f"Ahora puedes seleccionarlo desde Módulos → Reporte Trimestral / Acumulado.",
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al guardar campaña", str(e))

    def closeEvent(self, event) -> None:
        if self.resultado_final_ref is not None and self.resultado_final_ref.dir_temporal is not None:
            try:
                self.resultado_final_ref.dir_temporal.cleanup()
            except Exception:
                pass
        if self._ventana_timelapse is not None:
            try:
                self._ventana_timelapse.close()
            except Exception:
                pass
        if self._ventana_reporte_trimestral is not None:
            try:
                self._ventana_reporte_trimestral.close()
            except Exception:
                pass
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    ventana = VentanaResistividadERT()
    ventana.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
