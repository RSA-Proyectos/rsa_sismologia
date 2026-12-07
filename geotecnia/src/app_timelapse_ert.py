"""
================================================================================
Aplicación: app_timelapse_ert.py
Propósito:  Módulo independiente de análisis Time-Lapse ERT + Niveles del
            Embalse. Soporta tanto series de archivos .dat (inversión
            restringida a línea base T0 en R2/R3t) como series de archivos .xyz
            ya invertidos (comparación temporal instantánea).
UI Base:    geotecnia/src/ui/app_timelapse_ert.ui (editable en Qt Designer)
================================================================================
"""

from pathlib import Path
import re
import sys
from typing import List, Optional

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.colors import LogNorm
from matplotlib.figure import Figure
from matplotlib.ticker import FixedFormatter, FixedLocator
from PyQt5 import uic
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QTableWidgetItem,
    QVBoxLayout,
)
from scipy.spatial import cKDTree

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_UI_TL = RUTA_SRC / "ui" / "app_timelapse_ert.ui"
RUTA_DATOS_RES = RUTA_GEOTECNIA / "datos" / "resistividad"

if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from exportador_xyz_res import exportar_xyz_timelapse
from inversor_ert import (
    EpocaTimeLapse,
    ParametrosInversionERT,
    ResultadoInversionERT,
    ResultadoTimeLapseERT,
    ejecutar_inversion_timelapse,
)
from lector_dat_res import MetadatosArchivoDAT, cargar_topografia_archivo


def _leer_xyz_como_resultado(ruta_xyz: str) -> ResultadoInversionERT:
    """Lee un archivo .xyz ya invertido (RES2DINV o Python) para análisis Time-Lapse instantáneo."""
    ruta = Path(ruta_xyz)
    filas = []
    con_topo = False
    rms_val = 0.0
    with open(ruta, "r", encoding="latin-1", errors="replace") as f:
        for ln in f:
            s = ln.strip()
            if not s:
                continue
            if s.startswith("/"):
                sl = s.lower()
                if "elevation" in sl:
                    con_topo = True
                m_rms = re.search(r"rms error for this model is\s+([0-9.]+)", sl)
                if m_rms:
                    rms_val = float(m_rms.group(1))
                if "following section gives the x-location" in sl:
                    break
                continue
            partes = s.split()
            if len(partes) >= 4:
                try:
                    vals = [float(v) for v in partes]
                    filas.append(vals)
                except ValueError:
                    continue

    if not filas:
        raise ValueError(f"No se encontraron bloques numéricos en {ruta.name}.")

    n_cols = len(filas[0])
    arr = np.array([r[:n_cols] for r in filas], dtype=float)
    if n_cols >= 5 and np.std(arr[:, 1]) > 0.0 and np.max(np.abs(arr[:, 1])) > 100.0:
        # Formato X, Y, Z, Resistivity, Conductivity
        x_v, y_v, z_v, rho_v = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
        dim = "2D"
    else:
        # Formato estándar 2D: X, Z, Resistivity, Conductivity
        x_v, z_v, rho_v = arr[:, 0], arr[:, 1], arr[:, 2]
        y_v = np.zeros_like(x_v)
        dim = "2D"

    rho_v = np.maximum(1e-4, rho_v)
    df_b = pd.DataFrame(
        {
            "X": x_v,
            "Y": y_v,
            "Z": z_v,
            "Resistivity": rho_v,
            "Conductivity": 1.0 / rho_v,
            "RelSens": np.ones_like(rho_v),
            "SmoothSens": np.ones_like(rho_v),
            "UncertPct": np.zeros_like(rho_v),
        }
    )
    meta = MetadatosArchivoDAT(
        ruta=ruta,
        nombre_linea=ruta.stem,
        dimension=dim,
        espaciamiento_x=5.0,
        espaciamiento_y=None,
        codigo_arreglo=11,
        subcodigo_arreglo=None,
        nombre_arreglo="Importado desde .xyz",
        tipo_medicion=0,
        n_datos=0,
        tiene_ip=False,
        tiene_topografia=con_topo,
    )
    xs_u = np.unique(np.round(x_v, 2))
    z_sup = float(np.max(z_v))
    elec_df = pd.DataFrame({"x": xs_u, "y": np.zeros_like(xs_u), "z": np.full_like(xs_u, z_sup)})
    return ResultadoInversionERT(
        metadatos=meta,
        dimension=dim,
        rms_pct=rms_val,
        n_iteraciones=1,
        df_bloques=df_b,
        esquinas_bloques=[],
        df_ajuste=pd.DataFrame(),
        electrodos=elec_df,
    )


def construir_timelapse_desde_xyz(
    rutas_xyz: List[str],
    etiquetas: List[str],
    niveles_embalse: List[Optional[float]],
) -> ResultadoTimeLapseERT:
    """Compara una serie de archivos .xyz ya invertidos respecto a T0 de forma instantánea."""
    epocas: List[EpocaTimeLapse] = []
    res0 = _leer_xyz_como_resultado(rutas_xyz[0])
    df0 = res0.df_bloques
    rho0 = df0["Resistivity"].to_numpy(dtype=float)
    tree0 = cKDTree(df0[["X", "Z"]].to_numpy(dtype=float))

    for idx, (ruta, etq, niv) in enumerate(zip(rutas_xyz, etiquetas, niveles_embalse)):
        res_k = res0 if idx == 0 else _leer_xyz_como_resultado(ruta)
        df_k = res_k.df_bloques
        rho_k = df_k["Resistivity"].to_numpy(dtype=float)
        if idx == 0:
            base_v = rho_k
            ratio = np.ones_like(rho_k)
            pct = np.zeros_like(rho_k)
        else:
            _, idx_nn = tree0.query(df_k[["X", "Z"]].to_numpy(dtype=float), k=1)
            base_v = np.maximum(1e-4, rho0[idx_nn])
            ratio = rho_k / base_v
            pct = 100.0 * (rho_k - base_v) / base_v
        df_k["Base_Res"] = base_v
        df_k["Pct_Change"] = pct
        df_k["Ratio"] = ratio
        epocas.append(
            EpocaTimeLapse(
                indice=idx,
                etiqueta=etq,
                ruta_dat=ruta,
                nivel_embalse=niv,
                resultado=res_k,
                pct_cambio=pct,
                ratio=ratio,
            )
        )
    return ResultadoTimeLapseERT(epocas=epocas, dimension="2D", dir_temporal=None)


class HiloTimeLapse(QThread):
    log_emitido = pyqtSignal(str)
    epoca_lista = pyqtSignal(int, int, object)
    finalizado_ok = pyqtSignal(object)
    error_ocurrido = pyqtSignal(str)

    def __init__(self, rutas, etiquetas, niveles, params: ParametrosInversionERT, parent=None):
        super().__init__(parent)
        self.rutas = rutas
        self.etiquetas = etiquetas
        self.niveles = niveles
        self.params = params

    def run(self) -> None:
        try:
            es_xyz = all(str(r).lower().endswith(".xyz") for r in self.rutas)
            if es_xyz:
                self.log_emitido.emit("Comparando serie de archivos .xyz ya invertidos (instantáneo)...")
                res_tl = construir_timelapse_desde_xyz(self.rutas, self.etiquetas, self.niveles)
                for i, ep in enumerate(res_tl.epocas, start=1):
                    self.epoca_lista.emit(i, len(res_tl.epocas), ep)
                self.finalizado_ok.emit(res_tl)
            else:
                res_tl = ejecutar_inversion_timelapse(
                    rutas_dat=self.rutas,
                    etiquetas=self.etiquetas,
                    niveles_embalse=self.niveles,
                    params=self.params,
                    callback_log=self.log_emitido.emit,
                    callback_epoca=self.epoca_lista.emit,
                )
                self.finalizado_ok.emit(res_tl)
        except Exception as e:
            self.error_ocurrido.emit(f"{type(e).__name__}: {e}")


class VentanaTimeLapseERT(QMainWindow):
    """Ventana independiente de análisis Time-Lapse ERT + Niveles del Embalse."""

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI_TL), self)
        self.ruta_topo_actual: str = ""
        self.resultado_tl: Optional[ResultadoTimeLapseERT] = None
        self.hilo: Optional[HiloTimeLapse] = None

        self._inicializar_ui()
        self._conectar_seniales()
        self.barra_estado.showMessage("Listo. Agregue una serie de campañas (.dat o .xyz) y opcionalmente sus niveles de embalse.")

    def _inicializar_ui(self) -> None:
        self.tabla_epocas.setColumnCount(3)
        self.tabla_epocas.setHorizontalHeaderLabels(["Archivo (.dat / .xyz)", "Fecha / Etiqueta", "Nivel Embalse (m)"])
        self.tabla_epocas.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla_epocas.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabla_epocas.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tabla_epocas.setAlternatingRowColors(True)

        lay_g = QVBoxLayout(self.contenedor_grafico_tl)
        lay_g.setContentsMargins(2, 2, 2, 2)
        self.fig_tl = Figure(figsize=(8.2, 5.4), dpi=105)
        self.canvas_tl = FigureCanvasQTAgg(self.fig_tl)
        self.toolbar_tl = NavigationToolbar2QT(self.canvas_tl, self)
        lay_g.addWidget(self.toolbar_tl)
        lay_g.addWidget(self.canvas_tl, 1)

        self.splitter_principal.setSizes([430, 890])

    def _conectar_seniales(self) -> None:
        self.btn_agregar_dat.clicked.connect(lambda: self._agregar_archivos("dat"))
        self.btn_agregar_xyz.clicked.connect(lambda: self._agregar_archivos("xyz"))
        self.btn_quitar_epoca.clicked.connect(self._quitar_epoca)
        self.btn_cargar_niveles.clicked.connect(self._cargar_niveles_csv)
        self.btn_abrir_topo.clicked.connect(self._seleccionar_topo)
        self.btn_limpiar_topo.clicked.connect(self._limpiar_topo)
        self.btn_ejecutar_tl.clicked.connect(self._lanzar_timelapse)
        self.btn_exportar_xyz_tl.clicked.connect(self._exportar_xyz)
        self.btn_exportar_png_tl.clicked.connect(self._exportar_png)
        self.combo_epoca_tl.currentIndexChanged.connect(self._redibujar)
        self.combo_vista_tl.currentIndexChanged.connect(self._redibujar)

    def _agregar_archivos(self, tipo: str) -> None:
        dir_ini = RUTA_DATOS_RES / "2d" / ("entradas" if tipo == "dat" else "salidas_python")
        if not dir_ini.exists():
            dir_ini = RUTA_GEOTECNIA
        filtro = "Archivos .dat (*.dat *.DAT)" if tipo == "dat" else "Archivos .xyz (*.xyz *.XYZ)"
        rutas, _ = QFileDialog.getOpenFileNames(
            self, f"Seleccionar serie de archivos .{tipo} (orden cronológico)", str(dir_ini), filtro
        )
        for r in sorted(rutas):
            fila = self.tabla_epocas.rowCount()
            self.tabla_epocas.insertRow(fila)
            p = Path(r)
            it_arch = QTableWidgetItem(p.name)
            it_arch.setData(Qt.UserRole, str(p))
            it_arch.setFlags(it_arch.flags() & ~Qt.ItemIsEditable)
            m_f = re.search(r"(20\d{2}[_-]\d{2}[_-]\d{2})", p.stem)
            etq = m_f.group(1).replace("_", "-") if m_f else p.stem
            it_etq = QTableWidgetItem(etq)
            it_niv = QTableWidgetItem("")
            it_niv.setTextAlignment(Qt.AlignCenter)
            self.tabla_epocas.setItem(fila, 0, it_arch)
            self.tabla_epocas.setItem(fila, 1, it_etq)
            self.tabla_epocas.setItem(fila, 2, it_niv)

    def _quitar_epoca(self) -> None:
        fila = self.tabla_epocas.currentRow()
        if fila >= 0:
            self.tabla_epocas.removeRow(fila)

    def _seleccionar_topo(self) -> None:
        dir_ini = RUTA_DATOS_RES / "2d" / "entradas"
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar Topografía compartida (punto;x;y;z)", str(dir_ini), "Topografía (*.csv *.txt *.dat)"
        )
        if not ruta:
            return
        try:
            tp = cargar_topografia_archivo(ruta, sistema="AUTO")
            self.ruta_topo_actual = ruta
            self.txt_ruta_topo.setText(ruta)
            self.txt_log.appendPlainText(f"Topografía: {tp.resumen_corto()}")
        except Exception as e:
            QMessageBox.critical(self, "Error leyendo topografía", str(e))

    def _limpiar_topo(self) -> None:
        self.ruta_topo_actual = ""
        self.txt_ruta_topo.clear()

    def _cargar_niveles_csv(self) -> None:
        dir_ini = RUTA_DATOS_RES / "2d" / "entradas"
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Cargar Niveles del Embalse (fecha;nivel_m)", str(dir_ini), "CSV / TXT (*.csv *.txt)"
        )
        if not ruta:
            return
        try:
            mapa = {}
            for ln in Path(ruta).read_bytes().decode("latin-1", errors="replace").splitlines():
                s = ln.strip()
                if not s or s.startswith(("#", "/")):
                    continue
                partes = [t.strip() for t in re.split(r"[;,\t]+", s) if t.strip()]
                if len(partes) >= 2:
                    try:
                        mapa[partes[0].replace("_", "-").lower()] = float(partes[1].replace(",", "."))
                    except ValueError:
                        continue
            asignados = 0
            for fila in range(self.tabla_epocas.rowCount()):
                etq = self.tabla_epocas.item(fila, 1).text().strip().replace("_", "-").lower()
                arch = self.tabla_epocas.item(fila, 0).text().strip().replace("_", "-").lower()
                for k, v in mapa.items():
                    if k in etq or k in arch or etq in k:
                        self.tabla_epocas.item(fila, 2).setText(f"{v:.2f}")
                        asignados += 1
                        break
            self.txt_log.appendPlainText(f"Niveles cargados: {asignados} épocas emparejadas.")
        except Exception as e:
            QMessageBox.critical(self, "Error cargando niveles", str(e))

    def _lanzar_timelapse(self) -> None:
        n = self.tabla_epocas.rowCount()
        if n < 2:
            QMessageBox.warning(self, "Serie incompleta", "Agregue al menos 2 campañas (.dat o .xyz).")
            return
        if self.hilo is not None and self.hilo.isRunning():
            return

        if self.resultado_tl is not None and self.resultado_tl.dir_temporal is not None:
            try:
                self.resultado_tl.dir_temporal.cleanup()
            except Exception:
                pass
            self.resultado_tl = None

        rutas, etiquetas, niveles = [], [], []
        for f in range(n):
            rutas.append(self.tabla_epocas.item(f, 0).data(Qt.UserRole))
            etiquetas.append(self.tabla_epocas.item(f, 1).text().strip() or f"T{f}")
            nt = self.tabla_epocas.item(f, 2).text().strip().replace(",", ".")
            try:
                niveles.append(float(nt) if nt else None)
            except ValueError:
                niveles.append(None)

        exts = {Path(r).suffix.lower() for r in rutas}
        if ".xyz" in exts and (".dat" in exts):
            QMessageBox.warning(self, "Tipos mezclados", "Use solo archivos .dat o solo archivos .xyz en la misma serie.")
            return

        self.txt_log.clear()
        self.combo_epoca_tl.blockSignals(True)
        self.combo_epoca_tl.clear()
        self.combo_epoca_tl.setEnabled(False)
        self.combo_epoca_tl.blockSignals(False)
        self.btn_ejecutar_tl.setEnabled(False)
        self.btn_exportar_xyz_tl.setEnabled(False)
        self.btn_exportar_png_tl.setEnabled(False)
        self.barra_progreso.setRange(0, n)
        self.barra_progreso.setValue(0)

        params = ParametrosInversionERT(
            modalidad="AUTO",
            regularizacion="L1" if self.combo_regularizacion.currentIndex() == 1 else "L2",
            max_iter=self.spin_max_iter.value(),
            recorte_trapezoidal=self.chk_recorte_trapezoidal.isChecked(),
            ruta_topografia=self.ruta_topo_actual,
            alpha_s_tl=self.spin_alpha_s.value(),
        )
        self.hilo = HiloTimeLapse(rutas, etiquetas, niveles, params, self)
        self.hilo.log_emitido.connect(self.txt_log.appendPlainText)
        self.hilo.epoca_lista.connect(self._al_recibir_epoca)
        self.hilo.finalizado_ok.connect(self._al_finalizar)
        self.hilo.error_ocurrido.connect(self._al_fallar)
        self.hilo.start()

    def _al_recibir_epoca(self, i1: int, total: int, epoca: EpocaTimeLapse) -> None:
        self.barra_progreso.setRange(0, total)
        self.barra_progreso.setValue(i1)
        niv_txt = f" | Emb: {epoca.nivel_embalse:.1f}m" if epoca.nivel_embalse is not None else ""
        pref = "T0 (Base)" if epoca.indice == 0 else f"T{epoca.indice} vs T0"
        self.combo_epoca_tl.blockSignals(True)
        self.combo_epoca_tl.addItem(f"{pref}: {epoca.etiqueta}{niv_txt}")
        self.combo_epoca_tl.setCurrentIndex(self.combo_epoca_tl.count() - 1)
        self.combo_epoca_tl.blockSignals(False)

    def _al_finalizar(self, res_tl: ResultadoTimeLapseERT) -> None:
        self.resultado_tl = res_tl
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(100)
        self.btn_ejecutar_tl.setEnabled(True)
        self.btn_exportar_xyz_tl.setEnabled(True)
        self.btn_exportar_png_tl.setEnabled(True)
        self.combo_epoca_tl.setEnabled(True)
        if self.combo_epoca_tl.count() > 1:
            self.combo_epoca_tl.setCurrentIndex(1)
        self._redibujar()
        self.barra_estado.showMessage(f"Time-Lapse completado ({len(res_tl.epocas)} épocas).")

    def _al_fallar(self, msg: str) -> None:
        self.barra_progreso.setRange(0, 100)
        self.barra_progreso.setValue(0)
        self.btn_ejecutar_tl.setEnabled(True)
        self.txt_log.appendPlainText(f"[ERROR] {msg}")
        QMessageBox.critical(self, "Error Time-Lapse", msg)

    def _redibujar(self) -> None:
        if self.resultado_tl is None or not self.resultado_tl.epocas:
            return
        idx = max(0, min(self.combo_epoca_tl.currentIndex(), len(self.resultado_tl.epocas) - 1))
        epoca = self.resultado_tl.epocas[idx]
        modo = self.combo_vista_tl.currentIndex()

        self.fig_tl.clear()
        if modo == 2:
            ax1 = self.fig_tl.add_subplot(111)
            eps = self.resultado_tl.epocas
            xs = list(range(len(eps)))
            etqs = [e.etiqueta for e in eps]
            d_med = [float(np.median(e.pct_cambio)) for e in eps]
            rho_med = [float(np.median(e.resultado.df_bloques["Resistivity"])) for e in eps]
            nivs = [e.nivel_embalse for e in eps]

            ax1.plot(xs, d_med, "-o", color="#dc2626", linewidth=2.0, markersize=6)
            ax1.axhline(0.0, color="#64748b", linestyle=":", linewidth=1.0)
            ax1.set_xticks(xs)
            ax1.set_xticklabels(etqs, rotation=15)
            ax1.set_ylabel("Cambio mediano de resistividad (% Δρ)", color="#dc2626")
            ax1.tick_params(axis="y", labelcolor="#dc2626")
            ax1.grid(True, linestyle=":", alpha=0.45)

            ax2 = ax1.twinx()
            if any(n is not None for n in nivs):
                xs_n = [i for i, n in enumerate(nivs) if n is not None]
                ys_n = [n for n in nivs if n is not None]
                ax2.plot(xs_n, ys_n, "-s", color="#0284c7", linewidth=2.0, markersize=6)
                ax2.set_ylabel("Nivel del embalse (m.s.n.m.)", color="#0284c7")
                ax2.tick_params(axis="y", labelcolor="#0284c7")
                ax1.set_title("Correlación Temporal: Nivel del Embalse vs. % Cambio de Resistividad", fontsize=10, fontweight="bold")
            else:
                ax2.plot(xs, rho_med, "--s", color="#0f766e", linewidth=1.8, markersize=5)
                ax2.set_ylabel("Resistividad mediana (Ω·m)", color="#0f766e")
                ax1.set_title("Evolución Temporal de Resistividad (ingrese niveles de embalse para correlacionar)", fontsize=9.5, fontweight="bold")
        else:
            ax = self.fig_tl.add_subplot(111)
            res = epoca.resultado
            df = res.df_bloques
            if modo == 0:
                vals = np.clip(df["Pct_Change"].to_numpy(dtype=float), -50.0, 50.0)
                sc = ax.tricontourf(
                    df["X"].to_numpy(), df["Z"].to_numpy(), vals,
                    levels=np.linspace(-50.0, 50.0, 21), cmap="RdBu_r", extend="both",
                )
                cbar = self.fig_tl.colorbar(sc, ax=ax, pad=0.02, shrink=0.88)
                cbar.set_label("% Cambio de Resistividad (azul=más conductor/agua, rojo=más resistivo)")
                titulo = f"Time-Lapse % Δρ: {epoca.etiqueta} vs T0"
            else:
                rho = df["Resistivity"].to_numpy(dtype=float)
                vmin = max(0.5, float(np.percentile(rho, 2)))
                vmax = max(vmin * 2.0, float(np.percentile(rho, 98)))
                sc = ax.tricontourf(
                    df["X"].to_numpy(), df["Z"].to_numpy(), rho,
                    levels=np.geomspace(vmin, vmax, 24), norm=LogNorm(vmin=vmin, vmax=vmax), cmap="jet", extend="both",
                )
                cbar = self.fig_tl.colorbar(sc, ax=ax, pad=0.02, shrink=0.88)
                cands = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
                tks = [t for t in cands if vmin * 0.95 <= t <= vmax * 1.05] or list(np.geomspace(vmin, vmax, 6))
                cbar.locator = FixedLocator(tks)
                cbar.formatter = FixedFormatter([f"{t:.0f}" for t in tks])
                cbar.minorticks_off()
                cbar.update_ticks()
                cbar.set_label("Resistividad (Ω·m)")
                titulo = f"Resistividad {epoca.etiqueta} (T{epoca.indice})"

            ax.scatter(res.electrodos["x"], res.electrodos["z"], marker="v", s=18, color="black", zorder=5)
            if epoca.nivel_embalse is not None:
                z_lo, z_hi = float(df["Z"].min()), float(res.electrodos["z"].max())
                if z_lo <= epoca.nivel_embalse <= z_hi + 20.0:
                    ax.axhline(epoca.nivel_embalse, color="#0369a1", linestyle="--", linewidth=1.8, zorder=6)
                    ax.text(
                        float(df["X"].min()) + 2.0, epoca.nivel_embalse + 0.8,
                        f"Nivel Embalse: {epoca.nivel_embalse:.2f} m",
                        color="#0369a1", fontsize=8.5, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.85),
                    )
                titulo += f" | Embalse: {epoca.nivel_embalse:.2f} m"

            ax.set_xlabel("Distancia X (m)")
            ax.set_ylabel("Elevación / Profundidad Z (m)")
            ax.set_title(titulo, fontsize=9.5, fontweight="bold")
            ax.set_aspect(1.25, adjustable="box")
            ax.grid(True, linestyle=":", alpha=0.4)

        self.fig_tl.tight_layout()
        self.canvas_tl.draw_idle()

    def _exportar_xyz(self) -> None:
        if self.resultado_tl is None or not self.resultado_tl.epocas:
            return
        idx = max(0, min(self.combo_epoca_tl.currentIndex(), len(self.resultado_tl.epocas) - 1))
        epoca = self.resultado_tl.epocas[idx]
        dir_sal = RUTA_DATOS_RES / ("3d" if epoca.resultado.dimension == "3D" else "2d") / "salidas_python"
        dir_sal.mkdir(parents=True, exist_ok=True)
        sugerido = dir_sal / f"timelapse_T{epoca.indice}_{epoca.etiqueta}.xyz"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar .xyz Time-Lapse", str(sugerido), "Archivo XYZ (*.xyz)")
        if not ruta:
            return
        try:
            p_ok = exportar_xyz_timelapse(epoca, ruta)
            QMessageBox.information(self, "Exportación Exitosa", f"Guardado en:\n{p_ok}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def _exportar_png(self) -> None:
        if self.resultado_tl is None:
            return
        dir_sal = RUTA_DATOS_RES / "2d" / "salidas_python"
        dir_sal.mkdir(parents=True, exist_ok=True)
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar gráfica PNG", str(dir_sal / "timelapse.png"), "PNG (*.png)")
        if ruta:
            self.fig_tl.savefig(ruta, dpi=220, bbox_inches="tight")
            QMessageBox.information(self, "Guardado", f"Imagen guardada en:\n{ruta}")

    def closeEvent(self, event) -> None:
        if self.resultado_tl is not None and self.resultado_tl.dir_temporal is not None:
            try:
                self.resultado_tl.dir_temporal.cleanup()
            except Exception:
                pass
        super().closeEvent(event)


def main() -> None:
    app = QApplication(sys.argv)
    win = VentanaTimeLapseERT()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
