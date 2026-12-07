# -*- coding: utf-8 -*-
"""
Rangos de fecha para los registros con reloj reseteado a 1980.

Un archivo reseteado no tiene fecha propia. Lo único comprobable es que el
evento ocurrió **después de la descarga anterior** y **antes de la descarga en
que apareció**. Este módulo calcula ese intervalo por sesión de descarga y, si
el archivo no tiene carpeta de descarga, intenta recuperar la fecha del nombre
del archivo (`AAAAMMDDHHMM` o `MMDDHHMM` + año de la carpeta).

Entrada : <raiz>\\REPORTE\\indice_evt.csv
Salida  : <raiz>\\REPORTE\\rangos_reset.csv

Uso:
    python rangos_reset.py
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
ANIO_MIN, ANIO_MAX = 1990, 2035
DIAS_VENTANA_DUDOSA = 1095  # más de 3 años se marca para revisión

COLUMNAS = [
    "serial", "estacion", "archivo", "ruta_relativa", "prefijo",
    "eventos_en_sesion", "posicion_sesion", "offset_sesion_s",
    "fecha_desde", "fecha_hasta", "dias_ventana", "ventana_dudosa",
    "fuente_rango", "fecha_nombre",
]


def fecha_de_carpeta(texto: str) -> Optional[datetime]:
    """Devuelve la fecha de una carpeta `AAAAMMDD` si es plausible."""
    if len(texto) != 8 or not texto.isdigit():
        return None
    try:
        fecha = datetime.strptime(texto, "%Y%m%d")
    except ValueError:
        return None
    return fecha if ANIO_MIN <= fecha.year <= ANIO_MAX else None


def anio_de_ruta(partes: List[str]) -> Optional[int]:
    for parte in reversed(partes):
        if len(parte) == 4 and parte.isdigit() and ANIO_MIN <= int(parte) <= ANIO_MAX:
            return int(parte)
    return None


def fecha_desde_nombre(nombre: str, partes: List[str]) -> Optional[datetime]:
    """Recupera la fecha del nombre: `AAAAMMDDHHMM`, `AAMMDDHHMM` o `MMDDHHMM`."""
    base = os.path.splitext(nombre)[0]
    if not base.isdigit():
        return None
    try:
        if len(base) == 12 and ANIO_MIN <= int(base[:4]) <= ANIO_MAX:
            return datetime.strptime(base, "%Y%m%d%H%M")
        if len(base) == 10 and 90 <= int(base[:2]) <= 99:
            return datetime.strptime(base, "%y%m%d%H%M")
        if len(base) == 8:
            if ANIO_MIN <= int(base[:4]) <= ANIO_MAX:
                return datetime.strptime(base, "%Y%m%d")
            anio = anio_de_ruta(partes)
            if anio:
                return datetime.strptime(f"{anio}{base}", "%Y%m%d%H%M")
    except ValueError:
        return None
    return None


def leer_indice(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def construir(filas: List[Dict[str, str]]) -> List[Dict[str, str]]:
    descargas_serial: Dict[str, set] = defaultdict(set)
    descargas_estacion: Dict[str, set] = defaultdict(set)

    for fila in filas:
        serial = (fila.get("serial") or "").strip()
        estacion = fila.get("estacion", "")
        for parte in fila["ruta_relativa"].split("/")[:-1]:
            fecha = fecha_de_carpeta(parte)
            if fecha:
                if serial:
                    descargas_serial[serial].add(fecha.date())
                if estacion:
                    descargas_estacion[estacion].add(fecha.date())

    for dicc in (descargas_serial, descargas_estacion):
        for clave in list(dicc):
            dicc[clave] = sorted(dicc[clave])

    reseteados = [f for f in filas if (f.get("fecha_inicio") or "").startswith("1980")]
    sesiones: Dict[Tuple[str, object, str], List[Dict[str, str]]] = defaultdict(list)

    for fila in reseteados:
        partes = fila["ruta_relativa"].split("/")
        descarga = None
        for parte in partes[:-1]:
            fecha = fecha_de_carpeta(parte)
            if fecha:
                descarga = fecha.date()
        if descarga is None:
            continue
        sesiones[((fila.get("serial") or "").strip(), descarga, (fila.get("archivo") or "")[:2])].append(fila)

    salida: List[Dict[str, str]] = []

    # 1) Sesiones con carpeta de descarga: rango [descarga anterior, descarga]
    for (serial, descarga, prefijo), grupo in sesiones.items():
        candidatas_serial = [d for d in descargas_serial.get(serial, []) if d < descarga]
        estacion = grupo[0].get("estacion", "")
        candidatas_estacion = [d for d in descargas_estacion.get(estacion, []) if d < descarga]
        candidatas = [d for d in (
            candidatas_serial[-1] if candidatas_serial else None,
            candidatas_estacion[-1] if candidatas_estacion else None,
        ) if d]
        desde = max(candidatas) if candidatas else None

        grupo.sort(key=lambda f: f["fecha_inicio"])
        base = datetime.strptime(grupo[0]["fecha_inicio"][:19], "%Y-%m-%d %H:%M:%S")
        dudosa = "si" if (desde is None or (descarga - desde).days > DIAS_VENTANA_DUDOSA) else "no"

        for posicion, fila in enumerate(grupo, start=1):
            momento = datetime.strptime(fila["fecha_inicio"][:19], "%Y-%m-%d %H:%M:%S")
            salida.append({
                "serial": serial,
                "estacion": estacion,
                "archivo": fila["archivo"],
                "ruta_relativa": fila["ruta_relativa"],
                "prefijo": prefijo,
                "eventos_en_sesion": str(len(grupo)),
                "posicion_sesion": str(posicion),
                "offset_sesion_s": str(int((momento - base).total_seconds())),
                "fecha_desde": str(desde) if desde else "",
                "fecha_hasta": str(descarga),
                "dias_ventana": str((descarga - desde).days) if desde else "",
                "ventana_dudosa": dudosa,
                "fuente_rango": "descarga",
                "fecha_nombre": "",
            })

    # 2) Reseteados sin carpeta de descarga: intentar el nombre del archivo
    sin_descarga = [f for f in reseteados
                    if not any(fecha_de_carpeta(p) for p in f["ruta_relativa"].split("/")[:-1])]
    for fila in sin_descarga:
        partes = fila["ruta_relativa"].split("/")[:-1]
        fecha = fecha_desde_nombre(fila["archivo"], partes)
        salida.append({
            "serial": (fila.get("serial") or "").strip(),
            "estacion": fila.get("estacion", ""),
            "archivo": fila["archivo"],
            "ruta_relativa": fila["ruta_relativa"],
            "prefijo": (fila.get("archivo") or "")[:2],
            "eventos_en_sesion": "",
            "posicion_sesion": "",
            "offset_sesion_s": "",
            "fecha_desde": str(fecha.date()) if fecha else "",
            "fecha_hasta": str(fecha.date()) if fecha else "",
            "dias_ventana": "0" if fecha else "",
            "ventana_dudosa": "si",
            "fuente_rango": "nombre" if fecha else "ninguna",
            "fecha_nombre": fecha.strftime("%Y-%m-%d %H:%M:%S") if fecha else "",
        })

    salida.sort(key=lambda r: (r["fecha_hasta"], r["serial"], r["archivo"]))
    return salida


def escribir(ruta: Path, filas: List[Dict[str, str]]) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name("." + ruta.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=COLUMNAS, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: fila.get(c, "") for c in COLUMNAS})
    os.replace(temporal, ruta)
    return ruta


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Rangos de fecha para registros reseteados.")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    indice = raiz / "REPORTE" / "indice_evt.csv"
    if not indice.is_file():
        print(f"[ERROR] no existe {indice}")
        return 2

    filas = leer_indice(indice)
    resultado = construir(filas)
    escribir(raiz / "REPORTE" / "rangos_reset.csv", resultado)

    from collections import Counter
    fuentes = Counter(r["fuente_rango"] for r in resultado)
    dudosas = sum(1 for r in resultado if r["ventana_dudosa"] == "si")
    ventanas = sorted(int(r["dias_ventana"]) for r in resultado if r["dias_ventana"])

    print(f"[RANGOS] archivos reseteados : {sum(1 for f in filas if (f.get('fecha_inicio') or '').startswith('1980'))}")
    print(f"[RANGOS] con rango           : {len(resultado)}")
    print(f"[RANGOS] origen              : {dict(fuentes)}")
    print(f"[RANGOS] ventana mediana     : {ventanas[len(ventanas)//2] if ventanas else '-'} días")
    print(f"[RANGOS] marcados dudosos    : {dudosas}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
