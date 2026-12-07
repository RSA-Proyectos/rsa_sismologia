# -*- coding: utf-8 -*-
"""
Clasifica como sismo los registros pendientes que tienen evidencia en el catálogo.

Escribe `estado_revision = sismo` y deja la evidencia en `match_catalogo`
(identificador del evento y diferencia en segundos), con `fecha_revision` a la
fecha del proceso. Se propaga a todas las copias de la misma huella y se respalda
cada log antes de tocarlo.

Uso:
    python clasificar_por_catalogo.py
    python clasificar_por_catalogo.py --simular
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
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
NOMBRE_LOG = "clasificacion_evt.csv"
RESULTADOS = {"coincide", "cerca"}


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def escribir_csv(ruta: Path, filas: List[Dict[str, str]]) -> None:
    columnas = list(filas[0].keys())
    temporal = ruta.with_name("." + ruta.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow(fila)
    os.replace(temporal, ruta)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Clasifica por evidencia de catálogo.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    indices = raiz / "REPORTE"

    evidencias: Dict[str, Dict[str, str]] = {}
    for fila in leer_csv(indices / "relacion_catalogo.csv"):
        if fila.get("estado_actual") != "pendiente":
            continue
        if fila.get("resultado") not in RESULTADOS:
            continue
        evidencias[fila["sha1"]] = fila

    print(f"[CATALOGO] pendientes con evidencia: {len(evidencias)}")

    copias: Dict[tuple, Dict[str, str]] = {}
    for fila in leer_csv(indices / "indice_evt.csv"):
        evidencia = evidencias.get(fila.get("sha1"))
        if evidencia:
            carpeta = os.path.dirname(fila["ruta_relativa"]).replace("/", os.sep)
            copias[(carpeta, (fila["archivo"] or "").strip().lower())] = evidencia

    por_carpeta: Dict[str, set] = defaultdict(set)
    for (carpeta, archivo) in copias:
        por_carpeta[carpeta].add(archivo)

    respaldos = indices / "respaldos" / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_catalogo")
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    filas_tocadas = 0
    logs_tocados = 0

    for carpeta, archivos in sorted(por_carpeta.items()):
        log = raiz / carpeta / NOMBRE_LOG
        if not log.is_file():
            continue
        filas = leer_csv(log)
        cambios = 0
        for fila in filas:
            nombre = (fila.get("archivo") or "").strip().lower()
            if nombre not in archivos:
                continue
            if (fila.get("estado_revision") or "").strip().lower() != "pendiente":
                continue
            cambios += 1
            if args.simular:
                continue
            evidencia = copias[(carpeta, nombre)]
            evento = evidencia.get("evento_catalogo", "")
            diferencia = evidencia.get("diferencia_s", "")
            fila["estado_revision"] = "sismo"
            fila["fecha_revision"] = ahora
            fila["match_catalogo"] = f"catalogo {evento} ({diferencia}s)"
        if cambios:
            logs_tocados += 1
            filas_tocadas += cambios
            if not args.simular:
                destino = respaldos / carpeta / (NOMBRE_LOG + ".bak")
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(log, destino)
                escribir_csv(log, filas)

    print(f"[CATALOGO] logs afectados : {logs_tocados}")
    print(f"[CATALOGO] filas marcadas : {filas_tocadas}")
    if args.simular:
        print("[CATALOGO] SIMULACIÓN: no se escribió nada")
    else:
        print(f"[CATALOGO] respaldos      : {respaldos}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
