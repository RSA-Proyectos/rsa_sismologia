import sys
import os
from pathlib import Path
from datetime import datetime
import matplotlib
matplotlib.use('Qt5Agg')
import matplotlib.pyplot as plt
plt.ioff()

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QAction, QMessageBox, QToolBar,
    QLabel, QVBoxLayout, QHBoxLayout, QWidget, QPushButton, QSizePolicy,
    QDateEdit, QDialog, QDialogButtonBox
)
from PyQt5.QtGui import QIcon, QPainter, QPixmap, QFont
from PyQt5.QtCore import Qt, QTimer, QDate

def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + '/'
    return ''

ruta_librerias = os.path.dirname(__file__)
ruta_proyecto = extraer_hasta_directorio(ruta_librerias, 'procesamiento')
if not ruta_proyecto:
    ruta_proyecto = os.path.abspath(os.path.join(ruta_librerias, '..'))

ruta_librerias = os.path.abspath(os.path.join(ruta_proyecto, 'src', 'librerias'))
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto, 'datos'))

if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)
if ruta_datos not in sys.path:
    sys.path.insert(0, ruta_datos)

from subprogramas.fases import VentanaPrincipal as FasesVentana
from subprogramas.extraer_integrado import Extraer_evento
from subprogramas.marcar_eventos import Marcar_evento
from subprogramas.procesamiento_integrado import Procesar_evento
from subprogramas.reporte_diario import Reporte_diario
from subprogramas.estado_estaciones import EstadoEstaciones
from subprogramas.reporte_acumulado import Reporte_periodo
from subprogramas.reporte_enjambre import Reporte_enjambre
from subprogramas.informe_estructural import Informe_estructural
from subprogramas.inicio import Inicio_proceso
from subprogramas.otras_redes import Otras_redes
from subprogramas.reconstruccion_eventos import Reconstruccion_eventos
from subprogramas.respaldo_base_datos import RespaldoBaseDatos, es_base_datos_liviana
from subprogramas.configuracion_sistema import (
    Configurar_estaciones,
    Configurar_analogicas,
    Configurar_digitales,
    Configurar_responsables,
    Configurar_mapas,
    Configurar_estructura_dia,
    Respaldar_programa,
    Restaurar_programa,
    Respaldar_datos_procesamiento,
)
from subprogramas.calibrar_magnitud_md import Calibrar_magnitud_md
from subprogramas.acel_rsa import Ingresar_evt
from metodos_gestion import obtener_directorios
from rsa_procesamiento import extraer_dia
from rsa_utilidades import cargar_config_local_pc, verificar_permiso_respaldo_pc
from ayuda_contextual import mostrar_dialogo_ayuda_contextual


def resolver_ruta_recurso(nombre_archivo, subdirectorio='datos'):
    """
    Busca de forma resiliente una imagen o recurso en las rutas canónicas del proyecto.
    """
    rutas_a_probar = [
        os.path.join(ruta_proyecto, subdirectorio, 'imagenes', nombre_archivo),
        os.path.join(ruta_proyecto, subdirectorio, nombre_archivo),
        os.path.join(ruta_proyecto, nombre_archivo),
        nombre_archivo
    ]
    for r in rutas_a_probar:
        if os.path.exists(r):
            return r
    return nombre_archivo


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()

        # Configuración de la ventana principal
        self.setWindowTitle('PROCESAMIENTO INTEGRADO - RSA')
        
        # Icono de ventana con el nuevo logo oficial RSA
        ruta_icono = resolver_ruta_recurso('logo rsa.png')
        if os.path.exists(ruta_icono):
            self.setWindowIcon(QIcon(ruta_icono))

        # Cargar precarga / memoria local del PC (config_local_pc.json)
        self.config_pc = cargar_config_local_pc()
        self.directorio_trabajo = self.config_pc.get('directorio_trabajo') or ('C:/DIA/' if os.path.exists('C:/DIA') else 'G:/Mi unidad/DIA/')
        self.responsable = self.config_pc.get('responsable_habitual') or 'RSA'
        self.periodo = self.config_pc.get('ultimo_periodo_procesado') or ''
        self.archivo = os.path.join(self.directorio_trabajo, datetime.today().strftime("%Y%m%d") + "000000")

        # Estado de inicialización y pila LIFO de estados de menú
        self.datos_inicializados = False
        self.widget_activo = None
        self.pila_estados = []

        # Construir menús y barra de herramientas
        self.construccion_menu()

        # Rutas del proyecto
        self.RAIZ_PROYECTO = os.path.abspath(ruta_proyecto)

        # Configuración inicial limpia (Nivel 1, Estado A)
        self.configurar_estado_inicial()
        self.showMaximized()

    # =================================================================
    # GESTOR DE PILA LIFO DE ESTADOS DE NAVEGACIÓN
    # =================================================================

    def apilar_estado_actual(self):
        """Guarda una instantánea completa del estado antes de entrar a un subprograma"""
        snapshot = {
            'archivo': self.archivo,
            'directorio_trabajo': self.directorio_trabajo,
            'responsable': self.responsable,
            'periodo': self.periodo,
            'datos_inicializados': self.datos_inicializados,
            'titulo_ventana': self.windowTitle(),
            'texto_etiqueta': self.etiqueta_titulo.text(),
            'menu_configuracion': self.menu_configuracion.isEnabled(),
            'menu_ingreso_datos': self.menu_ingreso_datos.isEnabled(),
            'menu_informes': self.menu_informes.isEnabled(),
            'menu_procesamiento': self.menu_procesamiento.isEnabled(),
            'menu_otros_informes': self.menu_otros_informes.isEnabled(),
            'menu_ayuda': self.menu_ayuda.isEnabled(),
            'accion_inicializar': self.accion_inicializar_dia.isVisible()
        }
        self.pila_estados.append(snapshot)
        print(f"Estado apilado (LIFO). Total estados en pila: {len(self.pila_estados)}")

    def desapilar_y_restaurar_estado(self):
        """Recupera y restaura exactamente el último estado guardado (LIFO)"""
        if self.pila_estados:
            snapshot = self.pila_estados.pop()
            self.archivo = snapshot['archivo']
            self.directorio_trabajo = snapshot['directorio_trabajo']
            self.responsable = snapshot['responsable']
            self.periodo = snapshot['periodo']
            self.datos_inicializados = snapshot['datos_inicializados']
            self.setWindowTitle(snapshot['titulo_ventana'])
            self.etiqueta_titulo.setText(snapshot['texto_etiqueta'])
            self.menu_configuracion.setEnabled(snapshot['menu_configuracion'])
            self.menu_ingreso_datos.setEnabled(snapshot.get('menu_ingreso_datos', False))
            self.menu_informes.setEnabled(snapshot['menu_informes'])
            self.menu_procesamiento.setEnabled(snapshot['menu_procesamiento'])
            self.menu_otros_informes.setEnabled(snapshot['menu_otros_informes'])
            self.menu_ayuda.setEnabled(snapshot['menu_ayuda'])
            self.menu_inicio.setEnabled(True)
            self.accion_inicializar_dia.setVisible(snapshot['accion_inicializar'])
            self.accion_salir.setVisible(True)
            self._actualizar_visibilidad_cambio_fecha_admin()
            print("Estado previo restaurado exitosamente desde pila LIFO.")
        else:
            if self.datos_inicializados:
                self.establecer_estado_trabajo()
            else:
                self.configurar_estado_inicial()

    # =================================================================
    # MÁQUINA DE ESTADOS Y CONTROL DE FLUJO
    # =================================================================

    def configurar_estado_inicial(self):
        """Configura el estado inicial limpio de la aplicación (Nivel 1, Estado A)"""
        self.datos_inicializados = False
        self.widget_activo = None
        self.pila_estados.clear()

        # Establecer widget central limpio
        self.setCentralWidget(QWidget(self))

        # Configurar menús para estado inicial
        self.deshabilitar_menus()
        self.actualizar_titulo('PROCESAMIENTO INTEGRADO - RSA', False)

    def recibir_datos_inicio(self, archivo, directorio_trabajo, responsable, periodo):
        """Recibe datos de inicialización"""
        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.periodo = periodo

    def cargar_widget_inicializacion(self, widget):
        """Carga específicamente el subprograma de inicialización de día impregnado en la ventana principal"""
        self.limpiar_widget_actual()
        self.widget_activo = widget
        self.setCentralWidget(widget)
        widget.showMaximized()

        self.deshabilitar_menus()
        self.actualizar_titulo('PROCESAMIENTO INTEGRADO - INICIALIZANDO DÍA', False)

    def completar_inicializacion(self, archivo, directorio_trabajo, responsable, periodo):
        """Se ejecuta cuando la inicialización de día es completada con éxito (Pasa a Nivel 1, Estado B)"""
        self.archivo = archivo
        self.directorio_trabajo = directorio_trabajo
        self.responsable = responsable
        self.es_bd_liviana = es_base_datos_liviana(directorio_trabajo)
        if self.es_bd_liviana:
            # Base de datos liviana: forzar únicamente modo reportes de período
            self.periodo = ''
        else:
            self.periodo = periodo

        self.datos_inicializados = True
        self.pila_estados.clear()
        self.limpiar_widget_inicializacion()
        self.establecer_estado_trabajo()

        if self.es_bd_liviana:
            self.setWindowTitle(self.windowTitle() + "  [BASE LIVIANA — SOLO REPORTES DE PERÍODO]")
            QMessageBox.information(
                self,
                "Base de Datos Liviana Detectada",
                "El directorio seleccionado corresponde a un RESPALDO LIVIANO "
                "(sin registros continuos ni PDFs).\n\n"
                "• Se habilitaron únicamente los Reportes de Período y Enjambre.\n"
                "• Al generar informes se solicitará una carpeta destino externa "
                "para no almacenar PDFs dentro de la base de datos.",
            )

    def cancelar_inicializacion(self):
        """Se ejecuta si el usuario cancela la inicialización de día"""
        print("=== CANCELANDO INICIALIZACIÓN ===")
        self.limpiar_widget_inicializacion()
        self.configurar_estado_inicial()

    def limpiar_widget_inicializacion(self):
        """Limpia la referencia al subprograma de inicio"""
        if hasattr(self, 'inicio_proceso') and self.inicio_proceso:
            try:
                self.inicio_proceso.inicializado.disconnect()
                self.inicio_proceso.cerrado.disconnect()
            except Exception:
                pass
            self.inicio_proceso = None

        self.widget_activo = None

    def establecer_estado_trabajo(self):
        """Establece el estado base de trabajo (Nivel 1, Estado B) con menús habilitados y pantalla limpia"""
        self.limpiar_widget_actual()
        self.setCentralWidget(QWidget(self))
        self.habilitar_menus()
        self.actualizar_titulo('PROCESAMIENTO INTEGRADO - RSA', True)

    def cargar_widget_menu(self, widget, titulo, mostrar_detalles=True, requiere_inicializacion=True):
        """Carga e impregna exclusivamente la interfaz propia del subprograma en la ventana principal"""
        if requiere_inicializacion and not self.datos_inicializados:
            QMessageBox.warning(self, 'Advertencia', 'Debe completar la inicialización del día primero.')
            return False

        print(f"=== CARGANDO SUBPROGRAMA: {widget.__class__.__name__} ===")

        # 1. Apilar estado actual para restauración exacta al salir (LIFO)
        self.apilar_estado_actual()

        # 2. Limpiar widget anterior
        self.limpiar_widget_actual()

        # 3. Establecer nuevo widget activo como widget central de la ventana principal
        self.widget_activo = widget
        self.setCentralWidget(widget)

        # 4. Configurar estado del menú
        self.deshabilitar_menus()
        self.actualizar_titulo(titulo, mostrar_detalles)

        # 5. Mostrar widget maximizado impregnado en la ventana
        widget.showMaximized()

        # 6. Conectar retorno LIFO asegurando disparo único y seguro
        if hasattr(widget, 'cerrado'):
            try:
                widget.cerrado.connect(lambda: QTimer.singleShot(0, self.volver_estado_trabajo))
            except Exception:
                pass
        else:
            metodo_close_original = widget.closeEvent
            def closeEvent_interceptado(event):
                try:
                    metodo_close_original(event)
                except Exception:
                    pass
                QTimer.singleShot(0, self.volver_estado_trabajo)
            widget.closeEvent = closeEvent_interceptado


        print(f"Subprograma {widget.__class__.__name__} cargado exitosamente")
        return True

    def limpiar_widget_actual(self):
        """Limpia de forma segura el widget activo en el centro sin corromper punteros C++"""
        if self.widget_activo:
            if hasattr(self.widget_activo, 'limpiar_estado'):
                try:
                    self.widget_activo.limpiar_estado()
                except Exception as e:
                    print(f"Aviso al limpiar widget activo: {e}")

            self.widget_activo = None

    def notificar_cierre_subprograma(self):
        """Notificación de cierre desde subprogramas"""
        QTimer.singleShot(0, self.volver_estado_trabajo)

    def volver_estado_trabajo(self):
        """Regresa al estado de trabajo previo tras cerrar un subprograma restaurando la pila LIFO (Ejecución Única)"""
        if getattr(self, '_retomando_control', False):
            return
        if self.widget_activo is None:
            return
        self._retomando_control = True

        try:
            print("=== RETOMANDO CONTROL EN VENTANA PRINCIPAL (LIFO) ===")
            subprograma = self.widget_activo
            self.widget_activo = None

            if hasattr(subprograma, 'limpiar_estado'):
                try:
                    subprograma.limpiar_estado()
                except Exception as e:
                    print(f"Aviso al limpiar widget activo: {e}")

            self.setCentralWidget(QWidget(self))
            self.desapilar_y_restaurar_estado()
        finally:
            self._retomando_control = False

    def limpiar_estado_completo(self):
        """Limpia completamente el estado de la aplicación"""
        self.limpiar_widget_actual()
        self.limpiar_widget_inicializacion()
        self.pila_estados.clear()

    def construccion_menu(self):
        # Crear barra de menú
        self.barra_menu = self.menuBar()

        ##########################################################################################
        #  Menú uno: Inicio
        ##########################################################################################
        self.menu_inicio = self.barra_menu.addMenu('Inicio')

        self.accion_inicializar_dia = QAction('Inicialización de día', self)
        self.accion_inicializar_dia.triggered.connect(self.inicializar_dia)
        self.menu_inicio.addAction(self.accion_inicializar_dia)

        self.accion_salir = QAction('Salir', self)
        self.accion_salir.triggered.connect(self.accion_salir_ejecutar)
        self.menu_inicio.addAction(self.accion_salir)

        ##########################################################################################
        #  Menú dos: Configuración (Habilitado en Estado A como Inicio; 6 opciones de sistema)
        ##########################################################################################
        self.menu_configuracion = self.barra_menu.addMenu('Configuración')

        self.accion_estaciones = QAction('Estaciones (estaciones.csv)', self)
        self.accion_estaciones.triggered.connect(self.estaciones)
        self.menu_configuracion.addAction(self.accion_estaciones)

        self.accion_analogicas = QAction('Estaciones analógicas (analogicas.csv)', self)
        self.accion_analogicas.triggered.connect(self.estaciones_analogicas)
        self.menu_configuracion.addAction(self.accion_analogicas)

        self.accion_enlaces = QAction('Enlaces digitales (digitales.csv)', self)
        self.accion_enlaces.triggered.connect(self.enlaces_digitales)
        self.menu_configuracion.addAction(self.accion_enlaces)

        self.accion_responsables = QAction('Responsables (responsables.csv)', self)
        self.accion_responsables.triggered.connect(self.configurar_responsables)
        self.menu_configuracion.addAction(self.accion_responsables)

        self.accion_mapas_gis = QAction('Mapas y regiones GIS (mapas.csv)', self)
        self.accion_mapas_gis.triggered.connect(self.configurar_mapas_gis)
        self.menu_configuracion.addAction(self.accion_mapas_gis)

        self.accion_calibrar_md = QAction('Calibración de Magnitud (Md — Mag2000.txt)', self)
        self.accion_calibrar_md.triggered.connect(self.configurar_calibracion_md)
        self.menu_configuracion.addAction(self.accion_calibrar_md)

        self.menu_configuracion.addSeparator()

        self.accion_estructura_dia = QAction('Estructura y directorio de trabajo (..\\DIA\\)', self)
        self.accion_estructura_dia.triggered.connect(self.configurar_estructura_dia)
        self.menu_configuracion.addAction(self.accion_estructura_dia)

        self.menu_configuracion.addSeparator()

        self.accion_respaldo_programa = QAction('Respaldo de scripts del programa (ZIP — sin \\datos\\)', self)
        self.accion_respaldo_programa.triggered.connect(self.respaldar_programa)
        es_pc_admin, _, _ = verificar_permiso_respaldo_pc()
        self.accion_respaldo_programa.setEnabled(es_pc_admin)
        self.menu_configuracion.addAction(self.accion_respaldo_programa)

        self.accion_restaurar_programa = QAction('Actualizar scripts desde respaldo (ZIP — sin \\datos\\)', self)
        self.accion_restaurar_programa.triggered.connect(self.restaurar_programa)
        self.menu_configuracion.addAction(self.accion_restaurar_programa)

        self.accion_respaldo_datos_proc = QAction('Respaldo / Recuperación total de datos (\\datos\\ — ZIP)', self)
        self.accion_respaldo_datos_proc.triggered.connect(self.respaldar_datos_procesamiento)
        self.menu_configuracion.addAction(self.accion_respaldo_datos_proc)

        self.menu_configuracion.addSeparator()

        self.accion_respaldo_bd = QAction('Respaldo de base de datos (DIA — Carpeta / ZIP)', self)
        self.accion_respaldo_bd.triggered.connect(self.abrir_respaldo_base_datos)
        self.menu_configuracion.addAction(self.accion_respaldo_bd)

        ##########################################################################################
        #  Menú tres: Ingreso de Datos (Habilitado en modo Período: estaciones fuera de línea y otras redes)
        ##########################################################################################
        self.menu_ingreso_datos = self.barra_menu.addMenu('Ingreso de Datos')

        self.accion_datos_estacion_rg = QAction('Ingresar datos de estación en registro continuo', self)
        self.accion_datos_estacion_rg.triggered.connect(self.ingresar_datos_estacion_rg)
        self.menu_ingreso_datos.addAction(self.accion_datos_estacion_rg)

        self.accion_datos_estacion_ev = QAction('Ingresar eventos de estaciones acelerográficas', self)
        self.accion_datos_estacion_ev.triggered.connect(self.ingresar_datos_estacion_ev)
        self.menu_ingreso_datos.addAction(self.accion_datos_estacion_ev)

        self.menu_ingreso_datos.addSeparator()

        self.accion_igepn = QAction('Cargar datos de IGEPN', self)
        self.accion_igepn.triggered.connect(self.ingresar_IGEPN)
        self.menu_ingreso_datos.addAction(self.accion_igepn)

        self.accion_usgs = QAction('Cargar datos de USGS', self)
        self.accion_usgs.triggered.connect(self.ingresar_USGS)
        self.menu_ingreso_datos.addAction(self.accion_usgs)

        self.menu_ingreso_datos.addSeparator()

        self.accion_reconstruccion_eventos = QAction('Reconstrucción de eventos', self)
        self.accion_reconstruccion_eventos.triggered.connect(self.reconstruccion_eventos)
        self.menu_ingreso_datos.addAction(self.accion_reconstruccion_eventos)

        ##########################################################################################
        #  Menú cuatro: Informes (Habilitado en modo Período)
        ##########################################################################################
        self.menu_informes = self.barra_menu.addMenu('Informes')

        self.accion_reporte_periodo = QAction('Reporte periodo', self)
        self.accion_reporte_periodo.triggered.connect(self.reporte_periodo)
        self.menu_informes.addAction(self.accion_reporte_periodo)

        self.accion_reporte_enjambre = QAction('Reporte enjambre', self)
        self.accion_reporte_enjambre.triggered.connect(self.reporte_enjambre)
        self.menu_informes.addAction(self.accion_reporte_enjambre)

        self.menu_informes.addSeparator()

        self.accion_informe_estructural = QAction('Análisis dinámico estructural (SHM / Presas)', self)
        self.accion_informe_estructural.triggered.connect(self.informe_estructural)
        self.menu_informes.addAction(self.accion_informe_estructural)

        ##########################################################################################
        #  Menú cuatro: Procesamiento
        ##########################################################################################
        self.menu_procesamiento = self.barra_menu.addMenu('Procesamiento')

        self.accion_marcar = QAction('Marcar', self)
        self.accion_marcar.triggered.connect(self.marcar_eventos)
        self.menu_procesamiento.addAction(self.accion_marcar)

        self.accion_extraer = QAction('Extraer', self)
        self.accion_extraer.triggered.connect(self.extraer_eventos)
        self.menu_procesamiento.addAction(self.accion_extraer)

        self.accion_procesamiento = QAction('Procesamiento', self)
        self.accion_procesamiento.triggered.connect(self.procesamiento)
        self.menu_procesamiento.addAction(self.accion_procesamiento)

        # Nota: el subprograma Fases / FASTHYPO en Python ahora se lanza desde adentro de
        # Procesamiento (selector Python FASTHYPO vs Virtual) para garantizar Otras Redes,
        # gestión de aportes HAB, reportes individuales y cierre de turno.

        self.accion_reextraccion = QAction('Reextracción', self)
        self.accion_reextraccion.triggered.connect(self.reextracion)
        self.menu_procesamiento.addAction(self.accion_reextraccion)

        self.sep_cambio_fecha_admin = self.menu_procesamiento.addSeparator()
        self.accion_cambiar_fecha_admin = QAction('Cambiar fecha (RSA)...', self)
        self.accion_cambiar_fecha_admin.triggered.connect(self.cambiar_fecha_admin_dialogo)
        self.accion_cambiar_fecha_admin.setVisible(False)
        self.sep_cambio_fecha_admin.setVisible(False)
        self.menu_procesamiento.addAction(self.accion_cambiar_fecha_admin)

        ##########################################################################################
        #  Menú cinco: Día (Reporte diario y Estado de estaciones)
        ##########################################################################################
        self.menu_otros_informes = self.barra_menu.addMenu('Día')

        self.accion_reporte_diario = QAction('Reporte diario', self)
        self.accion_reporte_diario.triggered.connect(self.reporte_diario)
        self.menu_otros_informes.addAction(self.accion_reporte_diario)

        self.accion_estado_estaciones = QAction('Estado de estaciones', self)
        self.accion_estado_estaciones.triggered.connect(self.estado_estaciones)
        self.menu_otros_informes.addAction(self.accion_estado_estaciones)

        self.accion_caudales_filtraciones = QAction('Caudales y filtraciones (CHA2)', self)
        self.accion_caudales_filtraciones.triggered.connect(self.caudales_filtraciones)
        self.menu_otros_informes.addAction(self.accion_caudales_filtraciones)

        ##########################################################################################
        #  Menú seis: Ayuda (Siempre activo en cualquier estado o subprograma)
        ##########################################################################################
        self.menu_ayuda = self.barra_menu.addMenu('Ayuda')

        self.accion_ayuda_contextual = QAction('Guía de esta pantalla (F1)', self)
        self.accion_ayuda_contextual.setShortcut('F1')
        self.accion_ayuda_contextual.triggered.connect(self.mostrar_ayuda_contextual)
        self.menu_ayuda.addAction(self.accion_ayuda_contextual)

        self.menu_ayuda.addSeparator()

        self.accion_acerca_de = QAction('Acerca de', self)
        self.accion_acerca_de.triggered.connect(self.acerca_de)
        self.menu_ayuda.addAction(self.accion_acerca_de)

        # Configurar barra de herramientas superior con logo, datos generales y botón de Ayuda
        self.barra_herramientas = QToolBar('Barra Principal')
        self.addToolBar(Qt.TopToolBarArea, self.barra_herramientas)

        self.etiqueta_logo = QLabel()
        ruta_logo_banner = resolver_ruta_recurso('logo rsa.png')
        self.logo_pixmap = QPixmap(ruta_logo_banner).scaled(155, 65, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.etiqueta_logo.setPixmap(self.logo_pixmap)
        self.etiqueta_logo.setStyleSheet("margin-right: 15px; margin-left: 5px;")
        self.barra_herramientas.addWidget(self.etiqueta_logo)

        self.etiqueta_titulo = QLabel('PROCESAMIENTO INTEGRADO')
        self.etiqueta_titulo.setFont(QFont('Arial', 10))
        self.etiqueta_titulo.setStyleSheet("margin-left: 15px; line-height: 120%; font-weight: bold; color: #2c3e50;")
        self.barra_herramientas.addWidget(self.etiqueta_titulo)

        # Espaciador flexible, selector discreto de fecha (solo RSA) y botón de Ayuda Contextual
        espaciador_barra = QWidget()
        espaciador_barra.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.barra_herramientas.addWidget(espaciador_barra)

        self.widget_cambio_fecha_admin = QWidget()
        layout_fecha_admin = QHBoxLayout(self.widget_cambio_fecha_admin)
        layout_fecha_admin.setContentsMargins(0, 0, 10, 0)
        layout_fecha_admin.setSpacing(4)

        lbl_f_admin = QLabel('Fecha:')
        lbl_f_admin.setFont(QFont('Arial', 9, QFont.Bold))
        lbl_f_admin.setStyleSheet('color: #1e3a8a;')
        layout_fecha_admin.addWidget(lbl_f_admin)

        self.date_edit_admin = QDateEdit(QDate.currentDate())
        self.date_edit_admin.setCalendarPopup(True)
        self.date_edit_admin.setDisplayFormat('yyyy-MM-dd')
        self.date_edit_admin.setFixedWidth(108)
        self.date_edit_admin.setToolTip('Solo administrador RSA: seleccione otra fecha de trabajo sin salir al menú Inicio.')
        layout_fecha_admin.addWidget(self.date_edit_admin)

        self.btn_aplicar_fecha_admin = QPushButton('Cambiar')
        self.btn_aplicar_fecha_admin.setFont(QFont('Arial', 8, QFont.Bold))
        self.btn_aplicar_fecha_admin.setToolTip('Aplica la fecha elegida para Marcar, Extraer, Procesamiento, Reextracción y Reporte diario.')
        self.btn_aplicar_fecha_admin.setStyleSheet(
            "QPushButton { background-color: #f0fdf4; color: #166534; border: 1px solid #86efac; "
            "border-radius: 4px; padding: 4px 8px; } "
            "QPushButton:hover { background-color: #dcfce7; }"
        )
        self.btn_aplicar_fecha_admin.clicked.connect(self._aplicar_fecha_desde_barra)
        layout_fecha_admin.addWidget(self.btn_aplicar_fecha_admin)

        self.accion_barra_cambio_fecha = self.barra_herramientas.addWidget(self.widget_cambio_fecha_admin)
        self.accion_barra_cambio_fecha.setVisible(False)

        self.btn_ayuda_contextual = QPushButton('?  Ayuda de esta pantalla')
        self.btn_ayuda_contextual.setFont(QFont('Arial', 9, QFont.Bold))
        self.btn_ayuda_contextual.setToolTip('Muestra las instrucciones paso a paso de la pantalla o menú actual (Atajo: F1)')
        self.btn_ayuda_contextual.setStyleSheet(
            "QPushButton { background-color: #eff6ff; color: #1e3a8a; border: 1px solid #93c5fd; "
            "border-radius: 5px; padding: 6px 14px; margin-right: 12px; } "
            "QPushButton:hover { background-color: #dbeafe; }"
        )
        self.btn_ayuda_contextual.clicked.connect(self.mostrar_ayuda_contextual)
        self.barra_herramientas.addWidget(self.btn_ayuda_contextual)

        self.barra_herramientas.setIconSize(self.logo_pixmap.size())
        self.barra_herramientas.setMovable(False)

    # =================================================================
    # MÉTODOS ESPECÍFICOS PARA CADA MENÚ
    # =================================================================

    ##########################################################################################
    #  Menú uno: Inicio
    ##########################################################################################

    def inicializar_dia(self):
        """Proceso de inicialización que establece el estado base para todos los menús"""
        self.limpiar_estado_completo()
        self.inicio_proceso = Inicio_proceso(
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.inicio_proceso.inicializado.connect(self.completar_inicializacion)
        self.inicio_proceso.cerrado.connect(self.cancelar_inicializacion)
        self.cargar_widget_inicializacion(self.inicio_proceso)

    ##########################################################################################
    #  Menú dos: Configuración (6 módulos en Estado A)
    ##########################################################################################

    def estaciones(self):
        """Configuración de datos/estaciones.csv (101 registros constantes)"""
        widget_cfg = Configurar_estaciones(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CONFIGURACIÓN DE ESTACIONES SÍSMICAS',
            False,
            requiere_inicializacion=False,
        )

    def estaciones_analogicas(self):
        """Configuración de datos/analogicas.csv (16 canales constantes desde estaciones.csv)"""
        widget_cfg = Configurar_analogicas(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CONFIGURACIÓN DE ESTACIONES ANALÓGICAS',
            False,
            requiere_inicializacion=False,
        )

    def enlaces_digitales(self):
        """Configuración de datos/digitales.csv (extensible)"""
        widget_cfg = Configurar_digitales(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CONFIGURACIÓN DE ENLACES DIGITALES',
            False,
            requiere_inicializacion=False,
        )

    def configurar_responsables(self):
        """Configuración de datos/responsables.csv (extensible)"""
        widget_cfg = Configurar_responsables(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CONFIGURACIÓN DE RESPONSABLES Y UNIDADES VIRTUALES',
            False,
            requiere_inicializacion=False,
        )

    def configurar_mapas_gis(self):
        """Configuración interactiva GIS de datos/mapas/mapas.csv (extensible)"""
        widget_cfg = Configurar_mapas(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CONFIGURACIÓN DE MAPAS Y REGIONES GIS',
            False,
            requiere_inicializacion=False,
        )

    def configurar_calibracion_md(self):
        """Calibración empírica de coeficientes de Magnitud de Duración (Md — Mag2000.txt)"""
        widget_cfg = Calibrar_magnitud_md(self.directorio_trabajo, self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - CALIBRACIÓN DE MAGNITUD DE DURACIÓN (Md — Mag2000.txt)',
            False,
            requiere_inicializacion=False,
        )

    def configurar_estructura_dia(self):
        """Guía instructiva (solo lectura) de la estructura de directorios ..\\DIA\\"""
        widget_cfg = Configurar_estructura_dia(self.directorio_trabajo, self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - ESTRUCTURA DE DIRECTORIOS Y MANEJO DE ..\\DIA\\',
            False,
            requiere_inicializacion=False,
        )

    def respaldar_programa(self):
        """Respaldo del programa en ZIP (solo PC Administrador)"""
        es_pc_admin, _, msg_pc = verificar_permiso_respaldo_pc()
        if not es_pc_admin:
            QMessageBox.warning(self, 'Acceso Restringido', msg_pc)
            return
        widget_cfg = Respaldar_programa(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - RESPALDO DEL PROGRAMA (ZIP)',
            False,
            requiere_inicializacion=False,
        )

    def restaurar_programa(self):
        """Actualización o recuperación incremental de scripts desde respaldo ZIP (sin \\datos\\, cualquier PC)"""
        widget_cfg = Restaurar_programa(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - ACTUALIZAR SCRIPTS DESDE RESPALDO (ZIP)',
            False,
            requiere_inicializacion=False,
        )

    def respaldar_datos_procesamiento(self):
        """Respaldo y recuperación total del directorio \\datos\\ en ZIP (cualquier PC)"""
        widget_cfg = Respaldar_datos_procesamiento(self)
        self.cargar_widget_menu(
            widget_cfg,
            'PROCESAMIENTO INTEGRADO - RESPALDO / RECUPERACIÓN TOTAL DE DATOS (\\datos\\)',
            False,
            requiere_inicializacion=False,
        )

    def ingresar_datos_estacion_rg(self):
        QMessageBox.information(self, 'Configuración', 'Ingresar datos de estación en registro continuo.')

    def ingresar_datos_estacion_ev(self):
        """Cargar subprograma de Ingreso de Eventos de Estaciones Acelerográficas (Acel-RSA)."""
        widget_evt = Ingresar_evt(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo,
        )
        self.cargar_widget_menu(
            widget_evt,
            'PROCESAMIENTO INTEGRADO - INGRESAR EVENTOS DE ESTACIONES ACELEROGRAFICAS (ACEL-RSA)',
            True,
        )

    def ingresar_IGEPN(self):
        """Cargar menú de ingreso IGEPN"""
        print("Iniciando IGEPN...")
        widget_marcar = Otras_redes(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo,
            'IGEPN'
        )
        success = self.cargar_widget_menu(
            widget_marcar,
            'PROCESAMIENTO INTEGRADO - CARGAR DATOS DE IGEPN',
            True
        )
        if success:
            print("Ingreso IGEPN cargado exitosamente.")

    def ingresar_USGS(self):
        """Cargar menú de ingreso USGS"""
        print("Iniciando USGS...")
        widget_marcar = Otras_redes(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo,
            'USGS'
        )
        success = self.cargar_widget_menu(
            widget_marcar,
            'PROCESAMIENTO INTEGRADO - CARGAR DATOS DE USGS',
            True
        )
        if success:
            print("Ingreso USGS cargado exitosamente.")

    def reconstruccion_eventos(self):
        """Cargar subprograma de Reconstrucción de Eventos por Período"""
        widget_reconst = Reconstruccion_eventos(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo,
        )
        self.cargar_widget_menu(
            widget_reconst,
            'PROCESAMIENTO INTEGRADO - RECONSTRUCCIÓN DE EVENTOS POR PERÍODO',
            True,
        )

    def abrir_respaldo_base_datos(self):
        """Cargar subprograma de Respaldo y Sincronización de Base de Datos (DIA)"""
        widget_resp = RespaldoBaseDatos(self.directorio_trabajo)
        self.cargar_widget_menu(
            widget_resp,
            'PROCESAMIENTO INTEGRADO - RESPALDO DE BASE DE DATOS (DIA)',
            False,
            requiere_inicializacion=False,
        )

    ##########################################################################################
    #  Menú tres: Informes
    ##########################################################################################

    def reporte_periodo(self):
        """Cargar menú Reporte Período / Acumulado"""
        widget_procesar = Reporte_periodo(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_procesar,
            'PROCESAMIENTO INTEGRADO - REPORTES POR PERÍODO',
            True
        )

    def reporte_enjambre(self):
        """Cargar menú Reporte de Enjambres Sísmicos"""
        widget_enjambre = Reporte_enjambre(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_enjambre,
            'PROCESAMIENTO INTEGRADO - INFORME DE ENJAMBRES SÍSMICOS',
            True
        )

    def informe_estructural(self):
        """Cargar subsección de Análisis Dinámico Estructural (SHM / Insumos SAP2000)"""
        widget_estructural = Informe_estructural(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_estructural,
            'PROCESAMIENTO INTEGRADO - ANÁLISIS DINÁMICO ESTRUCTURAL (SHM / SAP2000)',
            True
        )

    def creacion_shapes(self):
        QMessageBox.information(self, 'Informe', 'Generación de Shapes GIS (.shp, .dbf, .prj).')

    ##########################################################################################
    #  Menú cuatro: Procesamiento
    ##########################################################################################

    def marcar_eventos(self):
        """Cargar menú de marcar eventos"""
        print("Iniciando Marcar Eventos...")
        widget_marcar = Marcar_evento(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        success = self.cargar_widget_menu(
            widget_marcar,
            'PROCESAMIENTO INTEGRADO - MARCAR EVENTOS EN REGISTRO CONTINUO',
            True
        )
        if success:
            print("Marcar Eventos cargado exitosamente.")

    def extraer_eventos(self):
        """Cargar menú de extraer eventos"""
        print("Iniciando Extraer Eventos...")
        widget_extraer = Extraer_evento(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        success = self.cargar_widget_menu(
            widget_extraer,
            'PROCESAMIENTO INTEGRADO - EXTRACCIÓN DE EVENTOS',
            True
        )
        if success:
            print("Extraer Eventos cargado exitosamente.")

    def procesamiento(self):
        """Cargar menú de procesamiento"""
        widget_procesar = Procesar_evento(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_procesar,
            'PROCESAMIENTO INTEGRADO - PROCESAMIENTO DE EVENTOS',
            True
        )

    def mostrar_fases(self):
        """Cargar menú de fases"""
        widget_fases = FasesVentana(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_fases,
            'PROCESAMIENTO INTEGRADO - MARCAR FASES SÍSMICAS',
            True
        )

    def reextracion(self):
        """Reextracción directa"""
        if not self.datos_inicializados:
            QMessageBox.warning(self, 'Advertencia', 'Debe completar la inicialización del día primero.')
            return

        self.deshabilitar_menus()
        extraer_dia(self.archivo, self.responsable, True)
        self.habilitar_menus()

    ##########################################################################################
    #  Menú cinco: Otros Informes
    ##########################################################################################

    def reporte_diario(self):
        """Cargar menú Reporte Diario"""
        widget_procesar = Reporte_diario(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_procesar,
            'PROCESAMIENTO INTEGRADO - REPORTE DIARIO',
            True
        )

    def estado_estaciones(self):
        """Cargar subprograma Estado de Estaciones (envolvente 24 h vs umbral de ruido)"""
        widget_estado = EstadoEstaciones(
            self.archivo,
            self.directorio_trabajo,
            self.responsable,
            self.periodo
        )
        self.cargar_widget_menu(
            widget_estado,
            'PROCESAMIENTO INTEGRADO - ESTADO DE ESTACIONES',
            True
        )

    def caudales_filtraciones(self):
        """Cargar módulo de Caudales y Filtraciones (CHA2) integrado en el menú Día."""
        dir_mod_ext = os.path.abspath(os.path.join(ruta_proyecto, 'modulos externos'))
        if dir_mod_ext not in sys.path:
            sys.path.insert(0, dir_mod_ext)
        from caudales_filtraciones import Caudales

        fecha_qdate = None
        try:
            stem = Path(str(self.archivo)).stem
            if len(stem) >= 8 and stem[:8].isdigit():
                fecha_qdate = QDate(int(stem[0:4]), int(stem[4:6]), int(stem[6:8]))
        except Exception:
            fecha_qdate = None

        widget_caudales = Caudales(
            directorio_trabajo=self.directorio_trabajo,
            fecha_inicial=fecha_qdate,
            modo_integrado=True,
        )
        self.cargar_widget_menu(
            widget_caudales,
            'PROCESAMIENTO INTEGRADO - CAUDALES Y FILTRACIONES (CHA2)',
            True,
        )

    ##########################################################################################
    #  Menú seis: Ayuda
    ##########################################################################################

    def mostrar_ayuda_contextual(self):
        """
        Despliega la ventana de ayuda contextual correspondiente al estado del menú
        o subprograma activo en este momento (también accesible con la tecla F1).
        """
        mostrar_dialogo_ayuda_contextual(self)

    def acerca_de(self):
        mensaje = (
            "<h3>Red Sísmica de Alerta - RSA</h3>"
            "<p><b>PROCESAMIENTO INTEGRADO</b></p>"
            "<p>Sistema integral para adquisición, análisis, picado de fases, "
            "procesamiento sismológico y generación de reportes institucionales.</p>"
            "<p><i>Universidad de Cuenca — Red Sísmica del Austro</i></p>"
        )
        QMessageBox.about(self, 'Acerca de - RSA', mensaje)

    ##########################################################################################
    #  Métodos de estado de menús y salida
    ##########################################################################################

    def accion_salir_ejecutar(self):
        """
        Maneja la acción de Salir de forma jerárquica:
        - Si está en Estado B (Día inicializado): Regresa al Estado A (Inicial / No inicializado),
          deshabilitando los menús de procesamiento y volviendo a mostrar 'Inicialización de día'.
        - Si está en Estado A (Inicial / No inicializado): Cierra completamente la aplicación.
        """
        if self.datos_inicializados:
            print("=== REGRESANDO DE ESTADO B (TRABAJO) A ESTADO A (INICIAL) ===")
            self.limpiar_estado_completo()
            self.configurar_estado_inicial()
        else:
            print("=== CERRANDO APLICACIÓN DESDE ESTADO A ===")
            self.close()

    def actualizar_titulo(self, texto, mostrar_detalles):
        """Actualiza el título de la ventana y etiqueta superior con el estado activo"""
        self.setWindowTitle(texto)

        if mostrar_detalles and self.datos_inicializados:
            if self.periodo != '':
                detalles = f'Directorio: {self.directorio_trabajo}\nDía: {self.archivo}\nPeriodo: {self.periodo}\nUsuario: {self.responsable}'
            else:
                detalles = f'Directorio: {self.directorio_trabajo}\nDía: PERIODO \nPeriodo: Completo\nUsuario: {self.responsable}'
            self.etiqueta_titulo.setText(detalles)
        elif mostrar_detalles and not self.datos_inicializados:
            self.etiqueta_titulo.setText(texto)
        else:
            self.etiqueta_titulo.setText(texto)

    def habilitar_menus(self):
        """Habilita menús en estado de trabajo (Estado B) según el modo activo (Diario vs Período)"""
        self.menu_inicio.setEnabled(True)
        # Configuración solo está habilitado en el Estado A inicial (igual que Inicialización de día)
        self.menu_configuracion.setEnabled(False)
        if getattr(self, 'es_bd_liviana', False):
            # BASE DE DATOS LIVIANA: únicamente Informes (reportes de período / enjambre)
            self.menu_informes.setEnabled(True)
            self.menu_ingreso_datos.setEnabled(False)
            self.menu_procesamiento.setEnabled(False)
            self.menu_otros_informes.setEnabled(False)
        elif self.periodo == '':
            # MODO PERÍODO / CONSOLIDADO
            self.menu_ingreso_datos.setEnabled(True)
            self.menu_informes.setEnabled(True)
            self.menu_procesamiento.setEnabled(False)
            self.menu_otros_informes.setEnabled(False)
        else:
            # MODO DIARIO
            self.menu_procesamiento.setEnabled(True)
            self.menu_otros_informes.setEnabled(True)
            self.menu_ingreso_datos.setEnabled(False)
            self.menu_informes.setEnabled(False)
        self.menu_ayuda.setEnabled(True)
        self.accion_inicializar_dia.setVisible(False)
        self.accion_salir.setVisible(True)
        self._establecer_cierre_ventana_habilitado(True)
        self._actualizar_visibilidad_cambio_fecha_admin()

    def _actualizar_visibilidad_cambio_fecha_admin(self):
        """
        Muestra el selector discreto de fecha solo para el administrador RSA en Modo Diario,
        tanto en Estado B como dentro de cualquier subprograma de Procesamiento / Reporte diario.
        """
        es_admin_rsa = str(self.responsable or '').strip().upper() == 'RSA'
        en_modo_diario = (
            bool(self.datos_inicializados)
            and bool(self.periodo)
            and (not getattr(self, 'es_bd_liviana', False))
        )
        en_subprograma_diario = isinstance(
            self.widget_activo,
            (Marcar_evento, Extraer_evento, Procesar_evento, Reporte_diario, EstadoEstaciones),
        ) or (self.widget_activo is not None and type(self.widget_activo).__name__ == 'Caudales')
        visible_barra = es_admin_rsa and en_modo_diario and (self.widget_activo is None or en_subprograma_diario)
        visible_menu = es_admin_rsa and en_modo_diario and (self.widget_activo is None)

        if hasattr(self, 'accion_barra_cambio_fecha'):
            self.accion_barra_cambio_fecha.setVisible(visible_barra)
        if hasattr(self, 'accion_cambiar_fecha_admin'):
            self.accion_cambiar_fecha_admin.setVisible(visible_menu)
        if hasattr(self, 'sep_cambio_fecha_admin'):
            self.sep_cambio_fecha_admin.setVisible(visible_menu)
        if visible_barra and hasattr(self, 'date_edit_admin'):
            try:
                stem = Path(self.archivo).stem.replace('_', '')
                if len(stem) >= 8 and stem[:8].isdigit():
                    qd = QDate(int(stem[0:4]), int(stem[4:6]), int(stem[6:8]))
                    if qd.isValid():
                        self.date_edit_admin.blockSignals(True)
                        self.date_edit_admin.setDate(qd)
                        self.date_edit_admin.blockSignals(False)
            except Exception:
                pass

    def _aplicar_fecha_desde_barra(self):
        if hasattr(self, 'date_edit_admin'):
            self._aplicar_nueva_fecha_admin(self.date_edit_admin.date())

    def cambiar_fecha_admin_dialogo(self):
        """Diálogo compacto de cambio de fecha para el administrador RSA desde el menú Procesamiento."""
        dlg = QDialog(self)
        dlg.setWindowTitle('Cambiar fecha de trabajo (RSA)')
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel('Seleccione la nueva fecha de procesamiento:', dlg))
        de = QDateEdit(self.date_edit_admin.date() if hasattr(self, 'date_edit_admin') else QDate.currentDate(), dlg)
        de.setCalendarPopup(True)
        de.setDisplayFormat('yyyy-MM-dd')
        lay.addWidget(de)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dlg)
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        lay.addWidget(botones)
        if dlg.exec_() == QDialog.Accepted:
            self._aplicar_nueva_fecha_admin(de.date())

    def _aplicar_nueva_fecha_admin(self, qdate: QDate):
        """
        Cambia la fecha activa de toda la sesión (sin volver a Inicio) y, si hay un
        subprograma de Procesamiento o Reporte diario abierto, lo recarga por completo
        con todos los archivos, señales, catálogos y mapas de la nueva fecha.
        """
        if not qdate.isValid():
            return
        if str(self.responsable or '').strip().upper() != 'RSA':
            return

        nueva_base = qdate.toString('yyyyMMdd') + '000000'
        nuevo_archivo = os.path.join(self.directorio_trabajo, nueva_base)
        try:
            dirs_nuevo = obtener_directorios(nuevo_archivo)
            dir_base_nuevo = dirs_nuevo.get('Directorio_base', '')
            if dir_base_nuevo and not os.path.isdir(dir_base_nuevo):
                resp = QMessageBox.question(
                    self,
                    'Fecha sin carpeta en DIA/',
                    f"No existe todavía el directorio para {qdate.toString('yyyy-MM-dd')}:\n"
                    f"{dir_base_nuevo}\n\n"
                    "¿Desea cambiar a esta fecha de todos modos?",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if resp != QMessageBox.Yes:
                    self._actualizar_visibilidad_cambio_fecha_admin()
                    return
        except Exception:
            pass

        # Ajustar turno coherente con Inicio: días anteriores en 'Todo el día'
        if qdate != QDate.currentDate():
            self.periodo = 'Todo el día'

        self.archivo = nuevo_archivo
        # Mantener la pila LIFO sincronizada con la nueva fecha para que al volver no restaure el día anterior
        for snap in self.pila_estados:
            snap['archivo'] = self.archivo
            snap['periodo'] = self.periodo

        mapa_recarga = {
            Marcar_evento: self.marcar_eventos,
            Extraer_evento: self.extraer_eventos,
            Procesar_evento: self.procesamiento,
            Reporte_diario: self.reporte_diario,
            EstadoEstaciones: self.estado_estaciones,
        }
        clase_activa = type(self.widget_activo) if self.widget_activo is not None else None
        lanzador = mapa_recarga.get(clase_activa)
        if lanzador is None and clase_activa is not None and clase_activa.__name__ == 'Caudales':
            lanzador = self.caudales_filtraciones

        if lanzador is not None:
            # Guardar estado del día anterior si estábamos en Procesamiento (sin generar PDF temporal)
            if isinstance(self.widget_activo, Procesar_evento):
                try:
                    self.widget_activo.sincronizar_archivos_dia_y_periodos()
                except Exception as exc:
                    print(f"Aviso al sincronizar día anterior antes de cambiar fecha: {exc}")

            # Desconectar señal cerrado del widget saliente para evitar retorno a Estado B
            if hasattr(self.widget_activo, 'cerrado'):
                try:
                    self.widget_activo.cerrado.disconnect()
                except Exception:
                    pass

            self.limpiar_widget_actual()
            # Desapilar el snapshot anterior para no acumular niveles duplicados en la pila LIFO
            if self.pila_estados:
                self.pila_estados.pop()
            self.setCentralWidget(QWidget(self))
            # Relanzar el mismo subprograma completamente inicializado en la nueva fecha
            lanzador()
            self._actualizar_visibilidad_cambio_fecha_admin()
        else:
            self.actualizar_titulo('PROCESAMIENTO INTEGRADO - RSA', True)
            self._actualizar_visibilidad_cambio_fecha_admin()

    def deshabilitar_menus(self):
        """Deshabilita menús de trabajo (en Estado A inicial deja activos Inicio y Configuración; dentro de subprograma los deshabilita)"""
        self.menu_ingreso_datos.setEnabled(False)
        self.menu_informes.setEnabled(False)
        self.menu_procesamiento.setEnabled(False)
        self.menu_otros_informes.setEnabled(False)
        if self.widget_activo is not None:
            self.menu_inicio.setEnabled(False)
            self.menu_configuracion.setEnabled(False)
            self.accion_respaldo_programa.setEnabled(False)
            self.accion_restaurar_programa.setEnabled(False)
            self.accion_respaldo_datos_proc.setEnabled(False)
            # Inhibir cierre desde la X de la ventana mientras hay un subprograma activo
            self._establecer_cierre_ventana_habilitado(False)
        else:
            self.menu_inicio.setEnabled(True)
            self.menu_configuracion.setEnabled(not self.datos_inicializados)
            es_pc_admin, _, _ = verificar_permiso_respaldo_pc()
            self.accion_respaldo_programa.setEnabled((not self.datos_inicializados) and es_pc_admin)
            self.accion_restaurar_programa.setEnabled(not self.datos_inicializados)
            self.accion_respaldo_datos_proc.setEnabled(not self.datos_inicializados)
            self.accion_inicializar_dia.setVisible(True)
            self.accion_salir.setVisible(True)
            self._establecer_cierre_ventana_habilitado(True)
        self._actualizar_visibilidad_cambio_fecha_admin()

    def _establecer_cierre_ventana_habilitado(self, habilitado: bool):
        """
        Mantiene siempre habilitado el botón 'X' de la barra de título en Windows
        (se conserva la firma por compatibilidad con llamadores existentes).
        """
        if sys.platform != 'win32':
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            hmenu = user32.GetSystemMenu(hwnd, False)
            if hmenu:
                SC_CLOSE = 0xF060
                MF_BYCOMMAND = 0x00000000
                MF_ENABLED = 0x00000000
                user32.EnableMenuItem(hmenu, SC_CLOSE, MF_BYCOMMAND | MF_ENABLED)
                user32.DrawMenuBar(hwnd)
        except Exception:
            pass

    def closeEvent(self, event):
        """
        Permite cerrar la ventana libremente desde la 'X', limpiando antes
        cualquier subprograma activo para evitar referencias huérfanas.
        """
        if self.widget_activo is not None:
            self.limpiar_widget_actual()
        super().closeEvent(event)

    def paintEvent(self, event):
        # Solo dibujar la marca de agua cuando no hay ningún subprograma cargado
        if self.widget_activo is not None:
            return

        ruta_marca = resolver_ruta_recurso('logo rsa.png')
        if not os.path.exists(ruta_marca):
            ruta_marca = resolver_ruta_recurso('logo ucuenca.png')

        if not os.path.exists(ruta_marca):
            return

        painter = QPainter(self)
        try:
            pixmap = QPixmap(ruta_marca)
            if not pixmap.isNull():
                tamano_ventana = self.size()
                
                # Escalar proporcionalmente (+50% de tamaño: ~68% de la ventana)
                ancho_deseado = int(tamano_ventana.width() * 0.68)
                alto_deseado = int(tamano_ventana.height() * 0.68)
                pixmap_escalado = pixmap.scaled(
                    ancho_deseado, alto_deseado,
                    Qt.KeepAspectRatio, Qt.SmoothTransformation
                )

                # Posicionar centrado en la zona de gráficos
                centro_graficos_x = int(tamano_ventana.width() * 0.60)
                x = centro_graficos_x - (pixmap_escalado.width() // 2)
                y = (tamano_ventana.height() - pixmap_escalado.height()) // 2

                painter.setOpacity(0.18)
                painter.drawPixmap(x, y, pixmap_escalado)
        except Exception as e:
            print(f"Aviso en paintEvent: {e}")
        finally:
            painter.end()


def _configurar_log_diagnostico():
    """
    Activa el registro inmediato en `procesamiento/diagnostico_rsa.log` de:
      - Toda salida estándar y de error (stdout / stderr) con flush inmediato.
      - Excepciones Python no capturadas en slots de PyQt5 (sys.excepthook).
      - Fallos nativos C/C++ (faulthandler).
    """
    import faulthandler
    import traceback

    ruta_log = os.path.abspath(os.path.join(ruta_proyecto, 'diagnostico_rsa.log'))
    archivo_log = open(ruta_log, 'a', encoding='utf-8', buffering=1)
    archivo_log.write(f"\n{'=' * 75}\nINICIO SESIÓN RSA: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n{'=' * 75}\n")
    archivo_log.flush()

    try:
        faulthandler.enable(file=archivo_log, all_threads=True)
    except Exception:
        pass

    class _DuplicadorFlujo:
        def __init__(self, original, destino):
            self._orig = original
            self._dest = destino

        def write(self, texto):
            if self._orig is not None:
                try:
                    self._orig.write(texto)
                except Exception:
                    pass
            try:
                self._dest.write(texto)
                self._dest.flush()
            except Exception:
                pass

        def flush(self):
            if self._orig is not None:
                try:
                    self._orig.flush()
                except Exception:
                    pass
            try:
                self._dest.flush()
            except Exception:
                pass

    sys.stdout = _DuplicadorFlujo(sys.stdout, archivo_log)
    sys.stderr = _DuplicadorFlujo(sys.stderr, archivo_log)

    def _excepthook_rsa(exc_type, exc_value, exc_tb):
        traza = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        encabezado = f"\n[EXCEPCIÓN NO CAPTURADA {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]\n"
        try:
            archivo_log.write(encabezado + traza + "\n")
            archivo_log.flush()
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        try:
            QMessageBox.critical(
                None,
                "Error Detectado (Registrado en Log)",
                f"Ocurrió un error inesperado:\n\n{exc_type.__name__}: {exc_value}\n\n"
                f"El detalle completo quedó guardado en:\n{ruta_log}"
            )
        except Exception:
            pass

    sys.excepthook = _excepthook_rsa
    return archivo_log


if __name__ == '__main__':
    _log_rsa_activo = _configurar_log_diagnostico()
    app = QApplication(sys.argv)
    ventana = VentanaPrincipal()
    ventana.showMaximized()
    sys.exit(app.exec_())
