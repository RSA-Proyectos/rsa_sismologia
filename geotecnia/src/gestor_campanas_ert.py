"""
================================================================================
Módulo:    gestor_campanas_ert.py
Propósito: Gestiona el almacenamiento estructurado de campañas ERT individuales
           (paquete campana.json + gráficos + .xyz + estadísticas por capas)
           y el puente de intercambio (etapa intermedia) con el agente
           calibrado de interpretación geotécnica.
================================================================================
"""

from datetime import datetime
import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import numpy as np
from matplotlib.figure import Figure

from exportador_xyz_res import exportar_xyz
from graficos_ert import (
    agregar_colorbar_ert,
    dibujar_triple_res2dinv,
    obtener_config_escala,
)
from inversor_ert import ParametrosInversionERT, ResultadoInversionERT

RUTA_SRC = Path(__file__).resolve().parent
RUTA_GEOTECNIA = RUTA_SRC.parent
RUTA_CONFIG_RUTAS_ERT = RUTA_GEOTECNIA / "config_rutas_ert.json"
RUTA_TRABAJO_GEOELECTRICA = Path(r"E:\Mi unidad\Convenio ELECAUSTRO\geoelectrica\reportes")
if RUTA_TRABAJO_GEOELECTRICA.is_dir():
    RUTA_CAMPANAS_DEFAULT = RUTA_TRABAJO_GEOELECTRICA / "campanas"
    RUTA_MEDICIONES_DEFAULT = RUTA_TRABAJO_GEOELECTRICA / "mediciones"
    RUTA_INFORMES_DEFAULT = RUTA_TRABAJO_GEOELECTRICA
else:
    RUTA_CAMPANAS_DEFAULT = RUTA_GEOTECNIA / "datos" / "resistividad" / "campanas"
    RUTA_MEDICIONES_DEFAULT = RUTA_GEOTECNIA / "datos" / "resistividad" / "2d" / "entradas"
    RUTA_INFORMES_DEFAULT = RUTA_GEOTECNIA / "datos" / "resistividad" / "informes_trimestrales"


def cargar_rutas_trabajo_ert() -> Dict[str, Path]:
    """
    Lee `config_rutas_ert.json` (local a cada computadora, ignorado por Git) y retorna
    las carpetas activas para `mediciones`, `campanas` e `informes`.
    """
    rutas = {
        "mediciones": RUTA_MEDICIONES_DEFAULT,
        "campanas": RUTA_CAMPANAS_DEFAULT,
        "informes": RUTA_INFORMES_DEFAULT,
    }
    if RUTA_CONFIG_RUTAS_ERT.is_file():
        try:
            datos = json.loads(RUTA_CONFIG_RUTAS_ERT.read_text(encoding="utf-8"))
            if isinstance(datos, dict):
                for clave in ("mediciones", "campanas", "informes"):
                    val = str(datos.get(clave, "")).strip()
                    if val:
                        rutas[clave] = Path(val)
        except Exception:
            pass
    return rutas


def guardar_rutas_trabajo_ert(
    dir_mediciones: str | Path,
    dir_campanas: str | Path,
    dir_informes: str | Path,
) -> Path:
    """Guarda en `config_rutas_ert.json` las carpetas de trabajo elegidas por el usuario."""
    datos = {
        "mediciones": str(Path(dir_mediciones)) if str(dir_mediciones).strip() else str(RUTA_MEDICIONES_DEFAULT),
        "campanas": str(Path(dir_campanas)) if str(dir_campanas).strip() else str(RUTA_CAMPANAS_DEFAULT),
        "informes": str(Path(dir_informes)) if str(dir_informes).strip() else str(RUTA_INFORMES_DEFAULT),
    }
    RUTA_CONFIG_RUTAS_ERT.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    return RUTA_CONFIG_RUTAS_ERT


def obtener_ruta_mediciones() -> Path:
    return cargar_rutas_trabajo_ert()["mediciones"]


def obtener_ruta_campanas() -> Path:
    return cargar_rutas_trabajo_ert()["campanas"]


def obtener_ruta_informes() -> Path:
    return cargar_rutas_trabajo_ert()["informes"]

# Capas geotécnicas estándar (alineadas con el informe de la presa de Labrado)
CAPAS_GEOTECNICAS_DEFAULT = [
    ("Capas Superficiales y Coronación", 0.0, 9.2),
    ("Cuerpo de la Presa", 9.2, 25.2),
    ("Zona de Transición", 25.2, 34.1),
    ("Núcleo Profundo y Base de Contacto", 34.1, 120.0),
]


def _extraer_fecha_sugerida(nombre_archivo: str) -> str:
    """Extrae YYYY-MM-DD del nombre de archivo si existe; si no, fecha actual."""
    m = re.search(r"(20\d{2})[_-](\d{2})[_-](\d{2})", nombre_archivo)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return datetime.now().strftime("%Y-%m-%d")


def formatear_fecha_es(fecha_iso: str) -> str:
    """Convierte '2026-03-06' en '6 de marzo de 2026'."""
    meses = [
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    ]
    m = re.match(r"^\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*$", str(fecha_iso))
    if not m:
        return str(fecha_iso)
    anio, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if 1 <= mes <= 12:
        return f"{dia} de {meses[mes - 1]} de {anio}"
    return str(fecha_iso)


def _dibujar_pseudoseccion_medida(
    fig: Figure,
    res: ResultadoInversionERT,
    nombre_escala: str = "Arcoíris Continuo (Jet)",
) -> None:
    """Renderiza únicamente la pseudosección de resistividad aparente medida (para Figura 3)."""
    fig.clear()
    ax = fig.add_subplot(111)
    df_a = res.df_ajuste
    if df_a.empty or len(df_a) < 4:
        ax.text(0.5, 0.5, "Sin datos de resistividad aparente medida", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return

    mx = df_a["mid_x"].to_numpy(dtype=float)
    pz = -np.abs(df_a["pseudo_z"].to_numpy(dtype=float))
    obs = df_a["obs_rhoa"].to_numpy(dtype=float)

    vmin = max(1.0, float(np.percentile(obs, 2)))
    vmax = max(vmin * 2.0, float(np.percentile(obs, 98)))
    cmap, norm, niveles, ticks = obtener_config_escala(nombre_escala, vmin, vmax)

    try:
        sc = ax.tricontourf(mx, pz, obs, levels=niveles, norm=norm, cmap=cmap, extend="both")
    except Exception:
        sc = ax.scatter(mx, pz, c=obs, norm=norm, cmap=cmap, s=18)

    ax.scatter(mx, pz, s=4, color="black", alpha=0.35, zorder=4)
    ax.set_xlabel("Distancia media / Mid point (m)", fontsize=8.5)
    ax.set_ylabel("Pseudoprofundidad (m)", fontsize=8.5)
    ax.set_title(
        f"Resistividad Aparente Medida — {res.metadatos.nombre_linea}",
        fontsize=9.5,
        fontweight="bold",
    )
    ax.grid(True, linestyle=":", alpha=0.4)
    ax.tick_params(labelsize=8)
    agregar_colorbar_ert(fig, sc, ax, ticks, orientacion="vertical", etiqueta="ρa medida (Ω·m)", pad=0.02, shrink=0.9)
    fig.tight_layout()


def calcular_estadisticas_capas(res: ResultadoInversionERT) -> List[Dict[str, object]]:
    """Calcula estadísticas (P10, Mediana, P90, Mín, Máx) por capa geotécnica de profundidad."""
    df_b = res.df_bloques
    rho = df_b["Resistivity"].to_numpy(dtype=float)
    z_sup = float(res.electrodos["z"].max())
    prof = np.maximum(0.0, z_sup - df_b["Z"].to_numpy(dtype=float))
    prof_max_real = float(prof.max()) if len(prof) else 0.0

    capas = []
    for nombre, p_ini, p_fin in CAPAS_GEOTECNICAS_DEFAULT:
        p_fin_real = min(p_fin, prof_max_real + 0.1)
        m = (prof >= p_ini) & (prof < p_fin_real)
        if np.any(m):
            rp = rho[m]
            q10, q50, q90 = np.percentile(rp, [10, 50, 90])
            capas.append(
                {
                    "capa": nombre,
                    "prof_min_m": round(p_ini, 2),
                    "prof_max_m": round(min(p_fin, prof_max_real), 2),
                    "n_bloques": int(m.sum()),
                    "rho_min": round(float(rp.min()), 1),
                    "rho_p10": round(float(q10), 1),
                    "rho_mediana": round(float(q50), 1),
                    "rho_p90": round(float(q90), 1),
                    "rho_max": round(float(rp.max()), 1),
                }
            )
    return capas


def guardar_campana_para_reporte(
    resultado: ResultadoInversionERT,
    dir_base: Optional[str] = None,
    params: Optional[ParametrosInversionERT] = None,
    nombre_escala: str = "RES2DINV Clásica (discreta)",
    fecha_iso: Optional[str] = None,
    equipo: str = "Syscal Pro",
    proyecto_nombre: str = "Presa de Tierra de Labrado",
    usar_dir_exacto: bool = False,
    historial_iteraciones: Optional[List[ResultadoInversionERT]] = None,
    prof_planta_3d: float = 15.0,
) -> Path:
    """
    Guarda un paquete completo y autocontenido de campaña individual para ser
    consumido por el Módulo de Reportes Trimestrales / Acumulados y por el
    agente de interpretación.
    """
    meta = resultado.metadatos
    fecha = fecha_iso or _extraer_fecha_sugerida(meta.ruta.name)
    anio = fecha[:4] if len(fecha) >= 4 else "sin_fecha"
    sub_dim = "3d" if resultado.dimension == "3D" else "2d"

    raiz = Path(dir_base) if dir_base else obtener_ruta_campanas()
    dir_camp = raiz if (usar_dir_exacto and dir_base) else (raiz / anio / fecha / sub_dim)
    dir_camp.mkdir(parents=True, exist_ok=True)

    # 1. Exportar .xyz del modelo
    ruta_xyz = dir_camp / "modelo.xyz"
    exportar_xyz(resultado, str(ruta_xyz), profundidad_negativa=True)

    # 2. Renderizar Pseudosección Medida (Figura 3)
    ruta_pseudo = dir_camp / "pseudoseccion_medida.png"
    fig_p = Figure(figsize=(8.0, 4.0), dpi=220)
    _dibujar_pseudoseccion_medida(fig_p, resultado, nombre_escala="Arcoíris Continuo (Jet)")
    fig_p.savefig(str(ruta_pseudo), dpi=220, bbox_inches="tight", facecolor="white")

    # 3. Renderizar Sección Triple estilo RES2DINV (Figura 4)
    ruta_triple = dir_camp / "seccion_triple.png"
    recorte = True if params is None else bool(params.recorte_trapezoidal)
    fig_t = Figure(figsize=(8.4, 5.4), dpi=230)
    dibujar_triple_res2dinv(fig_t, resultado, nombre_escala=nombre_escala, recorte_trapezoidal=recorte)
    fig_t.savefig(str(ruta_triple), dpi=230, bbox_inches="tight", facecolor="white")

    # 3b. Generar también el Reporte Técnico PDF individual dentro de la carpeta de la campaña
    nombre_pdf_camp = f"Reporte_ERT_{meta.ruta.stem}_iter{int(resultado.n_iteraciones)}.pdf"
    ruta_pdf_camp = dir_camp / nombre_pdf_camp
    pdf_guardado_nombre = ""
    try:
        from reporte_pdf_ert import generar_reporte_pdf_ert

        generar_reporte_pdf_ert(
            resultado=resultado,
            ruta_pdf=str(ruta_pdf_camp),
            historial_iteraciones=historial_iteraciones or [resultado],
            params=params,
            nombre_escala=nombre_escala,
            prof_planta_3d=prof_planta_3d,
        )
        if ruta_pdf_camp.is_file():
            pdf_guardado_nombre = ruta_pdf_camp.name
    except Exception:
        pdf_guardado_nombre = ""

    # 4. Métricas globales y por capas
    rho = resultado.df_bloques["Resistivity"].to_numpy(dtype=float)
    z_sup = float(resultado.electrodos["z"].max())
    prof_max = max(0.0, z_sup - float(resultado.df_bloques["Z"].min()))
    p5, p50, p95 = np.percentile(rho, [5, 50, 95])

    rhoa_obs = (
        resultado.df_ajuste["obs_rhoa"].to_numpy(dtype=float)
        if not resultado.df_ajuste.empty
        else np.array([], dtype=float)
    )

    ficha = {
        "version_esquema": 1,
        "fecha": fecha,
        "fecha_texto": formatear_fecha_es(fecha),
        "proyecto": proyecto_nombre,
        "equipo": equipo,
        "archivo_dat": meta.ruta.name,
        "nombre_linea": meta.nombre_linea,
        "dimension": resultado.dimension,
        "arreglo": meta.nombre_arreglo,
        "n_electrodos": int(len(resultado.electrodos)),
        "espaciamiento_m": round(float(meta.espaciamiento_x or 0.0), 3),
        "n_cuadripolos": int(meta.n_datos),
        "regularizacion": params.regularizacion if params is not None else "L2",
        "tipo_malla": params.tipo_malla if params is not None else "quad",
        "iteracion": int(resultado.n_iteraciones),
        "error_rms_pct": round(float(resultado.rms_pct), 2),
        "profundidad_max_m": round(float(prof_max), 2),
        "escala_color": nombre_escala,
        "estadisticas_modelo": {
            "rho_min": round(float(rho.min()), 1),
            "rho_p5": round(float(p5), 1),
            "rho_mediana": round(float(p50), 1),
            "rho_p95": round(float(p95), 1),
            "rho_max": round(float(rho.max()), 1),
        },
        "estadisticas_aparente": {
            "rhoa_min": round(float(rhoa_obs.min()), 1) if len(rhoa_obs) else 0.0,
            "rhoa_mediana": round(float(np.median(rhoa_obs)), 1) if len(rhoa_obs) else 0.0,
            "rhoa_max": round(float(rhoa_obs.max()), 1) if len(rhoa_obs) else 0.0,
        },
        "capas_profundidad": calcular_estadisticas_capas(resultado),
        "archivos": {
            "modelo_xyz": ruta_xyz.name,
            "pseudoseccion_medida": ruta_pseudo.name,
            "seccion_triple": ruta_triple.name,
            "reporte_pdf": pdf_guardado_nombre,
        },
        "creado_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    ruta_json = dir_camp / "campana.json"
    ruta_json.write_text(json.dumps(ficha, indent=2, ensure_ascii=False), encoding="utf-8")
    return ruta_json


def cargar_campana_reporte(ruta_json: str) -> Dict[str, object]:
    """Carga una ficha campana.json resolviendo las rutas absolutas de sus archivos adjuntos."""
    p = Path(ruta_json)
    datos = json.loads(p.read_text(encoding="utf-8"))
    datos["_ruta_json"] = str(p)
    datos["_dir_campana"] = str(p.parent)
    arch = datos.get("archivos", {})
    datos["_rutas_abs"] = {
        k: str(p.parent / v) for k, v in arch.items() if v
    }
    return datos


def generar_paquete_para_agente(
    campanas: List[Dict[str, object]],
    metadatos_informe: Dict[str, str],
    resumen_embalse: Dict[str, object],
    dir_salida: Optional[str] = None,
) -> Tuple[str, Path, Path]:
    """
    Construye el paquete estructurado (prompt Markdown + JSON de datos) para
    entregar al agente calibrado de interpretación en la etapa intermedia.
    Retorna: (texto_prompt_markdown, ruta_md, ruta_json).
    """
    payload = {
        "informe": metadatos_informe,
        "embalse": resumen_embalse,
        "campanas": [
            {
                "literal": chr(ord("a") + i),
                "fecha": c.get("fecha"),
                "fecha_texto": c.get("fecha_texto"),
                "archivo_dat": c.get("archivo_dat"),
                "dimension": c.get("dimension"),
                "equipo": c.get("equipo"),
                "n_electrodos": c.get("n_electrodos"),
                "espaciamiento_m": c.get("espaciamiento_m"),
                "iteracion": c.get("iteracion"),
                "error_rms_pct": c.get("error_rms_pct"),
                "profundidad_max_m": c.get("profundidad_max_m"),
                "estadisticas_modelo": c.get("estadisticas_modelo"),
                "estadisticas_aparente": c.get("estadisticas_aparente"),
                "capas_profundidad": c.get("capas_profundidad"),
                "imagenes": c.get("_rutas_abs", {}),
            }
            for i, c in enumerate(campanas)
        ],
    }

    lineas = [
        "# PAQUETE DE DATOS PARA INTERPRETACIÓN GEOELÉCTRICA (ERT)",
        "",
        f"**Proyecto:** {metadatos_informe.get('proyecto', '')}",
        f"**Periodo / Trimestre:** {metadatos_informe.get('periodo', '')}",
        f"**Título del Informe:** {metadatos_informe.get('titulo', '')}",
        f"**Equipo y Arreglo:** {metadatos_informe.get('equipo', 'Syscal Pro')} — {metadatos_informe.get('arreglo_resumen', '48 electrodos a 5 m')}",
        "",
        "## 1. Situación de Niveles del Embalse",
        f"- **Registros instrumentales disponibles:** {'Sí' if resumen_embalse.get('tiene_datos') else 'No (inferencia estacional)'}",
    ]
    if resumen_embalse.get("resumen_texto"):
        lineas.append(f"- **Detalle:** {resumen_embalse['resumen_texto']}")

    lineas.append("")
    lineas.append("## 2. Campañas Geoeléctricas Seleccionadas")
    for item in payload["campanas"]:
        em = item.get("estadisticas_modelo") or {}
        lineas.append(
            f"### {item['literal']}) {item['fecha_texto']} (`{item['archivo_dat']}`)"
        )
        lineas.append(
            f"- Error de inversión: **{item['error_rms_pct']}%** (Iter {item['iteracion']}, {item['dimension']}, prof. máx. {item['profundidad_max_m']} m)"
        )
        lineas.append(
            f"- Resistividad global [P5 / Mediana / P95]: **{em.get('rho_p5')} / {em.get('rho_mediana')} / {em.get('rho_p95')} Ω·m**"
        )
        for cap in item.get("capas_profundidad") or []:
            lineas.append(
                f"  - {cap['capa']} ({cap['prof_min_m']}–{cap['prof_max_m']} m): "
                f"P10={cap['rho_p10']} Ω·m, Mediana={cap['rho_mediana']} Ω·m, P90={cap['rho_p90']} Ω·m"
            )

    lineas.extend(
        [
            "",
            "---",
            "## INSTRUCCIONES DE SALIDA PARA EL AGENTE",
            "Con base en los datos cuantitativos anteriores (y las imágenes de las inversiones si se adjuntan), "
            "redacta la interpretación técnica del informe y devuelve **EXACTAMENTE** un bloque JSON con las 5 claves siguientes "
            "(puedes usar viñetas con `- ` o listas numeradas `1. ` dentro de cada texto):",
            "",
            "```json",
            "{",
            '  "nota_alcance": "Texto de la Sección 1 (Nota de Alcance y periodo de monitoreo)...",',
            '  "comportamiento_embalse": "Texto de la Sección 2 (Análisis del comportamiento del nivel del embalse)...",',
            '  "analisis_capas": "Texto de la Sección 4 (Resultados de las inversiones y análisis por capas: superficiales, cuerpo de la presa, núcleo profundo)...",',
            '  "comparacion_historico": "Texto de la Sección 5 (Comparación con el histórico y diagnóstico estructural)...",',
            '  "conclusiones_recomendaciones": "Texto de la Sección 6 (Diagnóstico, vigilancia y gestión)..."',
            "}",
            "```",
        ]
    )

    texto_md = "\n".join(lineas) + "\n"
    destino = Path(dir_salida) if dir_salida else (RUTA_CAMPANAS_DEFAULT / "borradores_agente")
    destino.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta_md = destino / f"paquete_agente_{stamp}.md"
    ruta_json = destino / f"paquete_agente_{stamp}.json"
    ruta_md.write_text(texto_md, encoding="utf-8")
    ruta_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return texto_md, ruta_md, ruta_json


def parsear_respuesta_agente(texto_bruto: str) -> Dict[str, str]:
    """
    Extrae las 5 secciones narrativas desde la respuesta del agente calibrado.
    Soporta:
      1) JSON puro o bloque ```json ... ```
      2) Texto libre con encabezados numerados (1. Nota de Alcance, 2. Comportamiento..., etc.)
    """
    claves = [
        "nota_alcance",
        "comportamiento_embalse",
        "analisis_capas",
        "comparacion_historico",
        "conclusiones_recomendaciones",
    ]
    res = {k: "" for k in claves}
    s = (texto_bruto or "").strip()
    if not s:
        return res

    # Intento 1: Extraer bloque JSON (con o sin fences ```json)
    m_json = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, flags=re.DOTALL | re.IGNORECASE)
    candidato_json = m_json.group(1) if m_json else s
    if "{" in candidato_json and "}" in candidato_json:
        ini = candidato_json.find("{")
        fin = candidato_json.rfind("}") + 1
        try:
            obj = json.loads(candidato_json[ini:fin])
            if isinstance(obj, dict):
                encontrados = 0
                for k in claves:
                    if k in obj and isinstance(obj[k], str):
                        res[k] = obj[k].strip()
                        encontrados += 1
                    elif k in obj and isinstance(obj[k], list):
                        res[k] = "\n".join(f"- {str(it).strip()}" for it in obj[k])
                        encontrados += 1
                if encontrados > 0:
                    return res
        except Exception:
            pass

    # Intento 2: Fallback por encabezados numerados en texto plano / Markdown
    patrones = [
        ("nota_alcance", r"(?im)^(?:#+\s*)?1\.\s*nota de alcance[^\n]*\n"),
        ("comportamiento_embalse", r"(?im)^(?:#+\s*)?2\.\s*comportamiento[^\n]*\n"),
        ("analisis_capas", r"(?im)^(?:#+\s*)?4\.\s*resultados[^\n]*\n"),
        ("comparacion_historico", r"(?im)^(?:#+\s*)?5\.\s*comparaci[oó]n[^\n]*\n"),
        ("conclusiones_recomendaciones", r"(?im)^(?:#+\s*)?6\.\s*conclusiones[^\n]*\n"),
    ]
    hits = []
    for clave, pat in patrones:
        m = re.search(pat, s)
        if m:
            hits.append((m.start(), m.end(), clave))
    hits.sort(key=lambda t: t[0])
    if hits:
        for idx, (_, fin_hdr, clave) in enumerate(hits):
            fin_sec = hits[idx + 1][0] if idx + 1 < len(hits) else len(s)
            res[clave] = s[fin_hdr:fin_sec].strip()
        return res

    # Si no reconoció secciones, depositar todo en analisis_capas para no perder texto
    res["analisis_capas"] = s
    return res
