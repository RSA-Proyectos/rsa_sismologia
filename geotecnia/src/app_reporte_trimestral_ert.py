"""
================================================================================
Aplicación: app_reporte_trimestral_ert.py
Propósito:  Módulo independiente para ensamblar el Informe Periódico /
            Trimestral de monitoreo geoeléctrico (estilo Presa de Labrado RSA),
            seleccionando campañas individuales ya invertidas, generando el
            paquete estructurado para el agente calibrado (etapa intermedia)
            y compilando el PDF multipágina con ReportLab.
UI Base:    geotecnia/src/ui/app_reporte_trimestral_ert.ui (editable en Qt Designer)
================================================================================
"""

import json
from pathlib import Path
import sys
from typing import Dict, List

from PyQt5 import uic
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QTableWidgetItem,
)

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_UI = RUTA_SRC / "ui" / "app_reporte_trimestral_ert.ui"
RUTA_CAMPANAS = RUTA_GEOTECNIA / "datos" / "resistividad" / "campanas"
RUTA_INFORMES = RUTA_GEOTECNIA / "datos" / "resistividad" / "informes_trimestrales"

if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from generador_informe_trimestral_ert import generar_informe_trimestral_pdf
from gestor_campanas_ert import (
    cargar_campana_reporte,
    generar_paquete_para_agente,
    obtener_ruta_campanas,
    obtener_ruta_informes,
    parsear_respuesta_agente,
)

RUTA_CAMPANAS = obtener_ruta_campanas()
RUTA_INFORMES = obtener_ruta_informes()
RUTA_CAMPANAS = obtener_ruta_campanas()
RUTA_INFORMES = obtener_ruta_informes()


class VentanaReporteTrimestralERT(QMainWindow):
    """Ventana del Módulo de Reportes Trimestrales / Acumulados ERT."""

    def __init__(self, parent=None):
        super().__init__(parent)
        uic.loadUi(str(RUTA_UI), self)

        self.campanas: List[Dict[str, object]] = []
        self._inicializar_tabla()
        self._conectar_seniales()
        self.barra_estado.showMessage(
            "Listo. Agregue las campañas individuales (campana.json) que integrarán este informe."
        )

    def _inicializar_tabla(self) -> None:
        self.tabla_campanas.setColumnCount(6)
        self.tabla_campanas.setHorizontalHeaderLabels(
            ["Literal", "Fecha", "Archivo .dat", "Dim.", "Error (%)", "Prof. Máx. (m)"]
        )
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tabla_campanas.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.tabla_campanas.setAlternatingRowColors(True)

    def _conectar_seniales(self) -> None:
        self.btn_agregar_campanas.clicked.connect(self.agregar_campanas)
        self.btn_subir_campana.clicked.connect(self.subir_campana)
        self.btn_bajar_campana.clicked.connect(self.bajar_campana)
        self.btn_quitar_campana.clicked.connect(self.quitar_campana)
        self.btn_buscar_trayectoria.clicked.connect(self.buscar_trayectoria)
        self.btn_buscar_niveles.clicked.connect(self.buscar_niveles)

        self.btn_generar_paquete_agente.clicked.connect(self.generar_paquete_agente)
        self.btn_importar_respuesta_agente.clicked.connect(self.importar_respuesta_agente)
        self.btn_aplicar_respuesta_agente.clicked.connect(self.aplicar_respuesta_agente)

        self.btn_guardar_borrador.clicked.connect(self.guardar_borrador)
        self.btn_cargar_borrador.clicked.connect(self.cargar_borrador)
        self.btn_generar_pdf_trimestral.clicked.connect(self.generar_pdf)

    def _refrescar_tabla(self) -> None:
        self.tabla_campanas.setRowCount(len(self.campanas))
        for i, c in enumerate(self.campanas):
            vals = [
                f"{chr(ord('a') + i)})",
                str(c.get("fecha_texto", c.get("fecha", ""))),
                str(c.get("archivo_dat", "")),
                str(c.get("dimension", "2D")),
                f"{float(c.get('error_rms_pct', 0.0)):.2f} %",
                f"{float(c.get('profundidad_max_m', 0.0)):.1f}",
            ]
            for col, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if col != 2:
                    it.setTextAlignment(Qt.AlignCenter)
                self.tabla_campanas.setItem(i, col, it)

    def agregar_campanas(self) -> None:
        RUTA_CAMPANAS.mkdir(parents=True, exist_ok=True)
        rutas, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar campañas guardadas (campana.json)",
            str(RUTA_CAMPANAS),
            "Fichas de Campaña ERT (campana.json *.json);;Todos los archivos (*.*)",
        )
        if not rutas:
            return
        agregadas = 0
        for r in sorted(rutas):
            try:
                datos = cargar_campana_reporte(r)
                self.campanas.append(datos)
                agregadas += 1
            except Exception as e:
                QMessageBox.warning(self, "Error leyendo campaña", f"No se pudo leer {Path(r).name}:\n{e}")
        # Ordenar cronológicamente por fecha ISO
        self.campanas.sort(key=lambda c: str(c.get("fecha", "")))
        self._refrescar_tabla()
        self.barra_estado.showMessage(f"Campañas cargadas: {len(self.campanas)} (+{agregadas}).")

    def subir_campana(self) -> None:
        fila = self.tabla_campanas.currentRow()
        if fila > 0:
            self.campanas[fila - 1], self.campanas[fila] = self.campanas[fila], self.campanas[fila - 1]
            self._refrescar_tabla()
            self.tabla_campanas.selectRow(fila - 1)

    def bajar_campana(self) -> None:
        fila = self.tabla_campanas.currentRow()
        if 0 <= fila < len(self.campanas) - 1:
            self.campanas[fila + 1], self.campanas[fila] = self.campanas[fila], self.campanas[fila + 1]
            self._refrescar_tabla()
            self.tabla_campanas.selectRow(fila + 1)

    def quitar_campana(self) -> None:
        fila = self.tabla_campanas.currentRow()
        if 0 <= fila < len(self.campanas):
            self.campanas.pop(fila)
            self._refrescar_tabla()

    def buscar_trayectoria(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar Imagen de Trayectoria (Figura 1)",
            str(RUTA_GEOTECNIA / "datos" / "resistividad"),
            "Imágenes (*.png *.jpg *.jpeg *.bmp);;Todos los archivos (*.*)",
        )
        if ruta:
            self.txt_ruta_trayectoria.setText(ruta)

    def buscar_niveles(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar CSV de Niveles del Embalse (fecha;nivel_m)",
            str(RUTA_GEOTECNIA / "datos" / "resistividad"),
            "CSV / TXT (*.csv *.txt);;Todos los archivos (*.*)",
        )
        if ruta:
            self.txt_ruta_niveles.setText(ruta)

    def _recoger_metadatos(self) -> Dict[str, str]:
        return {
            "titulo": self.txt_titulo_informe.text().strip(),
            "proyecto": self.txt_proyecto.text().strip(),
            "periodo": self.txt_periodo.text().strip(),
            "equipo": self.txt_equipo.text().strip(),
            "arreglo_resumen": self.txt_arreglo_resumen.text().strip(),
        }

    def _recoger_textos(self) -> Dict[str, str]:
        return {
            "nota_alcance": self.txt_sec1_alcance.toPlainText().strip(),
            "comportamiento_embalse": self.txt_sec2_embalse.toPlainText().strip(),
            "analisis_capas": self.txt_sec4_capas.toPlainText().strip(),
            "comparacion_historico": self.txt_sec5_historico.toPlainText().strip(),
            "conclusiones_recomendaciones": self.txt_sec6_conclusiones.toPlainText().strip(),
        }

    def _cargar_textos_ui(self, textos: Dict[str, str]) -> None:
        if textos.get("nota_alcance"):
            self.txt_sec1_alcance.setPlainText(textos["nota_alcance"])
        if textos.get("comportamiento_embalse"):
            self.txt_sec2_embalse.setPlainText(textos["comportamiento_embalse"])
        if textos.get("analisis_capas"):
            self.txt_sec4_capas.setPlainText(textos["analisis_capas"])
        if textos.get("comparacion_historico"):
            self.txt_sec5_historico.setPlainText(textos["comparacion_historico"])
        if textos.get("conclusiones_recomendaciones"):
            self.txt_sec6_conclusiones.setPlainText(textos["conclusiones_recomendaciones"])

    # =========================================================================
    # ETAPA INTERMEDIA: PUENTE CON EL AGENTE CALIBRADO
    # =========================================================================

    def generar_paquete_agente(self) -> None:
        if not self.campanas:
            QMessageBox.warning(
                self,
                "Sin campañas",
                "Primero agregue al menos una campaña (campana.json) en la pestaña 1.",
            )
            return
        ruta_niv = self.txt_ruta_niveles.text().strip()
        resumen_emb = {
            "tiene_datos": bool(ruta_niv and Path(ruta_niv).is_file()),
            "archivo_niveles": ruta_niv,
            "resumen_texto": (
                f"Registros instrumentales cargados desde {Path(ruta_niv).name}"
                if ruta_niv
                else "No se proporcionaron registros instrumentales; realizar inferencia estacional."
            ),
        }
        texto_md, ruta_md, ruta_json = generar_paquete_para_agente(
            campanas=self.campanas,
            metadatos_informe=self._recoger_metadatos(),
            resumen_embalse=resumen_emb,
        )
        self.txt_paquete_agente.setPlainText(texto_md)
        QApplication.clipboard().setText(texto_md)
        self.barra_estado.showMessage(
            f"Paquete copiado al portapapeles y guardado en {ruta_md.name}."
        )
        QMessageBox.information(
            self,
            "Paquete Listo para el Agente",
            f"El paquete estructurado se copió al portapapeles y se guardó en:\n{ruta_md}\n\n"
            f"Pégalo en tu agente calibrado, copia su respuesta JSON aquí y presiona "
            f"'Aplicar Interpretación al Informe'.",
        )

    def importar_respuesta_agente(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar respuesta del agente (.json / .txt / .md)",
            str(RUTA_CAMPANAS),
            "JSON / Texto (*.json *.txt *.md);;Todos los archivos (*.*)",
        )
        if not ruta:
            return
        try:
            contenido = Path(ruta).read_text(encoding="utf-8", errors="replace")
            self.txt_respuesta_agente.setPlainText(contenido)
            self.aplicar_respuesta_agente()
        except Exception as e:
            QMessageBox.critical(self, "Error importando respuesta", str(e))

    def aplicar_respuesta_agente(self) -> None:
        bruto = self.txt_respuesta_agente.toPlainText().strip()
        if not bruto:
            QMessageBox.warning(self, "Sin respuesta", "Pegue primero la respuesta de su agente calibrado.")
            return
        secciones = parsear_respuesta_agente(bruto)
        self._cargar_textos_ui(secciones)
        n_llenas = sum(1 for v in secciones.values() if v.strip())
        self.tabs_reporte.setCurrentIndex(2)
        self.barra_estado.showMessage(f"Interpretación aplicada: {n_llenas}/5 secciones cargadas para revisión.")
        QMessageBox.information(
            self,
            "Interpretación Aplicada",
            f"Se cargaron {n_llenas} de 5 secciones en la pestaña '3. Textos del Informe'.\n"
            f"Revísalas y presiona 'Generar Informe Trimestral PDF (RSA)'.",
        )

    # =========================================================================
    # BORRADORES Y GENERACIÓN FINAL PDF
    # =========================================================================

    def guardar_borrador(self) -> None:
        RUTA_INFORMES.mkdir(parents=True, exist_ok=True)
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar borrador del informe trimestral",
            str(RUTA_INFORMES / "borrador_informe_trimestral.json"),
            "Borrador JSON (*.json)",
        )
        if not ruta:
            return
        estado = {
            "metadatos": self._recoger_metadatos(),
            "rutas_campanas": [c.get("_ruta_json", "") for c in self.campanas],
            "ruta_trayectoria": self.txt_ruta_trayectoria.text().strip(),
            "ruta_niveles": self.txt_ruta_niveles.text().strip(),
            "incluir_fig3": self.chk_incluir_fig3.isChecked(),
            "incluir_fig4": self.chk_incluir_fig4.isChecked(),
            "incluir_fig5_tl": self.chk_incluir_fig5_tl.isChecked(),
            "textos": self._recoger_textos(),
        }
        Path(ruta).write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")
        self.barra_estado.showMessage(f"Borrador guardado en: {ruta}")

    def cargar_borrador(self) -> None:
        RUTA_INFORMES.mkdir(parents=True, exist_ok=True)
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar borrador del informe trimestral",
            str(RUTA_INFORMES),
            "Borrador JSON (*.json)",
        )
        if not ruta:
            return
        try:
            est = json.loads(Path(ruta).read_text(encoding="utf-8"))
            meta = est.get("metadatos", {})
            self.txt_titulo_informe.setText(meta.get("titulo", ""))
            self.txt_proyecto.setText(meta.get("proyecto", ""))
            self.txt_periodo.setText(meta.get("periodo", ""))
            self.txt_equipo.setText(meta.get("equipo", "Syscal Pro"))
            self.txt_arreglo_resumen.setText(meta.get("arreglo_resumen", ""))
            self.txt_ruta_trayectoria.setText(est.get("ruta_trayectoria", ""))
            self.txt_ruta_niveles.setText(est.get("ruta_niveles", ""))
            self.chk_incluir_fig3.setChecked(bool(est.get("incluir_fig3", True)))
            self.chk_incluir_fig4.setChecked(bool(est.get("incluir_fig4", True)))
            self.chk_incluir_fig5_tl.setChecked(bool(est.get("incluir_fig5_tl", True)))
            self._cargar_textos_ui(est.get("textos", {}))
            self.campanas = []
            for rc in est.get("rutas_campanas", []):
                if rc and Path(rc).is_file():
                    self.campanas.append(cargar_campana_reporte(rc))
            self._refrescar_tabla()
            self.barra_estado.showMessage(f"Borrador cargado: {Path(ruta).name}")
        except Exception as e:
            QMessageBox.critical(self, "Error cargando borrador", str(e))

    def generar_pdf(self) -> None:
        if not self.campanas:
            QMessageBox.warning(
                self,
                "Sin campañas",
                "Agregue al menos una campaña (campana.json) antes de generar el informe PDF.",
            )
            return
        RUTA_INFORMES.mkdir(parents=True, exist_ok=True)
        sugerido = RUTA_INFORMES / "Informe_Geoelectrico_Trimestral_RSA.pdf"
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Informe Trimestral PDF (RSA)",
            str(sugerido),
            "Documento PDF (*.pdf)",
        )
        if not ruta:
            return
        try:
            ruta_ok = generar_informe_trimestral_pdf(
                ruta_pdf=ruta,
                metadatos_informe=self._recoger_metadatos(),
                campanas=self.campanas,
                textos_agente=self._recoger_textos(),
                ruta_imagen_trayectoria=self.txt_ruta_trayectoria.text().strip() or None,
                ruta_csv_niveles=self.txt_ruta_niveles.text().strip() or None,
                incluir_fig3_aparentes=self.chk_incluir_fig3.isChecked(),
                incluir_fig4_inversiones=self.chk_incluir_fig4.isChecked(),
                incluir_fig5_timelapse=self.chk_incluir_fig5_tl.isChecked(),
            )
            self.barra_estado.showMessage(f"Informe Trimestral PDF generado: {ruta_ok}")
            QMessageBox.information(
                self,
                "Informe Trimestral Generado",
                f"El informe PDF multipágina se generó correctamente en:\n{ruta_ok}",
            )
        except Exception as e:
            QMessageBox.critical(self, "Error generando Informe PDF", str(e))


def main() -> None:
    app = QApplication(sys.argv)
    ventana = VentanaReporteTrimestralERT()
    ventana.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
