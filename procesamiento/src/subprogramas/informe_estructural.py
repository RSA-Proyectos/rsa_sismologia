"""
================================================================================
Subprograma: informe_estructural.py
Propósito:   Subsección del menú 'Informes' en `programa_integrado.py` para el
             Análisis Dinámico Estructural Multi-Estación (2 a 15+ acelerómetros)
             conectado directamente a la base de datos activa de la RSA (`DIA/`)
             y `estaciones.csv`, separando sistemas instrumentales independientes
             (ej. ETNA vs. RSA 20-bit) y exportando insumos para SAP2000.
================================================================================
"""

import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import obspy
import pandas as pd
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5 import uic
from PyQt5.QtCore import QDate, Qt, QThread, pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHeaderView,
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)


def _agregar_rutas_proyecto():
    ruta_src = Path(__file__).resolve().parent.parent
    ruta_lib = str(ruta_src / "librerias")
    if ruta_lib not in sys.path:
        sys.path.insert(0, ruta_lib)


_agregar_rutas_proyecto()
from rsa_analisis_estructural import (
    _cargar_trazas_par_evento,
    calcular_ventana_arias,
    cargar_catalogo_estaciones,
    cargar_perfiles_estructuras,
    configuracion_chanlud_separada_por_defecto,
    ejecutar_analisis_estructural,
    ejecutar_refinamiento_post_reporte,
    guardar_perfiles_estructuras,
)
from rsa_utilidades import cargar_config_local_pc, guardar_config_local_pc


class HiloRefinamientoEstructural(QThread):
    """Hilo de fondo para regenerar reportes y salidas SAP2000 sin re-escanear DIA/."""

    progreso = pyqtSignal(int, str)
    finalizado = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, parametros: dict, parent=None):
        super().__init__(parent)
        self.parametros = dict(parametros)

    def run(self):
        try:
            resultado = ejecutar_refinamiento_post_reporte(
                directorio_bd=self.parametros["directorio_bd"],
                fecha_inicio=self.parametros["fecha_inicio"],
                fecha_fin=self.parametros["fecha_fin"],
                dir_salida=self.parametros["dir_salida"],
                config_estaciones=self.parametros["config_estaciones"],
                eventos_seleccionados=self.parametros["eventos_seleccionados"],
                modo_ejes=self.parametros.get("modo_ejes", "locales"),
                freqmin=self.parametros.get("freqmin", 0.5),
                freqmax=self.parametros.get("freqmax", 25.0),
                snr_min=self.parametros.get("snr_min", 5.0),
                coherencia_min=self.parametros.get("coherencia_min", 0.70),
                ruta_niveles_embalse=self.parametros.get("ruta_niveles_embalse") or None,
                offset_embalse_utc_horas=self.parametros.get("offset_embalse_utc_horas", -5.0),
                top_n_sap2000=self.parametros.get("top_n_sap2000", 10),
                nombre_estructura=self.parametros.get("nombre_estructura", ""),
                exportar_mseed=self.parametros.get("exportar_mseed", False),
                dir_paquete_externo=self.parametros.get("dir_paquete_externo") or None,
                callback_progreso=lambda pct, msg: self.progreso.emit(int(pct), str(msg)),
            )
            self.finalizado.emit(resultado)
        except Exception as exc:
            self.error.emit(str(exc))


class HiloAnalisisEstructural(QThread):
    """Hilo de fondo para ejecutar el análisis multi-estación sin congelar PyQt5."""

    progreso = pyqtSignal(int, str)
    finalizado = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, parametros: dict, parent=None):
        super().__init__(parent)
        self.parametros = dict(parametros)

    def run(self):
        try:
            resultado = ejecutar_analisis_estructural(
                directorio_bd=self.parametros["directorio_bd"],
                fecha_inicio=self.parametros["fecha_inicio"],
                fecha_fin=self.parametros["fecha_fin"],
                dir_salida=self.parametros["dir_salida"],
                config_estaciones=self.parametros["config_estaciones"],
                azimut_radial_deg=self.parametros.get("azimut_radial_deg", 0.0),
                freqmin=self.parametros.get("freqmin", 0.5),
                freqmax=self.parametros.get("freqmax", 25.0),
                snr_min=self.parametros.get("snr_min", 5.0),
                coherencia_min=self.parametros.get("coherencia_min", 0.70),
                ruta_niveles_embalse=self.parametros.get("ruta_niveles_embalse") or None,
                offset_embalse_utc_horas=self.parametros.get("offset_embalse_utc_horas", -5.0),
                top_n_sap2000=self.parametros.get("top_n_sap2000", 10),
                callback_progreso=lambda pct, msg: self.progreso.emit(int(pct), str(msg)),
                nombre_estructura=self.parametros.get("nombre_estructura", ""),
                solo_aportantes=self.parametros.get("solo_aportantes", True),
                incluir_frec_monoestacion=self.parametros.get("incluir_frec_monoestacion", False),
                exportar_mseed=self.parametros.get("exportar_mseed", False),
                dir_paquete_externo=self.parametros.get("dir_paquete_externo") or None,
                modo_ejes=self.parametros.get("modo_ejes", "locales"),
            )
            self.finalizado.emit(resultado)
        except Exception as exc:
            self.error.emit(str(exc))


class Informe_estructural(QWidget):
    """
    Subprograma embebible (QWidget) bajo el menú 'Informes' para ejecutar y
    visualizar el Análisis Dinámico Estructural multi-estación (2 a 15+ sensores)
    directamente sobre la base de datos activa de la RSA.
    """

    cerrado = pyqtSignal()

    def __init__(self, archivo="", directorio_trabajo="", responsable="", periodo="", parent=None):
        super().__init__(parent)
        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.periodo = periodo
        self.hilo_actual = None
        self._ultima_salida = ""
        self._ultima_ruta_pdf = ""
        self._eventos_considerados = []
        self._eventos_filtrados = []
        self._pixmaps_figuras = {}
        self.catalogo_estaciones = cargar_catalogo_estaciones()
        self.perfiles_estructuras = cargar_perfiles_estructuras(self.catalogo_estaciones)
        self._cargando_perfil = False

        ruta_ui = Path(__file__).resolve().parent.parent / "ui" / "InformeEstructural.ui"
        uic.loadUi(str(ruta_ui), self)

        # Proporción óptima: panel de control compacto y máximo espacio para gráficos
        self.splitter_principal.setStretchFactor(0, 0)
        self.splitter_principal.setStretchFactor(1, 1)
        self.splitter_principal.setSizes([460, 800])
        for lbl_f in (self.lbl_fig01, self.lbl_fig02, self.lbl_fig03):
            lbl_f.setMinimumSize(1, 1)

        # Mostrar raíz de BD activa heredada de programa_integrado.py
        if self.directorio_trabajo:
            self.lbl_bd_activa_ruta.setText(self.directorio_trabajo)
        else:
            self.lbl_bd_activa_ruta.setText("(Sin directorio de trabajo activo)")

        # Fechas por defecto (2020-01-01 hasta hoy)
        self.dt_fecha_inicio.setDate(QDate(2020, 1, 1))
        self.dt_fecha_fin.setDate(QDate.currentDate())

        # Configurar tabla editable de estaciones (✓ | Estación | Rol | Cota | Áng. (°) | Sistema)
        hdr = self.tbl_estaciones.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.tbl_estaciones.verticalHeader().setVisible(False)

        # Cargar catálogo de estructuras/grupos guardados en el selector superior
        self.config_pc = cargar_config_local_pc()
        ultima_est = str(self.config_pc.get("informe_estructural_estructura", "") or "").strip()
        self._refrescar_combo_estructuras(seleccionar_nombre=ultima_est)
        if self.cmb_estructura.count() > 0:
            self._aplicar_perfil_estructura(self.cmb_estructura.currentText())
        else:
            self._cargar_lista_en_tabla(configuracion_chanlud_separada_por_defecto(self.catalogo_estaciones))

        # Precargar última carpeta de salida y archivo de embalse recordados
        ultima_salida = str(self.config_pc.get("informe_estructural_salida", "") or "").strip()
        if ultima_salida and os.path.isdir(ultima_salida):
            self.txt_carpeta_salida.setText(ultima_salida)
        ultimo_embalse = str(self.config_pc.get("informe_estructural_embalse", "") or "").strip()
        if ultimo_embalse and os.path.isfile(ultimo_embalse):
            self.txt_niveles_embalse.setText(ultimo_embalse)

        # Conexiones
        self.btn_regresar.clicked.connect(self._regresar_ventana_anterior)
        self.chk_exportar_paquete.toggled.connect(self._al_cambiar_exportar_paquete)
        self._al_cambiar_exportar_paquete(self.chk_exportar_paquete.isChecked())
        self.btn_buscar_salida.clicked.connect(self._seleccionar_carpeta_salida)
        self.btn_buscar_embalse.clicked.connect(self._seleccionar_niveles_embalse)
        self.cmb_ref_horaria_embalse.currentIndexChanged.connect(self._actualizar_ref_horaria_embalse)
        self._actualizar_ref_horaria_embalse(0)
        self.cmb_estructura.activated[str].connect(self._aplicar_perfil_estructura)
        self.btn_guardar_estructura.clicked.connect(self._guardar_perfil_estructura)
        self.btn_eliminar_estructura.clicked.connect(self._eliminar_perfil_estructura)
        self.btn_agregar_estacion.clicked.connect(self._agregar_fila_estacion)
        self.btn_quitar_estacion.clicked.connect(self._quitar_fila_estacion)
        self.btn_guardar_cfg.clicked.connect(self._guardar_config_json)
        self.btn_cargar_cfg.clicked.connect(self._cargar_config_json)
        self.btn_ejecutar_analisis.clicked.connect(self._iniciar_ejecucion)
        self.btn_abrir_salida.clicked.connect(self._abrir_carpeta_salida)
        self.btn_abrir_pdf.clicked.connect(self._abrir_informe_pdf)

        # Configurar pestaña "Eventos Considerados" (tabla 21 cols + visor Matplotlib embebido)
        self.splitter_eventos.setStretchFactor(0, 0)
        self.splitter_eventos.setStretchFactor(1, 1)
        self.splitter_eventos.setSizes([225, 425])
        hdr_ev = self.tbl_eventos_considerados.horizontalHeader()
        for ci_ev in range(self.tbl_eventos_considerados.columnCount()):
            hdr_ev.setSectionResizeMode(ci_ev, QHeaderView.ResizeToContents)
        hdr_ev.setSectionResizeMode(self.tbl_eventos_considerados.columnCount() - 1, QHeaderView.Stretch)
        self.tbl_eventos_considerados.verticalHeader().setVisible(False)

        self.fig_evento = Figure(figsize=(8, 4.6), dpi=100)
        self.canvas_evento = FigureCanvas(self.fig_evento)
        self.layout_visor_evento.addWidget(self.canvas_evento)
        self._dibujar_visor_evento_vacio("Ejecute un análisis o cargue una corrida previa para navegar y refinar los eventos.")

        self.btn_ev_anterior.clicked.connect(self._evento_anterior)
        self.btn_ev_siguiente.clicked.connect(self._evento_siguiente)
        self.chk_ev_solo_aprobados.toggled.connect(self._refrescar_tabla_eventos)
        self.tbl_eventos_considerados.currentCellChanged.connect(self._al_seleccionar_fila_evento)
        self.tbl_eventos_considerados.itemChanged.connect(self._al_cambiar_check_evento)
        self.btn_cargar_corrida_previa.clicked.connect(self._cargar_corrida_previa)
        self.btn_recorte_arias.clicked.connect(self._aplicar_recorte_arias_todos)
        self.btn_ev_aplicar_ventana.clicked.connect(self._aplicar_ventana_manual_evento)
        self.btn_ev_limpiar_ventana.clicked.connect(self._limpiar_ventana_evento)
        self.btn_regenerar_post.clicked.connect(self._iniciar_regeneracion_post_reporte)

        self.txt_bitacora.setPlainText(
            "Análisis Dinámico Estructural Multi-Estación (SHM / Insumos SAP2000).\n"
            "• Seleccione una Estructura o campamento arriba para cargar automáticamente sus estaciones.\n"
            "• Para crear un nuevo grupo (ej. estaciones de Labrado u otro campamento), escriba el nombre,\n"
            "  agregue las estaciones (+ Estación), defina BASE y RESPUESTA y pulse 'Guardar'.\n"
            "• La columna 'Sistema' permite separar equipos distintos en la misma estructura\n"
            "  (ej. ETNA y RSA_20BIT en Chanlud); déjela en 'Principal' si todas comparan contra la misma BASE."
        )

    def _opciones_estaciones_disponibles(self):
        """
        Retorna lista de etiquetas `CODIGO — NOMBRE` con los acelerógrafos primero
        y luego el resto de estaciones de `estaciones.csv` (para campamentos mixtos).
        """
        acels = []
        otras = []
        for cod, info in sorted(self.catalogo_estaciones.items()):
            nom = str(info.get("nombre", "")).strip()
            sensor = str(info.get("sensor", "")).upper()
            etq = f"{cod} — {nom}" if nom else cod
            if "ACEL" in sensor:
                acels.append(etq)
            else:
                otras.append(f"{etq} [SÍSM]")
        opciones = acels + otras
        if not opciones:
            opciones = ["CHAB", "CHAC", "CHA1", "CHA2"]
        return opciones

    @staticmethod
    def _extraer_codigo_estacion(texto: str) -> str:
        txt = str(texto or "").strip()
        if not txt:
            return ""
        for sep in ("—", " - ", " "):
            if sep in txt:
                return txt.split(sep, 1)[0].strip().upper()
        return txt.upper()

    def _refrescar_combo_estructuras(self, seleccionar_nombre: str = ""):
        self._cargando_perfil = True
        try:
            self.cmb_estructura.clear()
            for nom in self.perfiles_estructuras.keys():
                self.cmb_estructura.addItem(nom)
            if seleccionar_nombre:
                idx = self.cmb_estructura.findText(seleccionar_nombre)
                if idx >= 0:
                    self.cmb_estructura.setCurrentIndex(idx)
                else:
                    self.cmb_estructura.setEditText(seleccionar_nombre)
        finally:
            self._cargando_perfil = False

    def _modo_ejes_actual(self) -> str:
        return "globales" if self.cmb_modo_ejes.currentIndex() == 1 else "locales"

    def _aplicar_perfil_estructura(self, nombre: str):
        if self._cargando_perfil:
            return
        nom = str(nombre or "").strip()
        perfil = self.perfiles_estructuras.get(nom)
        if not perfil:
            return
        self._cargando_perfil = True
        try:
            modo_e = str(perfil.get("modo_ejes", "locales")).strip().lower()
            self.cmb_modo_ejes.setCurrentIndex(1 if modo_e == "globales" else 0)
            self._cargar_lista_en_tabla(perfil.get("estaciones", []))
        finally:
            self._cargando_perfil = False

    def _guardar_perfil_estructura(self):
        nombre = self.cmb_estructura.currentText().strip()
        if not nombre:
            QMessageBox.warning(self, "Nombre requerido", "Escriba un nombre para la estructura o grupo antes de guardar.")
            return
        estaciones = self._leer_config_desde_tabla()
        if not estaciones:
            QMessageBox.warning(self, "Sin estaciones", "Agregue al menos una estación antes de guardar la estructura.")
            return
        self.perfiles_estructuras[nombre] = {
            "nombre": nombre,
            "modo_ejes": self._modo_ejes_actual(),
            "estaciones": estaciones,
        }
        try:
            ruta = guardar_perfiles_estructuras(self.perfiles_estructuras)
            self._refrescar_combo_estructuras(seleccionar_nombre=nombre)
            self.lbl_estado_proceso.setText(f"Estructura '{nombre}' guardada ({len(estaciones)} estaciones).")
            QMessageBox.information(
                self,
                "Estructura guardada",
                f"El perfil '{nombre}' quedó guardado y se cargará automáticamente en futuras sesiones.\n\nArchivo:\n{ruta}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error al guardar", f"No se pudo guardar el perfil de estructura:\n{exc}")

    def _eliminar_perfil_estructura(self):
        nombre = self.cmb_estructura.currentText().strip()
        if nombre not in self.perfiles_estructuras:
            QMessageBox.information(self, "Eliminar estructura", "La estructura actual no está guardada en el catálogo.")
            return
        resp = QMessageBox.question(
            self,
            "Eliminar estructura",
            f"¿Desea eliminar el perfil guardado '{nombre}' del catálogo automático?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        self.perfiles_estructuras.pop(nombre, None)
        try:
            guardar_perfiles_estructuras(self.perfiles_estructuras)
            self._refrescar_combo_estructuras()
            if self.cmb_estructura.count() > 0:
                self._aplicar_perfil_estructura(self.cmb_estructura.currentText())
            else:
                self.tbl_estaciones.setRowCount(0)
            self.lbl_estado_proceso.setText(f"Estructura '{nombre}' eliminada del catálogo.")
        except Exception as exc:
            QMessageBox.critical(self, "Error al eliminar", f"No se pudo actualizar el catálogo:\n{exc}")

    def _insertar_fila_tabla(self, item_cfg: dict):
        fila = self.tbl_estaciones.rowCount()
        self.tbl_estaciones.insertRow(fila)

        # Col 0: Check activa
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        chk.setCheckState(Qt.Checked if item_cfg.get("activa", True) else Qt.Unchecked)
        self.tbl_estaciones.setItem(fila, 0, chk)

        # Col 1: Combo Estación (CODIGO — Nombre desde estaciones.csv)
        cmb_est = QComboBox()
        cmb_est.setEditable(True)
        opciones = self._opciones_estaciones_disponibles()
        cmb_est.addItems(opciones)
        cod_sel = self._extraer_codigo_estacion(item_cfg.get("estacion", ""))
        if cod_sel:
            idx_c = -1
            for i, op in enumerate(opciones):
                if self._extraer_codigo_estacion(op) == cod_sel:
                    idx_c = i
                    break
            if idx_c >= 0:
                cmb_est.setCurrentIndex(idx_c)
            else:
                cmb_est.setEditText(cod_sel)
        cmb_est.currentTextChanged.connect(self._al_cambiar_estacion_combo)
        self.tbl_estaciones.setCellWidget(fila, 1, cmb_est)

        # Col 2: Combo Rol (BASE / RESPUESTA)
        cmb_rol = QComboBox()
        cmb_rol.addItems(["BASE", "RESPUESTA"])
        cmb_rol.setToolTip("BASE: estación de referencia (entrada). RESPUESTA: estación comparada contra la BASE.")
        rol_sel = str(item_cfg.get("rol", "RESPUESTA")).strip().upper()
        cmb_rol.setCurrentIndex(0 if rol_sel == "BASE" else 1)
        self.tbl_estaciones.setCellWidget(fila, 2, cmb_rol)

        # Col 3: Cota Z (m)
        cota_v = float(item_cfg.get("cota_m", 0.0) or 0.0)
        self.tbl_estaciones.setItem(fila, 3, QTableWidgetItem(f"{cota_v:.1f}"))

        # Col 4: Ángulo de rotación hacia ejes globales (X, Y) SAP2000 (°)
        ang_v = float(item_cfg.get("angulo_a_global_deg", 0.0) or 0.0)
        it_ang = QTableWidgetItem(f"{ang_v:.2f}")
        it_ang.setToolTip("Ángulo individual (°) para rotar los ejes locales de esta estación hacia el sistema global (X, Y) de SAP2000 (0.0° en estructuras rectas; ej. Chanlud Base -20.14°, Cima +23.60°).")
        self.tbl_estaciones.setItem(fila, 4, it_ang)

        # Col 5: Sistema / Subgrupo instrumental
        it_sis = QTableWidgetItem(str(item_cfg.get("grupo", "Principal")).strip() or "Principal")
        it_sis.setToolTip("Déjelo igual (ej. 'Principal') si todas las estaciones se comparan contra la misma BASE; cámbielo solo para separar sistemas distintos (ej. ETNA vs RSA_20BIT).")
        self.tbl_estaciones.setItem(fila, 5, it_sis)

    def _al_cambiar_estacion_combo(self, texto: str):
        combo = self.sender()
        if combo is None:
            return
        fila_encontrada = -1
        for f in range(self.tbl_estaciones.rowCount()):
            if self.tbl_estaciones.cellWidget(f, 1) is combo:
                fila_encontrada = f
                break
        if fila_encontrada < 0:
            return
        cod = self._extraer_codigo_estacion(texto)
        if cod in self.catalogo_estaciones:
            alt = float(self.catalogo_estaciones[cod].get("altitud_m", 0.0) or 0.0)
            it = self.tbl_estaciones.item(fila_encontrada, 3)
            if it is not None:
                it.setText(f"{alt:.1f}")

    def _cargar_lista_en_tabla(self, lista_cfg: list):
        self.tbl_estaciones.setRowCount(0)
        for it in lista_cfg:
            self._insertar_fila_tabla(it)

    def _leer_config_desde_tabla(self) -> list:
        res = []
        for f in range(self.tbl_estaciones.rowCount()):
            it_chk = self.tbl_estaciones.item(f, 0)
            cmb_est = self.tbl_estaciones.cellWidget(f, 1)
            cmb_rol = self.tbl_estaciones.cellWidget(f, 2)
            it_cota = self.tbl_estaciones.item(f, 3)
            it_ang = self.tbl_estaciones.item(f, 4)
            it_sis = self.tbl_estaciones.item(f, 5)
            try:
                cota_m = float(it_cota.text().replace(",", ".")) if it_cota else 0.0
            except Exception:
                cota_m = 0.0
            try:
                ang_deg = float(it_ang.text().replace(",", ".")) if it_ang else 0.0
            except Exception:
                ang_deg = 0.0
            res.append({
                "activa": bool(it_chk and it_chk.checkState() == Qt.Checked),
                "grupo": (it_sis.text().strip() if it_sis else "") or "Principal",
                "estacion": self._extraer_codigo_estacion(cmb_est.currentText()) if cmb_est else "",
                "rol": cmb_rol.currentText().strip().upper() if cmb_rol else "RESPUESTA",
                "cota_m": cota_m,
                "angulo_a_global_deg": ang_deg,
            })
        return res

    def _agregar_fila_estacion(self):
        sis_def = "Principal"
        rol_def = "BASE" if self.tbl_estaciones.rowCount() == 0 else "RESPUESTA"
        if self.tbl_estaciones.rowCount() > 0:
            it_s = self.tbl_estaciones.item(self.tbl_estaciones.rowCount() - 1, 5)
            if it_s and it_s.text().strip():
                sis_def = it_s.text().strip()
        opciones = self._opciones_estaciones_disponibles()
        cod_def = self._extraer_codigo_estacion(opciones[0]) if opciones else ""
        cota_def = float(self.catalogo_estaciones.get(cod_def, {}).get("altitud_m", 0.0) or 0.0)
        self._insertar_fila_tabla({
            "activa": True,
            "grupo": sis_def,
            "estacion": cod_def,
            "rol": rol_def,
            "cota_m": cota_def,
            "angulo_a_global_deg": 0.0,
        })

    def _quitar_fila_estacion(self):
        fila = self.tbl_estaciones.currentRow()
        if fila >= 0:
            self.tbl_estaciones.removeRow(fila)

    def _guardar_config_json(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar configuración de estructura", self.directorio_trabajo or "", "JSON (*.json)")
        if not ruta:
            return
        try:
            payload = {
                "nombre_estructura": self.cmb_estructura.currentText().strip(),
                "modo_ejes": self._modo_ejes_actual(),
                "estaciones": self._leer_config_desde_tabla(),
            }
            with open(ruta, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
            QMessageBox.information(self, "Configuración exportada", f"Guardado correctamente en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo exportar la configuración:\n{e}")

    def _cargar_config_json(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar configuración de estructura", self.directorio_trabajo or "", "JSON (*.json)")
        if not ruta:
            return
        try:
            with open(ruta, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                nom_est = str(data.get("nombre_estructura", data.get("nombre", ""))).strip()
                if nom_est:
                    self.cmb_estructura.setEditText(nom_est)
                modo_e = str(data.get("modo_ejes", "locales")).strip().lower()
                self.cmb_modo_ejes.setCurrentIndex(1 if modo_e == "globales" else 0)
                lista = data.get("estaciones", [])
            else:
                lista = data
            if isinstance(lista, list) and lista:
                self._cargar_lista_en_tabla(lista)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo importar el archivo JSON:\n{e}")

    def _al_cambiar_exportar_paquete(self, activo: bool):
        self.txt_carpeta_salida.setEnabled(bool(activo))
        self.btn_buscar_salida.setEnabled(bool(activo))

    def _seleccionar_carpeta_salida(self):
        base = self.txt_carpeta_salida.text().strip() or self.directorio_trabajo or ""
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta de salida de resultados", base)
        if carpeta:
            self.txt_carpeta_salida.setText(carpeta)
            try:
                guardar_config_local_pc({"informe_estructural_salida": carpeta})
            except Exception:
                pass

    def _seleccionar_niveles_embalse(self):
        base = self.directorio_trabajo or ""
        archivo, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar niveles de embalse", base, "Datos (*.csv *.xlsx *.xls)"
        )
        if archivo:
            self.txt_niveles_embalse.setText(archivo)
            try:
                guardar_config_local_pc({"informe_estructural_embalse": archivo})
            except Exception:
                pass

    def _actualizar_ref_horaria_embalse(self, idx: int):
        if idx == 0:
            self.spn_offset_embalse_h.setValue(-5.0)
            self.spn_offset_embalse_h.setEnabled(False)
        elif idx == 1:
            self.spn_offset_embalse_h.setValue(0.0)
            self.spn_offset_embalse_h.setEnabled(False)
        else:
            self.spn_offset_embalse_h.setEnabled(True)

    def _establecer_controles_activos(self, activo: bool):
        for w in (
            self.grp_periodo_rutas,
            self.grp_estaciones,
            self.grp_parametros,
            self.btn_ejecutar_analisis,
            self.btn_regenerar_post,
            self.btn_recorte_arias,
            self.btn_cargar_corrida_previa,
        ):
            w.setEnabled(activo)

    def _iniciar_ejecucion(self):
        if not self.directorio_trabajo or not os.path.isdir(self.directorio_trabajo):
            QMessageBox.warning(self, "Base de datos activa", "No hay un directorio de base de datos activo en la sesión.")
            return

        q_ini = self.dt_fecha_inicio.date()
        q_fin = self.dt_fecha_fin.date()
        f_ini = date(q_ini.year(), q_ini.month(), q_ini.day())
        f_fin = date(q_fin.year(), q_fin.month(), q_fin.day())
        if f_fin < f_ini:
            QMessageBox.warning(self, "Rango de fechas", "La fecha final debe ser igual o posterior a la fecha inicial.")
            return

        nombre_estructura = self.cmb_estructura.currentText().strip()
        slug_est = re.sub(r"[^\w\-]+", "_", nombre_estructura or "Estructura").strip("_") or "Estructura"
        # Ruta convencional de reportes de la RSA: <directorio_trabajo>/reportes/analisis_estructural/<Estructura>_<periodo>/
        carpeta_reporte_std = os.path.join(
            self.directorio_trabajo,
            "reportes",
            "analisis_estructural",
            f"{slug_est}_{f_ini.strftime('%Y%m%d')}_{f_fin.strftime('%Y%m%d')}",
        )

        exportar_paq = bool(self.chk_exportar_paquete.isChecked())
        dir_externo = self.txt_carpeta_salida.text().strip() if exportar_paq else ""
        if exportar_paq and not dir_externo:
            QMessageBox.warning(
                self,
                "Directorio externo",
                "Seleccione un directorio externo para extraer los .mseed y la copia del reporte, o desmarque la casilla.",
            )
            return

        cfg_est = self._leer_config_desde_tabla()
        activas = [e for e in cfg_est if e.get("activa") and e.get("estacion")]
        if len(activas) < 2:
            QMessageBox.warning(self, "Estaciones", "Active al menos 1 estación BASE y 1 estación RESPUESTA dentro de un grupo.")
            return

        try:
            guardar_config_local_pc({
                "informe_estructural_salida": dir_externo or self.txt_carpeta_salida.text().strip(),
                "informe_estructural_embalse": self.txt_niveles_embalse.text().strip(),
                "informe_estructural_estructura": nombre_estructura,
            })
        except Exception:
            pass
        parametros = {
            "nombre_estructura": nombre_estructura,
            "directorio_bd": self.directorio_trabajo,
            "fecha_inicio": f_ini,
            "fecha_fin": f_fin,
            "dir_salida": carpeta_reporte_std,
            "exportar_mseed": exportar_paq,
            "dir_paquete_externo": dir_externo,
            "config_estaciones": cfg_est,
            "ruta_niveles_embalse": self.txt_niveles_embalse.text().strip(),
            "offset_embalse_utc_horas": float(self.spn_offset_embalse_h.value()),
            "modo_ejes": self._modo_ejes_actual(),
            "azimut_radial_deg": 0.0,
            "freqmin": float(self.spn_freq_min.value()),
            "freqmax": float(self.spn_freq_max.value()),
            "snr_min": float(self.spn_snr_min.value()),
            "coherencia_min": float(self.spn_coherencia_min.value()),
            "top_n_sap2000": int(self.spn_top_n.value()),
            "solo_aportantes": bool(self.chk_solo_aportantes.isChecked()),
            "incluir_frec_monoestacion": bool(self.chk_frec_monoestacion.isChecked()),
        }

        self._establecer_controles_activos(False)
        self.barra_progreso.setValue(0)
        self.lbl_estado_proceso.setText("Iniciando escaneo de base de datos...")
        self.txt_bitacora.clear()
        txt_paq = f"Paquete externo (.mseed + PDF): {dir_externo}\n" if dir_externo else "Paquete externo: (No solicitado — solo reporte en BD/reportes/)\n"
        self.txt_bitacora.appendPlainText(
            f"=== Análisis Dinámico Estructural Multi-Estación ===\n"
            f"Estructura: {nombre_estructura or '(Sin nombre)'}\n"
            f"BD activa:  {self.directorio_trabajo}\n"
            f"Período:    {f_ini.isoformat()} a {f_fin.isoformat()}\n"
            f"Reportes:   {carpeta_reporte_std}\n"
            f"{txt_paq}"
        )

        self.hilo_actual = HiloAnalisisEstructural(parametros, self)
        self.hilo_actual.progreso.connect(self._al_progreso)
        self.hilo_actual.finalizado.connect(self._al_finalizar)
        self.hilo_actual.error.connect(self._al_error)
        self.hilo_actual.start()

    def _al_progreso(self, pct: int, mensaje: str):
        self.barra_progreso.setValue(pct)
        self.lbl_estado_proceso.setText(mensaje)
        self.txt_bitacora.appendPlainText(f"[{pct:3d}%] {mensaje}")

    def _cargar_imagen_en_label(self, label, ruta_img: str):
        if ruta_img and os.path.exists(ruta_img):
            pix = QPixmap(ruta_img)
            if not pix.isNull():
                self._pixmaps_figuras[label] = pix
                self._ajustar_pixmap_label(label)
                return
        self._pixmaps_figuras.pop(label, None)
        label.setPixmap(QPixmap())
        label.setText("Sin gráfica disponible para esta corrida.")

    def _ajustar_pixmap_label(self, label):
        pix = self._pixmaps_figuras.get(label)
        if pix is None or pix.isNull():
            return
        w_disp = max(label.width() - 12, self.tabs_resultados.width() - 36, 480)
        h_disp = max(label.height() - 12, self.tabs_resultados.height() - 56, 360)
        label.setPixmap(pix.scaled(w_disp, h_disp, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for lbl in list(self._pixmaps_figuras.keys()):
            self._ajustar_pixmap_label(lbl)

    def _al_finalizar(self, resultado: dict):
        self._establecer_controles_activos(True)
        self.barra_progreso.setValue(100)
        self._ultima_salida = resultado.get("dir_salida", "")
        self._ultima_ruta_pdf = resultado.get("ruta_pdf", "")
        self.btn_abrir_salida.setEnabled(bool(self._ultima_salida and os.path.isdir(self._ultima_salida)))
        self.btn_abrir_pdf.setEnabled(bool(self._ultima_ruta_pdf and os.path.isfile(self._ultima_ruta_pdf)))
        self.lbl_estado_proceso.setText("Análisis completado correctamente.")

        ruta_md = resultado.get("ruta_md", "")
        if ruta_md and os.path.exists(ruta_md):
            try:
                self.txt_bitacora.appendPlainText("\n" + Path(ruta_md).read_text(encoding="utf-8"))
            except Exception:
                pass
        if self._ultima_ruta_pdf and os.path.isfile(self._ultima_ruta_pdf):
            self.txt_bitacora.appendPlainText(f"\n[PDF] Informe generado: {self._ultima_ruta_pdf}")

        if self._ultima_salida:
            self._cargar_imagen_en_label(self.lbl_fig01, os.path.join(self._ultima_salida, "fig01_comparativa_H_f_grupos.png"))
            self._cargar_imagen_en_label(self.lbl_fig02, os.path.join(self._ultima_salida, "fig02_amplificacion_global.png"))
            self._cargar_imagen_en_label(self.lbl_fig03, os.path.join(self._ultima_salida, "fig03_evolucion_f1_embalse.png"))
            self._cargar_eventos_considerados(self._ultima_salida, resultado.get("resumen", {}))

    def _al_error(self, mensaje_err: str):
        self._establecer_controles_activos(True)
        self.lbl_estado_proceso.setText(f"Error: {mensaje_err}")
        self.txt_bitacora.appendPlainText(f"\n[ERROR] {mensaje_err}")
        QMessageBox.critical(self, "Error en Análisis Estructural", mensaje_err)

    def _abrir_carpeta_salida(self):
        if self._ultima_salida and os.path.isdir(self._ultima_salida):
            try:
                os.startfile(self._ultima_salida)
            except Exception:
                pass

    def _abrir_informe_pdf(self):
        if self._ultima_ruta_pdf and os.path.isfile(self._ultima_ruta_pdf):
            try:
                os.startfile(self._ultima_ruta_pdf)
            except Exception as exc:
                QMessageBox.warning(self, "Abrir PDF", f"No se pudo abrir el informe PDF:\n{exc}")

    # --- Navegación y visualización interactiva de eventos considerados ---
    def _dibujar_visor_evento_vacio(self, mensaje: str):
        self.fig_evento.clf()
        ax = self.fig_evento.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, mensaje, ha="center", va="center", fontsize=9.5, color="#475569")
        self.canvas_evento.draw_idle()

    def _cargar_eventos_considerados(self, dir_salida: str, resumen: dict):
        self._eventos_considerados = []
        ruta_unif = os.path.join(dir_salida, "05_eventos_considerados_localizaciones.csv")
        if os.path.isfile(ruta_unif):
            try:
                df_u = pd.read_csv(ruta_unif, sep=";")
                for _, row in df_u.iterrows():
                    ev_id = str(row.get("evento_id", "")).strip()
                    g_nom = str(row.get("grupo", "")).strip()
                    if not ev_id:
                        continue
                    carpeta_g = os.path.join(dir_salida, re.sub(r"[^\w\-]+", "_", g_nom))

                    def _fnum(col_n):
                        v = pd.to_numeric(row.get(col_n, np.nan), errors="coerce")
                        return float(v) if pd.notna(v) else np.nan

                    aprob_v = bool(row.get("aprobado", False))
                    incl_raw = row.get("incluir", aprob_v)
                    incl_v = bool(incl_raw) if pd.notna(incl_raw) else aprob_v
                    emb_v = _fnum("nivel_embalse_m")
                    if not np.isfinite(emb_v):
                        emb_v = _fnum("cota_embalse_msnm")
                    depi_v = _fnum("distancia_epicentral_km")
                    if not np.isfinite(depi_v):
                        depi_v = _fnum("distancia_km")
                    pga_c = _fnum("pga_cima")
                    if not np.isfinite(pga_c):
                        pga_c = _fnum("pga_resp_radial")
                    amp_r = _fnum("amp_rms")
                    if not np.isfinite(amp_r):
                        amp_r = _fnum("amp_rms_rad")

                    self._eventos_considerados.append({
                        "incluir": incl_v,
                        "grupo": g_nom,
                        "carpeta_grupo": carpeta_g,
                        "evento_id": ev_id,
                        "fecha_utc": str(row.get("fecha_utc", "")),
                        "est_base": str(row.get("est_base", "")),
                        "est_respuesta": str(row.get("est_respuesta", "")),
                        "ruta_mseed_base": str(row.get("ruta_mseed_base", "") or "") if pd.notna(row.get("ruta_mseed_base")) else "",
                        "ruta_mseed_resp": str(row.get("ruta_mseed_resp", "") or "") if pd.notna(row.get("ruta_mseed_resp")) else "",
                        "snr_min": _fnum("snr_min"),
                        "coherencia_media": _fnum("coherencia_media"),
                        "magnitud": _fnum("magnitud"),
                        "profundidad_km": _fnum("profundidad_km"),
                        "latitud": _fnum("latitud"),
                        "longitud": _fnum("longitud"),
                        "distancia_epicentral_km": depi_v,
                        "distancia_hipocentral_km": _fnum("distancia_hipocentral_km"),
                        "back_azimuth_deg": _fnum("back_azimuth_deg"),
                        "angulo_incidencia_radial_deg": _fnum("angulo_incidencia_radial_deg"),
                        "nivel_embalse_m": emb_v,
                        "cota_embalse_msnm": emb_v,
                        "pga_base": _fnum("pga_base"),
                        "pga_cima": pga_c,
                        "amp_pga_rad": _fnum("amp_pga_rad"),
                        "amp_rms": amp_r,
                        "amp_rms_rad": amp_r,
                        "f1_radial_hz": _fnum("f1_radial_hz"),
                        "t_inicio_s": _fnum("t_inicio_s"),
                        "t_fin_s": _fnum("t_fin_s"),
                        "lugar": str(row.get("lugar", "") or "") if pd.notna(row.get("lugar")) else "",
                        "aprobado": aprob_v,
                    })
            except Exception:
                self._eventos_considerados = []

        if not self._eventos_considerados:
            grupos = (resumen or {}).get("grupos", {})
            for g_nom in grupos.keys():
                carpeta_g = os.path.join(dir_salida, re.sub(r"[^\w\-]+", "_", g_nom))
                ruta_cal = os.path.join(carpeta_g, "01_catalogo_calidad.csv")
                if not os.path.isfile(ruta_cal):
                    continue
                try:
                    df_c = pd.read_csv(ruta_cal, sep=";")
                except Exception:
                    continue
                for _, row in df_c.iterrows():
                    ev_id = str(row.get("evento_id", "")).strip()
                    if not ev_id:
                        continue
                    snr_vals = []
                    for col in df_c.columns:
                        if col.startswith("snr_"):
                            val = pd.to_numeric(row.get(col), errors="coerce")
                            if pd.notna(val):
                                snr_vals.append(float(val))
                    snr_min_ev = min(snr_vals) if snr_vals else np.nan
                    coh_val = pd.to_numeric(row.get("coherencia_media", np.nan), errors="coerce")
                    aprob = bool(row.get("aprobado", False))
                    self._eventos_considerados.append({
                        "incluir": aprob,
                        "grupo": g_nom,
                        "carpeta_grupo": carpeta_g,
                        "evento_id": ev_id,
                        "fecha_utc": str(row.get("fecha_utc", "")),
                        "est_base": str(row.get("est_base", "")),
                        "est_respuesta": str(row.get("est_respuesta", "")),
                        "ruta_mseed_base": str(row.get("ruta_mseed_base", "") or "") if pd.notna(row.get("ruta_mseed_base")) else "",
                        "ruta_mseed_resp": str(row.get("ruta_mseed_resp", "") or "") if pd.notna(row.get("ruta_mseed_resp")) else "",
                        "snr_min": snr_min_ev,
                        "coherencia_media": float(coh_val) if pd.notna(coh_val) else np.nan,
                        "magnitud": np.nan,
                        "profundidad_km": np.nan,
                        "latitud": np.nan,
                        "longitud": np.nan,
                        "distancia_epicentral_km": np.nan,
                        "distancia_hipocentral_km": np.nan,
                        "back_azimuth_deg": np.nan,
                        "angulo_incidencia_radial_deg": np.nan,
                        "nivel_embalse_m": np.nan,
                        "cota_embalse_msnm": np.nan,
                        "pga_base": np.nan,
                        "pga_cima": np.nan,
                        "amp_pga_rad": np.nan,
                        "amp_rms": np.nan,
                        "amp_rms_rad": np.nan,
                        "f1_radial_hz": np.nan,
                        "t_inicio_s": np.nan,
                        "t_fin_s": np.nan,
                        "lugar": "",
                        "aprobado": aprob,
                    })
        self._eventos_considerados.sort(key=lambda d: (d["fecha_utc"], d["grupo"], d["est_respuesta"]))
        self._refrescar_tabla_eventos()

    def _refrescar_tabla_eventos(self):
        solo_ok = self.chk_ev_solo_aprobados.isChecked()
        self._eventos_filtrados = [
            e for e in self._eventos_considerados if (not solo_ok or e["aprobado"])
        ]

        def _fmt(v, fmt_s):
            return fmt_s.format(v) if (v is not None and np.isfinite(v)) else "—"

        self.tbl_eventos_considerados.blockSignals(True)
        try:
            self.tbl_eventos_considerados.setRowCount(0)
            for ev in self._eventos_filtrados:
                f = self.tbl_eventos_considerados.rowCount()
                self.tbl_eventos_considerados.insertRow(f)
                chk = QTableWidgetItem()
                chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                chk.setCheckState(Qt.Checked if ev.get("incluir", True) else Qt.Unchecked)
                self.tbl_eventos_considerados.setItem(f, 0, chk)

                vals = [
                    ev["grupo"],
                    ev["evento_id"],
                    ev["fecha_utc"],
                    f"{ev['est_respuesta']}/{ev['est_base']}",
                    _fmt(ev.get("magnitud", np.nan), "{:.1f}"),
                    _fmt(ev.get("profundidad_km", np.nan), "{:.1f}"),
                    _fmt(ev.get("latitud", np.nan), "{:.3f}"),
                    _fmt(ev.get("longitud", np.nan), "{:.3f}"),
                    _fmt(ev.get("distancia_epicentral_km", np.nan), "{:.1f}"),
                    _fmt(ev.get("distancia_hipocentral_km", np.nan), "{:.1f}"),
                    _fmt(ev.get("back_azimuth_deg", np.nan), "{:.1f}"),
                    _fmt(ev.get("angulo_incidencia_radial_deg", np.nan), "{:+.1f}"),
                    _fmt(ev.get("nivel_embalse_m", np.nan), "{:.2f}"),
                    _fmt(ev.get("pga_base", np.nan), "{:.4f}"),
                    _fmt(ev.get("pga_cima", np.nan), "{:.4f}"),
                    _fmt(ev.get("amp_rms", np.nan), "{:.2f}"),
                    _fmt(ev.get("coherencia_media", np.nan), "{:.2f}"),
                    _fmt(ev.get("t_inicio_s", np.nan), "{:.1f}"),
                    _fmt(ev.get("t_fin_s", np.nan), "{:.1f}"),
                    str(ev.get("lugar", "") or "—"),
                ]
                for c_i, txt in enumerate(vals, start=1):
                    self.tbl_eventos_considerados.setItem(f, c_i, QTableWidgetItem(txt))
        finally:
            self.tbl_eventos_considerados.blockSignals(False)

        n_ev = len(self._eventos_filtrados)
        self.btn_ev_anterior.setEnabled(n_ev > 1)
        self.btn_ev_siguiente.setEnabled(n_ev > 1)
        self.btn_recorte_arias.setEnabled(n_ev > 0)
        self.btn_ev_aplicar_ventana.setEnabled(n_ev > 0)
        self.btn_ev_limpiar_ventana.setEnabled(n_ev > 0)
        self.btn_regenerar_post.setEnabled(len(self._eventos_considerados) > 0)
        if n_ev > 0:
            self.tbl_eventos_considerados.selectRow(0)
            self._mostrar_evento_en_visor(0)
        else:
            self.lbl_ev_contador.setText("Evento 0 / 0")
            self._dibujar_visor_evento_vacio("No hay eventos que cumplan el filtro actual.")

    def _al_cambiar_check_evento(self, item: QTableWidgetItem):
        if item is None or item.column() != 0:
            return
        fila = item.row()
        if 0 <= fila < len(self._eventos_filtrados):
            self._eventos_filtrados[fila]["incluir"] = (item.checkState() == Qt.Checked)

    def _cargar_corrida_previa(self):
        base = self._ultima_salida or os.path.join(self.directorio_trabajo or "", "reportes", "analisis_estructural")
        if not os.path.isdir(base):
            base = self.directorio_trabajo or ""
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta de corrida previa", base)
        if not carpeta:
            return
        ruta_ev = os.path.join(carpeta, "05_eventos_considerados_localizaciones.csv")
        if not os.path.isfile(ruta_ev):
            QMessageBox.warning(self, "Corrida previa", f"No se encontró 05_eventos_considerados_localizaciones.csv en:\n{carpeta}")
            return
        self._ultima_salida = carpeta
        ruta_pdf = os.path.join(carpeta, "INFORME_ANALISIS_ESTRUCTURAL.pdf")
        self._ultima_ruta_pdf = ruta_pdf if os.path.isfile(ruta_pdf) else ""
        self.btn_abrir_salida.setEnabled(True)
        self.btn_abrir_pdf.setEnabled(bool(self._ultima_ruta_pdf))

        # Restaurar metadatos (estaciones, cotas, ángulos, modo_ejes, banda) si existe configuracion_analisis_estructural.json
        ruta_cfg = os.path.join(carpeta, "configuracion_analisis_estructural.json")
        if os.path.isfile(ruta_cfg):
            try:
                with open(ruta_cfg, "r", encoding="utf-8") as fh:
                    cfg_prev = json.load(fh)
                if cfg_prev.get("nombre_estructura"):
                    self.cmb_estructura.setEditText(str(cfg_prev["nombre_estructura"]))
                if cfg_prev.get("modo_ejes"):
                    self.cmb_modo_ejes.setCurrentIndex(1 if cfg_prev["modo_ejes"] == "globales" else 0)
                if cfg_prev.get("freqmin_hz"):
                    self.spn_freq_min.setValue(float(cfg_prev["freqmin_hz"]))
                if cfg_prev.get("freqmax_hz"):
                    self.spn_freq_max.setValue(float(cfg_prev["freqmax_hz"]))
                if isinstance(cfg_prev.get("estaciones"), list) and cfg_prev["estaciones"]:
                    self._cargar_lista_en_tabla(cfg_prev["estaciones"])
            except Exception:
                pass

        self._cargar_eventos_considerados(carpeta, {})
        self.tabs_resultados.setCurrentWidget(self.tab_eventos)
        self.lbl_estado_proceso.setText(f"Corrida previa cargada ({len(self._eventos_considerados)} registros) — lista para refinar.")

    def _aplicar_recorte_arias_todos(self):
        if not self._eventos_filtrados:
            return
        margen_a = float(self.spn_arias_antes.value())
        margen_d = float(self.spn_arias_despues.value())
        fmin_v = float(self.spn_freq_min.value())
        fmax_v = float(self.spn_freq_max.value())
        cfg_actual = {e["estacion"]: float(e.get("angulo_a_global_deg", 0.0) or 0.0) for e in self._leer_config_desde_tabla()}
        es_glob = self._modo_ejes_actual() == "globales"

        n_calc = 0
        self.tbl_eventos_considerados.blockSignals(True)
        try:
            for idx_f, ev in enumerate(self._eventos_filtrados):
                if not ev.get("incluir", True):
                    continue
                ang_b = cfg_actual.get(ev["est_base"], 0.0) if es_glob else 0.0
                ang_r = cfg_actual.get(ev["est_respuesta"], 0.0) if es_glob else 0.0
                tr_d = _cargar_trazas_par_evento(ev, fmin_v, fmax_v, ang_base_deg=ang_b, ang_resp_deg=ang_r)
                if "Radial" not in tr_d:
                    continue
                tb, xb, tr_t, xr = tr_d["Radial"]
                fs_est = 1.0 / max(float(tr_t[1] - tr_t[0]), 1e-4) if len(tr_t) > 1 else 200.0
                ti, tf = calcular_ventana_arias(xr, fs_est, 0.05, 0.95, margen_a, margen_d)
                ev["t_inicio_s"] = ti
                ev["t_fin_s"] = tf
                self.tbl_eventos_considerados.setItem(idx_f, 18, QTableWidgetItem(f"{ti:.1f}"))
                self.tbl_eventos_considerados.setItem(idx_f, 19, QTableWidgetItem(f"{tf:.1f}"))
                n_calc += 1
        finally:
            self.tbl_eventos_considerados.blockSignals(False)

        fila_act = self.tbl_eventos_considerados.currentRow()
        if 0 <= fila_act < len(self._eventos_filtrados):
            self._mostrar_evento_en_visor(fila_act)
        self.lbl_estado_proceso.setText(f"Recorte automático Arias (5%–95%, -{margen_a:.1f}s / +{margen_d:.1f}s) aplicado a {n_calc} eventos.")

    def _aplicar_ventana_manual_evento(self):
        fila = self.tbl_eventos_considerados.currentRow()
        if not (0 <= fila < len(self._eventos_filtrados)):
            return
        ti = float(self.spn_ev_t_ini.value())
        tf = float(self.spn_ev_t_fin.value())
        if tf <= ti + 1.0:
            QMessageBox.warning(self, "Ventana inválida", "El tiempo final t_fin debe ser al menos 1 s mayor que t_ini.")
            return
        ev = self._eventos_filtrados[fila]
        ev["t_inicio_s"] = round(ti, 2)
        ev["t_fin_s"] = round(tf, 2)
        self.tbl_eventos_considerados.blockSignals(True)
        self.tbl_eventos_considerados.setItem(fila, 18, QTableWidgetItem(f"{ti:.1f}"))
        self.tbl_eventos_considerados.setItem(fila, 19, QTableWidgetItem(f"{tf:.1f}"))
        self.tbl_eventos_considerados.blockSignals(False)
        self._mostrar_evento_en_visor(fila)

    def _limpiar_ventana_evento(self):
        fila = self.tbl_eventos_considerados.currentRow()
        if not (0 <= fila < len(self._eventos_filtrados)):
            return
        ev = self._eventos_filtrados[fila]
        ev["t_inicio_s"] = np.nan
        ev["t_fin_s"] = np.nan
        self.tbl_eventos_considerados.blockSignals(True)
        self.tbl_eventos_considerados.setItem(fila, 18, QTableWidgetItem("—"))
        self.tbl_eventos_considerados.setItem(fila, 19, QTableWidgetItem("—"))
        self.tbl_eventos_considerados.blockSignals(False)
        self._mostrar_evento_en_visor(fila)

    def _iniciar_regeneracion_post_reporte(self):
        if not self._eventos_considerados:
            QMessageBox.warning(self, "Sin eventos", "No hay eventos cargados para regenerar.")
            return
        incluidos = [e for e in self._eventos_considerados if e.get("incluir", False)]
        if not incluidos:
            QMessageBox.warning(self, "Selección vacía", "Marque al menos un evento en la columna 'Incluir'.")
            return
        if not self._ultima_salida:
            QMessageBox.warning(self, "Carpeta salida", "No hay carpeta de salida activa.")
            return

        q_ini = self.dt_fecha_inicio.date()
        q_fin = self.dt_fecha_fin.date()
        f_ini = date(q_ini.year(), q_ini.month(), q_ini.day())
        f_fin = date(q_fin.year(), q_fin.month(), q_fin.day())
        cfg_est = self._leer_config_desde_tabla()
        exportar_paq = bool(self.chk_exportar_paquete.isChecked())
        dir_externo = self.txt_carpeta_salida.text().strip() if exportar_paq else ""

        parametros = {
            "nombre_estructura": self.cmb_estructura.currentText().strip(),
            "directorio_bd": self.directorio_trabajo,
            "fecha_inicio": f_ini,
            "fecha_fin": f_fin,
            "dir_salida": self._ultima_salida,
            "config_estaciones": cfg_est,
            "eventos_seleccionados": incluidos,
            "modo_ejes": self._modo_ejes_actual(),
            "freqmin": float(self.spn_freq_min.value()),
            "freqmax": float(self.spn_freq_max.value()),
            "snr_min": float(self.spn_snr_min.value()),
            "coherencia_min": float(self.spn_coherencia_min.value()),
            "ruta_niveles_embalse": self.txt_niveles_embalse.text().strip(),
            "offset_embalse_utc_horas": float(self.spn_offset_embalse_h.value()),
            "top_n_sap2000": int(self.spn_top_n.value()),
            "exportar_mseed": exportar_paq,
            "dir_paquete_externo": dir_externo,
        }

        self._establecer_controles_activos(False)
        self.barra_progreso.setValue(0)
        self.lbl_estado_proceso.setText(f"Regenerando sobre {len(incluidos)} eventos seleccionados (sin re-escanear DIA/)...")
        self.txt_bitacora.appendPlainText(
            f"\n=== Refinamiento Post-Reporte ({len(incluidos)} eventos incluidos) ===\n"
            f"Modo ejes: {parametros['modo_ejes']} | Filtro: {parametros['freqmin']}–{parametros['freqmax']} Hz\n"
        )

        self.hilo_actual = HiloRefinamientoEstructural(parametros, self)
        self.hilo_actual.progreso.connect(self._al_progreso)
        self.hilo_actual.finalizado.connect(self._al_finalizar)
        self.hilo_actual.error.connect(self._al_error)
        self.hilo_actual.start()

    def _al_seleccionar_fila_evento(self, fila_actual: int, _col_actual: int, _fila_ant: int, _col_ant: int):
        if 0 <= fila_actual < len(self._eventos_filtrados):
            self._mostrar_evento_en_visor(fila_actual)

    def _evento_anterior(self):
        n_ev = len(self._eventos_filtrados)
        if n_ev == 0:
            return
        fila = self.tbl_eventos_considerados.currentRow()
        nueva = (fila - 1) % n_ev if fila >= 0 else 0
        self.tbl_eventos_considerados.selectRow(nueva)
        self._mostrar_evento_en_visor(nueva)

    def _evento_siguiente(self):
        n_ev = len(self._eventos_filtrados)
        if n_ev == 0:
            return
        fila = self.tbl_eventos_considerados.currentRow()
        nueva = (fila + 1) % n_ev if fila >= 0 else 0
        self.tbl_eventos_considerados.selectRow(nueva)
        self._mostrar_evento_en_visor(nueva)

    def _mostrar_evento_en_visor(self, idx: int):
        n_ev = len(self._eventos_filtrados)
        if not (0 <= idx < n_ev):
            return
        ev = self._eventos_filtrados[idx]
        self.lbl_ev_contador.setText(f"Evento {idx + 1} / {n_ev}")
        ti_cur = ev.get("t_inicio_s", np.nan)
        tf_cur = ev.get("t_fin_s", np.nan)
        self.spn_ev_t_ini.setValue(float(ti_cur) if np.isfinite(ti_cur) else 0.0)
        self.spn_ev_t_fin.setValue(float(tf_cur) if np.isfinite(tf_cur) else 0.0)

        def _marcar_ventana_en_ejes(axes_list):
            if np.isfinite(ti_cur) and np.isfinite(tf_cur) and tf_cur > ti_cur:
                for ax_m in axes_list:
                    ax_m.axvspan(float(ti_cur), float(tf_cur), color="#10b981", alpha=0.11, zorder=1)
                    ax_m.axvline(float(ti_cur), color="#059669", linestyle="--", lw=1.0, zorder=11)
                    ax_m.axvline(float(tf_cur), color="#059669", linestyle="--", lw=1.0, zorder=11)

        ev_id = ev["evento_id"]
        g_nom = ev["grupo"]
        cod_b = ev["est_base"]
        cod_r = ev["est_respuesta"]
        carpeta_g = ev["carpeta_grupo"]

        # 1) Intentar cargar trazas exactas del par desde sap2000_insumos/<ev_id>/ si existe
        dir_sap_ev = os.path.join(carpeta_g, "sap2000_insumos", ev_id)
        comps_txt = {}
        for comp in ("Radial", "Tangencial", "Vertical"):
            p_b = os.path.join(dir_sap_ev, f"BASE_{cod_b}_{comp}.txt")
            p_r = os.path.join(dir_sap_ev, f"RESP_{cod_r}_{comp}.txt")
            if os.path.isfile(p_b) and os.path.isfile(p_r):
                try:
                    db = np.loadtxt(p_b)
                    dr = np.loadtxt(p_r)
                    comps_txt[comp] = (db[:, 0], db[:, 1], dr[:, 0], dr[:, 1])
                except Exception:
                    pass

        self.fig_evento.clf()
        axes = self.fig_evento.subplots(3, 1, sharex=True)
        estado_txt = "APROBADO" if ev["aprobado"] else "DESCARTADO"
        snr_s = f"{ev['snr_min']:.1f}" if np.isfinite(ev["snr_min"]) else "—"
        coh_s = f"{ev['coherencia_media']:.2f}" if np.isfinite(ev["coherencia_media"]) else "—"
        extras = []
        if np.isfinite(ev.get("magnitud", np.nan)):
            extras.append(f"M={ev['magnitud']:.1f}")
        if np.isfinite(ev.get("profundidad_km", np.nan)):
            extras.append(f"Z={ev['profundidad_km']:.1f} km")
        if np.isfinite(ev.get("cota_embalse_msnm", np.nan)):
            extras.append(f"Emb={ev['cota_embalse_msnm']:.2f} m")
        if np.isfinite(ev.get("amp_pga_rad", np.nan)):
            extras.append(f"AmpPGA={ev['amp_pga_rad']:.2f}")
        if np.isfinite(ev.get("amp_rms_rad", np.nan)):
            extras.append(f"AmpRMS={ev['amp_rms_rad']:.2f}")
        if np.isfinite(ev.get("f1_radial_hz", np.nan)):
            extras.append(f"f1={ev['f1_radial_hz']:.2f} Hz")
        if ev.get("lugar"):
            extras.append(str(ev["lugar"])[:36])
        linea_extra = ("\n" + " | ".join(extras)) if extras else ""
        self.fig_evento.suptitle(
            f"{g_nom} | {ev_id} ({ev['fecha_utc']} UTC) | {cod_r}/{cod_b} | SNR={snr_s} | γ²={coh_s} [{estado_txt}]{linea_extra}",
            fontsize=8.2,
            fontweight="bold",
        )

        if comps_txt:
            for ax, comp in zip(axes, ("Radial", "Tangencial", "Vertical")):
                if comp in comps_txt:
                    tb, xb, tr, xr = comps_txt[comp]
                    ax.plot(tr, xr, lw=0.85, color="#dc2626", alpha=0.72, zorder=3, label=f"RESP ({cod_r})")
                    ax.plot(tb, xb, lw=1.10, color="#0f172a", alpha=0.98, zorder=10, label=f"BASE ({cod_b}) [encima]")
                    ax.legend(loc="upper right", fontsize=7)
                ax.set_ylabel(f"{comp}\n(m/s²)", fontsize=7.5)
                ax.grid(True, alpha=0.25)
            axes[-1].set_xlabel("Tiempo (s)", fontsize=8)
            _marcar_ventana_en_ejes(axes)
            self.fig_evento.tight_layout(rect=[0, 0, 1, 0.90])
            self.canvas_evento.draw_idle()
            return

        # 2) Fallback: leer mseed_combinado/<ev_id>_<grupo>.mseed o .mseed originales de la BD activa
        ruta_ms = os.path.join(carpeta_g, "mseed_combinado", f"{ev_id}_{g_nom}.mseed")
        if os.path.isfile(ruta_ms):
            try:
                st = obspy.read(ruta_ms)
                mapa_ch = [("Radial", "HNR"), ("Tangencial", "HNT"), ("Vertical", "HNZ")]
                for ax, (comp, ch) in zip(axes, mapa_ch):
                    trazas = [t for t in st if str(t.stats.channel).upper() == ch]
                    # Dibujar primero respuestas (debajo) y luego BASE (encima, zorder=10)
                    trazas_ord = sorted(trazas, key=lambda t: 1 if str(t.stats.location) == "00" else 0)
                    for idx_t, tr in enumerate(trazas_ord):
                        t_rel = np.arange(tr.stats.npts) / max(float(tr.stats.sampling_rate), 1.0)
                        loc = str(tr.stats.location or f"{idx_t:02d}")
                        es_base = (loc == "00")
                        etq = f"BASE ({cod_b}) [encima]" if es_base else f"Est. loc={loc}"
                        col = "#0f172a" if es_base else "#dc2626"
                        ax.plot(
                            t_rel, tr.data,
                            lw=1.10 if es_base else 0.85,
                            color=col,
                            alpha=0.98 if es_base else 0.72,
                            zorder=10 if es_base else 3,
                            label=etq,
                        )
                    if trazas:
                        ax.legend(loc="upper right", fontsize=7)
                    ax.set_ylabel(f"{comp}\n(m/s²)", fontsize=7.5)
                    ax.grid(True, alpha=0.25)
                axes[-1].set_xlabel("Tiempo (s)", fontsize=8)
                self.fig_evento.tight_layout(rect=[0, 0, 1, 0.90])
                self.canvas_evento.draw_idle()
                return
            except Exception as exc:
                self._dibujar_visor_evento_vacio(f"No se pudo leer {os.path.basename(ruta_ms)}:\n{exc}")
                return

        # 3) Lectura directa (solo lectura) desde los .mseed originales de la BD activa con el filtro actual
        rb = str(ev.get("ruta_mseed_base", "") or "")
        rr = str(ev.get("ruta_mseed_resp", "") or "")
        if rb and rr and os.path.isfile(rb) and os.path.isfile(rr):
            try:
                from rsa_analisis_estructural import _extraer_componentes_estacion
                inf_b = dict(self.catalogo_estaciones.get(cod_b, {"codigo": cod_b, "factor_a_m_s2": 1.0, "muestreo_hz": 200.0}))
                inf_r = dict(self.catalogo_estaciones.get(cod_r, {"codigo": cod_r, "factor_a_m_s2": 1.0, "muestreo_hz": 200.0}))
                fs_o = float(inf_b.get("muestreo_hz", 200.0) or 200.0)
                fmin_v = float(self.spn_freq_min.value())
                fmax_v = float(self.spn_freq_max.value())
                cfg_actual = {e["estacion"]: float(e.get("angulo_a_global_deg", 0.0) or 0.0) for e in self._leer_config_desde_tabla()}
                es_glob = self._modo_ejes_actual() == "globales"
                ang_b = cfg_actual.get(cod_b, 0.0) if es_glob else 0.0
                ang_r = cfg_actual.get(cod_r, 0.0) if es_glob else 0.0
                cb = _extraer_componentes_estacion(obspy.read(rb), inf_b, freqmin=fmin_v, freqmax=fmax_v, fs_objetivo=fs_o, azimut_radial_deg=ang_b)
                cr = _extraer_componentes_estacion(obspy.read(rr), inf_r, freqmin=fmin_v, freqmax=fmax_v, fs_objetivo=fs_o, azimut_radial_deg=ang_r)
                for ax, comp in zip(axes, ("Radial", "Tangencial", "Vertical")):
                    if comp in cr:
                        tr = np.arange(cr[comp].stats.npts) / max(float(cr[comp].stats.sampling_rate), 1.0)
                        ax.plot(tr, cr[comp].data, lw=0.85, color="#dc2626", alpha=0.72, zorder=3, label=f"RESP ({cod_r})")
                    if comp in cb:
                        tb = np.arange(cb[comp].stats.npts) / max(float(cb[comp].stats.sampling_rate), 1.0)
                        ax.plot(tb, cb[comp].data, lw=1.10, color="#0f172a", alpha=0.98, zorder=10, label=f"BASE ({cod_b}) [encima]")
                    ax.legend(loc="upper right", fontsize=7)
                    ax.set_ylabel(f"{comp}\n(m/s²)", fontsize=7.5)
                    ax.grid(True, alpha=0.25)
                axes[-1].set_xlabel("Tiempo (s)", fontsize=8)
                self.fig_evento.tight_layout(rect=[0, 0, 1, 0.90])
                self.canvas_evento.draw_idle()
                return
            except Exception as exc:
                self._dibujar_visor_evento_vacio(f"No se pudieron leer las señales del evento:\n{exc}")
                return

        self._dibujar_visor_evento_vacio("No se encontraron archivos de formas de onda para este evento.")

    def _regresar_ventana_anterior(self):
        if self.hilo_actual is not None and self.hilo_actual.isRunning():
            QMessageBox.warning(
                self,
                "Proceso en ejecución",
                "Espere a que finalice el análisis estructural en curso antes de regresar.",
            )
            return
        self.limpiar_estado()
        self.cerrado.emit()

    def limpiar_estado(self):
        if self.hilo_actual is not None and self.hilo_actual.isRunning():
            self.hilo_actual.wait(2000)
        self.hilo_actual = None
