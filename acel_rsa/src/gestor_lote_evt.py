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
import time
from typing import Callable, Dict, List, Optional, Tuple
import numpy as np
from obspy import Stream, Trace, UTCDateTime

from kinemetrics_evt import (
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
RUTA_ESTACIONES_CSV = Path(__file__).resolve().parent.parent.parent / "procesamiento" / "datos" / "estaciones.csv"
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


def cargar_log_carpeta(carpeta: Path) -> Dict[str, Dict[str, str]]:
    """
    Lee `<carpeta>/clasificacion_evt.csv` si existe.
    Retorna un diccionario indexado por nombre de archivo (`archivo`).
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
                        registros[nombre] = {k: str(v or "").strip() for k, v in fila.items()}
            return registros
        except UnicodeDecodeError:
            continue
        except Exception:
            return {}
    return registros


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
