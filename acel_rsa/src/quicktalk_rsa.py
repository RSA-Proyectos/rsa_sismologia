# -*- coding: utf-8 -*-
"""
QuickTalk RSA Python — Interfaz gráfica PyQt5 (cargada exclusivamente desde
`src/ui/quicktalk_rsa.ui`) que reemplaza a Kinemetrics QuickTalk (QTWIN) y
centraliza las utilidades Kinemetrics (.EVT, .PAR, .SSA) en Windows 11.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
from typing import Optional

from PyQt5 import QtCore, QtGui, QtWidgets, uic

RUTA_SRC = Path(__file__).resolve().parent
RUTA_LIBRERIAS_PROC = RUTA_SRC.parent.parent / "procesamiento" / "src" / "librerias"
for _ruta_sys in (str(RUTA_LIBRERIAS_PROC), str(RUTA_SRC)):
    if _ruta_sys not in sys.path:
        sys.path.insert(0, _ruta_sys)

from motores.rsa_kinemetrics_comm import (
    ClienteBlockModeAltus,
    ClienteMonitorAltus,
    TransporteBase,
    TransporteSerial,
    TransporteSimuladorAltus,
    TransporteTCP,
    listar_puertos_seriales,
)
from motores.rsa_kinemetrics_evt import (
    ParametrosAltusPAR,
    escribir_par,
    formatear_par_fpr,
    leer_evt,
    leer_par,
)
from motores.rsa_kinemetrics_ssa import (
    exportar_ssa2asc,
    exportar_ssa_a_evt,
    exportar_ssa_a_mseed,
    generar_texto_ssa_hdr,
    leer_ssa,
)
from kw2v1 import exportar_kw2v1
from kwsum import generar_texto_sum
from kwtc import generar_reporte_kwtc
from kwtrig import ejecutar_kwtrig


RUTA_UI = RUTA_SRC / "ui" / "quicktalk_rsa.ui"
RUTA_UI_AYUDA = RUTA_SRC / "ui" / "ayuda_quicktalk_rsa.ui"
RUTA_MANUAL = RUTA_SRC.parent / "MANUAL_DE_USO_QUICKTALK_RSA.md"
RUTA_ICONO = RUTA_SRC.parent.parent / "iconos" / "quicktalk_rsa.ico"


class DialogoAyudaQuickTalk(QtWidgets.QDialog):
    """Diálogo de ayuda cargado desde `src/ui/ayuda_quicktalk_rsa.ui`."""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI_AYUDA), self)
        if RUTA_ICONO.is_file():
            self.setWindowIcon(QtGui.QIcon(str(RUTA_ICONO)))

        contenido = (
            RUTA_MANUAL.read_text(encoding="utf-8", errors="replace")
            if RUTA_MANUAL.is_file()
            else "No se encontró el archivo MANUAL_DE_USO_QUICKTALK_RSA.md."
        )
        if hasattr(self.visor_manual, "setMarkdown"):
            self.visor_manual.setMarkdown(contenido)
        else:
            self.visor_manual.setPlainText(contenido)

        self.btn_cerrar_ayuda.clicked.connect(self.accept)
        self.btn_abrir_manual_externo.clicked.connect(self._abrir_manual_externo)

    def _abrir_manual_externo(self) -> None:
        if RUTA_MANUAL.is_file():
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(RUTA_MANUAL)))


class VentanaQuickTalkRSA(QtWidgets.QMainWindow):
    """Ventana principal de QuickTalk RSA Python."""

    def __init__(self) -> None:
        super().__init__()
        if not RUTA_UI.is_file():
            raise FileNotFoundError(f"No se encontró el archivo de interfaz: {RUTA_UI}")
        uic.loadUi(str(RUTA_UI), self)

        if RUTA_ICONO.is_file():
            self.setWindowIcon(QtGui.QIcon(str(RUTA_ICONO)))

        self._transporte: Optional[TransporteBase] = None
        self._monitor: Optional[ClienteMonitorAltus] = None
        self._block: Optional[ClienteBlockModeAltus] = None
        self._par_actual: Optional[ParametrosAltusPAR] = None

        self.txt_carpeta_descarga.setText(str(Path.home() / "Downloads"))
        self._refrescar_puertos()
        self._conectar_senales()
        self._actualizar_estado_controles(conectado=False)

    def _conectar_senales(self) -> None:
        self.btn_refrescar_puertos.clicked.connect(self._refrescar_puertos)
        self.btn_conectar.clicked.connect(self._conectar)
        self.btn_desconectar.clicked.connect(self._desconectar)
        self.btn_ayuda.clicked.connect(self._mostrar_ayuda)
        self.accion_manual_uso.triggered.connect(self._mostrar_ayuda)
        self.accion_acerca_de.triggered.connect(self._mostrar_acerca_de)
        self.accion_salir.triggered.connect(self.close)

        # Estado y control
        self.btn_consultar_estado.clicked.connect(self._consultar_estado)
        self.btn_acq_on.clicked.connect(lambda: self._cambiar_adquisicion(True))
        self.btn_acq_off.clicked.connect(lambda: self._cambiar_adquisicion(False))
        self.btn_sincronizar_hora.clicked.connect(self._sincronizar_hora)
        self.btn_leer_dvm.clicked.connect(lambda: self._comando_monitor_rapido("AQ DVM"))
        self.btn_prueba_ft.clicked.connect(lambda: self._comando_monitor_rapido("AQ FT"))
        self.btn_prueba_srt.clicked.connect(lambda: self._comando_monitor_rapido("AQ SRT"))

        # Terminal Monitor Mode
        self.btn_enviar_cmd.clicked.connect(self._enviar_comando_terminal)
        self.txt_comando_monitor.returnPressed.connect(self._enviar_comando_terminal)
        self.btn_despertar_monitor.clicked.connect(self._despertar_monitor)
        self.btn_limpiar_terminal.clicked.connect(self.txt_terminal.clear)

        # Archivos y descarga
        self.btn_listar_archivos.clicked.connect(self._listar_archivos_remotos)
        self.btn_descargar_block.clicked.connect(self._descargar_seleccionado_block)
        self.btn_descargar_xmodem.clicked.connect(self._descargar_seleccionado_xmodem)
        self.btn_elegir_carpeta_descarga.clicked.connect(self._elegir_carpeta_descarga)

        # Parámetros .PAR
        self.btn_par_leer_equipo.clicked.connect(self._par_leer_del_equipo)
        self.btn_par_abrir_archivo.clicked.connect(self._par_abrir_archivo)
        self.btn_par_guardar_archivo.clicked.connect(self._par_guardar_archivo)
        self.btn_par_exportar_fpr.clicked.connect(self._par_exportar_fpr)
        self.btn_par_subir_equipo.clicked.connect(self._par_subir_al_equipo)

        # Utilidades Kinemetrics (EVT / SSA)
        self.btn_examinar_util.clicked.connect(self._util_examinar)
        self.btn_util_kwsum.clicked.connect(self._util_kwsum)
        self.btn_util_kwtc.clicked.connect(self._util_kwtc)
        self.btn_util_kwtrig.clicked.connect(self._util_kwtrig)
        self.btn_util_kw2v1.clicked.connect(self._util_kw2v1)
        self.btn_util_ssa2asc.clicked.connect(self._util_ssa2asc)
        self.btn_util_ssa2evt.clicked.connect(self._util_ssa2evt)

    def _refrescar_puertos(self) -> None:
        self.cmb_puerto.clear()
        puertos = listar_puertos_seriales()
        if puertos:
            for dev, desc in puertos:
                self.cmb_puerto.addItem(f"{dev} ({desc})", dev)
        else:
            self.cmb_puerto.addItem("COM1", "COM1")
            self.cmb_puerto.addItem("127.0.0.1", "127.0.0.1")

    def _actualizar_estado_controles(self, conectado: bool) -> None:
        self.btn_conectar.setEnabled(not conectado)
        self.btn_desconectar.setEnabled(conectado)
        for btn in (
            self.btn_consultar_estado,
            self.btn_acq_on,
            self.btn_acq_off,
            self.btn_sincronizar_hora,
            self.btn_leer_dvm,
            self.btn_prueba_ft,
            self.btn_prueba_srt,
            self.btn_enviar_cmd,
            self.btn_despertar_monitor,
            self.btn_listar_archivos,
            self.btn_descargar_block,
            self.btn_descargar_xmodem,
            self.btn_par_leer_equipo,
            self.btn_par_subir_equipo,
        ):
            btn.setEnabled(conectado)
        self.lbl_estado_enlace.setText("Conectado" if conectado else "Desconectado")
        self.lbl_estado_enlace.setStyleSheet(
            "font-weight: bold; color: #1B7F3A;" if conectado else "font-weight: bold; color: #A61C1C;"
        )

    def _registrar_log(self, mensaje: str) -> None:
        marca = datetime.now().strftime("%H:%M:%S")
        self.txt_log_estado.appendPlainText(f"[{marca}] {mensaje}")

    def _conectar(self) -> None:
        modo = self.cmb_tipo_conexion.currentIndex()
        puerto_data = self.cmb_puerto.currentData() or self.cmb_puerto.currentText().split(" ")[0].strip()
        baudios_txt = self.cmb_baudios.currentText().strip() or "19200"

        try:
            if modo == 0:
                tx: TransporteBase = TransporteSerial(puerto=puerto_data, baudios=int(baudios_txt))
            elif modo == 1:
                tx = TransporteTCP(host=puerto_data, puerto=int(baudios_txt))
            else:
                tx = TransporteSimuladorAltus()
            tx.abrir()
            self._transporte = tx
            self._monitor = ClienteMonitorAltus(tx)
            self._block = ClienteBlockModeAltus(tx)
            self._actualizar_estado_controles(True)
            self._registrar_log(f"Enlace abierto ({self.cmb_tipo_conexion.currentText()} — {puerto_data}).")
            self.barra_estado.showMessage("Conectado al acelerógrafo.", 4000)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Error de conexión", str(exc))

    def _desconectar(self) -> None:
        if self._transporte is not None:
            try:
                self._transporte.cerrar()
            except Exception:
                pass
        self._transporte = None
        self._monitor = None
        self._block = None
        self._actualizar_estado_controles(False)
        self._registrar_log("Enlace cerrado.")

    def _consultar_estado(self) -> None:
        if self._block is None:
            return
        try:
            est = self._block.obtener_status()
            self.lbl_val_stn.setText(f"{est.station_id or '(sin ID)'}  |  S/N {est.numero_serie}")
            self.lbl_val_reloj.setText(f"{est.tiempo_sistema.strftime('%Y-%m-%d %H:%M:%S')}  ({est.fuente_reloj})")
            self.lbl_val_acq.setText(
                f"{'ACTIVA (ON)' if est.adquisicion_activa else 'DETENIDA (OFF)'}  |  "
                f"Hardware: {'OK' if est.hardware_ok else 'FALLA'}"
            )
            self.lbl_val_bat.setText("Cargando" if est.bateria_cargando else f"{est.bateria_v:.1f} V")
            self.lbl_val_discos.setText(
                f"{est.num_eventos} evento(s)  |  Unidad A: {est.disco_a_libre}  |  Unidad B: {est.disco_b_libre}"
            )
            self._registrar_log(
                f"STATUS OK -> Stn={est.station_id}, S/N={est.numero_serie}, "
                f"Acq={'ON' if est.adquisicion_activa else 'OFF'}, Bat={est.bateria_v:.1f}V, Ev={est.num_eventos}"
            )
        except Exception as exc:
            self._registrar_log(f"Error consultando estado (Block Mode): {exc}")
            QtWidgets.QMessageBox.warning(self, "Consulta de estado", str(exc))

    def _cambiar_adquisicion(self, activar: bool) -> None:
        if self._block is None:
            return
        try:
            ok = self._block.adquisicion(activar)
            self._registrar_log(f"Adquisición {'ON' if activar else 'OFF'}: {'OK' if ok else 'Sin ACK'}")
            self._consultar_estado()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Adquisición", str(exc))

    def _sincronizar_hora(self) -> None:
        if self._block is None:
            return
        try:
            ahora_utc = datetime.utcnow()
            ok = self._block.sincronizar_hora(ahora_utc)
            self._registrar_log(f"Sincronización reloj UTC ({ahora_utc.strftime('%Y-%m-%d %H:%M:%S')}): {'OK' if ok else 'Error'}")
            self._consultar_estado()
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Sincronizar reloj", str(exc))

    def _comando_monitor_rapido(self, cmd: str) -> None:
        if self._monitor is None:
            return
        try:
            self._monitor.entrar_monitor_mode(timeout_s=0.6)
            resp = self._monitor.enviar_comando(cmd, timeout_s=2.0)
            self._registrar_log(f"{cmd} -> {resp.strip()}")
            self.txt_terminal.appendPlainText(f"> {cmd}\n{resp}")
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, cmd, str(exc))

    def _despertar_monitor(self) -> None:
        if self._monitor is None:
            return
        resp = self._monitor.entrar_monitor_mode(timeout_s=1.0)
        self.txt_terminal.appendPlainText(resp or "[Enviado \\\\\\ + CR]")

    def _enviar_comando_terminal(self) -> None:
        if self._monitor is None:
            return
        cmd = self.txt_comando_monitor.text().strip()
        if not cmd:
            return
        self.txt_comando_monitor.clear()
        self.txt_terminal.appendPlainText(f"> {cmd}")
        try:
            resp = self._monitor.enviar_comando(cmd, timeout_s=2.0)
            self.txt_terminal.appendPlainText(resp)
        except Exception as exc:
            self.txt_terminal.appendPlainText(f"[ERROR] {exc}")

    def _elegir_carpeta_descarga(self) -> None:
        carpeta = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta de descarga", self.txt_carpeta_descarga.text()
        )
        if carpeta:
            self.txt_carpeta_descarga.setText(carpeta)

    def _listar_archivos_remotos(self) -> None:
        if self._block is None:
            return
        try:
            entradas = self._block.listar_archivos()
            self.tabla_archivos_remotos.setRowCount(len(entradas))
            for fila, ent in enumerate(entradas):
                self.tabla_archivos_remotos.setItem(fila, 0, QtWidgets.QTableWidgetItem(ent.nombre))
                self.tabla_archivos_remotos.setItem(fila, 1, QtWidgets.QTableWidgetItem(str(ent.tamano_bytes)))
                self.tabla_archivos_remotos.setItem(fila, 2, QtWidgets.QTableWidgetItem(ent.unidad))
            self.tabla_archivos_remotos.resizeColumnsToContents()
            self._registrar_log(f"Listado remoto actualizado: {len(entradas)} archivo(s).")
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "Listar archivos", str(exc))

    def _nombre_archivo_remoto_seleccionado(self) -> Optional[str]:
        fila = self.tabla_archivos_remotos.currentRow()
        if fila < 0:
            QtWidgets.QMessageBox.information(self, "Descarga", "Seleccione un archivo de la tabla primero.")
            return None
        item = self.tabla_archivos_remotos.item(fila, 0)
        return item.text().strip() if item else None

    def _descargar_seleccionado_block(self) -> None:
        if self._block is None:
            return
        nombre = self._nombre_archivo_remoto_seleccionado()
        if not nombre:
            return
        destino = Path(self.txt_carpeta_descarga.text().strip() or ".") / nombre
        self.barra_descarga.setRange(0, 0)
        try:
            self._block.descargar_archivo(nombre, destino)
            self.barra_descarga.setRange(0, 100)
            self.barra_descarga.setValue(100)
            self._registrar_log(f"Descargado (Block Mode): {destino} ({destino.stat().st_size} B)")
            QtWidgets.QMessageBox.information(self, "Descarga completa", f"Archivo guardado en:\n{destino}")
        except Exception as exc:
            self.barra_descarga.setRange(0, 100)
            self.barra_descarga.setValue(0)
            QtWidgets.QMessageBox.critical(self, "Error en descarga Block Mode", str(exc))

    def _descargar_seleccionado_xmodem(self) -> None:
        if self._monitor is None:
            return
        nombre = self._nombre_archivo_remoto_seleccionado()
        if not nombre:
            return
        destino = Path(self.txt_carpeta_descarga.text().strip() or ".") / nombre
        self.barra_descarga.setRange(0, 0)
        try:
            self._monitor.entrar_monitor_mode(timeout_s=0.6)
            self._monitor.recibir_xmodem(nombre, destino)
            self.barra_descarga.setRange(0, 100)
            self.barra_descarga.setValue(100)
            self._registrar_log(f"Descargado (XMODEM-CRC): {destino} ({destino.stat().st_size} B)")
            QtWidgets.QMessageBox.information(self, "Descarga XMODEM completa", f"Archivo guardado en:\n{destino}")
        except Exception as exc:
            self.barra_descarga.setRange(0, 100)
            self.barra_descarga.setValue(0)
            QtWidgets.QMessageBox.critical(self, "Error en descarga XMODEM", str(exc))

    # --- Pestaña Parámetros (.PAR) ---
    def _mostrar_par_en_ui(self, par: ParametrosAltusPAR) -> None:
        self._par_actual = par
        self.txt_par_stn.setText(par.station_id)
        self.txt_par_site.setText(par.site_id)
        self.txt_par_comentario.setText(par.comentario)
        self.spn_par_sps.setValue(int(par.sps))
        self.spn_par_pre.setValue(int(par.pre_evento_seg))
        self.spn_par_post.setValue(int(par.post_evento_seg))
        self.spn_par_lat.setValue(float(par.latitud))
        self.spn_par_lon.setValue(float(par.longitud))
        self.spn_par_elev.setValue(int(par.elevacion_m))
        self.txt_vista_fpr.setPlainText(formatear_par_fpr(par))

    def _recoger_par_desde_ui(self) -> Optional[ParametrosAltusPAR]:
        if self._par_actual is None:
            QtWidgets.QMessageBox.information(self, "Parámetros", "Abra o lea un archivo .PAR primero.")
            return None
        p = self._par_actual
        p.station_id = self.txt_par_stn.text().strip()
        p.site_id = self.txt_par_site.text().strip()
        p.comentario = self.txt_par_comentario.text().strip()
        p.sps = int(self.spn_par_sps.value())
        p.pre_evento_seg = int(self.spn_par_pre.value())
        p.post_evento_seg = int(self.spn_par_post.value())
        p.latitud = float(self.spn_par_lat.value())
        p.longitud = float(self.spn_par_lon.value())
        p.elevacion_m = int(self.spn_par_elev.value())
        self.txt_vista_fpr.setPlainText(formatear_par_fpr(p))
        return p

    def _par_leer_del_equipo(self) -> None:
        if self._block is None:
            return
        try:
            par = self._block.descargar_parametros()
            self._mostrar_par_en_ui(par)
            self._registrar_log("Parámetros (.PAR) descargados desde el equipo.")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Leer parámetros", str(exc))

    def _par_abrir_archivo(self) -> None:
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Abrir archivo .PAR o .EVT", "", "Kinemetrics (*.par *.PAR *.evt *.EVT);;Todos (*.*)"
        )
        if not ruta:
            return
        try:
            par = leer_par(ruta)
            self._mostrar_par_en_ui(par)
            self.barra_estado.showMessage(f"Parámetros cargados desde {Path(ruta).name}", 4000)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Abrir .PAR", str(exc))

    def _par_guardar_archivo(self) -> None:
        par = self._recoger_par_desde_ui()
        if par is None:
            return
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar .PAR", "parametros.PAR", "Kinemetrics PAR (*.PAR)")
        if not ruta:
            return
        try:
            escribir_par(par, ruta, incluir_tag=True)
            QtWidgets.QMessageBox.information(self, "Guardar .PAR", f"Archivo guardado en:\n{ruta}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Guardar .PAR", str(exc))

    def _par_exportar_fpr(self) -> None:
        par = self._recoger_par_desde_ui()
        if par is None:
            return
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar .FPR", "parametros.FPR", "Kinemetrics FPR (*.FPR)")
        if not ruta:
            return
        Path(ruta).write_text(formatear_par_fpr(par), encoding="latin-1")
        QtWidgets.QMessageBox.information(self, "Exportar .FPR", f"Reporte guardado en:\n{ruta}")

    def _par_subir_al_equipo(self) -> None:
        if self._block is None:
            return
        par = self._recoger_par_desde_ui()
        if par is None:
            return
        try:
            ok = self._block.subir_parametros(par)
            self._registrar_log(f"Envío de parámetros al equipo: {'OK' if ok else 'Sin ACK'}")
            QtWidgets.QMessageBox.information(self, "Enviar parámetros", "Parámetros enviados correctamente al equipo.")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Enviar parámetros", str(exc))

    # --- Pestaña Utilidades Kinemetrics (EVT / SSA) ---
    def _util_examinar(self) -> None:
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Seleccionar archivo Kinemetrics", "", "Kinemetrics (*.evt *.EVT *.ssa *.SSA *.par *.PAR);;Todos (*.*)"
        )
        if ruta:
            self.txt_archivo_util.setText(ruta)

    def _ruta_util(self) -> Optional[Path]:
        txt = self.txt_archivo_util.text().strip()
        if not txt or not Path(txt).is_file():
            QtWidgets.QMessageBox.information(self, "Utilidades", "Seleccione un archivo válido primero.")
            return None
        return Path(txt)

    def _util_kwsum(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            reg = leer_evt(ruta)
            self.txt_salida_util.setPlainText(generar_texto_sum(reg, incluir_gales=True))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "KWSUM", str(exc))

    def _util_kwtc(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            reg = leer_evt(ruta)
            self.txt_salida_util.setPlainText(generar_reporte_kwtc(reg, mostrar_checksums=True))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "KWTC", str(exc))

    def _util_kwtrig(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            resultados, _ = ejecutar_kwtrig(ruta)
            lineas = [f"KWTRIG32 (Python): {ruta}", ""]
            for r in resultados:
                t_txt = f"{r.tiempo_primer_disparo_s:.3f} s" if r.tiempo_primer_disparo_s is not None else "N/A"
                lineas.append(
                    f"Ch {r.numero_canal:2d} ({r.chan_id:4s}) | Filtro={r.filtro} | {r.algoritmo} | "
                    f"Pico={r.pico_filtrado_v:.6f} V | Disparo={'SI' if r.disparado else 'NO'} (t={t_txt}, n={r.muestras_sobre_umbral})"
                )
            self.txt_salida_util.setPlainText("\n".join(lineas))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "KWTRIG", str(exc))

    def _util_kw2v1(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            out = exportar_kw2v1(ruta)
            self.txt_salida_util.setPlainText(f"[OK] Archivo VOL1 generado:\n{out}\n({out.stat().st_size} bytes)")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "KW2V1", str(exc))

    def _util_ssa2asc(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            gen = exportar_ssa2asc(ruta, generar_hed=True, generar_hdr_texto=True)
            lineas = [generar_texto_ssa_hdr(leer_ssa(ruta)), "Archivos generados:"]
            for k, p in gen.items():
                lineas.append(f"  - {k}: {p}")
            self.txt_salida_util.setPlainText("\n".join(lineas))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "SSA2ASC", str(exc))

    def _util_ssa2evt(self) -> None:
        ruta = self._ruta_util()
        if not ruta:
            return
        try:
            out_evt = exportar_ssa_a_evt(ruta)
            out_ms = exportar_ssa_a_mseed(ruta)
            self.txt_salida_util.setPlainText(
                f"[OK] Conversión SSA completada:\n  - Altus EVT: {out_evt}\n  - MiniSEED (reclen=512, STEIM1): {out_ms}"
            )
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "SSA2EVT", str(exc))

    def _mostrar_ayuda(self) -> None:
        dlg = DialogoAyudaQuickTalk(self)
        dlg.exec_()

    def _mostrar_acerca_de(self) -> None:
        QtWidgets.QMessageBox.about(
            self,
            "Acerca de QuickTalk RSA Python",
            "<h3>QuickTalk RSA Python (Windows 11)</h3>"
            "<p>Reemplazo moderno en Python 3.9 + PyQt5 de la suite clásica de Kinemetrics:</p>"
            "<ul>"
            "<li><b>Comunicaciones Altus:</b> Monitor Mode, Block Mode y XMODEM-CRC (RS-232/USB, TCP/IP y Simulador).</li>"
            "<li><b>Utilidades .EVT / .PAR:</b> KWSUM, KWPARD, KW2V1, KWTC (IRIG/GPS) y KWTRIG (IIR A/B/C).</li>"
            "<li><b>Soporte legado .SSA:</b> SSA2ASC y reemplazo de ConverSSAtoEVT (.SSA → .EVT y MiniSEED).</li>"
            "</ul>"
            "<p>Interfaz diseñada en Qt Designer (<code>quicktalk_rsa.ui</code> y <code>ayuda_quicktalk_rsa.ui</code>).</p>",
        )

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._desconectar()
        super().closeEvent(event)


def main() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    if RUTA_ICONO.is_file():
        app.setWindowIcon(QtGui.QIcon(str(RUTA_ICONO)))
    win = VentanaQuickTalkRSA()
    win.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
