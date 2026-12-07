import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

# -*- coding: utf-8 -*-
"""
Paquete acel_rsa: Réplica en Python de la suite MATLAB Acel-RSA y utilidades
Kinemetrics (KW2ASC, KW2CNTS, KWPHF) para la Red Sísmica de Alerta (RSA).
"""
