# -*- coding: utf-8 -*-
"""
Utilidades compartidas de vigilancia, proyección y registro de caudales de `CHA2`
para los subprogramas diarios (`marcar_eventos.py` y `extraer_integrado.py`).

Replica exactamente la fórmula y el contrato de `caudales.csv` de
`modulos externos/caudales_filtraciones.py`:
  - Archivo: `<directorio_trabajo>/caudales.csv` (separador `;`, sin cabecera):
      `AAAAMMDD_HHMMSS.sis;caudal_entero;bandera`  (`bandera`: `1` confirmado, `0` ignorado)
  - Fórmula: `Q = int(1.214 * 3_500_000 / delta_t_seg)`
  - Proyección: moda de las últimas 10 mediciones confirmadas válidas (`Q > 0`),
    mediana en caso de empate.
"""

from __future__ import annotations

from collections import Counter
import csv
from datetime import date, datetime, timedelta
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple


FACTOR_CALIBRACION_CHA2 = 1.214
VOLUMEN_REF_CHA2 = 3_500_000.0
CAUDAL_NOMINAL_DEFECTO = 450


def _ruta_caudales_csv(directorio_trabajo: str | Path) -> Path:
    return Path(str(directorio_trabajo)) / "caudales.csv"


def _parsear_sis_a_dt(nombre_sis: str) -> Optional[datetime]:
    nom = str(nombre_sis or "").strip()
    if not nom:
        return None
    if len(nom) == 17 and nom.lower().endswith(".sis"):
        nom = "20" + nom
    base = nom[:-4] if nom.lower().endswith(".sis") else nom
    if len(base) < 15:
        return None
    try:
        return datetime.strptime(base[:15], "%Y%m%d_%H%M%S")
    except ValueError:
        return None


def _normalizar_nombre_sis(nombre_sis: str) -> str:
    dt = _parsear_sis_a_dt(nombre_sis)
    if dt is None:
        return str(nombre_sis or "").strip()
    return dt.strftime("%Y%m%d_%H%M%S.sis")


def cargar_caudales_csv(directorio_trabajo: str | Path) -> List[List[str]]:
    """Lee `<directorio_trabajo>/caudales.csv` devolviendo filas `[nombre_sis, caudal, bandera]`."""
    ruta = _ruta_caudales_csv(directorio_trabajo)
    if not ruta.is_file():
        return []
    filas: List[List[str]] = []
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta.open("r", encoding=enc, newline="") as fp:
                for linea in fp:
                    txt = linea.strip()
                    if not txt:
                        continue
                    delim = ";" if ";" in txt else ","
                    partes = [p.strip() for p in txt.split(delim)]
                    if len(partes) >= 3 and _parsear_sis_a_dt(partes[0]) is not None:
                        filas.append([partes[0], partes[1], partes[2]])
            return filas
        except UnicodeDecodeError:
            filas.clear()
            continue
    return filas


def _guardar_caudales_csv_atomico(directorio_trabajo: str | Path, filas: List[List[str]]) -> Path:
    ruta = _ruta_caudales_csv(directorio_trabajo)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    filas_ord = sorted(
        filas,
        key=lambda f: _parsear_sis_a_dt(f[0]) or datetime.min,
    )
    tmp = ruta.parent / f".{ruta.name}.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp, delimiter=";")
        for f in filas_ord:
            w.writerow([f[0], f[1], f[2]])
        fp.flush()
        try:
            os.fsync(fp.fileno())
        except OSError:
            pass
    os.replace(tmp, ruta)
    return ruta


def calcular_prediccion_cha2(
    directorio_trabajo: str | Path,
    fecha_dia: Optional[date] = None,
) -> Optional[Dict[str, object]]:
    """
    Calcula la proyección de ciclos esperados de `CHA2` usando la moda de las
    últimas 10 mediciones confirmadas (`bandera == '1'`, `Q > 0`) de `caudales.csv`.

    Si `fecha_dia` se entrega, calcula además:
      - `proyectados_dia`: lista de `(dt_esperado, dt_min, dt_max)` que caen en `fecha_dia`
        (proyectando hacia adelante desde la última marca confirmada anterior o del día).
      - `confirmados_dia`: lista de `(dt, caudal)` ya confirmados en `fecha_dia`.
    """
    filas = cargar_caudales_csv(directorio_trabajo)
    if not filas:
        return None

    confirmados: List[Tuple[datetime, str, int]] = []
    for f in filas:
        if len(f) < 3 or str(f[2]).strip() != "1":
            continue
        dt = _parsear_sis_a_dt(f[0])
        if dt is None:
            continue
        caudal = int(f[1]) if str(f[1]).strip().isdigit() else 0
        confirmados.append((dt, _normalizar_nombre_sis(f[0]), caudal))

    if not confirmados:
        return None

    confirmados.sort(key=lambda x: x[0])

    # Si se consulta un día histórico, usar como base las marcas hasta el fin de ese día
    # para no contaminar la proyección con marcas futuras; si el día es posterior a la
    # última marca, usar toda la serie hasta el final.
    if fecha_dia is not None:
        fin_dia = datetime(fecha_dia.year, fecha_dia.month, fecha_dia.day, 23, 59, 59)
        ini_dia = datetime(fecha_dia.year, fecha_dia.month, fecha_dia.day, 0, 0, 0)
        base_serie = [ev for ev in confirmados if ev[0] <= fin_dia]
        if not base_serie:
            base_serie = confirmados
        confirmados_dia = [(ev[0], ev[2]) for ev in confirmados if ini_dia <= ev[0] <= fin_dia]
    else:
        base_serie = confirmados
        confirmados_dia = []
        ini_dia = None
        fin_dia = None

    ultimo_dt, ultimo_nom, ultimo_q_fila = base_serie[-1]
    caudales_validos = [ev[2] for ev in base_serie if ev[2] > 0]
    ultimos_10 = caudales_validos[-10:] if caudales_validos else []

    if ultimos_10:
        conteo = Counter(ultimos_10)
        max_frec = max(conteo.values())
        modas = [val for val, frec in conteo.items() if frec == max_frec]
        if len(modas) == 1:
            caudal_ref = int(modas[0])
        else:
            ord_10 = sorted(ultimos_10)
            caudal_ref = int(ord_10[len(ord_10) // 2])
    elif ultimo_q_fila > 0:
        caudal_ref = int(ultimo_q_fila)
    else:
        caudal_ref = CAUDAL_NOMINAL_DEFECTO

    delta_t_seg = int(FACTOR_CALIBRACION_CHA2 * VOLUMEN_REF_CHA2 / max(1, caudal_ref))
    margen_seg = max(600, min(1800, int(delta_t_seg * 0.10)))  # ±10% (10 a 30 min)
    dt_siguiente = ultimo_dt + timedelta(seconds=delta_t_seg)

    # Proyectar los ciclos esperados dentro de `fecha_dia`
    proyectados_dia: List[Tuple[datetime, datetime, datetime]] = []
    if ini_dia is not None and fin_dia is not None and delta_t_seg > 0:
        # Si ya hubo marcas hoy, proyectar desde la última marca de hoy; si no, desde la última previa
        base_proj = ultimo_dt
        # Avanzar al primer ciclo que pueda tocar `fecha_dia`
        t_cand = base_proj + timedelta(seconds=delta_t_seg)
        if t_cand < ini_dia - timedelta(seconds=margen_seg):
            pasos = int(((ini_dia - timedelta(seconds=margen_seg)) - base_proj).total_seconds() // delta_t_seg)
            t_cand = base_proj + timedelta(seconds=max(1, pasos) * delta_t_seg)
        guarda = 0
        while t_cand <= fin_dia + timedelta(seconds=margen_seg) and guarda < 24:
            if (t_cand + timedelta(seconds=margen_seg)) >= ini_dia and (t_cand - timedelta(seconds=margen_seg)) <= fin_dia:
                proyectados_dia.append((
                    t_cand,
                    t_cand - timedelta(seconds=margen_seg),
                    t_cand + timedelta(seconds=margen_seg),
                ))
            t_cand += timedelta(seconds=delta_t_seg)
            guarda += 1

    # Estado de alerta respecto al final del día consultado (o ahora si es hoy)
    ahora = datetime.now()
    ref_tiempo = ahora if (fin_dia is None or fin_dia >= ahora) else fin_dia
    transcurrido_seg = max(0.0, (ref_tiempo - ultimo_dt).total_seconds())
    horas_transcurridas = round(transcurrido_seg / 3600.0, 1)
    ratio = transcurrido_seg / delta_t_seg if delta_t_seg > 0 else 0.0
    if ratio > 1.5:
        estado = "ALERTA_CRITICA"
    elif ratio > 1.0:
        estado = "PENDIENTE"
    else:
        estado = "NORMAL"

    return {
        "ultimo_nombre": ultimo_nom,
        "ultimo_dt": ultimo_dt,
        "caudal_referencia": caudal_ref,
        "delta_t_seg": delta_t_seg,
        "delta_t_horas": round(delta_t_seg / 3600.0, 1),
        "margen_seg": margen_seg,
        "dt_esperado": dt_siguiente,
        "horas_transcurridas": horas_transcurridas,
        "estado": estado,
        "confirmados_dia": confirmados_dia,
        "proyectados_dia": proyectados_dia,
    }


def registrar_evento_control_cha2(
    directorio_trabajo: str | Path,
    nombre_sis: str,
    umbral_duplicado_seg: int = 1800,
) -> Optional[Dict[str, object]]:
    """
    Registra un evento `CONTROL` de `CHA2` en `<directorio_trabajo>/caudales.csv`,
    calculando su caudal contra la marca confirmada inmediatamente anterior,
    evitando duplicados en `< umbral_duplicado_seg` (30 min), ordenando
    cronológicamente y recalculando la siguiente marca esperada.
    """
    dt_nuevo = _parsear_sis_a_dt(nombre_sis)
    if dt_nuevo is None:
        return None
    nom_norm = dt_nuevo.strftime("%Y%m%d_%H%M%S.sis")

    filas = cargar_caudales_csv(directorio_trabajo)

    # Buscar si ya existe un registro cercano (< 30 min) para reemplazarlo en vez de duplicar
    reemplazado = False
    filas_filtradas: List[List[str]] = []
    for f in filas:
        dt_f = _parsear_sis_a_dt(f[0])
        if dt_f is not None and abs((dt_f - dt_nuevo).total_seconds()) < umbral_duplicado_seg:
            reemplazado = True
            continue
        filas_filtradas.append(f)

    # Buscar la marca confirmada inmediatamente anterior (al menos 10 min antes)
    dt_prev: Optional[datetime] = None
    for f in filas_filtradas:
        if len(f) < 3 or str(f[2]).strip() != "1":
            continue
        dt_f = _parsear_sis_a_dt(f[0])
        if dt_f is not None and dt_f < dt_nuevo - timedelta(seconds=600):
            if dt_prev is None or dt_f > dt_prev:
                dt_prev = dt_f

    if dt_prev is not None:
        dt_seg = (dt_nuevo - dt_prev).total_seconds()
        caudal_calc = int(FACTOR_CALIBRACION_CHA2 * VOLUMEN_REF_CHA2 / dt_seg) if dt_seg > 600 else 0
    else:
        caudal_calc = 0

    filas_filtradas.append([nom_norm, str(caudal_calc), "1"])
    _guardar_caudales_csv_atomico(directorio_trabajo, filas_filtradas)

    pred = calcular_prediccion_cha2(directorio_trabajo, fecha_dia=dt_nuevo.date())
    return {
        "nombre_sis": nom_norm,
        "caudal": caudal_calc,
        "reemplazado": reemplazado,
        "dt_proximo": pred["dt_esperado"] if pred else None,
        "delta_t_horas": pred["delta_t_horas"] if pred else None,
    }
