"""
Subprograma integrado: Estado de Estaciones y Enlace (Menú Día -> Estado de estaciones).

Evalúa en segundo plano los registros continuos MiniSEED de 24 horas mediante la envolvente
vectorizada contra el umbral RUIDO de `estaciones.csv` (`calidad_estacion`), muestra el
avance con barra de progreso, permite inspeccionar gráficamente por estación en el visor
embebido y guarda los resultados en `AAAAMMDD_est.csv`.
"""

import csv
import os
import sys
from pathlib import Path


def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + '/'
    return ''


ruta_actual = os.path.dirname(__file__)
ruta_proyecto = extraer_hasta_directorio(ruta_actual, 'procesamiento')
ruta_librerias = os.path.abspath(os.path.join(ruta_proyecto, 'src', 'librerias'))
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto, 'datos'))
if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)
if ruta_datos not in sys.path:
    sys.path.insert(0, ruta_datos)

import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from obspy import read as obspy_read

from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
    QSplitter, QLabel, QCheckBox, QLineEdit, QSpinBox, QDoubleSpinBox,
    QComboBox, QPushButton, QProgressBar, QMessageBox
)

from metodos_gestion import parametros_estaciones, obtener_directorios, obtencion_hora
from rsa_io import lectura_archivo, escritura_archivo
from rsa_dominio import calidad_estacion


class HiloEvaluacionEstaciones(QThread):
    """
    Hilo de trabajo que lee los registros continuos MiniSEED de 24 h presentes en disco
    y calcula la envolvente y porcentaje de calidad de cada estación sin bloquear la GUI.
    """
    progreso = pyqtSignal(int, int, str)
    terminado = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, archivo, directorios, parent=None):
        super().__init__(parent)
        self.archivo = archivo
        self.directorios = directorios

    def run(self):
        try:
            parametros = parametros_estaciones()
            codigos = parametros['CODIGO']
            num_estaciones = len(codigos)
            fecha_ = obtencion_hora(self.archivo)
            dir_registros = self.directorios.get('Directorio_registros', '')
            sufijo_4d = fecha_.strftime('_%Y%m%d_%H%M%S.mseed')
            sufijo_2d = fecha_.strftime('_%y%m%d_%H%M%S.mseed')

            disponibles = []
            if dir_registros and os.path.isdir(dir_registros):
                for idx, cod in enumerate(codigos):
                    ruta_4d = os.path.join(dir_registros, cod + sufijo_4d)
                    ruta_2d = os.path.join(dir_registros, cod + sufijo_2d)
                    if os.path.isfile(ruta_4d):
                        disponibles.append((idx, cod, ruta_4d))
                    elif os.path.isfile(ruta_2d):
                        disponibles.append((idx, cod, ruta_2d))

            total = len(disponibles)
            tr_canal = [[] for _ in range(num_estaciones)]
            if total == 0:
                self.progreso.emit(1, 1, "No se encontraron registros continuos de 24 h para este día.")
                self.terminado.emit(({i: -1 for i in range(num_estaciones)}, []))
                return

            for paso_idx, (idx_est, cod, ruta_ms) in enumerate(disponibles, start=1):
                if self.isInterruptionRequested():
                    return
                self.progreso.emit(
                    paso_idx,
                    total + 1,
                    f"Leyendo registro 24 h ({paso_idx}/{total}): {cod}..."
                )
                try:
                    tr_canal[idx_est] = obspy_read(ruta_ms)
                except Exception as e_rd:
                    print(f"[WARN] No se pudo leer {ruta_ms}: {e_rd}")

            if self.isInterruptionRequested():
                return

            self.progreso.emit(total + 1, total + 1, "Calculando envolventes y umbrales de ruido...")
            evaluacion = calidad_estacion(tr_canal)
            self.terminado.emit(evaluacion)
        except Exception as exc:
            self.error.emit(str(exc))


class EstadoEstaciones(QWidget):
    """
    Subprograma integrado para evaluar y graficar el estado de las estaciones (envolvente 24 h
    frente al umbral de ruido configurado en `estaciones.csv`), gestionar porcentajes de enlace,
    comportamiento y observaciones, y guardar `AAAAMMDD_est.csv`.
    """
    cerrado = pyqtSignal()
    MAX_GRAFICOS_PAGINA = 4
    LISTA_DETALLE = ["1. OK", "2. Enlace caido", "3. Mantenimiento", "4. Causa 1", "5. Causa 2", "6. Otro"]

    def __init__(self, archivo, directorio_trabajo, responsable, periodo, parent=None):
        super().__init__(parent)
        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.periodo = periodo

        self.parametros = parametros_estaciones()
        self.numero_estaciones = len(self.parametros['CODIGO'])
        self.directorios = obtener_directorios(self.archivo)
        self.archivo_comportamiento = self.directorios.get('archivo_comportamiento', '')

        self.evaluacion = {}
        self.tr_Canal = []
        self.indice_estaciones = []
        self.enlace = [0] * self.numero_estaciones
        self.comportamiento = [0] * self.numero_estaciones
        self.detalle = [0] * self.numero_estaciones
        self.umbrales_ruido = [0.0] * self.numero_estaciones
        self.umbrales_originales = [0.0] * self.numero_estaciones
        self.graficos_activos = {}
        self._arrastre_ax = None
        self.pagina_graficos = 0
        self.hilo_eval = None

        self.ck_box_disp_canal = {}
        self.sp_umbral_canal = {}
        self.lnedit_eval_canal = {}
        self.sp_box_canal = {}
        self.lbl_comportamiento = {}
        self.cmb_box_comentario = {}

        self._construir_interfaz()
        # Lanzar evaluación automática tras mostrar la pantalla para que la barra de progreso sea visible
        QTimer.singleShot(60, self.iniciar_evaluacion)

    def _construir_interfaz(self):
        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(6, 6, 6, 6)
        layout_raiz.setSpacing(6)

        # Barra superior de estado y progreso
        barra_estado = QHBoxLayout()
        try:
            fecha_txt = obtencion_hora(self.archivo).strftime("%Y-%m-%d")
        except Exception:
            fecha_txt = os.path.basename(str(self.archivo))
        self.lbl_titulo_dia = QLabel(f"<b>Estado de Estaciones — Día: {fecha_txt}</b>", self)
        self.lbl_estado = QLabel("Preparando evaluación...", self)
        self.barra_progreso = QProgressBar(self)
        self.barra_progreso.setMinimumWidth(220)
        self.barra_progreso.setMaximumHeight(18)
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(0)
        self.btn_cancelar_eval = QPushButton("Cancelar", self)
        self.btn_cancelar_eval.clicked.connect(self.cancelar_evaluacion)
        self.btn_cancelar_eval.setVisible(False)
        self.btn_reevaluar = QPushButton("Re-evaluar día", self)
        self.btn_reevaluar.clicked.connect(self.iniciar_evaluacion)
        self.btn_reevaluar.setEnabled(False)

        barra_estado.addWidget(self.lbl_titulo_dia)
        barra_estado.addSpacing(12)
        barra_estado.addWidget(self.lbl_estado, stretch=1)
        barra_estado.addWidget(self.barra_progreso)
        barra_estado.addWidget(self.btn_cancelar_eval)
        barra_estado.addWidget(self.btn_reevaluar)
        layout_raiz.addLayout(barra_estado)

        # Divisor principal: tabla de estaciones (izquierda) + visor de gráficos embebido (derecha)
        splitter = QSplitter(Qt.Horizontal, self)

        # Panel izquierdo
        panel_izq = QWidget(splitter)
        layout_izq = QVBoxLayout(panel_izq)
        layout_izq.setContentsMargins(2, 2, 2, 2)

        self.scroll_estaciones = QScrollArea(panel_izq)
        self.scroll_estaciones.setWidgetResizable(True)
        self.contenedor_tabla = QWidget()
        self.grid_tabla = QGridLayout(self.contenedor_tabla)
        self.grid_tabla.setContentsMargins(6, 6, 6, 6)
        self.grid_tabla.setVerticalSpacing(4)
        self.scroll_estaciones.setWidget(self.contenedor_tabla)
        layout_izq.addWidget(self.scroll_estaciones, stretch=1)

        layout_sel = QHBoxLayout()
        self.btn_sel_todas = QPushButton("Seleccionar todas", panel_izq)
        self.btn_sel_todas.clicked.connect(lambda: self.cambiar_seleccion_masiva(True))
        self.btn_sel_ninguna = QPushButton("Limpiar selección", panel_izq)
        self.btn_sel_ninguna.clicked.connect(lambda: self.cambiar_seleccion_masiva(False))
        layout_sel.addWidget(self.btn_sel_todas)
        layout_sel.addWidget(self.btn_sel_ninguna)
        layout_izq.addLayout(layout_sel)

        layout_acciones = QHBoxLayout()
        self.btn_graficar = QPushButton("Graficar", panel_izq)
        self.btn_graficar.clicked.connect(self.graficar)
        self.btn_guardar_umbrales = QPushButton("Guardar umbrales (estaciones.csv)", panel_izq)
        self.btn_guardar_umbrales.clicked.connect(self.guardar_umbrales_estaciones_csv)
        self.btn_guardar = QPushButton("Guardar (_est.csv)", panel_izq)
        self.btn_guardar.clicked.connect(self.guardar_comportamiento)
        self.btn_salir = QPushButton("Salir", panel_izq)
        self.btn_salir.clicked.connect(self.close)
        layout_acciones.addWidget(self.btn_graficar)
        layout_acciones.addWidget(self.btn_guardar_umbrales)
        layout_acciones.addWidget(self.btn_guardar)
        layout_acciones.addWidget(self.btn_salir)
        layout_izq.addLayout(layout_acciones)

        # Panel derecho: visor gráfico embebido con línea de umbral interactiva
        panel_der = QWidget(splitter)
        layout_der = QVBoxLayout(panel_der)
        layout_der.setContentsMargins(2, 2, 2, 2)

        self.figura_env = Figure(figsize=(8.0, 5.5), dpi=100)
        self.canvas_env = FigureCanvas(self.figura_env)
        self.canvas_env.mpl_connect('button_press_event', self._al_presionar_en_grafico)
        self.canvas_env.mpl_connect('motion_notify_event', self._al_mover_en_grafico)
        self.canvas_env.mpl_connect('button_release_event', self._al_soltar_en_grafico)
        self.toolbar_env = NavigationToolbar(self.canvas_env, panel_der)
        self.lbl_ayuda_umbral = QLabel(
            "Tip: Arrastre la línea roja (clic izquierdo) o haga clic derecho en el gráfico para mover el umbral de ruido; "
            "EVAL. (%) y COMP. (%) se recalculan automáticamente.",
            panel_der
        )
        self.lbl_ayuda_umbral.setStyleSheet("color: #475569; font-size: 8.5pt;")
        layout_der.addWidget(self.toolbar_env)
        layout_der.addWidget(self.lbl_ayuda_umbral)
        layout_der.addWidget(self.canvas_env, stretch=1)

        layout_pag = QHBoxLayout()
        self.btn_pag_ant = QPushButton("◀ Anterior", panel_der)
        self.btn_pag_ant.clicked.connect(lambda: self.cambiar_pagina(-1))
        self.lbl_pag_info = QLabel("Esperando evaluación...", panel_der)
        self.lbl_pag_info.setAlignment(Qt.AlignCenter)
        self.btn_pag_sig = QPushButton("Siguiente ▶", panel_der)
        self.btn_pag_sig.clicked.connect(lambda: self.cambiar_pagina(1))
        layout_pag.addWidget(self.btn_pag_ant)
        layout_pag.addWidget(self.lbl_pag_info, stretch=1)
        layout_pag.addWidget(self.btn_pag_sig)
        layout_der.addLayout(layout_pag)

        splitter.addWidget(panel_izq)
        splitter.addWidget(panel_der)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([580, 720])
        layout_raiz.addWidget(splitter, stretch=1)

        self._habilitar_controles(False)

    def _habilitar_controles(self, habilitado):
        for btn in (
            self.btn_sel_todas, self.btn_sel_ninguna, self.btn_graficar,
            self.btn_guardar_umbrales, self.btn_guardar, self.btn_pag_ant, self.btn_pag_sig
        ):
            btn.setEnabled(habilitado)

    def iniciar_evaluacion(self):
        """Inicia la lectura de MiniSEED diarios y cálculo de envolventes en segundo plano."""
        if self.hilo_eval is not None and self.hilo_eval.isRunning():
            return

        dir_registros = self.directorios.get('Directorio_registros', '')
        if not dir_registros or not os.path.isdir(dir_registros):
            self.lbl_estado.setText(f"Sin carpeta de registros continuos: {dir_registros}")
            self.barra_progreso.setVisible(False)
            self.btn_reevaluar.setEnabled(True)
            return

        self._habilitar_controles(False)
        self.btn_reevaluar.setEnabled(False)
        self.btn_cancelar_eval.setVisible(True)
        self.barra_progreso.setVisible(True)
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(0)
        self.lbl_estado.setText("Iniciando lectura de registros continuos...")

        self.hilo_eval = HiloEvaluacionEstaciones(self.archivo, self.directorios, self)
        self.hilo_eval.progreso.connect(self._al_progresar)
        self.hilo_eval.terminado.connect(self._al_finalizar_evaluacion)
        self.hilo_eval.error.connect(self._al_fallar_evaluacion)
        self.hilo_eval.start()

    def cancelar_evaluacion(self):
        if self.hilo_eval is not None and self.hilo_eval.isRunning():
            self.hilo_eval.requestInterruption()
            self.lbl_estado.setText("Cancelando evaluación...")

    def _al_progresar(self, actual, total, mensaje):
        self.barra_progreso.setMaximum(max(1, total))
        self.barra_progreso.setValue(actual)
        self.lbl_estado.setText(mensaje)

    def _al_fallar_evaluacion(self, msg_error):
        self.btn_cancelar_eval.setVisible(False)
        self.btn_reevaluar.setEnabled(True)
        self.lbl_estado.setText(f"Error: {msg_error}")
        QMessageBox.critical(self, "Error en evaluación", f"No se pudo evaluar el estado de estaciones:\n{msg_error}")

    def _al_finalizar_evaluacion(self, resultado):
        self.btn_cancelar_eval.setVisible(False)
        self.barra_progreso.setVisible(False)
        self.btn_reevaluar.setEnabled(True)

        self.evaluacion = resultado[0] if resultado else {}
        self.tr_Canal = resultado[1] if resultado else []
        self._poblar_tabla_estaciones()

        if not self.indice_estaciones:
            self.lbl_estado.setText("No se encontraron registros continuos de 24 h para este día.")
            self.graficar()
            return

        self.lbl_estado.setText(f"Evaluación completada ({len(self.indice_estaciones)} estaciones con registro continuo).")
        self._habilitar_controles(True)
        self.graficar()

    def _poblar_tabla_estaciones(self):
        """Construye dinámicamente la tabla desplazable de estaciones y recupera valores previos de _est.csv."""
        # Limpiar tabla previa
        while self.grid_tabla.count():
            item = self.grid_tabla.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        self.ck_box_disp_canal = {}
        self.sp_umbral_canal = {}
        self.lnedit_eval_canal = {}
        self.sp_box_canal = {}
        self.lbl_comportamiento = {}
        self.cmb_box_comentario = {}
        self.indice_estaciones = []
        self.enlace = [0] * self.numero_estaciones
        self.comportamiento = [0] * self.numero_estaciones
        self.detalle = [0] * self.numero_estaciones
        self.umbrales_ruido = [0.0] * self.numero_estaciones
        self.umbrales_originales = [0.0] * self.numero_estaciones

        # Recuperar valores previos de enlace/detalle si AAAAMMDD_est.csv ya existía
        enlaces_prev = {}
        detalles_prev = {}
        if self.archivo_comportamiento and os.path.isfile(self.archivo_comportamiento):
            try:
                with open(self.archivo_comportamiento, 'r', encoding='utf-8', errors='ignore') as f:
                    filas = list(csv.reader(f, delimiter=';'))
                if len(filas) >= 4:
                    cods_prev, enl_prev, _, det_prev = filas[0], filas[1], filas[2], filas[3]
                    for j, cod in enumerate(cods_prev):
                        if j < len(enl_prev) and str(enl_prev[j]).strip().isdigit():
                            enlaces_prev[cod.strip()] = int(enl_prev[j])
                        if j < len(det_prev) and str(det_prev[j]).strip().isdigit():
                            detalles_prev[cod.strip()] = int(det_prev[j])
            except Exception as e:
                print(f"[WARN] No se pudo leer archivo previo {self.archivo_comportamiento}: {e}")

        encabezados = ["ESTACIÓN", "COD.", "PLOT", "UMBRAL", "EVAL. (%)", "ENLACE (%)", "COMP. (%)", "DETALLE"]
        for col, txt in enumerate(encabezados):
            self.grid_tabla.addWidget(QLabel(f"<b>{txt}</b>", self.contenedor_tabla), 0, col)

        nombres = self.parametros['NOMBRE']
        codigos = self.parametros['CODIGO']
        ruidos_cfg = self.parametros['RUIDO']
        k = 0
        for i in range(self.numero_estaciones):
            try:
                umb_cfg = float(ruidos_cfg[i])
            except (ValueError, TypeError, IndexError):
                umb_cfg = 0.0
            self.umbrales_ruido[i] = umb_cfg
            self.umbrales_originales[i] = umb_cfg

            if self.evaluacion.get(i, -1) == -1:
                continue
            fila_g = k + 1
            cod = str(codigos[i]).strip()
            val_eval = float(self.evaluacion[i])
            val_enlace = enlaces_prev.get(cod, 100)
            if val_enlace <= 0:
                val_enlace = 100
            val_comp = round(100.0 * val_eval / val_enlace, 1) if val_enlace > 0 else 0.0
            val_det = min(max(0, detalles_prev.get(cod, 0)), len(self.LISTA_DETALLE) - 1)

            self.enlace[i] = val_enlace
            self.comportamiento[i] = val_comp
            self.detalle[i] = val_det

            chk = QCheckBox(self.contenedor_tabla)
            if k == 0:
                chk.setChecked(True)
            chk.stateChanged.connect(self.al_cambiar_seleccion_grafico)
            self.ck_box_disp_canal[k] = chk

            sp_umbral = QDoubleSpinBox(self.contenedor_tabla)
            sp_umbral.setRange(0.0, 1000000.0)
            sp_umbral.setDecimals(1)
            sp_umbral.setSingleStep(5.0)
            sp_umbral.setMaximumWidth(78)
            sp_umbral.setValue(umb_cfg)
            sp_umbral.valueChanged.connect(lambda val, idx_k=k: self.actualizar_umbral_estacion(idx_k, val))
            self.sp_umbral_canal[k] = sp_umbral

            txt_eval = QLineEdit(str(int(round(val_eval))), self.contenedor_tabla)
            txt_eval.setMaximumWidth(48)
            txt_eval.setReadOnly(True)
            self.lnedit_eval_canal[k] = txt_eval

            sp_enlace = QSpinBox(self.contenedor_tabla)
            sp_enlace.setRange(0, 100)
            sp_enlace.setSingleStep(10)
            sp_enlace.setValue(val_enlace)
            sp_enlace.valueChanged.connect(self.calcular)
            self.sp_box_canal[k] = sp_enlace

            lbl_comp = QLabel(str(val_comp), self.contenedor_tabla)
            self.lbl_comportamiento[k] = lbl_comp

            cmb_det = QComboBox(self.contenedor_tabla)
            cmb_det.addItems(self.LISTA_DETALLE)
            cmb_det.setCurrentIndex(val_det)
            self.cmb_box_comentario[k] = cmb_det

            self.grid_tabla.addWidget(QLabel(str(nombres[i]), self.contenedor_tabla), fila_g, 0)
            self.grid_tabla.addWidget(QLabel(cod, self.contenedor_tabla), fila_g, 1)
            self.grid_tabla.addWidget(chk, fila_g, 2)
            self.grid_tabla.addWidget(sp_umbral, fila_g, 3)
            self.grid_tabla.addWidget(txt_eval, fila_g, 4)
            self.grid_tabla.addWidget(sp_enlace, fila_g, 5)
            self.grid_tabla.addWidget(lbl_comp, fila_g, 6)
            self.grid_tabla.addWidget(cmb_det, fila_g, 7)

            self.indice_estaciones.append(i)
            k += 1

        self.grid_tabla.setRowStretch(k + 1, 1)

    def actualizar_umbral_estacion(self, k, nuevo_umbral, desde_grafico=False):
        """
        Actualiza el umbral de ruido de la estación k, recalcula automáticamente EVAL. (%) y
        COMP. (%) sobre la envolvente de 24 h y sincroniza la línea roja en el gráfico embebido.
        """
        if k < 0 or k >= len(self.indice_estaciones):
            return
        nuevo_umbral = max(0.0, float(nuevo_umbral))
        idx_est = self.indice_estaciones[k]
        self.umbrales_ruido[idx_est] = nuevo_umbral

        # Sincronizar SpinBox si el cambio vino desde el arrastre/clic en el gráfico
        if desde_grafico and k in self.sp_umbral_canal:
            sp = self.sp_umbral_canal[k]
            sp.blockSignals(True)
            sp.setValue(nuevo_umbral)
            sp.blockSignals(False)

        # Resaltar visualmente si difiere del valor guardado en estaciones.csv
        if k in self.sp_umbral_canal:
            modificado = abs(nuevo_umbral - self.umbrales_originales[idx_est]) > 1e-3
            self.sp_umbral_canal[k].setStyleSheet(
                "QDoubleSpinBox { background-color: #fef3c7; font-weight: bold; }" if modificado else ""
            )

        # Recálculo automático inmediato (NumPy O(N), < 1 ms)
        env_est = self.tr_Canal[k]
        if env_est is not None and len(env_est) > 0:
            val_eval = round((int(np.count_nonzero(env_est < nuevo_umbral)) / len(env_est)) * 100.0, 0)
        else:
            val_eval = 0.0
        self.evaluacion[idx_est] = val_eval
        if k in self.lnedit_eval_canal:
            self.lnedit_eval_canal[k].setText(str(int(round(val_eval))))

        val_enlace = int(self.sp_box_canal[k].value()) if k in self.sp_box_canal else 100
        val_comp = round(100.0 * val_eval / val_enlace, 1) if val_enlace > 0 else 0.0
        self.enlace[idx_est] = val_enlace
        self.comportamiento[idx_est] = val_comp
        if k in self.lbl_comportamiento:
            self.lbl_comportamiento[k].setText(str(val_comp))

        # Actualizar en sitio la línea roja, leyenda y título si la estación está visible en el visor
        for ax, info in self.graficos_activos.items():
            if info['k'] == k:
                info['linea'].set_ydata([nuevo_umbral, nuevo_umbral])
                info['linea'].set_label(f"Umbral ruido = {nuevo_umbral:.1f}")
                ax.legend(loc='upper right', fontsize=7.2, framealpha=0.8)
                ax.set_title(
                    f"{info['encabezado']}  |  Eval: {val_eval:.0f}%  |  "
                    f"Enlace: {val_enlace}%  |  Comp: {val_comp}%",
                    fontsize=8.5, fontweight='bold', pad=3
                )
                self.canvas_env.draw_idle()
                break

    def _al_presionar_en_grafico(self, event):
        if event.inaxes not in self.graficos_activos or event.ydata is None:
            return
        if self.toolbar_env.mode:
            return  # Respetar modo zoom/pan activo en la barra Matplotlib
        info = self.graficos_activos[event.inaxes]
        if event.button == 3:
            # Clic derecho: fijar umbral directamente en la cota Y seleccionada
            self.actualizar_umbral_estacion(info['k'], event.ydata, desde_grafico=True)
        elif event.button == 1:
            # Clic izquierdo cerca de la línea roja (tolerancia 6% del rango Y) inicia arrastre
            y_min, y_max = event.inaxes.get_ylim()
            tolerancia = max((y_max - y_min) * 0.06, 1.0)
            umbral_actual = self.umbrales_ruido[info['idx_est']]
            if abs(event.ydata - umbral_actual) <= tolerancia:
                self._arrastre_ax = event.inaxes

    def _al_mover_en_grafico(self, event):
        if self._arrastre_ax is None or event.inaxes != self._arrastre_ax or event.ydata is None:
            return
        info = self.graficos_activos.get(self._arrastre_ax)
        if info is not None:
            self.actualizar_umbral_estacion(info['k'], event.ydata, desde_grafico=True)

    def _al_soltar_en_grafico(self, event):
        self._arrastre_ax = None

    def cambiar_seleccion_masiva(self, marcar):
        for chk in self.ck_box_disp_canal.values():
            chk.blockSignals(True)
            chk.setChecked(marcar)
            chk.blockSignals(False)
        self.pagina_graficos = 0
        self.graficar()

    def al_cambiar_seleccion_grafico(self):
        self.pagina_graficos = 0
        self.graficar()

    def cambiar_pagina(self, delta):
        seleccionadas = [i for i in range(len(self.indice_estaciones)) if self.ck_box_disp_canal[i].isChecked()]
        total_pags = max(1, (len(seleccionadas) + self.MAX_GRAFICOS_PAGINA - 1) // self.MAX_GRAFICOS_PAGINA)
        self.pagina_graficos = (self.pagina_graficos + delta) % total_pags
        self.graficar()

    def graficar(self):
        """Grafica en el visor embebido las envolventes de 24 h y el umbral RUIDO editable por estación."""
        self.figura_env.clear()
        self.graficos_activos = {}
        self._arrastre_ax = None
        nombres = self.parametros['NOMBRE']
        codigos = self.parametros['CODIGO']
        try:
            dia_ = obtencion_hora(self.archivo).strftime("%Y/%m/%d")
        except Exception:
            dia_ = os.path.basename(str(self.archivo))

        seleccionadas = [i for i in range(len(self.indice_estaciones)) if self.ck_box_disp_canal[i].isChecked()]
        if not seleccionadas:
            ax = self.figura_env.add_subplot(111)
            ax.text(
                0.5, 0.5,
                "Marca una o más estaciones en la columna PLOT\npara visualizar su envolvente de 24 h y ajustar el umbral de ruido.",
                ha='center', va='center', fontsize=10, color='#555555', transform=ax.transAxes
            )
            ax.axis('off')
            self.lbl_pag_info.setText("Sin estaciones seleccionadas")
            self.btn_pag_ant.setEnabled(False)
            self.btn_pag_sig.setEnabled(False)
            self.canvas_env.draw_idle()
            return

        total_pags = max(1, (len(seleccionadas) + self.MAX_GRAFICOS_PAGINA - 1) // self.MAX_GRAFICOS_PAGINA)
        if self.pagina_graficos >= total_pags:
            self.pagina_graficos = 0

        inicio = self.pagina_graficos * self.MAX_GRAFICOS_PAGINA
        lote = seleccionadas[inicio:inicio + self.MAX_GRAFICOS_PAGINA]
        n_sub = len(lote)

        for pos, i in enumerate(lote, start=1):
            ax = self.figura_env.add_subplot(n_sub, 1, pos)
            idx_est = self.indice_estaciones[i]
            env_est = self.tr_Canal[i]
            muestras = len(env_est)
            if muestras > 0:
                paso_plot = max(1, muestras // 8000)
                if paso_plot > 1:
                    n_bloques = muestras // paso_plot
                    env_plot = np.max(env_est[:n_bloques * paso_plot].reshape(n_bloques, paso_plot), axis=1)
                else:
                    env_plot = env_est
                x_1 = np.linspace(0, 24, len(env_plot))
                ax.plot(x_1, env_plot, color='#1d4ed8', linewidth=0.8)

            umbral_val = float(self.umbrales_ruido[idx_est])
            linea_umbral = ax.axhline(
                y=umbral_val, color='#dc2626', linestyle='--', linewidth=1.5,
                label=f"Umbral ruido = {umbral_val:.1f}"
            )

            encabezado = f"{nombres[idx_est]} ({codigos[idx_est]}) — {dia_}"
            titulo = (
                f"{encabezado}  |  Eval: {self.evaluacion[idx_est]:.0f}%  |  "
                f"Enlace: {self.enlace[idx_est]}%  |  Comp: {self.comportamiento[idx_est]}%"
            )
            ax.set_title(titulo, fontsize=8.5, fontweight='bold', pad=3)
            ax.set_xlim(0, 24)
            ax.set_xticks(range(0, 25, 2))
            ax.tick_params(labelsize=7.5)
            ax.grid(True, linestyle=':', alpha=0.45)
            ax.legend(loc='upper right', fontsize=7.2, framealpha=0.8)
            if pos == n_sub:
                ax.set_xlabel("Hora UTC (0 - 24 h)", fontsize=8)

            self.graficos_activos[ax] = {
                'k': i,
                'idx_est': idx_est,
                'linea': linea_umbral,
                'encabezado': encabezado,
            }

        self.figura_env.tight_layout(pad=0.9)
        self.canvas_env.draw_idle()

        self.lbl_pag_info.setText(
            f"Mostrando {inicio + 1}–{inicio + n_sub} de {len(seleccionadas)} estación(es) | Página {self.pagina_graficos + 1}/{total_pags}"
        )
        self.btn_pag_ant.setEnabled(total_pags > 1)
        self.btn_pag_sig.setEnabled(total_pags > 1)

    def guardar_umbrales_estaciones_csv(self, silencioso=False):
        """Traslada los umbrales de ruido calibrados a la columna RUIDO(15) de estaciones.csv."""
        cambios = {}
        codigos = self.parametros['CODIGO']
        for idx_est in self.indice_estaciones:
            nuevo = float(self.umbrales_ruido[idx_est])
            orig = float(self.umbrales_originales[idx_est])
            if abs(nuevo - orig) > 1e-3:
                cod = str(codigos[idx_est]).strip()
                cambios[cod] = (orig, nuevo, idx_est)

        if not cambios:
            if not silencioso:
                QMessageBox.information(self, "Sin cambios", "No hay umbrales de ruido modificados para trasladar a estaciones.csv.")
            return 0

        ruta_est_csv = os.path.abspath(os.path.join(ruta_datos, "estaciones.csv"))
        try:
            filas_est = lectura_archivo(ruta_est_csv) or []
            if len(filas_est) < 2:
                raise RuntimeError(f"Archivo inválido o vacío: {ruta_est_csv}")

            actualizadas = []
            for fila in filas_est[1:]:
                if len(fila) > 21:
                    cod_fila = str(fila[2]).strip()
                    if cod_fila in cambios:
                        orig, nuevo, idx_est = cambios[cod_fila]
                        txt_nuevo = str(int(round(nuevo))) if abs(nuevo - round(nuevo)) < 1e-4 else f"{nuevo:.1f}"
                        fila[21] = txt_nuevo
                        self.umbrales_originales[idx_est] = nuevo
                        self.parametros['RUIDO'][idx_est] = txt_nuevo
                        actualizadas.append(f"• {cod_fila}: {orig:g} → {txt_nuevo}")

            escritura_archivo(ruta_est_csv, filas_est)

            # Quitar resaltado amarillo de los SpinBox ya persistidos
            for k, idx_est in enumerate(self.indice_estaciones):
                if k in self.sp_umbral_canal:
                    self.sp_umbral_canal[k].setStyleSheet("")

            self.lbl_estado.setText(f"Umbrales calibrados guardados en estaciones.csv ({len(actualizadas)} estación/es).")
            if not silencioso:
                QMessageBox.information(
                    self,
                    "Umbrales Guardados",
                    "Se trasladaron los umbrales calibrados a estaciones.csv:\n\n" + "\n".join(actualizadas)
                )
            return len(actualizadas)
        except Exception as e_u:
            if not silencioso:
                QMessageBox.critical(self, "Error al guardar umbrales", f"No se pudo actualizar estaciones.csv:\n{e_u}")
            return 0

    def calcular(self):
        for i in range(len(self.indice_estaciones)):
            idx_est = self.indice_estaciones[i]
            val_enlace = int(self.sp_box_canal[i].value())
            val_comp = round(100.0 * float(self.evaluacion[idx_est]) / val_enlace, 1) if val_enlace > 0 else 0.0
            self.enlace[idx_est] = val_enlace
            self.comportamiento[idx_est] = val_comp
            self.detalle[idx_est] = self.cmb_box_comentario[i].currentIndex()
            self.lbl_comportamiento[i].setText(str(val_comp))
        if hasattr(self, 'canvas_env'):
            self.graficar()

    def guardar_comportamiento(self):
        """Guarda las evaluaciones en AAAAMMDD_est.csv y ofrece trasladar umbrales modificados a estaciones.csv."""
        if not self.indice_estaciones or not self.archivo_comportamiento:
            return
        self.calcular()

        hay_umbrales_mod = any(
            abs(self.umbrales_ruido[idx_est] - self.umbrales_originales[idx_est]) > 1e-3
            for idx_est in self.indice_estaciones
        )
        if hay_umbrales_mod:
            resp = QMessageBox.question(
                self,
                "Umbrales modificados",
                "Se modificaron umbrales de ruido en una o más estaciones.\n"
                "¿Desea trasladar también estos valores calibrados a estaciones.csv?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            if resp == QMessageBox.Yes:
                self.guardar_umbrales_estaciones_csv(silencioso=True)

        try:
            with open(self.archivo_comportamiento, 'w', newline='') as archivo_grabar:
                escritor_csv = csv.writer(archivo_grabar, delimiter=';')
                escritor_csv.writerow(self.parametros['CODIGO'])
                escritor_csv.writerow(self.enlace)
                escritor_csv.writerow(self.comportamiento)
                escritor_csv.writerow(self.detalle)
            self.lbl_estado.setText(f"Guardado correctamente en {os.path.basename(self.archivo_comportamiento)}")
            QMessageBox.information(self, "Guardado", f"Estado de estaciones guardado en:\n{self.archivo_comportamiento}")
        except Exception as e_csv:
            QMessageBox.warning(self, "Error al guardar", f"No se pudo escribir {self.archivo_comportamiento}:\n{e_csv}")

    def closeEvent(self, event):
        if self.hilo_eval is not None and self.hilo_eval.isRunning():
            self.hilo_eval.requestInterruption()
            self.hilo_eval.wait(1500)
        try:
            self.figura_env.clf()
        except Exception:
            pass
        self.cerrado.emit()
        event.accept()
