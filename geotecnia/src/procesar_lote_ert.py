"""
================================================================================
Script:    procesar_lote_ert.py
Propósito: Procesamiento en lote (batch), reanudable, de campañas ERT (.dat)
           en modalidad 2D (L1) y/o 3D real (R3t con topografía curva UTM).
           Genera para cada campaña el paquete estándar (campana.json,
           pseudoseccion_medida.png, seccion_triple.png, modelo.xyz y .INV en 2D)
           más una tabla maestra CSV resumen para Time-Lapse y Reportes.
Uso:
  C:\\entornos\\geotecnia\\Scripts\\python.exe src\\procesar_lote_ert.py --modo 2d
  C:\\entornos\\geotecnia\\Scripts\\python.exe src\\procesar_lote_ert.py --modo 3d
  C:\\entornos\\geotecnia\\Scripts\\python.exe src\\procesar_lote_ert.py --modo ambos
================================================================================
"""

import argparse
import csv
from pathlib import Path
import sys
import time
from typing import List, Optional

import numpy as np

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
if str(RUTA_SRC) not in sys.path:
    sys.path.insert(0, str(RUTA_SRC))

from exportador_xyz_res import exportar_inv_res2dinv
from gestor_campanas_ert import (
    _extraer_fecha_sugerida,
    cargar_campana_reporte,
    guardar_campana_para_reporte,
)
from inversor_ert import ParametrosInversionERT, ejecutar_inversion_ert

DIR_ENTRADA_DEFAULT = Path(r"E:\Mi unidad\Convenio ELECAUSTRO\geoelectrica\reportes\mediciones\dipolo")
TOPO_LABRADO_DEFAULT = RUTA_GEOTECNIA / "datos" / "resistividad" / "2d" / "entradas" / "topografia_labrado.csv"
DIR_CAMPANAS_RAIZ = Path(r"E:\Mi unidad\Convenio ELECAUSTRO\geoelectrica\reportes\campanas")


def _carpeta_campana_por_fecha(dir_raiz: Path, ruta_dat: Path, modo: str) -> Path:
    """Organiza en árboles limpios por año y fecha: campanas/<YYYY>/<YYYY-MM-DD>/<2d|3d>/."""
    fecha = _extraer_fecha_sugerida(ruta_dat.name)
    anio = fecha[:4] if len(fecha) >= 4 else "sin_fecha"
    return dir_raiz / anio / fecha / modo.lower()


def listar_archivos_dat(carpeta: Path) -> List[Path]:
    """Retorna todos los archivos .dat/.Dat ordenados cronológicamente por nombre."""
    vistos = {}
    for p in carpeta.iterdir():
        if p.is_file() and p.suffix.lower() == ".dat":
            vistos[p.name.lower()] = p
    return [vistos[k] for k in sorted(vistos.keys())]


def _extraer_mediana_capa(capas: list, prefijo: str) -> str:
    for c in capas or []:
        if str(c.get("capa", "")).lower().startswith(prefijo.lower()):
            return f"{c.get('rho_mediana', '')}"
    return ""


def _escribir_resumen_csv(dir_raiz: Path, modo: str, nombre_csv: str) -> Path:
    """Consolida todos los campana.json del modo ('2d' o '3d') en un CSV maestro."""
    ruta_csv = dir_raiz / nombre_csv
    sub_modo = modo.lower()
    jsons = sorted(p for p in dir_raiz.rglob("campana.json") if p.parent.name.lower() == sub_modo)
    campos = [
        "fecha",
        "fecha_texto",
        "archivo_dat",
        "dimension",
        "n_electrodos",
        "n_cuadripolos",
        "regularizacion",
        "iteracion",
        "error_rms_pct",
        "profundidad_max_m",
        "rho_p5",
        "rho_mediana",
        "rho_p95",
        "capa_superficial_med",
        "capa_cuerpo_med",
        "capa_nucleo_med",
        "carpeta_campana",
    ]
    with open(ruta_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(campos)
        for rj in jsons:
            try:
                c = cargar_campana_reporte(str(rj))
                em = c.get("estadisticas_modelo", {})
                capas = c.get("capas_profundidad", [])
                w.writerow(
                    [
                        c.get("fecha", ""),
                        c.get("fecha_texto", ""),
                        c.get("archivo_dat", ""),
                        c.get("dimension", ""),
                        c.get("n_electrodos", ""),
                        c.get("n_cuadripolos", ""),
                        c.get("regularizacion", ""),
                        c.get("iteracion", ""),
                        c.get("error_rms_pct", ""),
                        c.get("profundidad_max_m", ""),
                        em.get("rho_p5", ""),
                        em.get("rho_mediana", ""),
                        em.get("rho_p95", ""),
                        _extraer_mediana_capa(capas, "Capas Superficiales"),
                        _extraer_mediana_capa(capas, "Cuerpo de la Presa"),
                        _extraer_mediana_capa(capas, "Núcleo Profundo"),
                        rj.parent.name,
                    ]
                )
            except Exception:
                continue
    return ruta_csv


def ejecutar_lote(
    archivos_dat: List[Path],
    modo: str,
    dir_salida: Path,
    ruta_topo: Optional[Path] = None,
    max_iter: int = 5,
    regularizacion: str = "L1",
    forzar: bool = False,
) -> None:
    """Procesa en lote las campañas en modo '2D' o '3D' con soporte de reanudación."""
    dir_salida.mkdir(parents=True, exist_ok=True)
    es_3d = modo.upper() == "3D"
    total = len(archivos_dat)
    ok_cnt, skip_cnt, err_cnt = 0, 0, 0
    t_ini_lote = time.perf_counter()

    print(f"\n======================================================================")
    print(f"INICIANDO LOTE {modo.upper()} | {total} campañas | Salida: {dir_salida}")
    if es_3d:
        print(f"Topografía única 3D: {ruta_topo}")
    print(f"======================================================================", flush=True)

    for idx, ruta_dat in enumerate(archivos_dat, start=1):
        dir_camp = _carpeta_campana_por_fecha(dir_salida, ruta_dat, modo)
        if not forzar and (dir_camp / "campana.json").is_file():
            skip_cnt += 1
            print(f"[{idx:02d}/{total:02d}] OMITIDO (ya existe): {dir_camp.relative_to(dir_salida)}", flush=True)
            continue

        t0 = time.perf_counter()
        try:
            params = ParametrosInversionERT(
                modalidad="3D" if es_3d else "2D",
                regularizacion=regularizacion,
                max_iter=max_iter,
                error_pct=2.0,
                tipo_malla="trian" if es_3d else "quad",
                usar_topografia=True,
                recorte_trapezoidal=True,
                ruta_topografia=str(ruta_topo) if (es_3d and ruta_topo is not None) else "",
                sistema_topografia="UTM" if es_3d else "AUTO",
                linea_curva_3d=es_3d,
            )
            res = ejecutar_inversion_ert(str(ruta_dat), params=params, solo_final=True)
            ruta_json = guardar_campana_para_reporte(
                resultado=res,
                dir_base=str(dir_camp),
                params=params,
                nombre_escala="RES2DINV Clásica (discreta)",
                usar_dir_exacto=True,
            )
            # En 2D, guardar también el .INV compatible RES2DINV dentro de la carpeta de campaña
            if not es_3d:
                exportar_inv_res2dinv(res, str(ruta_json.parent / f"{ruta_dat.stem}.INV"))

            abs_err = (
                float(np.mean(np.abs(res.df_ajuste["pct_log_diff"].to_numpy(dtype=float))))
                if not res.df_ajuste.empty
                else 0.0
            )
            dt = time.perf_counter() - t0
            ok_cnt += 1
            print(
                f"[{idx:02d}/{total:02d}] OK ({dt:5.1f}s) | {ruta_dat.name:<24s} | "
                f"Iter {res.n_iteraciones} | RMS={res.rms_pct:5.2f}% | AbsErr={abs_err:5.2f}%",
                flush=True,
            )
        except Exception as e:
            err_cnt += 1
            dt = time.perf_counter() - t0
            print(f"[{idx:02d}/{total:02d}] ERROR ({dt:5.1f}s) | {ruta_dat.name}: {type(e).__name__}: {e}", flush=True)
        finally:
            try:
                if "res" in locals() and res is not None and res.dir_temporal is not None:
                    res.dir_temporal.cleanup()
            except Exception:
                pass

    nombre_csv = "resumen_lote_3d.csv" if es_3d else "resumen_lote_2d.csv"
    ruta_resumen = _escribir_resumen_csv(dir_salida, modo, nombre_csv)
    dt_tot = time.perf_counter() - t_ini_lote
    print(f"----------------------------------------------------------------------")
    print(
        f"LOTE {modo.upper()} FINALIZADO en {dt_tot/60.0:.1f} min | "
        f"OK={ok_cnt}, Omitidos={skip_cnt}, Errores={err_cnt}"
    )
    print(f"Resumen CSV: {ruta_resumen}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Procesamiento en lote ERT 2D y 3D")
    parser.add_argument("--entrada", type=str, default=str(DIR_ENTRADA_DEFAULT), help="Carpeta con archivos .dat")
    parser.add_argument("--topo", type=str, default=str(TOPO_LABRADO_DEFAULT), help="CSV de topografía única para 3D")
    parser.add_argument("--modo", choices=["2d", "3d", "ambos"], default="2d", help="Modalidad a ejecutar")
    parser.add_argument("--max-iter", type=int, default=5, help="Iteraciones máximas")
    parser.add_argument("--reg", choices=["L1", "L2"], default="L1", help="Regularización")
    parser.add_argument("--forzar", action="store_true", help="Re-procesar campañas ya existentes")
    args = parser.parse_args()

    carpeta_ent = Path(args.entrada)
    if not carpeta_ent.is_dir():
        raise FileNotFoundError(f"No existe la carpeta de entrada: {carpeta_ent}")
    archivos = listar_archivos_dat(carpeta_ent)
    print(f"Encontrados {len(archivos)} archivos .dat en {carpeta_ent}", flush=True)

    if args.modo in ("2d", "ambos"):
        ejecutar_lote(
            archivos,
            modo="2D",
            dir_salida=DIR_CAMPANAS_RAIZ,
            max_iter=args.max_iter,
            regularizacion=args.reg,
            forzar=args.forzar,
        )
    if args.modo in ("3d", "ambos"):
        ruta_topo = Path(args.topo)
        if not ruta_topo.is_file():
            raise FileNotFoundError(f"No existe el archivo de topografía 3D: {ruta_topo}")
        ejecutar_lote(
            archivos,
            modo="3D",
            dir_salida=DIR_CAMPANAS_RAIZ,
            ruta_topo=ruta_topo,
            max_iter=args.max_iter,
            regularizacion=args.reg,
            forzar=args.forzar,
        )


if __name__ == "__main__":
    main()
