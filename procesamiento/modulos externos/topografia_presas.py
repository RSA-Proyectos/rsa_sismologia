"""
Análisis Topográfico y Auscultación de Presas — Estación Total RUIDE RTS-822A (RSA).

Módulo integral con interfaz Qt Designer (`procesamiento/src/ui/topografia_presas.ui`):
1. Bajada de datos RS-232 en tiempo real (One-Way / ACK-NAK) e importación de crudos
   (.txt, .dat, .sdr, .csv) con parser automático CASS/RUIDE, SDR33 y PENZ.
2. Gestión de histórico de campañas por presa (Labrado, Chanlud u otras) y cálculo de
   deformaciones (ΔE, ΔN, ΔH, azimut, asentamiento ΔZ y Δ3D en mm) con semáforo de alerta.
3. Visor gráfico embebido (Planta con vectores de desplazamiento, Barras ΔH/ΔZ y
   Evolución temporal por hito) con exportación vectorial editable (SVG/PDF) y CAD (DXF).
4. Manual paso a paso para dummies de descarga RS-232 de la RUIDE RTS-822A exportable a HTML.
"""

import csv
import json
import math
import os
import re
import sys
import time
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

import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
import serial
import serial.tools.list_ports
try:
    from pyproj import Transformer
except ImportError:
    Transformer = None

from PyQt5 import uic
from PyQt5.QtCore import Qt, QDate, QThread, pyqtSignal
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QTableWidgetItem, QFileDialog,
    QMessageBox, QHeaderView, QMenu, QDialog, QVBoxLayout,
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QFormLayout, QDoubleSpinBox
)

DIRECTORIO_TOPOGRAFIA_DEFECTO = r"I:\Mi unidad\Convenio ELECAUSTRO\topografia"

# Coordenadas oficiales UTM WGS84 Zona 17S (EPSG:32717) de los bancos fijos PA y PB
# según los Informes Topográficos Oficiales ELECAUSTRO (2023–2026)
BANCOS_OFICIALES_ELECAUSTRO = {
    'chanlud': {
        'epsg': 32717,
        'bases': [
            {'punto': 'PA', 'codigo': 'BASE', 'este': 718598.000, 'norte': 9703688.000, 'cota': 3475.000},
            {'punto': 'PB', 'codigo': 'REF',  'este': 718518.837, 'norte': 9703616.065, 'cota': 3458.161},
        ],
        'hitos': ['P1', 'P2', 'P3', 'P4', 'P5'],
    },
    'labrado': {
        'epsg': 32717,
        'bases': [
            {'punto': 'PA', 'codigo': 'BASE', 'este': 714161.690, 'norte': 9698199.865, 'cota': 3436.455},
            {'punto': 'PB', 'codigo': 'REF',  'este': 714412.645, 'norte': 9697905.983, 'cota': 3438.093},
        ],
        'hitos': ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'P10'],
    },
}

MANUAL_RUIDE_HTML = """
<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Manual para Dummies — Estación Total RUIDE RTS-820A (Ver. 14.02.12)</title>
<style>
  body { font-family: 'Segoe UI', Arial, sans-serif; color: #1e293b; line-height: 1.55; margin: 14px; background: #ffffff; }
  h1 { color: #0f2744; border-bottom: 3px solid #0369a1; padding-bottom: 6px; font-size: 17pt; }
  h2 { color: #0369a1; margin-top: 20px; font-size: 12.5pt; }
  .caja { background: #f8fafc; border-left: 4px solid #0369a1; padding: 10px 14px; margin: 10px 0; border-radius: 4px; }
  .alerta { background: #fef3c7; border-left: 4px solid #d97706; padding: 10px 14px; margin: 10px 0; border-radius: 4px; }
  .peligro { background: #fee2e2; border-left: 4px solid #dc2626; padding: 10px 14px; margin: 10px 0; border-radius: 4px; }
  .exito { background: #ecfdf5; border-left: 4px solid #15803d; padding: 10px 14px; margin: 10px 0; border-radius: 4px; }
  .tecla { display: inline-block; background: #1e293b; color: #ffffff; font-weight: bold; padding: 1px 7px; border-radius: 4px; font-family: Consolas, monospace; font-size: 9.2pt; }
  .tecla-am { display: inline-block; background: #eab308; color: #0f172a; font-weight: bold; padding: 1px 7px; border-radius: 4px; font-family: Consolas, monospace; font-size: 9.2pt; }
  table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 9.3pt; }
  th, td { border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; }
  th { background: #0f2744; color: #ffffff; }
  code { background: #e2e8f0; padding: 1px 5px; border-radius: 3px; font-family: Consolas, monospace; }
</style>
</head>
<body>
<h1>Manual Paso a Paso (para Dummies) — RUIDE RTS-820A (Serie RTS-820 / Ver. 14.02.12)</h1>
<p>Guía operativa basada en el <b>Manual Oficial de la Serie RUIDE RTS-820</b> y en los menús exactos en español de tu equipo (<code>Modelo: RTS-820A | Ver: 14.02.12</code>, teclado tipo Nikon).</p>

<h2>1. Teclas Principales y Mapa del Menú (<span class="tecla">MENU</span>)</h2>
<div class="caja">
  <ul>
    <li><span class="tecla">PWR</span> (rojo): encender / apagar la estación.</li>
    <li><span class="tecla">MENU</span>: abre el menú principal de 10 opciones.</li>
    <li><span class="tecla-am">REC/ENT</span> (amarillo derecha): aceptar / entrar / confirmar envío.</li>
    <li><span class="tecla-am">ESC</span> (amarillo izquierda): volver atrás / cancelar sin guardar.</li>
    <li>Teclas blancas inferiores (<code>MSR1</code>, <code>MSR2</code>, <code>DSP</code>, <code>ANG</code>): funcionan como <b>teclas blandas</b> para las opciones mostradas en la última línea de la pantalla (ej. <code>Trabjo</code>, <code>Comu</code>, <code>Borr</code>, <code>Edit</code>).</li>
  </ul>
  <table>
    <tr><th>Opción del Menú</th><th>Para qué sirve</th></tr>
    <tr><td><b>1.Trabjo</b> (<code>MjorTrb</code>)</td><td>Seleccionar o crear el trabajo activo (ej. <code>261127LB</code> Labrado, <code>260814CH</code> Chanlud).</td></tr>
    <tr><td><b>3.Config</b></td><td>Configurar <b>3.XYZ</b> (<code>Orden: ENZ</code>), <b>5.Comu</b> (puerto RS-232) y <b>8.Grabar</b> (<code>CRU+XYZ</code>, <code>Mem.</code>).</td></tr>
    <tr><td><b>4.Datos</b> (<code>Ver/Edit</code>)</td><td>Inspeccionar puntos guardados: <code>1.DatosCRUD</code>, <code>2.DatosXYZ</code> (ej. <code>SS, LB18</code>), <code>3.ST-&gt;SS/SO/CP</code>, <code>4.ListPT</code>, <code>5.ListCod</code>.</td></tr>
    <tr><td><b>5.Comu</b></td><td><b>1.EnvDat</b> (bajar datos a la PC), <b>2.Carg XYZ</b> (subir coordenadas a la estación), <code>3.ListPT</code>, <code>4.ListCod</code>.</td></tr>
    <tr><td><b>9.Format</b></td><td>⚠️ <i>Cuidado: borra todos los datos o trabajos de la memoria interna. No usar para descargar.</i></td></tr>
    <tr><td><b>10.Info</b></td><td>Muestra modelo (<code>RTS-820A</code>), número de serie y versión de firmware (<code>14.02.12</code>).</td></tr>
  </table>
</div>

<h2>2. PASO 0 — Cable y Puerto COM en Windows 11</h2>
<div class="caja">
  <ol>
    <li>Conecta el cable de 6 pines al puerto <b>SC232</b> de la RUIDE RTS-820A, su extremo <b>DB9</b> al adaptador USB–RS232 y el USB a la PC.</li>
    <li>En la pestaña <b>1. Bajada de Datos</b> de este programa, pulsa <b>Actualizar COM</b> y verifica que aparezca tu puerto (ej. <code>COM7 — Prolific USB-to-Serial Comm Port</code>, o <code>CH340</code> / <code>FTDI</code>).</li>
  </ol>
</div>
<div class="alerta">
  <b>Apartado — Instalación y activación del Driver USB–RS232 (PL2303HXA en Windows 10/11):</b><br>
  El instalador compatible está respaldado dentro de este repositorio en:<br>
  <code>docs\ruide_rts820a\PL2303_Prolific_v3.3.2.105.exe</code> (también puedes lanzarlo directamente con el botón <b>Instalar Driver PL2303 (v3.3.2.105)</b> arriba).
  <ol>
    <li><b>Ejecutar el instalador:</b> haz clic derecho en <code>PL2303_Prolific_v3.3.2.105.exe</code> → <b>Ejecutar como administrador</b> y completa el asistente (esto registra el driver firmado WHQL <code>v3.3.2.105 [27/10/2008]</code> en Windows).</li>
    <li><b>Seleccionar la versión correcta (si Windows sigue mostrando <i>"PL2303HXA PHASED OUT SINCE 2012"</i>):</b>
      <ul>
        <li>Pulsa <code>Win + X</code> → <b>Administrador de dispositivos</b> → <b>Puertos (COM y LPT)</b>.</li>
        <li>Clic derecho sobre el dispositivo Prolific → <b>Actualizar controlador</b> → <b>Examinar mi PC en busca de controladores</b> → <b>Elegir de una lista de controladores disponibles en el equipo</b>.</li>
        <li>Selecciona explícitamente <b>Prolific USB-to-Serial Comm Port Versión: 3.3.2.105 [27/10/2008]</b> (<u>nunca</u> las versiones 2021/2024 como 3.9.x o 5.2.x) → <b>Siguiente</b>.</li>
      </ul>
    </li>
    <li><b>Verificar puerto COM:</b> el dispositivo cambiará a <code>Prolific USB-to-Serial Comm Port (COMx)</code>. Vuelve a la Pestaña 1 y pulsa <b>Actualizar COM</b>.</li>
    <li><i>Nota:</i> si usas un adaptador USB–DB9 con chip <b>CH340</b> o <b>FTDI FT232RL</b>, Windows 11 lo reconoce automáticamente sin necesidad de este paso.</li>
  </ol>
</div>

<h2>3. PASO 1 — Configurar la Estación RUIDE RTS-820A (Obligatorio la primera vez)</h2>
<div class="alerta">
  <b>⚠️ MUY IMPORTANTE:</b> La estación total <b>DEBE</b> tener exactamente estos 5 parámetros en su pantalla; de lo contrario llegarán símbolos ilegibles a la PC. Una vez guardados, quedan memorizados en el equipo.
</div>
<div class="caja">
  <ol>
    <li>Enciende la estación y pulsa <span class="tecla">MENU</span> → <b>3.Config</b> (tecla <span class="tecla">3</span>) → <b>5.Comu</b> (tecla <span class="tecla">5</span>).</li>
    <li>Verás la pantalla <code>&lt;Comu&gt;</code>. Muévete con <code>▲</code>/<code>▼</code> y cambia cada valor con <code>◄</code>/<code>►</code> hasta que quede <b>exactamente así</b>:
      <table>
        <tr><th>Campo en la pantalla RUIDE</th><th>Valor OBLIGATORIO</th><th>Nota para dummies</th></tr>
        <tr><td><b>Modo</b></td><td><b><code>Config</code></b></td><td><u>No</u> dejar en <code>Ruide</code> (si está en <code>Ruide</code> ignora los parámetros).</td></tr>
        <tr><td><b>Baudio</b></td><td><b><code>9600</code></b></td><td>Velocidad estándar verificada.</td></tr>
        <tr><td><b>Data</b></td><td><b><code>L:7</code></b></td><td>7 bits de datos. <u>No</u> usar <code>L:8</code> porque obliga paridad Impar y corrompe los caracteres en el adaptador USB.</td></tr>
        <tr><td><b>Paridad</b></td><td><b><code>Par</code></b></td><td>Se selecciona automáticamente al poner <code>L:7</code> (equivale a <b><code>9600 7E1</code></b> en la PC).</td></tr>
        <tr><td><b>Detener</b></td><td><b><code>1</code></b></td><td>1 bit de parada.</td></tr>
      </table>
    </li>
    <li>Pulsa <span class="tecla-am">REC/ENT</span> para <b>guardar</b> la configuración y luego <span class="tecla-am">ESC</span> para volver al menú principal.</li>
  </ol>
</div>
<div class="exito">
  <b>Resumen verificado en equipo real:</b> Estación en <b><code>Modo: Config | 9600 | L:7 | Paridad: Par | Detener: 1</code></b> + PC en <b><code>9600 7E1 — RUIDE L:7 / Par</code></b> (ya seleccionado por defecto en la Pestaña 1). Entrega líneas limpias como <code>LB1,1005.742,1188.965,92.332,</code>.
</div>

<h2>4. PASO 2 — Poner la PC a ESCUCHAR (siempre ANTES de enviar)</h2>
<div class="caja">
  <ol>
    <li>En la barra superior del programa elige la <b>Presa</b> (<i>Labrado</i>, <i>Chanlud</i> u otra).</li>
    <li>En la pestaña <b>1. Bajada de Datos</b> verifica:
      <ul>
        <li><b>Puerto COM:</b> se selecciona automáticamente el adaptador USB (ej. <code>COM7</code>)</li>
        <li><b>Perfil RUIDE:</b> <code>9600 7E1 — RUIDE L:7 / Par</code> <i>(ya viene por defecto, no hace falta tocarlo)</i></li>
        <li><b>Fecha Campaña</b> y nombre de la campaña (ej. <code>261127LB</code>).</li>
      </ul>
    </li>
    <li>Pulsa el botón verde <b>Conectar y Escuchar</b>. La PC limpiará pruebas anteriores y quedará esperando los datos.</li>
  </ol>
</div>

<h2>5. PASO 3 — Cómo Escoger el Archivo (Trabajo) en la RUIDE y Enviarlo a la PC</h2>
<div class="caja">
  <p>En la RUIDE RTS-820A cada campaña se guarda como un <b>Trabajo</b> (archivo) dentro de la lista <code>MjorTrb</code> (ej. <code>261127LB</code>, <code>260814CH</code>, etc.). Si hay varios archivos guardados, puedes elegir exactamente cuál bajar de <b>dos maneras</b>:</p>
  <ul>
    <li><b>Opción A (recomendada — desde el menú de Trabajos):</b>
      <ol>
        <li>Pulsa <span class="tecla">MENU</span> → <b>1.Trabjo</b> (tecla <span class="tecla">1</span>). Verás la lista <code>MjorTrb</code> con todos los trabajos guardados (el activo tiene un asterisco <code>*</code>).</li>
        <li>Muévete con las flechas <code>▲</code> / <code>▼</code> hasta señalar el archivo que deseas bajar a la PC.</li>
        <li>Pulsa <span class="tecla-am">REC/ENT</span> para activarlo (verás que queda seleccionado con <code>*</code>) y luego <span class="tecla-am">ESC</span> para volver al menú principal.</li>
      </ol>
    </li>
    <li><b>Opción B (directamente dentro de Envío de Datos):</b>
      <ol>
        <li>Pulsa <span class="tecla">MENU</span> → <b>5.Comu</b> (<span class="tecla">5</span>) → <b>1.EnvDat</b> (<span class="tecla">1</span>).</li>
        <li>Mira la primera línea <b><code>Trabjo:</code></b> en la pantalla <code>&lt;EnvDato&gt;</code>. Si <u>no</u> es el archivo que quieres bajar, pulsa la tecla blanca <b><code>MSR1</code></b> (justo debajo de la etiqueta <b><code>Trabjo</code></b> en la esquina inferior izquierda de la pantalla).</li>
        <li>En la lista <code>MjorTrb</code> elige tu archivo con <code>▲</code> / <code>▼</code> y pulsa <span class="tecla-am">REC/ENT</span>. Confirmarás que <code>Trabjo:</code> ya muestra el nombre correcto.</li>
      </ol>
    </li>
  </ul>
  <p><b>Una vez seleccionado el archivo en <code>&lt;EnvDato&gt;</code>:</b></p>
  <ol>
    <li>Verifica los 3 campos en pantalla:
      <ul>
        <li><b>Trabjo:</b> el archivo que acabas de escoger (ej. <code>261127LB</code>).</li>
        <li><b>Frmt:</b> dejar en <b><code>Ruide</code></b>.</li>
        <li><b>Datos:</b> elegir <b><code>DatosXYZ</code></b> (para bajar coordenadas E, N, Z listas para el análisis de presas).</li>
      </ul>
    </li>
    <li>Pulsa <span class="tecla-am">REC/ENT</span> para iniciar la transmisión. Verás llegar todas las líneas en tiempo real en el cuadro izquierdo de la PC.</li>
  </ol>
  <p><i>💡 ¿Vas a bajar varios archivos seguidos?</i> Al terminar el primero pulsa <b>Detener</b> y <b>Registrar en Histórico de Presa</b>; luego actualiza la <b>Presa / Fecha Campaña</b> si corresponde, pulsa otra vez <b>Conectar y Escuchar</b> (limpia automáticamente la descarga anterior) y repite eligiendo el siguiente trabajo en la RUIDE.</p>
</div>

<h2>6. PASO 4 — Organizar, Guardar, Convertir a UTM y Analizar Deformaciones</h2>
<div class="exito">
  <ol>
    <li>Al terminar el envío en la estación, pulsa <b>Detener</b> en la PC. El programa parseará y ordenará automáticamente todos los puntos en la tabla derecha (<code>Punto | Código | Este | Norte | Cota</code>).</li>
    <li>Pulsa <b>Registrar en Histórico de Presa</b> para añadir la campaña a <code>historico_topografico.csv</code> (y guardar respaldo crudo).</li>
    <li>Pulsa <b>Exportar TXT + CSV + DXF 3D</b> si quieres los archivos listos para Excel, QGIS o AutoCAD.</li>
    <li>Abre la pestaña <b>2. Análisis de Deformaciones</b> para comparar Época 0 vs. Época actual (ΔE, ΔN, ΔH y asentamiento ΔZ en mm), la pestaña <b>3. Gráficos</b> para ver vectores en planta y evolución temporal, y la pestaña <b>4. Conversión a UTM (Ecuador)</b> para proyectar a UTM WGS84 (<code>EPSG:32717</code>) y exportar CSV, DXF 3D UTM o KML para Google Earth.</li>
  </ol>
</div>

<h2>7. Carga desde la PC hacia la RUIDE (<code>2.Carg XYZ</code>, <code>3.ListPT</code> y <code>4.ListCod</code>)</h2>
<div class="caja">
  <p>En el menú <b><code>5.Comu</code></b> de la estación, además de <code>1.EnvDat</code> (bajar datos a la PC), existen <b>3 opciones de carga (PC → Estación)</b> integradas en el botón naranja <b>Subir a RUIDE (PC → Estación)</b> de la Pestaña 1. Así es como ayudan en el monitoreo de presas:</p>
  <table>
    <tr><th>Opción en RUIDE</th><th>Qué sube desde la PC</th><th>Cómo ayuda en el control de presas</th></tr>
    <tr>
      <td><b><code>2.Carg XYZ</code></b><br><i>(Coordenadas)</i></td>
      <td>Lista de puntos <code>PT,E,N,Z,CD</code> de la tabla actual (ej. base fija <code>LB</code> e hitos de Época 0).</td>
      <td><b>1) Estacionamiento sin errores de tipeo:</b> evitas digitar coordenadas de la base y referencia en campo.<br><b>2) Replanteo (<code>S-O</code>) y control en sitio:</b> permite ubicar hitos tapados por vegetación o verificar en el momento si un hito se movió.</td>
    </tr>
    <tr>
      <td><b><code>3.ListPT</code></b><br><i>(Lista de Puntos — <code>POINT.LST</code>)</i></td>
      <td>Catálogo ordenado con los nombres exactos de tus hitos (ej. <code>LB</code>, <code>LB1</code>…<code>LB23</code>).</td>
      <td><b>Evita inconsistencias de nombres en campo:</b> en vez de tipear cada nombre a mano (donde a veces alguien escribe <code>LB01</code> o <code>LB-1</code> y rompe el cruce histórico), el operador solo elige el hito de la lista en la estación.</td>
    </tr>
    <tr>
      <td><b><code>4.ListCod</code></b><br><i>(Lista de Códigos — <code>CODE.LST</code>)</i></td>
      <td>Diccionario estandarizado por capas (<code>CONTROL_PRESA</code>: <code>BASE</code>, <code>REF</code>, <code>HITO</code>, <code>CORO</code>…; <code>OBRAS_HIDRAULICAS</code>: <code>VERT</code>, <code>PIEZ</code>, <code>FILT</code>…).</td>
      <td><b>Estandariza campañas y filtros automáticos:</b> todos los operadores usan exactamente los mismos códigos, lo que permite filtrar hitos, coronación, piezómetros o drenes automáticamente al bajar los datos.</td>
    </tr>
  </table>
  <p><b>Pasos para subir cualquiera de las 3 opciones (siempre en <code>Modo: Config | 9600 | L:7 | Par | 1</code>):</b></p>
  <ol>
    <li><b>Solo para <code>2.Carg XYZ</code>:</b> en la estación elige o crea primero el trabajo destino en <span class="tecla">MENU</span> → <b>1.Trabjo</b> (<code>MjorTrb</code>), ya que las coordenadas se guardarán dentro del trabajo activo (<code>*</code>).</li>
    <li>En la <b>estación RUIDE</b> entra a <span class="tecla">MENU</span> → <b>5.Comu</b> (<span class="tecla">5</span>) y elige <b><code>2.Carg XYZ</code></b>, <b><code>3.ListPT</code></b> o <b><code>4.ListCod</code></b> → pulsa <span class="tecla-am">REC/ENT</span> para que la estación quede <b>esperando recibir</b>.</li>
    <li>En la <b>PC</b> (Pestaña 1), pulsa el botón naranja <b>Subir a RUIDE (PC → Estación)</b> y elige la misma opción.</li>
    <li>En <code>3.ListPT</code> y <code>4.ListCod</code> podrás revisar o editar la lista antes de pulsar <b>Enviar ahora a RUIDE</b> (y también guardar una copia <code>.lst</code>).</li>
  </ol>
  <p><i>💡 ¿Quieres editar códigos (<code>BASE</code>, <code>HITO</code>, <code>CORO</code>…) o armar el archivo tomando como base una campaña previa (ej. Labrado)?</i> Abre la pestaña <b>5. Preparar Subida (RUIDE)</b>, edita directamente la tabla de puntos y códigos, revisa la vista previa exacta del archivo y súbelo o genera el paquete completo en disco.</p>
</div>

<h2>8. Flujo Recomendado de Preparación de Campaña (Oficina → Campo → Oficina)</h2>
<div class="exito">
  <p>Puedes preparar toda la campaña de <b>Labrado</b> o <b>Chanlud</b> el día anterior en oficina y salir a campo únicamente a estacionar y levantar:</p>
  <ol>
    <li><b>Día anterior en oficina (Preparación):</b>
      <ul>
        <li>En la RUIDE crea un trabajo nuevo en <span class="tecla">MENU</span> → <b>1.Trabjo</b> (ej. <code>261215LB</code> o <code>261215CH</code>) y déjalo activo (<code>*</code>).</li>
        <li>En la PC abre la pestaña <b>5. Preparar Subida (RUIDE)</b>, selecciona la presa, carga la campaña base (o tus coordenadas UTM de Pestaña 4) y asigna los códigos (<code>BASE</code>, <code>REF</code>, <code>HITO</code>, <code>CORO</code>… o pulsa <b>Auto BASE / HITO</b>).</li>
        <li>Pulsa <b>Generar Paquete de Campaña (Todos)</b> si deseas guardar en disco los 4 archivos listos (<code>Solo BASE/REF</code>, <code>Completo Replanteo</code>, <code>POINT.LST</code> y <code>CODE.LST</code>).</li>
        <li><b>Subida recomendada al trabajo nuevo de medición:</b>
          <ul>
            <li>Sube en <b><code>2A. Carg XYZ — Solo BASE y REF</code></b> únicamente los puntos fijos de estacionamiento (<code>BASE</code> y <code>REF</code>). <i>¿Por qué solo BASE y REF?</i> Porque si subes también las coordenadas viejas de todos los hitos al mismo trabajo de medición, la estación avisará de "punto duplicado" cuando vuelvas a medir <code>LB1</code>…<code>LB23</code>. Si necesitas replantear hitos tapados (<code>S-O</code>), sube el archivo <code>2B. Completo</code> en un trabajo separado de referencia.</li>
            <li>Sube <b><code>3. ListPT (POINT.LST)</code></b> con los nombres exactos de los hitos y <b><code>4. ListCod (CODE.LST)</code></b> con los códigos. Ambos quedan guardados en la memoria del equipo y solo debes actualizarlos si cambian los hitos o códigos.</li>
          </ul>
        </li>
        <li><i>Consejo la primera vez:</i> haz una prueba rápida en oficina creando un trabajo <code>PRUEBA01</code> en la RUIDE y subiendo los archivos para confirmar que el equipo los recibe sin errores antes de viajar a la presa.</li>
      </ul>
    </li>
    <li><b>En campo (Solo levantar):</b>
      <ul>
        <li>Enciende la RUIDE, verifica el trabajo activo (<code>*</code>), estaciona llamando a tu <code>BASE</code> y <code>REF</code> ya cargados (sin digitar coordenadas) y mide cada hito eligiendo su nombre y código desde las listas precargadas.</li>
      </ul>
    </li>
    <li><b>De regreso en oficina (Análisis automático):</b>
      <ul>
        <li>Descarga el trabajo en la <b>Pestaña 1</b> (<code>9600 7E1</code>), pulsa <b>Registrar en Histórico de Presa</b> y revisa al instante <b>Pestaña 2</b> (deformaciones en mm), <b>Pestaña 3</b> (gráficos) y <b>Pestaña 4</b> (UTM Ecuador <code>EPSG:32717</code> y KML Google Earth).</li>
      </ul>
    </li>
  </ol>
</div>

<h2>9. Solución Rápida de Problemas</h2>
<table>
  <tr><th>Síntoma</th><th>Causa probable</th><th>Solución</th></tr>
  <tr><td>No llega ninguna línea</td><td>Se envió antes de pulsar <i>Conectar y Escuchar</i> o puerto COM incorrecto</td><td>Verifica el COM (ej. <code>COM7</code>), pulsa primero <b>Conectar y Escuchar</b> y vuelve a enviar desde <code>5.Comu → 1.EnvDat</code>.</td></tr>
  <tr><td>Llegan caracteres raros (<code>JÅ1‚6“...</code> o <code>NÅ±...</code>)</td><td>La estación sigue en <code>Modo: Ruide</code> o en <code>Data: L:8 / Impar</code></td><td>En la estación entra a <b><code>MENU → 3.Config → 5.Comu</code></b>, pon <b><code>Modo: Config | Baudio: 9600 | Data: L:7 | Paridad: Par | Detener: 1</code></b>, guarda con <b><code>REC/ENT</code></b> y deja la PC en <b><code>9600 7E1 — RUIDE L:7 / Par</code></b>.</td></tr>
  <tr><td>No aparece el puerto COM en la lista</td><td>Driver Prolific de Windows 11 bloqueando el chip <code>PL2303HXA</code></td><td>Revisa el <b>Apartado del Driver</b> en el Paso 0 y selecciona la versión <code>3.3.2.105 [27/10/2008]</code> en el Administrador de dispositivos.</td></tr>
  <tr><td>Llegan líneas pero la tabla sale vacía</td><td>Se eligió <code>Datos: DatosCRUD</code> en vez de <code>DatosXYZ</code></td><td>En <code>5.Comu → 1.EnvDat</code> cambia <b>Datos</b> a <b><code>DatosXYZ</code></b> y vuelve a enviar.</td></tr>
</table>
</body>
</html>
"""


def clave_orden_natural(texto):
    """Clave de ordenamiento natural para códigos/números de punto (ej. H1, H2, ..., H10)."""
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
    de diccionarios: {'punto', 'codigo', 'este', 'norte', 'cota', 'formato'}.
    Soporta CASS/RUIDE (.dat), SDR33 (08KI/08TP/02TP) y tablas CSV/TSV/espacios.
    """
    puntos = []
    if not texto_crudo:
        return puntos

    for linea_raw in texto_crudo.splitlines():
        linea = linea_raw.strip().strip('\x02\x03\x04\x06\x15')
        if not linea or linea.startswith('#') or linea.startswith('//'):
            continue

        # 1) Formato SDR33 (08KI, 08TP, 02TP)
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

        # 1B) Formato nativo Ruide / Nikon (Frmt: Ruide, Datos: DatosXYZ -> MP/UP/CP,Pt,Pt2,E,N,Z,Cod)
        if ',' in linea:
            partes_raw = [p.strip() for p in linea.split(',')]
            if len(partes_raw) >= 6 and partes_raw[0].upper() in ('MP', 'UP', 'CP'):
                # En Nikon/Ruide: MP,Pt,[Pt_ref],E,N,Z,Cod (Orden ENZ) o MP,Pt,E,N,Z,Cod
                if len(partes_raw) >= 7 and _es_flotante(partes_raw[3]) and _es_flotante(partes_raw[4]) and _es_flotante(partes_raw[5]):
                    puntos.append({
                        'punto': partes_raw[1] or str(len(puntos) + 1),
                        'codigo': partes_raw[6] if partes_raw[6] else 'SIN_COD',
                        'este': float(partes_raw[3].replace(',', '.')),
                        'norte': float(partes_raw[4].replace(',', '.')),
                        'cota': float(partes_raw[5].replace(',', '.')),
                        'formato': 'Ruide/Nikon'
                    })
                    continue
                if _es_flotante(partes_raw[2]) and _es_flotante(partes_raw[3]) and _es_flotante(partes_raw[4]):
                    puntos.append({
                        'punto': partes_raw[1] or str(len(puntos) + 1),
                        'codigo': partes_raw[5] if partes_raw[5] else 'SIN_COD',
                        'este': float(partes_raw[2].replace(',', '.')),
                        'norte': float(partes_raw[3].replace(',', '.')),
                        'cota': float(partes_raw[4].replace(',', '.')),
                        'formato': 'Ruide/Nikon'
                    })
                    continue
            if partes_raw[0].upper() in ('CO', 'ST', 'SS', 'F1', 'F2', 'MC'):
                # Líneas de comentario u observaciones crudas sin coordenadas XYZ
                continue

        # 2) Formato delimitado (CASS / RUIDE .dat / PT,E,N,Z,CD / CSV / TSV / espacios)
        if ',' in linea:
            partes = [p.strip() for p in linea.split(',')]
        elif ';' in linea:
            partes = [p.strip() for p in linea.split(';')]
        elif '\t' in linea:
            partes = [p.strip() for p in linea.split('\t')]
        else:
            partes = linea.split()

        if len(partes) >= 4 and partes[0].lower() in ('punto', 'pt', 'id', 'no', 'n', 'point', 'hito'):
            continue

        # Caso A: CASS estándar RUIDE/South -> Punto, Codigo, Este, Norte, Cota
        if len(partes) >= 5 and _es_flotante(partes[2]) and _es_flotante(partes[3]) and _es_flotante(partes[4]):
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

        # Caso B: Punto, Este, Norte, Cota [, Codigo]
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
    """Exporta puntos 3D (Este, Norte, Cota) a DXF AutoCAD R12 separados en capas por código."""
    contenido = []

    def agregar(cod, val):
        contenido.append(str(cod))
        contenido.append(str(val))

    def limpiar_capa(codigo_txt):
        limpio = re.sub(r'[^A-Za-z0-9_\-]', '_', str(codigo_txt or 'SIN_COD').strip().upper())
        return limpio[:24] or 'SIN_COD'

    codigos_unicos = sorted({limpiar_capa(p['codigo']) for p in puntos})
    colores_ciclo = [1, 2, 3, 4, 5, 6, 7]

    agregar(0, "SECTION")
    agregar(2, "HEADER")
    agregar(9, "$ACADVER")
    agregar(1, "AC1009")
    agregar(0, "ENDSEC")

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

    agregar(0, "SECTION")
    agregar(2, "BLOCKS")
    agregar(0, "ENDSEC")

    agregar(0, "SECTION")
    agregar(2, "ENTITIES")
    for p in puntos:
        cod = limpiar_capa(p['codigo'])
        x, y, z = float(p['este']), float(p['norte']), float(p['cota'])
        agregar(0, "POINT")
        agregar(8, f"PT_{cod}")
        agregar(10, f"{x:.4f}")
        agregar(20, f"{y:.4f}")
        agregar(30, f"{z:.4f}")

        agregar(0, "TEXT")
        agregar(8, f"TXT_{cod}")
        agregar(10, f"{x + altura_texto * 0.4:.4f}")
        agregar(20, f"{y + altura_texto * 0.4:.4f}")
        agregar(30, f"{z:.4f}")
        agregar(40, f"{altura_texto:.3f}")
        agregar(1, f"{p['punto']} ({z:.3f})")

    agregar(0, "ENDSEC")
    agregar(0, "EOF")

    with open(ruta_dxf, "w", encoding="ascii", errors="replace") as f:
        f.write("\n".join(contenido) + "\n")


def escribir_dxf_vectores_deformacion(ruta_dxf, deformaciones, escala_vectores=500.0):
    """
    Exporta a DXF (AutoCAD R12) el plano de vectores de desplazamiento horizontal exagerados
    por `escala_vectores` (m/m), hitos base y etiquetas con ΔH y ΔZ en mm.
    """
    contenido = []

    def agregar(cod, val):
        contenido.append(str(cod))
        contenido.append(str(val))

    agregar(0, "SECTION")
    agregar(2, "HEADER")
    agregar(9, "$ACADVER")
    agregar(1, "AC1009")
    agregar(0, "ENDSEC")

    agregar(0, "SECTION")
    agregar(2, "TABLES")
    capas = [("0", 7), ("HITOS_BASE", 3), ("VECTORES_DH", 1), ("TEXTOS_DEF", 7)]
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

    agregar(0, "SECTION")
    agregar(2, "BLOCKS")
    agregar(0, "ENDSEC")

    agregar(0, "SECTION")
    agregar(2, "ENTITIES")
    for d in deformaciones:
        e0, n0, z0 = d['e0'], d['n0'], d['z0']
        de_m = (d['de_mm'] / 1000.0) * escala_vectores
        dn_m = (d['dn_mm'] / 1000.0) * escala_vectores
        e1, n1 = e0 + de_m, n0 + dn_m

        agregar(0, "POINT")
        agregar(8, "HITOS_BASE")
        agregar(10, f"{e0:.4f}")
        agregar(20, f"{n0:.4f}")
        agregar(30, f"{z0:.4f}")

        agregar(0, "LINE")
        agregar(8, "VECTORES_DH")
        agregar(62, 1 if d['estado'] == 'ALERTA' else (2 if d['estado'] == 'PRECAUCION' else 5))
        agregar(10, f"{e0:.4f}")
        agregar(20, f"{n0:.4f}")
        agregar(30, f"{z0:.4f}")
        agregar(11, f"{e1:.4f}")
        agregar(21, f"{n1:.4f}")
        agregar(31, f"{z0:.4f}")

        etiqueta = f"{d['punto']} dH={d['dh_mm']:.1f}mm dZ={d['dz_mm']:+.1f}mm"
        agregar(0, "TEXT")
        agregar(8, "TEXTOS_DEF")
        agregar(10, f"{e0 + 0.5:.4f}")
        agregar(20, f"{n0 + 0.5:.4f}")
        agregar(30, f"{z0:.4f}")
        agregar(40, "0.600")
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
                    # En drivers PL2303 antiguos con 7 bits puede quedar el bit de paridad en bit 7
                    if self.bytesize == 7:
                        datos = bytes(b & 0x7F for b in datos)
                    texto = datos.decode('latin-1', errors='replace')
                    self.datos_recibidos.emit(texto)
                    if self.modo_ack and (b'\n' in datos or b'\r' in datos or b'\x03' in datos):
                        try:
                            ser.write(b'\x06')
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


class VentanaTopografiaPresas(QMainWindow):
    """Aplicación principal de Análisis Topográfico de Presas y Bajada RUIDE RTS-822A."""

    def __init__(self):
        super().__init__()
        ruta_ui = os.path.abspath(os.path.join(ruta_proyecto, 'src', 'ui', 'topografia_presas.ui'))
        uic.loadUi(ruta_ui, self)

        self.hilo_serie = None
        self.puntos_todos = []
        self.bytes_totales = 0
        self.registros_historico = []  # lista de dicts del historico_topografico.csv de la presa activa
        self.deformaciones_actuales = []
        self.resultados_utm = []

        self._conectar_interfaz()
        self.refrescar_puertos()
        self.cargar_historico_presa()

    def _conectar_interfaz(self):
        """Conecta señales, inicializa valores por defecto e inserta el visor Matplotlib embebido."""
        dir_def = DIRECTORIO_TOPOGRAFIA_DEFECTO if os.path.isdir(os.path.dirname(DIRECTORIO_TOPOGRAFIA_DEFECTO)) else os.path.abspath(ruta_proyecto)
        self.txt_dir_base.setText(dir_def)
        self.selector_fecha_campana.setDate(QDate.currentDate())
        self._actualizar_nombre_campana()

        self.tabla_puntos.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla_deformaciones.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla_utm.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tabla_preparar_subida.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.splitter_bajada.setSizes([430, 810])
        self.splitter_subida.setSizes([720, 480])

        # Visor Matplotlib embebido en Pestaña 3
        self.figura_topo = Figure(figsize=(10.0, 5.8), dpi=100)
        self.canvas_topo = FigureCanvas(self.figura_topo)
        self.toolbar_topo = NavigationToolbar(self.canvas_topo, self.contenedor_grafico_topo)
        self.layout_grafico_topo.addWidget(self.toolbar_topo)
        self.layout_grafico_topo.addWidget(self.canvas_topo, stretch=1)

        # Manual para dummies en Pestaña 4
        self.visor_manual.setHtml(MANUAL_RUIDE_HTML)

        # Conexiones barra superior
        self.btn_elegir_dir_base.clicked.connect(self.seleccionar_directorio_base)
        self.cmb_presa.currentTextChanged.connect(self._al_cambiar_presa)
        self.selector_fecha_campana.dateChanged.connect(self._actualizar_nombre_campana)

        # Conexiones Pestaña 1 (Bajada RS-232)
        self.btn_refrescar.clicked.connect(self.refrescar_puertos)
        self.btn_conectar.clicked.connect(self.iniciar_recepcion)
        self.btn_detener.clicked.connect(self.detener_recepcion)
        self.btn_abrir_archivo.clicked.connect(self.abrir_archivo_crudo)
        self.btn_procesar.clicked.connect(self.procesar_texto_crudo)
        self.btn_limpiar.clicked.connect(self.limpiar_todo)
        self.cmb_filtro_codigo.currentTextChanged.connect(self.actualizar_tabla)
        self.cmb_orden.currentIndexChanged.connect(self.actualizar_tabla)
        self.btn_dedup.clicked.connect(self.eliminar_duplicados)
        self.btn_promediar_repetidos.clicked.connect(self.promediar_lecturas_repetidas)
        self.btn_registrar_historico.clicked.connect(self.registrar_en_historico_presa)
        self.btn_guardar_paquete.clicked.connect(self.guardar_paquete_organizado)

        # Menú desplegable de carga PC -> RUIDE (2.Carg XYZ, 3.ListPT, 4.ListCod)
        menu_subir = QMenu(self)
        menu_subir.addAction(
            "2. Carg XYZ — Subir Coordenadas (Base / Hitos para replanteo)",
            self.enviar_coordenadas_a_estacion
        )
        menu_subir.addAction(
            "3. ListPT — Subir Lista de Puntos (POINT.LST — evita errores de nombre)",
            lambda: self.enviar_lista_a_estacion('ListPT')
        )
        menu_subir.addAction(
            "4. ListCod — Subir Lista de Códigos de Presa (CODE.LST — estandariza códigos)",
            lambda: self.enviar_lista_a_estacion('ListCod')
        )
        self.btn_subir_estacion.setMenu(menu_subir)

        # Conexiones Pestaña 2 (Deformaciones)
        self.btn_calcular_def.clicked.connect(self.calcular_deformaciones)
        self.btn_exportar_def.clicked.connect(self.exportar_analisis_deformaciones)

        # Conexiones Pestaña 3 (Gráficos)
        self.cmb_tipo_grafico.currentIndexChanged.connect(self.actualizar_grafico_auscultacion)
        self.cmb_hito_serie.currentIndexChanged.connect(self.actualizar_grafico_auscultacion)
        self.btn_actualizar_grafico.clicked.connect(self.actualizar_grafico_auscultacion)
        self.btn_exportar_grafico_vec.clicked.connect(self.exportar_grafico_vectorial)

        # Conexiones Pestaña 4 (Conversión a UTM - Ecuador)
        self.cmb_fuente_utm.currentIndexChanged.connect(self._actualizar_puntos_control_utm)
        self.chk_usar_p2.toggled.connect(self._alternar_modo_p2_utm)
        self.btn_p1_latlon.clicked.connect(self.ingresar_latlon_p1_utm)
        self.btn_calc_escala.clicked.connect(self.calcular_factor_escala_ecuador)
        self.btn_cargar_oficial_utm.clicked.connect(self.cargar_bancos_oficiales_utm)
        self.btn_convertir_utm.clicked.connect(self.convertir_a_utm_ecuador)
        self.btn_guardar_georef.clicked.connect(self.guardar_georreferenciacion_presa)
        self.btn_exportar_utm_csv.clicked.connect(lambda: self.exportar_utm('csv'))
        self.btn_exportar_utm_dxf.clicked.connect(lambda: self.exportar_utm('dxf'))
        self.btn_exportar_utm_kml.clicked.connect(lambda: self.exportar_utm('kml'))

        # Conexiones Pestaña 5 (Preparar y Estructurar Archivo para Subir a RUIDE)
        self.btn_cargar_base_subida.clicked.connect(self.cargar_base_preparar_subida)
        self.btn_cargar_oficial_subida.clicked.connect(self.cargar_bancos_oficiales_subida)
        self.btn_importar_subida.clicked.connect(self.importar_archivo_preparar_subida)
        self.btn_aplicar_cod_sel.clicked.connect(self.aplicar_codigo_preparar_subida)
        self.btn_auto_codigos.clicked.connect(self.auto_etiquetar_codigos_subida)
        self.btn_agregar_fila_sub.clicked.connect(self.agregar_fila_preparar_subida)
        self.btn_eliminar_fila_sub.clicked.connect(self.eliminar_filas_preparar_subida)
        self.cmb_tipo_archivo_subida.currentIndexChanged.connect(self.actualizar_preview_subida)
        self.tabla_preparar_subida.itemChanged.connect(self.actualizar_preview_subida)
        self.btn_generar_paquete_subida.clicked.connect(self.generar_paquete_campana_ruide)
        self.btn_guardar_archivo_subida.clicked.connect(self.guardar_archivo_preparar_subida)
        self.btn_enviar_subida_ruide.clicked.connect(self.enviar_archivo_preparado_a_ruide)

        # Conexiones Pestaña 6 (Manual y Driver)
        self.btn_instalar_driver.clicked.connect(self.lanzar_instalador_driver)
        self.btn_exportar_manual.clicked.connect(self.exportar_manual_html)

    # =========================================================================
    #  GESTIÓN DE DIRECTORIO BASE Y PRESA
    # =========================================================================
    def _actualizar_nombre_campana(self):
        presa_txt = self.cmb_presa.currentText().strip() or 'Presa'
        suf_map = {'labrado': 'LB', 'chanlud': 'CH'}
        suf = suf_map.get(presa_txt.lower(), re.sub(r'[^A-Za-z0-9]', '', presa_txt).upper()[:2] or 'PR')
        # Nomenclatura de 8 caracteres compatible con MjorTrb de RUIDE RTS-820A (ej. 261209LB)
        fecha_2d = self.selector_fecha_campana.date().toString('yyMMdd')
        self.txt_proyecto.setText(f"{fecha_2d}{suf}")

    def _al_cambiar_presa(self):
        self._actualizar_nombre_campana()
        self.cargar_historico_presa()

    def seleccionar_directorio_base(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar Carpeta Base de Topografía", self.txt_dir_base.text())
        if carpeta:
            self.txt_dir_base.setText(carpeta)
            self.cargar_historico_presa()

    def _ruta_historico_presa(self):
        presa = re.sub(r'[^A-Za-z0-9_\-]', '_', self.cmb_presa.currentText().strip() or 'Presa')
        return os.path.join(self.txt_dir_base.text().strip(), presa, "historico_topografico.csv")

    # =========================================================================
    #  PESTAÑA 1: BAJADA RS-232 Y ORGANIZACIÓN
    # =========================================================================
    def _obtener_parametros_perfil(self):
        """Extrae (baudios, bytesize, paridad, stopbits, etiqueta) del Perfil RUIDE seleccionado."""
        partes = self.cmb_perfil_ruide.currentText().split()
        baudios = int(partes[0]) if partes and partes[0].isdigit() else 9600
        fmt = partes[1] if len(partes) > 1 and len(partes[1]) == 3 else "7E1"
        bytesize = 7 if fmt[0] == '7' else 8
        paridad = fmt[1]
        stopbits = int(fmt[2])
        return baudios, bytesize, paridad, stopbits, f"{baudios} {fmt}"

    def refrescar_puertos(self):
        self.cmb_puerto.clear()
        puertos = list(serial.tools.list_ports.comports())
        if not puertos:
            self.cmb_puerto.addItem("(No se detectan puertos COM activos)", "")
            return
        idx_usb = 0
        for idx, p in enumerate(puertos):
            desc = f"{p.device} — {p.description}"
            self.cmb_puerto.addItem(desc, p.device)
            if any(k in desc.upper() for k in ("PROLIFIC", "CH340", "FTDI", "USB-SERIAL", "USB SERIAL")):
                idx_usb = idx
        self.cmb_puerto.setCurrentIndex(idx_usb)

    def iniciar_recepcion(self):
        puerto = self.cmb_puerto.currentData()
        if not puerto:
            QMessageBox.warning(self, "Sin puerto COM", "Seleccione un puerto COM válido (revise la pestaña 4: Manual si no aparece).")
            return

        # Limpiar captura anterior automáticamente para evitar mezclar pruebas
        self.txt_crudo.clear()
        self.bytes_totales = 0
        baudios, bytesize, paridad, stopbits, etq = self._obtener_parametros_perfil()

        self.hilo_serie = HiloLectorSerie(
            puerto=puerto, baudios=baudios, bytesize=bytesize,
            paridad=paridad, stopbits=stopbits, modo_ack=False, parent=self
        )
        self.hilo_serie.datos_recibidos.connect(self._al_recibir_datos)
        self.hilo_serie.estado_cambiado.connect(self.lbl_estado.setText)
        self.hilo_serie.error_serie.connect(lambda m: QMessageBox.critical(self, "Error RS-232", m))
        self.hilo_serie.finished.connect(self._al_cerrar_hilo)

        self.btn_conectar.setEnabled(False)
        self.btn_detener.setEnabled(True)
        self.cmb_puerto.setEnabled(False)
        self.cmb_perfil_ruide.setEnabled(False)
        self.lbl_estado.setText(f"ESCUCHANDO en {puerto} ({etq})... Envíe los datos desde la RUIDE.")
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
        self.lbl_estado.setText(f"Recibiendo datos RS-232... ({self.bytes_totales} caracteres)")

    def _al_cerrar_hilo(self):
        self.btn_conectar.setEnabled(True)
        self.btn_detener.setEnabled(False)
        self.cmb_puerto.setEnabled(True)
        self.cmb_perfil_ruide.setEnabled(True)

    def abrir_archivo_crudo(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Importar archivo de estación total", "",
            "Datos topográficos (*.txt *.dat *.sdr *.raw *.csv);;Todos (*.*)"
        )
        if not ruta:
            return
        try:
            with open(ruta, "r", encoding="latin-1", errors="replace") as f:
                self.txt_crudo.setPlainText(f.read())
            self.txt_proyecto.setText(os.path.splitext(os.path.basename(ruta))[0])
            self.procesar_texto_crudo()
            self.lbl_estado.setText(f"Archivo importado: {ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error al importar", f"No se pudo leer el archivo:\n{e}")

    def procesar_texto_crudo(self):
        self.puntos_todos = parsear_datos_ruide(self.txt_crudo.toPlainText())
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
        modo = self.cmb_orden.currentIndex()
        if modo == 0:
            lista.sort(key=lambda p: clave_orden_natural(p['punto']))
        elif modo == 1:
            lista.sort(key=lambda p: (clave_orden_natural(p['codigo']), clave_orden_natural(p['punto'])))
        return lista

    def actualizar_tabla(self):
        lista = self._obtener_puntos_filtrados_ordenados()
        self.tabla_puntos.setRowCount(len(lista))
        for r_idx, p in enumerate(lista):
            vals = [p['punto'], p['codigo'], f"{p['este']:.4f}", f"{p['norte']:.4f}", f"{p['cota']:.4f}", p['formato']]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c_idx in (2, 3, 4):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabla_puntos.setItem(r_idx, c_idx, item)
        if lista:
            e_min, e_max = min(p['este'] for p in lista), max(p['este'] for p in lista)
            n_min, n_max = min(p['norte'] for p in lista), max(p['norte'] for p in lista)
            z_min, z_max = min(p['cota'] for p in lista), max(p['cota'] for p in lista)
            self.lbl_resumen.setText(
                f"Puntos: {len(lista)} | E: [{e_min:.2f}, {e_max:.2f}] m | "
                f"N: [{n_min:.2f}, {n_max:.2f}] m | Z: [{z_min:.2f}, {z_max:.2f}] m"
            )
        else:
            self.lbl_resumen.setText("Puntos procesados: 0")
        self._actualizar_puntos_control_utm()

    def eliminar_duplicados(self):
        if not self.puntos_todos:
            return
        vistos = {p['punto'].strip().upper(): p for p in self.puntos_todos}
        elim = len(self.puntos_todos) - len(vistos)
        self.puntos_todos = list(vistos.values())
        self.actualizar_tabla()
        QMessageBox.information(self, "Duplicados", f"Se eliminaron {elim} registro(s) duplicado(s).")

    def promediar_lecturas_repetidas(self):
        """
        Agrupa y promedia lecturas repetidas tomadas sobre el mismo hito (radio <= 0.25 m,
        ej. 3 disparos consecutivos LB1/LB2/LB3 sobre un mismo prisma), reportando la
        dispersión horizontal y vertical en mm para control de calidad.
        """
        lista = self._obtener_puntos_filtrados_ordenados()
        if len(lista) < 2:
            QMessageBox.information(self, "Sin lecturas suficientes", "Se requieren al menos 2 puntos en la tabla.")
            return

        grupos = []
        for p in lista:
            agrupado = False
            for g in grupos:
                e_m = sum(x['este'] for x in g) / len(g)
                n_m = sum(x['norte'] for x in g) / len(g)
                z_m = sum(x['cota'] for x in g) / len(g)
                if math.hypot(p['este'] - e_m, p['norte'] - n_m) <= 0.25 and abs(p['cota'] - z_m) <= 0.25:
                    g.append(p)
                    agrupado = True
                    break
            if not agrupado:
                grupos.append([p])

        if len(grupos) == len(lista):
            QMessageBox.information(
                self, "Sin lecturas repetidas",
                "No se detectaron disparos repetidos dentro de 0.25 m entre sí."
            )
            return

        resumen_lineas = []
        promediados = []
        for g in grupos:
            n = len(g)
            e_m = sum(x['este'] for x in g) / n
            n_m = sum(x['norte'] for x in g) / n
            z_m = sum(x['cota'] for x in g) / n
            sh_mm = math.sqrt(sum((x['este'] - e_m) ** 2 + (x['norte'] - n_m) ** 2 for x in g) / n) * 1000.0 if n > 1 else 0.0
            sz_mm = math.sqrt(sum((x['cota'] - z_m) ** 2 for x in g) / n) * 1000.0 if n > 1 else 0.0
            noms = ", ".join(x['punto'] for x in g)
            resumen_lineas.append(
                f"• {g[0]['punto']}  (n={n}: {noms}) → E={e_m:.4f}, N={n_m:.4f}, Z={z_m:.4f} | σH={sh_mm:.1f} mm, σZ={sz_mm:.1f} mm"
            )
            promediados.append({
                'punto': g[0]['punto'],
                'codigo': g[0]['codigo'],
                'este': e_m, 'norte': n_m, 'cota': z_m,
                'formato': f"Prom(n={n})" if n > 1 else g[0].get('formato', 'PENZ/CSV')
            })

        resp = QMessageBox.question(
            self,
            "Confirmar Promedio de Lecturas Repetidas",
            f"Se agruparon {len(lista)} lecturas en {len(promediados)} punto(s) promediados:\n\n"
            + "\n".join(resumen_lineas[:18])
            + ("\n..." if len(resumen_lineas) > 18 else "")
            + "\n\n¿Desea reemplazar la tabla actual con estos valores promediados?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if resp != QMessageBox.Yes:
            return
        self.puntos_todos = promediados
        self.actualizar_tabla()
        self.lbl_estado.setText(f"Lecturas promediadas: {len(lista)} → {len(promediados)} puntos.")

    def limpiar_todo(self):
        self.txt_crudo.clear()
        self.puntos_todos = []
        self.bytes_totales = 0
        self.actualizar_tabla()

    def registrar_en_historico_presa(self):
        """Incorpora la campaña actual al archivo `historico_topografico.csv` de la presa activa."""
        lista = self._obtener_puntos_filtrados_ordenados()
        if not lista:
            QMessageBox.warning(self, "Sin puntos", "Procese primero los datos de la campaña antes de registrarlos.")
            return

        ruta_hist = self._ruta_historico_presa()
        carpeta_presa = os.path.dirname(ruta_hist)
        os.makedirs(carpeta_presa, exist_ok=True)

        presa = self.cmb_presa.currentText().strip() or "Presa"
        fecha_str = self.selector_fecha_campana.date().toString('yyyy-MM-dd')
        campana = re.sub(r'[^A-Za-z0-9_\-]', '_', self.txt_proyecto.text().strip() or f"{presa}_{fecha_str}")

        # Leer filas previas y reemplazar si ya existía exactamente la misma campaña
        filas_previas = []
        if os.path.isfile(ruta_hist):
            try:
                with open(ruta_hist, "r", encoding="utf-8", errors="ignore") as f:
                    lector = csv.reader(f, delimiter=";")
                    for idx, fila in enumerate(lector):
                        if idx == 0 or len(fila) < 8:
                            continue
                        if fila[2].strip() != campana:
                            filas_previas.append(fila)
            except Exception as e:
                print(f"[WARN] Error leyendo histórico previo: {e}")

        for p in lista:
            filas_previas.append([
                presa, fecha_str, campana, p['punto'], p['codigo'],
                f"{p['este']:.4f}", f"{p['norte']:.4f}", f"{p['cota']:.4f}"
            ])

        filas_previas.sort(key=lambda r: (r[1], r[2], clave_orden_natural(r[3])))
        try:
            with open(ruta_hist, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Presa", "Fecha", "Campana", "Punto", "Codigo", "Este", "Norte", "Cota"])
                w.writerows(filas_previas)

            # Guardar también respaldo crudo de la campaña
            dir_crudos = os.path.join(carpeta_presa, "campanas_crudas")
            os.makedirs(dir_crudos, exist_ok=True)
            with open(os.path.join(dir_crudos, f"{campana}_crudo.txt"), "w", encoding="utf-8") as fc:
                fc.write(self.txt_crudo.toPlainText())

            self.cargar_historico_presa()
            self.lbl_estado.setText(f"Campaña '{campana}' registrada en {ruta_hist}")
            QMessageBox.information(
                self, "Campaña Registrada",
                f"Se registraron {len(lista)} puntos de la campaña '{campana}' en:\n{ruta_hist}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al registrar", f"No se pudo guardar el histórico:\n{e}")

    def enviar_coordenadas_a_estacion(self):
        """
        Envía los puntos de la tabla actual hacia la RUIDE RTS-820A en su formato nativo
        de carga (`5.Comu -> 2.Carg XYZ`, `Frmt: PT/E /N /Z /CD`, control `Xon/Xoff`).
        """
        lista = self._obtener_puntos_filtrados_ordenados()
        if not lista:
            QMessageBox.warning(self, "Sin puntos", "Cargue o procese primero los puntos que desea subir a la RUIDE.")
            return
        puerto = self.cmb_puerto.currentData()
        if not puerto:
            QMessageBox.warning(self, "Sin puerto COM", "Seleccione primero el puerto COM de la RUIDE RTS-820A.")
            return
        if self.hilo_serie is not None and self.hilo_serie.isRunning():
            QMessageBox.warning(self, "Puerto ocupado", "Detenga primero la recepción antes de subir coordenadas.")
            return

        resp = QMessageBox.question(
            self,
            "Subir Coordenadas a RUIDE RTS-820A (2.Carg XYZ)",
            f"Se enviarán {len(lista)} punto(s) por {puerto} en formato PT,E,N,Z,CD.\n\n"
            "Antes de pulsar 'Sí', verifica en tu RUIDE RTS-820A:\n"
            "  1) 3.Config → 5.Comu en: Config | 9600 | L:7 | Par | 1\n"
            "  2) Entra en MENU → 5.Comu → 2.Carg XYZ (Frmt: PT/E /N /Z /CD) y pulsa REC/ENT.\n\n"
            "¿La estación ya está esperando recibir?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if resp != QMessageBox.Yes:
            return

        baudios, bytesize, paridad, stopbits, etq = self._obtener_parametros_perfil()

        ser = None
        try:
            ser = serial.Serial(
                port=puerto, baudrate=baudios, bytesize=bytesize,
                parity=paridad, stopbits=stopbits, xonxoff=True, timeout=2.0
            )
            for p in lista:
                cod = '' if p['codigo'] == 'SIN_COD' else p['codigo']
                linea = f"{p['punto']},{p['este']:.4f},{p['norte']:.4f},{p['cota']:.4f},{cod}\r\n"
                ser.write(linea.encode('ascii', errors='replace'))
                ser.flush()
                time.sleep(0.03)
            self.lbl_estado.setText(f"Enviados {len(lista)} puntos (2.Carg XYZ) a la RUIDE por {puerto}.")
            QMessageBox.information(
                self, "Carga Completada (2.Carg XYZ)",
                f"Se enviaron {len(lista)} punto(s) a la RUIDE RTS-820A ({puerto}, {etq})."
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al subir datos", f"No se pudieron enviar los puntos a {puerto}:\n{e}")
        finally:
            if ser is not None and ser.is_open:
                try:
                    ser.close()
                except Exception:
                    pass

    def enviar_lista_a_estacion(self, tipo_lista):
        """
        Prepara, permite revisar/guardar y envía desde la PC hacia la RUIDE RTS-820A:
        - `ListPT` (`5.Comu -> 3.ListPT`, formato Nikon/RUIDE `POINT.LST`): lista ordenada
          de nombres de hitos de la presa para seleccionarlos en campo sin errores de tipeo.
        - `ListCod` (`5.Comu -> 4.ListCod`, formato Nikon/RUIDE `CODE.LST`): catálogo
          jerárquico de códigos estándar de auscultación de presas.
        """
        presa_nombre = re.sub(r'[^A-Za-z0-9_]', '_', self.cmb_presa.currentText().strip().upper() or 'PRESA')
        lista_actual = self._obtener_puntos_filtrados_ordenados()

        if tipo_lista == 'ListPT':
            # Recolectar nombres únicos de la tabla actual o del histórico de la presa
            nombres = []
            vistos = set()
            for p in lista_actual:
                pt = str(p.get('punto', '')).strip()
                if pt and pt not in vistos:
                    vistos.add(pt)
                    nombres.append(pt)
            if not nombres:
                for reg in self.registros_historico:
                    pt = str(reg.get('punto', '')).strip()
                    if pt and pt not in vistos:
                        vistos.add(pt)
                        nombres.append(pt)
                nombres.sort(key=clave_orden_natural)
            if not nombres:
                pref = 'LB' if 'LABRADO' in presa_nombre else ('CH' if 'CHANLUD' in presa_nombre else 'PT')
                nombres = [pref] + [f"{pref}{i}" for i in range(1, 24)]

            lineas_lst = ["DEFAULT", "{", f"  {presa_nombre}", "  {"]
            for pt in nombres:
                lineas_lst.append(f"    {pt}, {pt}")
            lineas_lst.extend(["  }", "}"])
            contenido_inicial = "\n".join(lineas_lst) + "\n"
            titulo_dlg = "3. ListPT — Subir Lista de Puntos (POINT.LST) a RUIDE RTS-820A"
            nombre_archivo_def = f"POINT_{presa_nombre}.LST"
            guia_html = (
                "<b>¿Para qué sirve 3.ListPT?</b> Carga en la estación los nombres exactos de tus hitos "
                "(ej. <code>LB</code>, <code>LB1</code>…<code>LB23</code>) para elegirlos de una lista en campo "
                "y evitar errores de tipeo que rompen el historial de deformaciones.<br><br>"
                "<b>Antes de pulsar 'Enviar ahora a RUIDE', en la estación:</b><br>"
                "1) Verifica <b>MENU → 3.Config → 5.Comu</b> en <code>Config | 9600 | L:7 | Par | 1</code>.<br>"
                "2) Entra en <b>MENU → 5.Comu → 3.ListPT</b> y pulsa <b>REC/ENT</b> para dejarla esperando."
            )
        else:
            # 4.ListCod — Diccionario estándar de códigos para auscultación de presas
            codigos_extra = sorted({
                str(p.get('codigo', '')).strip().upper()
                for p in (lista_actual or self.registros_historico)
                if str(p.get('codigo', '')).strip() and str(p.get('codigo', '')).strip().upper() != 'SIN_COD'
            })
            codigos_base = [
                ("BASE_ESTACION", "BASE"),
                ("REFERENCIA", "REF"),
                ("HITO_CONTROL", "HITO"),
                ("CORONACION", "CORO"),
                ("TALUD_ARRIBA", "TALA"),
                ("TALUD_ABAJO", "TALB"),
                ("ESTRIBO", "ESTR"),
            ]
            codigos_hidr = [
                ("VERTEDERO", "VERT"),
                ("PIEZOMETRO", "PIEZ"),
                ("FILTRACION", "FILT"),
                ("DREN", "DREN"),
                ("GRIETA", "GRIE"),
                ("NIVEL_AGUA", "NIVA"),
            ]
            ya_incluidos = {c for _, c in codigos_base + codigos_hidr}
            personalizados = [c for c in codigos_extra if c not in ya_incluidos]

            lineas_lst = ["DEFAULT", "{", "  CONTROL_PRESA", "  {"]
            for desc, cod in codigos_base:
                lineas_lst.append(f"    {desc}, {cod}")
            lineas_lst.extend(["  }", "  OBRAS_HIDRAULICAS", "  {"])
            for desc, cod in codigos_hidr:
                lineas_lst.append(f"    {desc}, {cod}")
            lineas_lst.append("  }")
            if personalizados:
                lineas_lst.extend(["  PERSONALIZADOS", "  {"])
                for cod in personalizados:
                    lineas_lst.append(f"    {cod}, {cod}")
                lineas_lst.append("  }")
            lineas_lst.append("}")
            contenido_inicial = "\n".join(lineas_lst) + "\n"
            titulo_dlg = "4. ListCod — Subir Lista de Códigos de Presa (CODE.LST) a RUIDE RTS-820A"
            nombre_archivo_def = f"CODE_{presa_nombre}.LST"
            guia_html = (
                "<b>¿Para qué sirve 4.ListCod?</b> Carga un catálogo estándar de códigos topográficos de presas "
                "(Base, Hitos, Coronación, Vertedero, Piezómetros, Filtraciones) para que todas las campañas "
                "usen la misma nomenclatura y se filtren automáticamente.<br><br>"
                "<b>Antes de pulsar 'Enviar ahora a RUIDE', en la estación:</b><br>"
                "1) Verifica <b>MENU → 3.Config → 5.Comu</b> en <code>Config | 9600 | L:7 | Par | 1</code>.<br>"
                "2) Entra en <b>MENU → 5.Comu → 4.ListCod</b> y pulsa <b>REC/ENT</b> para dejarla esperando."
            )

        dlg = QDialog(self)
        dlg.setWindowTitle(titulo_dlg)
        dlg.resize(620, 480)
        lay = QVBoxLayout(dlg)

        lbl_guia = QLabel(guia_html)
        lbl_guia.setWordWrap(True)
        lbl_guia.setStyleSheet(
            "background-color: #fffbeb; border: 1px solid #f59e0b; border-left: 5px solid #d97706; "
            "border-radius: 4px; padding: 8px; color: #1e293b;"
        )
        lay.addWidget(lbl_guia)

        editor = QPlainTextEdit()
        editor.setPlainText(contenido_inicial)
        editor.setStyleSheet("font-family: Consolas, monospace; font-size: 10pt;")
        lay.addWidget(editor)

        fila_btn = QHBoxLayout()
        btn_guardar_lst = QPushButton(f"Guardar archivo ({nombre_archivo_def})")
        btn_enviar_lst = QPushButton("Enviar ahora a RUIDE")
        btn_enviar_lst.setStyleSheet("font-weight: bold; background-color: #b45309; color: white; padding: 6px 14px;")
        btn_cerrar_lst = QPushButton("Cerrar")
        fila_btn.addWidget(btn_guardar_lst)
        fila_btn.addStretch()
        fila_btn.addWidget(btn_enviar_lst)
        fila_btn.addWidget(btn_cerrar_lst)
        lay.addLayout(fila_btn)

        def _guardar_lst():
            ruta_def = os.path.join(self.txt_dir_base.text().strip() or os.getcwd(), nombre_archivo_def)
            ruta, _ = QFileDialog.getSaveFileName(
                dlg, f"Guardar {nombre_archivo_def}", ruta_def, "Listas RUIDE/Nikon (*.LST *.lst);;Texto (*.txt)"
            )
            if not ruta:
                return
            try:
                with open(ruta, 'w', encoding='ascii', errors='replace', newline='\r\n') as f:
                    f.write(editor.toPlainText())
                QMessageBox.information(dlg, "Archivo guardado", f"Lista guardada en:\n{ruta}")
            except Exception as e:
                QMessageBox.critical(dlg, "Error al guardar", f"No se pudo guardar el archivo:\n{e}")

        def _enviar_lst():
            puerto = self.cmb_puerto.currentData()
            if not puerto:
                QMessageBox.warning(dlg, "Sin puerto COM", "Seleccione primero el puerto COM en la Pestaña 1.")
                return
            if self.hilo_serie is not None and self.hilo_serie.isRunning():
                QMessageBox.warning(dlg, "Puerto ocupado", "Detenga primero la recepción antes de subir la lista.")
                return
            lineas = [ln for ln in editor.toPlainText().splitlines() if ln.strip()]
            if not lineas:
                QMessageBox.warning(dlg, "Lista vacía", "El contenido de la lista está vacío.")
                return

            baudios, bytesize, paridad, stopbits, etq = self._obtener_parametros_perfil()
            ser = None
            try:
                ser = serial.Serial(
                    port=puerto, baudrate=baudios, bytesize=bytesize,
                    parity=paridad, stopbits=stopbits, xonxoff=True, timeout=2.0
                )
                for ln in lineas:
                    ser.write((ln + "\r\n").encode('ascii', errors='replace'))
                    ser.flush()
                    time.sleep(0.03)
                self.lbl_estado.setText(f"Lista {tipo_lista} enviada ({len(lineas)} líneas) por {puerto}.")
                QMessageBox.information(
                    dlg, f"Carga Completada ({tipo_lista})",
                    f"Se enviaron {len(lineas)} línea(s) de {tipo_lista} a la RUIDE RTS-820A ({puerto}, {etq})."
                )
                dlg.accept()
            except Exception as e:
                QMessageBox.critical(dlg, "Error al enviar", f"No se pudo enviar {tipo_lista} a {puerto}:\n{e}")
            finally:
                if ser is not None and ser.is_open:
                    try:
                        ser.close()
                    except Exception:
                        pass

        btn_guardar_lst.clicked.connect(_guardar_lst)
        btn_enviar_lst.clicked.connect(_enviar_lst)
        btn_cerrar_lst.clicked.connect(dlg.reject)
        dlg.exec_()

    def guardar_paquete_organizado(self):
        lista = self._obtener_puntos_filtrados_ordenados()
        if not lista:
            QMessageBox.warning(self, "Sin puntos", "No hay puntos procesados para exportar.")
            return
        carpeta_base = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta destino", self.txt_dir_base.text())
        if not carpeta_base:
            return
        nombre_proy = re.sub(r'[^A-Za-z0-9_\-]', '_', self.txt_proyecto.text().strip() or f"RUIDE_{datetime.now().strftime('%Y%m%d')}")
        carpeta_salida = os.path.join(carpeta_base, nombre_proy)
        os.makedirs(carpeta_salida, exist_ok=True)

        ruta_txt = os.path.join(carpeta_salida, f"{nombre_proy}_crudo.txt")
        ruta_csv = os.path.join(carpeta_salida, f"{nombre_proy}_organizado.csv")
        ruta_dxf = os.path.join(carpeta_salida, f"{nombre_proy}_puntos_3d.dxf")
        try:
            with open(ruta_txt, "w", encoding="utf-8") as f_txt:
                f_txt.write(self.txt_crudo.toPlainText())
            with open(ruta_csv, "w", newline="", encoding="utf-8") as f_csv:
                w = csv.writer(f_csv, delimiter=";")
                w.writerow(["Punto", "Codigo", "Este", "Norte", "Cota"])
                for p in lista:
                    w.writerow([p['punto'], p['codigo'], f"{p['este']:.4f}", f"{p['norte']:.4f}", f"{p['cota']:.4f}"])
            escribir_dxf_puntos_3d(ruta_dxf, lista)
            QMessageBox.information(
                self, "Paquete Exportado",
                f"Archivos guardados en:\n{carpeta_salida}\n\n• {os.path.basename(ruta_txt)}\n"
                f"• {os.path.basename(ruta_csv)}\n• {os.path.basename(ruta_dxf)}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo exportar el paquete:\n{e}")

    # =========================================================================
    #  PESTAÑA 2: HISTÓRICO Y ANÁLISIS DE DEFORMACIONES
    # =========================================================================
    def cargar_historico_presa(self):
        """Carga `historico_topografico.csv` de la presa activa y actualiza combos de campañas e hitos."""
        self.registros_historico = []
        ruta_hist = self._ruta_historico_presa()
        if os.path.isfile(ruta_hist):
            try:
                with open(ruta_hist, "r", encoding="utf-8", errors="ignore") as f:
                    lector = csv.reader(f, delimiter=";")
                    for idx, fila in enumerate(lector):
                        if idx == 0 or len(fila) < 8:
                            continue
                        try:
                            self.registros_historico.append({
                                'presa': fila[0].strip(),
                                'fecha': fila[1].strip(),
                                'campana': fila[2].strip(),
                                'punto': fila[3].strip(),
                                'codigo': fila[4].strip(),
                                'este': float(fila[5].replace(',', '.')),
                                'norte': float(fila[6].replace(',', '.')),
                                'cota': float(fila[7].replace(',', '.')),
                            })
                        except ValueError:
                            continue
            except Exception as e:
                print(f"[WARN] No se pudo cargar histórico: {e}")

        # Ordenar campañas cronológicamente
        campanas = sorted({(r['fecha'], r['campana']) for r in self.registros_historico})
        etiquetas = [f"{f} | {c}" for f, c in campanas]

        self.cmb_campana_base.blockSignals(True)
        self.cmb_campana_actual.blockSignals(True)
        self.cmb_campana_base.clear()
        self.cmb_campana_actual.clear()
        for (f, c), etq in zip(campanas, etiquetas):
            self.cmb_campana_base.addItem(etq, c)
            self.cmb_campana_actual.addItem(etq, c)
        if len(campanas) >= 2:
            self.cmb_campana_base.setCurrentIndex(0)
            self.cmb_campana_actual.setCurrentIndex(len(campanas) - 1)
        self.cmb_campana_base.blockSignals(False)
        self.cmb_campana_actual.blockSignals(False)

        hitos = sorted({r['punto'] for r in self.registros_historico}, key=clave_orden_natural)
        self.cmb_hito_serie.blockSignals(True)
        self.cmb_hito_serie.clear()
        self.cmb_hito_serie.addItems(hitos)
        self.cmb_hito_serie.blockSignals(False)

        # Actualizar fuentes disponibles en Pestaña 4 (UTM Ecuador) y limpiar tabla UTM previa
        self.resultados_utm = []
        self.tabla_utm.setRowCount(0)
        self.spn_p1_e.setValue(0.0)
        self.spn_p1_n.setValue(0.0)
        self.spn_p1_z.setValue(0.0)
        self.spn_p2_e.setValue(0.0)
        self.spn_p2_n.setValue(0.0)
        self.spn_rotacion_deg.setValue(0.0)
        self.spn_factor_escala.setValue(1.0)
        self.chk_usar_p2.setChecked(False)
        self.lbl_resumen_utm.setText(
            f"Presa activa: {self.cmb_presa.currentText()} ({len(campanas)} campañas). "
            "Pulse 'Convertir a UTM (Ecuador)' (o 'Cargar PA/PB oficiales' si la campaña es local)."
        )
        self.cmb_fuente_utm.blockSignals(True)
        self.cmb_fuente_utm.clear()
        self.cmb_fuente_utm.addItem("Tabla actual (Pestaña 1)", "__ACTUAL__")
        for (f, c), etq in zip(campanas, etiquetas):
            self.cmb_fuente_utm.addItem(f"Campaña: {etq}", c)
        if campanas and not self.puntos_todos:
            self.cmb_fuente_utm.setCurrentIndex(self.cmb_fuente_utm.count() - 1)
        self.cmb_fuente_utm.blockSignals(False)
        self._cargar_georreferenciacion_presa()
        self._actualizar_puntos_control_utm()

        # Actualizar fuentes disponibles en Pestaña 5 (Preparar Subida) y recargar última campaña de la presa activa
        self.cmb_fuente_subida.blockSignals(True)
        self.cmb_fuente_subida.clear()
        for (f, c), etq in zip(campanas, etiquetas):
            self.cmb_fuente_subida.addItem(f"Campaña guardada: {etq}", c)
        self.cmb_fuente_subida.addItem("Tabla actual (Pestaña 1)", "__ACTUAL__")
        self.cmb_fuente_subida.addItem("Coordenadas UTM (Pestaña 4)", "__UTM__")
        if campanas:
            self.cmb_fuente_subida.setCurrentIndex(len(campanas) - 1)
        self.cmb_fuente_subida.blockSignals(False)
        if campanas:
            self.cargar_base_preparar_subida()
        else:
            self._poblar_tabla_preparar_subida([])

        self.lbl_estado.setText(
            f"Presa activa: {self.cmb_presa.currentText()} — {len(campanas)} campaña(s) histórica(s) cargadas."
        )

        if len(campanas) >= 2:
            self.calcular_deformaciones()
        else:
            self.deformaciones_actuales = []
            self.tabla_deformaciones.setRowCount(0)
            self.lbl_resumen_def.setText(
                f"Campañas registradas para {self.cmb_presa.currentText()}: {len(campanas)}. "
                "Registre al menos 2 campañas para analizar deformaciones."
            )
            self.actualizar_grafico_auscultacion()

    def calcular_deformaciones(self):
        """Calcula ΔE, ΔN, ΔH, azimut, asentamiento ΔZ y Δ3D (mm) entre Época Base y Época Actual."""
        camp_base = self.cmb_campana_base.currentData()
        camp_act = self.cmb_campana_actual.currentData()
        if not camp_base or not camp_act:
            return

        mapa_base = {r['punto'].upper(): r for r in self.registros_historico if r['campana'] == camp_base}
        mapa_act = {r['punto'].upper(): r for r in self.registros_historico if r['campana'] == camp_act}
        comunes = sorted(set(mapa_base.keys()) & set(mapa_act.keys()), key=clave_orden_natural)

        alerta_dh = float(self.spin_alerta_dh.value())
        alerta_dz = float(self.spin_alerta_dz.value())
        self.deformaciones_actuales = []

        for k_pt in comunes:
            b = mapa_base[k_pt]
            a = mapa_act[k_pt]
            de_mm = (a['este'] - b['este']) * 1000.0
            dn_mm = (a['norte'] - b['norte']) * 1000.0
            dz_mm = (a['cota'] - b['cota']) * 1000.0
            dh_mm = math.hypot(de_mm, dn_mm)
            d3d_mm = math.sqrt(de_mm ** 2 + dn_mm ** 2 + dz_mm ** 2)
            azimut = (math.degrees(math.atan2(de_mm, dn_mm)) + 360.0) % 360.0

            if dh_mm >= alerta_dh or abs(dz_mm) >= alerta_dz:
                estado = "ALERTA"
            elif dh_mm >= 0.7 * alerta_dh or abs(dz_mm) >= 0.7 * alerta_dz:
                estado = "PRECAUCION"
            else:
                estado = "OK"

            self.deformaciones_actuales.append({
                'punto': b['punto'],
                'codigo': b['codigo'],
                'e0': b['este'], 'n0': b['norte'], 'z0': b['cota'],
                'de_mm': de_mm, 'dn_mm': dn_mm, 'dh_mm': dh_mm,
                'dz_mm': dz_mm, 'd3d_mm': d3d_mm, 'azimut': azimut,
                'estado': estado
            })

        self.tabla_deformaciones.setRowCount(len(self.deformaciones_actuales))
        for r_idx, d in enumerate(self.deformaciones_actuales):
            vals = [
                d['punto'], d['codigo'],
                f"{d['e0']:.3f}", f"{d['n0']:.3f}", f"{d['z0']:.3f}",
                f"{d['de_mm']:+.1f}", f"{d['dn_mm']:+.1f}", f"{d['dh_mm']:.1f}",
                f"{d['dz_mm']:+.1f}", d['estado']
            ]
            color_fondo = (
                QColor(254, 226, 226) if d['estado'] == 'ALERTA'
                else (QColor(254, 243, 199) if d['estado'] == 'PRECAUCION' else QColor(220, 252, 231))
            )
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c_idx >= 2 and c_idx <= 8:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c_idx == 9:
                    item.setTextAlignment(Qt.AlignCenter)
                    item.setBackground(QBrush(color_fondo))
                self.tabla_deformaciones.setItem(r_idx, c_idx, item)

        if self.deformaciones_actuales:
            max_dh = max(d['dh_mm'] for d in self.deformaciones_actuales)
            min_dz = min(d['dz_mm'] for d in self.deformaciones_actuales)
            n_alertas = sum(1 for d in self.deformaciones_actuales if d['estado'] == 'ALERTA')
            self.lbl_resumen_def.setText(
                f"Hitos comunes: {len(self.deformaciones_actuales)} | Máx ΔH: {max_dh:.1f} mm | "
                f"Máx Asentamiento (ΔZ): {min_dz:+.1f} mm | Alertas: {n_alertas}"
            )
        else:
            self.lbl_resumen_def.setText("No existen hitos comunes entre las dos campañas seleccionadas.")

        self.actualizar_grafico_auscultacion()

    def exportar_analisis_deformaciones(self):
        if not self.deformaciones_actuales:
            QMessageBox.warning(self, "Sin análisis", "Calcule primero las deformaciones entre dos campañas.")
            return
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta destino para el análisis", self.txt_dir_base.text())
        if not carpeta:
            return
        camp_b = self.cmb_campana_base.currentData() or "Base"
        camp_a = self.cmb_campana_actual.currentData() or "Actual"
        base_nom = re.sub(r'[^A-Za-z0-9_\-]', '_', f"deformaciones_{camp_b}_vs_{camp_a}")
        ruta_csv = os.path.join(carpeta, f"{base_nom}.csv")
        ruta_dxf = os.path.join(carpeta, f"{base_nom}_vectores.dxf")

        try:
            with open(ruta_csv, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Punto", "Codigo", "E0_m", "N0_m", "Z0_m", "dE_mm", "dN_mm", "dH_mm", "Azimut_deg", "dZ_mm", "d3D_mm", "Estado"])
                for d in self.deformaciones_actuales:
                    w.writerow([
                        d['punto'], d['codigo'], f"{d['e0']:.4f}", f"{d['n0']:.4f}", f"{d['z0']:.4f}",
                        f"{d['de_mm']:.2f}", f"{d['dn_mm']:.2f}", f"{d['dh_mm']:.2f}",
                        f"{d['azimut']:.1f}", f"{d['dz_mm']:.2f}", f"{d['d3d_mm']:.2f}", d['estado']
                    ])
            escribir_dxf_vectores_deformacion(ruta_dxf, self.deformaciones_actuales, self.spin_escala_vectores.value())
            QMessageBox.information(
                self, "Análisis Exportado",
                f"Archivos generados:\n• {ruta_csv}\n• {ruta_dxf}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo exportar el análisis:\n{e}")

    # =========================================================================
    #  PESTAÑA 3: GRÁFICOS DE AUSCULTACIÓN
    # =========================================================================
    def actualizar_grafico_auscultacion(self):
        self.figura_topo.clear()
        modo = self.cmb_tipo_grafico.currentIndex()
        presa = self.cmb_presa.currentText().strip() or "Presa"

        if modo == 0:
            # Planta + Vectores de desplazamiento
            ax = self.figura_topo.add_subplot(111)
            if not self.deformaciones_actuales:
                ax.text(0.5, 0.5, "Calcule deformaciones (Pestaña 2) para visualizar vectores en planta.",
                        ha='center', va='center', transform=ax.transAxes, color='#64748b')
                ax.axis('off')
            else:
                escala = float(self.spin_escala_vectores.value())
                xs = [d['e0'] for d in self.deformaciones_actuales]
                ys = [d['n0'] for d in self.deformaciones_actuales]
                us = [(d['de_mm'] / 1000.0) * escala for d in self.deformaciones_actuales]
                vs = [(d['dn_mm'] / 1000.0) * escala for d in self.deformaciones_actuales]
                cols = ['#dc2626' if d['estado'] == 'ALERTA' else ('#d97706' if d['estado'] == 'PRECAUCION' else '#1d4ed8')
                        for d in self.deformaciones_actuales]

                ax.scatter(xs, ys, c='#0f172a', s=32, zorder=4, label='Hitos (Época Base)')
                ax.quiver(xs, ys, us, vs, angles='xy', scale_units='xy', scale=1, color=cols, width=0.004, zorder=5)
                for d in self.deformaciones_actuales:
                    ax.annotate(f"{d['punto']} ({d['dh_mm']:.1f} mm)", (d['e0'], d['n0']),
                                textcoords="offset points", xytext=(5, 5), fontsize=8)
                ax.set_title(f"{presa} — Vectores de Desplazamiento Horizontal (Exageración ×{escala:.0f})", fontweight='bold')
                ax.set_xlabel("Este (m)")
                ax.set_ylabel("Norte (m)")
                ax.set_aspect('equal', adjustable='datalim')
                ax.grid(True, linestyle='--', alpha=0.4)
                ax.legend(loc='best', fontsize=8.5)

        elif modo == 1:
            # Barras comparativas ΔH y ΔZ
            if not self.deformaciones_actuales:
                ax = self.figura_topo.add_subplot(111)
                ax.text(0.5, 0.5, "Calcule deformaciones (Pestaña 2) para visualizar ΔH y asentamientos ΔZ.",
                        ha='center', va='center', transform=ax.transAxes, color='#64748b')
                ax.axis('off')
            else:
                ax1 = self.figura_topo.add_subplot(211)
                ax2 = self.figura_topo.add_subplot(212, sharex=ax1)
                noms = [d['punto'] for d in self.deformaciones_actuales]
                dhs = [d['dh_mm'] for d in self.deformaciones_actuales]
                dzs = [d['dz_mm'] for d in self.deformaciones_actuales]
                x_pos = range(len(noms))

                ax1.bar(x_pos, dhs, color='#2563eb', alpha=0.85)
                ax1.axhline(self.spin_alerta_dh.value(), color='#dc2626', linestyle='--', linewidth=1.2,
                            label=f"Alerta ΔH = {self.spin_alerta_dh.value():.1f} mm")
                ax1.set_ylabel("ΔH [mm]", fontweight='bold')
                ax1.set_title(f"{presa} — Desplazamiento Horizontal (ΔH) y Asentamiento (ΔZ)", fontweight='bold')
                ax1.grid(True, axis='y', linestyle=':', alpha=0.5)
                ax1.legend(loc='upper right', fontsize=8)

                ax2.bar(x_pos, dzs, color=['#dc2626' if z < 0 else '#16a34a' for z in dzs], alpha=0.85)
                ax2.axhline(0, color='black', linewidth=0.9)
                ax2.axhline(-self.spin_alerta_dz.value(), color='#dc2626', linestyle='--', linewidth=1.1,
                            label=f"Alerta ±{self.spin_alerta_dz.value():.1f} mm")
                ax2.axhline(self.spin_alerta_dz.value(), color='#dc2626', linestyle='--', linewidth=1.1)
                ax2.set_ylabel("ΔZ [mm]", fontweight='bold')
                ax2.set_xticks(list(x_pos))
                ax2.set_xticklabels(noms, rotation=45, ha='right', fontsize=8.5)
                ax2.grid(True, axis='y', linestyle=':', alpha=0.5)
                ax2.legend(loc='upper right', fontsize=8)

        elif modo == 2:
            # Evolución temporal de un hito seleccionado
            ax = self.figura_topo.add_subplot(111)
            hito_sel = self.cmb_hito_serie.currentText().strip()
            serie = [r for r in self.registros_historico if r['punto'] == hito_sel]
            serie.sort(key=lambda r: (r['fecha'], r['campana']))
            if len(serie) < 2:
                ax.text(0.5, 0.5, "Se requieren al menos 2 campañas del hito seleccionado para graficar su evolución.",
                        ha='center', va='center', transform=ax.transAxes, color='#64748b')
                ax.axis('off')
            else:
                b = serie[0]
                etiquetas_x = [r['fecha'] for r in serie]
                dhs = [math.hypot((r['este'] - b['este']) * 1000.0, (r['norte'] - b['norte']) * 1000.0) for r in serie]
                dzs = [(r['cota'] - b['cota']) * 1000.0 for r in serie]
                ax.plot(etiquetas_x, dhs, marker='o', color='#2563eb', linewidth=1.8, label='ΔH Horizontal [mm]')
                ax.plot(etiquetas_x, dzs, marker='s', color='#dc2626', linewidth=1.8, label='ΔZ Vertical / Asentamiento [mm]')
                ax.axhline(0, color='black', linewidth=0.8)
                ax.set_title(f"{presa} — Evolución Temporal del Hito {hito_sel} (Ref: {b['fecha']})", fontweight='bold')
                ax.set_ylabel("Desplazamiento acumulado [mm]", fontweight='bold')
                ax.set_xlabel("Fecha de campaña")
                ax.grid(True, linestyle='--', alpha=0.45)
                ax.legend(loc='best')

        else:
            # Modo 3: Formato Oficial Informe ELECAUSTRO (Dispersión E-O vs N-S + Vertical vs Fecha)
            hito_sel = self.cmb_hito_serie.currentText().strip()
            serie = [r for r in self.registros_historico if r['punto'] == hito_sel]
            serie.sort(key=lambda r: (r['fecha'], r['campana']))
            if len(serie) < 2:
                ax = self.figura_topo.add_subplot(111)
                ax.text(
                    0.5, 0.5,
                    "Se requieren al menos 2 campañas del hito seleccionado para generar el gráfico\n"
                    "en Formato Informe ELECAUSTRO (Dispersión E-O / N-S + Desplazamiento Vertical).",
                    ha='center', va='center', transform=ax.transAxes, color='#64748b'
                )
                ax.axis('off')
            else:
                gs = self.figura_topo.add_gridspec(2, 1, height_ratios=[1.55, 1.0], hspace=0.38)
                ax_h = self.figura_topo.add_subplot(gs[0])
                ax_v = self.figura_topo.add_subplot(gs[1])
                b = serie[0]
                fechas = [r['fecha'] for r in serie]
                des = [(r['este'] - b['este']) * 1000.0 for r in serie]
                dns = [(r['norte'] - b['norte']) * 1000.0 for r in serie]
                dzs = [(r['cota'] - b['cota']) * 1000.0 for r in serie]

                lim_h = max(30.0, max((abs(v) for v in des + dns), default=30.0) * 1.15)
                lim_v = max(30.0, max((abs(v) for v in dzs), default=30.0) * 1.15)
                marcadores = ['o', 's', '^', 'D', 'v', 'P', 'X', '*']
                cmap = plt.get_cmap('tab20')

                ax_h.axhline(0, color='#334155', linewidth=0.9)
                ax_h.axvline(0, color='#334155', linewidth=0.9)
                for idx, (f_txt, xe, yn) in enumerate(zip(fechas, des, dns)):
                    es_ult = (idx == len(fechas) - 1)
                    ax_h.scatter(
                        xe, yn,
                        color='#dc2626' if es_ult else cmap(idx % 20),
                        marker='*' if es_ult else marcadores[idx % len(marcadores)],
                        s=110 if es_ult else 42,
                        zorder=6 if es_ult else 4,
                        label=f"{f_txt} (últ.)" if es_ult else f_txt
                    )
                ax_h.set_xlim(-lim_h, lim_h)
                ax_h.set_ylim(-lim_h, lim_h)
                ax_h.set_aspect('equal', adjustable='box')
                ax_h.set_title(f"{presa} — Desplazamientos horizontales: Punto de control {hito_sel}", fontweight='bold')
                ax_h.set_xlabel("Desplazamiento en E-O [mm]", fontweight='bold')
                ax_h.set_ylabel("Desplazamiento en N-S [mm]", fontweight='bold')
                ax_h.grid(True, linestyle='--', alpha=0.4)
                ax_h.legend(loc='center left', bbox_to_anchor=(1.02, 0.5), fontsize=7.5, ncol=1 if len(fechas) <= 15 else 2)

                x_idx = list(range(len(fechas)))
                ax_v.axhline(0, color='#334155', linewidth=0.9)
                ax_v.plot(x_idx, dzs, marker='o', color='#2563eb', linewidth=1.2, markersize=5)
                ax_v.scatter(x_idx[-1], dzs[-1], color='#dc2626', marker='*', s=100, zorder=5)
                ax_v.set_ylim(-lim_v, lim_v)
                ax_v.set_xticks(x_idx)
                ax_v.set_xticklabels(fechas, rotation=65, ha='right', fontsize=7.5)
                ax_v.set_title(f"Desplazamiento vertical: Punto de control {hito_sel}", fontweight='bold')
                ax_v.set_ylabel("Desplazamiento vertical [mm]", fontweight='bold')
                ax_v.set_xlabel("Fecha", fontweight='bold')
                ax_v.grid(True, linestyle='--', alpha=0.4)
                self.figura_topo.subplots_adjust(left=0.09, right=0.72, top=0.93, bottom=0.20, hspace=0.45)

        if modo != 3:
            self.figura_topo.tight_layout()
        self.canvas_topo.draw_idle()

    def exportar_grafico_vectorial(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar Gráfico",
            os.path.join(self.txt_dir_base.text(), f"auscultacion_{self.cmb_presa.currentText()}.svg"),
            "Vectorial SVG (*.svg);;Documento PDF (*.pdf);;Imagen PNG 300 dpi (*.png)"
        )
        if not ruta:
            return
        try:
            plt.rcParams['svg.fonttype'] = 'none'
            plt.rcParams['pdf.fonttype'] = 42
            ext = os.path.splitext(ruta)[1].lower().lstrip('.')
            fmt = ext if ext in ('svg', 'pdf', 'png') else 'svg'
            kw = {'dpi': 300} if fmt == 'png' else {}
            self.figura_topo.savefig(ruta, format=fmt, bbox_inches='tight', pad_inches=0.12, facecolor='white', **kw)
            QMessageBox.information(self, "Exportado", f"Gráfico guardado en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo exportar el gráfico:\n{e}")

    # =========================================================================
    #  PESTAÑA 4: CONVERSIÓN LOCAL → UTM WGS84 (ECUADOR)
    # =========================================================================
    def _epsg_zona_utm(self):
        m = re.search(r'EPSG:(\d+)', self.cmb_zona_utm.currentText())
        return int(m.group(1)) if m else 32717

    def _ruta_georreferenciacion_presa(self):
        presa = re.sub(r'[^A-Za-z0-9_\-]', '_', self.cmb_presa.currentText().strip() or 'Presa')
        return os.path.join(self.txt_dir_base.text().strip(), presa, "georreferenciacion.json")

    def _obtener_puntos_fuente_utm(self):
        clave = self.cmb_fuente_utm.currentData()
        if clave == "__ACTUAL__" or not clave:
            return self._obtener_puntos_filtrados_ordenados()
        pts = [
            {
                'punto': r['punto'], 'codigo': r['codigo'],
                'este': r['este'], 'norte': r['norte'], 'cota': r['cota']
            }
            for r in self.registros_historico if r['campana'] == clave
        ]
        pts.sort(key=lambda p: clave_orden_natural(p['punto']))
        return pts

    def _actualizar_puntos_control_utm(self):
        pts = self._obtener_puntos_fuente_utm()
        nombres = [p['punto'] for p in pts]
        p1_prev = self.cmb_p1_local.currentText().strip()
        p2_prev = self.cmb_p2_local.currentText().strip()
        for cmb, prev, idx_def in ((self.cmb_p1_local, p1_prev, 0), (self.cmb_p2_local, p2_prev, min(1, max(0, len(nombres) - 1)))):
            cmb.blockSignals(True)
            cmb.clear()
            cmb.addItems(nombres)
            if prev and prev in nombres:
                cmb.setCurrentText(prev)
            elif prev:
                cmb.setEditText(prev)
            elif nombres:
                cmb.setCurrentIndex(idx_def)
            cmb.blockSignals(False)

    def _alternar_modo_p2_utm(self, activo):
        self.cmb_p2_local.setEnabled(activo)
        self.spn_p2_e.setEnabled(activo)
        self.spn_p2_n.setEnabled(activo)
        self.spn_rotacion_deg.setEnabled(not activo)
        self.spn_factor_escala.setEnabled(not activo)
        self.btn_calc_escala.setEnabled(not activo)

    def _cargar_georreferenciacion_presa(self):
        ruta = self._ruta_georreferenciacion_presa()
        if not os.path.isfile(ruta):
            return
        try:
            with open(ruta, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
            epsg = str(cfg.get('epsg', 32717))
            for i in range(self.cmb_zona_utm.count()):
                if f"EPSG:{epsg}" in self.cmb_zona_utm.itemText(i):
                    self.cmb_zona_utm.setCurrentIndex(i)
                    break
            self.chk_usar_p2.setChecked(bool(cfg.get('usar_p2', False)))
            self.cmb_p1_local.setEditText(str(cfg.get('p1_local', '')))
            self.spn_p1_e.setValue(float(cfg.get('p1_este_utm', 0.0)))
            self.spn_p1_n.setValue(float(cfg.get('p1_norte_utm', 0.0)))
            self.spn_p1_z.setValue(float(cfg.get('p1_cota_msnm', 0.0)))
            self.cmb_p2_local.setEditText(str(cfg.get('p2_local', '')))
            self.spn_p2_e.setValue(float(cfg.get('p2_este_utm', 0.0)))
            self.spn_p2_n.setValue(float(cfg.get('p2_norte_utm', 0.0)))
            self.spn_rotacion_deg.setValue(float(cfg.get('rotacion_deg', 0.0)))
            self.spn_factor_escala.setValue(float(cfg.get('factor_escala', 1.0)))
        except Exception as e:
            print(f"[WARN] No se pudo cargar georreferenciación: {e}")

    def guardar_georreferenciacion_presa(self):
        ruta = self._ruta_georreferenciacion_presa()
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        cfg = {
            'presa': self.cmb_presa.currentText().strip(),
            'epsg': self._epsg_zona_utm(),
            'zona': self.cmb_zona_utm.currentText(),
            'usar_p2': self.chk_usar_p2.isChecked(),
            'p1_local': self.cmb_p1_local.currentText().strip(),
            'p1_este_utm': self.spn_p1_e.value(),
            'p1_norte_utm': self.spn_p1_n.value(),
            'p1_cota_msnm': self.spn_p1_z.value(),
            'p2_local': self.cmb_p2_local.currentText().strip(),
            'p2_este_utm': self.spn_p2_e.value(),
            'p2_norte_utm': self.spn_p2_n.value(),
            'rotacion_deg': self.spn_rotacion_deg.value(),
            'factor_escala': self.spn_factor_escala.value(),
            'actualizado': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        try:
            with open(ruta, 'w', encoding='utf-8') as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
            self.lbl_estado.setText(f"Georreferenciación guardada en {ruta}")
            QMessageBox.information(
                self, "Georreferenciación Guardada",
                f"Parámetros UTM guardados para {cfg['presa']} en:\n{ruta}\n\n"
                "Se cargarán automáticamente cada vez que seleccione esta presa."
            )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar georreferenciación:\n{e}")

    def ingresar_latlon_p1_utm(self):
        """Convierte Latitud/Longitud WGS84 (ej. GPS) a Este/Norte UTM de la zona seleccionada para Ecuador."""
        if Transformer is None:
            QMessageBox.critical(self, "Falta pyproj", "La librería 'pyproj' no está instalada en el entorno Python.")
            return
        epsg = self._epsg_zona_utm()
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Convertir Lat/Lon WGS84 → UTM (EPSG:{epsg})")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            "Ingrese las coordenadas geográficas WGS84 del <b>Punto 1 (Base)</b> en grados decimales.<br>"
            "<i>Referencia Ecuador Sur (Azuay): Latitud negativa (ej. -2.728500), Longitud negativa (ej. -79.072300).</i>"
        ))
        form = QFormLayout()
        spn_lat = QDoubleSpinBox()
        spn_lat.setDecimals(7)
        spn_lat.setRange(-90.0, 90.0)
        spn_lat.setValue(-2.7285000 if 'LABRADO' in self.cmb_presa.currentText().upper() else -2.6753000)
        spn_lon = QDoubleSpinBox()
        spn_lon.setDecimals(7)
        spn_lon.setRange(-180.0, 180.0)
        spn_lon.setValue(-79.0723000 if 'LABRADO' in self.cmb_presa.currentText().upper() else -79.0283000)
        spn_alt = QDoubleSpinBox()
        spn_alt.setDecimals(3)
        spn_alt.setRange(-500.0, 7000.0)
        spn_alt.setSuffix(" m")
        spn_alt.setValue(self.spn_p1_z.value() if self.spn_p1_z.value() > 0 else 3470.0)
        form.addRow("Latitud (°):", spn_lat)
        form.addRow("Longitud (°):", spn_lon)
        form.addRow("Elevación (m s.n.m.):", spn_alt)
        lay.addLayout(form)

        fila_btn = QHBoxLayout()
        btn_ok = QPushButton("Calcular UTM y Aplicar")
        btn_ok.setStyleSheet("font-weight: bold; background-color: #15803d; color: white; padding: 5px 12px;")
        btn_cancel = QPushButton("Cancelar")
        fila_btn.addStretch()
        fila_btn.addWidget(btn_ok)
        fila_btn.addWidget(btn_cancel)
        lay.addLayout(fila_btn)

        btn_ok.clicked.connect(dlg.accept)
        btn_cancel.clicked.connect(dlg.reject)
        if dlg.exec_() == QDialog.Accepted:
            try:
                tr = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
                e_utm, n_utm = tr.transform(spn_lon.value(), spn_lat.value())
                self.spn_p1_e.setValue(e_utm)
                self.spn_p1_n.setValue(n_utm)
                self.spn_p1_z.setValue(spn_alt.value())
                self.lbl_estado.setText(
                    f"Lat/Lon ({spn_lat.value():.6f}, {spn_lon.value():.6f}) → "
                    f"UTM EPSG:{epsg} (E={e_utm:.4f} m, N={n_utm:.4f} m)."
                )
            except Exception as e:
                QMessageBox.critical(self, "Error de proyección", f"No se pudo proyectar a EPSG:{epsg}:\n{e}")

    def calcular_factor_escala_ecuador(self):
        """Calcula el factor combinado de escala UTM + elevación: k_comb = k_UTM(E) * R / (R + H)."""
        e_utm = self.spn_p1_e.value()
        h_msnm = self.spn_p1_z.value()
        if e_utm < 100000.0 or e_utm > 900000.0:
            QMessageBox.warning(
                self, "Este UTM requerido",
                "Ingrese primero un Este UTM válido para el Punto 1 (entre 100 000 m y 900 000 m)."
            )
            return
        r_tierra = 6371000.0
        k_utm = 0.9996 * (1.0 + ((e_utm - 500000.0) ** 2) / (2.0 * (r_tierra ** 2)))
        k_elev = r_tierra / (r_tierra + h_msnm)
        k_comb = k_utm * k_elev
        self.spn_factor_escala.setValue(k_comb)
        QMessageBox.information(
            self, "Factor Combinado de Escala (Ecuador)",
            f"Este UTM: {e_utm:.2f} m | Elevación: {h_msnm:.2f} m s.n.m.\n\n"
            f"• Factor de escala UTM (k_UTM): {k_utm:.6f}\n"
            f"• Factor de elevación (k_elev): {k_elev:.6f}\n"
            f"• Factor combinado (k_comb):    {k_comb:.6f}\n\n"
            "El valor fue aplicado automáticamente al campo 'k'."
        )

    def cargar_bancos_oficiales_utm(self):
        """Precarga las coordenadas oficiales UTM 17S (PA y PB) del informe ELECAUSTRO en Pestaña 4."""
        presa_key = self.cmb_presa.currentText().strip().lower()
        info = BANCOS_OFICIALES_ELECAUSTRO.get(presa_key)
        if not info:
            QMessageBox.information(
                self, "Sin bancos predefinidos",
                f"No hay bancos oficiales PA/PB predefinidos para '{self.cmb_presa.currentText()}'.\n"
                "Bancos disponibles: Labrado y Chanlud."
            )
            return
        # Seleccionar UTM 17S (EPSG:32717)
        self.cmb_zona_utm.setCurrentIndex(0)
        pa, pb = info['bases'][0], info['bases'][1]
        pts_fuente = self._obtener_puntos_fuente_utm()
        nombres_fuente = {p['punto'].upper() for p in pts_fuente}

        # Si el levantamiento local tiene 'LB' (estacionado en PB de Labrado), ofrecer PB como Punto 1
        if presa_key == 'labrado' and 'LB' in nombres_fuente and 'PA' not in nombres_fuente:
            self.chk_usar_p2.setChecked(False)
            self.cmb_p1_local.setEditText('LB')
            self.spn_p1_e.setValue(pb['este'])
            self.spn_p1_n.setValue(pb['norte'])
            self.spn_p1_z.setValue(pb['cota'])
            QMessageBox.information(
                self, "Bancos Oficiales Labrado (ELECAUSTRO)",
                "Se detectó el punto local 'LB' (estacionamiento en PB oficial de Labrado).\n\n"
                f"• Punto 1 (LB → PB oficial UTM 17S): E={pb['este']:.3f} m, N={pb['norte']:.3f} m, Z={pb['cota']:.3f} m\n"
                f"• Referencia PA oficial UTM 17S:     E={pa['este']:.3f} m, N={pa['norte']:.3f} m, Z={pa['cota']:.3f} m\n\n"
                "Si desea ajustar también la rotación exacta, marque 'Usar 2do punto (Helmert 2D)' o ingrese θ."
            )
        else:
            self.cmb_p1_local.setEditText('PA')
            self.spn_p1_e.setValue(pa['este'])
            self.spn_p1_n.setValue(pa['norte'])
            self.spn_p1_z.setValue(pa['cota'])
            self.cmb_p2_local.setEditText('PB')
            self.spn_p2_e.setValue(pb['este'])
            self.spn_p2_n.setValue(pb['norte'])
            if 'PA' in nombres_fuente and 'PB' in nombres_fuente:
                self.chk_usar_p2.setChecked(True)
            QMessageBox.information(
                self, f"Bancos Oficiales {self.cmb_presa.currentText()} (ELECAUSTRO)",
                f"Cargados PA y PB oficiales en UTM 17S (EPSG:32717):\n\n"
                f"• PA (BASE): E={pa['este']:.3f} m, N={pa['norte']:.3f} m, Z={pa['cota']:.3f} m s.n.m.\n"
                f"• PB (REF):  E={pb['este']:.3f} m, N={pb['norte']:.3f} m, Z={pb['cota']:.3f} m s.n.m."
            )
        self.lbl_estado.setText(f"Bancos oficiales PA/PB (UTM 17S) cargados para {self.cmb_presa.currentText()}.")

    def convertir_a_utm_ecuador(self):
        """
        Transforma las mediciones locales (o ya UTM) a UTM WGS84 de Ecuador (EPSG:32717 por defecto)
        y calcula Latitud/Longitud WGS84 mediante pyproj.
        """
        if Transformer is None:
            QMessageBox.critical(self, "Falta pyproj", "La librería 'pyproj' no está instalada en el entorno Python.")
            return
        pts = self._obtener_puntos_fuente_utm()
        if not pts:
            QMessageBox.warning(
                self, "Sin datos",
                "No hay puntos disponibles en la fuente seleccionada. Descargue/cargue datos en la Pestaña 1 o seleccione una campaña."
            )
            return

        epsg = self._epsg_zona_utm()
        zona_txt = self.cmb_zona_utm.currentText()
        mapa_pts = {p['punto']: p for p in pts}

        e1_utm = self.spn_p1_e.value()
        n1_utm = self.spn_p1_n.value()
        z1_msnm = self.spn_p1_z.value()

        # Detectar si los datos ya vienen en UTM (sin necesidad de traslación)
        ya_en_utm = (
            e1_utm == 0.0 and n1_utm == 0.0
            and all(100000.0 <= p['este'] <= 900000.0 and (p['norte'] >= 9000000.0 or p['norte'] <= 200000.0) for p in pts)
        )

        if not ya_en_utm:
            if e1_utm < 100000.0 or n1_utm < 10000.0:
                QMessageBox.warning(
                    self, "Falta Punto de Control UTM",
                    "Sus mediciones están en coordenadas locales (ej. 1000.000, 1000.000).\n\n"
                    "Para convertirlas a UTM de Ecuador, ingrese las coordenadas UTM reales "
                    "(o pulse 'Desde Lat/Lon GPS…') del Punto 1 (Base, ej. LB) y vuelva a pulsar Convertir."
                )
                return
            nombre_p1 = self.cmb_p1_local.currentText().strip()
            if nombre_p1 not in mapa_pts:
                QMessageBox.warning(self, "Punto 1 no encontrado", f"El punto '{nombre_p1}' no existe en la campaña seleccionada.")
                return
            p1_loc = mapa_pts[nombre_p1]
            e1_loc, n1_loc, z1_loc = p1_loc['este'], p1_loc['norte'], p1_loc['cota']

            nota_ajuste = "Modo 1 punto (traslación + rotación + escala)"
            if self.chk_usar_p2.isChecked():
                nombre_p2 = self.cmb_p2_local.currentText().strip()
                if nombre_p2 not in mapa_pts or nombre_p2 == nombre_p1:
                    QMessageBox.warning(self, "Punto 2 inválido", "Seleccione un Punto 2 distinto al Punto 1.")
                    return
                e2_utm = self.spn_p2_e.value()
                n2_utm = self.spn_p2_n.value()
                if e2_utm < 100000.0 or n2_utm < 10000.0:
                    QMessageBox.warning(self, "Falta UTM Punto 2", "Ingrese las coordenadas UTM reales del Punto 2.")
                    return
                p2_loc = mapa_pts[nombre_p2]
                de_loc = p2_loc['este'] - e1_loc
                dn_loc = p2_loc['norte'] - n1_loc
                de_utm = e2_utm - e1_utm
                dn_utm = n2_utm - n1_utm
                dist_loc = math.hypot(de_loc, dn_loc)
                dist_utm = math.hypot(de_utm, dn_utm)
                if dist_loc < 1e-6 or dist_utm < 1e-6:
                    QMessageBox.warning(self, "Distancia nula", "Los puntos de control 1 y 2 coinciden.")
                    return
                az_loc = math.atan2(de_loc, dn_loc)
                az_utm = math.atan2(de_utm, dn_utm)
                theta_rad = az_utm - az_loc
                theta_deg = (math.degrees(theta_rad) + 180.0) % 360.0 - 180.0
                escala_k = dist_utm / dist_loc
                self.spn_rotacion_deg.setValue(theta_deg)
                self.spn_factor_escala.setValue(escala_k)
                dif_mm = (dist_utm - dist_loc) * 1000.0
                nota_ajuste = f"Helmert 2D ({nombre_p1}→{nombre_p2} | Δdist={dif_mm:+.1f} mm)"
            else:
                theta_deg = self.spn_rotacion_deg.value()
                theta_rad = math.radians(theta_deg)
                escala_k = self.spn_factor_escala.value()
        else:
            nota_ajuste = "Coordenadas ya en UTM (proyección directa a WGS84 Lat/Lon)"
            theta_deg, theta_rad, escala_k = 0.0, 0.0, 1.0

        tr_geo = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
        cos_t = math.cos(theta_rad)
        sin_t = math.sin(theta_rad)

        self.resultados_utm = []
        for p in pts:
            if ya_en_utm:
                e_u, n_u, z_u = p['este'], p['norte'], p['cota']
            else:
                dx = p['este'] - e1_loc
                dy = p['norte'] - n1_loc
                dz = p['cota'] - z1_loc
                e_u = e1_utm + escala_k * (dx * cos_t + dy * sin_t)
                n_u = n1_utm + escala_k * (-dx * sin_t + dy * cos_t)
                z_u = z1_msnm + dz
            lon, lat = tr_geo.transform(e_u, n_u)
            self.resultados_utm.append({
                'punto': p['punto'], 'codigo': p['codigo'],
                'este_local': p['este'], 'norte_local': p['norte'], 'cota_local': p['cota'],
                'este': e_u, 'norte': n_u, 'cota': z_u,
                'lat': lat, 'lon': lon, 'epsg': epsg
            })

        self.tabla_utm.setRowCount(len(self.resultados_utm))
        for fila, r in enumerate(self.resultados_utm):
            vals = [
                r['punto'], r['codigo'],
                f"{r['este_local']:.3f}", f"{r['norte_local']:.3f}",
                f"{r['este']:.4f}", f"{r['norte']:.4f}", f"{r['cota']:.3f}",
                f"{r['lat']:.7f}", f"{r['lon']:.7f}"
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                if col >= 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if col in (4, 5, 6):
                    item.setBackground(QBrush(QColor('#f0fdf4')))
                self.tabla_utm.setItem(fila, col, item)

        self.lbl_resumen_utm.setText(
            f"Convertidos {len(self.resultados_utm)} puntos → {zona_txt} | "
            f"{nota_ajuste} | θ = {theta_deg:.5f}° | k = {escala_k:.6f}"
        )
        self.lbl_estado.setText(f"Conversión UTM Ecuador (EPSG:{epsg}) completada: {len(self.resultados_utm)} puntos.")

    def exportar_utm(self, formato):
        """Exporta los puntos convertidos a UTM Ecuador en formato CSV, DXF 3D o KML (Google Earth)."""
        if not self.resultados_utm:
            QMessageBox.warning(self, "Sin resultados UTM", "Ejecute primero 'Convertir a UTM (Ecuador)'.")
            return
        epsg = self.resultados_utm[0]['epsg']
        presa = re.sub(r'[^A-Za-z0-9_\-]', '_', self.cmb_presa.currentText().strip() or 'Presa')
        camp = re.sub(r'[^A-Za-z0-9_\-]', '_', self.txt_proyecto.text().strip() or datetime.now().strftime('%Y%m%d'))
        carpeta_def = os.path.join(self.txt_dir_base.text().strip(), presa)
        os.makedirs(carpeta_def, exist_ok=True)

        filtros = {
            'csv': (f"{camp}_UTM_EPSG{epsg}.csv", "Archivo CSV (*.csv)"),
            'dxf': (f"{camp}_UTM_EPSG{epsg}.dxf", "Dibujo AutoCAD DXF (*.dxf)"),
            'kml': (f"{camp}_GoogleEarth.kml", "Google Earth KML (*.kml)"),
        }
        nombre_def, filtro = filtros[formato]
        ruta, _ = QFileDialog.getSaveFileName(self, f"Exportar {formato.upper()} UTM", os.path.join(carpeta_def, nombre_def), filtro)
        if not ruta:
            return
        try:
            if formato == 'csv':
                with open(ruta, 'w', newline='', encoding='utf-8') as f:
                    w = csv.writer(f, delimiter=';')
                    w.writerow([
                        "Punto", "Codigo", "Este_Local_m", "Norte_Local_m", "Cota_Local_m",
                        f"Este_UTM_EPSG{epsg}_m", f"Norte_UTM_EPSG{epsg}_m", "Cota_msnm_m",
                        "Latitud_WGS84", "Longitud_WGS84"
                    ])
                    for r in self.resultados_utm:
                        w.writerow([
                            r['punto'], r['codigo'],
                            f"{r['este_local']:.4f}", f"{r['norte_local']:.4f}", f"{r['cota_local']:.4f}",
                            f"{r['este']:.4f}", f"{r['norte']:.4f}", f"{r['cota']:.4f}",
                            f"{r['lat']:.7f}", f"{r['lon']:.7f}"
                        ])
            elif formato == 'dxf':
                escribir_dxf_puntos_3d(ruta, self.resultados_utm)
            elif formato == 'kml':
                lineas_kml = [
                    '<?xml version="1.0" encoding="UTF-8"?>',
                    '<kml xmlns="http://www.opengis.net/kml/2.2">',
                    '  <Document>',
                    f'    <name>{presa} - {camp} (UTM EPSG:{epsg})</name>',
                    '    <Style id="hito"><IconStyle><color>ff00aaff</color><scale>0.9</scale></IconStyle></Style>',
                ]
                for r in self.resultados_utm:
                    desc = (
                        f"Código: {r['codigo']} | Este UTM: {r['este']:.3f} m | "
                        f"Norte UTM: {r['norte']:.3f} m | Cota: {r['cota']:.3f} m s.n.m."
                    )
                    lineas_kml.extend([
                        '    <Placemark>',
                        f"      <name>{r['punto']}</name>",
                        f"      <description>{desc}</description>",
                        '      <styleUrl>#hito</styleUrl>',
                        f"      <Point><coordinates>{r['lon']:.7f},{r['lat']:.7f},{r['cota']:.3f}</coordinates></Point>",
                        '    </Placemark>',
                    ])
                lineas_kml.extend(['  </Document>', '</kml>'])
                with open(ruta, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(lineas_kml))
            QMessageBox.information(self, "Exportado", f"Archivo {formato.upper()} guardado en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error al exportar", f"No se pudo guardar {formato.upper()}:\n{e}")

    # =========================================================================
    #  PESTAÑA 5: PREPARAR Y ESTRUCTURAR ARCHIVO PARA SUBIR A RUIDE
    # =========================================================================
    def _poblar_tabla_preparar_subida(self, lista_puntos):
        """Carga una lista de puntos en la tabla editable de Pestaña 5 y regenera la vista previa."""
        self.tabla_preparar_subida.blockSignals(True)
        self.tabla_preparar_subida.setRowCount(len(lista_puntos))
        for fila, p in enumerate(lista_puntos):
            cod = '' if str(p.get('codigo', '')).strip().upper() == 'SIN_COD' else str(p.get('codigo', '')).strip()
            vals = [
                str(p.get('punto', '')).strip(),
                cod,
                f"{float(p.get('este', 0.0)):.4f}",
                f"{float(p.get('norte', 0.0)):.4f}",
                f"{float(p.get('cota', 0.0)):.4f}",
            ]
            for col, txt in enumerate(vals):
                item = QTableWidgetItem(txt)
                if col >= 2:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabla_preparar_subida.setItem(fila, col, item)
        self.tabla_preparar_subida.blockSignals(False)
        self.actualizar_preview_subida()

    def cargar_bancos_oficiales_subida(self):
        """Carga los bancos oficiales PA y PB en UTM 17S (ELECAUSTRO) en Pestaña 5 para subir a la RUIDE."""
        presa_key = self.cmb_presa.currentText().strip().lower()
        info = BANCOS_OFICIALES_ELECAUSTRO.get(presa_key)
        if not info:
            QMessageBox.information(
                self, "Sin bancos predefinidos",
                f"No hay bancos oficiales PA/PB predefinidos para '{self.cmb_presa.currentText()}'.\n"
                "Seleccione Labrado o Chanlud en la barra superior."
            )
            return
        self.cmb_tipo_archivo_subida.setCurrentIndex(0)  # 2A. Carg XYZ — Solo BASE y REF
        self._poblar_tabla_preparar_subida(info['bases'])
        self.lbl_estado.setText(
            f"Bancos oficiales PA/PB (UTM 17S) de {self.cmb_presa.currentText()} listos para subir a la RUIDE."
        )
        QMessageBox.information(
            self, f"PA y PB Oficiales UTM 17S — {self.cmb_presa.currentText()}",
            "Se cargaron los bancos oficiales PA (BASE) y PB (REF) en coordenadas UTM 17S (EPSG:32717).\n\n"
            "• Al subirlos con '2A. Carg XYZ' al trabajo nuevo de la RUIDE y estacionar en PA orientando a PB "
            "(o viceversa), todas las mediciones de campo quedarán directamente en UTM 17S listas para el informe."
        )

    def cargar_base_preparar_subida(self):
        """Carga como base la campaña seleccionada (ej. Labrado), la tabla de Pestaña 1 o UTM de Pestaña 4."""
        clave = self.cmb_fuente_subida.currentData()
        if clave == "__ACTUAL__":
            pts = self._obtener_puntos_filtrados_ordenados()
        elif clave == "__UTM__":
            pts = list(self.resultados_utm)
        else:
            pts = [
                {
                    'punto': r['punto'], 'codigo': r['codigo'],
                    'este': r['este'], 'norte': r['norte'], 'cota': r['cota']
                }
                for r in self.registros_historico if r['campana'] == clave
            ]
            pts.sort(key=lambda p: clave_orden_natural(p['punto']))
        if not pts:
            QMessageBox.information(
                self, "Sin datos en origen",
                "La fuente seleccionada aún no tiene puntos. Seleccione una campaña guardada o abra un archivo."
            )
            return
        self._poblar_tabla_preparar_subida(pts)
        self.lbl_estado.setText(f"Base cargada en Preparar Subida: {len(pts)} filas ({self.cmb_fuente_subida.currentText()}).")

    def importar_archivo_preparar_subida(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir archivo base de puntos", self.txt_dir_base.text(),
            "Archivos Topográficos (*.txt *.csv *.dat *.sdr);;Todos (*.*)"
        )
        if not ruta:
            return
        try:
            with open(ruta, 'r', encoding='utf-8', errors='ignore') as f:
                pts = parsear_datos_ruide(f.read())
            if not pts:
                QMessageBox.warning(self, "Sin puntos válidos", "No se reconocieron coordenadas válidas en el archivo.")
                return
            self._poblar_tabla_preparar_subida(pts)
            self.lbl_estado.setText(f"Archivo importado para edición: {os.path.basename(ruta)} ({len(pts)} puntos).")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo leer el archivo:\n{e}")

    def aplicar_codigo_preparar_subida(self):
        """Asigna el código del desplegable a las filas seleccionadas (o a todas si no hay selección)."""
        codigo = self.cmb_codigo_rapido.currentText().strip().upper()
        n_filas = self.tabla_preparar_subida.rowCount()
        if n_filas == 0:
            return
        filas_sel = sorted({idx.row() for idx in self.tabla_preparar_subida.selectedIndexes()})
        if not filas_sel:
            filas_sel = list(range(n_filas))
        self.tabla_preparar_subida.blockSignals(True)
        for f in filas_sel:
            self.tabla_preparar_subida.setItem(f, 1, QTableWidgetItem(codigo))
        self.tabla_preparar_subida.blockSignals(False)
        self.actualizar_preview_subida()

    def auto_etiquetar_codigos_subida(self):
        """Etiqueta automáticamente la base fija (ej. LB/CH o 1000,1000) como BASE y el resto como HITO."""
        n_filas = self.tabla_preparar_subida.rowCount()
        if n_filas == 0:
            return
        self.tabla_preparar_subida.blockSignals(True)
        for f in range(n_filas):
            pt = (self.tabla_preparar_subida.item(f, 0).text() if self.tabla_preparar_subida.item(f, 0) else '').strip().upper()
            e_txt = (self.tabla_preparar_subida.item(f, 2).text() if self.tabla_preparar_subida.item(f, 2) else '0').strip()
            n_txt = (self.tabla_preparar_subida.item(f, 3).text() if self.tabla_preparar_subida.item(f, 3) else '0').strip()
            es_base = (pt in ('LB', 'CH', 'BASE', 'STN', 'E1', 'BM')) or (
                _es_flotante(e_txt) and _es_flotante(n_txt)
                and abs(float(e_txt) - 1000.0) < 1e-3 and abs(float(n_txt) - 1000.0) < 1e-3
            )
            self.tabla_preparar_subida.setItem(f, 1, QTableWidgetItem('BASE' if es_base else 'HITO'))
        self.tabla_preparar_subida.blockSignals(False)
        self.actualizar_preview_subida()

    def agregar_fila_preparar_subida(self):
        self.tabla_preparar_subida.blockSignals(True)
        fila = self.tabla_preparar_subida.rowCount()
        self.tabla_preparar_subida.insertRow(fila)
        vals = [f"PT{fila + 1}", self.cmb_codigo_rapido.currentText().strip().upper(), "0.0000", "0.0000", "0.0000"]
        for col, txt in enumerate(vals):
            item = QTableWidgetItem(txt)
            if col >= 2:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla_preparar_subida.setItem(fila, col, item)
        self.tabla_preparar_subida.blockSignals(False)
        self.actualizar_preview_subida()

    def eliminar_filas_preparar_subida(self):
        filas = sorted({idx.row() for idx in self.tabla_preparar_subida.selectedIndexes()}, reverse=True)
        if not filas:
            return
        self.tabla_preparar_subida.blockSignals(True)
        for f in filas:
            self.tabla_preparar_subida.removeRow(f)
        self.tabla_preparar_subida.blockSignals(False)
        self.actualizar_preview_subida()

    def _leer_filas_preparar_subida(self):
        filas = []
        for f in range(self.tabla_preparar_subida.rowCount()):
            pt = (self.tabla_preparar_subida.item(f, 0).text() if self.tabla_preparar_subida.item(f, 0) else '').strip()
            cd = (self.tabla_preparar_subida.item(f, 1).text() if self.tabla_preparar_subida.item(f, 1) else '').strip()
            e_t = (self.tabla_preparar_subida.item(f, 2).text() if self.tabla_preparar_subida.item(f, 2) else '0').strip().replace(',', '.')
            n_t = (self.tabla_preparar_subida.item(f, 3).text() if self.tabla_preparar_subida.item(f, 3) else '0').strip().replace(',', '.')
            z_t = (self.tabla_preparar_subida.item(f, 4).text() if self.tabla_preparar_subida.item(f, 4) else '0').strip().replace(',', '.')
            if not pt:
                continue
            filas.append({
                'punto': pt, 'codigo': '' if cd.upper() == 'SIN_COD' else cd,
                'este': float(e_t) if _es_flotante(e_t) else 0.0,
                'norte': float(n_t) if _es_flotante(n_t) else 0.0,
                'cota': float(z_t) if _es_flotante(z_t) else 0.0,
            })
        return filas

    def _generar_textos_paquete_subida(self, filas):
        """Genera el diccionario con los 4 textos ASCII nativos RUIDE a partir de la tabla editable."""
        presa_nom = re.sub(r'[^A-Za-z0-9_]', '_', self.cmb_presa.currentText().strip().upper() or 'PRESA')
        # 2A) Solo BASE y REF (para levantar campaña nueva sin avisos de punto duplicado)
        filas_base_ref = [
            r for r in filas
            if r['codigo'].upper() in ('BASE', 'REF', 'STN', 'BM')
            or r['punto'].upper() in ('LB', 'CH', 'BASE', 'STN', 'E1', 'BM')
        ]
        if not filas_base_ref and filas:
            filas_base_ref = [filas[0]]
        txt_base_ref = "\n".join(
            f"{r['punto']},{r['este']:.3f},{r['norte']:.3f},{r['cota']:.3f},{r['codigo']}"
            for r in filas_base_ref
        ) + ("\n" if filas_base_ref else "")

        # 2B) Completo (BASE + REF + Hitos para replanteo S-O)
        txt_completo = "\n".join(
            f"{r['punto']},{r['este']:.3f},{r['norte']:.3f},{r['cota']:.3f},{r['codigo']}"
            for r in filas
        ) + ("\n" if filas else "")

        # 3) POINT.LST (3.ListPT)
        vistos = set()
        lineas_pt = ["DEFAULT", "{", f"  {presa_nom}", "  {"]
        for r in filas:
            if r['punto'] not in vistos:
                vistos.add(r['punto'])
                etq = r['codigo'] or r['punto']
                lineas_pt.append(f"    {r['punto']}, {etq}")
        lineas_pt.extend(["  }", "}"])
        txt_listpt = "\n".join(lineas_pt) + "\n"

        # 4) CODE.LST (4.ListCod)
        cods = sorted({r['codigo'].upper() for r in filas if r['codigo']})
        if not cods:
            cods = ['BASE', 'REF', 'HITO', 'CORO', 'VERT', 'PIEZ', 'FILT']
        lineas_cd = ["DEFAULT", "{", f"  {presa_nom}_CODIGOS", "  {"]
        for c in cods:
            lineas_cd.append(f"    {c}, {c}")
        lineas_cd.extend(["  }", "}"])
        txt_listcod = "\n".join(lineas_cd) + "\n"

        return {
            'base_ref': txt_base_ref,
            'completo': txt_completo,
            'listpt': txt_listpt,
            'listcod': txt_listcod,
            'n_base_ref': len(filas_base_ref),
        }

    def actualizar_preview_subida(self, *_args):
        """Genera en tiempo real el texto ASCII exacto (2A/2B Carg XYZ, 3.ListPT o 4.ListCod) desde la tabla editable."""
        filas = self._leer_filas_preparar_subida()
        tipo_idx = self.cmb_tipo_archivo_subida.currentIndex()
        textos = self._generar_textos_paquete_subida(filas)
        claves = ['base_ref', 'completo', 'listpt', 'listcod']
        self.txt_preview_subida.setPlainText(textos[claves[min(tipo_idx, 3)]])
        con_cod = sum(1 for r in filas if r['codigo'])
        self.lbl_resumen_subida.setText(
            f"Filas preparadas: {len(filas)} (BASE/REF: {textos['n_base_ref']}) | "
            f"Con código: {con_cod}/{len(filas)} | Vista: {self.cmb_tipo_archivo_subida.currentText()}"
        )

    def generar_paquete_campana_ruide(self):
        """Genera en una carpeta todos los archivos listos para preparar una campaña (Labrado/Chanlud) antes de ir a campo."""
        filas = self._leer_filas_preparar_subida()
        if not filas:
            QMessageBox.warning(self, "Sin datos", "Cargue o agregue primero los puntos en la tabla editable.")
            return
        presa = re.sub(r'[^A-Za-z0-9_\-]', '_', self.cmb_presa.currentText().strip() or 'Presa')
        camp = re.sub(r'[^A-Za-z0-9_\-]', '_', self.txt_proyecto.text().strip() or datetime.now().strftime('%y%m%d'))
        carpeta_def = os.path.join(self.txt_dir_base.text().strip(), presa, "preparacion_campana")
        os.makedirs(carpeta_def, exist_ok=True)
        carpeta_base = QFileDialog.getExistingDirectory(self, "Carpeta destino del Paquete de Campaña RUIDE", carpeta_def)
        if not carpeta_base:
            return
        carpeta_out = os.path.join(carpeta_base, f"Prep_{camp}")
        os.makedirs(carpeta_out, exist_ok=True)

        textos = self._generar_textos_paquete_subida(filas)
        archivos = [
            (f"{camp}_1_Solo_BASE_REF_CargXYZ.txt", textos['base_ref']),
            (f"{camp}_2_Completo_Replanteo_CargXYZ.txt", textos['completo']),
            (f"POINT_{presa}.LST", textos['listpt']),
            (f"CODE_{presa}.LST", textos['listcod']),
        ]
        leeme = (
            f"PAQUETE DE PREPARACION DE CAMPAÑA — {presa.upper()} ({camp})\n"
            f"Generado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            "Configuracion RUIDE RTS-820A (MENU -> 3.Config -> 5.Comu):\n"
            "  Modo: Config | Baudio: 9600 | Data: L:7 | Paridad: Par | Detener: 1\n\n"
            "ARCHIVOS GENERADOS:\n"
            f"  1) {archivos[0][0]} -> Subir por 2.Carg XYZ al trabajo NUEVO de medicion ({textos['n_base_ref']} pts BASE/REF).\n"
            f"  2) {archivos[1][0]} -> Subir por 2.Carg XYZ en trabajo APARTE solo si requiere replanteo S-O ({len(filas)} pts).\n"
            f"  3) {archivos[2][0]} -> Subir por 3.ListPT (nombres exactos de hitos para elegir sin errores).\n"
            f"  4) {archivos[3][0]} -> Subir por 4.ListCod (catalogo de codigos estandar de presa).\n"
        )
        try:
            for nombre, contenido in archivos:
                with open(os.path.join(carpeta_out, nombre), 'w', encoding='ascii', errors='replace', newline='\r\n') as f:
                    f.write(contenido)
            with open(os.path.join(carpeta_out, "LEEME_Instrucciones_Campo.txt"), 'w', encoding='utf-8') as f:
                f.write(leeme)
            self.lbl_estado.setText(f"Paquete de campaña generado en {carpeta_out}")
            QMessageBox.information(
                self, "Paquete de Campaña Generado",
                f"Se generaron los 5 archivos listos para {presa} ({camp}) en:\n{carpeta_out}\n\n"
                f"• {archivos[0][0]} (solo BASE/REF para levantar sin duplicados)\n"
                f"• {archivos[1][0]} (completo para replanteo S-O)\n"
                f"• {archivos[2][0]} (3.ListPT)\n"
                f"• {archivos[3][0]} (4.ListCod)\n"
                "• LEEME_Instrucciones_Campo.txt"
            )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo generar el paquete de campaña:\n{e}")

    def guardar_archivo_preparar_subida(self):
        texto = self.txt_preview_subida.toPlainText().strip()
        if not texto:
            QMessageBox.warning(self, "Sin contenido", "No hay líneas generadas para guardar.")
            return
        presa = re.sub(r'[^A-Za-z0-9_\-]', '_', self.cmb_presa.currentText().strip() or 'Presa')
        carpeta = os.path.join(self.txt_dir_base.text().strip(), presa)
        os.makedirs(carpeta, exist_ok=True)
        idx = self.cmb_tipo_archivo_subida.currentIndex()
        nombres = [
            f"{presa}_Solo_BASE_REF_CargXYZ.txt",
            f"{presa}_Completo_CargXYZ.txt",
            f"POINT_{presa}.LST",
            f"CODE_{presa}.LST",
        ]
        filtros = [
            "Archivo RUIDE XYZ (*.txt *.csv)",
            "Archivo RUIDE XYZ (*.txt *.csv)",
            "Lista de Puntos RUIDE (*.LST *.txt)",
            "Lista de Códigos RUIDE (*.LST *.txt)",
        ]
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar archivo para RUIDE", os.path.join(carpeta, nombres[idx]), filtros[idx])
        if not ruta:
            return
        try:
            with open(ruta, 'w', encoding='ascii', errors='replace', newline='\r\n') as f:
                f.write(texto + "\n")
            QMessageBox.information(self, "Archivo Guardado", f"Archivo listo para RUIDE guardado en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error al guardar", f"No se pudo guardar el archivo:\n{e}")

    def enviar_archivo_preparado_a_ruide(self):
        """Envía directamente el contenido de la vista previa de Pestaña 5 hacia la RUIDE RTS-820A."""
        lineas = [ln for ln in self.txt_preview_subida.toPlainText().splitlines() if ln.strip()]
        if not lineas:
            QMessageBox.warning(self, "Sin datos", "No hay líneas preparadas para enviar a la RUIDE.")
            return
        puerto = self.cmb_puerto.currentData()
        if not puerto:
            QMessageBox.warning(self, "Sin puerto COM", "Seleccione primero el puerto COM en la Pestaña 1.")
            return
        if self.hilo_serie is not None and self.hilo_serie.isRunning():
            QMessageBox.warning(self, "Puerto ocupado", "Detenga primero la recepción en la Pestaña 1.")
            return

        idx = self.cmb_tipo_archivo_subida.currentIndex()
        paso_ruide = [
            "MENU → 1.Trabjo (crear/activar trabajo NUEVO de medición) → luego MENU → 5.Comu → 2.Carg XYZ (Frmt: PT/E /N /Z /CD) → REC/ENT",
            "MENU → 1.Trabjo (elegir trabajo de replanteo) → luego MENU → 5.Comu → 2.Carg XYZ (Frmt: PT/E /N /Z /CD) → REC/ENT",
            "MENU → 5.Comu → 3.ListPT → REC/ENT",
            "MENU → 5.Comu → 4.ListCod → REC/ENT",
        ][idx]
        resp = QMessageBox.question(
            self,
            f"Subir a RUIDE RTS-820A ({self.cmb_tipo_archivo_subida.currentText()})",
            f"Se enviarán {len(lineas)} línea(s) por {puerto}.\n\n"
            "Antes de pulsar 'Sí', verifica en tu RUIDE RTS-820A:\n"
            "  1) 3.Config → 5.Comu en: Config | 9600 | L:7 | Par | 1\n"
            f"  2) {paso_ruide}\n\n"
            "¿La estación ya está esperando recibir?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if resp != QMessageBox.Yes:
            return

        baudios, bytesize, paridad, stopbits, etq = self._obtener_parametros_perfil()
        ser = None
        try:
            ser = serial.Serial(
                port=puerto, baudrate=baudios, bytesize=bytesize,
                parity=paridad, stopbits=stopbits, xonxoff=True, timeout=2.0
            )
            for ln in lineas:
                ser.write((ln + "\r\n").encode('ascii', errors='replace'))
                ser.flush()
                time.sleep(0.03)
            self.lbl_estado.setText(f"Archivo subido a la RUIDE ({len(lineas)} líneas) por {puerto}.")
            QMessageBox.information(
                self, "Subida Completada",
                f"Se enviaron {len(lineas)} línea(s) a la RUIDE RTS-820A ({puerto}, {etq})."
            )
        except Exception as e:
            QMessageBox.critical(self, "Error al subir", f"No se pudo enviar el archivo a {puerto}:\n{e}")
        finally:
            if ser is not None and ser.is_open:
                try:
                    ser.close()
                except Exception:
                    pass

    # =========================================================================
    #  PESTAÑA 6: INSTALADOR DRIVER PL2303 Y EXPORTAR MANUAL HTML
    # =========================================================================
    def lanzar_instalador_driver(self):
        """Lanza el instalador respaldado docs/ruide_rts820a/PL2303_Prolific_v3.3.2.105.exe."""
        ruta_raiz_repo = os.path.abspath(os.path.join(ruta_proyecto, '..'))
        ruta_exe = os.path.join(ruta_raiz_repo, 'docs', 'ruide_rts820a', 'PL2303_Prolific_v3.3.2.105.exe')
        if not os.path.isfile(ruta_exe):
            QMessageBox.warning(
                self, "Instalador no encontrado",
                f"No se encontró el instalador del driver en:\n{ruta_exe}"
            )
            return
        try:
            os.startfile(ruta_exe)
            self.lbl_estado.setText(f"Instalador lanzado: {ruta_exe}")
        except Exception as e:
            QMessageBox.critical(self, "Error al ejecutar", f"No se pudo abrir el instalador:\n{e}")

    def exportar_manual_html(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar Manual RUIDE RTS-822A (HTML)",
            os.path.join(self.txt_dir_base.text() if os.path.isdir(self.txt_dir_base.text()) else "", "Manual_Descarga_RUIDE_RTS822A.html"),
            "Página HTML (*.html)"
        )
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(MANUAL_RUIDE_HTML)
            QMessageBox.information(self, "Manual Guardado", f"Manual guardado para abrir o imprimir en:\n{ruta}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar el manual:\n{e}")

    def closeEvent(self, event):
        if self.hilo_serie is not None and self.hilo_serie.isRunning():
            self.hilo_serie.requestInterruption()
            self.hilo_serie.wait(1500)
        try:
            self.figura_topo.clf()
        except Exception:
            pass
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ventana = VentanaTopografiaPresas()
    ventana.show()
    sys.exit(app.exec_())
