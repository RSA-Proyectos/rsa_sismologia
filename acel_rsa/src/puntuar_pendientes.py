# -*- coding: utf-8 -*-
"""
Puntúa los registros pendientes con el modelo calibrado y los ordena.

El modelo se entrena con los registros que el analista ya clasificó, usando las
métricas de amplitud (`metricas_etiquetadas.csv`) y de envolvente
(`metricas_envolvente.csv`), más el RMS normalizado por estación.

La puntuación **no es una clasificación**: es un orden de revisión. Un valor alto
significa "parece sismo, revísalo primero".

Salida: <raiz>\\REPORTE\\prioridad_pendientes.csv

Uso:
    python puntuar_pendientes.py
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import csv
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
CAMPOS = ["log_rms", "log_kurt", "fdom", "dur", "n_lleg", "sep", "p2p1",
          "t_sub", "t_cai", "dur30", "ebaja", "ealta", "stalta"]
COLUMNAS = ["orden", "puntaje", "fecha", "hora", "estacion", "serial", "archivo",
            "carpeta", "ruta_evt", "n_copias", "fecha_confiable"]


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def metricas_de(ruta_evt: Path) -> Optional[Dict[str, float]]:
    """Amplitud + envolvente en una sola lectura del archivo."""
    from motores.rsa_kinemetrics_evt import leer_evt

    registro = leer_evt(ruta_evt)
    fs = float(registro.frecuencia_muestreo or 100.0)
    for numero in registro.canales_seleccionados:
        canal = registro.canales.get(numero)
        if canal is None:
            continue
        datos = np.asarray(canal.cuentas_crudas, dtype=np.float64)
        if datos.size < 200:
            continue
        datos = datos - datos.mean()

        # --- amplitud ---
        rms = float(np.sqrt(np.mean(datos ** 2)))
        duracion = datos.size / fs
        desv = datos.std()
        curtosis = float(np.mean(((datos - datos.mean()) / desv) ** 4)) if desv > 0 else 0.0
        espectro = np.abs(np.fft.rfft(datos))
        frecuencias = np.fft.rfftfreq(datos.size, d=1.0 / fs)
        fdom = float(frecuencias[int(np.argmax(espectro))]) if espectro.size else 0.0

        # --- envolvente ---
        ventana = max(1, int(0.5 * fs))
        env = np.convolve(np.abs(datos), np.ones(ventana) / ventana, mode="same")
        if env.max() <= 0:
            continue
        pico = float(env.max())
        from scipy.signal import find_peaks
        indices, _ = find_peaks(env, distance=max(1, int(1.0 * fs)), prominence=0.10 * pico)
        llegadas = [int(i) for i in indices if env[i] >= 0.15 * pico]
        n_llegadas = len(llegadas)
        sep = (llegadas[1] - llegadas[0]) / fs if n_llegadas >= 2 else 0.0
        p2p1 = float(env[llegadas[1]]) / float(env[llegadas[0]]) if n_llegadas >= 2 and env[llegadas[0]] > 0 else 0.0

        i_pico = int(np.argmax(env))
        umbral20 = 0.2 * pico
        antes = np.where(env[: i_pico + 1] < umbral20)[0]
        inicio = int(antes[-1]) + 1 if antes.size else 0
        t_subida = (i_pico - inicio) / fs
        umbral30 = 0.3 * pico
        despues = np.where(env[i_pico:] < umbral30)[0]
        fin = int(despues[0]) + i_pico if despues.size else env.size - 1
        t_caida = (fin - i_pico) / fs
        dur30 = float(np.sum(env > umbral30) / fs)

        total = float(np.sum(espectro)) or 1.0
        ebaja = float(np.sum(espectro[(frecuencias >= 1) & (frecuencias <= 5)])) / total
        ealta = float(np.sum(espectro[(frecuencias >= 10) & (frecuencias <= 20)])) / total

        corto = max(1, int(1.0 * fs)); largo = max(corto + 1, int(10.0 * fs))
        if datos.size > largo:
            c = np.convolve(np.abs(datos), np.ones(corto) / corto, mode="same")
            l = np.convolve(np.abs(datos), np.ones(largo) / largo, mode="same")
            stalta = float(np.max(c / np.where(l > 0, l, 1e-9)))
        else:
            stalta = 0.0

        return {
            "log_rms": math.log(max(1.0, rms)),
            "log_kurt": math.log(max(1.0, curtosis)),
            "fdom": fdom, "dur": duracion, "n_lleg": float(n_llegadas),
            "sep": sep, "p2p1": p2p1, "t_sub": t_subida, "t_cai": t_caida,
            "dur30": dur30, "ebaja": ebaja, "ealta": ealta, "stalta": stalta,
        }
    return None


def entrenar(raiz: Path) -> tuple:
    """Entrena con los registros ya clasificados por el analista."""
    etiquetadas = {f["sha1"]: f for f in leer_csv(raiz / "REPORTE" / "metricas_etiquetadas.csv")}
    envolventes = {f["sha1"]: f for f in leer_csv(raiz / "REPORTE" / "metricas_envolvente.csv")}
    filas = []
    for sha, e in envolventes.items():
        b = etiquetadas.get(sha)
        if not b:
            continue
        filas.append({
            "y": 1.0 if b["etiqueta"] == "sismo" else 0.0,
            "est": b["estacion"],
            "log_rms": math.log(max(1.0, float(b["rms"]))),
            "log_kurt": math.log(max(1.0, float(b["curtosis"]))),
            "fdom": float(b["frecuencia_dom_hz"]), "dur": float(b["duracion_s"]),
            "n_lleg": float(e["n_llegadas"]), "sep": float(e["separa_llegadas_s"]),
            "p2p1": float(e["pico2_sobre_pico1"]), "t_sub": float(e["t_subida_s"]),
            "t_cai": float(e["t_caida_s"]), "dur30": float(e["dur_sobre_30_s"]),
            "ebaja": float(e["energia_baja"]), "ealta": float(e["energia_alta"]),
            "stalta": float(e["sta_lta_max"]),
        })
    X = np.array([[f[c] for c in CAMPOS] for f in filas], dtype=float)
    y = np.array([f["y"] for f in filas], dtype=float)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Xs = (X - mu) / sd
    w = np.zeros(X.shape[1]); b = 0.0
    for _ in range(4000):
        p = 1/(1+np.exp(-(Xs @ w + b))); g = p - y
        w -= 0.1 * (Xs.T @ g) / len(y); b -= 0.1 * g.mean()
    print(f"[PUNTAJE] modelo entrenado con {len(filas)} registros")
    return w, b, mu, sd


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    raiz = Path(argv[0]) if argv else RAIZ_POR_DEFECTO
    w, b, mu, sd = entrenar(raiz)

    pendientes = [
        r for r in leer_csv(raiz / "REPORTE" / "registros_unicos.csv")
        if r.get("estado_actual") == "pendiente"
    ]
    print(f"[PUNTAJE] pendientes: {len(pendientes)}")

    salida: List[Dict[str, str]] = []
    for indice, registro in enumerate(pendientes, start=1):
        carpeta = (registro.get("carpeta") or "").replace("/", os.sep)
        if not carpeta:
            continue
        ruta = raiz / carpeta / registro["archivo"]
        if not ruta.is_file():
            continue
        try:
            metricas = metricas_de(ruta)
        except Exception:
            continue
        if not metricas:
            continue
        vector = np.array([[metricas[c] for c in CAMPOS]])
        z = (vector - mu) / sd
        puntaje = float(1/(1+np.exp(-(z @ w + b))))
        salida.append({
            "puntaje": f"{puntaje:.4f}",
            "fecha": registro.get("fecha_evento", ""),
            "hora": registro.get("hora_evento", ""),
            "estacion": registro.get("estacion", ""),
            "serial": registro.get("serial", ""),
            "archivo": registro.get("archivo", ""),
            "carpeta": registro.get("carpeta", ""),
            "ruta_evt": str(ruta),
            "n_copias": registro.get("n_copias", ""),
            "fecha_confiable": registro.get("fecha_confiable", ""),
        })
        if indice % 250 == 0:
            print(f"[PUNTAJE] {indice}/{len(pendientes)} ...")

    salida.sort(key=lambda r: -float(r["puntaje"]))
    for posicion, fila in enumerate(salida, start=1):
        fila["orden"] = str(posicion)

    destino = raiz / "REPORTE" / "prioridad_pendientes.csv"
    temporal = destino.with_name("." + destino.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(salida)
    os.replace(temporal, destino)

    altos = sum(1 for f in salida if float(f["puntaje"]) >= 0.5)
    print(f"[PUNTAJE] puntuados: {len(salida)} | con puntaje >= 0,5: {altos}")
    print(f"[PUNTAJE] escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
