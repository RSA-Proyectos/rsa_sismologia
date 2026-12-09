# -*- coding: utf-8 -*-
"""
Reconstruye la secuencia temporal de cada equipo por su **número de serie**
usando únicamente registros con fecha confiable (excluyendo relojes reseteados
a 1980 o fechas inválidas <= 1994), y verifica si existen **solapamientos
temporales** entre estaciones distintas para un mismo serial.

Salidas atómicas en `E:\\Mi unidad\\ACEL\\REPORTE`:
  1. `secuencia_seriales_tiempo.csv` — Tramos cronológicos por serial
     (en `Acel-Reg todos` y en el archivo completo `ACEL`).
  2. `solapamientos_seriales.csv`    — Pares de tramos que se solapan en el
     tiempo para un mismo serial en estaciones distintas.
"""

from __future__ import annotations

from collections import defaultdict
import csv
from datetime import datetime
import os
from pathlib import Path
import shutil
import sys
from typing import Dict, List, Optional, Tuple


RAIZ_ACEL_DEFECTO = Path(r"E:\Mi unidad\ACEL")


def _parsear_fecha(txt: str) -> Optional[datetime]:
    s = str(txt or "").strip()
    if len(s) < 10:
        return None
    for fmt, largo in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d", 10)):
        if len(s) < largo:
            continue
        try:
            dt = datetime.strptime(s[:largo], fmt)
            if 1995 <= dt.year <= 2030:
                return dt
            return None
        except ValueError:
            continue
    return None


def _extraer_fecha_descarga(rel: str) -> str:
    for parte in rel.replace("\\", "/").split("/")[1:-1]:
        if len(parte) == 8 and parte.isdigit() and parte.startswith(("19", "20")):
            return parte
    return ""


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
        for fila in filas:
            w.writerow({c: fila.get(c, "") for c in columnas})
        fp.flush()
        try:
            os.fsync(fp.fileno())
        except OSError:
            pass
    os.replace(tmp, destino)


def _analizar_ambito(
    registros: List[Dict[str, object]],
    ambito: str,
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """
    Agrupa registros con fecha confiable por `(serial, estacion)` en el `ambito` dado,
    construye tramos cronológicos y detecta cualquier solapamiento temporal real
    entre dos estaciones distintas de un mismo serial.
    """
    # Deduplicar por (serial, estacion, sha1) para no inflar conteos con copias
    por_serial_est: Dict[Tuple[str, str], List[Dict[str, object]]] = defaultdict(list)
    vistos: set = set()
    for reg in registros:
        ser = str(reg["serial"])
        est = str(reg["estacion"])
        sha = str(reg["sha1"]) or str(reg["rel"])
        clave = (ser, est, sha)
        if clave in vistos:
            continue
        vistos.add(clave)
        por_serial_est[(ser, est)].append(reg)

    # Construir tramos por serial (dividiendo en sub-tramos si un equipo regresó
    # a la misma estación tras estar en otra; aquí ordenamos los eventos de cada
    # serial cronológicamente y agrupamos rachas contiguas de la misma estación)
    eventos_por_serial: Dict[str, List[Dict[str, object]]] = defaultdict(list)
    for (ser, _est), lista in por_serial_est.items():
        eventos_por_serial[ser].extend(lista)

    filas_tramos: List[Dict[str, str]] = []
    filas_solap: List[Dict[str, str]] = []

    for ser in sorted(eventos_por_serial.keys(), key=lambda x: (0, int(x)) if x.isdigit() else (1, x)):
        evs = sorted(eventos_por_serial[ser], key=lambda x: x["dt"])

        # 1. Intervalo global [min, max] por cada estación donde apareció este serial
        intervalos_est: Dict[str, Dict[str, object]] = {}
        for e in evs:
            est = str(e["estacion"])
            dt = e["dt"]
            info = intervalos_est.get(est)
            if info is None:
                intervalos_est[est] = {
                    "estacion": est,
                    "dt_min": dt,
                    "dt_max": dt,
                    "n_unicos": 1,
                    "cabeceras": {e["cabecera"]} if e["cabecera"] else set(),
                    "carpetas": {e["carpeta_est"]} if e["carpeta_est"] else set(),
                    "descargas": {e["fecha_desc"]} if e["fecha_desc"] else set(),
                }
            else:
                if dt < info["dt_min"]:
                    info["dt_min"] = dt
                if dt > info["dt_max"]:
                    info["dt_max"] = dt
                info["n_unicos"] = int(info["n_unicos"]) + 1
                if e["cabecera"]:
                    info["cabeceras"].add(e["cabecera"])
                if e["carpeta_est"]:
                    info["carpetas"].add(e["carpeta_est"])
                if e["fecha_desc"]:
                    info["descargas"].add(e["fecha_desc"])

        lista_int = sorted(intervalos_est.values(), key=lambda x: x["dt_min"])

        # 2. Detectar solapamientos entre pares de estaciones distintas del mismo serial
        estaciones_con_solap: set = set()
        for i in range(len(lista_int)):
            for j in range(i + 1, len(lista_int)):
                a = lista_int[i]
                b = lista_int[j]
                if a["dt_max"] >= b["dt_min"]:
                    ini_sol = max(a["dt_min"], b["dt_min"])
                    fin_sol = min(a["dt_max"], b["dt_max"])
                    dias_sol = max(0, (fin_sol - ini_sol).days)
                    # Contar cuántos eventos de A y B caen dentro de la ventana de solapamiento
                    n_a_en_sol = sum(
                        1 for e in evs
                        if e["estacion"] == a["estacion"] and ini_sol <= e["dt"] <= fin_sol
                    )
                    n_b_en_sol = sum(
                        1 for e in evs
                        if e["estacion"] == b["estacion"] and ini_sol <= e["dt"] <= fin_sol
                    )
                    estaciones_con_solap.add(a["estacion"])
                    estaciones_con_solap.add(b["estacion"])
                    filas_solap.append({
                        "ambito": ambito,
                        "serial": ser,
                        "estacion_a": str(a["estacion"]),
                        "rango_a": f"{a['dt_min']:%Y-%m-%d} .. {a['dt_max']:%Y-%m-%d}",
                        "estacion_b": str(b["estacion"]),
                        "rango_b": f"{b['dt_min']:%Y-%m-%d} .. {b['dt_max']:%Y-%m-%d}",
                        "solapamiento_desde": ini_sol.strftime("%Y-%m-%d"),
                        "solapamiento_hasta": fin_sol.strftime("%Y-%m-%d"),
                        "dias_solapamiento": str(dias_sol),
                        "evt_a_en_ventana": str(n_a_en_sol),
                        "evt_b_en_ventana": str(n_b_en_sol),
                    })

        for idx_t, info in enumerate(lista_int, start=1):
            desc_s = sorted(info["descargas"])
            desc_txt = f"{desc_s[0]}..{desc_s[-1]}" if len(desc_s) > 1 else (desc_s[0] if desc_s else "")
            filas_tramos.append({
                "ambito": ambito,
                "serial": ser,
                "orden": str(idx_t),
                "estacion": str(info["estacion"]),
                "carpetas_origen": " | ".join(sorted(info["carpetas"])),
                "cabeceras_evt": " | ".join(sorted(info["cabeceras"])),
                "fecha_desde": info["dt_min"].strftime("%Y-%m-%d"),
                "fecha_hasta": info["dt_max"].strftime("%Y-%m-%d"),
                "descargas_aaaammdd": desc_txt,
                "n_eventos_unicos": str(info["n_unicos"]),
                "solapamiento": "SI" if info["estacion"] in estaciones_con_solap else "NO",
            })

    return filas_tramos, filas_solap


def generar_secuencia_seriales(raiz_acel: Path = RAIZ_ACEL_DEFECTO) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    dir_reporte = raiz_acel / "REPORTE"
    dir_respaldos = dir_reporte / "respaldos"
    ruta_indice = dir_reporte / "indice_evt.csv"

    regs_todos: List[Dict[str, object]] = []
    regs_global: List[Dict[str, object]] = []

    with ruta_indice.open("r", encoding="utf-8", newline="") as fp:
        for r in csv.DictReader(fp):
            ser = (r.get("serial") or "").strip()
            if not ser or ser == "0":
                continue
            if (r.get("reset_1980") or "").strip().lower() == "si":
                continue
            dt = _parsear_fecha(r.get("fecha_inicio", ""))
            if dt is None:
                continue
            rel = (r.get("ruta_relativa") or "").replace("\\", "/").strip("/")
            partes = rel.split("/")
            est = (r.get("estacion") or "").strip().upper() or "DESCONOCIDA"
            carp_est = partes[1] if len(partes) > 1 else ""
            cab = (r.get("estacion_cabecera") or "").strip().upper()
            f_desc = _extraer_fecha_descarga(rel)
            reg = {
                "serial": ser,
                "estacion": est,
                "carpeta_est": carp_est,
                "cabecera": cab,
                "fecha_desc": f_desc,
                "dt": dt,
                "sha1": (r.get("sha1") or "").strip(),
                "rel": rel,
            }
            regs_global.append(reg)
            if rel.startswith("Acel-Reg todos/"):
                regs_todos.append(reg)

    tramos_ref, solap_ref = _analizar_ambito(regs_todos, "Acel-Reg todos")
    tramos_all, solap_all = _analizar_ambito(regs_global, "ACEL_completo")

    tramos = tramos_ref + tramos_all
    solaps = solap_ref + solap_all

    cols_tramos = [
        "ambito", "serial", "orden", "estacion", "carpetas_origen", "cabeceras_evt",
        "fecha_desde", "fecha_hasta", "descargas_aaaammdd", "n_eventos_unicos", "solapamiento",
    ]
    cols_solap = [
        "ambito", "serial", "estacion_a", "rango_a", "estacion_b", "rango_b",
        "solapamiento_desde", "solapamiento_hasta", "dias_solapamiento",
        "evt_a_en_ventana", "evt_b_en_ventana",
    ]

    _escribir_csv_atomico(dir_reporte / "secuencia_seriales_tiempo.csv", cols_tramos, tramos, dir_respaldos)
    _escribir_csv_atomico(dir_reporte / "solapamientos_seriales.csv", cols_solap, solaps, dir_respaldos)
    return tramos, solaps


if __name__ == "__main__":
    raiz = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ_ACEL_DEFECTO
    tramos, solaps = generar_secuencia_seriales(raiz)
    for amb in ("Acel-Reg todos", "ACEL_completo"):
        t_amb = [t for t in tramos if t["ambito"] == amb]
        s_amb = [s for s in solaps if s["ambito"] == amb]
        print(f"\n=== {amb}: {len(t_amb)} tramos | {len(s_amb)} solapamientos ===")
        if amb == "Acel-Reg todos":
            for t in t_amb:
                print(
                    f"  #{t['serial']:5s} [{t['orden']}] {t['estacion']:6s} "
                    f"({t['carpetas_origen']:10s} | cab={t['cabeceras_evt'] or '-':6s}) "
                    f"{t['fecha_desde']} .. {t['fecha_hasta']}  "
                    f"(n={t['n_eventos_unicos']:>4s})  solap={t['solapamiento']}"
                )
        if s_amb:
            print("  SOLAPAMIENTOS DETECTADOS:")
            for s in s_amb:
                print(
                    f"    #{s['serial']:5s}: {s['estacion_a']} ({s['rango_a']}) "
                    f"X {s['estacion_b']} ({s['rango_b']}) -> "
                    f"{s['solapamiento_desde']}..{s['solapamiento_hasta']} "
                    f"({s['dias_solapamiento']} d; A={s['evt_a_en_ventana']}, B={s['evt_b_en_ventana']})"
                )
        else:
            print("  SIN SOLAPAMIENTOS.")
