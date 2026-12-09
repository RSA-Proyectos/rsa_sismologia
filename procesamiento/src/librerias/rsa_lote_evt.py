# -*- coding: utf-8 -*-
"""
Gestor de lotes .EVT para Acel-RSA Python.

Integra el flujo operativo probado de `Insercion de estaciones EVT.py` con el
lector binario puro Python `kinemetrics_evt.py` (ingeniería inversa de
KW2ASC32.exe / KW2CNTS32.exe), eliminando la dependencia de VirtualBox:
- Deduplicación criptográfica SHA-1 e inventario CSV.
- Homologación oficial a los 18 códigos canónicos de 4 letras de la RSA.
- Corrección automática de relojes reseteados a 1980 (por ruta o mtime).
- Contraste temporal contra catálogos diarios DIA/ o catálogos CSV.
- Conversión a obspy.Stream y escritura MiniSEED atómica sin pérdida
  (reclen=512, STEIM1 para enteros / FLOAT32-FLOAT64 para punto flotante).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import csv
import hashlib
import os
from pathlib import Path
import re
import time
from typing import Callable, Dict, List, Optional, Tuple
import numpy as np
from obspy import Stream, Trace, UTCDateTime

from motores.rsa_kinemetrics_evt import (
    GRAVEDAD_CUENCA_GAL,
    RegistroEVT,
    leer_evt,
)


# Diccionarios canónicos de homologación de las 18 estaciones RSA
DICCIONARIO_ESTACIONES_EVT: Dict[str, str] = {
    "ACC1": "EEAS",
    "CHB": "CHAB",
    "CHC": "CHAC",
    "MZB": "MABA",
    "MZC": "MACI",
    "MZD": "MADE",
    "PABA": "DPBA",
    "PACI": "DPCI",
    "UCET": "UCET",
    "UDEC": "UCET",
}

DICCIONARIO_ESTACIONES_DIRECTORIO: Dict[str, str] = {
    "Azogues": "CICA",
    "CICA": "CICA",
    "ChaBase": "CHAB",
    "ChaCima": "CHAC",
    "Chanlbas": "CHAB",
    "Chanlcim": "CHAC",
    "ChanludBase": "CHAB",
    "ChanludCima": "CHAC",
    "EEAlNor": "EEAN",
    "EEALNor": "EEAN",
    "EEAlSur": "EEAS",
    "EEAltSur": "EEAS",
    "EEBase": "EEBA",
    "EEE-AltNort": "EEAN",
    "EEE-AltSur": "EEAS",
    "EEE-Base": "EEBA",
    "EEEBASE": "EEBA",
    "HUAJIBAM": "AHUA",
    "Huajibam": "AHUA",
    "Huajibamba": "AHUA",
    "Huajibamba-SSA": "AHUA",
    "MABA": "MABA",
    "MACI": "MACI",
    "MADE": "MADE",
    "MazarBas": "MABA",
    "MazarBase": "MABA",
    "MazarCim": "MACI",
    "MazarCima": "MACI",
    "MazarDer": "MADE",
    "Miraflo": "MIRA",
    "Miraflor": "MIRA",
    "Miraflores": "MIRA",
    "PauMed": "DPME",
    "PauteBas": "DPBA",
    "PauteBase": "DPBA",
    "PauteCim": "DPCI",
    "PauteCima": "DPCI",
    "Regcivil": "REGC",
    "UAzuay": "UDAZ",
    "UCCamp": "UCET",
    "UCcamp": "UCET",
    "UCET": "UCET",
    "UCoficin": "UCAO",
    "UDEC": "UCET",
}


# Ruta por defecto al catálogo oficial de estaciones de la RSA (solo lectura)
RUTA_ESTACIONES_CSV = Path(__file__).resolve().parent.parent.parent / "datos" / "estaciones.csv"
_CACHE_ESTACIONES: Optional[Dict[str, Dict[str, str]]] = None


def cargar_estaciones_oficiales(ruta_csv: Optional[Path] = None) -> Dict[str, Dict[str, str]]:
    """
    Lee `procesamiento/datos/estaciones.csv` (solo lectura) y devuelve un
    diccionario indexado por CODIGO en mayúsculas (`DPCI`, `CHAB`, `MABA`, etc.).
    """
    global _CACHE_ESTACIONES
    if ruta_csv is None and _CACHE_ESTACIONES is not None:
        return _CACHE_ESTACIONES

    archivo = ruta_csv or RUTA_ESTACIONES_CSV
    estaciones: Dict[str, Dict[str, str]] = {}
    if archivo.is_file():
        for enc in ("utf-8", "latin-1"):
            try:
                with archivo.open("r", encoding=enc, newline="") as fp:
                    lector = csv.reader(fp, delimiter=";")
                    next(lector, None)  # saltar encabezado
                    for fila in lector:
                        if len(fila) < 18:
                            continue
                        codigo = str(fila[2]).strip().upper()
                        if not codigo:
                            continue
                        estaciones[codigo] = {
                            "indice": str(fila[0]).strip(),
                            "nombre": str(fila[1]).strip(),
                            "codigo": codigo,
                            "sensor": str(fila[3]).strip(),
                            "componente": str(fila[6]).strip(),
                            "canal": str(fila[15]).strip(),
                            "red": str(fila[16]).strip() or "EC",
                            "muestreo": str(fila[17]).strip(),
                        }
                break
            except UnicodeDecodeError:
                continue

    if ruta_csv is None:
        _CACHE_ESTACIONES = estaciones
    return estaciones


def validar_estacion_en_catalogo(codigo: str) -> Tuple[bool, str]:
    """Verifica si `codigo` existe en `estaciones.csv` y retorna (existe, nombre_oficial)."""
    cod = str(codigo or "").strip().upper()
    est_dict = cargar_estaciones_oficiales()
    if cod in est_dict:
        return True, est_dict[cod].get("nombre", "")
    return False, ""


# Nombre estándar del archivo de depuración/clasificación a nivel de cada carpeta
NOMBRE_LOG_CARPETA = "clasificacion_evt.csv"

COLUMNAS_LOG_CARPETA = [
    "archivo",
    "estado_revision",
    "fecha_revision",
    "estacion",
    "nombre_estacion",
    "en_estaciones_csv",
    "serial",
    "fecha_inicio",
    "match_catalogo",
    "aviso_reset_1980",
    "tamano_bytes",
    "sha1",
    "duplicado_de",
    "mseed_exportado",
    "encoding_mseed",
    "estado_insercion_dia",
    "evento_dia_asociado",
    "ruta_mseed_dia",
    "error",
]


@dataclass
class ItemLoteEVT:
    """Representa un archivo dentro de la cola de depuración y análisis."""
    ruta: Path
    sha1: str = ""
    tamano_bytes: int = 0
    duplicado_de: str = ""
    estacion_sugerida: str = ""
    estacion_homologada: str = ""
    nombre_estacion_oficial: str = ""
    en_estaciones_csv: bool = False
    numero_serie: str = ""
    fecha_inicio: Optional[datetime] = None
    aviso_reset_1980: str = ""
    match_catalogo: str = ""
    tipo_catalogo: str = ""
    estado_revision: str = "Pendiente"  # Pendiente | Sismo | Ruido | Error
    fecha_revision: str = ""
    error: str = ""
    ruta_mseed_exportado: str = ""
    encoding_mseed: str = ""
    estado_insercion_dia: str = ""      # "" | "Insertado" | "No encontrado" | "Descartado" | "Error" | "Cruzada" | "Sin marcar" | "Cerca"
    en_catalogo_dia: str = ""           # "" | "SI" | "NO" | "PENDIENTE" | "DESCARTADO" | "CRUZADA" | "SIN_MARCAR" | "CERCA" | "RESET_1980"
    evento_dia_asociado: str = ""
    ruta_mseed_dia: str = ""
    es_copia_en_referencia: bool = False
    ruta_en_referencia: str = ""


# =============================================================================
# CONSTANTES DEL ÍNDICE MAESTRO COMPACTO (RAÍZ DE E:\Mi unidad\ACEL)
# =============================================================================
RUTA_ACEL_DEFECTO = Path(r"E:\Mi unidad\ACEL")
NOMBRE_INDICE_MAESTRO = "indice_maestro_evt.csv"
NOMBRE_CARPETA_REFERENCIA = "Acel-Reg todos"
NOMBRE_REPORTE_REFERENCIA = "referencia_acel_reg_todos.csv"
NOMBRE_CRUCE_EXTERNOS = "cruce_externos_vs_referencia.csv"
CARPETAS_EXCLUIDAS_ACEL = {"softwarekinemetrics", "reporte", "__pycache__", ".git", "obsoletos"}

COLUMNAS_INDICE_MAESTRO = [
    "ruta_relativa",
    "sha1",
    "estacion",
    "serial",
    "fecha_inicio",
    "reloj_reset",
    "estado_revision",
    "en_catalogo_dia",
    "evento_dia",
    "mseed_dia",
    "encoding_mseed",
]


def normalizar_codigo_estacion_evt(codigo: str) -> str:
    cod = str(codigo or "").strip().upper()
    return DICCIONARIO_ESTACIONES_EVT.get(cod, cod)


def normalizar_codigo_estacion_directorio(nombre: str) -> str:
    texto = str(nombre or "").strip()
    if texto in DICCIONARIO_ESTACIONES_DIRECTORIO:
        return DICCIONARIO_ESTACIONES_DIRECTORIO[texto]
    low = texto.lower()
    for k, v in DICCIONARIO_ESTACIONES_DIRECTORIO.items():
        if k.lower() == low:
            return v
    return texto


def sugerir_estacion_desde_ruta(ruta_archivo: Path) -> str:
    for parte in reversed(ruta_archivo.parts[:-1]):
        hom = normalizar_codigo_estacion_directorio(parte)
        if hom != parte:
            return hom
    return ""


def calcular_sha1(ruta_archivo: Path) -> str:
    h = hashlib.sha1()
    with ruta_archivo.open("rb") as fp:
        for bloque in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def detectar_reloj_reseteado(dt_inicio: datetime) -> str:
    """
    No altera la fecha real de la metadata del .EVT.
    Si el reloj del equipo vino reseteado (año 1980 o anterior a 1995),
    devuelve una marca explícita para clasificación posterior por comparación
    con el catálogo.
    """
    if dt_inicio.year <= 1995:
        return f"RELOJ_RESET ({dt_inicio:%Y-%m-%d %H:%M:%S})"
    return ""


def corregir_tiempo_reset_1980(dt_inicio: datetime, ruta_archivo: Path) -> Tuple[datetime, str]:
    """
    Mantiene intacta la fecha/hora de la metadata del .EVT (sin sustituirla por
    mtime ni por el nombre de carpeta) y solo devuelve la marca de reloj reseteado
    si el año es 1980 (o <= 1995).
    """
    return dt_inicio, detectar_reloj_reseteado(dt_inicio)


def buscar_evento_en_directorio_dia(
    dt_evento: datetime,
    directorio_dia: Optional[Path],
    tolerancia_min: int = 5,
) -> Tuple[str, str, Optional[datetime]]:
    """
    Contrasta `dt_evento` contra la matriz diaria de `DIA/` (`AAAAMMDD000000.csv`
    o `AAAAMMDD_estaciones.csv`) buscando el evento más cercano (`SISMO`, `FF`, `FC`)
    dentro de `tolerancia_min` minutos.
    """
    if not directorio_dia or not directorio_dia.is_dir():
        return "", "", None

    tag_dia = dt_evento.strftime("%Y%m%d")
    candidatos = [
        directorio_dia / dt_evento.strftime("%Y") / dt_evento.strftime("%m") / f"{tag_dia}000000.csv",
        directorio_dia / f"{tag_dia}000000.csv",
        directorio_dia / f"{tag_dia}_estaciones.csv",
    ]
    ruta_csv = next((p for p in candidatos if p.is_file()), None)
    if ruta_csv is None:
        return "", "", None

    tol_seg = int(tolerancia_min) * 60
    mejor_diff = float("inf")
    mejor_dt = None
    mejor_tipo = ""
    mejor_nombre = ""

    for enc in ("utf-8", "latin-1"):
        try:
            with ruta_csv.open("r", encoding=enc, newline="") as fp:
                lector = csv.reader(fp, delimiter=";")
                for fila in lector:
                    if not fila or len(fila) < 3:
                        continue
                    tipo = str(fila[2]).strip().upper()
                    if tipo not in ("SISMO", "FF", "FC"):
                        continue
                    crudo = str(fila[1]).strip()
                    if "_" not in crudo:
                        continue
                    ts_txt = crudo[:15]
                    try:
                        dt_cat = datetime.strptime(ts_txt, "%Y%m%d_%H%M%S")
                    except ValueError:
                        continue
                    diff = abs((dt_evento - dt_cat).total_seconds())
                    if diff <= tol_seg and diff < mejor_diff:
                        mejor_diff = diff
                        mejor_dt = dt_cat
                        mejor_tipo = tipo
                        mejor_nombre = crudo
            break
        except UnicodeDecodeError:
            continue

    if mejor_dt is not None:
        return f"{mejor_tipo} ({mejor_nombre}, Δ={mejor_diff:.0f}s)", mejor_tipo, mejor_dt
    return "Sin coincidencia en catálogo", "", None


def _normalizar_duplicado_huerfano(fila: Dict[str, str]) -> bool:
    """
    Si una fila de `clasificacion_evt.csv` estaba marcada como `Duplicado` apuntando
    a una ruta `duplicado_de` que ya fue borrada del disco, la rehabilita automáticamente
    a `Pendiente` limpiando `duplicado_de` y `match_catalogo`. Retorna `True` si se modificó.
    """
    est = fila.get("estado_revision", "").strip()
    dup_de = fila.get("duplicado_de", "").strip()
    if est == "Duplicado" or dup_de:
        if not dup_de or not os.path.isfile(dup_de):
            fila["estado_revision"] = "Pendiente"
            fila["duplicado_de"] = ""
            if fila.get("match_catalogo", "").startswith("Duplicado de "):
                fila["match_catalogo"] = ""
            return True
    return False


def cargar_log_carpeta(carpeta: Path) -> Dict[str, Dict[str, str]]:
    """
    Lee `<carpeta>/clasificacion_evt.csv` si existe.
    Retorna un diccionario indexado por nombre de archivo (`archivo`).
    Rehabilita automáticamente en memoria cualquier registro `Duplicado` cuyo
    archivo original (`duplicado_de`) ya no exista en disco.
    """
    ruta_log = carpeta / NOMBRE_LOG_CARPETA
    if not ruta_log.is_file():
        return {}
    registros: Dict[str, Dict[str, str]] = {}
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta_log.open("r", encoding=enc, newline="") as fp:
                lector = csv.DictReader(fp)
                for fila in lector:
                    nombre = str(fila.get("archivo", "")).strip()
                    if nombre:
                        limpia = {k: str(v or "").strip() for k, v in fila.items()}
                        _normalizar_duplicado_huerfano(limpia)
                        registros[nombre] = limpia
            return registros
        except UnicodeDecodeError:
            continue
        except Exception:
            return {}
    return registros


def reparar_duplicados_huerfanos_carpeta(carpeta: str | Path) -> Tuple[int, int]:
    """
    Recorre `carpeta` y sus subcarpetas buscando `clasificacion_evt.csv` con filas
    marcadas como `Duplicado` cuyo archivo original (`duplicado_de`) ya fue eliminado.
    Reescribe atómicamente solo los CSV que tenían huérfanos, rehabilitándolos a `Pendiente`.

    Retorna `(carpetas_reparadas, filas_rehabilitadas)`.
    """
    raiz = Path(carpeta)
    if not raiz.is_dir():
        return 0, 0
    carpetas_rep = 0
    filas_rep = 0
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in sorted(dirnames) if d.lower() not in CARPETAS_EXCLUIDAS_ACEL]
        if NOMBRE_LOG_CARPETA not in filenames:
            continue
        p_carp = Path(dirpath)
        ruta_log = p_carp / NOMBRE_LOG_CARPETA
        registros_crudos: Dict[str, Dict[str, str]] = {}
        reparadas_aqui = 0
        for enc in ("utf-8", "latin-1"):
            try:
                with ruta_log.open("r", encoding=enc, newline="") as fp:
                    lector = csv.DictReader(fp)
                    for fila in lector:
                        nombre = str(fila.get("archivo", "")).strip()
                        if not nombre:
                            continue
                        limpia = {k: str(v or "").strip() for k, v in fila.items()}
                        if _normalizar_duplicado_huerfano(limpia):
                            reparadas_aqui += 1
                        registros_crudos[nombre] = limpia
                break
            except UnicodeDecodeError:
                registros_crudos.clear()
                reparadas_aqui = 0
                continue
        if reparadas_aqui > 0:
            tmp = p_carp / f".{NOMBRE_LOG_CARPETA}.tmp"
            with tmp.open("w", encoding="utf-8", newline="") as fp:
                w = csv.DictWriter(fp, fieldnames=COLUMNAS_LOG_CARPETA)
                w.writeheader()
                for nombre in sorted(registros_crudos.keys()):
                    w.writerow({col: registros_crudos[nombre].get(col, "") for col in COLUMNAS_LOG_CARPETA})
            os.replace(tmp, ruta_log)
            carpetas_rep += 1
            filas_rep += reparadas_aqui
    return carpetas_rep, filas_rep


def guardar_log_carpeta(carpeta: Path, items_carpeta: List[ItemLoteEVT]) -> Path:
    """
    Guarda de forma atómica (`tmp` -> `os.replace`) el archivo `clasificacion_evt.csv`
    en la raíz de `carpeta`, preservando registros previos de otros archivos.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    existentes = cargar_log_carpeta(carpeta)

    for it in items_carpeta:
        if it.ruta.parent.resolve() != carpeta.resolve():
            continue
        existentes[it.ruta.name] = {
            "archivo": it.ruta.name,
            "estado_revision": it.estado_revision,
            "fecha_revision": it.fecha_revision,
            "estacion": it.estacion_homologada,
            "nombre_estacion": it.nombre_estacion_oficial,
            "en_estaciones_csv": "SI" if it.en_estaciones_csv else "NO",
            "serial": it.numero_serie,
            "fecha_inicio": it.fecha_inicio.strftime("%Y-%m-%d %H:%M:%S") if it.fecha_inicio else "",
            "match_catalogo": it.match_catalogo,
            "aviso_reset_1980": it.aviso_reset_1980,
            "tamano_bytes": str(it.tamano_bytes) if it.tamano_bytes else "",
            "sha1": it.sha1,
            "duplicado_de": it.duplicado_de,
            "mseed_exportado": it.ruta_mseed_exportado,
            "encoding_mseed": it.encoding_mseed,
            "estado_insercion_dia": it.estado_insercion_dia,
            "evento_dia_asociado": it.evento_dia_asociado,
            "ruta_mseed_dia": it.ruta_mseed_dia,
            "error": it.error,
        }

    ruta_log = carpeta / NOMBRE_LOG_CARPETA
    tmp = carpeta / f".{NOMBRE_LOG_CARPETA}.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=COLUMNAS_LOG_CARPETA)
        w.writeheader()
        for nombre in sorted(existentes.keys()):
            fila = {col: existentes[nombre].get(col, "") for col in COLUMNAS_LOG_CARPETA}
            w.writerow(fila)

    for intento in range(3):
        try:
            os.replace(tmp, ruta_log)
            return ruta_log
        except (PermissionError, OSError):
            if intento < 2:
                time.sleep(0.05)
            else:
                if ruta_log.exists():
                    ruta_log.unlink()
                os.replace(tmp, ruta_log)
    return ruta_log


def guardar_item_en_log_carpeta(item: ItemLoteEVT) -> Path:
    """Actualiza inmediatamente el `clasificacion_evt.csv` de la carpeta propia del archivo."""
    return guardar_log_carpeta(item.ruta.parent, [item])


def escanear_carpeta_evt(
    carpeta_raiz: Path,
    deduplicar_sha1: bool = True,
    motor: str = "kw_re",
    directorio_dia: Optional[Path] = None,
    persistir_log_por_carpeta: bool = True,
    callback_progreso: Optional[Callable[[int, int, str], bool]] = None,
) -> Tuple[List[ItemLoteEVT], int, int]:
    """
    Escanea una carpeta buscando archivos .EVT:
    - Mantiene una tabla en memoria (`indice_unicos_sha1`) indexada por el
      identificador único SHA-1 de cada .EVT:
        * Primera aparición: entra a la cola de trabajo (`items`).
        * Repeticiones encontradas en otras subcarpetas: NO se re-leen ni
          vuelven a pedirse al analista; se registran automáticamente como
          `estado_revision = 'Duplicado'` con `duplicado_de = <ruta_original>`
          en el `clasificacion_evt.csv` de su propia carpeta.
        * Si una copia repetida ya tenía una clasificación previa (`Sismo`/`Ruido`)
          mientras la primera copia estaba `Pendiente`, la hereda automáticamente
          al archivo único para no perder trabajo ya hecho.
    - Carga y autocompleta `<carpeta>/clasificacion_evt.csv` a nivel de cada carpeta.
    """
    items: List[ItemLoteEVT] = []
    # Tabla en memoria de identificadores únicos: sha1 -> ItemLoteEVT principal
    indice_unicos_sha1: Dict[str, ItemLoteEVT] = {}
    carpetas_a_repersistir: Dict[Path, List[ItemLoteEVT]] = {}
    total_encontrados = 0
    duplicados = 0

    archivos = sorted(
        p for p in carpeta_raiz.rglob("*")
        if p.is_file() and p.suffix.lower() == ".evt"
    )
    total_archivos = len(archivos)
    cancelado = False

    # Agrupar por carpeta para cargar/guardar un clasificacion_evt.csv por carpeta
    por_carpeta: Dict[Path, List[Path]] = {}
    for ruta in archivos:
        por_carpeta.setdefault(ruta.parent, []).append(ruta)

    for carpeta, lista_rutas in sorted(por_carpeta.items()):
        if cancelado:
            break
        log_previo = cargar_log_carpeta(carpeta)
        items_de_esta_carpeta: List[ItemLoteEVT] = []
        necesita_guardar_log = not (carpeta / NOMBRE_LOG_CARPETA).is_file()

        for ruta in lista_rutas:
            total_encontrados += 1
            if callback_progreso is not None:
                seguir = callback_progreso(total_encontrados, total_archivos, f"{carpeta.name}/{ruta.name}")
                if seguir is False:
                    cancelado = True
                    break
            tamano = ruta.stat().st_size
            prev = log_previo.get(ruta.name)

            # Obtener SHA-1 (reutilizando el del CSV si el tamaño no cambió)
            if prev and prev.get("tamano_bytes") == str(tamano) and prev.get("sha1"):
                sha = prev["sha1"]
            else:
                sha = calcular_sha1(ruta) if deduplicar_sha1 else ""

            # Verificar contra la tabla en memoria de identificadores únicos (SHA-1)
            if deduplicar_sha1 and sha and sha in indice_unicos_sha1:
                duplicados += 1
                original = indice_unicos_sha1[sha]

                # Si esta copia ya había sido clasificada antes y el original estaba Pendiente, heredar estado
                est_prev_copia = prev.get("estado_revision", "") if prev else ""
                if original.estado_revision == "Pendiente" and est_prev_copia in ("Sismo", "Ruido"):
                    original.estado_revision = est_prev_copia
                    original.fecha_revision = prev.get("fecha_revision", "") if prev else ""
                    carpetas_a_repersistir.setdefault(original.ruta.parent, []).append(original)

                item_dup = ItemLoteEVT(
                    ruta=ruta,
                    sha1=sha,
                    tamano_bytes=tamano,
                    duplicado_de=str(original.ruta),
                    estacion_sugerida=sugerir_estacion_desde_ruta(ruta),
                    estacion_homologada=original.estacion_homologada,
                    nombre_estacion_oficial=original.nombre_estacion_oficial,
                    en_estaciones_csv=original.en_estaciones_csv,
                    numero_serie=original.numero_serie,
                    fecha_inicio=original.fecha_inicio,
                    aviso_reset_1980=original.aviso_reset_1980,
                    match_catalogo=f"Duplicado de {original.ruta.parent.name}/{original.ruta.name}",
                    estado_revision="Duplicado",
                    fecha_revision=prev.get("fecha_revision", "") if prev else "",
                    ruta_mseed_exportado=original.ruta_mseed_exportado,
                    encoding_mseed=original.encoding_mseed,
                )
                items_de_esta_carpeta.append(item_dup)
                if not prev or prev.get("estado_revision") != "Duplicado" or prev.get("duplicado_de") != str(original.ruta):
                    necesita_guardar_log = True
                continue

            # Reutilizar metadatos previos si el archivo no cambió de tamaño y no era un duplicado huérfano
            if prev and prev.get("tamano_bytes") == str(tamano) and prev.get("estado_revision") in ("Pendiente", "Sismo", "Ruido", "Error"):
                dt_prev = None
                if prev.get("fecha_inicio"):
                    try:
                        dt_prev = datetime.strptime(prev["fecha_inicio"], "%Y-%m-%d %H:%M:%S")
                    except ValueError:
                        dt_prev = None

                cod_hom = normalizar_codigo_estacion_evt(prev.get("estacion", "")) or sugerir_estacion_desde_ruta(ruta)
                existe_csv, nombre_of = validar_estacion_en_catalogo(cod_hom)
                nombre_prev = prev.get("nombre_estacion", "") or nombre_of
                en_csv_prev = prev.get("en_estaciones_csv", "").upper()
                en_csv_ok = existe_csv if not en_csv_prev else (en_csv_prev == "SI")

                mseed_prev = prev.get("mseed_exportado", "")
                if not mseed_prev and cod_hom and dt_prev is not None:
                    mseed_prev = f"{cod_hom}_{dt_prev.strftime('%Y%m%d_%H%M%S')}.mseed"

                enc_prev = prev.get("encoding_mseed", "")
                if not enc_prev and ruta.suffix.lower() == ".evt":
                    enc_prev = "STEIM1"

                if (
                    not prev.get("mseed_exportado")
                    or not prev.get("encoding_mseed")
                    or not prev.get("nombre_estacion")
                    or not prev.get("en_estaciones_csv")
                    or "duplicado_de" not in prev
                ):
                    necesita_guardar_log = True

                item = ItemLoteEVT(
                    ruta=ruta,
                    sha1=sha,
                    tamano_bytes=tamano,
                    duplicado_de="",
                    estacion_sugerida=sugerir_estacion_desde_ruta(ruta),
                    estacion_homologada=cod_hom,
                    nombre_estacion_oficial=nombre_prev,
                    en_estaciones_csv=en_csv_ok,
                    numero_serie=prev.get("serial", ""),
                    fecha_inicio=dt_prev,
                    aviso_reset_1980=prev.get("aviso_reset_1980", ""),
                    match_catalogo=prev.get("match_catalogo", ""),
                    estado_revision=prev.get("estado_revision", "Pendiente"),
                    fecha_revision=prev.get("fecha_revision", ""),
                    error=prev.get("error", ""),
                    ruta_mseed_exportado=mseed_prev,
                    encoding_mseed=enc_prev,
                    estado_insercion_dia=prev.get("estado_insercion_dia", ""),
                    evento_dia_asociado=prev.get("evento_dia_asociado", ""),
                    ruta_mseed_dia=prev.get("ruta_mseed_dia", ""),
                )
                if sha:
                    indice_unicos_sha1[sha] = item
                items.append(item)
                items_de_esta_carpeta.append(item)
                continue

            # Archivo nuevo (no estaba en el log o cambió de tamaño)
            necesita_guardar_log = True
            est_sug = sugerir_estacion_desde_ruta(ruta)
            item = ItemLoteEVT(ruta=ruta, sha1=sha, tamano_bytes=tamano, estacion_sugerida=est_sug)

            if ruta.suffix.lower() == ".evt":
                try:
                    reg = leer_evt(ruta, motor=motor)
                    cod_hom = normalizar_codigo_estacion_evt(reg.station_id) or est_sug
                    existe_csv, nombre_of = validar_estacion_en_catalogo(cod_hom)
                    item.estacion_homologada = cod_hom
                    item.nombre_estacion_oficial = nombre_of
                    item.en_estaciones_csv = existe_csv
                    item.numero_serie = str(reg.numero_serie)
                    dt_ok, aviso_1980 = corregir_tiempo_reset_1980(reg.tiempo_inicio, ruta)
                    item.fecha_inicio = dt_ok
                    item.aviso_reset_1980 = aviso_1980

                    if cod_hom and dt_ok is not None:
                        item.ruta_mseed_exportado = f"{cod_hom}_{dt_ok.strftime('%Y%m%d_%H%M%S')}.mseed"
                    item.encoding_mseed = "STEIM1"

                    if aviso_1980:
                        item.match_catalogo = "RELOJ RESETEADO (comparar catálogo)"
                    elif not existe_csv:
                        item.match_catalogo = f"Estación '{cod_hom}' NO está en estaciones.csv"
                    elif directorio_dia:
                        match_txt, tipo_cat, _ = buscar_evento_en_directorio_dia(dt_ok, directorio_dia)
                        item.match_catalogo = match_txt
                        item.tipo_catalogo = tipo_cat
                except Exception as exc:
                    item.estado_revision = "Error"
                    item.error = str(exc)

            if sha:
                indice_unicos_sha1[sha] = item
            items.append(item)
            items_de_esta_carpeta.append(item)

        if persistir_log_por_carpeta and items_de_esta_carpeta and necesita_guardar_log:
            guardar_log_carpeta(carpeta, items_de_esta_carpeta)

    # Si algún archivo original heredó clasificación desde una copia posterior, actualizar su CSV
    if persistir_log_por_carpeta:
        for carp_upd, items_upd in carpetas_a_repersistir.items():
            guardar_log_carpeta(carp_upd, items_upd)

    return items, total_encontrados, duplicados


def cargar_lista_csv_evt(ruta_csv: Path, motor: str = "kw_re", directorio_dia: Optional[Path] = None) -> List[ItemLoteEVT]:
    """Carga un inventario CSV previo (columnas `ruta_evt` y opcional `procesar`)."""
    rutas: List[Path] = []
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta_csv.open("r", encoding=enc, newline="") as fp:
                muestra = fp.read(2048)
                fp.seek(0)
                delim = ";" if muestra.count(";") >= muestra.count(",") else ","
                lector = csv.reader(fp, delimiter=delim)
                idx_ruta = None
                idx_proc = None
                for fila in lector:
                    if not fila:
                        continue
                    low = [c.strip().lower() for c in fila]
                    if idx_ruta is None and "ruta_evt" in low:
                        idx_ruta = low.index("ruta_evt")
                        idx_proc = low.index("procesar") if "procesar" in low else None
                        continue
                    if idx_ruta is not None:
                        if idx_proc is not None and idx_proc < len(fila):
                            if fila[idx_proc].strip().lower() in ("0", "no", "false", "duplicado"):
                                continue
                        val = fila[idx_ruta].strip() if idx_ruta < len(fila) else ""
                    else:
                        val = next((c.strip() for c in fila if c.strip().lower().endswith((".evt", ".mseed"))), "")
                    if val and Path(val).is_file():
                        rutas.append(Path(val))
            break
        except UnicodeDecodeError:
            continue

    items: List[ItemLoteEVT] = []
    for ruta in rutas:
        est_sug = sugerir_estacion_desde_ruta(ruta)
        item = ItemLoteEVT(ruta=ruta, estacion_sugerida=est_sug)
        if ruta.suffix.lower() == ".evt":
            try:
                reg = leer_evt(ruta, motor=motor)
                item.estacion_homologada = normalizar_codigo_estacion_evt(reg.station_id) or est_sug
                item.numero_serie = str(reg.numero_serie)
                dt_ok, aviso = corregir_tiempo_reset_1980(reg.tiempo_inicio, ruta)
                item.fecha_inicio = dt_ok
                item.aviso_reset_1980 = aviso
                if directorio_dia:
                    match_txt, tipo_cat, _ = buscar_evento_en_directorio_dia(dt_ok, directorio_dia)
                    item.match_catalogo = match_txt
                    item.tipo_catalogo = tipo_cat
            except Exception as exc:
                item.estado_revision = "Error"
                item.error = str(exc)
        items.append(item)
    return items


def registro_evt_a_stream(
    registro: RegistroEVT,
    en_unidades_fisicas_ms2: bool = False,
    gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
) -> Stream:
    """
    Convierte un RegistroEVT (leído por kinemetrics_evt.py) a un obspy.Stream listo
    para MiniSEED atómico sin pérdida (`STEIM1` en cuentas int32, o `FLOAT64` en m/s²).
    """
    estacion = normalizar_codigo_estacion_evt(registro.station_id) or "RSA"
    dt_inicio, _ = corregir_tiempo_reset_1980(registro.tiempo_inicio, registro.ruta_archivo)
    trazas: List[Trace] = []
    for num_ch in registro.canales_seleccionados:
        if num_ch not in registro.canales:
            continue
        ch = registro.canales[num_ch]
        if en_unidades_fisicas_ms2:
            datos = ch.obtener_ms2(bits_ad=registro.bits_ad, gravedad_ms2=gravedad_gal / 100.0).astype(np.float64)
        else:
            datos = ch.cuentas_crudas.astype(np.int32)
        tr = Trace(data=datos)
        tr.stats.network = "EC"
        tr.stats.station = estacion[:5]
        tr.stats.channel = f"EN{num_ch}"
        tr.stats.sampling_rate = float(registro.frecuencia_muestreo)
        tr.stats.starttime = UTCDateTime(dt_inicio)
        trazas.append(tr)
    return Stream(traces=trazas)


def escribir_mseed_atomico(stream: Stream, destino: Path) -> str:
    """
    Escribe un Stream en MiniSEED atómico (reclen=512) con codificación adaptativa
    sin pérdida idéntica a `Insercion de estaciones EVT.py` (STEIM1 / FLOAT32 / FLOAT64).
    """
    if not stream or len(stream) == 0:
        raise ValueError("Stream vacío: no se puede escribir MiniSEED.")

    requiere_float = False
    hay_float64 = False
    hay_enteros = False
    for tr in stream:
        arr = np.asarray(tr.data)
        if np.issubdtype(arr.dtype, np.integer):
            hay_enteros = True
            if arr.size and float(np.max(np.abs(arr))) > 2147483647.0:
                requiere_float = True
        elif np.issubdtype(arr.dtype, np.floating):
            if arr.dtype == np.float64:
                hay_float64 = True
            if arr.size and (not np.all(np.isfinite(arr)) or np.any(arr != np.rint(arr))):
                requiere_float = True

    if not requiere_float:
        encoding = "STEIM1"
        dtype_dest = np.int32
    elif hay_enteros or hay_float64:
        encoding = "FLOAT64"
        dtype_dest = np.float64
    else:
        encoding = "FLOAT32"
        dtype_dest = np.float32

    for tr in stream:
        if tr.data.dtype != dtype_dest:
            tr.data = np.rint(tr.data).astype(np.int32) if encoding == "STEIM1" else tr.data.astype(dtype_dest)

    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name("." + destino.name + ".tmp")
    stream.write(str(tmp), format="MSEED", encoding=encoding, reclen=512)
    try:
        with tmp.open("rb") as fp:
            os.fsync(fp.fileno())
    except Exception:
        pass

    for intento in range(3):
        try:
            os.replace(tmp, destino)
            return encoding
        except (PermissionError, OSError):
            if intento < 2:
                time.sleep(0.1)
            else:
                if destino.exists():
                    destino.unlink()
                os.replace(tmp, destino)
                return encoding
    return encoding


def exportar_resumen_lote_csv(items: List[ItemLoteEVT], ruta_csv: Path) -> Path:
    """Exporta el resumen estándar CSV UTF-8 del lote revisado."""
    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    encabezado = [
        "estado_revision", "estacion", "serial", "fecha_inicio",
        "match_catalogo", "aviso_reset_1980", "archivo_evt",
        "mseed_exportado", "encoding_mseed", "sha1", "error",
    ]
    with ruta_csv.open("w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(encabezado)
        for it in items:
            w.writerow([
                it.estado_revision,
                it.estacion_homologada,
                it.numero_serie,
                it.fecha_inicio.strftime("%Y-%m-%d %H:%M:%S") if it.fecha_inicio else "",
                it.match_catalogo,
                it.aviso_reset_1980,
                str(it.ruta),
                it.ruta_mseed_exportado,
                it.encoding_mseed,
                it.sha1,
                it.error,
            ])
    return ruta_csv


# =============================================================================
# SECCION 2: INSERCION OPERATIVA EN CATALOGO DIA/ (ex insertador_dia.py)
# =============================================================================
import gc
import sys

MESES_DIA = (
    "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
    "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE",
)


@dataclass
class ResultadoInsercionDIA:
    """Resultado trazable de intentar insertar un archivo .EVT en `DIA/`."""
    ruta_evt: str
    insertado: bool = False
    estado: str = "Pendiente"          # "Insertado", "No encontrado", "Descartado", "Error"
    motivo: str = ""
    estacion: str = ""
    tipo_evento: str = ""
    archivo_evento_sis: str = ""
    ruta_csv_dia: str = ""
    ruta_mseed: str = ""
    encoding_mseed: str = ""
    token_estacion: str = ""
    columna_matriz: int = -1
    aviso_tiempo: str = ""


def _cargar_tabla_estaciones_con_indice(
    ruta_estaciones_csv: Optional[Path] = None,
) -> Tuple[List[str], List[str]]:
    """
    Lee `procesamiento/datos/estaciones.csv` preservando el orden exacto de filas
    (índice `idx_est` -> columna `idx_est + 3` en la matriz diaria).
    """
    ruta = ruta_estaciones_csv or RUTA_ESTACIONES_CSV
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el catálogo oficial de estaciones: {ruta}")

    codigos: List[str] = []
    componentes: List[str] = []
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta.open("r", encoding=enc, newline="") as fp:
                lector = csv.reader(fp, delimiter=";")
                encabezado = next(lector, None)
                if not encabezado:
                    continue
                cab_norm = [c.strip().upper() for c in encabezado]
                idx_cod = cab_norm.index("CODIGO") if "CODIGO" in cab_norm else 2
                idx_comp = cab_norm.index("COMPONENTE") if "COMPONENTE" in cab_norm else 4
                for fila in lector:
                    if len(fila) <= max(idx_cod, idx_comp):
                        continue
                    codigos.append(fila[idx_cod].strip().upper())
                    componentes.append(fila[idx_comp].strip())
            if codigos:
                return codigos, componentes
        except UnicodeDecodeError:
            codigos.clear()
            componentes.clear()
            continue
    return codigos, componentes


def _resolver_rutas_dia(directorio_dia: Path, fecha_dt: datetime) -> Tuple[Optional[Path], Path]:
    """
    Localiza el CSV de matriz diaria y la carpeta `Directorio_eventos` dentro de `DIA/`
    usando `obtener_directorios()` de `procesamiento/src/librerias/metodos_rsa.py` si
    está disponible, o el esquema canónico de `DIA/` como respaldo.
    """
    ruta_base_dia = Path(directorio_dia)
    nombre_dia_ts = fecha_dt.strftime("%Y%m%d%H%M%S")
    archivo_nominal = str(ruta_base_dia / nombre_dia_ts)

    # 1. Intentar usar obtener_directorios oficial de procesamiento/src/librerias
    ruta_lib_proc = Path(__file__).resolve().parent
    if ruta_lib_proc.is_dir():
        if str(ruta_lib_proc) not in sys.path:
            sys.path.insert(0, str(ruta_lib_proc))
        try:
            from metodos_rsa import obtener_directorios  # type: ignore

            dirs = obtener_directorios(archivo_nominal)
            csv_cand = dirs.get("Archivo_csv") or dirs.get("archivo_csv")
            dir_ev = dirs.get("Directorio_eventos") or dirs.get("directorio_eventos")
            p_csv = Path(csv_cand) if csv_cand else None
            p_dir_ev = Path(dir_ev) if dir_ev else ruta_base_dia
            if p_csv and p_csv.is_file():
                return p_csv, p_dir_ev
            # Aún si no existe el archivo, conservar p_dir_ev oficial para verificar variantes
            if p_csv is not None:
                carpeta_dia = p_csv.parent
                for nom_alt in (
                    f"{fecha_dt.strftime('%Y%m%d')}000000.csv",
                    f"{fecha_dt.strftime('%Y%m%d')}_estaciones.csv",
                ):
                    alt = carpeta_dia / nom_alt
                    if alt.is_file():
                        return alt, p_dir_ev
                return p_csv, p_dir_ev
        except Exception:
            pass

    # 2. Respaldo canónico independiente: DIA/AAAA/MES/AAAAMMDD/ o DIA/AAAAMMDD/
    aaaa = fecha_dt.strftime("%Y")
    mes_txt = MESES_DIA[fecha_dt.month - 1]
    yyyymmdd = fecha_dt.strftime("%Y%m%d")
    candidatos_carpeta = [
        ruta_base_dia / aaaa / mes_txt / yyyymmdd,
        ruta_base_dia / aaaa / f"{fecha_dt.month:02d}" / yyyymmdd,
        ruta_base_dia / yyyymmdd,
        ruta_base_dia,
    ]
    for carp in candidatos_carpeta:
        for nom in (f"{yyyymmdd}000000.csv", f"{yyyymmdd}_estaciones.csv"):
            p = carp / nom
            if p.is_file():
                dir_ev_cand = carp / "eventos" if (carp / "eventos").is_dir() else carp
                return p, dir_ev_cand

    carp_def = ruta_base_dia / aaaa / mes_txt / yyyymmdd
    return carp_def / f"{yyyymmdd}000000.csv", carp_def


def _leer_csv_matriz(ruta_csv: Path) -> List[List[str]]:
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta_csv.open("r", encoding=enc, newline="") as fp:
                return [list(fila) for fila in csv.reader(fp, delimiter=";")]
        except UnicodeDecodeError:
            continue
    return []


def _escribir_csv_matriz_atomico(ruta_csv: Path, filas: List[List[str]]) -> None:
    ruta_csv.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta_csv.parent / f".{ruta_csv.name}.tmp"
    with tmp.open("w", encoding="latin-1", newline="") as fp:
        escritor = csv.writer(fp, delimiter=";")
        escritor.writerows(filas)
        fp.flush()
        try:
            os.fsync(fp.fileno())
        except Exception:
            pass
    os.replace(tmp, ruta_csv)


def ajustar_tiempos_stream_con_catalogo(
    eventos: List[List[str]],
    stream: Stream,
    tolerancia_minutos: int = 5,
) -> Tuple[Stream, bool, Optional[str], Optional[str]]:
    """
    Busca el evento `FF`/`FC`/`SISMO` más cercano dentro de `±tolerancia_minutos`
    y desplaza `starttime` de cada traza para calzar exactamente con ese evento.
    Retorna `(stream, encontrado, tipo_evento, archivo_evento_sis)`.
    """
    tr = stream[0]
    tiempo_stream = tr.stats.starttime.datetime
    tolerancia_seg = int(tolerancia_minutos) * 60

    mejor_evento: Optional[datetime] = None
    mejor_dif = float("inf")
    mejor_tipo: Optional[str] = None
    mejor_sis: Optional[str] = None

    for fila in eventos:
        if not fila or len(fila) < 3:
            continue
        tipo = str(fila[2]).strip().upper()
        if tipo not in ("FF", "FC", "SISMO"):
            continue
        crudo = str(fila[1]).strip()
        if "_" not in crudo:
            continue
        ts_txt = crudo[:15]
        try:
            tiempo_ev = datetime.strptime(ts_txt, "%Y%m%d_%H%M%S")
        except ValueError:
            continue

        dif = abs((tiempo_stream - tiempo_ev).total_seconds())
        if dif <= tolerancia_seg and dif < mejor_dif:
            mejor_evento = tiempo_ev
            mejor_dif = dif
            mejor_tipo = tipo
            mejor_sis = crudo

    if mejor_evento is None:
        return stream, False, None, None

    delta = mejor_evento - tiempo_stream
    for traza in stream:
        traza.stats.starttime += delta

    return stream, True, mejor_tipo, mejor_sis


def _inferir_fecha_reset_1980(dt_inicio: datetime, ruta_archivo: Path) -> Tuple[datetime, str]:
    """
    Replica la lógica controlada de `Insercion de estaciones EVT.py` para
    relojes reseteados a 1980: infiere la fecha desde una carpeta `AAAAMMDD`
    en la ruta o, en su defecto, desde la fecha de modificación (`mtime`),
    conservando la hora/minuto/segundo original del equipo.
    """
    if dt_inicio.year != 1980:
        return dt_inicio, ""

    fecha_ref = None
    origen = "ruta"
    for parte in reversed(ruta_archivo.parts[:-1]):
        if len(parte) == 8 and parte.isdigit():
            try:
                fecha_ref = datetime.strptime(parte, "%Y%m%d").date()
                break
            except ValueError:
                continue
    if fecha_ref is None:
        fecha_ref = datetime.fromtimestamp(ruta_archivo.stat().st_mtime).date()
        origen = "fecha de modificación"

    dt_corr = datetime(
        fecha_ref.year,
        fecha_ref.month,
        fecha_ref.day,
        dt_inicio.hour,
        dt_inicio.minute,
        dt_inicio.second,
        dt_inicio.microsecond,
    )
    return dt_corr, f"Tiempo EVT 1980 corregido con {origen}: {dt_corr:%Y-%m-%d %H:%M:%S}"


def _estacion_requiere_ms2(estacion: str, ruta_estaciones_csv: Optional[Path] = None) -> bool:
    """
    Regla de producción RSA (COMPARATIVA §6-A):
    - Estaciones ETNA (p. ej. CHAB/CHAC con FACTOR_MUL = 0.01 o 'ETNA' en nombre/sensor)
      guardan MiniSEED en m/s² (FLOAT32/FLOAT64), porque los reportes dividen por 0.01.
    - Estaciones de registro continuo guardan cuentas enteras (STEIM1).
    """
    cod = str(estacion or "").strip().upper()
    if not cod:
        return False
    ruta = ruta_estaciones_csv or RUTA_ESTACIONES_CSV
    if not ruta.is_file():
        return False
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta.open("r", encoding=enc, newline="") as fp:
                lector = csv.reader(fp, delimiter=";")
                encabezado = next(lector, None)
                if not encabezado:
                    continue
                cab = [c.strip().upper() for c in encabezado]
                idx_cod = next((i for i, c in enumerate(cab) if "CODIGO" in c), 2)
                idx_nom = next((i for i, c in enumerate(cab) if "NOMBRE" in c or "ESTACION" in c), 1)
                idx_sen = next((i for i, c in enumerate(cab) if "SENSOR" in c), 3)
                idx_fac = next((i for i, c in enumerate(cab) if "FACTOR_MUL" in c), -1)
                for fila in lector:
                    if len(fila) <= idx_cod:
                        continue
                    if fila[idx_cod].strip().upper() != cod:
                        continue
                    nom = fila[idx_nom].strip().upper() if idx_nom < len(fila) else ""
                    sen = fila[idx_sen].strip().upper() if idx_sen < len(fila) else ""
                    if "ETNA" in nom or "ETNA" in sen:
                        return True
                    if 0 <= idx_fac < len(fila):
                        try:
                            if abs(float(fila[idx_fac].strip().replace(",", ".")) - 0.01) < 1e-6:
                                return True
                        except ValueError:
                            pass
                    return False
            break
        except UnicodeDecodeError:
            continue
    return False


def insertar_evt_en_dia(
    ruta_evt: str | Path,
    directorio_dia: str | Path,
    tolerancia_minutos: int = 5,
    corregir_reset_1980_activo: bool = False,
    motor: str = "kw_re",
    estacion_forzada: Optional[str] = None,
    directorio_destino_serial: Optional[str | Path] = None,
    ruta_estaciones_csv: Optional[Path] = None,
) -> ResultadoInsercionDIA:
    """
    Inserta un archivo `.EVT` en la estructura diaria `DIA/`:
    1. Lee el `.EVT` con `kinemetrics_evt.leer_evt()` (sin VirtualBox).
    2. Opcionalmente corrige reloj reseteado a 1980 si `corregir_reset_1980_activo=True`.
    3. Localiza el CSV de matriz diaria y busca evento `FF`/`FC`/`SISMO` en `±tolerancia_minutos`.
    4. Valida la estación en `estaciones.csv` y la existencia de `<AAAAMMDD_HHMMSS>.sis` en la matriz.
    5. Escribe el `.mseed` atómico (`reclen=512`, `STEIM1`/`FLOAT32`/`FLOAT64`).
    6. Marca `EEEECBFFIISS` en columna `idx_est + 3` y reescribe atómicamente la matriz del día.
    """
    ruta = Path(ruta_evt)
    res = ResultadoInsercionDIA(ruta_evt=str(ruta))
    st: Optional[Stream] = None

    try:
        reg = leer_evt(ruta, motor=motor)
        if reg.solo_cabecera or reg.num_muestras == 0:
            res.estado = "Descartado"
            res.motivo = "Archivo EVT solo cabecera (sin muestras de datos)."
            return res

        est_raw = estacion_forzada or reg.station_id
        estacion = normalizar_codigo_estacion_evt(est_raw)
        res.estacion = estacion

        dt_inicio = reg.tiempo_inicio
        if corregir_reset_1980_activo and dt_inicio.year == 1980:
            dt_inicio, aviso_1980 = _inferir_fecha_reset_1980(dt_inicio, ruta)
            res.aviso_tiempo = aviso_1980
        elif dt_inicio.year == 1980:
            res.estado = "Descartado"
            res.motivo = (
                "Reloj EVT reseteado a 1980 (active 'Corregir reset 1980' si desea inferir fecha por ruta/mtime)."
            )
            return res

        usar_ms2 = _estacion_requiere_ms2(estacion, ruta_estaciones_csv=ruta_estaciones_csv)
        st = registro_evt_a_stream(reg, en_unidades_fisicas_ms2=usar_ms2)
        for tr_s in st:
            if estacion:
                tr_s.stats.station = estacion[:5]
            tr_s.stats.starttime = UTCDateTime(dt_inicio)

        ruta_csv_dia, dir_eventos = _resolver_rutas_dia(Path(directorio_dia), dt_inicio)
        res.ruta_csv_dia = str(ruta_csv_dia) if ruta_csv_dia else ""

        if not ruta_csv_dia or not ruta_csv_dia.is_file():
            res.estado = "No encontrado"
            res.motivo = f"No se encontró matriz diaria CSV en {ruta_csv_dia}"
            return res

        eventos = _leer_csv_matriz(ruta_csv_dia)
        st, encontrado, tipo_ev, archivo_sis = ajustar_tiempos_stream_con_catalogo(
            eventos, st, tolerancia_minutos=tolerancia_minutos
        )
        if not encontrado or not archivo_sis:
            res.estado = "No encontrado"
            res.motivo = f"Sin evento FF/FC/SISMO coincidente en ±{tolerancia_minutos} min ({ruta_csv_dia.name})."
            return res

        res.tipo_evento = tipo_ev or ""
        inicio_aj = st[0].stats.starttime
        archivo_sis_norm = f"{inicio_aj.strftime('%Y%m%d_%H%M%S')}.sis"
        res.archivo_evento_sis = archivo_sis_norm

        codigos_est, componentes_est = _cargar_tabla_estaciones_con_indice(ruta_estaciones_csv)
        try:
            idx_est = codigos_est.index(estacion)
        except ValueError:
            res.estado = "Descartado"
            res.motivo = (
                f"Estación '{estacion}' no figura en datos/estaciones.csv "
                "(no se escribió MiniSEED ni se tocó la matriz)."
            )
            return res

        segundos_elem = [str(f[1]).strip() if len(f) > 1 else "" for f in eventos]
        n_evento = -1
        for cand in (archivo_sis_norm, archivo_sis):
            if cand in segundos_elem:
                n_evento = segundos_elem.index(cand)
                break
        if n_evento < 0:
            res.estado = "No encontrado"
            res.motivo = (
                f"El evento '{archivo_sis_norm}' no figura en la matriz {ruta_csv_dia.name} "
                "(no se escribió MiniSEED ni se tocó la matriz)."
            )
            return res

        # Definir destino final del MiniSEED
        if directorio_destino_serial:
            serial_txt = str(reg.numero_serie) if reg.numero_serie else estacion
            carp_destino = Path(directorio_destino_serial) / serial_txt
            nombre_mseed = f"{serial_txt}_{inicio_aj.strftime('%Y%m%d_%H%M%S')}.mseed"
        else:
            carp_destino = dir_eventos
            nombre_mseed = f"{estacion}_{inicio_aj.strftime('%Y%m%d_%H%M%S')}.mseed"

        carp_destino.mkdir(parents=True, exist_ok=True)
        ruta_mseed = carp_destino / nombre_mseed

        encoding = escribir_mseed_atomico(st, ruta_mseed)

        # Marcar token canónico EEEECBFFIISS en columna idx_est + 3
        col_destino = idx_est + 3
        token = f"{estacion}{componentes_est[idx_est]}1000000"
        if col_destino >= len(eventos[n_evento]):
            eventos[n_evento].extend([""] * (col_destino - len(eventos[n_evento]) + 1))
        eventos[n_evento][col_destino] = token

        _escribir_csv_matriz_atomico(ruta_csv_dia, eventos)

        res.insertado = True
        res.estado = "Insertado"
        res.ruta_mseed = str(ruta_mseed)
        res.encoding_mseed = encoding
        res.token_estacion = token
        res.columna_matriz = col_destino
        return res
    except Exception as exc:
        res.estado = "Error"
        res.motivo = str(exc)
        return res
    finally:
        try:
            if st is not None:
                st.clear()
                del st
        except Exception:
            pass
        gc.collect()


def exportar_reporte_insercion_dia_csv(
    resultados: List[ResultadoInsercionDIA],
    ruta_salida: str | Path,
) -> Path:
    """Guarda el reporte trazable de inserciones en `DIA/` en formato CSV (`;`)."""
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    encabezado = [
        "ruta_evt",
        "estado",
        "insertado",
        "estacion",
        "tipo_evento",
        "archivo_evento_sis",
        "token_estacion",
        "columna_matriz",
        "encoding_mseed",
        "ruta_mseed",
        "ruta_csv_dia",
        "aviso_tiempo",
        "motivo",
    ]
    with destino.open("w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp, delimiter=";")
        w.writerow(encabezado)
        for r in resultados:
            w.writerow([
                r.ruta_evt,
                r.estado,
                "1" if r.insertado else "0",
                r.estacion,
                r.tipo_evento,
                r.archivo_evento_sis,
                r.token_estacion,
                r.columna_matriz if r.columna_matriz >= 0 else "",
                r.encoding_mseed,
                r.ruta_mseed,
                r.ruta_csv_dia,
                r.aviso_tiempo,
                r.motivo,
            ])
    return destino


# =============================================================================
# SECCION 3: CLASIFICADOR AUTOMATICO DE REFERENCIA (ex clasificador_eventos.py)
# =============================================================================

"""
Clasificador de eventos para la aplicación Acel-RSA.

Reúne, en una sola llamada, los criterios del clasificador clásico del proyecto
(`metodos_rsa.clasificar_evento_sismico`) y las medidas de **envolvente** que
distinguen un sismo de un disparo de ruido:

  * criterios clásicos: duración, RMS, curtosis y frecuencia dominante;
  * envolvente: número de llegadas, separación entre ellas, tiempos de subida y
    caída, duración sobre el 30 % del pico y energía por bandas.

No decide: devuelve las medidas y una referencia. La decisión es del analista.
"""


from typing import Dict, Optional

import numpy as np

# Umbrales del clasificador original del proyecto
UMBRALES_CLASICOS = {
    "duracion_min": 0.8,
    "rms_min": 100.0,
    "curtosis_min": 2.5,
    "frecuencia_max": 20.0,
}


def _envolvente(datos: np.ndarray, fs: float) -> np.ndarray:
    ventana = max(1, int(0.5 * fs))
    return np.convolve(np.abs(datos), np.ones(ventana) / ventana, mode="same")


def analizar_evento(aceleracion: np.ndarray, fs: float) -> Optional[Dict[str, float]]:
    """Calcula las métricas de clasificación de una señal.

    Devuelve un diccionario con las medidas y `es_evento` (criterios originales),
    o `None` si la señal no tiene muestras suficientes.
    """
    datos = np.asarray(aceleracion, dtype=np.float64)
    if datos.size < 50 or fs <= 0:
        return None

    datos = datos - float(datos.mean())
    duracion = datos.size / fs
    rms = float(np.sqrt(np.mean(datos ** 2)))
    desviacion = float(datos.std())
    curtosis = float(np.mean(((datos - datos.mean()) / desviacion) ** 4)) if desviacion > 0 else 0.0

    espectro = np.abs(np.fft.rfft(datos))
    frecuencias = np.fft.rfftfreq(datos.size, d=1.0 / fs)
    frecuencia_dom = float(frecuencias[int(np.argmax(espectro))]) if espectro.size else 0.0

    env = _envolvente(datos, fs)
    pico = float(env.max()) if env.size else 0.0
    llegadas = 0
    separacion = 0.0
    relacion = 0.0
    t_subida = 0.0
    t_caida = 0.0
    dur_sobre_30 = 0.0

    if pico > 0:
        try:
            from scipy.signal import find_peaks
            indices, _ = find_peaks(env, distance=max(1, int(1.0 * fs)), prominence=0.10 * pico)
        except Exception:  # si scipy no está disponible, máximo local grueso
            indices = np.array([int(np.argmax(env))])
        seleccion = [int(i) for i in indices if env[i] >= 0.15 * pico]
        llegadas = len(seleccion)
        if llegadas >= 2:
            separacion = (seleccion[1] - seleccion[0]) / fs
            relacion = float(env[seleccion[1]]) / float(env[seleccion[0]]) if env[seleccion[0]] > 0 else 0.0

        i_pico = int(np.argmax(env))
        umbral20 = 0.2 * pico
        antes = np.where(env[: i_pico + 1] < umbral20)[0]
        inicio = int(antes[-1]) + 1 if antes.size else 0
        t_subida = (i_pico - inicio) / fs

        umbral30 = 0.3 * pico
        despues = np.where(env[i_pico:] < umbral30)[0]
        fin = int(despues[0]) + i_pico if despues.size else env.size - 1
        t_caida = (fin - i_pico) / fs
        dur_sobre_30 = float(np.sum(env > umbral30) / fs)

    total = float(np.sum(espectro)) or 1.0
    energia_baja = float(np.sum(espectro[(frecuencias >= 1) & (frecuencias <= 5)])) / total
    energia_alta = float(np.sum(espectro[(frecuencias >= 10) & (frecuencias <= 20)])) / total

    es_evento = (
        duracion >= UMBRALES_CLASICOS["duracion_min"]
        and rms >= UMBRALES_CLASICOS["rms_min"]
        and curtosis >= UMBRALES_CLASICOS["curtosis_min"]
        and frecuencia_dom <= UMBRALES_CLASICOS["frecuencia_max"]
    )

    return {
        "duracion_s": duracion,
        "rms": rms,
        "curtosis": curtosis,
        "frecuencia_dom_hz": frecuencia_dom,
        "llegadas": float(llegadas),
        "separacion_s": separacion,
        "relacion_llegadas": relacion,
        "subida_s": t_subida,
        "caida_s": t_caida,
        "dur_sobre_30_s": dur_sobre_30,
        "energia_baja": energia_baja,
        "energia_alta": energia_alta,
        "es_evento": 1.0 if es_evento else 0.0,
    }


def texto_resumen(metricas: Dict[str, float]) -> str:
    """Devuelve el texto (HTML) que se muestra en la ventana."""
    criterio = "evento probable" if metricas["es_evento"] else "no cumple los criterios"
    dos_llegadas = "sí" if metricas["llegadas"] >= 2 else "no"
    return (
        f"<b>Criterios originales:</b> {criterio}<br>"
        f"Duración <b>{metricas['duracion_s']:.1f} s</b> · "
        f"RMS <b>{metricas['rms']:.1f}</b> · "
        f"Curtosis <b>{metricas['curtosis']:.1f}</b> · "
        f"f<sub>dom</sub> <b>{metricas['frecuencia_dom_hz']:.1f} Hz</b><br>"
        f"<b>Dos llegadas P/S:</b> {dos_llegadas} "
        f"({metricas['llegadas']:.0f} llegada(s), separación {metricas['separacion_s']:.1f} s)<br>"
        f"Subida {metricas['subida_s']:.1f} s · Caída {metricas['caida_s']:.1f} s · "
        f"Sobre el 30 %: {metricas['dur_sobre_30_s']:.1f} s<br>"
        f"<i>Referencia, no decisión. Los umbrales de RMS dependen del equipo.</i>"
    )


# =============================================================================
# SECCION 4: INDICE MAESTRO COMPACTO (RAIZ ACEL), ESTRUCTURA POR FECHA Y CRUCE DIA/
# =============================================================================

def _ruta_excluida_acel(ruta: Path, raiz: Path) -> bool:
    """Devuelve True si algún segmento relativo pertenece a carpetas no operativas."""
    try:
        rel = ruta.relative_to(raiz)
    except ValueError:
        return False
    return any(p.lower() in CARPETAS_EXCLUIDAS_ACEL for p in rel.parts)


def _extraer_evento_sis_desde_texto(texto: str) -> str:
    """
    Extrae y normaliza el identificador oficial del evento sísmico en formato
    completo `AAAAMMDD_hhmmss.sis` desde `evento_dia` o `match_catalogo`
    (ej. 'SISMO (20260721_153830.sis, Δ=12s)' -> '20260721_153830.sis').
    """
    txt = str(texto or "").strip()
    if not txt:
        return ""
    m = re.search(r"\b(\d{8}_\d{6})(?:\.sis)?\b", txt, flags=re.IGNORECASE)
    if m:
        return f"{m.group(1)}.sis"
    return ""


def _normalizar_en_catalogo_dia(item: ItemLoteEVT) -> str:
    if item.en_catalogo_dia in ("SI", "NO", "PENDIENTE", "DESCARTADO"):
        return item.en_catalogo_dia
    if item.estado_insercion_dia == "Insertado":
        return "SI"
    if item.estado_insercion_dia in ("Descartado", "Error"):
        return "DESCARTADO"
    if item.estado_insercion_dia == "No encontrado":
        return "NO"
    return "PENDIENTE"


def cargar_indice_maestro(raiz_acel: str | Path) -> List[ItemLoteEVT]:
    """
    Carga al instante (<0.2 s) el índice maestro compacto `indice_maestro_evt.csv`
    desde la raíz del directorio de acelerogramas (ej. `E:\\Mi unidad\\ACEL`).
    """
    raiz = Path(raiz_acel)
    ruta_maestro = raiz / NOMBRE_INDICE_MAESTRO
    if not ruta_maestro.is_file():
        return []

    items: List[ItemLoteEVT] = []
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta_maestro.open("r", encoding=enc, newline="") as fp:
                lector = csv.DictReader(fp)
                for fila in lector:
                    rel = str(fila.get("ruta_relativa", "")).strip()
                    if not rel:
                        continue
                    ruta_abs = (raiz / Path(rel)).resolve()
                    est = str(fila.get("estacion", "")).strip().upper()
                    existe_csv, nom_of = validar_estacion_en_catalogo(est)

                    dt_ini: Optional[datetime] = None
                    fecha_txt = str(fila.get("fecha_inicio", "")).strip()
                    if fecha_txt:
                        try:
                            dt_ini = datetime.strptime(fecha_txt[:19], "%Y-%m-%d %H:%M:%S")
                        except ValueError:
                            dt_ini = None

                    reset_flag = str(fila.get("reloj_reset", "")).strip() in ("1", "SI", "True", "true")
                    aviso_1980 = f"RELOJ_RESET ({fecha_txt})" if reset_flag else ""
                    en_cat = str(fila.get("en_catalogo_dia", "")).strip().upper() or "PENDIENTE"
                    ev_dia = _extraer_evento_sis_desde_texto(fila.get("evento_dia", ""))
                    mseed_dia = str(fila.get("mseed_dia", "")).strip()

                    estado_ins = ""
                    if en_cat == "SI":
                        estado_ins = "Insertado"
                    elif en_cat == "NO":
                        estado_ins = "No encontrado"
                    elif en_cat == "DESCARTADO":
                        estado_ins = "Descartado"

                    items.append(
                        ItemLoteEVT(
                            ruta=ruta_abs,
                            sha1=str(fila.get("sha1", "")).strip(),
                            estacion_sugerida=sugerir_estacion_desde_ruta(ruta_abs),
                            estacion_homologada=est,
                            nombre_estacion_oficial=nom_of,
                            en_estaciones_csv=existe_csv,
                            numero_serie=str(fila.get("serial", "")).strip(),
                            fecha_inicio=dt_ini,
                            aviso_reset_1980=aviso_1980,
                            match_catalogo=(f"En DIA ({ev_dia})" if en_cat == "SI" and ev_dia else ""),
                            estado_revision=str(fila.get("estado_revision", "Pendiente")).strip() or "Pendiente",
                            ruta_mseed_exportado=mseed_dia,
                            encoding_mseed=str(fila.get("encoding_mseed", "")).strip(),
                            estado_insercion_dia=estado_ins,
                            en_catalogo_dia=en_cat,
                            evento_dia_asociado=ev_dia,
                            ruta_mseed_dia=mseed_dia,
                        )
                    )
            return items
        except UnicodeDecodeError:
            items.clear()
            continue
    return items


def es_ruta_en_referencia(
    ruta: str | Path,
    raiz_acel: Optional[str | Path] = None,
    nombre_carpeta_ref: str = NOMBRE_CARPETA_REFERENCIA,
) -> bool:
    """
    Determina en O(1) (sin syscalls de disco) si `ruta` pertenece al directorio
    de referencia (`Acel-Reg todos`). Si `raiz_acel` ya es la carpeta de
    referencia, toda ruta dentro de ella se considera en referencia.
    """
    clave_ruta = os.path.normcase(os.path.abspath(str(ruta)))
    nom_ref_low = nombre_carpeta_ref.lower()
    if raiz_acel is not None:
        base_abs = os.path.abspath(str(raiz_acel))
        if os.path.basename(base_abs).lower() == nom_ref_low:
            clave_ref = os.path.normcase(base_abs)
        else:
            clave_ref = os.path.normcase(os.path.join(base_abs, nombre_carpeta_ref))
        return clave_ruta == clave_ref or clave_ruta.startswith(clave_ref + os.sep)

    partes = [p.lower() for p in Path(clave_ruta).parts]
    return nom_ref_low in partes


def cargar_referencia_y_externos(
    raiz_acel: str | Path,
) -> Tuple[List[ItemLoteEVT], Dict[str, Dict[str, str]], set]:
    """
    Carga el reporte aislado del directorio de referencia (`Acel-Reg todos`) y el
    cruce liviano de archivos externos desde `REPORTE/`:
      - `items_referencia`: lista de `ItemLoteEVT` SOLO del directorio de referencia
        con su estación resuelta y su estado real frente al catálogo DIA/ (fusionando
        cualquier inserción más reciente presente en `indice_maestro_evt.csv`).
      - `mapa_externos`: dict `clave_ruta -> {estado_revision, estacion, en_referencia,
        ruta_en_referencia, sha1}` para archivos fuera de `Acel-Reg todos`.
      - `sha1_en_referencia`: conjunto de huellas SHA-1 presentes en `Acel-Reg todos`.
    """
    raiz = Path(raiz_acel)
    if raiz.name.lower() == NOMBRE_CARPETA_REFERENCIA.lower():
        raiz_base = raiz.parent
    else:
        raiz_base = raiz

    dir_reporte = raiz_base / "REPORTE"
    ruta_ref = dir_reporte / NOMBRE_REPORTE_REFERENCIA
    ruta_ext = dir_reporte / NOMBRE_CRUCE_EXTERNOS

    items_ref: List[ItemLoteEVT] = []
    mapa_ext: Dict[str, Dict[str, str]] = {}
    sha1_ref: set = set()

    if not ruta_ref.is_file():
        # Fallback al índice maestro clásico si aún no existe el reporte aislado
        items_clasico = cargar_indice_maestro(raiz_base)
        for it in items_clasico:
            if es_ruta_en_referencia(it.ruta, raiz_base):
                items_ref.append(it)
                if it.sha1:
                    sha1_ref.add(it.sha1)
        return items_ref, mapa_ext, sha1_ref

    # Cargar maestro clásico por SHA-1 para preservar avances más recientes hechos desde la app
    maestro_reciente: Dict[str, ItemLoteEVT] = {}
    if (raiz_base / NOMBRE_INDICE_MAESTRO).is_file():
        for it_m in cargar_indice_maestro(raiz_base):
            if it_m.sha1:
                maestro_reciente[it_m.sha1] = it_m

    raiz_base_str = str(raiz_base)
    with ruta_ref.open("r", encoding="utf-8", newline="") as fp:
        for fila in csv.DictReader(fp):
            rel = str(fila.get("ruta_relativa", "")).strip()
            if not rel:
                continue
            ruta_abs = Path(os.path.normpath(os.path.join(raiz_base_str, rel)))
            sha = str(fila.get("sha1", "")).strip()
            if sha:
                sha1_ref.add(sha)

            est = str(fila.get("estacion", "")).strip().upper()
            existe_csv, nom_of = validar_estacion_en_catalogo(est)

            dt_ini: Optional[datetime] = None
            fecha_txt = str(fila.get("fecha_inicio", "")).strip()
            if fecha_txt:
                try:
                    dt_ini = datetime.strptime(fecha_txt[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    dt_ini = None

            reset_flag = str(fila.get("reset_1980", "")).strip().lower() in ("si", "1", "true")
            aviso_1980 = f"RELOJ_RESET ({fecha_txt})" if reset_flag else ""
            est_rev = str(fila.get("estado_revision", "Pendiente")).strip() or "Pendiente"
            en_cat = str(fila.get("en_catalogo_dia", "PENDIENTE")).strip().upper() or "PENDIENTE"
            est_ins = str(fila.get("estado_insercion_dia", "")).strip()
            ev_dia = _extraer_evento_sis_desde_texto(fila.get("evento_dia", ""))
            otras_dia = str(fila.get("otras_estaciones_dia", "")).strip()
            mseed_dia = str(fila.get("mseed_dia", "")).strip()
            encoding_ms = str(fila.get("encoding_mseed", "")).strip()

            # Fusionar con avances recientes de la app en indice_maestro_evt.csv
            m_rec = maestro_reciente.get(sha) if sha else None
            if m_rec is not None:
                if est_rev == "Pendiente" and m_rec.estado_revision in ("Sismo", "Ruido"):
                    est_rev = m_rec.estado_revision
                if en_cat != "SI" and m_rec.en_catalogo_dia == "SI":
                    en_cat = "SI"
                    est_ins = "Insertado"
                    ev_dia = m_rec.evento_dia_asociado or ev_dia
                    mseed_dia = m_rec.ruta_mseed_dia or mseed_dia
                    encoding_ms = m_rec.encoding_mseed or encoding_ms

            if en_cat == "SI":
                match_txt = f"En DIA ({ev_dia})" if ev_dia else "En DIA"
            elif en_cat == "CRUZADA":
                match_txt = f"Cruzada ({otras_dia}) {ev_dia}".strip()
            elif en_cat == "SIN_MARCAR":
                match_txt = f"Listo DIA ({ev_dia})" if ev_dia else "Listo DIA"
            elif en_cat == "CERCA":
                match_txt = f"Cerca DIA ({ev_dia})" if ev_dia else "Cerca DIA"
            elif en_cat == "RESET_1980":
                match_txt = "Reloj 1980"
            else:
                match_txt = ""

            es_copia_int = str(fila.get("es_copia_interna", "")).strip().lower() == "si"
            ruta_can_ref = str(fila.get("ruta_canonica_ref", "")).strip()

            items_ref.append(
                ItemLoteEVT(
                    ruta=ruta_abs,
                    sha1=sha,
                    duplicado_de=ruta_can_ref if es_copia_int else "",
                    estacion_sugerida=sugerir_estacion_desde_ruta(ruta_abs),
                    estacion_homologada=est,
                    nombre_estacion_oficial=nom_of,
                    en_estaciones_csv=existe_csv,
                    numero_serie=str(fila.get("serial", "")).strip(),
                    fecha_inicio=dt_ini,
                    aviso_reset_1980=aviso_1980,
                    match_catalogo=match_txt,
                    estado_revision=est_rev,
                    ruta_mseed_exportado=mseed_dia,
                    encoding_mseed=encoding_ms,
                    estado_insercion_dia=est_ins,
                    en_catalogo_dia=en_cat,
                    evento_dia_asociado=ev_dia,
                    ruta_mseed_dia=mseed_dia,
                    es_copia_en_referencia=es_copia_int,
                    ruta_en_referencia=ruta_can_ref,
                )
            )

    if ruta_ext.is_file():
        with ruta_ext.open("r", encoding="utf-8", newline="") as fp:
            for fila in csv.DictReader(fp):
                rel = str(fila.get("ruta_relativa", "")).strip()
                if not rel:
                    continue
                ruta_abs_str = os.path.normcase(os.path.normpath(os.path.join(raiz_base_str, rel)))
                mapa_ext[ruta_abs_str] = {
                    "estado_revision": str(fila.get("estado_revision", "Pendiente")).strip() or "Pendiente",
                    "serial": str(fila.get("serial", "")).strip(),
                    "estacion": str(fila.get("estacion", "")).strip().upper(),
                    "en_referencia": str(fila.get("en_referencia", "NO")).strip().upper(),
                    "ruta_en_referencia": str(fila.get("ruta_en_referencia", "")).strip(),
                    "sha1": str(fila.get("sha1", "")).strip(),
                }

    return items_ref, mapa_ext, sha1_ref


def guardar_indice_maestro(raiz_acel: str | Path, items: List[ItemLoteEVT]) -> Path:
    """
    Escribe de forma atómica y compacta `indice_maestro_evt.csv` en `raiz_acel`,
    conservando únicamente registros únicos (deduplicados por SHA-1) con rutas
    relativas para mantener el archivo liviano.
    """
    raiz = Path(raiz_acel).resolve()
    raiz.mkdir(parents=True, exist_ok=True)
    ruta_maestro = raiz / NOMBRE_INDICE_MAESTRO
    tmp = raiz / f".{NOMBRE_INDICE_MAESTRO}.tmp"

    unicos: Dict[str, ItemLoteEVT] = {}
    for it in items:
        if it.estado_revision == "Duplicado":
            continue
        clave = it.sha1.strip() if it.sha1 else str(it.ruta)
        prev = unicos.get(clave)
        if prev is None:
            unicos[clave] = it
        else:
            # Preservar el registro con información más completa (p. ej. ya clasificado o ya en DIA)
            if prev.estado_revision == "Pendiente" and it.estado_revision in ("Sismo", "Ruido"):
                prev.estado_revision = it.estado_revision
            if _normalizar_en_catalogo_dia(prev) != "SI" and _normalizar_en_catalogo_dia(it) == "SI":
                prev.en_catalogo_dia = "SI"
                prev.estado_insercion_dia = "Insertado"
                prev.evento_dia_asociado = it.evento_dia_asociado or prev.evento_dia_asociado
                prev.ruta_mseed_dia = it.ruta_mseed_dia or prev.ruta_mseed_dia

    with tmp.open("w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=COLUMNAS_INDICE_MAESTRO)
        w.writeheader()
        for it in sorted(unicos.values(), key=lambda x: (x.estacion_homologada or "", str(x.ruta))):
            try:
                rel = str(it.ruta.resolve().relative_to(raiz))
            except ValueError:
                rel = str(it.ruta)
            en_cat = _normalizar_en_catalogo_dia(it)
            mseed_corto = Path(it.ruta_mseed_dia).name if it.ruta_mseed_dia else (
                Path(it.ruta_mseed_exportado).name if it.ruta_mseed_exportado else ""
            )
            ev_sis = _extraer_evento_sis_desde_texto(it.evento_dia_asociado) or _extraer_evento_sis_desde_texto(it.match_catalogo)
            w.writerow({
                "ruta_relativa": rel,
                "sha1": it.sha1,
                "estacion": it.estacion_homologada,
                "serial": it.numero_serie,
                "fecha_inicio": it.fecha_inicio.strftime("%Y-%m-%d %H:%M:%S") if it.fecha_inicio else "",
                "reloj_reset": "1" if (it.aviso_reset_1980 or (it.fecha_inicio and it.fecha_inicio.year <= 1995)) else "0",
                "estado_revision": it.estado_revision,
                "en_catalogo_dia": en_cat,
                "evento_dia": ev_sis,
                "mseed_dia": mseed_corto,
                "encoding_mseed": it.encoding_mseed,
            })
        fp.flush()
        try:
            os.fsync(fp.fileno())
        except Exception:
            pass

    for intento in range(3):
        try:
            os.replace(tmp, ruta_maestro)
            return ruta_maestro
        except (PermissionError, OSError):
            if intento < 2:
                time.sleep(0.05)
            else:
                if ruta_maestro.exists():
                    ruta_maestro.unlink()
                os.replace(tmp, ruta_maestro)
    return ruta_maestro


def actualizar_indice_maestro_incremental(
    raiz_acel: str | Path,
    motor: str = "kw_re",
    escanear_evt_nuevos: bool = True,
    callback_progreso: Optional[Callable[[int, int, str], bool]] = None,
) -> Tuple[List[ItemLoteEVT], Dict[str, int]]:
    """
    Construye o actualiza de forma incremental `indice_maestro_evt.csv` en `raiz_acel`:
    1. Parte del `indice_maestro_evt.csv` previo si existe (preservando `en_catalogo_dia`).
    2. Absorbe todos los `clasificacion_evt.csv` existentes en subcarpetas (sin re-leer
       los archivos `.EVT` binarios, muy rápido incluso con >3.500 carpetas).
    3. Opcionalmente escanea archivos `.EVT` nuevos que aún no estén registrados en ningún
       `clasificacion_evt.csv` (excluyendo `SoftwareKinemetrics`, `REPORTE`, etc.).
    4. Deduplica por SHA-1 guardando solo los únicos en `indice_maestro_evt.csv`.
    """
    raiz = Path(raiz_acel).resolve()
    stats = {
        "logs_leidos": 0,
        "evt_desde_logs": 0,
        "evt_nuevos_leidos": 0,
        "duplicados_omitidos": 0,
        "total_unicos": 0,
    }

    # 1. Cargar maestro previo por SHA-1 y por ruta para preservar en_catalogo_dia
    prev_por_sha1: Dict[str, ItemLoteEVT] = {}
    prev_por_ruta: Dict[str, ItemLoteEVT] = {}
    for it in cargar_indice_maestro(raiz):
        if it.sha1:
            prev_por_sha1[it.sha1] = it
        prev_por_ruta[str(it.ruta)] = it

    indice_sha1: Dict[str, ItemLoteEVT] = {}
    rutas_conocidas: set = set()

    # 2. Recorrer árbol excluyendo carpetas no operativas
    carpetas_logs: List[Path] = []
    carpetas_todas: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in sorted(dirnames) if d.lower() not in CARPETAS_EXCLUIDAS_ACEL]
        p_dir = Path(dirpath)
        carpetas_todas.append(p_dir)
        if NOMBRE_LOG_CARPETA in filenames:
            carpetas_logs.append(p_dir)

    total_pasos = max(1, len(carpetas_logs) + (len(carpetas_todas) if escanear_evt_nuevos else 0))
    paso = 0

    for carp in carpetas_logs:
        paso += 1
        if callback_progreso and not callback_progreso(paso, total_pasos, f"Leyendo clasificatorio: {carp.name}"):
            break
        log = cargar_log_carpeta(carp)
        stats["logs_leidos"] += 1
        for nombre_arch, fila in log.items():
            ruta_abs = (carp / nombre_arch).resolve()
            if not ruta_abs.is_file():
                continue
            rutas_conocidas.add(str(ruta_abs))
            est_rev = fila.get("estado_revision", "Pendiente") or "Pendiente"
            sha = fila.get("sha1", "").strip()
            dup_de = fila.get("duplicado_de", "").strip()
            if (est_rev == "Duplicado" or dup_de) and dup_de and os.path.isfile(dup_de):
                stats["duplicados_omitidos"] += 1
                continue
            if est_rev == "Duplicado":
                est_rev = "Pendiente"
            if sha and sha in indice_sha1:
                stats["duplicados_omitidos"] += 1
                orig = indice_sha1[sha]
                if orig.estado_revision == "Pendiente" and est_rev in ("Sismo", "Ruido"):
                    orig.estado_revision = est_rev
                continue

            est_cod = normalizar_codigo_estacion_evt(fila.get("estacion", "")) or sugerir_estacion_desde_ruta(ruta_abs)
            existe_csv, nom_of = validar_estacion_en_catalogo(est_cod)
            dt_ini: Optional[datetime] = None
            f_txt = fila.get("fecha_inicio", "").strip()
            if f_txt:
                try:
                    dt_ini = datetime.strptime(f_txt[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    dt_ini = None

            # Heredar estado DIA y evento AAAAMMDD_hhmmss.sis desde evento_dia_asociado o match_catalogo
            prev_m = prev_por_sha1.get(sha) or prev_por_ruta.get(str(ruta_abs))
            est_ins = fila.get("estado_insercion_dia", "").strip()
            ev_dia = (
                _extraer_evento_sis_desde_texto(fila.get("evento_dia_asociado", ""))
                or _extraer_evento_sis_desde_texto(fila.get("match_catalogo", ""))
            )
            mseed_dia = fila.get("ruta_mseed_dia", "").strip() or fila.get("mseed_exportado", "").strip()
            en_cat = "SI" if est_ins == "Insertado" else ""
            if prev_m is not None:
                if not en_cat and prev_m.en_catalogo_dia:
                    en_cat = prev_m.en_catalogo_dia
                if not est_ins and prev_m.estado_insercion_dia:
                    est_ins = prev_m.estado_insercion_dia
                if not ev_dia and prev_m.evento_dia_asociado:
                    ev_dia = prev_m.evento_dia_asociado
                if not mseed_dia and prev_m.ruta_mseed_dia:
                    mseed_dia = prev_m.ruta_mseed_dia

            item = ItemLoteEVT(
                ruta=ruta_abs,
                sha1=sha,
                tamano_bytes=int(fila.get("tamano_bytes", "0") or 0) if str(fila.get("tamano_bytes", "")).isdigit() else 0,
                estacion_sugerida=sugerir_estacion_desde_ruta(ruta_abs),
                estacion_homologada=est_cod,
                nombre_estacion_oficial=nom_of,
                en_estaciones_csv=existe_csv,
                numero_serie=fila.get("serial", "").strip(),
                fecha_inicio=dt_ini,
                aviso_reset_1980=fila.get("aviso_reset_1980", "").strip(),
                match_catalogo=fila.get("match_catalogo", "").strip(),
                estado_revision=est_rev,
                fecha_revision=fila.get("fecha_revision", "").strip(),
                error=fila.get("error", "").strip(),
                ruta_mseed_exportado=mseed_dia,
                encoding_mseed=fila.get("encoding_mseed", "").strip() or "STEIM1",
                estado_insercion_dia=est_ins,
                en_catalogo_dia=en_cat or "PENDIENTE",
                evento_dia_asociado=ev_dia,
                ruta_mseed_dia=mseed_dia,
            )
            clave = sha or str(ruta_abs)
            indice_sha1[clave] = item
            stats["evt_desde_logs"] += 1

    # 3. Escanear .EVT nuevos que no figuraban en ningún clasificacion_evt.csv
    if escanear_evt_nuevos:
        for carp in carpetas_todas:
            paso += 1
            if callback_progreso and not callback_progreso(paso, total_pasos, f"Buscando EVT nuevos: {carp.name}"):
                break
            try:
                evts_carp = [p for p in carp.iterdir() if p.is_file() and p.suffix.lower() == ".evt"]
            except OSError:
                continue
            nuevos_carp: List[ItemLoteEVT] = []
            for p_evt in sorted(evts_carp):
                r_abs = p_evt.resolve()
                if str(r_abs) in rutas_conocidas:
                    continue
                rutas_conocidas.add(str(r_abs))
                try:
                    sha = calcular_sha1(r_abs)
                    tam = r_abs.stat().st_size
                except OSError:
                    continue
                if sha in indice_sha1:
                    stats["duplicados_omitidos"] += 1
                    continue

                est_sug = sugerir_estacion_desde_ruta(r_abs)
                it = ItemLoteEVT(ruta=r_abs, sha1=sha, tamano_bytes=tam, estacion_sugerida=est_sug, en_catalogo_dia="PENDIENTE")
                try:
                    reg = leer_evt(r_abs, motor=motor)
                    cod_hom = normalizar_codigo_estacion_evt(reg.station_id) or est_sug
                    existe_csv, nom_of = validar_estacion_en_catalogo(cod_hom)
                    it.estacion_homologada = cod_hom
                    it.nombre_estacion_oficial = nom_of
                    it.en_estaciones_csv = existe_csv
                    it.numero_serie = str(reg.numero_serie)
                    dt_ok, aviso_1980 = corregir_tiempo_reset_1980(reg.tiempo_inicio, r_abs)
                    it.fecha_inicio = dt_ok
                    it.aviso_reset_1980 = aviso_1980
                    it.encoding_mseed = "STEIM1"
                except Exception as exc:
                    it.estado_revision = "Error"
                    it.error = str(exc)

                indice_sha1[sha] = it
                nuevos_carp.append(it)
                stats["evt_nuevos_leidos"] += 1
            if nuevos_carp:
                guardar_log_carpeta(carp, nuevos_carp)

    lista_final = list(indice_sha1.values())
    stats["total_unicos"] = len(lista_final)
    guardar_indice_maestro(raiz, lista_final)
    return lista_final, stats


def validar_estructura_por_fecha(
    directorio: str | Path,
) -> Tuple[bool, str, List[str], Dict[str, List[str]]]:
    """
    Valida si `directorio` cumple la estructura ordenada por año (`AAAA` de 4 dígitos,
    1990..2040), p. ej. `...\\ESTACION\\AAAA\\<subcarpeta>\\*.evt` o `...\\AAAA\\ESTACION\\...`.

    Retorna `(es_valida, mensaje, lista_anios, mapa_anio_a_subdirectorios)`.
    """
    ruta = Path(directorio)
    if not ruta.is_dir():
        return False, f"El directorio no existe: {ruta}", [], {}

    anios_encontrados: Dict[str, List[str]] = {}
    try:
        hijos = sorted([p for p in ruta.iterdir() if p.is_dir() and p.name.lower() not in CARPETAS_EXCLUIDAS_ACEL])
    except OSError as exc:
        return False, f"No se pudo leer el directorio: {exc}", [], {}

    for h in hijos:
        if len(h.name) == 4 and h.name.isdigit() and 1990 <= int(h.name) <= 2040:
            subs = sorted([s.name for s in h.iterdir() if s.is_dir()])
            anios_encontrados[h.name] = subs

    if not anios_encontrados:
        return (
            False,
            f"La carpeta '{ruta.name}' no tiene subcarpetas de año válidas (formato AAAA, ej. 2025, 2026).\n"
            "Seleccione una carpeta de estación (ej. ...\\PIJL) que contenga carpetas por año, "
            "o utilice el modo 'Índice Maestro / Carpeta Completa'.",
            [],
            {},
        )

    anios_ord = sorted(anios_encontrados.keys())
    return (
        True,
        f"Estructura por fecha válida: {len(anios_ord)} año(s) detectado(s) ({anios_ord[0]}–{anios_ord[-1]}).",
        anios_ord,
        anios_encontrados,
    )


def sincronizar_estado_catalogo_dia(
    items: List[ItemLoteEVT],
    directorio_dia: str | Path,
    tolerancia_min: int = 5,
    callback_progreso: Optional[Callable[[int, int, str], bool]] = None,
    ruta_estaciones_csv: Optional[Path] = None,
) -> Dict[str, int]:
    """
    Auditoría en SOLO LECTURA sobre `DIA/`: agrupa los eventos por fecha `AAAAMMDD`
    para leer cada matriz diaria una sola vez y determina si cada evento ya está
    considerado en el catálogo (`en_catalogo_dia = 'SI'` cuando existe el evento en
    ±tolerancia_min y la columna `idx_est + 3` ya contiene un token válido).
    """
    dir_dia = Path(directorio_dia)
    codigos_est, _ = _cargar_tabla_estaciones_con_indice(ruta_estaciones_csv)
    indice_est = {cod: idx for idx, cod in enumerate(codigos_est)}

    # Agrupar items con fecha válida (>1995) por día YYYYMMDD
    por_dia: Dict[str, List[ItemLoteEVT]] = {}
    resumen = {"ya_en_dia": 0, "faltan_en_dia": 0, "sin_fecha_o_reset": 0, "sin_csv_dia": 0}

    for it in items:
        if it.fecha_inicio is None or it.fecha_inicio.year <= 1995:
            resumen["sin_fecha_o_reset"] += 1
            if not it.en_catalogo_dia:
                it.en_catalogo_dia = "PENDIENTE"
            continue
        clave_dia = it.fecha_inicio.strftime("%Y%m%d")
        por_dia.setdefault(clave_dia, []).append(it)

    dias_ord = sorted(por_dia.keys())
    tol_seg = int(tolerancia_min) * 60
    total_dias = max(1, len(dias_ord))

    for i_dia, yyyymmdd in enumerate(dias_ord, start=1):
        if callback_progreso and not callback_progreso(i_dia, total_dias, f"Verificando día {yyyymmdd} en DIA/..."):
            break
        dt_ref = datetime.strptime(yyyymmdd, "%Y%m%d")
        ruta_csv_dia, _ = _resolver_rutas_dia(dir_dia, dt_ref)
        if not ruta_csv_dia or not ruta_csv_dia.is_file():
            for it in por_dia[yyyymmdd]:
                it.en_catalogo_dia = "NO"
                resumen["sin_csv_dia"] += 1
            continue

        filas = _leer_csv_matriz(ruta_csv_dia)
        # Pre-parsear filas de eventos válidos del día
        eventos_dia: List[Tuple[datetime, str, str, List[str]]] = []
        for fila in filas:
            if not fila or len(fila) < 3:
                continue
            tipo = str(fila[2]).strip().upper()
            if tipo not in ("FF", "FC", "SISMO"):
                continue
            crudo = str(fila[1]).strip()
            if "_" not in crudo:
                continue
            try:
                dt_ev = datetime.strptime(crudo[:15], "%Y%m%d_%H%M%S")
            except ValueError:
                continue
            eventos_dia.append((dt_ev, tipo, crudo, fila))

        for it in por_dia[yyyymmdd]:
            est = normalizar_codigo_estacion_evt(it.estacion_homologada)
            idx_e = indice_est.get(est, -1)
            mejor: Optional[Tuple[float, str, str, List[str]]] = None
            for dt_ev, tipo, crudo, fila in eventos_dia:
                dif = abs((it.fecha_inicio - dt_ev).total_seconds())
                if dif <= tol_seg and (mejor is None or dif < mejor[0]):
                    mejor = (dif, tipo, crudo, fila)

            if mejor is None:
                it.en_catalogo_dia = "NO"
                resumen["faltan_en_dia"] += 1
                continue

            _dif, tipo, crudo, fila = mejor
            ev_norm = _extraer_evento_sis_desde_texto(crudo) or crudo
            it.evento_dia_asociado = ev_norm
            it.match_catalogo = f"{tipo} ({ev_norm})"
            col = idx_e + 3 if idx_e >= 0 else -1
            celda = str(fila[col]).strip() if (col >= 0 and col < len(fila)) else ""
            if celda and celda not in ("-", "0", "NONE", "N/A"):
                it.en_catalogo_dia = "SI"
                it.estado_insercion_dia = "Insertado"
                resumen["ya_en_dia"] += 1
            else:
                it.en_catalogo_dia = "NO"
                resumen["faltan_en_dia"] += 1

    return resumen


def vincular_seleccion_con_dia(
    ruta_objetivo: str | Path,
    directorio_dia: str | Path,
    items_existentes: Optional[List[ItemLoteEVT]] = None,
    tolerancia_min: int = 5,
    corregir_1980: bool = True,
    motor: str = "kw_re",
    solo_sismos: bool = False,
    persistir_logs_locales: bool = True,
    callback_progreso: Optional[Callable[[int, int, str], bool]] = None,
) -> Tuple[List[ItemLoteEVT], Dict[str, int]]:
    """
    Vincula la selección actual del explorador (un archivo `.EVT` individual o un
    directorio completo con sus subcarpetas, sin exigir formato específico) contra
    la estructura del catálogo `DIA/`.

    - Si `solo_sismos=True` y `ruta_objetivo` es un directorio, omite automáticamente
      archivos marcados como `Ruido` o `Pendiente`, vinculando únicamente los `Sismo`.
    - Completa metadatos faltantes (`fecha_inicio`, `estacion_homologada`, `numero_serie`,
      `sha1`) leyendo la cabecera del `.EVT` solo cuando es necesario.
    - Empareja cada `.EVT` contra la matriz diaria `AAAAMMDD000000.csv` en `DIA/`,
      asignando `evento_dia_asociado` (`AAAAMMDD_hhmmss.sis`), `match_catalogo` y
      `en_catalogo_dia` (`SI` / `NO`).
    - Persiste automáticamente los cambios en el `clasificacion_evt.csv` de cada carpeta.

    Retorna `(items_vinculados, resumen_dict)`.
    """
    objetivo = Path(ruta_objetivo).resolve()
    dir_dia = Path(directorio_dia)
    mapa_exist: Dict[str, ItemLoteEVT] = {}
    if items_existentes:
        for it in items_existentes:
            try:
                mapa_exist[str(it.ruta.resolve())] = it
            except OSError:
                mapa_exist[str(it.ruta)] = it

    archivos_evt: List[Path] = []
    if objetivo.is_file():
        if objetivo.suffix.lower() in (".evt", ".mseed"):
            archivos_evt = [objetivo]
    elif objetivo.is_dir():
        for raiz_actual, dirs, archivos in os.walk(objetivo):
            dirs[:] = sorted(
                d for d in dirs if d.lower() not in CARPETAS_EXCLUIDAS_ACEL and not d.startswith(".")
            )
            for nom in sorted(archivos):
                if nom.lower().endswith(".evt"):
                    archivos_evt.append((Path(raiz_actual) / nom).resolve())

    if not archivos_evt:
        return [], {"total_procesados": 0, "ya_en_dia": 0, "faltan_en_dia": 0, "sin_fecha_o_reset": 0, "sin_csv_dia": 0}

    logs_cache: Dict[Path, Dict[str, Dict[str, str]]] = {}
    items_alcance: List[ItemLoteEVT] = []
    sha1_vistos: set = set()
    duplicados_omitidos = 0
    total_arch = len(archivos_evt)

    for idx_a, ruta_a in enumerate(archivos_evt, start=1):
        if callback_progreso and not callback_progreso(
            idx_a, total_arch, f"Leyendo cabeceras ({idx_a}/{total_arch}): {ruta_a.name}"
        ):
            break

        r_str = str(ruta_a)
        it = mapa_exist.get(r_str)
        if it is None:
            carp = ruta_a.parent
            if carp not in logs_cache:
                logs_cache[carp] = cargar_log_carpeta(carp)
            fila = logs_cache[carp].get(ruta_a.name, {})
            dt_prev: Optional[datetime] = None
            f_txt = (fila.get("fecha_inicio") or "").strip()
            if f_txt:
                try:
                    dt_prev = datetime.strptime(f_txt[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    dt_prev = None
            ev_prev = fila.get("evento_dia_asociado", "") or _extraer_evento_sis_desde_texto(fila.get("match_catalogo", ""))
            it = ItemLoteEVT(
                ruta=ruta_a,
                sha1=fila.get("sha1", ""),
                tamano_bytes=ruta_a.stat().st_size if ruta_a.is_file() else 0,
                estacion_sugerida=sugerir_estacion_desde_ruta(ruta_a),
                estacion_homologada=normalizar_codigo_estacion_evt(fila.get("estacion", "")) or sugerir_estacion_desde_ruta(ruta_a),
                numero_serie=fila.get("serial", ""),
                fecha_inicio=dt_prev,
                aviso_reset_1980=fila.get("aviso_reset_1980", ""),
                match_catalogo=fila.get("match_catalogo", ""),
                estado_revision=fila.get("estado_revision") or "Pendiente",
                fecha_revision=fila.get("fecha_revision", ""),
                estado_insercion_dia=fila.get("estado_insercion_dia", ""),
                en_catalogo_dia="SI" if fila.get("estado_insercion_dia") == "Insertado" else "",
                evento_dia_asociado=ev_prev,
                ruta_mseed_dia=fila.get("ruta_mseed_dia", ""),
                encoding_mseed=fila.get("encoding_mseed", ""),
            )

        # Si es directorio y se pidió solo_sismos, omitir Ruido/Pendiente antes de leer cabeceras
        if objetivo.is_dir() and solo_sismos and it.estado_revision != "Sismo":
            continue

        # Deduplicación SHA-1 en modo directorio
        if not it.sha1 and ruta_a.is_file():
            try:
                it.sha1 = calcular_sha1(ruta_a)
            except OSError:
                pass
        if objetivo.is_dir() and it.sha1:
            if it.sha1 in sha1_vistos:
                duplicados_omitidos += 1
                continue
            sha1_vistos.add(it.sha1)

        # Completar cabecera del .EVT si falta fecha_inicio o estación homologada
        if ruta_a.suffix.lower() == ".evt" and (it.fecha_inicio is None or not it.estacion_homologada):
            try:
                reg = leer_evt(ruta_a, motor=motor)
                est_hdr = normalizar_codigo_estacion_evt(reg.station_id)
                it.estacion_homologada = est_hdr or it.estacion_homologada or it.estacion_sugerida
                it.numero_serie = str(reg.numero_serie)
                if corregir_1980:
                    dt_ok, aviso = corregir_tiempo_reset_1980(reg.tiempo_inicio, ruta_a)
                else:
                    dt_ok, aviso = reg.tiempo_inicio, ""
                it.fecha_inicio = dt_ok
                it.aviso_reset_1980 = aviso
            except Exception as exc:
                it.error = str(exc)

        items_alcance.append(it)

    resumen = sincronizar_estado_catalogo_dia(
        items_alcance,
        dir_dia,
        tolerancia_min=tolerancia_min,
        callback_progreso=callback_progreso,
    )
    resumen["total_procesados"] = len(items_alcance)
    resumen["duplicados_omitidos"] = duplicados_omitidos
    resumen["vinculados_evento"] = sum(1 for it in items_alcance if bool(it.evento_dia_asociado))

    if persistir_logs_locales and items_alcance:
        por_carpeta: Dict[Path, List[ItemLoteEVT]] = {}
        for it in items_alcance:
            por_carpeta.setdefault(it.ruta.parent, []).append(it)
        for carp, lista_c in por_carpeta.items():
            try:
                guardar_log_carpeta(carp, lista_c)
            except OSError:
                pass

    return items_alcance, resumen


def recolectar_sismos_pendientes_en_carpeta(
    carpeta: str | Path,
    items_existentes: Optional[List[ItemLoteEVT]] = None,
) -> List[ItemLoteEVT]:
    """
    Recolecta todos los `.EVT` marcados como `Sismo` y aún NO insertados en `DIA/`
    bajo `carpeta` (recursivamente, sin exigir formato específico de subdirectorios),
    combinando `items_existentes` en memoria con los `clasificacion_evt.csv` locales.
    """
    carp_res = Path(carpeta).resolve()
    if not carp_res.is_dir():
        return []

    mapa_exist: Dict[str, ItemLoteEVT] = {}
    if items_existentes:
        for it in items_existentes:
            try:
                mapa_exist[str(it.ruta.resolve())] = it
            except OSError:
                mapa_exist[str(it.ruta)] = it

    encontrados: Dict[str, ItemLoteEVT] = {}
    prefijo = str(carp_res)
    for r_str, it in mapa_exist.items():
        if (
            r_str.startswith(prefijo)
            and it.ruta.suffix.lower() == ".evt"
            and it.ruta.is_file()
            and it.estado_revision == "Sismo"
            and it.en_catalogo_dia != "SI"
            and it.estado_insercion_dia != "Insertado"
        ):
            encontrados[r_str] = it

    # Respaldo directo en disco: leer clasificacion_evt.csv de todas las subcarpetas
    for raiz_actual, dirs, archivos in os.walk(carp_res):
        dirs[:] = sorted(
            d for d in dirs if d.lower() not in CARPETAS_EXCLUIDAS_ACEL and not d.startswith(".")
        )
        if NOMBRE_LOG_CARPETA not in archivos:
            continue
        p_carp = Path(raiz_actual)
        log_loc = cargar_log_carpeta(p_carp)
        for nom_arch, fila in log_loc.items():
            if fila.get("estado_revision") != "Sismo":
                continue
            if fila.get("estado_insercion_dia") == "Insertado":
                continue
            ruta_evt = (p_carp / nom_arch).resolve()
            if not ruta_evt.is_file() or ruta_evt.suffix.lower() != ".evt":
                continue
            r_str = str(ruta_evt)
            if r_str in encontrados:
                continue
            dt_prev: Optional[datetime] = None
            f_txt = (fila.get("fecha_inicio") or "").strip()
            if f_txt:
                try:
                    dt_prev = datetime.strptime(f_txt[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    dt_prev = None
            ev_prev = fila.get("evento_dia_asociado", "") or _extraer_evento_sis_desde_texto(fila.get("match_catalogo", ""))
            encontrados[r_str] = ItemLoteEVT(
                ruta=ruta_evt,
                sha1=fila.get("sha1", ""),
                tamano_bytes=ruta_evt.stat().st_size,
                estacion_sugerida=sugerir_estacion_desde_ruta(ruta_evt),
                estacion_homologada=normalizar_codigo_estacion_evt(fila.get("estacion", "")) or sugerir_estacion_desde_ruta(ruta_evt),
                numero_serie=fila.get("serial", ""),
                fecha_inicio=dt_prev,
                aviso_reset_1980=fila.get("aviso_reset_1980", ""),
                match_catalogo=fila.get("match_catalogo", ""),
                estado_revision="Sismo",
                fecha_revision=fila.get("fecha_revision", ""),
                estado_insercion_dia=fila.get("estado_insercion_dia", ""),
                en_catalogo_dia="",
                evento_dia_asociado=ev_prev,
                ruta_mseed_dia=fila.get("ruta_mseed_dia", ""),
                encoding_mseed=fila.get("encoding_mseed", ""),
            )

    return [encontrados[k] for k in sorted(encontrados.keys())]


def listar_estaciones_evento_en_dia(
    directorio_dia: str | Path,
    evento_sis: str,
) -> Dict[str, Path]:
    """
    Dado un identificador de evento `AAAAMMDD_hhmmss.sis`, busca en la carpeta
    de eventos del día dentro de `DIA/` todos los archivos `<EST>_<AAAAMMDD_hhmmss>.mseed`
    existentes y devuelve `{ESTACION: ruta_mseed}` ordenados alfabéticamente.
    """
    ev_norm = _extraer_evento_sis_desde_texto(evento_sis)
    if not ev_norm:
        return {}
    ts_str = ev_norm.replace(".sis", "")
    try:
        dt_ev = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
    except ValueError:
        return {}

    ruta_csv_dia, dir_eventos = _resolver_rutas_dia(Path(directorio_dia), dt_ev)
    carpetas_buscar: List[Path] = []
    for c in (dir_eventos, ruta_csv_dia.parent if ruta_csv_dia else None):
        if c and c.is_dir() and c not in carpetas_buscar:
            carpetas_buscar.append(c)

    encontrados: Dict[str, Path] = {}
    sufijo = f"_{ts_str}.mseed".lower()
    for carp in carpetas_buscar:
        try:
            for p in sorted(carp.iterdir()):
                if not p.is_file():
                    continue
                nom_low = p.name.lower()
                if nom_low.endswith(sufijo):
                    est = p.name[: len(p.name) - len(sufijo)].strip().upper()
                    if est and est not in encontrados:
                        encontrados[est] = p.resolve()
        except OSError:
            continue
    return dict(sorted(encontrados.items()))


def leer_traza_y_fft_mseed(
    ruta_mseed: str | Path,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str, float, str]:
    """
    Lee el MiniSEED de una estación de referencia en `DIA/`, selecciona la traza
    vertical (`Z`) o la primera disponible, remueve su media y calcula su FFT.

    Retorna `(tiempo_s, amplitud, freqs_hz, amp_fft, traza_id, fs, inicio_iso)`.
    """
    from obspy import read as _obspy_read

    st = _obspy_read(str(ruta_mseed))
    try:
        if len(st) == 0:
            raise ValueError(f"El archivo MiniSEED no contiene trazas: {ruta_mseed}")
        # Preferir componente vertical Z si existe
        tr = next((t for t in st if str(t.stats.channel).upper().endswith("Z")), st[0])
        datos = np.asarray(tr.data, dtype=np.float64)
        if datos.size > 0:
            datos = datos - float(np.mean(datos))
        fs = float(tr.stats.sampling_rate) if tr.stats.sampling_rate > 0 else 100.0
        n = datos.size
        tiempo_s = np.arange(n, dtype=np.float64) / fs
        if n >= 4:
            freqs = np.fft.rfftfreq(n, d=1.0 / fs)
            amp_fft = np.abs(np.fft.rfft(datos)) * (2.0 / n)
        else:
            freqs = np.array([], dtype=np.float64)
            amp_fft = np.array([], dtype=np.float64)
        tr_id = str(tr.id)
        ini_iso = tr.stats.starttime.strftime("%Y-%m-%d %H:%M:%S")
        return tiempo_s, datos, freqs, amp_fft, tr_id, fs, ini_iso
    finally:
        try:
            st.clear()
        except Exception:
            pass


def obtener_coordenadas_estacion(
    codigo_estacion: str,
    ruta_estaciones_csv: Optional[Path] = None,
) -> Optional[Tuple[float, float, str]]:
    """
    Devuelve `(latitud, longitud, nombre)` desde `procesamiento/datos/estaciones.csv`
    para el código de estación dado, o `None` si no tiene coordenadas válidas.
    """
    cod = normalizar_codigo_estacion_evt(codigo_estacion)
    if not cod:
        return None
    ruta = ruta_estaciones_csv or RUTA_ESTACIONES_CSV
    if not ruta.is_file():
        return None
    for enc in ("utf-8", "latin-1"):
        try:
            with ruta.open("r", encoding=enc, newline="") as fp:
                lector = csv.reader(fp, delimiter=";")
                next(lector, None)
                for fila in lector:
                    if len(fila) < 20:
                        continue
                    if str(fila[2]).strip().upper() == cod:
                        try:
                            lon = float(str(fila[18]).strip().replace(",", "."))
                            lat = float(str(fila[19]).strip().replace(",", "."))
                            if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0 and (lat != 0.0 or lon != 0.0):
                                return lat, lon, str(fila[1]).strip()
                        except ValueError:
                            return None
            break
        except UnicodeDecodeError:
            continue
    return None


def obtener_ubicacion_sismo_en_dia(
    directorio_dia: str | Path,
    evento_sis: str,
    tolerancia_seg: int = 120,
) -> Optional[Dict[str, object]]:
    """
    Busca en los catálogos de `DIA/` (`archivo_catalogo` diario y anual `AAAA_cat.csv`)
    la localización hipocentral del sismo `AAAAMMDD_hhmmss.sis`.

    Retorna un diccionario con `latitud`, `longitud`, `profundidad_km`, `magnitud`,
    `unidad_mag`, `fuente`, `lugar` y `evento`, o `None` si el sismo aún no ha sido localizado.
    """
    ev_norm = _extraer_evento_sis_desde_texto(evento_sis)
    if not ev_norm:
        return None
    ts_str = ev_norm.replace(".sis", "")
    try:
        dt_ev = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
    except ValueError:
        return None

    dir_dia = Path(directorio_dia)
    candidatos_cat: List[Path] = []

    # 1. Resolver ruta oficial mediante obtener_directorios()
    ruta_lib_proc = Path(__file__).resolve().parent
    if str(ruta_lib_proc) not in sys.path:
        sys.path.insert(0, str(ruta_lib_proc))
    try:
        from metodos_gestion import obtener_directorios  # type: ignore

        dirs = obtener_directorios(str(dir_dia / dt_ev.strftime("%Y%m%d%H%M%S")))
        cat_of = dirs.get("archivo_catalogo")
        if cat_of:
            candidatos_cat.append(Path(cat_of))
    except Exception:
        pass

    # 2. Respaldos canónicos en DIA/ (diario y acumulado anual)
    aaaa = dt_ev.strftime("%Y")
    aaaa_mm = dt_ev.strftime("%Y_%m")
    aaaa_mm_dd = dt_ev.strftime("%Y_%m_%d")
    ymd = dt_ev.strftime("%Y%m%d")
    carp_dia = dir_dia / aaaa / aaaa_mm / aaaa_mm_dd
    for p_cand in (
        carp_dia / f"{ymd}000000_cat.csv",
        carp_dia / f"{ymd}_cat.csv",
        dir_dia / aaaa / "reportes" / "Ecuador" / f"{aaaa}_cat.csv",
    ):
        if p_cand not in candidatos_cat:
            candidatos_cat.append(p_cand)

    def _float_seguro(val: str) -> Optional[float]:
        txt = str(val or "").strip().replace(",", ".")
        if not txt or txt in ("-", "None", "nan", "N/A"):
            return None
        try:
            return float(txt)
        except ValueError:
            return None

    for ruta_cat in candidatos_cat:
        if not ruta_cat.is_file():
            continue
        filas = _leer_csv_matriz(ruta_cat)
        mejor_fila: Optional[List[str]] = None
        mejor_dif: float = float(tolerancia_seg) + 1.0

        for fila in filas:
            if len(fila) < 10:
                continue
            lat = _float_seguro(fila[7])
            lon = _float_seguro(fila[8])
            if lat is None or lon is None or (lat == 0.0 and lon == 0.0):
                continue

            ev_col = str(fila[18]).strip() if len(fila) > 18 else ""
            if ev_col and ev_norm.lower() in ev_col.lower():
                mejor_fila = fila
                mejor_dif = 0.0
                break

            # Emparejamiento temporal por columnas AÑO..SEGUNDO (1..6)
            try:
                y_i = int(float(fila[1]))
                m_i = int(float(fila[2]))
                d_i = int(float(fila[3]))
                h_i = int(float(fila[4]))
                mi_i = int(float(fila[5]))
                s_i = int(float(fila[6]))
                dt_f = datetime(y_i, m_i, d_i, h_i, mi_i, min(59, max(0, s_i)))
                dif = abs((dt_ev - dt_f).total_seconds())
                if dif <= tolerancia_seg and dif < mejor_dif:
                    mejor_dif = dif
                    mejor_fila = fila
            except (ValueError, TypeError):
                continue

        if mejor_fila is not None:
            lat = _float_seguro(mejor_fila[7])
            lon = _float_seguro(mejor_fila[8])
            prof = _float_seguro(mejor_fila[9]) if len(mejor_fila) > 9 else None
            mag = _float_seguro(mejor_fila[15]) if len(mejor_fila) > 15 else None
            u_mag = str(mejor_fila[16]).strip() if len(mejor_fila) > 16 else ""
            fuente = str(mejor_fila[17]).strip() if len(mejor_fila) > 17 else ""
            lugar = str(mejor_fila[19]).strip() if len(mejor_fila) > 19 else ""
            return {
                "latitud": lat,
                "longitud": lon,
                "profundidad_km": prof,
                "magnitud": mag,
                "unidad_mag": u_mag,
                "fuente": fuente,
                "lugar": lugar,
                "evento": ev_norm,
                "origen_csv": str(ruta_cat),
            }
    return None
