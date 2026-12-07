"""
================================================================================
Módulo:    exportador_xyz_res.py
Propósito: Exportador de resultados de inversión ERT 2D y 3D al formato exacto
           .xyz de RES2DINV (4 secciones completas) y RES3DINV, garantizando
           compatibilidad directa con Surfer, QGIS, Rockware y flujos existentes.
================================================================================
"""

from pathlib import Path
import shutil

import numpy as np

from inversor_ert import ResultadoInversionERT


def exportar_xyz_res2dinv(
    resultado: ResultadoInversionERT,
    ruta_salida: str,
    profundidad_negativa: bool = True,
) -> Path:
    """
    Exporta un modelo 2D invertido en el formato exacto de 4 secciones de RES2DINV (.xyz):
      1. Centros de bloques (X, Depth/Elevation, Resistivity, Conductivity)
      2. Ajuste de datos (Array mid-point, Pseudo depth, Calculated, Observed, % log diff, Cond) + % RMS
      3. Sensibilidad relativa, sensibilidad suavizada e incertidumbre porcentual
      4. Coordenadas de las 4 esquinas de cada bloque + resistividad
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    df_b = resultado.df_bloques
    df_a = resultado.df_ajuste
    con_topo = bool(resultado.metadatos.tiene_topografia)
    con_geo_xy = ("X_geo" in df_b.columns) and ("Y_geo" in df_b.columns)
    etq_z = "Elevation" if con_topo else "Depth"
    n_bloques = len(df_b)

    def fmt_z(val_z: float) -> float:
        if con_topo:
            return val_z
        return -abs(val_z) if profundidad_negativa else abs(val_z)

    cab_sec1 = (
        f"/        X           Y      {etq_z:>10s}    Resistivity  Conductivity"
        if con_geo_xy
        else f"/        X       {etq_z:>10s}    Resistivity  Conductivity"
    )
    lineas = [
        f"/Name of survey line is {resultado.metadatos.nombre_linea}",
        f"/Number of blocks is {n_bloques}",
        "/The x and z coordinates of the centres of the model blocks, and",
        "/The resistivity and conductivity of each block is given below.",
        cab_sec1,
    ]

    # Sección 1: Centros de bloques (georreferenciados X, Y, Elevation si hay planta curva)
    for _, row in df_b.iterrows():
        if con_geo_xy:
            lineas.append(
                f"{row['X_geo']:12.3f} {row['Y_geo']:12.3f} {fmt_z(float(row['Z'])):12.3f} "
                f"{row['Resistivity']:12.3f} {row['Conductivity']:14.6f}"
            )
        else:
            lineas.append(
                f"{row['X']:12.3f} {fmt_z(float(row['Z'])):12.3f} "
                f"{row['Resistivity']:12.3f} {row['Conductivity']:14.6f}"
            )

    # Sección 2: Datos observados vs. calculados + % RMS
    lineas.extend([
        "/",
        "/The following section gives the X-location of the midpoint of the",
        "/array and the electrode spacing for each data point. The calculated,",
        "/observed and the percentage logarithmic difference between these",
        "/values are also given.",
        "/  Array      Pseudo      Calculated    Observed    Percent      Observed",
        "/ mid-point   depth        apparent     apparent   logarithmic   apparent",
        "/ location                resistivity  resistivity  difference  conductivity",
    ])
    for _, row in df_a.iterrows():
        z_p = -abs(float(row["pseudo_z"])) if profundidad_negativa else abs(float(row["pseudo_z"]))
        lineas.append(
            f"{row['mid_x']:10.3f} {z_p:10.3f} {row['calc_rhoa']:13.3f} "
            f"{row['obs_rhoa']:12.3f} {row['pct_log_diff']:11.3f} {row['obs_cond']:13.6f}"
        )

    lineas.extend([
        "/",
        f"/Percent RMS error for this model is {resultado.rms_pct:8.4f}",
        "/",
    ])

    # Sección 3: Sensibilidad e incertidumbre
    lineas.extend([
        "/The following section gives the relative sensitivity and",
        "/percentage uncertainity of the model resistivity values.",
        "/The x and z coordinates of the centres of the model blocks",
        "/and their resistivity values are also given.",
        "/                                            Relative       Smoothed    Percentage",
        f"/        X       {etq_z:>10s}    Resistivity  Sensitivity     Sensitivity  Uncertainity",
    ])
    for _, row in df_b.iterrows():
        lineas.append(
            f"{row['X']:12.3f} {fmt_z(float(row['Z'])):12.3f} {row['Resistivity']:12.3f} "
            f"{row['RelSens']:12.5f} {row['SmoothSens']:14.5f} {row['UncertPct']:12.2f}"
        )

    # Sección 4: Coordenadas de las 4 esquinas de cada bloque
    etq_topo = "with topography" if con_topo else "no topography"
    lineas.extend([
        "/",
        "/",
        f"/Coordinates of model blocks ({etq_topo}).",
        "/The following section gives the X- and Z-coordinates of the four",
        "/corners of each model block, followed by the block resistivity.",
        "/Block No.       First corner             Second corner           Third corner              Fourth corner      Resistivity",
        "/           X-coord.     Z-coord.     X-coord.     Z-coord.    X-coord.     Z-coord.     X-coord.     Z-coord.",
    ])
    for idx_b, (_, row) in enumerate(df_b.iterrows(), start=1):
        if idx_b - 1 < len(resultado.esquinas_bloques):
            esq = resultado.esquinas_bloques[idx_b - 1]
        else:
            cx, cz = float(row["X"]), float(row["Z"])
            esq = [(cx, cz)] * 4
        coords_txt = "".join(f" {px:11.3f} {fmt_z(pz):11.3f}" for px, pz in esq[:4])
        lineas.append(f"{idx_b:6d}  {coords_txt}  {row['Resistivity']:12.3f}")

    lineas.append("/")
    ruta.write_text("\n".join(lineas) + "\n", encoding="ascii", errors="replace")
    return ruta


def exportar_xyz_res3dinv(
    resultado: ResultadoInversionERT,
    ruta_salida: str,
    profundidad_negativa: bool = True,
) -> Path:
    """
    Exporta un modelo 3D invertido en el formato exacto de RES3DINV (.xyz):
      /       X            Y        Depth       Resistivity     Conductivity      Sensitivity
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    df_b = resultado.df_bloques
    con_topo = bool(resultado.metadatos.tiene_topografia)
    etq_z = "Elevation" if con_topo else "Depth"

    def fmt_z(val_z: float) -> float:
        if con_topo:
            return val_z
        return -abs(val_z) if profundidad_negativa else abs(val_z)

    lineas = [
        f"/Name of survey is {resultado.metadatos.nombre_linea}",
        f"/Number of blocks is {len(df_b)}",
        f"/Percent RMS error for this model is {resultado.rms_pct:8.4f}",
        "/resistivity and conductivity below each grid point is given below.",
        f"/       X            Y      {etq_z:>10s}    Resistivity     Conductivity      Sensitivity",
    ]
    for _, row in df_b.iterrows():
        lineas.append(
            f"{row['X']:11.3f} {row['Y']:12.3f} {fmt_z(float(row['Z'])):12.3f} "
            f"{row['Resistivity']:14.3f} {row['Conductivity']:15.6f} {row['RelSens']:14.5f}"
        )

    ruta.write_text("\n".join(lineas) + "\n", encoding="ascii", errors="replace")
    return ruta


def exportar_xyz(
    resultado: ResultadoInversionERT,
    ruta_salida: str,
    profundidad_negativa: bool = True,
) -> Path:
    """Despacha automáticamente la exportación .xyz según dimensión 2D o 3D."""
    if resultado.dimension == "3D":
        return exportar_xyz_res3dinv(resultado, ruta_salida, profundidad_negativa=profundidad_negativa)
    return exportar_xyz_res2dinv(resultado, ruta_salida, profundidad_negativa=profundidad_negativa)


def exportar_vtk(resultado: ResultadoInversionERT, ruta_salida_vtk: str) -> Path:
    """Copia o escribe la malla invertida en formato VTK para visualización 3D (ParaView / PyVista)."""
    destino = Path(ruta_salida_vtk)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if resultado.ruta_vtk_temporal and Path(resultado.ruta_vtk_temporal).is_file():
        shutil.copy2(resultado.ruta_vtk_temporal, destino)
    elif resultado.malla_resipy is not None:
        resultado.malla_resipy.write_vtk(str(destino))
    else:
        raise RuntimeError("No hay malla disponible para exportar a VTK.")
    return destino


def exportar_inv_res2dinv(resultado: ResultadoInversionERT, ruta_salida_inv: str) -> Path:
    """
    Exporta el historial completo de iteraciones en formato .INV compatible con RES2DINV
    (cabecera General Array en resistividad aparente, bloques por capa de cada iteración,
    resistividades aparentes calculadas, sensibilidad/incertidumbre y tabla de errores).
    """
    ruta = Path(ruta_salida_inv)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    meta = resultado.metadatos
    historial = resultado.historial_iteraciones if resultado.historial_iteraciones else [resultado]
    res_fin = historial[-1]
    esp = max(0.1, float(meta.espaciamiento_x or 1.0))

    # Construir lista de electrodos y cuadripolos desde proyecto ResIPy (o fallback desde df_ajuste)
    filas_cuad = []
    if res_fin.proyecto_resipy is not None and getattr(res_fin.proyecto_resipy, "surveys", None):
        df_surv = res_fin.proyecto_resipy.surveys[0].df
        elec = res_fin.electrodos
        mapa_e = {}
        for idx_r, erow in elec.iterrows():
            etq = str(erow.get("label", idx_r + 1)).strip()
            coord = (float(erow["x"]), float(erow["z"]))
            mapa_e[etq] = coord
            mapa_e[str(idx_r + 1)] = coord
        for i_row, (_, srow) in enumerate(df_surv.iterrows()):
            ca = mapa_e.get(str(srow["a"]).strip(), (0.0, 0.0))
            cb = mapa_e.get(str(srow["b"]).strip(), (0.0, 0.0))
            cm = mapa_e.get(str(srow["m"]).strip(), (0.0, 0.0))
            cn = mapa_e.get(str(srow["n"]).strip(), (0.0, 0.0))
            obs_r = float(res_fin.df_ajuste.iloc[i_row]["obs_rhoa"]) if i_row < len(res_fin.df_ajuste) else 100.0
            filas_cuad.append((ca[0], ca[1], cb[0], cb[1], cn[0], cn[1], cm[0], cm[1], obs_r))
    else:
        for _, arow in res_fin.df_ajuste.iterrows():
            mx = float(arow["mid_x"])
            filas_cuad.append((mx - esp, 0.0, mx, 0.0, mx + 2 * esp, 0.0, mx + esp, 0.0, float(arow["obs_rhoa"])))

    n_datos = len(filas_cuad)
    subcod = meta.subcodigo_arreglo if meta.subcodigo_arreglo is not None else meta.codigo_arreglo

    # Agrupar bloques del modelo por capas de profundidad Z (redondeo a 2 decimales)
    df_b0 = res_fin.df_bloques.copy()
    df_b0["_z_grp"] = np.round(df_b0["Z"].to_numpy(dtype=float), 2)
    capas_z = sorted(df_b0["_z_grp"].unique(), reverse=True)
    n_capas = len(capas_z)
    n_bloques = len(df_b0)
    rms_ini = historial[0].rms_pct if historial else res_fin.rms_pct

    lineas = [
        f"{meta.nombre_linea}",
        f"{esp:12.4f}",
        "11",
        f"{subcod}",
        "Type of measurement (0=resistivity,1=resistance)",
        "0",
        f"{n_datos}",
        "2",
        "0",
    ]
    for xa, za, xb, zb, xn, zn, xm, zm, rho_obs in filas_cuad:
        lineas.append(
            f"    4  {xa:11.4f}  {za:11.4f}  {xb:11.4f}  {zb:11.4f}  "
            f"{xn:11.4f}  {zn:11.4f}  {xm:11.4f}  {zm:11.4f}  {rho_obs:10.2f}"
        )

    lineas.extend([
        "INVERSION RESULTS",
        "Initial RMS error",
        f"{rms_ini:6.2f}",
        "NUMBER OF LAYERS",
        f"{n_capas}",
        "NUMBER OF BLOCKS",
        f"{n_bloques}",
    ])

    # Escribir cada iteración disponible
    for r_it in historial:
        lineas.append(f"ITERATION {r_it.n_iteraciones}")
        lineas.append("MODEL RESISTIVITY")
        df_it = r_it.df_bloques.copy()
        df_it["_z_grp"] = np.round(df_it["Z"].to_numpy(dtype=float), 2)
        z_sup = float(r_it.electrodos["z"].max()) if len(r_it.electrodos) else 0.0

        for j_capa, z_val in enumerate(capas_z, start=1):
            sub_c = df_it[df_it["_z_grp"] == z_val].sort_values("X")
            lineas.append(f"LAYER {j_capa}")
            prof_fondo = abs(z_sup - z_val)
            if j_capa < n_capas:
                lineas.append(f"{len(sub_c)},  {prof_fondo:11.4f}")
            else:
                lineas.append(f"{len(sub_c)},")
            xs_c = sub_c["X"].to_numpy(dtype=float)
            rhos_c = sub_c["Resistivity"].to_numpy(dtype=float)
            for k_b, (xb_c, rb_c) in enumerate(zip(xs_c, rhos_c)):
                if k_b < len(xs_c) - 1:
                    pos_u = (xb_c + 0.5 * esp) / esp
                    lineas.append(f"{pos_u:12.4f}, {rb_c:11.2f}")
                else:
                    lineas.append(f"              {rb_c:11.2f}")

        lineas.append("CALCULATED APPARENT RESISTIVITY")
        df_aj = r_it.df_ajuste
        for i_d, (xa, za, xb, zb, xn, zn, xm, zm, rho_obs) in enumerate(filas_cuad):
            rho_calc = float(df_aj.iloc[i_d]["calc_rhoa"]) if i_d < len(df_aj) else rho_obs
            lineas.append(
                f"4  {xa:11.4f}  {za:11.4f}  {xb:11.4f}  {zb:11.4f}  "
                f"{xn:11.4f}  {zn:11.4f}  {xm:11.4f}  {zm:11.4f}  {rho_calc:10.2f}"
            )
        lineas.append(f"{r_it.rms_pct:7.2f}")

    # Bloque de modelo de referencia y sensibilidades
    rho_geom = float(np.exp(np.mean(np.log(np.maximum(1e-4, res_fin.df_ajuste["obs_rhoa"].to_numpy(dtype=float)))))) if len(res_fin.df_ajuste) else 100.0
    lineas.extend([
        "REFERENCE MODEL USED",
        "CONSTANT REFERENCE MODEL METHOD",
        "Reference resistivity is",
        f"{rho_geom:.3f}",
        "Blocks sensitivity and uncertainity values (with smoothness constrain)",
        "                     Resistivity",
        "Block No.  Sensitivity  % Approximate Uncertainity",
    ])
    for idx_b, (_, brow) in enumerate(df_b0.iterrows(), start=1):
        lineas.append(f"{idx_b:6d}  {float(brow['RelSens']):11.4f}  {float(brow['UncertPct']):10.2f}")

    avg_sens = float(df_b0["RelSens"].mean()) if len(df_b0) else 0.0
    lineas.extend([
        f"Average Sensitivity {avg_sens:.4f}",
        "Model inversion constraint",
        "1",
        "Data inversion constraint",
        "1",
        "",
    ])

    # Estadísticas y distribución de error final
    if len(res_fin.df_ajuste):
        diffs = (
            np.log(np.maximum(1e-4, res_fin.df_ajuste["obs_rhoa"].to_numpy(dtype=float)))
            - np.log(np.maximum(1e-4, res_fin.df_ajuste["calc_rhoa"].to_numpy(dtype=float)))
        )
        mean_err = float(np.mean(diffs))
        abs_err = float(np.mean(np.abs(diffs)))
        std_err = float(np.std(diffs))
    else:
        mean_err = abs_err = std_err = 0.0

    lineas.extend([
        f"Mean Error {mean_err:.4f}",
        f"Average absolute error {abs_err:.4f}",
        f"Standard deviation of error distribution {std_err:.4f}",
        "Error Distribution",
    ])
    for i_d, (xa, _za, xb, _zb, _xn, _zn, _xm, _zm, rho_obs) in enumerate(filas_cuad):
        rho_calc = float(res_fin.df_ajuste.iloc[i_d]["calc_rhoa"]) if i_d < len(res_fin.df_ajuste) else rho_obs
        dlog = float(np.log(max(1e-4, rho_obs)) - np.log(max(1e-4, rho_calc)))
        marca = "   ***" if abs(dlog) > 0.25 else ""
        lineas.append(f"{xa:12.4f}, {abs(xb - xa):10.4f}, {rho_obs:9.2f}, {rho_calc:9.2f}, {dlog:7.4f}{marca}")

    lineas.extend(["", "Iteration  Time for this iteration  Total Time   % RMS Error"])
    for r_it in historial:
        lineas.append(f"{r_it.n_iteraciones:6d}               0.00               0.00      {r_it.rms_pct:6.3f}")

    lineas.extend([
        "",
        "Generado por RSA Geotecnia (ResIPy R2/R3t) — Formato compatible RES2DINV .INV",
    ])

    ruta.write_text("\n".join(lineas) + "\n", encoding="ascii", errors="replace")
    return ruta


def exportar_xyz_timelapse(
    epoca,
    ruta_salida: str,
    profundidad_negativa: bool = True,
) -> Path:
    """
    Exporta una época Time-Lapse en formato .xyz con resistividad actual,
    resistividad base (T0), cambio porcentual (% Δρ) y razón (ρ/ρ0).
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    res = epoca.resultado
    df_b = res.df_bloques
    con_topo = bool(res.metadatos.tiene_topografia)
    con_geo = ("X_geo" in df_b.columns) and ("Y_geo" in df_b.columns)
    etq_z = "Elevation" if con_topo else "Depth"

    def fmt_z(val_z: float) -> float:
        if con_topo:
            return val_z
        return -abs(val_z) if profundidad_negativa else abs(val_z)

    nivel_txt = f"{epoca.nivel_embalse:.2f} m" if epoca.nivel_embalse is not None else "No especificado"
    lineas = [
        f"/Time-Lapse ERT Epoch: {epoca.etiqueta} (T{epoca.indice})",
        f"/Reservoir Level: {nivel_txt}",
        f"/Percent RMS error for this model is {res.rms_pct:8.4f}",
        f"/Number of blocks is {len(df_b)}",
    ]

    if res.dimension == "3D" or con_geo:
        lineas.append(f"/        X           Y      {etq_z:>10s}    Resistivity     Base_Res   Pct_Change     Ratio")
        for _, row in df_b.iterrows():
            xv = row["X_geo"] if con_geo else row["X"]
            yv = row["Y_geo"] if con_geo else row["Y"]
            lineas.append(
                f"{xv:12.3f} {yv:12.3f} {fmt_z(float(row['Z'])):12.3f} "
                f"{row['Resistivity']:12.3f} {row['Base_Res']:12.3f} {row['Pct_Change']:11.2f} {row['Ratio']:9.4f}"
            )
    else:
        lineas.append(f"/        X      {etq_z:>10s}    Resistivity     Base_Res   Pct_Change     Ratio")
        for _, row in df_b.iterrows():
            lineas.append(
                f"{row['X']:12.3f} {fmt_z(float(row['Z'])):12.3f} "
                f"{row['Resistivity']:12.3f} {row['Base_Res']:12.3f} {row['Pct_Change']:11.2f} {row['Ratio']:9.4f}"
            )

    ruta.write_text("\n".join(lineas) + "\n", encoding="ascii", errors="replace")
    return ruta
