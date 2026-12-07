# -*- coding: utf-8 -*-
"""
Utilidad Python equivalente a KWPARD.EXE (Altus Print Formatted Parameters Utility).

Lee archivos binarios .PAR (o la sección de parámetros de cualquier archivo .EVT)
de instrumentos Altus (K2, Etna, Mt. Whitney, Makalu, QDR, ROCK) y genera el
archivo de parámetros legible .FPR, con soporte adicional de exportación JSON.
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from typing import Optional

from motores.rsa_kinemetrics_evt import formatear_par_fpr, leer_par


def exportar_kwpard(
    ruta_par_o_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    exportar_json: bool = False,
) -> Path:
    """Convierte un archivo binario .PAR (o cabecera .EVT) en texto legible .FPR."""
    ruta = Path(ruta_par_o_evt)
    par = leer_par(ruta)
    dir_out = Path(directorio_salida) if directorio_salida else ruta.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    archivo_fpr = dir_out / f"{ruta.stem}.FPR"
    archivo_fpr.write_text(formatear_par_fpr(par), encoding="latin-1")

    if exportar_json:
        datos = asdict(par)
        datos.pop("cabecera_cruda", None)
        datos["ruta_archivo"] = str(par.ruta_archivo) if par.ruta_archivo else None
        for ch in datos.get("canales", {}).values():
            ch.pop("cuentas_crudas", None)
        archivo_json = dir_out / f"{ruta.stem}_par.json"
        archivo_json.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")

    return archivo_fpr


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KWPARD.EXE: decodifica archivos binarios .PAR/.EVT a .FPR."
    )
    parser.add_argument("entrada", help="Archivo .PAR o .EVT de entrada")
    parser.add_argument("-H", "--guardar", action="store_true", help="Escribir archivo .FPR en disco")
    parser.add_argument("-o", "--salida", default=None, help="Directorio de salida opcional")
    parser.add_argument("--json", action="store_true", help="Exportar también resumen en JSON")
    args = parser.parse_args()

    ruta = Path(args.entrada)
    if args.guardar or args.salida or args.json:
        out = exportar_kwpard(ruta, directorio_salida=args.salida, exportar_json=args.json)
        print(f"[OK] {out}")
    else:
        par = leer_par(ruta)
        print(formatear_par_fpr(par))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
