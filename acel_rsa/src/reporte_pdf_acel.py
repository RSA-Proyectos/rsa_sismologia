# -*- coding: utf-8 -*-
"""
Generador de reportes PDF científicos para Acel-RSA mediante ReportLab.

Replica en formato vectorial de alta calidad:
- ReporteAcel.m  -> generar_pdf_acelerograma
- RepSpecAcel.m  -> generar_pdf_espectro_respuesta
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np

from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from procesamiento_acel import (
    MetricasAcelerograma,
    ResultadoEspectroFourier,
    ResultadoEspectroRespuesta,
)


COLOR_AZUL_RSA = colors.HexColor("#10375C")
COLOR_GRIS_CLARO = colors.HexColor("#F2F5F8")
COLOR_BORDE = colors.HexColor("#C5D0DB")


def _buscar_logos_rsa() -> Tuple[Optional[Path], Optional[Path]]:
    """Localiza los logos oficiales de UdeC y RSA si están disponibles."""
    base_orig = Path(__file__).resolve().parent.parent / "original_matlab"
    logo_udec = next(base_orig.rglob("LogoUdeC-H.jpg"), None) if base_orig.is_dir() else None
    logo_rsa = next(base_orig.rglob("LogoRSA.jpg"), None) if base_orig.is_dir() else None
    return logo_udec, logo_rsa


def _renderizar_figura_png(fig: Figure, dpi: int = 160) -> BytesIO:
    """Renderiza una figura Matplotlib a un buffer PNG en memoria."""
    buf = BytesIO()
    FigureCanvasAgg(fig)
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    buf.seek(0)
    return buf


def _crear_encabezado_pdf(titulo: str, subtitulo: str) -> Table:
    """Construye la tabla de cabecera institucional con logos UdeC y RSA."""
    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "TituloRSA",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        textColor=COLOR_AZUL_RSA,
        alignment=1,
        leading=15,
    )
    st_sub = ParagraphStyle(
        "SubRSA",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=colors.HexColor("#3A4A5A"),
        alignment=1,
    )

    logo_udec, logo_rsa = _buscar_logos_rsa()
    celda_izq = Image(str(logo_udec), width=3.2 * cm, height=1.35 * cm) if logo_udec else Paragraph("<b>U. Cuenca</b>", st_sub)
    celda_der = Image(str(logo_rsa), width=2.2 * cm, height=1.35 * cm) if logo_rsa else Paragraph("<b>RSA</b>", st_sub)
    celda_centro = [
        Paragraph(titulo, st_titulo),
        Paragraph(subtitulo, st_sub),
    ]

    tabla = Table([[celda_izq, celda_centro, celda_der]], colWidths=[3.4 * cm, 11.2 * cm, 2.8 * cm])
    tabla.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (0, 0), "LEFT"),
                ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, COLOR_AZUL_RSA),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tabla


def _tabla_metadatos(pares: Dict[str, str]) -> Table:
    """Genera una tabla compacta de 4 columnas (clave, valor, clave, valor)."""
    items = list(pares.items())
    filas = []
    for i in range(0, len(items), 2):
        k1, v1 = items[i]
        if i + 1 < len(items):
            k2, v2 = items[i + 1]
        else:
            k2, v2 = "", ""
        filas.append([k1, v1, k2, v2])

    tabla = Table(filas, colWidths=[3.5 * cm, 5.2 * cm, 3.5 * cm, 5.2 * cm])
    tabla.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("BACKGROUND", (0, 0), (0, -1), COLOR_GRIS_CLARO),
                ("BACKGROUND", (2, 0), (2, -1), COLOR_GRIS_CLARO),
                ("GRID", (0, 0), (-1, -1), 0.4, COLOR_BORDE),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tabla


def generar_pdf_acelerograma(
    ruta_pdf: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metricas: MetricasAcelerograma,
    fourier: ResultadoEspectroFourier,
    metadatos_estacion: Dict[str, str],
) -> Path:
    """Genera el reporte PDF individual de acelerograma (equivalente a ReporteAcel.m)."""
    destino = Path(ruta_pdf)
    destino.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
    )
    styles = getSampleStyleSheet()
    elementos = [
        _crear_encabezado_pdf(
            "RED SÍSMICA DE ALERTA (RSA) — REPORTE DE ACELEROGRAMA",
            f"Generado el {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Acel-RSA Python",
        ),
        Spacer(1, 0.35 * cm),
    ]

    datos_tabla = dict(metadatos_estacion)
    datos_tabla.update(
        {
            "PGA": f"{metricas.pga:.4f} {metricas.unidad_acel} (t={metricas.tiempo_pga_s:.2f} s)",
            "PGV": f"{metricas.pgv:.4f} {metricas.unidad_vel} (t={metricas.tiempo_pgv_s:.2f} s)",
            "PGD": f"{metricas.pgd:.4f} {metricas.unidad_desp} (t={metricas.tiempo_pgd_s:.2f} s)",
            "Intensidad de Arias": f"{metricas.intensidad_arias_ms:.5f} m/s",
            "Duración D5-95": f"{metricas.duracion_d5_95_s:.2f} s ({metricas.t5_s:.1f}–{metricas.t95_s:.1f} s)",
            "Frec. Predominante": f"{fourier.frecuencia_predominante_hz:.2f} Hz",
        }
    )
    elementos.append(_tabla_metadatos(datos_tabla))
    elementos.append(Spacer(1, 0.35 * cm))

    # Gráfico de series temporales (Acel, Vel, Desp)
    fig1 = Figure(figsize=(7.2, 5.4), dpi=150)
    ax1 = fig1.add_subplot(3, 1, 1)
    ax1.plot(tiempo, acel, color="#0B4F6C", linewidth=0.8)
    ax1.set_ylabel(f"Acel ({metricas.unidad_acel})", fontsize=8)
    ax1.set_title("Historias en el Tiempo: Aceleración, Velocidad y Desplazamiento", fontsize=9.5, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2 = fig1.add_subplot(3, 1, 2, sharex=ax1)
    ax2.plot(tiempo, vel, color="#1B7F5C", linewidth=0.8)
    ax2.set_ylabel(f"Vel ({metricas.unidad_vel})", fontsize=8)
    ax2.grid(True, linestyle="--", alpha=0.4)

    ax3 = fig1.add_subplot(3, 1, 3, sharex=ax1)
    ax3.plot(tiempo, desp, color="#A83232", linewidth=0.8)
    ax3.set_ylabel(f"Desp ({metricas.unidad_desp})", fontsize=8)
    ax3.set_xlabel("Tiempo (s)", fontsize=8.5)
    ax3.grid(True, linestyle="--", alpha=0.4)
    fig1.tight_layout()

    buf1 = _renderizar_figura_png(fig1)
    elementos.append(Image(buf1, width=17.2 * cm, height=11.5 * cm))
    elementos.append(Spacer(1, 0.25 * cm))

    # Gráfico de Espectro de Fourier
    fig2 = Figure(figsize=(7.2, 2.5), dpi=150)
    axf = fig2.add_subplot(1, 1, 1)
    axf.plot(fourier.frecuencias_hz, fourier.amplitud_p1, color="#10375C", linewidth=0.9)
    axf.set_title("Espectro de Amplitud de Fourier (Unilateral)", fontsize=9.5, fontweight="bold")
    axf.set_xlabel("Frecuencia (Hz)", fontsize=8.5)
    axf.set_ylabel("Amplitud |P1(f)|", fontsize=8)
    axf.grid(True, linestyle="--", alpha=0.4)
    fig2.tight_layout()

    buf2 = _renderizar_figura_png(fig2)
    elementos.append(Image(buf2, width=17.2 * cm, height=5.5 * cm))

    elementos.append(Spacer(1, 0.2 * cm))
    elementos.append(
        Paragraph(
            "<font size='7.5' color='#555555'>Procesamiento realizado con Acel-RSA Python "
            "(Universidad de Cuenca — Red Sísmica de Alerta).</font>",
            styles["Normal"],
        )
    )
    doc.build(elementos)
    return destino


def generar_pdf_espectro_respuesta(
    ruta_pdf: str | Path,
    espectro: ResultadoEspectroRespuesta,
    unidad_acel: str,
    metadatos_estacion: Dict[str, str],
) -> Path:
    """Genera el reporte PDF de Espectros de Respuesta Elásticos (equivalente a RepSpecAcel.m)."""
    destino = Path(ruta_pdf)
    destino.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
    )
    elementos = [
        _crear_encabezado_pdf(
            "RED SÍSMICA DE ALERTA (RSA) — ESPECTRO DE RESPUESTA ELÁSTICO",
            f"Integración Newmark-Beta (ζ = {espectro.amortiguamiento * 100:.1f}%) | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ),
        Spacer(1, 0.35 * cm),
    ]

    datos_tabla = dict(metadatos_estacion)
    datos_tabla.update(
        {
            "Amortiguamiento (ζ)": f"{espectro.amortiguamiento * 100:.2f} %",
            "Rango de Períodos": f"{espectro.periodos_s[0]:.2f} – {espectro.periodos_s[-1]:.2f} s",
            "Sa Máxima": f"{espectro.sa_max:.4f} {unidad_acel} (T = {espectro.periodo_sa_max_s:.2f} s)",
            "Spa Máxima": f"{float(np.max(espectro.spa)):.4f} {unidad_acel}",
            "Sv Máxima": f"{float(np.max(espectro.sv)):.4f}",
            "Sd Máximo": f"{float(np.max(espectro.sd)):.4f}",
        }
    )
    elementos.append(_tabla_metadatos(datos_tabla))
    elementos.append(Spacer(1, 0.4 * cm))

    fig = Figure(figsize=(7.2, 6.8), dpi=150)
    ax1 = fig.add_subplot(3, 1, 1)
    ax1.plot(espectro.periodos_s, espectro.sa, color="#0B4F6C", linewidth=1.2, label="Sa (Absoluta)")
    ax1.plot(espectro.periodos_s, espectro.spa, color="#D9534F", linewidth=1.0, linestyle="--", label="Spa (Pseudo)")
    ax1.set_title("Espectros de Aceleración, Velocidad y Desplazamiento", fontsize=9.5, fontweight="bold")
    ax1.set_ylabel(f"Sa / Spa ({unidad_acel})", fontsize=8)
    ax1.legend(fontsize=7.5, loc="upper right")
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2 = fig.add_subplot(3, 1, 2, sharex=ax1)
    ax2.plot(espectro.periodos_s, espectro.sv, color="#1B7F5C", linewidth=1.2, label="Sv")
    ax2.plot(espectro.periodos_s, espectro.spv, color="#E67E22", linewidth=1.0, linestyle="--", label="Spv")
    ax2.set_ylabel("Velocidad Espectral", fontsize=8)
    ax2.legend(fontsize=7.5, loc="upper right")
    ax2.grid(True, linestyle="--", alpha=0.4)

    ax3 = fig.add_subplot(3, 1, 3, sharex=ax1)
    ax3.plot(espectro.periodos_s, espectro.sd, color="#6C3483", linewidth=1.2, label="Sd")
    ax3.set_ylabel("Desplazamiento Sd", fontsize=8)
    ax3.set_xlabel("Período Natural T (s)", fontsize=8.5)
    ax3.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()

    buf = _renderizar_figura_png(fig)
    elementos.append(Image(buf, width=17.2 * cm, height=15.0 * cm))
    doc.build(elementos)
    return destino


def generar_pdf_completo(
    ruta_pdf: str | Path,
    tiempo: np.ndarray,
    acel: np.ndarray,
    vel: np.ndarray,
    desp: np.ndarray,
    metricas: MetricasAcelerograma,
    fourier: ResultadoEspectroFourier,
    espectro: ResultadoEspectroRespuesta,
    metadatos_estacion: Dict[str, str],
) -> Path:
    """
    Genera un único reporte PDF completo de 2 páginas:
    - Página 1: Metadatos, corrección aplicada, métricas, Acel/Vel/Desp y Fourier.
    - Página 2: Espectros de Respuesta Elásticos (Sa/Spa, Sv/Spv, Sd) y máximos.
    """
    destino = Path(ruta_pdf)
    destino.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
    )
    styles = getSampleStyleSheet()
    elementos = [
        _crear_encabezado_pdf(
            "RED SÍSMICA DE ALERTA (RSA) — REPORTE ACELEROGRÁFICO COMPLETO",
            f"Generado el {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Acel-RSA Python",
        ),
        Spacer(1, 0.3 * cm),
    ]

    datos_p1 = dict(metadatos_estacion)
    datos_p1.update(
        {
            "PGA": f"{metricas.pga:.4f} {metricas.unidad_acel} (t={metricas.tiempo_pga_s:.2f} s)",
            "PGV": f"{metricas.pgv:.4f} {metricas.unidad_vel} (t={metricas.tiempo_pgv_s:.2f} s)",
            "PGD": f"{metricas.pgd:.4f} {metricas.unidad_desp} (t={metricas.tiempo_pgd_s:.2f} s)",
            "Intensidad de Arias": f"{metricas.intensidad_arias_ms:.5f} m/s",
            "Duración D5-95": f"{metricas.duracion_d5_95_s:.2f} s ({metricas.t5_s:.1f}–{metricas.t95_s:.1f} s)",
            "Frec. Predominante": f"{fourier.frecuencia_predominante_hz:.2f} Hz",
        }
    )
    elementos.append(_tabla_metadatos(datos_p1))
    elementos.append(Spacer(1, 0.3 * cm))

    fig1 = Figure(figsize=(7.2, 5.2), dpi=150)
    ax1 = fig1.add_subplot(3, 1, 1)
    ax1.plot(tiempo, acel, color="#0B4F6C", linewidth=0.8)
    ax1.set_ylabel(f"Acel ({metricas.unidad_acel})", fontsize=8)
    ax1.set_title("Historias en el Tiempo: Aceleración, Velocidad y Desplazamiento", fontsize=9.5, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.4)

    ax2 = fig1.add_subplot(3, 1, 2, sharex=ax1)
    ax2.plot(tiempo, vel, color="#1B7F5C", linewidth=0.8)
    ax2.set_ylabel(f"Vel ({metricas.unidad_vel})", fontsize=8)
    ax2.grid(True, linestyle="--", alpha=0.4)

    ax3 = fig1.add_subplot(3, 1, 3, sharex=ax1)
    ax3.plot(tiempo, desp, color="#A83232", linewidth=0.8)
    ax3.set_ylabel(f"Desp ({metricas.unidad_desp})", fontsize=8)
    ax3.set_xlabel("Tiempo (s)", fontsize=8.5)
    ax3.grid(True, linestyle="--", alpha=0.4)
    fig1.tight_layout()
    elementos.append(Image(_renderizar_figura_png(fig1), width=17.2 * cm, height=11.0 * cm))
    elementos.append(Spacer(1, 0.25 * cm))

    fig2 = Figure(figsize=(7.2, 2.4), dpi=150)
    axf = fig2.add_subplot(1, 1, 1)
    axf.plot(fourier.frecuencias_hz, fourier.amplitud_p1, color="#10375C", linewidth=0.9)
    axf.set_title("Espectro de Amplitud de Fourier (Unilateral)", fontsize=9.5, fontweight="bold")
    axf.set_xlabel("Frecuencia (Hz)", fontsize=8.5)
    axf.set_ylabel("Amplitud |P1(f)|", fontsize=8)
    axf.grid(True, linestyle="--", alpha=0.4)
    fig2.tight_layout()
    elementos.append(Image(_renderizar_figura_png(fig2), width=17.2 * cm, height=5.3 * cm))

    # Página 2: Espectros de Respuesta
    elementos.append(PageBreak())
    elementos.append(
        _crear_encabezado_pdf(
            "RED SÍSMICA DE ALERTA (RSA) — ESPECTRO DE RESPUESTA ELÁSTICO",
            f"Integración Newmark-Beta (ζ = {espectro.amortiguamiento * 100:.1f}%) | Archivo: {metadatos_estacion.get('Archivo', '-')}",
        )
    )
    elementos.append(Spacer(1, 0.35 * cm))

    frec_sa_max = 1.0 / espectro.periodo_sa_max_s if espectro.periodo_sa_max_s > 0 else 0.0
    datos_p2 = {
        "Estación / Canal": f"{metadatos_estacion.get('Estación', '-')} | {metadatos_estacion.get('Canal', '-')}",
        "Corrección Aplicada": metadatos_estacion.get("Corrección Línea Base", "-"),
        "Amortiguamiento (ζ)": f"{espectro.amortiguamiento * 100:.2f} %",
        "Rango de Períodos": f"{espectro.periodos_s[0]:.2f} – {espectro.periodos_s[-1]:.2f} s",
        "Sa Máxima": f"{espectro.sa_max:.4f} {metricas.unidad_acel} (T = {espectro.periodo_sa_max_s:.2f} s | f = {frec_sa_max:.2f} Hz)",
        "Spa Máxima": f"{float(np.max(espectro.spa)):.4f} {metricas.unidad_acel}",
    }
    elementos.append(_tabla_metadatos(datos_p2))
    elementos.append(Spacer(1, 0.35 * cm))

    frec_resp = 1.0 / np.maximum(espectro.periodos_s, 1e-6)
    orden_f = np.argsort(frec_resp)

    fig3 = Figure(figsize=(7.2, 6.4), dpi=150)
    a1 = fig3.add_subplot(2, 1, 1)
    a1.plot(espectro.periodos_s, espectro.sa, color="#0B4F6C", linewidth=1.3, label="Sa (Absoluta)")
    a1.plot(espectro.periodos_s, espectro.spa, color="#D9534F", linewidth=1.0, linestyle="--", label="Spa (Pseudoaceleración)")
    a1.set_title("Espectro de Respuesta en Período", fontsize=9.5, fontweight="bold")
    a1.set_xlabel("Período Natural T (s)", fontsize=8.5)
    a1.set_ylabel(f"Aceleración ({metricas.unidad_acel})", fontsize=8.5)
    a1.legend(fontsize=8, loc="upper right")
    a1.grid(True, linestyle="--", alpha=0.4)

    a2 = fig3.add_subplot(2, 1, 2)
    a2.plot(frec_resp[orden_f], espectro.sa[orden_f], color="#0B4F6C", linewidth=1.3, label="Sa (Absoluta)")
    a2.plot(frec_resp[orden_f], espectro.spa[orden_f], color="#D9534F", linewidth=1.0, linestyle="--", label="Spa (Pseudoaceleración)")
    a2.set_title("Espectro de Respuesta en Frecuencia", fontsize=9.5, fontweight="bold")
    a2.set_xlabel("Frecuencia Natural f = 1/T (Hz)", fontsize=8.5)
    a2.set_ylabel(f"Aceleración ({metricas.unidad_acel})", fontsize=8.5)
    a2.legend(fontsize=8, loc="upper right")
    a2.grid(True, linestyle="--", alpha=0.4)
    fig3.tight_layout()
    elementos.append(Image(_renderizar_figura_png(fig3), width=17.2 * cm, height=14.8 * cm))

    elementos.append(Spacer(1, 0.2 * cm))
    elementos.append(
        Paragraph(
            "<font size='7.5' color='#555555'>Procesamiento realizado con Acel-RSA Python "
            "(Universidad de Cuenca — Red Sísmica de Alerta).</font>",
            styles["Normal"],
        )
    )
    doc.build(elementos)
    return destino
