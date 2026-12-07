# -*- coding: utf-8 -*-
"""
Cierra un lote de clasificación: verifica, repara y propaga.

Hace en un solo paso lo que toca después de que el analista clasifica un lote
cargado en Acel-RSA:

1. Lee el estado que quedó en el `clasificacion_evt.csv` de cada archivo.
2. Repara el `sha1` que la app deja vacío al guardar (se recalcula del archivo).
3. Propaga el estado a todas las copias del mismo contenido (`sha1`), con respaldo.

Uso:
    python cerrar_lote.py --lista "...\\lote_02_sismo.csv"
    python cerrar_lote.py --lista ... --simular
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
NOMBRE_LOG = "clasificacion_evt.csv"
ESTADOS_VALIDOS = {"sismo", "ruido", "error", "dudoso"}


def leer_csv(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def escribir_csv(ruta: Path, filas: List[Dict[str, str]]) -> None:
    if not filas:
        return
    columnas = list(filas[0].keys())
    temporal = ruta.with_name("." + ruta.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow(fila)
    os.replace(temporal, ruta)


def sha1_de(ruta: Path) -> str:
    resumen = hashlib.sha1()
    with ruta.open("rb") as fp:
        for bloque in iter(lambda: fp.read(1024 * 1024), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def verificar_y_reparar(lista: List[Dict[str, str]]) -> Counter:
    """Comprueba el estado de cada archivo del lote y repara `sha1` vacíos."""
    estados: Counter = Counter()
    por_log: Dict[Path, List[Dict[str, str]]] = {}

    for fila in lista:
        ruta = Path(fila["ruta_evt"])
        log = ruta.parent / NOMBRE_LOG
        if not log.is_file():
            estados["(sin log)"] += 1
            continue
        if log not in por_log:
            por_log[log] = leer_csv(log)
        registros = por_log[log]
        encontrado = False
        for registro in registros:
            if (registro.get("archivo") or "").strip().lower() == ruta.name.lower():
                estado = (registro.get("estado_revision") or "").strip().lower()
                estados[estado or "(vacío)"] += 1
                if not (registro.get("sha1") or "").strip() and ruta.is_file():
                    registro["sha1"] = sha1_de(ruta)
                encontrado = True
                break
        if not encontrado:
            estados["(no figura en su log)"] += 1

    for log, registros in por_log.items():
        escribir_csv(log, registros)
    return estados


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Verifica, repara y propaga un lote clasificado.")
    parser.add_argument("--lista", required=True)
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    lista = leer_csv(Path(args.lista))
    print(f"[LOTE] archivos: {len(lista)}")

    estados = verificar_y_reparar(lista)
    for estado, total in estados.most_common():
        print(f"   {estado:<22} {total}")

    if args.simular:
        print("[LOTE] SIMULACIÓN: no se propagó")
        return 0

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from propagar_clasificacion import propagar  # type: ignore

    return propagar(raiz, Path(args.lista), simular=False)


if __name__ == "__main__":
    sys.exit(main())
