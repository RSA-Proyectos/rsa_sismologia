# -*- coding: utf-8 -*-
"""
Lector binario puro Python de archivos Kinemetrics SSA-1 / SSA-2 (.SSA)
basado directamente en las fuentes C oficiales SSA2ASC.H y SSA2ASC.C (Doc 302006).

Soporta:
- Lectura completa de cabecera binaria de 256 bytes (`struct hdrs`, little-endian).
- Lectura de bloques de datos (32 B timecode + nchans * 512 B de muestras uint16
  offset-binary de 12 bits, 256 scans/bloque).
- Conversión exacta a Voltios (`(raw - 0x800) * (5.0 / 4096.0) / gain`), g, gales y m/s^2.
- Exportación a ASCII `.001/.002/.003/.004` + `.HED` (equivalente exacto de SSA2ASC.EXE).
- Conversión a `.EVT` Altus (reemplazo nativo Windows 11 de Win16 ConverSSAtoEVT).
- Exportación directa a MiniSEED (`reclen=512`, `encoding='STEIM1'`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from struct import unpack
from typing import Dict, List, Optional
import numpy as np

from motores.rsa_kinemetrics_evt import (
    GRAVEDAD_CUENCA_GAL,
    GRAVEDAD_KW_GAL,
    escribir_evt_desde_series,
)


SSA_HEADER_SIZE = 256
SSA_TIME_SIZE = 32
SSA_DATA_SIZE_PER_CH = 512  # 256 muestras * 2 bytes
SSA_WEIGHT_V_PER_COUNT = 5.0 / 4096.0  # ±2.5 V en 12 bits (SSA2ASC.C)

# struct hdrs exacto de SSA2ASC.H (256 bytes, little-endian, int=16 bits)
SSA_HEADER_FMT = "<9h2B4h9B10B17B8h6Bhh4Bh4Bh12h4B4h16s32s8s54s8B"

GANANCIAS_SSA = {
    0: 1.0,
    1: 2.0,
    2: 4.0,
    4: 8.0,
}

FONDOS_ESCALA_G_SSA = {
    0: 2.0,
    1: 1.0,
    2: 0.5,
    3: 0.25,
    4: 0.1,
}

PEM_SCANS_SSA = {
    0: 0,
    1: 256,
    2: 512,
    3: 1024,
    4: 2048,
    5: 3072,
}

MIN_RUNTIME_SSA = {0: 12, 1: 17, 2: 32, 3: 62}
POST_EVENT_SSA = {0: 10, 1: 15, 2: 30, 3: 60}


@dataclass
class InfoCanalSSA:
    """Metadatos y serie temporal de un canal de un archivo .SSA."""
    numero_canal: int
    chan_id: str = ""
    codigo_ganancia: int = 0
    ganancia: float = 1.0
    fullscale_v: float = 2.5
    rango_g: float = 2.0
    sensibilidad_vg: float = 1.25
    azimut: int = 0
    altitud_deg: int = 0
    desplazamiento_n: int = 0
    desplazamiento_e: int = 0
    desplazamiento_u: int = 0
    max_cuentas_hdr: int = 0
    min_cuentas_hdr: int = 0
    cuentas_crudas: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.int32))

    def obtener_voltios(self) -> np.ndarray:
        """Retorna la serie temporal en Voltios (idéntico a SSA2ASC.C)."""
        gan = self.ganancia if self.ganancia > 0 else 1.0
        return self.cuentas_crudas.astype(np.float64) * (SSA_WEIGHT_V_PER_COUNT / gan)

    def obtener_g(self) -> np.ndarray:
        """Retorna la serie temporal en fracciones de gravedad (g)."""
        sens = self.sensibilidad_vg if self.sensibilidad_vg > 0 else 1.25
        return self.obtener_voltios() / sens

    def obtener_gales(self, gravedad_gal: float = GRAVEDAD_KW_GAL) -> np.ndarray:
        """Retorna la serie temporal en cm/s^2 (gales)."""
        return self.obtener_g() * gravedad_gal


@dataclass
class RegistroSSA:
    """Representación completa en memoria de un archivo Kinemetrics .SSA."""
    ruta_archivo: Path
    numero_evento: int = 0
    numero_serie: int = 0
    num_canales: int = 3
    max_canales: int = 3
    periodo_muestreo_ms: int = 5
    frecuencia_muestreo: float = 200.0
    num_bloques: int = 0
    duracion_seg: float = 0.0
    pre_evento_seg: float = 0.0
    post_evento_seg: int = 10
    tiempo_minimo_seg: int = 12
    tiempo_inicio: datetime = field(default_factory=lambda: datetime(1980, 1, 1))
    comentario: str = ""
    latitud: float = 0.0
    longitud: float = 0.0
    elevacion_pies: int = 0
    elevacion_m: float = 0.0
    rango_g: float = 2.0
    bateria_principal_raw: int = 0
    bateria_ram_raw: int = 0
    comprimido_flag: int = 0
    cabecera_cruda: bytes = b""
    timecodes_bloques: List[bytes] = field(default_factory=list)
    canales: Dict[int, InfoCanalSSA] = field(default_factory=dict)

    @property
    def num_muestras(self) -> int:
        if not self.canales:
            return 0
        return int(next(iter(self.canales.values())).cuentas_crudas.size)


def _decodificar_str_ssa(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("latin-1", errors="replace").strip()


def leer_ssa(ruta_archivo: str | Path) -> RegistroSSA:
    """Lee un archivo binario Kinemetrics SSA-1 / SSA-2 (.SSA)."""
    ruta = Path(ruta_archivo)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo SSA: {ruta}")

    raw = ruta.read_bytes()
    if len(raw) < SSA_HEADER_SIZE:
        raise ValueError(f"Archivo SSA demasiado pequeño ({len(raw)} B < 256 B): {ruta}")

    hdr_bytes = raw[:SSA_HEADER_SIZE]
    v = unpack(SSA_HEADER_FMT, hdr_bytes)

    hiopevtnum = int(v[0])
    hdrcbegblk = int(v[3])
    hdrcendblk = int(v[4])
    htchan = int(v[9])
    hsnum = int(v[11])
    hvmbatt = int(v[12])
    hvrbatt = int(v[13])
    hgain = [int(v[28]), int(v[29]), int(v[30]), int(v[31])]
    hnchan = int(v[34])
    hsper = int(v[35]) if int(v[35]) > 0 else 5
    hpemcd = int(v[46])
    hcflag = int(v[47])
    hmincd = int(v[49])
    hpeccd = int(v[50])
    hmax = [int(v[51]), int(v[52]), int(v[53]), int(v[54])]
    hmin = [int(v[55]), int(v[56]), int(v[57]), int(v[58])]
    hfscd = int(v[59])

    # Coordenadas (latitud: grados 0..180 - 90; longitud: 0..360 - 180)
    hltdeg, hltmin, hltsec, hltfsec = int(v[66]), int(v[67]), int(v[68]), int(v[69])
    hlgdeg, hlgmin, hlgsec, hlgfsec = int(v[71]), int(v[72]), int(v[73]), int(v[74])
    helv = int(v[76])

    lat = (hltdeg - 90.0) + (hltmin / 60.0) + ((hltsec + hltfsec / 100.0) / 3600.0) if hltdeg != 0 else 0.0
    lon = (hlgdeg - 180.0) + (hlgmin / 60.0) + ((hlgsec + hlgfsec / 100.0) / 3600.0) if hlgdeg != 0 else 0.0

    # Desplazamientos relativos (N, E, Up) por canal
    despl = [
        (int(v[77]), int(v[78]), int(v[79])),
        (int(v[80]), int(v[81]), int(v[82])),
        (int(v[83]), int(v[84]), int(v[85])),
        (int(v[86]), int(v[87]), int(v[88])),
    ]
    altitudes = [int(v[89]) - 90, int(v[90]) - 90, int(v[91]) - 90, int(v[92]) - 90]
    azimuts = [int(v[93]), int(v[94]), int(v[95]), int(v[96])]

    hid_raw = v[97]  # 16 bytes = 4 canales x 4 chars
    hcmnt = _decodificar_str_ssa(v[98])
    hhsec, hhour, hmin_t, hsec, hmon, hday, hyear, _htofs = [int(x) for x in v[101:109]]

    if hnchan < 1 or hnchan > 4:
        raise ValueError(f"Número de canales SSA inválido: {hnchan} (esperado 1..4).")

    try:
        tiempo_inicio = datetime(
            1980 + hyear,
            max(1, min(12, hmon)),
            max(1, min(31, hday)),
            max(0, min(23, hhour)),
            max(0, min(59, hmin_t)),
            max(0, min(59, hsec)),
            min(999000, max(0, hhsec) * 10000),
        )
    except ValueError:
        tiempo_inicio = datetime(1980, 1, 1)

    fs = 1000.0 / float(hsper)
    rango_g = FONDOS_ESCALA_G_SSA.get(hfscd, 2.0)
    sensibilidad_nom = 2.5 / rango_g  # ±2.5 V / rango_g

    n_bloques_hdr = max(0, hdrcendblk - hdrcbegblk + 1)
    tam_bloque = SSA_TIME_SIZE + hnchan * SSA_DATA_SIZE_PER_CH
    n_bloques_disp = (len(raw) - SSA_HEADER_SIZE) // tam_bloque
    n_bloques = min(n_bloques_hdr, n_bloques_disp) if n_bloques_hdr > 0 else n_bloques_disp

    timecodes: List[bytes] = []
    bloques_canales: List[np.ndarray] = []
    offset = SSA_HEADER_SIZE
    for _ in range(n_bloques):
        tc = raw[offset : offset + SSA_TIME_SIZE]
        timecodes.append(tc)
        offset += SSA_TIME_SIZE
        dbuff = raw[offset : offset + hnchan * SSA_DATA_SIZE_PER_CH]
        offset += hnchan * SSA_DATA_SIZE_PER_CH
        # 256 scans * hnchan muestras uint16 little-endian, offset binary - 0x800
        muestras = np.frombuffer(dbuff, dtype="<u2").astype(np.int32) - 0x800
        bloques_canales.append(muestras.reshape((256, hnchan)).T)

    if bloques_canales:
        matriz = np.hstack(bloques_canales)
    else:
        matriz = np.zeros((hnchan, 0), dtype=np.int32)

    canales: Dict[int, InfoCanalSSA] = {}
    for idx in range(hnchan):
        num_ch = idx + 1
        cod_g = hgain[idx]
        gan = GANANCIAS_SSA.get(cod_g, 1.0)
        cid = _decodificar_str_ssa(hid_raw[idx * 4 : (idx + 1) * 4]) or f"Ch{num_ch}"
        canales[num_ch] = InfoCanalSSA(
            numero_canal=num_ch,
            chan_id=cid,
            codigo_ganancia=cod_g,
            ganancia=gan,
            fullscale_v=2.5,
            rango_g=rango_g,
            sensibilidad_vg=sensibilidad_nom,
            azimut=azimuts[idx],
            altitud_deg=altitudes[idx],
            desplazamiento_n=despl[idx][0],
            desplazamiento_e=despl[idx][1],
            desplazamiento_u=despl[idx][2],
            max_cuentas_hdr=hmax[idx],
            min_cuentas_hdr=hmin[idx],
            cuentas_crudas=matriz[idx].copy(),
        )

    npts = int(matriz.shape[1]) if matriz.size else 0
    return RegistroSSA(
        ruta_archivo=ruta.resolve(),
        numero_evento=hiopevtnum,
        numero_serie=hsnum,
        num_canales=hnchan,
        max_canales=htchan or hnchan,
        periodo_muestreo_ms=hsper,
        frecuencia_muestreo=fs,
        num_bloques=n_bloques,
        duracion_seg=npts / fs if fs > 0 else 0.0,
        pre_evento_seg=PEM_SCANS_SSA.get(hpemcd, 0) / fs if fs > 0 else 0.0,
        post_evento_seg=POST_EVENT_SSA.get(hpeccd, 10),
        tiempo_minimo_seg=MIN_RUNTIME_SSA.get(hmincd, 12),
        tiempo_inicio=tiempo_inicio,
        comentario=hcmnt,
        latitud=lat,
        longitud=lon,
        elevacion_pies=helv,
        elevacion_m=helv * 0.3048,
        rango_g=rango_g,
        bateria_principal_raw=hvmbatt,
        bateria_ram_raw=hvrbatt,
        comprimido_flag=hcflag,
        cabecera_cruda=hdr_bytes,
        timecodes_bloques=timecodes,
        canales=canales,
    )


def generar_texto_ssa_hdr(reg: RegistroSSA) -> str:
    """Genera reporte legible .HDR de un registro SSA-1 / SSA-2."""
    lineas = [
        f"SSA_PHF (Python): {reg.ruta_archivo}",
        f"Kinemetrics SSA-1/SSA-2   Serial Number: {reg.numero_serie}   Event #: {reg.numero_evento}",
        f"Comment: {reg.comentario}",
        f"Start Time: {reg.tiempo_inicio.strftime('%Y-%m-%d %H:%M:%S.%f')[:23]}",
        f"Channels: {reg.num_canales} (installed: {reg.max_canales})   Sample Rate: {reg.frecuencia_muestreo:.1f} sps ({reg.periodo_muestreo_ms} ms)",
        f"Blocks: {reg.num_bloques}   Samples/ch: {reg.num_muestras}   Duration: {reg.duracion_seg:.3f} s",
        f"Pre-event: {reg.pre_evento_seg:.2f} s   Post-event: {reg.post_evento_seg} s   Min runtime: {reg.tiempo_minimo_seg} s",
        f"Fullscale: +/-{reg.rango_g:g} g (+/-2.5 V, 12-bit ADC)",
        f"Location: Lat={reg.latitud:.5f}, Lon={reg.longitud:.5f}, Elev={reg.elevacion_m:.1f} m ({reg.elevacion_pies} ft)",
        "",
    ]
    for num_ch, ch in sorted(reg.canales.items()):
        v = ch.obtener_voltios()
        gales = ch.obtener_gales(gravedad_gal=GRAVEDAD_CUENCA_GAL)
        max_v = float(np.max(v)) if v.size else 0.0
        min_v = float(np.min(v)) if v.size else 0.0
        pga = float(np.max(np.abs(gales))) if gales.size else 0.0
        lineas.append(
            f"  Ch {num_ch} ({ch.chan_id:4s}): Gain={ch.ganancia:g}x, Az={ch.azimut:3d}°, "
            f"Sens={ch.sensibilidad_vg:.4f} V/g | Max={max_v:+.6f} V, Min={min_v:+.6f} V, PGA={pga:.4f} gal"
        )
    return "\n".join(lineas) + "\n"


def exportar_ssa2asc(
    ruta_ssa: str | Path,
    directorio_salida: Optional[str | Path] = None,
    generar_hed: bool = True,
    generar_hdr_texto: bool = False,
) -> Dict[str, Path]:
    """
    Equivalente exacto de SSA2ASC.EXE (SSA2ASC.C):
    genera `<stem>.001 .. <stem>.004` en formato `%12.9f\\r\\n` (Voltios)
    y `<stem>.HED` (256 bytes crudos de `struct hdrs`).
    """
    reg = leer_ssa(ruta_ssa)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    stem = reg.ruta_archivo.stem
    generados: Dict[str, Path] = {}

    for num_ch, ch in sorted(reg.canales.items()):
        voltios = ch.obtener_voltios()
        arch_ch = dir_out / f"{stem}.{num_ch:03d}"
        with arch_ch.open("w", encoding="ascii", newline="\r\n") as fp:
            for val in voltios:
                fp.write(f"{val:12.9f}\n")
        generados[f"ch_{num_ch:03d}"] = arch_ch

    if generar_hed:
        arch_hed = dir_out / f"{stem}.HED"
        arch_hed.write_bytes(reg.cabecera_cruda)
        generados["hed"] = arch_hed

    if generar_hdr_texto:
        arch_hdr = dir_out / f"{stem}.HDR"
        arch_hdr.write_text(generar_texto_ssa_hdr(reg), encoding="latin-1")
        generados["hdr"] = arch_hdr

    return generados


def exportar_ssa_a_evt(
    ruta_ssa: str | Path,
    ruta_evt_salida: Optional[str | Path] = None,
    station_id: Optional[str] = None,
) -> Path:
    """
    Reemplazo moderno para Windows 11 de `ConverSSAtoEVT` (Win16):
    convierte un archivo .SSA (12 bits) en un archivo .EVT Altus de 16 bits
    (escalado exacto << 4 para preservar la misma conversión a Voltios con 2^-15).
    """
    reg = leer_ssa(ruta_ssa)
    out = Path(ruta_evt_salida) if ruta_evt_salida else reg.ruta_archivo.with_suffix(".EVT")
    stn = (station_id or reg.comentario[:4] or f"S{reg.numero_serie % 1000:03d}").strip()[:4]

    # En SSA (12-bit): V = cuentas_12 * (2.5 / 2048) / gain
    # En EVT (16-bit): V = cuentas_16 * (2.5 / 32768) / gain
    # Por tanto cuentas_16 = cuentas_12 * 16 (desplazamiento << 4) preserva Voltios exactos!
    series_16: Dict[int, np.ndarray] = {}
    meta_ch: Dict[int, Dict[str, object]] = {}
    for num_ch, ch in sorted(reg.canales.items()):
        series_16[num_ch] = (ch.cuentas_crudas * 16).astype(np.int32)
        meta_ch[num_ch] = {
            "chan_id": ch.chan_id,
            "azimut": ch.azimut,
            "n": ch.desplazamiento_n,
            "e": ch.desplazamiento_e,
            "u": ch.desplazamiento_u,
            "ganancia": int(round(ch.ganancia)),
            "fullscale_v": ch.fullscale_v,
            "sensibilidad_vg": ch.sensibilidad_vg,
            "amortiguamiento": 0.7,
            "frecuencia_natural_hz": 50.0,
            "rango_g": 2 if ch.rango_g >= 2.0 else 3,
        }

    return escribir_evt_desde_series(
        ruta_salida=out,
        series_por_canal=series_16,
        frecuencia_muestreo=int(round(reg.frecuencia_muestreo)),
        tiempo_inicio=reg.tiempo_inicio,
        tiempo_disparo=reg.tiempo_inicio + timedelta(seconds=reg.pre_evento_seg),
        station_id=stn,
        site_id=f"SSA-{reg.numero_serie}",
        comentario=reg.comentario,
        numero_serie=reg.numero_serie,
        codigo_instrumento=9,
        latitud=reg.latitud,
        longitud=reg.longitud,
        elevacion_m=int(round(reg.elevacion_m)),
        pre_evento_seg=int(round(reg.pre_evento_seg)),
        post_evento_seg=reg.post_evento_seg,
        metadatos_canales=meta_ch,
        bits_ad=16,
    )


def exportar_ssa_a_mseed(
    ruta_ssa: str | Path,
    ruta_mseed_salida: Optional[str | Path] = None,
    red: str = "RS",
    estacion: Optional[str] = None,
) -> Path:
    """Convierte un archivo .SSA directamente a MiniSEED (reclen=512, encoding='STEIM1')."""
    from obspy import Stream, Trace, UTCDateTime

    reg = leer_ssa(ruta_ssa)
    out = Path(ruta_mseed_salida) if ruta_mseed_salida else reg.ruta_archivo.with_suffix(".mseed")
    out.parent.mkdir(parents=True, exist_ok=True)

    cod_est = (estacion or f"S{reg.numero_serie % 1000:03d}")[:5].upper()
    prefijo_banda = "HN" if reg.frecuencia_muestreo >= 80.0 else "EN"
    orientaciones = {1: "N", 2: "Z", 3: "E", 4: "1"}

    trazas = []
    for num_ch, ch in sorted(reg.canales.items()):
        tr = Trace(data=np.asarray(ch.cuentas_crudas, dtype=np.int32))
        tr.stats.network = red[:2].upper()
        tr.stats.station = cod_est
        tr.stats.location = "00"
        tr.stats.channel = f"{prefijo_banda}{orientaciones.get(num_ch, str(num_ch))}"
        tr.stats.sampling_rate = float(reg.frecuencia_muestreo)
        tr.stats.starttime = UTCDateTime(reg.tiempo_inicio)
        trazas.append(tr)

    Stream(traces=trazas).write(str(out), format="MSEED", reclen=512, encoding="STEIM1")
    return out
