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
ruta_ui = os.path.abspath(os.path.join(ruta_proyecto, 'src','ui'))
# Insertar la ruta al inicio del sys.path
if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)


import math
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QMainWindow, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QWidget, QLabel, QMessageBox, QCheckBox,
                             QPushButton, QScrollArea, QFrame, QGroupBox)


from PyQt5 import uic
from metodos_rsa import (leer_mseed,grafico_evento_int,lectura_archivo,
                         filtro_evento)
from rsa_procesamiento import extraer_dia
from rsa_caudales_cha2 import registrar_evento_control_cha2
from rsa_io import escritura_archivo
from rsa_utilidades import obtener_responsables_turnos_dia

from metodos_gestion import obtencion_hora,lectura_eventos,parametros_estaciones,obtener_directorios

datos_sismo={}
from PyQt5.QtWidgets import (QDialog,QSpinBox)


from datetime import datetime


import os
datos_sismo={}
#import obspy.realtime #obspy.realtime.signal.offset
import os
import gc
#from obspy import read, UTCDateTime
from obspy import Stream
from PyQt5.QtCore import pyqtSignal


import matplotlib.pyplot as plt





class Extraer_evento(QWidget):
    cerrado = pyqtSignal()  # señal que se emite al cerrar

    def __getattr__(self, name):
        """Delegación transparente de atributos y widgets hacia la interfaz cargada"""
        if 'ui' in self.__dict__ and hasattr(self.ui, name):
            return getattr(self.ui, name)
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

    def __init__(self, archivo, directorio_trabajo, responsable, periodo, parent=None):
        super().__init__(parent)
        print("Entrando a subprograma extraer eventos")

        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.archivo = archivo
        self.periodo = periodo

        self.setWindowTitle('EXTRACCIÓN DE EVENTOS')

        # Configurar layout principal horizontal
        layout_principal = QHBoxLayout(self)
        layout_principal.setContentsMargins(5, 5, 5, 5)

        # Panel izquierdo: Cargar UI de controles
        extrar_ui = os.path.join(ruta_ui, 'Extraer.ui')
        self.ui = uic.loadUi(extrar_ui)
        self.ui.setFixedWidth(284)
        layout_principal.addWidget(self.ui)


        # Panel derecho: Visor Matplotlib
        self.visor = Figure(figsize=(8, 4), dpi=100)
        self.canvas = FigureCanvas(self.visor)
        layout_principal.addWidget(self.canvas, 4)

        # Conexiones de botones y controles
        self.Btn_eventos.clicked.connect(self.cargar_eventos)
        self.Btn_filtrar.clicked.connect(self.filtrar_evento)
        self.Btn_guardar.clicked.connect(self.guardar_evento)
        self.Btn_recargar.clicked.connect(self.recargar_evento)
        self.Btn_extraer_fijo.clicked.connect(self.cargar_eventos_fijo)
        self.Btn_Salir.clicked.connect(self.Salir_)
        self.Btn_pagina.clicked.connect(self.cambio_pagina)
        self.Btn_estaciones.clicked.connect(self.verificar_estaciones)
        self.btn_cortar.clicked.connect(self.cortar_evento)
        self.btn_m_6.clicked.connect(self.mas_6_minutos)

        self.btn_p_6.clicked.connect(self.menos_6_minutos)
        self.btn_p__.clicked.connect(self.mas_2_segundos)
        self.btn_p__1.clicked.connect(self.mas_10_segundos)
        self.btn_p__2.clicked.connect(self.mas_30_segundos)
        self.btn_m__.clicked.connect(self.menos_2_segundos)
        self.btn_m__1.clicked.connect(self.menos_10_segundos)
        self.btn_m__2.clicked.connect(self.menos_30_segundos)
        self.btn_m_3.clicked.connect(self.menos_3_minutos)
        self.btn_m_1.clicked.connect(self.menos_1_minutos)
        self.btn_m_0_5.clicked.connect(self.menos_0_5_minutos)
        self.btn_m_0_2.clicked.connect(self.menos_0_2_minutos)
        self.btn_p_3_0.clicked.connect(self.mas_3_minutos)
        self.btn_p_1_0.clicked.connect(self.mas_1_minutos)
        self.btn_p_0_5.clicked.connect(self.mas_0_5_minutos)
        self.btn_p_0_2.clicked.connect(self.mas_0_2_minutos)
        self.cmbx_eventos.activated[str].connect(self.lista_eventos) 
        self.sp_Box_finf.valueChanged.connect(self.lista_filtros)
        self.sp_Box_fsup.valueChanged.connect(self.lista_filtros)
        self.sp_Box_orden.valueChanged.connect(self.lista_filtros)
        for i in range(0,60):
            self.comboBox_minuto.addItem(str(i))
            self.comboBox_segundo.addItem(str(i))
            if i<24:
                self.comboBox_hora.addItem(str(i))
        lista_filtros = ["Ruido", "FF", "FC","TELESISMO","SISMO","INDEFINIDO","Evento_local","CONTROL"]
        self.Cmb_bx_tipo_evento.addItems(lista_filtros)
        self.parametros=parametros_estaciones()#(nombre_canal_total_,nombre_canal,tipo_canal_,n_canales_,hab_canal)
        self.hab_grafico=self.parametros['HAB_GRAFICO']
        self.pagina=0
        self.Lbl_directorio.setText(self.directorio_trabajo)
        self.Abrir_archivo()
        self.estaciones_eventos=[]
        self.filtros_estaciones=[]
        self.bandera_marcas=1


############################################################
# Médtodo que carga la lista de eventos generados en el archivo puntos.csv
# en el directorio del día procesado.
# EL método lectura_eventos(archivo) da como resultado la lista
    def Abrir_archivo(self):  #Depurado
        
        self.directorios=obtener_directorios(self.archivo)
        self.directorio=self.directorios['Directorio_base']
        self.directorio_dia=self.directorios['Directorio_dia']
        self.directorio_eventos=self.directorios['Directorio_eventos']
        self.directorio_registros=self.directorios['Directorio_registros']
        self.fecha_=obtencion_hora(self.archivo) 
        self.eventos_auxiliar=lectura_archivo(self.directorios['archivo_auxiliar'])
        resultado=lectura_eventos(self.archivo)
        mensaje=resultado[0]
        self.hora_sismos=resultado[1]
        if self.hora_sismos!=0:
            self.cargar_lista_eventos()
            self.grupo_carga.setEnabled(True)
            self.grupo_hora_especifica.setEnabled(True)
            self.grupo_evento.setEnabled(False)
            primera_pendiente = self.buscar_siguiente_marca_pendiente(-1)
            if primera_pendiente is not None:
                self.cmbx_eventos.setCurrentIndex(primera_pendiente)
                self.validar_periodo_evento(mostrar_dialogo=False)
                self.Lbl_Mensajes.setText(f"Actual: Marca {primera_pendiente + 1}. ")
            else:
                self.Lbl_Mensajes.setText("Actual: Marca 1. ")               
        self.Lbl_Mensajes_2.setText(mensaje)
        self.lectura_mseed_dia = self.filtrar_streams_invalidos(leer_mseed(self.archivo, 0))

    def cargar_lista_eventos(self, nuevo_indice=None):
            from PyQt5 import QtCore
            indice_actual = self.cmbx_eventos.currentIndex() if nuevo_indice is None else nuevo_indice
            self.cmbx_eventos.clear() 
            
            self.hora_sismos_extraidos = [
                 int(fila[8]) for fila in self.eventos_auxiliar
                 if len(fila) > 8 and fila[8] != 'Caudales'
                 ]   
            for i in range(0,len(self.hora_sismos)):
                h=self.hora_sismos[i]/(64*3600)
                h_s=str(int(h))
                if int(h)<10:
                    h_s="0"+h_s
                m=(h-int(h))*60
                m_s=str(int(m))
                if int(m)<10:
                    m_s="0"+m_s
                s=int((m-int(m))*60)
                s_s=str(s)
                if s<10:
                    s_s="0"+s_s
                etiqueta = "Marca " + str(i + 1) + ":   " + h_s + ":" + m_s + ":" + s_s
                self.cmbx_eventos.addItem(etiqueta)
                if self.hora_sismos[i] in self.hora_sismos_extraidos:
                    self.cmbx_eventos.setItemData(i, False, QtCore.Qt.UserRole - 1)
           
            if 0 <= indice_actual < self.cmbx_eventos.count():
                self.cmbx_eventos.setCurrentIndex(indice_actual)

    def _marca_en_periodo_activo(self, ticks_marca: int) -> bool:
        """Verifica si una marca (en ticks de 1/64 s) cae dentro de self.periodo."""
        rangos = {
            "00:00 - 12:00": (0.0, 12.0),
            "12:00 - 18:00": (12.0, 18.0),
            "18:00 - 24:00": (18.0, 24.0),
        }
        if self.periodo not in rangos:
            return True
        h = float(ticks_marca) / (64.0 * 3600.0)
        h_ini, h_fin = rangos[self.periodo]
        return h_ini <= h < h_fin

    def buscar_siguiente_marca_pendiente(self, indice_referencia):
        """
        Busca el siguiente evento no procesado (habilitado) en self.hora_sismos.
        Prioriza las marcas que pertenecen al período activo (self.periodo), y si no
        queda ninguna en dicho período, busca en el resto del día.
        Retorna el índice entero si encuentra uno, o None si todos fueron extraídos.
        """
        if not hasattr(self, 'hora_sismos') or not self.hora_sismos:
            return None

        total_marcas = len(self.hora_sismos)
        # 1. Priorizar marcas dentro del período activo (hacia adelante y luego desde el inicio)
        for i in range(indice_referencia + 1, total_marcas):
            if self.hora_sismos[i] not in self.hora_sismos_extraidos and self._marca_en_periodo_activo(self.hora_sismos[i]):
                return i
        for i in range(0, max(0, indice_referencia)):
            if self.hora_sismos[i] not in self.hora_sismos_extraidos and self._marca_en_periodo_activo(self.hora_sismos[i]):
                return i

        # 2. Respaldo general en todo el día
        for i in range(indice_referencia + 1, total_marcas):
            if self.hora_sismos[i] not in self.hora_sismos_extraidos:
                return i
        for i in range(0, max(0, indice_referencia)):
            if self.hora_sismos[i] not in self.hora_sismos_extraidos:
                return i

        return None

    def filtrar_streams_invalidos(self, lista_streams):
        """
        Filtra una lista de objetos Stream, conservando la estructura,
        y descartando aquellos que están vacíos, tienen NaN o son inválidos.

        :param lista_streams: Lista original de Streams o [].
        :return: Lista de la misma longitud con Streams válidos o [].
        """
        from obspy import Stream
        import numpy as np

        lista_filtrada = []
        for i, stream in enumerate(lista_streams):
            if isinstance(stream, Stream) and len(stream) > 0 and len(stream[0].data) > 0:
                try:
                    # Verificamos que los datos no tengan NaN
                    if not np.isnan(stream[0].data).any():
                        lista_filtrada.append(stream)
                    else:
                        print(f"[Descartado] Canal {i} con NaN en los datos")
                        lista_filtrada.append([])
                except Exception as e:
                    print(f"[Descartado] Canal {i} inválido: {e}")
                    lista_filtrada.append([])
            else:
                lista_filtrada.append([])  # Mantener estructura
        return lista_filtrada

    def copiar_stream_dia__(self):
        """Liberar completamente la memoria anterior antes de copiar"""
        print("Copiando el stream del dia")
    
        # PASO 1: Liberar streams individuales ANTES de eliminar la lista
        if hasattr(self, 'trCanal') and self.trCanal:
            for stream in self.trCanal:
                if isinstance(stream, Stream):
                    try:
                        stream.clear()  # Limpiar datos internos del stream
                    except:
                        pass
                del stream  # Eliminar referencia individual
            self.trCanal.clear()  # Limpiar lista
            del self.trCanal      # Eliminar lista
        # PASO 2: Forzar recolección DESPUÉS de eliminar referencias
        gc.collect()
        # PASO 3: Ahora crear nueva copia
        self.trCanal = []
        for idx, stream in enumerate(self.lectura_mseed_dia):
            if isinstance(stream, Stream):
                try:
                    copia = stream.copy()
                    self.trCanal.append(copia)
                except Exception as e:
                    print(f"⚠️ Error copiando stream en posición {idx}: {e}")
                    self.trCanal.append([])
            else:
                self.trCanal.append([])

    def guardar_evento(self):
        try:
            with open(self.directorios['archivo_auxiliar'], 'w', encoding='utf-8') as file:
                # escribir normalmente
                pass
        except PermissionError as e:
            print("Archivo ocupado:", e)
        except Exception as e:
            print("Otro error:", e)
        self.visor_limpiar_completo()
        if hasattr(self, 'canvas') and self.canvas:
            self.canvas.draw()
        bandera_ajuste=0
        if self.chkBx_ajuste.checkState()==2:
            bandera_ajuste=1
        n_evento = self.cmbx_eventos.currentIndex() + 1
        tipo_evento = self.Cmb_bx_tipo_evento.currentText()
        fecha_real = self.tiempo + self.t_inicio  # Usado solo para generar nombre
        nombre_sis = fecha_real.strftime('%Y%m%d_%H%M%S.sis')
        ahora = datetime.now()
        estaciones=""
        for i,n_estacion in enumerate(self.estaciones_eventos_total):
            indice=int(n_estacion)
            aporta="0"
            if n_estacion in self.estaciones_eventos:
                aporta="1"
            estacion=self.parametros['CODIGO'][indice]+self.parametros['COMPONENTE'][indice]+aporta+self.filtros_estaciones[i]+" "
            estaciones=estaciones+estacion
        indice_guardado = self.cmbx_eventos.currentIndex()
        # Si se trabaja con 'RSA' o 'Todo el día' y el turno del evento ya tiene un responsable asignado,
        # preservar dicho responsable; caso contrario asignar self.responsable
        responsable_marca = self.responsable
        try:
            turnos_dia = obtener_responsables_turnos_dia(self.archivo)
            h_ev = fecha_real.hour
            idx_t = 0 if h_ev < 12 else (1 if h_ev < 18 else 2)
            duenio_t = turnos_dia[idx_t]["responsable"]
            if turnos_dia[idx_t]["procesado"] and duenio_t not in ("", "RSA"):
                responsable_marca = duenio_t
        except Exception:
            pass
        evento_auxiliar = (n_evento, nombre_sis, tipo_evento, ahora, self.t_inicio, self.t_final, responsable_marca, estaciones, self.hora_sismos[indice_guardado])
        self.eventos_auxiliar.append(evento_auxiliar)
        escritura_archivo(self.directorios['archivo_auxiliar'], self.eventos_auxiliar)
        if str(tipo_evento).strip().upper() == "CONTROL" and "CHA2" in estaciones.upper():
            try:
                res_cha2 = registrar_evento_control_cha2(self.directorio_trabajo, nombre_sis)
                if res_cha2:
                    dt_prox = res_cha2.get("dt_proximo")
                    prox_txt = dt_prox.strftime("%Y-%m-%d %H:%M") if dt_prox else "-"
                    accion_txt = "actualizado" if res_cha2.get("reemplazado") else "registrado"
                    self.Lbl_Mensajes_2.setText(
                        f"CHA2 CONTROL {accion_txt} en caudales.csv (Q={res_cha2['caudal']} cm³/s) | "
                        f"Próximo esperado: {prox_txt}"
                    )
            except Exception as exc_cha2:
                print(f"Aviso actualizando caudales.csv para CHA2 CONTROL: {exc_cha2}")
        self.cargar_lista_eventos(nuevo_indice=indice_guardado)

        # Buscar siguiente marca no procesada (habilitada)
        siguiente = self.buscar_siguiente_marca_pendiente(indice_guardado)
        if siguiente is not None:
            self.cmbx_eventos.setCurrentIndex(siguiente)
            en_periodo = self.validar_periodo_evento(mostrar_dialogo=False)
            if siguiente < indice_guardado:
                self.Lbl_Mensajes.setText(f"Actual: Marca {siguiente + 1} (pendiente previa)")
            else:
                self.Lbl_Mensajes.setText(f"Actual: Marca {siguiente + 1}")
            if not en_periodo:
                self.Lbl_Mensajes.setText(self.Lbl_Mensajes.text() + f" [Fuera de turno {self.periodo}]")
        else:
            self.Btn_eventos.setEnabled(False)
            self.Lbl_Mensajes.setText("¡Todas las marcas del día han sido extraídas!")
            QMessageBox.information(
                self.window(),
                "Extracción Completa",
                "Todas las marcas del día han sido extraídas exitosamente."
            )

        self.Lbl_Mensajes_2.setText(f"Ultimo : Marca {indice_guardado + 1}")
        self.grupo_evento.setEnabled(False)
    
    def lista_filtros(self, text):
        text = f"f_inf={self.sp_Box_finf.value()}  f_sup={self.sp_Box_fsup.value()}  orden={self.sp_Box_orden.value()}"
        self.Lbl_Mensajes_2.setText(text)


    def cargar_eventos(self):
        self.grupo_evento.setEnabled(True)
        self.grupo_guardar.setEnabled(False)
        self.grupo_cortar.setEnabled(True)
        self.grupo_desplazar.setEnabled(False)
        self.bandera_marcas=1
        self.estaciones_eventos=[]
        self.filtros_estaciones=[]
        for i in range(0, len(self.parametros['CODIGO'])):#Verifica todos los archivos MSEED de registro continuo encontrados en la base de datos.
            nombreMseed = self.directorio_registros+"/"+self.parametros['CODIGO'][i]+self.fecha_.strftime('_%Y%m%d_%H%M%S.mseed')
            try:
                auxiliar=open(nombreMseed,'r')
                auxiliar.close
                self.estaciones_eventos.append(int(self.parametros['NUM_ESTACION'][i]))
                self.filtros_estaciones.append('000000')
            except FileNotFoundError:
                pass
        self.estaciones_eventos_total=self.estaciones_eventos
        hora_sismo=lectura_eventos(self.archivo)[1]
        a= self.cmbx_eventos.currentIndex()
        
        self.copiar_stream_dia()
        self.tiempo = obtencion_hora(self.archivo)
        hora=self.tiempo.hour
        minuto=self.tiempo.minute
        segundo=self.tiempo.second
        hora_inicio=(hora*3600+minuto*60+segundo)
        tiempo_segundo=(hora_sismo[a])/64-hora_inicio  #t=trCanal[0][0].stats.starttime
        self.t_inicio=tiempo_segundo-420
        self.t_final=tiempo_segundo+420
        #el metodo grafico_evento grafica el evento con los canales habilitados en trCanal(los 16 canales 
        #del registro contínuo, con t_inicio y t_final como límites)
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        self.Lbl_Mensajes.setText("Actual: Evento " + str(a+1)) #self.Lbl_Mensajes.setText("Evento " + str(a)+"    Hora:"+text)
        
    def cargar_eventos_fijo(self):
        # Limpia la figura antes de graficar un nuevo evento
        self.grupo_evento.setEnabled(True)
        self.grupo_guardar.setEnabled(False)
        self.grupo_cortar.setEnabled(True)
        self.grupo_desplazar.setEnabled(False)
        tiempo_segundo=self.comboBox_hora.currentIndex()*3600+self.comboBox_minuto.currentIndex()*60+self.comboBox_segundo.currentIndex()
        self.copiar_stream_dia()
        self.bandera_marcas=1
        self.estaciones_eventos=[]
        self.filtros_estaciones=[]
        for i in range(0, len(self.parametros['CODIGO'])):#Verifica todos los archivos MSEED de registro continuo encontrados en la base de datos.
            nombreMseed = self.directorio_registros+"/"+self.parametros['CODIGO'][i]+self.fecha_.strftime('_%Y%m%d_%H%M%S.mseed')
            try:
                auxiliar=open(nombreMseed,'r')
                auxiliar.close
                self.estaciones_eventos.append(int(self.parametros['NUM_ESTACION'][i]))
                self.filtros_estaciones.append('000000')
            except FileNotFoundError:
                pass
        self.estaciones_eventos_total=self.estaciones_eventos
        self.t_inicio=tiempo_segundo-420
        self.t_final=tiempo_segundo+420
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        self.grupo_evento.setEnabled(True)       
    
    def validar_periodo_evento(self, mostrar_dialogo=True):
        periodo = [(0, 120000), (120000, 180000), (180000, 240000)]
        diccionario_periodo = {
            "00:00 - 12:00": 0,
            "12:00 - 18:00": 1,
            "18:00 - 24:00": 2,
        }
        self.grupo_evento.setEnabled(False)
        hora_str = self.cmbx_eventos.currentText()[-8:]
        try:
            var_tiempo = int(hora_str[:2] + hora_str[3:5] + hora_str[6:8])
        except (ValueError, IndexError):
            self.Btn_eventos.setEnabled(False)
            return False

        # Determinar a qué turno (0=12H, 1=18H, 2=24H) pertenece la hora del evento
        if var_tiempo < 120000:
            idx_turno_ev = 0
        elif var_tiempo < 180000:
            idx_turno_ev = 1
        else:
            idx_turno_ev = 2

        # Control de propiedad de turno: si no es 'RSA' y el turno pertenece a otro responsable, inhibir
        if (self.responsable or "").strip() != "RSA":
            try:
                turnos_dia = obtener_responsables_turnos_dia(self.archivo)
                info_t = turnos_dia[idx_turno_ev]
                duenio_t = info_t["responsable"]
                if info_t["procesado"] and duenio_t not in ("", "RSA", (self.responsable or "").strip()):
                    self.Btn_eventos.setEnabled(False)
                    if mostrar_dialogo:
                        QMessageBox.warning(
                            self,
                            "Turno de otro responsable",
                            f"Esta marca pertenece al período {info_t['periodo']} ({info_t['etiqueta']}), "
                            f"asignado a «{duenio_t}».\n\n"
                            f"Para acceder a turnos de otros responsables debe ingresar con el usuario «RSA».",
                        )
                    return False
            except Exception:
                pass

        # Si el período es 'Todo el día' (o vacío), no hay restricción horaria
        if self.periodo not in diccionario_periodo:
            self.Btn_eventos.setEnabled(True)
            return True

        index_periodo = diccionario_periodo[self.periodo]
        minimo = periodo[index_periodo][0]
        maximo = periodo[index_periodo][1]
        if minimo <= var_tiempo < maximo:
            self.Btn_eventos.setEnabled(True)
            return True
        else:
            self.Btn_eventos.setEnabled(False)
            if mostrar_dialogo:
                QMessageBox.information(self, 'Advertencia', 'Periodo incorrecto.')
            return False

    def lista_eventos(self, text):
        self.validar_periodo_evento(mostrar_dialogo=True)

    def cambio_pagina(self):
        self.copiar_stream_dia()
        self.pagina=self.pagina+1
        auxiliar=self.pagina*6
        if auxiliar > len(self.estaciones_eventos):
            self.pagina=0
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def mas_6_minutos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio+360
        self.t_final=self.t_final+360
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def menos_6_minutos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio-360
        self.t_final=self.t_final-360
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def mas_2_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio+2
        self.t_final=self.t_final+2
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def mas_10_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio+10
        self.t_final=self.t_final+10
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        
    def mas_30_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio+30
        self.t_final=self.t_final+30
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        
    def menos_2_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio-2
        self.t_final=self.t_final-2
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def menos_10_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio-10
        self.t_final=self.t_final-10
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        
    def menos_30_segundos(self):
        self.copiar_stream_dia()
        self.t_inicio=self.t_inicio-30
        self.t_final=self.t_final-30
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def cortar_evento(self):
        self.copiar_stream_dia()
        self.bandera_marcas=0
        self.t_inicio=self.t_inicio+410
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        self.grupo_cortar.setEnabled(False)
        self.grupo_desplazar.setEnabled(True)
        self.grupo_guardar.setEnabled(True)

    def menos_3_minutos(self):
        self.t_final=self.t_final-180
        aux=self.t_final-self.t_inicio
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,0,aux,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def menos_1_minutos(self):
        self.t_final=self.t_final-60
        aux=self.t_final-self.t_inicio
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,0,aux,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        
    def menos_0_5_minutos(self):
        self.t_final=self.t_final-30
        aux=self.t_final-self.t_inicio
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,0,aux,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
    
    def menos_0_2_minutos(self):
        self.t_final=self.t_final-10
        aux=self.t_final-self.t_inicio
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,0,aux,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def mas_3_minutos(self):
        self.copiar_stream_dia()
        self.t_final=self.t_final+180
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def mas_1_minutos(self):
        self.copiar_stream_dia()
        self.t_final=self.t_final+60
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
        
    def mas_0_5_minutos(self):
        self.copiar_stream_dia()
        self.t_final=self.t_final+30
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)
    
    def mas_0_2_minutos(self):
        self.copiar_stream_dia()
        self.t_final=self.t_final+10
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)

    def filtrar_evento(self):
        b = self.sp_Box_finf.value() | self.sp_Box_fsup.value() | self.sp_Box_orden.value()
        if b != 0:
            self.copiar_stream_dia()
            self.visor_limpiar_completo()
            filtro_evento(self.visor, self.trCanal, self.sp_Box_finf.value(), self.sp_Box_fsup.value(), self.sp_Box_orden.value(), self.t_inicio, self.t_final, self.estaciones_eventos, self.hab_grafico, self.bandera_marcas, self.pagina, self.filtros_estaciones, self.estaciones_eventos_total, self.Btn_estaciones.isEnabled())


    def copiar_stream_dia(self):
        """Copia streams del día de forma segura y limpia"""
        self.trCanal = [
            stream.copy() if (isinstance(stream, Stream) and len(stream) > 0) else []
            for stream in self.lectura_mseed_dia
        ]

    def recargar_evento(self):
        self.copiar_stream_dia()
        self.visor_limpiar_completo()
        grafico_evento_int(self.visor,self.trCanal,self.t_inicio,self.t_final,self.estaciones_eventos,self.hab_grafico,self.bandera_marcas,self.pagina)        

    def verificar_estaciones(self):
        dialogo = estaciones_(self.hab_grafico, self.estaciones_eventos, self.filtros_estaciones, self)
        dialogo.exec_()
        self.recargar_evento()



    def visor_limpiar_completo(self):
        """Limpieza segura de la figura antes de cada gráfico nuevo y refresco de lienzo"""
        if hasattr(self, 'visor') and self.visor:
            try:
                for ax in self.visor.get_axes():
                    ax.clear()
            except Exception:
                pass
            try:
                self.visor.clear()
            except Exception:
                pass
            if hasattr(self, 'canvas') and self.canvas:
                try:
                    self.canvas.draw()
                except Exception:
                    pass

    def limpiar_estado(self):
        """Limpia figuras y buffers sismológicos antes de cerrar."""
        try:
            if hasattr(self, 'visor') and self.visor is not None:
                self.visor.clf()
                self.visor = None
            if hasattr(self, 'lectura_mseed_dia'):
                self.lectura_mseed_dia = None
            if hasattr(self, 'trCanal'):
                self.trCanal = None
            gc.collect()
        except Exception as e:
            print(f"Aviso en limpieza de Extraer_evento: {e}")

    def Salir_(self):
        """Método de salida interactivo con confirmación de guardado de informe"""
        print("🚪 Iniciando proceso de salida de extracción...")
        padre_dialogo = self.window() if self.window() is not None else self
        resp = QMessageBox.question(
            padre_dialogo,
            "¡Importante!",
            "  ¿Guardar informe?\nSolo guardar definitivo\n  de 12H, 18H o 24H",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if resp == QMessageBox.Yes:
            try:
                extraer_dia(self.archivo, self.responsable, False)
                print("📋 Informe guardado correctamente")
            except Exception as e:
                print(f"❌ Error guardando informe: {e}")
                QMessageBox.warning(padre_dialogo, "Error", f"No se pudo guardar el informe: {e}")
        
        self.close()

    def closeEvent(self, event):
        """Notificar cierre a la ventana principal de forma estándar y segura"""
        self.limpiar_estado()
        if hasattr(self, 'cerrado'):
            try:
                self.cerrado.emit()
            except Exception:
                pass
        event.accept()

def _distancia_haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia geodésica aproximada en kilómetros entre dos coordenadas (grados)."""
    radio_tierra_km = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return radio_tierra_km * c


class estaciones_(QDialog):

    def __init__(self, hab_grafico, estaciones_eventos, filtros, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.parametros = parametros_estaciones()
        self.estaciones_eventos = list(estaciones_eventos)
        self.filtros = filtros
        self.numero_estaciones = len(self.estaciones_eventos)
        self.hab_grafico = hab_grafico
        self._actualizando_ui = False
        self._estacion_referencia_cercanas = None

        secundaria_ui = os.path.join(ruta_ui, "secundaria.ui")
        if os.path.isfile(secundaria_ui):
            uic.loadUi(secundaria_ui, self)
        self.setWindowTitle("Selección de Estaciones y Filtros")
        self.resize(650, 620)
        self.setMinimumSize(620, 460)

        self.ck_box_hab_canal = {}
        self.lbl_nombre = {}
        self.lbl_codigo = {}
        self.ck_box_filtro = {}
        self.spbox_fil_orden = {}
        self.spbox_fil_finf = {}
        self.spbox_fil_fsup = {}
        self.spbox_canal = {}

        # Layout principal con cabecera fija, área desplazable de estaciones y barra inferior
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(10, 10, 10, 10)
        layout_principal.setSpacing(8)

        # Cabecera de columnas
        encabezado_widget = QWidget(self)
        grid_cab = QGridLayout(encabezado_widget)
        grid_cab.setContentsMargins(6, 2, 22, 2)
        grid_cab.setHorizontalSpacing(8)
        cabeceras = [
            ("ESTACIÓN", 155, Qt.AlignLeft),
            ("CÓDIGO", 55, Qt.AlignCenter),
            ("PLOT", 40, Qt.AlignCenter),
            ("CANAL", 48, Qt.AlignCenter),
            ("FILTRO", 48, Qt.AlignCenter),
            ("ORDEN", 50, Qt.AlignCenter),
            ("f inf.", 50, Qt.AlignCenter),
            ("f sup.", 50, Qt.AlignCenter),
        ]
        for col, (txt, ancho, alig) in enumerate(cabeceras):
            lbl = QLabel(txt, encabezado_widget)
            lbl.setFixedWidth(ancho)
            lbl.setAlignment(alig | Qt.AlignVCenter)
            lbl.setStyleSheet("font-weight: bold;")
            grid_cab.addWidget(lbl, 0, col)
        layout_principal.addWidget(encabezado_widget)

        # Área desplazable para soportar cualquier cantidad de estaciones sin solapamiento
        self.scroll_estaciones = QScrollArea(self)
        self.scroll_estaciones.setWidgetResizable(True)
        self.scroll_estaciones.setFrameShape(QFrame.StyledPanel)
        self.contenedor_filas = QWidget()
        self.grid_filas = QGridLayout(self.contenedor_filas)
        self.grid_filas.setContentsMargins(6, 6, 6, 6)
        self.grid_filas.setHorizontalSpacing(8)
        self.grid_filas.setVerticalSpacing(4)
        self.grid_filas.setAlignment(Qt.AlignTop)
        self.scroll_estaciones.setWidget(self.contenedor_filas)
        layout_principal.addWidget(self.scroll_estaciones, 1)

        # Separador visual antes del panel de controles
        sep = QFrame(self)
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        layout_principal.addWidget(sep)

        # Panel inferior organizado en 3 áreas bien diferenciadas:
        # 1) Acciones globales (PLOT TODOS / FILTRO TODOS apilados)
        # 2) Selección por grupo y cercanía (ANALÓGICOS + futuros grupos + MÁS CERCANAS)
        # 3) Botones de acción (Todas / Salir)
        panel_inferior = QHBoxLayout()
        panel_inferior.setSpacing(10)

        # --- Área 1: Acciones globales ---
        self.grp_acciones_globales = QGroupBox("Acciones globales", self)
        layout_globales = QVBoxLayout(self.grp_acciones_globales)
        layout_globales.setContentsMargins(10, 6, 12, 6)
        layout_globales.setSpacing(6)

        self.ck_box_todos = QCheckBox("PLOT TODOS", self.grp_acciones_globales)
        self.ck_box_todos.setChecked(True)
        layout_globales.addWidget(self.ck_box_todos)

        self.ck_box_filtros = QCheckBox("FILTRO TODOS", self.grp_acciones_globales)
        self.ck_box_filtros.setChecked(False)
        layout_globales.addWidget(self.ck_box_filtros)

        panel_inferior.addWidget(self.grp_acciones_globales, 0)

        # --- Área 2: Selección por grupo y cercanía (extensible para nuevos filtros) ---
        self.grp_seleccion_grupos = QGroupBox("Selección por grupo y cercanía", self)
        layout_grupos = QVBoxLayout(self.grp_seleccion_grupos)
        layout_grupos.setContentsMargins(10, 6, 10, 6)
        layout_grupos.setSpacing(6)

        # Subfila superior: checkboxes de grupos de estaciones (listo para añadir más grupos)
        self.fila_grupos_estaciones = QHBoxLayout()
        self.fila_grupos_estaciones.setSpacing(12)

        self.ck_box_analogicos = QCheckBox("ANALÓGICOS (16)", self.grp_seleccion_grupos)
        self.ck_box_analogicos.setToolTip(
            "Marca las 16 primeras estaciones habilitadas (red analógica, índices 0–15) presentes en el evento."
        )
        self.ck_box_analogicos.setChecked(False)
        self.fila_grupos_estaciones.addWidget(self.ck_box_analogicos)
        self.fila_grupos_estaciones.addStretch(1)
        layout_grupos.addLayout(self.fila_grupos_estaciones)

        # Subfila inferior: selección condicionada por cercanía geográfica
        fila_cercanas = QHBoxLayout()
        fila_cercanas.setSpacing(8)

        self.ck_box_cercanas = QCheckBox("MÁS CERCANAS", self.grp_seleccion_grupos)
        self.ck_box_cercanas.setToolTip(
            "Disponible solo cuando hay exactamente 1 estación marcada en PLOT. "
            "Busca y marca las estaciones con señal dentro del radio indicado."
        )
        self.ck_box_cercanas.setChecked(False)
        self.ck_box_cercanas.setEnabled(False)
        fila_cercanas.addWidget(self.ck_box_cercanas)

        self.spbox_radio_km = QSpinBox(self.grp_seleccion_grupos)
        self.spbox_radio_km.setRange(5, 500)
        self.spbox_radio_km.setSingleStep(5)
        self.spbox_radio_km.setValue(50)
        self.spbox_radio_km.setSuffix(" km")
        self.spbox_radio_km.setFixedWidth(78)
        self.spbox_radio_km.setToolTip("Radio geográfico en kilómetros desde la estación de referencia.")
        fila_cercanas.addWidget(self.spbox_radio_km)

        self.lbl_estado_cercanas = QLabel("Marque 1 estación para buscar cercanas", self.grp_seleccion_grupos)
        self.lbl_estado_cercanas.setStyleSheet("color: #546E7A; font-size: 8.5pt;")
        fila_cercanas.addWidget(self.lbl_estado_cercanas, 1)

        layout_grupos.addLayout(fila_cercanas)
        panel_inferior.addWidget(self.grp_seleccion_grupos, 1)

        # --- Área 3: Botones de acción ---
        col_botones = QVBoxLayout()
        col_botones.setSpacing(6)
        col_botones.addStretch(1)

        self.btn_mostrar_todas = QPushButton("Mostrar todas", self)
        self.btn_mostrar_todas.setMinimumWidth(88)
        self.btn_mostrar_todas.setToolTip(
            "Muestra todas las estaciones con señal en el evento (incluyendo las desmarcadas previamente)."
        )
        self.btn_mostrar_todas.clicked.connect(self.mostrar_todas_estaciones)
        col_botones.addWidget(self.btn_mostrar_todas)

        self.Btn_salir = QPushButton("Salir", self)
        self.Btn_salir.setMinimumWidth(88)
        self.Btn_salir.clicked.connect(self.Salir_)
        col_botones.addWidget(self.Btn_salir)

        panel_inferior.addLayout(col_botones, 0)
        layout_principal.addLayout(panel_inferior)

        # Conexión de señales globales
        self.ck_box_todos.toggled.connect(self.validar)
        self.ck_box_filtros.toggled.connect(self.validar_filtros)
        self.ck_box_analogicos.toggled.connect(self.validar_analogicos)
        self.ck_box_cercanas.toggled.connect(self.validar_cercanas)
        self.spbox_radio_km.valueChanged.connect(self._al_cambiar_radio_cercanas)

        # Poblar tabla inicial con las estaciones recibidas (todas marcadas al abrir)
        marcadas_iniciales = set(int(c) for c in self.estaciones_eventos)
        self._construir_filas_estaciones(self.estaciones_eventos, marcadas_iniciales)
        self._actualizar_estado_controles()

    def _capturar_estado_actual(self):
        """Preserva en memoria qué estaciones están marcadas y sus parámetros de canal/filtro."""
        marcadas = set()
        filtros_ui = {}
        canales_ui = {}
        for i in range(self.numero_estaciones):
            canal_ = int(self.estaciones_eventos[i])
            if i in self.ck_box_hab_canal and self.ck_box_hab_canal[i].isChecked():
                marcadas.add(canal_)
            if i in self.spbox_canal:
                canales_ui[canal_] = self.spbox_canal[i].value()
            if i in self.ck_box_filtro:
                if self.ck_box_filtro[i].isChecked():
                    filtros_ui[canal_] = (
                        True,
                        self.spbox_fil_orden[i].value(),
                        self.spbox_fil_finf[i].value(),
                        self.spbox_fil_fsup[i].value(),
                    )
                else:
                    filtros_ui[canal_] = (
                        False,
                        self.spbox_fil_orden[i].value(),
                        self.spbox_fil_finf[i].value(),
                        self.spbox_fil_fsup[i].value(),
                    )
        return marcadas, filtros_ui, canales_ui

    def _construir_filas_estaciones(self, lista_canales, marcadas_set, filtros_ui=None, canales_ui=None):
        """Reconstruye dinámicamente las filas del área desplazable."""
        self._actualizando_ui = True
        try:
            # Limpiar widgets previos del grid
            while self.grid_filas.count():
                item = self.grid_filas.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()

            self.estaciones_eventos = [int(c) for c in lista_canales]
            self.numero_estaciones = len(self.estaciones_eventos)
            self.ck_box_hab_canal = {}
            self.lbl_nombre = {}
            self.lbl_codigo = {}
            self.ck_box_filtro = {}
            self.spbox_fil_orden = {}
            self.spbox_fil_finf = {}
            self.spbox_fil_fsup = {}
            self.spbox_canal = {}

            nombre_canal_total_ = self.parametros['NOMBRE']
            nombre_canal = self.parametros['CODIGO']
            componente_canal = self.parametros['COMPONENTE']
            filtros_ui = filtros_ui or {}
            canales_ui = canales_ui or {}

            for i in range(self.numero_estaciones):
                canal_ = int(self.estaciones_eventos[i])

                self.lbl_nombre[i] = QLabel(str(nombre_canal_total_[canal_]), self.contenedor_filas)
                self.lbl_nombre[i].setFixedWidth(155)
                self.grid_filas.addWidget(self.lbl_nombre[i], i, 0)

                self.lbl_codigo[i] = QLabel(str(nombre_canal[canal_]), self.contenedor_filas)
                self.lbl_codigo[i].setFixedWidth(55)
                self.lbl_codigo[i].setAlignment(Qt.AlignCenter)
                self.grid_filas.addWidget(self.lbl_codigo[i], i, 1)

                self.ck_box_hab_canal[i] = QCheckBox(self.contenedor_filas)
                self.ck_box_hab_canal[i].setFixedWidth(40)
                self.ck_box_hab_canal[i].setChecked(canal_ in marcadas_set)
                self.ck_box_hab_canal[i].toggled.connect(self._al_cambiar_seleccion_estacion)
                self.grid_filas.addWidget(self.ck_box_hab_canal[i], i, 2, Qt.AlignCenter)

                self.spbox_canal[i] = QSpinBox(self.contenedor_filas)
                self.spbox_canal[i].setFixedWidth(48)
                self.spbox_canal[i].setRange(1, 3)
                val_comp = canales_ui.get(canal_, int(componente_canal[canal_]))
                self.spbox_canal[i].setValue(val_comp)
                self.grid_filas.addWidget(self.spbox_canal[i], i, 3, Qt.AlignCenter)

                if canal_ in filtros_ui:
                    fil_activo, val_orden, val_inf, val_sup = filtros_ui[canal_]
                else:
                    indice = self.parent.estaciones_eventos_total.index(canal_)
                    orden = int(self.filtros[indice][0:2])
                    f_inf = int(self.filtros[indice][2:4])
                    f_sup = int(self.filtros[indice][4:6])
                    if orden:
                        fil_activo, val_orden, val_inf, val_sup = True, orden, f_inf, f_sup
                    else:
                        fil_activo, val_orden, val_inf, val_sup = False, 2, 1, 10

                self.ck_box_filtro[i] = QCheckBox(self.contenedor_filas)
                self.ck_box_filtro[i].setFixedWidth(48)
                self.ck_box_filtro[i].setChecked(fil_activo)
                self.grid_filas.addWidget(self.ck_box_filtro[i], i, 4, Qt.AlignCenter)

                self.spbox_fil_orden[i] = QSpinBox(self.contenedor_filas)
                self.spbox_fil_orden[i].setFixedWidth(50)
                self.spbox_fil_orden[i].setRange(1, 10)
                self.spbox_fil_orden[i].setValue(val_orden)
                self.grid_filas.addWidget(self.spbox_fil_orden[i], i, 5, Qt.AlignCenter)

                self.spbox_fil_finf[i] = QSpinBox(self.contenedor_filas)
                self.spbox_fil_finf[i].setFixedWidth(50)
                self.spbox_fil_finf[i].setRange(1, 10)
                self.spbox_fil_finf[i].setValue(val_inf)
                self.grid_filas.addWidget(self.spbox_fil_finf[i], i, 6, Qt.AlignCenter)

                self.spbox_fil_fsup[i] = QSpinBox(self.contenedor_filas)
                self.spbox_fil_fsup[i].setFixedWidth(50)
                self.spbox_fil_fsup[i].setRange(5, 20)
                self.spbox_fil_fsup[i].setValue(val_sup)
                self.grid_filas.addWidget(self.spbox_fil_fsup[i], i, 7, Qt.AlignCenter)
        finally:
            self._actualizando_ui = False

    def _asegurar_todas_visibles(self):
        """Expande la vista a todas las estaciones con señal del evento si estaba filtrada."""
        total = [int(c) for c in getattr(self.parent, 'estaciones_eventos_total', self.estaciones_eventos)]
        if len(self.estaciones_eventos) < len(total):
            marcadas, filtros_ui, canales_ui = self._capturar_estado_actual()
            self._construir_filas_estaciones(total, marcadas, filtros_ui, canales_ui)

    def _obtener_estaciones_marcadas(self):
        """Retorna la lista de índices de estación (`canal_`) actualmente marcados en PLOT."""
        marcadas = []
        for i in range(self.numero_estaciones):
            if self.ck_box_hab_canal[i].isChecked():
                marcadas.append(int(self.estaciones_eventos[i]))
        return marcadas

    def _coordenadas_estacion(self, canal_):
        """Devuelve `(lat, lon)` en float para el índice de estación, o `None` si no es válido."""
        try:
            lat = float(self.parametros['LATITUD'][canal_])
            lon = float(self.parametros['LONGITUD'][canal_])
            if lat == 0.0 and lon == 0.0:
                return None
            return (lat, lon)
        except (ValueError, TypeError, IndexError, KeyError):
            return None

    def _actualizar_estado_controles(self):
        """Actualiza la habilitación de `MÁS CERCANAS`, `Mostrar todas` y la etiqueta informativa."""
        total = getattr(self.parent, 'estaciones_eventos_total', self.estaciones_eventos)
        faltan = max(0, len(total) - self.numero_estaciones)
        if faltan > 0:
            self.btn_mostrar_todas.setText(f"Mostrar todas (+{faltan})")
            self.btn_mostrar_todas.setEnabled(True)
        else:
            self.btn_mostrar_todas.setText(f"Todas ({len(total)})")
            self.btn_mostrar_todas.setEnabled(False)

        marcadas = self._obtener_estaciones_marcadas()
        if self.ck_box_cercanas.isChecked():
            self.ck_box_cercanas.setEnabled(True)
        elif len(marcadas) == 1:
            cod_ref = str(self.parametros['CODIGO'][marcadas[0]])
            coords = self._coordenadas_estacion(marcadas[0])
            if coords is not None:
                self.ck_box_cercanas.setEnabled(True)
                self.lbl_estado_cercanas.setText(f"Ref. lista: {cod_ref} (marque MÁS CERCANAS)")
            else:
                self.ck_box_cercanas.setEnabled(False)
                self.lbl_estado_cercanas.setText(f"{cod_ref} sin coordenadas geográficas")
        else:
            self.ck_box_cercanas.setEnabled(False)
            self.lbl_estado_cercanas.setText("Marque 1 estación para buscar cercanas")

    def _al_cambiar_seleccion_estacion(self):
        if self._actualizando_ui:
            return
        # Si el usuario modifica manualmente los checkboxes, desacoplar los modos automáticos sin borrar su selección
        self._actualizando_ui = True
        try:
            marcadas = self._obtener_estaciones_marcadas()
            self.ck_box_todos.setChecked(self.numero_estaciones > 0 and len(marcadas) == self.numero_estaciones)
            if self.ck_box_analogicos.isChecked():
                self.ck_box_analogicos.setChecked(False)
            if self.ck_box_cercanas.isChecked():
                self.ck_box_cercanas.setChecked(False)
                self._estacion_referencia_cercanas = None
        finally:
            self._actualizando_ui = False
        self._actualizar_estado_controles()

    def mostrar_todas_estaciones(self):
        """Despliega todas las estaciones con señal en el evento manteniendo las marcas actuales."""
        self._asegurar_todas_visibles()
        self._actualizando_ui = True
        try:
            marcadas = self._obtener_estaciones_marcadas()
            self.ck_box_todos.setChecked(self.numero_estaciones > 0 and len(marcadas) == self.numero_estaciones)
        finally:
            self._actualizando_ui = False
        self._actualizar_estado_controles()

    def validar(self):
        if self._actualizando_ui:
            return
        self._actualizando_ui = True
        try:
            marcar = self.ck_box_todos.isChecked()
            self.ck_box_analogicos.setChecked(False)
            self.ck_box_cercanas.setChecked(False)
            self._estacion_referencia_cercanas = None
            for i in range(self.numero_estaciones):
                self.ck_box_hab_canal[i].setChecked(marcar)
        finally:
            self._actualizando_ui = False
        self._actualizar_estado_controles()

    def validar_filtros(self):
        if self.ck_box_filtros.isChecked():
            for i in range(self.numero_estaciones):
                if self.ck_box_hab_canal[i].isChecked():
                    self.ck_box_filtro[i].setChecked(True)
        else:
            for i in range(self.numero_estaciones):
                self.ck_box_filtro[i].setChecked(False)

    def validar_analogicos(self):
        """Marca las 16 primeras estaciones habilitadas (índices 0..15) presentes en el evento."""
        if self._actualizando_ui:
            return
        if self.ck_box_analogicos.isChecked():
            # Expandir primero para no omitir ninguna estación analógica oculta previamente
            self._asegurar_todas_visibles()
            self._actualizando_ui = True
            try:
                self.ck_box_todos.setChecked(False)
                self.ck_box_cercanas.setChecked(False)
                self._estacion_referencia_cercanas = None
                for i in range(self.numero_estaciones):
                    canal_ = int(self.estaciones_eventos[i])
                    self.ck_box_hab_canal[i].setChecked(canal_ < 16)
            finally:
                self._actualizando_ui = False
        else:
            self._actualizando_ui = True
            try:
                for i in range(self.numero_estaciones):
                    canal_ = int(self.estaciones_eventos[i])
                    if canal_ < 16:
                        self.ck_box_hab_canal[i].setChecked(False)
            finally:
                self._actualizando_ui = False
        self._actualizar_estado_controles()

    def _aplicar_seleccion_cercanas(self, canal_ref: int):
        """Marca la estación de referencia y todas las estaciones dentro de `spbox_radio_km`."""
        coords_ref = self._coordenadas_estacion(canal_ref)
        if coords_ref is None:
            return
        radio_km = float(self.spbox_radio_km.value())
        lat_r, lon_r = coords_ref
        cod_ref = str(self.parametros['CODIGO'][canal_ref])

        self._asegurar_todas_visibles()
        self._actualizando_ui = True
        conteo = 0
        try:
            self.ck_box_todos.setChecked(False)
            self.ck_box_analogicos.setChecked(False)
            for i in range(self.numero_estaciones):
                canal_ = int(self.estaciones_eventos[i])
                if canal_ == canal_ref:
                    self.ck_box_hab_canal[i].setChecked(True)
                    conteo += 1
                    continue
                coords_i = self._coordenadas_estacion(canal_)
                if coords_i is not None:
                    dist = _distancia_haversine_km(lat_r, lon_r, coords_i[0], coords_i[1])
                    cerca = dist <= radio_km
                else:
                    cerca = False
                self.ck_box_hab_canal[i].setChecked(cerca)
                if cerca:
                    conteo += 1
        finally:
            self._actualizando_ui = False

        self.lbl_estado_cercanas.setText(f"Ref: {cod_ref} — {conteo} est. en ≤ {int(radio_km)} km")
        self._actualizar_estado_controles()

    def validar_cercanas(self):
        """Busca y marca las estaciones más cercanas dentro del radio configurado a la estación marcada."""
        if self._actualizando_ui:
            return
        if self.ck_box_cercanas.isChecked():
            marcadas = self._obtener_estaciones_marcadas()
            if len(marcadas) != 1:
                self._actualizando_ui = True
                try:
                    self.ck_box_cercanas.setChecked(False)
                finally:
                    self._actualizando_ui = False
                self._actualizar_estado_controles()
                return
            self._estacion_referencia_cercanas = marcadas[0]
            self._aplicar_seleccion_cercanas(self._estacion_referencia_cercanas)
        else:
            # Al desmarcar, restaurar únicamente la estación de referencia original
            ref = self._estacion_referencia_cercanas
            self._estacion_referencia_cercanas = None
            if ref is not None:
                self._actualizando_ui = True
                try:
                    for i in range(self.numero_estaciones):
                        self.ck_box_hab_canal[i].setChecked(int(self.estaciones_eventos[i]) == ref)
                finally:
                    self._actualizando_ui = False
            self._actualizar_estado_controles()

    def _al_cambiar_radio_cercanas(self):
        """Recalcula en vivo las estaciones dentro del radio si `MÁS CERCANAS` está activo."""
        if self.ck_box_cercanas.isChecked() and self._estacion_referencia_cercanas is not None:
            self._aplicar_seleccion_cercanas(self._estacion_referencia_cercanas)

    def guardar_configuracion(self):
        auxiliar = []
        for i in range(self.numero_estaciones):
            canal_ = int(self.estaciones_eventos[i])
            estacion_i = self.estaciones_eventos[i]
            indice = self.parent.estaciones_eventos_total.index(estacion_i)
            if self.ck_box_hab_canal[i].isChecked():
                auxiliar.append(canal_)
            if self.ck_box_filtro[i].isChecked():
                orden_i = self.spbox_fil_orden[i].value()
                finf_i = self.spbox_fil_finf[i].value()
                fsup_i = self.spbox_fil_fsup[i].value()
                string_concatenado = f"{orden_i:02}{finf_i:02}{fsup_i:02}"
                self.parent.filtros_estaciones[indice] = string_concatenado
            else:
                self.parent.filtros_estaciones[indice] = '000000'
        self.parent.estaciones_eventos = auxiliar
        for i in range(self.numero_estaciones):
            canal_ = int(self.estaciones_eventos[i])
            self.parent.componente_canal = str(
                self.spbox_canal[i].value() if hasattr(self.spbox_canal[i], 'value') else self.spbox_canal[i]
            )
            if self.ck_box_hab_canal[i].isChecked():
                self.parent.hab_grafico[canal_] = '1'
            else:
                self.parent.hab_grafico[canal_] = '0'

    def closeEvent(self, event):
        self.guardar_configuracion()
        event.accept()

    def Salir_(self):
        self.guardar_configuracion()
        self.accept()



