"""
================================================================================
Librería:  rsa_analisis_estructural.py
Propósito: Motor reproducible de Análisis Dinámico Estructural (SHM / SAP2000)
           integrado directamente con la base de datos activa de la Red Sísmica
           del Austro (RSA) y `estaciones.csv`.

           Soporta estructuras con 2, 4, 15 o más acelerómetros organizados en
           uno o varios Grupos / Sistemas independientes (ej. Presa Chanlud
           separada en `ETNA` [CHAB Base → CHAC Respuesta] y `RSA_20BIT`
           [CHA2 Base → CHA1 Respuesta]; o un edificio con 1 estación Base/Sótano
           y 14 acelerómetros en pisos superiores).

           Etapas ejecutadas por cada grupo independiente:
             1. Escaneo directo de la BD activa (`DIA/AAAA/AAAA_MM/AAAA_MM_DD/eventos/`)
                en el rango de fechas solicitado y carga de factores oficiales de
                `estaciones.csv` (modo estrictamente solo lectura sobre la BD).
             2. Preprocesamiento (corrección de línea base, taper, pasa-banda
                Butterworth orden 4 sin desfase, remuestreo común, corrección de
                canales/polaridad, rotación estructural y alineación temporal).
             3. Consolidación de MiniSEED por grupo (`mseed_combinado/<GRUPO>/`)
                y control de calidad por SNR (2–15 Hz).
             4. Función de Transferencia empírica H_k(f) = |F_k(f)| / |F_Base(f)|,
                coherencia espectral γ²_k(f), frecuencias modales f1–f4,
                amplificación dinámica (PGA y RMS) y amortiguamiento modal ζ1
                para cada estación de respuesta k respecto a la Base del grupo.
             5. Evolución temporal de f1 y cruce opcional con niveles de embalse
                (con ajuste automático de referencia horaria UTC-5 / UTC / manual).
             6. Exportación de Top N eventos por grupo listos para SAP2000
                (`BASE_*.txt`, `<ESTACION>_*.txt` en m/s² y `espectros_respuesta_5pct.csv`).
             7. Figuras por grupo + figuras comparativas globales + informe Markdown y JSON.

Uso CLI:
    python rsa_analisis_estructural.py --directorio_bd "<raiz_bd>" ^
        --fecha_inicio 2020-01-01 --fecha_fin 2026-12-31 --salida "<dir_salida>"
================================================================================
"""

import argparse
import json
import math
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import obspy
import pandas as pd
from obspy import Stream, Trace
from scipy import signal

_DIR_LIBRERIAS = str(Path(__file__).resolve().parent)
if _DIR_LIBRERIAS not in sys.path:
    sys.path.insert(0, _DIR_LIBRERIAS)
from metodos_gestion import lectura_archivo, obtener_directorios


COMPONENTES_ESTRUCTURALES = ("Radial", "Tangencial", "Vertical")
CODIGOS_CANAL_ESTRUCTURAL = {
    "Radial": "HNR",
    "Tangencial": "HNT",
    "Vertical": "HNZ",
}

# Convenciones instrumentales verificadas para Chanlud (canales y polaridades)
_PERFILES_CONOCIDOS = {
    "CHAB": {
        "mapa_canales": {"ENR": "Radial", "ENT": "Tangencial", "ENV": "Vertical", "0": "Radial", "1": "Vertical", "2": "Tangencial"},
        "polaridades": {"Radial": 1, "Tangencial": 1, "Vertical": 1},
    },
    "CHAC": {
        "mapa_canales": {"ENR": "Radial", "ENT": "Tangencial", "ENV": "Vertical", "0": "Radial", "1": "Vertical", "2": "Tangencial"},
        "polaridades": {"Radial": 1, "Tangencial": 1, "Vertical": 1},
    },
    "CHA1": {
        "mapa_canales": {"ENT": "Radial", "ENV": "Tangencial", "ENR": "Vertical", "1": "Radial", "2": "Tangencial", "0": "Vertical"},
        "polaridades": {"Radial": 1, "Tangencial": 1, "Vertical": -1},
    },
    "CHA2": {
        "mapa_canales": {"ENT": "Radial", "ENV": "Tangencial", "ENR": "Vertical", "1": "Radial", "2": "Tangencial", "0": "Vertical"},
        "polaridades": {"Radial": -1, "Tangencial": -1, "Vertical": -1},
    },
}


def ruta_estaciones_csv_por_defecto() -> str:
    """Resuelve la ruta oficial `procesamiento/datos/estaciones.csv`."""
    ruta_src = Path(__file__).resolve().parent.parent.parent
    return str(ruta_src / "datos" / "estaciones.csv")


def ruta_estructuras_json_por_defecto() -> str:
    """Resuelve la ruta persistente `procesamiento/datos/estructuras_analisis.json`."""
    ruta_src = Path(__file__).resolve().parent.parent.parent
    return str(ruta_src / "datos" / "estructuras_analisis.json")


def cargar_catalogo_estaciones(ruta_estaciones_csv: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """
    Lee `estaciones.csv` y retorna un diccionario `CODIGO -> metadatos` con:
    `nombre`, `sensor`, `factor_mul`, `factor_a_m_s2`, `muestreo`, `altitud_m`, `lat`, `lon`.
    """
    ruta = ruta_estaciones_csv or ruta_estaciones_csv_por_defecto()
    catalogo: Dict[str, Dict[str, Any]] = {}
    if not os.path.exists(ruta):
        return catalogo

    try:
        df = pd.read_csv(ruta, sep=";", encoding="latin-1")
    except Exception:
        df = pd.read_csv(ruta, sep=";", encoding="utf-8", errors="ignore")

    for _, r in df.iterrows():
        try:
            num_est = int(float(r.iloc[0])) if pd.notna(r.iloc[0]) else -1
            cod = str(r.iloc[2]).strip().upper()
            if not cod or cod == "NAN":
                continue
            nombre = str(r.iloc[1]).strip()
            sensor = str(r.iloc[3]).strip().upper()
            fac_mul = float(r.iloc[12]) if pd.notna(r.iloc[12]) and float(r.iloc[12]) != 0 else 1.0
            # Conversión oficial RSA: acel_cm_s2 = raw / FACTOR_MUL  =>  acel_m_s2 = raw / (FACTOR_MUL * 100)
            factor_a_m_s2 = 1.0 / (fac_mul * 100.0)
            muestreo = float(r.iloc[17]) if len(r) > 17 and pd.notna(r.iloc[17]) else 200.0
            lon = float(r.iloc[18]) if len(r) > 18 and pd.notna(r.iloc[18]) else 0.0
            lat = float(r.iloc[19]) if len(r) > 19 and pd.notna(r.iloc[19]) else 0.0
            alt = float(r.iloc[20]) if len(r) > 20 and pd.notna(r.iloc[20]) else 0.0
            perfil = _PERFILES_CONOCIDOS.get(cod, {})
            catalogo[cod] = {
                "num_est": num_est,
                "codigo": cod,
                "nombre": nombre,
                "sensor": sensor,
                "factor_mul": fac_mul,
                "factor_a_m_s2": factor_a_m_s2,
                "muestreo_hz": muestreo,
                "altitud_m": alt,
                "latitud": lat,
                "longitud": lon,
                "mapa_canales": dict(perfil.get("mapa_canales", {})),
                "polaridades": dict(perfil.get("polaridades", {"Radial": 1, "Tangencial": 1, "Vertical": 1})),
            }
        except Exception:
            continue
    return catalogo


def configuracion_chanlud_separada_por_defecto(catalogo_estaciones: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """
    Retorna la lista inicial de estaciones de Presa Chanlud separada en dos
    sistemas independientes con sus ángulos de rotación hacia el sistema global
    `(X, Y)` de SAP2000 (Base en estribo izquierdo `-20.14°`, Cima en estribo
    derecho `+23.60°`):
      - Grupo `ETNA`: `CHAB` (BASE) + `CHAC` (RESPUESTA)
      - Grupo `RSA_20BIT`: `CHA2` (BASE) + `CHA1` (RESPUESTA)
    """
    cat = catalogo_estaciones or {}
    def _cota(cod: str, default_z: float) -> float:
        return float(cat.get(cod, {}).get("altitud_m", default_z) or default_z)

    return [
        {"activa": True, "grupo": "ETNA",      "estacion": "CHAB", "rol": "BASE",      "cota_m": 3642.6, "angulo_a_global_deg": -20.14, "nivel_nombre": "Base ETNA"},
        {"activa": True, "grupo": "ETNA",      "estacion": "CHAC", "rol": "RESPUESTA", "cota_m": 3688.8, "angulo_a_global_deg":  23.60, "nivel_nombre": "Cima ETNA"},
        {"activa": True, "grupo": "RSA_20BIT", "estacion": "CHA2", "rol": "BASE",      "cota_m": 3642.6, "angulo_a_global_deg": -20.14, "nivel_nombre": "Base 20-bit"},
        {"activa": True, "grupo": "RSA_20BIT", "estacion": "CHA1", "rol": "RESPUESTA", "cota_m": 3688.8, "angulo_a_global_deg":  23.60, "nivel_nombre": "Cima 20-bit"},
    ]


def perfiles_estructuras_por_defecto(catalogo_estaciones: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Dict[str, Any]]:
    """
    Construye el catálogo inicial de estructuras / campamentos instrumentados
    a partir de las estaciones registradas en `estaciones.csv`.
    Cada perfil guarda nombre, modo de ejes (`locales` o `globales`) y lista de
    estaciones con su rol (`BASE` / `RESPUESTA`), cota, ángulo individual a ejes
    globales (`angulo_a_global_deg`) y sistema instrumental (`grupo`).
    """
    cat = catalogo_estaciones or {}

    def _cota(cod: str, default_z: float) -> float:
        return float(cat.get(cod, {}).get("altitud_m", default_z) or default_z)

    return {
        "Presa Chanlud": {
            "nombre": "Presa Chanlud",
            "modo_ejes": "locales",
            "estaciones": configuracion_chanlud_separada_por_defecto(cat),
        },
        "Presa Labrado": {
            "nombre": "Presa Labrado",
            "modo_ejes": "locales",
            "estaciones": [
                {"activa": True, "grupo": "Principal", "estacion": "LAB1", "rol": "BASE",      "cota_m": _cota("LAB1", 3470.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "LAB2", "rol": "RESPUESTA", "cota_m": _cota("LAB2", 3470.0), "angulo_a_global_deg": 0.0},
            ],
        },
        "Presa Daniel Palacios": {
            "nombre": "Presa Daniel Palacios",
            "modo_ejes": "locales",
            "estaciones": [
                {"activa": True, "grupo": "Principal", "estacion": "DPBA", "rol": "BASE",      "cota_m": _cota("DPBA", 1835.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "DPME", "rol": "RESPUESTA", "cota_m": _cota("DPME", 1916.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "DPCI", "rol": "RESPUESTA", "cota_m": _cota("DPCI", 1998.0), "angulo_a_global_deg": 0.0},
            ],
        },
        "Presa Mazar": {
            "nombre": "Presa Mazar",
            "modo_ejes": "locales",
            "estaciones": [
                {"activa": True, "grupo": "Principal", "estacion": "MABA", "rol": "BASE",      "cota_m": _cota("MABA", 2120.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "MACI", "rol": "RESPUESTA", "cota_m": _cota("MACI", 2198.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "MADE", "rol": "RESPUESTA", "cota_m": _cota("MADE", 2212.0), "angulo_a_global_deg": 0.0},
            ],
        },
        "Edificio EEE": {
            "nombre": "Edificio EEE",
            "modo_ejes": "locales",
            "estaciones": [
                {"activa": True, "grupo": "Principal", "estacion": "EEBA", "rol": "BASE",      "cota_m": _cota("EEBA", 2478.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "EEAN", "rol": "RESPUESTA", "cota_m": _cota("EEAN", 2478.0), "angulo_a_global_deg": 0.0},
                {"activa": True, "grupo": "Principal", "estacion": "EEAS", "rol": "RESPUESTA", "cota_m": _cota("EEAS", 2478.0), "angulo_a_global_deg": 0.0},
            ],
        },
    }


def cargar_perfiles_estructuras(
    catalogo_estaciones: Optional[Dict[str, Dict[str, Any]]] = None,
    ruta_json: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """
    Carga los perfiles de estructuras/grupos guardados desde
    `procesamiento/datos/estructuras_analisis.json`. Si el archivo aún no existe,
    retorna los perfiles base generados desde `estaciones.csv`.
    """
    ruta = ruta_json or ruta_estructuras_json_por_defecto()
    perfiles = perfiles_estructuras_por_defecto(catalogo_estaciones)
    if not os.path.exists(ruta):
        return perfiles

    try:
        with open(ruta, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        guardados = data.get("estructuras", data) if isinstance(data, dict) else {}
        if isinstance(guardados, dict) and guardados:
            perfiles_cargados: Dict[str, Dict[str, Any]] = {}
            for nom, cfg in guardados.items():
                if not isinstance(cfg, dict):
                    continue
                est_l = cfg.get("estaciones", [])
                if isinstance(est_l, list):
                    nom_limpio = str(cfg.get("nombre", nom)).strip() or str(nom).strip()
                    modo_e = str(cfg.get("modo_ejes", "locales")).strip().lower()
                    if modo_e not in ("locales", "globales"):
                        modo_e = "locales"
                    perfiles_cargados[nom_limpio] = {
                        "nombre": nom_limpio,
                        "modo_ejes": modo_e,
                        "estaciones": est_l,
                    }
            if perfiles_cargados:
                return perfiles_cargados
    except Exception:
        pass
    return perfiles


def guardar_perfiles_estructuras(
    perfiles: Dict[str, Dict[str, Any]],
    ruta_json: Optional[str] = None,
) -> str:
    """
    Guarda el diccionario completo de perfiles de estructuras/grupos en
    `procesamiento/datos/estructuras_analisis.json` para carga automática.
    """
    ruta = ruta_json or ruta_estructuras_json_por_defecto()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    payload = {
        "version": 1,
        "actualizado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "estructuras": perfiles,
    }
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return ruta


def _extraer_evento_y_fecha_desde_nombre(nombre_archivo: str) -> Tuple[str, str]:
    """
    Extrae `(evento_id, fecha_utc_iso)` normalizados a 4 dígitos de año a partir de
    `<EST>_YYYYMMDD_HHMMSS.mseed`, `<EST>_YYMMDD_HHMMSS.mseed`,
    `YYYYMMDD_HHMMSS.sis` o `YYMMDD_HHMMSS.sis`.
    """
    stem = Path(nombre_archivo).stem
    m8 = re.search(r"(\d{8})_(\d{6})", stem)
    if m8:
        f_str, h_str = m8.group(1), m8.group(2)
        ev_id = f"{f_str}_{h_str}"
        fecha_iso = f"{f_str[0:4]}-{f_str[4:6]}-{f_str[6:8]} {h_str[0:2]}:{h_str[2:4]}:{h_str[4:6]}"
        return ev_id, fecha_iso
    m6 = re.search(r"(?<!\d)(\d{6})_(\d{6})", stem)
    if m6:
        f6, h_str = m6.group(1), m6.group(2)
        pref_siglo = "19" if int(f6[0:2]) >= 80 else "20"
        f_str = pref_siglo + f6
        ev_id = f"{f_str}_{h_str}"
        fecha_iso = f"{f_str[0:4]}-{f_str[4:6]}-{f_str[6:8]} {h_str[0:2]}:{h_str[2:4]}:{h_str[4:6]}"
        return ev_id, fecha_iso
    return stem, ""


def escanear_mseed_desde_bd_rsa(
    directorio_bd: str,
    fecha_inicio: date,
    fecha_fin: date,
    codigos_estaciones: List[str],
    callback_progreso: Optional[Callable[[int, str], None]] = None,
    catalogo_estaciones: Optional[Dict[str, Dict[str, Any]]] = None,
    solo_aportantes: bool = True,
) -> pd.DataFrame:
    """
    Escanea la base de datos activa de la RSA usando los métodos oficiales de
    `metodos_gestion.py` (`obtener_directorios` + `lectura_archivo`):
      1. Para cada día en `[fecha_inicio, fecha_fin]`, resuelve los directorios
         canónicos desde `<directorio_bd>/AAAAMMDD000000` (soportando todos los
         layouts de `DIA/` y nombres de 2 o 4 dígitos de año).
      2. Lee la matriz diaria `AAAAMMDD000000.csv` (o `AAMMDD000000.csv`) para
         localizar cada evento y sus `.mseed` en `Directorio_eventos`
         (`.../mseed/eventos/`), respetando los tokens `EEEECBFFIISS` (offset +3).
         Si `solo_aportantes=True`, exige que la estación esté marcada como
         aportante (`pos5 == '1'` en `EEEECBFFIISS`).
      3. Si `solo_aportantes=False` (o el día no posee CSV diario), complementa
         con los `.mseed` de las estaciones solicitadas presentes en
         `Directorio_eventos`.
    """
    codigos_set = {str(c).strip().upper() for c in codigos_estaciones if str(c).strip()}
    if not codigos_set or not directorio_bd or not os.path.isdir(directorio_bd):
        return pd.DataFrame()

    cat_est = catalogo_estaciones if catalogo_estaciones is not None else cargar_catalogo_estaciones()
    mapa_num_est = {
        cod: int(info.get("num_est", -1))
        for cod, info in cat_est.items()
        if cod in codigos_set and int(info.get("num_est", -1)) >= 0
    }

    total_dias = max((fecha_fin - fecha_inicio).days + 1, 1)
    filas = []
    vistos = set()
    dia_act = fecha_inicio
    idx_dia = 0

    while dia_act <= fecha_fin:
        if callback_progreso and idx_dia % 45 == 0:
            pct = int(2 + 16 * idx_dia / total_dias)
            callback_progreso(pct, f"Escaneando BD activa ({dia_act.strftime('%Y-%m-%d')})...")

        ruta_ref_dia = os.path.join(directorio_bd, f"{dia_act.strftime('%Y%m%d')}000000")
        try:
            dirs = obtener_directorios(ruta_ref_dia)
        except Exception:
            dia_act += timedelta(days=1)
            idx_dia += 1
            continue

        dir_eventos = dirs.get("Directorio_eventos", "")
        archivo_csv = dirs.get("archivo_csv", "")
        tiene_csv_dia = bool(archivo_csv and os.path.isfile(archivo_csv))
        descartados_no_aport = set()

        # 1) Indexar desde la matriz oficial AAAAMMDD000000.csv (o AAMMDD000000.csv)
        if tiene_csv_dia and os.path.isdir(dir_eventos):
            filas_csv = lectura_archivo(archivo_csv) or []
            for fila in filas_csv:
                if len(fila) < 4:
                    continue
                nom_ev = str(fila[1]).strip()
                if not nom_ev or nom_ev.lower() in ("archivo", "evento", "nombre"):
                    continue
                ev_id, fecha_iso = _extraer_evento_y_fecha_desde_nombre(nom_ev)
                if not fecha_iso:
                    continue
                # Sufijos candidatos: 4 dígitos (YYYYMMDD_HHMMSS) y 2 dígitos históricos (YYMMDD_HHMMSS)
                suf_4d = f"_{ev_id}.mseed"
                suf_2d = f"_{ev_id[2:]}.mseed" if len(ev_id) == 15 else suf_4d

                for cod in codigos_set:
                    # Verificar token EEEECBFFIISS en columna num_est + 3
                    es_aportante = True
                    idx_col = mapa_num_est.get(cod, -1)
                    if idx_col >= 0 and (idx_col + 3) < len(fila):
                        token = str(fila[idx_col + 3]).strip()
                        if not token:
                            if solo_aportantes:
                                descartados_no_aport.add((ev_id, cod))
                            continue
                        es_aportante = len(token) > 5 and token[5] == "1"
                        if solo_aportantes and not es_aportante:
                            descartados_no_aport.add((ev_id, cod))
                            continue
                    ruta_mseed = ""
                    nom_mseed = ""
                    for suf in (suf_4d, suf_2d):
                        cand_nom = f"{cod}{suf}"
                        cand_ruta = os.path.join(dir_eventos, cand_nom)
                        if os.path.isfile(cand_ruta):
                            ruta_mseed = cand_ruta
                            nom_mseed = cand_nom
                            break
                    if ruta_mseed:
                        clave = (ev_id, cod)
                        if clave not in vistos:
                            vistos.add(clave)
                            filas.append({
                                "evento_id": ev_id,
                                "fecha_utc": fecha_iso,
                                "estacion": cod,
                                "aportante": es_aportante,
                                "archivo_mseed": nom_mseed,
                                "ruta_mseed": ruta_mseed,
                            })

        # 2) Complemento directo sobre Directorio_eventos (solo si no exige HAB=1 o no hay CSV del día)
        if dir_eventos and os.path.isdir(dir_eventos) and (not solo_aportantes or not tiene_csv_dia):
            try:
                for nom in os.listdir(dir_eventos):
                    if not nom.lower().endswith((".mseed", ".miniseed")):
                        continue
                    prefijo = nom.split("_")[0].strip().upper()
                    if prefijo not in codigos_set:
                        continue
                    ev_id, fecha_iso = _extraer_evento_y_fecha_desde_nombre(nom)
                    clave = (ev_id, prefijo)
                    if clave in vistos or clave in descartados_no_aport:
                        continue
                    vistos.add(clave)
                    filas.append({
                        "evento_id": ev_id,
                        "fecha_utc": fecha_iso,
                        "estacion": prefijo,
                        "aportante": not tiene_csv_dia,
                        "archivo_mseed": nom,
                        "ruta_mseed": os.path.join(dir_eventos, nom),
                    })
            except Exception:
                pass

        dia_act += timedelta(days=1)
        idx_dia += 1

    return pd.DataFrame(filas)


def _preparar_traza_fisica(
    tr: Trace,
    factor_a_m_s2: float,
    freqmin: float = 0.5,
    freqmax: float = 25.0,
    fs_objetivo: float = 200.0,
) -> Trace:
    """Convierte a m/s² (`float64`), corrige línea base, aplica taper, filtra y remuestrea en memoria."""
    t = tr.copy()
    t.data = t.data.astype(np.float64) * float(factor_a_m_s2)
    t.detrend("demean")
    t.detrend("linear")
    t.taper(max_percentage=0.05, type="hann")
    nyq = 0.5 * float(t.stats.sampling_rate)
    fmax_eff = min(float(freqmax), 0.95 * nyq)
    if freqmin > 0.0 and fmax_eff > freqmin:
        t.filter("bandpass", freqmin=float(freqmin), freqmax=fmax_eff, corners=4, zerophase=True)
    if fs_objetivo and abs(float(t.stats.sampling_rate) - float(fs_objetivo)) > 1e-3:
        t.resample(float(fs_objetivo))
    return t


def _rotar_horizontales(radial: np.ndarray, tangencial: np.ndarray, azimut_deg: float) -> Tuple[np.ndarray, np.ndarray]:
    if abs(azimut_deg) < 1e-9:
        return radial, tangencial
    rad = math.radians(azimut_deg)
    c, s = math.cos(rad), math.sin(rad)
    return radial * c + tangencial * s, -radial * s + tangencial * c


def _extraer_componentes_estacion(
    st: Stream,
    info_est: Dict[str, Any],
    freqmin: float,
    freqmax: float,
    fs_objetivo: float,
    azimut_radial_deg: float = 0.0,
) -> Dict[str, Trace]:
    """Convierte un Stream a `{'Radial', 'Tangencial', 'Vertical'}` en `m/s²`."""
    factor = float(info_est.get("factor_a_m_s2", 1.0))
    mapa_ch = dict(info_est.get("mapa_canales", {}))
    pols = dict(info_est.get("polaridades", {}))

    # Auto-detección de orientación 1g (DC ~258000 cuentas) para CHA1/CHA2:
    # En eventos post-2023-03-18 la gravedad está en ENV (estándar ENR=Radial, ENT=Tangencial, ENV=Vertical),
    # mientras que en eventos históricos (ej. 2023-03-18) estaba en ENR.
    cod_est = str(info_est.get("codigo", "")).strip().upper()
    if cod_est in ("CHA1", "CHA2") and len(st) >= 3:
        medias_ch = {str(tr.stats.channel).strip().upper(): abs(float(np.mean(tr.data))) for tr in st if len(tr.data) > 0}
        if medias_ch:
            ch_1g = max(medias_ch, key=medias_ch.get)
            if ch_1g == "ENV" and medias_ch.get("ENV", 0.0) > 100000.0:
                mapa_ch = {"ENR": "Radial", "ENT": "Tangencial", "ENV": "Vertical", "0": "Radial", "1": "Tangencial", "2": "Vertical"}

    comps: Dict[str, Trace] = {}
    for idx_tr, tr in enumerate(st):
        ch = str(tr.stats.channel).strip().upper()
        comp_dest = mapa_ch.get(ch)
        if not comp_dest:
            if ch.endswith(("R", "N", "1")):
                comp_dest = "Radial"
            elif ch.endswith(("T", "E", "2")):
                comp_dest = "Tangencial"
            elif ch.endswith(("V", "Z")):
                comp_dest = "Vertical"
            elif idx_tr < 3:
                comp_dest = COMPONENTES_ESTRUCTURALES[idx_tr]
        if not comp_dest or comp_dest in comps:
            continue
        tr_proc = _preparar_traza_fisica(tr, factor, freqmin=freqmin, freqmax=freqmax, fs_objetivo=fs_objetivo)
        if int(pols.get(comp_dest, 1)) < 0:
            tr_proc.data = -tr_proc.data
        comps[comp_dest] = tr_proc

    if abs(azimut_radial_deg) > 1e-9 and "Radial" in comps and "Tangencial" in comps:
        t0 = max(comps["Radial"].stats.starttime, comps["Tangencial"].stats.starttime)
        t1 = min(comps["Radial"].stats.endtime, comps["Tangencial"].stats.endtime)
        if t1 > t0:
            tr_r = comps["Radial"].copy().trim(t0, t1)
            tr_t = comps["Tangencial"].copy().trim(t0, t1)
            n = min(len(tr_r.data), len(tr_t.data))
            r_rot, t_rot = _rotar_horizontales(tr_r.data[:n], tr_t.data[:n], azimut_radial_deg)
            tr_r.data, tr_t.data = r_rot, t_rot
            comps["Radial"], comps["Tangencial"] = tr_r, tr_t

    return comps


def calcular_snr_banda(datos: np.ndarray, fs: float, fmin: float = 2.0, fmax: float = 15.0) -> float:
    """Relación señal/ruido (SNR) en `fmin–fmax` Hz."""
    n = len(datos)
    if n < int(4 * fs) or np.std(datos) == 0:
        return 0.0
    nyq = 0.5 * fs
    f2 = min(fmax, 0.95 * nyq)
    if f2 > fmin:
        sos = signal.butter(4, [fmin / nyq, f2 / nyq], btype="bandpass", output="sos")
        sig = signal.sosfiltfilt(sos, datos)
    else:
        sig = datos

    idx_pk = int(np.argmax(np.abs(sig)))
    w_sig = int(2.5 * fs)
    rms_sig = float(np.sqrt(np.mean(sig[max(0, idx_pk - w_sig):min(n, idx_pk + w_sig)] ** 2)))

    w_ruido = max(int(2.0 * fs), 16)
    paso = max(w_ruido // 2, 1)
    rms_v = [float(np.sqrt(np.mean(sig[k:k + w_ruido] ** 2))) for k in range(0, n - w_ruido + 1, paso)]
    if not rms_v:
        return 0.0
    rms_ruido = float(np.percentile(rms_v, 15))
    return rms_sig / rms_ruido if rms_ruido > 1e-18 else 0.0


def calcular_espectro_respuesta_5pct(
    acel_m_s2: np.ndarray,
    dt: float,
    periodos_s: np.ndarray,
    zeta: float = 0.05,
) -> np.ndarray:
    """Espectro de pseudo-aceleración Sa(T) [m/s²] al 5% (Nigam-Jennings)."""
    n = len(acel_m_s2)
    sa = np.zeros(len(periodos_s), dtype=np.float64)
    if n < 2:
        return sa
    pga = float(np.max(np.abs(acel_m_s2)))
    for idx_t, T in enumerate(periodos_s):
        if T <= 1e-4:
            sa[idx_t] = pga
            continue
        wn = 2.0 * math.pi / T
        wd = wn * math.sqrt(max(1.0 - zeta * zeta, 1e-12))
        e = math.exp(-zeta * wn * dt)
        s, c = math.sin(wd * dt), math.cos(wd * dt)
        z_sq = zeta / math.sqrt(max(1.0 - zeta * zeta, 1e-12))
        a11 = e * (z_sq * s + c)
        a12 = e * (s / wd)
        a21 = -wn * e * s / math.sqrt(max(1.0 - zeta * zeta, 1e-12))
        a22 = e * (c - z_sq * s)
        wn2, wn3 = wn * wn, wn * wn * wn
        b11 = e * (((2.0 * zeta * zeta - 1.0) / (wn2 * dt) + zeta / wn) * (s / wd) + (2.0 * zeta / (wn3 * dt) + 1.0 / wn2) * c) - 2.0 * zeta / (wn3 * dt)
        b12 = -e * (((2.0 * zeta * zeta - 1.0) / (wn2 * dt)) * (s / wd) + (2.0 * zeta / (wn3 * dt)) * c) - 1.0 / wn2 + 2.0 * zeta / (wn3 * dt)
        b21 = -((a11 - 1.0) / (wn2 * dt)) - a12
        b22 = ((a11 - 1.0) / (wn2 * dt))
        u = v = u_max = 0.0
        for k in range(n - 1):
            ag0, ag1 = -acel_m_s2[k], -acel_m_s2[k + 1]
            u_n = a11 * u + a12 * v + b11 * ag0 + b12 * ag1
            v_n = a21 * u + a22 * v + b21 * ag0 + b22 * ag1
            u, v = u_n, v_n
            if abs(u) > u_max:
                u_max = abs(u)
        sa[idx_t] = wn2 * u_max
    return sa


def calcular_ventana_arias(
    acel_m_s2: np.ndarray,
    fs: float,
    pct_ini: float = 0.05,
    pct_fin: float = 0.95,
    margen_antes_s: float = 5.0,
    margen_despues_s: float = 10.0,
) -> Tuple[float, float]:
    """
    Calcula la ventana útil `[t_inicio_s, t_fin_s]` (en segundos relativos) a partir
    de la Intensidad de Arias acumulada `pct_ini–pct_fin` (por defecto 5%–95%)
    más márgenes configurables (`-margen_antes_s`, `+margen_despues_s`).
    """
    n = len(acel_m_s2)
    fs_eff = max(float(fs or 200.0), 1.0)
    dur_total = n / fs_eff
    if n < int(2.0 * fs_eff):
        return 0.0, round(dur_total, 2)
    energia = np.cumsum(np.asarray(acel_m_s2, dtype=np.float64) ** 2)
    e_tot = float(energia[-1])
    if not np.isfinite(e_tot) or e_tot <= 1e-24:
        return 0.0, round(dur_total, 2)
    ia_norm = energia / e_tot
    i_ini = int(np.searchsorted(ia_norm, float(pct_ini)))
    i_fin = int(np.searchsorted(ia_norm, float(pct_fin)))
    t_ini = max(0.0, (i_ini / fs_eff) - max(float(margen_antes_s), 0.0))
    t_fin = min(dur_total, (i_fin / fs_eff) + max(float(margen_despues_s), 0.0))
    if t_fin - t_ini < 4.0:
        t_ini = max(0.0, t_ini - 2.0)
        t_fin = min(dur_total, t_fin + 2.0)
    return round(float(t_ini), 2), round(float(t_fin), 2)


def _estimar_amortiguamiento_lorentziano(
    frecuencias: np.ndarray,
    h_curva: np.ndarray,
    f_pico: float,
) -> Optional[float]:
    """
    Ajuste Lorentziano / SDOF local alrededor de `f_pico` para estimar el
    amortiguamiento modal ζ cuando el método de media potencia (-3 dB) falla
    por presencia de picos modales cercanos (ej. 6.10 y 7.10 Hz).
    Modelo: H(f) = A / sqrt((f² - f0²)² + (2·ζ·f0·f)²) + base
    """
    try:
        from scipy.optimize import curve_fit
    except Exception:
        return None
    semi_ancho = max(0.8, min(1.8, 0.22 * float(f_pico)))
    masc = (
        np.isfinite(frecuencias)
        & np.isfinite(h_curva)
        & (frecuencias >= max(0.5, f_pico - semi_ancho))
        & (frecuencias <= f_pico + semi_ancho)
    )
    if int(np.sum(masc)) < 6:
        return None
    f_loc = frecuencias[masc].astype(np.float64)
    h_loc = h_curva[masc].astype(np.float64)
    h_max = float(np.max(h_loc))
    h_min = float(np.min(h_loc))
    if h_max <= 0:
        return None

    def _sdof(f, amp, f0, zeta, base):
        denom = np.sqrt((f ** 2 - f0 ** 2) ** 2 + (2.0 * zeta * f0 * f) ** 2)
        return amp / np.maximum(denom, 1e-12) + base

    p0 = [max(h_max - h_min, 0.2) * (2.0 * 0.04 * (f_pico ** 2)), float(f_pico), 0.04, max(0.0, h_min)]
    lim_inf = [1e-4, max(0.5, f_pico - 0.5 * semi_ancho), 0.002, 0.0]
    lim_sup = [1e6, f_pico + 0.5 * semi_ancho, 0.28, h_max]
    try:
        popt, _ = curve_fit(_sdof, f_loc, h_loc, p0=p0, bounds=(lim_inf, lim_sup), maxfev=3000)
        zeta_fit = float(popt[2])
        return zeta_fit if 0.002 <= zeta_fit <= 0.28 else None
    except Exception:
        return None


def estimar_amortiguamiento_media_potencia(frecuencias: np.ndarray, h_curva: np.ndarray, f_pico: float) -> Optional[float]:
    """
    Estima el amortiguamiento modal ζ ≈ Δf / (2·f1) usando el ancho de banda a H(f1)/√2 (-3 dB).
    Si el cruce a -3 dB no está bien definido (por picos modales cercanos), aplica automáticamente
    un ajuste Lorentziano / SDOF local alrededor del pico dominante.
    """
    if len(frecuencias) < 5 or not np.isfinite(f_pico) or f_pico <= 0:
        return None
    idx_pk = int(np.argmin(np.abs(frecuencias - f_pico)))
    h_pk = float(h_curva[idx_pk])
    if not np.isfinite(h_pk) or h_pk <= 0:
        return None
    umbral = h_pk / math.sqrt(2.0)
    f_izq = f_der = None
    for i in range(idx_pk, 0, -1):
        if np.isfinite(h_curva[i - 1]) and h_curva[i - 1] <= umbral <= h_curva[i]:
            frac = (umbral - h_curva[i - 1]) / max(h_curva[i] - h_curva[i - 1], 1e-12)
            f_izq = float(frecuencias[i - 1] + frac * (frecuencias[i] - frecuencias[i - 1]))
            break
    for i in range(idx_pk, len(frecuencias) - 1):
        if np.isfinite(h_curva[i + 1]) and h_curva[i + 1] <= umbral <= h_curva[i]:
            frac = (h_curva[i] - umbral) / max(h_curva[i] - h_curva[i + 1], 1e-12)
            f_der = float(frecuencias[i] + frac * (frecuencias[i + 1] - frecuencias[i]))
            break
    if f_izq is not None and f_der is not None and f_der > f_izq:
        zeta = (f_der - f_izq) / (2.0 * f_pico)
        if 0.001 <= zeta <= 0.35:
            return float(zeta)
    # Respaldo robusto por ajuste Lorentziano local (picos cercanos)
    return _estimar_amortiguamiento_lorentziano(frecuencias, h_curva, f_pico)


def _distancia_haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcula la distancia epicentral aproximada en km entre dos coordenadas WGS84."""
    r_tierra = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r_tierra * math.asin(min(1.0, math.sqrt(max(0.0, a))))


def _calcular_geometria_sismo_estructura(
    lat_est: float,
    lon_est: float,
    lat_ev: float,
    lon_ev: float,
    prof_km: float = np.nan,
    azimut_radial_estructura_deg: float = 0.0,
) -> Tuple[float, float, float, float]:
    """
    Calcula la relación geométrica directa entre la estación/estructura y el epicentro:
      - `distancia_epicentral_km`
      - `distancia_hipocentral_km` = sqrt(d_epi² + Z²)
      - `back_azimuth_deg`: rumbo geodésico (0°–360° desde Norte) de la estructura hacia el epicentro
      - `angulo_incidencia_radial_deg`: diferencia angular mínima [-180°, +180°] respecto al eje radial
    """
    d_epi = _distancia_haversine_km(lat_est, lon_est, lat_ev, lon_ev)
    d_hip = math.sqrt(d_epi ** 2 + float(prof_km) ** 2) if pd.notna(prof_km) and np.isfinite(prof_km) else d_epi
    p1, p2 = math.radians(lat_est), math.radians(lat_ev)
    dl = math.radians(lon_ev - lon_est)
    y_b = math.sin(dl) * math.cos(p2)
    x_b = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    baz = (math.degrees(math.atan2(y_b, x_b)) + 360.0) % 360.0
    diff = ((baz - float(azimut_radial_estructura_deg or 0.0) + 180.0) % 360.0) - 180.0
    return round(d_epi, 1), round(d_hip, 1), round(baz, 1), round(diff, 1)


def _cargar_localizaciones_eventos_bd(directorio_bd: str, eventos_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """
    Cruza los `evento_id` (`YYYYMMDD_HHMMSS`) con los catálogos diarios oficiales
    `AAAAMMDD000000_cat.csv` (o `AAMMDD000000_cat.csv`) resueltos por `obtener_directorios`.
    Prioriza fuente `RSA` primero, luego `IGEPN`, `USGS` y otras redes.
    """
    fechas_unicas = sorted({ev[:8] for ev in eventos_ids if len(ev) >= 8 and ev[:8].isdigit()})
    locs: Dict[str, Dict[str, Any]] = {}
    prioridad_fuente = {"RSA": 0, "IGEPN": 1, "USGS": 2}

    for f8 in fechas_unicas:
        ruta_ref = os.path.join(directorio_bd, f"{f8}000000")
        try:
            dirs = obtener_directorios(ruta_ref)
        except Exception:
            continue
        ruta_cat = dirs.get("archivo_catalogo", "")
        if not ruta_cat or not os.path.isfile(ruta_cat):
            continue
        filas = lectura_archivo(ruta_cat) or []
        for fila in filas:
            if not fila or len(fila) <= 18:
                continue
            ev_raw = str(fila[18]).strip()
            if not ev_raw or ev_raw.lower() in ("ruta", "-", "evento"):
                continue
            fuente = str(fila[17]).strip().upper() if len(fila) > 17 else ""
            if fuente in ("RUIDO", "CONTROL"):
                continue
            ev_id, _ = _extraer_evento_y_fecha_desde_nombre(ev_raw)
            try:
                lat = float(str(fila[7]).replace(",", "."))
                lon = float(str(fila[8]).replace(",", "."))
            except Exception:
                continue
            if lat == 0.0 and lon == 0.0:
                continue
            try:
                prof = float(str(fila[9]).replace(",", "."))
            except Exception:
                prof = np.nan
            try:
                rms = float(str(fila[10]).replace(",", "."))
            except Exception:
                rms = np.nan
            try:
                mag = float(str(fila[15]).replace(",", "."))
            except Exception:
                mag = np.nan
            unidad_mag = str(fila[16]).strip() if len(fila) > 16 else ""
            lugar = str(fila[19]).strip() if len(fila) > 19 else ""

            prio_nueva = prioridad_fuente.get(fuente, 3)
            if ev_id in locs and locs[ev_id].get("_prio", 9) <= prio_nueva:
                continue
            locs[ev_id] = {
                "latitud": lat,
                "longitud": lon,
                "profundidad_km": prof,
                "rms": rms,
                "magnitud": mag,
                "unidad_mag": unidad_mag,
                "fuente": fuente or "RSA",
                "lugar": lugar,
                "_prio": prio_nueva,
            }
    return locs


def _generar_mapa_eventos_considerados(
    ruta_png: str,
    eventos_lista: List[Dict[str, Any]],
    estaciones_estructura: List[Dict[str, Any]],
    nombre_estructura: str = "",
) -> str:
    """
    Genera el mapa cartográfico de eventos considerados al estilo convencional RSA:
    shapefile base de Ecuador/provincias, epicentros coloreados por profundidad
    (<40 km rojo, 40–70 km naranja, >70 km azul) y triángulos de las estaciones
    de la estructura analizada.
    """
    ev_unicos = {}
    for ev in eventos_lista:
        lat = ev.get("latitud", np.nan)
        lon = ev.get("longitud", np.nan)
        if pd.notna(lat) and pd.notna(lon) and not (float(lat) == 0.0 and float(lon) == 0.0):
            ev_id = ev.get("evento_id", "")
            if ev_id not in ev_unicos or ev.get("aprobado", False):
                ev_unicos[ev_id] = ev

    fig, ax = plt.subplots(figsize=(8.4, 7.2), dpi=160)
    try:
        from metodos_gis_rsa import _obtener_capas_base_gis
        mapa_ec, mapa_prov = _obtener_capas_base_gis()
        if mapa_ec is not None:
            mapa_ec.plot(ax=ax, color="#f8fafc", edgecolor="#334155", linewidth=0.7, zorder=1)
        if mapa_prov is not None:
            mapa_prov.boundary.plot(ax=ax, color="#94a3b8", linewidth=0.35, zorder=2)
    except Exception:
        pass

    # Epicentros coloreados por estrato de profundidad (estándar RSA)
    estratos = [
        ("Superficial (<40 km)", lambda z: np.isnan(z) or z < 40.0, "#dc2626"),
        ("Intermedio (40–70 km)", lambda z: not np.isnan(z) and 40.0 <= z <= 70.0, "#f97316"),
        ("Profundo (>70 km)", lambda z: not np.isnan(z) and z > 70.0, "#2563eb"),
    ]
    lons_all, lats_all = [], []
    for etq, cond, col in estratos:
        xs, ys, szs = [], [], []
        for ev in ev_unicos.values():
            z = float(ev["profundidad_km"]) if pd.notna(ev.get("profundidad_km")) else np.nan
            if not cond(z):
                continue
            lon_v, lat_v = float(ev["longitud"]), float(ev["latitud"])
            mag_v = float(ev["magnitud"]) if pd.notna(ev.get("magnitud")) else 2.5
            xs.append(lon_v)
            ys.append(lat_v)
            szs.append(max(22.0, min(190.0, (2.2 ** max(mag_v - 1.5, 0.5)) * 12.0)))
            lons_all.append(lon_v)
            lats_all.append(lat_v)
        if xs:
            ax.scatter(xs, ys, s=szs, c=col, edgecolor="#0f172a", linewidths=0.5, alpha=0.82, label=f"{etq} ({len(xs)})", zorder=5)

    # Estaciones de la estructura
    est_dib = set()
    for e in estaciones_estructura:
        cod = e.get("codigo", "")
        lat_e = float(e.get("latitud", 0.0) or 0.0)
        lon_e = float(e.get("longitud", 0.0) or 0.0)
        if cod in est_dib or (lat_e == 0.0 and lon_e == 0.0):
            continue
        est_dib.add(cod)
        lons_all.append(lon_e)
        lats_all.append(lat_e)
        es_base = str(e.get("rol", "")).upper() == "BASE"
        ax.scatter(
            lon_e, lat_e,
            marker="^",
            s=75 if es_base else 58,
            c="#0f766e" if es_base else "#16a34a",
            edgecolor="black",
            linewidths=0.7,
            zorder=7,
            label="Estación estructura" if len(est_dib) == 1 else None,
        )
        ax.annotate(cod, (lon_e, lat_e), textcoords="offset points", xytext=(4, 4), fontsize=7.5, fontweight="bold", color="#0f172a", zorder=8)

    # Encuadre geográfico seguro (Ecuador o envolvente con margen)
    if lons_all and lats_all:
        lon_min = min(min(lons_all) - 0.45, -81.2) if len(ev_unicos) > 0 else -81.5
        lon_max = max(max(lons_all) + 0.45, -75.2) if len(ev_unicos) > 0 else -75.0
        lat_min = min(min(lats_all) - 0.45, -4.8) if len(ev_unicos) > 0 else -5.0
        lat_max = max(max(lats_all) + 0.45, 1.3) if len(ev_unicos) > 0 else 1.5
        ax.set_xlim(max(lon_min, -82.5), min(lon_max, -74.0))
        ax.set_ylim(max(lat_min, -6.0), min(lat_max, 2.5))
    else:
        ax.set_xlim(-81.5, -75.0)
        ax.set_ylim(-5.0, 1.5)

    tit = f"Mapa de Eventos Considerados — {nombre_estructura}" if nombre_estructura else "Mapa de Eventos Considerados (Análisis Estructural)"
    ax.set_title(f"{tit}\nTotal eventos localizados: {len(ev_unicos)}", fontsize=10.5, fontweight="bold", color="#1e3a8a")
    ax.set_xlabel("Longitud (°)")
    ax.set_ylabel("Latitud (°)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=160)
    plt.close(fig)
    return ruta_png


def _generar_mapa_evento_individual(
    ruta_png: str,
    ev: Dict[str, Any],
    estaciones_estructura: List[Dict[str, Any]],
    nombre_estructura: str = "",
) -> bool:
    """
    Genera el mapa de ubicación de un evento individual al estilo convencional RSA:
    shapefile base de Ecuador y provincias, epicentro con círculos concéntricos,
    triángulo de la estructura y línea geodésica epicentro–estructura con distancia.
    """
    lat_ev = ev.get("latitud", np.nan)
    lon_ev = ev.get("longitud", np.nan)
    tiene_ep = pd.notna(lat_ev) and pd.notna(lon_ev) and not (float(lat_ev) == 0.0 and float(lon_ev) == 0.0)

    fig, ax = plt.subplots(figsize=(6.8, 5.2), dpi=150)
    try:
        from metodos_gis_rsa import _obtener_capas_base_gis
        mapa_ec, mapa_prov = _obtener_capas_base_gis()
        if mapa_ec is not None:
            mapa_ec.plot(ax=ax, color="#f8fafc", edgecolor="#334155", linewidth=0.75, zorder=1)
        if mapa_prov is not None:
            mapa_prov.boundary.plot(ax=ax, color="#94a3b8", linewidth=0.35, zorder=2)
    except Exception:
        pass

    # Estación de referencia / estructura
    lat_est, lon_est = np.nan, np.nan
    for e in estaciones_estructura:
        la = float(e.get("latitud", 0.0) or 0.0)
        lo = float(e.get("longitud", 0.0) or 0.0)
        if la != 0.0 or lo != 0.0:
            lat_est, lon_est = la, lo
            cod = e.get("codigo", "")
            ax.scatter(lo, la, marker="^", s=78, c="#0f766e", edgecolor="black", linewidths=0.7, zorder=7, label=f"Estructura ({cod})")
            ax.annotate(cod, (lo, la), textcoords="offset points", xytext=(5, 4), fontsize=7.5, fontweight="bold", color="#0f172a", zorder=8)
            break

    # Epicentro estilo reporte convencional RSA (círculos concéntricos)
    if tiene_ep:
        la_e, lo_e = float(lat_ev), float(lon_ev)
        z_v = float(ev["profundidad_km"]) if pd.notna(ev.get("profundidad_km")) else np.nan
        col_ep = "#dc2626" if (np.isnan(z_v) or z_v < 40.0) else ("#f97316" if z_v <= 70.0 else "#2563eb")
        ax.scatter(lo_e, la_e, s=260, facecolors="none", edgecolors=col_ep, linewidths=1.1, alpha=0.55, zorder=5)
        ax.scatter(lo_e, la_e, s=110, facecolors="none", edgecolors=col_ep, linewidths=1.2, alpha=0.80, zorder=6)
        ax.scatter(lo_e, la_e, s=48, c="yellow", edgecolor=col_ep, linewidths=1.4, zorder=8, label="Epicentro")

        if np.isfinite(lat_est) and np.isfinite(lon_est):
            ax.plot([lon_est, lo_e], [lat_est, la_e], linestyle="--", color="#475569", linewidth=0.9, alpha=0.8, zorder=4)
            dist_s = f"{float(ev['distancia_km']):.1f} km" if pd.notna(ev.get("distancia_km")) else ""
            if dist_s:
                ax.annotate(
                    dist_s,
                    ((lon_est + lo_e) / 2.0, (lat_est + la_e) / 2.0),
                    fontsize=7.2,
                    fontweight="bold",
                    color="#1e293b",
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="white", alpha=0.82, edgecolor="#cbd5e1"),
                    zorder=9,
                )

        # Encuadre dinámico centrado entre epicentro y estructura (mínimo 2.2° x 2.2° para contexto geográfico)
        lons_ref = [lo_e] + ([lon_est] if np.isfinite(lon_est) else [])
        lats_ref = [la_e] + ([lat_est] if np.isfinite(lat_est) else [])
        cx = 0.5 * (min(lons_ref) + max(lons_ref))
        cy = 0.5 * (min(lats_ref) + max(lats_ref))
        span = max(max(lons_ref) - min(lons_ref), max(lats_ref) - min(lats_ref), 1.6) * 0.85 + 0.6
        span = min(max(span, 1.3), 3.6)
        ax.set_xlim(max(cx - span, -82.0), min(cx + span, -74.5))
        ax.set_ylim(max(cy - span, -5.5), min(cy + span, 2.0))
    else:
        ax.set_xlim(-81.5, -75.0)
        ax.set_ylim(-5.0, 1.5)
        ax.text(0.5, 0.5, "Evento sin localización hipocentral en catálogo", transform=ax.transAxes,
                ha="center", va="center", fontsize=9, color="#b91c1c",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="#fca5a5"))

    ax.set_title(
        f"Ubicación del Evento {ev.get('evento_id', '')} — {nombre_estructura or ev.get('grupo', '')}",
        fontsize=9.5, fontweight="bold", color="#1e3a8a",
    )
    ax.set_xlabel("Longitud (°)", fontsize=8)
    ax.set_ylabel("Latitud (°)", fontsize=8)
    ax.tick_params(labelsize=7.5)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower left", fontsize=7.5, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)
    return True


def _cargar_trazas_par_evento(
    ev: Dict[str, Any],
    freqmin: float,
    freqmax: float,
    azimut_radial_deg: float = 0.0,
    ang_base_deg: Optional[float] = None,
    ang_resp_deg: Optional[float] = None,
) -> Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    """
    Carga `(t_base, x_base, t_resp, x_resp)` por componente (`Radial`, `Tangencial`, `Vertical`)
    para un evento/par, priorizando `sap2000_insumos`, luego `mseed_combinado` y finalmente
    lectura directa (solo lectura) de los `.mseed` originales de la BD activa con el filtro exacto.
    """
    ev_id = ev.get("evento_id", "")
    g_nom = ev.get("grupo", "")
    cod_b = ev.get("est_base", "")
    cod_r = ev.get("est_respuesta", "")
    carpeta_g = ev.get("carpeta_grupo", "")
    comps_plot: Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}

    dir_sap_ev = os.path.join(carpeta_g, "sap2000_insumos", ev_id)
    for comp in COMPONENTES_ESTRUCTURALES:
        p_b = os.path.join(dir_sap_ev, f"BASE_{cod_b}_{comp}.txt")
        p_r = os.path.join(dir_sap_ev, f"RESP_{cod_r}_{comp}.txt")
        if os.path.isfile(p_b) and os.path.isfile(p_r):
            try:
                db = np.loadtxt(p_b)
                dr = np.loadtxt(p_r)
                comps_plot[comp] = (db[:, 0], db[:, 1], dr[:, 0], dr[:, 1])
            except Exception:
                pass
    if comps_plot:
        return comps_plot

    rb = str(ev.get("ruta_mseed_base", "") or "")
    rr = str(ev.get("ruta_mseed_resp", "") or "")
    if rb and rr and os.path.isfile(rb) and os.path.isfile(rr):
        try:
            cat_e = cargar_catalogo_estaciones()
            inf_b = dict(cat_e.get(cod_b, {"codigo": cod_b, "factor_a_m_s2": 1.0, "muestreo_hz": 200.0}))
            inf_r = dict(cat_e.get(cod_r, {"codigo": cod_r, "factor_a_m_s2": 1.0, "muestreo_hz": 200.0}))
            fs_o = float(inf_b.get("muestreo_hz", 200.0) or 200.0)
            a_b = float(azimut_radial_deg if ang_base_deg is None else ang_base_deg)
            a_r = float(azimut_radial_deg if ang_resp_deg is None else ang_resp_deg)
            cb = _extraer_componentes_estacion(obspy.read(rb), inf_b, freqmin=freqmin, freqmax=freqmax, fs_objetivo=fs_o, azimut_radial_deg=a_b)
            cr = _extraer_componentes_estacion(obspy.read(rr), inf_r, freqmin=freqmin, freqmax=freqmax, fs_objetivo=fs_o, azimut_radial_deg=a_r)
            for comp in COMPONENTES_ESTRUCTURALES:
                if comp in cb and comp in cr:
                    tb = np.arange(cb[comp].stats.npts) / max(float(cb[comp].stats.sampling_rate), 1.0)
                    tr_t = np.arange(cr[comp].stats.npts) / max(float(cr[comp].stats.sampling_rate), 1.0)
                    comps_plot[comp] = (tb, cb[comp].data, tr_t, cr[comp].data)
        except Exception:
            pass
    if comps_plot:
        return comps_plot

    ruta_ms = os.path.join(carpeta_g, "mseed_combinado", f"{ev_id}_{g_nom}.mseed")
    if os.path.isfile(ruta_ms):
        try:
            st = obspy.read(ruta_ms)
            for comp, ch in (("Radial", "HNR"), ("Tangencial", "HNT"), ("Vertical", "HNZ")):
                trazas = [t for t in st if str(t.stats.channel).upper() == ch]
                tr_b = next((t for t in trazas if str(t.stats.location) == "00"), trazas[0] if trazas else None)
                tr_r = next((t for t in trazas if t is not tr_b), None)
                if tr_b is not None and tr_r is not None:
                    tb = np.arange(tr_b.stats.npts) / max(float(tr_b.stats.sampling_rate), 1.0)
                    tr_t = np.arange(tr_r.stats.npts) / max(float(tr_r.stats.sampling_rate), 1.0)
                    comps_plot[comp] = (tb, tr_b.data, tr_t, tr_r.data)
        except Exception:
            pass
    return comps_plot


def _generar_hojas_senales_evento_multi(
    dir_tmp: str,
    prefijo: str,
    evs_del_evento: List[Dict[str, Any]],
    freqmin: float,
    freqmax: float,
    azimut_radial_deg: float = 0.0,
    max_resp_por_hoja: int = 3,
    modo_ejes: str = "locales",
    angulos_por_estacion_deg: Optional[Dict[str, float]] = None,
) -> List[Tuple[str, str]]:
    """
    Genera una o más láminas de página completa (3 componentes: Radial, Tangencial,
    Vertical en m/s²) comparando las estaciones de RESPUESTA contra la BASE.
    Escala automáticamente para grupos de 2 a 15+ estaciones dividiendo en bloques
    de hasta `max_resp_por_hoja` estaciones de respuesta por hoja.
    Siempre dibuja las estaciones de RESPUESTA debajo (`zorder=2..4`, `alpha=0.72`)
    y la estación BASE **por encima** (`zorder=10`, color `#0f172a`, `lw=1.15`)
    para que se distinga con claridad sin quedar tapada.
    """
    if not evs_del_evento:
        return []
    ev0 = evs_del_evento[0]
    ev_id = ev0.get("evento_id", "")
    g_nom = ev0.get("grupo", "")
    cod_b = ev0.get("est_base", "")

    # Cargar trazas de cada estación de respuesta aprobada en este evento
    ang_map = angulos_por_estacion_deg or {}
    trazas_por_resp: List[Tuple[Dict[str, Any], Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]]] = []
    for ev_r in evs_del_evento:
        if modo_ejes == "globales":
            ab = float(ang_map.get(cod_b, 0.0) or 0.0)
            ar = float(ang_map.get(ev_r.get("est_respuesta", ""), 0.0) or 0.0)
        else:
            ab = float(azimut_radial_deg or 0.0)
            ar = float(azimut_radial_deg or 0.0)
        tr_dict = _cargar_trazas_par_evento(ev_r, freqmin, freqmax, azimut_radial_deg, ang_base_deg=ab, ang_resp_deg=ar)
        if tr_dict:
            trazas_por_resp.append((ev_r, tr_dict))
    if not trazas_por_resp:
        return []

    paleta_resp = ["#dc2626", "#ea580c", "#16a34a", "#7c3aed", "#0284c7", "#db2777"]
    hojas: List[Tuple[str, str]] = []
    n_bloques = math.ceil(len(trazas_por_resp) / max(max_resp_por_hoja, 1))

    for b_idx in range(n_bloques):
        sub_blq = trazas_por_resp[b_idx * max_resp_por_hoja : (b_idx + 1) * max_resp_por_hoja]
        cods_blq = [x[0].get("est_respuesta", "") for x in sub_blq]
        ruta_png = os.path.join(dir_tmp, f"{prefijo}_comp_b{b_idx + 1}.png")

        fig, axes = plt.subplots(3, 1, figsize=(7.6, 8.6), sharex=True, dpi=150)
        suf_hoja = f" — Hoja {b_idx + 1}/{n_bloques} ({', '.join(cods_blq)} vs {cod_b})" if n_bloques > 1 else f" ({', '.join(cods_blq)} vs BASE {cod_b})"
        fig.suptitle(
            f"Señales Filtradas {ev_id} ({ev0.get('fecha_utc', '')} UTC){suf_hoja}\n"
            f"Sistema: {g_nom} | Filtro pasa-banda: {freqmin:.2f}–{freqmax:.1f} Hz (BW4 sin desfase) | BASE trazada por encima",
            fontsize=8.5, fontweight="bold", color="#1e3a8a",
        )

        for ax, comp in zip(axes, COMPONENTES_ESTRUCTURALES):
            base_dibujada = False
            tb_ref, xb_ref = None, None
            # 1) Dibujar primero todas las estaciones de RESPUESTA (debajo, zorder=2..4)
            for idx_r, (ev_r, tr_d) in enumerate(sub_blq):
                if comp not in tr_d:
                    continue
                tb, xb, tr_t, xr = tr_d[comp]
                if tb_ref is None:
                    tb_ref, xb_ref = tb, xb
                cod_r = ev_r.get("est_respuesta", "")
                pga_r = float(np.max(np.abs(xr))) if len(xr) else 0.0
                col_r = paleta_resp[idx_r % len(paleta_resp)]
                ax.plot(
                    tr_t, xr,
                    lw=0.85,
                    color=col_r,
                    alpha=0.72,
                    zorder=2 + idx_r,
                    label=f"RESP {cod_r} (PGA={pga_r:.4g} m/s²)",
                )
            # 2) Dibujar la estación BASE SIEMPRE POR ENCIMA (zorder=10) para máxima claridad
            if tb_ref is not None and xb_ref is not None:
                pga_b = float(np.max(np.abs(xb_ref))) if len(xb_ref) else 0.0
                ax.plot(
                    tb_ref, xb_ref,
                    lw=1.15,
                    color="#0f172a",
                    alpha=0.98,
                    zorder=10,
                    label=f"BASE {cod_b} [ENCIMA] (PGA={pga_b:.4g} m/s²)",
                )
                base_dibujada = True

            if base_dibujada or len(sub_blq) > 0:
                ax.legend(loc="upper right", fontsize=7.0, framealpha=0.88)
            ax.set_title(f"Componente {comp}", fontsize=8.5, fontweight="bold", loc="left", color="#0f172a", pad=3)
            ax.set_ylabel("Aceleración (m/s²)", fontsize=7.8)
            ax.tick_params(labelsize=7.2)
            ax.grid(True, linestyle=":", alpha=0.35)

        axes[-1].set_xlabel("Tiempo relativo (s)", fontsize=8.0)
        fig.tight_layout(rect=[0, 0, 1, 0.94])
        fig.savefig(ruta_png, dpi=150)
        plt.close(fig)
        hojas.append((f"Señales Filtradas {ev_id}{suf_hoja}", ruta_png))
    return hojas


def _leer_serie_niveles_embalse(ruta_niveles_embalse: str) -> pd.DataFrame:
    """
    Lee archivos de niveles de embalse en formato:
      1) Oficial `ProcesadorNiveles - RSA`: comentarios `#`, sin cabecera,
         `identificador;dd/mm/AAAA HH:MM:SS;valor_nivel` (separado por `;` o `,`).
      2) Tabular estándar (CSV o Excel `.xlsx/.xls`) con cabecera (`Fecha`,
         opcional `Hora`, y `Cota`/`Nivel`).
    Retorna un DataFrame con columnas `_ts_emb` (datetime) y `_cota_num` (float).
    """
    if not ruta_niveles_embalse or not os.path.isfile(ruta_niveles_embalse):
        return pd.DataFrame(columns=["_ts_emb", "_cota_num"])

    def _parsear_fecha(serie: pd.Series) -> pd.Series:
        s_txt = serie.astype(str).str.strip()
        muestra = s_txt.dropna().head(20)
        es_iso = bool(muestra.str.match(r"^\d{4}[-/]\d{2}[-/]\d{2}").any())
        return pd.to_datetime(s_txt, dayfirst=not es_iso, errors="coerce")

    def _parsear_num(serie: pd.Series) -> pd.Series:
        return pd.to_numeric(serie.astype(str).str.strip().str.replace(",", ".", regex=False), errors="coerce")

    if ruta_niveles_embalse.lower().endswith((".xlsx", ".xls")):
        df_emb = pd.read_excel(ruta_niveles_embalse)
    else:
        primera_linea = ""
        for enc in ("utf-8-sig", "latin-1", "cp1252"):
            try:
                with open(ruta_niveles_embalse, "r", encoding=enc) as fh:
                    for ln in fh:
                        ls = ln.strip()
                        if ls and not ls.startswith("#"):
                            primera_linea = ls
                            break
                break
            except Exception:
                continue
        sep_det = ";" if primera_linea.count(";") >= primera_linea.count(",") else ","
        tokens_p = [t.strip().lower() for t in primera_linea.split(sep_det)]
        tiene_cabecera = any(
            any(pal in tok for pal in ("fecha", "date", "cota", "nivel", "embalse", "hora", "time"))
            for tok in tokens_p
        )
        hdr_arg = 0 if tiene_cabecera else None
        df_emb = None
        for enc in ("utf-8-sig", "latin-1", "cp1252"):
            try:
                df_emb = pd.read_csv(
                    ruta_niveles_embalse,
                    sep=sep_det,
                    comment="#",
                    header=hdr_arg,
                    encoding=enc,
                    on_bad_lines="skip",
                )
                break
            except TypeError:
                try:
                    df_emb = pd.read_csv(
                        ruta_niveles_embalse,
                        sep=sep_det,
                        comment="#",
                        header=hdr_arg,
                        encoding=enc,
                        error_bad_lines=False,
                    )
                    break
                except Exception:
                    continue
            except Exception:
                continue
        if df_emb is None or df_emb.empty:
            return pd.DataFrame(columns=["_ts_emb", "_cota_num"])

    cols = list(df_emb.columns)
    col_f = next((c for c in cols if "fecha" in str(c).lower() or "date" in str(c).lower()), None)
    col_h = next((c for c in cols if "hora" in str(c).lower() or "time" in str(c).lower()), None)
    col_c = next((c for c in cols if any(k in str(c).lower() for k in ("cota", "nivel", "embalse", "valor"))), None)

    if col_f is None:
        mejor_col, mejor_ok = None, 0
        for c in cols:
            ok = int(_parsear_fecha(df_emb[c].head(50)).notna().sum())
            if ok > mejor_ok:
                mejor_ok, mejor_col = ok, c
        col_f = mejor_col

    if col_f is None:
        return pd.DataFrame(columns=["_ts_emb", "_cota_num"])

    if col_c is None:
        mejor_c, mejor_ok = None, 0
        for c in cols:
            if c == col_f or c == col_h:
                continue
            ok = int(_parsear_num(df_emb[c].head(50)).notna().sum())
            if ok > mejor_ok:
                mejor_ok, mejor_c = ok, c
        col_c = mejor_c

    if col_c is None:
        return pd.DataFrame(columns=["_ts_emb", "_cota_num"])

    if col_h is not None and col_h != col_f:
        ts_emb = _parsear_fecha(df_emb[col_f].astype(str).str.strip() + " " + df_emb[col_h].astype(str).str.strip())
    else:
        ts_emb = _parsear_fecha(df_emb[col_f])
    cota_num = _parsear_num(df_emb[col_c])

    return pd.DataFrame({"_ts_emb": ts_emb, "_cota_num": cota_num}).dropna(subset=["_ts_emb", "_cota_num"])


def _cruzar_con_niveles_embalse(
    df_f1: pd.DataFrame,
    ruta_niveles_embalse: Optional[str],
    offset_embalse_utc_horas: float,
) -> Tuple[pd.DataFrame, bool]:
    """Cruza `fecha_utc` con cotas/niveles diarios u horarios del embalse ajustando la zona horaria."""
    df = df_f1.copy()
    df["fecha_dt"] = pd.to_datetime(df["fecha_utc"], errors="coerce")
    ref_str = "UTC" if abs(float(offset_embalse_utc_horas)) < 1e-6 else f"UTC{float(offset_embalse_utc_horas):+g}h"
    df["fecha_ref_embalse"] = df["fecha_dt"] + pd.to_timedelta(float(offset_embalse_utc_horas), unit="h")
    df["ref_horaria_embalse"] = ref_str
    df["cota_embalse_msnm"] = np.nan
    df["estado_cota"] = "sin_cota"
    tiene_cota = False

    if ruta_niveles_embalse and os.path.exists(ruta_niveles_embalse):
        try:
            df_emb_val = _leer_serie_niveles_embalse(ruta_niveles_embalse)
            if not df_emb_val.empty:
                tiene_horas = bool((df_emb_val["_ts_emb"].dt.hour != 0).any() or (df_emb_val["_ts_emb"].dt.minute != 0).any())
                if tiene_horas:
                    df_emb_val["_ts_utc"] = df_emb_val["_ts_emb"] - pd.to_timedelta(float(offset_embalse_utc_horas), unit="h")
                    df_emb_ord = df_emb_val.sort_values("_ts_utc")[["_ts_utc", "_cota_num"]]
                    df_ev_ord = df.dropna(subset=["fecha_dt"]).sort_values("fecha_dt")
                    cruzado = pd.merge_asof(
                        df_ev_ord[["fecha_dt"]], df_emb_ord,
                        left_on="fecha_dt", right_on="_ts_utc",
                        direction="nearest", tolerance=pd.Timedelta(hours=12),
                    )
                    cruzado.index = df_ev_ord.index
                    df.loc[cruzado.index, "cota_embalse_msnm"] = cruzado["_cota_num"]
                else:
                    df_emb_val["_fecha_dia"] = df_emb_val["_ts_emb"].dt.date
                    mapa_cota = df_emb_val.groupby("_fecha_dia")["_cota_num"].mean().to_dict()
                    df["cota_embalse_msnm"] = df["fecha_ref_embalse"].dt.date.map(mapa_cota)
                df["estado_cota"] = np.where(df["cota_embalse_msnm"].notna(), "con_cota", "sin_cota")
                tiene_cota = bool(df["cota_embalse_msnm"].notna().any())
        except Exception as exc_emb:
            print(f"Aviso leyendo niveles de embalse ({ruta_niveles_embalse}): {exc_emb}")
    return df, tiene_cota


def ejecutar_analisis_estructural(
    directorio_bd: str,
    fecha_inicio: date,
    fecha_fin: date,
    dir_salida: str,
    config_estaciones: List[Dict[str, Any]],
    ruta_estaciones_csv: Optional[str] = None,
    azimut_radial_deg: float = 0.0,
    freqmin: float = 0.5,
    freqmax: float = 25.0,
    snr_min: float = 5.0,
    coherencia_min: float = 0.70,
    ruta_niveles_embalse: Optional[str] = None,
    offset_embalse_utc_horas: float = -5.0,
    top_n_sap2000: int = 10,
    callback_progreso: Optional[Callable[[int, str], None]] = None,
    nombre_estructura: str = "",
    solo_aportantes: bool = True,
    incluir_frec_monoestacion: bool = False,
    exportar_mseed: bool = False,
    dir_paquete_externo: Optional[str] = None,
    modo_ejes: str = "locales",
    df_arch_preescaneado: Optional[pd.DataFrame] = None,
    ventanas_eventos: Optional[Dict[Any, Tuple[Optional[float], Optional[float]]]] = None,
) -> Dict[str, Any]:
    """
    Ejecuta el análisis dinámico estructural completo para uno o varios grupos
    independientes de 2 a N (15+) acelerómetros leyendo directamente desde la BD
    activa de la RSA en `[fecha_inicio, fecha_fin]`.
    """
    os.makedirs(dir_salida, exist_ok=True)
    if callback_progreso:
        callback_progreso(1, "Cargando catálogo de estaciones y configuración de grupos...")

    catalogo_est = cargar_catalogo_estaciones(ruta_estaciones_csv)
    activas = [e for e in config_estaciones if e.get("activa", True)]
    if not activas:
        raise ValueError("No hay estaciones activas seleccionadas para analizar.")

    # Organizar por grupos independientes
    grupos: Dict[str, Dict[str, Any]] = {}
    for item in activas:
        g_nom = str(item.get("grupo", "ESTRUCTURA")).strip() or "ESTRUCTURA"
        est_cod = str(item.get("estacion", "")).strip().upper()
        rol = str(item.get("rol", "RESPUESTA")).strip().upper()
        if not est_cod:
            continue
        info_cat = dict(catalogo_est.get(est_cod, {}))
        info_cat.setdefault("codigo", est_cod)
        info_cat.setdefault("factor_a_m_s2", 1.0)
        info_cat.setdefault("muestreo_hz", 200.0)
        info_cat["cota_m"] = float(item.get("cota_m", info_cat.get("altitud_m", 0.0)) or 0.0)
        info_cat["angulo_a_global_deg"] = float(item.get("angulo_a_global_deg", 0.0) or 0.0)
        info_cat["nivel_nombre"] = str(item.get("nivel_nombre", est_cod)).strip() or est_cod
        info_cat["rol"] = rol

        g = grupos.setdefault(g_nom, {"base": None, "respuestas": [], "todas": []})
        g["todas"].append(info_cat)
        if rol == "BASE" and g["base"] is None:
            g["base"] = info_cat
        else:
            g["respuestas"].append(info_cat)

    grupos_validos = {k: v for k, v in grupos.items() if v["base"] is not None and len(v["respuestas"]) >= 1}
    if not grupos_validos:
        raise ValueError("Cada grupo activo necesita al menos 1 estación con rol BASE y 1 o más estaciones con rol RESPUESTA.")

    modo_ejes_norm = str(modo_ejes or "locales").strip().lower()
    if modo_ejes_norm not in ("locales", "globales"):
        modo_ejes_norm = "locales"
    angulos_por_estacion_deg = {
        e["codigo"]: float(e.get("angulo_a_global_deg", 0.0) or 0.0)
        for g in grupos_validos.values()
        for e in g["todas"]
    }
    convencion_ejes_txt = (
        "Ejes globales (X, Y, Z) para SAP2000 y amplificación colineal — rotación individual por estación (angulo_a_global_deg)"
        if modo_ejes_norm == "globales"
        else "Ejes locales Radial / Tangencial / Vertical (0° por estación en su punto del arco)"
    )

    # Guardar snapshot de configuración en dir_salida
    nombre_est_limpio = str(nombre_estructura or "").strip()
    with open(os.path.join(dir_salida, "configuracion_analisis_estructural.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "nombre_estructura": nombre_est_limpio,
            "directorio_bd": directorio_bd,
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
            "modo_ejes": modo_ejes_norm,
            "convencion_ejes": convencion_ejes_txt,
            "angulos_por_estacion_deg": angulos_por_estacion_deg,
            "azimut_radial_deg": azimut_radial_deg,
            "freqmin_hz": freqmin,
            "freqmax_hz": freqmax,
            "snr_min": snr_min,
            "coherencia_min": coherencia_min,
            "offset_embalse_utc_horas": offset_embalse_utc_horas,
            "solo_aportantes": bool(solo_aportantes),
            "incluir_frec_monoestacion": bool(incluir_frec_monoestacion),
            "estaciones": activas,
        }, fh, indent=2, ensure_ascii=False)

    # 1) Escaneo directo desde BD activa RSA (o reutilización directa en refinamiento post-reporte sin re-escanear DIA/)
    codigos_todos = sorted({e["codigo"] for g in grupos_validos.values() for e in g["todas"]})
    if df_arch_preescaneado is not None and not df_arch_preescaneado.empty:
        if callback_progreso:
            callback_progreso(18, f"Refinamiento post-reporte: reutilizando {len(df_arch_preescaneado)} trazas seleccionadas (sin re-escanear DIA/)...")
        df_arch = df_arch_preescaneado.copy()
    else:
        df_arch = escanear_mseed_desde_bd_rsa(
            directorio_bd, fecha_inicio, fecha_fin, codigos_todos,
            callback_progreso=callback_progreso,
            catalogo_estaciones=catalogo_est,
            solo_aportantes=solo_aportantes,
        )
    if df_arch.empty:
        raise ValueError(
            f"No se encontraron archivos .mseed para {codigos_todos} entre "
            f"{fecha_inicio.isoformat()} y {fecha_fin.isoformat()} en:\n{directorio_bd}"
        )
    df_arch.to_csv(os.path.join(dir_salida, "00_inventario_mseed_bd.csv"), sep=";", index=False)

    frec_grid = np.linspace(0.5, 25.0, 491)
    periodos_s = np.concatenate([np.linspace(0.02, 0.50, 49), np.linspace(0.55, 2.00, 30)])

    resumen_grupos: Dict[str, Any] = {}
    curvas_globales: Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]] = {}
    filas_amp_global = []
    filas_f1_global = []
    filas_modales_global = []

    lista_grupos = list(grupos_validos.items())
    generar_mseed_comb = bool(exportar_mseed or dir_paquete_externo)
    for idx_g, (g_nom, g_def) in enumerate(lista_grupos):
        dir_g = os.path.join(dir_salida, re.sub(r"[^\w\-]+", "_", g_nom))
        dir_mseed_g = os.path.join(dir_g, "mseed_combinado")
        dir_sap_g = os.path.join(dir_g, "sap2000_insumos")
        os.makedirs(dir_g, exist_ok=True)
        if generar_mseed_comb:
            os.makedirs(dir_mseed_g, exist_ok=True)
        os.makedirs(dir_sap_g, exist_ok=True)

        est_base_info = g_def["base"]
        cod_base = est_base_info["codigo"]
        respuestas_ord = sorted(g_def["respuestas"], key=lambda x: x["cota_m"])
        cods_resp = [r["codigo"] for r in respuestas_ord]
        cods_grupo = {cod_base} | set(cods_resp)
        fs_obj = float(est_base_info.get("muestreo_hz", 200.0) or 200.0)

        df_g = df_arch[df_arch["estacion"].isin(cods_grupo)]
        por_ev = df_g.groupby("evento_id")
        evs_ord = sorted(por_ev.groups.keys())
        n_evs_g = max(len(evs_ord), 1)

        # Acumuladores por estación de respuesta k y componente
        h_acum = {rc: {c: [] for c in COMPONENTES_ESTRUCTURALES} for rc in cods_resp}
        coh_acum = {rc: {c: [] for c in COMPONENTES_ESTRUCTURALES} for rc in cods_resp}
        filas_cal_g = []
        filas_amp_g = []
        filas_f1_g = []
        filas_mono_g = []
        eventos_sap_g = {}
        n_evs_multi_g = 0

        for idx_ev, ev_id in enumerate(evs_ord):
            if callback_progreso and idx_ev % 15 == 0:
                base_pct = 20 + int(65 * (idx_g + idx_ev / n_evs_g) / max(len(lista_grupos), 1))
                callback_progreso(base_pct, f"Grupo {g_nom}: procesando evento {idx_ev + 1}/{n_evs_g}...")

            sub = por_ev.get_group(ev_id)
            fecha_utc = str(sub["fecha_utc"].iloc[0])
            rutas_ev = dict(zip(sub["estacion"], sub["ruta_mseed"]))

            # Verificar presencia de al menos 2 estaciones del grupo (BASE + >=1 RESPUESTA)
            tiene_base_ev = cod_base in rutas_ev
            resps_ev = [rc for rc in cods_resp if rc in rutas_ev]
            es_multiestacion = tiene_base_ev and len(resps_ev) >= 1

            # Si solo hay 1 estación (o falta BASE): descartar de inmediato salvo opción mono-estación
            if not es_multiestacion:
                if not incluir_frec_monoestacion:
                    continue
                # Estimación complementaria de frecuencias mono-estación (PSD / H/V), nunca para amplificación
                for est_inf in g_def["todas"]:
                    cod_m = est_inf["codigo"]
                    if cod_m not in rutas_ev:
                        continue
                    try:
                        st_raw_m = obspy.read(rutas_ev[cod_m])
                        comps_m = _extraer_componentes_estacion(
                            st_raw_m, est_inf, freqmin=freqmin, freqmax=freqmax,
                            fs_objetivo=fs_obj, azimut_radial_deg=azimut_radial_deg,
                        )
                    except Exception:
                        continue
                    if "Radial" not in comps_m:
                        continue
                    xr_m = comps_m["Radial"].data
                    snr_m = calcular_snr(xr_m, fs_obj)
                    if not np.isfinite(snr_m) or snr_m < snr_min:
                        continue
                    nper_m = min(len(xr_m), max(int(4.0 * fs_obj), 256))
                    if nper_m < 64:
                        continue
                    f_p, psd_r = signal.welch(xr_m, fs=fs_obj, nperseg=nper_m)
                    mb_m = (f_p >= 1.5) & (f_p <= 20.0)
                    if not np.any(mb_m):
                        continue
                    f_peak_psd = float(f_p[mb_m][int(np.argmax(psd_r[mb_m]))])
                    f_peak_hv = np.nan
                    if "Vertical" in comps_m and len(comps_m["Vertical"].data) >= nper_m:
                        _, psd_v = signal.welch(comps_m["Vertical"].data, fs=fs_obj, nperseg=nper_m)
                        hv = np.sqrt(np.maximum(psd_r, 0.0) / np.maximum(psd_v, 1e-30))
                        f_peak_hv = float(f_p[mb_m][int(np.argmax(hv[mb_m]))])
                    filas_mono_g.append({
                        "grupo": g_nom,
                        "evento_id": ev_id,
                        "fecha_utc": fecha_utc,
                        "estacion": cod_m,
                        "rol": est_inf.get("rol", ""),
                        "snr_radial": round(float(snr_m), 2),
                        "f_pico_psd_hz": round(f_peak_psd, 3),
                        "f_pico_hv_hz": round(f_peak_hv, 3) if np.isfinite(f_peak_hv) else np.nan,
                    })
                continue

            n_evs_multi_g += 1

            # Cargar estaciones presentes (solo eventos multi-estación) y consolidar mseed_combinado del grupo
            comps_por_est: Dict[str, Dict[str, Trace]] = {}
            st_comb = Stream()
            for idx_loc, est_inf in enumerate(g_def["todas"]):
                cod = est_inf["codigo"]
                if cod not in rutas_ev:
                    continue
                try:
                    st_raw = obspy.read(rutas_ev[cod])
                    ang_rot_est = (
                        float(est_inf.get("angulo_a_global_deg", 0.0) or 0.0)
                        if modo_ejes_norm == "globales"
                        else float(azimut_radial_deg or 0.0)
                    )
                    comps = _extraer_componentes_estacion(
                        st_raw, est_inf, freqmin=freqmin, freqmax=freqmax,
                        fs_objetivo=fs_obj, azimut_radial_deg=ang_rot_est,
                    )
                except Exception:
                    continue
                if not comps:
                    continue
                comps_por_est[cod] = comps
                loc_str = f"{idx_loc:02d}"
                for c_nom, tr_c in comps.items():
                    tr_o = tr_c.copy()
                    tr_o.stats.network = "UC"
                    tr_o.stats.station = g_nom[:5].upper()
                    tr_o.stats.location = loc_str
                    tr_o.stats.channel = CODIGOS_CANAL_ESTRUCTURAL[c_nom]
                    tr_o.data = tr_o.data.astype(np.float32)
                    st_comb.append(tr_o)

            if generar_mseed_comb and len(st_comb) > 0:
                try:
                    st_comb.write(os.path.join(dir_mseed_g, f"{ev_id}_{g_nom}.mseed"), format="MSEED")
                except Exception:
                    pass

            if cod_base not in comps_por_est:
                continue

            comps_base = comps_por_est[cod_base]
            # Evaluar cada estación de respuesta k presente en este evento
            pares_sap_ev = {}
            score_ev_coh = []
            score_ev_pga = 0.0
            n_resp_ok = 0

            for resp_inf in respuestas_ord:
                cod_r = resp_inf["codigo"]
                if cod_r not in comps_por_est:
                    continue
                comps_r = comps_por_est[cod_r]
                aprobado_r = True
                coh_r_list = []
                f1_rad_r = np.nan
                recortes_r = {}

                fila_cal = {
                    "grupo": g_nom,
                    "evento_id": ev_id,
                    "fecha_utc": fecha_utc,
                    "est_base": cod_base,
                    "est_respuesta": cod_r,
                    "cota_m": resp_inf["cota_m"],
                    "ruta_mseed_base": rutas_ev.get(cod_base, ""),
                    "ruta_mseed_resp": rutas_ev.get(cod_r, ""),
                }

                for comp in COMPONENTES_ESTRUCTURALES:
                    if comp not in comps_base or comp not in comps_r:
                        aprobado_r = False
                        continue
                    tr_b, tr_r = comps_base[comp], comps_r[comp]
                    t0 = max(tr_b.stats.starttime, tr_r.stats.starttime)
                    t1 = min(tr_b.stats.endtime, tr_r.stats.endtime)
                    if t1 - t0 < 8.0:
                        aprobado_r = False
                        continue
                    xb = tr_b.copy().trim(t0, t1).data
                    xr = tr_r.copy().trim(t0, t1).data
                    n = min(len(xb), len(xr))
                    xb, xr = xb[:n], xr[:n]

                    # Alineación temporal automática si existe desfase de reloj
                    if n > int(6.0 * fs_obj) and np.linalg.norm(xb) > 0 and np.linalg.norm(xr) > 0:
                        max_lag = min(int(30.0 * fs_obj), n // 3)
                        cc = signal.correlate(xb, xr, mode="full") / (np.linalg.norm(xb) * np.linalg.norm(xr))
                        lags = signal.correlation_lags(n, n, mode="full")
                        m_l = np.abs(lags) <= max_lag
                        cc_w, lags_w = cc[m_l], lags[m_l]
                        im = int(np.argmax(np.abs(cc_w)))
                        if abs(float(cc_w[im])) >= 0.35:
                            lg = int(lags_w[im])
                            if lg > 0:
                                xb, xr = xb[lg:], xr[:-lg]
                            elif lg < 0:
                                xb, xr = xb[:lg], xr[-lg:]
                            n = min(len(xb), len(xr))

                    # Recorte de ventana útil [t_inicio_s, t_fin_s] (Arias 5%-95% o manual) antes de H(f), SNR y SAP2000
                    vent_ev = None
                    if ventanas_eventos:
                        vent_ev = (
                            ventanas_eventos.get((g_nom, ev_id, cod_r))
                            or ventanas_eventos.get((g_nom, ev_id))
                            or ventanas_eventos.get(ev_id)
                        )
                    if vent_ev is not None:
                        ti_v, tf_v = vent_ev
                        i0_w = int(max(0, round(float(ti_v) * fs_obj))) if (ti_v is not None and np.isfinite(ti_v)) else 0
                        i1_w = int(min(n, round(float(tf_v) * fs_obj))) if (tf_v is not None and np.isfinite(tf_v)) else n
                        if i1_w - i0_w >= int(4.0 * fs_obj):
                            xb, xr = xb[i0_w:i1_w], xr[i0_w:i1_w]
                            n = min(len(xb), len(xr))
                            fila_cal["t_inicio_s"] = round(i0_w / fs_obj, 2)
                            fila_cal["t_fin_s"] = round(i1_w / fs_obj, 2)

                    snr_b = calcular_snr_banda(xb, fs_obj)
                    snr_r = calcular_snr_banda(xr, fs_obj)
                    pga_b, pga_r = float(np.max(np.abs(xb))), float(np.max(np.abs(xr)))
                    rms_b, rms_r = float(np.sqrt(np.mean(xb ** 2))), float(np.sqrt(np.mean(xr ** 2)))

                    fila_cal[f"snr_base_{comp}"] = round(snr_b, 2)
                    fila_cal[f"snr_resp_{comp}"] = round(snr_r, 2)
                    fila_cal[f"pga_base_{comp}"] = pga_b
                    fila_cal[f"pga_resp_{comp}"] = pga_r

                    if snr_b < snr_min or snr_r < snr_min or pga_b <= 1e-8 or pga_r <= 1e-8:
                        aprobado_r = False
                        continue

                    nper = min(1024, n // 2)
                    if nper < 128:
                        aprobado_r = False
                        continue
                    f_w, Pbb = signal.welch(xb, fs=fs_obj, nperseg=nper)
                    _, Prr = signal.welch(xr, fs=fs_obj, nperseg=nper)
                    _, Cxy = signal.coherence(xb, xr, fs=fs_obj, nperseg=nper)
                    H_i = np.interp(frec_grid, f_w, np.sqrt(np.maximum(Prr, 1e-24) / np.maximum(Pbb, 1e-24)))
                    C_i = np.interp(frec_grid, f_w, Cxy)
                    H_mask = np.where(C_i >= coherencia_min, H_i, np.nan)

                    h_acum[cod_r][comp].append(H_mask)
                    coh_acum[cod_r][comp].append(C_i)
                    mf = (frec_grid >= 2.0) & (frec_grid <= 15.0)
                    coh_m = float(np.nanmedian(C_i[mf]))
                    coh_r_list.append(coh_m)

                    if comp == "Radial":
                        mpk = (frec_grid >= 2.0) & (frec_grid <= 20.0) & np.isfinite(H_mask)
                        if np.any(mpk):
                            f1_rad_r = float(frec_grid[mpk][int(np.argmax(H_mask[mpk]))])

                    recortes_r[comp] = (xb, xr)
                    fila_amp = {
                        "grupo": g_nom,
                        "evento_id": ev_id,
                        "fecha_utc": fecha_utc,
                        "est_base": cod_base,
                        "est_respuesta": cod_r,
                        "cota_m": resp_inf["cota_m"],
                        "componente": comp,
                        "pga_base_m_s2": pga_b,
                        "pga_resp_m_s2": pga_r,
                        "amp_pga": pga_r / pga_b,
                        "rms_base_m_s2": rms_b,
                        "rms_resp_m_s2": rms_r,
                        "amp_rms": rms_r / rms_b,
                        "coherencia_2_15": coh_m,
                    }
                    filas_amp_g.append(fila_amp)
                    filas_amp_global.append(fila_amp)

                coh_med_r = round(float(np.mean(coh_r_list)), 4) if coh_r_list else 0.0
                fila_cal["aprobado"] = aprobado_r
                fila_cal["coherencia_media"] = coh_med_r
                fila_cal["f1_radial_hz"] = round(f1_rad_r, 3) if np.isfinite(f1_rad_r) else np.nan
                filas_cal_g.append(fila_cal)

                if aprobado_r and len(recortes_r) == 3:
                    n_resp_ok += 1
                    score_ev_coh.append(coh_med_r)
                    score_ev_pga = max(score_ev_pga, float(fila_cal.get("pga_resp_Radial", 0.0)))
                    pares_sap_ev[cod_r] = recortes_r
                    if np.isfinite(f1_rad_r):
                        f1_row = {
                            "grupo": g_nom,
                            "est_respuesta": cod_r,
                            "cota_m": resp_inf["cota_m"],
                            "evento_id": ev_id,
                            "fecha_utc": fecha_utc,
                            "f1_radial_hz": round(f1_rad_r, 3),
                            "coherencia_media": coh_med_r,
                        }
                        filas_f1_g.append(f1_row)
                        filas_f1_global.append(f1_row)

            if n_resp_ok > 0:
                eventos_sap_g[ev_id] = {
                    "n_resp": n_resp_ok,
                    "coh_media": float(np.mean(score_ev_coh)),
                    "pga_max": score_ev_pga,
                    "pares_por_resp": pares_sap_ev,
                    "fs": fs_obj,
                }

        # Guardar CSVs del grupo
        df_cal_g = pd.DataFrame(filas_cal_g)
        df_cal_g.to_csv(os.path.join(dir_g, "01_catalogo_calidad.csv"), sep=";", index=False)
        df_amp_g = pd.DataFrame(filas_amp_g)
        df_amp_g.to_csv(os.path.join(dir_g, "03_amplificacion_base_respuesta.csv"), sep=";", index=False)

        # Calcular curvas H(f) y picos modales por cada estación de respuesta k del grupo
        filas_mod_g = []
        for resp_inf in respuestas_ord:
            cod_r = resp_inf["codigo"]
            etq_serie = f"{g_nom}: {cod_r}/{cod_base}"
            curvas_globales[etq_serie] = {}
            for comp in COMPONENTES_ESTRUCTURALES:
                if not h_acum[cod_r][comp]:
                    continue
                mat_h = np.vstack(h_acum[cod_r][comp])
                mat_c = np.vstack(coh_acum[cod_r][comp])
                with np.errstate(all="ignore"):
                    h_med = np.nanmedian(mat_h, axis=0)
                    h_p25 = np.nanpercentile(mat_h, 25, axis=0)
                    h_p75 = np.nanpercentile(mat_h, 75, axis=0)
                    c_med = np.nanmedian(mat_c, axis=0)
                curvas_globales[etq_serie][comp] = (h_med, h_p25, h_p75, c_med)

                mb = (frec_grid >= 2.0) & (frec_grid <= 20.0)
                f_b = frec_grid[mb]
                h_b = np.nan_to_num(h_med[mb], nan=0.0)
                picos, _ = signal.find_peaks(h_b, distance=max(int(1.0 / (frec_grid[1] - frec_grid[0])), 3), prominence=0.25)
                top_p = sorted(sorted(picos, key=lambda idx: h_b[idx], reverse=True)[:4]) if len(picos) > 0 else []
                for k_m, ip in enumerate(top_p, start=1):
                    fp, hp = float(f_b[ip]), float(h_b[ip])
                    zeta = estimar_amortiguamiento_media_potencia(frec_grid, h_med, fp) if k_m == 1 else None
                    fm_row = {
                        "grupo": g_nom,
                        "est_base": cod_base,
                        "est_respuesta": cod_r,
                        "cota_m": resp_inf["cota_m"],
                        "componente": comp,
                        "modo": f"f{k_m}",
                        "frecuencia_hz": round(fp, 3),
                        "H_mediana": round(hp, 3),
                        "amortiguamiento_zeta": round(zeta, 4) if zeta is not None else np.nan,
                        "n_eventos": int(mat_h.shape[0]),
                    }
                    filas_mod_g.append(fm_row)
                    filas_modales_global.append(fm_row)

        pd.DataFrame(filas_mod_g).to_csv(os.path.join(dir_g, "02_frecuencias_modales.csv"), sep=";", index=False)

        # Cruce de f1 con niveles de embalse del grupo
        if filas_f1_g:
            df_f1_g, _ = _cruzar_con_niveles_embalse(pd.DataFrame(filas_f1_g), ruta_niveles_embalse, offset_embalse_utc_horas)
            df_f1_g.to_csv(os.path.join(dir_g, "04_evolucion_f1_embalse.csv"), sep=";", index=False)

        # Exportación SAP2000 Top N del grupo
        ord_sap = sorted(
            eventos_sap_g.items(),
            key=lambda kv: (kv[1]["n_resp"], kv[1]["coh_media"], kv[1]["pga_max"]),
            reverse=True,
        )[:int(top_n_sap2000)]

        for ev_id, d_ev in ord_sap:
            dir_ev = os.path.join(dir_sap_g, ev_id)
            os.makedirs(dir_ev, exist_ok=True)
            dt = 1.0 / d_ev["fs"]
            filas_esp = {"Periodo_s": periodos_s}
            base_ya_escrita = False
            for cod_r, rec_dict in d_ev["pares_por_resp"].items():
                for comp in COMPONENTES_ESTRUCTURALES:
                    xb, xr = rec_dict[comp]
                    t_vec = np.arange(len(xb)) * dt
                    if not base_ya_escrita:
                        np.savetxt(os.path.join(dir_ev, f"BASE_{cod_base}_{comp}.txt"), np.column_stack([t_vec, xb]), fmt="%.6f %.8e")
                        filas_esp[f"Sa_BASE_{cod_base}_{comp}_m_s2"] = calcular_espectro_respuesta_5pct(xb, dt, periodos_s)
                    np.savetxt(os.path.join(dir_ev, f"RESP_{cod_r}_{comp}.txt"), np.column_stack([t_vec, xr]), fmt="%.6f %.8e")
                    filas_esp[f"Sa_RESP_{cod_r}_{comp}_m_s2"] = calcular_espectro_respuesta_5pct(xr, dt, periodos_s)
                base_ya_escrita = True
            pd.DataFrame(filas_esp).to_csv(os.path.join(dir_ev, "espectros_respuesta_5pct.csv"), sep=";", index=False)

        # Guardar tabla opcional de frecuencias mono-estación (solo si fue habilitada)
        if incluir_frec_monoestacion and filas_mono_g:
            pd.DataFrame(filas_mono_g).to_csv(
                os.path.join(dir_g, "05_frecuencias_monoestacion_hv_psd.csv"), sep=";", index=False
            )

        resumen_grupos[g_nom] = {
            "estacion_base": cod_base,
            "estaciones_respuesta": cods_resp,
            "total_eventos_evaluados": int(n_evs_multi_g),
            "total_eventos_en_catalogo_grupo": int(len(evs_ord)),
            "total_pares_aprobados": int(df_cal_g["aprobado"].sum()) if not df_cal_g.empty else 0,
            "total_eventos_monoestacion_frec": int(len(filas_mono_g)),
            "eventos_exportados_sap2000": [e[0] for e in ord_sap],
        }

    # --- Figuras Comparativas Globales (visibles en las pestañas de la UI) ---
    if callback_progreso:
        callback_progreso(90, "Generando figuras comparativas globales e informe ejecutivo...")

    # Fig 01: H(f) y Coherencia comparativa entre todos los grupos / niveles
    ruta_fig01 = os.path.join(dir_salida, "fig01_comparativa_H_f_grupos.png")
    if curvas_globales:
        fig, axes = plt.subplots(2, 3, figsize=(14, 7.2), sharex=True)
        colores = plt.cm.tab10(np.linspace(0, 1, max(len(curvas_globales), 1)))
        for idx_s, (etq, comps_d) in enumerate(curvas_globales.items()):
            col = colores[idx_s % len(colores)]
            for ci, comp in enumerate(COMPONENTES_ESTRUCTURALES):
                if comp not in comps_d:
                    continue
                h_med, h_p25, h_p75, c_med = comps_d[comp]
                axes[0, ci].plot(frec_grid, h_med, lw=1.6, color=col, label=etq)
                if len(curvas_globales) <= 3:
                    axes[0, ci].fill_between(frec_grid, h_p25, h_p75, color=col, alpha=0.14)
                axes[1, ci].plot(frec_grid, c_med, lw=1.3, color=col, label=etq)
        for ci, comp in enumerate(COMPONENTES_ESTRUCTURALES):
            axes[0, ci].set_title(f"{comp} — Función de Transferencia H(f)")
            axes[0, ci].set_ylabel("|F_Resp| / |F_Base|")
            axes[0, ci].set_xlim(0.5, 22.0)
            axes[0, ci].grid(True, alpha=0.3)
            axes[0, ci].legend(fontsize=7.5)
            axes[1, ci].axhline(coherencia_min, color="#dc2626", linestyle=":", lw=1.0)
            axes[1, ci].set_ylim(0.0, 1.05)
            axes[1, ci].set_xlabel("Frecuencia (Hz)")
            axes[1, ci].set_ylabel("Coherencia γ²(f)")
            axes[1, ci].grid(True, alpha=0.3)
        if nombre_est_limpio:
            fig.suptitle(f"{nombre_est_limpio} — Función de Transferencia H(f) y Coherencia γ²(f)", fontsize=11, fontweight="bold")
        fig.tight_layout()
        fig.savefig(ruta_fig01, dpi=160)
        plt.close(fig)

    # Fig 02: Amplificación PGA/RMS por Grupo y Estación (y perfil por cota si hay múltiples niveles)
    ruta_fig02 = os.path.join(dir_salida, "fig02_amplificacion_global.png")
    df_amp_all = pd.DataFrame(filas_amp_global)
    if not df_amp_all.empty:
        df_amp_all["serie"] = df_amp_all["grupo"] + "\n" + df_amp_all["est_respuesta"]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.0))
        sub_rad = df_amp_all[df_amp_all["componente"] == "Radial"]
        series_u = list(dict.fromkeys(sub_rad["serie"].tolist()))
        if series_u:
            ax1.boxplot([sub_rad[sub_rad["serie"] == s]["amp_pga"].dropna().values for s in series_u], labels=series_u, showfliers=False)
            ax1.set_title("Amplificación PGA Radial (Respuesta / Base)")
            ax1.set_ylabel("PGA_Resp / PGA_Base")
            ax1.grid(True, axis="y", alpha=0.3)
            ax2.boxplot([sub_rad[sub_rad["serie"] == s]["amp_rms"].dropna().values for s in series_u], labels=series_u, showfliers=False)
            ax2.set_title("Amplificación RMS Radial (Respuesta / Base)")
            ax2.set_ylabel("RMS_Resp / RMS_Base")
            ax2.grid(True, axis="y", alpha=0.3)
        if nombre_est_limpio:
            fig.suptitle(f"{nombre_est_limpio} — Amplificación Dinámica", fontsize=11, fontweight="bold")
        fig.tight_layout()
        fig.savefig(ruta_fig02, dpi=160)
        plt.close(fig)

    # Fig 03: Evolución temporal de f1 y cruce con cota de embalse
    ruta_fig03 = os.path.join(dir_salida, "fig03_evolucion_f1_embalse.png")
    if filas_f1_global:
        df_f1_all, tiene_cota = _cruzar_con_niveles_embalse(pd.DataFrame(filas_f1_global), ruta_niveles_embalse, offset_embalse_utc_horas)
        df_f1_all.to_csv(os.path.join(dir_salida, "04_evolucion_f1_embalse_global.csv"), sep=";", index=False)
        if df_f1_all["fecha_dt"].notna().any():
            ncols = 2 if tiene_cota else 1
            fig, axes = plt.subplots(1, ncols, figsize=(6.8 * ncols, 4.8), squeeze=False)
            for (g_n, e_r), grp in df_f1_all.groupby(["grupo", "est_respuesta"]):
                etq = f"{g_n}: {e_r}"
                axes[0, 0].scatter(grp["fecha_dt"], grp["f1_radial_hz"], s=24, alpha=0.8, label=etq)
                if tiene_cota:
                    sub_c = grp.dropna(subset=["cota_embalse_msnm"])
                    axes[0, 1].scatter(sub_c["cota_embalse_msnm"], sub_c["f1_radial_hz"], s=26, alpha=0.8, label=etq)
            axes[0, 0].set_title("Evolución temporal de f1 (Radial)")
            axes[0, 0].set_xlabel("Fecha (UTC)")
            axes[0, 0].set_ylabel("f1 medida (Hz)")
            axes[0, 0].legend(fontsize=8)
            axes[0, 0].grid(True, alpha=0.3)
            if tiene_cota:
                axes[0, 1].set_title("f1 medida (Radial) vs. Cota de Embalse")
                axes[0, 1].set_xlabel("Cota de embalse (m s.n.m.)")
                axes[0, 1].set_ylabel("f1 medida (Hz)")
                axes[0, 1].legend(fontsize=8)
                axes[0, 1].grid(True, alpha=0.3)
            if nombre_est_limpio:
                fig.suptitle(f"{nombre_est_limpio} — Evolución de f1", fontsize=11, fontweight="bold")
            fig.tight_layout()
            fig.savefig(ruta_fig03, dpi=160)
            plt.close(fig)

    # Resumen JSON e Informe Markdown
    resumen = {
        "nombre_estructura": nombre_est_limpio,
        "fecha_generacion": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "directorio_bd": directorio_bd,
        "rango_fechas": {"inicio": fecha_inicio.isoformat(), "fin": fecha_fin.isoformat()},
        "parametros": {
            "modo_ejes": modo_ejes_norm,
            "convencion_ejes": convencion_ejes_txt,
            "angulos_por_estacion_deg": angulos_por_estacion_deg,
            "azimut_radial_deg": azimut_radial_deg,
            "freqmin_hz": freqmin,
            "freqmax_hz": freqmax,
            "snr_min": snr_min,
            "coherencia_min": coherencia_min,
            "offset_embalse_utc_horas": offset_embalse_utc_horas,
            "top_n_sap2000": top_n_sap2000,
        },
        "grupos": resumen_grupos,
        "frecuencias_modales": filas_modales_global,
    }
    ruta_json = os.path.join(dir_salida, "resumen_analisis_estructural.json")
    with open(ruta_json, "w", encoding="utf-8") as fh:
        json.dump(resumen, fh, indent=2, ensure_ascii=False)

    titulo_md = (
        f"# Informe de Análisis Dinámico Estructural — {nombre_est_limpio}"
        if nombre_est_limpio
        else "# Informe de Análisis Dinámico Estructural (SHM / SAP2000)"
    )
    ang_str_md = ", ".join(f"`{k}`: {v:+.2f}°" for k, v in sorted(angulos_por_estacion_deg.items()))
    lineas_md = [
        titulo_md,
        "",
        f"- **Estructura / Grupo:** {nombre_est_limpio or '(Sin nombre)'}",
        f"- **Fecha de generación:** {resumen['fecha_generacion']}",
        f"- **Período analizado:** {fecha_inicio.isoformat()} a {fecha_fin.isoformat()}",
        f"- **Convención de ejes:** {convencion_ejes_txt}",
        f"- **Ángulos a ejes globales por estación:** {ang_str_md}",
        f"- **Base de datos RSA:** `{directorio_bd}`",
        "",
        "## 1. Resumen por Grupo / Sistema Instrumental",
        "",
        "| Grupo | Estación Base | Estaciones Respuesta | Eventos evaluados | Pares aprobados (SNR) | Exportados SAP2000 |",
        "| :--- | :---: | :--- | :---: | :---: | :---: |",
    ]
    for g_n, rg in resumen_grupos.items():
        lineas_md.append(
            f"| {g_n} | `{rg['estacion_base']}` | {', '.join(rg['estaciones_respuesta'])} "
            f"| {rg['total_eventos_evaluados']} | {rg['total_pares_aprobados']} | {len(rg['eventos_exportados_sap2000'])} |"
        )
    lineas_md += [
        "",
        "## 2. Frecuencias Modales y Amortiguamiento (ζ₁)",
        "",
        "| Grupo | Respuesta / Base | Componente | Modo | Frecuencia (Hz) | H(f) med | ζ₁ (media pot.) | N ev. |",
        "| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for fm in filas_modales_global:
        z_s = f"{fm['amortiguamiento_zeta'] * 100:.2f} %" if pd.notna(fm["amortiguamiento_zeta"]) else "—"
        lineas_md.append(
            f"| {fm['grupo']} | `{fm['est_respuesta']}/{fm['est_base']}` | {fm['componente']} | {fm['modo']} "
            f"| {fm['frecuencia_hz']:.3f} | {fm['H_mediana']:.2f} | {z_s} | {fm['n_eventos']} |"
        )

    # --- Cruce de Eventos Considerados con Localizaciones Oficiales (*_cat.csv) y Mapa GIS ---
    if callback_progreso:
        callback_progreso(92, "Cruzando localizaciones de catálogo y generando mapa de eventos...")

    eventos_considerados_global: List[Dict[str, Any]] = []
    estaciones_estructura_todas = [e for g in grupos_validos.values() for e in g["todas"]]
    # Referencia geográfica de la estructura (primera estación BASE con coordenadas)
    lat_ref_est, lon_ref_est = 0.0, 0.0
    for g_def in grupos_validos.values():
        b_i = g_def.get("base") or {}
        if float(b_i.get("latitud", 0.0) or 0.0) != 0.0 or float(b_i.get("longitud", 0.0) or 0.0) != 0.0:
            lat_ref_est = float(b_i.get("latitud", 0.0))
            lon_ref_est = float(b_i.get("longitud", 0.0))
            break

    # Recolectar eventos evaluados por grupo desde 01_catalogo_calidad.csv + cálculos por evento (03_amplificacion y 04_f1)
    ev_ids_todos = []
    for g_nom in resumen_grupos.keys():
        carpeta_g = os.path.join(dir_salida, re.sub(r"[^\w\-]+", "_", g_nom))
        ruta_cal_g = os.path.join(carpeta_g, "01_catalogo_calidad.csv")
        if not os.path.isfile(ruta_cal_g):
            continue
        try:
            df_cg = pd.read_csv(ruta_cal_g, sep=";")
        except Exception:
            continue

        # Mapas de amplificación por (evento_id, est_respuesta, componente) y f1 por (evento_id, est_respuesta)
        mapa_amp: Dict[Tuple[str, str, str], Tuple[float, float]] = {}
        ruta_amp_g = os.path.join(carpeta_g, "03_amplificacion_base_respuesta.csv")
        if os.path.isfile(ruta_amp_g):
            try:
                df_ag = pd.read_csv(ruta_amp_g, sep=";")
                for _, ra in df_ag.iterrows():
                    k_a = (str(ra.get("evento_id", "")).strip(), str(ra.get("est_respuesta", "")).strip(), str(ra.get("componente", "")).strip())
                    mapa_amp[k_a] = (
                        float(pd.to_numeric(ra.get("amp_pga", np.nan), errors="coerce")),
                        float(pd.to_numeric(ra.get("amp_rms", np.nan), errors="coerce")),
                    )
            except Exception:
                pass

        mapa_f1: Dict[Tuple[str, str], float] = {}
        ruta_f1_g = os.path.join(carpeta_g, "04_evolucion_f1_embalse.csv")
        if os.path.isfile(ruta_f1_g):
            try:
                df_f1g = pd.read_csv(ruta_f1_g, sep=";")
                for _, rf in df_f1g.iterrows():
                    k_f = (str(rf.get("evento_id", "")).strip(), str(rf.get("est_respuesta", "")).strip())
                    fv = pd.to_numeric(rf.get("f1_radial_hz", np.nan), errors="coerce")
                    if pd.notna(fv):
                        mapa_f1[k_f] = float(fv)
            except Exception:
                pass

        for _, r_c in df_cg.iterrows():
            ev_id = str(r_c.get("evento_id", "")).strip()
            if not ev_id:
                continue
            cod_r_ev = str(r_c.get("est_respuesta", "")).strip()
            ev_ids_todos.append(ev_id)
            snr_vals = [float(pd.to_numeric(r_c.get(col), errors="coerce")) for col in df_cg.columns if col.startswith("snr_")]
            snr_vals = [v for v in snr_vals if np.isfinite(v)]
            coh_v = pd.to_numeric(r_c.get("coherencia_media", np.nan), errors="coerce")
            pga_b_r = pd.to_numeric(r_c.get("pga_base_Radial", np.nan), errors="coerce")
            pga_r = pd.to_numeric(r_c.get("pga_resp_Radial", np.nan), errors="coerce")
            ti_ev = pd.to_numeric(r_c.get("t_inicio_s", np.nan), errors="coerce")
            tf_ev = pd.to_numeric(r_c.get("t_fin_s", np.nan), errors="coerce")
            ap_r, ar_r = mapa_amp.get((ev_id, cod_r_ev, "Radial"), (np.nan, np.nan))
            ap_t, _ = mapa_amp.get((ev_id, cod_r_ev, "Tangencial"), (np.nan, np.nan))
            ap_v, _ = mapa_amp.get((ev_id, cod_r_ev, "Vertical"), (np.nan, np.nan))
            aprob_ev = bool(r_c.get("aprobado", False))
            eventos_considerados_global.append({
                "incluir": aprob_ev,
                "grupo": g_nom,
                "carpeta_grupo": carpeta_g,
                "evento_id": ev_id,
                "fecha_utc": str(r_c.get("fecha_utc", "")),
                "est_base": str(r_c.get("est_base", "")),
                "est_respuesta": cod_r_ev,
                "ruta_mseed_base": str(r_c.get("ruta_mseed_base", "") or ""),
                "ruta_mseed_resp": str(r_c.get("ruta_mseed_resp", "") or ""),
                "snr_min": min(snr_vals) if snr_vals else np.nan,
                "coherencia_media": float(coh_v) if pd.notna(coh_v) else np.nan,
                "pga_base": float(pga_b_r) if pd.notna(pga_b_r) else np.nan,
                "pga_cima": float(pga_r) if pd.notna(pga_r) else np.nan,
                "pga_resp_radial": float(pga_r) if pd.notna(pga_r) else np.nan,
                "amp_pga_rad": ap_r,
                "amp_pga_tan": ap_t,
                "amp_pga_ver": ap_v,
                "amp_rms": ar_r,
                "amp_rms_rad": ar_r,
                "f1_radial_hz": mapa_f1.get((ev_id, cod_r_ev), np.nan),
                "t_inicio_s": float(ti_ev) if pd.notna(ti_ev) else np.nan,
                "t_fin_s": float(tf_ev) if pd.notna(tf_ev) else np.nan,
                "aprobado": aprob_ev,
            })

    locs_bd = _cargar_localizaciones_eventos_bd(directorio_bd, ev_ids_todos)
    for ev_d in eventos_considerados_global:
        loc = locs_bd.get(ev_d["evento_id"], {})
        lat_e = loc.get("latitud", np.nan)
        lon_e = loc.get("longitud", np.nan)
        prof_e = loc.get("profundidad_km", np.nan)
        ev_d["latitud"] = lat_e
        ev_d["longitud"] = lon_e
        ev_d["profundidad_km"] = prof_e
        ev_d["rms"] = loc.get("rms", np.nan)
        ev_d["magnitud"] = loc.get("magnitud", np.nan)
        ev_d["unidad_mag"] = loc.get("unidad_mag", "")
        ev_d["fuente"] = loc.get("fuente", "")
        ev_d["lugar"] = loc.get("lugar", "")
        if pd.notna(lat_e) and pd.notna(lon_e) and (lat_ref_est != 0.0 or lon_ref_est != 0.0):
            az_ref = float(angulos_por_estacion_deg.get(ev_d["est_base"], 0.0) or 0.0)
            d_epi, d_hip, baz, inc_rad = _calcular_geometria_sismo_estructura(
                lat_ref_est, lon_ref_est, float(lat_e), float(lon_e), prof_e, azimut_radial_estructura_deg=az_ref
            )
            ev_d["distancia_km"] = d_epi
            ev_d["distancia_epicentral_km"] = d_epi
            ev_d["distancia_hipocentral_km"] = d_hip
            ev_d["back_azimuth_deg"] = baz
            ev_d["angulo_incidencia_radial_deg"] = inc_rad
        else:
            ev_d["distancia_km"] = np.nan
            ev_d["distancia_epicentral_km"] = np.nan
            ev_d["distancia_hipocentral_km"] = np.nan
            ev_d["back_azimuth_deg"] = np.nan
            ev_d["angulo_incidencia_radial_deg"] = np.nan

    eventos_considerados_global.sort(key=lambda d: (d["fecha_utc"], d["grupo"], d["est_respuesta"]))
    if eventos_considerados_global:
        # Cruzar nivel de embalse (con ajuste de referencia horaria UTC -> local/manual) para cada evento
        df_tmp_emb = pd.DataFrame([{"fecha_utc": ev["fecha_utc"]} for ev in eventos_considerados_global])
        df_tmp_emb, _ = _cruzar_con_niveles_embalse(
            df_tmp_emb, ruta_niveles_embalse, offset_embalse_utc_horas
        )
        for idx_ev_e, ev_d in enumerate(eventos_considerados_global):
            c_val = df_tmp_emb["cota_embalse_msnm"].iloc[idx_ev_e] if idx_ev_e < len(df_tmp_emb) else np.nan
            f_ref = df_tmp_emb["fecha_ref_embalse"].iloc[idx_ev_e] if idx_ev_e < len(df_tmp_emb) else pd.NaT
            val_num = float(c_val) if pd.notna(c_val) else np.nan
            ev_d["cota_embalse_msnm"] = val_num
            ev_d["nivel_embalse_m"] = val_num
            ev_d["fecha_ref_embalse"] = f_ref.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(f_ref) else ""

        df_ev_loc = pd.DataFrame([
            {k: v for k, v in ev.items() if k != "carpeta_grupo"}
            for ev in eventos_considerados_global
        ])
        df_ev_loc.to_csv(os.path.join(dir_salida, "05_eventos_considerados_localizaciones.csv"), sep=";", index=False)

    # Para el mapa y el informe PDF oficial, incluir ÚNICAMENTE los eventos aprobados
    eventos_aprobados_global = [e for e in eventos_considerados_global if e.get("aprobado")]

    resumen["parametros"]["archivo_niveles_embalse"] = os.path.basename(ruta_niveles_embalse) if ruta_niveles_embalse else ""

    ruta_fig00_mapa = os.path.join(dir_salida, "fig00_mapa_eventos_considerados.png")
    try:
        _generar_mapa_eventos_considerados(
            ruta_fig00_mapa,
            eventos_aprobados_global,
            estaciones_estructura_todas,
            nombre_estructura=nombre_est_limpio,
        )
    except Exception as exc_mapa:
        print(f"Aviso generando mapa de eventos considerados: {exc_mapa}")
        ruta_fig00_mapa = ""

    ruta_md = os.path.join(dir_salida, "INFORME_ANALISIS_ESTRUCTURAL.md")
    with open(ruta_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lineas_md) + "\n")

    # Generar Informe PDF institucional usando ReportLab + formato() estándar de rsa_pdf_graficos.py
    if callback_progreso:
        callback_progreso(95, "Generando informe PDF institucional (formato RSA, eventos aprobados)...")
    ruta_pdf = ""
    try:
        ruta_pdf = generar_informe_pdf_estructural(
            dir_salida=dir_salida,
            resumen=resumen,
            rutas_figuras=[
                ("Figura 1. Función de Transferencia H(f) y Coherencia Espectral γ²(f)", ruta_fig01),
                ("Figura 2. Amplificación Dinámica Base–Respuesta (PGA y RMS)", ruta_fig02),
                ("Figura 3. Evolución Temporal de f1 y Nivel de Embalse", ruta_fig03),
            ],
            eventos_considerados=eventos_aprobados_global,
            ruta_mapa_eventos=ruta_fig00_mapa,
            estaciones_estructura=estaciones_estructura_todas,
        )
    except Exception as exc_pdf:
        print(f"Aviso generando PDF estructural: {exc_pdf}")
        ruta_pdf = ""

    # Paquete externo opcional: copiar reporte PDF, resultados y extraer .mseed de eventos aprobados
    ruta_paquete_final = ""
    if dir_paquete_externo:
        try:
            import shutil
            os.makedirs(dir_paquete_externo, exist_ok=True)
            if os.path.abspath(dir_paquete_externo) != os.path.abspath(dir_salida):
                # Copiar PDF, informe MD, figuras y tablas principales
                for nom_f in os.listdir(dir_salida):
                    src_f = os.path.join(dir_salida, nom_f)
                    dst_f = os.path.join(dir_paquete_externo, nom_f)
                    if os.path.isfile(src_f):
                        shutil.copy2(src_f, dst_f)
                    elif os.path.isdir(src_f) and not nom_f.startswith("_tmp"):
                        shutil.copytree(src_f, dst_f, dirs_exist_ok=True)
            # Extraer copias de los .mseed originales de todos los eventos aprobados
            dir_ms_ext = os.path.join(dir_paquete_externo, "mseed_eventos_aprobados")
            os.makedirs(dir_ms_ext, exist_ok=True)
            for ev_a in eventos_aprobados_global:
                for clave_r in ("ruta_mseed_base", "ruta_mseed_resp"):
                    src_m = str(ev_a.get(clave_r, "") or "")
                    if src_m and os.path.isfile(src_m):
                        dst_m = os.path.join(dir_ms_ext, os.path.basename(src_m))
                        if not os.path.exists(dst_m):
                            shutil.copy2(src_m, dst_m)
            ruta_paquete_final = dir_paquete_externo
        except Exception as exc_paq:
            print(f"Aviso exportando paquete externo: {exc_paq}")

    if callback_progreso:
        callback_progreso(100, "Análisis dinámico estructural completado.")

    return {
        "resumen": resumen,
        "ruta_json": ruta_json,
        "ruta_md": ruta_md,
        "ruta_pdf": ruta_pdf,
        "ruta_mapa_eventos": ruta_fig00_mapa,
        "dir_salida": dir_salida,
        "dir_paquete_externo": ruta_paquete_final,
    }


def generar_informe_pdf_estructural(
    dir_salida: str,
    resumen: Dict[str, Any],
    rutas_figuras: Optional[List[Tuple[str, str]]] = None,
    nombre_archivo_pdf: str = "INFORME_ANALISIS_ESTRUCTURAL.pdf",
    eventos_considerados: Optional[List[Dict[str, Any]]] = None,
    ruta_mapa_eventos: str = "",
    max_fichas_senales: int = 40,
    estaciones_estructura: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    Genera el informe técnico en PDF del Análisis Dinámico Estructural utilizando
    ReportLab (`reportlab.pdfgen.canvas` + `A4`), siguiendo el estándar gráfico
    institucional de la Red Sísmica del Austro (RSA).
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as rl_canvas

    ruta_pdf = os.path.join(dir_salida, nombre_archivo_pdf)
    ancho_p, alto_p = A4
    margen_x = 42.0
    ancho_util = ancho_p - 2.0 * margen_x

    ruta_datos = Path(__file__).resolve().parent.parent.parent / "datos"
    ruta_logo_png = str(ruta_datos / "logo rsa.png")
    ruta_cabecera_emf = str(ruta_datos / "cabecera.emf")
    ruta_pie_emf = str(ruta_datos / "pie.emf")

    nombre_est = str(resumen.get("nombre_estructura", "") or "").strip() or "Estructura Instrumentada"
    rango = resumen.get("rango_fechas", {})
    periodo_txt = f"{rango.get('inicio', '')} a {rango.get('fin', '')}"
    fecha_gen = str(resumen.get("fecha_generacion", ""))

    c = rl_canvas.Canvas(ruta_pdf, pagesize=A4)
    c.setTitle(f"Informe Análisis Dinámico Estructural — {nombre_est}")
    c.setAuthor("Red Sísmica del Austro (RSA)")

    num_pagina = [1]

    def _dibujar_cabecera_y_pie(titulo_hoja: str = "", subtitulo_hoja: str = ""):
        # Reutilizar el formato institucional oficial de rsa_pdf_graficos.py (cabecera.emf, pie.emf, logoRSA.emf)
        formato_aplicado = False
        try:
            from rsa_pdf_graficos import formato as formato_rsa
            tit_f = titulo_hoja or f"ANÁLISIS DINÁMICO ESTRUCTURAL — {nombre_est.upper()}"
            sub_f = subtitulo_hoja or f"Período (UTC): {periodo_txt}  |  Generado: {fecha_gen}"
            formato_rsa([140, 260, 315, 315], A4, tit_f[:52], sub_f[:88], 0, c)
            formato_aplicado = True
        except Exception:
            formato_aplicado = False

        if not formato_aplicado:
            c.setFillColor(colors.HexColor("#1e3a8a"))
            c.rect(margen_x, alto_p - 58, ancho_util, 36, fill=1, stroke=0)
            if os.path.isfile(ruta_logo_png):
                try:
                    c.drawImage(ruta_logo_png, margen_x + 6, alto_p - 55, width=30, height=30, preserveAspectRatio=True, mask="auto")
                except Exception:
                    pass
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 11)
            c.drawString(margen_x + 44, alto_p - 37, "RED SÍSMICA DEL AUSTRO (RSA) — UNIVERSIDAD DE CUENCA")
            c.setFont("Helvetica", 8.5)
            c.drawString(margen_x + 44, alto_p - 50, f"Análisis Dinámico Estructural — {nombre_est} ({periodo_txt})")

        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica", 7.5)
        c.drawString(margen_x, 18, f"RSA — {nombre_est} | Período: {periodo_txt} | Página {num_pagina[0]}")
        c.setFillColor(colors.black)

    def _nueva_pagina(titulo_hoja: str = "", subtitulo_hoja: str = ""):
        c.showPage()
        num_pagina[0] += 1
        _dibujar_cabecera_y_pie(titulo_hoja, subtitulo_hoja)
        return alto_p - 112.0

    def _dibujar_titulo_seccion(y_act: float, texto: str) -> float:
        if y_act < 95:
            y_act = _nueva_pagina()
        c.setFillColor(colors.HexColor("#eff6ff"))
        c.setStrokeColor(colors.HexColor("#93c5fd"))
        c.setLineWidth(0.5)
        c.rect(margen_x, y_act - 4, ancho_util, 18, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#1e3a8a"))
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(margen_x + 6, y_act + 1, texto)
        c.setFillColor(colors.black)
        return y_act - 18.0

    def _dibujar_tabla(y_act: float, cabeceras: List[str], filas_t: List[List[str]], anchos_col: List[float]) -> float:
        alto_fila = 15.0
        if y_act < 95:
            y_act = _nueva_pagina()

        def _pintar_header(y_h: float) -> float:
            c.setFillColor(colors.HexColor("#1e3a8a"))
            c.rect(margen_x, y_h - alto_fila + 3, ancho_util, alto_fila, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 7.5)
            x_c = margen_x
            for tit, w_c in zip(cabeceras, anchos_col):
                c.drawString(x_c + 3, y_h - 8, str(tit)[:28])
                x_c += w_c
            c.setFillColor(colors.black)
            return y_h - alto_fila

        y_act = _pintar_header(y_act)
        c.setFont("Helvetica", 7.5)
        for idx_f, fila in enumerate(filas_t):
            if y_act < 65:
                y_act = _nueva_pagina()
                y_act = _pintar_header(y_act)
                c.setFont("Helvetica", 7.5)
            if idx_f % 2 == 1:
                c.setFillColor(colors.HexColor("#f8fafc"))
                c.rect(margen_x, y_act - alto_fila + 3, ancho_util, alto_fila, fill=1, stroke=0)
            c.setStrokeColor(colors.HexColor("#e2e8f0"))
            c.setLineWidth(0.35)
            c.line(margen_x, y_act - alto_fila + 3, ancho_p - margen_x, y_act - alto_fila + 3)
            c.setFillColor(colors.HexColor("#0f172a"))
            x_c = margen_x
            for val, w_c in zip(fila, anchos_col):
                txt = str(val)
                max_ch = max(int(w_c / 4.4), 6)
                if len(txt) > max_ch:
                    txt = txt[: max_ch - 1] + "…"
                c.drawString(x_c + 3, y_act - 8, txt)
                x_c += w_c
            y_act -= alto_fila
        return y_act - 8.0

    # --- Página 1: Portada estándar RSA, Metadatos y Tablas ---
    _dibujar_cabecera_y_pie(
        f"ANÁLISIS DINÁMICO ESTRUCTURAL — {nombre_est.upper()}",
        f"Período (UTC): {periodo_txt}  |  Generado: {fecha_gen}",
    )
    y = alto_p - 112.0

    # Bloque de parámetros
    p = resumen.get("parametros", {})
    y = _dibujar_titulo_seccion(y, "1. Parámetros de Procesamiento y Control de Calidad")
    c.setFont("Helvetica", 8.5)
    c.setFillColor(colors.HexColor("#1e293b"))
    off_h = float(p.get("offset_embalse_utc_horas", -5.0) or 0.0)
    signo_h = "+" if off_h >= 0 else ""
    arch_emb = str(p.get("archivo_niveles_embalse", "") or "").strip()
    if arch_emb:
        txt_emb_p = f"• Nivel de embalse: {arch_emb}   |   Ajuste horario aplicado: UTC{signo_h}{off_h:.1f} h (eventos UTC → hora embalse)"
    else:
        txt_emb_p = f"• Nivel de embalse: No especificado   |   Referencia horaria configurada: UTC{signo_h}{off_h:.1f} h"
    modo_ejes_p = str(p.get("modo_ejes", "locales")).strip().lower()
    conv_ejes_p = str(p.get("convencion_ejes", "Ejes locales Radial/Tangencial (0°)"))
    angs_p = p.get("angulos_por_estacion_deg", {}) or {}
    angs_txt = ", ".join(f"{k}={float(v):+.2f}°" for k, v in sorted(angs_p.items())) if angs_p else "0.00°"
    lineas_p = [
        f"• Base de datos RSA: {resumen.get('directorio_bd', '')}",
        f"• Banda pasa-banda (Butterworth 4, sin desfase): {p.get('freqmin_hz', 0.5)} – {p.get('freqmax_hz', 25.0)} Hz   |   Top N SAP2000 = {p.get('top_n_sap2000', 10)}",
        f"• Convención de ejes ({modo_ejes_p.upper()}): {conv_ejes_p}",
        f"• Ángulos a ejes globales por estación: {angs_txt}",
        f"• Umbrales de calidad: SNR mín = {p.get('snr_min', 5.0)}   |   Coherencia γ² mín = {p.get('coherencia_min', 0.70)}",
        txt_emb_p,
        "• Criterio de amplificación y H(f): exclusivamente eventos con al menos 2 estaciones (BASE + RESPUESTA) del mismo sistema.",
    ]
    for lp in lineas_p:
        c.drawString(margen_x + 4, y, lp[:112])
        y -= 12.5
    y -= 6.0

    # Tabla 1: Resumen por Sistema / Grupo
    y = _dibujar_titulo_seccion(y, "2. Resumen por Sistema Instrumental / Grupo")
    grupos_d = resumen.get("grupos", {})
    filas_g = []
    for g_n, rg in grupos_d.items():
        filas_g.append([
            g_n,
            rg.get("estacion_base", ""),
            ", ".join(rg.get("estaciones_respuesta", [])),
            str(rg.get("total_eventos_evaluados", 0)),
            str(rg.get("total_pares_aprobados", 0)),
            str(len(rg.get("eventos_exportados_sap2000", []))),
        ])
    if filas_g:
        y = _dibujar_tabla(
            y,
            ["Sistema", "Base", "Estaciones Respuesta", "Ev. ≥2 est.", "Pares SNR", "SAP2000"],
            filas_g,
            [92, 52, 172, 68, 68, 59],
        )
    else:
        c.setFont("Helvetica-Oblique", 8.5)
        c.drawString(margen_x + 4, y, "No se registraron grupos válidos en esta corrida.")
        y -= 16.0

    # Tabla 2: Frecuencias Modales y Amortiguamiento
    y = _dibujar_titulo_seccion(y, "3. Frecuencias Modales Identificadas y Amortiguamiento (ζ₁)")
    modales = resumen.get("frecuencias_modales", [])
    filas_m = []
    for fm in modales:
        z_val = fm.get("amortiguamiento_zeta", np.nan)
        z_txt = f"{float(z_val) * 100:.2f} %" if z_val is not None and pd.notna(z_val) else "—"
        filas_m.append([
            fm.get("grupo", ""),
            f"{fm.get('est_respuesta', '')}/{fm.get('est_base', '')}",
            fm.get("componente", ""),
            fm.get("modo", ""),
            f"{float(fm.get('frecuencia_hz', 0.0)):.3f}",
            f"{float(fm.get('H_mediana', 0.0)):.2f}",
            z_txt,
            str(fm.get("n_eventos", 0)),
        ])
    if filas_m:
        y = _dibujar_tabla(
            y,
            ["Sistema", "Resp/Base", "Componente", "Modo", "f (Hz)", "H(f) med", "ζ₁", "N ev."],
            filas_m,
            [82, 74, 72, 40, 58, 62, 65, 58],
        )
    else:
        c.setFont("Helvetica-Oblique", 8.5)
        c.drawString(margen_x + 4, y, "No se identificaron picos modales con los umbrales actuales.")
        y -= 16.0

    # --- Sección 4: Mapa de Eventos Considerados ---
    if ruta_mapa_eventos and os.path.isfile(ruta_mapa_eventos):
        y = _nueva_pagina()
        y = _dibujar_titulo_seccion(y, "4. Mapa de Eventos Sísmicos Considerados")
        try:
            img_m = ImageReader(ruta_mapa_eventos)
            iw, ih = img_m.getSize()
            max_w = ancho_util
            max_h = 460.0
            escala = min(max_w / max(iw, 1), max_h / max(ih, 1))
            w_dib, h_dib = iw * escala, ih * escala
            x_dib = margen_x + (ancho_util - w_dib) / 2.0
            c.drawImage(img_m, x_dib, y - h_dib - 6.0, width=w_dib, height=h_dib, preserveAspectRatio=True)
            y -= (h_dib + 20.0)
        except Exception:
            pass

    # --- Sección 5: Catálogo de Eventos Aprobados y Localizaciones (solo aprobados, formato RSA) ---
    evs_lista = [e for e in (eventos_considerados or []) if e.get("aprobado", True)]
    if evs_lista:
        if y < 220:
            y = _nueva_pagina("CATÁLOGO DE EVENTOS APROBADOS", f"{nombre_est} | {periodo_txt}")
        tiene_embalse_evs = any(pd.notna(ev.get("cota_embalse_msnm")) for ev in evs_lista)
        suf_emb_tit = f" — Nivel de Embalse (UTC{signo_h}{off_h:.1f} h)" if tiene_embalse_evs else ""
        y = _dibujar_titulo_seccion(y, f"5. Catálogo de Eventos Aprobados y Localizaciones ({len(evs_lista)} registros){suf_emb_tit}")
        filas_ev_pdf = []
        for idx_e, ev in enumerate(evs_lista, start=1):
            f_utc = str(ev.get("fecha_utc", ""))
            fecha_s = f_utc[:10]
            hora_s = f_utc[11:19] if len(f_utc) >= 19 else ""
            lat_s = f"{float(ev['latitud']):.3f}" if pd.notna(ev.get("latitud")) else "—"
            lon_s = f"{float(ev['longitud']):.3f}" if pd.notna(ev.get("longitud")) else "—"
            prof_s = f"{float(ev['profundidad_km']):.1f}" if pd.notna(ev.get("profundidad_km")) else "—"
            mag_s = f"{float(ev['magnitud']):.1f}" if pd.notna(ev.get("magnitud")) else "—"
            dist_s = f"{float(ev['distancia_km']):.0f}" if pd.notna(ev.get("distancia_km")) else "—"
            emb_s = f"{float(ev['cota_embalse_msnm']):.1f}" if pd.notna(ev.get("cota_embalse_msnm")) else "—"
            ap_r_s = f"{float(ev['amp_pga_rad']):.2f}" if pd.notna(ev.get("amp_pga_rad")) else "—"
            f1_s = f"{float(ev['f1_radial_hz']):.2f}" if pd.notna(ev.get("f1_radial_hz")) else "—"
            lug_s = str(ev.get("lugar", "") or "").strip() or "Sin localizar"
            if tiene_embalse_evs:
                filas_ev_pdf.append([
                    str(idx_e), fecha_s, hora_s,
                    f"{ev.get('est_respuesta', '')}/{ev.get('est_base', '')}",
                    lat_s, lon_s, prof_s, mag_s, dist_s, emb_s, ap_r_s, f1_s, lug_s,
                ])
            else:
                filas_ev_pdf.append([
                    str(idx_e), fecha_s, hora_s,
                    f"{ev.get('est_respuesta', '')}/{ev.get('est_base', '')}",
                    lat_s, lon_s, prof_s, mag_s, dist_s, ap_r_s, f1_s, lug_s,
                ])
        if tiene_embalse_evs:
            y = _dibujar_tabla(
                y,
                ["#", "Fecha", "Hora UTC", "Par", "Lat", "Lon", "Z", "M", "Dist", "Emb(m)", "AmpR", "f1", "Ubicación"],
                filas_ev_pdf,
                [16, 46, 40, 44, 32, 36, 22, 20, 24, 34, 28, 26, 143],
            )
        else:
            y = _dibujar_tabla(
                y,
                ["#", "Fecha", "Hora UTC", "Par", "Lat", "Lon", "Z", "M", "Dist", "AmpR", "f1", "Ubicación"],
                filas_ev_pdf,
                [18, 48, 42, 48, 34, 38, 24, 22, 26, 30, 28, 153],
            )

    # --- Sección 6: Gráficas de Resultados Dinámicos Globales ---
    figs_validas = [(tit, r) for (tit, r) in (rutas_figuras or []) if r and os.path.isfile(r)]
    if figs_validas:
        y = _nueva_pagina()
        y = _dibujar_titulo_seccion(y, "6. Gráficas de Resultados Dinámicos Globales")
        espacio_por_fig = 310.0
        for tit_fig, ruta_img in figs_validas:
            if y - espacio_por_fig < 52:
                y = _nueva_pagina()
            c.setFont("Helvetica-Bold", 9.0)
            c.setFillColor(colors.HexColor("#1e3a8a"))
            c.drawString(margen_x + 2, y, tit_fig)
            y -= 10.0
            try:
                img_r = ImageReader(ruta_img)
                iw, ih = img_r.getSize()
                max_w = ancho_util
                max_h = 275.0
                escala = min(max_w / max(iw, 1), max_h / max(ih, 1))
                w_dib, h_dib = iw * escala, ih * escala
                x_dib = margen_x + (ancho_util - w_dib) / 2.0
                c.drawImage(img_r, x_dib, y - h_dib, width=w_dib, height=h_dib, preserveAspectRatio=True)
                y -= (h_dib + 22.0)
            except Exception as exc_img:
                c.setFont("Helvetica-Oblique", 8.0)
                c.setFillColor(colors.red)
                c.drawString(margen_x + 4, y - 12, f"No se pudo incrustar imagen ({exc_img})")
                y -= 26.0

    # --- Sección 7: Fichas Individuales por Evento Aprobado (1 hoja Mapa/Ubicación/Embalse + 1..N hojas Señales por Componente) ---
    evs_senales = [e for e in evs_lista if e.get("aprobado", True)]
    if evs_senales:
        # Agrupar por (grupo, evento_id) para soportar 2 a 15+ estaciones en un mismo evento sin duplicar la hoja del mapa
        grupos_ev: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        for ev in evs_senales:
            clave_ev = (str(ev.get("grupo", "")), str(ev.get("evento_id", "")))
            grupos_ev.setdefault(clave_ev, []).append(ev)

        lista_evs_agrup = list(grupos_ev.items())
        total_evs_u = len(lista_evs_agrup)
        if total_evs_u > max_fichas_senales:
            lista_evs_agrup.sort(
                key=lambda kv: (
                    max((float(x["coherencia_media"]) for x in kv[1] if pd.notna(x.get("coherencia_media"))), default=0.0),
                    max((float(x["pga_resp_radial"]) for x in kv[1] if pd.notna(x.get("pga_resp_radial"))), default=0.0),
                ),
                reverse=True,
            )
            lista_evs_agrup = lista_evs_agrup[:max_fichas_senales]
            lista_evs_agrup.sort(key=lambda kv: (kv[1][0].get("fecha_utc", ""), kv[0][0]))

        fmin_pdf = float(p.get("freqmin_hz", 0.5) or 0.5)
        fmax_pdf = float(p.get("freqmax_hz", 25.0) or 25.0)
        az_pdf = float(p.get("azimut_radial_deg", 0.0) or 0.0)
        ests_map = list(estaciones_estructura or [])
        dir_tmp_figs = os.path.join(dir_salida, "_tmp_fichas_senales_pdf")
        os.makedirs(dir_tmp_figs, exist_ok=True)
        try:
            for idx_u, ((g_nom_u, ev_id_u), lista_r_ev) in enumerate(lista_evs_agrup, start=1):
                ev0 = lista_r_ev[0]
                f_utc_s = str(ev0.get("fecha_utc", ""))
                f_ref_emb = str(ev0.get("fecha_ref_embalse", "") or "")
                cota_emb = ev0.get("cota_embalse_msnm", np.nan)

                # A) HOJA DE MAPA, UBICACIÓN Y NIVEL DE EMBALSE DEL EVENTO (formato convencional RSA)
                y = _nueva_pagina(
                    f"EVENTO APROBADO #{idx_u} — {ev_id_u}",
                    f"{nombre_est} | Sistema: {g_nom_u} | Fecha UTC: {f_utc_s}",
                )

                # Bloque 1: Datos de Localización Hipocentral + Cuadro destacado de Nivel de Embalse
                y = _dibujar_titulo_seccion(y, f"Ubicación del Evento #{idx_u} ({ev_id_u}) y Nivel de Embalse")
                lat_s = f"{float(ev0['latitud']):.4f}°" if pd.notna(ev0.get("latitud")) else "Sin localizar"
                lon_s = f"{float(ev0['longitud']):.4f}°" if pd.notna(ev0.get("longitud")) else "Sin localizar"
                prof_s = f"{float(ev0['profundidad_km']):.1f} km" if pd.notna(ev0.get("profundidad_km")) else "—"
                mag_s = f"{float(ev0['magnitud']):.2f} {ev0.get('unidad_mag', '')}".strip() if pd.notna(ev0.get("magnitud")) else "—"
                rms_s = f"{float(ev0['rms']):.2f} s" if pd.notna(ev0.get("rms")) else "—"
                dist_s = f"{float(ev0['distancia_km']):.1f} km" if pd.notna(ev0.get("distancia_km")) else "—"
                dhip_s = f"{float(ev0['distancia_hipocentral_km']):.1f} km" if pd.notna(ev0.get("distancia_hipocentral_km")) else "—"
                baz_s = f"{float(ev0['back_azimuth_deg']):.1f}°" if pd.notna(ev0.get("back_azimuth_deg")) else "—"
                inc_s = f"{float(ev0['angulo_incidencia_radial_deg']):+.1f}°" if pd.notna(ev0.get("angulo_incidencia_radial_deg")) else "—"
                fuente_s = str(ev0.get("fuente", "") or "RSA")
                lugar_s = str(ev0.get("lugar", "") or "Sin ubicación registrada en catálogo")

                c.setFont("Helvetica", 8.3)
                c.setFillColor(colors.HexColor("#0f172a"))
                datos_loc_izq = [
                    f"Fecha / Hora UTC:  {f_utc_s}",
                    f"Lat / Lon:  {lat_s}  |  {lon_s}   |   Z: {prof_s}   |   M: {mag_s}",
                    f"Dist. Epi / Hip:  {dist_s} / {dhip_s}   |   Back-Azimuth: {baz_s}   |   Inc. Radial: {inc_s}",
                    f"Fuente:  {fuente_s}   |   RMS:  {rms_s}",
                    f"Ubicación:  {lugar_s[:78]}",
                ]
                y_ini_loc = y
                for ln_l in datos_loc_izq:
                    c.drawString(margen_x + 4, y, ln_l)
                    y -= 12.5

                # Cuadro destacado a la derecha para el Nivel de Embalse con ajuste horario (exclusivo de este informe)
                w_box = 165.0
                h_box = 56.0
                x_box = ancho_p - margen_x - w_box
                y_box = y_ini_loc - h_box + 8.0
                c.setFillColor(colors.HexColor("#ecfeff"))
                c.setStrokeColor(colors.HexColor("#0891b2"))
                c.setLineWidth(0.9)
                c.roundRect(x_box, y_box, w_box, h_box, 4, fill=1, stroke=1)
                c.setFillColor(colors.HexColor("#155e75"))
                c.setFont("Helvetica-Bold", 8.0)
                c.drawString(x_box + 6, y_box + h_box - 13, "NIVEL DE EMBALSE (AJUSTADO)")
                c.setFillColor(colors.HexColor("#0f172a"))
                if pd.notna(cota_emb):
                    unid_emb = "m s.n.m." if float(cota_emb) >= 500.0 else "m (nivel agua)"
                    c.setFont("Helvetica-Bold", 11.0)
                    c.drawString(x_box + 6, y_box + h_box - 29, f"{float(cota_emb):.2f} {unid_emb}")
                    c.setFont("Helvetica", 7.2)
                    c.drawString(x_box + 6, y_box + 14, f"Hora ref. (UTC{signo_h}{off_h:.1f}h):")
                    c.drawString(x_box + 6, y_box + 5, f"{f_ref_emb or 'Ajuste diario'}")
                else:
                    c.setFont("Helvetica-Oblique", 8.0)
                    c.drawString(x_box + 6, y_box + h_box - 30, "Sin dato de cota")
                    c.setFont("Helvetica", 7.0)
                    c.drawString(x_box + 6, y_box + 10, f"Ref. horaria: UTC{signo_h}{off_h:.1f} h")
                c.setFillColor(colors.black)
                y = min(y, y_box - 8.0)

                # Bloque 2: Mapa de Ubicación del Evento
                ruta_tmp_mapa = os.path.join(dir_tmp_figs, f"mapa_{idx_u:04d}.png")
                if _generar_mapa_evento_individual(ruta_tmp_mapa, ev0, ests_map, nombre_estructura=nombre_est):
                    try:
                        img_m_ev = ImageReader(ruta_tmp_mapa)
                        iw, ih = img_m_ev.getSize()
                        max_h_m = 335.0
                        esc_m = min(ancho_util / max(iw, 1), max_h_m / max(ih, 1))
                        wm, hm = iw * esc_m, ih * esc_m
                        xm = margen_x + (ancho_util - wm) / 2.0
                        c.drawImage(img_m_ev, xm, y - hm, width=wm, height=hm, preserveAspectRatio=True)
                        y -= (hm + 14.0)
                    except Exception:
                        pass

                # Bloque 3: Tabla de Cálculos Dinámicos propios de este evento (todas las estaciones de respuesta del grupo)
                y = _dibujar_titulo_seccion(y, f"Resultados Dinámicos del Evento — Sistema {g_nom_u} (BASE: {ev0.get('est_base', '')})")
                filas_calc_ev = []
                for er in lista_r_ev:
                    ap_r = f"{float(er['amp_pga_rad']):.2f}" if pd.notna(er.get("amp_pga_rad")) else "—"
                    ap_t = f"{float(er['amp_pga_tan']):.2f}" if pd.notna(er.get("amp_pga_tan")) else "—"
                    ap_v = f"{float(er['amp_pga_ver']):.2f}" if pd.notna(er.get("amp_pga_ver")) else "—"
                    ar_r = f"{float(er['amp_rms_rad']):.2f}" if pd.notna(er.get("amp_rms_rad")) else "—"
                    f1_s = f"{float(er['f1_radial_hz']):.2f}" if pd.notna(er.get("f1_radial_hz")) else "—"
                    snr_s = f"{float(er['snr_min']):.1f}" if pd.notna(er.get("snr_min")) else "—"
                    coh_s = f"{float(er['coherencia_media']):.2f}" if pd.notna(er.get("coherencia_media")) else "—"
                    filas_calc_ev.append([
                        er.get("est_respuesta", ""),
                        ap_r, ap_t, ap_v, ar_r, f1_s, snr_s, coh_s,
                    ])
                y = _dibujar_tabla(
                    y,
                    ["Est. Respuesta", "Amp PGA (R)", "Amp PGA (T)", "Amp PGA (V)", "Amp RMS (R)", "f1 (Hz)", "SNR", "γ²"],
                    filas_calc_ev,
                    [95, 65, 65, 65, 68, 55, 50, 48],
                )

                # B) HOJA(S) DE DESPLIEGUE DE SEÑALES FILTRADAS POR COMPONENTE (BASE SIEMPRE POR ENCIMA)
                hojas_sen = _generar_hojas_senales_evento_multi(
                    dir_tmp_figs, f"ev_{idx_u:04d}", lista_r_ev,
                    freqmin=fmin_pdf, freqmax=fmax_pdf, azimut_radial_deg=az_pdf,
                    max_resp_por_hoja=3,
                    modo_ejes=modo_ejes_p,
                    angulos_por_estacion_deg=angs_p,
                )
                for tit_h, ruta_png_h in hojas_sen:
                    y_s = _nueva_pagina(
                        f"SEÑALES FILTRADAS — EVENTO #{idx_u} ({ev_id_u})",
                        f"{nombre_est} | {g_nom_u} | Filtro {fmin_pdf:.2f}–{fmax_pdf:.1f} Hz | BASE por encima",
                    )
                    try:
                        img_s = ImageReader(ruta_png_h)
                        iw, ih = img_s.getSize()
                        max_h_s = y_s - 48.0
                        esc_s = min(ancho_util / max(iw, 1), max_h_s / max(ih, 1))
                        ws, hs = iw * esc_s, ih * esc_s
                        xs = margen_x + (ancho_util - ws) / 2.0
                        c.drawImage(img_s, xs, y_s - hs, width=ws, height=hs, preserveAspectRatio=True)
                    except Exception:
                        continue
        finally:
            try:
                import shutil
                shutil.rmtree(dir_tmp_figs, ignore_errors=True)
            except Exception:
                pass

    c.save()
    return ruta_pdf


def ejecutar_refinamiento_post_reporte(
    directorio_bd: str,
    fecha_inicio: date,
    fecha_fin: date,
    dir_salida: str,
    config_estaciones: List[Dict[str, Any]],
    eventos_seleccionados: List[Dict[str, Any]],
    modo_ejes: str = "locales",
    freqmin: float = 0.5,
    freqmax: float = 25.0,
    snr_min: float = 5.0,
    coherencia_min: float = 0.70,
    ruta_niveles_embalse: Optional[str] = None,
    offset_embalse_utc_horas: float = -5.0,
    top_n_sap2000: int = 10,
    nombre_estructura: str = "",
    exportar_mseed: bool = False,
    dir_paquete_externo: Optional[str] = None,
    callback_progreso: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """
    Fase de refinamiento post-reporte: recalcula H(f), coherencia, amplificación,
    amortiguamiento ζ1 (media potencia + fallback Lorentziano), gráficas, PDF y
    salidas livianas SAP2000 ÚNICAMENTE sobre los eventos marcados (`incluir=True`)
    y aplicando sus ventanas recortadas `(t_inicio_s, t_fin_s)`, SIN volver a
    escanear `DIA/` ni modificar jamás los archivos fuente.
    """
    incluidos = [ev for ev in eventos_seleccionados if ev.get("incluir", True)]
    if not incluidos:
        raise ValueError("No hay eventos marcados con 'Incluir' para regenerar los reportes.")

    filas_arch = []
    vistos = set()
    ventanas: Dict[Any, Tuple[Optional[float], Optional[float]]] = {}
    for ev in incluidos:
        ev_id = str(ev.get("evento_id", "")).strip()
        f_utc = str(ev.get("fecha_utc", "")).strip()
        g_nom = str(ev.get("grupo", "")).strip()
        cod_b = str(ev.get("est_base", "")).strip().upper()
        cod_r = str(ev.get("est_respuesta", "")).strip().upper()
        rb = str(ev.get("ruta_mseed_base", "") or "").strip()
        rr = str(ev.get("ruta_mseed_resp", "") or "").strip()
        for cod, ruta in ((cod_b, rb), (cod_r, rr)):
            if cod and ruta and os.path.isfile(ruta):
                clave = (ev_id, cod)
                if clave not in vistos:
                    vistos.add(clave)
                    filas_arch.append({
                        "evento_id": ev_id,
                        "fecha_utc": f_utc,
                        "estacion": cod,
                        "aportante": True,
                        "archivo_mseed": os.path.basename(ruta),
                        "ruta_mseed": ruta,
                    })
        ti = ev.get("t_inicio_s", np.nan)
        tf = ev.get("t_fin_s", np.nan)
        ti_val = float(ti) if (ti is not None and pd.notna(ti) and np.isfinite(float(ti))) else None
        tf_val = float(tf) if (tf is not None and pd.notna(tf) and np.isfinite(float(tf))) else None
        if ti_val is not None or tf_val is not None:
            ventanas[(g_nom, ev_id, cod_r)] = (ti_val, tf_val)

    if not filas_arch:
        raise ValueError(
            "Los eventos marcados no tienen rutas `.mseed` accesibles en disco. "
            "Verifique que la base de datos activa sea accesible en modo lectura."
        )

    df_pre = pd.DataFrame(filas_arch)
    return ejecutar_analisis_estructural(
        directorio_bd=directorio_bd,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        dir_salida=dir_salida,
        config_estaciones=config_estaciones,
        azimut_radial_deg=0.0,
        freqmin=freqmin,
        freqmax=freqmax,
        snr_min=snr_min,
        coherencia_min=coherencia_min,
        ruta_niveles_embalse=ruta_niveles_embalse,
        offset_embalse_utc_horas=offset_embalse_utc_horas,
        top_n_sap2000=top_n_sap2000,
        callback_progreso=callback_progreso,
        nombre_estructura=nombre_estructura,
        solo_aportantes=True,
        incluir_frec_monoestacion=False,
        exportar_mseed=exportar_mseed,
        dir_paquete_externo=dir_paquete_externo,
        modo_ejes=modo_ejes,
        df_arch_preescaneado=df_pre,
        ventanas_eventos=ventanas,
    )


def _construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Análisis Dinámico Estructural Multi-Estación (SHM / SAP2000) — RSA")
    p.add_argument("--directorio_bd", required=True, help="Raíz de la BD activa RSA (que contiene DIA/).")
    p.add_argument("--fecha_inicio", required=True, help="Fecha inicio YYYY-MM-DD.")
    p.add_argument("--fecha_fin", required=True, help="Fecha fin YYYY-MM-DD.")
    p.add_argument("--salida", required=True, help="Carpeta de salida para resultados e insumos SAP2000.")
    p.add_argument("--config_estaciones", default=None, help="JSON opcional con lista de estaciones/grupos/roles/angulo_a_global_deg.")
    p.add_argument("--modo_ejes", choices=["locales", "globales"], default="locales", help="locales: Radial/Tangencial (0°); globales: rota cada estación con su angulo_a_global_deg hacia (X,Y) SAP2000.")
    p.add_argument("--azimut_radial_deg", type=float, default=0.0, help="(Legado) Rotación global opcional en modo locales.")
    p.add_argument("--freqmin", type=float, default=0.5)
    p.add_argument("--freqmax", type=float, default=25.0)
    p.add_argument("--snr_min", type=float, default=5.0)
    p.add_argument("--coherencia_min", type=float, default=0.70)
    p.add_argument("--niveles_embalse", default=None)
    p.add_argument("--offset_embalse_utc_horas", type=float, default=-5.0)
    p.add_argument("--top_n", type=int, default=10)
    return p


if __name__ == "__main__":
    args = _construir_parser().parse_args()
    cat = cargar_catalogo_estaciones()
    if args.config_estaciones and os.path.exists(args.config_estaciones):
        with open(args.config_estaciones, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        est_cfg = cfg.get("estaciones", cfg) if isinstance(cfg, dict) else cfg
    else:
        est_cfg = configuracion_chanlud_separada_por_defecto(cat)

    res = ejecutar_analisis_estructural(
        directorio_bd=args.directorio_bd,
        fecha_inicio=date.fromisoformat(args.fecha_inicio),
        fecha_fin=date.fromisoformat(args.fecha_fin),
        dir_salida=args.salida,
        config_estaciones=est_cfg,
        azimut_radial_deg=args.azimut_radial_deg,
        freqmin=args.freqmin,
        freqmax=args.freqmax,
        snr_min=args.snr_min,
        coherencia_min=args.coherencia_min,
        ruta_niveles_embalse=args.niveles_embalse,
        offset_embalse_utc_horas=args.offset_embalse_utc_horas,
        top_n_sap2000=args.top_n,
        modo_ejes=args.modo_ejes,
        callback_progreso=lambda pct, msg: print(f"[{pct:3d}%] {msg}"),
    )
    print("\nAnálisis finalizado. Salida:", res["dir_salida"])
