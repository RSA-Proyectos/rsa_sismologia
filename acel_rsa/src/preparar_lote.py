# -*- coding: utf-8 -*-
"""
Prepara un lote de clasificación en el formato que carga Acel-RSA.

Toma los registros pendientes con una sugerencia dada, ordena por fecha (primero
las fechas confiables) y escribe un CSV con `ruta_evt` y `procesar` listo para
`Archivo -> Abrir Lista CSV...`.

Uso:
    python preparar_lote.py --numero 3 --sugerencia sismo --cantidad 400
    python preparar_lote.py --numero 1 --sugerencia ruido --cantidad 600
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
COLUMNAS_ENTRADA = ["ruta_evt", "procesar", "fecha", "hora", "estacion", "serial", "archivo", "carpeta_original"]


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def construir(raiz: Path, sugerencia: str, cantidad: int,
              solo_fiable: bool = False, solo_no_fiable: bool = False) -> List[Dict[str, str]]:
    registros = leer_csv(raiz / "REPORTE" / "registros_unicos.csv")
    candidatos = []
    for r in registros:
        if r.get("estado_actual") != "pendiente" or (r.get("sugerencia") or "") != sugerencia:
            continue
        fiable = r.get("fecha_confiable") == "si"
        if solo_fiable and not fiable:
            continue
        if solo_no_fiable and fiable:
            continue
        candidatos.append(r)
    candidatos.sort(key=lambda r: (
        0 if r.get("fecha_confiable") == "si" else 1,
        r.get("fecha_evento", ""),
        r.get("hora_evento", ""),
    ))

    lote: List[Dict[str, str]] = []
    for registro in candidatos:
        if len(lote) >= cantidad:
            break
        carpeta = (registro.get("carpeta") or "").replace("/", os.sep)
        if not carpeta:
            continue
        ruta = raiz / carpeta / registro["archivo"]
        if not ruta.is_file():
            continue
        lote.append({
            "ruta_evt": str(ruta),
            "procesar": "1",
            "fecha": registro.get("fecha_evento", ""),
            "hora": registro.get("hora_evento", ""),
            "estacion": registro.get("estacion", ""),
            "serial": registro.get("serial", ""),
            "archivo": registro.get("archivo", ""),
            "carpeta_original": registro.get("origen_sugerencia", ""),
        })
    return lote


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Prepara un lote de clasificación.")
    parser.add_argument("--numero", type=int, required=True, help="número de lote")
    parser.add_argument("--sugerencia", default="sismo", choices=["sismo", "ruido"])
    parser.add_argument("--cantidad", type=int, default=400)
    parser.add_argument("--solo-fiable", action="store_true",
                        help="excluye los registros con fecha no confiable (reloj 1980)")
    parser.add_argument("--solo-no-fiable", action="store_true",
                        help="solo registros con fecha no confiable (reloj 1980)")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    lote = construir(raiz, args.sugerencia, args.cantidad, args.solo_fiable, args.solo_no_fiable)
    if not lote:
        print("[LOTE] no hay pendientes con esa sugerencia")
        return 1

    destino = raiz / "REPORTE" / f"lote_{args.numero:02d}_{args.sugerencia}.csv"
    if destino.exists():
        print(f"[LOTE] ya existe {destino}; usa otro número")
        return 2

    with destino.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS_ENTRADA, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(lote)

    print(f"[LOTE] archivos: {len(lote)}")
    print(f"[LOTE] fechas  : {lote[0]['fecha']} -> {lote[-1]['fecha']}")
    print(f"[LOTE] escrito : {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
