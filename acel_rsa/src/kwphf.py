# -*- coding: utf-8 -*-
"""
CLI equivalente en Python a KWPHF32.exe / KWPHF.EXE.

Uso compatible:
    python kwphf.py IN001.EVT [-O dir_salida]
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

from motores.rsa_kinemetrics_evt import exportar_kwphf


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KWPHF32.exe: extrae y formatea la cabecera completa (.HDR) de un archivo .EVT."
    )
    parser.add_argument("archivo_evt", help="Ruta al archivo .EVT de Kinemetrics.")
    parser.add_argument("-O", "--salida", default=None, help="Directorio de salida (por defecto el del .EVT).")
    args, _desconocidos = parser.parse_known_args(argv)

    archivo_hdr = exportar_kwphf(Path(args.archivo_evt), directorio_salida=args.salida)
    print(f"[KWPHF-PY] Generado: {archivo_hdr}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
