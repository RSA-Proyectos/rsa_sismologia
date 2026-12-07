# -*- coding: utf-8 -*-
"""
Propaga una clasificación ya revisada a todas las copias del mismo registro.

El analista clasifica **un** archivo (una copia). Los demás archivos con el mismo
contenido (`sha1`) siguen en su estado anterior. Este módulo copia el estado
revisado a todas esas copias, tocando **solo** la columna `estado_revision` de
cada `clasificacion_evt.csv`, y guarda un respaldo previo de cada log modificado.

Entrada : lista CSV con columna `ruta_evt` (la que se cargó en la app)
Salida  : logs actualizados + respaldos en `REPORTE/respaldos/`

Uso:
    python propagar_clasificacion.py --lista "...\\casos_raros_para_clasificar.csv"
    python propagar_clasificacion.py --lista ... --simular
"""

from __future__ import annotations

import argparse
import csv
import os
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
NOMBRE_LOG = "clasificacion_evt.csv"
ESTADOS_PROPAGABLES = {"sismo", "ruido", "error", "dudoso"}


def leer_csv(ruta: Path, **kwargs) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp, **kwargs))


def mapa_ruta_a_sha(raiz: Path) -> Dict[str, str]:
    """ruta relativa normalizada (minúsculas, separador '/') -> sha1."""
    mapa: Dict[str, str] = {}
    for fila in leer_csv(raiz / "REPORTE" / "indice_evt.csv"):
        clave = (fila.get("ruta_relativa") or "").strip().lower()
        if clave and fila.get("sha1"):
            mapa[clave] = fila["sha1"]
    return mapa


def estados_revisados(lista: Path, raiz: Path, mapa: Dict[str, str]) -> Dict[str, str]:
    """sha1 -> estado revisado, leyendo el log de cada archivo de la lista."""
    resultado: Dict[str, str] = {}
    sin_estado: List[str] = []
    for fila in leer_csv(lista):
        ruta = Path(fila["ruta_evt"])
        try:
            rel = ruta.relative_to(raiz).as_posix().lower()
        except ValueError:
            rel = str(ruta).replace(os.sep, "/").lower()
        sha = mapa.get(rel, "")
        if not sha:
            sin_estado.append(f"{ruta} (sin huella)")
            continue
        log = ruta.parent / NOMBRE_LOG
        if not log.is_file():
            sin_estado.append(f"{ruta} (sin log)")
            continue
        estado = ""
        for registro in leer_csv(log):
            if (registro.get("archivo") or "").strip().lower() == ruta.name.lower():
                estado = (registro.get("estado_revision") or "").strip().lower()
                break
        if estado in ESTADOS_PROPAGABLES:
            resultado[sha] = estado
        else:
            sin_estado.append(f"{ruta} (estado '{estado}')")
    if sin_estado:
        print(f"[AVISO] sin estado propagable: {len(sin_estado)}")
        for texto in sin_estado[:10]:
            print("   ", texto)
    return resultado


def respaldar(log: Path, raiz: Path, dir_respaldos: Path) -> Path:
    rel = log.relative_to(raiz)
    destino = dir_respaldos / rel
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(log, destino.with_suffix(destino.suffix + ".bak"))
    return destino


def escribir_log(log: Path, columnas: List[str], filas: List[Dict[str, str]]) -> None:
    temporal = log.with_name("." + log.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: fila.get(c, "") for c in columnas})
    os.replace(temporal, log)


def propagar(raiz: Path, lista: Path, simular: bool) -> int:
    mapa = mapa_ruta_a_sha(raiz)
    estados = estados_revisados(lista, raiz, mapa)
    if not estados:
        print("[ERROR] no se obtuvo ningún estado para propagar")
        return 2

    copias_por_sha: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for fila in leer_csv(raiz / "REPORTE" / "indice_evt.csv"):
        sha = fila.get("sha1")
        if sha in estados:
            copias_por_sha[sha].append(fila)

    por_carpeta: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for sha, copias in copias_por_sha.items():
        for copia in copias:
            carpeta = os.path.dirname(copia["ruta_relativa"]).replace("/", os.sep)
            por_carpeta[carpeta].append(copia)

    dir_respaldos = raiz / "REPORTE" / "respaldos" / datetime.now().strftime("%Y%m%d_%H%M%S")
    filas_cambiadas = 0
    logs_cambiados = 0

    for carpeta, copias in sorted(por_carpeta.items()):
        log = raiz / carpeta / NOMBRE_LOG
        if not log.is_file():
            print(f"[AVISO] sin log: {log}")
            continue
        filas = leer_csv(log)
        if not filas:
            continue
        columnas = list(filas[0].keys())
        cambios = 0
        for fila_log in filas:
            nombre = (fila_log.get("archivo") or "").strip().lower()
            for copia in copias:
                if nombre == (copia["archivo"] or "").strip().lower():
                    estado_nuevo = estados[copia["sha1"]]
                    if (fila_log.get("estado_revision") or "").strip().lower() != estado_nuevo:
                        if not simular:
                            fila_log["estado_revision"] = estado_nuevo
                        cambios += 1
                    break
        if cambios:
            logs_cambiados += 1
            filas_cambiadas += cambios
            if not simular:
                respaldar(log, raiz, dir_respaldos)
                escribir_log(log, columnas, filas)

    print(f"[PROPAGAR] registros revisados : {len(estados)}")
    print(f"[PROPAGAR] carpetas afectadas  : {logs_cambiados}")
    print(f"[PROPAGAR] filas cambiadas     : {filas_cambiadas}")
    if simular:
        print("[PROPAGAR] SIMULACIÓN: no se escribió nada")
    else:
        print(f"[PROPAGAR] respaldos           : {dir_respaldos}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Propaga la clasificación a todas las copias.")
    parser.add_argument("--lista", required=True, help="CSV con la columna ruta_evt")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--simular", action="store_true", help="no escribe, solo cuenta")
    args = parser.parse_args(argv)

    return propagar(Path(args.raiz), Path(args.lista), args.simular)


if __name__ == "__main__":
    sys.exit(main())
