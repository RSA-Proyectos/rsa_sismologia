
from datetime import datetime
import numpy as np
from obspy import read
from PyQt5.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5 import uic
import os
import obspy

try:
    from librerias.metodos_rsa import parametros_estaciones
    from librerias.metodos_gestion import obtener_directorios
    from librerias.metodos_sismicos import diezmar_senal
    from librerias.rsa_caudales_cha2 import calcular_prediccion_cha2
except ImportError:
    from metodos_rsa import parametros_estaciones
    from metodos_gestion import obtener_directorios
    from metodos_sismicos import diezmar_senal
    from rsa_caudales_cha2 import calcular_prediccion_cha2
import json
from PyQt5.QtCore import pyqtSignal
class CustomScrollArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
    
    def wheelEvent(self, event):
        # Verificar si la tecla Shift está presionada
        if event.modifiers() == Qt.ShiftModifier:
            # Desplazamiento horizontal cuando Shift está presionado
            delta = event.angleDelta().y()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta)
        else:
            # Desplazamiento vertical por defecto
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - event.angleDelta().y())


import gc

class Marcar_evento(QWidget):
    cerrado = pyqtSignal()  # señal que se emite al cerrar

    def __getattr__(self, name):
        """Delegación transparente de atributos y widgets hacia la interfaz cargada"""
        if 'ui' in self.__dict__ and hasattr(self.ui, name):
            return getattr(self.ui, name)
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

    def __init__(self, archivo, directorio_trabajo, responsable, periodo, parent=None):
        super().__init__(parent)
        print("Entrando a subprograma marcar eventos")

        self.directorio_trabajo = directorio_trabajo
        self.archivo = archivo
        self.responsable = responsable
        self.periodo = periodo
        self.setWindowTitle("MARCADO DE EVENTOS")

        self.archivos_mseed = []
        self.mapa_estaciones = parametros_estaciones()
        self.marcas = []
        self.estacion_actual = ""
        self.prediccion_cha2 = None

        # Configurar layout principal horizontal
        layout_principal = QHBoxLayout(self)
        layout_principal.setContentsMargins(5, 5, 5, 5)

        # Panel izquierdo: Cargar interfaz .ui directamente
        RAIZ_PROYECTO = os.path.dirname(os.path.abspath(__file__))
        RAIZ_PROYECTO = os.path.join(RAIZ_PROYECTO, "..")
        ruta_ui = os.path.abspath(os.path.join(RAIZ_PROYECTO, "ui", 'marcar_eventos.ui'))
        self.ui = uic.loadUi(ruta_ui)
        self.ui.setFixedWidth(260)
        layout_principal.addWidget(self.ui)

        # Panel derecho: Barra compacta de vigilancia CHA2 + Visor en Scroll Area
        panel_derecho = QWidget(self)
        layout_derecho = QVBoxLayout(panel_derecho)
        layout_derecho.setContentsMargins(0, 0, 0, 0)
        layout_derecho.setSpacing(4)

        barra_cha2 = QHBoxLayout()
        barra_cha2.setContentsMargins(4, 2, 4, 2)
        barra_cha2.setSpacing(8)
        self.lbl_alerta_cha2 = QLabel("CHA2: sin datos de caudales.csv", self)
        self.lbl_alerta_cha2.setStyleSheet(
            "background-color: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; "
            "border-radius: 4px; padding: 3px 8px; font-size: 9pt; font-weight: bold;"
        )
        self.chk_guia_cha2 = QCheckBox("Guía CHA2", self)
        self.chk_guia_cha2.setChecked(True)
        self.chk_guia_cha2.setToolTip("Muestra u oculta la proyección esperada de bombeo sobre las líneas de 6 min de CHA2.")
        self.chk_guia_cha2.stateChanged.connect(self.procesar_y_graficar)
        self.btn_ir_cha2 = QPushButton("Ir a CHA2", self)
        self.btn_ir_cha2.setFixedHeight(26)
        self.btn_ir_cha2.setToolTip("Selecciona la estación CHA2 y salta al bloque de 2 h del ciclo esperado.")
        self.btn_ir_cha2.clicked.connect(self.ir_a_ciclo_cha2)
        barra_cha2.addWidget(self.lbl_alerta_cha2, 1)
        barra_cha2.addWidget(self.chk_guia_cha2)
        barra_cha2.addWidget(self.btn_ir_cha2)
        layout_derecho.addLayout(barra_cha2)

        self.figura = Figure(figsize=(72, 6), dpi=100)
        self.canvas = FigureCanvas(self.figura)
        self.scroll_area = CustomScrollArea()
        self.scroll_area.setWidget(self.canvas)
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout_derecho.addWidget(self.scroll_area, 1)
        layout_principal.addWidget(panel_derecho, 4)

        # Conectar los botones a funciones
        self.btn_anterior.clicked.connect(lambda: self.navegar_segmento(-1))
        self.btn_siguiente.clicked.connect(lambda: self.navegar_segmento(1))
        self.btn_increase_amp.clicked.connect(lambda: self.ajustar_amplitud(2.0))
        self.btn_decrease_amp.clicked.connect(lambda: self.ajustar_amplitud(0.5))
        self.boton_salir.clicked.connect(self.salir)
        self.lista_mseed.itemClicked.connect(self.seleccionar_grafico_mseed)
        self.scroll_area.horizontalScrollBar().valueChanged.connect(self.actualizar_hora)
        self.barra_horas.valueChanged.connect(self.cambiar_periodo_por_barra)

        self.stream = None
        self.segmento_actual = self._segmento_inicial_por_periodo(self.periodo)
        self.amplitude_factor = 1.0

        # Guardar el estado de la posición actual posicionada al inicio del período activo
        self.posicion_segmento_guardada = self.segmento_actual
        self.posicion_scroll_guardada = 0
        # Conectar el evento de clic del ratón
        self.canvas.mpl_connect('button_press_event', self.marcar_o_borrar_cruz)
        # Inicializar la interfaz
        self.cambio_de_fecha()

    @staticmethod
    def _segmento_inicial_por_periodo(periodo: str) -> int:
        """
        Retorna el índice del segmento de 2 horas correspondiente al inicio del
        período que se está procesando:
          - '00:00 - 12:00' o 'Todo el día' -> segmento 0 (00:00 a 02:00)
          - '12:00 - 18:00'                 -> segmento 6 (12:00 a 14:00)
          - '18:00 - 24:00'                 -> segmento 9 (18:00 a 20:00)
        """
        p = (periodo or "").strip()
        if p == "12:00 - 18:00":
            return 6
        if p == "18:00 - 24:00":
            return 9
        return 0


    def procesar_y_graficar(self):
        if not self.stream:
            return
        self.figura.clear()
        self.ax = self.figura.add_subplot(111)  # Save the axes as an attribute
        self.graficar_segmento()
        self.graficar_marcas()
        duracion_segmento = 2 * 3600  # 2 horas en segundos
        duracion_linea = 6 * 60  # 6 minutos en segundos
        self.inicio_segmento = self.stream[0].stats.starttime + self.segmento_actual * duracion_segmento
        # Calculamos el tiempo de finalización, considerando que puede ser menor al segmento completo
        fin_segmento = min(self.inicio_segmento + duracion_segmento, self.stream[0].stats.endtime)
        segmento = self.stream[0].slice(starttime=self.inicio_segmento, endtime=fin_segmento)
        segmento.detrend(type='constant')
        # Calculamos el número de líneas basado en la duración real del segmento
        duracion_segmento_real = fin_segmento - self.inicio_segmento
        num_lineas = int(duracion_segmento_real / duracion_linea)
        y_offset = 0
        for j in range(num_lineas):
            t_linea_inicio = self.inicio_segmento + j * duracion_linea
            t_linea_fin = t_linea_inicio + duracion_linea
            linea = segmento.slice(starttime=t_linea_inicio, endtime=t_linea_fin)
            tiempo = np.linspace(0, duracion_linea, len(linea.data)) / 60  # Tiempo en minutos
            self.ax.plot(tiempo, linea.data * self.amplitude_factor + y_offset, 'k-', linewidth=0.5)  # Línea continua más fina
            y_offset -= 2000  # Ajuste vertical entre líneas
        self.ax.set_xlim(0, 6)  # Eje X muestra 6 minutos en total
        self.ax.set_ylim(-2000 * num_lineas, 2000)
        self.ax.set_yticks([])
        self.ax.set_xticks([])  # Eliminar marcas de tiempo en el eje x
        self.ax.set_yticklabels([])  # Eliminar etiquetas del eje y
        self._dibujar_guia_cha2(fin_segmento, num_lineas)
        for t in self.marcas:
            if t > self.inicio_segmento and t < fin_segmento:
                tiempo_relativo = (t - self.inicio_segmento)  # Convertir a segundos
                num_linea = int(tiempo_relativo / 360)
                x = (tiempo_relativo - (num_linea) * 360) / 60
                y = -2000 * num_linea
                if self._es_marca_control_cha2(t):
                    self.ax.plot(x, y, marker='+', color='#16A34A', markersize=30, mew=3, alpha=0.9, zorder=5)
                else:
                    self.ax.plot(x, y, 'r+', markersize=30, mew=3, alpha=0.8, zorder=5)
        # Ajustar para ocupar todo el espacio
        self.figura.tight_layout(pad=0)
        # Calcular el ancho total de la figura en píxeles
        total_width = self.figura.get_figwidth() * self.figura.dpi
        # Fijar el tamaño del canvas usando el ancho total calculado
        self.canvas.setFixedSize(int(total_width), self.canvas.height())
        self.canvas.draw()
        # Ancho visible, definiendo cuánto mostrar a la vez (ejemplo: 1 minuto de los 6)
        visible_width = self.scroll_area.viewport().width()  # Match the viewport width
        # Establecer el paso de la barra de desplazamiento en base al ancho visible
        self.scroll_area.horizontalScrollBar().setPageStep(int(visible_width))
        # Establecer el rango de desplazamiento para cubrir todo el gráfico
        self.scroll_area.horizontalScrollBar().setRange(0, int(total_width - visible_width))
        # Restaurar la posición del scrollbar si se ha guardado
        self.scroll_area.horizontalScrollBar().setValue(self.posicion_scroll_guardada)
        # Actualizar el label_1 con el período de 2 horas actual
        start_hour = self.inicio_segmento.hour
        end_hour = (start_hour + 2) % 24
        self.label_1.setText(f"Período de {start_hour:02d}:00 a {end_hour:02d}:00")
        # Actualizar la barra de horas sin disparar recursivamente valueChanged
        self.barra_horas.blockSignals(True)
        self.barra_horas.setValue(self.segmento_actual)
        self.barra_horas.blockSignals(False)
        self.actualizar_hora(0)  # Inicializar la hora

    def graficar_segmento(self):
        duracion_segmento = 2 * 3600
        duracion_linea = 6 * 60
        self.inicio_segmento = self.stream[0].stats.starttime + self.segmento_actual * duracion_segmento
        fin_segmento = self.inicio_segmento + duracion_segmento
        segmento = self.stream[0].slice(starttime=self.inicio_segmento, endtime=fin_segmento)
        segmento.detrend(type='constant')
        num_lineas = int(duracion_segmento / duracion_linea)
        y_offset = 0
        for j in range(num_lineas):
            t_linea_inicio = self.inicio_segmento + j * duracion_linea
            t_linea_fin = t_linea_inicio + duracion_linea
            linea = segmento.slice(starttime=t_linea_inicio, endtime=t_linea_fin)
            tiempo = np.linspace(0, duracion_linea, len(linea.data)) / 60
            self.ax.plot(tiempo, linea.data * self.amplitude_factor + y_offset, 'k-', linewidth=0.5)
            y_offset -= 2000
        self.ax.set_xlim(0, 6)
        self.ax.set_ylim(-2000 * num_lineas, 2000)
        self.ax.set_yticks([])
        self.ax.set_xticks([])
        self.ax.set_yticklabels([])

    def actualizar_hora(self, valor):
        total_width = self.figura.get_figwidth() * self.figura.dpi
        tiempo_total = 2 * 3600  # 2 horas en segundos
        tiempo_relativo = (valor / total_width) * tiempo_total
        tiempo_absoluto = self.inicio_segmento + tiempo_relativo
        self.label_1.setText(f"Período de {self.inicio_segmento.hour:02d}:00 a {(self.inicio_segmento.hour + 2) % 24:02d}:00")

 
    def marcar_o_borrar_cruz(self, event):
        if event.inaxes == self.ax:
            # Obtener las coordenadas del clic
            x = event.xdata  # Tiempo en minutos mostrado en el eje X
            y = event.ydata  # Valor del eje Y donde se hizo clic
            num_linea = round(y / -2000)  # Calcula el número de línea basado en el desplazamiento Y
            # Calcular el tiempo relativo a la duración total visible (6 minutos)
            tiempo_relativo = x * 60 + (num_linea) * 360  # Convertir minutos a segundos
            # Encuentra el tiempo absoluto desde el inicio del segmento
            tiempo_absoluto = self.inicio_segmento + tiempo_relativo
            # Buscar si ya existe una marca cercana a este punto
            for i, t in enumerate(self.marcas):
                # Calcular la diferencia de tiempo en segundos entre la marca guardada y el clic
                diferencia_tiempo = abs(t - tiempo_absoluto)
                if diferencia_tiempo < 2:  # Si la diferencia es menor a 2 segundos, borrar la marca
                    self.marcas.pop(i)
                    print(f"Cruz eliminada en: {t.isoformat()}")
                    # Borrar todas las líneas de cruces y redibujar desde self.marcas
                    self.borrar_y_redibujar_cruces()
                    return
            # Si no se encontró una marca para eliminar, agregar una nueva
            self.marcas.append(tiempo_absoluto)  # Guardar la nueva marca
            self.marcas.sort()
            print(f"Marca en: {tiempo_absoluto.isoformat()} (segundos: {tiempo_relativo}), Línea: {num_linea+1}")
            # Borrar todas las líneas de cruces y redibujar desde self.marcas
            self.borrar_y_redibujar_cruces()

    def borrar_y_redibujar_cruces(self):
        # Eliminar solo las cruces del gráfico
        #self.ax.lines = [line for line in self.ax.lines if line.get_marker() != '+']
        for line in self.ax.lines[:]:
            if line.get_marker() == '+':
                line.remove()
        
        # Graficar todas las marcas desde self.marcas
        self.graficar_marcas()
        # Redibujar el canvas
        self.canvas.draw()

    def _es_marca_control_cha2(self, utc_t) -> bool:
        """Retorna True si la marca `utc_t` corresponde (±2 min) a un CONTROL confirmado en DIA/caudales.csv."""
        if self.estacion_actual != "CHA2" or not self.prediccion_cha2:
            return False
        for dt_conf, _q_conf in self.prediccion_cha2.get("confirmados_dia", []):
            if abs(float(utc_t - obspy.UTCDateTime(dt_conf))) <= 120.0:
                return True
        return False

    def graficar_marcas(self):
        for t in self.marcas:
            if self.inicio_segmento <= t < self.inicio_segmento + 2 * 3600:
                tiempo_relativo = (t - self.inicio_segmento)
                num_linea = int(tiempo_relativo / 360)
                x = (tiempo_relativo - num_linea * 360) / 60
                y = -2000 * num_linea
                if self._es_marca_control_cha2(t):
                    self.ax.plot(x, y, marker='+', color='#16A34A', markersize=30, mew=3, alpha=0.9, zorder=5)
                else:
                    self.ax.plot(x, y, 'r+', markersize=30, mew=3, alpha=0.8, zorder=5)

    def navegar_segmento(self, direccion):
        # Cambiar el segmento actual
        self.segmento_actual += direccion
        duracion_segmento = 2 * 3600  # 2 horas en segundos
        # Recalcular el número máximo de segmentos, incluyendo el segmento incompleto
        total_duracion = self.stream[0].stats.endtime - self.stream[0].stats.starttime
        max_segmentos = int(np.ceil(total_duracion / duracion_segmento))
        self.segmento_actual = max(0, min(self.segmento_actual, max_segmentos - 1))
        # Actualizar el valor del scrollbar
        self.barra_horas.setValue(self.segmento_actual)
        # Reiniciar la barra de desplazamiento
        self.scroll_area.horizontalScrollBar().setValue(0)
        # Guardar la posición actual del scroll
        self.posicion_scroll_guardada = self.scroll_area.horizontalScrollBar().value()
        # Guardar la posición actual del segmento
        self.posicion_segmento_guardada = self.segmento_actual
        self.procesar_y_graficar()

    def cambiar_periodo_por_barra(self, valor):
        # Cambiar el segmento actual en función del scrollbar
        self.segmento_actual = valor
        # Guardar la posición actual del scroll
        self.posicion_scroll_guardada = self.scroll_area.horizontalScrollBar().value()
        # Guardar la posición actual del segmento
        self.posicion_segmento_guardada = self.segmento_actual
        self.procesar_y_graficar()

    def ajustar_amplitud(self, factor):
        self.amplitude_factor *= factor
        self.procesar_y_graficar()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'stream') and self.stream:
            self.procesar_y_graficar()

    def cambio_de_fecha(self):
        # Guardar las marcas del día actual antes de cambiar de fecha

        # Actualizar la fecha seleccionada
        self.directorios = obtener_directorios(self.archivo)
        # Filtrar y listar archivos MSEED en el directorio
        if os.path.exists(self.directorios['Directorio_registros']):
            self.archivos_mseed = [f for f in os.listdir(self.directorios['Directorio_registros']) if f.endswith('mseed')]
        else:
            self.archivos_mseed =[]
        # Ordenar los archivos MSEED según el orden de las estaciones
        estaciones = self.mapa_estaciones['CODIGO']
        imprimir_plt = self.mapa_estaciones['HAB_CANAL']
        # Crear una lista para almacenar archivos MSEED junto con su posición de orden
        archivos_con_posicion = []
        for archivo in self.archivos_mseed:
            if archivo[:4] in estaciones:
                posicion = estaciones.index(archivo[:4])
                if imprimir_plt[posicion] == '1':
                    archivos_con_posicion.append((archivo, posicion))
        # Ordenar la lista de archivos MSEED por la posición de la estación
        archivos_con_posicion.sort(key=lambda x: x[1])
        # Limpiar la lista MSEED en la interfaz y agregar los archivos ordenados
        self.lista_mseed.clear()
        self.marcas=[]
        for archivo, _ in archivos_con_posicion:
            self.lista_mseed.addItem(archivo)
        # Calcular proyección CHA2 antes del primer trazado
        self._actualizar_prediccion_cha2()
        # Si hay elementos en la lista, seleccionar el primero
        if self.lista_mseed.count() > 0:
            self.lista_mseed.setCurrentRow(0)
            self.seleccionar_grafico_mseed(self.lista_mseed.item(0))
        # Cargar marcas del nuevo día
        self.cargar_marcas()

    def _actualizar_prediccion_cha2(self):
        """Calcula la proyección de ciclos esperados de CHA2 para el día activo y actualiza la barra superior."""
        fecha_dia = None
        try:
            stem = os.path.splitext(os.path.basename(str(self.archivo)))[0]
            if len(stem) >= 8 and stem[:8].isdigit():
                fecha_dia = datetime.strptime(stem[:8], "%Y%m%d").date()
        except Exception:
            fecha_dia = None

        try:
            self.prediccion_cha2 = calcular_prediccion_cha2(self.directorio_trabajo, fecha_dia=fecha_dia)
        except Exception:
            self.prediccion_cha2 = None

        if not self.prediccion_cha2:
            self.lbl_alerta_cha2.setText("CHA2: sin historial en caudales.csv")
            self.lbl_alerta_cha2.setStyleSheet(
                "background-color: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; "
                "border-radius: 4px; padding: 3px 8px; font-size: 9pt;"
            )
            self.btn_ir_cha2.setEnabled(False)
            return

        p = self.prediccion_cha2
        q_ref = p["caudal_referencia"]
        dt_h = p["delta_t_horas"]
        proy = p["proyectados_dia"]
        conf = p["confirmados_dia"]
        estado = p["estado"]

        horas_proy = ", ".join(ev[0].strftime("%H:%M") for ev in proy) if proy else p["dt_esperado"].strftime("%Y-%m-%d %H:%M")
        txt_conf = f" | Confirmados hoy: {len(conf)}" if conf else ""
        if estado == "ALERTA_CRITICA":
            pref = f"⚠ ALERTA CHA2 ({p['horas_transcurridas']} h sin bombeo)"
            estilo = (
                "background-color: #FEE2E2; color: #991B1B; border: 1px solid #EF4444; "
                "border-radius: 4px; padding: 3px 8px; font-size: 9pt; font-weight: bold;"
            )
        elif estado == "PENDIENTE":
            pref = f"◷ CHA2 pendiente ({p['horas_transcurridas']} h)"
            estilo = (
                "background-color: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; "
                "border-radius: 4px; padding: 3px 8px; font-size: 9pt; font-weight: bold;"
            )
        else:
            pref = "CHA2"
            estilo = (
                "background-color: #E0F2FE; color: #075985; border: 1px solid #38BDF8; "
                "border-radius: 4px; padding: 3px 8px; font-size: 9pt; font-weight: bold;"
            )

        self.lbl_alerta_cha2.setText(
            f"{pref} — Esperado: {horas_proy}  (Q ref: {q_ref} cm³/s · cada {dt_h} h){txt_conf}"
        )
        self.lbl_alerta_cha2.setStyleSheet(estilo)

        tiene_cha2 = any(
            self.lista_mseed.item(i).text().upper().startswith("CHA2")
            for i in range(self.lista_mseed.count())
        )
        self.btn_ir_cha2.setEnabled(tiene_cha2)

    def _dibujar_guia_cha2(self, fin_segmento, num_lineas):
        """
        Dibuja la proyección esperada y marcas confirmadas de CHA2 sobre las líneas
        paralelas de 6 min sin tapar la señal sísmica (detrás de la traza, alpha bajo).
        """
        if self.estacion_actual != "CHA2" or not self.chk_guia_cha2.isChecked():
            return
        if not self.prediccion_cha2 or num_lineas <= 0:
            return

        t0_seg = self.inicio_segmento
        dur_linea = 360.0

        # 1. Marcas confirmadas del día (en verde)
        for dt_conf, q_conf in self.prediccion_cha2.get("confirmados_dia", []):
            utc_c = obspy.UTCDateTime(dt_conf)
            if t0_seg <= utc_c < fin_segmento:
                rel = float(utc_c - t0_seg)
                j = int(rel // dur_linea)
                if 0 <= j < num_lineas:
                    x = (rel - j * dur_linea) / 60.0
                    y_off = -2000 * j
                    self.ax.plot([x, x], [y_off - 900, y_off + 900], color="#16A34A", linestyle="-", linewidth=1.4, alpha=0.85, zorder=2)
                    self.ax.text(
                        x, y_off + 920, f"✓ Q={q_conf} ({dt_conf:%H:%M})",
                        color="#15803D", fontsize=8, fontweight="bold", ha="center", va="bottom", zorder=4,
                    )

        # 2. Ciclos proyectados (banda tenue detrás de la señal + línea vertical punteada + flecha)
        for dt_esp, dt_min, dt_max in self.prediccion_cha2.get("proyectados_dia", []):
            utc_min = obspy.UTCDateTime(dt_min)
            utc_max = obspy.UTCDateTime(dt_max)
            utc_esp = obspy.UTCDateTime(dt_esp)

            # Sombreado muy tenue recortado a cada renglón de 6 min que intersecta la ventana
            if utc_max >= t0_seg and utc_min <= fin_segmento:
                for j in range(num_lineas):
                    l_ini = t0_seg + j * dur_linea
                    l_fin = l_ini + dur_linea
                    ov_ini = max(utc_min, l_ini)
                    ov_fin = min(utc_max, l_fin)
                    if ov_fin > ov_ini:
                        x0 = float(ov_ini - l_ini) / 60.0
                        x1 = float(ov_fin - l_ini) / 60.0
                        y_off = -2000 * j
                        self.ax.fill_between(
                            [x0, x1], y_off - 850, y_off + 850,
                            color="#F59E0B", alpha=0.14, linewidth=0, zorder=0,
                        )

            # Línea punteada y etiqueta en el instante proyectado exacto
            if t0_seg <= utc_esp < fin_segmento:
                rel = float(utc_esp - t0_seg)
                j = int(rel // dur_linea)
                if 0 <= j < num_lineas:
                    x = (rel - j * dur_linea) / 60.0
                    y_off = -2000 * j
                    self.ax.plot([x, x], [y_off - 900, y_off + 900], color="#D97706", linestyle="--", linewidth=1.3, alpha=0.9, zorder=2)
                    self.ax.text(
                        x, y_off + 920, f"▼ Q esp. {dt_esp:%H:%M}",
                        color="#B45309", fontsize=8.5, fontweight="bold", ha="center", va="bottom",
                        bbox=dict(boxstyle="round,pad=0.15", fc="#FEF3C7", ec="#F59E0B", alpha=0.9, lw=0.7),
                        zorder=4,
                    )

    def ir_a_ciclo_cha2(self):
        """Selecciona CHA2 en el listado y salta al bloque de 2 h del primer ciclo esperado del día."""
        idx_cha2 = -1
        for i in range(self.lista_mseed.count()):
            if self.lista_mseed.item(i).text().upper().startswith("CHA2"):
                idx_cha2 = i
                break
        if idx_cha2 < 0:
            return
        if self.prediccion_cha2 and self.prediccion_cha2.get("proyectados_dia"):
            dt_obj = self.prediccion_cha2["proyectados_dia"][0][0]
            self.posicion_segmento_guardada = int(dt_obj.hour // 2)
        self.lista_mseed.setCurrentRow(idx_cha2)
        self.seleccionar_grafico_mseed(self.lista_mseed.item(idx_cha2))

 
    def seleccionar_grafico_mseed(self, item):
        # Solo guardar marcas si ya hay un archivo MSEED cargado y marcas presentes
        if hasattr(self, 'archivo_mseed') and self.marcas:
            self.guardar_marcas()  
        # Guardar la posición actual del scrollbar del canvas antes de cargar un nuevo archivo
        self.posicion_scroll_guardada = self.scroll_area.horizontalScrollBar().value()
        texto_item = item.text()
        # Cargar el nuevo archivo MSEED y su contenido
        self.archivo_mseed = self.directorios['Directorio_registros'] + '/' + texto_item

        try:
            self.stream = read(self.archivo_mseed)
        except Exception as e:
            print(f"Error al cargar el archivo MSEED: {e}")
            return

        # Extraer la última cadena después del último '\'
        nombre_archivo = os.path.basename(self.archivo_mseed)
        # Extraer la parte antes del primer guion bajo ('_')
        nombre_estacion = nombre_archivo.split('_')[0]
        self.estacion_actual = nombre_estacion.strip().upper()
        posicion = self.mapa_estaciones['CODIGO'].index(nombre_estacion)
        factor_diezmado_plt = int(self.mapa_estaciones['DIEZMADO_PLT'][posicion])
        self.stream=diezmar_senal(self.stream,factor_diezmado_plt)
        # Calcular el número máximo de segmentos antes de graficar para no truncar segmento_actual
        duracion_total = self.stream[0].stats.endtime - self.stream[0].stats.starttime
        max_segmentos = max(1, int(np.ceil(duracion_total / (2 * 3600))))
        self.barra_horas.blockSignals(True)
        self.barra_horas.setRange(0, max_segmentos - 1)
        self.segmento_actual = max(0, min(self.posicion_segmento_guardada, max_segmentos - 1))
        self.barra_horas.setValue(self.segmento_actual)
        self.barra_horas.blockSignals(False)
        # Cargar las marcas almacenadas
        self.cargar_marcas()
        # Procesar y graficar el segmento actual
        self.procesar_y_graficar()
        # Restaurar la posición del scrollbar después de redibujar el gráfico
        self.scroll_area.horizontalScrollBar().setValue(self.posicion_scroll_guardada)
        # Aplicar las marcas al gráfico después de cargar y procesar el nuevo archivo
        self.graficar_marcas()


    def cargar_marcas(self):
        archivo_marcas = self.directorios['archivo_marcas']
        self.marcas = []
        if os.path.exists(archivo_marcas):
            with open(archivo_marcas, 'r') as f:
                self.marcas = [obspy.UTCDateTime(marca) for marca in json.load(f)]
            self.marcas.sort()

    def guardar_marcas(self):
        archivo_marcas = self.directorios['archivo_marcas']
        if not self.marcas:  # Evitar guardar si no hay marcas
            print('No hay marcas para guardar.')
            return    
        print('Guardado en  ',archivo_marcas)
        with open(archivo_marcas, 'w') as f:
            json.dump([marca.isoformat() for marca in self.marcas], f)
        print('\n\n Marcas Guardadas en archivo ',archivo_marcas,'\n',self.marcas)

    def salir(self):
        print('Saliendo desde boton:')
        self.guardar_marcas()
        self.close()

    def limpiar_estado(self):
        """Limpia figuras y buffers antes de cerrar."""
        try:
            if hasattr(self, 'figura') and self.figura is not None:
                self.figura.clf()
                self.figura = None
            if hasattr(self, 'stream'):
                self.stream = None
            if hasattr(self, 'stLeido'):
                self.stLeido = None
            if hasattr(self, 'lista_eventos'):
                self.lista_eventos.clear()
            gc.collect()
        except Exception as e:
            print(f"Aviso en limpieza de Marcar_evento: {e}")



    def closeEvent(self, event):
        """
        Emite la señal de cerrado para notificar a la ventana principal y realiza limpieza.
        """
        print("Saliendo de Marcar eventos - closeEvent ejecutado")
    
        # Limpiar estado antes de emitir señal
        self.limpiar_estado()
        
        # Emitir señal una sola vez
        self.cerrado.emit()
    
        # Aceptar el evento de cierre
        event.accept()
    
        print("closeEvent completado - señal cerrado emitida")



