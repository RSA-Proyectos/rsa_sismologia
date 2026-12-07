"""
================================================================================
Módulo:    graficos_ert.py
Propósito: Paletas de color configurables (incluyendo escala discreta estilo
           RES2DINV) y generadores de figuras Matplotlib para la GUI PyQt5,
           exportación PNG y reportes técnicos PDF (ReportLab).
================================================================================
"""

from typing import Dict, List, Optional, Tuple

import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap, LogNorm
from matplotlib.figure import Figure
from matplotlib.ticker import FixedFormatter, FixedLocator
from scipy.spatial import cKDTree

from inversor_ert import ResultadoInversionERT

# Paleta discreta clásica de 16 colores fiel al reporte de RES2DINV
COLORES_RES2DINV_16 = [
    "#00007F",  # Azul marino oscuro (muy conductor)
    "#0000D4",  # Azul profundo
    "#0038FF",  # Azul brillante
    "#0088FF",  # Azul celeste
    "#00D4FF",  # Cian
    "#00FFC4",  # Turquesa
    "#00E64D",  # Verde claro
    "#00A800",  # Verde medio
    "#55CC00",  # Verde amarillento
    "#B4E600",  # Lima
    "#FFFF00",  # Amarillo
    "#FFB400",  # Naranja claro
    "#FF6600",  # Naranja intenso
    "#E61A00",  # Rojo
    "#A80018",  # Rojo oscuro
    "#600060",  # Púrpura (muy resistivo)
]

CMAP_RES2DINV = ListedColormap(COLORES_RES2DINV_16, name="res2dinv_clasica")

# Catálogo de escalas disponibles en la interfaz y en los reportes PDF
ESCALAS_COLOR_ERT: Dict[str, Dict[str, object]] = {
    "RES2DINV Clásica (discreta)": {"cmap": CMAP_RES2DINV, "discreta": True, "n_niveles": 16},
    "Arcoíris Continuo (Jet)": {"cmap": "jet", "discreta": False, "n_niveles": 24},
    "Turbo (Perceptual)": {"cmap": "turbo", "discreta": False, "n_niveles": 24},
    "Viridis (Científica)": {"cmap": "viridis", "discreta": False, "n_niveles": 24},
    "Cividis (Daltónicos)": {"cmap": "cividis", "discreta": False, "n_niveles": 24},
    "Escala de Grises": {"cmap": "gray_r", "discreta": False, "n_niveles": 20},
}

NOMBRES_ESCALAS_COLOR: List[str] = list(ESCALAS_COLOR_ERT.keys())


def obtener_config_escala(
    nombre_escala: str, vmin: float, vmax: float
) -> Tuple[object, object, np.ndarray, np.ndarray]:
    """
    Devuelve (cmap, norm, levels, ticks) para la escala seleccionada en [vmin, vmax].
    """
    cfg = ESCALAS_COLOR_ERT.get(nombre_escala, ESCALAS_COLOR_ERT[NOMBRES_ESCALAS_COLOR[0]])
    vmin = max(0.5, float(vmin))
    vmax = max(vmin * 2.0, float(vmax))
    cmap = cfg["cmap"]
    es_discreta = bool(cfg["discreta"])
    n_niv = int(cfg["n_niveles"])

    if es_discreta:
        niveles = np.geomspace(vmin, vmax, n_niv + 1)
        norm = BoundaryNorm(niveles, ncolors=n_niv, clip=True)
        # Etiquetas cada 2 límites (como RES2DINV: 8 etiquetas limpias)
        ticks = niveles[1::2]
    else:
        niveles = np.geomspace(vmin, vmax, n_niv)
        norm = LogNorm(vmin=vmin, vmax=vmax)
        candidatos = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000]
        ticks_c = [t for t in candidatos if vmin * 0.95 <= t <= vmax * 1.05]
        ticks = np.array(ticks_c if len(ticks_c) >= 3 else np.geomspace(vmin, vmax, 7), dtype=float)

    return cmap, norm, niveles, ticks


def formatear_tick_rho(valor: float) -> str:
    """Formatea valores de resistividad en Ω·m sin notación científica fea."""
    if valor >= 1000.0:
        return f"{valor:.0f}"
    if valor >= 100.0:
        return f"{valor:.0f}"
    if valor >= 10.0:
        return f"{valor:.1f}"
    return f"{valor:.2f}"


def agregar_colorbar_ert(
    fig: Figure,
    mappable,
    ax,
    ticks: np.ndarray,
    orientacion: str = "vertical",
    etiqueta: str = "Resistividad (Ω·m)",
    pad: float = 0.02,
    shrink: float = 0.88,
    aspect: int = 24,
):
    """Agrega una barra de color con etiquetas numéricas legibles en Ω·m."""
    cbar = fig.colorbar(
        mappable,
        ax=ax,
        orientation=orientacion,
        pad=pad,
        shrink=shrink,
        aspect=aspect,
    )
    cbar.locator = FixedLocator(list(ticks))
    cbar.formatter = FixedFormatter([formatear_tick_rho(t) for t in ticks])
    cbar.minorticks_off()
    cbar.update_ticks()
    cbar.set_label(etiqueta, fontsize=9)
    cbar.ax.tick_params(labelsize=8)
    return cbar


def extraer_cortina_desde_3d(res: ResultadoInversionERT, recorte_trapezoidal: bool = True):
    """
    Extrae una cortina vertical 2D (distancia acumulada s vs elevación Z)
    a lo largo de la traza curva de electrodos desde un volumen 3D invertido por R3t.
    """
    elec = res.electrodos
    ex = elec["x"].to_numpy(dtype=float)
    ey = elec["y"].to_numpy(dtype=float)
    ez = elec["z"].to_numpy(dtype=float)
    ds = np.hypot(np.diff(ex), np.diff(ey))
    s_elec = np.concatenate([[0.0], np.cumsum(ds)])
    largo = float(s_elec[-1])
    if largo <= 1e-3:
        return None

    prof_max = max(12.0, min(largo * 0.25, float(ez.max() - res.df_bloques["Z"].min())))
    s_grid = np.linspace(0.0, largo, 96)
    p_grid = np.linspace(0.6, prof_max, 36)
    S, P = np.meshgrid(s_grid, p_grid)

    X_traza = np.interp(S, s_elec, ex)
    Y_traza = np.interp(S, s_elec, ey)
    Z_sup = np.interp(S, s_elec, ez)
    Z_eval = Z_sup - P

    pts_3d = res.df_bloques[["X", "Y", "Z"]].to_numpy(dtype=float)
    log_rho = np.log10(np.maximum(1e-4, res.df_bloques["Resistivity"].to_numpy(dtype=float)))
    tree = cKDTree(pts_3d)
    q_pts = np.column_stack([X_traza.ravel(), Y_traza.ravel(), Z_eval.ravel()])
    k_vec = min(8, len(pts_3d))
    dists, idxs = tree.query(q_pts, k=k_vec)
    if k_vec == 1:
        dists = dists[:, None]
        idxs = idxs[:, None]
    pesos = 1.0 / np.maximum(0.25, dists) ** 2
    val_log = np.sum(pesos * log_rho[idxs], axis=1) / np.sum(pesos, axis=1)
    RHO = np.power(10.0, val_log).reshape(S.shape)

    if recorte_trapezoidal:
        esp_base = max(0.5, float(res.metadatos.espaciamiento_x or 1.0))
        margen = np.maximum(0.0, 1.55 * (P - 0.8 * esp_base))
        fuera = (S < margen) | (S > largo - margen)
        RHO = np.ma.masked_where(fuera, RHO)

    return S, Z_eval, RHO, s_elec, ez


def _calcular_rango_rho_unificado(res: ResultadoInversionERT) -> Tuple[float, float]:
    """Calcula un rango [vmin, vmax] común para pseudosecciones y modelo invertido."""
    vals = [res.df_bloques["Resistivity"].to_numpy(dtype=float)]
    if not res.df_ajuste.empty:
        vals.append(res.df_ajuste["obs_rhoa"].to_numpy(dtype=float))
        vals.append(res.df_ajuste["calc_rhoa"].to_numpy(dtype=float))
    todo = np.concatenate([v[np.isfinite(v) & (v > 0)] for v in vals if len(v) > 0])
    vmin = max(1.0, float(np.percentile(todo, 2)))
    vmax = max(vmin * 4.0, float(np.percentile(todo, 98)))
    return vmin, vmax


def dibujar_triple_res2dinv(
    fig: Figure,
    res: ResultadoInversionERT,
    nombre_escala: str = "RES2DINV Clásica (discreta)",
    recorte_trapezoidal: bool = True,
) -> None:
    """
    Dibuja la presentación clásica de 3 paneles estilo RES2DINV:
      1) Pseudosección de Resistividad Aparente Medida
      2) Pseudosección de Resistividad Aparente Calculada
      3) Sección del Modelo Invertido de Resistividad
    Con escala de colores unificada horizontal en la parte inferior.
    """
    fig.clear()
    df_a = res.df_ajuste
    df_b = res.df_bloques
    vmin, vmax = _calcular_rango_rho_unificado(res)
    cmap, norm, niveles, ticks = obtener_config_escala(nombre_escala, vmin, vmax)

    # Eje X unificado a lo largo de la línea
    if res.dimension == "3D":
        cortina = extraer_cortina_desde_3d(res, recorte_trapezoidal=recorte_trapezoidal)
        if cortina is not None:
            S_c, Z_c, RHO_c, s_el, ez_el = cortina
            x_min_g, x_max_g = float(s_el.min()), float(s_el.max())
        else:
            x_min_g, x_max_g = float(df_b["X"].min()), float(df_b["X"].max())
    else:
        cortina = None
        x_min_g = float(res.electrodos["x"].min())
        x_max_g = float(res.electrodos["x"].max())

    gs = fig.add_gridspec(4, 1, height_ratios=[1.0, 1.0, 1.25, 0.14], hspace=0.56)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
    ax3 = fig.add_subplot(gs[2, 0], sharex=ax1)
    cax = fig.add_subplot(gs[3, 0])

    # Panel 1 y Panel 2: Pseudosecciones Medida y Calculada
    if not df_a.empty and len(df_a) >= 6:
        mx = df_a["mid_x"].to_numpy(dtype=float)
        # Si es 3D, mapear mid_x al rango [0, largo] si hace falta
        if res.dimension == "3D" and (mx.max() > x_max_g + 10.0 or mx.min() < x_min_g - 10.0):
            mx = np.interp(mx, [mx.min(), mx.max()], [x_min_g, x_max_g])
        pz = -np.abs(df_a["pseudo_z"].to_numpy(dtype=float))
        obs = df_a["obs_rhoa"].to_numpy(dtype=float)
        calc = df_a["calc_rhoa"].to_numpy(dtype=float)

        for ax_p, valores, tit_p in [
            (ax1, obs, "Pseudosección de Resistividad Aparente Medida"),
            (ax2, calc, "Pseudosección de Resistividad Aparente Calculada"),
        ]:
            try:
                ax_p.tricontourf(mx, pz, valores, levels=niveles, norm=norm, cmap=cmap, extend="both")
            except Exception:
                ax_p.scatter(mx, pz, c=valores, norm=norm, cmap=cmap, s=16)
            ax_p.set_ylabel("Ps. Z (m)", fontsize=8.5)
            ax_p.set_title(tit_p, fontsize=9, fontweight="bold", loc="left", pad=3)
            ax_p.set_xlim(x_min_g, x_max_g)
            ax_p.grid(True, linestyle=":", alpha=0.35)
            ax_p.tick_params(labelsize=8)
    else:
        for ax_p, tit_p in [
            (ax1, "Pseudosección Medida (sin datos de cuadripolos)"),
            (ax2, "Pseudosección Calculada (sin datos de cuadripolos)"),
        ]:
            ax_p.text(0.5, 0.5, tit_p, ha="center", va="center", transform=ax_p.transAxes, fontsize=9, color="#64748b")
            ax_p.set_axis_off()

    # Panel 3: Modelo Invertido
    if res.dimension == "3D" and cortina is not None:
        S_c, Z_c, RHO_c, s_el, ez_el = cortina
        mappable = ax3.contourf(S_c, Z_c, RHO_c, levels=niveles, norm=norm, cmap=cmap, extend="both")
        ax3.scatter(s_el, ez_el, marker="v", s=16, color="black", zorder=5)
        ax3.set_ylabel("Elevación Z (m)", fontsize=8.5)
        tit3 = (
            f"Modelo Invertido (Cortina 3D) — Iteración {res.n_iteraciones} | "
            f"RMS = {res.rms_pct:.2f}% | {res.metadatos.nombre_linea}"
        )
    else:
        rho_m = df_b["Resistivity"].to_numpy(dtype=float)
        mappable = ax3.tricontourf(
            df_b["X"].to_numpy(dtype=float),
            df_b["Z"].to_numpy(dtype=float),
            rho_m,
            levels=niveles,
            norm=norm,
            cmap=cmap,
            extend="both",
        )
        ax3.scatter(res.electrodos["x"], res.electrodos["z"], marker="v", s=18, color="black", zorder=5)
        ax3.set_ylabel("Z / Prof. (m)", fontsize=8.5)
        tit3 = (
            f"Sección del Modelo Invertido 2D — Iteración {res.n_iteraciones} | "
            f"RMS = {res.rms_pct:.2f}% | {res.metadatos.nombre_linea}"
        )

    ax3.set_xlabel(
        f"Distancia a lo largo del perfil (m)   |   Espaciamiento base: {res.metadatos.espaciamiento_x or 0:.2f} m",
        fontsize=8.5,
    )
    ax3.set_title(tit3, fontsize=9, fontweight="bold", loc="left", pad=3)
    ax3.set_xlim(x_min_g, x_max_g)
    ax3.grid(True, linestyle=":", alpha=0.35)
    ax3.tick_params(labelsize=8)

    # Barra de color horizontal unificada
    cbar = fig.colorbar(mappable, cax=cax, orientation="horizontal")
    cbar.locator = FixedLocator(list(ticks))
    cbar.formatter = FixedFormatter([formatear_tick_rho(t) for t in ticks])
    cbar.minorticks_off()
    cbar.update_ticks()
    cbar.set_label("Resistividad (Ω·m)", fontsize=8.5, fontweight="bold")
    cbar.ax.tick_params(labelsize=8)

    fig.subplots_adjust(left=0.09, right=0.97, top=0.94, bottom=0.09)


def dibujar_corte_planta_3d(
    ax,
    res: ResultadoInversionERT,
    prof_corte: float,
    cmap,
    norm,
    niveles: np.ndarray,
):
    """Dibuja un corte horizontal (planta Este-Norte) del volumen 3D con la traza de electrodos."""
    df = res.df_bloques
    elec = res.electrodos
    z_sup_med = float(elec["z"].mean())
    z_obj = z_sup_med - prof_corte
    dz = max(2.5, prof_corte * 0.22)
    corte = df[np.abs(df["Z"] - z_obj) <= dz]
    if len(corte) < 6:
        idx_cerca = np.argsort(np.abs(df["Z"].to_numpy() - z_obj))[: min(400, len(df))]
        corte = df.iloc[idx_cerca]

    try:
        sc = ax.tricontourf(
            corte["X"].to_numpy(),
            corte["Y"].to_numpy(),
            corte["Resistivity"].to_numpy(),
            levels=niveles,
            norm=norm,
            cmap=cmap,
            extend="both",
        )
    except Exception:
        sc = ax.scatter(
            corte["X"],
            corte["Y"],
            c=corte["Resistivity"],
            norm=norm,
            cmap=cmap,
            s=32,
        )

    ex = elec["x"].to_numpy(dtype=float)
    ey = elec["y"].to_numpy(dtype=float)
    ax.plot(ex, ey, "-", color="black", linewidth=2.0, zorder=6)
    ax.scatter(ex, ey, s=16, color="white", edgecolor="black", linewidth=0.7, zorder=7)
    if len(ex) >= 2:
        ax.annotate(
            "P1",
            (ex[0], ey[0]),
            xytext=(5, 5),
            textcoords="offset points",
            fontsize=8,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.85),
        )
        ax.annotate(
            f"P{len(ex)}",
            (ex[-1], ey[-1]),
            xytext=(5, 5),
            textcoords="offset points",
            fontsize=8,
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", alpha=0.85),
        )

    ax.set_xlabel("Este / X (m)", fontsize=8.5)
    ax.set_ylabel("Norte / Y (m)", fontsize=8.5)
    ax.set_title(f"Planta a -{prof_corte:.1f} m (Z ≈ {z_obj:.1f} m)", fontsize=9.5, fontweight="bold")
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, linestyle=":", alpha=0.45)
    ax.tick_params(labelsize=8)
    return sc


def dibujar_ajuste_convergencia(
    fig: Figure,
    res: ResultadoInversionERT,
    historial_iteraciones: Optional[List[ResultadoInversionERT]] = None,
) -> None:
    """Dibuja el panel de control de calidad: ajuste observado vs. calculado, residuales y curva RMS."""
    fig.clear()
    df_a = res.df_ajuste
    if df_a.empty:
        return

    hist = historial_iteraciones or []
    mostrar_curva = len(hist) >= 2
    n_cols = 3 if mostrar_curva else 2

    ax1 = fig.add_subplot(1, n_cols, 1)
    obs = df_a["obs_rhoa"].to_numpy(dtype=float)
    calc = df_a["calc_rhoa"].to_numpy(dtype=float)
    ax1.loglog(obs, calc, "o", markersize=2.8, alpha=0.65, color="#1d4ed8")
    lo = min(float(obs.min()), float(calc.min()))
    hi = max(float(obs.max()), float(calc.max()))
    ax1.loglog([lo, hi], [lo, hi], "--", color="#dc2626", linewidth=1.2)
    ax1.set_xlabel("ρa observada (Ω·m)", fontsize=8.5)
    ax1.set_ylabel("ρa calculada (Ω·m)", fontsize=8.5)
    ax1.set_title(f"Ajuste Iter {res.n_iteraciones} (RMS={res.rms_pct:.2f}%)", fontsize=9, fontweight="bold")
    ax1.grid(True, which="both", linestyle=":", alpha=0.45)
    ax1.tick_params(labelsize=8)

    ax2 = fig.add_subplot(1, n_cols, 2)
    ax2.hist(df_a["pct_log_diff"].to_numpy(dtype=float), bins=28, color="#0284c7", edgecolor="white", alpha=0.85)
    ax2.axvline(0.0, color="#dc2626", linestyle="--", linewidth=1.1)
    ax2.set_xlabel("Diferencia logarítmica (%)", fontsize=8.5)
    ax2.set_ylabel("Frecuencia", fontsize=8.5)
    ax2.set_title("Distribución de Residuales (%)", fontsize=9, fontweight="bold")
    ax2.grid(True, linestyle=":", alpha=0.45)
    ax2.tick_params(labelsize=8)

    if mostrar_curva:
        ax3 = fig.add_subplot(1, n_cols, 3)
        xs_it = [r.n_iteraciones for r in hist]
        ys_rms = [r.rms_pct for r in hist]
        ax3.plot(xs_it, ys_rms, "-o", color="#15803d", linewidth=1.8, markersize=5)
        ax3.scatter([res.n_iteraciones], [res.rms_pct], color="#dc2626", s=65, zorder=5)
        ax3.set_xlabel("Iteración", fontsize=8.5)
        ax3.set_ylabel("RMS (%)", fontsize=8.5)
        ax3.set_title("Convergencia % RMS", fontsize=9, fontweight="bold")
        ax3.set_xticks(xs_it)
        ax3.grid(True, linestyle=":", alpha=0.45)
        ax3.tick_params(labelsize=8)

    fig.tight_layout()
