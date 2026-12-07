# -*- coding: utf-8 -*-
"""
Utilidad Python equivalente a KWTRIG.EXE / KWTRIG32.exe
(Altus Trigger Scan Calculator).

Aplica el filtro pasa-banda digital de disparo (IIR A: 0.1–12.5 Hz,
IIR B/CSM: 0.1–12.5 Hz Butterworth orden 2, IIR C: 1.0–25.0 Hz) asentado con
el promedio de los primeros 10 frames (1.0 s), y evalúa los algoritmos de
disparo configurados en la cabecera del archivo .EVT:
  - Threshold (fracción de fondo de escala)
  - STA/LTA (ventanas STA/LTA y relación de disparo/desdisparo)
Genera el reporte de disparos (.TRG) y opcionalmente una tabla CSV.
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
from scipy.signal import butter, lfilter, lfilter_zi

from motores.rsa_kinemetrics_evt import FILTROS_IIR_TRIGGER, InfoCanalEVT, RegistroEVT, leer_evt


# Bandas oficiales de los filtros de disparo Altus (KWHDRS.H & 302219p.pdf)
BANDAS_FILTRO_TRIG_HZ: Dict[str, Tuple[float, float]] = {
    "A": (0.1, 12.5),
    "B": (0.1, 12.5),
    "C": (1.0, 25.0),
}


@dataclass
class ResultadoDisparoCanal:
    """Resumen del cálculo de disparo para un canal individual."""
    numero_canal: int
    chan_id: str
    algoritmo: str
    filtro: str
    umbral_v: float
    pico_filtrado_v: float
    disparado: bool
    tiempo_primer_disparo_s: Optional[float]
    muestras_sobre_umbral: int
    serie_filtrada_v: np.ndarray
    mascara_disparo: np.ndarray


def aplicar_filtro_disparo(
    serie_v: np.ndarray,
    fs: float,
    codigo_filtro: str = "B",
    asentar_con_10_frames: bool = True,
) -> np.ndarray:
    """
    Aplica el filtro pasa-banda digital de disparo Altus (A, B o C) sobre la
    serie en Voltios, asentándolo con el promedio de los primeros 10 frames
    (1.0 s) igual que KWTRIG32.exe.
    """
    datos = np.asarray(serie_v, dtype=np.float64)
    if datos.size < 8 or fs <= 0:
        return datos.copy()

    f_lo, f_hi = BANDAS_FILTRO_TRIG_HZ.get(codigo_filtro.upper(), (0.1, 12.5))
    nyq = 0.5 * fs
    f_hi_eff = min(f_hi, 0.95 * nyq)
    f_lo_eff = max(0.01, min(f_lo, 0.5 * f_hi_eff))

    b, a = butter(2, [f_lo_eff / nyq, f_hi_eff / nyq], btype="bandpass")

    if asentar_con_10_frames:
        n_settle = min(datos.size, max(1, int(round(fs))))
        dc_inicial = float(np.mean(datos[:n_settle]))
        zi = lfilter_zi(b, a) * dc_inicial
        filtrada, _ = lfilter(b, a, datos, zi=zi)
        return filtrada
    return lfilter(b, a, datos)


def evaluar_disparo_canal(
    ch: InfoCanalEVT,
    fs: float,
    bits_ad: int = 24,
    filtro_forzado: Optional[str] = None,
    solo_filtro: bool = False,
) -> ResultadoDisparoCanal:
    """Ejecuta el filtro y detector de disparo (Threshold o STA/LTA) en un canal."""
    mapa_cod = {0: "A", 1: "B", 2: "C"}
    cod_filt = (filtro_forzado or mapa_cod.get(ch.iir_filter, "B")).upper()
    voltios = ch.obtener_voltios(bits_ad=bits_ad)
    filtrada = aplicar_filtro_disparo(voltios, fs, codigo_filtro=cod_filt, asentar_con_10_frames=True)

    abs_f = np.abs(filtrada)
    pico_v = float(np.max(abs_f)) if abs_f.size > 0 else 0.0

    if solo_filtro:
        mascara = np.zeros(abs_f.size, dtype=bool)
        return ResultadoDisparoCanal(
            numero_canal=ch.numero_canal,
            chan_id=ch.chan_id,
            algoritmo="Filter-Only",
            filtro=cod_filt,
            umbral_v=0.0,
            pico_filtrado_v=pico_v,
            disparado=False,
            tiempo_primer_disparo_s=None,
            muestras_sobre_umbral=0,
            serie_filtrada_v=filtrada,
            mascara_disparo=mascara,
        )

    if ch.trigger_type == 1:
        # Algoritmo STA/LTA recursivo
        n_sta = max(1, int(round(ch.sta_seg * fs)))
        n_lta = max(n_sta + 1, int(round(ch.lta_seg * fs)))
        csum = np.concatenate(([0.0], np.cumsum(abs_f)))
        idx = np.arange(abs_f.size)
        ini_sta = np.maximum(0, idx - n_sta + 1)
        ini_lta = np.maximum(0, idx - n_lta + 1)
        sta = (csum[idx + 1] - csum[ini_sta]) / np.maximum(1, idx - ini_sta + 1)
        lta = (csum[idx + 1] - csum[ini_lta]) / np.maximum(1, idx - ini_lta + 1)
        ratio = np.where(lta > 1e-12, sta / lta, 0.0)
        umbral_ratio = ch.sta_lta_ratio if ch.sta_lta_ratio > 0 else 4.0
        mascara = ratio >= umbral_ratio
        # Ignorar ventana inicial de asentamiento (primer segundo)
        mascara[: min(mascara.size, int(round(fs)))] = False
        alg_txt = f"STA/LTA ({ch.sta_seg:.1f}s/{ch.lta_seg:.0f}s, R={umbral_ratio:.1f})"
        umbral_ref = umbral_ratio
    else:
        # Algoritmo Threshold (fracción de fullscale_v)
        frac = ch.trigger_threshold if ch.trigger_threshold > 0 else 0.002
        umbral_v = frac * ch.fullscale_v
        mascara = abs_f >= umbral_v
        alg_txt = f"Threshold ({frac * 100.0:.3f}% FS = {umbral_v:.6f} V)"
        umbral_ref = umbral_v

    indices_trig = np.flatnonzero(mascara)
    t_primero = float(indices_trig[0] / fs) if indices_trig.size > 0 and fs > 0 else None

    return ResultadoDisparoCanal(
        numero_canal=ch.numero_canal,
        chan_id=ch.chan_id,
        algoritmo=alg_txt,
        filtro=cod_filt,
        umbral_v=umbral_ref,
        pico_filtrado_v=pico_v,
        disparado=bool(indices_trig.size > 0),
        tiempo_primer_disparo_s=t_primero,
        muestras_sobre_umbral=int(indices_trig.size),
        serie_filtrada_v=filtrada,
        mascara_disparo=mascara,
    )


def ejecutar_kwtrig(
    ruta_evt: str | Path,
    filtro_forzado: Optional[str] = None,
    solo_filtro: bool = False,
    directorio_salida: Optional[str | Path] = None,
) -> Tuple[List[ResultadoDisparoCanal], Optional[Path]]:
    """Ejecuta el análisis de disparo sobre todos los canales grabados de un .EVT."""
    reg = leer_evt(ruta_evt)
    resultados: List[ResultadoDisparoCanal] = []
    for num_ch in reg.canales_seleccionados:
        if num_ch in reg.canales:
            resultados.append(
                evaluar_disparo_canal(
                    reg.canales[num_ch],
                    fs=reg.frecuencia_muestreo,
                    bits_ad=reg.bits_ad,
                    filtro_forzado=filtro_forzado,
                    solo_filtro=solo_filtro,
                )
            )

    archivo_trg: Optional[Path] = None
    if directorio_salida is not None:
        dir_out = Path(directorio_salida)
        dir_out.mkdir(parents=True, exist_ok=True)
        archivo_trg = dir_out / f"{reg.ruta_archivo.stem}.TRG"
        lineas = [
            f"KWTRIG32 (Python): {reg.ruta_archivo}",
            f"Station: {reg.station_id}  S/N: {reg.numero_serie}  Fs: {reg.frecuencia_muestreo:.0f} sps",
            "",
        ]
        for r in resultados:
            t_txt = f"{r.tiempo_primer_disparo_s:.3f} s" if r.tiempo_primer_disparo_s is not None else "N/A"
            lineas.append(
                f"Ch {r.numero_canal:2d} ({r.chan_id:4s}) | Filtro={r.filtro} | {r.algoritmo} | "
                f"Pico={r.pico_filtrado_v:.6f} V | Disparo={'SI' if r.disparado else 'NO'} "
                f"(t={t_txt}, n={r.muestras_sobre_umbral})"
            )
        archivo_trg.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    return resultados, archivo_trg


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KWTRIG32.exe: filtros IIR A/B/C y detector Threshold / STA-LTA."
    )
    parser.add_argument("entrada", help="Archivo .EVT de entrada")
    parser.add_argument("-D", "--filtro", choices=["A", "B", "C"], default=None, help="Forzar filtro IIR A/B/C")
    parser.add_argument("-F", "--solo-filtro", action="store_true", help="Solo aplicar filtro sin evaluar umbral")
    parser.add_argument("-o", "--salida", default=None, help="Directorio para guardar archivo .TRG")
    args = parser.parse_args()

    resultados, archivo_trg = ejecutar_kwtrig(
        args.entrada,
        filtro_forzado=args.filtro,
        solo_filtro=args.solo_filtro,
        directorio_salida=args.salida,
    )
    for r in resultados:
        t_txt = f"{r.tiempo_primer_disparo_s:.3f} s" if r.tiempo_primer_disparo_s is not None else "N/A"
        print(
            f"Ch {r.numero_canal:2d} ({r.chan_id:4s}) | Filtro={r.filtro} | {r.algoritmo} | "
            f"Pico={r.pico_filtrado_v:.6f} V | Disparo={'SI' if r.disparado else 'NO'} "
            f"(t={t_txt}, n={r.muestras_sobre_umbral})"
        )
    if archivo_trg:
        print(f"[OK] {archivo_trg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
