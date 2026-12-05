# -*- coding: utf-8 -*-
"""
Migrador Independiente de Datos Históricos RSA (1995–2000) -> Formato Moderno DIA (4D).

Ubicado fuera de `procesamiento/` (`historico_rsa/`) y reutilizando directamente las
librerías consolidadas de `procesamiento/src/librerias/`:
  - metodos_gestion (obtener_directorios, parametros_estaciones)
  - rsa_io (escritura_archivo, lectura_archivo)
  - rsa_procesamiento (reconstruir_eventos_dia)

Formatos soportados (leyendo archivos sueltos y `.ZIP` en memoria sin modificar `Z:`):
  1. `.WVA` + `.IXA` (1995–1998): IASPEI / MDETECT (cabecera 512 B, int16 multiplexado).
  2. `.DMX` / `.WVS` (1998–2000): PC-SUDS v6 (`S6`, estructuras `DESCRIPTRACE`).
  3. `.sis` (1998–2000): Proceso V1 (7 canales, 64 Hz) y Proceso V2 (16 canales, 64 Hz).
  4. `.L`, `.P`, `.S`, `.RSA`, `Phase*` (1995–2000): localizaciones FASTHYPO / HYPO71.

Seguridad:
  - Candado duro que prohíbe escribir sobre `C:\\DIA` principal o sobre el origen `Z:\\DATA-RSA`.
  - Ventana emergente obligatoria de autorización antes de escribir cualquier archivo.
"""

import os
import re
import shutil
import struct
import sys
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from obspy import Stream, Trace, UTCDateTime
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


# ---------------------------------------------------------------------------
# Conexión directa a las librerías existentes de procesamiento/src/librerias
# ---------------------------------------------------------------------------
RUTA_ESTE = Path(__file__).resolve()
RUTA_PROCESAMIENTO = RUTA_ESTE.parent.parent
RUTA_PROC_LIBS = str(RUTA_PROCESAMIENTO / "src" / "librerias")
RUTA_PROC_DATOS = str(RUTA_PROCESAMIENTO / "datos")

if RUTA_PROC_LIBS not in sys.path:
    sys.path.insert(0, RUTA_PROC_LIBS)

from metodos_gestion import obtener_directorios, parametros_estaciones
from rsa_io import escritura_archivo, lectura_archivo
from rsa_procesamiento import reconstruir_eventos_dia

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    from metodos_gis_rsa import ubicacion as _ubicacion_gis
except Exception:
    _ubicacion_gis = None

import xml.etree.ElementTree as ET


MARCA_TRAMA_SIS = b"\x02\x20\x02\x00\x40\x00"

# Alias históricos de estaciones (1995-1999) -> códigos canónicos en estaciones.csv
ALIAS_ESTACIONES_HISTORICAS = {
    "PCRA": "PUCA",
    "HBNA": "HUAJ",
}
CANALES_IGNORADOS = {"", "IRIG", "NADA", "____", "TIME", "SYNC"}


# ===========================================================================
# CANDADO DE SEGURIDAD DE DESTINO
# ===========================================================================
def validar_destino_historico(dir_destino_dia: str, dir_origen: str = "", dirs_resueltos: dict = None) -> Path:
    """
    Impide escribir jamás sobre la base principal `X:\\DIA` (ej. `C:\\DIA`),
    sobre el origen `Z:\\DATA-RSA` o fuera de la carpeta DIA destino autorizada.
    """
    if not dir_destino_dia or not str(dir_destino_dia).strip():
        raise ValueError("La carpeta DIA destino está vacía.")

    destino_res = Path(str(dir_destino_dia).strip()).resolve()

    # Bloqueo absoluto de X:\DIA raíz (base principal)
    if len(destino_res.parts) == 2 and destino_res.parts[1].upper() == "DIA":
        raise ValueError(
            f"OPERACIÓN BLOQUEADA POR SEGURIDAD:\n"
            f"La ruta '{destino_res}' corresponde a la base de datos PRINCIPAL.\n"
            f"Seleccione una carpeta aislada (ej. C:\\DIA\\HISTORICO_1995_2000\\DIA)."
        )

    # Bloqueo de escritura dentro del origen (ej. Z:\DATA-RSA)
    if dir_origen and str(dir_origen).strip():
        try:
            origen_res = Path(str(dir_origen).strip()).resolve()
            comun_orig = os.path.commonpath([str(destino_res), str(origen_res)])
            if Path(comun_orig).resolve() == origen_res:
                raise ValueError(
                    f"OPERACIÓN BLOQUEADA POR SEGURIDAD:\n"
                    f"El destino '{destino_res}' no puede estar dentro del origen '{origen_res}'."
                )
        except ValueError as exc:
            if "OPERACIÓN BLOQUEADA" in str(exc):
                raise

    if dirs_resueltos is not None:
        dir_trab_res = Path(dirs_resueltos['Directorio_trabajo']).resolve()
        dir_base_res = Path(dirs_resueltos['Directorio_base']).resolve()
        if dir_trab_res != destino_res:
            raise RuntimeError(
                f"SEGURIDAD ABORTADA: obtener_directorios() resolvió '{dir_trab_res}' "
                f"en lugar del destino autorizado '{destino_res}'."
            )
        try:
            comun = os.path.commonpath([str(dir_base_res), str(destino_res)])
        except ValueError as exc:
            raise RuntimeError(f"SEGURIDAD ABORTADA: ruta base en unidad distinta: {dir_base_res}") from exc
        if Path(comun).resolve() != destino_res or dir_base_res == destino_res:
            raise RuntimeError(
                f"SEGURIDAD ABORTADA: '{dir_base_res}' está fuera del destino '{destino_res}'."
            )

    return destino_res


# ===========================================================================
# UTILIDADES DE NOMBRES, FECHAS Y PLANTILLA DE ESTACIONES
# ===========================================================================
def mapear_codigo_estacion(cod_raw: str) -> str:
    c = re.sub(r"[^A-Za-z0-9]", "", str(cod_raw or "").strip().upper())[:4]
    if c in CANALES_IGNORADOS:
        return ""
    return ALIAS_ESTACIONES_HISTORICAS.get(c, c)


def parsear_indice_ixa(texto_ixa: str) -> dict:
    """
    Parsea un archivo índice `.IXA` de IASPEI/MDETECT:
      00  C:\\PORPROCE\\96010100.WVA  Mon Jan 01 00:52:56.394 1996
    Retorna: { '96010100.WVA': UTCDateTime(...) }
    """
    mapa = {}
    pat = re.compile(
        r"([A-Za-z0-9_]+\.WVA)\s+[A-Za-z]{3}\s+([A-Za-z]{3})\s+(\d{1,2})\s+"
        r"(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?\s+(\d{4})",
        re.IGNORECASE,
    )
    meses = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    for ln in texto_ixa.splitlines():
        m = pat.search(ln)
        if not m:
            continue
        nom_wva, mes_s, dd, hh, mi, ss, ms, yyyy = m.groups()
        mes_n = meses.get(mes_s.lower())
        if not mes_n:
            continue
        try:
            micros = int((ms or "0").ljust(6, "0")[:6])
            t0 = UTCDateTime(int(yyyy), mes_n, int(dd), int(hh), int(mi), int(ss), micros)
            mapa[nom_wva.upper()] = t0
        except Exception:
            continue
    return mapa


def fecha_desde_nombre_archivo(nombre: str, anio_fallback: int = None):
    """
    Extrae (YYYY, MM, DD, HH, mm, ss) desde nombres tipo:
      - 990101005925.sis / 000209120300.sis (12 dígitos AAMMDDHHMMSS)
      - 19990101_005925.sis (14 dígitos)
      - 9505290A.WVA / 96010100.WVA (6 dígitos AAMMDD + 2 hex secuencia)
    Retorna UTCDateTime o None.
    """
    stem = Path(nombre).stem.upper()
    digs = re.sub(r"\D", "", stem)
    if len(digs) >= 14:
        try:
            return UTCDateTime(int(digs[:4]), int(digs[4:6]), int(digs[6:8]),
                               int(digs[8:10]), int(digs[10:12]), int(digs[12:14]))
        except Exception:
            pass
    if len(digs) == 12:
        yy = int(digs[:2])
        yyyy = (1900 + yy) if yy >= 80 else (2000 + yy)
        try:
            return UTCDateTime(yyyy, int(digs[2:4]), int(digs[4:6]),
                               int(digs[6:8]), int(digs[8:10]), int(digs[10:12]))
        except Exception:
            pass
    # Formato WVA/DMX: AAMMDDxx (xx = secuencia 00..FF)
    m6 = re.match(r"^(\d{2})(\d{2})(\d{2})([0-9A-F]{2})$", stem)
    if m6:
        yy, mm, dd, seq_hex = m6.groups()
        yyyy = (1900 + int(yy)) if int(yy) >= 80 else (2000 + int(yy))
        try:
            seq = int(seq_hex, 16)
            # Hora ficticia ordenada si no hubo .IXA (evita colisiones de nombre)
            hh = (seq // 60) % 24
            mi = seq % 60
            return UTCDateTime(yyyy, int(mm), int(dd), hh, mi, 0)
        except Exception:
            pass
    return None


def normalizar_rsa_historico(ruta_rsa: str, mag_valor=None) -> bool:
    """
    Asegura que un archivo `.rsa` histórico (especialmente los provenientes de `.L`
    de 1995-1999) incluya una línea `Promedio de las Magnitudes:` compatible con
    `lectura_rsa()`:
      - Si `mag_valor` es numérico (> 0): `Promedio de las Magnitudes: <mag:.1f>`
      - Si no hay magnitud: `Promedio de las Magnitudes: No se pudo calcular`
        (que `lectura_rsa()` interpreta limpiamente como `0.0` sin `bandera_error`).
    También corrige líneas previas `Promedio de las Magnitudes: NMG`.
    """
    if not ruta_rsa or not os.path.isfile(ruta_rsa):
        return False
    try:
        txt = Path(ruta_rsa).read_text(encoding="latin-1", errors="ignore")
    except OSError:
        return False

    mag_txt = None
    if mag_valor is not None:
        try:
            mv = float(str(mag_valor).strip().replace(",", "."))
            if mv > 0.0:
                mag_txt = f"{mv:.1f}"
        except (ValueError, TypeError):
            mag_txt = None

    linea_objetivo = (
        f"Promedio de las Magnitudes: {mag_txt}"
        if mag_txt is not None
        else "Promedio de las Magnitudes: No se pudo calcular"
    )

    m_ex = re.search(r"(Promedio\s+de\s+las\s+Magnitudes:\s*)([^\r\n]*)", txt, re.IGNORECASE)
    if m_ex:
        val_actual = m_ex.group(2).strip()
        # Si ya tiene magnitud numérica válida (>0), conservarla
        try:
            if float(val_actual) > 0.0:
                return False
        except ValueError:
            pass
        # Si ya dice "No se pudo calcular" y no tenemos magnitud nueva, no tocar
        if val_actual.lower().startswith("no") and mag_txt is None:
            return False
        nuevo_txt = txt[:m_ex.start()] + linea_objetivo + txt[m_ex.end():]
        try:
            Path(ruta_rsa).write_text(nuevo_txt, encoding="latin-1", errors="ignore")
            return True
        except OSError:
            return False

    bloque_mag = f"\n\nCALCULO DE LA MAGNITUD\n\n{linea_objetivo}\n"
    try:
        Path(ruta_rsa).write_text(txt.rstrip() + bloque_mag, encoding="latin-1", errors="ignore")
        return True
    except OSError:
        return False


def cargar_catalogo_excel_historico(ruta_xlsx: str, anio_min: int = 1995, anio_max: int = 2002) -> dict:
    """
    Lee la hoja `Catalogo-Eventos-Todos` de `Informacion-Sismica-RSA.xlsx` y
    retorna:
      {
        'por_dia': {(Y, M, D): [ {'fila_cat': [20 cols], 't_utc': UTCDateTime, 'mag': float|None, 'fuente': str, 'es_rsa': bool}, ... ]},
        'mags_rsa': { (Y, M, D, H, Min): float },
        'total_leidos': int,
      }
    """
    if openpyxl is None:
        raise RuntimeError("No está instalada la librería 'openpyxl'.")
    if not ruta_xlsx or not os.path.isfile(ruta_xlsx):
        raise FileNotFoundError(f"No se encontró el catálogo Excel: {ruta_xlsx}")

    wb = openpyxl.load_workbook(ruta_xlsx, data_only=True, read_only=True)
    por_dia = {}
    mags_rsa = {}
    total_leidos = 0
    try:
        hoja = "Catalogo-Eventos-Todos" if "Catalogo-Eventos-Todos" in wb.sheetnames else wb.sheetnames[0]
        ws = wb[hoja]
        for idx_f, row in enumerate(ws.iter_rows(values_only=True)):
            if idx_f == 0 or not row or len(row) < 10:
                continue
            try:
                anio = int(row[1])
            except (TypeError, ValueError):
                continue
            if not (anio_min <= anio <= anio_max):
                continue
            try:
                mes = int(row[2] or 1)
                dia = int(row[3] or 1)
                hora = int(row[4] or 0)
                minu = int(row[5] or 0)
                seg = float(row[6] or 0.0)
                lat = float(row[7])
                lon = float(row[8])
            except (TypeError, ValueError):
                continue
            if not (1 <= mes <= 12 and 1 <= dia <= 31):
                continue

            seg_clamped = max(0.0, min(59.99, seg))
            try:
                t_utc = UTCDateTime(anio, mes, dia, max(0, min(23, hora)), max(0, min(59, minu)), seg_clamped)
            except Exception:
                continue

            def _num_str(val, dec=2, default="0.0"):
                if val is None or str(val).strip() == "":
                    return default
                try:
                    return f"{float(val):.{dec}f}"
                except (TypeError, ValueError):
                    return default

            prof_s = _num_str(row[9], 2, "0.0")
            rms_s = _num_str(row[10], 3, "0.0")
            ex_s = _num_str(row[11], 2, "0.0")
            ey_s = _num_str(row[12], 2, "0.0")
            e0_s = _num_str(row[13], 2, "0.0")
            ez_s = _num_str(row[14], 2, "0.0")

            mag_num = None
            if len(row) > 15 and row[15] is not None and str(row[15]).strip() != "":
                try:
                    mv = float(row[15])
                    if mv > 0.0:
                        mag_num = mv
                except (TypeError, ValueError):
                    mag_num = None
            mag_s = f"{mag_num:.1f}" if mag_num is not None else "0.0"

            tipo_mag = str(row[16] or "Md").strip() if len(row) > 16 else "Md"
            fuente = str(row[17] or "RSA").strip() if len(row) > 17 else "RSA"
            ruta_s = str(row[18] or "").strip() if len(row) > 18 else ""
            if not re.search(r"\d{6,8}_\d{6}\.sis$", ruta_s, re.IGNORECASE):
                ruta_s = "-"
            ubic_s = str(row[19] or "").strip() if len(row) > 19 else ""
            if not ubic_s and _ubicacion_gis is not None:
                try:
                    ubic_s = str(_ubicacion_gis(lat, lon))
                except Exception:
                    ubic_s = ""

            id_raw = str(row[0]).strip() if row[0] is not None else ""
            if not (id_raw.isdigit() and len(id_raw) == 14):
                suf_id = "00" if fuente.upper().startswith("RSA") else "01"
                id_raw = f"{anio:04d}{mes:02d}{dia:02d}{hora:02d}{minu:02d}{suf_id}"

            fila_cat = [
                id_raw, str(anio), str(mes), str(dia), str(hora), str(minu), f"{seg_clamped:.2f}",
                f"{lat:.4f}", f"{lon:.4f}", prof_s, rms_s, ex_s, ey_s, e0_s, ez_s,
                mag_s, tipo_mag, fuente, ruta_s, ubic_s,
            ]
            es_rsa = "rsa" in fuente.lower()
            por_dia.setdefault((anio, mes, dia), []).append({
                'fila_cat': fila_cat,
                't_utc': t_utc,
                'mag': mag_num,
                'fuente': fuente,
                'es_rsa': es_rsa,
            })
            if es_rsa and mag_num is not None:
                mags_rsa[(anio, mes, dia, hora, minu)] = mag_num
            total_leidos += 1
    finally:
        wb.close()

    return {'por_dia': por_dia, 'mags_rsa': mags_rsa, 'total_leidos': total_leidos}


def enriquecer_historico_con_catalogo_excel(
    dir_origen_nas: str,
    dir_destino_dia: str,
    ruta_xlsx: str,
    parametros: dict,
    anios=(1995, 1996, 1997, 1998, 1999, 2000, 2001, 2002),
) -> dict:
    """
    Enriquece `dir_destino_dia` (ej. `C:\\PRUEBA\\DIA`) usando el catálogo maestro
    `Informacion-Sismica-RSA.xlsx` (hoja `Catalogo-Eventos-Todos`):
      1. Inyecta magnitudes reales (o `No se pudo calcular` para evitar error en
         `lectura_rsa`) en todos los `.rsa` de 1995-2002.
      2. Re-empata los `.WVA` sin `.IXA` de 1996-1998 usando `mtime + 5h - duración`
         contra las soluciones `.L` y el catálogo Excel, clasificándolos como `SISMO`.
      3. Integra TODOS los eventos del catálogo Excel (con o sin onda, RSA y otras
         redes EPN/PDE/NEIC) en `AAAAMMDD000000_cat.csv`, `_rep.csv` y `.xml`.
    """
    validar_destino_historico(dir_destino_dia, dir_origen=dir_origen_nas)
    raiz_dest = str(dir_destino_dia).rstrip("/\\") + "/"

    cat_xl = cargar_catalogo_excel_historico(ruta_xlsx, min(anios), max(anios))
    por_dia_xl = cat_xl['por_dia']
    mags_rsa = cat_xl['mags_rsa']

    res = {
        'excel_eventos': cat_xl['total_leidos'],
        'rsa_actualizados': 0,
        'wva_reempatados_sismo': 0,
        'dias_catalogo_actualizados': 0,
        'eventos_excel_integrados': 0,
    }

    # --- Paso 1: Re-empatar .WVA sin .IXA en 1996, 1997 y 1998 usando mtime + 5h - duracion ---
    dias_reconstruir = set()
    for anio in (1996, 1997, 1998):
        if anio not in anios:
            continue
        pa_orig = Path(dir_origen_nas) / str(anio)
        if not pa_orig.exists():
            continue

        # Recolectar candidatos (stem_upper, size_bytes, dt_local_mtime) tanto sueltos como en .ZIP
        candidatos_wva = []
        for wva_p in pa_orig.rglob("*.wva"):
            try:
                st_w = wva_p.stat()
                candidatos_wva.append((wva_p.stem.upper(), st_w.st_size, datetime.fromtimestamp(st_w.st_mtime)))
            except OSError:
                pass
        for zip_p in pa_orig.rglob("*.zip"):
            try:
                with zipfile.ZipFile(zip_p, "r") as zf:
                    for zi in zf.infolist():
                        if not zi.is_dir() and zi.filename.lower().endswith(".wva"):
                            stem_z = Path(os.path.basename(zi.filename)).stem.upper()
                            try:
                                dt_z = datetime(*zi.date_time)
                            except ValueError:
                                continue
                            candidatos_wva.append((stem_z, zi.file_size, dt_z))
            except Exception:
                pass

        for stem_u, tam_bytes, t_local in candidatos_wva:
            m6 = re.match(r"^(\d{2})(\d{2})(\d{2})([0-9A-F]{2})$", stem_u)
            if not m6:
                continue
            yy, mm, dd, seq_hex = m6.groups()
            yyyy = (1900 + int(yy)) if int(yy) >= 80 else (2000 + int(yy))
            try:
                seq = int(seq_hex, 16)
                hh_fic = (seq // 60) % 24
                mi_fic = seq % 60
                fecha_larga = f"{yyyy:04d}{int(mm):02d}{int(dd):02d}"
            except ValueError:
                continue

            dirs = obtener_directorios(os.path.join(raiz_dest, f"{fecha_larga}000000"))
            validar_destino_historico(dir_destino_dia, dir_origen=dir_origen_nas, dirs_resueltos=dirs)
            ruta_csv = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000.csv")
            if not os.path.isfile(ruta_csv):
                continue

            # Calcular hora real UTC aproximada: mtime local (UTC-5) + 5h - duracion
            try:
                dur_s = max(0.0, (tam_bytes - 512) / (8.0 * 2.0 * 100.8064))
                t_utc_est = t_local + timedelta(hours=5) - timedelta(seconds=dur_s)
                t_utc_o = UTCDateTime(t_utc_est)
            except Exception:
                continue

            # Buscar solución .rsa en fastHypo dentro de +-6 minutos
            fh_dir = dirs['Directorio_fastHypo']
            t_match = None
            if os.path.isdir(fh_dir):
                for nom_r in os.listdir(fh_dir):
                    if not nom_r.lower().endswith(".rsa"):
                        continue
                    stem_r = Path(nom_r).stem.rstrip("abc")
                    if len(stem_r) >= 8 and stem_r[:8].isdigit():
                        try:
                            tr_o = UTCDateTime(yyyy, int(stem_r[0:2]), int(stem_r[2:4]), int(stem_r[4:6]), int(stem_r[6:8]), 0)
                            if abs(t_utc_o - tr_o) <= 360.0:
                                t_match = tr_o
                                break
                        except Exception:
                            pass

            if t_match is None:
                continue

            # Actualizar nombre ficticio -> nombre con hora real UTC y tipo SISMO en CSV y mseed/eventos
            nom_fict = f"{fecha_larga}_{hh_fic:02d}{mi_fic:02d}00.sis"
            nom_real = f"{t_match.strftime('%Y%m%d_%H%M%S')}.sis"
            filas = lectura_archivo(ruta_csv) or []
            cambio = False
            for fl in filas:
                if len(fl) >= 3 and fl[1].strip() == nom_fict:
                    fl[1] = nom_real
                    fl[2] = "SISMO"
                    cambio = True
            if cambio:
                escritura_archivo(ruta_csv, filas)
                # Renombrar los .mseed asociados en mseed/eventos/
                ev_dir = dirs['Directorio_eventos']
                suf_fict = f"_{fecha_larga}_{hh_fic:02d}{mi_fic:02d}00.mseed"
                suf_real = f"_{t_match.strftime('%Y%m%d_%H%M%S')}.mseed"
                if os.path.isdir(ev_dir):
                    for mf in os.listdir(ev_dir):
                        if mf.endswith(suf_fict):
                            src_m = os.path.join(ev_dir, mf)
                            dst_m = os.path.join(ev_dir, mf[:-len(suf_fict)] + suf_real)
                            if not os.path.exists(dst_m):
                                try:
                                    os.rename(src_m, dst_m)
                                except OSError:
                                    pass
                res['wva_reempatados_sismo'] += 1
                dias_reconstruir.add(fecha_larga)

    # --- Paso 2: Inyectar magnitudes reales del Excel (o 'No se pudo calcular') en todos los .rsa ---
    pat_dia = re.compile(r"^(\d{4})_(\d{2})_(\d{2})$")
    for anio in anios:
        pa = Path(dir_destino_dia) / str(anio)
        if not pa.exists():
            continue
        for r, ds, _fs in os.walk(pa):
            rp = Path(r)
            md = pat_dia.match(rp.name)
            if not md:
                continue
            ds[:] = []
            fecha_larga = f"{md.group(1)}{md.group(2)}{md.group(3)}"
            fh_dir = rp / "fastHypo"
            if not fh_dir.exists():
                continue
            hubo_rsa = False
            for f_rsa in fh_dir.glob("*.rsa"):
                stem_r = f_rsa.stem.rstrip("abc")
                mag_enc = None
                if len(stem_r) >= 8 and stem_r[:8].isdigit():
                    mm_r, dd_r, hh_r, mi_r = int(stem_r[0:2]), int(stem_r[2:4]), int(stem_r[4:6]), int(stem_r[6:8])
                    for delta_m in (0, -1, 1, -2, 2):
                        try:
                            dt_c = datetime(anio, mm_r, dd_r, hh_r, mi_r) + timedelta(minutes=delta_m)
                            clave_m = (dt_c.year, dt_c.month, dt_c.day, dt_c.hour, dt_c.minute)
                            if clave_m in mags_rsa:
                                mag_enc = mags_rsa[clave_m]
                                break
                        except ValueError:
                            pass
                if normalizar_rsa_historico(str(f_rsa), mag_valor=mag_enc):
                    res['rsa_actualizados'] += 1
                    hubo_rsa = True
            if hubo_rsa:
                dias_reconstruir.add(fecha_larga)

    # Reconstruir los días donde cambiaron .rsa o .WVA para que XML/_cat/_rep reflejen magnitudes y estaciones reales
    for fecha_larga in sorted(dias_reconstruir):
        archivo_base = os.path.join(raiz_dest, f"{fecha_larga}000000")
        dirs = obtener_directorios(archivo_base)
        validar_destino_historico(dir_destino_dia, dir_origen=dir_origen_nas, dirs_resueltos=dirs)
        ruta_csv = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000.csv")
        if os.path.isfile(ruta_csv) and os.path.getsize(ruta_csv) > 0:
            try:
                reconstruir_eventos_dia(
                    archivo=archivo_base,
                    responsable="RSA_HIST",
                    sobrescribir_existentes=True,
                    solo_presentes_en_csv=True,
                    reconstruir_sis=False,
                    regenerar_consolidado_dia=True,
                    regenerar_pdf_diario=False,
                    normalizar_4_digitos=True,
                    parametros=parametros,
                )
            except Exception:
                pass

    # --- Paso 3: Integrar todos los eventos del catálogo Excel en _cat.csv, _rep.csv y .xml diarios ---
    cab_cat = ["Id", "anio", "mes", "dia", "hora", "min", "seg", "lat", "long", "prof",
               "rms", "e-x", "e-y", "e-0", "e-z", "Mag", "Tipo Mag", "Fuente", "ruta", "Ubicacion"]
    cab_rep = ["0", "Fecha; Hora (UTC)", "Evento", "Magn.", "Prof.(km)", "Lat.", "Long.", "Ubicación"]
    etiquetas_xml = ["id_evento", "anio", "mes", "dia", "hora", "minuto", "segundo",
                     "latitud", "longitud", "profundidad", "rms", "e_x", "e_y", "e_0", "e_z",
                     "magnitud", "tipo_magnitud", "fuente", "ruta", "ubicacion"]

    for (anio, mes, dia), items_xl in sorted(por_dia_xl.items()):
        fecha_larga = f"{anio:04d}{mes:02d}{dia:02d}"
        archivo_base = os.path.join(raiz_dest, f"{fecha_larga}000000")
        dirs = obtener_directorios(archivo_base)
        validar_destino_historico(dir_destino_dia, dir_origen=dir_origen_nas, dirs_resueltos=dirs)

        if not os.path.isdir(dirs['Directorio_base']):
            _crear_dia_vacio_historico(dirs, fecha_larga, parametros)

        ruta_cat = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000_cat.csv")
        ruta_rep = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000_rep.csv")
        ruta_xml = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000.xml")

        filas_cat = lectura_archivo(ruta_cat) or [cab_cat]
        if not filas_cat:
            filas_cat = [cab_cat]
        filas_rep = lectura_archivo(ruta_rep) or [cab_rep]
        if not filas_rep:
            filas_rep = [cab_rep]

        # Indexar existentes por (ID) y por (minuto, fuente) para evitar duplicados
        claves_ex = set()
        for fc in filas_cat[1:]:
            if len(fc) >= 18:
                claves_ex.add(str(fc[0]).strip())
                claves_ex.add((str(fc[1]).strip(), str(fc[2]).strip(), str(fc[3]).strip(),
                               str(fc[4]).strip(), str(fc[5]).strip(), str(fc[17]).strip().upper()))

        nuevos_para_xml = []
        agregados_dia = 0
        for it in items_xl:
            fc = it['fila_cat']
            c_id = fc[0]
            c_mf = (fc[1], fc[2], fc[3], fc[4], fc[5], fc[17].upper())
            if c_id in claves_ex or c_mf in claves_ex:
                continue
            filas_cat.append(fc)
            nuevos_para_xml.append(fc)
            claves_ex.add(c_id)
            claves_ex.add(c_mf)
            agregados_dia += 1

            # Agregar también a _rep.csv si no existe
            fecha_rep = f"{int(fc[1]):04d}-{int(fc[2]):02d}-{int(fc[3]):02d} {int(fc[4]):02d}:{int(fc[5]):02d}:{float(fc[6]):05.2f}"
            ev_tipo_rep = "SISMO" if it['es_rsa'] else fc[17]
            filas_rep.append([
                str(len(filas_rep)),
                fecha_rep,
                ev_tipo_rep,
                fc[15],
                fc[9],
                fc[7],
                fc[8],
                fc[19],
            ])

        if agregados_dia > 0:
            # Ordenar catálogo cronológicamente manteniendo cabecera en fila 0
            cuerpo_cat = filas_cat[1:]
            def _clave_ord(f):
                try:
                    return (int(f[1]), int(f[2]), int(f[3]), int(f[4]), int(f[5]), float(f[6]), str(f[0]))
                except Exception:
                    return (9999, 99, 99, 99, 99, 99.0, "")
            cuerpo_cat.sort(key=_clave_ord)
            escritura_archivo(ruta_cat, [filas_cat[0]] + cuerpo_cat)
            escritura_archivo(ruta_rep, filas_rep)

            # Actualizar XML diario preservando nodos <Evento> existentes (con sus <estaciones>)
            root = None
            if os.path.isfile(ruta_xml):
                try:
                    root = ET.parse(ruta_xml).getroot()
                except Exception:
                    root = None
            if root is None or root.tag != "sismo":
                root = ET.Element("sismo")

            for fc in nuevos_para_xml:
                if len(fc) < 20:
                    continue
                ev_el = ET.SubElement(root, "Evento")
                for tag_k, val_k in zip(etiquetas_xml, fc[:20]):
                    sub = ET.SubElement(ev_el, tag_k)
                    sub.text = str(val_k)
                ET.SubElement(ev_el, "estaciones")
            ET.ElementTree(root).write(ruta_xml, encoding="utf-8", xml_declaration=True)

            res['dias_catalogo_actualizados'] += 1
            res['eventos_excel_integrados'] += agregados_dia

    return res


def extraer_estaciones_desde_rsas(dir_fasthypo: str) -> list:
    """
    Extrae los códigos de estación tal como aparecen en las tablas `sta dist azm ...`
    de los archivos `.rsa` dentro de `dir_fasthypo` (ej. `PCRA`, `UNIH`, `PUNG`, `UNIE`).
    """
    estaciones = []
    vistos = set()
    if not dir_fasthypo or not os.path.isdir(dir_fasthypo):
        return estaciones
    for nom in sorted(os.listdir(dir_fasthypo)):
        if not nom.lower().endswith(".rsa"):
            continue
        try:
            lineas = Path(os.path.join(dir_fasthypo, nom)).read_text(encoding="latin-1", errors="ignore").splitlines()
        except OSError:
            continue
        en_tabla = False
        for ln in lineas:
            low = ln.lower()
            if not en_tabla:
                if "p-sec" in low and "p-res" in low:
                    en_tabla = True
                continue
            s = ln.strip()
            if not s or s.lower().startswith("error ellipse"):
                break
            toks = s.split()
            if toks and len(toks[0]) >= 3:
                cod = toks[0].strip().upper()[:4]
                if cod not in vistos:
                    vistos.add(cod)
                    estaciones.append(cod)
    return estaciones


def generar_archivo_estaciones_desde_catalogo(
    ruta_dest: str,
    codigos_activos: list,
    parametros: dict,
    sobrescribir: bool = False,
) -> None:
    """
    Genera un archivo `AAAAMMDD_estaciones.csv` limpio y numéricamente válido
    (sin placeholders '___') usando las coordenadas oficiales de `estaciones.csv`.
    Preserva los códigos exactos requeridos por los `.rsa` históricos (ej. `PCRA`,
    `UNIH`, `PUNG`, `UNIE`) asignándoles las coordenadas de su alias oficial.
    """
    if not sobrescribir and os.path.isfile(ruta_dest):
        return
    cods = parametros.get('CODIGO', [])
    noms = parametros.get('NOMBRE', [])
    lons = parametros.get('LONGITUD', [])
    lats = parametros.get('LATITUD', [])
    alts = parametros.get('ALTITUD', parametros.get('ELEVACION', []))
    mapa = {}
    for i, c in enumerate(cods):
        cu = str(c).strip().upper()
        if not cu:
            continue
        try:
            lon_i = int(round(float(lons[i]) * 10000.0)) if i < len(lons) else 0
            lat_i = int(round(float(lats[i]) * 10000.0)) if i < len(lats) else 0
            alt_i = int(round(float(alts[i]))) if i < len(alts) else 0
            nom_s = str(noms[i]).strip() if i < len(noms) else cu
            mapa[cu] = (lon_i, lat_i, alt_i, nom_s)
        except (ValueError, TypeError):
            continue

    # Alias adicionales para estaciones universitarias/históricas (coordenadas Cuenca/RSA)
    alias_coords = dict(ALIAS_ESTACIONES_HISTORICAS)
    alias_coords.update({
        "UNIH": "UNIV", "UNIE": "UNIV", "UNIN": "UNIV", "UNIA": "UNIV",
        "PUNG": "SPUN",
    })

    filas = [["canal", "plt", "nombre", "longitud", "latitud", "altura", "ganancia", "filtro", "comentario"]]
    unicos = []
    for c in (codigos_activos or []):
        cr = re.sub(r"[^A-Za-z0-9]", "", str(c or "").strip().upper())[:4]
        if cr and cr not in CANALES_IGNORADOS and cr not in unicos:
            unicos.append(cr)

    n_canales = max(16, len(unicos))
    for idx in range(n_canales):
        ch = max(0, n_canales - 1 - idx)
        if idx < len(unicos):
            cu = unicos[idx]
            cu_ref = alias_coords.get(cu, cu)
            lon_i, lat_i, alt_i, nom_s = mapa.get(cu_ref, (-790000, -29000, 2500, cu))
            filas.append([str(ch), "1", cu, str(lon_i), str(lat_i), str(alt_i), "42", "25", nom_s])
        else:
            filas.append([str(ch), "0", "____", "0", "0", "0", "0", "0", "SIN ASIGNAR"])

    escritura_archivo(ruta_dest, filas)


# ===========================================================================
# DECODIFICADORES DE ONDAS (PC-SUDS, WVA IASPEI, SIS V1/V2) -> MINISEED
# ===========================================================================
def decodificar_suds_a_mseed(raw: bytes, dir_eventos: str, sobrescribir: bool = False) -> dict:
    """
    Decodifica un archivo binario PC-SUDS v6 (`.DMX` o `.WVS`, marca `S6`)
    a archivos MiniSEED por estación (`<EST>_AAAAMMDD_HHMMSS.mseed`, STEIM1).
    """
    res = {'t_inicio': None, 'estaciones': [], 'mseed_creados': 0, 'duracion_s': 0.0}
    if not raw or len(raw) < 12 or raw[0:1] != b"S":
        return res

    pos = 0
    trazas = []
    t_ref = None
    while pos + 12 <= len(raw):
        sync, _mach, sid, slen, dlen = struct.unpack("<ccHII", raw[pos:pos + 12])
        if sync != b"S":
            break
        ini_body = pos + 12
        ini_data = ini_body + slen
        fin_data = ini_data + dlen
        if fin_data > len(raw):
            break

        if sid == 7 and slen >= 36 and dlen > 0:
            body = raw[ini_body:ini_body + slen]
            sta_raw = body[4:9].decode("latin-1", errors="ignore").strip("\x00 ")
            comp_raw = body[9:10].decode("latin-1", errors="ignore").strip("\x00 ").upper()
            begintime, _lt, dtype_b, _desc, _digi, _proc, length, rate = struct.unpack("<dhccHHIf", body[12:36])

            cod = mapear_codigo_estacion(sta_raw)
            if cod and length > 0 and rate > 0:
                if dtype_b in (b"s", b"2"):
                    n_s = min(length, dlen // 2)
                    arr = np.frombuffer(raw[ini_data:ini_data + n_s * 2], dtype="<i2").astype(np.int32)
                elif dtype_b in (b"l", b"4"):
                    n_s = min(length, dlen // 4)
                    arr = np.frombuffer(raw[ini_data:ini_data + n_s * 4], dtype="<i4").copy()
                else:
                    n_s = min(length, dlen // 2)
                    arr = np.frombuffer(raw[ini_data:ini_data + n_s * 2], dtype="<i2").astype(np.int32)

                if arr.size > 0:
                    try:
                        dt_u = datetime.fromtimestamp(begintime, tz=timezone.utc)
                        t0 = UTCDateTime(dt_u.year, dt_u.month, dt_u.day, dt_u.hour, dt_u.minute, dt_u.second, dt_u.microsecond)
                    except Exception:
                        t0 = None
                    if t0 is not None:
                        if t_ref is None or t0 < t_ref:
                            t_ref = t0
                        ch_map = {"V": "EHZ", "Z": "EHZ", "N": "EHN", "E": "EHE"}
                        ch_code = ch_map.get(comp_raw, "EHZ")
                        trazas.append((cod, ch_code, t0, float(rate), arr))

        pos = fin_data

    if not trazas or t_ref is None:
        return res

    res['t_inicio'] = t_ref
    sufijo_ms = f"_{t_ref.strftime('%Y%m%d_%H%M%S')}.mseed"
    os.makedirs(dir_eventos, exist_ok=True)

    # Agrupar por código de estación (por si hubiera 3 componentes)
    por_est = {}
    for cod, ch_code, t0, rate, arr in trazas:
        tr = Trace(data=arr)
        tr.stats.network = "RS"
        tr.stats.station = cod
        tr.stats.channel = ch_code
        tr.stats.sampling_rate = rate
        tr.stats.starttime = t0
        por_est.setdefault(cod, []).append(tr)
        dur = float(arr.size) / rate
        if dur > res['duracion_s']:
            res['duracion_s'] = dur

    for cod, lista_tr in por_est.items():
        res['estaciones'].append(cod)
        ruta_ms = os.path.join(dir_eventos, cod + sufijo_ms)
        if not sobrescribir and os.path.isfile(ruta_ms):
            continue
        Stream(lista_tr).write(ruta_ms, format="MSEED", encoding="STEIM1", reclen=512)
        res['mseed_creados'] += 1

    return res


def decodificar_wva_a_mseed(
    raw: bytes,
    nombre_wva: str,
    dir_eventos: str,
    t_inicio_ixa: UTCDateTime = None,
    sobrescribir: bool = False,
) -> dict:
    """
    Decodifica un archivo binario `.WVA` de IASPEI / MDETECT:
      - Cabecera de 1024 bytes (bloque 0: 512 B de configuración/estaciones;
        bloque 1: 512 B de metadatos de disparo).
      - `magic=0x00FF`, `blk_samples=512` muestras `int16` por canal por bloque,
        `nchan` canales, `srate` float32 (~100.80645 Hz), nombres cada 24 B desde offset 138.
      - Datos desde byte `1024` entrelazados por bloques `(n_bloques, nchan, blk_samples)`
        con ADC de 12 bits centrado en 2048 (se centra en 0 restando 2048).
    """
    res = {'t_inicio': None, 'estaciones': [], 'mseed_creados': 0, 'duracion_s': 0.0}
    if not raw or len(raw) <= 1024:
        return res

    magic, blk_samples, nchan, srate = struct.unpack("<HHHf", raw[:10])
    if magic != 0x00FF or blk_samples < 64 or nchan <= 0 or nchan > 32 or srate <= 0:
        return res

    # Cabecera estándar IASPEI/MDETECT = 2 bloques de 512 bytes (1024 bytes)
    offset_datos = 1024
    if len(raw) <= offset_datos:
        return res

    t_inicio = t_inicio_ixa or fecha_desde_nombre_archivo(nombre_wva)
    if t_inicio is None:
        return res

    # Leer nombres de canales cada 24 bytes desde offset 138
    nombres_ch = []
    for ch in range(nchan):
        off = 138 + ch * 24
        if off + 8 <= 512:
            nm = raw[off:off + 8].split(b"\x00")[0].decode("latin-1", errors="ignore").strip()
        else:
            nm = ""
        nombres_ch.append(mapear_codigo_estacion(nm))

    datos_raw = raw[offset_datos:]
    bytes_superbloque = nchan * blk_samples * 2
    n_bloques = len(datos_raw) // bytes_superbloque
    if n_bloques <= 0:
        return res

    # Reconstruir exactamente por bloques de 512 muestras por canal (no muestra a muestra)
    bloques = np.frombuffer(
        datos_raw[:n_bloques * bytes_superbloque], dtype="<i2"
    ).reshape(n_bloques, nchan, blk_samples)

    n_muestras = n_bloques * blk_samples
    res['t_inicio'] = t_inicio
    res['duracion_s'] = float(n_muestras) / float(srate)
    sufijo_ms = f"_{t_inicio.strftime('%Y%m%d_%H%M%S')}.mseed"
    os.makedirs(dir_eventos, exist_ok=True)

    vistos = set()
    for ch, cod in enumerate(nombres_ch):
        if not cod or cod in vistos:
            continue
        vistos.add(cod)
        res['estaciones'].append(cod)
        ruta_ms = os.path.join(dir_eventos, cod + sufijo_ms)
        if not sobrescribir and os.path.isfile(ruta_ms):
            continue
        serie = bloques[:, ch, :].ravel().astype(np.int32)
        # Centrar señal ADC de 12 bits (0..4095) alrededor de 0 si tiene sesgo ~2048
        if serie.size > 0 and serie.min() >= 0 and serie.max() <= 4095 and serie.mean() > 512.0:
            serie = serie - 2048
        tr = Trace(data=serie)
        tr.stats.network = "RS"
        tr.stats.station = cod
        tr.stats.channel = "EHZ"
        tr.stats.sampling_rate = float(srate)
        tr.stats.starttime = t_inicio
        Stream([tr]).write(ruta_ms, format="MSEED", encoding="STEIM1", reclen=512)
        res['mseed_creados'] += 1

    return res


def decodificar_sis_v1_v2_a_mseed(
    raw: bytes,
    nombre_sis: str,
    dir_eventos: str,
    parametros: dict,
    sobrescribir: bool = False,
) -> dict:
    """
    Decodifica archivos `.sis` de Proceso V1 (7 canales, 64 Hz, paso 916 B) y
    Proceso V2 (16 canales, 64 Hz, paso 2068/2077 B) a MiniSEED (`STEIM1`).
    """
    res = {'t_inicio': None, 'estaciones': [], 'mseed_creados': 0, 'duracion_s': 0.0}
    if not raw or len(raw) < 64:
        return res

    idx_primera = raw.find(MARCA_TRAMA_SIS)
    if idx_primera < 0:
        return res

    nchan = struct.unpack("<H", raw[6:8])[0]
    if nchan <= 0 or nchan > 32:
        nchan = 16

    # Extraer códigos de estación de 4 letras desde etiquetas b'\x08\x00' de cabecera
    mapa_cod_validos = set(str(c).strip().upper() for c in parametros.get('CODIGO', []))
    codigos_canales = []
    pos = 0
    while pos + 4 < idx_primera:
        if raw[pos:pos + 2] == b"\x08\x00":
            ln = struct.unpack("<H", raw[pos + 2:pos + 4])[0]
            if pos + 4 + ln <= idx_primera:
                texto = raw[pos + 4:pos + 4 + ln].decode("latin-1", errors="ignore").strip()
                if len(texto) == 4 and (texto.upper() in mapa_cod_validos or texto.upper() in ALIAS_ESTACIONES_HISTORICAS or texto == "____"):
                    codigos_canales.append(mapear_codigo_estacion(texto))
                    if len(codigos_canales) >= nchan:
                        break
                pos += 4 + ln
                continue
        pos += 1

    t_inicio = fecha_desde_nombre_archivo(nombre_sis)
    if t_inicio is None:
        return res

    # Verificar si justo antes de la primera trama hay segundo exacto del día
    ventana_prev = raw[max(0, idx_primera - 16):idx_primera]
    m_seg = re.search(rb"\x08\x00\x05\x00(\d{5})", ventana_prev)
    if m_seg:
        try:
            seg_dia = int(m_seg.group(1).decode("ascii"))
            if 0 <= seg_dia < 86400:
                t_inicio = UTCDateTime(t_inicio.year, t_inicio.month, t_inicio.day, 0, 0, 0) + seg_dia
        except Exception:
            pass

    bytes_datos_trama = 64 * nchan * 2
    paso_esperado = 20 + bytes_datos_trama
    idx_segunda = raw.find(MARCA_TRAMA_SIS, idx_primera + 20)
    paso_trama = (idx_segunda - idx_primera) if idx_segunda > idx_primera else paso_esperado
    if paso_trama < paso_esperado or paso_trama > paso_esperado + 32:
        paso_trama = paso_esperado

    n_segs = (len(raw) - idx_primera) // paso_trama
    if n_segs <= 0:
        return res

    datos_canales = [np.empty(n_segs * 64, dtype=np.int32) for _ in range(nchan)]
    for s_i in range(n_segs):
        off = idx_primera + s_i * paso_trama + 20
        bloque = raw[off:off + bytes_datos_trama]
        if len(bloque) < bytes_datos_trama:
            n_segs = s_i
            break
        arr = np.frombuffer(bloque, dtype="<i2").reshape(64, nchan)
        i0 = s_i * 64
        i1 = i0 + 64
        for ch in range(nchan):
            datos_canales[ch][i0:i1] = arr[:, ch]

    if n_segs <= 0:
        return res

    res['t_inicio'] = t_inicio
    res['duracion_s'] = float(n_segs)
    sufijo_ms = f"_{t_inicio.strftime('%Y%m%d_%H%M%S')}.mseed"
    os.makedirs(dir_eventos, exist_ok=True)

    vistos = set()
    for ch, cod in enumerate(codigos_canales):
        if not cod or cod in vistos or ch >= nchan:
            continue
        vistos.add(cod)
        res['estaciones'].append(cod)
        ruta_ms = os.path.join(dir_eventos, cod + sufijo_ms)
        if not sobrescribir and os.path.isfile(ruta_ms):
            continue
        tr = Trace(data=datos_canales[ch][:n_segs * 64])
        tr.stats.network = "RS"
        tr.stats.station = cod
        tr.stats.channel = "EHZ"
        tr.stats.sampling_rate = 64.0
        tr.stats.starttime = t_inicio
        Stream([tr]).write(ruta_ms, format="MSEED", encoding="STEIM1", reclen=512)
        res['mseed_creados'] += 1

    return res


def _crear_dia_vacio_historico(dirs: dict, fecha_larga: str, parametros: dict) -> None:
    """Crea la estructura completa de un día sin eventos (idéntica a C:\\DIA)."""
    for k_dir in (
        'Directorio_base', 'Directorio_dia', 'Directorio_eventos',
        'Directorio_registros', 'Directorio_fastHypo', 'Directorio_reportes',
        'Directorio_acelerogramas',
    ):
        os.makedirs(dirs[k_dir], exist_ok=True)

    dir_base = dirs['Directorio_base']
    dir_rep = dirs['Directorio_reportes']

    ruta_csv = os.path.join(dir_base, f"{fecha_larga}000000.csv")
    if not os.path.isfile(ruta_csv):
        Path(ruta_csv).write_text("", encoding="utf-8")

    ruta_xml = os.path.join(dir_base, f"{fecha_larga}000000.xml")
    if not os.path.isfile(ruta_xml):
        Path(ruta_xml).write_text("<?xml version='1.0' encoding='utf-8'?>\n<sismo />", encoding="utf-8")

    ruta_cat = os.path.join(dir_base, f"{fecha_larga}000000_cat.csv")
    if not os.path.isfile(ruta_cat):
        escritura_archivo(ruta_cat, [[
            "Id", "anio", "mes", "dia", "hora", "min", "seg", "lat", "long", "prof",
            "rms", "e-x", "e-y", "e-0", "e-z", "Mag", "Tipo Mag", "Fuente", "ruta", "Ubicacion",
        ]])

    ruta_rep = os.path.join(dir_base, f"{fecha_larga}000000_rep.csv")
    if not os.path.isfile(ruta_rep):
        escritura_archivo(ruta_rep, [[
            "0", "Fecha; Hora (UTC)", "Evento", "Magn.", "Prof.(km)", "Lat.", "Long.", "Ubicación",
        ]])

    ruta_res = os.path.join(dir_base, f"{fecha_larga}000000_res.csv")
    if not os.path.isfile(ruta_res):
        escritura_archivo(ruta_res, [
            ["SISMO", "FF", "FC", "TELESISMOS", "Local_CONTROL", "INDEFINIDO", "Ruido"],
            ["0", "0", "0", "0", "0", "0", "0"],
        ])

    ruta_est = os.path.join(dir_base, f"{fecha_larga}_estaciones.csv")
    generar_archivo_estaciones_desde_catalogo(ruta_est, ["GUAL", "PUCA", "HUAJ", "CHAI", "CHAD", "ACAN"], parametros)

    ruta_resp = os.path.join(dir_rep, f"{fecha_larga}_resp.csv")
    if not os.path.isfile(ruta_resp):
        escritura_archivo(ruta_resp, [
            ["RESPONSABLE", "HORA", "TOT.", "SIS.", "FF", "FC", "IND.", "TEL.",
             "Local_CONTROL.", "Ruido", "3 est", "4 est", "5 est", "6 est", "7 est", "8 est"],
            ["RSA_HIST", "12H", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0"],
            ["RSA_HIST", "18H", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0"],
            ["RSA_HIST", "24H", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", "0"],
        ])

    ruta_tiemp = os.path.join(dir_rep, f"{fecha_larga}_tiempos.csv")
    if not os.path.isfile(ruta_tiemp):
        escritura_archivo(ruta_tiemp, [
            ["RSA_HIST", "12H", "0", "0", "0", "0", "0", "0", "0", "0"],
            ["RSA_HIST", "18H", "0", "0", "0", "0", "0", "0", "0", "0"],
            ["RSA_HIST", "24H", "0", "0", "0", "0", "0", "0", "0", "0"],
        ])


# ===========================================================================
# MOTOR DE MIGRACIÓN ANUAL (1995-2000)
# ===========================================================================
def migrar_anio_historico_rsa(
    dir_anio_origen: str,
    dir_destino_dia: str,
    parametros: dict,
    sobrescribir_mseed: bool = False,
    completar_dias_vacios: bool = True,
    progreso_cb=None,
    cancelar_cb=None,
) -> dict:
    """
    Migra un año histórico completo (`Z:\\DATA-RSA\\1995` .. `2000`) hacia
    `dir_destino_dia` (ej. `C:\\DIA\\HISTORICO_1995_2000\\DIA`) en formato moderno 4D.
    """
    validar_destino_historico(dir_destino_dia, dir_origen=dir_anio_origen)
    raiz_dest = str(dir_destino_dia).rstrip("/\\") + "/"

    m_anio = re.search(r"(19\d{2}|20\d{2})", os.path.basename(dir_anio_origen))
    anio_carpeta = int(m_anio.group(1)) if m_anio else None

    mapa_cod_idx = {str(c).strip().upper(): i for i, c in enumerate(parametros.get('CODIGO', []))}
    componentes = parametros.get('COMPONENTE', [])
    total_est = min(101, len(parametros.get('CODIGO', [])))

    res = {
        'dias_procesados': 0,
        'dias_vacios_creados': 0,
        'wva_convertidos': 0,
        'suds_convertidos': 0,
        'sis_convertidos': 0,
        'mseed_creados': 0,
        'fasthypo_copiados': 0,
        'errores': 0,
        'cancelado': False,
    }

    # 1) Recolectar fuentes por día (Y, M, D): ondas (sueltas o dentro de .zip) y archivos fastHypo
    #    Cada onda se representa como ('file'|'zip', ruta_fuente, miembro_zip, tipo, nombre_archivo, t_ixa_opt)
    por_dia = {}

    def _asegurar_dia(ymd):
        if ymd not in por_dia:
            por_dia[ymd] = {'ondas': [], 'fasthypo': [], 'fas': []}
        return por_dia[ymd]

    # Primero recolectar todos los .IXA sueltos para resolver timestamps exactos de .WVA sueltos
    mapa_ixa_global = {}
    for r_act, _ds, fs in os.walk(dir_anio_origen):
        for f in fs:
            if f.lower().endswith(".ixa"):
                try:
                    txt = Path(os.path.join(r_act, f)).read_text(encoding="latin-1", errors="ignore")
                    mapa_ixa_global.update(parsear_indice_ixa(txt))
                except OSError:
                    pass

    # Recorrer archivos sueltos y .ZIP
    pat_lps = re.compile(r"^(\d{2})(\d{2})(\d{2})\.(\d{2})([lps])$", re.IGNORECASE)
    for r_act, _ds, fs in os.walk(dir_anio_origen):
        for f in fs:
            if cancelar_cb and cancelar_cb():
                res['cancelado'] = True
                return res
            fl = f.lower()
            ruta_f = os.path.join(r_act, f)

            if fl.endswith(".zip"):
                try:
                    with zipfile.ZipFile(ruta_f, "r") as zf:
                        # Leer .IXA dentro del ZIP si existe
                        mapa_ixa_zip = dict(mapa_ixa_global)
                        for zi in zf.infolist():
                            if not zi.is_dir() and zi.filename.lower().endswith(".ixa"):
                                try:
                                    mapa_ixa_zip.update(parsear_indice_ixa(zf.read(zi.filename).decode("latin-1", errors="ignore")))
                                except Exception:
                                    pass
                        for zi in zf.infolist():
                            if zi.is_dir():
                                continue
                            nom_z = os.path.basename(zi.filename)
                            nzl = nom_z.lower()
                            if nzl.endswith(".wva"):
                                t_ixa = mapa_ixa_zip.get(nom_z.upper())
                                t0 = t_ixa or fecha_desde_nombre_archivo(nom_z, anio_carpeta)
                                if t0:
                                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                                        ('zip', ruta_f, zi.filename, 'wva', nom_z, t_ixa)
                                    )
                            elif nzl.endswith(".dmx"):
                                t0 = fecha_desde_nombre_archivo(nom_z, anio_carpeta)
                                if t0:
                                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                                        ('zip', ruta_f, zi.filename, 'suds', nom_z, None)
                                    )
                            elif nzl.endswith(".sis"):
                                t0 = fecha_desde_nombre_archivo(nom_z, anio_carpeta)
                                if t0:
                                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                                        ('zip', ruta_f, zi.filename, 'sis', nom_z, None)
                                    )
                except Exception:
                    res['errores'] += 1
                continue

            if fl.endswith(".wva"):
                t_ixa = mapa_ixa_global.get(f.upper())
                t0 = t_ixa or fecha_desde_nombre_archivo(f, anio_carpeta)
                if t0:
                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                        ('file', ruta_f, "", 'wva', f, t_ixa)
                    )
            elif fl.endswith(".dmx"):
                t0 = fecha_desde_nombre_archivo(f, anio_carpeta)
                if t0:
                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                        ('file', ruta_f, "", 'suds', f, None)
                    )
            elif fl.endswith(".sis"):
                t0 = fecha_desde_nombre_archivo(f, anio_carpeta)
                if t0:
                    _asegurar_dia((t0.year, t0.month, t0.day))['ondas'].append(
                        ('file', ruta_f, "", 'sis', f, None)
                    )
            elif fl.endswith(".fas"):
                t0 = fecha_desde_nombre_archivo(f, anio_carpeta)
                if t0:
                    _asegurar_dia((t0.year, t0.month, t0.day))['fas'].append((f, ruta_f, t0))
            elif fl.endswith(".rsa"):
                stem_r = Path(f).stem.rstrip("abc")
                if len(stem_r) >= 8 and stem_r[:8].isdigit() and anio_carpeta:
                    try:
                        mm_r, dd_r = int(stem_r[0:2]), int(stem_r[2:4])
                        date(anio_carpeta, mm_r, dd_r)
                        _asegurar_dia((anio_carpeta, mm_r, dd_r))['fasthypo'].append((f, ruta_f, 'rsa'))
                    except ValueError:
                        pass
            elif pat_lps.match(f) and anio_carpeta:
                ml = pat_lps.match(f)
                mm_l, dd_l, _hh_l, _mi_l, tipo_l = ml.groups()
                try:
                    date(anio_carpeta, int(mm_l), int(dd_l))
                    _asegurar_dia((anio_carpeta, int(mm_l), int(dd_l)))['fasthypo'].append((f, ruta_f, tipo_l.lower()))
                except ValueError:
                    pass
            elif fl.startswith("phase") and anio_carpeta:
                # PhaseDDH.Hmm -> asociar si conocemos el mes por la carpeta padre
                m_mes = re.search(r"RSA\d{4}(\d{2})", ruta_f, re.IGNORECASE)
                m_dia = re.match(r"phase(\d{2})", fl)
                if m_mes and m_dia:
                    try:
                        mm_p, dd_p = int(m_mes.group(1)), int(m_dia.group(1))
                        date(anio_carpeta, mm_p, dd_p)
                        _asegurar_dia((anio_carpeta, mm_p, dd_p))['fasthypo'].append((f, ruta_f, 'phase'))
                    except ValueError:
                        pass

    dias_ordenados = sorted(por_dia.keys())
    total_dias = max(1, len(dias_ordenados))

    # 2) Procesar cada día con datos
    for idx_d, (anio, mes, dia) in enumerate(dias_ordenados, start=1):
        if cancelar_cb and cancelar_cb():
            res['cancelado'] = True
            return res

        info_dia = por_dia[(anio, mes, dia)]
        fecha_larga = f"{anio:04d}{mes:02d}{dia:02d}"
        if progreso_cb:
            progreso_cb(idx_d, total_dias, f"[{anio}] {anio:04d}-{mes:02d}-{dia:02d} ({len(info_dia['ondas'])} ondas)")

        archivo_base = os.path.join(raiz_dest, f"{fecha_larga}000000")
        dirs = obtener_directorios(archivo_base)
        validar_destino_historico(dir_destino_dia, dir_origen=dir_anio_origen, dirs_resueltos=dirs)

        for k_dir in (
            'Directorio_base', 'Directorio_dia', 'Directorio_eventos',
            'Directorio_registros', 'Directorio_fastHypo', 'Directorio_reportes',
            'Directorio_acelerogramas',
        ):
            os.makedirs(dirs[k_dir], exist_ok=True)

        # Copiar archivos fastHypo (.L, .P, .S, .RSA, Phase*)
        # Si existe MMDDHH.mmL pero no MMDDHHmm.rsa, copiar también como MMDDHHmm.rsa para compatibilidad
        claves_min_loc = set()
        for nom_fh, ruta_fh, tipo_fh in info_dia['fasthypo']:
            dest_fh = os.path.join(dirs['Directorio_fastHypo'], nom_fh)
            if not os.path.isfile(dest_fh):
                try:
                    shutil.copy2(ruta_fh, dest_fh)
                    res['fasthypo_copiados'] += 1
                except OSError:
                    pass
            if tipo_fh == 'rsa':
                normalizar_rsa_historico(dest_fh)
                claves_min_loc.add(Path(nom_fh).stem.rstrip("abc")[:8])
            elif tipo_fh == 'l':
                ml = pat_lps.match(nom_fh)
                if ml:
                    mm_l, dd_l, hh_l, mi_l, _ = ml.groups()
                    clave8 = f"{mm_l}{dd_l}{hh_l}{mi_l}"
                    claves_min_loc.add(clave8)
                    dest_rsa_eq = os.path.join(dirs['Directorio_fastHypo'], f"{clave8}.rsa")
                    if not os.path.isfile(dest_rsa_eq):
                        try:
                            shutil.copy2(ruta_fh, dest_rsa_eq)
                            normalizar_rsa_historico(dest_rsa_eq)
                        except OSError:
                            pass

        # Copiar .fas si existen
        fas_por_norm = set()
        for _nom_fas, ruta_fas, t_fas in info_dia['fas']:
            norm_fas = f"{t_fas.strftime('%Y%m%d_%H%M%S')}.fas"
            fas_por_norm.add(norm_fas)
            dest_fas = os.path.join(dirs['Directorio_dia'], norm_fas)
            if not os.path.isfile(dest_fas):
                try:
                    shutil.copy2(ruta_fas, dest_fas)
                except OSError:
                    pass

        # Decodificar cada onda a MiniSEED (evitando duplicados por timestamp+estaciones)
        eventos_dia = {}  # norm_sis -> {'estaciones': set, 'tiene_fas': bool, 't_inicio': UTCDateTime}
        estaciones_del_dia = []
        zip_cache = {}
        try:
            for origen_tipo, ruta_src, miembro_z, fmt, nom_arch, t_ixa in info_dia['ondas']:
                try:
                    if origen_tipo == 'file':
                        raw = Path(ruta_src).read_bytes()
                    else:
                        if ruta_src not in zip_cache:
                            zip_cache[ruta_src] = zipfile.ZipFile(ruta_src, "r")
                        raw = zip_cache[ruta_src].read(miembro_z)
                except Exception:
                    res['errores'] += 1
                    continue

                if fmt == 'wva':
                    dec = decodificar_wva_a_mseed(raw, nom_arch, dirs['Directorio_eventos'], t_ixa, sobrescribir=sobrescribir_mseed)
                    if dec['estaciones']:
                        res['wva_convertidos'] += 1
                elif fmt == 'suds':
                    dec = decodificar_suds_a_mseed(raw, dirs['Directorio_eventos'], sobrescribir=sobrescribir_mseed)
                    if dec['estaciones']:
                        res['suds_convertidos'] += 1
                elif fmt == 'sis':
                    dec = decodificar_sis_v1_v2_a_mseed(raw, nom_arch, dirs['Directorio_eventos'], parametros, sobrescribir=sobrescribir_mseed)
                    if dec['estaciones']:
                        res['sis_convertidos'] += 1
                        # Conservar también el .sis original en dia/ con nombre 4D
                        if dec['t_inicio'] is not None:
                            dest_sis_4d = os.path.join(dirs['Directorio_dia'], f"{dec['t_inicio'].strftime('%Y%m%d_%H%M%S')}.sis")
                            if not os.path.isfile(dest_sis_4d):
                                try:
                                    Path(dest_sis_4d).write_bytes(raw)
                                except OSError:
                                    pass
                else:
                    continue

                res['mseed_creados'] += dec['mseed_creados']
                if dec['t_inicio'] is not None and dec['estaciones']:
                    norm_sis = f"{dec['t_inicio'].strftime('%Y%m%d_%H%M%S')}.sis"
                    ev = eventos_dia.setdefault(norm_sis, {'estaciones': set(), 't_inicio': dec['t_inicio']})
                    ev['estaciones'].update(dec['estaciones'])
                    estaciones_del_dia.extend(dec['estaciones'])
        finally:
            for zf in zip_cache.values():
                try:
                    zf.close()
                except Exception:
                    pass

        # Generar AAAAMMDD_estaciones.csv limpio incluyendo estaciones de los .rsa del día
        estaciones_del_dia.extend(extraer_estaciones_desde_rsas(dirs['Directorio_fastHypo']))
        ruta_est = os.path.join(dirs['Directorio_base'], f"{fecha_larga}_estaciones.csv")
        generar_archivo_estaciones_desde_catalogo(ruta_est, estaciones_del_dia, parametros)

        # Armar AAAAMMDD000000.csv (104 columnas, tokens de 12 caracteres)
        filas_csv = []
        for idx_ev, norm_sis in enumerate(sorted(eventos_dia.keys()), start=1):
            ev = eventos_dia[norm_sis]
            t_ev = ev['t_inicio']
            k1 = t_ev.strftime("%m%d%H%M")
            k2 = (t_ev + 60).strftime("%m%d%H%M")
            k0 = (t_ev - 60).strftime("%m%d%H%M")
            es_sismo = (
                (Path(norm_sis).stem + ".fas") in fas_por_norm
                or k1 in claves_min_loc
                or k2 in claves_min_loc
                or k0 in claves_min_loc
            )
            tipo_ev = "SISMO" if es_sismo else "FF"
            guiones = ['-'] * total_est
            for cod in ev['estaciones']:
                idx_c = mapa_cod_idx.get(cod)
                if idx_c is not None and idx_c < total_est:
                    canal = str(componentes[idx_c]).strip() or '1'
                    guiones[idx_c] = f"{cod}{canal}1000000"
            filas_csv.append([str(idx_ev), norm_sis, tipo_ev] + guiones)

        ruta_csv_4d = os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000.csv")
        if filas_csv:
            escritura_archivo(ruta_csv_4d, filas_csv)
            try:
                reconstruir_eventos_dia(
                    archivo=archivo_base,
                    responsable="RSA_HIST",
                    sobrescribir_existentes=False,
                    solo_presentes_en_csv=True,
                    reconstruir_sis=False,
                    regenerar_consolidado_dia=True,
                    regenerar_pdf_diario=False,
                    normalizar_4_digitos=True,
                    parametros=parametros,
                )
            except Exception as exc:
                res['errores'] += 1
                print(f"Aviso reconstruyendo {fecha_larga}: {exc}")
        else:
            _crear_dia_vacio_historico(dirs, fecha_larga, parametros)

        res['dias_procesados'] += 1

    # 3) Completar días calendario sin eventos del año si está habilitado
    if completar_dias_vacios and anio_carpeta:
        cur = date(anio_carpeta, 1, 1)
        fin = date(anio_carpeta, 12, 31)
        while cur <= fin:
            if cancelar_cb and cancelar_cb():
                res['cancelado'] = True
                return res
            if (cur.year, cur.month, cur.day) not in por_dia:
                fecha_larga = cur.strftime("%Y%m%d")
                archivo_base = os.path.join(raiz_dest, f"{fecha_larga}000000")
                dirs = obtener_directorios(archivo_base)
                validar_destino_historico(dir_destino_dia, dir_origen=dir_anio_origen, dirs_resueltos=dirs)
                if not os.path.isfile(os.path.join(dirs['Directorio_base'], f"{fecha_larga}000000.csv")):
                    _crear_dia_vacio_historico(dirs, fecha_larga, parametros)
                    res['dias_vacios_creados'] += 1
            cur += timedelta(days=1)

    return res


# ===========================================================================
# HILO EN SEGUNDO PLANO (QThread)
# ===========================================================================
class HiloMigradorHistorico(QThread):
    progreso = pyqtSignal(int, int, str)
    bitacora = pyqtSignal(str)
    finalizado = pyqtSignal(dict)

    def __init__(self, carpetas_anios, dir_destino_dia, sobrescribir_mseed=False, completar_vacios=True, parent=None):
        super().__init__(parent)
        self.carpetas_anios = list(carpetas_anios or [])
        self.dir_destino_dia = dir_destino_dia
        self.sobrescribir_mseed = bool(sobrescribir_mseed)
        self.completar_vacios = bool(completar_vacios)
        self._cancelado = False

    def solicitar_cancelacion(self):
        self._cancelado = True

    def esta_cancelado(self):
        return self._cancelado

    def run(self):
        resumen = {'ok': False, 'cancelado': False, 'mensaje': ''}
        try:
            parametros = parametros_estaciones()
            tot = {'dias': 0, 'vacios': 0, 'wva': 0, 'suds': 0, 'sis': 0, 'ms': 0, 'fh': 0, 'err': 0}

            for carpeta in self.carpetas_anios:
                if self._cancelado:
                    resumen['cancelado'] = True
                    resumen['mensaje'] = "Migración cancelada por el usuario."
                    self.finalizado.emit(resumen)
                    return

                nom_a = os.path.basename(carpeta)
                self.bitacora.emit(f"\n=== Migrando año {nom_a} -> {self.dir_destino_dia} ===")

                def _cb(i_d, n_d, txt):
                    self.progreso.emit(i_d, n_d, txt)

                r = migrar_anio_historico_rsa(
                    dir_anio_origen=carpeta,
                    dir_destino_dia=self.dir_destino_dia,
                    parametros=parametros,
                    sobrescribir_mseed=self.sobrescribir_mseed,
                    completar_dias_vacios=self.completar_vacios,
                    progreso_cb=_cb,
                    cancelar_cb=self.esta_cancelado,
                )
                tot['dias'] += r['dias_procesados']
                tot['vacios'] += r['dias_vacios_creados']
                tot['wva'] += r['wva_convertidos']
                tot['suds'] += r['suds_convertidos']
                tot['sis'] += r['sis_convertidos']
                tot['ms'] += r['mseed_creados']
                tot['fh'] += r['fasthypo_copiados']
                tot['err'] += r['errores']
                self.bitacora.emit(
                    f"✓ {nom_a}: {r['dias_procesados']} días con datos | {r['dias_vacios_creados']} días vacíos | "
                    f"WVA={r['wva_convertidos']} | SUDS={r['suds_convertidos']} | SIS={r['sis_convertidos']} | "
                    f"MSEED={r['mseed_creados']} | fastHypo={r['fasthypo_copiados']} | err={r['errores']}"
                )

            resumen['ok'] = True
            resumen['mensaje'] = (
                f"Migración 1995–2000 finalizada: {tot['dias']} días con datos | {tot['vacios']} días vacíos | "
                f"{tot['wva']} WVA + {tot['suds']} SUDS + {tot['sis']} SIS -> {tot['ms']} .mseed | "
                f"{tot['fh']} archivos fastHypo | {tot['err']} errores."
            )
            self.bitacora.emit(f"\n=== {resumen['mensaje']} ===")
        except Exception as exc:
            resumen['mensaje'] = f"Error inesperado: {exc}"
            self.bitacora.emit(f"❌ {resumen['mensaje']}")
        self.finalizado.emit(resumen)


# ===========================================================================
# INTERFAZ GRÁFICA PRINCIPAL
# ===========================================================================
class VentanaMigradorHistoricoRSA(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Migrador Histórico RSA (1995–2002) — WVA / PC-SUDS / SIS -> DIA 4D")
        self.resize(920, 660)
        self.hilo = None
        self._construir_ui()
        self._poblar_anios()

    def _construir_ui(self):
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setSpacing(10)
        lay.setContentsMargins(14, 12, 14, 12)

        lbl_tit = QLabel("Migrador Independiente Base Histórica RSA (1995–2002)")
        lbl_tit.setStyleSheet("font-size: 13pt; font-weight: bold; color: #1565C0;")
        lay.addWidget(lbl_tit)

        lbl_sub = QLabel(
            "Lee directamente carpetas y archivos .ZIP de Z:\\DATA-RSA (sin descomprimir ni modificar Z:) "
            "y decodifica .WVA (IASPEI), .DMX (PC-SUDS v6), .sis (Proceso V1/V2) y archivos FASTHYPO (.L/.P/.S/.RSA) "
            "hacia una carpeta DIA destino aislada (nunca toca C:\\DIA principal)."
        )
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("color: #455A64; font-size: 9pt;")
        lay.addWidget(lbl_sub)

        grp_cfg = QGroupBox("Configuración de Origen y Destino")
        g = QGridLayout(grp_cfg)

        g.addWidget(QLabel("Origen histórico (DATA-RSA):"), 0, 0)
        self.txt_origen = QLineEdit(r"Z:\DATA-RSA")
        g.addWidget(self.txt_origen, 0, 1)
        btn_ex1 = QPushButton("Examinar...")
        btn_ex1.clicked.connect(self._elegir_origen)
        g.addWidget(btn_ex1, 0, 2)

        g.addWidget(QLabel("Destino DIA aislado:"), 1, 0)
        self.txt_destino = QLineEdit(r"C:\PRUEBA\DIA")
        g.addWidget(self.txt_destino, 1, 1)
        btn_ex2 = QPushButton("Examinar...")
        btn_ex2.clicked.connect(self._elegir_destino)
        g.addWidget(btn_ex2, 1, 2)

        g.addWidget(QLabel("Años a migrar (1995–2002):"), 2, 0)
        self.lista_anios = QListWidget()
        self.lista_anios.setMaximumHeight(150)
        g.addWidget(self.lista_anios, 2, 1, 1, 2)

        self.chk_vacios = QCheckBox("Completar días calendario sin eventos (estructura completa compatible con Procesamiento)")
        self.chk_vacios.setChecked(True)
        g.addWidget(self.chk_vacios, 3, 0, 1, 3)

        self.chk_sobrescribir = QCheckBox("Sobrescribir archivos .mseed existentes")
        g.addWidget(self.chk_sobrescribir, 4, 0, 1, 3)

        self.btn_iniciar = QPushButton("Migrar Años Seleccionados a Formato Moderno DIA (4D)")
        self.btn_iniciar.setMinimumHeight(36)
        self.btn_iniciar.setStyleSheet("font-weight: bold; background-color: #2E7D32; color: white;")
        self.btn_iniciar.clicked.connect(self._lanzar_migracion)
        g.addWidget(self.btn_iniciar, 5, 0, 1, 3)

        lay.addWidget(grp_cfg)

        grp_p = QGroupBox("Progreso y Bitácora")
        lp = QVBoxLayout(grp_p)
        self.lbl_estado = QLabel("Listo.")
        lp.addWidget(self.lbl_estado)
        self.barra = QProgressBar()
        self.barra.setFormat("%v / %m (%p%)")
        lp.addWidget(self.barra)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt;")
        lp.addWidget(self.txt_log)
        lay.addWidget(grp_p, 1)

        pie = QHBoxLayout()
        pie.addStretch(1)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.setMinimumHeight(32)
        self.btn_cancelar.clicked.connect(self._cancelar)
        pie.addWidget(self.btn_cancelar)
        self.btn_cerrar = QPushButton("Cerrar")
        self.btn_cerrar.setMinimumHeight(32)
        self.btn_cerrar.clicked.connect(self.close)
        pie.addWidget(self.btn_cerrar)
        lay.addLayout(pie)

        self.setCentralWidget(central)

    def _elegir_origen(self):
        d = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta DATA-RSA", self.txt_origen.text().strip())
        if d:
            self.txt_origen.setText(os.path.normpath(d))
            self._poblar_anios()

    def _elegir_destino(self):
        d = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta DIA destino aislada", self.txt_destino.text().strip())
        if d:
            self.txt_destino.setText(os.path.normpath(d))

    def _poblar_anios(self):
        self.lista_anios.clear()
        base = self.txt_origen.text().strip()
        if not os.path.isdir(base):
            return
        for anio in range(1995, 2003):
            p = os.path.join(base, str(anio))
            if os.path.isdir(p):
                it = QListWidgetItem(str(anio))
                it.setData(256, p)
                it.setCheckState(2)  # Checked
                self.lista_anios.addItem(it)

    def _confirmar_destino_con_usuario(self, dir_origen, dir_destino, anios_txt) -> bool:
        try:
            dest_res = validar_destino_historico(dir_destino, dir_origen=dir_origen)
            dirs_prueba = obtener_directorios(os.path.join(str(dest_res), "19990101000000"))
            validar_destino_historico(str(dest_res), dir_origen=dir_origen, dirs_resueltos=dirs_prueba)
        except Exception as exc:
            QMessageBox.critical(self, "Destino bloqueado por seguridad", f"No se puede ejecutar:\n\n{exc}")
            return False

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Autorización obligatoria — Carpeta DIA destino")
        msg.setText(
            f"<b>Confirme la carpeta DIA destino para la migración histórica</b><br><br>"
            f"<b>Años seleccionados:</b> {anios_txt}<br>"
            f"<b>Carpeta DIA destino verificada:</b><br>"
            f"<span style='color:#B71C1C; font-size:11pt; font-family:Consolas,monospace;'>"
            f"{dirs_prueba['Directorio_trabajo']}</span>"
        )
        msg.setInformativeText(
            f"Origen (solo lectura): {dir_origen}\n\n"
            f"Ejemplo real de ruta donde se guardarán los archivos:\n"
            f"  {dirs_prueba['Directorio_base']}\n\n"
            f"Verificación de seguridad: C:\\DIA principal y Z:\\DATA-RSA NO serán modificados.\n\n"
            f"¿Autoriza continuar y escribir únicamente dentro de esta carpeta DIA?"
        )
        btn_si = msg.addButton("Sí, autorizo continuar", QMessageBox.AcceptRole)
        btn_no = msg.addButton("Cancelar", QMessageBox.RejectRole)
        msg.setDefaultButton(btn_no)
        msg.exec_()
        return msg.clickedButton() == btn_si

    def _lanzar_migracion(self):
        orig = self.txt_origen.text().strip()
        dest = self.txt_destino.text().strip()
        if not os.path.isdir(orig):
            QMessageBox.warning(self, "Origen inválido", "La carpeta origen Z:\\DATA-RSA no existe o no está conectada.")
            return
        seleccionadas = []
        for i in range(self.lista_anios.count()):
            it = self.lista_anios.item(i)
            if it.checkState() == 2:
                seleccionadas.append(it.data(256))
        if not seleccionadas:
            QMessageBox.warning(self, "Sin años", "Marque al menos un año (1995–2000) para migrar.")
            return

        anios_txt = ", ".join(os.path.basename(p) for p in seleccionadas)
        if not self._confirmar_destino_con_usuario(orig, dest, anios_txt):
            return

        self.txt_log.clear()
        self.barra.setRange(0, 1)
        self.barra.setValue(0)
        self.btn_iniciar.setEnabled(False)
        self.btn_cancelar.setEnabled(True)
        self.btn_cerrar.setEnabled(False)

        self.hilo = HiloMigradorHistorico(
            carpetas_anios=seleccionadas,
            dir_destino_dia=dest,
            sobrescribir_mseed=self.chk_sobrescribir.isChecked(),
            completar_vacios=self.chk_vacios.isChecked(),
            parent=self,
        )
        self.hilo.progreso.connect(lambda a, t, m: (self.barra.setMaximum(max(1, t)), self.barra.setValue(a), self.lbl_estado.setText(m)))
        self.hilo.bitacora.connect(self.txt_log.appendPlainText)
        self.hilo.finalizado.connect(self._al_finalizar)
        self.hilo.start()

    def _cancelar(self):
        if self.hilo and self.hilo.isRunning():
            self.hilo.solicitar_cancelacion()
            self.btn_cancelar.setEnabled(False)
            self.lbl_estado.setText("Cancelando al terminar el día actual...")

    def _al_finalizar(self, res: dict):
        self.btn_iniciar.setEnabled(True)
        self.btn_cancelar.setEnabled(False)
        self.btn_cerrar.setEnabled(True)
        self.lbl_estado.setText(res.get('mensaje', 'Finalizado.'))
        if res.get('ok'):
            QMessageBox.information(self, "Migrador Histórico RSA", res.get('mensaje', 'Completado.'))
        elif not res.get('cancelado'):
            QMessageBox.warning(self, "Aviso", res.get('mensaje', 'Inconveniente.'))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = VentanaMigradorHistoricoRSA()
    win.show()
    sys.exit(app.exec_())
