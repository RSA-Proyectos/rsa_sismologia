# -*- coding: utf-8 -*-
"""
Aisla el reporte de referencia del directorio principal `Acel-Reg todos` dentro de
`E:\\Mi unidad\\ACEL\\REPORTE` y genera el cruce de registros externos contra dicha
referencia.

Salidas atómicas en `E:\\Mi unidad\\ACEL\\REPORTE`:
  1. `referencia_acel_reg_todos.csv`  — Todos los .EVT dentro de `Acel-Reg todos` con su
     estación resuelta, estado de revisión y estado real frente al catálogo DIA/.
  2. `resumen_acel_reg_todos.csv`     — Conteo resumido por estación de `Acel-Reg todos`.
  3. `cruce_externos_vs_referencia.csv` — Todos los .EVT fuera de `Acel-Reg todos`,
     indicando únicamente su clasificación (Sismo/Ruido/Pendiente) y si son copia o no
     de un registro presente en `Acel-Reg todos` (por huella SHA-1).

No modifica ningún .EVT, ningún `clasificacion_evt.csv` ni ningún archivo de `DIA/`.
Toda escritura en `E:` usa respaldo previo en `REPORTE/respaldos/` y reemplazo atómico
`.tmp` + `os.replace`.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime
import os
from pathlib import Path
import shutil
import sys
from typing import Dict, List, Optional, Tuple


RAIZ_ACEL_DEFECTO = Path(r"E:\Mi unidad\ACEL")
CARPETA_REFERENCIA = "Acel-Reg todos"
NOMBRE_REPORTE_REFERENCIA = "referencia_acel_reg_todos.csv"
NOMBRE_RESUMEN_REFERENCIA = "resumen_acel_reg_todos.csv"
NOMBRE_CRUCE_EXTERNOS = "cruce_externos_vs_referencia.csv"


def _normalizar_estado(valor: str) -> str:
    low = str(valor or "").strip().lower()
    if low == "sismo":
        return "Sismo"
    if low == "ruido":
        return "Ruido"
    if low == "error":
        return "Error"
    if low == "duplicado":
        return "Duplicado"
    return "Pendiente"


def _escribir_csv_atomico_con_respaldo(
    destino: Path,
    columnas: List[str],
    filas: List[Dict[str, str]],
    dir_respaldos: Path,
) -> Path:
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
    return destino


def _normalizar_evento_sis(evento: str) -> str:
    txt = str(evento or "").strip()
    if not txt:
        return ""
    if txt.lower().endswith(".sis"):
        return txt
    return f"{txt}.sis"


def generar_reporte_referencia(
    raiz_acel: Path = RAIZ_ACEL_DEFECTO,
    carpeta_referencia: str = CARPETA_REFERENCIA,
) -> Dict[str, int]:
    """Genera los tres CSV de referencia y cruce en `raiz_acel / REPORTE`."""
    dir_reporte = raiz_acel / "REPORTE"
    dir_respaldos = dir_reporte / "respaldos"
    ruta_indice = dir_reporte / "indice_evt.csv"
    ruta_rel_cat = dir_reporte / "relacion_catalogo.csv"
    ruta_ins_cat = dir_reporte / "insercion_catalogo.csv"
    ruta_maestro_app = raiz_acel / "indice_maestro_evt.csv"

    if not ruta_indice.is_file():
        raise FileNotFoundError(f"No se encontró el índice maestro auditado: {ruta_indice}")

    # 1. Cargar cruces existentes con el catálogo DIA/
    rel_por_sha: Dict[str, Dict[str, str]] = {}
    if ruta_rel_cat.is_file():
        with ruta_rel_cat.open("r", encoding="utf-8", newline="") as fp:
            for r in csv.DictReader(fp):
                sha = (r.get("sha1") or "").strip()
                if sha:
                    rel_por_sha[sha] = r

    ins_por_clave: Dict[Tuple[str, str, str, str], Dict[str, str]] = {}
    if ruta_ins_cat.is_file():
        with ruta_ins_cat.open("r", encoding="utf-8", newline="") as fp:
            for r in csv.DictReader(fp):
                clave = (
                    (r.get("fecha") or "").strip(),
                    (r.get("hora") or "").strip(),
                    (r.get("serial") or "").strip(),
                    (r.get("estacion_registro") or "").strip(),
                )
                ins_por_clave[clave] = r

    # 2. Cargar inserciones recientes registradas por la app en indice_maestro_evt.csv
    maestro_app_por_sha: Dict[str, Dict[str, str]] = {}
    if ruta_maestro_app.is_file():
        with ruta_maestro_app.open("r", encoding="utf-8", newline="") as fp:
            for r in csv.DictReader(fp):
                sha = (r.get("sha1") or "").strip()
                if sha:
                    prev = maestro_app_por_sha.get(sha)
                    if prev is None or (prev.get("en_catalogo_dia") != "SI" and r.get("en_catalogo_dia") == "SI"):
                        maestro_app_por_sha[sha] = r

    # 3. Separar filas de indice_evt.csv en: referencia vs externos
    prefijo_ref = carpeta_referencia.replace("\\", "/").strip("/") + "/"
    filas_ref_crudas: List[Dict[str, str]] = []
    filas_ext_crudas: List[Dict[str, str]] = []
    estado_canonico_sha: Dict[str, str] = {}

    with ruta_indice.open("r", encoding="utf-8", newline="") as fp:
        for r in csv.DictReader(fp):
            rel = (r.get("ruta_relativa") or "").replace("\\", "/").strip("/")
            if not rel:
                continue
            r["_rel_norm"] = rel
            sha = (r.get("sha1") or "").strip()
            est = _normalizar_estado(r.get("estado_revision", ""))
            if sha:
                prev_est = estado_canonico_sha.get(sha)
                if prev_est is None or (
                    prev_est in ("Duplicado", "Pendiente") and est in ("Sismo", "Ruido", "Error")
                ):
                    estado_canonico_sha[sha] = est
            if rel.startswith(prefijo_ref):
                filas_ref_crudas.append(r)
            else:
                filas_ext_crudas.append(r)

    # 4. Contar copias dentro y fuera de la referencia por SHA-1, y elegir ruta canónica en referencia
    copias_en_ref: Counter = Counter()
    copias_fuera: Counter = Counter()
    ruta_canonica_ref_por_sha: Dict[str, str] = {}

    for r in filas_ref_crudas:
        sha = (r.get("sha1") or "").strip()
        if not sha:
            continue
        copias_en_ref[sha] += 1
        if sha not in ruta_canonica_ref_por_sha:
            ruta_canonica_ref_por_sha[sha] = r["_rel_norm"]
        else:
            # Preferir la fila que no esté marcada como duplicado
            if _normalizar_estado(r.get("estado_revision", "")) != "Duplicado":
                if r.get("es_duplicado", "").lower() != "si":
                    ruta_canonica_ref_por_sha[sha] = r["_rel_norm"]

    for r in filas_ext_crudas:
        sha = (r.get("sha1") or "").strip()
        if sha:
            copias_fuera[sha] += 1

    # 5. Construir tabla de referencia de `Acel-Reg todos`
    filas_ref_salida: List[Dict[str, str]] = []
    resumen_est: Dict[str, Counter] = defaultdict(Counter)
    sha_contabilizados_resumen: set = set()

    for r in sorted(filas_ref_crudas, key=lambda x: x["_rel_norm"].lower()):
        rel = r["_rel_norm"]
        sha = (r.get("sha1") or "").strip()
        estacion = (r.get("estacion") or "").strip().upper()
        serial = (r.get("serial") or "").strip()
        fecha_ini = (r.get("fecha_inicio") or "").strip()
        reset_1980 = "si" if (r.get("reset_1980") or "").strip().lower() == "si" else "no"
        est_rev = estado_canonico_sha.get(sha) or _normalizar_estado(r.get("estado_revision", ""))
        if est_rev == "Duplicado":
            est_rev = "Pendiente"

        ruta_can = ruta_canonica_ref_por_sha.get(sha, rel) if sha else rel
        es_copia_interna = "si" if (sha and ruta_can != rel) else "no"

        # Resolver estado frente al catálogo DIA/
        en_cat_dia = "PENDIENTE"
        estado_ins_cat = ""
        evento_dia = ""
        dif_s = ""
        otras_est = ""
        mseed_dia = ""
        encoding_mseed = (r.get("encoding_mseed") or "").strip()

        m_app = maestro_app_por_sha.get(sha) if sha else None
        rel_c = rel_por_sha.get(sha) if sha else None

        if m_app and (m_app.get("en_catalogo_dia") or "").strip().upper() == "SI":
            en_cat_dia = "SI"
            estado_ins_cat = "Insertado"
            evento_dia = _normalizar_evento_sis(m_app.get("evento_dia", ""))
            mseed_dia = (m_app.get("mseed_dia") or "").strip()
            encoding_mseed = (m_app.get("encoding_mseed") or "").strip() or encoding_mseed
        elif rel_c is not None:
            res_rel = (rel_c.get("resultado") or "").strip().lower()
            evento_dia = _normalizar_evento_sis(rel_c.get("evento_catalogo", ""))
            dif_s = (rel_c.get("diferencia_s") or "").strip()
            if res_rel == "coincide":
                clave = (
                    (rel_c.get("fecha") or "").strip(),
                    (rel_c.get("hora") or "").strip(),
                    (rel_c.get("serial") or "").strip(),
                    (rel_c.get("estacion") or "").strip(),
                )
                ins = ins_por_clave.get(clave)
                res_ins = (ins.get("resultado_insercion") or "").strip().lower() if ins else ""
                otras_est = (ins.get("otras_nuestras") or "").strip() if ins else ""
                if res_ins == "propia":
                    en_cat_dia = "SI"
                    estado_ins_cat = "Insertado"
                elif res_ins == "cruzada":
                    en_cat_dia = "CRUZADA"
                    estado_ins_cat = "Cruzada"
                elif res_ins == "sin_marcar":
                    en_cat_dia = "SIN_MARCAR"
                    estado_ins_cat = "Sin marcar"
                else:
                    en_cat_dia = "SIN_MARCAR"
                    estado_ins_cat = "Coincide"
            elif res_rel == "cerca":
                en_cat_dia = "CERCA"
                estado_ins_cat = "Cerca"
            elif res_rel in ("sin_coincidencia", "sin_catalogo_del_dia"):
                en_cat_dia = "NO"
                estado_ins_cat = "No encontrado"
        elif reset_1980 == "si":
            en_cat_dia = "RESET_1980"
            estado_ins_cat = "Reset 1980"

        filas_ref_salida.append({
            "ruta_relativa": rel,
            "sha1": sha,
            "estacion": estacion,
            "identidad_estado": (r.get("identidad_estado") or "").strip(),
            "serial": serial,
            "fecha_inicio": fecha_ini,
            "reset_1980": reset_1980,
            "estado_revision": est_rev,
            "es_copia_interna": es_copia_interna,
            "ruta_canonica_ref": ruta_can if es_copia_interna == "si" else "",
            "n_copias_en_base": str(copias_en_ref.get(sha, 1)),
            "n_copias_fuera": str(copias_fuera.get(sha, 0)),
            "en_catalogo_dia": en_cat_dia,
            "estado_insercion_dia": estado_ins_cat,
            "evento_dia": evento_dia,
            "diferencia_s": dif_s,
            "otras_estaciones_dia": otras_est,
            "mseed_dia": mseed_dia,
            "encoding_mseed": encoding_mseed,
        })

        # Acumular resumen por estación contando una sola vez por SHA-1 único
        clave_res = sha or rel
        if clave_res not in sha_contabilizados_resumen:
            sha_contabilizados_resumen.add(clave_res)
            c = resumen_est[estacion or "DESCONOCIDA"]
            c["unicos"] += 1
            c[est_rev.lower()] += 1
            if est_rev == "Sismo":
                if en_cat_dia == "SI":
                    c["sismo_en_dia"] += 1
                elif en_cat_dia == "SIN_MARCAR":
                    c["sismo_listo_insertar"] += 1
                elif en_cat_dia == "CRUZADA":
                    c["sismo_cruzada"] += 1
                elif en_cat_dia == "CERCA":
                    c["sismo_cerca"] += 1
                elif en_cat_dia == "RESET_1980":
                    c["sismo_reset_1980"] += 1
                else:
                    c["sismo_sin_catalogo"] += 1

    # 6. Construir tabla de resumen por estación
    filas_resumen: List[Dict[str, str]] = []
    totales = Counter()
    for est in sorted(resumen_est.keys()):
        c = resumen_est[est]
        totales.update(c)
        filas_resumen.append({
            "estacion": est,
            "unicos": str(c["unicos"]),
            "sismo": str(c["sismo"]),
            "ruido": str(c["ruido"]),
            "pendiente": str(c["pendiente"]),
            "error": str(c["error"]),
            "sismo_en_dia": str(c["sismo_en_dia"]),
            "sismo_listo_insertar": str(c["sismo_listo_insertar"]),
            "sismo_cruzada": str(c["sismo_cruzada"]),
            "sismo_cerca": str(c["sismo_cerca"]),
            "sismo_sin_catalogo": str(c["sismo_sin_catalogo"]),
            "sismo_reset_1980": str(c["sismo_reset_1980"]),
        })
    filas_resumen.append({
        "estacion": "TOTAL",
        "unicos": str(totales["unicos"]),
        "sismo": str(totales["sismo"]),
        "ruido": str(totales["ruido"]),
        "pendiente": str(totales["pendiente"]),
        "error": str(totales["error"]),
        "sismo_en_dia": str(totales["sismo_en_dia"]),
        "sismo_listo_insertar": str(totales["sismo_listo_insertar"]),
        "sismo_cruzada": str(totales["sismo_cruzada"]),
        "sismo_cerca": str(totales["sismo_cerca"]),
        "sismo_sin_catalogo": str(totales["sismo_sin_catalogo"]),
        "sismo_reset_1980": str(totales["sismo_reset_1980"]),
    })

    # 7. Construir tabla de externos (solo clasificación + si es copia en referencia o nuevo)
    filas_ext_salida: List[Dict[str, str]] = []
    n_ext_copia = 0
    n_ext_nuevo = 0
    for r in sorted(filas_ext_crudas, key=lambda x: x["_rel_norm"].lower()):
        rel = r["_rel_norm"]
        sha = (r.get("sha1") or "").strip()
        est_rev = estado_canonico_sha.get(sha) or _normalizar_estado(r.get("estado_revision", ""))
        if est_rev == "Duplicado":
            est_rev = "Pendiente"
        ruta_ref = ruta_canonica_ref_por_sha.get(sha, "") if sha else ""
        es_copia_ref = "SI" if ruta_ref else "NO"
        if ruta_ref:
            n_ext_copia += 1
        else:
            n_ext_nuevo += 1
        filas_ext_salida.append({
            "ruta_relativa": rel,
            "sha1": sha,
            "serial": (r.get("serial") or "").strip(),
            "estacion": (r.get("estacion") or "").strip().upper(),
            "estado_revision": est_rev,
            "en_referencia": es_copia_ref,
            "ruta_en_referencia": ruta_ref,
        })

    # 8. Escribir los tres archivos de forma atómica y con respaldo previo
    cols_ref = [
        "ruta_relativa",
        "sha1",
        "estacion",
        "identidad_estado",
        "serial",
        "fecha_inicio",
        "reset_1980",
        "estado_revision",
        "es_copia_interna",
        "ruta_canonica_ref",
        "n_copias_en_base",
        "n_copias_fuera",
        "en_catalogo_dia",
        "estado_insercion_dia",
        "evento_dia",
        "diferencia_s",
        "otras_estaciones_dia",
        "mseed_dia",
        "encoding_mseed",
    ]
    cols_res = [
        "estacion",
        "unicos",
        "sismo",
        "ruido",
        "pendiente",
        "error",
        "sismo_en_dia",
        "sismo_listo_insertar",
        "sismo_cruzada",
        "sismo_cerca",
        "sismo_sin_catalogo",
        "sismo_reset_1980",
    ]
    cols_ext = [
        "ruta_relativa",
        "sha1",
        "serial",
        "estacion",
        "estado_revision",
        "en_referencia",
        "ruta_en_referencia",
    ]

    _escribir_csv_atomico_con_respaldo(dir_reporte / NOMBRE_REPORTE_REFERENCIA, cols_ref, filas_ref_salida, dir_respaldos)
    _escribir_csv_atomico_con_respaldo(dir_reporte / NOMBRE_RESUMEN_REFERENCIA, cols_res, filas_resumen, dir_respaldos)
    _escribir_csv_atomico_con_respaldo(dir_reporte / NOMBRE_CRUCE_EXTERNOS, cols_ext, filas_ext_salida, dir_respaldos)

    return {
        "ref_filas": len(filas_ref_salida),
        "ref_unicos": totales["unicos"],
        "ref_sismos": totales["sismo"],
        "ref_sismos_en_dia": totales["sismo_en_dia"],
        "ref_sismos_listos": totales["sismo_listo_insertar"],
        "ref_sismos_cruzados": totales["sismo_cruzada"],
        "ref_sismos_cerca": totales["sismo_cerca"],
        "ref_sismos_sin_cat": totales["sismo_sin_catalogo"],
        "ref_sismos_reset": totales["sismo_reset_1980"],
        "ext_filas": len(filas_ext_salida),
        "ext_copias_en_ref": n_ext_copia,
        "ext_nuevos": n_ext_nuevo,
    }


if __name__ == "__main__":
    raiz = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ_ACEL_DEFECTO
    res = generar_reporte_referencia(raiz)
    print("Reporte de referencia generado correctamente:")
    for k, v in res.items():
        print(f"  {k}: {v}")
