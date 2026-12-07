# -*- coding: utf-8 -*-
"""
Lanzador puente de Acel-RSA Python para ejecución independiente (`lanzar_acel_rsa.bat`).
El subprograma canónico vive en `procesamiento/src/subprogramas/acel_rsa.py`.
"""

from pathlib import Path
import sys

_DIR_SUBP = str(Path(__file__).resolve().parent.parent.parent / "procesamiento" / "src" / "subprogramas")
if _DIR_SUBP not in sys.path:
    sys.path.insert(0, _DIR_SUBP)

from acel_rsa import VentanaAcelRSA, WidgetAcelRSAIntegrado, main

if __name__ == "__main__":
    raise SystemExit(main())
