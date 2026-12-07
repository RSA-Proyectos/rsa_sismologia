# -*- coding: utf-8 -*-
"""
Extrae métricas de ENVOLVENTE de los registros ya clasificados.

Idea: un sismo tiene dos llegadas (P y S) y un decaimiento posterior; un disparo
de ruido sube y cae una sola vez. Las métricas de amplitud global (RMS, curtosis)
no distinguen eso; la envolvente sí.

Se calculan sobre el canal de mayor energía:
  * altura y tiempo del pico principal
  * existencia de un segundo pico mayor (S) y su separación de la P
  * relación S/P
  * tiempo de subida y de caída
  * duración por encima del 30 % del pico
  * energía relativa en la banda 1-5 Hz frente a 10-20 Hz

Salida: <raiz>\\REPORTE\\metricas_envolvente.csv

Uso:
    python extraer_envolvente.py
    python extraer_envolvente.py --limite 50
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
COLUMNAS = [
    "sha1", "archivo", "estacion", "serial", "fecha", "etiqueta",
    "t_pico_s", "n_llegadas", "separa_llegadas_s", "pico2_sobre_pico1",
    "t_subida_s", "t_caida_s", "dur_sobre_30_s",
    "energia_baja", "energia_alta", "sta_lta_max",
]


def envolvente(datos: np.ndarray, fs: float) -> np.ndarray:
    """Envolvente suavizada (|x| promediado en ventana de 0.5 s)."""
    ventana = max(1, int(0.5 * fs))
    absoluto = np.abs(datos)
    kernel = np.ones(ventana) / ventana
    return np.convolve(absoluto, kernel, mode="same")


def metricas_de(ruta_evt: Path) -> Optional[Dict[str, float]]:
    from motores.rsa_kinemetrics_evt import leer_evt

    registro = leer_evt(ruta_evt)
    fs = float(registro.frecuencia_muestreo or 100.0)
    mejor: Optional[Dict[str, float]] = None

    for numero in registro.canales_seleccionados:
        canal = registro.canales.get(numero)
        if canal is None:
            continue
        datos = np.asarray(canal.cuentas_crudas, dtype=np.float64)
        if datos.size < 200:
            continue
        datos = datos - datos.mean()
        env = envolvente(datos, fs)
        if env.max() <= 0:
            continue

        n = env.size
        i_pico = int(np.argmax(env))
        pico = float(env[i_pico])
        t_pico = i_pico / fs

        # Llegadas: máximos locales separados al menos 1 s, sin suponer cuál es mayor.
        # En sismos profundos la S puede ser más débil que la P o faltar.
        from scipy.signal import find_peaks
        distancia = max(1, int(1.0 * fs))
        indices_picos, propiedades = find_peaks(
            env, distance=distancia, prominence=0.10 * pico
        )
        llegadas = [int(i) for i in indices_picos if env[i] >= 0.15 * pico]
        n_llegadas = len(llegadas)
        if n_llegadas >= 2:
            separacion = (llegadas[1] - llegadas[0]) / fs
            relacion = float(env[llegadas[1]]) / float(env[llegadas[0]]) if env[llegadas[0]] > 0 else 0.0
        else:
            separacion = 0.0
            relacion = 0.0

        # Tiempo de subida: desde el 20 % del pico hasta el pico
        umbral20 = 0.2 * pico
        antes = np.where(env[: i_pico + 1] < umbral20)[0]
        inicio = int(antes[-1]) + 1 if antes.size else 0
        t_subida = (i_pico - inicio) / fs

        # Tiempo de caída: del pico al 30 %
        umbral30 = 0.3 * pico
        despues = np.where(env[i_pico:] < umbral30)[0]
        fin = int(despues[0]) + i_pico if despues.size else n - 1
        t_caida = (fin - i_pico) / fs

        dur_sobre_30 = float(np.sum(env > umbral30) / fs)

        # Energía relativa por bandas
        espectro = np.abs(np.fft.rfft(datos))
        frecuencias = np.fft.rfftfreq(datos.size, d=1.0 / fs)
        total = float(np.sum(espectro)) or 1.0
        baja = float(np.sum(espectro[(frecuencias >= 1) & (frecuencias <= 5)])) / total
        alta = float(np.sum(espectro[(frecuencias >= 10) & (frecuencias <= 20)])) / total

        # STA/LTA máximo
        corto = max(1, int(1.0 * fs))
        largo = max(corto + 1, int(10.0 * fs))
        if datos.size > largo:
            c = np.convolve(np.abs(datos), np.ones(corto) / corto, mode="same")
            l = np.convolve(np.abs(datos), np.ones(largo) / largo, mode="same")
            l = np.where(l > 0, l, 1e-9)
            sta_lta = float(np.max(c / l))
        else:
            sta_lta = 0.0

        candidato = {
            "t_pico_s": t_pico,
            "n_llegadas": float(n_llegadas),
            "separa_llegadas_s": separacion,
            "pico2_sobre_pico1": relacion,
            "t_subida_s": t_subida,
            "t_caida_s": t_caida,
            "dur_sobre_30_s": dur_sobre_30,
            "energia_baja": baja,
            "energia_alta": alta,
            "sta_lta_max": sta_lta,
        }
        if mejor is None or pico > 0:
            mejor = candidato
            break  # el primer canal suele ser el vertical
    return mejor


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Métricas de envolvente de registros etiquetados.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--limite", type=int, default=0)
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    with (raiz / "REPORTE" / "registros_unicos.csv").open("r", encoding="utf-8-sig", newline="") as fp:
        registros = [
            r for r in csv.DictReader(fp)
            if r.get("estado_actual") in ("sismo", "ruido") and r.get("fecha_confiable") == "si"
        ]
    if args.limite:
        registros = registros[: args.limite]

    total = len(registros)
    print(f"[ENVOLVENTE] registros: {total}")
    filas: List[Dict[str, str]] = []
    errores = 0

    for indice, registro in enumerate(registros, start=1):
        carpeta = (registro.get("carpeta") or "").replace("/", os.sep)
        if not carpeta:
            continue
        ruta = raiz / carpeta / registro["archivo"]
        if not ruta.is_file():
            continue
        try:
            metricas = metricas_de(ruta)
        except Exception:
            errores += 1
            continue
        if not metricas:
            continue
        fila = {
            "sha1": registro["sha1"],
            "archivo": registro["archivo"],
            "estacion": registro["estacion"],
            "serial": registro["serial"],
            "fecha": registro.get("fecha_evento", ""),
            "etiqueta": registro["estado_actual"],
        }
        for clave, valor in metricas.items():
            fila[clave] = f"{valor:.4f}"
        filas.append(fila)
        if indice % 250 == 0:
            print(f"[ENVOLVENTE] {indice}/{total} ...")

    destino = raiz / "REPORTE" / "metricas_envolvente.csv"
    temporal = destino.with_name("." + destino.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)
    os.replace(temporal, destino)

    print(f"[ENVOLVENTE] filas: {len(filas)} | errores: {errores}")
    print(f"[ENVOLVENTE] escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
