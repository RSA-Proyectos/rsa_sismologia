# -*- coding: utf-8 -*-
"""
Utilidad Python equivalente a KWSUM.EXE (Altus Print Formatted Summary Utility).

Genera el resumen formateado (.SUM) de un archivo Kinemetrics .EVT (o de una
carpeta completa) con fechas de inicio/disparo, duración, frames, scans y
valores pico (MaxPeak / MinPeak en Voltios y opcionalmente en gales) con sus
instantes exactos en segundos.
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from motores.rsa_kinemetrics_evt import (
    GRAVEDAD_CUENCA_GAL,
    RegistroEVT,
    _formatear_fecha_kw,
    leer_evt,
)


def generar_texto_sum(
    registro: RegistroEVT,
    incluir_gales: bool = False,
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
) -> str:
    """Genera el texto formateado equivalente a KWSUM.EXE (.SUM)."""
    ahora = datetime.now().strftime("%m/%d/%Y %H:%M")
    ch_sel_txt = " ".join(str(c) for c in registro.canales_seleccionados)
    fs = registro.frecuencia_muestreo if registro.frecuencia_muestreo > 0 else 100.0
    n_scans = registro.num_muestras if registro.num_muestras > 0 else registro.nscans_hdr

    etiquetas_flags: List[str] = []
    if registro.es_srt:
        etiquetas_flags.append("SRT")
    elif registro.es_functional_test:
        etiquetas_flags.append("FT")
    if registro.es_trigger_data:
        etiquetas_flags.append("TRIG_DATA")
    sufijo_flags = f"   [{', '.join(etiquetas_flags)}]" if etiquetas_flags else ""

    lineas = [
        f"KWSUM:  {registro.ruta_archivo}   {ahora}",
        f"Altus {registro.instrumento}  Serial number: {registro.numero_serie}{sufijo_flags}",
        f"Station ID: {registro.station_id}  Site: {registro.site_id}",
        "",
        f"Start time:    {_formatear_fecha_kw(registro.tiempo_inicio)}",
        f"Trigger time:  {_formatear_fecha_kw(registro.tiempo_disparo)}",
        f"Duration:      {registro.duracion_seg:.3f} seconds, {registro.num_frames} frames, {n_scans} scans.",
        f" {registro.max_canales:2d} channel unit,",
        f" {registro.num_canales_grabados:2d} channel(s) selected:  {ch_sel_txt}",
        "",
    ]

    chs_orden = [registro.canales[c] for c in registro.canales_seleccionados if c in registro.canales]
    for idx_bloque in range(0, len(chs_orden), 3):
        grupo = chs_orden[idx_bloque : idx_bloque + 3]
        lineas.append("Ch" + "".join(f"{ch.numero_canal:18d}" for ch in grupo))
        lineas.append(
            "  MaxPeak:    "
            + "".join(
                f"{ch.max_peak_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):15.7f}V  "
                for ch in grupo
            )
        )
        lineas.append(
            "   at seconds:"
            + "".join(f"{ch.max_peak_muestra / fs:14.3f}    " for ch in grupo)
        )
        lineas.append(
            "  MinPeak:    "
            + "".join(
                f"{ch.min_peak_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):15.7f}V  "
                for ch in grupo
            )
        )
        lineas.append(
            "   at seconds:"
            + "".join(f"{ch.min_peak_muestra / fs:14.3f}    " for ch in grupo)
        )
        if incluir_gales:
            pga_vals = []
            for ch in grupo:
                if ch.cuentas_crudas.size > 0:
                    gales = ch.obtener_gales(bits_ad=registro.bits_ad, gravedad_gal=gravedad_gal)
                    pga_vals.append(float(max(abs(gales.max()), abs(gales.min()))))
                else:
                    pga_vals.append(0.0)
            lineas.append(
                "  PGA (gal):  "
                + "".join(f"{val:13.4f}gal  " for val in pga_vals)
            )
        lineas.append("")

    return "\n".join(lineas)


def exportar_kwsum(
    ruta_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    incluir_gales: bool = False,
    motor: str = "kw_re",
) -> Path:
    """Lee un archivo .EVT y escribe su resumen formateado .SUM en disco."""
    reg = leer_evt(ruta_evt, motor=motor)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    archivo_sum = dir_out / f"{reg.ruta_archivo.stem}.SUM"
    archivo_sum.write_text(generar_texto_sum(reg, incluir_gales=incluir_gales), encoding="latin-1")
    return archivo_sum


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KWSUM.EXE: genera resumen formateado (.SUM) de archivos .EVT."
    )
    parser.add_argument("entrada", help="Archivo .EVT o carpeta con archivos .EVT")
    parser.add_argument("-S", "--guardar", action="store_true", help="Guardar archivo .SUM en disco")
    parser.add_argument("-o", "--salida", default=None, help="Directorio de salida opcional")
    parser.add_argument("--gales", action="store_true", help="Incluir PGA en gales (cm/s^2)")
    args = parser.parse_args()

    ruta = Path(args.entrada)
    archivos = sorted(ruta.glob("*.evt")) + sorted(ruta.glob("*.EVT")) if ruta.is_dir() else [ruta]
    archivos_unicos = sorted({a.resolve() for a in archivos if a.is_file()})
    if not archivos_unicos:
        print(f"No se encontraron archivos .EVT en: {ruta}")
        return 1

    for arch in archivos_unicos:
        reg = leer_evt(arch)
        texto = generar_texto_sum(reg, incluir_gales=args.gales)
        if args.guardar or args.salida:
            out = exportar_kwsum(arch, directorio_salida=args.salida, incluir_gales=args.gales)
            print(f"[OK] {out}")
        else:
            print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
