# -*- coding: utf-8 -*-
"""
Motor de procesamiento sismológico de acelerogramas en Python.

Replica con fidelidad matemática los scripts MATLAB de Acel-RSA:
- IntegralNumerica.m        -> integracion_numerica
- corregirlineabasecons.m   -> corregir_linea_base_constante
- Correccion.m              -> corregir_linea_base_cubica ("Algoritmo Tesis")
- FiltroButterworth.m       -> filtro_butterworth
- EspFourier.m              -> espectro_fourier
- response_spectra.m        -> espectro_respuesta_newmark
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np
from scipy import signal

from motores.rsa_kinemetrics_evt import GRAVEDAD_CUENCA_GAL, GRAVEDAD_ESTANDAR_GAL


@dataclass
class ResultadoEspectroFourier:
    """Resultado del análisis espectral de Fourier (equivalente a EspFourier.m)."""
    frecuencias_hz: np.ndarray
    amplitud_p1: np.ndarray
    densidad_energia: np.ndarray
    frecuencia_predominante_hz: float
    amplitud_maxima: float


@dataclass
class ResultadoEspectroRespuesta:
    """Resultado del espectro de respuesta elástico Newmark-Beta (response_spectra.m)."""
    periodos_s: np.ndarray
    spa: np.ndarray   # Pseudo-aceleración (misma unidad que aceleración de entrada)
    spv: np.ndarray   # Pseudo-velocidad
    sd: np.ndarray    # Desplazamiento espectral
    sa: np.ndarray    # Aceleración espectral absoluta
    sv: np.ndarray    # Velocidad espectral relativa
    amortiguamiento: float
    sa_max: float
    periodo_sa_max_s: float


@dataclass
class MetricasAcelerograma:
    """Métricas de intensidad sísmica calculadas sobre la señal procesada."""
    pga: float
    tiempo_pga_s: float
    pgv: float
    tiempo_pgv_s: float
    pgd: float
    tiempo_pgd_s: float
    intensidad_arias_ms: float
    duracion_d5_95_s: float
    t5_s: float
    t95_s: float
    acel_rms: float
    unidad_acel: str
    unidad_vel: str
    unidad_desp: str


def integracion_numerica(senal: np.ndarray, dt: float) -> Tuple[np.ndarray, np.ndarray]:
    """
    Integración trapezoidal acumulada (equivalente exacto a IntegralNumerica.m).

    Retorna:
        (tiempo, integral) ambos de longitud N con integral[0] = 0.0.
    """
    y = np.asarray(senal, dtype=np.float64).ravel()
    n = y.size
    if n == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    tiempo = np.arange(n, dtype=np.float64) * float(dt)
    integral = np.zeros(n, dtype=np.float64)
    if n > 1:
        integral[1:] = np.cumsum(0.5 * (y[:-1] + y[1:]) * float(dt))
    return tiempo, integral


def corregir_linea_base_constante(aceleracion: np.ndarray, dt: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Corrección de línea base por sustracción de media constante
    (equivalente a corregirlineabasecons.m).

    Retorna:
        (acel_corregida, vel_corregida, desp_corregido)
    """
    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    if a.size == 0:
        vacio = np.array([], dtype=np.float64)
        return vacio, vacio, vacio
    a_corr = a - float(np.mean(a))
    _, v_corr = integracion_numerica(a_corr, dt)
    _, d_corr = integracion_numerica(v_corr, dt)
    return a_corr, v_corr, d_corr


def corregir_linea_base_cubica(
    aceleracion: np.ndarray,
    dt: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Corrección polinomial cúbica de línea base minimizando la energía de la
    velocidad integral(V(t)^2 dt) — equivalente exacto a Correccion.m ("Algoritmo Tesis").

    Resuelve el sistema lineal 4x4 sobre las integrales de t^k * V_bruta(t) para
    hallar los coeficientes [c0, c1, c2, c3] del polinomio de aceleración:
        p(t) = c0 + c1*t + c2*t^2 + c3*t^3
    y resta p(t) de la aceleración original.

    Retorna:
        (acel_corregida, vel_corregida, desp_corregido, coeficientes_c0_c3)
    """
    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    n = a.size
    if n < 5:
        a_c, v_c, d_c = corregir_linea_base_constante(a, dt)
        return a_c, v_c, d_c, np.zeros(4, dtype=np.float64)

    t, v_bruta = integracion_numerica(a, dt)
    t_total = t[-1]
    if t_total <= 0:
        a_c, v_c, d_c = corregir_linea_base_constante(a, dt)
        return a_c, v_c, d_c, np.zeros(4, dtype=np.float64)

    # Normalizamos el tiempo a u = t / T en [0, 1] para evitar mal condicionamiento
    # de potencias T^9; matemáticamente idéntico a Correccion.m pero numéricamente estable.
    u = t / t_total
    # Base de velocidad integrada: phi_k(u) = u^(k+1) / (k+1), k = 0, 1, 2, 3
    # Minimizar int_0^1 (v_bruta(u) - T * sum_k b_k * phi_k(u))^2 du
    # donde b_k = c_k * T^k
    matriz = np.zeros((4, 4), dtype=np.float64)
    vector_b = np.zeros(4, dtype=np.float64)
    for i in range(4):
        phi_i = (u ** (i + 1)) / (i + 1)
        vector_b[i] = float(np.trapz(v_bruta * phi_i, u))
        for j in range(4):
            # Integral analítica de phi_i(u)*phi_j(u) en [0, 1]:
            # 1 / ((i+1)*(j+1)*(i+j+3))
            matriz[i, j] = 1.0 / ((i + 1) * (j + 1) * (i + j + 3))

    b_norm = np.linalg.solve(matriz, vector_b) / t_total
    coefs = np.array([b_norm[k] / (t_total ** k) for k in range(4)], dtype=np.float64)

    polinomio = coefs[0] + coefs[1] * t + coefs[2] * (t ** 2) + coefs[3] * (t ** 3)
    a_corr = a - polinomio
    _, v_corr = integracion_numerica(a_corr, dt)
    _, d_corr = integracion_numerica(v_corr, dt)
    return a_corr, v_corr, d_corr, coefs


def corregir_linea_base_boore(
    aceleracion: np.ndarray,
    dt: float,
    pre_evento_s: float = 5.0,
    f_corte_inf_hz: float = 0.08,
    f_corte_sup_hz: Optional[float] = None,
    orden: int = 4,
    porcentaje_taper: float = 0.05,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Protocolo estándar Boore & Bommer (2005) / PEER NGA para reportes especiales:
    1) Sustracción de media pre-evento (componente continua real),
    2) Ventana coseno (Tukey) en extremos,
    3) Zero-padding automático (1.5 * orden / f_c),
    4) Filtro Butterworth acausal (sosfiltfilt),
    5) Integración consistente a velocidad y desplazamiento.
    """
    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    n = a.size
    if n < 8 or dt <= 0:
        return corregir_linea_base_constante(a, dt)

    fs = 1.0 / float(dt)
    n_pre = int(round(max(0.5, float(pre_evento_s)) * fs))
    media_dc = float(np.mean(a[:n_pre])) if 10 <= n_pre < n // 2 else float(np.mean(a))
    a_sin_dc = a - media_dc

    alpha = float(np.clip(2.0 * float(porcentaje_taper), 0.0, 0.5))
    a_taper = a_sin_dc * signal.windows.tukey(n, alpha=alpha) if alpha > 0 else a_sin_dc

    nyq = fs / 2.0
    f_inf = float(np.clip(float(f_corte_inf_hz), 0.01, nyq * 0.8))
    ord_int = max(1, int(orden))
    n_pad = min(int(round(1.5 * ord_int / f_inf * fs)), max(n, int(round(30.0 * fs))))
    a_pad = np.pad(a_taper, (n_pad, n_pad), mode="constant", constant_values=0.0)

    if f_corte_sup_hz is not None and float(f_corte_sup_hz) > f_inf and float(f_corte_sup_hz) < nyq:
        sos = signal.butter(ord_int, [f_inf / nyq, float(f_corte_sup_hz) / nyq], btype="bandpass", output="sos")
    else:
        sos = signal.butter(ord_int, f_inf / nyq, btype="highpass", output="sos")

    a_fil = signal.sosfiltfilt(sos, a_pad)[n_pad:n_pad + n]
    _, v_fil = integracion_numerica(a_fil, dt)
    _, d_fil = integracion_numerica(v_fil, dt)
    return a_fil, v_fil, d_fil


def corregir_linea_base_spline_rsa(
    aceleracion: np.ndarray,
    dt: float,
    ventana_spline_s: float = 2.5,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Equivalente directo al método operativo de procesamiento/rsa_dominio.py:
    detrend('spline', order=5, dspline=round(2.5 * fs)) en las tres etapas
    (aceleración, velocidad y desplazamiento).
    """
    from obspy import Trace

    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    if a.size < 8 or dt <= 0:
        return corregir_linea_base_constante(a, dt)

    fs = 1.0 / float(dt)
    dspline = max(10, int(round(float(ventana_spline_s) * fs)))

    def _detrend_tr(arr: np.ndarray) -> np.ndarray:
        tr = Trace(data=arr.copy(), header={"sampling_rate": fs})
        if tr.stats.npts > dspline and dspline >= 10:
            tr.detrend("spline", order=5, dspline=dspline)
        else:
            tr.detrend("linear")
        return np.asarray(tr.data, dtype=np.float64)

    a_c = _detrend_tr(a)
    _, v_bruta = integracion_numerica(a_c, dt)
    v_c = _detrend_tr(v_bruta)
    _, d_bruto = integracion_numerica(v_c, dt)
    d_c = _detrend_tr(d_bruto)
    return a_c, v_c, d_c


def filtro_butterworth(
    aceleracion: np.ndarray,
    dt: float,
    tipo_filtro: str = "Pasa Banda",
    orden: int = 4,
    f_inf_hz: float = 0.1,
    f_sup_hz: float = 25.0,
    fase_cero: bool = False,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Filtro Butterworth (equivalente a FiltroButterworth.m).

    Tipos soportados:
        - 'Ninguno'
        - 'Pasa Bajos'  (usa f_sup_hz)
        - 'Pasa Altos'  (usa f_inf_hz)
        - 'Pasa Banda'  (usa [f_inf_hz, f_sup_hz])
        - 'Bandstop'    (rechaza banda [f_inf_hz, f_sup_hz])

    Por defecto fase_cero=False usa lfilter (causal, idéntico a MATLAB filter(b,a,A)).
    Con fase_cero=True usa sosfiltfilt (cero distorsión de fase).
    """
    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    if a.size == 0:
        vacio = np.array([], dtype=np.float64)
        return vacio, vacio, vacio

    tipo = tipo_filtro.strip().lower()
    if tipo in ("ninguno", "none", ""):
        _, v = integracion_numerica(a, dt)
        _, d = integracion_numerica(v, dt)
        return a.copy(), v, d

    fs = 1.0 / float(dt)
    nyq = fs / 2.0
    orden_int = max(1, int(orden))

    if tipo in ("pasa bajos", "low", "lowpass"):
        wn = np.clip(float(f_sup_hz) / nyq, 1e-6, 0.9999)
        btype = "lowpass"
    elif tipo in ("pasa altos", "high", "highpass"):
        wn = np.clip(float(f_inf_hz) / nyq, 1e-6, 0.9999)
        btype = "highpass"
    elif tipo in ("pasa banda", "bandpass", "band"):
        w1 = np.clip(float(f_inf_hz) / nyq, 1e-6, 0.9998)
        w2 = np.clip(float(f_sup_hz) / nyq, w1 + 1e-5, 0.9999)
        wn = [w1, w2]
        btype = "bandpass"
    elif tipo in ("bandstop", "rechaza banda", "stop"):
        w1 = np.clip(float(f_inf_hz) / nyq, 1e-6, 0.9998)
        w2 = np.clip(float(f_sup_hz) / nyq, w1 + 1e-5, 0.9999)
        wn = [w1, w2]
        btype = "bandstop"
    else:
        raise ValueError(f"Tipo de filtro Butterworth no reconocido: {tipo_filtro}")

    if fase_cero:
        sos = signal.butter(orden_int, wn, btype=btype, output="sos")
        a_fil = signal.sosfiltfilt(sos, a)
    else:
        b, coef_a = signal.butter(orden_int, wn, btype=btype, output="ba")
        a_fil = signal.lfilter(b, coef_a, a)

    _, v_fil = integracion_numerica(a_fil, dt)
    _, d_fil = integracion_numerica(v_fil, dt)
    return a_fil, v_fil, d_fil


def espectro_fourier(aceleracion: np.ndarray, fs: float) -> ResultadoEspectroFourier:
    """
    Calcula el espectro de amplitud unilateral (P1) y la densidad espectral
    de energía (E) — equivalente exacto a EspFourier.m.
    """
    a = np.asarray(aceleracion, dtype=np.float64).ravel()
    longitud = a.size
    if longitud < 2 or fs <= 0:
        vacio = np.array([], dtype=np.float64)
        return ResultadoEspectroFourier(vacio, vacio, vacio, 0.0, 0.0)

    fft_vals = np.fft.fft(a)
    n_mitad = longitud // 2 + 1
    p2 = np.abs(fft_vals / longitud)
    p1 = p2[:n_mitad].copy()
    if n_mitad > 2:
        p1[1:-1] *= 2.0

    # Densidad espectral de energía según EspFourier.m:
    # E = 2 * |Y|^2 / (2*pi*Fs*L) sobre frecuencias unilaterales
    espectro_e = 2.0 * (np.abs(fft_vals[:n_mitad]) ** 2) / (2.0 * np.pi * float(fs) * longitud)
    frecuencias = float(fs) * np.arange(n_mitad, dtype=np.float64) / float(longitud)

    # Frecuencia predominante excluyendo DC (índice 0)
    if n_mitad > 1:
        idx_max = int(np.argmax(p1[1:])) + 1
        f_dom = float(frecuencias[idx_max])
        amp_max = float(p1[idx_max])
    else:
        f_dom = 0.0
        amp_max = float(p1[0]) if p1.size else 0.0

    return ResultadoEspectroFourier(
        frecuencias_hz=frecuencias,
        amplitud_p1=p1,
        densidad_energia=espectro_e,
        frecuencia_predominante_hz=f_dom,
        amplitud_maxima=amp_max,
    )


def espectro_respuesta_newmark(
    aceleracion: np.ndarray,
    dt: float,
    amortiguamiento: float = 0.05,
    t_min: float = 0.05,
    t_max: float = 3.0,
    dt_periodo: float = 0.05,
) -> ResultadoEspectroRespuesta:
    """
    Espectro de respuesta elástico por integración paso a paso de Newmark-Beta
    (equivalente exacto a response_spectra.m).

    Parámetros:
        aceleracion: vector de aceleración del suelo (p. ej. en gal = cm/s^2 o g).
        dt: intervalo de muestreo en segundos.
        amortiguamiento: razón de amortiguamiento crítico zeta (p. ej. 0.05 = 5%).
        t_min, t_max, dt_periodo: malla de períodos naturales en segundos.

    Nota:
        Usa gamma = 0.5 y beta = 1/4 si dt > 0.005 s (aceleración promedio constante,
        incondicionalmente estable) o beta = 1/6 si dt <= 0.005 s (aceleración lineal),
        igual que response_spectra.m.
    """
    ag = np.asarray(aceleracion, dtype=np.float64).ravel()
    n_pts = ag.size
    if n_pts < 2 or dt <= 0:
        vacio = np.array([], dtype=np.float64)
        return ResultadoEspectroRespuesta(vacio, vacio, vacio, vacio, vacio, vacio, amortiguamiento, 0.0, 0.0)

    t_min_val = max(0.01, float(t_min))
    t_max_val = max(t_min_val + 0.01, float(t_max))
    paso = max(0.005, float(dt_periodo))
    periodos = np.arange(t_min_val, t_max_val + paso * 0.5, paso, dtype=np.float64)

    gamma = 0.5
    beta = 0.25 if dt > 0.005 else (1.0 / 6.0)
    zeta = float(amortiguamiento)

    # Vectorizamos sobre todos los períodos simultáneamente para que 60-300 períodos
    # se ejecuten en pocos milisegundos en Python puro + NumPy.
    omega = 2.0 * np.pi / periodos
    k = omega ** 2
    c = 2.0 * zeta * omega

    a1 = 1.0 / (beta * (dt ** 2)) + (gamma / (beta * dt)) * c
    a2 = 1.0 / (beta * dt) + (gamma / beta - 1.0) * c
    a3 = (1.0 / (2.0 * beta) - 1.0) + dt * (gamma / (2.0 * beta) - 1.0) * c
    k_eff = k + a1

    u = np.zeros_like(periodos)
    v = np.zeros_like(periodos)
    a_rel = -ag[0] - c * v - k * u

    sd_max = np.abs(u).copy()
    sv_max = np.abs(v).copy()
    sa_max = np.abs(a_rel + ag[0]).copy()

    c_v1 = gamma / (beta * dt)
    c_v2 = 1.0 - gamma / beta
    c_v3 = dt * (1.0 - gamma / (2.0 * beta))
    c_a1 = 1.0 / (beta * (dt ** 2))
    c_a2 = 1.0 / (beta * dt)
    c_a3 = 1.0 / (2.0 * beta) - 1.0

    for i in range(n_pts - 1):
        p_next = -ag[i + 1]
        p_eff = p_next + a1 * u + a2 * v + a3 * a_rel
        u_next = p_eff / k_eff
        du = u_next - u
        v_next = c_v1 * du + c_v2 * v + c_v3 * a_rel
        a_next = c_a1 * du - c_a2 * v - c_a3 * a_rel

        u = u_next
        v = v_next
        a_rel = a_next

        np.maximum(sd_max, np.abs(u), out=sd_max)
        np.maximum(sv_max, np.abs(v), out=sv_max)
        np.maximum(sa_max, np.abs(a_rel + ag[i + 1]), out=sa_max)

    spv = omega * sd_max
    spa = (omega ** 2) * sd_max

    idx_pico = int(np.argmax(sa_max))
    return ResultadoEspectroRespuesta(
        periodos_s=periodos,
        spa=spa,
        spv=spv,
        sd=sd_max,
        sa=sa_max,
        sv=sv_max,
        amortiguamiento=zeta,
        sa_max=float(sa_max[idx_pico]),
        periodo_sa_max_s=float(periodos[idx_pico]),
    )


def calcular_metricas_acelerograma(
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    dt: float,
    unidad_acel: str = "gal",
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
) -> MetricasAcelerograma:
    """Calcula PGA, PGV, PGD, Intensidad de Arias (m/s) y Duración Significativa D5-95 (s)."""
    a = np.asarray(acel, dtype=np.float64).ravel()
    v = np.asarray(vel, dtype=np.float64).ravel()
    d = np.asarray(desp, dtype=np.float64).ravel()
    n = a.size

    mapa_unidades = {
        "gal": ("gal (cm/s²)", "cm/s", "cm"),
        "g": ("g", "g·s", "g·s²"),
        "m/s2": ("m/s²", "m/s", "m"),
        "v": ("V", "V·s", "V·s²"),
        "cuentas": ("cuentas", "cuentas·s", "cuentas·s²"),
    }
    u_clave = unidad_acel.strip().lower()
    u_a, u_v, u_d = mapa_unidades.get(u_clave, (unidad_acel, f"{unidad_acel}·s", f"{unidad_acel}·s²"))

    if n == 0 or dt <= 0:
        return MetricasAcelerograma(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, u_a, u_v, u_d)

    idx_a = int(np.argmax(np.abs(a)))
    idx_v = int(np.argmax(np.abs(v))) if v.size == n else 0
    idx_d = int(np.argmax(np.abs(d))) if d.size == n else 0

    pga = float(np.abs(a[idx_a]))
    pgv = float(np.abs(v[idx_v])) if v.size == n else 0.0
    pgd = float(np.abs(d[idx_d])) if d.size == n else 0.0
    acel_rms = float(np.sqrt(np.mean(a ** 2)))

    # Convertir a m/s^2 para Intensidad de Arias en m/s
    g_ms2 = gravedad_gal / 100.0 if gravedad_gal > 0 else GRAVEDAD_ESTANDAR_GAL / 100.0
    if u_clave == "gal":
        a_ms2 = a / 100.0
    elif u_clave == "g":
        a_ms2 = a * g_ms2
    elif u_clave == "m/s2":
        a_ms2 = a
    else:
        a_ms2 = a / 100.0

    # Curva acumulada de Husid para Arias y D5-95
    a2_cum = np.zeros(n, dtype=np.float64)
    if n > 1:
        a2_cum[1:] = np.cumsum(0.5 * (a_ms2[:-1] ** 2 + a_ms2[1:] ** 2) * float(dt))
    arias_total = float((np.pi / (2.0 * g_ms2)) * a2_cum[-1])

    if a2_cum[-1] > 0:
        husid = a2_cum / a2_cum[-1]
        i5 = int(np.searchsorted(husid, 0.05))
        i95 = int(np.searchsorted(husid, 0.95))
        t5 = float(min(i5, n - 1) * dt)
        t95 = float(min(i95, n - 1) * dt)
        d5_95 = max(0.0, t95 - t5)
    else:
        t5, t95, d5_95 = 0.0, 0.0, 0.0

    return MetricasAcelerograma(
        pga=pga,
        tiempo_pga_s=idx_a * float(dt),
        pgv=pgv,
        tiempo_pgv_s=idx_v * float(dt),
        pgd=pgd,
        tiempo_pgd_s=idx_d * float(dt),
        intensidad_arias_ms=arias_total,
        duracion_d5_95_s=d5_95,
        t5_s=t5,
        t95_s=t95,
        acel_rms=acel_rms,
        unidad_acel=u_a,
        unidad_vel=u_v,
        unidad_desp=u_d,
    )


def leer_ascii_acelerograma(
    ruta_archivo: str | Path,
    fs_por_defecto: float = 100.0,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    Lee archivos ASCII de acelerogramas (.001/.002/.003, .1g1/.2g2/.3g3, .txt, *-Acel.txt).
    Ignora líneas de comentarios o encabezados no numéricos.

    Retorna:
        (tiempo, aceleracion, frecuencia_muestreo_hz)
    """
    ruta = Path(ruta_archivo)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo ASCII: {ruta}")

    filas = []
    for linea in ruta.read_text(encoding="latin-1", errors="replace").splitlines():
        texto = linea.strip()
        if not texto or texto.startswith(("#", "%", ";")):
            continue
        partes = texto.replace(",", " ").split()
        try:
            nums = [float(p) for p in partes]
            if nums:
                filas.append(nums)
        except ValueError:
            continue

    if not filas:
        raise ValueError(f"El archivo no contiene datos numéricos legibles: {ruta}")

    n_cols = min(len(f) for f in filas)
    matriz = np.array([f[:n_cols] for f in filas], dtype=np.float64)

    if n_cols == 1:
        acel = matriz[:, 0]
        fs = float(fs_por_defecto)
        tiempo = np.arange(acel.size, dtype=np.float64) / fs
    else:
        tiempo = matriz[:, 0]
        acel = matriz[:, 1]
        diffs = np.diff(tiempo)
        diffs_pos = diffs[diffs > 0]
        dt = float(np.median(diffs_pos)) if diffs_pos.size else (1.0 / float(fs_por_defecto))
        fs = 1.0 / dt if dt > 0 else float(fs_por_defecto)

    return tiempo, acel, fs


def guardar_ascii_acelerograma(
    ruta_salida: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metadatos: Optional[Dict[str, str]] = None,
) -> Path:
    """Exporta acelerograma procesado en texto plano estándar (CSV/TXT, punto decimal)."""
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    es_csv = ruta.suffix.lower() == ".csv"
    sep = "," if es_csv else "\t"
    with ruta.open("w", encoding="utf-8", newline="\n") as fp:
        fp.write("# Archivo generado por Acel-RSA Python (Red Sísmica de Alerta)\n")
        if metadatos:
            for k, v in metadatos.items():
                fp.write(f"# {k}: {v}\n")
        fp.write(f"Tiempo_s{sep}Aceleracion{sep}Velocidad{sep}Desplazamiento\n")
        for t_i, a_i, v_i, d_i in zip(tiempo, acel, vel, desp):
            fp.write(f"{t_i:.5f}{sep}{a_i:.6f}{sep}{v_i:.6f}{sep}{d_i:.6f}\n")
    return ruta


def guardar_espectro_texto(
    ruta_salida: str | Path,
    espectro: ResultadoEspectroRespuesta,
    unidad_acel: str,
    metadatos: Optional[Dict[str, str]] = None,
) -> Path:
    """
    Exporta el Espectro de Respuesta en texto plano estándar (.txt o .csv)
    compatible con ETABS, SAP2000, OpenSees, SeismoSignal, Python y MATLAB.
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    sep = "," if ruta.suffix.lower() == ".csv" else "\t"
    with ruta.open("w", encoding="utf-8", newline="\n") as fp:
        fp.write("# Espectro de Respuesta Elástico (Newmark-Beta) — Acel-RSA Python\n")
        fp.write(f"# Amortiguamiento_zeta: {espectro.amortiguamiento:.4f}\n")
        fp.write(f"# Unidad_Aceleracion: {unidad_acel}\n")
        if metadatos:
            for k, v in metadatos.items():
                fp.write(f"# {k}: {v}\n")
        fp.write(f"Periodo_s{sep}Sa{sep}Spa{sep}Sv{sep}Spv{sep}Sd\n")
        for t_i, sa_i, spa_i, sv_i, spv_i, sd_i in zip(
            espectro.periodos_s, espectro.sa, espectro.spa,
            espectro.sv, espectro.spv, espectro.sd,
        ):
            fp.write(f"{t_i:.4f}{sep}{sa_i:.6f}{sep}{spa_i:.6f}{sep}{sv_i:.6f}{sep}{spv_i:.6f}{sep}{sd_i:.6f}\n")
    return ruta


def guardar_formato_peer_at2(
    ruta_salida: str | Path,
    aceleracion_g: np.ndarray,
    dt: float,
    estacion: str = "RSA",
    fecha_str: str = "",
    componente: str = "COMP",
) -> Path:
    """
    Exporta la aceleración (en unidades de g) en formato estándar internacional
    PEER NGA (.AT2): 4 líneas de cabecera + 5 columnas en notación científica.
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(aceleracion_g, dtype=np.float64).ravel()
    npts = arr.size
    with ruta.open("w", encoding="ascii", errors="replace", newline="\n") as fp:
        fp.write("PEER NGA STRONG MOTION DATABASE RECORD (EXPORTED BY ACEL-RSA PYTHON)\n")
        fp.write(f"RSA_EVENT, {fecha_str or 'N/A'}, {estacion}, {componente}\n")
        fp.write("ACCELERATION TIME SERIES IN UNITS OF G\n")
        fp.write(f"NPTS= {npts:7d}, DT= {dt:10.6f} SEC,\n")
        for i in range(0, npts, 5):
            bloque = arr[i:i + 5]
            fp.write("".join(f"{val:15.7E}" for val in bloque) + "\n")
    return ruta
