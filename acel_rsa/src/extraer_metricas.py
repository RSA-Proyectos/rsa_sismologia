# -*- coding: utf-8 -*-
"""
Extrae métricas de forma de onda de los registros ya clasificados.

Sirve para **calibrar** un clasificador con datos reales: se calculan las mismas
métricas que usa `metodos_rsa.clasificar_evento_sismico` (duración, RMS,
curtosis y frecuencia dominante) sobre registros cuya etiqueta ya conocemos, y
se guardan junto a esa etiqueta.

Salida: <raiz>\\REPORTE\\metricas_etiquetadas.csv

Uso:
    python extraer_metricas.py
    python extraer_metricas.py --limite 500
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
COLUMNAS = ["sha1", "archivo", "estacion", "serial", "fecha", "etiqueta",
            "duracion_s", "rms", "curtosis", "frecuencia_dom_hz", "n_canales"]


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def metricas_de(ruta_evt: Path) -> Optional[Dict[str, float]]:
    """Calcula las métricas sobre el canal de mayor energía."""
    from motores.rsa_kinemetrics_evt import leer_evt  # importación local: evita cargar todo al inicio

    registro = leer_evt(ruta_evt)
    frecuencia = float(registro.frecuencia_muestreo or 100.0)
    mejor: Optional[Dict[str, float]] = None

    for numero in registro.canales_seleccionados:
        canal = registro.canales.get(numero)
        if canal is None:
            continue
        datos = np.asarray(canal.cuentas_crudas, dtype=np.float64)
        if datos.size < 10:
            continue
        datos = datos - datos.mean()
        rms = float(np.sqrt(np.mean(datos ** 2)))
        duracion = datos.size / frecuencia
        desviacion = datos.std()
        curtosis = float(np.mean(((datos - datos.mean()) / desviacion) ** 4)) if desviacion > 0 else 0.0
        espectro = np.abs(np.fft.rfft(datos))
        frecuencias = np.fft.rfftfreq(datos.size, d=1.0 / frecuencia)
        dominante = float(frecuencias[int(np.argmax(espectro))]) if espectro.size else 0.0
        candidato = {
            "duracion_s": duracion,
            "rms": rms,
            "curtosis": curtosis,
            "frecuencia_dom_hz": dominante,
            "n_canales": float(len(registro.canales_seleccionados)),
        }
        if mejor is None or rms > mejor["rms"]:
            mejor = candidato
    return mejor


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Extrae métricas de los registros etiquetados.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--limite", type=int, default=0, help="0 = todos")
    parser.add_argument("--solo-fiables", action="store_true", default=True)
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    registros = [
        r for r in leer_csv(raiz / "REPORTE" / "registros_unicos.csv")
        if r.get("estado_actual") in ("sismo", "ruido")
        and (r.get("fecha_confiable") == "si")
    ]
    if args.limite:
        registros = registros[: args.limite]

    total = len(registros)
    print(f"[METRICAS] registros etiquetados: {total}")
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
        filas.append({
            "sha1": registro["sha1"],
            "archivo": registro["archivo"],
            "estacion": registro["estacion"],
            "serial": registro["serial"],
            "fecha": registro.get("fecha_evento", ""),
            "etiqueta": registro["estado_actual"],
            "duracion_s": f"{metricas['duracion_s']:.3f}",
            "rms": f"{metricas['rms']:.2f}",
            "curtosis": f"{metricas['curtosis']:.3f}",
            "frecuencia_dom_hz": f"{metricas['frecuencia_dom_hz']:.3f}",
            "n_canales": f"{metricas['n_canales']:.0f}",
        })
        if indice % 250 == 0:
            print(f"[METRICAS] {indice}/{total} ...")

    destino = raiz / "REPORTE" / "metricas_etiquetadas.csv"
    temporal = destino.with_name("." + destino.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)
    os.replace(temporal, destino)

    print(f"[METRICAS] filas: {len(filas)} | errores: {errores}")
    print(f"[METRICAS] escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
