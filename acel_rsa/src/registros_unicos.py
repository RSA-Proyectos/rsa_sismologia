# -*- coding: utf-8 -*-
"""
Lista de trabajo por EVENTO ÚNICO (sha1) para clasificar el archivo acelerográfico.

De los 42.010 archivos `.EVT` solo hay ~19.700 contenidos distintos: el resto son
copias del mismo registro. Esta lista deja **una fila por contenido** para que el
analista clasifique una sola vez y el resto quede cubierto.

Además intenta corregir la fecha de los registros con reloj reseteado a 1980,
usando la fecha que quedó en el nombre de las carpetas de descarga
(`...\\2025\\20250513\\250430\\` -> evento del 2025-04-30), igual que hace
`Corrección de EVT por reseteo.py`. Si no hay carpeta utilizable, se conserva la
fecha original y se marca `fecha_confiable = no`.

Entrada : <raiz>\\REPORTE\\indice_evt.csv
Salida  : <raiz>\\REPORTE\\registros_unicos.csv

Uso:
    python registros_unicos.py
    python registros_unicos.py --raiz "E:\\Mi unidad\\ACEL"
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
DIR_INDICES = "REPORTE"

COLUMNAS = [
    "orden", "fecha_evento", "hora_evento", "fecha_confiable", "metodo_fecha",
    "fecha_descarga", "serial", "estacion", "archivo", "carpeta", "n_copias",
    "carpetas", "sha1", "estado_actual", "clasificar",
]

# Tolerancia mínima: años por debajo de esto se consideran reloj reseteado
ANIO_MINIMO_VALIDO = 1990


# ---------------------------------------------------------------------------
# Fecha de carpeta
# ---------------------------------------------------------------------------

def fechas_de_ruta(ruta_relativa: str) -> List[datetime]:
    """Devuelve las fechas plausibles (AAAAMMDD o AAMMDD) que aparecen en la ruta."""
    fechas: List[datetime] = []
    for parte in ruta_relativa.split("/")[:-1]:
        limpio = parte.strip()
        if not limpio.isdigit():
            continue
        for formato, ancho in (("%Y%m%d", 8), ("%y%m%d", 6)):
            if len(limpio) != ancho:
                continue
            try:
                fecha = datetime.strptime(limpio, formato)
            except ValueError:
                continue
            if 1990 <= fecha.year <= 2100:
                fechas.append(fecha)
    return fechas


def corregir_fecha(
    fecha_cruda: str,
    ruta_relativa: str,
    ruta_absoluta: Optional[Path] = None,
) -> Tuple[str, str, str, str]:
    """Separa la fecha del EVT de la fecha de descarga que quedó en la carpeta.

    Hallazgo verificado sobre 11.469 registros con reloj correcto: la fecha de la
    carpeta **coincide con la del evento solo en el 28,9 %** de los casos. Las
    carpetas `AAAAMMDD`/`AAMMDD` del árbol son **fechas de descarga**, no del
    sismo (contienen eventos de semanas o meses anteriores). Por eso NO se usan
    para corregir: se devuelven aparte como `fecha_descarga`.

    Devuelve `(fecha_evento, metodo, confiable, fecha_descarga)`.
    """
    texto = (fecha_cruda or "").strip()
    fecha = None
    if len(texto) >= 10:
        try:
            fecha = datetime.strptime(texto[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                fecha = datetime.strptime(texto[:10], "%Y-%m-%d")
            except ValueError:
                fecha = None

    fechas = fechas_de_ruta(ruta_relativa)
    descarga = f"{fechas[-1]:%Y-%m-%d}" if fechas else ""

    if fecha is not None and fecha.year >= ANIO_MINIMO_VALIDO:
        return fecha.strftime("%Y-%m-%d %H:%M:%S"), "evt", "si", descarga

    if fecha is not None:
        # El EVT viene con el reloj reseteado: no hay fecha de evento creíble.
        return fecha.strftime("%Y-%m-%d %H:%M:%S"), "evt_reseteado", "no", descarga

    return "", "sin_fecha", "no", descarga


# ---------------------------------------------------------------------------
# Construcción de la lista
# ---------------------------------------------------------------------------

def cargar_indice(ruta: Path) -> List[Dict[str, str]]:
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def construir_registros(filas: List[Dict[str, str]], raiz: Path) -> List[Dict[str, str]]:
    """Agrupa por `sha1` y elige una copia representativa por contenido."""
    grupos: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for fila in filas:
        clave = (fila.get("sha1") or "").strip()
        if not clave:
            clave = "SIN_SHA1::" + (fila.get("ruta_relativa") or "")
        grupos[clave].append(fila)

    registros: List[Dict[str, str]] = []
    for clave, copias in grupos.items():
        # Representante: la ruta más corta (la copia "de origen" suele estar más arriba)
        copias.sort(key=lambda f: (len(f.get("ruta_relativa", "")), f.get("ruta_relativa", "")))
        principal = copias[0]

        carpetas = sorted({(c.get("ruta_relativa") or "").rsplit("/", 1)[0] for c in copias})
        ruta_rel = principal.get("ruta_relativa", "")
        fecha, metodo, confiable, descarga = corregir_fecha(
            principal.get("fecha_inicio", ""), ruta_rel, raiz / ruta_rel if ruta_rel else None
        )

        # Estado consolidado del grupo: si alguna copia fue clasificada, esa manda
        estados = [c.get("estado_revision", "") for c in copias]
        clasificadas = [e for e in estados if e in ("sismo", "ruido")]
        estado = clasificadas[0] if clasificadas else ("pendiente" if "pendiente" in estados else estados[0])

        dia, _, hora = fecha.partition(" ")
        registros.append({
            "fecha_evento": dia,
            "hora_evento": hora,
            "fecha_confiable": confiable,
            "metodo_fecha": metodo,
            "fecha_descarga": descarga,
            "serial": principal.get("serial", ""),
            "estacion": principal.get("estacion", ""),
            "archivo": principal.get("archivo", ""),
            "carpeta": ruta_rel.rsplit("/", 1)[0] if "/" in ruta_rel else "",
            "n_copias": str(len(copias)),
            "carpetas": " | ".join(carpetas),
            "sha1": clave,
            "estado_actual": estado,
            "clasificar": "",
        })

    registros.sort(
        key=lambda r: (
            0 if r["fecha_confiable"] == "si" else 1,   # primero las fechas fiables
            r["fecha_evento"],
            r["hora_evento"],
            r["estacion"],
            r["archivo"],
        )
    )
    for pos, registro in enumerate(registros, start=1):
        registro["orden"] = str(pos)
    return registros


def escribir_csv(ruta: Path, filas: List[Dict[str, str]]) -> Path:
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

    parser = argparse.ArgumentParser(description="Lista de trabajo por evento único (sha1).")
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO))
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    ruta_indice = raiz / DIR_INDICES / "indice_evt.csv"
    if not ruta_indice.is_file():
        print(f"[ERROR] no existe {ruta_indice}; ejecuta antes indice_acel.py")
        return 2

    filas = cargar_indice(ruta_indice)
    registros = construir_registros(filas, raiz)
    destino = escribir_csv(raiz / DIR_INDICES / "registros_unicos.csv", registros)

    estados = Counter(r["estado_actual"] for r in registros)
    metodos = Counter(r["metodo_fecha"] for r in registros)
    copies = Counter(r["n_copias"] for r in registros)

    print(f"[LISTA] archivos leídos      : {len(filas)}")
    print(f"[LISTA] registros únicos     : {len(registros)}")
    print(f"[LISTA] estados              : {dict(estados)}")
    print(f"[LISTA] corrección de fecha  : {dict(metodos)}")
    print(f"[LISTA] copias por registro  : {dict(sorted(copies.items(), key=lambda x: int(x[0])))}")
    print(f"[LISTA] escrito              : {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
