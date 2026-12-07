"""
================================================================================
Módulo:    reporte_pdf_ert.py
Propósito: Generación de reportes técnicos completos de Tomografía de
           Resistividad Eléctrica (ERT 2D/3D) en PDF usando ReportLab,
           reutilizando exactamente los membretes (cabecera.emf), pie de página
           (pie.emf) y marca de agua (logoRSA.emf) de los reportes sísmicos RSA.
================================================================================
"""

from datetime import datetime
import os
from pathlib import Path
import tempfile
from typing import List, Optional

import numpy as np
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

from graficos_ert import (
    agregar_colorbar_ert,
    dibujar_ajuste_convergencia,
    dibujar_corte_planta_3d,
    dibujar_triple_res2dinv,
    obtener_config_escala,
)
from inversor_ert import ParametrosInversionERT, ResultadoInversionERT

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_REPO = RUTA_GEOTECNIA.parent
RUTA_ASSETS_GEOTECNIA = RUTA_GEOTECNIA / "datos"
RUTA_ASSETS_RSA = RUTA_REPO / "procesamiento" / "datos"


def _resolver_asset_pdf(nombre: str) -> Path:
    """Prioriza los assets propios de geotecnia/datos/ y usa procesamiento/datos/ como respaldo."""
    cand_geo = RUTA_ASSETS_GEOTECNIA / nombre
    if cand_geo.is_file():
        return cand_geo
    return RUTA_ASSETS_RSA / nombre


def _dibujar_membrete_rsa(
    lienzo: canvas.Canvas,
    titulo: str,
    subtitulo: str,
    num_pagina: int,
    total_paginas: int,
) -> None:
    """
    Aplica el membrete institucional oficial desde geotecnia/datos/
    (cabecera.emf, pie.emf y marca de agua logoRSA.emf).
    """
    ancho_pag, alto_pag = A4
    cabecera = _resolver_asset_pdf("cabecera.emf")
    pie = _resolver_asset_pdf("pie.emf")
    logo_rsa = _resolver_asset_pdf("logoRSA.emf")

    lienzo.setPageSize(A4)

    # Marca de agua centrada detrás del contenido (misma imagen pre-atenuada que los reportes sísmicos RSA)
    if logo_rsa.is_file():
        lienzo.saveState()
        lienzo.drawImage(str(logo_rsa), 100, 310, 400, 200, mask="auto")
        lienzo.restoreState()

    # Cabecera oficial RSA
    if cabecera.is_file():
        lienzo.drawImage(str(cabecera), 48, 782, 500, 50)

    # Pie oficial RSA
    if pie.is_file():
        lienzo.drawImage(str(pie), 446, 12, 140, 46)

    # Línea separadora bajo cabecera
    lienzo.saveState()
    lienzo.setStrokeColor(colors.HexColor("#1e3a8a"))
    lienzo.setLineWidth(1.0)
    lienzo.line(45, 774, ancho_pag - 45, 774)

    # Título y subtítulo centrados
    lienzo.setFillColor(colors.HexColor("#0f172a"))
    lienzo.setFont("Helvetica-Bold", 13.5)
    tw = stringWidth(titulo, "Helvetica-Bold", 13.5)
    lienzo.drawString((ancho_pag - tw) / 2.0, 756, titulo)

    lienzo.setFillColor(colors.HexColor("#334155"))
    lienzo.setFont("Helvetica", 9.5)
    sw = stringWidth(subtitulo, "Helvetica", 9.5)
    lienzo.drawString((ancho_pag - sw) / 2.0, 742, subtitulo)

    # Pie de texto izquierdo + numeración de página
    lienzo.setStrokeColor(colors.HexColor("#cbd5e1"))
    lienzo.setLineWidth(0.6)
    lienzo.line(45, 62, ancho_pag - 45, 62)

    lienzo.setFillColor(colors.HexColor("#475569"))
    lienzo.setFont("Helvetica", 7.8)
    fecha_gen = datetime.now().strftime("%Y-%m-%d %H:%M")
    lienzo.drawString(48, 46, f"Red Sísmica del Austro (RSA) — Módulo Geotecnia ERT | Generado: {fecha_gen}")
    lienzo.drawString(48, 34, f"Página {num_pagina} de {total_paginas}")
    lienzo.restoreState()


def _dibujar_tabla_reportlab(
    lienzo: canvas.Canvas,
    datos: List[List[str]],
    anchos_col: List[float],
    x: float,
    y_superior: float,
    color_cabecera: str = "#1e3a8a",
    tam_fuente: float = 8.0,
) -> float:
    """Dibuja una tabla estilizada con ReportLab Platypus y retorna la coordenada Y inferior."""
    tabla = Table(datos, colWidths=anchos_col)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(color_cabecera)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), tam_fuente),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ]
        )
    )
    _, h_tabla = tabla.wrapOn(lienzo, sum(anchos_col), 600)
    y_inf = y_superior - h_tabla
    tabla.drawOn(lienzo, x, y_inf)
    return y_inf


def generar_reporte_pdf_ert(
    resultado: ResultadoInversionERT,
    ruta_pdf: str,
    historial_iteraciones: Optional[List[ResultadoInversionERT]] = None,
    params: Optional[ParametrosInversionERT] = None,
    nombre_escala: str = "RES2DINV Clásica (discreta)",
    prof_planta_3d: float = 15.0,
) -> str:
    """
    Genera un reporte técnico completo en PDF (2 páginas A4) con membrete y marca
    de agua institucional RSA:
      - Página 1: Metadatos de campaña, resumen cuantitativo y Sección Triple
        estilo RES2DINV (Medida + Calculada + Modelo Invertido).
      - Página 2: Control de calidad (ajuste, residuales, convergencia),
        planta georreferenciada (si es 3D o con topografía XY) y tablas
        resumen por iteración y por rango de profundidad.
    """
    ruta_out = Path(ruta_pdf)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)

    meta = resultado.metadatos
    df_b = resultado.df_bloques
    rho = df_b["Resistivity"].to_numpy(dtype=float)
    z_vals = df_b["Z"].to_numpy(dtype=float)
    z_sup = float(resultado.electrodos["z"].max())
    prof_max = max(0.0, z_sup - float(z_vals.min()))

    p5, p50, p95 = np.percentile(rho, [5, 50, 95])
    hist = historial_iteraciones or [resultado]
    reg_txt = params.regularizacion if params is not None else "L2"
    malla_txt = (
        "Cuadrangular (Quad)" if (params is None or params.tipo_malla == "quad") else "Triangular / Tetraédrica"
    )
    recorte_trap = True if params is None else bool(params.recorte_trapezoidal)

    with tempfile.TemporaryDirectory(prefix="rsa_pdf_ert_") as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 1. Renderizar Figura Principal: Sección Triple estilo RES2DINV (240 DPI)
        fig_triple = Figure(figsize=(8.4, 6.2), dpi=240)
        dibujar_triple_res2dinv(
            fig_triple,
            resultado,
            nombre_escala=nombre_escala,
            recorte_trapezoidal=recorte_trap,
        )
        img_triple = tmp_path / "seccion_triple.png"
        fig_triple.savefig(str(img_triple), dpi=240, bbox_inches="tight", facecolor="white")

        # 2. Renderizar Figura de Control de Calidad (Ajuste, Residuales, Convergencia)
        fig_qc = Figure(figsize=(8.4, 2.7), dpi=220)
        dibujar_ajuste_convergencia(fig_qc, resultado, hist)
        img_qc = tmp_path / "control_calidad.png"
        fig_qc.savefig(str(img_qc), dpi=220, bbox_inches="tight", facecolor="white")

        # 3. Renderizar Planta Georreferenciada si es 3D o tiene trazado XY
        img_planta: Optional[Path] = None
        if resultado.dimension == "3D":
            fig_pl = Figure(figsize=(4.4, 3.6), dpi=210)
            ax_pl = fig_pl.add_subplot(111)
            vmin = max(0.5, float(np.percentile(rho, 2)))
            vmax = max(vmin * 2.0, float(np.percentile(rho, 98)))
            cmap, norm, niveles, ticks = obtener_config_escala(nombre_escala, vmin, vmax)
            sc_pl = dibujar_corte_planta_3d(ax_pl, resultado, prof_planta_3d, cmap, norm, niveles)
            agregar_colorbar_ert(fig_pl, sc_pl, ax_pl, ticks, orientacion="vertical", pad=0.03, shrink=0.85)
            fig_pl.tight_layout()
            img_planta = tmp_path / "planta_3d.png"
            fig_pl.savefig(str(img_planta), dpi=210, bbox_inches="tight", facecolor="white")
        elif "X_geo" in df_b.columns and "Y_geo" in df_b.columns:
            fig_pl = Figure(figsize=(4.4, 3.2), dpi=210)
            ax_pl = fig_pl.add_subplot(111)
            ex = df_b["X_geo"].to_numpy(dtype=float)
            ey = df_b["Y_geo"].to_numpy(dtype=float)
            ax_pl.plot(ex, ey, ".", markersize=2, color="#0284c7", alpha=0.6)
            ax_pl.set_xlabel("Este / X (m)", fontsize=8)
            ax_pl.set_ylabel("Norte / Y (m)", fontsize=8)
            ax_pl.set_title("Traza Georreferenciada del Perfil (Planta)", fontsize=9, fontweight="bold")
            ax_pl.set_aspect("equal", adjustable="box")
            ax_pl.grid(True, linestyle=":", alpha=0.45)
            ax_pl.tick_params(labelsize=7.5)
            fig_pl.tight_layout()
            img_planta = tmp_path / "planta_2d.png"
            fig_pl.savefig(str(img_planta), dpi=210, bbox_inches="tight", facecolor="white")

        # =====================================================================
        # CONSTRUCCIÓN DEL DOCUMENTO PDF (2 PÁGINAS A4)
        # =====================================================================
        lienzo = canvas.Canvas(str(ruta_out), pagesize=A4)
        lienzo.setTitle(f"Reporte ERT — {meta.nombre_linea}")
        lienzo.setAuthor("Red Sísmica del Austro (RSA) - Geotecnia")

        titulo_doc = "REPORTE TÉCNICO DE TOMOGRAFÍA DE RESISTIVIDAD ELÉCTRICA (ERT)"
        subtitulo_doc = (
            f"Perfil: {meta.nombre_linea}   |   Modalidad: {resultado.dimension}   |   "
            f"Iteración {resultado.n_iteraciones} (RMS: {resultado.rms_pct:.2f}%)"
        )

        # --- PÁGINA 1 ---
        _dibujar_membrete_rsa(lienzo, titulo_doc, subtitulo_doc, num_pagina=1, total_paginas=2)

        # Sección 1: Ficha técnica y parámetros
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.setFillColor(colors.HexColor("#1e3a8a"))
        lienzo.drawString(48, 718, "1. DATOS DEL LEVANTAMIENTO Y PARÁMETROS DE INVERSIÓN")

        topo_txt = "Con topografía" if meta.tiene_topografia else "Coplanar (sin topografía)"
        if params is not None and params.ruta_topografia:
            topo_txt = f"Externa ({Path(params.ruta_topografia).name})"

        datos_ficha = [
            ["Parámetro de Adquisición", "Valor", "Parámetro de Inversión", "Valor"],
            ["Archivo fuente (.dat)", meta.ruta.name[:34], "Motor / Regularización", f"ResIPy ({resultado.dimension}) / {reg_txt}"],
            ["Arreglo electródico", meta.nombre_arreglo[:32], "Tipo de malla", malla_txt],
            ["Electrodos / Espaciamiento", f"{len(resultado.electrodos)} elec. / {(meta.espaciamiento_x or 0.0):.2f} m", "Iteración / Error RMS", f"Iter {resultado.n_iteraciones} / {resultado.rms_pct:.2f} %"],
            ["Cuadripolos medidos", f"{meta.n_datos} datos", "Bloques activos", f"{len(df_b)} bloques"],
            ["Topografía", topo_txt[:32], "Profundidad máx. aprox.", f"{prof_max:.1f} m"],
            ["Resistividad [P5 / Med / P95]", f"{p5:.0f} / {p50:.0f} / {p95:.0f} Ω·m", "Escala de colores", nombre_escala[:32]],
        ]
        y_despues_ficha = _dibujar_tabla_reportlab(
            lienzo,
            datos_ficha,
            anchos_col=[125, 132, 122, 122],
            x=48,
            y_superior=710,
            tam_fuente=7.6,
        )

        # Sección 2: Figura Triple estilo RES2DINV
        y_tit_fig = y_despues_ficha - 18
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.setFillColor(colors.HexColor("#1e3a8a"))
        lienzo.drawString(
            48,
            y_tit_fig,
            "2. PSEUDOSECCIONES (MEDIDA Y CALCULADA) Y MODELO INVERTIDO DE RESISTIVIDAD",
        )

        alto_disp = max(260.0, y_tit_fig - 78.0)
        ancho_fig = 504.0
        alto_fig = min(alto_disp, ancho_fig * (6.2 / 8.4))
        y_img = y_tit_fig - 8.0 - alto_fig
        lienzo.drawImage(
            str(img_triple),
            46,
            y_img,
            width=ancho_fig,
            height=alto_fig,
            preserveAspectRatio=True,
            anchor="c",
        )

        lienzo.showPage()

        # --- PÁGINA 2 ---
        _dibujar_membrete_rsa(lienzo, titulo_doc, subtitulo_doc, num_pagina=2, total_paginas=2)

        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.setFillColor(colors.HexColor("#1e3a8a"))
        lienzo.drawString(48, 718, "3. CONTROL DE CALIDAD DEL AJUSTE Y CONVERGENCIA")

        lienzo.drawImage(
            str(img_qc),
            46,
            532,
            width=504,
            height=176,
            preserveAspectRatio=True,
            anchor="c",
        )

        # Sección 4: Tabla de convergencia + Estadísticas por profundidad (y planta si existe)
        lienzo.setFont("Helvetica-Bold", 10)
        lienzo.setFillColor(colors.HexColor("#1e3a8a"))
        lienzo.drawString(48, 514, "4. RESUMEN DE CONVERGENCIA Y DISTRIBUCIÓN POR PROFUNDIDAD")

        filas_conv = [["Iteración", "Error RMS (%)", "ρ Mín (Ω·m)", "ρ Mediana (Ω·m)", "ρ Máx (Ω·m)"]]
        for r_it in hist[:10]:
            ri = r_it.df_bloques["Resistivity"].to_numpy(dtype=float)
            filas_conv.append(
                [
                    f"Iter {r_it.n_iteraciones}",
                    f"{r_it.rms_pct:.2f} %",
                    f"{float(ri.min()):.1f}",
                    f"{float(np.median(ri)):.1f}",
                    f"{float(ri.max()):.1f}",
                ]
            )

        y_despues_conv = _dibujar_tabla_reportlab(
            lienzo,
            filas_conv,
            anchos_col=[72, 96, 110, 113, 110],
            x=48,
            y_superior=506,
            tam_fuente=7.8,
        )

        # Estadísticas por rango de profundidad (útil para interpretación geotécnica)
        prof_b = np.maximum(0.0, z_sup - z_vals)
        cortes = [0.0, 5.0, 15.0, 30.0, max(35.0, prof_max + 0.5)]
        filas_prof = [["Rango Profundidad", "Bloques", "P10 (Ω·m)", "Mediana (Ω·m)", "P90 (Ω·m)"]]
        for i_c in range(len(cortes) - 1):
            lo_p, hi_p = cortes[i_c], cortes[i_c + 1]
            m_p = (prof_b >= lo_p) & (prof_b < hi_p)
            if np.any(m_p):
                rp = rho[m_p]
                q10, q50, q90 = np.percentile(rp, [10, 50, 90])
                filas_prof.append(
                    [
                        f"{lo_p:.0f} – {hi_p:.0f} m",
                        str(int(m_p.sum())),
                        f"{q10:.1f}",
                        f"{q50:.1f}",
                        f"{q90:.1f}",
                    ]
                )

        if img_planta is not None and img_planta.is_file():
            # Tabla de profundidad a la izquierda y mapa en planta a la derecha
            y_inf_prof = _dibujar_tabla_reportlab(
                lienzo,
                filas_prof,
                anchos_col=[82, 42, 54, 62, 54],
                x=48,
                y_superior=y_despues_conv - 14,
                color_cabecera="#0f766e",
                tam_fuente=7.4,
            )
            lienzo.drawImage(
                str(img_planta),
                352,
                max(88, y_despues_conv - 204),
                width=198,
                height=190,
                preserveAspectRatio=True,
                anchor="c",
            )
            y_nota = min(y_inf_prof, max(88, y_despues_conv - 204)) - 18
        else:
            y_inf_prof = _dibujar_tabla_reportlab(
                lienzo,
                filas_prof,
                anchos_col=[115, 76, 100, 110, 100],
                x=48,
                y_superior=y_despues_conv - 14,
                color_cabecera="#0f766e",
                tam_fuente=7.8,
            )
            y_nota = y_inf_prof - 22

        # Nota técnica al pie de la página 2
        if y_nota > 82:
            lienzo.setFont("Helvetica-Bold", 8.5)
            lienzo.setFillColor(colors.HexColor("#1e3a8a"))
            lienzo.drawString(48, y_nota, "Notas Metodológicas:")
            lienzo.setFont("Helvetica", 7.8)
            lienzo.setFillColor(colors.HexColor("#334155"))
            notas = [
                "• Inversión geofísica ejecutada mediante método de elementos finitos (ResIPy R2/R3t) sobre datos de resistividad aparente.",
                "• Las zonas de baja resistividad (tonos azules) suelen asociarse a mayor contenido de humedad, arcillas o zonas de filtración;",
                "  las zonas de alta resistividad (tonos cálidos/rojos) corresponden a roca sana, gravas secas o material compacto.",
                "• La profundidad efectiva de investigación disminuye hacia los extremos del perfil (envolvente trapezoidal de sensibilidad).",
            ]
            y_ln = y_nota - 12
            for ln in notas:
                if y_ln < 72:
                    break
                lienzo.drawString(48, y_ln, ln)
                y_ln -= 10.5

        lienzo.showPage()
        lienzo.save()

    return str(ruta_out)
