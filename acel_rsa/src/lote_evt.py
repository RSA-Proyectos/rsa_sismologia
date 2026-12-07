# -*- coding: utf-8 -*-
"""
Procesamiento en lote de archivos .EVT, catalogación automática y renombrado.

Replica en Python puro (sin depender de KW2ASC32.exe ni KWPHF32.exe):
- ProcesaAcel.m / Read_Data_File_evt.m -> procesar_lote_evt
- ref_id_estacion_evt.m                -> generar_diccionario_estaciones
- RenombrarEVT.m                       -> renombrar_archivos_evt
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
import pandas as pd

from motores.rsa_kinemetrics_evt import GRAVEDAD_CUENCA_GAL, RegistroEVT, leer_evt


@dataclass
class FilaEventoProcesado:
    """Resumen de un archivo .EVT procesado en lote."""
    archivo: str
    ruta_completa: str
    station_id: str
    numero_serie: int
    instrumento: str
    comentario: str
    fecha_inicio: str
    fecha_disparo: str
    frecuencia_hz: float
    duracion_s: float
    canales: str
    pga_max_gal: float
    canal_pga_max: str
    latitud: float
    longitud: float
    elevacion_m: float
    evento_catalogo_match: str = ""
    magnitud_catalogo: Optional[float] = None
    diferencia_tiempo_s: Optional[float] = None


def cargar_catalogo_rsa(ruta_catalogo: str | Path) -> pd.DataFrame:
    """Carga el archivo CatalogosRSA.xlsx o un CSV equivalente de catálogo sísmico."""
    ruta = Path(ruta_catalogo)
    if not ruta.is_file():
        return pd.DataFrame()
    if ruta.suffix.lower() == ".csv":
        return pd.read_csv(ruta, encoding="latin-1")
    return pd.read_excel(ruta)


def _extraer_timestamps_catalogo(df_cat: pd.DataFrame) -> List[Tuple[datetime, str, Optional[float]]]:
    """Extrae tuplas (fecha_hora, etiqueta_evento, magnitud) vectorizado desde CatalogosRSA.xlsx."""
    if df_cat is None or df_cat.empty:
        return []

    cols_lower = {str(c).lower().strip(): c for c in df_cat.columns}
    col_fecha = next((cols_lower[k] for k in cols_lower if "fecha" in k or "date" in k or "time" in k), None)
    col_hora = next((cols_lower[k] for k in cols_lower if "hora" in k or "hour" in k), None)
    col_mag = next((cols_lower[k] for k in cols_lower if "mag" in k or "ml" in k or "mw" in k), None)
    col_id = next((cols_lower[k] for k in cols_lower if "id" in k or "evento" in k or "codigo" in k), None)

    if not col_fecha:
        return []

    if col_hora and col_hora != col_fecha:
        serie_txt = df_cat[col_fecha].astype(str).str.strip() + " " + df_cat[col_hora].astype(str).str.strip()
        fechas = pd.to_datetime(serie_txt, errors="coerce")
    else:
        fechas = pd.to_datetime(df_cat[col_fecha], errors="coerce")

    validos = fechas.notna()
    if not validos.any():
        return []

    fechas_ok = fechas[validos]
    if col_id:
        ids_ok = df_cat.loc[validos, col_id].fillna("").astype(str).tolist()
    else:
        ids_ok = [f"CAT-{i + 1}" for i in fechas_ok.index]

    if col_mag:
        mags_ok = pd.to_numeric(df_cat.loc[validos, col_mag], errors="coerce").tolist()
    else:
        mags_ok = [None] * len(ids_ok)

    registros: List[Tuple[datetime, str, Optional[float]]] = []
    for dt_val, etq, mag in zip(fechas_ok.dt.to_pydatetime(), ids_ok, mags_ok):
        mag_clean = None if (mag is None or pd.isna(mag)) else float(mag)
        registros.append((dt_val, etq, mag_clean))
    return registros


def _buscar_en_catalogo(
    dt_evt: datetime,
    eventos_cat: List[Tuple[datetime, str, Optional[float]]],
    tolerancia_seg: float = 120.0,
) -> Tuple[str, Optional[float], Optional[float]]:
    """Busca el evento del catálogo más cercano en tiempo dentro de tolerancia_seg."""
    mejor_diff = float("inf")
    mejor_etq = ""
    mejor_mag = None
    for dt_c, etq, mag in eventos_cat:
        diff = abs((dt_evt - dt_c).total_seconds())
        if diff < mejor_diff:
            mejor_diff = diff
            mejor_etq = etq
            mejor_mag = mag
    if mejor_diff <= tolerancia_seg:
        return mejor_etq, mejor_mag, round(mejor_diff, 2)
    return "", None, None


def procesar_lote_evt(
    directorio_raiz: str | Path,
    archivo_excel_salida: Optional[str | Path] = None,
    ruta_catalogo_rsa: Optional[str | Path] = None,
    tolerancia_catalogo_seg: float = 120.0,
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
    callback_progreso: Optional[Callable[[int, int, str], None]] = None,
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Escanea recursivamente un directorio buscando archivos .EVT, lee cada uno
    en Python puro (sin .EXE), calcula el PGA máximo en gales y opcionalmente
    cruza contra CatalogosRSA.xlsx y guarda EventosProcesados.xlsx.
    """
    raiz = Path(directorio_raiz)
    if not raiz.is_dir():
        raise NotADirectoryError(f"Directorio no válido: {raiz}")

    archivos_evt = sorted(
        p for p in raiz.rglob("*")
        if p.is_file() and p.suffix.lower() == ".evt"
    )

    eventos_cat = []
    if ruta_catalogo_rsa:
        df_cat = cargar_catalogo_rsa(ruta_catalogo_rsa)
        eventos_cat = _extraer_timestamps_catalogo(df_cat)

    filas: List[Dict[str, object]] = []
    errores: List[str] = []
    total = len(archivos_evt)

    for idx, ruta_evt in enumerate(archivos_evt, start=1):
        if callback_progreso:
            callback_progreso(idx, total, ruta_evt.name)
        try:
            reg: RegistroEVT = leer_evt(ruta_evt)
            pga_max = 0.0
            ch_max = ""
            for num_ch, ch in reg.canales.items():
                gales = ch.obtener_gales(bits_ad=reg.bits_ad, gravedad_gal=gravedad_gal)
                if gales.size:
                    gales_sin_media = gales - float(gales.mean())
                    pico = float(abs(gales_sin_media).max())
                    if pico >= pga_max:
                        pga_max = pico
                        ch_max = f"Ch{num_ch} ({ch.chan_id})"

            etq_cat, mag_cat, diff_cat = ("", None, None)
            if eventos_cat:
                etq_cat, mag_cat, diff_cat = _buscar_en_catalogo(
                    reg.tiempo_disparo, eventos_cat, tolerancia_seg=tolerancia_catalogo_seg
                )

            fila = FilaEventoProcesado(
                archivo=ruta_evt.name,
                ruta_completa=str(ruta_evt),
                station_id=reg.station_id,
                numero_serie=reg.numero_serie,
                instrumento=reg.instrumento,
                comentario=reg.comentario,
                fecha_inicio=reg.tiempo_inicio.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                fecha_disparo=reg.tiempo_disparo.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                frecuencia_hz=reg.frecuencia_muestreo,
                duracion_s=round(reg.duracion_seg, 3),
                canales=",".join(str(c) for c in reg.canales_seleccionados),
                pga_max_gal=round(pga_max, 5),
                canal_pga_max=ch_max,
                latitud=round(reg.latitud, 6),
                longitud=round(reg.longitud, 6),
                elevacion_m=round(reg.elevacion_m, 1),
                evento_catalogo_match=etq_cat,
                magnitud_catalogo=mag_cat,
                diferencia_tiempo_s=diff_cat,
            )
            filas.append(fila.__dict__)
        except Exception as exc:
            errores.append(f"{ruta_evt.name}: {exc}")

    df = pd.DataFrame(filas)
    if archivo_excel_salida and not df.empty:
        ruta_out = Path(archivo_excel_salida)
        ruta_out.parent.mkdir(parents=True, exist_ok=True)
        if ruta_out.suffix.lower() == ".xlsx":
            df.to_excel(ruta_out, index=False, sheet_name="EventosProcesados")
        else:
            df.to_csv(ruta_out, index=False, encoding="utf-8")

    return df, errores


def generar_diccionario_estaciones(
    directorio_raiz: str | Path,
    archivo_salida: Optional[str | Path] = None,
) -> pd.DataFrame:
    """
    Equivalente a ref_id_estacion_evt.m: construye el inventario de estaciones
    (S/N, instrumento, Station ID, comentario, coordenadas) a partir de los
    archivos .EVT y lo exporta en formato estándar CSV (UTF-8).
    """
    df, _ = procesar_lote_evt(directorio_raiz)
    if df.empty:
        return df

    cols = [
        "station_id",
        "numero_serie",
        "instrumento",
        "comentario",
        "latitud",
        "longitud",
        "elevacion_m",
    ]
    df_dic = df[cols].drop_duplicates().reset_index(drop=True)
    if archivo_salida:
        ruta_out = Path(archivo_salida)
        ruta_out.parent.mkdir(parents=True, exist_ok=True)
        if ruta_out.suffix.lower() == ".xlsx":
            df_dic.to_excel(ruta_out, index=False, sheet_name="Estaciones")
        else:
            df_dic.to_csv(ruta_out, index=False, encoding="utf-8")
    return df_dic


def renombrar_archivos_evt(
    directorio_raiz: str | Path,
    ejecutar: bool = False,
) -> List[Tuple[Path, Path]]:
    """
    Equivalente a RenombrarEVT.m: propone (o aplica si ejecutar=True) el
    renombrado estandarizado <STN>_<YYYYMMDD_HHMMSS>.EVT leyendo la cabecera
    binaria real de cada archivo .EVT.
    """
    raiz = Path(directorio_raiz)
    plan: List[Tuple[Path, Path]] = []
    for ruta_evt in sorted(p for p in raiz.rglob("*") if p.is_file() and p.suffix.lower() == ".evt"):
        try:
            reg = leer_evt(ruta_evt)
            stn = (reg.station_id or "SIN_STN").strip().replace(" ", "_")
            ts = reg.tiempo_inicio.strftime("%Y%m%d_%H%M%S")
            nuevo_nombre = f"{stn}_{ts}.EVT"
            destino = ruta_evt.with_name(nuevo_nombre)
            if destino != ruta_evt:
                plan.append((ruta_evt, destino))
                if ejecutar and not destino.exists():
                    ruta_evt.rename(destino)
        except Exception:
            continue
    return plan
