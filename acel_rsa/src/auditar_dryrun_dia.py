# -*- coding: utf-8 -*-
"""
Auditoría DRY-RUN (100 % solo lectura sobre `E:\\Mi unidad\\DIA`) de todos los
sismos únicos de `Acel-Reg todos` contra las matrices diarias y archivos `.mseed`
reales presentes en `E:\\Mi unidad\\DIA`.

No modifica ningún archivo en `DIA/` ni ningún `.EVT`.
Escribe únicamente `E:\\Mi unidad\\ACEL\\REPORTE\\auditoria_dryrun_acel_reg_todos.csv`
de forma atómica (`.tmp` + `os.replace`) con respaldo previo.
"""

from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime
import os
from pathlib import Path
import shutil
import sys
from typing import Dict, List, Optional, Tuple

DIR_LIB = str(Path(__file__).resolve().parent.parent.parent / "procesamiento" / "src" / "librerias")
if DIR_LIB not in sys.path:
    sys.path.insert(0, DIR_LIB)

from rsa_lote_evt import (
    _cargar_tabla_estaciones_con_indice,
    _leer_csv_matriz,
)


def _resolver_rutas_dia_rapido(dir_dia: Path, dt: datetime) -> Tuple[Optional[Path], Optional[Path]]:
    """Resuelve directamente sin importar metodos_rsa ni crear carpetas."""
    y = dt.strftime("%Y")
    m = dt.strftime("%m")
    d = dt.strftime("%d")
    ymd = dt.strftime("%Y%m%d")
    carp_dia = dir_dia / y / f"{y}_{m}" / f"{y}_{m}_{d}"
    ruta_csv = None
    for cand in (
        carp_dia / f"{ymd}000000.csv",
        carp_dia / f"{ymd}_estaciones.csv",
        dir_dia / y / m / f"{ymd}000000.csv",
    ):
        if cand.is_file():
            ruta_csv = cand
            break
    dir_ev = None
    for cand_ev in (carp_dia / "mseed" / "eventos", carp_dia / "eventos", carp_dia / "mseed", carp_dia):
        if cand_ev.is_dir():
            dir_ev = cand_ev
            break
    return ruta_csv, dir_ev


RAIZ_ACEL = Path(r"E:\Mi unidad\ACEL")
DIR_DIA_OFICIAL = Path(r"E:\Mi unidad\DIA")
ESTACIONES_ACEL = {
    "AHUA", "CHAB", "CHAC", "CICA", "DPBA", "DPCI", "DPME",
    "EEAN", "EEAS", "EEBA", "FLAD", "MABA", "MACI", "MADE",
    "MIRA", "NABN", "OCAN", "PIJL", "REGC", "UCAO", "UCET",
    "UCHU", "UDAZ",
}


def _escribir_csv_atomico(destino: Path, columnas: List[str], filas: List[Dict[str, str]], dir_respaldos: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.is_file():
        dir_respaldos.mkdir(parents=True, exist_ok=True)
        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(destino, dir_respaldos / f"{destino.stem}_{sello}{destino.suffix}")
    tmp = destino.parent / f".{destino.name}.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=columnas)
        w.writeheader()
        for f in filas:
            w.writerow({c: f.get(c, "") for c in columnas})
        fp.flush()
        try:
            os.fsync(fp.fileno())
        except OSError:
            pass
    os.replace(tmp, destino)


def auditar_dryrun(
    raiz_acel: Path = RAIZ_ACEL,
    dir_dia: Path = DIR_DIA_OFICIAL,
    tolerancia_seg: int = 300,
) -> Tuple[List[Dict[str, str]], Counter]:
    dir_reporte = raiz_acel / "REPORTE"
    ruta_ref = dir_reporte / "referencia_acel_reg_todos.csv"

    codigos_est, _componentes_est = _cargar_tabla_estaciones_con_indice()
    idx_por_codigo = {c: i for i, c in enumerate(codigos_est)}

    # Caché por día para leer cada CSV de matriz solo una vez
    cache_matrices: Dict[str, Tuple[Optional[Path], Optional[Path], List[List[str]]]] = {}

    def _obtener_dia(dt: datetime) -> Tuple[Optional[Path], Optional[Path], List[List[str]]]:
        clave = dt.strftime("%Y%m%d")
        if clave in cache_matrices:
            return cache_matrices[clave]
        ruta_csv, dir_ev = _resolver_rutas_dia_rapido(dir_dia, dt)
        if ruta_csv and ruta_csv.is_file():
            eventos = _leer_csv_matriz(ruta_csv)
        else:
            eventos = []
        cache_matrices[clave] = (ruta_csv, dir_ev, eventos)
        return ruta_csv, dir_ev, eventos

    # Leer sismos únicos de Acel-Reg todos
    sismos_unicos: List[Dict[str, str]] = []
    vistos: set = set()
    with ruta_ref.open("r", encoding="utf-8", newline="") as fp:
        for r in csv.DictReader(fp):
            if r.get("estado_revision") != "Sismo":
                continue
            sha = (r.get("sha1") or "").strip() or r["ruta_relativa"]
            if sha in vistos:
                continue
            vistos.add(sha)
            sismos_unicos.append(r)

    filas_out: List[Dict[str, str]] = []
    conteo = Counter()

    for r in sismos_unicos:
        rel = r["ruta_relativa"].replace("\\", "/")
        partes = rel.split("/")
        carp_est = partes[1] if len(partes) > 1 else ""
        fecha_desc = next((p for p in partes[2:-1] if len(p) == 8 and p.isdigit()), "")
        ser = (r.get("serial") or "").strip()
        est = (r.get("estacion") or "").strip().upper()
        f_txt = (r.get("fecha_inicio") or "").strip()
        es_reset = (r.get("reset_1980") or "").strip().lower() == "si" or f_txt.startswith("1980")

        base_row = {
            "serial": ser,
            "carpeta_guardada": carp_est,
            "estacion_indice": est,
            "fecha_descarga": fecha_desc,
            "fecha_equipo": f_txt,
            "archivo_evt": Path(rel).name,
            "ruta_relativa": rel,
            "sha1": r.get("sha1", ""),
            "en_estaciones_csv": "SI" if est in idx_por_codigo else "NO",
            "estado_dryrun": "",
            "evento_sis": "",
            "tipo_evento": "",
            "diferencia_s": "",
            "token_propio_dia": "",
            "mseed_propio_existe": "",
            "otras_acel_en_dia": "",
            "ruta_csv_dia": "",
        }

        if es_reset or len(f_txt) < 19:
            base_row["estado_dryrun"] = "RESET_1980"
            conteo["RESET_1980"] += 1
            filas_out.append(base_row)
            continue

        try:
            dt_ev = datetime.strptime(f_txt[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            base_row["estado_dryrun"] = "FECHA_INVALIDA"
            conteo["FECHA_INVALIDA"] += 1
            filas_out.append(base_row)
            continue

        ruta_csv, dir_ev, eventos = _obtener_dia(dt_ev)
        base_row["ruta_csv_dia"] = str(ruta_csv) if ruta_csv else ""

        if not ruta_csv or not ruta_csv.is_file() or not eventos:
            base_row["estado_dryrun"] = "SIN_MATRIZ_DIA"
            conteo["SIN_MATRIZ_DIA"] += 1
            filas_out.append(base_row)
            continue

        # Buscar evento más cercano en ±tolerancia_seg
        mejor_dif = float("inf")
        mejor_fila: Optional[List[str]] = None
        mejor_sis = ""
        mejor_tipo = ""
        for fila in eventos:
            if not fila or len(fila) < 3:
                continue
            tipo = str(fila[2]).strip().upper()
            if tipo not in ("FF", "FC", "SISMO"):
                continue
            crudo = str(fila[1]).strip()
            if "_" not in crudo or len(crudo) < 15:
                continue
            try:
                t_cat = datetime.strptime(crudo[:15], "%Y%m%d_%H%M%S")
            except ValueError:
                continue
            dif = abs((dt_ev - t_cat).total_seconds())
            if dif <= tolerancia_seg and dif < mejor_dif:
                mejor_dif = dif
                mejor_fila = fila
                mejor_sis = crudo
                mejor_tipo = tipo

        if mejor_fila is None:
            base_row["estado_dryrun"] = "SIN_EVENTO_EN_MATRIZ"
            conteo["SIN_EVENTO_EN_MATRIZ"] += 1
            filas_out.append(base_row)
            continue

        base_row["evento_sis"] = mejor_sis
        base_row["tipo_evento"] = mejor_tipo
        base_row["diferencia_s"] = str(int(round(mejor_dif)))

        if est not in idx_por_codigo:
            base_row["estado_dryrun"] = "ESTACION_NO_EN_CSV"
            conteo["ESTACION_NO_EN_CSV"] += 1
            filas_out.append(base_row)
            continue

        # Inspeccionar qué estaciones acelerográficas ya están marcadas en esta fila de la matriz
        idx_prop = idx_por_codigo[est]
        col_prop = idx_prop + 3
        tok_prop = str(mejor_fila[col_prop]).strip() if col_prop < len(mejor_fila) else ""
        base_row["token_propio_dia"] = tok_prop

        otras_acel: List[str] = []
        for c_acel in sorted(ESTACIONES_ACEL):
            if c_acel == est or c_acel not in idx_por_codigo:
                continue
            col_o = idx_por_codigo[c_acel] + 3
            if col_o < len(mejor_fila):
                val_o = str(mejor_fila[col_o]).strip()
                if val_o and val_o != "-" and not val_o.startswith("0000"):
                    otras_acel.append(c_acel)
        base_row["otras_acel_en_dia"] = "|".join(otras_acel)

        # Verificar existencia directa del .mseed en dir_ev (O(1), sin rglob)
        stem_ev = mejor_sis[:15]
        mseed_ok = False
        if dir_ev and dir_ev.is_dir():
            cand1 = dir_ev / f"{est}_{stem_ev}.mseed"
            cand2 = dir_ev / stem_ev / f"{est}_{stem_ev}.mseed"
            mseed_ok = cand1.is_file() or cand2.is_file()
        base_row["mseed_propio_existe"] = "SI" if mseed_ok else "NO"

        tiene_tok = bool(tok_prop and tok_prop != "-" and not tok_prop.startswith("0000"))
        if tiene_tok and mseed_ok:
            estado = "YA_EN_DIA_OK"
        elif tiene_tok and not mseed_ok:
            estado = "SOLO_TOKEN_SIN_MSEED"
        elif (not tiene_tok) and mseed_ok:
            estado = "SOLO_MSEED_SIN_TOKEN"
        elif mejor_dif <= 60:
            estado = "LISTO_CON_OTRA_ACEL" if otras_acel else "LISTO_INSERTAR_60S"
        else:
            estado = "CERCA_60_300S"

        base_row["estado_dryrun"] = estado
        conteo[estado] += 1
        filas_out.append(base_row)

    cols = list(filas_out[0].keys()) if filas_out else []
    _escribir_csv_atomico(
        dir_reporte / "auditoria_dryrun_acel_reg_todos.csv",
        cols,
        filas_out,
        dir_reporte / "respaldos",
    )
    return filas_out, conteo


if __name__ == "__main__":
    filas, conteo = auditar_dryrun()
    print(f"Total sismos únicos auditados contra {DIR_DIA_OFICIAL}: {len(filas)}")
    for k, v in conteo.most_common():
        print(f"  {k:24s}: {v:4d}")
    print("\nDesglose por (serial, carpeta, estacion_indice) de los LISTO_INSERTAR / LISTO_CON_OTRA_ACEL / CERCA / YA_EN_DIA_OK:")
    por_grp = Counter()
    for f in filas:
        por_grp[(f["serial"], f["carpeta_guardada"], f["estacion_indice"], f["estado_dryrun"])] += 1
    for (ser, carp, est, est_dr), n in sorted(por_grp.items()):
        print(f"  #{ser:4s} | carp={carp:8s} | est={est:4s} | {est_dr:22s}: {n:3d}")
