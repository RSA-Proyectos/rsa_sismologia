"""
Descargador y Organizador de Datos — Estación Total RUIDE RTS-822A (RS-232).

Permite:
1. Recibir datos directamente desde la estación total RUIDE RTS-822A por puerto serie RS-232
   (adaptador USB-DB9 con FTDI, CH340 o PL2303HXA v3.3.2.102) en modo One-Way o ACK/NAK,
   sin depender de software antiguo de Windows XP.
2. Abrir archivos crudos (.txt, .dat, .sdr, .raw) previamente capturados con monitor de puerto.
3. Interpretar automáticamente los formatos de salida de la RUIDE RTS-822A:
   - CASS / RUIDE (.dat: Punto,Codigo,Este,Norte,Cota o Punto,Este,Norte,Cota,Codigo)
   - SDR33 (registros 08KI / 08TP / 02TP)
   - Topcon GTS / texto delimitado
4. Organizar puntos (orden natural por número de punto o por código, filtrado por código,
   depuración de duplicados, resumen de rangos X/Y/Z).
5. Exportar paquete organizado: respaldo crudo (.txt), tabla Excel/QGIS (.csv) y plano CAD
   vectorial 3D por capas de código (.dxf AutoCAD R12).
"""

import csv
import os
import re
import sys
from datetime import datetime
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

import serial
import serial.tools.list_ports

from PyQt5 import uic
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTableWidgetItem, QFileDialog,
    QMessageBox, QHeaderView
)


def clave_orden_natural(texto):
    """Clave de ordenamiento natural para códigos/números de punto (ej. P1, P2, ..., P10)."""
    partes = re.split(r'(\d+)', str(texto).strip().upper())
    return [int(p) if p.isdigit() else p for p in partes]


def _es_flotante(texto):
    try:
        float(str(texto).strip().replace(',', '.'))
        return True
    except ValueError:
        return False


def parsear_datos_ruide(texto_crudo):
    """
    Analiza texto crudo capturado desde una estación total RUIDE RTS-822A y devuelve una lista
    de diccionarios: {'punto': str, 'codigo': str, 'este': float, 'norte': float, 'cota': float, 'formato': str}.
    Soporta CASS/RUIDE (.dat), SDR33 (08KI/08TP/02TP) y tablas CSV/TSV/espacios.
    """
    puntos = []
    if not texto_crudo:
        return puntos

    for linea_raw in texto_crudo.splitlines():
        linea = linea_raw.strip().strip('\x02\x03\x04\x06\x15')
        if not linea or linea.startswith('#') or linea.startswith('//'):
            continue

        # 1) Formato SDR33 (08KI, 08TP, 02TP: ancho fijo de 16 chars por campo numérico)
        if len(linea) >= 68 and linea[:4] in ('08KI', '08TP', '02TP'):
            try:
                punto = linea[4:20].strip()
                norte_txt = linea[20:36].strip()
                este_txt = linea[36:52].strip()
                cota_txt = linea[52:68].strip()
                codigo = linea[68:84].strip() if len(linea) > 68 else ''
                if _es_flotante(norte_txt) and _es_flotante(este_txt) and _es_flotante(cota_txt):
                    puntos.append({
                        'punto': punto or str(len(puntos) + 1),
                        'codigo': codigo or 'SIN_COD',
                        'este': float(este_txt),
                        'norte': float(norte_txt),
                        'cota': float(cota_txt),
                        'formato': 'SDR33'
                    })
                    continue
            except Exception:
                pass

        # 2) Formato delimitado (CASS / RUIDE .dat / CSV / TSV / espacios)
        if ',' in linea:
            partes = [p.strip() for p in linea.split(',')]
        elif ';' in linea:
            partes = [p.strip() for p in linea.split(';')]
        elif '\t' in linea:
            partes = [p.strip() for p in linea.split('\t')]
        else:
            partes = linea.split()

        # Omitir posibles cabeceras textuales
        if len(partes) >= 4 and partes[0].lower() in ('punto', 'pt', 'id', 'no', 'n', 'point'):
            continue

        # Caso A: CASS estándar de RUIDE/South -> Punto, Codigo, Este, Norte, Cota (5+ columnas)
        if len(partes) >= 5 and _es_flotante(partes[2]) and _es_flotante(partes[3]) and _es_flotante(partes[4]):
            # Distinguir si partes[1] es texto (CASS: P,C,E,N,Z) o numérico (P,E,N,Z,C)
            if not _es_flotante(partes[1]) or partes[1] == '':
                puntos.append({
                    'punto': partes[0],
                    'codigo': partes[1] if partes[1] else 'SIN_COD',
                    'este': float(partes[2].replace(',', '.')),
                    'norte': float(partes[3].replace(',', '.')),
                    'cota': float(partes[4].replace(',', '.')),
                    'formato': 'CASS/RUIDE'
                })
                continue

        # Caso B: Punto, Este, Norte, Cota [, Codigo] (4+ columnas)
        if len(partes) >= 4 and _es_flotante(partes[1]) and _es_flotante(partes[2]) and _es_flotante(partes[3]):
            codigo = partes[4] if len(partes) >= 5 and partes[4] else 'SIN_COD'
            puntos.append({
                'punto': partes[0],
                'codigo': codigo,
                'este': float(partes[1].replace(',', '.')),
                'norte': float(partes[2].replace(',', '.')),
                'cota': float(partes[3].replace(',', '.')),
                'formato': 'PENZ/CSV'
            })
            continue

    return puntos


def escribir_dxf_puntos_3d(ruta_dxf, puntos, altura_texto=0.5):
    """
    Exporta los puntos topográficos a un archivo DXF (AutoCAD R12 / AC1009) con:
    - Una capa por cada código topográfico (`PT_<CODIGO>` y `TXT_<CODIGO>`).
    - Entidades POINT 3D (Este, Norte, Cota) y etiquetas TEXT con número de punto y cota.
    """
    contenido = []

    def agregar(cod, val):
        contenido.append(str(cod))
        contenido.append(str(val))

    def limpiar_capa(codigo_txt):
        limpio = re.sub(r'[^A-Za-z0-9_\-]', '_', str(codigo_txt or 'SIN_COD').strip().upper())
        return limpio[:24] or 'SIN_COD'

    codigos_unicos = sorted({limpiar_capa(p['codigo']) for p in puntos})
    colores_ciclo = [1, 2, 3, 4, 5, 6, 7]

    # Header R12
    agregar(0, "SECTION")
    agregar(2, "HEADER")
    agregar(9, "$ACADVER")
    agregar(1, "AC1009")
    agregar(0, "ENDSEC")

    # Tables (Capas por código)
    agregar(0, "SECTION")
    agregar(2, "TABLES")
    capas = [("0", 7)]
    for idx, cod in enumerate(codigos_unicos):
        col = colores_ciclo[idx % len(colores_ciclo)]
        capas.append((f"PT_{cod}", col))
        capas.append((f"TXT_{cod}", col))

    agregar(0, "TABLE")
    agregar(2, "LAYER")
    agregar(70, len(capas))
    for nom, col in capas:
        agregar(0, "LAYER")
        agregar(2, nom)
        agregar(70, 0)
        agregar(62, col)
        agregar(6, "CONTINUOUS")
    agregar(0, "ENDTAB")
    agregar(0, "ENDSEC")

    # Blocks
    agregar(0, "SECTION")
    agregar(2, "BLOCKS")
    agregar(0, "ENDSEC")

    # Entities
    agregar(0, "SECTION")
    agregar(2, "ENTITIES")
    for p in puntos:
        cod = limpiar_capa(p['codigo'])
        x, y, z = float(p['este']), float(p['norte']), float(p['cota'])

        # Punto 3D
        agregar(0, "POINT")
        agregar(8, f"PT_{cod}")
        agregar(10, f"{x:.4f}")
        agregar(20, f"{y:.4f}")
        agregar(30, f"{z:.4f}")

        # Etiqueta Punto + Cota
        etiqueta = f"{p['punto']} ({z:.3f})"
        agregar(0, "TEXT")
        agregar(8, f"TXT_{cod}")
        agregar(10, f"{x + altura_texto * 0.4:.4f}")
        agregar(20, f"{y + altura_texto * 0.4:.4f}")
        agregar(30, f"{z:.4f}")
        agregar(40, f"{altura_texto:.3f}")
        agregar(1, etiqueta)

    agregar(0, "ENDSEC")
    agregar(0, "EOF")

    with open(ruta_dxf, "w", encoding="ascii", errors="replace") as f:
        f.write("\n".join(contenido) + "\n")


class HiloLectorSerie(QThread):
    """Hilo de recepción RS-232 no bloqueante para la Estación Total RUIDE RTS-822A."""
    datos_recibidos = pyqtSignal(str)
    estado_cambiado = pyqtSignal(str)
    error_serie = pyqtSignal(str)

    def __init__(self, puerto, baudios=9600, bytesize=8, paridad='N', stopbits=1, modo_ack=False, parent=None):
        super().__init__(parent)
        self.puerto = puerto
        self.baudios = baudios
        self.bytesize = bytesize
        self.paridad = paridad
        self.stopbits = stopbits
        self.modo_ack = modo_ack

    def run(self):
        ser = None
        try:
            ser = serial.Serial(
                port=self.puerto,
                baudrate=self.baudios,
                bytesize=self.bytesize,
                parity=self.paridad,
                stopbits=self.stopbits,
                timeout=0.35
            )
            self.estado_cambiado.emit(
                f"Conectado en {self.puerto} ({self.baudios} {self.bytesize}{self.paridad}{self.stopbits}). "
                f"Inicie el envío desde la RUIDE RTS-822A..."
            )
            while not self.isInterruptionRequested():
                datos = ser.read(ser.in_waiting or 1)
                if datos:
                    texto = datos.decode('latin-1', errors='replace')
                    self.datos_recibidos.emit(texto)
                    if self.modo_ack and (b'\n' in datos or b'\r' in datos or b'\x03' in datos):
                        try:
                            ser.write(b'\x06')  # ACK
                        except Exception:
                            pass
        except Exception as exc:
            self.error_serie.emit(str(exc))
        finally:
            if ser is not None and ser.is_open:
                try:
                    ser.close()
                except Exception:
                    pass
            self.estado_cambiado.emit("Puerto serie cerrado.")


class VentanaDescargaRuide(QMainWindow):
    """Interfaz gráfica para descarga RS-232, organización y exportación de datos RUIDE RTS-822A."""

    def __init__(self):
        super().__init__()
        ruta_ui = os.path.abspath(os.path.join(ruta_proyecto, 'src', 'ui', 'descarga_ruide_rts822a.ui'))
        uic.loadUi(ruta_ui, self)

        self.hilo_serie = None
        self.puntos_todos = []
        self.bytes_totales = 0
        self._conectar_interfaz()
        self.refrescar_puertos()

    def _conectar_interfaz(self):
        """Conecta señales y ajustes iniciales sobre los widgets cargados desde descarga_ruide_rts822a.ui."""
        self.txt_proyecto.setText(f"RUIDE_{datetime.now().strftime('%Y%m%d')}")
        self.tabla_puntos.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.splitter_principal.setSizes([430, 750])

        self.btn_refrescar.clicked.connect(self.refrescar_puertos)
        self.btn_conectar.clicked.connect(self.iniciar_recepcion)
        self.btn_detener.clicked.connect(self.detener_recepcion)
        self.btn_abrir_archivo.clicked.connect(self.abrir_archivo_crudo)
        self.btn_procesar.clicked.connect(self.procesar_texto_crudo)
        self.btn_limpiar.clicked.connect(self.limpiar_todo)
        self.cmb_filtro_codigo.currentTextChanged.connect(self.actualizar_tabla)
        self.cmb_orden.currentIndexChanged.connect(self.actualizar_tabla)
        self.btn_dedup.clicked.connect(self.eliminar_duplicados)
        self.btn_guardar_paquete.clicked.connect(self.guardar_paquete_organizado)

    def refrescar_puertos(self):
        self.cmb_puerto.clear()
        puertos = list(serial.tools.list_ports.comports())
        if not puertos:
            self.cmb_puerto.addItem("(No se detectan puertos COM activos)", "")
            return
        for p in puertos:
            etiqueta = f"{p.device} — {p.description}"
            self.cmb_puerto.addItem(etiqueta, p.device)

    def iniciar_recepcion(self):
        puerto = self.cmb_puerto.currentData()
        if not puerto:
            QMessageBox.warning(
                self,
                "Sin puerto COM",
                "No hay un puerto COM válido seleccionado.\n"
                "Verifique que el adaptador USB-RS232 tenga su controlador activo en el Administrador de dispositivos."
            )
            return

        baudios = int(self.cmb_baudios.currentText())
        fmt_txt = self.cmb_formato.currentText().split()[0]
        bytesize = 7 if fmt_txt[0] == '7' else 8
        paridad = fmt_txt[1]
        stopbits = int(fmt_txt[2])

        self.hilo_serie = HiloLectorSerie(
            puerto=puerto,
            baudios=baudios,
            bytesize=bytesize,
            paridad=paridad,
            stopbits=stopbits,
            modo_ack=self.chk_ack.isChecked(),
            parent=self
        )
        self.hilo_serie.datos_recibidos.connect(self._al_recibir_datos)
        self.hilo_serie.estado_cambiado.connect(self.lbl_estado.setText)
        self.hilo_serie.error_serie.connect(self._al_error_serie)
        self.hilo_serie.finished.connect(self._al_cerrar_hilo)

        self.btn_conectar.setEnabled(False)
        self.btn_detener.setEnabled(True)
        self.hilo_serie.start()

    def detener_recepcion(self):
        if self.hilo_serie is not None and self.hilo_serie.isRunning():
            self.hilo_serie.requestInterruption()
            self.hilo_serie.wait(1500)
        self.procesar_texto_crudo()

    def _al_recibir_datos(self, texto):
        self.bytes_totales += len(texto)
        self.txt_crudo.moveCursor(self.txt_crudo.textCursor().End)
        self.txt_crudo.insertPlainText(texto)
        self.lbl_estado.setText(f"Recibiendo datos RS-232... ({self.bytes_totales} caracteres acumulados)")

    def _al_error_serie(self, msg):
        QMessageBox.critical(self, "Error de Puerto Serie", f"No se pudo abrir o leer el puerto COM:\n{msg}")

    def _al_cerrar_hilo(self):
        self.btn_conectar.setEnabled(True)
        self.btn_detener.setEnabled(False)

    def abrir_archivo_crudo(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir archivo crudo de Estación Total",
            "",
            "Archivos de datos (*.txt *.dat *.sdr *.raw *.csv);;Todos (*.*)"
        )
        if not ruta:
            return
        try:
            with open(ruta, "r", encoding="latin-1", errors="replace") as f:
                contenido = f.read()
            self.txt_crudo.setPlainText(contenido)
            self.txt_proyecto.setText(os.path.splitext(os.path.basename(ruta))[0])
            self.procesar_texto_crudo()
            self.lbl_estado.setText(f"Archivo cargado: {ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error al abrir", f"No se pudo leer el archivo:\n{e}")

    def procesar_texto_crudo(self):
        texto = self.txt_crudo.toPlainText()
        self.puntos_todos = parsear_datos_ruide(texto)

        codigos = sorted({p['codigo'] for p in self.puntos_todos}, key=clave_orden_natural)
        self.cmb_filtro_codigo.blockSignals(True)
        self.cmb_filtro_codigo.clear()
        self.cmb_filtro_codigo.addItem("TODOS")
        self.cmb_filtro_codigo.addItems(codigos)
        self.cmb_filtro_codigo.blockSignals(False)

        self.actualizar_tabla()

    def _obtener_puntos_filtrados_ordenados(self):
        filtro = self.cmb_filtro_codigo.currentText()
        lista = [p for p in self.puntos_todos if filtro == "TODOS" or p['codigo'] == filtro]
        modo_orden = self.cmb_orden.currentIndex()
        if modo_orden == 0:
            lista.sort(key=lambda p: clave_orden_natural(p['punto']))
        elif modo_orden == 1:
            lista.sort(key=lambda p: (clave_orden_natural(p['codigo']), clave_orden_natural(p['punto'])))
        return lista

    def actualizar_tabla(self):
        lista = self._obtener_puntos_filtrados_ordenados()
        self.tabla_puntos.setRowCount(len(lista))
        for fila_idx, p in enumerate(lista):
            vals = [
                p['punto'], p['codigo'],
                f"{p['este']:.4f}", f"{p['norte']:.4f}", f"{p['cota']:.4f}",
                p['formato']
            ]
            for col_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if col_idx in (2, 3, 4):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabla_puntos.setItem(fila_idx, col_idx, item)

        if lista:
            e_min, e_max = min(p['este'] for p in lista), max(p['este'] for p in lista)
            n_min, n_max = min(p['norte'] for p in lista), max(p['norte'] for p in lista)
            z_min, z_max = min(p['cota'] for p in lista), max(p['cota'] for p in lista)
            cods = len({p['codigo'] for p in lista})
            self.lbl_resumen.setText(
                f"Puntos: {len(lista)} | Códigos: {cods} | "
                f"E: [{e_min:.2f}, {e_max:.2f}] | N: [{n_min:.2f}, {n_max:.2f}] | Z: [{z_min:.2f}, {z_max:.2f}]"
            )
        else:
            self.lbl_resumen.setText("Puntos procesados: 0")

    def eliminar_duplicados(self):
        if not self.puntos_todos:
            return
        vistos = {}
        for p in self.puntos_todos:
            vistos[p['punto'].strip().upper()] = p  # Conserva la última medición del punto
        eliminados = len(self.puntos_todos) - len(vistos)
        self.puntos_todos = list(vistos.values())
        self.actualizar_tabla()
        QMessageBox.information(
            self,
            "Depuración de Duplicados",
            f"Se eliminaron {eliminados} registro(s) duplicado(s) (conservando la última lectura por punto)."
        )

    def limpiar_todo(self):
        self.txt_crudo.clear()
        self.puntos_todos = []
        self.bytes_totales = 0
        self.actualizar_tabla()
        self.lbl_estado.setText("Área limpiada.")

    def guardar_paquete_organizado(self):
        lista = self._obtener_puntos_filtrados_ordenados()
        if not lista:
            QMessageBox.warning(self, "Sin puntos", "No hay puntos procesados para guardar.")
            return

        carpeta_base = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta destino para guardar los datos")
        if not carpeta_base:
            return

        nombre_proy = re.sub(r'[^A-Za-z0-9_\-]', '_', self.txt_proyecto.text().strip() or f"RUIDE_{datetime.now().strftime('%Y%m%d')}")
        carpeta_salida = os.path.join(carpeta_base, nombre_proy)
        os.makedirs(carpeta_salida, exist_ok=True)

        ruta_txt = os.path.join(carpeta_salida, f"{nombre_proy}_crudo.txt")
        ruta_csv = os.path.join(carpeta_salida, f"{nombre_proy}_organizado.csv")
        ruta_dxf = os.path.join(carpeta_salida, f"{nombre_proy}_puntos_3d.dxf")

        try:
            # 1) Respaldo íntegro crudo
            with open(ruta_txt, "w", encoding="utf-8") as f_txt:
                f_txt.write(self.txt_crudo.toPlainText())

            # 2) CSV organizado (Excel / QGIS)
            with open(ruta_csv, "w", newline="", encoding="utf-8") as f_csv:
                w = csv.writer(f_csv, delimiter=";")
                w.writerow(["Punto", "Codigo", "Este", "Norte", "Cota"])
                for p in lista:
                    w.writerow([p['punto'], p['codigo'], f"{p['este']:.4f}", f"{p['norte']:.4f}", f"{p['cota']:.4f}"])

            # 3) DXF 3D por capas de código (AutoCAD / Civil 3D / Vectorworks)
            escribir_dxf_puntos_3d(ruta_dxf, lista, altura_texto=0.5)

            self.lbl_estado.setText(f"Paquete guardado en: {carpeta_salida}")
            QMessageBox.information(
                self,
                "Guardado Exitoso",
                f"Datos organizados y guardados en:\n{carpeta_salida}\n\n"
                f"• Crudo: {os.path.basename(ruta_txt)}\n"
                f"• Tabla Excel/QGIS: {os.path.basename(ruta_csv)} ({len(lista)} puntos)\n"
                f"• Plano CAD 3D: {os.path.basename(ruta_dxf)}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al guardar", f"No se pudo guardar el paquete:\n{e}")

    def closeEvent(self, event):
        if self.hilo_serie is not None and self.hilo_serie.isRunning():
            self.hilo_serie.requestInterruption()
            self.hilo_serie.wait(1500)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ventana = VentanaDescargaRuide()
    ventana.show()
    sys.exit(app.exec_())
