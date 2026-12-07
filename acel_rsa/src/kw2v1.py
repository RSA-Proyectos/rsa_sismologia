# -*- coding: utf-8 -*-
"""
Utilidad Python equivalente a KW2V1.EXE (Altus VOL1 File Converter).

Convierte un archivo Kinemetrics .EVT al formato estándar de tarjetas VOL1 (.V1)
definido en VOL1FMT.TXT (13 líneas ASCII, bloque entero 16I5, bloque real 8E13.6
y serie temporal en unidades g/10 en formato 10E13.6, terminando cada canal con '/&').
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from pathlib import Path
from typing import List, Optional
import numpy as np

from motores.rsa_kinemetrics_evt import RegistroEVT, leer_evt


MESES_ING = [
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
]


def _formatear_bloque_enteros(icor: List[int]) -> List[str]:
    """Formatea 100 enteros en 6 líneas de 16I5 + 1 línea de 4I5 (formato VOL1FMT.TXT)."""
    vals = (icor + [0] * 100)[:100]
    lineas: List[str] = []
    for i in range(0, 100, 16):
        chunk = vals[i : i + 16]
        lineas.append("".join(f"{int(v):5d}" for v in chunk))
    return lineas


def _formatear_bloque_reales(rcor: List[float]) -> List[str]:
    """Formatea 50 reales en 6 líneas de 8E13.6 + 1 línea de 2E13.6 (formato KW2V1)."""
    vals = (rcor + [0.0] * 50)[:50]
    lineas: List[str] = []
    for i in range(0, 50, 8):
        chunk = vals[i : i + 8]
        lineas.append("".join(f"{float(v):13.6e}" for v in chunk))
    return lineas


def generar_texto_v1(registro: RegistroEVT) -> str:
    """Genera el contenido completo del archivo VOL1 (.V1) para todos los canales grabados."""
    dt = registro.tiempo_inicio
    mes_str = MESES_ING[dt.month - 1]
    doy = dt.timetuple().tm_yday
    ms = dt.microsecond // 1000
    fecha_str = f"{mes_str} {dt.day:2d}, {dt.year:4d} ({doy:03d}) {dt.hour:2d}:{dt.minute:02d}:{dt.second:02d}.{ms:03d}"

    lat_abs = abs(registro.latitud)
    lat_hem = "N" if registro.latitud >= 0 else "S"
    lon_abs = abs(registro.longitud)
    lon_hem = "E" if registro.longitud >= 0 else "W"

    lat_deg = int(lat_abs)
    lat_min = int(round((lat_abs - lat_deg) * 60.0))
    lon_deg = int(lon_abs)
    lon_min = int(round((lon_abs - lon_deg) * 60.0))

    titulo = registro.comentario or registro.station_id or "ALTUS EVENT"
    fs = registro.frecuencia_muestreo if registro.frecuencia_muestreo > 0 else 100.0
    bloques_canales: List[str] = []

    for idx_ch, num_ch in enumerate(registro.canales_seleccionados, start=1):
        ch = registro.canales[num_ch]
        npts = int(ch.cuentas_crudas.size)
        dur = npts / fs if fs > 0 else 0.0
        nat_period = (1.0 / ch.frecuencia_natural_hz) if ch.frecuencia_natural_hz > 0 else 0.02

        # Datos en g/10 (es decir, valor en g multiplicado por 10.0) según VOL1FMT.TXT
        datos_g = ch.obtener_g(bits_ad=registro.bits_ad)
        datos_g10 = datos_g * 10.0
        rms_g10 = float(np.sqrt(np.mean(datos_g10 ** 2))) if datos_g10.size > 0 else 0.0

        # 13 líneas de cabecera ASCII (80 caracteres máximo c/u)
        lineas_ascii = [
            f"{str(registro.ruta_archivo)[:79]}",
            f"{titulo[:79]}",
            f"{fecha_str}",
            f"VOL 1  REC {registro.ruta_archivo.stem}",
            f"      STN {registro.station_id or str(num_ch).zfill(5):>5s}  {lat_abs:6.3f}{lat_hem}  {lon_abs:7.3f}{lon_hem}            S/N {registro.numero_serie:5d}",
            f"{registro.site_id[:79]}",
            f"COMP {num_ch} ({ch.chan_id}) AZ={ch.azimut}",
            f"{titulo[:40]}  {fecha_str}",
            f"HYPOCENTER:   0.000N    0.000E  H=   0.0KM  ML= 0.00",
            f"INSTR PERIOD = {nat_period:6.3f} SEC  DAMPING = {ch.amortiguamiento:5.3f}  SENSITIVITY = {ch.sensibilidad_vg:5.3f}",
            f"NO. OF POINTS = {npts:7d}  DURATION = {dur:6.3f}",
            "UNITS ARE SECONDS AND G/10",
            f"RMS OF DATA = {rms_g10:12.6e}",
        ]

        # 100 enteros (ICOR)
        icor = [0] * 100
        icor[0] = idx_ch            # tape file number
        icor[1] = 1                 # volume stage (1)
        icor[2] = idx_ch            # part number
        icor[4] = dt.year           # year
        icor[5] = dt.month          # month
        icor[6] = dt.day            # day
        icor[7] = dt.year
        icor[8] = registro.numero_serie % 10000
        icor[9] = lat_deg
        icor[10] = lat_min
        icor[11] = lon_deg
        icor[12] = lon_min
        icor[27] = npts             # number of data points
        icor[28] = 17               # source code (Altus digital)

        # 50 reales (RCOR)
        rcor = [0.0] * 50
        rcor[0] = nat_period        # natural period (s)
        rcor[1] = ch.amortiguamiento
        rcor[2] = dur               # duration (s)
        rcor[4] = 0.1               # units scale (0.1 g)
        rcor[5] = ch.sensibilidad_vg
        rcor[8] = fs                # sampling rate (sps)

        # Serie temporal: 10 valores por línea en formato 13.6e
        lineas_datos: List[str] = []
        for i in range(0, datos_g10.size, 10):
            chunk = datos_g10[i : i + 10]
            lineas_datos.append("".join(f"{float(v):13.6e}" for v in chunk))

        bloque = (
            lineas_ascii
            + _formatear_bloque_enteros(icor)
            + _formatear_bloque_reales(rcor)
            + lineas_datos
            + ["", "/&"]
        )
        bloques_canales.append("\n".join(bloque))

    return "\n".join(bloques_canales) + "\n"


def exportar_kw2v1(
    ruta_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    motor: str = "kw_re",
) -> Path:
    """Equivalente Python de KW2V1.EXE: escribe archivo .V1 en disco."""
    reg = leer_evt(ruta_evt, motor=motor)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    archivo_v1 = dir_out / f"{reg.ruta_archivo.stem}.V1"
    archivo_v1.write_text(generar_texto_v1(reg), encoding="ascii")
    return archivo_v1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KW2V1.EXE: convierte archivos .EVT al formato VOL1 (.V1)."
    )
    parser.add_argument("entrada", help="Archivo .EVT de entrada")
    parser.add_argument("-o", "--salida", default=None, help="Directorio de salida opcional")
    args = parser.parse_args()

    out = exportar_kw2v1(args.entrada, directorio_salida=args.salida)
    print(f"[OK] {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
