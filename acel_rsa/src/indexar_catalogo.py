# -*- coding: utf-8 -*-
"""
Indexa los eventos del catálogo sísmico (`E:\\Mi unidad\\DIA`) para los días que
tienen registros acelerográficos clasificados como sismo.

El catálogo diario está en:
    DIA\\<AAAA>\\<AAAA>_<MM>\\<AAAA>_<MM>_<DD>\\<AAAAMMDD>000000.csv
y cada línea es un evento: índice; archivo.sis; tipo; tokens de estación...

Salida: <raiz>\\REPORTE\\catalogo_eventos.csv
        (día, archivo de catálogo, fecha-hora del evento, tipo)

Uso:
    python indexar_catalogo.py
    python indexar_catalogo.py --tolerancia-dias 0
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
DIA_POR_DEFECTO = Path(r"E:\Mi unidad\DIA")
COLUMNAS = ["dia", "archivo_catalogo", "evento_fecha_hora", "tipo", "estaciones"]


def dias_con_sismos(raiz: Path, solo_fiables: bool = True) -> Set[str]:
    dias: Set[str] = set()
    with (raiz / "REPORTE" / "registros_unicos.csv").open("r", encoding="utf-8-sig", newline="") as fp:
        for fila in csv.DictReader(fp):
            if fila.get("estado_actual") != "sismo":
                continue
            if solo_fiables and fila.get("fecha_confiable") != "si":
                continue
            fecha = (fila.get("fecha_evento") or "").strip()
            if len(fecha) == 10:
                dias.add(fecha)
    return dias


def ruta_catalogo(dia: str, base: Path) -> Optional[Path]:
    anio, mes, d = dia[:4], dia[5:7], dia[8:10]
    candidatos = [
        base / anio / f"{anio}_{mes}" / f"{anio}_{mes}_{d}" / f"{anio}{mes}{d}000000.csv",
        base / anio / f"{anio}{mes}{d}000000.csv",
    ]
    for ruta in candidatos:
        if ruta.is_file():
            return ruta
    return None


def eventos_de(ruta: Path, dia: str) -> List[Dict[str, str]]:
    filas: List[Dict[str, str]] = []
    try:
        with ruta.open("r", encoding="latin-1", newline="") as fp:
            for linea in csv.reader(fp, delimiter=";"):
                if len(linea) < 3:
                    continue
                coincidencia = re.match(r"^(\d{8})_(\d{6})", (linea[1] or "").strip())
                if not coincidencia:
                    continue
                momento = datetime.strptime(coincidencia.group(1) + coincidencia.group(2), "%Y%m%d%H%M%S")
                estaciones = sorted({
                    token.strip()[:4]
                    for token in linea[3:]
                    if token.strip() and token.strip() != "-"
                })
                filas.append({
                    "dia": dia,
                    "archivo_catalogo": str(ruta),
                    "evento_fecha_hora": momento.strftime("%Y-%m-%d %H:%M:%S"),
                    "tipo": (linea[2] or "").strip().upper(),
                    "estaciones": "|".join(estaciones),
                })
    except Exception as error:  # noqa: BLE001
        print(f"[CATALOGO] aviso: {ruta}: {error}")
    return filas


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Indexa eventos del catálogo para los días con sismos.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    parser.add_argument("--dia", default=str(DIA_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    base = Path(args.dia)
    dias = sorted(dias_con_sismos(raiz))
    print(f"[CATALOGO] días con sismos clasificados: {len(dias)}")

    filas: List[Dict[str, str]] = []
    sin_archivo = 0
    for indice, dia in enumerate(dias, start=1):
        ruta = ruta_catalogo(dia, base)
        if ruta is None:
            sin_archivo += 1
        else:
            filas.extend(eventos_de(ruta, dia))
        if indice % 50 == 0:
            print(f"[CATALOGO] {indice}/{len(dias)} días · eventos: {len(filas)}")

    destino = raiz / "REPORTE" / "catalogo_eventos.csv"
    temporal = destino.with_name("." + destino.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)
    os.replace(temporal, destino)

    print(f"[CATALOGO] días sin archivo de catálogo: {sin_archivo}")
    print(f"[CATALOGO] eventos indexados: {len(filas)}")
    print(f"[CATALOGO] escrito: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
