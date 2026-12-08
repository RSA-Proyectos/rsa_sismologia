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
ruta_datos = os.path.abspath(os.path.join(ruta_proyecto,'datos'))
# Insertar la ruta al inicio del sys.path
if ruta_librerias not in sys.path:
    sys.path.insert(0, ruta_librerias)


import matplotlib
matplotlib.use('Qt5Agg')  # Asegúrate de que esto está antes de importar matplotlib.pyplot
  
from obspy import UTCDateTime, Trace
from datetime import  timedelta
import sys
import os
import copy
import numpy as np
import calendar
from metodos_gestion import parametros_estaciones

# metodos_rsa.py (archivo puente temporal)

import sys
import os

IDX_INDICE,IDX_ANIO,IDX_MES,IDX_DIA,IDX_HORA,IDX_MINUTO,IDX_SEGUNDO,\
IDX_LATITUD,IDX_LONGITUD,IDX_PROFUNDIDAD,IDX_RMS,IDX_E_X,IDX_E_Y,IDX_E_0,\
IDX_E_Z,IDX_MAGNITUD,IDX_UNIDAD_MAG,\
IDX_FUENTE,IDX_EVENTO,IDX_LUGAR = 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19


def correccion(
    acelerograma,
    fondo_escala,
    ventana_spline_s=2.5,
    metodo='spline',
    pre_evento_s=5.0,
    f_corte_inf_hz=0.08,
    f_corte_sup_hz=None,
    orden_filtro=4,
    porcentaje_taper=0.05,
):
    """
    Corrige la línea base e integra un acelerograma (Trace de ObsPy) a
    aceleración, velocidad y desplazamiento.

    Modos soportados (`metodo`):
    - `'spline'` (por defecto — reportes operativos diarios y de período):
      Aplica `detrend("spline", order=5, dspline=round(ventana_spline_s * fs))`
      en las tres etapas (aceleración, velocidad, desplazamiento), manteniendo
      una ventana física constante (`2.5 s` -> ~0.4 Hz) invariante a la
      frecuencia de muestreo (`fs`). Garantiza centrado en cero sin derivas.
    - `'boore'` (reportes especiales de sismos específicos / períodos largos):
      Aplica el protocolo estándar Boore & Bommer (2005) / PEER NGA:
      1) Sustracción de media pre-evento (elimina DC real del sensor),
      2) Ventana coseno (*cosine taper*) en extremos,
      3) *Zero-padding* automático ($T_{pad} = 1.5 \\cdot n / f_c$),
      4) Filtro Butterworth acausal (fase cero `sosfiltfilt`) pasa-altos o
         pasa-banda,
      5) Integración trapezoidal consistente ($a = dv/dt$, $v = dd/dt$) sin
         volver a alterar la tendencia en velocidad ni desplazamiento.

    Parámetros:
        acelerograma (obspy.Trace): Traza de aceleración.
        fondo_escala (float): Factor divisor para normalizar/escalar la señal.
        ventana_spline_s (float): Separación temporal entre nodos del spline
            en segundos (defecto `2.5` s -> 250 muestras a 100 Hz).
        metodo (str): `'spline'` (defecto) o `'boore'`.
        pre_evento_s (float): Duración inicial para estimar media DC en modo `'boore'`.
        f_corte_inf_hz (float): Frecuencia de corte inferior (Hz) en modo `'boore'`.
        f_corte_sup_hz (float | None): Frecuencia de corte superior opcional (Hz) en modo `'boore'`.
        orden_filtro (int): Orden del filtro Butterworth en modo `'boore'` (defecto 4).
        porcentaje_taper (float): Fracción de *cosine taper* en cada extremo (defecto 0.05).

    Retorna:
        tuple[np.ndarray, np.ndarray, np.ndarray]: (Acorreg_, Vcorreg_, Dcorreg_)
    """
    def integrar_por_trapecios(datos, dt):
        return np.cumsum((datos[:-1] + datos[1:]) * 0.5) * dt

    def aplicar_detrend_spline(traza, dspline_muestras):
        if traza.stats.npts > dspline_muestras and dspline_muestras >= 10:
            traza.detrend("spline", order=5, dspline=dspline_muestras)
        elif traza.stats.npts > 6:
            traza.detrend("linear")
        else:
            traza.detrend("demean")

    trCanal_acc = copy.deepcopy(acelerograma)
    dt = float(trCanal_acc.stats.delta)
    fs = (
        float(trCanal_acc.stats.sampling_rate)
        if getattr(trCanal_acc.stats, "sampling_rate", 0)
        else (1.0 / dt if dt > 0 else 100.0)
    )
    escala = float(fondo_escala)
    modo = str(metodo).strip().lower()

    if modo == 'boore':
        from scipy import signal as sp_signal

        datos = np.asarray(trCanal_acc.data, dtype=np.float64)
        n = datos.size
        if n < 8:
            datos_c = datos - (float(np.mean(datos)) if n else 0.0)
            vel = np.insert(integrar_por_trapecios(datos_c, dt), 0, 0.0) if n > 1 else np.zeros_like(datos_c)
            des = np.insert(integrar_por_trapecios(vel, dt), 0, 0.0) if n > 1 else np.zeros_like(datos_c)
            return (datos_c / escala, vel / escala, des / escala)

        # 1. Quitar componente continua real (media del tramo pre-evento)
        n_pre = int(round(max(0.5, float(pre_evento_s)) * fs))
        if 10 <= n_pre < n // 2:
            media_dc = float(np.mean(datos[:n_pre]))
        else:
            media_dc = float(np.mean(datos))
        a_sin_dc = datos - media_dc

        # 2. Ventana coseno (Tukey) en los bordes
        alpha = float(np.clip(2.0 * float(porcentaje_taper), 0.0, 0.5))
        if alpha > 0:
            a_taper = a_sin_dc * sp_signal.windows.tukey(n, alpha=alpha)
        else:
            a_taper = a_sin_dc

        # 3. Zero-padding según Boore (2005): T_pad = 1.5 * n_orden / f_c
        nyq = fs / 2.0
        f_inf = float(np.clip(float(f_corte_inf_hz), 0.01, nyq * 0.8))
        orden = max(1, int(orden_filtro))
        n_pad = min(int(round(1.5 * orden / f_inf * fs)), max(n, int(round(30.0 * fs))))
        a_pad = np.pad(a_taper, (n_pad, n_pad), mode='constant', constant_values=0.0)

        # 4. Filtro Butterworth acausal (fase cero)
        if f_corte_sup_hz is not None and float(f_corte_sup_hz) > f_inf and float(f_corte_sup_hz) < nyq:
            sos = sp_signal.butter(orden, [f_inf / nyq, float(f_corte_sup_hz) / nyq], btype='bandpass', output='sos')
        else:
            sos = sp_signal.butter(orden, f_inf / nyq, btype='highpass', output='sos')

        a_fil_pad = sp_signal.sosfiltfilt(sos, a_pad)
        a_fil = a_fil_pad[n_pad:n_pad + n]

        # 5. Integración consistente sin re-alterar velocidad ni desplazamiento
        vel = np.insert(integrar_por_trapecios(a_fil, dt), 0, 0.0)
        des = np.insert(integrar_por_trapecios(vel, dt), 0, 0.0)
        return (a_fil / escala, vel / escala, des / escala)

    # Modo por defecto: 'spline' (reportes operativos RSA)
    dspline_muestras = max(10, int(round(float(ventana_spline_s) * fs)))
    aplicar_detrend_spline(trCanal_acc, dspline_muestras)

    # Velocidad (integrando aceleración)
    datos_vel = integrar_por_trapecios(trCanal_acc.data, dt)
    datos_vel = np.insert(datos_vel, 0, 0.0)  # para conservar longitud
    trCanal_vel = copy.deepcopy(trCanal_acc)  # Mantiene la misma estructura de metadatos
    trCanal_vel.data = datos_vel
    aplicar_detrend_spline(trCanal_vel, dspline_muestras)

    # Desplazamiento (integrando velocidad)
    datos_des = integrar_por_trapecios(trCanal_vel.data, dt)
    datos_des = np.insert(datos_des, 0, 0.0)
    trCanal_des = copy.deepcopy(trCanal_acc)  # Mantiene la misma estructura de metadatos
    trCanal_des.data = datos_des
    aplicar_detrend_spline(trCanal_des, dspline_muestras)

    # Normalización vectorizada
    Acorreg_ = np.asarray(trCanal_acc.data, dtype=np.float64) / escala
    Vcorreg_ = np.asarray(trCanal_vel.data, dtype=np.float64) / escala
    Dcorreg_ = np.asarray(trCanal_des.data, dtype=np.float64) / escala

    return (Acorreg_, Vcorreg_, Dcorreg_)

def calidad_estacion(stLeido):
    """
    Evalúa la calidad de señal de cada estación sobre el registro continuo diario:
    - Diezma por submuestreo rápido (factor=8) sin mutar el Stream de entrada.
    - Calcula la envolvente exacta de decaimiento lineal (pasos=3.0) de forma vectorizada
      en NumPy: e[j] = max_{k<=j}(|x[k] - mu| + p*k) - p*j (matemáticamente idéntica al
      bucle muestra a muestra, pero >200x más rápida).
    - Determina el porcentaje de muestras cuya envolvente permanece bajo parametros['RUIDO'][i].
    Retorna (evaluacion: dict[int, float], envolvente: list[np.ndarray]).
    """
    parametros = parametros_estaciones()
    num_canal = len(parametros['CODIGO'])
    evaluacion = {}
    envolvente = []
    pasos = 3.0
    factor_diezmado = 8

    for i in range(0, num_canal):
        evaluacion[i] = -1
        if i >= len(stLeido) or not stLeido[i]:
            continue

        try:
            # Seleccionar la componente configurada de la estación sin mutar el Stream original
            comp_cfg = int(parametros['COMPONENTE'][i]) - 1
        except (ValueError, TypeError, IndexError):
            comp_cfg = 0
        idx_tr = min(max(0, comp_cfg), len(stLeido[i]) - 1)
        datos_crudos = stLeido[i][idx_tr].data
        if datos_crudos is None or len(datos_crudos) == 0:
            continue

        datos = np.asarray(datos_crudos[::factor_diezmado], dtype=np.float64)
        muestras = datos.size
        if muestras == 0:
            continue

        # Nivel base DC sobre las primeras 100 muestras y envolvente de decaimiento vectorizada
        n_base = min(100, muestras)
        promedio = int(np.mean(datos[:n_base]))
        rectificada = np.abs(datos - promedio)
        rampa = pasos * np.arange(muestras, dtype=np.float64)
        aux_env = np.maximum.accumulate(rectificada + rampa) - rampa

        try:
            umbral_ruido = float(parametros['RUIDO'][i])
        except (ValueError, TypeError, IndexError):
            umbral_ruido = 0.0

        contador = int(np.count_nonzero(aux_env < umbral_ruido))
        eval_ = contador / muestras
        evaluacion[i] = round(eval_ * 100.0, 0)
        envolvente.append(aux_env.astype(np.float32, copy=False))

    return evaluacion, envolvente

def obtenerTraza(nombreCanal,num_canal, data, anio, mes, dia, horas, minutos, segundos, microsegundos):#Depurado
    # Define todas las caracteristicas de la traza
    parametros=parametros_estaciones()
    nombre_estacion=parametros['CODIGO']
    for estacion in range(0,len(nombre_estacion)):
        if nombreCanal==nombre_estacion[estacion]:
            break
    nombreRed=parametros['RED'][estacion]
    nombreEstacion=parametros['CODIGO'][estacion]
    tipoEstacion=parametros['SENSOR'][estacion]
    localizacion=parametros['UBICACION'][estacion]
    nCanal=parametros['CANAL'][estacion]
    fsample=int(parametros['MUESTREO'][estacion])
    calidad=parametros['CALIDAD'][estacion]
    if fsample>80:
        nombreCanal='E'
    else:
        nombreCanal='S'
    if tipoEstacion=='SISMICO':
        nombreCanal=nombreCanal+'L'
    else:
        nombreCanal=nombreCanal+'N'
    num_canal=num_canal-3*(int((num_canal-1)/3))
    nombreCanal=nombreCanal+nCanal[num_canal-1:num_canal]
    stats = {'network': nombreRed, 'station': nombreEstacion, 'location': localizacion,
             'channel': nombreCanal, 'npts': len(data), 'sampling_rate': fsample,
             'mseed': {'dataquality': calidad}}
    # Establece el tiempo
    stats['starttime'] = UTCDateTime(anio, mes, dia, horas, minutos, segundos, microsegundos)    
    # Crea la traza con los datos las caracteristicas
    traza = Trace(data = data, header = stats)
    return traza


def punto_fijo_a_punto_flotante(data):
    # Convertir los datos en formato de bytes a un número entero sin signo de 32 bits
    num = int.from_bytes(data, byteorder='big', signed=False)
    # Convertir el número entero sin signo a un número entero con signo de 32 bits
    if num >= (1 << 31):
        num -= (1 << 32)
    # Dividir el número entero con signo por 2^23 para obtener el valor en punto flotante correspondiente
    valor_punto_flotante = num / (2 ** 23)
    return valor_punto_flotante


def convertir_lista(lista):
    nueva_lista = []
    for elemento in lista:
        # Intentar convertir a entero
        try:
            nuevo_elemento = int(elemento)
            nueva_lista.append(nuevo_elemento)
            continue
        except ValueError:
            pass
        
        # Intentar convertir a flotante
        try:
            nuevo_elemento = float(elemento)
            nueva_lista.append(nuevo_elemento)
            continue
        except ValueError:
            pass
        
        # Si no se puede convertir a número, dejar como caracter
        nueva_lista.append(elemento)
    
    return nueva_lista

def decimal_a_hexadecimal(decimal):
    hexadecimal = ""
    while decimal > 0:
        residuo = decimal % 16
        verdadero_caracter = obtener_caracter_hexadecimal(residuo)
        hexadecimal = verdadero_caracter + hexadecimal
        decimal = int(decimal / 16)
    return hexadecimal


def obtener_caracter_hexadecimal(valor):
    # Lo necesitamos como cadena
    valor = str(valor)
    equivalencias = {
        "10": "A",
        "11": "B",
        "12": "C",
        "13": "D",
        "14": "E",
        "15": "F",
    }
    if valor in equivalencias:
        return equivalencias[valor]
    else:
        return valor

def intervalo_reporte(fecha_inicio,fecha_final):
    def dias_al_domingo(weekday):
        return {0:0,1:6,2:5,3:4,4:3,5:2,6:1}[weekday]
    def ingresar_dias(fecha_actual,fecha_final):
        if fecha_actual.day==1:
            if fecha_actual.month==1:
                sigue="anio"
                return fecha_actual,sigue
        if fecha_actual.weekday()==0:
            fechas.append(fecha_actual.strftime('%Y/%m/%d'))
            fecha_actual += timedelta(days=1)
        for i in range(0,dias_al_domingo(fecha_actual.weekday())):
            fechas.append(fecha_actual.strftime('%Y/%m/%d'))
            if fecha_actual<fecha_final:
                mes=fecha_actual.month
                fecha_actual += timedelta(days=1)
                if fecha_actual.month!=mes:
                    sigue="mes"
                    break
            else:
                sigue="fin"
                break
            sigue="semana"
        return fecha_actual,sigue
    def ingresar_semanas(fecha_actual,fecha_final):
        while True:
            fecha_siguiente = fecha_actual + timedelta(days=7)
            if fecha_siguiente>fecha_final:
                break
            if fecha_siguiente.month!=fecha_actual.month:
                break
            fechas.append(fecha_actual.strftime( '%Y/%W'))
            fecha_actual=fecha_siguiente    
            return fecha_actual,"dia"
    def ingresar_mes(fecha_actual,fecha_final):
        anio_actual = fecha_actual.year
        while True:
            year, month,day = fecha_actual.year, fecha_actual.month, fecha_actual.day
            last_day_of_month = calendar.monthrange(year, month)[1]
            fecha_siguiente = fecha_actual + timedelta(days=last_day_of_month)
            if fecha_siguiente > fecha_final:
                sigue="dia"
                break
            fechas.append(fecha_actual.strftime('%y/%m'))
            fecha_actual=fecha_siguiente
            if year!=fecha_siguiente.year:
                sigue="anio"
                break
            return fecha_actual,sigue
    def ingresar_anio(fecha_actual,fecha_final):
        anio_actual = fecha_actual.year
        while True:
            if calendar.isleap(anio_actual):
                dias=366
            else:
                dias=365
            fecha_siguiente=fecha_actual+timedelta(days=dias)
            anio_actual += 1
            if fecha_final <= fecha_siguiente:
                sigue="mes"
                break    
            fechas.append(str(anio_actual))
            fecha_actual=fecha_siguiente
        return fecha_actual,sigue
    def fechas_exactas(fecha_actual,fecha_final):
        year, month,day = fecha_actual.year, fecha_actual.month,fecha_actual.day
        if fecha_actual>fecha_final:
            return fecha_actual,"fin"
        if day!=1:
            return fecha_actual,"dia"
        last_day_of_month = calendar.monthrange(year, month)[1]
        if calendar.isleap(year):
            dias=366
        else:
            dias=365
        fecha_siguiente=fecha_actual+timedelta(days=dias-1)
        if fecha_siguiente<=fecha_final:
            fechas.append(fecha_siguiente.strftime('%Y'))
            fecha_actual=fecha_siguiente+timedelta(days=1)
            return fecha_actual,"inicio"
        fecha_siguiente=fecha_actual+timedelta(days=last_day_of_month-1)
        if fecha_siguiente<=fecha_final:
            fechas.append(fecha_siguiente.strftime('%y/%m'))
            fecha_actual=fecha_siguiente+timedelta(days=1)
            return fecha_actual,"inicio"
        return fecha_actual,"dia"

   
    # Crear la tupla que almacenará las fechas
    fechas = []
    # Agregar la fecha de inicio a la tupla

    fecha_actual=fecha_inicio
    estado="inicio"
    while estado!="fin":
        if estado=="inicio":
            proceso=fechas_exactas(fecha_actual,fecha_final)
        elif estado=="dia":
            proceso=ingresar_dias(fecha_actual,fecha_final)
        elif estado=="semana":
            proceso=ingresar_semanas(fecha_actual,fecha_final)
        elif estado=="mes":
            proceso=ingresar_mes(fecha_actual,fecha_final)
        elif estado=="anio":
            proceso=ingresar_anio(fecha_actual,fecha_final)
        else:
            pass
        fecha_actual=proceso[0]
        estado=proceso[1]
    return fechas






# =============================================================================
# Re-exports canónicos de procesamiento acelerográfico (rsa_acel_dominio.py)
# =============================================================================
try:
    from rsa_acel_dominio import (
        MetricasAcelerograma,
        ResultadoEspectroFourier,
        ResultadoEspectroRespuesta,
        calcular_metricas_acelerograma,
        corregir_linea_base_boore,
        corregir_linea_base_spline_rsa,
        espectro_fourier,
        espectro_respuesta_newmark,
        integracion_numerica,
    )
except Exception:
    pass
