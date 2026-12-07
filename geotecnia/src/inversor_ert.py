"""
================================================================================
Módulo:    inversor_ert.py
Propósito: Motor unificado de inversión de resistividad eléctrica 2D y 3D
           basado en ResIPy (R2/cR2 para 2D, R3t/cR3t para 3D), con extracción
           de bloques activos, esquinas de celdas, sensibilidad y ajuste de
           datos para exportación fiel a formato .xyz (RES2DINV / RES3DINV).
================================================================================
"""

from dataclasses import dataclass, field
import io
import math
import os
from pathlib import Path
import re
import tempfile
from typing import Callable, List, Optional, Tuple

import numpy as np
import pandas as pd

from lector_dat_res import (
    MetadatosArchivoDAT,
    TopografiaPerfil,
    cargar_topografia_archivo,
    inspeccionar_archivo_dat,
)


@dataclass
class ParametrosInversionERT:
    modalidad: str = "AUTO"          # 'AUTO', '2D', '3D'
    regularizacion: str = "L2"       # 'L2' (suave) o 'L1' (robusta)
    max_iter: int = 10
    error_pct: float = 2.0
    tipo_malla: str = "quad"         # 'quad' o 'trian' (en 3D: 'prism' o 'tetra')
    usar_topografia: bool = True
    recorte_trapezoidal: bool = True
    ruta_topografia: str = ""
    sistema_topografia: str = "AUTO"  # 'AUTO', 'UTM', 'Relativas'
    linea_curva_3d: bool = False      # True -> usar R3t sobre línea curva (X, Y, Z)
    # Parámetros avanzados R2 / R3t (equivalentes a opciones de RES2DINV)
    alpha_aniso: float = 1.0         # Relación suavizado H/V (1=isotrópico, >1=capas horizontales)
    rho_min: float = 1.0             # Límite inferior de resistividad (Ohm.m)
    rho_max: float = 100000.0        # Límite superior de resistividad (Ohm.m)
    a_wgt: float = 0.0               # Error absoluto base (Ohm)
    tolerance: float = 1.0           # Tolerancia objetivo de convergencia RMS
    alpha_s_tl: float = 10.0         # Peso de restricción respecto a línea base en Time-Lapse


@dataclass
class ResultadoInversionERT:
    metadatos: MetadatosArchivoDAT
    dimension: str
    rms_pct: float
    n_iteraciones: int
    df_bloques: pd.DataFrame          # X, Y, Z, Resistivity, Conductivity, RelSens, SmoothSens, UncertPct
    esquinas_bloques: List[List[Tuple[float, float]]]  # 4 esquinas (x, z) por bloque (2D)
    df_ajuste: pd.DataFrame           # mid_x, pseudo_z, calc_rhoa, obs_rhoa, pct_log_diff, obs_cond
    electrodos: pd.DataFrame          # x, y, z
    log_texto: str = ""
    ruta_vtk_temporal: Optional[str] = None
    malla_resipy: object = None
    proyecto_resipy: object = None
    dir_temporal: Optional[tempfile.TemporaryDirectory] = None
    historial_iteraciones: List["ResultadoInversionERT"] = field(default_factory=list)
    topo_perfil: Optional[TopografiaPerfil] = None


def _extraer_rms_desde_log(texto_log: str) -> Tuple[float, int]:
    """Extrae el último RMS Misfit y número de iteraciones desde la salida de R2/R3t."""
    iters = re.findall(r"Iteration\s+(\d+)", texto_log)
    n_iter = int(iters[-1]) if iters else 1
    rms_vals = re.findall(r"Final RMS Misfit:\s*([0-9]+(?:\.[0-9]+)?)", texto_log)
    rms = float(rms_vals[-1]) if rms_vals else 0.0
    return rms, n_iter


def _calcular_factor_geometrico(
    xa: float, za: float, xb: float, zb: float, xm: float, zm: float, xn: float, zn: float
) -> float:
    """Factor geométrico K para un cuadripolo (A, B, M, N) en semiespacio homogéneo."""
    r_am = max(1e-6, math.hypot(xm - xa, zm - za))
    r_bm = max(1e-6, math.hypot(xm - xb, zm - zb))
    r_an = max(1e-6, math.hypot(xn - xa, zn - za))
    r_bn = max(1e-6, math.hypot(xn - xb, zn - zb))
    denom = (1.0 / r_am) - (1.0 / r_bm) - (1.0 / r_an) + (1.0 / r_bn)
    if abs(denom) < 1e-12:
        return 0.0
    return (2.0 * math.pi) / denom


def _construir_tabla_ajuste(proyecto, dir_trabajo: str, dimension: str) -> Tuple[pd.DataFrame, float]:
    """
    Construye la tabla de ajuste observado vs. calculado por cuadripolo
    leyendo f001_err.dat (o la salida del proyecto ResIPy) para la Sección 2 del .xyz.
    """
    df_surv = proyecto.surveys[0].df.copy()
    elec = proyecto.elec.copy()

    # Mapeo de etiqueta de electrodo -> coordenadas (x, y, z)
    mapa_elec = {}
    for idx_row, row in elec.iterrows():
        etq = str(row.get("label", idx_row + 1)).strip()
        mapa_elec[etq] = (float(row["x"]), float(row["y"]), float(row["z"]))
        mapa_elec[str(idx_row + 1)] = (float(row["x"]), float(row["y"]), float(row["z"]))

    # Leer resistividades aparentes observadas y calculadas desde invdir/f001_err.dat
    # Formato real de R2/R3t:
    #   P+  P-  C+  C-  Normalised_Error  Observed_Rho_a  Calculated_Rho_a  Original_Weight  Final_Weight  C
    calc_map = {}
    calc_por_pos = {}
    rutas_err_cand = [
        os.path.join(dir_trabajo, "invdir", "f001_err.dat"),
        os.path.join(dir_trabajo, "f001_err.dat"),
    ]
    ruta_err = next((r for r in rutas_err_cand if os.path.isfile(r)), None)
    if ruta_err is not None:
        try:
            with open(ruta_err, "r", encoding="latin-1", errors="replace") as f:
                lineas_err = [l.strip() for l in f if l.strip()]
            idx_fila = 0
            for ln in lineas_err[1:]:
                partes = ln.split()
                if len(partes) >= 7:
                    try:
                        p_mas, p_men, c_mas, c_men = (
                            int(float(partes[0])),
                            int(float(partes[1])),
                            int(float(partes[2])),
                            int(float(partes[3])),
                        )
                        obs_ra = abs(float(partes[5]))
                        calc_ra = abs(float(partes[6]))
                        idx_fila += 1
                        calc_por_pos[idx_fila] = (obs_ra, calc_ra)
                        # Guardar clave por electrodos (orden P+,P-,C+,C- y también C+,C-,P+,P-)
                        calc_map[(c_mas, c_men, p_mas, p_men)] = (obs_ra, calc_ra)
                        calc_map[(p_mas, p_men, c_mas, c_men)] = (obs_ra, calc_ra)
                    except ValueError:
                        continue
        except Exception:
            pass

    filas = []
    diffs_log = []
    for pos, (_, row) in enumerate(df_surv.iterrows(), start=1):
        sa, sb, sm, sn = (
            str(row["a"]).strip(),
            str(row["b"]).strip(),
            str(row["m"]).strip(),
            str(row["n"]).strip(),
        )
        ca = mapa_elec.get(sa, (0.0, 0.0, 0.0))
        cb = mapa_elec.get(sb, (0.0, 0.0, 0.0))
        cm = mapa_elec.get(sm, (0.0, 0.0, 0.0))
        cn = mapa_elec.get(sn, (0.0, 0.0, 0.0))

        mid_x = 0.25 * (ca[0] + cb[0] + cm[0] + cn[0])
        xs = [ca[0], cb[0], cm[0], cn[0]]
        apertura = max(xs) - min(xs)
        pseudo_z = max(0.5, apertura * 0.19)

        par_err = None
        try:
            clave_el = (int(float(sa)), int(float(sb)), int(float(sm)), int(float(sn)))
            par_err = calc_map.get(clave_el)
        except ValueError:
            par_err = None
        if par_err is None:
            par_err = calc_por_pos.get(pos)

        if par_err is not None and par_err[0] > 0 and par_err[1] > 0:
            obs_rhoa, calc_rhoa = par_err
        else:
            k_geom = _calcular_factor_geometrico(ca[0], ca[2], cb[0], cb[2], cm[0], cm[2], cn[0], cn[2])
            r_obs_df = float(row.get("resist", 0.0))
            obs_rhoa = abs(k_geom * r_obs_df) if abs(k_geom) > 0 else abs(r_obs_df)
            calc_rhoa = obs_rhoa

        obs_rhoa = max(1e-4, obs_rhoa)
        calc_rhoa = max(1e-4, calc_rhoa)

        pct_log_diff = 100.0 * (math.log(calc_rhoa) - math.log(obs_rhoa))
        diffs_log.append(pct_log_diff)
        filas.append(
            {
                "mid_x": mid_x,
                "pseudo_z": pseudo_z,
                "calc_rhoa": calc_rhoa,
                "obs_rhoa": obs_rhoa,
                "pct_log_diff": pct_log_diff,
                "obs_cond": 1.0 / obs_rhoa,
            }
        )

    df_ajuste = pd.DataFrame(filas)
    rms_pct = float(np.sqrt(np.mean(np.square(diffs_log)))) if diffs_log else 0.0
    return df_ajuste, rms_pct


def _construir_resultado_desde_malla(
    meta: MetadatosArchivoDAT,
    dim: str,
    proyecto,
    dir_trabajo: str,
    n_iter: int,
    log_paso: str,
    rms_log: float,
    guardar_vtk: bool = True,
    recorte_trapezoidal: bool = True,
    topo_externa: Optional[TopografiaPerfil] = None,
    desfase_xy: Tuple[float, float] = (0.0, 0.0),
) -> ResultadoInversionERT:
    """Extrae bloques activos, esquinas, sensibilidad y ajuste desde la última malla de ResIPy."""
    malla = proyecto.meshResults[-1]
    df_m = malla.df.copy()
    elec = proyecto.elec.copy()

    # Filtrar región activa del perfil (excluir celdas de relleno lateral/profundo lejano)
    x_min, x_max = float(elec["x"].min()), float(elec["x"].max())
    if topo_externa is not None and topo_externa.longitud_total > 1.0:
        largo_linea = topo_externa.longitud_total
    elif dim == "3D" and len(elec) >= 2:
        ex_arr = elec["x"].to_numpy(dtype=float)
        ey_arr = elec["y"].to_numpy(dtype=float)
        largo_traza = float(np.sum(np.hypot(np.diff(ex_arr), np.diff(ey_arr))))
        largo_diag = math.hypot(x_max - x_min, float(elec["y"].max() - elec["y"].min()))
        largo_linea = max(1.0, largo_traza, largo_diag)
    else:
        largo_linea = max(1.0, x_max - x_min)
    z_max_elec = float(elec["z"].max())
    z_min_elec = float(elec["z"].min())
    prof_max_activa = max(15.0, largo_linea * 0.25)
    z_corte_inf = z_min_elec - prof_max_activa

    if dim == "2D":
        # Superficie local interpolada desde electrodos (soporta perfiles con o sin topografía)
        elec_ord = elec.sort_values("x")
        z_sup_local = np.interp(
            df_m["X"].to_numpy(dtype=float),
            elec_ord["x"].to_numpy(dtype=float),
            elec_ord["z"].to_numpy(dtype=float),
        )
        prof_local = z_sup_local - df_m["Z"].to_numpy(dtype=float)

        if recorte_trapezoidal:
            esp_base = max(0.5, float(meta.espaciamiento_x or 1.0))
            # Envolvente trapezoidal fiel a RES2DINV: estrechamiento lateral con la profundidad
            margen_lat = np.maximum(0.0, 1.55 * (prof_local - 0.8 * esp_base))
            x_izq = x_min + margen_lat
            x_der = x_max - margen_lat
            mascara = (
                (df_m["X"].to_numpy(dtype=float) >= x_izq - 1e-3)
                & (df_m["X"].to_numpy(dtype=float) <= x_der + 1e-3)
                & (prof_local >= -1e-3)
                & (prof_local <= prof_max_activa + 1e-3)
                & (x_der > x_izq)
            )
        else:
            mascara = (
                (df_m["X"] >= x_min - 1e-3)
                & (df_m["X"] <= x_max + 1e-3)
                & (df_m["Z"] >= z_corte_inf)
                & (df_m["Z"] <= z_max_elec + 1e-3)
            )
    else:
        y_min, y_max = float(elec["y"].min()), float(elec["y"].max())
        mascara = (
            (df_m["X"] >= x_min - 1e-3)
            & (df_m["X"] <= x_max + 1e-3)
            & (df_m["Y"] >= y_min - 1e-3)
            & (df_m["Y"] <= y_max + 1e-3)
            & (df_m["Z"] >= z_corte_inf)
            & (df_m["Z"] <= z_max_elec + 1e-3)
        )

    indices_activos = df_m.index[mascara].to_numpy()
    if len(indices_activos) == 0:
        indices_activos = df_m.index.to_numpy()

    sub = df_m.loc[indices_activos].copy()
    res_col = "Resistivity(ohm.m)" if "Resistivity(ohm.m)" in sub.columns else sub.columns[-1]
    rho = np.maximum(1e-4, sub[res_col].to_numpy(dtype=float))
    cond_sm = 1.0 / rho

    if "Sensitivity(log10)" in sub.columns:
        sens_raw = np.power(10.0, sub["Sensitivity(log10)"].to_numpy(dtype=float))
    elif "Sensitivity" in sub.columns:
        sens_raw = np.abs(sub["Sensitivity"].to_numpy(dtype=float))
    else:
        prof_rel = np.maximum(0.5, z_max_elec - sub["Z"].to_numpy(dtype=float))
        sens_raw = 1.0 / np.power(prof_rel, 1.5)

    sens_max = float(np.max(sens_raw)) if len(sens_raw) else 1.0
    rel_sens = sens_raw / max(1e-12, sens_max)
    smooth_sens = np.clip(rel_sens, 0.0, 1.0)
    uncert_pct = np.clip(100.0 * (1.0 - np.sqrt(smooth_sens)), 1.0, 99.9)

    x_out = sub["X"].to_numpy(dtype=float)
    y_out = sub["Y"].to_numpy(dtype=float) if "Y" in sub.columns else np.zeros(len(sub))
    z_out = sub["Z"].to_numpy(dtype=float)

    # Restaurar origen UTM/Relativo si se desplazó para estabilidad numérica en 3D
    if dim == "3D" and (desfase_xy[0] != 0.0 or desfase_xy[1] != 0.0):
        x_out = x_out + desfase_xy[0]
        y_out = y_out + desfase_xy[1]

    datos_bloques = {
        "X": x_out,
        "Y": y_out,
        "Z": z_out,
        "Resistivity": rho,
        "Conductivity": cond_sm,
        "RelSens": rel_sens,
        "SmoothSens": smooth_sens,
        "UncertPct": uncert_pct,
    }

    # Si es 2D con topografía externa en planta (X, Y), proyectar cada bloque sobre la traza real
    if dim == "2D" and topo_externa is not None and topo_externa.tiene_planta_xy:
        s_rel = x_out - x_min
        xg, yg, _ = topo_externa.interpolar_en_distancia(s_rel)
        datos_bloques["X_geo"] = xg
        datos_bloques["Y_geo"] = yg

    df_bloques = pd.DataFrame(datos_bloques)

    orden = np.lexsort((df_bloques["X"].to_numpy(), df_bloques["Y"].to_numpy(), -np.round(df_bloques["Z"].to_numpy(), 3)))
    df_bloques = df_bloques.iloc[orden].reset_index(drop=True)
    indices_ordenados = indices_activos[orden]

    esquinas_bloques: List[List[Tuple[float, float]]] = []
    nodos = getattr(malla, "node", None)
    connec = getattr(malla, "connection", None)
    if nodos is not None and connec is not None and dim == "2D":
        for idx_celda in indices_ordenados:
            try:
                ids_n = connec[int(idx_celda)]
                pts = [(float(nodos[int(nid), 0]), float(nodos[int(nid), 2])) for nid in ids_n[:4]]
                while len(pts) < 4:
                    pts.append(pts[-1])
                esquinas_bloques.append(pts)
            except Exception:
                cx = float(df_m.loc[idx_celda, "X"])
                cz = float(df_m.loc[idx_celda, "Z"])
                esquinas_bloques.append([(cx, cz)] * 4)

    df_ajuste, rms_ajuste_pct = _construir_tabla_ajuste(proyecto, dir_trabajo, dim)
    rms_final = rms_ajuste_pct if rms_ajuste_pct > 0 else rms_log

    ruta_vtk_tmp = None
    if guardar_vtk:
        ruta_vtk_tmp = os.path.join(dir_trabajo, f"{meta.ruta.stem}_iter{n_iter}.vtk")
        try:
            malla.vtk(ruta_vtk_tmp)
        except Exception:
            try:
                malla.write_vtk(ruta_vtk_tmp)
            except Exception:
                ruta_vtk_tmp = None

    # Restaurar origen UTM/Relativo en electrodos de salida si se desplazó para estabilidad en 3D
    elec_salida = elec.copy()
    if dim == "3D" and (desfase_xy[0] != 0.0 or desfase_xy[1] != 0.0):
        elec_salida["x"] = elec_salida["x"].to_numpy(dtype=float) + desfase_xy[0]
        elec_salida["y"] = elec_salida["y"].to_numpy(dtype=float) + desfase_xy[1]

    return ResultadoInversionERT(
        metadatos=meta,
        dimension=dim,
        rms_pct=rms_final,
        n_iteraciones=n_iter,
        df_bloques=df_bloques,
        esquinas_bloques=esquinas_bloques,
        df_ajuste=df_ajuste,
        electrodos=elec_salida,
        log_texto=log_paso,
        ruta_vtk_temporal=ruta_vtk_tmp,
        malla_resipy=malla,
        proyecto_resipy=proyecto,
        dir_temporal=None,
        topo_perfil=topo_externa,
    )


def ejecutar_inversion_ert(
    ruta_dat: str,
    params: Optional[ParametrosInversionERT] = None,
    callback_log: Optional[Callable[[str], None]] = None,
    callback_iteracion: Optional[Callable[[int, int, ResultadoInversionERT], None]] = None,
    solo_final: bool = False,
) -> ResultadoInversionERT:
    """
    Ejecuta el flujo completo de lectura .dat -> malla -> inversión iteración a
    iteración (1..max_iter) en 2D/3D (ResIPy), emitiendo cada iteración en vivo
    y retornando el resultado final junto con el historial completo de iteraciones.
    """
    from resipy import Project

    params = params or ParametrosInversionERT()

    def registrar(msg: str) -> None:
        if callback_log is not None:
            callback_log(msg)

    meta = inspeccionar_archivo_dat(ruta_dat)
    topo_externa: Optional[TopografiaPerfil] = None
    if params.usar_topografia and params.ruta_topografia and os.path.isfile(params.ruta_topografia):
        topo_externa = cargar_topografia_archivo(params.ruta_topografia, sistema=params.sistema_topografia)
        meta.tiene_topografia = True
        registrar(f"Topografía cargada: {topo_externa.resumen_corto()}")

    dim = meta.dimension if params.modalidad == "AUTO" else params.modalidad.upper()
    if dim not in ("2D", "3D"):
        dim = meta.dimension

    # Si el usuario activó inversión 3D real sobre línea curva con planta (X, Y, Z)
    usar_curva_3d = bool(params.linea_curva_3d and topo_externa is not None and topo_externa.tiene_planta_xy)
    if usar_curva_3d:
        dim = "3D"
        registrar("Modo activo: Inversión 3D real (R3t) sobre línea curva con coordenadas (X, Y, Z).")

    registrar(f"Archivo: {meta.ruta.name} ({dim} | {meta.nombre_arreglo} | {meta.n_datos} datos)")

    if dim == "3D":
        typ_proj = "cR3t" if meta.tiene_ip else "R3t"
        typ_mesh = "tetra" if usar_curva_3d else ("prism" if params.tipo_malla == "quad" else "tetra")
    else:
        typ_proj = "cR2" if meta.tiene_ip else "R2"
        typ_mesh = "quad" if params.tipo_malla == "quad" else "trian"

    dir_temp = tempfile.TemporaryDirectory(prefix="rsa_ert_")
    dir_trabajo = dir_temp.name

    registrar(f"Inicializando motor ResIPy ({typ_proj})...")
    proyecto = Project(dirname=dir_trabajo, typ=typ_proj)
    proyecto.createSurvey(str(meta.ruta), ftype="ResInv")

    # Aplicar topografía externa a los electrodos del proyecto (desplazando origen si es UTM en 3D)
    desfase_xy = (0.0, 0.0)
    if topo_externa is not None:
        x_e0 = float(proyecto.elec["x"].min())
        s_elec = proyecto.elec["x"].to_numpy(dtype=float) - x_e0
        xg_e, yg_e, zg_e = topo_externa.interpolar_en_distancia(s_elec)
        if usar_curva_3d:
            ox, oy = topo_externa.origen_xy
            desfase_xy = (ox, oy)
            proyecto.elec["x"] = xg_e - ox
            proyecto.elec["y"] = yg_e - oy
            proyecto.elec["z"] = zg_e
        else:
            proyecto.elec["x"] = s_elec
            proyecto.elec["y"] = 0.0
            proyecto.elec["z"] = zg_e

    registrar(f"Generando malla ({typ_mesh})...")
    proyecto.createMesh(typ=typ_mesh)

    proyecto.param["a_wgt"] = max(0.0, float(params.a_wgt))
    proyecto.param["b_wgt"] = max(0.005, float(params.error_pct) / 100.0)
    proyecto.param["alpha_aniso"] = max(0.1, float(params.alpha_aniso))
    proyecto.param["rho_min"] = max(0.01, float(params.rho_min))
    proyecto.param["rho_max"] = max(proyecto.param["rho_min"] * 10.0, float(params.rho_max))
    proyecto.param["tolerance"] = max(0.1, float(params.tolerance))
    proyecto.param["reg_mode"] = 0  # 0 = regularización normal (2 es solo time-lapse)
    if params.regularizacion.upper() == "L1":
        # En R2/R3t: inverse_type=2 activa filtro no lineal robusto (bloques nítidos / L1)
        proyecto.param["inverse_type"] = 2
        proyecto.param["error_mod"] = 2
    else:
        proyecto.param["inverse_type"] = 1
        proyecto.param["error_mod"] = 2

    max_it = max(1, int(params.max_iter))
    registrar(
        f"Iniciando inversión {dim} iteración por iteración ({params.regularizacion}, "
        f"hasta {max_it} iteraciones, error {params.error_pct:.2f}%)..."
    )

    historial: List[ResultadoInversionERT] = []
    log_acumulado: List[str] = []

    iteraciones_a_correr = [max_it] if (solo_final and callback_iteracion is None) else list(range(1, max_it + 1))

    for k_iter in iteraciones_a_correr:
        buf_paso = io.StringIO()

        def dump_paso(texto: str) -> None:
            buf_paso.write(texto)

        proyecto.param["max_iter"] = k_iter
        proyecto.invert(parallel=False, dump=dump_paso)

        if not proyecto.meshResults:
            raise RuntimeError(f"La inversión falló sin generar malla en la iteración {k_iter}.")

        log_paso = buf_paso.getvalue()
        log_acumulado.append(log_paso)
        rms_log, iter_real = _extraer_rms_desde_log(log_paso)

        res_k = _construir_resultado_desde_malla(
            meta=meta,
            dim=dim,
            proyecto=proyecto,
            dir_trabajo=dir_trabajo,
            n_iter=iter_real,
            log_paso=log_paso,
            rms_log=rms_log,
            guardar_vtk=True,
            recorte_trapezoidal=params.recorte_trapezoidal,
            topo_externa=topo_externa,
            desfase_xy=desfase_xy,
        )
        historial.append(res_k)

        registrar(
            f"  Iteración {iter_real}/{max_it} -> RMS: {res_k.rms_pct:.2f}% | "
            f"ρ=[{res_k.df_bloques['Resistivity'].min():.1f} .. {res_k.df_bloques['Resistivity'].max():.1f}] Ω·m"
        )
        if callback_iteracion is not None:
            callback_iteracion(k_iter, max_it, res_k)

        # Si el motor ya convergió antes de max_it, detener el lazo automáticamente
        convergio = ("solution not converged" not in log_paso.lower()) and (iter_real <= k_iter)
        if convergio and ("rms misfit" in log_paso.lower()):
            registrar(f"Convergencia alcanzada en la iteración {iter_real}.")
            break

    res_final = historial[-1]
    res_final.log_texto = "\n".join(log_acumulado)
    res_final.historial_iteraciones = historial
    res_final.dir_temporal = dir_temp
    registrar(
        f"Inversión completada: {len(historial)} iteraciones guardadas | "
        f"{len(res_final.df_bloques)} bloques activos | RMS final: {res_final.rms_pct:.2f}%"
    )
    return res_final


@dataclass
class EpocaTimeLapse:
    indice: int
    etiqueta: str
    ruta_dat: str
    nivel_embalse: Optional[float]
    resultado: ResultadoInversionERT
    pct_cambio: np.ndarray     # % cambio de resistividad respecto a T0: 100*(rho_k - rho_0)/rho_0
    ratio: np.ndarray          # rho_k / rho_0


@dataclass
class ResultadoTimeLapseERT:
    epocas: List[EpocaTimeLapse]
    dimension: str
    dir_temporal: Optional[tempfile.TemporaryDirectory] = None


def ejecutar_inversion_timelapse(
    rutas_dat: List[str],
    etiquetas: Optional[List[str]] = None,
    niveles_embalse: Optional[List[Optional[float]]] = None,
    params: Optional[ParametrosInversionERT] = None,
    callback_log: Optional[Callable[[str], None]] = None,
    callback_epoca: Optional[Callable[[int, int, EpocaTimeLapse], None]] = None,
) -> ResultadoTimeLapseERT:
    """
    Ejecuta inversión Time-Lapse multi-época (T0 = línea base, T1..Tk restringidos
    al modelo de referencia T0 mediante regularización de fondo reg_mode=1 sobre
    la misma malla). Soporta campañas con distinto número de cuadripolos y
    niveles de embalse asociados a cada fecha.
    """
    from resipy import Project

    if len(rutas_dat) < 2:
        raise ValueError("Se requieren al menos 2 archivos .dat (línea base + 1 campaña) para Time-Lapse.")

    params = params or ParametrosInversionERT()
    etiquetas = etiquetas or [Path(r).stem for r in rutas_dat]
    niveles_embalse = niveles_embalse or [None] * len(rutas_dat)

    def registrar(msg: str) -> None:
        if callback_log is not None:
            callback_log(msg)

    meta0 = inspeccionar_archivo_dat(rutas_dat[0])
    topo_externa: Optional[TopografiaPerfil] = None
    if params.usar_topografia and params.ruta_topografia and os.path.isfile(params.ruta_topografia):
        topo_externa = cargar_topografia_archivo(params.ruta_topografia, sistema=params.sistema_topografia)
        meta0.tiene_topografia = True
        registrar(f"Topografía compartida Time-Lapse: {topo_externa.resumen_corto()}")

    dim = meta0.dimension if params.modalidad == "AUTO" else params.modalidad.upper()
    usar_curva_3d = bool(params.linea_curva_3d and topo_externa is not None and topo_externa.tiene_planta_xy)
    if usar_curva_3d:
        dim = "3D"

    typ_proj = ("cR3t" if meta0.tiene_ip else "R3t") if dim == "3D" else ("cR2" if meta0.tiene_ip else "R2")
    typ_mesh = ("tetra" if usar_curva_3d else ("prism" if params.tipo_malla == "quad" else "tetra")) if dim == "3D" else ("quad" if params.tipo_malla == "quad" else "trian")

    dir_temp = tempfile.TemporaryDirectory(prefix="rsa_ert_tl_")
    epocas: List[EpocaTimeLapse] = []
    rho_malla_base = None
    rho_activos_base = None
    total = len(rutas_dat)

    for idx_ep, ruta_ep in enumerate(rutas_dat):
        etq = etiquetas[idx_ep] if idx_ep < len(etiquetas) else Path(ruta_ep).stem
        nivel = niveles_embalse[idx_ep] if idx_ep < len(niveles_embalse) else None
        meta_ep = inspeccionar_archivo_dat(ruta_ep)
        if topo_externa is not None:
            meta_ep.tiene_topografia = True

        sub_dir = os.path.join(dir_temp.name, f"epoca_{idx_ep:02d}")
        os.makedirs(sub_dir, exist_ok=True)
        rol = "LÍNEA BASE (T0)" if idx_ep == 0 else f"ÉPOCA T{idx_ep} vs T0"
        nivel_txt = f" | Embalse: {nivel:.2f} m" if nivel is not None else ""
        registrar(f"[{idx_ep + 1}/{total}] {rol}: {etq}{nivel_txt}")

        proyecto = Project(dirname=sub_dir, typ=typ_proj)
        proyecto.createSurvey(str(meta_ep.ruta), ftype="ResInv")

        desfase_xy = (0.0, 0.0)
        if topo_externa is not None:
            x_e0 = float(proyecto.elec["x"].min())
            s_elec = proyecto.elec["x"].to_numpy(dtype=float) - x_e0
            xg_e, yg_e, zg_e = topo_externa.interpolar_en_distancia(s_elec)
            if usar_curva_3d:
                ox, oy = topo_externa.origen_xy
                desfase_xy = (ox, oy)
                proyecto.elec["x"] = xg_e - ox
                proyecto.elec["y"] = yg_e - oy
                proyecto.elec["z"] = zg_e
            else:
                proyecto.elec["x"] = s_elec
                proyecto.elec["y"] = 0.0
                proyecto.elec["z"] = zg_e

        proyecto.createMesh(typ=typ_mesh)

        # Para épocas T1..Tk, inicializar res0 con el modelo invertido de T0 (restringido a fondo)
        if idx_ep > 0 and rho_malla_base is not None and len(rho_malla_base) == len(proyecto.mesh.df):
            proyecto.mesh.df["res0"] = rho_malla_base
            proyecto.param["reg_mode"] = 1
            proyecto.param["alpha_s"] = max(0.1, float(params.alpha_s_tl))
        else:
            proyecto.param["reg_mode"] = 0

        proyecto.param["max_iter"] = max(1, int(params.max_iter))
        proyecto.param["a_wgt"] = max(0.0, float(params.a_wgt))
        proyecto.param["b_wgt"] = max(0.005, float(params.error_pct) / 100.0)
        proyecto.param["alpha_aniso"] = max(0.1, float(params.alpha_aniso))
        proyecto.param["rho_min"] = max(0.01, float(params.rho_min))
        proyecto.param["rho_max"] = max(proyecto.param["rho_min"] * 10.0, float(params.rho_max))
        proyecto.param["tolerance"] = max(0.1, float(params.tolerance))
        proyecto.param["inverse_type"] = 2 if params.regularizacion.upper() == "L1" else 1
        proyecto.param["error_mod"] = 2

        buf = io.StringIO()
        proyecto.invert(parallel=False, dump=buf.write)
        if not proyecto.meshResults:
            raise RuntimeError(f"La inversión Time-Lapse falló en la época {etq}.")

        log_ep = buf.getvalue()
        rms_log, n_it = _extraer_rms_desde_log(log_ep)
        res_ep = _construir_resultado_desde_malla(
            meta=meta_ep,
            dim=dim,
            proyecto=proyecto,
            dir_trabajo=sub_dir,
            n_iter=n_it,
            log_paso=log_ep,
            rms_log=rms_log,
            guardar_vtk=True,
            recorte_trapezoidal=params.recorte_trapezoidal,
            topo_externa=topo_externa,
            desfase_xy=desfase_xy,
        )

        # Guardar vector de resistividad completa de T0 para restringir T1..Tk
        if idx_ep == 0:
            m0 = proyecto.meshResults[-1].df
            col_r = "Resistivity(ohm.m)" if "Resistivity(ohm.m)" in m0.columns else m0.columns[-1]
            rho_malla_base = np.maximum(1e-2, m0[col_r].to_numpy(dtype=float))
            rho_activos_base = res_ep.df_bloques["Resistivity"].to_numpy(dtype=float).copy()
            pct_cambio = np.zeros_like(rho_activos_base)
            ratio = np.ones_like(rho_activos_base)
        else:
            rho_k = res_ep.df_bloques["Resistivity"].to_numpy(dtype=float)
            if len(rho_k) == len(rho_activos_base):
                base_v = np.maximum(1e-4, rho_activos_base)
            else:
                # Si la geometría varió ligeramente, interpolar T0 sobre los bloques de Tk
                from scipy.spatial import cKDTree
                cols_c = ["X", "Y", "Z"] if dim == "3D" else ["X", "Z"]
                tree0 = cKDTree(epocas[0].resultado.df_bloques[cols_c].to_numpy(dtype=float))
                _, idx_nn = tree0.query(res_ep.df_bloques[cols_c].to_numpy(dtype=float), k=1)
                base_v = np.maximum(1e-4, rho_activos_base[idx_nn])
            ratio = rho_k / base_v
            pct_cambio = 100.0 * (rho_k - base_v) / base_v

        res_ep.df_bloques["Base_Res"] = rho_activos_base if len(rho_activos_base) == len(res_ep.df_bloques) else (res_ep.df_bloques["Resistivity"].to_numpy(dtype=float) / np.maximum(1e-4, ratio))
        res_ep.df_bloques["Pct_Change"] = pct_cambio
        res_ep.df_bloques["Ratio"] = ratio

        ep_obj = EpocaTimeLapse(
            indice=idx_ep,
            etiqueta=etq,
            ruta_dat=ruta_ep,
            nivel_embalse=nivel,
            resultado=res_ep,
            pct_cambio=pct_cambio,
            ratio=ratio,
        )
        epocas.append(ep_obj)
        registrar(
            f"  → {etq} OK | RMS: {res_ep.rms_pct:.2f}% | "
            f"Δρ mediano: {float(np.median(pct_cambio)):+.1f}% (rango {float(np.percentile(pct_cambio, 5)):+.1f}% .. {float(np.percentile(pct_cambio, 95)):+.1f}%)"
        )
        if callback_epoca is not None:
            callback_epoca(idx_ep + 1, total, ep_obj)

    registrar(f"Inversión Time-Lapse completada: {len(epocas)} épocas procesadas.")
    return ResultadoTimeLapseERT(epocas=epocas, dimension=dim, dir_temporal=dir_temp)
