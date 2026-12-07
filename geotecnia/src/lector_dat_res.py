"""
================================================================================
Módulo:    lector_dat_res.py
Propósito: Lector e inspector de metadatos para archivos .dat en formato
           RES2DINV (2D) y RES3DINV (3D), compatible con arreglos convencionales
           y General Array (código 11), mediciones en resistividad aparente (0)
           o resistencia (1), topografía e I.P.
================================================================================
"""

from dataclasses import dataclass
import math
from pathlib import Path
import re
from typing import Optional, Tuple

import numpy as np


MAPA_ARREGLOS_2D = {
    1: "Wenner Alpha",
    2: "Pole-Pole",
    3: "Dipole-Dipole",
    4: "Wenner Beta",
    5: "Wenner Gamma",
    6: "Pole-Dipole",
    7: "Wenner-Schlumberger",
    8: "Equatorial Dipole-Dipole",
    10: "Offset Pole-Dipole",
    11: "General Array (Electrodos explícitos)",
    12: "Cross-Borehole",
    13: "Gradient",
}


@dataclass
class MetadatosArchivoDAT:
    ruta: Path
    nombre_linea: str
    dimension: str  # '2D' o '3D'
    espaciamiento_x: float
    espaciamiento_y: Optional[float]
    codigo_arreglo: int
    subcodigo_arreglo: Optional[int]
    nombre_arreglo: str
    tipo_medicion: int  # 0 = resistividad aparente, 1 = resistencia
    n_datos: int
    tiene_ip: bool
    tiene_topografia: bool

    @property
    def descripcion_medicion(self) -> str:
        return "Resistencia (Ω)" if self.tipo_medicion == 1 else "Resistividad aparente (Ω·m)"

    def resumen_corto(self) -> str:
        esp = (
            f"Δx={self.espaciamiento_x:g} m, Δy={self.espaciamiento_y:g} m"
            if self.dimension == "3D" and self.espaciamiento_y
            else f"Δx={self.espaciamiento_x:g} m"
        )
        topo = "Sí" if self.tiene_topografia else "No"
        ip_txt = "Sí" if self.tiene_ip else "No"
        return (
            f"<b>{self.dimension}</b> | Línea: {self.nombre_linea}<br>"
            f"Arreglo: {self.nombre_arreglo} | {esp}<br>"
            f"Datos: <b>{self.n_datos}</b> | Medición: {self.descripcion_medicion} | "
            f"Topografía: {topo} | IP: {ip_txt}"
        )


def _leer_float_seguro(texto: str, defecto: float = 0.0) -> float:
    try:
        return float(texto.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return defecto


def _leer_int_seguro(texto: str, defecto: int = 0) -> int:
    try:
        return int(float(texto.strip().replace(",", ".")))
    except (ValueError, AttributeError):
        return defecto


def inspeccionar_archivo_dat(ruta_dat: str) -> MetadatosArchivoDAT:
    """
    Inspecciona la cabecera y estructura de un archivo .dat (RES2DINV 2D o RES3DINV 3D)
    y retorna sus metadatos principales.
    """
    ruta = Path(ruta_dat)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo .dat: {ruta}")

    lineas = ruta.read_bytes().decode("latin-1", errors="replace").splitlines()
    if len(lineas) < 8:
        raise ValueError("El archivo .dat es demasiado corto o no tiene cabecera válida.")

    nombre_linea = lineas[0].strip() or ruta.name
    texto_cab = "\n".join(lineas[:20]).lower()

    # Heurística de detección 3D (RES3DINV declara grid X/Y o 'X unit electrode spacing' / '3D')
    es_3d = any(
        clave in texto_cab
        for clave in (
            "x unit electrode spacing",
            "y unit electrode spacing",
            "grid size",
            "number of electrodes in x",
            "res3dinv",
        )
    )

    if es_3d:
        esp_x = _leer_float_seguro(lineas[1].split()[0], 1.0) if lineas[1].strip() else 1.0
        esp_y = esp_x
        if len(lineas[1].split()) >= 2:
            esp_y = _leer_float_seguro(lineas[1].split()[1], esp_x)
        codigo_arr = _leer_int_seguro(lineas[2], 11)
        n_datos = 0
        for ln in lineas[3:15]:
            s = ln.strip()
            if s.isdigit() and int(s) > 10:
                n_datos = int(s)
                break
        tipo_med = 1 if "resistance" in texto_cab and "\n1\n" in "\n".join(lineas[:12]) else 0
        tiene_topo = any("topography" in l.lower() for l in lineas)
        tiene_ip = any("chargeability" in l.lower() or "i.p." in l.lower() for l in lineas[:18])
        return MetadatosArchivoDAT(
            ruta=ruta,
            nombre_linea=nombre_linea,
            dimension="3D",
            espaciamiento_x=esp_x,
            espaciamiento_y=esp_y,
            codigo_arreglo=codigo_arr,
            subcodigo_arreglo=None,
            nombre_arreglo=f"RES3DINV (código {codigo_arr})",
            tipo_medicion=tipo_med,
            n_datos=n_datos,
            tiene_ip=tiene_ip,
            tiene_topografia=tiene_topo,
        )

    # Formato estándar RES2DINV (2D)
    esp_x = _leer_float_seguro(lineas[1], 1.0)
    codigo_arr = _leer_int_seguro(lineas[2], 1)
    idx = 3
    subcodigo = None
    tipo_med = 0

    if codigo_arr == 11:
        # General Array: línea 4 = sub-arreglo, línea 5 = etiqueta tipo medición, línea 6 = 0/1
        subcodigo = _leer_int_seguro(lineas[idx], 0)
        idx += 1
        if idx < len(lineas) and "type of measurement" in lineas[idx].lower():
            idx += 1
            tipo_med = _leer_int_seguro(lineas[idx], 0)
            idx += 1
    else:
        if idx < len(lineas) and "type of measurement" in lineas[idx].lower():
            idx += 1
            tipo_med = _leer_int_seguro(lineas[idx], 0)
            idx += 1

    n_datos = _leer_int_seguro(lineas[idx], 0) if idx < len(lineas) else 0
    idx += 1
    # Saltar bandera de localización x (0, 1 o 2)
    if idx < len(lineas):
        idx += 1
    # Bandera IP (0 = sin IP, 1 = con IP)
    tiene_ip = False
    if idx < len(lineas):
        tiene_ip = _leer_int_seguro(lineas[idx], 0) != 0

    # Detectar si existe bloque de topografía tras los datos
    idx_fin_datos = idx + 1 + n_datos
    tiene_topo = False
    if idx_fin_datos < len(lineas):
        cola = [l.strip() for l in lineas[idx_fin_datos : idx_fin_datos + 6] if l.strip()]
        if cola and _leer_int_seguro(cola[0], 0) in (1, 2):
            if len(cola) >= 2 and _leer_int_seguro(cola[1], 0) >= 2:
                tiene_topo = True

    nombre_arr = MAPA_ARREGLOS_2D.get(codigo_arr, f"Arreglo código {codigo_arr}")
    if codigo_arr == 11 and subcodigo in MAPA_ARREGLOS_2D:
        nombre_arr = f"General Array — {MAPA_ARREGLOS_2D[subcodigo]}"

    return MetadatosArchivoDAT(
        ruta=ruta,
        nombre_linea=nombre_linea,
        dimension="2D",
        espaciamiento_x=esp_x,
        espaciamiento_y=None,
        codigo_arreglo=codigo_arr,
        subcodigo_arreglo=subcodigo,
        nombre_arreglo=nombre_arr,
        tipo_medicion=tipo_med,
        n_datos=n_datos,
        tiene_ip=tiene_ip,
        tiene_topografia=tiene_topo,
    )


@dataclass
class TopografiaPerfil:
    """Levantamiento topográfico (planta X, Y y elevación Z) en UTM o coordenadas relativas."""

    ruta: Path
    sistema: str                # 'UTM' o 'Relativas'
    tiene_planta_xy: bool       # True si posee coordenadas (X, Y) en planta
    s_acum: np.ndarray          # Distancia acumulada a lo largo de la traza (m)
    x_coord: np.ndarray         # Este / X (m)
    y_coord: np.ndarray         # Norte / Y (m)
    z_elev: np.ndarray          # Elevación / Cota (m)
    es_curva: bool              # True si la traza presenta desviación lateral significativa
    angulo_max_deg: float = 0.0 # Ángulo máximo de quiebre entre segmentos consecutivos (°)
    sinuosidad: float = 1.0     # Relación longitud de cable / distancia en línea recta
    recomienda_3d: bool = False # True si la curvatura amerita inversión 3D real (R3t)

    @property
    def origen_xy(self) -> Tuple[float, float]:
        return float(self.x_coord[0]), float(self.y_coord[0])

    @property
    def longitud_total(self) -> float:
        return float(self.s_acum[-1] - self.s_acum[0]) if len(self.s_acum) > 1 else 0.0

    def interpolar_en_distancia(
        self, s_vals: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Interpola (X, Y, Z) reales a lo largo de la polilínea para las distancias s_vals."""
        s_arr = np.asarray(s_vals, dtype=float)
        x_int = np.interp(s_arr, self.s_acum, self.x_coord)
        y_int = np.interp(s_arr, self.s_acum, self.y_coord)
        z_int = np.interp(s_arr, self.s_acum, self.z_elev)
        return x_int, y_int, z_int

    def resumen_corto(self) -> str:
        traza = "Curva pronunciada → 3D (R3t)" if self.recomienda_3d else ("Curva suave → 2D" if self.es_curva else "Recta → 2D")
        return (
            f"Topo ({self.sistema} | {traza}): {len(self.s_acum)} pts, "
            f"L={self.longitud_total:.1f} m, quiebre máx={self.angulo_max_deg:.1f}°, "
            f"Z=[{self.z_elev.min():.1f}..{self.z_elev.max():.1f}] m"
        )


def cargar_topografia_archivo(ruta_topo: str, sistema: str = "AUTO") -> TopografiaPerfil:
    """
    Lee un archivo CSV/TXT de topografía. Formato estándar RSA:
      punto;x;y;z
      1;714313.066;9698066.341;3000
    También acepta separadores coma, tabulador o espacios, decimales con coma cuando
    el delimitador es ';', y variantes de 2 cols (dist, z) o 3 cols (x, y, z).
    """
    ruta = Path(ruta_topo)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de topografía: {ruta}")

    filas_num = []
    for linea in ruta.read_bytes().decode("latin-1", errors="replace").splitlines():
        s = linea.strip()
        if not s or s.startswith(("#", "/", "%")):
            continue
        if ";" in s:
            tokens = [t.strip().replace(",", ".") for t in s.split(";") if t.strip()]
        else:
            tokens = [t for t in re.split(r"[,\t\s]+", s) if t]
        vals = []
        ok = True
        for tok in tokens:
            try:
                vals.append(float(tok))
            except ValueError:
                ok = False
                break
        if ok and len(vals) >= 2:
            filas_num.append(vals)

    if len(filas_num) < 2:
        raise ValueError(
            "El archivo de topografía debe contener al menos 2 filas numéricas.\n"
            "Formato estándar esperado:\n"
            "  punto;x;y;z\n"
            "  1;714313.066;9698066.341;3000"
        )

    n_cols = min(len(r) for r in filas_num)
    arr = np.array([r[:n_cols] for r in filas_num], dtype=float)

    if n_cols == 2:
        s_acum = arr[:, 0] - arr[0, 0]
        x_coord = arr[:, 0].copy()
        y_coord = np.zeros(len(arr), dtype=float)
        z_elev = arr[:, 1].copy()
        tiene_planta = False
    elif n_cols == 3:
        x_coord = arr[:, 0].copy()
        y_coord = arr[:, 1].copy()
        z_elev = arr[:, 2].copy()
        ds = np.hypot(np.diff(x_coord), np.diff(y_coord))
        s_acum = np.concatenate([[0.0], np.cumsum(ds)])
        tiene_planta = True
    else:
        # 4+ columnas: col 0 = ID o distancia; cols 1, 2, 3 = X, Y, Z
        x_coord = arr[:, 1].copy()
        y_coord = arr[:, 2].copy()
        z_elev = arr[:, 3].copy()
        ds = np.hypot(np.diff(x_coord), np.diff(y_coord))
        s_acum = np.concatenate([[0.0], np.cumsum(ds)])
        tiene_planta = True

    if s_acum[-1] <= 0.0:
        raise ValueError("Las coordenadas horizontales de topografía no tienen recorrido válido (> 0 m).")

    # Detectar desviación lateral, sinuosidad y ángulo máximo de quiebre en planta
    es_curva = False
    angulo_max_deg = 0.0
    sinuosidad = 1.0
    if tiene_planta and len(x_coord) >= 3:
        dx_tot = x_coord[-1] - x_coord[0]
        dy_tot = y_coord[-1] - y_coord[0]
        l_recta = math.hypot(dx_tot, dy_tot)
        if l_recta > 1e-6:
            desv = np.abs(dy_tot * (x_coord - x_coord[0]) - dx_tot * (y_coord - y_coord[0])) / l_recta
            es_curva = bool(np.max(desv) > 0.5)
            sinuosidad = float(s_acum[-1] / l_recta)
        # Ángulo máximo entre segmentos (o dirección global vs local usando vectores no nulos)
        dxs = np.diff(x_coord)
        dys = np.diff(y_coord)
        nrms = np.hypot(dxs, dys)
        validos = nrms > 1e-4
        if np.sum(validos) >= 2:
            ux = dxs[validos] / nrms[validos]
            uy = dys[validos] / nrms[validos]
            # Ángulo máximo respecto al primer segmento (captura curvas graduales) y entre segmentos vecinos
            dots_vec = np.clip(ux[:-1] * ux[1:] + uy[:-1] * uy[1:], -1.0, 1.0)
            ang_vec = float(np.max(np.degrees(np.arccos(dots_vec))))
            # Desviación angular acumulada entre extremos
            cos_glob = float(np.clip(ux[0] * ux[-1] + uy[0] * uy[-1], -1.0, 1.0))
            ang_glob = float(math.degrees(math.acos(cos_glob)))
            angulo_max_deg = max(ang_vec, ang_glob)

    recomienda_3d = bool(tiene_planta and (angulo_max_deg >= 25.0 or sinuosidad >= 1.05))

    sist_norm = sistema.strip().upper()
    if sist_norm == "AUTO":
        es_utm = bool(np.max(np.abs(x_coord)) > 10000.0 or np.max(np.abs(y_coord)) > 10000.0)
        sist_final = "UTM" if es_utm else "Relativas"
    elif "UTM" in sist_norm:
        sist_final = "UTM"
    else:
        sist_final = "Relativas"

    return TopografiaPerfil(
        ruta=ruta,
        sistema=sist_final,
        tiene_planta_xy=tiene_planta,
        s_acum=s_acum,
        x_coord=x_coord,
        y_coord=y_coord,
        z_elev=z_elev,
        es_curva=es_curva,
        angulo_max_deg=angulo_max_deg,
        sinuosidad=sinuosidad,
        recomienda_3d=recomienda_3d,
    )
