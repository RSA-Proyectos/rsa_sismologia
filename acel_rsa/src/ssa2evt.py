# -*- coding: utf-8 -*-
"""
CLI reemplazo Windows 11 de ConverSSAtoEVT (Win16):
convierte archivos Kinemetrics SSA-1 / SSA-2 (.SSA) a Altus .EVT y/o MiniSEED (.mseed).
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from pathlib import Path

from motores.rsa_kinemetrics_ssa import exportar_ssa_a_evt, exportar_ssa_a_mseed, generar_texto_ssa_hdr, leer_ssa


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convierte archivos Kinemetrics .SSA (SSA-1/SSA-2) a Altus .EVT y/o MiniSEED (reclen=512, STEIM1)."
    )
    parser.add_argument("entrada", help="Archivo .SSA o carpeta con archivos .SSA")
    parser.add_argument("-o", "--salida", default=None, help="Directorio de salida opcional")
    parser.add_argument("--estacion", default=None, help="Código de estación (hasta 4-5 chars)")
    parser.add_argument("--mseed", action="store_true", help="Exportar también a MiniSEED (reclen=512, STEIM1)")
    parser.add_argument("--hdr", action="store_true", help="Exportar también resumen .HDR")
    args = parser.parse_args()

    ruta = Path(args.entrada)
    archivos = sorted(ruta.glob("*.ssa")) + sorted(ruta.glob("*.SSA")) if ruta.is_dir() else [ruta]
    archivos_unicos = sorted({a.resolve() for a in archivos if a.is_file()})
    if not archivos_unicos:
        print(f"No se encontraron archivos .SSA en: {ruta}")
        return 1

    for arch in archivos_unicos:
        dir_out = Path(args.salida) if args.salida else arch.parent
        dir_out.mkdir(parents=True, exist_ok=True)
        out_evt = exportar_ssa_a_evt(arch, dir_out / f"{arch.stem}.EVT", station_id=args.estacion)
        print(f"[OK] EVT: {out_evt}")
        if args.mseed:
            out_ms = exportar_ssa_a_mseed(arch, dir_out / f"{arch.stem}.mseed", estacion=args.estacion)
            print(f"[OK] MiniSEED: {out_ms}")
        if args.hdr:
            out_hdr = dir_out / f"{arch.stem}.HDR"
            out_hdr.write_text(generar_texto_ssa_hdr(leer_ssa(arch)), encoding="latin-1")
            print(f"[OK] HDR: {out_hdr}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
