# -*- coding: utf-8 -*-
"""
CLI equivalente en Python a KW2ASC32.exe / KW2ASC.EXE.

Uso compatible:
    python kw2asc.py IN001.EVT [-H] [-O dir_salida]
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from pathlib import Path
import sys

from motores.rsa_kinemetrics_evt import exportar_kw2asc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KW2ASC32.exe: convierte archivos .EVT a ASCII en Voltios (.001/.002/.003), .HDR y .SHD."
    )
    parser.add_argument("archivo_evt", help="Ruta al archivo .EVT de Kinemetrics.")
    parser.add_argument("-H", "--header", action="store_true", help="Genera archivo de cabecera completa (.HDR).")
    parser.add_argument("--sin-shd", action="store_true", help="No genera archivo de cabecera corta (.SHD).")
    parser.add_argument("-O", "--salida", default=None, help="Directorio de salida (por defecto el del .EVT).")
    args, _desconocidos = parser.parse_known_args(argv)

    ruta = Path(args.archivo_evt)
    generados = exportar_kw2asc(
        ruta,
        directorio_salida=args.salida,
        generar_hdr=args.header or True,
        generar_shd=not args.sin_shd,
    )
    for clave, path_out in generados.items():
        print(f"[KW2ASC-PY] Generado ({clave}): {path_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
