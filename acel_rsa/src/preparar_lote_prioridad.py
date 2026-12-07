# -*- coding: utf-8 -*-
"""
Prepara un lote de revisión ordenado por el puntaje del modelo.

Lee `prioridad_pendientes.csv`, descarta lo que ya no está pendiente y escribe un
CSV con `ruta_evt` y `procesar` para cargar en Acel-RSA.

Uso:
    python preparar_lote_prioridad.py --numero 14 --cantidad 400
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
COLUMNAS = ["ruta_evt", "procesar", "fecha", "hora", "estacion", "serial", "archivo", "puntaje"]


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Lote priorizado por el modelo.")
    parser.add_argument("--numero", type=int, required=True)
    parser.add_argument("--cantidad", type=int, default=400)
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    indices = raiz / "REPORTE"

    pendientes = {
        (r.get("carpeta", "").replace("/", os.sep), r.get("archivo", ""))
        for r in leer_csv(indices / "registros_unicos.csv")
        if r.get("estado_actual") == "pendiente"
    }

    prioridad = leer_csv(indices / "prioridad_pendientes.csv")
    restantes = [
        p for p in prioridad
        if (p.get("carpeta", "").replace("/", os.sep), p.get("archivo", "")) in pendientes
    ]
    lote = restantes[: args.cantidad]
    if not lote:
        print("[LOTE] no quedan registros priorizados pendientes")
        return 1

    destino = indices / f"lote_{args.numero:02d}_prioridad.csv"
    if destino.exists():
        print(f"[LOTE] ya existe {destino}; usa otro número")
        return 2

    with destino.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        for fila in lote:
            escritor.writerow({c: fila.get(c, "") for c in COLUMNAS})

    print(f"[LOTE] pendientes con puntaje: {len(restantes)}")
    print(f"[LOTE] archivos en el lote   : {len(lote)}")
    print(f"[LOTE] puntaje               : {lote[0]['puntaje']} -> {lote[-1]['puntaje']}")
    print(f"[LOTE] escrito               : {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
