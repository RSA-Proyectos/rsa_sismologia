# -*- coding: utf-8 -*-
"""
Cruza los registros clasificados como sismo con los eventos del catálogo.

Usa el índice `catalogo_eventos.csv` y busca, para cada registro, el evento más
cercano en el tiempo. La tolerancia por defecto es de ±60 s (el disparo del
acelerógrafo puede caer unos segundos después del origen).

Salida: <raiz>\\REPORTE\\sismos_catalogo.csv

Uso:
    python cruzar_catalogo.py
    python cruzar_catalogo.py --tolerancia 60
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
COLUMNAS = [
    "fecha_evento", "hora_evento", "estacion", "serial", "archivo",
    "n_copias", "evento_catalogo", "tipo_catalogo", "diferencia_s",
    "resultado", "archivo_catalogo",
]


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Cruza sismos con el catálogo.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--tolerancia", type=int, default=60)
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    indices = raiz / "REPORTE"

    eventos: Dict[str, List[datetime]] = defaultdict(list)
    detalle: Dict[tuple, Dict[str, str]] = {}
    for fila in leer_csv(indices / "catalogo_eventos.csv"):
        dia = fila["dia"]
        momento = datetime.strptime(fila["evento_fecha_hora"], "%Y-%m-%d %H:%M:%S")
        eventos[dia].append(momento)
        detalle[(dia, momento)] = fila

    for dia in eventos:
        eventos[dia].sort()

    registros = [r for r in leer_csv(indices / "registros_unicos.csv")
                 if r.get("estado_actual") == "sismo" and r.get("fecha_confiable") == "si"]
    print(f"[CRUCE] sismos con fecha confiable: {len(registros)}")

    salida: List[Dict[str, str]] = []
    for registro in registros:
        fecha = registro.get("fecha_evento", "")
        hora = registro.get("hora_evento", "")
        if not fecha or not hora:
            continue
        try:
            momento = datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue

        candidatos = eventos.get(fecha, [])
        if not candidatos:
            resultado = "sin_catalogo_del_dia"
            diferencia = ""
            referencia = ""
            tipo = ""
            archivo = ""
        else:
            mas_cercano = min(candidatos, key=lambda e: abs((e - momento).total_seconds()))
            diferencia = int((mas_cercano - momento).total_seconds())
            datos = detalle[(fecha, mas_cercano)]
            referencia = datos["evento_fecha_hora"]
            tipo = datos["tipo"]
            archivo = datos["archivo_catalogo"]
            resultado = "coincide" if abs(diferencia) <= args.tolerancia else "sin_coincidencia"

        salida.append({
            "fecha_evento": fecha,
            "hora_evento": hora,
            "estacion": registro.get("estacion", ""),
            "serial": registro.get("serial", ""),
            "archivo": registro.get("archivo", ""),
            "n_copias": registro.get("n_copias", ""),
            "evento_catalogo": referencia,
            "tipo_catalogo": tipo,
            "diferencia_s": str(diferencia),
            "resultado": resultado,
            "archivo_catalogo": archivo,
        })

    destino = indices / "sismos_catalogo.csv"
    temporal = destino.with_name("." + destino.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(salida)
    os.replace(temporal, destino)

    total = len(salida)
    coinciden = sum(1 for f in salida if f["resultado"] == "coincide")
    sin_dia = sum(1 for f in salida if f["resultado"] == "sin_catalogo_del_dia")
    sin_coincidencia = total - coinciden - sin_dia
    print(f"[CRUCE] total              : {total}")
    print(f"[CRUCE] coincide (±{args.tolerancia}s): {coinciden} ({100*coinciden/max(1,total):.1f} %)")
    print(f"[CRUCE] sin coincidencia    : {sin_coincidencia}")
    print(f"[CRUCE] sin catálogo del día: {sin_dia}")
    print(f"[CRUCE] escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
