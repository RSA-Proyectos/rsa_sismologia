# -*- coding: utf-8 -*-
"""CLI equivalente a SSA2ASC.EXE (convierte archivos .SSA a .001..004, .HED y .HDR)."""

from __future__ import annotations

import argparse
from pathlib import Path

from kinemetrics_ssa import exportar_ssa2asc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de SSA2ASC.EXE: convierte archivos Kinemetrics .SSA a ASCII (.001..004) y .HED."
    )
    parser.add_argument("entrada", help="Archivo .SSA de entrada")
    parser.add_argument("-o", "--salida", default=None, help="Directorio de salida opcional")
    parser.add_argument("--hdr", action="store_true", help="Generar también resumen legible .HDR")
    args = parser.parse_args()

    generados = exportar_ssa2asc(
        args.entrada,
        directorio_salida=args.salida,
        generar_hed=True,
        generar_hdr_texto=args.hdr,
    )
    for k, p in generados.items():
        print(f"[OK] {k}: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
