import sys
import os
import re
import math
from pathlib import Path
from datetime import datetime, timedelta
import matplotlib
matplotlib.use('Qt5Agg')
import matplotlib.pyplot as plt
from matplotlib.dates import DateFormatter, date2num
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from PyQt5.QtWidgets import (
    QApplication, QWidget, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QPushButton, QFileDialog, QLabel, QLineEdit, QDateTimeEdit, QDoubleSpinBox, QMessageBox
)
from PyQt5.QtCore import QDateTime, Qt

try:
    import openpyxl
except ImportError:
    openpyxl = None

DIRECTORIO_RESPALDO_NIVELES_DEFECTO = r"I:\Mi unidad\Convenio ELECAUSTRO\niveles\niveles csv"

def extraer_hasta_directorio(ruta_completa, nombre_directorio):
    partes = Path(ruta_completa).parts
    if nombre_directorio in partes:
        indice = partes.index(nombre_directorio)
        ruta_recortada = Path(*partes[:indice + 1])
        return str(ruta_recortada) + '/'
    return ''

ruta_librerias = os.path.dirname(os.path.abspath(__file__))
ruta_proyecto = extraer_hasta_directorio(ruta_librerias, 'procesamiento')
if not ruta_proyecto:
    raise RuntimeError('No se encontro la raiz del proyecto rsa_sismologia')
ruta_librerias = os.path.abspath(os.path.join(ruta_proyecto, 'src', 'librerias'))
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto, 'datos'))

if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)
if ruta_datos not in sys.path:
    sys.path.insert(0, ruta_datos)

from rsa_io import lectura_archivo, escritura_archivo


# Estructura de una marca de tiempo numérica: primer campo, separador, segundo campo, año de 2 o 4
# dígitos y hora opcional (con segundos opcionales). El orden día/mes NO se presupone aquí.
PATRON_FECHA = re.compile(
    r"^\s*(\d{1,2})([/\-.])(\d{1,2})\2(\d{4}|\d{2})"
    r"(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?\s*$"
)

# Estructura año/mes/día (ISO y variantes): el orden de los campos no es ambiguo.
PATRON_FECHA_ISO = re.compile(
    r"^\s*(\d{4})([/\-.])(\d{1,2})\2(\d{1,2})"
    r"(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?\s*$"
)


def analizar_estructura_fecha(texto):
    """
    Descompone una marca de tiempo en su estructura, sin decidir todavía el orden día/mes.

    Devuelve un diccionario con el separador, los campos numéricos, el año, la longitud del año, la
    presencia de hora y segundos y, cuando el orden es inequívoco por construcción (año primero,
    formato ISO), la clave `orden_fijo`. Devuelve None si el texto no tiene estructura de fecha.
    """
    texto = str(texto)

    coincidencia_iso = PATRON_FECHA_ISO.match(texto)
    if coincidencia_iso:
        anio, separador, mes, dia, hora, minuto, segundos = coincidencia_iso.groups()
        return {
            'orden_fijo': 'YMD',
            'separador': separador,
            'primer': int(mes),
            'segundo': int(dia),
            'anio': int(anio),
            'longitud_anio': 4,
            'con_hora': hora is not None,
            'con_segundos': segundos is not None,
        }

    coincidencia = PATRON_FECHA.match(texto)
    if not coincidencia:
        return None

    primer, separador, segundo, anio, hora, minuto, segundos = coincidencia.groups()
    return {
        'orden_fijo': None,
        'separador': separador,
        'primer': int(primer),
        'segundo': int(segundo),
        'anio': int(anio),
        'longitud_anio': len(anio),
        'con_hora': hora is not None,
        'con_segundos': segundos is not None,
    }


def construir_formato_fecha(estructura, orden):
    """
    Construye la cadena de formato `strptime` correspondiente a una estructura de fecha.

    `orden` es 'DMY' (día/mes/año), 'MDY' (mes/día/año) o 'YMD' (año/mes/día, formato ISO); el
    separador, la longitud del año y la presencia de hora se toman de la estructura detectada.
    """
    separador = estructura['separador']
    if orden == 'YMD' or estructura.get('orden_fijo') == 'YMD':
        formato = "%Y{0}%m{0}%d".format(separador)
    else:
        codigo_dia, codigo_mes = ('%d', '%m') if orden == 'DMY' else ('%m', '%d')
        codigo_anio = '%Y' if estructura['longitud_anio'] == 4 else '%y'
        formato = "{}{}{}{}{}".format(
            codigo_dia, separador, codigo_mes, separador, codigo_anio
        )
    if estructura['con_hora']:
        formato += " %H:%M:%S" if estructura['con_segundos'] else " %H:%M"
    return formato


def sugerir_orden_por_evidencia(estructuras):
    """
    Deduce el orden día/mes a partir de evidencia categórica: un campo mayor que 12 no puede ser
    un mes, de modo que decide por sí solo.

    Devuelve (orden, votos_dia_primero, votos_mes_primero); `orden` es None si todos los registros
    son ambiguos (ambos campos <= 12) y, por tanto, la evidencia no alcanza para decidir.
    """
    votos_dia_primero = 0
    votos_mes_primero = 0

    for estructura in estructuras:
        if estructura['primer'] > 12 and estructura['segundo'] <= 12:
            votos_dia_primero += 1
        elif estructura['segundo'] > 12 and estructura['primer'] <= 12:
            votos_mes_primero += 1

    orden = None
    if votos_dia_primero > votos_mes_primero:
        orden = 'DMY'
    elif votos_mes_primero > votos_dia_primero:
        orden = 'MDY'

    return orden, votos_dia_primero, votos_mes_primero


def medir_coherencia_temporal(textos, estructura, orden):
    """
    Mide qué tan coherente es una interpretación día/mes con la secuencia real del archivo.

    Devuelve (retrocesos, regularidad, intervalo_modal_segundos):
      * `retrocesos`: veces que la marca de tiempo retrocede respecto a la anterior.
      * `regularidad`: fracción de intervalos iguales al intervalo modal (0.0 a 1.0).

    Una interpretación equivocada convierte cada cambio de mes en un salto de decenas de días, lo
    que destruye la regularidad del muestreo y suele producir retrocesos en el orden del archivo.
    """
    formato = construir_formato_fecha(estructura, orden)
    marcas = []
    for texto in textos:
        try:
            marcas.append(datetime.strptime(str(texto).strip(), formato))
        except Exception:
            continue

    if len(marcas) < 3:
        return 0, 0.0, 0.0

    intervalos = [(marcas[i + 1] - marcas[i]).total_seconds() for i in range(len(marcas) - 1)]
    retrocesos = sum(1 for intervalo in intervalos if intervalo < 0)
    intervalos_abs = [abs(intervalo) for intervalo in intervalos if intervalo != 0]
    if not intervalos_abs:
        return retrocesos, 0.0, 0.0

    intervalo_modal = max(set(intervalos_abs), key=intervalos_abs.count)
    regulares = sum(1 for intervalo in intervalos_abs if intervalo == intervalo_modal)
    regularidad = regulares / float(len(intervalos_abs))
    return retrocesos, regularidad, intervalo_modal


def deducir_orden_por_cambio_de_dia(textos, maximo_comparaciones=200):
    """
    Deduce el orden día/mes observando directamente el cambio de día dentro de la serie.

    Los registros de niveles son horarios (24 por día), de modo que al pasar de un día al siguiente
    cambia un único campo de la fecha. Basta comparar el primer registro con el último del mismo día
    para saber cuál de los dos campos es el día:

    * si cambia el **segundo** campo y el primero permanece -> el segundo es el día (mes/día/año);
    * si cambia el **primer** campo y el segundo permanece -> el primero es el día (día/mes/año).

    En el cambio de mes cambian ambos campos: entonces el día es el que vuelve a 1. Si el cambio
    resulta ambiguo (1 de enero), se continúa con el siguiente cambio de día de la serie.

    Devuelve (orden, detalle) o (None, '') si no hay ningún cambio de día concluyente (por ejemplo,
    un archivo con datos de un solo día).
    """
    estructuras = []
    for texto in textos[:maximo_comparaciones]:
        estructura = analizar_estructura_fecha(texto)
        if estructura is not None and not estructura.get('orden_fijo'):
            estructuras.append((str(texto).strip(), estructura))

    if len(estructuras) < 2:
        return None, ''

    for indice in range(1, len(estructuras)):
        texto_previo, previa = estructuras[indice - 1]
        texto_actual, actual = estructuras[indice]
        if texto_previo == texto_actual:
            continue

        cambia_primero = previa['primer'] != actual['primer']
        cambia_segundo = previa['segundo'] != actual['segundo']

        if cambia_segundo and not cambia_primero:
            return 'MDY', "cambio de día «{}» -> «{}»: se mueve el segundo campo".format(
                texto_previo, texto_actual)
        if cambia_primero and not cambia_segundo:
            return 'DMY', "cambio de día «{}» -> «{}»: se mueve el primer campo".format(
                texto_previo, texto_actual)

        reinicia_segundo = actual['segundo'] == 1 and previa['segundo'] > 1
        reinicia_primero = actual['primer'] == 1 and previa['primer'] > 1
        if reinicia_segundo and not reinicia_primero:
            return 'MDY', "cambio de mes «{}» -> «{}»: el segundo campo vuelve a 1".format(
                texto_previo, texto_actual)
        if reinicia_primero and not reinicia_segundo:
            return 'DMY', "cambio de mes «{}» -> «{}»: el primer campo vuelve a 1".format(
                texto_previo, texto_actual)

    return None, ''


def deducir_orden_fecha(textos, maximo_coherencia=2000):
    """
    Deduce si las fechas de un archivo están en orden día/mes/año (DMY) o mes/día/año (MDY).

    Estrategia, en orden de prioridad:
      1. **Evidencia categórica**: un campo mayor que 12 sólo puede ser un día, lo que resuelve el
         orden sin ambigüedad (p. ej. `25/03/2024` es día/mes y `03/25/2024` es mes/día).
      2. **Coherencia temporal** (cuando todos los registros son ambiguos): se interpreta la serie
         completa con ambas hipótesis y gana la que reproduce un muestreo regular; la hipótesis
         equivocada transforma los cambios de mes en saltos de decenas de días.
      3. **Convención local**: si ambas interpretaciones resultan equivalentes (por ejemplo, datos
         de un solo día), se asume día/mes/año y se advierte para revisión del analista.

    Devuelve (orden, informe). El informe documenta la evidencia utilizada, los votos de cada
    hipótesis y la advertencia correspondiente, para que quede constancia en la consola del IDE y
    en el inventario de archivos procesados.
    """
    estructuras = [e for e in (analizar_estructura_fecha(t) for t in textos) if e is not None]
    if not estructuras:
        raise ValueError("No se reconoce ninguna estructura de fecha en el archivo.")

    # Estructuras de orden inequívoco por construcción (año primero): no hay nada que deducir.
    if all(estructura.get('orden_fijo') for estructura in estructuras):
        orden = estructuras[0]['orden_fijo']
        return orden, {
            'orden': orden,
            'votos_dia_primero': 0,
            'votos_mes_primero': 0,
            'ambiguo': False,
            'evidencia': 'estructura año/mes/día (ISO): el orden de los campos no es ambiguo',
            'advertencia': '',
        }

    # Método directo: observar el cambio de día en la propia serie horaria.
    orden_cambio, detalle_cambio = deducir_orden_por_cambio_de_dia(textos)
    if orden_cambio is not None:
        return orden_cambio, {
            'orden': orden_cambio,
            'votos_dia_primero': 0,
            'votos_mes_primero': 0,
            'ambiguo': False,
            'evidencia': detalle_cambio,
            'advertencia': '',
        }

    orden, votos_dia_primero, votos_mes_primero = sugerir_orden_por_evidencia(estructuras)
    informe = {
        'orden': orden,
        'votos_dia_primero': votos_dia_primero,
        'votos_mes_primero': votos_mes_primero,
        'ambiguo': orden is None,
        'evidencia': '',
        'advertencia': '',
    }

    if orden is not None:
        nombre_orden = 'día/mes/año' if orden == 'DMY' else 'mes/día/año'
        informe['evidencia'] = (
            "evidencia categórica: {} registro(s) con un campo > 12 -> {}".format(
                votos_dia_primero + votos_mes_primero, nombre_orden)
        )
        if votos_dia_primero and votos_mes_primero:
            informe['advertencia'] = (
                "El archivo mezcla registros que sólo pueden ser día/mes ({}) con otros que sólo "
                "pueden ser mes/día ({}). Se aplicó la interpretación mayoritaria y, en cada fila, "
                "la evidencia propia del registro.".format(votos_dia_primero, votos_mes_primero)
            )
        return orden, informe

    estructura = estructuras[0]
    muestra = textos[:maximo_coherencia]
    retrocesos_dmy, regularidad_dmy, _ = medir_coherencia_temporal(muestra, estructura, 'DMY')
    retrocesos_mdy, regularidad_mdy, _ = medir_coherencia_temporal(muestra, estructura, 'MDY')
    clave_dmy = (retrocesos_dmy, -regularidad_dmy)
    clave_mdy = (retrocesos_mdy, -regularidad_mdy)

    informe['retrocesos_dia_primero'] = retrocesos_dmy
    informe['retrocesos_mes_primero'] = retrocesos_mdy
    informe['regularidad_dia_primero'] = round(regularidad_dmy, 4)
    informe['regularidad_mes_primero'] = round(regularidad_mdy, 4)

    detalle = (
        "sin evidencia categórica (día y mes <= 12 en todos los registros): coherencia temporal "
        "-> retrocesos día/mes {} vs mes/día {}, regularidad {:.2f} vs {:.2f}".format(
            retrocesos_dmy, retrocesos_mdy, regularidad_dmy, regularidad_mdy)
    )

    if clave_mdy < clave_dmy:
        orden = 'MDY'
        informe['evidencia'] = detalle + " -> mes/día/año"
    else:
        orden = 'DMY'
        informe['evidencia'] = detalle + " -> día/mes/año"
        if clave_dmy == clave_mdy:
            informe['advertencia'] = (
                "Todos los registros son ambiguos (día y mes <= 12) y ambas interpretaciones "
                "resultan equivalentes; se asumió día/mes/año por convención de la RSA. Verifique "
                "el archivo si proviene de una fuente con formato mes/día."
            )

    informe['orden'] = orden
    informe['ambiguo'] = True
    return orden, informe


def interpretar_fecha(fecha_txt, orden_archivo, formato_referencia):
    """
    Convierte el texto de una fecha en `datetime` aplicando el orden deducido para el archivo y,
    cuando la propia fila aporta evidencia (un campo mayor que 12 sólo puede ser el día), el orden
    que esa fila impone. Devuelve None si el texto no puede interpretarse.
    """
    fecha_txt = str(fecha_txt).strip()
    estructura = analizar_estructura_fecha(fecha_txt)

    if estructura is None:
        formato_fila = formato_referencia
    else:
        orden_fila = orden_archivo
        if estructura.get('orden_fijo'):
            orden_fila = estructura['orden_fijo']
        elif estructura['primer'] > 12 and estructura['segundo'] <= 12:
            orden_fila = 'DMY'
        elif estructura['segundo'] > 12 and estructura['primer'] <= 12:
            orden_fila = 'MDY'
        formato_fila = construir_formato_fecha(estructura, orden_fila)

    try:
        return datetime.strptime(fecha_txt, formato_fila)
    except Exception:
        return None


def normalizar_fechas_consolidadas(filas, informe=None):
    """
    Interpreta las fechas de un archivo ya consolidado (`niveles.csv`) deduciendo su orden día/mes
    con el mismo criterio que los archivos fuente: observar el cambio de día en la serie horaria.

    Es indispensable porque el consolidado se relee y se reescribe en cada ejecución: si se leyera
    con un orden fijo, un archivo escrito en mes/día se invertiría en cada pasada.

    Devuelve (filas_normalizadas, filas_no_interpretadas); ninguna fila se descarta en silencio.
    """
    textos = [str(fila[1]).strip() for fila in filas
              if len(fila) > 1 and str(fila[1]).strip()]
    if not textos:
        if informe is not None:
            informe['error'] = 'el consolidado no contiene marcas de tiempo'
        return [], [list(fila) for fila in filas]

    # Las filas con fecha ilegible no deben impedir la deducción del orden del resto del archivo.
    textos_reconocibles = [texto for texto in textos if analizar_estructura_fecha(texto) is not None]
    if not textos_reconocibles:
        if informe is not None:
            informe['error'] = 'ninguna fecha del consolidado tiene estructura reconocible'
        return [], [list(fila) for fila in filas]

    try:
        orden, informe_orden = deducir_orden_fecha(textos_reconocibles)
    except Exception as error:
        orden, informe_orden = 'DMY', {
            'orden': 'DMY', 'votos_dia_primero': 0, 'votos_mes_primero': 0, 'ambiguo': True,
            'evidencia': 'no fue posible deducir el orden ({})'.format(error),
            'advertencia': 'No se pudo deducir el orden día/mes del consolidado; se asumió '
                           'día/mes/año. Verifique las fechas del archivo.',
        }

    estructura = None
    for texto in textos_reconocibles:
        estructura = analizar_estructura_fecha(texto)
        if estructura is not None:
            break
    if estructura is None:
        if informe is not None:
            informe['error'] = 'ninguna fecha del consolidado tiene estructura reconocible'
        return [], [list(fila) for fila in filas]

    formato_referencia = construir_formato_fecha(estructura, orden)
    if informe is not None:
        informe.update(informe_orden)
        informe['formato'] = formato_referencia

    normalizadas = []
    no_interpretadas = []
    for fila in filas:
        if len(fila) < 3:
            no_interpretadas.append(list(fila))
            continue
        fecha_dt = interpretar_fecha(fila[1], orden, formato_referencia)
        try:
            valor_num = float(str(fila[2]).replace(',', '.'))
        except Exception:
            valor_num = None
        if fecha_dt is None or valor_num is None:
            no_interpretadas.append(list(fila))
            continue
        fila_norm = list(fila)
        fila_norm[1] = fecha_dt
        fila_norm[2] = valor_num
        normalizadas.append(fila_norm)

    return normalizadas, no_interpretadas


def detectar_inicio_datos(filas, columna_fecha=1, maximo_filas=25):
    """
    Localiza el índice de la primera fila que contiene una fecha reconocible en la columna
    indicada, de modo que las cabeceras y metadatos de cada exportación queden fuera del conjunto
    de datos sin descartar registros válidos (el número de líneas de cabecera es variable).
    """
    for indice, fila in enumerate(filas[:maximo_filas]):
        if len(fila) <= columna_fecha:
            continue
        if analizar_estructura_fecha(str(fila[columna_fecha]).strip()):
            return indice
    return None


def detectar_filas_con_orden_invertido(marcas, factor_cadencia=5.0):
    """
    Detecta filas sueltas cuya fecha rompe la cadencia del archivo y que, leídas con el orden de
    campos alterno, encajarían en ella. Es la firma de un registro exportado con el orden
    invertido (p. ej. una fila mes/día dentro de un archivo día/mes).

    `marcas` es una lista de tuplas `(fecha_interpretada, texto_original, orden_usado)` en el orden
    del archivo. La posición esperada de cada fila se deduce de la cadencia modal, de modo que
    también se revisan la primera y la última fila.

    No modifica los datos: devuelve descripciones legibles para que el analista decida.
    """
    if len(marcas) < 3:
        return []

    intervalos = []
    for indice in range(len(marcas) - 1):
        diferencia = (marcas[indice + 1][0] - marcas[indice][0]).total_seconds()
        if diferencia > 0:
            intervalos.append(diferencia)
    if not intervalos:
        return []

    cadencia = max(set(intervalos), key=intervalos.count)
    if cadencia <= 0:
        return []

    sospechosas = []
    for indice, (marca, texto, orden) in enumerate(marcas):
        if indice == 0:
            esperada = marcas[1][0] - timedelta(seconds=cadencia)
        else:
            esperada = marcas[indice - 1][0] + timedelta(seconds=cadencia)

        desvio_actual = abs((marca - esperada).total_seconds())
        if desvio_actual <= factor_cadencia * cadencia:
            continue

        estructura = analizar_estructura_fecha(texto)
        if estructura is None or estructura.get('orden_fijo'):
            continue
        # Si la evidencia categórica ya fijó el orden, el desvío es un hueco real, no una inversión.
        if estructura['primer'] > 12 or estructura['segundo'] > 12:
            continue

        orden_alterno = 'MDY' if orden == 'DMY' else 'DMY'
        try:
            candidata = datetime.strptime(texto, construir_formato_fecha(estructura, orden_alterno))
        except Exception:
            continue

        if abs((candidata - esperada).total_seconds()) <= cadencia:
            sospechosas.append(
                "{}: leída como {} ({}) se desvía {:.0f} min de la cadencia; con el orden alterno "
                "sería {}, que encaja en la secuencia".format(
                    texto,
                    marca.strftime('%d/%m/%Y %H:%M:%S'), orden,
                    desvio_actual / 60.0,
                    candidata.strftime('%d/%m/%Y %H:%M:%S'))
            )
    return sospechosas


def calcular_paso_optimo(rango, divisiones_deseadas=6):
    """
    Calcula un paso representativo y estético (1, 2, 5 o 10 x 10^k) para graduar un eje.
    """
    if rango <= 0:
        return 1.0
    paso_bruto = rango / divisiones_deseadas
    potencia = 10 ** math.floor(math.log10(paso_bruto))
    fraccion = paso_bruto / potencia
    if fraccion <= 1.5:
        multiplicador = 1.0
    elif fraccion <= 3.0:
        multiplicador = 2.0
    elif fraccion <= 4.5:
        multiplicador = 4.0
    elif fraccion <= 7.5:
        multiplicador = 5.0
    else:
        multiplicador = 10.0
    return potencia * multiplicador


def calcular_ticks_eje_y(y0, y1, divisiones_deseadas=4):
    """
    Calcula los niveles o cotas de las líneas horizontales principales entre y0 e y1.
    """
    rango = y1 - y0
    if rango <= 0:
        return [y0, y0 + 1.0], 1.0
    paso = calcular_paso_optimo(rango, divisiones_deseadas)
    num_div = round(rango / paso)
    if abs(rango - num_div * paso) < 1e-4:
        ticks = [round(y0 + i * paso, 4) for i in range(num_div + 1)]
    else:
        primer_tick = math.ceil(y0 / paso) * paso
        ticks = []
        t = primer_tick
        while t <= y1 + 1e-5:
            ticks.append(round(t, 4))
            t += paso
        if not ticks or ticks[0] > y0:
            ticks.insert(0, round(y0, 4))
        if ticks[-1] < y1:
            ticks.append(round(y1, 4))
    return ticks, paso



def identificar_presa_hoja(nombre_hoja, cabeceras, primer_tag=""):
    """
    Identifica el nombre canónico de la presa (para subcarpeta y prefijo
    `Niveles<Presa>_desde_...csv`) y su título descriptivo a partir del nombre
    de la hoja Excel, las filas de cabecera y el primer `tagName`.
    """
    textos = [str(nombre_hoja or ""), str(primer_tag or "")]
    for fila in (cabeceras or []):
        if isinstance(fila, (list, tuple)):
            textos.extend(str(c or "") for c in fila)
        else:
            textos.append(str(fila or ""))
    combinado = " ".join(textos).lower()

    if "chanlud" in combinado or "chacz" in combinado:
        return ("Chanlud", "REPRESA CHANLUD")
    if "labrado" in combinado or "labcz" in combinado:
        return ("Labrado", "REPRESA EL LABRADO")

    # Respaldo extensible para futuras presas
    limpio = re.sub(r"^(niveles?|represa|embalse|presa)[\s_\-]*", "", str(nombre_hoja or "").strip(), flags=re.IGNORECASE)
    limpio = re.sub(r"[^A-Za-z0-9]", "", limpio)
    nombre_presa = limpio.capitalize() if limpio else "Embalse"
    return (nombre_presa, f"REPRESA {nombre_presa.upper()}")


def leer_excel_niveles_embalses(ruta_xlsx):
    """
    Lee directamente un archivo Excel (.xlsx / .xlsm) de niveles de embalses
    (ej. ELECAUSTRO con hojas NivelChanlud / NivelLabrado), identifica cada presa,
    normaliza sus fechas usando el mismo motor deductor del módulo y retorna una
    lista de diccionarios listos para graficar, respaldar e integrar.
    """
    if openpyxl is None:
        raise RuntimeError("No está instalada la librería 'openpyxl' en este entorno Python.")
    if not ruta_xlsx or not os.path.isfile(ruta_xlsx):
        raise FileNotFoundError(f"No se encontró el archivo Excel: {ruta_xlsx}")

    wb = openpyxl.load_workbook(ruta_xlsx, data_only=True, read_only=True)
    resultados = []
    try:
        for nombre_hoja in wb.sheetnames:
            ws = wb[nombre_hoja]
            filas_raw = []
            for row in ws.iter_rows(values_only=True):
                if row and any(c is not None and str(c).strip() != "" for c in row):
                    filas_raw.append(list(row))

            if len(filas_raw) < 2:
                continue

            # Detectar columna inicial útil (en ELECAUSTRO la col. A suele venir vacía)
            col_inicio = 0
            fila_tag_idx = None
            for idx_f, fila in enumerate(filas_raw[:15]):
                for idx_c, cel in enumerate(fila):
                    if isinstance(cel, str) and cel.strip().lower() in ("tagname", "tag", "estacion", "sensor"):
                        col_inicio = idx_c
                        fila_tag_idx = idx_f
                        break
                if fila_tag_idx is not None:
                    break

            if fila_tag_idx is None:
                # Buscar primera fila con >= 3 celdas no vacías
                for fila in filas_raw[:15]:
                    no_vacias = [i for i, c in enumerate(fila) if c is not None and str(c).strip() != ""]
                    if len(no_vacias) >= 3:
                        col_inicio = no_vacias[0]
                        break

            # Recortar todas las filas desde col_inicio (3 columnas: tag, fecha, nivel)
            filas_rec = []
            for fila in filas_raw:
                sub = list(fila[col_inicio:col_inicio + 3])
                while len(sub) < 3:
                    sub.append(None)
                filas_rec.append(sub)

            inicio_datos = (fila_tag_idx + 1) if fila_tag_idx is not None else 0
            if fila_tag_idx is None:
                # Detectar primera fila cuya col 1 sea datetime o fecha texto reconocible
                for idx_f, fila in enumerate(filas_rec[:25]):
                    val_f = fila[1]
                    if isinstance(val_f, datetime):
                        inicio_datos = idx_f
                        break
                    if val_f is not None and analizar_estructura_fecha(str(val_f)):
                        inicio_datos = idx_f
                        break

            cabeceras_raw = filas_rec[:inicio_datos]
            cuerpo = filas_rec[inicio_datos:]
            if not cuerpo:
                continue

            # Separar si las fechas vienen como datetime nativos de Excel o como texto
            hay_textos_fecha = any(
                (f[1] is not None) and (not isinstance(f[1], datetime)) and str(f[1]).strip() != ""
                for f in cuerpo
            )
            orden_archivo = 'DMY'
            formato_ref = 'Excel datetime'
            evidencia = 'Celdas de fecha nativas de Excel'
            if hay_textos_fecha:
                textos_f = [str(f[1]).strip() for f in cuerpo if f[1] is not None and not isinstance(f[1], datetime)]
                orden_ded, inf_ded = deducir_orden_fecha(textos_f)
                orden_archivo = orden_ded or 'DMY'
                primera_est = next((analizar_estructura_fecha(t) for t in textos_f if analizar_estructura_fecha(t)), None)
                formato_ref = (
                    construir_formato_fecha(primera_est, orden_archivo)
                    if primera_est is not None else '%d/%m/%Y %H:%M:%S'
                )
                evidencia = inf_ded.get('evidencia', '') if isinstance(inf_ded, dict) else ''

            filas_dt = []
            descartadas = 0
            primer_tag = ""
            for fila in cuerpo:
                tag_txt = str(fila[0]).strip() if fila[0] is not None else ""
                fecha_raw = fila[1]
                nivel_raw = fila[2]
                if not tag_txt or fecha_raw is None or nivel_raw is None:
                    descartadas += 1
                    continue

                if isinstance(fecha_raw, datetime):
                    dt = fecha_raw.replace(microsecond=0)
                else:
                    dt = interpretar_fecha(str(fecha_raw).strip(), orden_archivo, formato_ref)
                    if dt is None:
                        descartadas += 1
                        continue

                try:
                    nivel_val = float(str(nivel_raw).strip().replace(",", "."))
                    if math.isnan(nivel_val) or math.isinf(nivel_val):
                        descartadas += 1
                        continue
                except ValueError:
                    descartadas += 1
                    continue

                if not primer_tag:
                    primer_tag = tag_txt
                filas_dt.append([tag_txt, dt, nivel_val])

            if not filas_dt:
                continue

            filas_dt.sort(key=lambda x: x[1])
            fecha_min = filas_dt[0][1]
            fecha_max = filas_dt[-1][1]
            nombre_presa, titulo_presa = identificar_presa_hoja(nombre_hoja, cabeceras_raw, primer_tag)

            # Conservar primera línea de complejo hidroeléctrico si venía en el Excel
            linea_complejo = "COMPLEJO HIDROELECTRICO MACHANGARA"
            for cab in cabeceras_raw:
                txt0 = str(cab[0] or "").strip()
                if txt0 and "complejo" in txt0.lower():
                    linea_complejo = txt0
                    break

            cabeceras_csv = [
                [linea_complejo, "", ""],
                [titulo_presa, "", ""],
                ["tagName", "timeStr", "average"],
            ]
            nombre_csv = (
                f"Niveles{nombre_presa}_desde_"
                f"{fecha_min.strftime('%d_%m_%Y')}_a_{fecha_max.strftime('%d_%m_%Y')}.csv"
            )

            resultados.append({
                'presa': nombre_presa,
                'titulo_presa': titulo_presa,
                'hoja': nombre_hoja,
                'nombre_csv': nombre_csv,
                'cabeceras_csv': cabeceras_csv,
                'filas_dt': filas_dt,
                'fecha_min': fecha_min,
                'fecha_max': fecha_max,
                'formato_fecha': formato_ref,
                'evidencia': evidencia,
                'descartadas': descartadas,
            })
    finally:
        wb.close()

    return resultados


class ProcesadorNiveles(QWidget):
    """
    Procesador y consolidador de registros de nivel de embalses (Chanlud, Labrado):
    - Deduce el formato de fecha de cada archivo por evidencia estructural y coherencia temporal.
    - Normaliza fechas al estándar canónico (dd/mm/AAAA HH:MM:SS) y valores numéricos.
    - Resuelve duplicados temporales por coherencia con vecinos.
    - Filtra valores atípicos (outliers) por cota física de variación e interpolación lineal.
    - Permite seccionar temporal y verticalmente la serie y exportar a DXF.
    """

    def __init__(self):
        super().__init__()
        self.directorio_actual = ""
        self.niveles_consolidados = []
        self.datos_excel_pendientes = []
        self.ruta_excel_actual = ""
        self.inicializar_interfaz()

    def inicializar_interfaz(self):
        layout = QVBoxLayout()

        # --- Grupo 1: Importación Directa desde Excel (.xlsx) ---
        grupo_excel = QGroupBox("1. Importación Directa desde Excel (.xlsx — Chanlud / Labrado)")
        layout_excel = QVBoxLayout()

        fila_dest_excel = QHBoxLayout()
        fila_dest_excel.addWidget(QLabel("<b>Carpeta respaldo CSV:</b>"))
        self.txt_dir_respaldo_excel = QLineEdit(DIRECTORIO_RESPALDO_NIVELES_DEFECTO)
        fila_dest_excel.addWidget(self.txt_dir_respaldo_excel, 1)
        self.boton_dir_respaldo_excel = QPushButton("Examinar...")
        self.boton_dir_respaldo_excel.clicked.connect(self.seleccionar_directorio_respaldo_excel)
        fila_dest_excel.addWidget(self.boton_dir_respaldo_excel)
        layout_excel.addLayout(fila_dest_excel)

        fila_botones_excel = QHBoxLayout()
        self.boton_leer_excel = QPushButton("Leer Excel (.xlsx) y Graficar")
        self.boton_leer_excel.setStyleSheet("font-weight: bold;")
        self.boton_leer_excel.clicked.connect(self.seleccionar_y_leer_excel)
        fila_botones_excel.addWidget(self.boton_leer_excel)

        self.boton_respaldar_excel = QPushButton("Respaldar CSV e Integrar en niveles.csv")
        self.boton_respaldar_excel.setEnabled(False)
        self.boton_respaldar_excel.setStyleSheet("font-weight: bold; background-color: #2E7D32; color: white;")
        self.boton_respaldar_excel.clicked.connect(self.respaldar_e_integrar_excel)
        fila_botones_excel.addWidget(self.boton_respaldar_excel)
        layout_excel.addLayout(fila_botones_excel)

        self.label_resumen_excel = QLabel(
            "Seleccione un archivo Excel (.xlsx) de ELECAUSTRO para identificar presas, graficar y decidir si respalda."
        )
        self.label_resumen_excel.setWordWrap(True)
        layout_excel.addWidget(self.label_resumen_excel)

        grupo_excel.setLayout(layout_excel)
        layout.addWidget(grupo_excel)

        # --- Grupo 2: Directorio y Consolidación ---
        grupo_consolidacion = QGroupBox("2. Directorio y Consolidación de CSVs")
        layout_cons = QVBoxLayout()

        self.label_directorio = QLabel("<b>Directorio de trabajo:</b> (No seleccionado)")
        self.label_directorio.setWordWrap(True)
        layout_cons.addWidget(self.label_directorio)

        self.label_estado = QLabel("Selecciona el directorio con los archivos CSV de niveles de embalse.")
        self.label_estado.setWordWrap(True)
        layout_cons.addWidget(self.label_estado)

        fila_botones_cons = QHBoxLayout()
        self.boton_seleccionar = QPushButton("Seleccionar Directorio y Consolidar")
        self.boton_seleccionar.clicked.connect(self.seleccionar_directorio)
        fila_botones_cons.addWidget(self.boton_seleccionar)

        self.boton_editar_grafico = QPushButton("Abrir Gráfico Interactivo (Eliminar Puntos)")
        self.boton_editar_grafico.clicked.connect(self.abrir_editor_grafico_actual)
        fila_botones_cons.addWidget(self.boton_editar_grafico)
        layout_cons.addLayout(fila_botones_cons)

        grupo_consolidacion.setLayout(layout_cons)
        layout.addWidget(grupo_consolidacion)

        # --- Grupo 3: Seccionar Niveles y Exportación DXF ---
        grupo_corte = QGroupBox("3. Seccionar Niveles del Embalse / Exportación DXF")
        layout_corte = QGridLayout()

        # Widgets de selección temporal
        layout_corte.addWidget(QLabel("<b>Fecha Inicio Corte:</b>"), 0, 0)
        self.fecha_inicio_corte = QDateTimeEdit()
        self.fecha_inicio_corte.setCalendarPopup(True)
        self.fecha_inicio_corte.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.fecha_inicio_corte.setDateTime(QDateTime.currentDateTime().addDays(-30))
        layout_corte.addWidget(self.fecha_inicio_corte, 0, 1)

        layout_corte.addWidget(QLabel("<b>Fecha Fin Corte:</b>"), 0, 2)
        self.fecha_fin_corte = QDateTimeEdit()
        self.fecha_fin_corte.setCalendarPopup(True)
        self.fecha_fin_corte.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.fecha_fin_corte.setDateTime(QDateTime.currentDateTime())
        layout_corte.addWidget(self.fecha_fin_corte, 0, 3)

        # Widgets de límites verticales del marco
        layout_corte.addWidget(QLabel("<b>Nivel Mín. Marco [m]:</b>"), 1, 0)
        self.nivel_min_corte = QDoubleSpinBox()
        self.nivel_min_corte.setRange(-1000.0, 10000.0)
        self.nivel_min_corte.setDecimals(2)
        self.nivel_min_corte.setSingleStep(0.5)
        self.nivel_min_corte.setValue(0.0)
        layout_corte.addWidget(self.nivel_min_corte, 1, 1)

        layout_corte.addWidget(QLabel("<b>Nivel Máx. Marco [m]:</b>"), 1, 2)
        self.nivel_max_corte = QDoubleSpinBox()
        self.nivel_max_corte.setRange(-1000.0, 10000.0)
        self.nivel_max_corte.setDecimals(2)
        self.nivel_max_corte.setSingleStep(0.5)
        self.nivel_max_corte.setValue(50.0)
        layout_corte.addWidget(self.nivel_max_corte, 1, 3)

        # Botones de acción del corte
        layout_botones_corte = QHBoxLayout()
        self.boton_previsualizar = QPushButton("Previsualizar Gráfico del Corte")
        self.boton_previsualizar.clicked.connect(self.previsualizar_corte)
        layout_botones_corte.addWidget(self.boton_previsualizar)

        self.boton_generar_dxf = QPushButton("Generar Gráfico DXF")
        self.boton_generar_dxf.clicked.connect(self.generar_dxf_corte)
        layout_botones_corte.addWidget(self.boton_generar_dxf)

        layout_corte.addLayout(layout_botones_corte, 2, 0, 1, 4)
        grupo_corte.setLayout(layout_corte)
        layout.addWidget(grupo_corte)

        # Botón Salir
        layout_abajo = QHBoxLayout()
        layout_abajo.addStretch()
        self.boton_salir = QPushButton("Salir")
        self.boton_salir.clicked.connect(self.close)
        layout_abajo.addWidget(self.boton_salir)
        layout.addLayout(layout_abajo)

        self.setLayout(layout)
        self.setWindowTitle("Procesador y Seccionador de Niveles de Embalse - RSA")
        self.resize(700, 460)

    def seleccionar_directorio_respaldo_excel(self):
        dir_ini = self.txt_dir_respaldo_excel.text().strip()
        if not os.path.isdir(dir_ini):
            dir_ini = ""
        d = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta raíz 'niveles csv'", dir_ini)
        if d:
            self.txt_dir_respaldo_excel.setText(os.path.normpath(d))

    def _archivo_ya_integrado(self, dir_presa, nombre_csv):
        """Retorna True si `nombre_csv` ya figura en `<dir_presa>/archivos.csv`."""
        ruta_arch = os.path.join(dir_presa, 'archivos.csv')
        if not os.path.isfile(ruta_arch):
            return False
        filas = lectura_archivo(ruta_arch) or []
        objetivo = str(nombre_csv).strip().lower()
        for fila in filas:
            if fila and str(fila[0]).strip().lower() == objetivo:
                return True
        return False

    def seleccionar_y_leer_excel(self):
        dir_ini = self.txt_dir_respaldo_excel.text().strip()
        if os.path.isdir(dir_ini):
            dir_ini = os.path.dirname(dir_ini)
        else:
            dir_ini = ""

        ruta_xlsx, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar archivo Excel de niveles de embalses",
            dir_ini,
            "Archivos Excel (*.xlsx *.xlsm);;Todos los archivos (*.*)",
        )
        if not ruta_xlsx:
            return

        self.label_resumen_excel.setText("Leyendo archivo Excel y analizando hojas...")
        self.boton_respaldar_excel.setEnabled(False)
        QApplication.processEvents()

        try:
            datos_presas = leer_excel_niveles_embalses(ruta_xlsx)
        except Exception as exc:
            self.datos_excel_pendientes = []
            self.ruta_excel_actual = ""
            self.label_resumen_excel.setText(f"Error al leer Excel: {exc}")
            QMessageBox.critical(self, "Error al leer Excel", f"No se pudo leer el archivo Excel:\n\n{exc}")
            return

        if not datos_presas:
            self.datos_excel_pendientes = []
            self.ruta_excel_actual = ""
            self.label_resumen_excel.setText("No se encontraron hojas con datos válidos de niveles en el Excel.")
            QMessageBox.warning(self, "Sin datos", "El archivo Excel no contiene hojas con registros válidos de niveles.")
            return

        raiz_respaldo = self.txt_dir_respaldo_excel.text().strip()
        pendientes_nuevos = 0
        for info in datos_presas:
            dir_presa = os.path.join(raiz_respaldo, info['presa']) if raiz_respaldo else ""
            ya_int = bool(dir_presa and self._archivo_ya_integrado(dir_presa, info['nombre_csv']))
            info['ya_integrado'] = ya_int
            if not ya_int:
                pendientes_nuevos += 1

        self.datos_excel_pendientes = datos_presas
        self.ruta_excel_actual = ruta_xlsx
        self.boton_respaldar_excel.setEnabled(True)

        if pendientes_nuevos == 0:
            # Todas las presas de este Excel ya están integradas: solo cargar sin modificar nada
            self.boton_respaldar_excel.setText("Ya integrado — Cargar niveles.csv")
            for info in datos_presas:
                dir_presa = os.path.join(raiz_respaldo, info['presa'])
                ruta_niv = os.path.join(dir_presa, 'niveles.csv')
                if os.path.isfile(ruta_niv):
                    self.directorio_actual = dir_presa
                    self.label_directorio.setText(f"<b>Directorio de trabajo:</b> {dir_presa}")
                    self.cargar_niveles_desde_csv(ruta_niv)
            self.label_estado.setText("Archivo Excel ya integrado previamente: serie cargada sin modificaciones.")
        else:
            self.boton_respaldar_excel.setText("Respaldar CSV e Integrar en niveles.csv")

        lineas_resumen = [f"<b>Excel leído:</b> {os.path.basename(ruta_xlsx)}"]
        for info in datos_presas:
            estado_tag = (
                "<span style='color:#2E7D32;'><b>[Ya integrado]</b></span>"
                if info.get('ya_integrado')
                else "<span style='color:#1565C0;'><b>[Nuevo]</b></span>"
            )
            lineas_resumen.append(
                f"• <b>{info['presa']}</b> {estado_tag} (hoja '{info['hoja']}'): "
                f"{len(info['filas_dt'])} registros | "
                f"{info['fecha_min'].strftime('%d/%m/%Y %H:%M')} a {info['fecha_max'].strftime('%d/%m/%Y %H:%M')} | "
                f"CSV: <code>{info['nombre_csv']}</code>"
            )
        self.label_resumen_excel.setText("<br>".join(lineas_resumen))
        self.graficar_preview_excel(datos_presas, os.path.basename(ruta_xlsx))

    def graficar_preview_excel(self, datos_presas, nombre_excel):
        n = len(datos_presas)
        if n == 0:
            return
        fig, ejes = plt.subplots(n, 1, figsize=(11, 3.8 * n), sharex=False)
        if n == 1:
            ejes = [ejes]

        colores = ['#1565C0', '#2E7D32', '#6A1B9A', '#D84315']
        for idx, (ax, info) in enumerate(zip(ejes, datos_presas)):
            fechas = [f[1] for f in info['filas_dt']]
            valores = [f[2] for f in info['filas_dt']]
            ax.plot(fechas, valores, linestyle='-', linewidth=1.3, color=colores[idx % len(colores)])
            ax.set_title(
                f"{info['titulo_presa']} ({info['presa']}) — "
                f"{info['fecha_min'].strftime('%d/%m/%Y')} a {info['fecha_max'].strftime('%d/%m/%Y')} "
                f"({len(valores)} lecturas)",
                fontsize=10,
                fontweight='bold',
            )
            ax.set_ylabel("Nivel [m]")
            ax.grid(True, linestyle='--', alpha=0.6)
            ax.xaxis.set_major_formatter(DateFormatter("%d/%m/%Y"))
            for lbl in ax.get_xticklabels():
                lbl.set_rotation(30)
                lbl.set_ha('right')

        fig.suptitle(f"Previsualización Excel: {nombre_excel}", fontsize=11, fontweight='bold')
        fig.tight_layout()
        plt.show()

    def respaldar_e_integrar_excel(self):
        if not self.datos_excel_pendientes:
            QMessageBox.warning(self, "Sin datos de Excel", "Primero lea un archivo Excel (.xlsx).")
            return

        raiz_respaldo = self.txt_dir_respaldo_excel.text().strip()
        if not raiz_respaldo:
            QMessageBox.warning(self, "Carpeta requerida", "Indique la carpeta raíz de respaldo 'niveles csv'.")
            return

        # Filtrar presas cuyo CSV aún NO esté integrado en archivos.csv
        presas_nuevas = []
        presas_existentes = []
        for info in self.datos_excel_pendientes:
            dir_presa = os.path.join(raiz_respaldo, info['presa'])
            if self._archivo_ya_integrado(dir_presa, info['nombre_csv']):
                presas_existentes.append((info, dir_presa))
            else:
                presas_nuevas.append((info, dir_presa))

        if not presas_nuevas:
            # Ya estaba todo integrado: solo cargar sin modificar nada
            for _info, dir_presa in presas_existentes:
                ruta_niv = os.path.join(dir_presa, 'niveles.csv')
                if os.path.isfile(ruta_niv):
                    self.directorio_actual = dir_presa
                    self.label_directorio.setText(f"<b>Directorio de trabajo:</b> {dir_presa}")
                    self.cargar_niveles_desde_csv(ruta_niv)
            self.label_estado.setText(
                f"Todos los archivos del Excel ya estaban integrados. Serie cargada ({len(self.niveles_consolidados)} registros)."
            )
            QMessageBox.information(
                self,
                "Ya integrado",
                "Todos los archivos de este Excel ya figuran en archivos.csv.\n"
                "Se cargó únicamente el niveles.csv existente sin modificar ningún archivo.",
            )
            return

        # Ventana emergente de confirmación explícita mostrando todas las rutas exactas
        detalle_lineas = []
        for info, dir_presa in presas_nuevas:
            ruta_csv = os.path.join(dir_presa, info['nombre_csv'])
            detalle_lineas.append(
                f"• {info['presa']} ({len(info['filas_dt'])} registros) [NUEVO]:\n"
                f"    Respaldo: {ruta_csv}\n"
                f"    Integrar en: {os.path.join(dir_presa, 'niveles.csv')}\n"
                f"    Registrar en: {os.path.join(dir_presa, 'archivos.csv')}"
            )
        for info, _dir_presa in presas_existentes:
            detalle_lineas.append(f"• {info['presa']}: {info['nombre_csv']} (ya integrado — se omitirá)")

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle("Confirmar respaldo e integración de niveles")
        msg.setText(
            f"Se respaldarán los CSV nuevos desde '{os.path.basename(self.ruta_excel_actual)}' "
            f"y se integrarán en los archivos maestros niveles.csv y archivos.csv:"
        )
        msg.setInformativeText("\n\n".join(detalle_lineas) + "\n\n¿Desea continuar?")
        btn_si = msg.addButton("Sí, respaldar e integrar", QMessageBox.AcceptRole)
        btn_no = msg.addButton("Cancelar", QMessageBox.RejectRole)
        msg.setDefaultButton(btn_no)
        msg.exec_()
        if msg.clickedButton() != btn_si:
            return

        resumen_ok = []
        errores = []
        ultimo_dir_presa = ""
        for info, dir_presa in presas_nuevas:
            try:
                os.makedirs(dir_presa, exist_ok=True)
                ruta_csv_respaldo = os.path.join(dir_presa, info['nombre_csv'])

                # Guardar respaldo CSV con las 3 cabeceras estándar y formato dd/mm/AAAA HH:MM:SS
                filas_salida = list(info['cabeceras_csv'])
                for tag_txt, dt_val, nivel_val in info['filas_dt']:
                    filas_salida.append([
                        tag_txt,
                        dt_val.strftime("%d/%m/%Y %H:%M:%S"),
                        f"{float(nivel_val):.6f}".rstrip('0').rstrip('.'),
                    ])
                escritura_archivo(ruta_csv_respaldo, filas_salida)

                # Reutilizar la consolidación oficial: integra en niveles.csv y registra en archivos.csv
                self.directorio_actual = dir_presa
                self.label_directorio.setText(f"<b>Directorio de trabajo:</b> {dir_presa}")
                self.procesar_archivos(dir_presa, mostrar_grafico=False)
                ultimo_dir_presa = dir_presa
                resumen_ok.append(
                    f"✓ {info['presa']}: {info['nombre_csv']} respaldado e integrado "
                    f"({len(self.niveles_consolidados)} registros totales en niveles.csv)"
                )
            except Exception as exc:
                errores.append(f"✗ {info['presa']}: {exc}")

        texto_final = "\n".join(resumen_ok + errores)
        if errores:
            QMessageBox.warning(self, "Respaldo finalizado con avisos", texto_final)
        else:
            self.label_estado.setText(
                f"Excel respaldado e integrado correctamente ({len(resumen_ok)} presa(s))."
            )
            QMessageBox.information(self, "Respaldo e integración completados", texto_final)
            if ultimo_dir_presa:
                self.actualizar_controles_corte()

    def seleccionar_directorio(self):
        directorio = QFileDialog.getExistingDirectory(self, "Seleccionar Directorio con Archivos CSV")
        if directorio:
            self.directorio_actual = directorio
            self.label_directorio.setText(f"<b>Directorio de trabajo:</b> {directorio}")
            ruta_csv_existente = os.path.join(directorio, "niveles.csv")
            if os.path.isfile(ruta_csv_existente):
                self.cargar_niveles_desde_csv(ruta_csv_existente)
            self.label_estado.setText("Procesando archivos...")
            QApplication.processEvents()
            self.procesar_archivos(directorio)

    def determinar_formato_fecha(self, fechas, informe=None):
        """
        Determina el formato de fecha de un archivo evaluando sus registros.

        A diferencia de la versión anterior —que probaba una lista fija de formatos con día/mes en
        primer lugar y podía aceptar como válido un archivo mes/día ambiguo, invirtiendo día y mes
        en silencio—, aquí se deduce la estructura real de cada marca de tiempo y el orden día/mes
        se resuelve con evidencia (véase `deducir_orden_fecha`).

        Devuelve la cadena de formato `strptime` del archivo y, si se recibe `informe`, lo completa
        con el orden deducido, la evidencia utilizada y la advertencia correspondiente.
        """
        textos = [str(fecha).strip() for fecha in fechas if str(fecha).strip()]
        if not textos:
            raise ValueError("No se recibieron fechas para determinar el formato del archivo.")

        orden, informe_orden = deducir_orden_fecha(textos)

        estructura = None
        for texto in textos:
            estructura = analizar_estructura_fecha(texto)
            if estructura is not None:
                break
        if estructura is None:
            raise ValueError("Formato de fecha no reconocido en la muestra de datos del archivo.")

        formato = construir_formato_fecha(estructura, orden)
        if informe is not None:
            informe.update(informe_orden)
            informe['formato'] = formato
        return formato

    def leer_csv_con_formato_por_archivo(self, ruta_csv, informe=None):
        """
        Lee un archivo CSV individual, determina su formato de fecha propio y retorna las filas
        normalizadas con fecha (datetime) y valor (float).

        El inicio de los datos se localiza por la primera fila con fecha reconocible, no por un
        número fijo de líneas de cabecera, de modo que ningún registro se pierda ni se confunda con
        metadatos. Cada fila se interpreta con la evidencia disponible: si uno de sus campos supera
        12, ese campo es el día; si la fila es ambigua, se aplica el orden deducido para el archivo.
        """
        datos_crudos = lectura_archivo(ruta_csv)
        if not datos_crudos:
            if informe is not None:
                informe['error'] = 'archivo vacío o ilegible'
            return []

        inicio = detectar_inicio_datos(datos_crudos, columna_fecha=1)
        if inicio is None:
            if informe is not None:
                informe['error'] = 'ninguna fila presenta una fecha reconocible en la columna 2'
            return []

        filas_datos = datos_crudos[inicio:]
        textos_fecha = [str(fila[1]).strip() for fila in filas_datos
                        if len(fila) > 1 and str(fila[1]).strip()]
        if not textos_fecha:
            if informe is not None:
                informe['error'] = 'las filas de datos no contienen marcas de tiempo'
            return []

        formato_archivo = self.determinar_formato_fecha(textos_fecha, informe)
        orden_archivo = informe.get('orden', 'DMY') if informe is not None else 'DMY'

        normalizadas = []
        descartadas = []
        marcas_interpretadas = []
        for fila in filas_datos:
            if len(fila) < 3:
                descartadas.append(list(fila))
                continue

            fecha_txt = str(fila[1]).strip()
            valor_txt = str(fila[2]).strip()
            if not fecha_txt:
                descartadas.append(list(fila))
                continue

            fecha_dt = interpretar_fecha(fecha_txt, orden_archivo, formato_archivo)
            valor_num = None
            try:
                valor_num = float(valor_txt.replace(',', '.'))
            except Exception:
                valor_num = None

            if fecha_dt is None or valor_num is None:
                print(f"Advertencia: No se pudo parsear fila en {os.path.basename(ruta_csv)}: {fila}")
                descartadas.append(list(fila))
                continue

            fila_out = list(fila)
            fila_out[1] = fecha_dt
            fila_out[2] = valor_num
            normalizadas.append(fila_out)
            marcas_interpretadas.append((fecha_dt, fecha_txt, orden_archivo))

        filas_sospechosas = detectar_filas_con_orden_invertido(marcas_interpretadas)
        for descripcion in filas_sospechosas:
            print(f"[AVISO] {os.path.basename(ruta_csv)}: posible orden de fecha invertido -> {descripcion}")

        if informe is not None:
            informe['registros'] = len(normalizadas)
            informe['descartadas'] = len(descartadas)
            informe['fila_inicio_datos'] = inicio
            informe['filas_sospechosas'] = filas_sospechosas
            if filas_sospechosas:
                aviso_previo = informe.get('advertencia', '')
                informe['advertencia'] = (
                    (aviso_previo + ' ') if aviso_previo else ''
                ) + "{} fila(s) con posible orden de fecha invertido: {}".format(
                    len(filas_sospechosas), filas_sospechosas[0]
                )

        return normalizadas

    def depurar_por_vecindad(self, filas, max_delta_por_hora=0.30,
                             umbral_abs_interpolacion=0.25,
                             factor_relativo_vecinos=3.0):
        """
        1) Resuelve duplicados por timestamp eligiendo el candidato más coherente con vecinos.
        2) Elimina valores atípicos locales (outliers) basados en:
           - Cota física de variación por hora (max_delta_por_hora en m/h).
           - Desviación respecto a interpolación lineal entre vecinos contiguos.
           - Desviación relativa respecto a un único vecino disponible.
        """
        from statistics import median

        if not filas:
            return []

        filas_ordenadas = sorted(filas, key=lambda x: x[1])
        grupos = {}
        for fila in filas_ordenadas:
            grupos.setdefault(fila[1], []).append(fila)
        tiempos = sorted(grupos.keys())

        prelim = {t: median(float(f[2]) for f in grupos[t]) for t in tiempos}

        elegidos = {}
        ultimo_valor_elegido = None
        for i, t in enumerate(tiempos):
            candidatos = grupos[t]
            v_prev = ultimo_valor_elegido
            v_sig = prelim[tiempos[i+1]] if i + 1 < len(tiempos) else None

            if len(candidatos) == 1:
                fila_ok = candidatos[0]
            else:
                mejor, mejor_costo = None, float('inf')
                for fila in candidatos:
                    v = float(fila[2])
                    costo = 0.0
                    if v_prev is not None:
                        costo += abs(v - v_prev)
                    if v_sig is not None:
                        costo += abs(v - v_sig)
                    if v_prev is None and v_sig is None:
                        costo += abs(v - prelim[t])
                    if costo < mejor_costo:
                        mejor_costo, mejor = costo, fila
                fila_ok = mejor

            elegidos[t] = fila_ok
            ultimo_valor_elegido = float(fila_ok[2])

        base = [elegidos[t] for t in tiempos]

        def horas_entre(t1, t2):
            return abs((t2 - t1).total_seconds()) / 3600.0

        depurada = []
        n = len(base)
        for i, fila in enumerate(base):
            t = fila[1]
            v = float(fila[2])

            j_prev = i - 1
            while j_prev >= 0 and base[j_prev] is None:
                j_prev -= 1
            j_sig = i + 1
            while j_sig < n and base[j_sig] is None:
                j_sig += 1

            tiene_prev = (j_prev >= 0)
            tiene_sig = (j_sig < n)

            descartar = False

            if max_delta_por_hora is not None:
                if tiene_prev:
                    dt_h = horas_entre(base[j_prev][1], t)
                    if dt_h > 0:
                        if abs((v - float(base[j_prev][2])) / dt_h) > max_delta_por_hora:
                            descartar = True
                if not descartar and tiene_sig:
                    dt_h = horas_entre(t, base[j_sig][1])
                    if dt_h > 0:
                        if abs((float(base[j_sig][2]) - v) / dt_h) > max_delta_por_hora:
                            descartar = True

            if not descartar and tiene_prev and tiene_sig:
                t_prev, v_prev = base[j_prev][1], float(base[j_prev][2])
                t_sig, v_sig = base[j_sig][1], float(base[j_sig][2])
                dt_total = (t_sig - t_prev).total_seconds()
                if dt_total > 0:
                    alfa = (t - t_prev).total_seconds() / dt_total
                    v_interp = v_prev + alfa * (v_sig - v_prev)
                    if abs(v - v_interp) > umbral_abs_interpolacion:
                        descartar = True

            if not descartar and (tiene_prev ^ tiene_sig):
                v_vecino = float(base[j_prev][2]) if tiene_prev else float(base[j_sig][2])
                diff_tipica = abs(v_vecino - prelim[t]) if t in prelim else abs(v - v_vecino)
                if diff_tipica == 0:
                    diff_tipica = 1e-9
                if abs(v - v_vecino) > factor_relativo_vecinos * diff_tipica:
                    descartar = True

            if not descartar:
                depurada.append(fila)

        return depurada

    def procesar_archivos(self, directorio, mostrar_grafico=True):
        archivo_niveles = os.path.join(directorio, 'niveles.csv')
        archivo_archivos = os.path.join(directorio, 'archivos.csv')
        archivo_no_interpretados = os.path.join(directorio, 'niveles_no_interpretados.csv')

        niveles_existentes = lectura_archivo(archivo_niveles) or []
        archivos_existentes = lectura_archivo(archivo_archivos) or []

        def quitar_cabecera_si_corresponde(filas):
            if len(filas) >= 3:
                hay_texto = any(any(c.isalpha() for c in str(celda)) for celda in filas[0])
                return filas[3:] if hay_texto else filas
            return filas

        niveles_existentes = quitar_cabecera_si_corresponde(niveles_existentes)
        archivos_existentes = quitar_cabecera_si_corresponde(archivos_existentes)

        # El consolidado se relee y se reescribe en cada ejecución: su orden día/mes se deduce con
        # el mismo criterio que los archivos fuente (cambio de día observado en la serie horaria).
        informe_consolidado = {}
        niveles_normalizados, filas_no_interpretadas = normalizar_fechas_consolidadas(
            niveles_existentes, informe_consolidado
        )
        if informe_consolidado.get('error'):
            print(f"[AVISO] niveles.csv: {informe_consolidado['error']}")
        else:
            print(f"[CONSOLIDADO] niveles.csv leído como {informe_consolidado.get('formato', '?')} | "
                  f"{informe_consolidado.get('evidencia', '')}")
            print(f"              registros recuperados: {len(niveles_normalizados)} | "
                  f"no interpretados: {len(filas_no_interpretadas)}")

        ya_procesados = set()
        for fila in archivos_existentes:
            if fila and len(fila) >= 1:
                ya_procesados.add(str(fila[0]).strip())

        # Verificar rápidamente si hay algún CSV nuevo antes de releer o reescribir niveles.csv
        archivos_csv_nuevos_candidatos = [
            nombre for nombre in sorted(os.listdir(directorio))
            if nombre.lower().endswith('.csv')
            and nombre not in ('niveles.csv', 'archivos.csv', 'niveles_no_interpretados.csv')
            and nombre not in ya_procesados
        ]
        if not archivos_csv_nuevos_candidatos and os.path.isfile(archivo_niveles):
            self.cargar_niveles_desde_csv(archivo_niveles)
            self.label_estado.setText(
                f"Todos los archivos ya estaban integrados.\n"
                f"Serie cargada sin modificaciones ({len(self.niveles_consolidados)} registros)."
            )
            if mostrar_grafico and self.niveles_consolidados:
                self.graficar_niveles(self.niveles_consolidados, "%d/%m/%Y %H:%M:%S")
            return

        nuevos_archivos = []
        for nombre in archivos_csv_nuevos_candidatos:

            ruta_csv = os.path.join(directorio, nombre)
            print(f"Procesando: {ruta_csv}")
            informe_archivo = {}
            filas_norm = self.leer_csv_con_formato_por_archivo(ruta_csv, informe_archivo)
            if not filas_norm:
                motivo = informe_archivo.get('error', 'sin registros válidos')
                print(f"Saltando (vacio o ilegible): {nombre} | {motivo}")
                continue

            print(f"[FORMATO] {nombre} -> {informe_archivo.get('formato', '?')} | "
                  f"{informe_archivo.get('evidencia', '')}")
            print(f"          registros válidos: {len(filas_norm)} | "
                  f"filas de datos desde la línea {informe_archivo.get('fila_inicio_datos', 0) + 1} | "
                  f"descartadas: {informe_archivo.get('descartadas', 0)}")
            if informe_archivo.get('advertencia'):
                print(f"[AVISO] {nombre}: {informe_archivo['advertencia']}")

            niveles_normalizados.extend(filas_norm)
            nuevos_archivos.append([
                nombre,
                str(informe_archivo.get('formato', '')),
                str(len(filas_norm)),
            ])

        niveles_depurados = self.depurar_por_vecindad(
            niveles_normalizados,
            max_delta_por_hora=0.30,
            umbral_abs_interpolacion=0.25,
            factor_relativo_vecinos=3.0
        )

        for fila in niveles_depurados:
            fila[1] = fila[1].strftime("%d/%m/%Y %H:%M:%S")
            fila[2] = f"{float(fila[2]):.6f}".rstrip('0').rstrip('.')

        cabecera_niveles = [
            ["# Archivo consolidado de niveles de embalse"],
            ["# Formato: identificador, fecha(dd/mm/AAAA HH:MM:SS), valor_nivel(m), ..."],
            ["# Generado por ProcesadorNiveles - RSA"]
        ]
        escritura_archivo(archivo_niveles, cabecera_niveles + niveles_depurados)

        if filas_no_interpretadas:
            print(f"[AVISO] {len(filas_no_interpretadas)} fila(s) de niveles.csv no se pudieron "
                  f"interpretar; se conservaron íntegras en niveles_no_interpretados.csv")
            cabecera_no_interpretadas = [
                ["# Filas de niveles.csv que no pudieron interpretarse"],
                ["# Se conservan tal cual, sin depurar, para revisión manual"],
                ["# contenido_original"]
            ]
            escritura_archivo(archivo_no_interpretados, cabecera_no_interpretadas + filas_no_interpretadas)

        todos_archivos = []
        ya = set()
        for fila in archivos_existentes:
            if not fila:
                continue
            n = str(fila[0]).strip()
            if n and n not in ya:
                ya.add(n)
                todos_archivos.append(list(fila))
        for fila in nuevos_archivos:
            n = str(fila[0]).strip()
            if n and n not in ya:
                ya.add(n)
                todos_archivos.append(list(fila))

        cabecera_archivos = [
            ["# Archivos de nivel procesados"],
            ["# Formato: nombre_archivo;formato_fecha_detectado;registros_validos"],
            ["# nombre_archivo;formato_fecha;registros_validos"]
        ]
        escritura_archivo(archivo_archivos, cabecera_archivos + todos_archivos)

        self.label_estado.setText(f"Procesamiento completado con éxito.\nTotal registros consolidados: {len(niveles_depurados)}")
        print(f"Filas consolidadas en niveles.csv: {len(niveles_depurados)}")

        self.niveles_consolidados = [list(f) for f in niveles_depurados]
        self.actualizar_controles_corte()

        if mostrar_grafico:
            self.graficar_niveles(niveles_depurados, "%d/%m/%Y %H:%M:%S")

    def cargar_niveles_desde_csv(self, ruta_csv):
        """
        Carga registros consolidados desde un niveles.csv existente y actualiza controles de corte.
        """
        if not os.path.isfile(ruta_csv):
            return False
        try:
            filas = lectura_archivo(ruta_csv)
            filas_datos = [f for f in filas if f and not str(f[0]).strip().startswith('#') and len(f) >= 3]
            if filas_datos:
                self.niveles_consolidados = filas_datos
                self.actualizar_controles_corte()
                return True
        except Exception as ex:
            print(f"Error cargando {ruta_csv}: {ex}")
        return False

    def actualizar_controles_corte(self):
        """
        Sincroniza los widgets de fecha y nivel con los extremos reales de la serie consolidada.
        """
        if not self.niveles_consolidados:
            return

        fechas_val = []
        niveles_val = []
        for fila in self.niveles_consolidados:
            try:
                if isinstance(fila[1], datetime):
                    dt = fila[1]
                else:
                    dt = datetime.strptime(str(fila[1]).strip(), "%d/%m/%Y %H:%M:%S")
                fechas_val.append(dt)
                niveles_val.append(float(fila[2]))
            except Exception:
                continue

        if not fechas_val:
            return

        min_fecha = min(fechas_val)
        max_fecha = max(fechas_val)
        min_nivel = min(niveles_val)
        max_nivel = max(niveles_val)

        self.fecha_inicio_corte.setDateTime(
            QDateTime(min_fecha.year, min_fecha.month, min_fecha.day, min_fecha.hour, min_fecha.minute, min_fecha.second)
        )
        self.fecha_fin_corte.setDateTime(
            QDateTime(max_fecha.year, max_fecha.month, max_fecha.day, max_fecha.hour, max_fecha.minute, max_fecha.second)
        )

        nivel_min_marco = math.floor(min_nivel)
        nivel_max_marco = math.ceil(max_nivel)
        if nivel_max_marco <= nivel_min_marco:
            nivel_max_marco = nivel_min_marco + 1.0

        self.nivel_min_corte.setValue(float(nivel_min_marco))
        self.nivel_max_corte.setValue(float(nivel_max_marco))

    def obtener_datos_corte(self):
        """
        Valida los controles de corte y devuelve (fecha_ini, fecha_fin, nivel_min, nivel_max, datos_corte).
        """
        if not self.niveles_consolidados and self.directorio_actual:
            ruta_csv = os.path.join(self.directorio_actual, "niveles.csv")
            if os.path.isfile(ruta_csv):
                self.cargar_niveles_desde_csv(ruta_csv)

        if not self.niveles_consolidados:
            QMessageBox.warning(
                self,
                "Sin datos cargados",
                "No hay datos de niveles disponibles. Selecciona primero un directorio con archivos de niveles."
            )
            return None, None, None, None, []

        fecha_ini = self.fecha_inicio_corte.dateTime().toPyDateTime()
        fecha_fin = self.fecha_fin_corte.dateTime().toPyDateTime()
        if fecha_ini >= fecha_fin:
            QMessageBox.warning(
                self,
                "Rango temporal inválido",
                "La Fecha de Inicio debe ser anterior a la Fecha de Fin del corte."
            )
            return None, None, None, None, []

        nivel_min = self.nivel_min_corte.value()
        nivel_max = self.nivel_max_corte.value()
        if nivel_min >= nivel_max:
            QMessageBox.warning(
                self,
                "Rango de niveles inválido",
                "El Nivel Mínimo del marco debe ser menor que el Nivel Máximo."
            )
            return None, None, None, None, []

        datos_corte = []
        for fila in self.niveles_consolidados:
            try:
                if isinstance(fila[1], datetime):
                    dt = fila[1]
                else:
                    dt = datetime.strptime(str(fila[1]).strip(), "%d/%m/%Y %H:%M:%S")
                val = float(fila[2])
                if fecha_ini <= dt <= fecha_fin:
                    datos_corte.append((dt, val))
            except Exception:
                continue

        if not datos_corte:
            QMessageBox.warning(
                self,
                "Sin registros en el corte",
                f"No existen registros entre {fecha_ini.strftime('%d/%m/%Y %H:%M')} y {fecha_fin.strftime('%d/%m/%Y %H:%M')}."
            )
            return None, None, None, None, []

        datos_corte.sort(key=lambda x: x[0])
        return fecha_ini, fecha_fin, nivel_min, nivel_max, datos_corte

    def previsualizar_corte(self):
        """
        Muestra la previsualización gráfica del corte con el formato exacto solicitado:
        - Curva de nivel en color rojo.
        - Divisiones verticales discontinuas para cada día del mes.
        - Divisiones continuas y franja inferior para cada mes correspondiente.
        - Líneas horizontales en las cotas principales y etiqueta vertical 'NIVEL DEL EMBALSE (m)'.
        """
        fecha_ini, fecha_fin, nivel_min, nivel_max, datos_corte = self.obtener_datos_corte()
        if not datos_corte:
            return

        fechas = [d[0] for d in datos_corte]
        valores = [d[1] for d in datos_corte]

        NOMBRES_MESES = [
            "", "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
            "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"
        ]

        ticks_y, paso_y = calcular_ticks_eje_y(nivel_min, nivel_max, 4)

        fig, (ax_grafico, ax_meses) = plt.subplots(
            2, 1, figsize=(12, 5.0),
            gridspec_kw={'height_ratios': [8.5, 1.2], 'hspace': 0.0}
        )

        # 1. Curva de niveles en rojo
        ax_grafico.plot(fechas, valores, color='red', lw=1.5, label='Nivel del embalse')

        # Eje Y: líneas horizontales y rótulo
        ax_grafico.set_ylabel('NIVEL DEL EMBALSE (m)', fontweight='bold', fontsize=11)
        ax_grafico.set_ylim(nivel_min, nivel_max)
        ax_grafico.set_yticks(ticks_y)
        ax_grafico.set_yticklabels([f"{int(t)}" if paso_y >= 1 and abs(t - round(t)) < 1e-4 else f"{t:.1f}" for t in ticks_y], fontsize=10)
        ax_grafico.grid(True, which='major', axis='y', color='black', linestyle='-', linewidth=0.8)

        # Eje X en gráfico superior
        ax_grafico.set_xlim(fecha_ini, fecha_fin)
        ax_grafico.tick_params(axis='x', which='both', bottom=False, labelbottom=False)

        # 2. Divisiones verticales: días (discontinuas) y meses (continuas)
        cur_dia = datetime(fecha_ini.year, fecha_ini.month, fecha_ini.day)
        while cur_dia <= fecha_fin:
            if cur_dia >= fecha_ini:
                if cur_dia.day == 1:
                    ax_grafico.axvline(cur_dia, color='black', linestyle='-', linewidth=1.2)
                    ax_meses.axvline(cur_dia, color='black', linestyle='-', linewidth=1.2)
                else:
                    ax_grafico.axvline(cur_dia, color='#888888', linestyle='--', linewidth=0.6, alpha=0.7)
            cur_dia += timedelta(days=1)

        # 3. Franja inferior de meses correspondientes
        cursor_mes = datetime(fecha_ini.year, fecha_ini.month, 1)
        while cursor_mes <= fecha_fin:
            ini_seg = max(fecha_ini, cursor_mes)
            if cursor_mes.month == 12:
                siguiente_mes = datetime(cursor_mes.year + 1, 1, 1)
            else:
                siguiente_mes = datetime(cursor_mes.year, cursor_mes.month + 1, 1)
            fin_seg = min(fecha_fin, siguiente_mes)

            if fin_seg > ini_seg:
                nom_mes = NOMBRES_MESES[cursor_mes.month]
                dt_centro = ini_seg + (fin_seg - ini_seg) / 2
                ax_meses.axvspan(ini_seg, fin_seg, facecolor='#666666', edgecolor='black', linewidth=1.0)
                ax_meses.text(dt_centro, 0.5, nom_mes, color='white', fontweight='bold', fontsize=10, ha='center', va='center')
            cursor_mes = siguiente_mes

        ax_meses.set_xlim(fecha_ini, fecha_fin)
        ax_meses.set_ylim(0, 1)
        ax_meses.tick_params(left=False, bottom=False, labelleft=False, labelbottom=False)

        fig.suptitle(
            f'Niveles del Embalse — Período: {fecha_ini.strftime("%d/%m/%Y")} al {fecha_fin.strftime("%d/%m/%Y")}',
            fontsize=12, fontweight='bold', y=0.98
        )
        fig.tight_layout()
        plt.show()

    def generar_dxf_corte(self):
        """
        Exporta el corte de niveles y su marco gráfico a formato CAD DXF estándar.
        """
        fecha_ini, fecha_fin, nivel_min, nivel_max, datos_corte = self.obtener_datos_corte()
        if not datos_corte:
            return

        nombre_sugerido = f"corte_niveles_{fecha_ini.strftime('%Y%m%d')}_a_{fecha_fin.strftime('%Y%m%d')}.dxf"
        ruta_sugerida = os.path.join(self.directorio_actual or "", nombre_sugerido)

        ruta_dxf, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar Gráfico DXF",
            ruta_sugerida,
            "Archivos DXF (*.dxf)"
        )
        if not ruta_dxf:
            return

        try:
            self.escribir_archivo_dxf(ruta_dxf, fecha_ini, fecha_fin, nivel_min, nivel_max, datos_corte)
            QMessageBox.information(
                self,
                "DXF Generado Exitosamente",
                f"El archivo DXF se guardó correctamente en:\n{ruta_dxf}\n\n"
                f"Total de registros exportados: {len(datos_corte)}\n"
                f"Marco vertical: {nivel_min:.2f} m a {nivel_max:.2f} m\n"
                f"Período: {fecha_ini.strftime('%d/%m/%Y %H:%M')} a {fecha_fin.strftime('%d/%m/%Y %H:%M')}"
            )
        except Exception as ex:
            QMessageBox.critical(
                self,
                "Error al Generar DXF",
                f"No se pudo escribir el archivo DXF:\n{ex}"
            )

    def escribir_archivo_dxf(self, ruta_dxf, fecha_inicio, fecha_final, y_min, y_max, datos_corte):
        """
        Escribe un archivo DXF estándar con la maquetación exacta requerida:
        - Marco rectangular superior con cuadrícula horizontal en cotas principales.
        - Malla vertical discontinua (DASHED) para cada día del mes.
        - Líneas continuas verticales y compartimentos para los meses correspondientes.
        - Franja inferior con relleno gris oscuro y nombres de mes centrados en blanco.
        - Eje vertical rotado a 90° con la etiqueta 'NIVEL DEL EMBALSE (m)'.
        - Curva de nivel continua en capa NIVELES (color rojo).
        """
        NOMBRES_MESES = [
            "", "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
            "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"
        ]

        duracion_segundos = max((fecha_final - fecha_inicio).total_seconds(), 3600.0)
        x0 = 0.0
        x1 = duracion_segundos / 86400.0
        y0 = float(y_min)
        y1 = float(y_max)

        rango_x = x1 - x0
        rango_y = max(y1 - y0, 0.1)

        # Proporciones estéticas
        alto_barra_meses = max(rango_y * 0.075, 0.6)
        y_barra_fondo = y0 - alto_barra_meses

        margen_x = max(rango_x * 0.05, 0.5)
        margen_y = max(rango_y * 0.08, 0.5)

        contenido = []

        def agregar(codigo, valor):
            contenido.append(str(codigo))
            contenido.append(str(valor))

        def agregar_linea(xa, ya, xb, yb, capa="MARCO", color=7, ltype=None):
            agregar(0, "LINE")
            agregar(8, capa)
            agregar(62, color)
            if ltype:
                agregar(6, ltype)
            agregar(10, f"{xa:.4f}")
            agregar(20, f"{ya:.4f}")
            agregar(30, "0.0")
            agregar(11, f"{xb:.4f}")
            agregar(21, f"{yb:.4f}")
            agregar(31, "0.0")

        def agregar_texto(x, y, texto, alto=0.25, rotacion=0.0, alineacion_h=0, alineacion_v=0, capa="TEXTOS", color=7):
            agregar(0, "TEXT")
            agregar(8, capa)
            agregar(62, color)
            agregar(10, f"{x:.4f}")
            agregar(20, f"{y:.4f}")
            agregar(30, "0.0")
            agregar(40, f"{alto:.4f}")
            agregar(1, str(texto))
            if rotacion != 0.0:
                agregar(50, f"{rotacion:.1f}")
            agregar(7, "STANDARD")
            if alineacion_h != 0 or alineacion_v != 0:
                agregar(72, alineacion_h)
                agregar(11, f"{x:.4f}")
                agregar(21, f"{y:.4f}")
                agregar(31, "0.0")
                agregar(73, alineacion_v)

        # 1. Encabezado DXF (AutoCAD R12 / AC1009 universal para Vectorworks y AutoCAD)
        agregar(0, "SECTION")
        agregar(2, "HEADER")
        agregar(9, "$ACADVER")
        agregar(1, "AC1009")
        agregar(9, "$LTSCALE")
        agregar(40, "1.0")
        agregar(0, "ENDSEC")

        # 2. Tablas
        agregar(0, "SECTION")
        agregar(2, "TABLES")

        agregar(0, "TABLE")
        agregar(2, "LTYPE")
        agregar(70, 2)
        agregar(0, "LTYPE")
        agregar(2, "CONTINUOUS")
        agregar(70, 0)
        agregar(3, "Solid line")
        agregar(72, 65)
        agregar(73, 0)
        agregar(40, "0.0")
        agregar(0, "LTYPE")
        agregar(2, "DASHED")
        agregar(70, 0)
        agregar(3, "Dashed __ __ __")
        agregar(72, 65)
        agregar(73, 2)
        agregar(40, "1.0")
        agregar(49, "0.6")
        agregar(49, "-0.4")
        agregar(0, "ENDTAB")

        capas = [
            ("0", 7),
            ("MARCO", 7),
            ("MALLA_HORIZONTAL", 8),
            ("MALLA_MESES", 7),
            ("MALLA_DIAS", 8),
            ("FONDO_MESES", 8),
            ("NIVELES", 1),
            ("TEXTOS", 7),
            ("TEXTOS_MESES", 7)
        ]
        agregar(0, "TABLE")
        agregar(2, "LAYER")
        agregar(70, len(capas))
        for nom, col in capas:
            agregar(0, "LAYER")
            agregar(2, nom)
            agregar(70, 0)
            agregar(62, col)
            if nom == "MALLA_DIAS":
                agregar(6, "DASHED")
            else:
                agregar(6, "CONTINUOUS")
        agregar(0, "ENDTAB")

        agregar(0, "TABLE")
        agregar(2, "STYLE")
        agregar(70, 1)
        agregar(0, "STYLE")
        agregar(2, "STANDARD")
        agregar(70, 0)
        agregar(40, "0.0")
        agregar(41, "1.0")
        agregar(50, "0.0")
        agregar(71, 0)
        agregar(42, "0.2")
        agregar(3, "ARIAL")
        agregar(0, "ENDTAB")

        agregar(0, "ENDSEC")

        # 3. Bloques (requerido por ODA Vectorworks)
        agregar(0, "SECTION")
        agregar(2, "BLOCKS")
        agregar(0, "ENDSEC")

        # 4. Entidades gráficas
        agregar(0, "SECTION")
        agregar(2, "ENTITIES")

        # 1. Marco rectangular del gráfico y barra de meses
        agregar_linea(x0, y0, x1, y0, "MARCO", 7)
        agregar_linea(x1, y0, x1, y1, "MARCO", 7)
        agregar_linea(x1, y1, x0, y1, "MARCO", 7)
        agregar_linea(x0, y1, x0, y0, "MARCO", 7)

        agregar_linea(x0, y_barra_fondo, x1, y_barra_fondo, "MARCO", 7)
        agregar_linea(x0, y_barra_fondo, x0, y0, "MARCO", 7)
        agregar_linea(x1, y_barra_fondo, x1, y0, "MARCO", 7)

        # 2. Ticks horizontales y cotas (Eje Y)
        ticks_y, paso_y = calcular_ticks_eje_y(y0, y1, 4)
        alto_texto_y = max(rango_y * 0.025, 0.18)
        for t_y in ticks_y:
            agregar_linea(x0, t_y, x1, t_y, "MALLA_HORIZONTAL", 8)
            agregar_linea(x0 - margen_x * 0.015, t_y, x0, t_y, "MARCO", 7)
            etiqueta_y = f"{int(round(t_y))}" if paso_y >= 1 and abs(t_y - round(t_y)) < 1e-4 else f"{t_y:.1f}"
            agregar_texto(x0 - margen_x * 0.025, t_y, etiqueta_y, alto=alto_texto_y, alineacion_h=2, alineacion_v=2, capa="TEXTOS", color=7)

        # Rótulo vertical del eje Y
        alto_rotulo_y = max(rango_y * 0.032, 0.25)
        agregar_texto(
            x0 - margen_x * 0.08,
            (y0 + y1) / 2.0,
            "NIVEL DEL EMBALSE (m)",
            alto=alto_rotulo_y,
            alineacion_h=1,
            alineacion_v=2,
            rotacion=90.0,
            capa="TEXTOS",
            color=7
        )

        # 3. Malla vertical de días y meses
        cur_dia = datetime(fecha_inicio.year, fecha_inicio.month, fecha_inicio.day)
        while cur_dia <= fecha_final:
            pos_x = (cur_dia - fecha_inicio).total_seconds() / 86400.0
            if x0 < pos_x < x1:
                if cur_dia.day == 1:
                    agregar_linea(pos_x, y_barra_fondo, pos_x, y1, "MALLA_MESES", 7)
                else:
                    agregar_linea(pos_x, y0, pos_x, y1, "MALLA_DIAS", 8, ltype="DASHED")
            cur_dia += timedelta(days=1)

        # 4. Compartimentos y nombres de mes en la barra inferior
        cursor_mes = datetime(fecha_inicio.year, fecha_inicio.month, 1)
        alto_texto_mes = alto_barra_meses * 0.40
        while cursor_mes <= fecha_final:
            ini_seg = max(fecha_inicio, cursor_mes)
            if cursor_mes.month == 12:
                siguiente_mes = datetime(cursor_mes.year + 1, 1, 1)
            else:
                siguiente_mes = datetime(cursor_mes.year, cursor_mes.month + 1, 1)
            fin_seg = min(fecha_final, siguiente_mes)

            if fin_seg > ini_seg:
                xa = (ini_seg - fecha_inicio).total_seconds() / 86400.0
                xb = (fin_seg - fecha_inicio).total_seconds() / 86400.0

                # Fondo gris oscuro del mes
                agregar(0, "SOLID")
                agregar(8, "FONDO_MESES")
                agregar(62, 8)
                agregar(10, f"{xa:.4f}")
                agregar(20, f"{y_barra_fondo:.4f}")
                agregar(30, "0.0")
                agregar(11, f"{xb:.4f}")
                agregar(21, f"{y_barra_fondo:.4f}")
                agregar(31, "0.0")
                agregar(12, f"{xa:.4f}")
                agregar(22, f"{y0:.4f}")
                agregar(32, "0.0")
                agregar(13, f"{xb:.4f}")
                agregar(23, f"{y0:.4f}")
                agregar(33, "0.0")

                # Nombre del mes centrado en mayúsculas
                nom_mes = NOMBRES_MESES[cursor_mes.month]
                x_centro = (xa + xb) / 2.0
                y_centro = (y_barra_fondo + y0) / 2.0
                agregar_texto(x_centro, y_centro, nom_mes, alto=alto_texto_mes, alineacion_h=1, alineacion_v=2, capa="TEXTOS_MESES", color=7)

            cursor_mes = siguiente_mes

        # 5. Polilínea continua universal R12 de niveles en color rojo
        puntos_nivel = []
        for dt, nivel in datos_corte:
            t_dias = (dt - fecha_inicio).total_seconds() / 86400.0
            puntos_nivel.append((t_dias, float(nivel)))

        if puntos_nivel:
            agregar(0, "POLYLINE")
            agregar(8, "NIVELES")
            agregar(62, 1)  # Color 1 = Rojo
            agregar(66, 1)
            agregar(10, "0.0")
            agregar(20, "0.0")
            agregar(30, "0.0")
            agregar(70, 0)
            for px, py in puntos_nivel:
                agregar(0, "VERTEX")
                agregar(8, "NIVELES")
                agregar(10, f"{px:.4f}")
                agregar(20, f"{py:.4f}")
                agregar(30, "0.0")
            agregar(0, "SEQEND")
            agregar(8, "NIVELES")

        agregar(0, "ENDSEC")
        agregar(0, "EOF")

        with open(ruta_dxf, "w", encoding="ascii", errors="replace") as archivo:
            archivo.write("\n".join(contenido) + "\n")

    def abrir_editor_grafico_actual(self):
        """Abre el editor gráfico interactivo sobre la serie actualmente cargada."""
        if not self.niveles_consolidados:
            QMessageBox.warning(
                self,
                "Sin serie cargada",
                "Primero seleccione un directorio con niveles.csv o integre un archivo Excel.",
            )
            return
        self.graficar_niveles(self.niveles_consolidados, "%d/%m/%Y %H:%M:%S")

    def graficar_niveles(self, niveles, formato_fecha):
        if not niveles:
            return
        ruta_niveles = os.path.join(self.directorio_actual, 'niveles.csv') if self.directorio_actual else ""
        dlg = VentanaEditorGraficoNiveles(
            filas_niveles=niveles,
            formato_fecha=formato_fecha,
            ruta_niveles_csv=ruta_niveles,
            parent=self,
        )
        if dlg.exec_() == QDialog.Accepted and dlg.filas_actualizadas is not None:
            self.niveles_consolidados = [list(f) for f in dlg.filas_actualizadas]
            self.actualizar_controles_corte()
            self.label_estado.setText(
                f"Serie depurada manualmente y guardada en niveles.csv.\n"
                f"Total registros actuales: {len(self.niveles_consolidados)} "
                f"(eliminados en gráfico: {dlg.eliminados_count})"
            )


class VentanaEditorGraficoNiveles(QDialog):
    """
    Visor gráfico interactivo para inspeccionar la serie consolidada de niveles
    y eliminar puntos discordantes haciendo clic directamente sobre el gráfico,
    con Deshacer, Restaurar y guardado directo en `niveles.csv`.
    """

    def __init__(self, filas_niveles, formato_fecha, ruta_niveles_csv="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gráfico Interactivo de Niveles — Eliminación de Puntos Discordantes")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.resize(1120, 680)

        self.formato_fecha = formato_fecha
        self.ruta_niveles_csv = ruta_niveles_csv
        self.filas_actualizadas = None
        self.eliminados_count = 0

        # Parsear filas originales válidas
        self.filas_orig = []
        self.fechas_dt = []
        self.fechas_num = []
        self.valores = []
        for fila in filas_niveles:
            try:
                dt = fila[1] if isinstance(fila[1], datetime) else datetime.strptime(str(fila[1]).strip(), formato_fecha)
                val = float(fila[2])
                self.filas_orig.append(list(fila))
                self.fechas_dt.append(dt)
                self.fechas_num.append(float(date2num(dt)))
                self.valores.append(val)
            except Exception:
                continue

        self.indices_eliminados = set()
        self.historial_eliminados = []
        self._construir_ui()
        self._redibujar(preservar_zoom=False)

    def _construir_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        barra = QHBoxLayout()
        self.btn_modo_eliminar = QPushButton("Modo Eliminar Punto: ACTIVO (clic izq.)")
        self.btn_modo_eliminar.setCheckable(True)
        self.btn_modo_eliminar.setChecked(True)
        self.btn_modo_eliminar.setStyleSheet("font-weight: bold; background-color: #C62828; color: white; padding: 5px 10px;")
        self.btn_modo_eliminar.toggled.connect(self._al_cambiar_modo)
        barra.addWidget(self.btn_modo_eliminar)

        self.btn_deshacer = QPushButton("Deshacer último")
        self.btn_deshacer.setEnabled(False)
        self.btn_deshacer.clicked.connect(self._deshacer_ultimo)
        barra.addWidget(self.btn_deshacer)

        self.btn_restaurar = QPushButton("Restaurar todos")
        self.btn_restaurar.setEnabled(False)
        self.btn_restaurar.clicked.connect(self._restaurar_todos)
        barra.addWidget(self.btn_restaurar)

        barra.addStretch(1)

        self.lbl_info = QLabel("")
        self.lbl_info.setStyleSheet("font-weight: bold; color: #1a252f;")
        barra.addWidget(self.lbl_info)
        lay.addLayout(barra)

        self.figura = Figure(figsize=(10, 6), dpi=100)
        self.canvas = FigureCanvas(self.figura)
        self.ax = self.figura.add_subplot(111)
        self.toolbar = NavigationToolbar(self.canvas, self)
        lay.addWidget(self.toolbar)
        lay.addWidget(self.canvas, 1)

        self.canvas.mpl_connect('button_press_event', self._al_hacer_clic)

        pie = QHBoxLayout()
        lbl_ayuda = QLabel(
            "Tip: Use la lupa para acercar una zona; luego desactive la lupa y haga clic sobre el punto discordante "
            "para marcarlo en rojo (clic nuevamente sobre el punto rojo lo restaura)."
        )
        lbl_ayuda.setStyleSheet("color: #455A64; font-size: 9pt;")
        pie.addWidget(lbl_ayuda, 1)

        self.btn_guardar = QPushButton("Guardar cambios en niveles.csv")
        self.btn_guardar.setEnabled(False)
        self.btn_guardar.setStyleSheet("font-weight: bold; background-color: #2E7D32; color: white; padding: 6px 14px;")
        self.btn_guardar.clicked.connect(self._guardar_cambios)
        pie.addWidget(self.btn_guardar)

        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.setStyleSheet("padding: 6px 14px;")
        btn_cerrar.clicked.connect(self.reject)
        pie.addWidget(btn_cerrar)
        lay.addLayout(pie)

    def _al_cambiar_modo(self, activo):
        if activo:
            self.btn_modo_eliminar.setText("Modo Eliminar Punto: ACTIVO (clic izq.)")
            self.btn_modo_eliminar.setStyleSheet("font-weight: bold; background-color: #C62828; color: white; padding: 5px 10px;")
        else:
            self.btn_modo_eliminar.setText("Modo Eliminar Punto: INACTIVO")
            self.btn_modo_eliminar.setStyleSheet("padding: 5px 10px;")

    def _redibujar(self, preservar_zoom=True):
        xlim = self.ax.get_xlim() if preservar_zoom else None
        ylim = self.ax.get_ylim() if preservar_zoom else None

        self.ax.clear()
        fechas_ok = [self.fechas_dt[i] for i in range(len(self.fechas_dt)) if i not in self.indices_eliminados]
        vals_ok = [self.valores[i] for i in range(len(self.valores)) if i not in self.indices_eliminados]

        self.ax.plot(fechas_ok, vals_ok, marker='o', markersize=2.8, linestyle='-', color='#1f77b4', lw=1.2, label='Serie depurada')

        if self.indices_eliminados:
            fechas_del = [self.fechas_dt[i] for i in sorted(self.indices_eliminados)]
            vals_del = [self.valores[i] for i in sorted(self.indices_eliminados)]
            self.ax.scatter(fechas_del, vals_del, marker='x', s=55, color='#d32f2f', linewidths=1.8, zorder=6, label='Marcados para eliminar')

        self.ax.set_xlabel('Fecha y Hora')
        self.ax.set_ylabel('Nivel de la Presa (m s.n.m.)')
        self.ax.set_title('Niveles del Embalse — Clic en un punto para eliminar / restaurar')
        self.ax.grid(True, linestyle='--', alpha=0.6)
        self.ax.xaxis.set_major_formatter(DateFormatter("%d/%m/%Y %H:%M"))
        for lbl in self.ax.get_xticklabels():
            lbl.set_rotation(30)
            lbl.set_ha('right')
        self.ax.legend(loc='upper right', fontsize=8.5)

        if preservar_zoom and xlim is not None and ylim is not None:
            self.ax.set_xlim(xlim)
            self.ax.set_ylim(ylim)

        self.figura.tight_layout()
        self.canvas.draw_idle()

        n_del = len(self.indices_eliminados)
        self.lbl_info.setText(f"Total: {len(self.filas_orig)} | Activos: {len(self.filas_orig) - n_del} | Eliminados: {n_del}")
        self.btn_deshacer.setEnabled(len(self.historial_eliminados) > 0)
        self.btn_restaurar.setEnabled(n_del > 0)
        self.btn_guardar.setEnabled(n_del > 0 and bool(self.ruta_niveles_csv))

    def _al_hacer_clic(self, event):
        if event.inaxes != self.ax or event.button != 1:
            return
        if not self.btn_modo_eliminar.isChecked():
            return
        # No interferir si Zoom o Pan de la barra están activos
        if getattr(self.toolbar, 'mode', ''):
            return
        if event.x is None or event.y is None or not self.fechas_num:
            return

        # Buscar el punto más cercano en coordenadas de pantalla (píxeles) dentro del rango visible
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        mejor_idx = None
        mejor_dist2 = 16.0 * 16.0  # Radio de 16 píxeles
        trans = self.ax.transData.transform

        for i in range(len(self.fechas_num)):
            xn = self.fechas_num[i]
            yn = self.valores[i]
            if xn < x0 or xn > x1 or yn < y0 or yn > y1:
                continue
            px, py = trans((xn, yn))
            d2 = (px - event.x) ** 2 + (py - event.y) ** 2
            if d2 < mejor_dist2:
                mejor_dist2 = d2
                mejor_idx = i

        if mejor_idx is None:
            return

        if mejor_idx in self.indices_eliminados:
            self.indices_eliminados.remove(mejor_idx)
            if mejor_idx in self.historial_eliminados:
                self.historial_eliminados.remove(mejor_idx)
        else:
            self.indices_eliminados.add(mejor_idx)
            self.historial_eliminados.append(mejor_idx)

        self._redibujar(preservar_zoom=True)

    def _deshacer_ultimo(self):
        if not self.historial_eliminados:
            return
        ult = self.historial_eliminados.pop()
        self.indices_eliminados.discard(ult)
        self._redibujar(preservar_zoom=True)

    def _restaurar_todos(self):
        self.indices_eliminados.clear()
        self.historial_eliminados.clear()
        self._redibujar(preservar_zoom=True)

    def _guardar_cambios(self):
        if not self.indices_eliminados or not self.ruta_niveles_csv:
            return
        n_del = len(self.indices_eliminados)
        resp = QMessageBox.question(
            self,
            "Confirmar guardado",
            f"Se eliminarán permanentemente {n_del} punto(s) discordante(s) y se actualizará:\n"
            f"{self.ruta_niveles_csv}\n\n¿Desea guardar los cambios?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return

        filas_finales = []
        for i, fila in enumerate(self.filas_orig):
            if i in self.indices_eliminados:
                continue
            nueva = list(fila)
            nueva[1] = self.fechas_dt[i].strftime("%d/%m/%Y %H:%M:%S")
            nueva[2] = f"{self.valores[i]:.6f}".rstrip('0').rstrip('.')
            filas_finales.append(nueva)

        cabecera_niveles = [
            ["# Archivo consolidado de niveles de embalse"],
            ["# Formato: identificador, fecha(dd/mm/AAAA HH:MM:SS), valor_nivel(m), ..."],
            ["# Generado por ProcesadorNiveles - RSA"],
        ]
        escritura_archivo(self.ruta_niveles_csv, cabecera_niveles + filas_finales)
        self.filas_actualizadas = filas_finales
        self.eliminados_count = n_del
        self.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    ventana = ProcesadorNiveles()
    ventana.show()
    sys.exit(app.exec_())
