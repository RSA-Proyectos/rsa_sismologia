import sys
import os
from pathlib import Path
def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + '/'
    else:
        return ''
ruta_librerias=os.path.dirname(__file__)
ruta_proyecto=extraer_hasta_directorio(ruta_librerias, 'procesamiento')
ruta_librerias = os.path.abspath(os.path.join(ruta_proyecto, 'src','librerias'))
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto, 'datos'))
# Insertar la ruta al inicio del sys.path
if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)
if ruta_datos not in sys.path:
    sys.path.insert(0, ruta_datos)

from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from obspy import read as obspy_read

from rsa_io import leer_mseed,Guardar_dia
from rsa_dominio import calidad_estacion
from rsa_utilidades import actualizar_periodos_emitidos_desde_fecha

from metodos_rsa import grafico_evento_int,cargar_evento,cargar_dia
from metodos_rsa import (
    insertar_evento_otras_redes,
    buscar_evento_otra_red_en_linea,
    sincronizar_otras_redes_dia,
)
from rsa_pdf_catalogo import reporte_resumen_modos
from metodos_gestion import parametros_estaciones, obtener_directorios, obtencion_hora
from metodos_reportes_individuales import generar_reporte_sismo,generar_reporte_acelerograma
import csv
import matplotlib.pyplot as plt
import numpy as np
from PyQt5 import uic
from PyQt5.QtWidgets import (
    QMainWindow, QMessageBox, QDialog, QLabel, QCheckBox, QComboBox,
    QLineEdit, QSpinBox, QPushButton, QWidget, QScrollArea,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSplitter, QProgressDialog,
    QApplication
)
from PyQt5.QtCore import QDate, Qt, QThread, pyqtSignal
import xml.etree.ElementTree as ET



#qtCreatorFile="reporte.ui"# Nuestro archivo UI aquí.
#Ui_MainWindow,QtBassClass=uic.loadUiType(qtCreatorFile)#El modulo ui carga
# Metodo para obtener una traza a partir de los datos
# Recibe los atributos que van en la cabecera del archivo miniSeed
# nombreRed: Codigo de la red que debe ser maximo 2 bytes
# nombreEstacion: Codigo de la estacion que debe ser maximo 5 bytes
# localizacion: Identificador de localizacion maximo 2 bytes
# nombreCanal: Identificador de canal maximo 3 bytes
# data: datos como enteros en un array numpy
# fsample: Frecuencia de muestreo
# calidad: Indicador de calidad de datos, 'D', 'R' o 'Q', D es calidad indeterminada
# Tiempo de inicio en el orden: anio, mes, dia, horas, minuto210618000000210618000000s, segundos, microsegundos

# =========================
#  MODOS DE REPORTE (1–7)
# =========================
MODO_PERIODO_FRANJAS          = 1   # M1 – Período por franjas (00–12, 12–18, 18–24) – Control interno
MODO_DIARIO_REVISION          = 2   # M2 – Diario de revisión (día/ad-hoc) con detalle y dummies locales
MODO_OFICIAL_DETALLADO        = 3   # M3 – Oficial detallado (solo catálogo) + página/resumen de responsables
MODO_OFICIAL_RESUMEN          = 4   # M4 – Oficial resumen (solo catálogo, sin detalle)
MODO_FACULTAD_RESUMEN         = 5   # M5 – Institucional resumen (Facultad/redes), sin detalle
MODO_INSTITUCIONAL_DETALLADO  = 6   # M6 – Institucional detallado (solo catálogo), sin extras ni responsables
MODO_INSTITUCIONAL_RESUMEN    = 7   # M7 – Institucional, sin detalle


def filtro_evento(visor,stLeido,freqmin_,freqmax_,grado_,t_inicio,t_final,estaciones_eventos,hab_grafico,bandera_marcas,pagina):
    #parametros=(nombre_canal_total_,nombre_canal,tipo_canal_,n_canales_,hab_canal)
    #stLeido es l atraza donde se encuetra el Mseed de la estaciòn
    #tiempo_s es la referencia de tiempo, +7m -7m para el despliegue
    #freqmin_frecuencia minima del filtro a implementar.  
    #freqmax_frecuencia màxima del filtro a implementar. 
    #grado_ grado del filtro a implementar.
    #(nombre_canal_total_,nombre_canal,tipo_canal_,n_canales_,hab_canal)
    num_canal=len(estaciones_eventos)
    for i in range(0, num_canal):
        canal_= estaciones_eventos[i]
        stLeido[canal_].filter("bandpass",freqmin=freqmin_,freqmax=freqmax_,corners=grado_)
    aux=t_final-t_inicio
    plt.close()
    grafico_evento_int(visor,stLeido,0,aux,estaciones_eventos,hab_grafico,bandera_marcas,pagina)

class Reporte_diario(QMainWindow):
    cerrado = pyqtSignal()  # señal que se emitire al cerrar
    def __init__(self, archivo, directorio_trabajo, responsable, periodo, parent=None):#Constructor de la clase
        super(Reporte_diario,self).__init__(parent)
        QMainWindow.__init__(self)
        #Carga la configuración del archivo .ui en el objeto

        # Cargar la interfaz desde el archivo .ui directamente en esta instancia
        ruta_ui =  os.path.join(ruta_proyecto,"src", "ui", 'reporte.ui')
        ruta_ui = os.path.abspath(ruta_ui)
        uic.loadUi(ruta_ui, self)
        self.visor = Figure(figsize=(8, 4), dpi=100)
        self.canvas = FigureCanvas(self.visor)
        self.archivo, self.directorio_trabajo, self.responsable, self.periodo=archivo, directorio_trabajo, responsable, periodo
        self.eventos_reporte=[[0,"Fecha; Hora (UTC)","Evento","Magn.","Prof.(km)","Lat.","Long.","Ubicación"]]
        self.eventos=[]
        self.evento_canales=[]
        self.Btn_Salir.clicked.connect(self.Salir_)
        self.Btn_guardar.clicked.connect(self.Guardar_)
        self.Btn_modificar.clicked.connect(self.Modificar_)
        self.Btn_acelerograma.clicked.connect(self.Acelerograma_) 
        self.Btn_generar.clicked.connect(self.Generar_reporte_sismo)
        self.Btn_insertar.clicked.connect(self.Insertar_evento)
        self.Btn_graficar.clicked.connect(self.Graficar_)
        self.Btn_estacion.clicked.connect(self.estacion_calidad)
        self.Btn_limpiar.clicked.connect(self.reiniciar_evento)
        self.Btn_pagina.clicked.connect(self.cambio_pagina)
        self.Btn_filtrar.clicked.connect(self.filtrar_evento)
        self.cmbx_evento_escogido.currentIndexChanged.connect(self.Cargar_evento)
        lista_filtros = [" ","Ruido", "FF", "FC","TELESISMO","SISMO","INDEFINIDO","Evento_local",'CONTROL']
        self.cmbx_evento.addItems(lista_filtros)
        lista_filtros = [" ","IGEPN", "USGS", "Otras redes"]
        self.cmbx_red.addItems(lista_filtros)
        lista_filtros = [" ","M", "MLv", "Md","Mc","Mw","Mb"]
        self.cmbx_tipo_mag.addItems(lista_filtros)
        self.cmbx_red.currentIndexChanged.connect(self.al_cambiar_red)       
        self.Lbl_directorio.setText(self.directorio_trabajo)
        self.parametros=parametros_estaciones()#(nombre_canal_total_,nombre_canal,tipo_canal_,n_canales_,hab_canal)
        self.numero_canal_=self.parametros['NUM_ESTACION']
        self.nombre_canal_total_=self.parametros['NOMBRE']
        self.nombre_canal=self.parametros['CODIGO']
        self.tipo_canal_=self.parametros['SENSOR']
        self.n_canales_=self.parametros['CANALES']
        self.hab_canal=self.parametros['HAB_CANAL']
        self.hab_grafico=self.parametros['HAB_GRAFICO']
        self.pagina=0
        self.estaciones_eventos=[]
        nombre = Path(archivo).stem
        fecha = QDate(int(nombre[0:4]), int(nombre[4:6]), int(nombre[6:8]))
        self.calendarWidget.setSelectedDate(fecha)
        self.calendarWidget.setDisabled(True)
        self.showDate(fecha)
        self.Lbl_directorio.setText(self.directorio_trabajo)
        
    def reiniciar_estado_dia(self):
        """
        Reinicia todas las variables internas relacionadas con el procesamiento del día,
        manteniendo únicamente el directorio de trabajo. No modifica el estado visual de la interfaz.
        """
        self.eventos_reporte = [["0", "Fecha; Hora (UTC)", "Evento", "Magn.", "Prof.(km)", "Lat.", "Long.", "Ubicación"]]
        #self.catalogo = [["Id", "año", "mes", "día", "hora", "min", "seg", "lat", "long", "prof", "rms", "e-x", "e-y", "e-0", "e-z", "Mag", "Tipo Mag", "Fuente", "ruta", "Ubicación"]]
        self.eventos = []
        self.vector = []
        self.evento_canales = []
        self.indice = 0
        self.pagina = 0
        self.archivo = ""
        self.archivo_escogido = ""
        self.archivo_reporte = ""
        self.root = None
        self.resumen = None
        self.responsables = None
        self.estaciones_eventos = []
        self.trCanal = [[] for _ in range(100)]




    def iniciar_variables(self):
        self.eventos_reporte=[['0',"Fecha; Hora (UTC)","Evento","Magn.","Prof.(km)","Lat.","Long.","Ubicación"]]
        #self.catalogo=[["Id","año","mes","día","hora","min","seg","lat","long","prof","rms","e-x","e-y","e-0","e-z","Mag","Tipo Mag","Fuente","ruta","Ubicación"]]
        self.eventos=[]
        self.vector=[]
        self.evento_canales=[]
        self.Btn_graficar.setEnabled(False)
        self.Btn_pagina.setEnabled(False)
        self.cmbx_evento.setEnabled(False)
        self.Btn_modificar.setEnabled(False)
        self.Btn_acelerograma.setEnabled(False)
        self.cmbx_evento_escogido.clear()
        self.indice=0

    def showDate(self, date):
        self.reiniciar_estado_dia()
        self.bandera_evento=1
        self.date=date
        self.fecha_ini=date
        self.archivo=self.directorio_trabajo+date.toString('yyyyMMdd000000')
        self.directorios=obtener_directorios(self.archivo)#return(directorio,directorio_dia,directorio_eventos,directorio_registros)
        self.dia_reporte='      del '+date.toString('d')+' de '+ date.toString('MMMM')+' de '+date.toString('yyyy')
        if os.path.exists(self.directorios['archivo_csv']):
            self.cargar_dia()
        else:
             QMessageBox.information(self,self.tr("Advertencia"),self.tr("Archivo csv no encontrado Show Date"))

    def cargar_dia(self):
        self.eventos_reporte,self.catalogo,self.eventos, \
        self.vector,self.evento_canales, \
        self.root,self.responsables,self.resumen=cargar_dia(self.directorios)
        try:
            self.catalogo, self.eventos_reporte, hubo_cambios_ext = sincronizar_otras_redes_dia(
                self.directorios,
                self.catalogo,
                self.eventos_reporte,
                self.eventos,
            )
            if hubo_cambios_ext:
                Guardar_dia(
                    self.eventos_reporte,
                    self.catalogo,
                    self.eventos,
                    self.root,
                    self.responsables,
                    self.resumen,
                    self.directorios,
                )
                actualizar_periodos_emitidos_desde_fecha(
                    self.directorios.get('archivo_csv', self.archivo),
                    self.directorio_trabajo,
                )
        except Exception:
            pass
        self.Btn_graficar.setEnabled(False)
        self.Btn_pagina.setEnabled(False)
        self.cmbx_evento.setEnabled(False)
        self.Btn_modificar.setEnabled(False)
        self.Btn_acelerograma.setEnabled(False)
        self.cmbx_evento_escogido.clear()
        self.indice=0 
        if os.path.exists(self.directorios['archivo_reporte']):        
            QMessageBox.information(self,self.tr("Día procesado"),self.tr("Se montará la información encontrada")) 
        self.cmbx_evento_escogido.setEnabled(False)
        self.cmbx_evento_escogido.clear()
        for x in self.eventos_reporte:
            if x[0]!='0':
                self.cmbx_evento_escogido.addItem(str(x[0])+"  "+str(x[1])+"  "+str(x[2]))
        self.cmbx_evento_escogido.setEnabled(True)  
        self.Btn_limpiar.setEnabled(True) 
        try:
            
            self.lbl_responsable_1.setText(self.responsables[1][0])
            self.lbl_responsable_2.setText(self.responsables[2][0])
            self.lbl_responsable_3.setText(self.responsables[3][0])
        except Exception as e:
            print(f"Error en responsable: {e}")
            
        self.cmbx_evento_escogido.setEnabled(True)
        self.cmbx_evento.setEnabled(True)
        self.Btn_modificar.setEnabled(True)
        self.Btn_acelerograma.setEnabled(True)
        self.Btn_guardar.setEnabled(True)


    def Guardar_(self):
        try:
            self.catalogo, self.eventos_reporte, _ = sincronizar_otras_redes_dia(
                self.directorios,
                self.catalogo,
                self.eventos_reporte,
                self.eventos,
            )
        except Exception:
            pass
        Guardar_dia(self.eventos_reporte,self.catalogo,self.eventos,self.root,self.responsables,self.resumen,self.directorios)
        actualizar_periodos_emitidos_desde_fecha(
            self.directorios.get('archivo_csv', self.archivo),
            self.directorio_trabajo,
        )
        tree = ET.ElementTree(self.root)
        mapa_=1
        tipo_mapa=0
        modo_reporte=MODO_DIARIO_REVISION
        bandera_firma=False
        bandera_relleno=True
        reporte_resumen_modos(
            self.directorios['archivo_reporte_dia'], 
            self.dia_reporte,
            self.fecha_ini,
            self.fecha_ini,
            self.catalogo,
            self.resumen,
            mapa_,
            tipo_mapa,
            modo_reporte,
            self.estaciones_eventos,
            self.directorio_trabajo,
            tree,
            self.responsables,
            self.eventos_reporte,
            bandera_firma,
            bandera_relleno)
        QMessageBox.information(self,self.tr("Aviso"),self.tr("¡Archivos Guardados!")) 

    def estacion_calidad(self):
        """
        Evalúa en segundo plano (con barra de progreso) la envolvente de 24 h y el umbral de ruido
        de todas las estaciones con MiniSEED diario y abre la pantalla emergente con visor gráfico
        embebido para inspeccionar enlaces, calcular comportamiento y guardar AAAAMMDD_est.csv.
        """
        if not self.archivo or not hasattr(self, 'directorios'):
            QMessageBox.warning(self, "Aviso", "Debe seleccionar primero un día válido en el calendario.")
            return

        dir_registros = self.directorios.get('Directorio_registros', '')
        if not dir_registros or not os.path.isdir(dir_registros):
            QMessageBox.warning(
                self,
                "Sin registros continuos",
                f"No se encontró el directorio de registros continuos:\n{dir_registros}"
            )
            return

        self.enlace = []
        self.comportamiento = []
        self.detalle = []

        # Barra de progreso mientras el hilo lee MiniSEED diarios y evalúa la envolvente de cada estación
        progreso = QProgressDialog("Preparando evaluación de estaciones...", "Cancelar", 0, 100, self)
        progreso.setWindowTitle("Evaluación de Estaciones y Enlace")
        progreso.setWindowModality(Qt.WindowModal)
        progreso.setMinimumDuration(0)
        progreso.setMinimumWidth(420)
        progreso.setValue(0)
        progreso.show()
        QApplication.processEvents()

        hilo = HiloEvaluacionEstaciones(self.archivo, self.directorios, self)
        resultado_eval = {"evaluacion": None, "error": None, "cancelado": False}

        def al_progresar(actual, total, mensaje):
            progreso.setMaximum(max(1, total))
            progreso.setValue(actual)
            progreso.setLabelText(mensaje)

        def al_finalizar(evaluacion_res):
            resultado_eval["evaluacion"] = evaluacion_res

        def al_fallar(msg_err):
            resultado_eval["error"] = msg_err

        def al_cancelar():
            resultado_eval["cancelado"] = True
            hilo.requestInterruption()

        hilo.progreso.connect(al_progresar)
        hilo.terminado.connect(al_finalizar)
        hilo.error.connect(al_fallar)
        progreso.canceled.connect(al_cancelar)

        hilo.start()
        while hilo.isRunning():
            QApplication.processEvents()
            hilo.wait(30)

        progreso.close()

        if resultado_eval["cancelado"]:
            return
        if resultado_eval["error"]:
            QMessageBox.critical(self, "Error en evaluación", f"No se pudo evaluar las estaciones:\n{resultado_eval['error']}")
            return

        evaluacion = resultado_eval["evaluacion"]
        if not evaluacion or not any(v != -1 for v in evaluacion[0].values()):
            QMessageBox.information(
                self,
                "Sin registros",
                "No se encontraron archivos MiniSEED diarios de 24 horas para evaluar en este día."
            )
            return

        dialogo = estaciones_(evaluacion, self.directorios['archivo_csv'], self)
        dialogo.exec_()

        try:
            with open(self.archivo_comportamiento, 'w', newline='') as archivo_grabar:
                escritor_csv = csv.writer(archivo_grabar, delimiter=';')
                escritor_csv.writerow(self.parametros['CODIGO'])
                escritor_csv.writerow(self.enlace)
                escritor_csv.writerow(self.comportamiento)
                escritor_csv.writerow(self.detalle)
        except Exception as e_csv:
            QMessageBox.warning(self, "Aviso al guardar", f"No se pudo escribir {self.archivo_comportamiento}:\n{e_csv}")

    def reiniciar_evento(self):
        if self.bandera_evento==1:
            self.Cargar_evento()
        else:
            if self.evento_escogido[0][2] in ('SISMO', 'FF', 'FC'):
                self.Btn_generar.setEnabled(True)
            else:
                self.Btn_generar.setEnabled(False)
            if self.evento_escogido[0][2] in ('Ruido', 'CONTROL'):
                self.Btn_graficar.setEnabled(False)
                self.Btn_pagina.setEnabled(False)
                self.Btn_acelerograma.setEnabled(False)
            else:
                self.Btn_graficar.setEnabled(True)
                self.Btn_pagina.setEnabled(True)
                self.Btn_acelerograma.setEnabled(True)
            self.textEdit.setEnabled(True)
            self.textEdit_2.setEnabled(True)
            self.cmbx_red.setEnabled(True)
            self.cmbx_tipo_mag.setEnabled(True)
            self.Btn_insertar.setEnabled(True)
            self.textEdit.clear()
            self.textEdit_2.clear()
            self.cmbx_red.setCurrentIndex(0)
            self.cmbx_tipo_mag.setCurrentIndex(0)

    def Cargar_evento(self):
        lista_=[" ","Ruido","FF","FC","TELESISMO","SISMO","INDEFINIDO","Evento_local",'CONTROL']
        parametro=self.cmbx_evento_escogido.currentText()
        self.bandera_evento=0 
        self.indice, self.indice_local, self.indice_catalogo, self.archivo_escogido, \
        self.evento_escogido, self.canales, self.trCanal, self.archivo_reporte, \
        self.parametros['HAB_GRAFICO'],self.estaciones_eventos= cargar_evento(
            parametro,              # Parámetro principal para cargar el evento
            self.eventos_reporte,           # Lista de eventos disponibles
            self.catalogo,          # Catálogo asociado
            self.eventos,            # Datos específicos del evento
            self.evento_canales,    # Canales del evento
            self.directorio_trabajo,# Directorio de trabajo
            self.directorios['Directorio_reportes'] # Directorio de reportes
            )
        dato_escogido=self.eventos[self.indice_local-1] #evento desde el formato simple del día, solo número de evento y tipo
        self.cmbx_evento.setCurrentIndex(lista_.index(dato_escogido[2]))
        anio_s_ev=dato_escogido[1][0:2]
        self.label_1.setText(anio_s_ev)
        mes_s_ev=dato_escogido[1][2:4]
        self.label_2.setText(mes_s_ev)
        dia_s_ev=dato_escogido[1][4:6]
        self.label_3.setText(dia_s_ev)
        hora_s_ev=dato_escogido[1][7:9]
        self.label_4.setText(hora_s_ev)
        minuto_s_ev=dato_escogido[1][9:11]
        self.label_5.setText(minuto_s_ev)
        segundo_s_ev=dato_escogido[1][11:13]
        self.label_6.setText(segundo_s_ev)
        es_no_reportable = dato_escogido[2] in ('Ruido', 'CONTROL')
        self.Btn_generar.setEnabled(not es_no_reportable)
        self.Btn_acelerograma.setEnabled(not es_no_reportable)
        if dato_escogido[2]=='Ruido':
            self.Btn_graficar.setEnabled(False)
            self.Btn_pagina.setEnabled(False)
        else:
            self.Btn_graficar.setEnabled(True)
            self.Btn_pagina.setEnabled(True)
        self.textEdit.setEnabled(not es_no_reportable)
        self.textEdit_2.setEnabled(not es_no_reportable)
        self.cmbx_red.setEnabled(not es_no_reportable)
        self.cmbx_tipo_mag.setEnabled(not es_no_reportable)
        self.Btn_insertar.setEnabled(not es_no_reportable)

    def al_cambiar_red(self, indice_red):
        """
        Al seleccionar IGEPN o USGS en el combo, consulta en línea si existe un
        sismo coincidente (±60 s) para el evento actual y precarga los datos.
        """
        if indice_red not in (1, 2):
            return
        if self.textEdit.toPlainText().strip():
            return
        if not getattr(self, 'evento_escogido', None) or not self.evento_escogido[0]:
            return
        nombre_ev = str(self.evento_escogido[0][1]).strip()
        nombre_red = "IGEPN" if indice_red == 1 else "USGS"
        sismo_web = buscar_evento_otra_red_en_linea(nombre_ev, self.catalogo, nombre_red)
        if sismo_web:
            self.textEdit.setPlainText(sismo_web["texto_formateado"])
            idx_mag = self.cmbx_tipo_mag.findText(sismo_web["tipo_mag"])
            if idx_mag >= 0:
                self.cmbx_tipo_mag.setCurrentIndex(idx_mag)

    def Insertar_evento(self):
        red_=self.cmbx_red.currentIndex()
        magnitud_=self.cmbx_tipo_mag.currentIndex()
        tipo_magnitud=self.cmbx_tipo_mag.currentText()
        texto=self.textEdit.toPlainText()
        texto2=self.textEdit_2.toPlainText()
        self.catalogo,self.eventos_reporte=insertar_evento_otras_redes(
            self.catalogo,
            self.indice_catalogo,
            self.eventos_reporte,
            red_,
            magnitud_,
            tipo_magnitud,
            texto,
            texto2,
            self.evento_escogido,
            self.indice,
            self.indice_local
            )
        Guardar_dia(self.eventos_reporte,self.catalogo,self.eventos,self.root,self.responsables,self.resumen,self.directorios)
        actualizar_periodos_emitidos_desde_fecha(
            self.directorios.get('archivo_csv', self.archivo),
            self.directorio_trabajo,
        )
        self.textEdit.clear()
        self.textEdit.setEnabled(False)
        self.textEdit_2.clear()
        self.textEdit_2.setEnabled(False)
        self.cmbx_red.setEnabled(False)
        self.cmbx_red.setCurrentIndex(0)
        self.cmbx_tipo_mag.setEnabled(False)
        self.cmbx_tipo_mag.setCurrentIndex(0)
        self.Btn_insertar.setEnabled(False)
        self.Btn_generar.setEnabled(True)

    def Generar_reporte_sismo(self):
        generar_reporte_sismo(self.catalogo, self.evento_escogido, self.canales, self.trCanal, self.archivo_reporte,self.directorio_trabajo)
    
    def Graficar_(self):
        plt.close()
        t_inicio=self.trCanal[self.estaciones_eventos[0]][0].stats.starttime
        t_final=self.trCanal[self.estaciones_eventos[0]][0].stats.endtime
        grafico_evento_int(self.visor,self.trCanal,t_inicio,t_final,self.estaciones_eventos,self.parametros['HAB_GRAFICO'],0,0) #El ultimo parametro es la página, hay que gestionarla para que se despleigue
        #                  (visor, stLeido, t_inicio, t_final, estaciones_evento, hab_grafico, bandera_marcas, pagina)
    def cambio_pagina(self):
        plt.close()
        self.pagina=self.pagina+1
        auxiliar=self.pagina*6
        if auxiliar > len(self.estaciones_eventos):
            self.pagina=0
        t_inicio=self.trCanal[self.estaciones_eventos[0]][0].stats.starttime
        t_final=self.trCanal[self.estaciones_eventos[0]][0].stats.endtime
        grafico_evento_int(self.visor,self.trCanal,t_inicio,t_final,self.estaciones_eventos,self.parametros['HAB_GRAFICO'],0,self.pagina)

    def Modificar_(self):
        self.eventos_reporte[self.indice][2]=self.cmbx_evento.currentText()
        self.eventos_reporte[self.indice][3]=""

    def Acelerograma_(self):
        generar_reporte_acelerograma(self.eventos,self.indice_local-1,self.catalogo,self.evento_escogido,self.archivo_escogido)
        

    def filtrar_evento(self):
        b=self.sp_Box_finf.value()|self.sp_Box_fsup.value()|self.sp_Box_orden.value()
        if b != 0:
            plt.close()
            for i in range(0,100):
                if self.trCanal[i]!=[]:
                    t_inicio=self.trCanal[i][0].stats.starttime
                    t_final=self.trCanal[i][0].stats.endtime
                    break
            filtro_evento(self.visor,self.trCanal,self.sp_Box_finf.value(),self.sp_Box_fsup.value(),self.sp_Box_orden.value(),t_inicio,t_final,self.estaciones_eventos,self.parametros['HAB_GRAFICO'],0,self.pagina)

    def Salir_(self):
        print('Saliendo desde boton:')
        self.close()

    def limpiar_estado(self):
        """Limpia figuras, visores, hilos, timers, etc., antes de cerrar."""
        try:
            if hasattr(self, 'canvas'):
                self.canvas.deleteLater()
                self.canvas = None
            if hasattr(self, 'visor'):
                self.visor.clf()
                self.visor = None
            # Limpieza de listas, buffers o datos
            if hasattr(self, 'stLeido'):
                del self.stLeido
            if hasattr(self, 'lista_eventos'):
                self.lista_eventos.clear()
        except Exception as e:
            print(f"Error en limpieza de Reporte_diario: {e}")


    def closeEvent(self, event):
        """
        Emite la señal de cerrado para notificar a la ventana principal y realiza limpieza.
        """
        # Limpiar estado antes de emitir señal
        self.limpiar_estado()
        # Emitir señal una sola vez
        self.cerrado.emit()
        # Aceptar el evento de cierre
        event.accept()


class HiloEvaluacionEstaciones(QThread):
    """
    Hilo de trabajo que lee los registros continuos MiniSEED de 24 h de las estaciones
    disponibles y ejecuta `calidad_estacion()` reportando el avance estación por estación.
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

            # Localizar primero únicamente las estaciones que realmente tienen archivo en disco
            disponibles = []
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
                self.progreso.emit(1, 1, "No se encontraron registros continuos para este día.")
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


class estaciones_(QDialog):
    """
    Ventana emergente de Evaluación de Estaciones y Enlace con panel izquierdo de controles
    (tabla dinámica desplazable) y panel derecho con visor gráfico Matplotlib embebido.
    """
    MAX_GRAFICOS_PAGINA = 4

    def __init__(self, evaluacion, archivo, parent=None):
        super(estaciones_, self).__init__(parent)
        self.parent = parent
        self.parametros = parametros_estaciones()
        self.numero_estaciones = len(self.parametros['NOMBRE'])
        self.archivo = archivo
        self.evaluacion = evaluacion[0]
        self.tr_Canal = evaluacion[1]
        self.hab_canal = self.parametros['HAB_CANAL']
        self.pagina_graficos = 0

        self.setWindowTitle("Evaluación de Estaciones, Enlace y Umbral de Ruido")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        self.resize(1180, 640)

        self.ck_box_disp_canal = {}
        self.lnedit_eval_canal = {}
        self.sp_box_canal = {}
        self.lbl_comportamiento = {}
        self.cmb_box_comentario = {}
        self.lbl_nombre = {}
        self.lbl_codigo = {}

        nombre_canal_total_ = self.parametros['NOMBRE']
        nombre_canal = self.parametros['CODIGO']

        layout_raiz = QVBoxLayout(self)
        splitter = QSplitter(Qt.Horizontal, self)

        # =====================================================================
        # PANEL IZQUIERDO: Tabla desplazable de estaciones y controles
        # =====================================================================
        panel_izq = QWidget(splitter)
        layout_izq = QVBoxLayout(panel_izq)
        layout_izq.setContentsMargins(4, 4, 4, 4)

        scroll = QScrollArea(panel_izq)
        scroll.setWidgetResizable(True)
        contenedor = QWidget()
        grid = QGridLayout(contenedor)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setVerticalSpacing(4)

        encabezados = ["ESTACIÓN", "COD.", "PLOT", "EVAL. (%)", "ENLACE (%)", "COMP. (%)", "DETALLE"]
        for col, txt in enumerate(encabezados):
            lbl_hdr = QLabel(f"<b>{txt}</b>", contenedor)
            grid.addWidget(lbl_hdr, 0, col)

        lista_detalle = ["1. OK", "2. Enlace caido", "3. Mantenimiento", "4. Causa 1", "5. Causa 2", "6. Otro"]
        k = 0
        self.indice_estaciones = []
        for i in range(0, self.numero_estaciones):
            self.parent.comportamiento.append(0)
            self.parent.detalle.append(0)
            self.parent.enlace.append(0)
            if self.evaluacion.get(i, -1) != -1:
                fila_grid = k + 1
                self.lbl_nombre[k] = QLabel(str(nombre_canal_total_[i]), contenedor)
                self.lbl_codigo[k] = QLabel(str(nombre_canal[i]), contenedor)

                self.ck_box_disp_canal[k] = QCheckBox(contenedor)
                if k == 0:
                    self.ck_box_disp_canal[k].setChecked(True)
                self.ck_box_disp_canal[k].stateChanged.connect(self.al_cambiar_seleccion_grafico)

                self.lnedit_eval_canal[k] = QLineEdit(contenedor)
                self.lnedit_eval_canal[k].setMaximumWidth(52)
                self.lnedit_eval_canal[k].setReadOnly(True)
                self.lnedit_eval_canal[k].setText(str(self.evaluacion[i]))

                self.sp_box_canal[k] = QSpinBox(contenedor)
                self.sp_box_canal[k].setRange(0, 100)
                self.sp_box_canal[k].setSingleStep(10)
                self.parent.enlace[i] = 100
                self.parent.comportamiento[i] = self.evaluacion[i]
                self.sp_box_canal[k].setValue(self.parent.enlace[i])
                self.sp_box_canal[k].valueChanged.connect(self.calcular)

                self.lbl_comportamiento[k] = QLabel(str(self.parent.comportamiento[i]), contenedor)
                self.cmb_box_comentario[k] = QComboBox(contenedor)
                self.cmb_box_comentario[k].addItems(lista_detalle)

                grid.addWidget(self.lbl_nombre[k], fila_grid, 0)
                grid.addWidget(self.lbl_codigo[k], fila_grid, 1)
                grid.addWidget(self.ck_box_disp_canal[k], fila_grid, 2)
                grid.addWidget(self.lnedit_eval_canal[k], fila_grid, 3)
                grid.addWidget(self.sp_box_canal[k], fila_grid, 4)
                grid.addWidget(self.lbl_comportamiento[k], fila_grid, 5)
                grid.addWidget(self.cmb_box_comentario[k], fila_grid, 6)

                self.indice_estaciones.append(i)
                k += 1

        grid.setRowStretch(k + 1, 1)
        scroll.setWidget(contenedor)
        layout_izq.addWidget(scroll)

        # Botones de selección rápida y acciones
        layout_sel = QHBoxLayout()
        self.btn_sel_todas = QPushButton("Seleccionar todas", panel_izq)
        self.btn_sel_todas.clicked.connect(lambda: self.cambiar_seleccion_masiva(True))
        self.btn_sel_ninguna = QPushButton("Limpiar selección", panel_izq)
        self.btn_sel_ninguna.clicked.connect(lambda: self.cambiar_seleccion_masiva(False))
        layout_sel.addWidget(self.btn_sel_todas)
        layout_sel.addWidget(self.btn_sel_ninguna)
        layout_izq.addLayout(layout_sel)

        layout_botones = QHBoxLayout()
        self.btn_Graficar = QPushButton("Graficar", panel_izq)
        self.btn_Graficar.clicked.connect(self.graficar)
        self.btn_Calcular = QPushButton("Calcular", panel_izq)
        self.btn_Calcular.clicked.connect(self.calcular)
        self.btn_Salir = QPushButton("Guardar y Salir", panel_izq)
        self.btn_Salir.clicked.connect(self.close)
        layout_botones.addWidget(self.btn_Graficar)
        layout_botones.addWidget(self.btn_Calcular)
        layout_botones.addWidget(self.btn_Salir)
        layout_izq.addLayout(layout_botones)

        # =====================================================================
        # PANEL DERECHO: Pantalla de gráficos embebida (Envolvente vs Umbral RUIDO)
        # =====================================================================
        panel_der = QWidget(splitter)
        layout_der = QVBoxLayout(panel_der)
        layout_der.setContentsMargins(4, 4, 4, 4)

        self.figura_env = Figure(figsize=(7.5, 5.5), dpi=100)
        self.canvas_env = FigureCanvas(self.figura_env)
        self.toolbar_env = NavigationToolbar(self.canvas_env, panel_der)
        layout_der.addWidget(self.toolbar_env)
        layout_der.addWidget(self.canvas_env, stretch=1)

        # Barra de paginación inferior (cuando hay > 4 estaciones marcadas)
        layout_pag = QHBoxLayout()
        self.btn_pag_ant = QPushButton("◀ Anterior", panel_der)
        self.btn_pag_ant.clicked.connect(lambda: self.cambiar_pagina(-1))
        self.lbl_pag_info = QLabel("", panel_der)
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
        splitter.setSizes([500, 680])
        layout_raiz.addWidget(splitter)

        self.indice = 0
        self.graficar()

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
        """Dibuja en el visor embebido las envolventes de 24 h y el umbral RUIDO de las estaciones marcadas."""
        self.figura_env.clear()
        nombre_canal_total_ = self.parametros['NOMBRE']
        codigo_canal_ = self.parametros['CODIGO']
        nivel_ruido_ = self.parametros['RUIDO']
        try:
            dia_ = obtencion_hora(self.archivo).strftime("%Y/%m/%d")
        except Exception:
            dia_ = os.path.basename(str(self.archivo))

        seleccionadas = [i for i in range(len(self.indice_estaciones)) if self.ck_box_disp_canal[i].isChecked()]
        if not seleccionadas:
            ax = self.figura_env.add_subplot(111)
            ax.text(
                0.5, 0.5,
                "Marca una o más estaciones en la columna PLOT\npara visualizar su envolvente de 24 h y umbral de ruido.",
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

            try:
                umbral_val = float(nivel_ruido_[idx_est])
            except (ValueError, TypeError, IndexError):
                umbral_val = 0.0
            ax.axhline(y=umbral_val, color='#dc2626', linestyle='--', linewidth=1.2, label=f"Umbral ruido = {umbral_val:g}")

            titulo = (
                f"{nombre_canal_total_[idx_est]} ({codigo_canal_[idx_est]}) — {dia_}  |  "
                f"Eval: {self.evaluacion[idx_est]:.0f}%  |  Enlace: {self.parent.enlace[idx_est]}%  |  "
                f"Comp: {self.parent.comportamiento[idx_est]}%"
            )
            ax.set_title(titulo, fontsize=8.5, fontweight='bold', pad=3)
            ax.set_xlim(0, 24)
            ax.set_xticks(range(0, 25, 2))
            ax.tick_params(labelsize=7.5)
            ax.grid(True, linestyle=':', alpha=0.45)
            ax.legend(loc='upper right', fontsize=7.2, framealpha=0.8)
            if pos == n_sub:
                ax.set_xlabel("Hora UTC (0 - 24 h)", fontsize=8)

        self.figura_env.tight_layout(pad=0.9)
        self.canvas_env.draw_idle()

        self.lbl_pag_info.setText(
            f"Mostrando {inicio + 1}–{inicio + n_sub} de {len(seleccionadas)} estación(es) | Página {self.pagina_graficos + 1}/{total_pags}"
        )
        self.btn_pag_ant.setEnabled(total_pags > 1)
        self.btn_pag_sig.setEnabled(total_pags > 1)

    def calcular(self):
        for i in range(0, len(self.indice_estaciones)):
            idx_est = self.indice_estaciones[i]
            enlace = int(self.sp_box_canal[i].value())
            comp = round(100.0 * float(self.evaluacion[idx_est]) / enlace, 1) if enlace > 0 else 0.0
            detalle_ = self.cmb_box_comentario[i].currentIndex()
            self.parent.enlace[idx_est] = enlace
            self.parent.comportamiento[idx_est] = comp
            self.parent.detalle[idx_est] = detalle_
            self.lbl_comportamiento[i].setText(str(comp))
        if hasattr(self, 'canvas_env'):
            self.graficar()

    def closeEvent(self, event):
        for i in range(0, len(self.indice_estaciones)):
            idx_est = self.indice_estaciones[i]
            enlace = int(self.sp_box_canal[i].value())
            comp = round(100.0 * float(self.evaluacion[idx_est]) / enlace, 1) if enlace > 0 else 0.0
            self.parent.enlace[idx_est] = enlace
            self.parent.comportamiento[idx_est] = comp
            self.parent.detalle[idx_est] = self.cmb_box_comentario[i].currentIndex()
        try:
            self.figura_env.clf()
        except Exception:
            pass
        event.accept()

    def Salir_(self):
        self.close()



