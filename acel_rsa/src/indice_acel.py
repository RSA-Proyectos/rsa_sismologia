# -*- coding: utf-8 -*-
"""
Registro único por EVT e índices de clasificación de ACEL (`E:\\Mi unidad\\ACEL`).

Objetivo
--------
Construir una vista única, regenerable y auditable de los 42.010 archivos `.EVT`
acelerográficos, con todas las hipótesis de identidad de estación sobre la mesa,
para que el analista pueda revisar sin equivocarse.

Modelo de identidad acordado
----------------------------
* **El serial es la verdad inmutable** del equipo.
* **El nombre de estación es humano y falible**: se resuelve por evidencia
  (cabecera, carpeta y, si existe, el maestro `serial + año -> estación`).
* Un mismo serial puede haber estado en varias estaciones en distintos años:
  por eso el maestro trabaja con **intervalos de validez** `anio_desde..anio_hasta`.

Comandos
--------
    python indice_acel.py evidencia   # evidencia serial/año y maestro propuesto
    python indice_acel.py indice      # registro único por EVT (42.010 filas)
    python indice_acel.py resumen     # resúmenes por estado, estación y año
    python indice_acel.py todo        # las tres fases en orden

Todo se escribe en `<raiz>\\REPORTE\\`. Los logs de hoja
(`clasificacion_evt.csv`) **nunca se modifican**: son la fuente de verdad.
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
import csv
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

RAIZ_POR_DEFECTO = Path(r"E:\Mi unidad\ACEL")
NOMBRE_LOG = "clasificacion_evt.csv"
DIR_INDICES = "REPORTE"
ESQUEMA_VERSION = "2"

# Estados válidos de revisión humana (vocabulario cerrado)
ESTADOS_VALIDOS = {"pendiente", "sismo", "ruido", "error", "dudoso", "duplicado"}

# Carpetas que no representan estaciones (contenedores del árbol)
CARPETAS_NO_ESTACION = {
    "varios", "practacele", "edemele", "aceliega", "regacel", "acel-reg",
    "acel-reg todos", "acel-reg-eventos", "acel-reg-procesados", "softwarekinemetrics",
    "00_indices", "importan", "mazar-pruebas", "labnest",
}

# Nombres de columna del log actual (v1)
COLUMNAS_LOG_V1 = [
    "archivo", "estado_revision", "fecha_revision", "estacion", "nombre_estacion",
    "en_estaciones_csv", "serial", "fecha_inicio", "match_catalogo", "aviso_reset_1980",
    "tamano_bytes", "sha1", "duplicado_de", "mseed_exportado", "encoding_mseed", "error",
]

COLUMNAS_INDICE = [
    "esquema_version", "archivo", "ruta_relativa",
    "estacion", "estacion_carpeta", "estacion_cabecera", "estacion_serial",
    "nombre_estacion", "serial", "identidad_estado",
    "estado_revision", "fecha_revision", "fecha_inicio", "reset_1980",
    "match_tipo", "match_ref",
    "es_duplicado", "duplicado_de", "duplicado_existe",
    "sha1", "tamano_bytes", "mseed_exportado", "encoding_mseed", "error",
    "revisar", "motivo_revision", "notas",
]

COLUMNAS_MAESTRO = [
    "serial", "anio_desde", "anio_hasta", "estacion", "metodo",
    "n_evt", "desacuerdo_cabecera_carpeta", "requiere_revision", "notas",
]


# ---------------------------------------------------------------------------
# Utilidades de catálogo y nombres
# ---------------------------------------------------------------------------

def cargar_catalogo(ruta_csv: Path) -> Tuple[set, Dict[str, Dict[str, str]]]:
    """Lee `datos/estaciones.csv` (separador `;`, cabecera con índice de columna)."""
    codigos: set = set()
    info: Dict[str, Dict[str, str]] = {}
    if not ruta_csv.is_file():
        return codigos, info

    with ruta_csv.open("r", encoding="utf-8-sig", newline="") as fp:
        filas = list(csv.reader(fp, delimiter=";"))

    if not filas:
        return codigos, info

    # Cabecera: "ESTACION(21);NOMBRE(0);CODIGO(1);..." -> índice por nombre
    indice: Dict[str, int] = {}
    for pos, bruto in enumerate(filas[0]):
        nombre = bruto.split("(")[0].strip().upper()
        if nombre:
            indice[nombre] = pos

    for fila in filas[1:]:
        if len(fila) < 4:
            continue
        try:
            codigo = fila[indice["CODIGO"]].strip().upper()
        except (KeyError, IndexError):
            continue
        if not codigo:
            continue
        codigos.add(codigo)
        info[codigo] = {
            "nombre": fila[indice["NOMBRE"]].strip() if "NOMBRE" in indice else "",
            "sensor": fila[indice["SENSOR"]].strip() if "SENSOR" in indice else "",
            "serial": "",
        }
    return codigos, info


def cargar_diccionario_carpetas() -> Dict[str, str]:
    """Reutiliza el diccionario de homologación del módulo Acel-RSA si está disponible."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from rsa_lote_evt import DICCIONARIO_ESTACIONES_DIRECTORIO  # type: ignore
        return {str(k).upper(): str(v).upper() for k, v in DICCIONARIO_ESTACIONES_DIRECTORIO.items()}
    except Exception:
        # Diccionario mínimo de respaldo: nombre de carpeta -> código canónico
        return {
            "AZOGUES": "CICA", "CICA": "CICA", "CHABASE": "CHAB", "CHACIMA": "CHAC",
            "CHANLBAS": "CHAB", "CHANLCIM": "CHAC", "CHANLUDBASE": "CHAB",
            "CHANLUDCIMA": "CHAC", "EEALNOR": "EEAN", "EEALSUR": "EEAS",
            "EEBASE": "EEBA", "EEEBASE": "EEBA", "HUajibam".upper(): "AHUA",
            "MABA": "MABA", "MACI": "MACI", "MADE": "MADE", "MAZARBAS": "MABA",
            "MAZARCIM": "MACI", "MAZARDER": "MADE", "MIRAFLOR": "MIRA",
            "MIRAFLORES": "MIRA", "PAUTEBAS": "DPBA", "PAUTECIM": "DPCI",
            "PAUMED": "DPME", "REGCIVIL": "REGC", "UAZUAY": "UDAZ",
            "UCCAMP": "UCET", "UCET": "UCET", "UCOFICIN": "UCAO", "UDEC": "UCET",
        }


# ---------------------------------------------------------------------------
# Lectura de los logs de hoja
# ---------------------------------------------------------------------------

def iterar_logs(raiz: Path) -> Iterator[Path]:
    """Recorre el árbol y devuelve cada `clasificacion_evt.csv`."""
    for directorio, _, ficheros in os.walk(raiz):
        for nombre in ficheros:
            if nombre.lower() == NOMBRE_LOG:
                yield Path(directorio) / nombre


def leer_filas_log(ruta_log: Path, raiz: Path) -> Iterator[Dict[str, str]]:
    """Lee un log y añade `ruta_relativa` (del .EVT) y la ruta de carpetas."""
    rel_dir = ruta_log.parent.relative_to(raiz)

    with ruta_log.open("r", encoding="utf-8-sig", newline="") as fp:
        for fila in csv.DictReader(fp):
            if not fila:
                continue
            fila["_ruta_relativa"] = str((rel_dir / (fila.get("archivo") or "")).as_posix())
            fila["_carpeta_estacion"] = rel_dir.as_posix()
            fila["_ruta_log"] = str(ruta_log.relative_to(raiz).as_posix())
            yield fila


def estacion_desde_ruta(ruta_directorio: str, diccionario: Dict[str, str], catalogo: set) -> str:
    """Busca el primer componente de la ruta que sea una estación del catálogo.

    El árbol no tiene profundidad fija (`Estacion/AAAA/...` o
    `Reg-Acel/varios/Estacion/...`), por eso se recorre de arriba abajo y se
    ignoran los contenedores conocidos (`varios`, `PRACTACELE`, años, etc.).
    """
    for parte in (ruta_directorio or "").split("/"):
        limpio = parte.strip()
        if not limpio or limpio.upper() in CARPETAS_NO_ESTACION:
            continue
        codigo = normalizar_estacion(limpio, diccionario, catalogo)
        if codigo in catalogo:
            return codigo
    return ""


def normalizar_estacion(texto: str, diccionario: Dict[str, str], catalogo: set) -> str:
    """Convierte un nombre de carpeta o cabecera al código canónico de 4 letras."""
    limpio = (texto or "").strip()
    if not limpio:
        return ""
    clave = limpio.upper()
    if clave in diccionario:
        return diccionario[clave]
    if clave in catalogo:
        return clave
    # Búsqueda insensible a mayúsculas/espacios en el diccionario
    for nombre, codigo in diccionario.items():
        if nombre.replace(" ", "").upper() == clave.replace(" ", ""):
            return codigo
    return clave if len(clave) == 4 and clave.isalpha() else ""


def analizar_match(valor: str) -> Tuple[str, str]:
    """Separa la columna sobrecargada `match_catalogo` en (tipo, referencia)."""
    texto = (valor or "").strip()
    if not texto:
        return "no_evaluado", ""
    bajo = texto.lower()
    if bajo.startswith("estación") or bajo.startswith("estacion"):
        return "error_identidad", texto
    if bajo.startswith("duplicado de"):
        return "duplicado", texto[len("duplicado de"):].strip()
    if "no está en estaciones.csv" in bajo:
        return "error_identidad", texto
    return "catalogo", texto


# ---------------------------------------------------------------------------
# Fase 1 — evidencia serial/año y maestro propuesto
# ---------------------------------------------------------------------------

def calcular_codigos_debiles(
    filas: Iterable[Dict[str, str]],
    diccionario: Dict[str, str],
    catalogo: set,
    umbral_seriales: int = 3,
) -> Dict[str, set]:
    """Detecta códigos de cabecera que en realidad son un relleno genérico.

    `EEAS` aparece en 9 seriales distintos y 14 carpetas: es el valor por defecto
    que quedó grabado en muchos equipos, no una estación. Cualquier código de
    cabecera usado por `umbral_seriales` o más equipos se considera **débil** y no
    se usa para identificar la estación.
    """
    seriales: Dict[str, set] = defaultdict(set)
    for fila in filas:
        codigo = normalizar_estacion(fila.get("estacion", ""), diccionario, catalogo)
        if codigo in catalogo:
            seriales[codigo].add((fila.get("serial") or "").strip())
    return {c: s for c, s in seriales.items() if len(s) >= umbral_seriales}


def construir_evidencia(
    filas: Iterable[Dict[str, str]],
    diccionario: Dict[str, str],
    catalogo: set,
    codigos_debiles: Dict[str, set],
) -> Dict[Tuple[str, str], Counter]:
    """Acumula conteos (serial, año) -> Counter(hipótesis de estación)."""
    evidencia: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    for fila in filas:
        serial = (fila.get("serial") or "").strip() or "(sin serial)"
        anio = (fila.get("fecha_inicio") or "")[:4] or "????"
        cabecera = normalizar_estacion(fila.get("estacion", ""), diccionario, catalogo)
        if cabecera in codigos_debiles:
            cabecera = ""
        carpeta = estacion_desde_ruta(fila.get("_carpeta_estacion", ""), diccionario, catalogo)
        # Se guardan por separado para poder medir desacuerdo
        evidencia[(serial, anio)][("CAB", cabecera or "(sin código)")] += 1
        evidencia[(serial, anio)][("CAR", carpeta or "(sin código)")] += 1
        evidencia[(serial, anio)]["_total"] += 1
    return evidencia


def proponer_maestro(
    evidencia: Dict[Tuple[str, str], Counter],
    catalogo: set,
) -> List[Dict[str, str]]:
    """Propone intervalos serial+año -> estación, con método y marca de revisión."""
    por_serial: Dict[str, List[Tuple[str, str, str, int, bool]]] = defaultdict(list)

    for (serial, anio), conteo in evidencia.items():
        if anio == "????":
            continue
        cab = Counter({k[1]: v for k, v in conteo.items() if isinstance(k, tuple) and k[0] == "CAB"})
        car = Counter({k[1]: v for k, v in conteo.items() if isinstance(k, tuple) and k[0] == "CAR"})
        total = max(1, conteo["_total"])

        cab_top, cab_n = (cab.most_common(1)[0] if cab else ("(sin código)", 0))
        car_top, car_n = (car.most_common(1)[0] if car else ("(sin código)", 0))

        cab_valida = cab_top in catalogo
        car_valida = car_top in catalogo and car_top.upper() not in CARPETAS_NO_ESTACION

        if cab_valida and cab_n / total >= 0.60:
            estacion, metodo, revisar = cab_top, "cabecera", ""
        elif car_valida and car_n / total >= 0.60:
            estacion, metodo, revisar = car_top, "carpeta", ""
        elif cab_valida:
            estacion, metodo = cab_top, "cabecera_mayoria"
            revisar = "cabecera sin mayoria clara"
        elif car_valida:
            estacion, metodo = car_top, "carpeta_mayoria"
            revisar = "carpeta sin mayoria clara"
        else:
            estacion, metodo = "DESCONOCIDA", "sin_evidencia"
            revisar = "sin hipotesis valida"

        desacuerdo = bool(cab_valida and car_valida and cab_top != car_top)
        if desacuerdo:
            revisar = (revisar + "; " if revisar else "") + f"cabecera={cab_top} carpeta={car_top}"

        por_serial[serial].append((anio, estacion, metodo, total, desacuerdo, revisar))

    filas_maestro: List[Dict[str, str]] = []
    for serial, registros in por_serial.items():
        registros.sort(key=lambda r: r[0])
        intervalo = None
        for (anio, estacion, metodo, n, desacuerdo, revisar) in registros:
            if intervalo and intervalo["estacion"] == estacion and int(anio) == int(intervalo["anio_hasta"]) + 1:
                intervalo["anio_hasta"] = anio
                intervalo["n_evt"] += n
                intervalo["desacuerdo"] = intervalo["desacuerdo"] or desacuerdo
                if revisar:
                    intervalo["notas"].add(revisar)
                continue
            if intervalo:
                filas_maestro.append(_cerrar_intervalo(serial, intervalo))
            intervalo = {
                "anio_desde": anio, "anio_hasta": anio, "estacion": estacion,
                "metodo": metodo, "n_evt": n, "desacuerdo": desacuerdo,
                "notas": {revisar} if revisar else set(),
            }
        if intervalo:
            filas_maestro.append(_cerrar_intervalo(serial, intervalo))

    filas_maestro.sort(key=lambda f: (f["serial"], f["anio_desde"]))
    return filas_maestro


def _cerrar_intervalo(serial: str, intervalo: Dict) -> Dict[str, str]:
    requiere = "si" if (intervalo["desacuerdo"] or intervalo["notas"]) else "no"
    return {
        "serial": serial,
        "anio_desde": intervalo["anio_desde"],
        "anio_hasta": intervalo["anio_hasta"],
        "estacion": intervalo["estacion"],
        "metodo": intervalo["metodo"],
        "n_evt": str(intervalo["n_evt"]),
        "desacuerdo_cabecera_carpeta": "si" if intervalo["desacuerdo"] else "no",
        "requiere_revision": requiere,
        "notas": " | ".join(sorted(n for n in intervalo["notas"] if n)),
    }


# ---------------------------------------------------------------------------
# Fase 2 — registro único por EVT
# ---------------------------------------------------------------------------

def construir_indice(
    filas: Iterable[Dict[str, str]],
    maestro: Dict[str, List[Tuple[int, int, str]]],
    diccionario: Dict[str, str],
    catalogo: set,
    nombres: Dict[str, Dict[str, str]],
    raiz: Path,
    codigos_debiles: Optional[Dict[str, set]] = None,
) -> List[Dict[str, str]]:
    """Una fila por `.EVT`, con todas las hipótesis de identidad y las banderas."""
    codigos_debiles = codigos_debiles or {}
    indice: List[Dict[str, str]] = []
    cache_existe: Dict[str, str] = {}

    for fila in filas:
        serial = (fila.get("serial") or "").strip()
        anio = (fila.get("fecha_inicio") or "")[:4]

        cabecera_cruda = normalizar_estacion(fila.get("estacion", ""), diccionario, catalogo)
        cabecera = "" if cabecera_cruda in codigos_debiles else cabecera_cruda
        carpeta = estacion_desde_ruta(fila.get("_carpeta_estacion", ""), diccionario, catalogo)

        estacion_serial = ""
        anio_util = anio if (anio.isdigit() and int(anio) >= 1990) else ""
        if serial and serial.isdigit() and anio_util:
            for (desde, hasta, est) in maestro.get(serial, []):
                if desde <= int(anio_util) <= hasta:
                    estacion_serial = est
                    break

        motivos: List[str] = []
        notas: List[str] = []
        if estacion_serial == "DESCONOCIDA":
            notas.append("intervalo_maestro_desconocido")
            estacion_serial = ""
        if estacion_serial:
            if cabecera and carpeta and cabecera == carpeta and cabecera != estacion_serial:
                # Dos fuentes humanas independientes coinciden: el intervalo del
                # serial (inferido del año) es el sospechoso.
                estacion = cabecera
                identidad = "conflicto_serial"
                motivo = f"serial={estacion_serial}; cabecera=carpeta={cabecera}"
            elif cabecera and cabecera != estacion_serial:
                estacion = estacion_serial
                identidad, motivo = "resuelta_por_serial", f"cabecera={cabecera}"
            else:
                estacion, identidad, motivo = estacion_serial, "confirmada", ""
        elif carpeta:
            estacion, identidad = carpeta, "resuelta_por_carpeta"
            motivo = ""
            notas.append("serial sin intervalo")
        elif cabecera:
            estacion, identidad, motivo = cabecera, "resuelta_por_cabecera", "sin carpeta ni serial"
        else:
            estacion, identidad, motivo = "DESCONOCIDA", "desconocida", "sin evidencia"

        if motivo:
            motivos.append(motivo)
        if cabecera_cruda and cabecera_cruda in codigos_debiles:
            notas.append(f"cabecera_generica={cabecera_cruda}")
        if estacion not in catalogo and estacion != "DESCONOCIDA":
            motivos.append("estacion_no_en_catalogo")
        if not serial:
            motivos.append("sin_serial")
        if not anio.isdigit():
            motivos.append("sin_fecha")
        elif int(anio) < 1990:
            notas.append("fecha_no_confiable")

        tipo_match, ref_match = analizar_match(fila.get("match_catalogo", ""))

        duplicado_de = (fila.get("duplicado_de") or "").strip()
        es_duplicado = "si" if (fila.get("estado_revision", "").strip().lower() == "duplicado" or duplicado_de) else "no"
        duplicado_rel = ""
        existe = ""
        if duplicado_de:
            try:
                duplicado_rel = os.path.relpath(duplicado_de, str(raiz)).replace(os.sep, "/")
                if duplicado_rel.startswith(".."):
                    duplicado_rel = duplicado_de
                if duplicado_de not in cache_existe:
                    cache_existe[duplicado_de] = "si" if os.path.isfile(duplicado_de) else "no"
                existe = cache_existe[duplicado_de]
            except Exception:
                duplicado_rel = duplicado_de
                existe = "?"

        estado = (fila.get("estado_revision") or "").strip().lower()
        if estado not in ESTADOS_VALIDOS:
            if estado:
                motivos.append(f"estado_desconocido:{estado}")
            estado = "pendiente" if not estado else estado

        reset = (fila.get("aviso_reset_1980") or "").strip()
        fecha_inicio = (fila.get("fecha_inicio") or "").strip()
        if fecha_inicio.startswith("1980"):
            reset = "si"
        reset_valor = "si" if reset and reset.lower() not in ("no", "false", "0") else "no"

        indice.append({
            "esquema_version": ESQUEMA_VERSION,
            "archivo": fila.get("archivo", ""),
            "ruta_relativa": fila.get("_ruta_relativa", ""),
            "estacion": estacion,
            "estacion_carpeta": carpeta,
            "estacion_cabecera": cabecera_cruda,
            "estacion_serial": estacion_serial,
            "nombre_estacion": nombres.get(estacion, {}).get("nombre", ""),
            "serial": serial,
            "identidad_estado": identidad,
            "estado_revision": estado,
            "fecha_revision": (fila.get("fecha_revision") or "").strip(),
            "fecha_inicio": fecha_inicio,
            "reset_1980": reset_valor,
            "match_tipo": tipo_match,
            "match_ref": ref_match,
            "es_duplicado": es_duplicado,
            "duplicado_de": duplicado_rel,
            "duplicado_existe": existe,
            "sha1": (fila.get("sha1") or "").strip(),
            "tamano_bytes": (fila.get("tamano_bytes") or "").strip(),
            "mseed_exportado": (fila.get("mseed_exportado") or "").strip(),
            "encoding_mseed": (fila.get("encoding_mseed") or "").strip(),
            "error": (fila.get("error") or "").strip(),
            "revisar": "si" if motivos else "no",
            "motivo_revision": " | ".join(dict.fromkeys(motivos)),
            "notas": " | ".join(dict.fromkeys(notas)),
        })

    indice.sort(key=lambda f: f["ruta_relativa"])
    return indice


# ---------------------------------------------------------------------------
# Fase 3 — resúmenes
# ---------------------------------------------------------------------------

def leer_indice(ruta: Path) -> List[Dict[str, str]]:
    """Carga un `indice_evt.csv` ya generado."""
    if not ruta.is_file():
        return []
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))


def escribir_particiones(
    indice: List[Dict[str, str]],
    dir_indices: Path,
) -> Tuple[int, int]:
    """Escribe una vista por estación y otra por año (lectura rápida sin abrir el global)."""
    por_estacion: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    por_anio: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for fila in indice:
        por_estacion[fila.get("estacion") or "DESCONOCIDA"].append(fila)
        por_anio[(fila.get("fecha_inicio") or "")[:4] or "sin_fecha"].append(fila)

    for estacion, filas in por_estacion.items():
        escribir_csv(dir_indices / "por_estacion" / f"{estacion}.csv", COLUMNAS_INDICE, filas)
    for anio, filas in por_anio.items():
        escribir_csv(dir_indices / "por_anio" / f"{anio}.csv", COLUMNAS_INDICE, filas)
    return len(por_estacion), len(por_anio)


def construir_resumenes(indice: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    """Genera resúmenes agregados por estado, estación y año."""
    resumen_estado: List[Dict[str, str]] = []
    por_estado = Counter(f["estado_revision"] for f in indice)
    por_estado_dup = Counter((f["estado_revision"], f["es_duplicado"]) for f in indice)
    for estado in sorted(por_estado):
        resumen_estado.append({
            "estado_revision": estado,
            "total": str(por_estado[estado]),
            "unicos": str(por_estado_dup[(estado, "no")]),
            "duplicados": str(por_estado_dup[(estado, "si")]),
        })

    resumen_estaciones: List[Dict[str, str]] = []
    estaciones = defaultdict(Counter)
    for f in indice:
        estaciones[f["estacion"]][f["estado_revision"]] += 1
        estaciones[f["estacion"]]["_total"] += 1
        if f["es_duplicado"] == "si":
            estaciones[f["estacion"]]["_dup"] += 1
    for est in sorted(estaciones):
        c = estaciones[est]
        resumen_estaciones.append({
            "estacion": est,
            "total": str(c["_total"]),
            "sismo": str(c["sismo"]),
            "ruido": str(c["ruido"]),
            "pendiente": str(c["pendiente"]),
            "duplicados": str(c["_dup"]),
            "porcentaje_revisado": f"{(100.0 * (c['_total'] - c['pendiente']) / c['_total']):.1f}" if c["_total"] else "0.0",
        })

    resumen_anios: List[Dict[str, str]] = []
    anios = defaultdict(Counter)
    for f in indice:
        a = f["fecha_inicio"][:4] or "????"
        anios[a][f["estado_revision"]] += 1
        anios[a]["_total"] += 1
    for a in sorted(anios):
        c = anios[a]
        resumen_anios.append({
            "anio": a,
            "total": str(c["_total"]),
            "sismo": str(c["sismo"]),
            "ruido": str(c["ruido"]),
            "pendiente": str(c["pendiente"]),
        })

    return {
        "resumen_estado": resumen_estado,
        "resumen_estaciones": resumen_estaciones,
        "resumen_anios": resumen_anios,
    }


# ---------------------------------------------------------------------------
# E/S
# ---------------------------------------------------------------------------

def escribir_csv(ruta: Path, columnas: List[str], filas: List[Dict[str, str]]) -> Path:
    """Escribe CSV UTF-8 sin BOM, separador coma, fin de línea `\\n`."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name("." + ruta.name + ".tmp")
    with temporal.open("w", encoding="utf-8", newline="") as fp:
        escritor = csv.DictWriter(fp, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: fila.get(c, "") for c in columnas})
    os.replace(temporal, ruta)
    return ruta


def leer_maestro(ruta: Path) -> Dict[str, List[Tuple[int, int, str]]]:
    """Carga el maestro `serial,anio_desde,anio_hasta,estacion`."""
    maestro: Dict[str, List[Tuple[int, int, str]]] = defaultdict(list)
    if not ruta.is_file():
        return maestro
    with ruta.open("r", encoding="utf-8-sig", newline="") as fp:
        for fila in csv.DictReader(fp):
            try:
                desde = int(fila["anio_desde"])
                hasta = int(fila["anio_hasta"])
                estacion = (fila["estacion"] or "").strip().upper()
            except (KeyError, ValueError):
                continue
            if estacion:
                maestro[(fila["serial"] or "").strip()].append((desde, hasta, estacion))
    for lista in maestro.values():
        lista.sort()
    return maestro


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------

def ejecutar(raiz: Path, catalogo_csv: Path, fases: Iterable[str]) -> int:
    dir_indices = raiz / DIR_INDICES
    diccionario = cargar_diccionario_carpetas()
    catalogo, nombres = cargar_catalogo(catalogo_csv)

    print(f"[ACEL] raíz      : {raiz}")
    print(f"[ACEL] catálogo  : {catalogo_csv} ({len(catalogo)} códigos)")
    print(f"[ACEL] índices   : {dir_indices}")

    logs = list(iterar_logs(raiz))
    print(f"[ACEL] logs      : {len(logs)}")

    filas = list(_iterar_todas(logs, raiz))
    print(f"[ACEL] filas EVT : {len(filas)}")

    ruta_maestro = dir_indices / "maestro_seriales.csv"

    debiles = calcular_codigos_debiles(filas, diccionario, catalogo)
    if debiles:
        detalle = ", ".join(f"{c}({len(s)} seriales)" for c, s in sorted(debiles.items()))
        print(f"[EVIDENCIA] códigos de cabecera genéricos (no identifican): {detalle}")

    if "evidencia" in fases:
        evidencia = construir_evidencia(filas, diccionario, catalogo, debiles)
        propuesta = proponer_maestro(evidencia, catalogo)
        escribir_csv(ruta_maestro, COLUMNAS_MAESTRO, propuesta)
        pendientes = [f for f in propuesta if f["requiere_revision"] == "si"]
        print(f"[EVIDENCIA] intervalos propuestos: {len(propuesta)} | a revisar: {len(pendientes)}")
        print(f"[EVIDENCIA] escrito: {ruta_maestro}")

    maestro = leer_maestro(ruta_maestro)
    if not maestro:
        print("[AVISO] No hay maestro; la identidad se resolverá por carpeta/cabecera.")

    ruta_indice = dir_indices / "indice_evt.csv"

    if "indice" in fases:
        indice = construir_indice(filas, maestro, diccionario, catalogo, nombres, raiz, debiles)
        escribir_csv(ruta_indice, COLUMNAS_INDICE, indice)
        pendientes = sum(1 for f in indice if f["revisar"] == "si")
        print(f"[INDICE] filas: {len(indice)} | marcadas para revisión: {pendientes}")
        print(f"[INDICE] escrito: {ruta_indice}")
    else:
        indice = leer_indice(ruta_indice)
        if indice:
            print(f"[INDICE] reutilizado: {ruta_indice} ({len(indice)} filas)")
        else:
            indice = construir_indice(filas, maestro, diccionario, catalogo, nombres, raiz, debiles)

    if "resumen" in fases:
        resumenes = construir_resumenes(indice)
        for nombre, datos in resumenes.items():
            columnas = {
                "resumen_estado": ["estado_revision", "total", "unicos", "duplicados"],
                "resumen_estaciones": ["estacion", "total", "sismo", "ruido", "pendiente", "duplicados", "porcentaje_revisado"],
                "resumen_anios": ["anio", "total", "sismo", "ruido", "pendiente"],
            }[nombre]
            ruta = dir_indices / f"{nombre}.csv"
            escribir_csv(ruta, columnas, datos)
            print(f"[RESUMEN] escrito: {ruta} ({len(datos)} filas)")

        n_est, n_anio = escribir_particiones(indice, dir_indices)
        print(f"[PARTICIONES] por_estacion: {n_est} archivos | por_anio: {n_anio} archivos")

    return 0


def _iterar_todas(logs: List[Path], raiz: Path) -> Iterator[Dict[str, str]]:
    for log in logs:
        try:
            yield from leer_filas_log(log, raiz)
        except Exception as error:  # noqa: BLE001 - se informa y se continúa
            print(f"[AVISO] log ilegible {log}: {error}")


def main(argv: Optional[List[str]] = None) -> int:
    # Consola Windows: evitar que los acentos se impriman como caracteres de reemplazo
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Registro único por EVT e índices de clasificación de ACEL.",
    )
    parser.add_argument("comando", nargs="?", default="todo",
                        choices=["evidencia", "indice", "resumen", "todo"])
    parser.add_argument("--raiz", default=str(RAIZ_POR_DEFECTO),
                        help="Raíz de los datos (por defecto E:\\Mi unidad\\ACEL)")
    parser.add_argument("--catalogo", default="",
                        help="Ruta a estaciones.csv (por defecto la del repositorio)")
    args = parser.parse_args(argv)

    raiz = Path(args.raiz)
    if not raiz.is_dir():
        print(f"[ERROR] no existe la raíz: {raiz}")
        return 2

    if args.catalogo:
        catalogo_csv = Path(args.catalogo)
    else:
        catalogo_csv = Path(__file__).resolve().parents[2] / "procesamiento" / "datos" / "estaciones.csv"

    fases = ["evidencia", "indice", "resumen"] if args.comando == "todo" else [args.comando]
    return ejecutar(raiz, catalogo_csv, fases)


if __name__ == "__main__":
    sys.exit(main())
