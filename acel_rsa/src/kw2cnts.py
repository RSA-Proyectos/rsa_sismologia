# -*- coding: utf-8 -*-
"""
CLI equivalente en Python a KW2CNTS32.exe / KW2CNTS.EXE.

Uso compatible:
    python kw2cnts.py IN001.EVT [-G] [-N] [-C1] [-3] [-O dir_salida]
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

from motores.rsa_kinemetrics_evt import GRAVEDAD_KW_GAL, exportar_kw2cnts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KW2CNTS32.exe: convierte .EVT a gales (.1g1/.2g2/.3g3 con -G) o cuentas crudas (.1c1/.2c2/.3c3)."
    )
    parser.add_argument("archivo_evt", help="Ruta al archivo .EVT de Kinemetrics.")
    parser.add_argument("-G", "--gales", action="store_true", help="Exporta aceleración en gales (cm/s^2) en vez de cuentas.")
    parser.add_argument("--gravedad", type=float, default=GRAVEDAD_KW_GAL, help="Valor de g en gal (defecto: 981.0 como KW2CNTS32).")
    parser.add_argument("-O", "--salida", default=None, help="Directorio de salida (por defecto el del .EVT).")
    args, _desconocidos = parser.parse_known_args(argv)

    ruta = Path(args.archivo_evt)
    generados = exportar_kw2cnts(
        ruta,
        directorio_salida=args.salida,
        en_gales=args.gales,
        gravedad_gal=args.gravedad,
    )
    for clave, path_out in generados.items():
        print(f"[KW2CNTS-PY] Generado ({clave}): {path_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
