# -*- coding: utf-8 -*-
"""
Marca como «heredado» un bloque de registros que ya venía clasificado por carpeta.

Se usa para aceptar la etiqueta de la carpeta sin revisión manual. El estado
queda igual (`ruido` o `sismo`), pero **sin `fecha_revision`**, de modo que se
distingue de lo revisado por el analista (que sí la tiene).

Solo cambia `estado_revision` de los registros que estaban `pendiente`; respalda
cada log antes de tocarlo.

Uso:
    python marcar_heredados.py --sugerencia ruido
    python marcar_heredados.py --sugerencia ruido --simular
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

    parser = argparse.ArgumentParser(description="Marca como heredados los registros de una carpeta tipo.")
    parser.add_argument("--sugerencia", default="ruido", choices=["ruido", "sismo"])
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    registros = [
        r for r in leer_csv(raiz / "REPORTE" / "registros_unicos.csv")
        if r.get("estado_actual") == "pendiente" and (r.get("sugerencia") or "") == args.sugerencia
    ]
    huellas = {r["sha1"] for r in registros if r.get("sha1")}
    print(f"[HEREDADO] registros únicos a marcar: {len(registros)} | huellas: {len(huellas)}")

    # Todas las copias de esas huellas
    por_carpeta: Dict[str, List[str]] = defaultdict(list)
    for fila in leer_csv(raiz / "REPORTE" / "indice_evt.csv"):
        if fila.get("sha1") in huellas:
            carpeta = os.path.dirname(fila["ruta_relativa"]).replace("/", os.sep)
            por_carpeta[carpeta].append(fila["archivo"])

    respaldos = raiz / "REPORTE" / "respaldos" / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_heredado")
    filas_tocadas = 0
    logs_tocados = 0

    for carpeta, archivos in sorted(por_carpeta.items()):
        log = raiz / carpeta / NOMBRE_LOG
        if not log.is_file():
            continue
        filas = leer_csv(log)
        objetivos = {a.strip().lower() for a in archivos}
        cambios = 0
        for fila in filas:
            nombre = (fila.get("archivo") or "").strip().lower()
            if nombre in objetivos and (fila.get("estado_revision") or "").strip().lower() == "pendiente":
                if not args.simular:
                    fila["estado_revision"] = args.sugerencia
                    fila["fecha_revision"] = ""   # sin fecha = heredado, no revisado
                cambios += 1
        if cambios:
            filas_tocadas += cambios
            logs_tocados += 1
            if not args.simular:
                destino = respaldos / carpeta / (NOMBRE_LOG + ".bak")
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(log, destino)
                escribir_csv(log, filas)

    print(f"[HEREDADO] logs afectados : {logs_tocados}")
    print(f"[HEREDADO] filas marcadas : {filas_tocadas}")
    if args.simular:
        print("[HEREDADO] SIMULACIÓN: no se escribió nada")
    else:
        print(f"[HEREDADO] respaldos      : {respaldos}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
