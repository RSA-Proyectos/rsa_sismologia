# -*- coding: utf-8 -*-
"""
Subpaquete `motores` de `procesamiento/src/librerias/`.

Agrupa los motores técnicos recuperados o migrados a Python 3.9 desde
software clásico (Fortran, DOS, Win16 y Win32), manteniendo limpia la raíz
de `librerias/` y evitando archivos monolíticos extensos:
- `rsa_fasthypo`: localización hipocentral migrada desde FASTHYPO (Fortran/DOS).
- `rsa_kinemetrics_evt`: lectura/escritura `.EVT` y `.PAR` (KW2ASC32/KW2CNTS32/KWHDRS.H).
- `rsa_kinemetrics_ssa`: lectura y conversión `.SSA` (SSA2ASC/ConverSSAtoEVT).
- `rsa_kinemetrics_comm`: comunicaciones Altus Monitor/Block Mode y XMODEM (QuickTalk).
"""

from .rsa_kinemetrics_evt import (
    ParametrosAltusPAR,
    RegistroEVT,
    escribir_evt_desde_series,
    escribir_par,
    formatear_par_fpr,
    leer_evt,
    leer_par,
)
from .rsa_kinemetrics_ssa import (
    RegistroSSA,
    exportar_ssa2asc,
    exportar_ssa_a_evt,
    exportar_ssa_a_mseed,
    leer_ssa,
)
from .rsa_kinemetrics_comm import (
    ClienteBlockModeAltus,
    ClienteMonitorAltus,
    TransporteSerial,
    TransporteSimuladorAltus,
    TransporteTCP,
)
