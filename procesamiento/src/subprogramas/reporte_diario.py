# -*- coding: utf-8 -*-
"""
Subprograma compacto de generación de Reporte Diario para la Red Sísmica del Austro.

Reemplaza la ventana heredada (`reporte.ui`) —cuyas funciones de visualización,
reclasificación, fichas individuales, otras redes y estado de estaciones ya viven
en `procesamiento_integrado.py`, `otras_redes.py` y `estado_estaciones.py`— por un
panel limpio (`QWidget` desde `src/ui/reporte_diario_compacto.ui`) que muestra el
resumen del día y ejecuta, con barra de progreso, exactamente el flujo de guardado
y emisión del reporte diario PDF (`MODO_DIARIO_REVISION`).
"""

from collections import Counter
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + "/"
    return ""


ruta_librerias = os.path.dirname(__file__)
ruta_proyecto = extraer_hasta_directorio(ruta_librerias, "procesamiento")
ruta_librerias = os.path.abspath(os.path.join(ruta_proyecto, "src", "librerias"))
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto, "datos"))
if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)
if ruta_datos not in sys.path:
    sys.path.insert(0, ruta_datos)

from PyQt5 import uic
from PyQt5.QtCore import QDate, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QApplication, QMessageBox, QWidget

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from metodos_gestion import obtener_directorios, parametros_estaciones
from metodos_gis_rsa import _obtener_capas_base_gis
from metodos_rsa import cargar_dia, sincronizar_otras_redes_dia
from rsa_io import Guardar_dia
from rsa_pdf_catalogo import reporte_resumen_modos
from rsa_utilidades import actualizar_periodos_emitidos_desde_fecha


# =========================
#  MODOS DE REPORTE (1–7)
# =========================
MODO_PERIODO_FRANJAS = 1         # M1 – Período por franjas (00–12, 12–18, 18–24) – Control interno
MODO_DIARIO_REVISION = 2         # M2 – Diario de revisión (día/ad-hoc) con detalle y dummies locales
MODO_OFICIAL_DETALLADO = 3       # M3 – Oficial detallado (solo catálogo) + página/resumen de responsables
MODO_OFICIAL_RESUMEN = 4         # M4 – Oficial resumen (solo catálogo, sin detalle)
MODO_FACULTAD_RESUMEN = 5        # M5 – Institucional resumen (Facultad/redes), sin detalle
MODO_INSTITUCIONAL_DETALLADO = 6 # M6 – Institucional detallado (solo catálogo), sin extras ni responsables
MODO_INSTITUCIONAL_RESUMEN = 7   # M7 – Institucional, sin detalle


class HiloPrepararReporteDiario(QThread):
    """
    Ejecuta en segundo plano las etapas de red y disco previas al PDF:
      1. Sincronización de otras redes (IGEPN / USGS).
      2. Guardado oficial del día (`Guardar_dia`).
      3. Propagación en cascada a periodos emitidos (`actualizar_periodos_emitidos_desde_fecha`).

    La generación final del PDF (`reporte_resumen_modos`) se ejecuta en el hilo
    principal para evitar conflictos de `matplotlib.pyplot` con el backend Qt5Agg.
    """

    progreso = pyqtSignal(int, str)
    preparado = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, directorios, directorio_trabajo, archivo, datos_dia, parent=None):
        super().__init__(parent)
        self.directorios = directorios
        self.directorio_trabajo = directorio_trabajo
        self.archivo = archivo
        self.datos_dia = datos_dia

    def run(self):
        try:
            eventos_reporte = self.datos_dia["eventos_reporte"]
            catalogo = self.datos_dia["catalogo"]
            eventos = self.datos_dia["eventos"]
            root = self.datos_dia["root"]
            responsables = self.datos_dia["responsables"]
            resumen = self.datos_dia["resumen"]

            self.progreso.emit(25, "Sincronizando eventos con otras redes (IGEPN / USGS)...")
            try:
                catalogo, eventos_reporte, _ = sincronizar_otras_redes_dia(
                    self.directorios,
                    catalogo,
                    eventos_reporte,
                    eventos,
                )
            except Exception:
                # La sincronización en línea es opcional; no debe impedir emitir el reporte
                pass

            self.progreso.emit(55, "Guardando archivos oficiales del día (CSV / XML)...")
            Guardar_dia(
                eventos_reporte,
                catalogo,
                eventos,
                root,
                responsables,
                resumen,
                self.directorios,
            )

            self.progreso.emit(75, "Actualizando periodos emitidos en cascada...")
            actualizar_periodos_emitidos_desde_fecha(
                self.directorios.get("archivo_csv", self.archivo),
                self.directorio_trabajo,
            )

            self.preparado.emit({
                "eventos_reporte": eventos_reporte,
                "catalogo": catalogo,
                "eventos": eventos,
                "root": root,
                "responsables": responsables,
                "resumen": resumen,
            })
        except Exception as exc:
            self.error.emit(str(exc))


class Reporte_diario(QWidget):
    """Panel compacto de generación del Reporte Diario integrado en `programa_integrado.py`."""

    cerrado = pyqtSignal()

    def __init__(self, archivo, directorio_trabajo, responsable, periodo, parent=None):
        super().__init__(parent)
        ruta_ui = os.path.abspath(
            os.path.join(ruta_proyecto, "src", "ui", "reporte_diario_compacto.ui")
        )
        uic.loadUi(ruta_ui, self)

        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.periodo = periodo

        self.directorios = {}
        self.datos_dia = None
        self.dia_reporte = ""
        self.fecha_ini = None
        self._hilo = None
        self._cerro_emitido = False

        self.Btn_generar_reporte.clicked.connect(self.Guardar_)
        self.Btn_abrir_pdf.clicked.connect(self.abrir_pdf_)
        self.Btn_salir.clicked.connect(self.Salir_)

        # Mapa GIS diario embebido en el panel derecho
        self.figura_gis = Figure(figsize=(6.8, 5.6), dpi=100)
        self.canvas_gis = FigureCanvas(self.figura_gis)
        self.toolbar_gis = NavigationToolbar(self.canvas_gis, self)
        self.layout_mapa_gis.addWidget(self.toolbar_gis)
        self.layout_mapa_gis.addWidget(self.canvas_gis)
        if hasattr(self, "splitter_principal"):
            self.splitter_principal.setSizes([470, 710])

        self._cargar_resumen_inicial()

    def _cargar_resumen_inicial(self):
        """Carga los datos base del día activo y muestra un resumen limpio antes de emitir el PDF."""
        nombre = Path(str(self.archivo)).stem
        if len(nombre) >= 8 and nombre[:8].isdigit():
            fecha = QDate(int(nombre[0:4]), int(nombre[4:6]), int(nombre[6:8]))
        else:
            fecha = QDate.currentDate()

        self.fecha_ini = fecha
        self.archivo = os.path.join(self.directorio_trabajo, fecha.toString("yyyyMMdd000000"))
        self.directorios = obtener_directorios(self.archivo)
        self.dia_reporte = (
            "      del " + fecha.toString("d") + " de " + fecha.toString("MMMM") + " de " + fecha.toString("yyyy")
        )

        self.lbl_fecha_dia.setText(fecha.toString("dddd, d 'de' MMMM 'de' yyyy") + f"  ({fecha.toString('yyyyMMdd')})")
        self.lbl_directorio.setText(str(self.directorio_trabajo))

        ruta_pdf = self.directorios.get("archivo_reporte_dia", "")
        self.lbl_ruta_pdf.setText(ruta_pdf or "—")
        self.Btn_abrir_pdf.setEnabled(bool(ruta_pdf and os.path.isfile(ruta_pdf)))

        ruta_csv = self.directorios.get("archivo_csv", "")
        if not ruta_csv or not os.path.isfile(ruta_csv):
            self.lbl_responsables.setText("—")
            self.lbl_resumen_eventos.setText(f"No se encontró la matriz diaria: {ruta_csv}")
            self.lbl_estado_proceso.setText("No es posible generar el reporte: falta el archivo CSV del día.")
            self.Btn_generar_reporte.setEnabled(False)
            return

        try:
            (
                eventos_reporte,
                catalogo,
                eventos,
                vector,
                evento_canales,
                root,
                responsables,
                resumen,
            ) = cargar_dia(self.directorios)
        except Exception as exc:
            self.lbl_responsables.setText("—")
            self.lbl_resumen_eventos.setText(f"Error al leer los archivos del día: {exc}")
            self.lbl_estado_proceso.setText("No se pudo cargar el día seleccionado.")
            self.Btn_generar_reporte.setEnabled(False)
            return

        self.datos_dia = {
            "eventos_reporte": eventos_reporte,
            "catalogo": catalogo,
            "eventos": eventos,
            "vector": vector,
            "evento_canales": evento_canales,
            "root": root,
            "responsables": responsables,
            "resumen": resumen,
        }

        self._mostrar_resumen_en_ui()
        self._dibujar_mapa_gis_diario()

    def _dibujar_mapa_gis_diario(self):
        """Renderiza en el panel derecho el mapa GIS con estaciones activas y epicentros del día."""
        self.figura_gis.clear()
        ax = self.figura_gis.add_subplot(111)
        ax.set_facecolor("#F0F6FC")

        try:
            gdf_ecuador, gdf_provincias = _obtener_capas_base_gis()
        except Exception:
            gdf_ecuador, gdf_provincias = None, None

        if gdf_ecuador is not None:
            try:
                gdf_ecuador.plot(ax=ax, color="#F8FAFC", edgecolor="#64748B", linewidth=0.8, zorder=1)
            except Exception:
                pass
        if gdf_provincias is not None:
            try:
                gdf_provincias.boundary.plot(ax=ax, color="#94A3B8", linewidth=0.5, linestyle="--", zorder=2)
            except Exception:
                pass

        # Determinar qué estaciones registraron eventos ese día
        est_activas_idx = set()
        if self.datos_dia:
            for fila_ev in (self.datos_dia.get("eventos") or []):
                if not fila_ev or len(fila_ev) <= 3:
                    continue
                for idx_col in range(3, len(fila_ev)):
                    tok = str(fila_ev[idx_col]).strip()
                    if len(tok) > 5 and tok[5] == "1":
                        est_activas_idx.add(idx_col - 3)

        lons_ref, lats_ref = [], []
        try:
            params = parametros_estaciones()
            cods = params.get("CODIGO", [])
            lats = params.get("LATITUD", [])
            lons = params.get("LONGITUD", [])
            lons_inact, lats_inact = [], []
            lons_act, lats_act, cods_act = [], [], []
            for i in range(min(len(cods), len(lats), len(lons))):
                try:
                    lat_v = float(str(lats[i]).replace(",", "."))
                    lon_v = float(str(lons[i]).replace(",", "."))
                except ValueError:
                    continue
                if abs(lat_v) < 0.001 and abs(lon_v) < 0.001:
                    continue
                if i in est_activas_idx:
                    lons_act.append(lon_v)
                    lats_act.append(lat_v)
                    cods_act.append(str(cods[i]).strip())
                    lons_ref.append(lon_v)
                    lats_ref.append(lat_v)
                else:
                    lons_inact.append(lon_v)
                    lats_inact.append(lat_v)

            if lons_inact:
                ax.scatter(
                    lons_inact, lats_inact,
                    marker="^", s=22, color="#94A3B8", edgecolor="#475569",
                    linewidth=0.4, alpha=0.55, label="Estaciones red", zorder=3,
                )
            if lons_act:
                ax.scatter(
                    lons_act, lats_act,
                    marker="^", s=46, color="#0284C7", edgecolor="#0C4A6E",
                    linewidth=0.7, label=f"Con registro hoy ({len(lons_act)})", zorder=4,
                )
                for lx, ly, cod in zip(lons_act, lats_act, cods_act):
                    ax.annotate(
                        cod, (lx, ly), xytext=(3, 3), textcoords="offset points",
                        fontsize=6.5, color="#0C4A6E", fontweight="bold", zorder=5,
                    )
        except Exception:
            pass

        # Graficar epicentros del catálogo diario agrupados por fuente
        colores_fuente = {
            "RSA": "#DC2626",
            "IGEPN": "#2563EB",
            "USGS": "#D97706",
        }
        epicentros_por_fuente = {}
        n_epicentros = 0
        catalogo = (self.datos_dia.get("catalogo") or []) if self.datos_dia else []
        for fila in catalogo[1:]:
            if not fila or len(fila) < 18:
                continue
            try:
                lat_e = float(str(fila[7]).replace(",", "."))
                lon_e = float(str(fila[8]).replace(",", "."))
            except ValueError:
                continue
            if abs(lat_e) < 0.001 and abs(lon_e) < 0.001:
                continue
            try:
                mag_e = float(str(fila[15]).replace(",", "."))
            except ValueError:
                mag_e = 2.0
            fuente_raw = str(fila[17]).strip().upper() or "OTRA"
            if "RSA" in fuente_raw:
                clave_f = "RSA"
            elif "IGEPN" in fuente_raw:
                clave_f = "IGEPN"
            elif "USGS" in fuente_raw:
                clave_f = "USGS"
            else:
                clave_f = "OTRA"
            hh = str(fila[4]).zfill(2) if len(fila) > 4 else ""
            mm = str(fila[5]).zfill(2) if len(fila) > 5 else ""
            etq = f"{hh}:{mm} M{mag_e:.1f}"
            epicentros_por_fuente.setdefault(clave_f, []).append((lon_e, lat_e, mag_e, etq))
            lons_ref.append(lon_e)
            lats_ref.append(lat_e)
            n_epicentros += 1

        for clave_f, pts in epicentros_por_fuente.items():
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            ss = [max(45.0, min(280.0, (max(1.0, p[2]) ** 2.2) * 14.0)) for p in pts]
            color_f = colores_fuente.get(clave_f, "#7C3AED")
            ax.scatter(
                xs, ys, s=ss, marker="*", color=color_f, edgecolor="#111827",
                linewidth=0.6, alpha=0.92, label=f"Sismos {clave_f} ({len(pts)})", zorder=6,
            )
            for lx, ly, _mg, etq in pts:
                ax.annotate(
                    etq, (lx, ly), xytext=(5, -8), textcoords="offset points",
                    fontsize=7.2, fontweight="bold", color=color_f,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=color_f, alpha=0.82, lw=0.6),
                    zorder=7,
                )

        # Encuadre geográfico adaptable (Austro/Ecuador)
        if lons_ref and lats_ref:
            lon_min = min(lons_ref) - 0.55
            lon_max = max(lons_ref) + 0.55
            lat_min = min(lats_ref) - 0.45
            lat_max = max(lats_ref) + 0.45
            if (lon_max - lon_min) < 2.0:
                mid = 0.5 * (lon_min + lon_max)
                lon_min, lon_max = mid - 1.0, mid + 1.0
            if (lat_max - lat_min) < 1.8:
                mid = 0.5 * (lat_min + lat_max)
                lat_min, lat_max = mid - 0.9, mid + 0.9
            ax.set_xlim(max(-82.0, lon_min), min(-74.5, lon_max))
            ax.set_ylim(max(-5.8, lat_min), min(2.0, lat_max))
        else:
            ax.set_xlim(-81.2, -75.0)
            ax.set_ylim(-5.2, 1.5)

        fecha_tit = self.fecha_ini.toString("yyyy-MM-dd") if self.fecha_ini else ""
        ax.set_title(
            f"Mapa sísmico diario ({fecha_tit}) — {n_epicentros} evento(s) en catálogo",
            fontsize=10, fontweight="bold", color="#0F172A",
        )
        ax.set_xlabel("Longitud (°)", fontsize=8.5)
        ax.set_ylabel("Latitud (°)", fontsize=8.5)
        ax.grid(True, linestyle=":", alpha=0.5, zorder=0)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="lower left", fontsize=7.5, framealpha=0.9)

        self.figura_gis.tight_layout()
        self.canvas_gis.draw()

    def _mostrar_resumen_en_ui(self):
        if not self.datos_dia:
            return
        responsables = self.datos_dia.get("responsables") or []
        turnos = []
        for idx in (1, 2, 3):
            try:
                nombre_r = str(responsables[idx][0]).strip()
                if nombre_r:
                    turnos.append(f"T{idx}: {nombre_r}")
            except Exception:
                continue
        self.lbl_responsables.setText("  |  ".join(turnos) if turnos else "Sin responsables registrados")

        eventos_rep = self.datos_dia.get("eventos_reporte") or []
        filas_ev = [f for f in eventos_rep if f and str(f[0]).strip() != "0"]
        conteo_tipos = Counter(str(f[2]).strip().upper() for f in filas_ev if len(f) > 2 and str(f[2]).strip())
        catalogo = self.datos_dia.get("catalogo") or []
        n_cat = max(0, len(catalogo) - 1) if catalogo else 0

        if filas_ev:
            desglose = ", ".join(f"{tipo}: {cant}" for tipo, cant in conteo_tipos.most_common())
            txt_ev = f"{len(filas_ev)} eventos registrados ({desglose})  |  En catálogo: {n_cat}"
        else:
            txt_ev = f"0 eventos registrados  |  En catálogo: {n_cat}"
        self.lbl_resumen_eventos.setText(txt_ev)

        ruta_pdf = self.directorios.get("archivo_reporte_dia", "")
        if ruta_pdf and os.path.isfile(ruta_pdf):
            self.lbl_estado_proceso.setText("Ya existe un PDF diario previo; pulse 'Generar reporte diario' para actualizarlo.")
            self.Btn_abrir_pdf.setEnabled(True)
        else:
            self.lbl_estado_proceso.setText("Listo para guardar el día y generar el reporte diario en PDF.")
            self.Btn_abrir_pdf.setEnabled(False)

    def _establecer_ocupado(self, ocupado):
        self.Btn_generar_reporte.setEnabled(not ocupado)
        self.Btn_salir.setEnabled(not ocupado)
        if ocupado:
            self.Btn_abrir_pdf.setEnabled(False)

    def Guardar_(self):
        """Ejecuta el flujo completo de guardado y emisión del reporte diario con barra de progreso."""
        if not self.datos_dia:
            QMessageBox.warning(self, "Advertencia", "No hay datos cargados para el día seleccionado.")
            return
        if self._hilo is not None and self._hilo.isRunning():
            return

        self._establecer_ocupado(True)
        self.barra_progreso.setValue(10)
        self.lbl_estado_proceso.setText("Iniciando guardado y sincronización del día...")

        self._hilo = HiloPrepararReporteDiario(
            self.directorios,
            self.directorio_trabajo,
            self.archivo,
            self.datos_dia,
            parent=self,
        )
        self._hilo.progreso.connect(self._actualizar_progreso)
        self._hilo.preparado.connect(self._al_preparar_datos)
        self._hilo.error.connect(self._al_error_proceso)
        self._hilo.start()

    def _actualizar_progreso(self, valor, mensaje):
        self.barra_progreso.setValue(int(valor))
        self.lbl_estado_proceso.setText(str(mensaje))

    def _al_preparar_datos(self, datos_actualizados):
        """Genera el PDF diario en el hilo principal (seguro para Matplotlib/Qt5Agg)."""
        self.datos_dia.update(datos_actualizados)
        self._mostrar_resumen_en_ui()
        self._dibujar_mapa_gis_diario()
        self.barra_progreso.setValue(85)
        self.lbl_estado_proceso.setText("Generando archivo PDF del reporte diario...")
        QApplication.processEvents()

        try:
            tree = ET.ElementTree(self.datos_dia["root"])
            reporte_resumen_modos(
                self.directorios["archivo_reporte_dia"],
                self.dia_reporte,
                self.fecha_ini,
                self.fecha_ini,
                self.datos_dia["catalogo"],
                self.datos_dia["resumen"],
                1,                      # mapa_
                0,                      # tipo_mapa
                MODO_DIARIO_REVISION,   # modo_reporte
                [],                     # estaciones_eventos
                self.directorio_trabajo,
                tree,
                self.datos_dia["responsables"],
                self.datos_dia["eventos_reporte"],
                False,                  # bandera_firma
                True,                   # bandera_relleno
            )
        except Exception as exc:
            self._al_error_proceso(f"Error al generar el PDF del reporte diario: {exc}")
            return

        self.barra_progreso.setValue(100)
        ruta_pdf = self.directorios.get("archivo_reporte_dia", "")
        self.lbl_estado_proceso.setText("¡Reporte diario guardado y generado correctamente!")
        self._establecer_ocupado(False)
        self.Btn_abrir_pdf.setEnabled(bool(ruta_pdf and os.path.isfile(ruta_pdf)))
        QMessageBox.information(
            self,
            "Reporte diario generado",
            f"¡Archivos guardados y reporte diario emitido!\n\nPDF: {ruta_pdf}",
        )

    def _al_error_proceso(self, mensaje):
        self._establecer_ocupado(False)
        self.barra_progreso.setValue(0)
        self.lbl_estado_proceso.setText(f"Error: {mensaje}")
        QMessageBox.critical(self, "Error en reporte diario", mensaje)

    def abrir_pdf_(self):
        ruta_pdf = self.directorios.get("archivo_reporte_dia", "")
        if ruta_pdf and os.path.isfile(ruta_pdf):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(ruta_pdf)))
        else:
            QMessageBox.warning(self, "Archivo no encontrado", f"No se encontró el PDF:\n{ruta_pdf}")

    def Salir_(self):
        if self._hilo is not None and self._hilo.isRunning():
            return
        if not self._cerro_emitido:
            self._cerro_emitido = True
            self.cerrado.emit()
        self.close()

    def closeEvent(self, event):
        if self._hilo is not None and self._hilo.isRunning():
            self._hilo.wait(5000)
        if not self._cerro_emitido:
            self._cerro_emitido = True
            self.cerrado.emit()
        super().closeEvent(event)
