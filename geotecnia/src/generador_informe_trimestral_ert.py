"""
================================================================================
Módulo:    generador_informe_trimestral_ert.py
Propósito: Genera el Informe Periódico / Trimestral multipágina de monitoreo
           geoeléctrico (estilo Presa de Tierra de Labrado — Red Sísmica del
           Austro) usando ReportLab Platypus, integrando las campañas
           individuales seleccionadas, niveles del embalse y la interpretación
           generada por el agente calibrado.
================================================================================
"""

from datetime import datetime
from pathlib import Path
import re
import tempfile
from typing import Dict, List, Optional, Tuple

import numpy as np
from matplotlib.figure import Figure
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_REPO = RUTA_GEOTECNIA.parent
RUTA_ASSETS_GEOTECNIA = RUTA_GEOTECNIA / "datos"
RUTA_ASSETS_RSA = RUTA_REPO / "procesamiento" / "datos"


def _resolver_asset_pdf(nombre: str) -> Path:
    """Prioriza cabecera.emf / pie.emf de geotecnia/datos/ y usa procesamiento/datos/ como respaldo."""
    cand_geo = RUTA_ASSETS_GEOTECNIA / nombre
    if cand_geo.is_file():
        return cand_geo
    return RUTA_ASSETS_RSA / nombre


def _dibujar_membrete_geotecnia(lienzo, doc) -> None:
    """
    Dibuja en cada página la cabecera (geotecnia/datos/cabecera.emf),
    el pie (geotecnia/datos/pie.emf) y la marca de agua sutil RSA.
    """
    ancho_pag, alto_pag = A4
    cabecera = _resolver_asset_pdf("cabecera.emf")
    pie = _resolver_asset_pdf("pie.emf")
    logo_rsa = _resolver_asset_pdf("logoRSA.emf")

    lienzo.saveState()

    # Marca de agua sutil detrás del contenido
    if logo_rsa.is_file():
        try:
            lienzo.setFillAlpha(0.08)
        except Exception:
            pass
        lienzo.drawImage(str(logo_rsa), 100, 310, 400, 200, mask="auto")
        try:
            lienzo.setFillAlpha(1.0)
        except Exception:
            pass

    # Cabecera oficial Geotecnia
    if cabecera.is_file():
        lienzo.drawImage(str(cabecera), 48, 782, 500, 50, preserveAspectRatio=True, anchor="c")

    # Pie oficial Geotecnia (esquina inferior derecha)
    if pie.is_file():
        lienzo.drawImage(str(pie), 452, 12, 130, 44, preserveAspectRatio=True, anchor="se")

    # Número de página discreto a la izquierda
    lienzo.setFillColor(colors.HexColor("#64748b"))
    lienzo.setFont("Helvetica", 8)
    lienzo.drawString(52, 24, f"Página {doc.page}")

    lienzo.restoreState()


def _cargar_niveles_embalse_serie(ruta_csv: str) -> List[Tuple[datetime, float]]:
    """Lee un CSV/TXT de niveles del embalse (fecha;nivel_m) en orden cronológico."""
    datos = []
    if not ruta_csv or not Path(ruta_csv).is_file():
        return datos
    for ln in Path(ruta_csv).read_bytes().decode("latin-1", errors="replace").splitlines():
        s = ln.strip()
        if not s or s.startswith(("#", "/")):
            continue
        partes = [t.strip() for t in re.split(r"[;,\t]+", s) if t.strip()]
        if len(partes) < 2:
            continue
        fecha_dt = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                fecha_dt = datetime.strptime(partes[0], fmt)
                break
            except ValueError:
                continue
        if fecha_dt is None:
            continue
        try:
            nivel = float(partes[1].replace(",", "."))
            datos.append((fecha_dt, nivel))
        except ValueError:
            continue
    datos.sort(key=lambda t: t[0])
    return datos


def _generar_figura_niveles_embalse(
    campanas: List[Dict[str, object]],
    ruta_csv_niveles: Optional[str],
    ruta_salida_png: Path,
) -> None:
    """
    Genera la Figura 2 (Comportamiento del Nivel del Embalse) con líneas
    verticales azules marcando las fechas exactas de cada prospección,
    tanto si hay serie instrumental como si está en modo sin registros.
    """
    import matplotlib.dates as mdates

    fechas_camp = []
    for c in campanas:
        f_txt = str(c.get("fecha", "")).strip()
        try:
            fechas_camp.append(datetime.strptime(f_txt, "%Y-%m-%d"))
        except ValueError:
            pass

    serie = _cargar_niveles_embalse_serie(ruta_csv_niveles or "")

    fig = Figure(figsize=(8.2, 2.55), dpi=220)
    ax = fig.add_subplot(111)

    if serie:
        xs = [t[0] for t in serie]
        ys = [t[1] for t in serie]
        ax.plot(xs, ys, "-", color="#0f766e", linewidth=1.8, label="Nivel del embalse")
        ax.fill_between(xs, min(ys) - 0.5, ys, color="#bae6fd", alpha=0.35)
        y_lo = min(ys) - max(0.5, (max(ys) - min(ys)) * 0.15)
        y_hi = max(ys) + max(0.5, (max(ys) - min(ys)) * 0.15)
        ax.set_ylim(y_lo, y_hi)
    else:
        # Grilla limpia estilo Figura 2 del informe cuando no hubo registros instrumentales
        ax.set_ylim(6.0, 14.0)
        if fechas_camp:
            f_min = min(fechas_camp).replace(day=1)
            f_max = max(fechas_camp)
            # Extender hasta fin del mes de la última campaña
            if f_max.month == 12:
                f_fin = f_max.replace(year=f_max.year + 1, month=1, day=1)
            else:
                f_fin = f_max.replace(month=f_max.month + 1, day=1)
            ax.set_xlim(f_min, f_fin)

    # Marcar con líneas verticales azules cada fecha de prospección geoeléctrica
    for idx_f, fc in enumerate(fechas_camp):
        ax.axvline(
            fc,
            color="#2563eb",
            linewidth=2.0,
            zorder=5,
            label="Prospección geoeléctrica" if idx_f == 0 else None,
        )

    ax.set_ylabel("NIVEL DEL EMBALSE (m)", fontsize=8.5, fontweight="bold")
    ax.grid(True, axis="y", linestyle="-", color="#94a3b8", alpha=0.5)
    ax.grid(True, axis="x", linestyle="--", color="#cbd5e1", alpha=0.6)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.tick_params(labelsize=8)
    if serie or fechas_camp:
        ax.legend(loc="upper right", fontsize=7.5, framealpha=0.9)

    fig.tight_layout()
    fig.savefig(str(ruta_salida_png), dpi=220, bbox_inches="tight", facecolor="white")


def _agregar_texto_estructurado(story: list, texto: str, estilo_normal, estilo_bullet) -> None:
    """
    Convierte texto con párrafos, viñetas ('- ' o '• ') y listas numeradas ('1. ')
    en Flowables de ReportLab manteniendo negritas antes de ':'.
    """
    if not texto or not texto.strip():
        return
    for linea in texto.strip().splitlines():
        s = linea.strip()
        if not s:
            story.append(Spacer(1, 4))
            continue
        # Escapar XML básico
        s_esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Convertir **texto** en <b>texto</b>
        s_esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s_esc)

        if s.startswith(("- ", "• ", "* ")):
            cuerpo = s_esc[2:].strip()
            # Poner en negrita el encabezado antes del primer ':' si es corto
            if ":" in cuerpo and "<b>" not in cuerpo.split(":", 1)[0]:
                pref, resto = cuerpo.split(":", 1)
                if len(pref) <= 48:
                    cuerpo = f"<b>{pref}:</b>{resto}"
            story.append(Paragraph(f"• &nbsp;{cuerpo}", estilo_bullet))
        elif re.match(r"^\d+\.\s+", s):
            m_num = re.match(r"^(\d+\.)\s+(.*)$", s_esc)
            num_txt, cuerpo = m_num.group(1), m_num.group(2)
            if ":" in cuerpo and "<b>" not in cuerpo.split(":", 1)[0]:
                pref, resto = cuerpo.split(":", 1)
                if len(pref) <= 48:
                    cuerpo = f"<b>{pref}:</b>{resto}"
            story.append(Paragraph(f"<b>{num_txt}</b> &nbsp;{cuerpo}", estilo_bullet))
        else:
            if ":" in s_esc and "<b>" not in s_esc.split(":", 1)[0]:
                pref, resto = s_esc.split(":", 1)
                if len(pref) <= 32 and len(resto) > 15:
                    s_esc = f"<b>{pref}:</b>{resto}"
            story.append(Paragraph(s_esc, estilo_normal))


def _escalar_imagen_rl(ruta_img: str, ancho_max: float, alto_max: float) -> RLImage:
    """Crea un RLImage escalado proporcionalmente dentro de (ancho_max, alto_max)."""
    from PIL import Image as PILImage

    with PILImage.open(ruta_img) as im:
        w, h = im.size
    ratio = min(ancho_max / max(1, w), alto_max / max(1, h))
    return RLImage(ruta_img, width=w * ratio, height=h * ratio)


def generar_informe_trimestral_pdf(
    ruta_pdf: str,
    metadatos_informe: Dict[str, str],
    campanas: List[Dict[str, object]],
    textos_agente: Dict[str, str],
    ruta_imagen_trayectoria: Optional[str] = None,
    ruta_csv_niveles: Optional[str] = None,
    incluir_fig3_aparentes: bool = True,
    incluir_fig4_inversiones: bool = True,
    incluir_fig5_timelapse: bool = False,
) -> str:
    """
    Genera el Informe Periódico / Trimestral completo en PDF (ReportLab Platypus)
    siguiendo la estructura oficial de los informes geoeléctricos RSA.
    """
    ruta_out = Path(ruta_pdf)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)

    estilos_base = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "TituloRSA",
        parent=estilos_base["Title"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=15.5,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=10,
    )
    st_h1 = ParagraphStyle(
        "SeccionRSA",
        parent=estilos_base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13.5,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=10,
        spaceAfter=5,
    )
    st_normal = ParagraphStyle(
        "NormalRSA",
        parent=estilos_base["Normal"],
        fontName="Helvetica",
        fontSize=9.8,
        leading=13.8,
        alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=5,
    )
    st_bullet = ParagraphStyle(
        "BulletRSA",
        parent=st_normal,
        leftIndent=16,
        firstLineIndent=-8,
        spaceAfter=4,
    )
    st_pie_fig = ParagraphStyle(
        "PieFigRSA",
        parent=estilos_base["Normal"],
        fontName="Helvetica-BoldOblique",
        fontSize=9.2,
        leading=12.0,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=4,
        spaceAfter=10,
    )
    st_literal = ParagraphStyle(
        "LiteralRSA",
        parent=estilos_base["Normal"],
        fontName="Helvetica-BoldOblique",
        fontSize=10.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=2,
        spaceAfter=8,
    )

    ancho_util = A4[0] - 3.6 * cm  # márgenes izq/der de 1.8 cm

    with tempfile.TemporaryDirectory(prefix="rsa_inf_trim_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        story = []

        # --- PÁGINA 1: TÍTULO + FIGURA 1 + SECCIÓN 1 ---
        titulo_txt = metadatos_informe.get(
            "titulo",
            "INFORME DEL LEVANTAMIENTO DE INFORMACIÓN GEOELÉCTRICA",
        ).upper()
        story.append(Paragraph(titulo_txt, st_titulo))

        if ruta_imagen_trayectoria and Path(ruta_imagen_trayectoria).is_file():
            img1 = _escalar_imagen_rl(ruta_imagen_trayectoria, ancho_util, 13.0 * cm)
            img1.hAlign = "CENTER"
            story.append(img1)
            story.append(Paragraph("Figura 1. Trayectoria de la línea de prospección geoeléctrica.", st_pie_fig))

        story.append(Paragraph("Levantamiento de la información.", st_h1))
        story.append(Paragraph("1. Nota de Alcance: Periodo de Monitoreo e Inferencia de Datos", st_h1))
        _agregar_texto_estructurado(story, textos_agente.get("nota_alcance", ""), st_normal, st_bullet)

        story.append(PageBreak())

        # --- PÁGINA 2: SECCIÓN 2 (NIVELES DEL EMBALSE) + SECCIÓN 3 (CONTROL DE CALIDAD) ---
        story.append(Paragraph("2. Comportamiento del Nivel del Embalse.", st_h1))
        img_emb_path = tmp_path / "figura2_embalse.png"
        _generar_figura_niveles_embalse(campanas, ruta_csv_niveles, img_emb_path)
        img2 = _escalar_imagen_rl(str(img_emb_path), ancho_util, 5.8 * cm)
        img2.hAlign = "CENTER"
        story.append(img2)
        proyecto_nom = metadatos_informe.get("proyecto", "la presa")
        story.append(Paragraph(f"Figura 2. Niveles del embalse — {proyecto_nom}.", st_pie_fig))
        _agregar_texto_estructurado(story, textos_agente.get("comportamiento_embalse", ""), st_normal, st_bullet)

        story.append(Spacer(1, 6))
        story.append(Paragraph("3. Levantamiento Geoeléctrico y Control de Calidad", st_h1))
        equipo_txt = metadatos_informe.get("equipo", "Syscal Pro")
        arreglo_txt = metadatos_informe.get("arreglo_resumen", "un arreglo de 48 electrodos fijos espaciados a 5 metros")
        story.append(
            Paragraph(
                f"Se realizaron {len(campanas)} prospecciones con el equipo {equipo_txt} y {arreglo_txt}:",
                st_normal,
            )
        )
        todos_bajo_10 = True
        for c in campanas:
            err = float(c.get("error_rms_pct", 0.0))
            if err >= 10.0:
                todos_bajo_10 = False
            story.append(
                Paragraph(
                    f"• &nbsp;<b>{c.get('fecha_texto', c.get('fecha', ''))}:</b> "
                    f"Presentó un error de inversión del {err:.1f}% (Iteración {c.get('iteracion', '-')}, {c.get('dimension', '2D')}).",
                    st_bullet,
                )
            )
        if todos_bajo_10 and campanas:
            story.append(
                Paragraph(
                    "Todos los valores de error se sitúan por debajo del 10%, validando la fiabilidad "
                    "de los modelos de inversión según los estándares internacionales de geofísica aplicada.",
                    st_normal,
                )
            )

        # Lista de literales para pies de figura: "a) 6 de marzo de 2026 b) 31 de marzo de 2026 ..."
        pie_fechas = " ".join(
            f"{chr(ord('a') + i)}) {c.get('fecha_texto', c.get('fecha', ''))}"
            for i, c in enumerate(campanas)
        )

        # --- FIGURA 3: RESISTIVIDADES APARENTES MEDIDAS (2 por página) ---
        if incluir_fig3_aparentes and campanas:
            story.append(PageBreak())
            for i, c in enumerate(campanas):
                ruta_p = c.get("_rutas_abs", {}).get("pseudoseccion_medida", "")
                if ruta_p and Path(ruta_p).is_file():
                    bloque = [
                        _escalar_imagen_rl(ruta_p, ancho_util, 9.6 * cm),
                        Paragraph(f"{chr(ord('a') + i)})", st_literal),
                    ]
                    bloque[0].hAlign = "CENTER"
                    story.append(KeepTogether(bloque))
                    if (i + 1) % 2 == 0 and (i + 1) < len(campanas):
                        story.append(PageBreak())
            story.append(
                Paragraph(
                    f"Figura 3. Resistividades aparentes medidas en {proyecto_nom}. {pie_fechas}.",
                    st_pie_fig,
                )
            )

        # --- FIGURA 4: INVERSIONES TRIPLES ESTILO RES2DINV (2 por página) ---
        if incluir_fig4_inversiones and campanas:
            story.append(PageBreak())
            for i, c in enumerate(campanas):
                ruta_t = c.get("_rutas_abs", {}).get("seccion_triple", "")
                if ruta_t and Path(ruta_t).is_file():
                    bloque = [
                        _escalar_imagen_rl(ruta_t, ancho_util, 10.2 * cm),
                        Paragraph(f"{chr(ord('a') + i)})", st_literal),
                    ]
                    bloque[0].hAlign = "CENTER"
                    story.append(KeepTogether(bloque))
                    if (i + 1) % 2 == 0 and (i + 1) < len(campanas):
                        story.append(PageBreak())
            story.append(
                Paragraph(
                    f"Figura 4. Inversiones de las prospecciones geoeléctricas. {pie_fechas}.",
                    st_pie_fig,
                )
            )

        # --- FIGURA 5 (OPCIONAL): ANÁLISIS TIME-LAPSE % Δρ ---
        if incluir_fig5_timelapse and len(campanas) >= 2:
            xyzs = [c.get("_rutas_abs", {}).get("modelo_xyz", "") for c in campanas]
            if all(p and Path(p).is_file() for p in xyzs):
                try:
                    from app_timelapse_ert import construir_timelapse_desde_xyz

                    etqs = [str(c.get("fecha", f"T{i}")) for i, c in enumerate(campanas)]
                    res_tl = construir_timelapse_desde_xyz(xyzs, etqs, [None] * len(xyzs))
                    ep_ult = res_tl.epocas[-1]
                    df_tl = ep_ult.resultado.df_bloques
                    fig_tl = Figure(figsize=(8.2, 3.6), dpi=220)
                    ax_tl = fig_tl.add_subplot(111)
                    vals = np.clip(df_tl["Pct_Change"].to_numpy(dtype=float), -50.0, 50.0)
                    sc = ax_tl.tricontourf(
                        df_tl["X"].to_numpy(),
                        df_tl["Z"].to_numpy(),
                        vals,
                        levels=np.linspace(-50.0, 50.0, 21),
                        cmap="RdBu_r",
                        extend="both",
                    )
                    cbar = fig_tl.colorbar(sc, ax=ax_tl, pad=0.02, shrink=0.9)
                    cbar.set_label("% Cambio ρ (azul=conductor, rojo=resistivo)", fontsize=7.8)
                    ax_tl.set_xlabel("Distancia X (m)", fontsize=8.5)
                    ax_tl.set_ylabel("Profundidad Z (m)", fontsize=8.5)
                    ax_tl.set_title(
                        f"Evolución Time-Lapse (% Δρ): {campanas[-1].get('fecha_texto')} vs. {campanas[0].get('fecha_texto')}",
                        fontsize=9.5,
                        fontweight="bold",
                    )
                    ax_tl.set_aspect(1.25, adjustable="box")
                    ax_tl.grid(True, linestyle=":", alpha=0.4)
                    fig_tl.tight_layout()
                    ruta_tl_png = tmp_path / "figura5_timelapse.png"
                    fig_tl.savefig(str(ruta_tl_png), dpi=220, bbox_inches="tight", facecolor="white")

                    img5 = _escalar_imagen_rl(str(ruta_tl_png), ancho_util, 8.0 * cm)
                    img5.hAlign = "CENTER"
                    story.append(Spacer(1, 6))
                    story.append(img5)
                    story.append(
                        Paragraph(
                            f"Figura 5. Variación porcentual de resistividad (Time-Lapse % Δρ) entre "
                            f"{campanas[0].get('fecha_texto')} (línea base) y {campanas[-1].get('fecha_texto')}.",
                            st_pie_fig,
                        )
                    )
                except Exception:
                    pass

        # --- SECCIONES 4, 5 Y 6: INTERPRETACIÓN DEL AGENTE ---
        story.append(Paragraph("4. Resultados de las Inversiones y Análisis por Capas", st_h1))
        _agregar_texto_estructurado(story, textos_agente.get("analisis_capas", ""), st_normal, st_bullet)

        story.append(Paragraph("5. Comparación con el Histórico y Diagnóstico Estructural", st_h1))
        _agregar_texto_estructurado(story, textos_agente.get("comparacion_historico", ""), st_normal, st_bullet)

        story.append(Paragraph("6. Conclusiones y Recomendaciones", st_h1))
        _agregar_texto_estructurado(story, textos_agente.get("conclusiones_recomendaciones", ""), st_normal, st_bullet)

        doc = SimpleDocTemplate(
            str(ruta_out),
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=2.45 * cm,
            bottomMargin=2.15 * cm,
            title=titulo_txt,
            author="Red Sísmica del Austro (RSA) - Geotecnia",
        )
        doc.build(story, onFirstPage=_dibujar_membrete_geotecnia, onLaterPages=_dibujar_membrete_geotecnia)

    return str(ruta_out)
