# -*- coding: utf-8 -*-
"""
Detecta contradicciones de estación por mes.

Dos reglas físicas que el archivo debe cumplir:
  1. Un serial no puede estar en dos estaciones el mismo mes.
  2. Una estación no puede tener dos seriales el mismo mes.

El contraste usa la evidencia disponible para cada registro: la carpeta donde
está archivado, la estación que declara la cabecera del `.EVT` y la estación que
se resolvió en el índice.

Salidas (en `REPORTE`):
  * `serial_mes_estaciones.csv`     — un serial, un mes, las estaciones que declara
  * `estacion_mes_seriales.csv`     — una estación, un mes, los seriales que declara
  * `contradicciones.csv`           — solo los casos imposibles, con la evidencia

Uso:
    python verificar_estaciones.py
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def escribir_csv(ruta: Path, columnas: List[str], filas: List[Dict[str, str]]) -> None:
    temporal = ruta.with_name("." + ruta.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: fila.get(c, "") for c in columnas})
    os.replace(temporal, ruta)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Contradicciones de estación por mes.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    indices = raiz / "REPORTE"
    registros = [
        r for r in leer_csv(indices / "indice_evt.csv")
        if (r.get("fecha_inicio") or "")[:4].isdigit()
        and int(r["fecha_inicio"][:4]) >= 1990
        and (r.get("serial") or "").strip()
    ]
    print(f"[VERIF] registros con fecha y serial: {len(registros)}")

    serial_mes: Dict[tuple, Counter] = defaultdict(Counter)
    estacion_mes: Dict[tuple, Counter] = defaultdict(Counter)
    cabecera_mes: Dict[tuple, Counter] = defaultdict(Counter)

    for r in registros:
        mes = r["fecha_inicio"][:7]
        serial = r["serial"].strip()
        estacion = (r.get("estacion") or "").strip() or "DESCONOCIDA"
        carpeta = (r.get("estacion_carpeta") or "").strip() or "DESCONOCIDA"
        cabecera = (r.get("estacion_cabecera") or "").strip() or "(sin código)"
        serial_mes[(serial, mes)][carpeta] += 1
        estacion_mes[(estacion, mes)][serial] += 1
        cabecera_mes[(serial, mes)][cabecera] += 1

    filas_serial: List[Dict[str, str]] = []
    for (serial, mes), conteo in sorted(serial_mes.items()):
        filas_serial.append({
            "serial": serial, "mes": mes,
            "n_estaciones_carpeta": str(len([k for k in conteo if k != "DESCONOCIDA"])),
            "estaciones_carpeta": " | ".join(f"{k}({v})" for k, v in conteo.most_common()),
            "n_registros": str(sum(conteo.values())),
        })

    filas_estacion: List[Dict[str, str]] = []
    for (estacion, mes), conteo in sorted(estacion_mes.items()):
        filas_estacion.append({
            "estacion": estacion, "mes": mes,
            "n_seriales": str(len(conteo)),
            "seriales": " | ".join(f"{k}({v})" for k, v in conteo.most_common()),
            "n_registros": str(sum(conteo.values())),
        })

    contradicciones: List[Dict[str, str]] = []
    for fila in filas_serial:
        if int(fila["n_estaciones_carpeta"]) > 1:
            contradicciones.append({
                "tipo": "serial_en_varias_estaciones",
                "clave": fila["serial"], "mes": fila["mes"],
                "detalle": fila["estaciones_carpeta"],
                "n_registros": fila["n_registros"],
            })
    for fila in filas_estacion:
        if fila["estacion"] != "DESCONOCIDA" and int(fila["n_seriales"]) > 1:
            contradicciones.append({
                "tipo": "estacion_con_varios_seriales",
                "clave": fila["estacion"], "mes": fila["mes"],
                "detalle": fila["seriales"],
                "n_registros": fila["n_registros"],
            })

    escribir_csv(indices / "serial_mes_estaciones.csv",
                 ["serial", "mes", "n_estaciones_carpeta", "estaciones_carpeta", "n_registros"],
                 filas_serial)
    escribir_csv(indices / "estacion_mes_seriales.csv",
                 ["estacion", "mes", "n_seriales", "seriales", "n_registros"],
                 filas_estacion)
    escribir_csv(indices / "contradicciones.csv",
                 ["tipo", "clave", "mes", "detalle", "n_registros"],
                 contradicciones)

    print(f"[VERIF] serial-mes evaluados : {len(filas_serial)}")
    print(f"[VERIF] estación-mes         : {len(filas_estacion)}")
    print(f"[VERIF] contradicciones      : {len(contradicciones)}")
    tipos = Counter(c["tipo"] for c in contradicciones)
    for k, v in tipos.items():
        print(f"   {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
