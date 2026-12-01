# -*- coding: utf-8 -*-
"""
Lector binario puro Python de archivos Kinemetrics Altus/Etna/K2/Mt.Whitney/QDR (.EVT)
construido mediante ingeniería inversa directa de KW2ASC32.exe, KW2CNTS32.exe y KWPHF32.exe.

Diferencias críticas frente a obspy.io.kinemetrics.evt (extraídas del ensamblador x86
de KW2ASC32.exe @ 0x410381–0x412304 y KW2CNTS32.exe):
1. Soporta cabeceras de 12 canales (2040 B / 0x7F8, versiones 100/110/130/140)
   Y de 18 canales (2736 B / 0xAB0, versiones 120/150, tabla de canales en 0x3A0).
2. Calcula el tamaño de datos de cada frame desde `frameSize - 32` (2..7200 B) y
   `scans = data_bytes // (bytes_per_sample * n_ch)` en lugar de asumir siempre 0.1 s
   (`samplerate // 10`), evitando fallos en frames parciales o finales.
3. Soporta `channelbitmap` (16 bits) + `channelbitmap1` (canales 17-18) y prioriza
   el bitmask real del primer frame si difiere del contador en cabecera.
4. Recuperación limpia ante fin prematuro (EOF) o archivos solo-cabecera (`Header Only`)
   sin lanzar `EvtBadDataError("Bad number of blocks")`.
5. Validación de `Fullscale` idéntica a KW2ASC32.exe (`2.5 <= FS <= 40.0`, sino `2.5 V`).
6. Conversión exacta con `2^-23` (24 bits), `2^-15` (16 bits) y `g = 981.0 gal`
   (constantes IEEE-754 verificadas en KW2ASC32.exe y KW2CNTS32.exe).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math
from pathlib import Path
from struct import pack, unpack
from typing import Any, Dict, List, Optional, Tuple
import numpy as np


# Constantes verificadas por ingeniería inversa en KW2ASC32.exe y KW2CNTS32.exe
# y confirmadas contra KWHDRS.H oficial de Kinemetrics (302217-046.zip / KW2ASC.SRC).
GRAVEDAD_KW_GAL = 981.0           # float32 exacto en KW2CNTS32.exe
GRAVEDAD_ESTANDAR_GAL = 980.665   # Gravedad estándar internacional (cm/s^2)
GRAVEDAD_CUENCA_GAL = 978.2158014 # Gravedad en Cuenca según GRAVEDAD EN CUENCA.txt
GRAVEDAD_CUENCA_MS2 = 9.782158014

EPOCA_ALTUS = datetime(1980, 1, 1, 0, 0, 0)

# Estructuras binarias exactas de KWHDRS.H (verificadas: K2 = 2040 B, MW = 2736 B)
TAG_STRUCT = b"cBBBLHHHH"
FRAME_STRUCT = b"BBHHLHHBBHB13s"
STRUCT_FILE_DESC = b"3sBHH"                                      # 8 B   (0x000..0x008)
STRUCT_MISC_RO = b"3B3x6HhHHh3h4l"                               # 48 B  (0x008..0x038)
STRUCT_TIMING_RO = b"3B5x2H4hHh2h2L2L2L4l"                       # 68 B  (0x038..0x07C)
STRUCT_CHAN_RO_1CH = b"lLlL2lB3x2l"                              # 36 B por canal
STRUCT_STREAM_RO = b"3L4H3L"                                     # 32 B
STRUCT_MISC_RW = b"2H5s33sh2f4h4B2LB17s2B"                       # 92 B
STRUCT_TIMING_RW = b"3B5xh3h4l"                                  # 32 B
STRUCT_CHAN_RW_1CH = b"5sbH5h3H4BHBx8f2B10x"                     # 76 B por canal
STRUCT_STREAM_RW_HDR = b"3B2xBh6H2hb2Bbh3HL7sb"                  # 48 B (+ 15*4 K2 ó 21*4 MW)
STRUCT_VOTER_1 = b"BBh"                                          # 4 B por voter
STRUCT_MODEM_RW = b"64s16s16s16s16s16s96s3B2bB5h2B2xH46s"        # 308 B

# Alias heredados para compatibilidad
HEADER_STRUCT1 = b"3sB2H3B3x6Hh2Hh22x3B5x2H4hH2x2h6L16x"
HEADER_STRUCT2_1CH = b"lLlL2l12x"
HEADER_STRUCT3 = b"3L4H2L4x2H5s33sh2f4h4B2LB17s2B2B6xh22x"
HEADER_STRUCT4_1CH = STRUCT_CHAN_RW_1CH

FUENTES_RELOJ_ALTUS = {
    0: "RTC (cold start)",
    1: "Keyboard",
    2: "External ref. pulse",
    3: "Internal GPS",
}

FUENTES_REINICIO_ALTUS = {
    0: "Unknown",
    1: "Power switch",
    2: "User command",
    3: "Software watchdog",
    4: "DSP failure",
    5: "Battery failure",
    6: "Memory error",
}

RANGOS_EPISENSOR = {
    1: "4g",
    2: "2g",
    3: "1g",
    4: "1/2g",
    5: "1/4g",
    6: "1/10g (FBA)",
}

FILTROS_IIR_TRIGGER = {
    0: "A (0.1 - 12.5 Hz)",
    1: "B (0.1 - 12.5 Hz CSM)",
    2: "C (1.0 - 25.0 Hz)",
}

# Límites de frameSize de KW2ASC32.exe (0x412017..0x412022)
MIN_FRAME_DATA_BYTES = 2
MAX_FRAME_DATA_BYTES = 0x1C20  # 7200 bytes

INSTRUMENTOS_KINEMETRICS = {
    0: "K2",
    1: "Etna",
    2: "Etna-SI",
    3: "Etna-2",
    4: "Makalu",
    5: "New Etna",
    9: "Etna",
    10: "K2",
    20: "Mt. Whitney",
    30: "Etna-SI",
    40: "QDR",
}

SENSORES_KINEMETRICS = {
    0: "Unknown",
    1: "FBA-11",
    2: "FBA-13",
    3: "FBA-23",
    4: "FBA-23DH",
    5: "FBA-4",
    10: "Ranger SS-1",
    20: "Episensor",
    30: "EpiSensor",
    32: "EpiSensor",
}


@dataclass
class InfoFrameEVT:
    """Metadatos y timecode de un frame individual dentro de un archivo .EVT."""
    indice_frame: int               # 1-based
    secuencia: int = 0              # 0..9 (décimas de segundo)
    tipo_frame: int = 0
    tiempo_frame: datetime = field(default_factory=lambda: EPOCA_ALTUS)
    tiempo_seg_1980: int = 0
    frecuencia_muestreo: int = 0
    num_canales: int = 0
    tamano_datos_bytes: int = 0
    num_scans: int = 0
    bytes_muestra: int = 3
    frame_status: int = 0
    comprimido: bool = False
    checksum_tag: int = 0
    checksum_calculado: int = 0
    checksum_ok: bool = True
    timecode_bytes: bytes = b""


@dataclass
class InfoCanalEVT:
    """Metadatos y serie temporal de un canal grabado en un archivo .EVT."""
    numero_canal: int               # 1-based (1..18)
    indice_dato: int                # Índice en la matriz de datos leídos (0-based)
    chan_id: str = ""
    tipo_sensor: int = 0
    nombre_sensor: str = "Unknown"
    desplazamiento_n: int = 0
    desplazamiento_e: int = 0
    desplazamiento_u: int = 0
    azimut: int = 0
    ganancia: int = 1
    fullscale_v: float = 2.5
    sensibilidad_vg: float = 1.25
    amortiguamiento: float = 0.7
    frecuencia_natural_hz: float = 200.0
    cal_coil: float = 0.0
    rango_g: int = 2
    sensor_gain: int = 1
    max_peak_cuentas: int = 0
    max_peak_muestra: int = 0
    min_peak_cuentas: int = 0
    min_peak_muestra: int = 0
    media_cuentas: int = 0
    offset_adq_cuentas: int = 0
    sensed_range: int = 0
    sensor_serial: int = 0
    invertido: bool = False
    trigger_type: int = 0           # 0=Threshold, 1=STA/LTA
    iir_filter: int = 1             # 0=A, 1=B, 2=C
    sta_seg: float = 1.0
    lta_seg: float = 60.0
    sta_lta_ratio: float = 4.0
    sta_lta_percent: int = 40
    trigger_threshold: float = 0.0
    detrigger_threshold: float = 0.0
    alarm_threshold: float = 0.0
    cuentas_crudas: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.int32))

    def factor_cuentas_a_voltios(self, bits_ad: int = 24) -> float:
        """
        Factor exacto cuentas -> voltios según KW2ASC32.exe @ 0x419d81:
        - 24 bits: fullscale / (2^23 * gain)  [constante 0x419da5 = 2^-23]
        - 16 bits: fullscale / (2^15 * gain)  [constante 32768.0 en KW2CNTS32]
        """
        if bits_ad == 16:
            escala_ad = 32768.0
        elif bits_ad > 1:
            escala_ad = float(2 ** (bits_ad - 1))
        else:
            escala_ad = 8388608.0
        gan = float(self.ganancia) if self.ganancia else 1.0
        return self.fullscale_v / (escala_ad * gan)

    def obtener_voltios(self, bits_ad: int = 24, sumar_acq_offset: bool = False) -> np.ndarray:
        """Retorna la serie temporal en Voltios (equivalente exacto a KW2ASC32)."""
        datos = self.cuentas_crudas.astype(np.float64)
        if sumar_acq_offset and self.offset_adq_cuentas:
            datos = datos + float(self.offset_adq_cuentas)
        return datos * self.factor_cuentas_a_voltios(bits_ad)

    def obtener_g(self, bits_ad: int = 24, sumar_acq_offset: bool = False) -> np.ndarray:
        """Retorna la serie temporal en fracciones de gravedad (g)."""
        sens = self.sensibilidad_vg if self.sensibilidad_vg != 0 else 1.0
        return self.obtener_voltios(bits_ad, sumar_acq_offset=sumar_acq_offset) / sens

    def obtener_gales(
        self,
        bits_ad: int = 24,
        gravedad_gal: float = GRAVEDAD_KW_GAL,
        sumar_acq_offset: bool = False,
    ) -> np.ndarray:
        """Retorna la serie temporal en cm/s^2 (gales), equivalente a KW2CNTS32 -G."""
        return self.obtener_g(bits_ad, sumar_acq_offset=sumar_acq_offset) * gravedad_gal

    def obtener_ms2(
        self,
        bits_ad: int = 24,
        gravedad_ms2: float = GRAVEDAD_KW_GAL / 100.0,
        sumar_acq_offset: bool = False,
    ) -> np.ndarray:
        """Retorna la serie temporal en m/s^2."""
        return self.obtener_g(bits_ad, sumar_acq_offset=sumar_acq_offset) * gravedad_ms2

    def obtener_en_unidades(
        self,
        unidad: str,
        bits_ad: int = 24,
        gravedad_gal: float = GRAVEDAD_CUENCA_GAL,
    ) -> np.ndarray:
        """Convierte la serie a 'gal', 'g', 'm/s2', 'V' o 'cuentas'."""
        u = unidad.strip().lower()
        if u in ("gal", "gales", "cm/s2", "cm/s^2"):
            return self.obtener_gales(bits_ad=bits_ad, gravedad_gal=gravedad_gal)
        if u == "g":
            return self.obtener_g(bits_ad=bits_ad)
        if u in ("m/s2", "m/s^2", "ms2"):
            return self.obtener_ms2(bits_ad=bits_ad, gravedad_ms2=gravedad_gal / 100.0)
        if u in ("v", "volt", "voltios", "volts"):
            return self.obtener_voltios(bits_ad=bits_ad)
        if u in ("cuentas", "counts", "cnts"):
            return self.cuentas_crudas.astype(np.float64)
        raise ValueError(f"Unidad no soportada: {unidad}")


@dataclass
class RegistroEVT:
    """Representación completa en memoria de un archivo Kinemetrics .EVT."""
    ruta_archivo: Path
    version_header: str = "1.30"
    instrumento: str = "Etna"
    codigo_instrumento: int = 9
    numero_serie: int = 0
    station_id: str = ""
    site_id: str = ""
    comentario: str = ""
    bits_ad: int = 24
    bytes_muestra: int = 3
    canales_instalados: int = 3
    max_canales: int = 12
    num_canales_grabados: int = 0
    canales_seleccionados: List[int] = field(default_factory=list)
    canales_disparados: List[int] = field(default_factory=list)
    frecuencia_muestreo: float = 100.0
    num_frames: int = 0
    duracion_seg: float = 0.0
    pre_evento_seg: int = 0
    post_evento_seg: int = 0
    tiempo_minimo_seg: int = 0
    tiempo_inicio: datetime = field(default_factory=lambda: EPOCA_ALTUS)
    tiempo_disparo: datetime = field(default_factory=lambda: EPOCA_ALTUS)
    bateria_v: float = 0.0
    bateria_cargando: bool = False
    temperatura_c: float = 0.0
    latitud: float = 0.0
    longitud: float = 0.0
    elevacion_m: float = 0.0
    gps_estado_texto: str = ""
    solo_cabecera: bool = False
    motor_lectura: str = "kw_re"
    advertencias: List[str] = field(default_factory=list)
    canales: Dict[int, InfoCanalEVT] = field(default_factory=dict)
    # Campos ampliados desde KWHDRS.H (versiones K2/Etna/MW/ROCK)
    endian: str = ">"
    checksum_header_tag: int = 0
    checksum_header_calc: int = 0
    checksum_header_ok: bool = True
    sys_version: str = "0.00"
    boot_version: str = "0.00"
    app_version: str = "0.00"
    dsp_version: str = "0.00"
    restart_source: int = 0
    clock_source: int = 0
    gps_status_raw: int = 0
    gps_soh: int = 0
    gps_lock_fail_count: int = 0
    gps_update_rtc_count: int = 0
    acq_delay_ms: int = 0
    gps_last_drift_ms: Tuple[int, int] = (0, 0)
    gps_last_turnon: Tuple[datetime, datetime] = (EPOCA_ALTUS, EPOCA_ALTUS)
    gps_last_update: Tuple[datetime, datetime] = (EPOCA_ALTUS, EPOCA_ALTUS)
    gps_last_lock: Tuple[datetime, datetime] = (EPOCA_ALTUS, EPOCA_ALTUS)
    local_offset: int = 0
    stream_flags: int = 0
    es_functional_test: bool = False
    es_srt: bool = False
    es_trigger_data: bool = False
    nscans_hdr: int = 0
    trigger_bitmap: int = 0
    user_codes: Tuple[int, int, int, int] = (0, 0, 0, 0)
    min_battery_v: float = 12.0
    apw_seg: int = 0
    votes_to_trigger: int = 0
    votes_to_detrigger: int = 0
    filter_type: int = 0
    auto_ft: bool = False
    frames_info: List[InfoFrameEVT] = field(default_factory=list)
    cabecera_cruda: bytes = b""

    @property
    def num_muestras(self) -> int:
        if not self.canales:
            return 0
        primer_canal = next(iter(self.canales.values()))
        return int(primer_canal.cuentas_crudas.size)

    def vector_tiempo(self) -> np.ndarray:
        """Retorna el vector de tiempo [0, dt, 2*dt, ...] en segundos."""
        n = self.num_muestras
        if n == 0 or self.frecuencia_muestreo <= 0:
            return np.array([], dtype=np.float64)
        return np.arange(n, dtype=np.float64) / float(self.frecuencia_muestreo)


def _decodificar_cadena_nula(raw: bytes) -> str:
    if not raw:
        return ""
    parte = raw.split(b"\x00", 1)[0]
    return parte.decode("latin-1", errors="replace").strip()


def _decodificar_tiempo_altus(segundos_desde_1980: int, milisegundos: int = 0) -> datetime:
    if segundos_desde_1980 < 0 or segundos_desde_1980 > 3_000_000_000:
        return EPOCA_ALTUS
    ms_valido = milisegundos if 0 <= milisegundos < 1000 else 0
    return EPOCA_ALTUS + timedelta(seconds=int(segundos_desde_1980), milliseconds=int(ms_valido))


def _decodificar_gps_status(valor: int) -> str:
    flags = [
        (1, "Checking"),
        (2, "Present"),
        (4, "Error"),
        (8, "Failed"),
        (16, "Not Locked"),
        (32, "ON"),
    ]
    partes = [nombre for bit, nombre in flags if valor & bit]
    return ", ".join(partes) if partes else "Unknown"


def _bits_activos_18(bitmap_lo16: int, bitmap_hi2: int = 0, max_canales: int = 12) -> List[int]:
    """
    Decodifica canales activos 1-based desde channelbitmap (bits 0..15) y
    channelbitmap1 (bits 16..17 para unidades de 18 canales como Mt. Whitney).
    """
    combinado = (int(bitmap_lo16) & 0xFFFF) | ((int(bitmap_hi2) & 0x03) << 16)
    limite = min(18, max(12, int(max_canales)))
    return [i + 1 for i in range(limite) if combinado & (1 << i)]


def _decodificar_muestras_por_scans(
    buff: bytes,
    endian: str,
    n_scans: int,
    bytes_muestra: int,
    num_canales: int,
) -> np.ndarray:
    """
    Decodifica exactamente `n_scans * num_canales` muestras de 2, 3 o 4 bytes
    tal como KW2ASC32.exe @ 0x412198–0x4122f3 (sin exigir 0.1 s fijo).
    """
    esperado = n_scans * bytes_muestra * num_canales
    if len(buff) < esperado or n_scans <= 0 or num_canales <= 0:
        return np.zeros((num_canales, 0), dtype=np.int32)

    datos_validos = buff[:esperado]
    if bytes_muestra == 2:
        dt = np.dtype(f"{endian}i2")
        arr = np.frombuffer(datos_validos, dtype=dt).astype(np.int32)
        return arr.reshape((n_scans, num_canales)).T
    if bytes_muestra == 4:
        dt = np.dtype(f"{endian}i4")
        arr = np.frombuffer(datos_validos, dtype=dt).astype(np.int32)
        return arr.reshape((n_scans, num_canales)).T
    if bytes_muestra == 3:
        crudo = np.frombuffer(datos_validos, dtype=np.uint8).reshape((-1, 3))
        if endian == ">":
            vals = (
                (crudo[:, 0].astype(np.int32) << 24)
                | (crudo[:, 1].astype(np.int32) << 16)
                | (crudo[:, 2].astype(np.int32) << 8)
            ) >> 8
        else:
            vals = (
                (crudo[:, 2].astype(np.int32) << 24)
                | (crudo[:, 1].astype(np.int32) << 16)
                | (crudo[:, 0].astype(np.int32) << 8)
            ) >> 8
        return vals.reshape((n_scans, num_canales)).T

    raise ValueError(f"Tamaño de muestra no soportado en EVT: {bytes_muestra} bytes.")


def leer_evt(ruta_archivo: str | Path, motor: str = "kw_re") -> RegistroEVT:
    """
    Lee un archivo binario Kinemetrics .EVT.

    Parámetros:
        ruta_archivo: ruta al archivo .EVT.
        motor:
            - 'kw_re' (por defecto): lector basado en ingeniería inversa de
              KW2ASC32.exe / KW2CNTS32.exe (soporta 12 y 18 canales, frames
              variables != 0.1 s, recuperación ante EOF prematuro y Header-Only).
            - 'obspy': usa obspy.io.kinemetrics.evt.Evt (útil para comparación).
    """
    ruta = Path(ruta_archivo)
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encontró el archivo EVT: {ruta}")

    if str(motor).strip().lower() == "obspy":
        return _leer_evt_obspy(ruta)

    return _leer_evt_kw_re(ruta)


def calcular_checksum_tag(datos: bytes) -> int:
    """Checksum oficial Altus de 16 bits (suma de bytes sin signo mod 65536)."""
    return sum(datos) & 0xFFFF


def _leer_evt_kw_re(ruta: Path) -> RegistroEVT:
    """Implementación fiel a KW2ASC32.exe y KWHDRS.H oficial de Kinemetrics."""
    advertencias: List[str] = []

    with ruta.open("rb") as fp:
        # 1. Leer TAG de cabecera (16 bytes) — KW2ASC32 @ 0x410381..0x4103ee
        tag_bytes = fp.read(16)
        if len(tag_bytes) < 16:
            raise ValueError(f"Archivo EVT truncado en cabecera TAG: {ruta}")

        _sync, orden_bytes = unpack(b"cB", tag_bytes[0:2])
        endian_b = b">" if orden_bytes == 1 else b"<"
        endian_s = ">" if orden_bytes == 1 else "<"
        tag_vals = unpack(endian_b + TAG_STRUCT, tag_bytes)
        longitud_header = int(tag_vals[5])
        data_length_tag = int(tag_vals[6])
        checksum_hdr_tag = int(tag_vals[8])

        # KW2ASC32 @ 0x4103be..0x4103dc: valida dataLength==0 y length in (0x7F8=2040, 0xAB0=2736)
        if data_length_tag != 0 or longitud_header not in (2040, 2736):
            raise ValueError(
                f"Cabecera EVT inválida (length={longitud_header}, dataLength={data_length_tag}). "
                f"Se esperaba 2040 (12 ch) o 2736 (18 ch)."
            )

        es_18ch = longitud_header == 2736
        n_slots_ch = 18 if es_18ch else 12

        # 2. Leer cuerpo completo de cabecera (2040 o 2736 bytes)
        head_buff = fp.read(longitud_header)
        if len(head_buff) < longitud_header:
            raise ValueError(f"Cabecera EVT incompleta ({len(head_buff)}/{longitud_header} bytes).")

        checksum_hdr_calc = calcular_checksum_tag(head_buff)
        checksum_hdr_ok = checksum_hdr_calc == checksum_hdr_tag

        # Offsets exactos de KWHDRS.H (verificados: K2=2040 B, MW=2736 B):
        # 0x000..0x008: File Descriptor (8 B)
        # 0x008..0x038: MISC_RO_PARMS (48 B)
        # 0x038..0x07C: TIMING_RO_PARMS (68 B)
        # 0x07C..+n*36: CHANNEL_RO_PARMS[n] (36 B c/u, indexado por canal grabado idx_dato)
        # +0..+32:      STREAM_RO_PARMS (32 B)
        # +32..+124:    MISC_RW_PARMS (92 B)
        # +124..+156:   TIMING_RW_PARMS (32 B)
        # +156..+n*76:  CHANNEL_RW_PARMS[n] (76 B c/u, indexado por canal físico idx0)
        # +..+48+v*4:   STREAM_RW_PARMS (108 B K2 / 132 B MW)
        # +..+308:      MODEM_RW_PARMS (308 B)
        fd = unpack(endian_b + STRUCT_FILE_DESC, head_buff[0x000:0x008])
        mro = unpack(endian_b + STRUCT_MISC_RO, head_buff[0x008:0x038])
        tro = unpack(endian_b + STRUCT_TIMING_RO, head_buff[0x038:0x07C])

        off_cro = 0x07C
        off_sro = off_cro + (n_slots_ch * 36)
        off_mrw = off_sro + 32
        off_trw = off_mrw + 92
        off_crw = off_trw + 32
        off_srw = off_crw + (n_slots_ch * 76)

        cro_all = [
            unpack(endian_b + STRUCT_CHAN_RO_1CH, head_buff[off_cro + i * 36 : off_cro + (i + 1) * 36])
            for i in range(n_slots_ch)
        ]
        sro = unpack(endian_b + STRUCT_STREAM_RO, head_buff[off_sro:off_mrw])
        mrw = unpack(endian_b + STRUCT_MISC_RW, head_buff[off_mrw:off_trw])
        trw = unpack(endian_b + STRUCT_TIMING_RW, head_buff[off_trw:off_crw])
        crw_all = [
            unpack(endian_b + STRUCT_CHAN_RW_1CH, head_buff[off_crw + i * 76 : off_crw + (i + 1) * 76])
            for i in range(n_slots_ch)
        ]

        # STREAM_RW_PARMS (48 B header)
        srw = unpack(endian_b + STRUCT_STREAM_RW_HDR, head_buff[off_srw : off_srw + 48])

        # File Descriptor + MISC_RO_PARMS
        codigo_inst = int(fd[1])
        version_num = int(fd[2])
        version_str = f"{version_num / 100.0:.2f}" if version_num > 0 else "1.30"
        nombre_inst = INSTRUMENTOS_KINEMETRICS.get(codigo_inst, f"Altus({codigo_inst})")
        bits_ad = int(mro[0]) if mro[0] in (16, 24, 32) else 24
        bytes_muestra_hdr = int(mro[1]) if mro[1] in (2, 3, 4) else (2 if bits_ad == 16 else 3)
        restart_src = int(mro[2])
        canales_inst = int(mro[3])
        max_canales = int(mro[4]) if mro[4] > 0 else n_slots_ch
        sys_ver = f"{int(mro[5]) / 100.0:.2f}"
        boot_ver = f"{int(mro[6]) / 100.0:.2f}"
        app_ver = f"{int(mro[7]) / 100.0:.2f}"
        dsp_ver = f"{int(mro[8]) / 100.0:.2f}"
        bat_raw = int(mro[9])
        bat_cargando = bat_raw < 0
        bateria_v = abs(bat_raw) / 10.0
        temperatura_c = int(mro[12]) / 10.0

        # TIMING_RO_PARMS
        clock_source = int(tro[0])
        gps_status_raw = int(tro[1])
        gps_soh = int(tro[2])
        gps_texto = _decodificar_gps_status(gps_status_raw)
        gps_lock_fail_count = int(tro[3])
        gps_update_rtc_count = int(tro[4])
        acq_delay_ms = int(tro[5])
        gps_last_drift = (int(tro[11]), int(tro[12]))
        gps_last_turnon = (
            _decodificar_tiempo_altus(int(tro[13])),
            _decodificar_tiempo_altus(int(tro[14])),
        )
        gps_last_update = (
            _decodificar_tiempo_altus(int(tro[15])),
            _decodificar_tiempo_altus(int(tro[16])),
        )
        gps_last_lock = (
            _decodificar_tiempo_altus(int(tro[17])),
            _decodificar_tiempo_altus(int(tro[18])),
        )

        # STREAM_RO_PARMS
        start_sec = int(sro[0])
        trig_sec = int(sro[1])
        num_frames_hdr = int(sro[2])
        stream_flags = int(sro[4])
        start_ms = int(sro[5])
        trig_ms = int(sro[6])
        nscans_hdr = int(sro[7])
        trigger_bitmap = int(sro[8])
        es_ft = bool(stream_flags & 0x01)
        es_srt = (stream_flags & 0x03) == 0x03
        es_trig_data = bool(stream_flags & 0x04)

        # MISC_RW_PARMS
        serial_number = int(mrw[0])
        num_canales_hdr = int(mrw[1])
        stnid = _decodificar_cadena_nula(mrw[2])
        comentario = _decodificar_cadena_nula(mrw[3])
        elevacion = float(mrw[4])
        latitud = float(mrw[5])
        longitud = float(mrw[6])
        user_codes = (int(mrw[7]), int(mrw[8]), int(mrw[9]), int(mrw[10]))
        min_battery_v = int(mrw[12]) / 10.0 if int(mrw[12]) > 0 else 12.0
        site_id = _decodificar_cadena_nula(mrw[18])

        # TIMING_RW_PARMS
        local_offset = int(trw[3])

        # STREAM_RW_PARMS (exacto desde KWHDRS.H)
        auto_ft = bool(int(srw[0]) & 0x02)
        sps_hdr = int(srw[6])
        apw_seg = int(srw[7])
        pre_evento = int(srw[8])
        post_evento = int(srw[9])
        min_runtime = int(srw[10])
        votes_to_trigger = int(srw[11])
        votes_to_detrigger = int(srw[12])
        filter_type = int(srw[14])

        tiempo_inicio = _decodificar_tiempo_altus(start_sec, start_ms)
        tiempo_disparo = _decodificar_tiempo_altus(trig_sec, trig_ms)

        # 3. Leer frames secuencialmente según lógica exacta de KW2ASC32.exe @ 0x411efd..0x412190
        bloques_datos: List[np.ndarray] = []
        frames_info: List[InfoFrameEVT] = []
        frecuencia_muestreo = 0
        canales_sel: List[int] = []
        num_frames_leidos = 0
        bytes_muestra_final = bytes_muestra_hdr

        while True:
            ftag = fp.read(16)
            if len(ftag) < 16:
                if num_frames_leidos > 0 and num_frames_leidos < num_frames_hdr:
                    advertencias.append(f"Fin prematuro de archivo en frame {num_frames_leidos} (esperados {num_frames_hdr}).")
                break
            fsync, forden = unpack(b"cB", ftag[0:2])
            if fsync == b"\x00":
                break
            f_endian_b = b">" if forden == 1 else b"<"
            f_endian_s = ">" if forden == 1 else "<"
            ftag_vals = unpack(f_endian_b + TAG_STRUCT, ftag)
            flen = int(ftag_vals[5])
            fdlen_tag = int(ftag_vals[6])
            f_cksum_tag = int(ftag_vals[8])

            fbuff = fp.read(max(32, flen))
            if len(fbuff) < 32:
                advertencias.append(f"Fin prematuro leyendo cabecera de frame {num_frames_leidos + 1}.")
                break

            fvals = unpack(f_endian_b + FRAME_STRUCT, fbuff[:32])
            frame_type = int(fvals[0])
            seq_no = int(fvals[1])
            frame_size_hdr = int(fvals[3])       # uint16 en offset 0x04 del frame header
            frame_time_sec = int(fvals[4])       # uint32 segundos desde 1980
            chan_bitmap = int(fvals[5])          # bits 0..15
            stream_par = int(fvals[6])
            frame_status = int(fvals[7])         # bits 6..7 -> bytes por muestra; bit 5 -> comprimido
            chan_bitmap1 = int(fvals[10])        # bits 16..17 (18 canales)
            timecode_bytes = bytes(fvals[11])    # 13 bytes (100 bits IRIG @ 1 ms)

            fs_frame = stream_par & 0x0FFF
            if frecuencia_muestreo == 0 and fs_frame > 0:
                frecuencia_muestreo = fs_frame

            # KW2ASC32 @ 0x411f49..0x411f8a: (frameStatus & 0xC0) -> 0x40=2, 0x80=3, 0xC0=4, else 3
            bits_ss = frame_status & 0xC0
            if bits_ss == 0x40:
                ssize = 2
            elif bits_ss == 0x80:
                ssize = 3
            elif bits_ss == 0xC0:
                ssize = 4
            else:
                ssize = 3
            bytes_muestra_final = ssize
            comprimido = bool(frame_status & 0x20)

            canales_frame = _bits_activos_18(chan_bitmap, chan_bitmap1, max_canales=n_slots_ch)
            if not canales_sel:
                canales_sel = canales_frame
                if num_canales_hdr > 0 and len(canales_sel) != num_canales_hdr:
                    advertencias.append(
                        f"# canales no coincide: header={num_canales_hdr}, 1er frame={len(canales_sel)} (se usa 1er frame)."
                    )
            n_ch_frame = len(canales_frame) if canales_frame else max(1, len(canales_sel))

            # KW2ASC32 @ 0x411fa1..0x412022: data_bytes = frameSize - 32 (con respaldo fdlen_tag)
            data_bytes = (frame_size_hdr - 32) if frame_size_hdr >= 34 else fdlen_tag
            if data_bytes < MIN_FRAME_DATA_BYTES or data_bytes > MAX_FRAME_DATA_BYTES:
                if MIN_FRAME_DATA_BYTES <= fdlen_tag <= MAX_FRAME_DATA_BYTES:
                    data_bytes = fdlen_tag
                else:
                    advertencias.append(f"Frame {num_frames_leidos + 1} con tamaño inválido ({data_bytes} B); lectura detenida.")
                    break

            dbuff = fp.read(data_bytes)
            if len(dbuff) == 0:
                advertencias.append(f"Fin prematuro de datos en frame {num_frames_leidos + 1}.")
                break

            f_cksum_calc = (calcular_checksum_tag(fbuff) + calcular_checksum_tag(dbuff)) & 0xFFFF
            bytes_por_scan = ssize * n_ch_frame
            n_scans_frame = len(dbuff) // bytes_por_scan
            if fs_frame > 0 and n_scans_frame != (fs_frame // 10):
                advertencias.append(
                    f"Frame {num_frames_leidos + 1}: {len(dbuff)} B, {n_scans_frame} scans (distinto de 0.1 s) — leído correctamente."
                )

            if n_scans_frame > 0:
                bloque = _decodificar_muestras_por_scans(dbuff, f_endian_s, n_scans_frame, ssize, n_ch_frame)
                if bloques_datos and bloque.shape[0] != bloques_datos[0].shape[0]:
                    advertencias.append(f"Frame {num_frames_leidos + 1} omitido por cambio de # canales.")
                else:
                    bloques_datos.append(bloque)
            num_frames_leidos += 1

            frames_info.append(
                InfoFrameEVT(
                    indice_frame=num_frames_leidos,
                    secuencia=seq_no,
                    tipo_frame=frame_type,
                    tiempo_frame=_decodificar_tiempo_altus(frame_time_sec, (seq_no % 10) * 100),
                    tiempo_seg_1980=frame_time_sec,
                    frecuencia_muestreo=fs_frame,
                    num_canales=n_ch_frame,
                    tamano_datos_bytes=len(dbuff),
                    num_scans=n_scans_frame,
                    bytes_muestra=ssize,
                    frame_status=frame_status,
                    comprimido=comprimido,
                    checksum_tag=f_cksum_tag,
                    checksum_calculado=f_cksum_calc,
                    checksum_ok=(f_cksum_calc == f_cksum_tag),
                    timecode_bytes=timecode_bytes,
                )
            )

        solo_cabecera = len(bloques_datos) == 0
        if bloques_datos:
            matriz_datos = np.hstack(bloques_datos)
        else:
            matriz_datos = np.zeros((0, 0), dtype=np.int32)
            advertencias.append("Archivo solo cabecera (Header Only): no contiene frames de datos.")

        if not canales_sel and num_canales_hdr > 0:
            ch_bmap_hdr = int(mrw[16])
            canales_sel = _bits_activos_18(ch_bmap_hdr & 0xFFFF, (ch_bmap_hdr >> 16) & 0x03, max_canales=n_slots_ch)
            if not canales_sel:
                canales_sel = list(range(1, min(num_canales_hdr, n_slots_ch) + 1))

        canales_disparados = _bits_activos_18(
            trigger_bitmap & 0xFFFF, (trigger_bitmap >> 16) & 0x03, max_canales=n_slots_ch
        )
        if not canales_disparados:
            canales_disparados = list(canales_sel)

        # 4. Poblar metadatos exactos por canal:
        #    - CHANNEL_RO_PARMS se almacena consecutivamente por canal grabado (idx_dato)
        #      según 302219p.pdf Apéndice A p. 171 y KW2ASC.SRC.
        #    - CHANNEL_RW_PARMS se almacena por índice físico de canal (idx0 = num_ch - 1).
        canales_dict: Dict[int, InfoCanalEVT] = {}
        for idx_dato, num_ch in enumerate(canales_sel):
            idx0 = num_ch - 1
            if idx0 < 0 or idx0 >= n_slots_ch:
                continue

            cro = cro_all[idx_dato] if idx_dato < n_slots_ch else cro_all[idx0]
            crw = crw_all[idx0]

            max_pk = int(cro[0])
            max_pk_idx = int(cro[1])
            min_pk = int(cro[2])
            min_pk_idx = int(cro[3])
            media_cnt = int(cro[4])
            offset_cnt = int(cro[5])
            sensed_range = int(cro[6])

            ch_id = _decodificar_cadena_nula(crw[0]) or f"Ch{num_ch}"
            ch_phys_raw = int(crw[1])
            invertido = bool(ch_phys_raw & 0x80)
            sensor_sn_hi = int(crw[2])
            n_disp = int(crw[3])
            e_disp = int(crw[4])
            u_disp = int(crw[5])
            azimut = int(crw[7])
            sensor_code = int(crw[8])
            sensor_sn_lo = int(crw[9])
            sensor_serial = (sensor_sn_hi << 16) | sensor_sn_lo
            ganancia = int(crw[10]) if int(crw[10]) > 0 else 1

            trig_type = int(crw[11])
            iir_filt = int(crw[12])
            sta_seg = int(crw[13]) / 10.0 if int(crw[13]) > 0 else 1.0
            lta_seg = float(crw[14]) if int(crw[14]) > 0 else 60.0
            sta_lta_ratio = int(crw[15]) / 10.0 if int(crw[15]) > 0 else 4.0
            sta_lta_pct = int(crw[16]) if int(crw[16]) > 0 else 40

            # Validación exacta de Fullscale según KW2ASC32 @ 0x411ce4..0x411d1b: [2.5, 40.0] else 2.5
            fs_raw = float(crw[17])
            fullscale = fs_raw if (not math.isnan(fs_raw) and 2.5 <= fs_raw <= 40.0) else 2.5

            sens_raw = float(crw[18])
            sensib = sens_raw if (not math.isnan(sens_raw) and sens_raw > 0) else 1.25
            damping = float(crw[19])
            natfreq = float(crw[20])
            trig_thr = float(crw[21])
            detrig_thr = float(crw[22])
            alarm_thr = float(crw[23])
            calcoil = float(crw[24])
            rango_g = int(crw[25])
            sensor_gain = int(crw[26]) if int(crw[26]) > 0 else 1

            serie = matriz_datos[idx_dato].copy() if idx_dato < matriz_datos.shape[0] else np.array([], dtype=np.int32)

            canales_dict[num_ch] = InfoCanalEVT(
                numero_canal=num_ch,
                indice_dato=idx_dato,
                chan_id=ch_id,
                tipo_sensor=sensor_code,
                nombre_sensor=SENSORES_KINEMETRICS.get(sensor_code, f"Sensor({sensor_code})"),
                desplazamiento_n=n_disp,
                desplazamiento_e=e_disp,
                desplazamiento_u=u_disp,
                azimut=azimut,
                ganancia=ganancia,
                fullscale_v=fullscale,
                sensibilidad_vg=sensib,
                amortiguamiento=damping,
                frecuencia_natural_hz=natfreq,
                cal_coil=calcoil,
                rango_g=rango_g,
                sensor_gain=sensor_gain,
                max_peak_cuentas=max_pk,
                max_peak_muestra=max_pk_idx,
                min_peak_cuentas=min_pk,
                min_peak_muestra=min_pk_idx,
                media_cuentas=media_cnt,
                offset_adq_cuentas=offset_cnt,
                sensed_range=sensed_range,
                sensor_serial=sensor_serial,
                invertido=invertido,
                trigger_type=trig_type,
                iir_filter=iir_filt,
                sta_seg=sta_seg,
                lta_seg=lta_seg,
                sta_lta_ratio=sta_lta_ratio,
                sta_lta_percent=sta_lta_pct,
                trigger_threshold=trig_thr,
                detrigger_threshold=detrig_thr,
                alarm_threshold=alarm_thr,
                cuentas_crudas=serie,
            )

        fs_final = float(frecuencia_muestreo) if frecuencia_muestreo > 0 else (float(sps_hdr) if sps_hdr > 0 else 100.0)
        duracion_seg = (
            float(matriz_datos.shape[1]) / fs_final
            if fs_final > 0 and matriz_datos.size > 0
            else float(num_frames_leidos) / 10.0
        )

        return RegistroEVT(
            ruta_archivo=ruta.resolve(),
            version_header=version_str,
            instrumento=nombre_inst,
            codigo_instrumento=codigo_inst,
            numero_serie=serial_number,
            station_id=stnid,
            site_id=site_id,
            comentario=comentario,
            bits_ad=16 if bytes_muestra_final == 2 else bits_ad,
            bytes_muestra=bytes_muestra_final,
            canales_instalados=canales_inst,
            max_canales=max_canales,
            num_canales_grabados=len(canales_dict),
            canales_seleccionados=canales_sel,
            canales_disparados=canales_disparados,
            frecuencia_muestreo=fs_final,
            num_frames=num_frames_leidos if num_frames_leidos > 0 else num_frames_hdr,
            duracion_seg=duracion_seg,
            pre_evento_seg=pre_evento,
            post_evento_seg=post_evento,
            tiempo_minimo_seg=min_runtime,
            tiempo_inicio=tiempo_inicio,
            tiempo_disparo=tiempo_disparo,
            bateria_v=bateria_v,
            bateria_cargando=bat_cargando,
            temperatura_c=temperatura_c,
            latitud=latitud,
            longitud=longitud,
            elevacion_m=elevacion,
            gps_estado_texto=gps_texto,
            solo_cabecera=solo_cabecera,
            motor_lectura="kw_re",
            advertencias=advertencias,
            canales=canales_dict,
            endian=endian_s,
            checksum_header_tag=checksum_hdr_tag,
            checksum_header_calc=checksum_hdr_calc,
            checksum_header_ok=checksum_hdr_ok,
            sys_version=sys_ver,
            boot_version=boot_ver,
            app_version=app_ver,
            dsp_version=dsp_ver,
            restart_source=restart_src,
            clock_source=clock_source,
            gps_status_raw=gps_status_raw,
            gps_soh=gps_soh,
            gps_lock_fail_count=gps_lock_fail_count,
            gps_update_rtc_count=gps_update_rtc_count,
            acq_delay_ms=acq_delay_ms,
            gps_last_drift_ms=gps_last_drift,
            gps_last_turnon=gps_last_turnon,
            gps_last_update=gps_last_update,
            gps_last_lock=gps_last_lock,
            local_offset=local_offset,
            stream_flags=stream_flags,
            es_functional_test=es_ft,
            es_srt=es_srt,
            es_trigger_data=es_trig_data,
            nscans_hdr=nscans_hdr,
            trigger_bitmap=trigger_bitmap,
            user_codes=user_codes,
            min_battery_v=min_battery_v,
            apw_seg=apw_seg,
            votes_to_trigger=votes_to_trigger,
            votes_to_detrigger=votes_to_detrigger,
            filter_type=filter_type,
            auto_ft=auto_ft,
            frames_info=frames_info,
            cabecera_cruda=head_buff,
        )


def _leer_evt_obspy(ruta: Path) -> RegistroEVT:
    """Lector alternativo usando obspy.io.kinemetrics.evt.Evt (para comparación/ejercicio)."""
    from obspy.io.kinemetrics.evt import Evt

    ev = Evt()
    st = ev.read_file(str(ruta), apply_calib=False)
    hdr = ev.e_header
    canales_dict: Dict[int, InfoCanalEVT] = {}
    canales_sel: List[int] = []
    for i, tr in enumerate(st):
        num_ch = i + 1
        canales_sel.append(num_ch)
        km = dict(getattr(tr.stats, "kinemetrics_evt", {}))
        canales_dict[num_ch] = InfoCanalEVT(
            numero_canal=num_ch,
            indice_dato=i,
            chan_id=str(km.get("chan_id", f"Ch{num_ch}")),
            ganancia=int(km.get("chan_gain", 1)) or 1,
            fullscale_v=float(km.get("chan_fullscale", 2.5)) or 2.5,
            sensibilidad_vg=float(km.get("chan_sensitivity", 1.25)) or 1.25,
            amortiguamiento=float(km.get("chan_damping", 0.7)),
            frecuencia_natural_hz=float(km.get("chan_natfreq", 200.0)),
            cuentas_crudas=np.asarray(tr.data, dtype=np.int32),
        )
    fs = float(st[0].stats.sampling_rate) if len(st) else 100.0
    npts = int(st[0].stats.npts) if len(st) else 0
    return RegistroEVT(
        ruta_archivo=ruta.resolve(),
        instrumento=str(getattr(hdr, "instrument", "Etna")),
        numero_serie=int(getattr(hdr, "serialnumber", 0)),
        station_id=str(getattr(hdr, "stnid", "")),
        comentario=str(getattr(hdr, "comment", "")),
        bits_ad=int(getattr(hdr, "a2dbits", 24)),
        bytes_muestra=int(getattr(hdr, "samplebytes", 3)),
        num_canales_grabados=len(canales_dict),
        canales_seleccionados=canales_sel,
        canales_disparados=canales_sel,
        frecuencia_muestreo=fs,
        num_frames=int(getattr(hdr, "duration", 0)),
        duracion_seg=npts / fs if fs > 0 else 0.0,
        tiempo_inicio=hdr.starttime.datetime if hasattr(hdr, "starttime") else EPOCA_ALTUS,
        tiempo_disparo=hdr.triggertime.datetime if hasattr(hdr, "triggertime") else EPOCA_ALTUS,
        latitud=float(getattr(hdr, "latitude", 0.0)),
        longitud=float(getattr(hdr, "longitude", 0.0)),
        elevacion_m=float(getattr(hdr, "elevation", 0.0)),
        motor_lectura="obspy",
        canales=canales_dict,
    )


def _formatear_fecha_kw(dt: datetime) -> str:
    doy = dt.timetuple().tm_yday
    ms = dt.microsecond // 1000
    return f"{dt.month}/{dt.day}/{dt.year} ({doy}) {dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}.{ms:03d}"


def generar_texto_hdr(registro: RegistroEVT, prefijo: str = "KWPHF") -> str:
    """Genera cabecera .HDR compatible con KWPHF32.exe y KW2ASC32.exe -H."""
    ahora = datetime.now().strftime("%m/%d/%Y %H:%M")
    ch_sel_txt = "  ".join(str(c) for c in registro.canales_seleccionados)
    estado_bat = "charging" if registro.bateria_cargando else "discharging"

    lineas = [
        "",
        f"{prefijo}: {registro.ruta_archivo}   {ahora} ",
        f"Altus Header, Version. {registro.version_header},  S/N {registro.numero_serie}",
        f"{registro.instrumento}  Stn: {registro.station_id}  Site: {registro.site_id}",
        f" {registro.max_canales}  channel unit, {registro.num_canales_grabados} channel(s) selected:  {ch_sel_txt}",
        f" Channel(s) triggered:  {ch_sel_txt}",
        f"Comment: {registro.comentario}",
        "UserCodes:   0  0  0  0",
        "",
        f"Main battery: {registro.bateria_v:.2f}V, {estado_bat}, minimum alarm voltage: 12.0V",
        f"   {registro.bits_ad} bit A/D with group delay: 0 msec",
        f"Temperature:  {registro.temperatura_c:.1f} deg.C",
        "",
        f"Event Start Time: {_formatear_fecha_kw(registro.tiempo_inicio)}",
        f"Event Trigger Time: {_formatear_fecha_kw(registro.tiempo_disparo)}",
        "",
        f"Samples per second:  {int(round(registro.frecuencia_muestreo))}",
        f"Duration:  {registro.duracion_seg:.3f} seconds, {registro.num_frames} frames",
        f"Pre-event:  {registro.pre_evento_seg} seconds.",
        f"Post event:  {registro.post_evento_seg} seconds.",
        "",
        "User input or GPS averaged:",
        f"Instrument latitude: {registro.latitud:.6f} Degrees North",
        f"Instrument longitude: {registro.longitud:.6f} Degrees East",
        f"Instrument elevation: {int(round(registro.elevacion_m))} Meters relative sea level.",
        "",
    ]

    fs = registro.frecuencia_muestreo if registro.frecuencia_muestreo > 0 else 100.0
    chs = [registro.canales[c] for c in registro.canales_seleccionados if c in registro.canales]
    if chs:
        lineas.append("Ch" + "".join(f"{ch.numero_canal:20d}" for ch in chs))
        lineas.append(
            "  MaxPeak:"
            + "".join(
                f"{ch.max_peak_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):16.7f}V   "
                for ch in chs
            )
        )
        lineas.append("   at seconds:" + "".join(f"{ch.max_peak_muestra / fs:12.3f}    " for ch in chs))
        lineas.append(
            "  MinPeak:"
            + "".join(
                f"{ch.min_peak_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):16.7f}V   "
                for ch in chs
            )
        )
        lineas.append("   at seconds:" + "".join(f"{ch.min_peak_muestra / fs:12.3f}    " for ch in chs))
        lineas.append(
            "  Mean:   "
            + "".join(
                f"{ch.media_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):16.7f}V   "
                for ch in chs
            )
        )
        lineas.append(
            "  AcqOffset:"
            + "".join(
                f"{ch.offset_adq_cuentas * ch.factor_cuentas_a_voltios(registro.bits_ad):14.7f}V   "
                for ch in chs
            )
        )
        lineas.append("")
        lineas.append("Ch" + "".join(f"{ch.numero_canal:20d}" for ch in chs))
        lineas.append("  Chan ID:  " + "".join(f"{ch.chan_id + ',':>16s}    " for ch in chs))
        lineas.append("  Sensors:  " + "".join(f"{ch.nombre_sensor:>16s}    " for ch in chs))
        lineas.append("  Gain:     " + "".join(f"{ch.ganancia:14d}      " for ch in chs))
        lineas.append("  Fullscale " + "".join(f"{ch.fullscale_v:13.2f}V      " for ch in chs))
        lineas.append("  Sensitivity:" + "".join(f"{ch.sensibilidad_vg:11.4f}V/g    " for ch in chs))
        lineas.append("  Damping:  " + "".join(f"{ch.amortiguamiento:14.4f}      " for ch in chs))
        lineas.append("  NatFreq:  " + "".join(f"{ch.frecuencia_natural_hz:12.2f}Hz      " for ch in chs))
        lineas.append("")

    if registro.advertencias:
        lineas.append("Advertencias de lectura:")
        for adv in registro.advertencias:
            lineas.append(f"  - {adv}")
        lineas.append("")

    lineas.append(f"GPS Status: {registro.gps_estado_texto}")
    lineas.append(f"End Altus {registro.instrumento} Header S/N {registro.numero_serie}, {registro.ruta_archivo}")
    lineas.append("")
    return "\n".join(lineas)


def generar_texto_shd(registro: RegistroEVT, prefijo: str = "KW2ASC32") -> str:
    """Genera el archivo de cabecera corta (.SHD / .SHG)."""
    ahora = datetime.now().strftime("%m/%d/%Y %H:%M")
    lineas = [
        f"{prefijo}: {registro.ruta_archivo}   {ahora} ",
        f" Header Version {registro.version_header}   Serial number: {registro.numero_serie}",
        f" Station ID: {registro.station_id} Site: {registro.site_id}",
        f"  Channels: {registro.num_canales_grabados} Sampling rate: {int(round(registro.frecuencia_muestreo))}",
        f"   Pre-event:  {registro.pre_evento_seg} seconds.   Post-event: {registro.post_evento_seg} seconds.",
        f"Start time:  {_formatear_fecha_kw(registro.tiempo_inicio)}",
        f"Trigger time:  {_formatear_fecha_kw(registro.tiempo_disparo)}",
        f"Duration:  {registro.duracion_seg:.3f} seconds, {registro.num_frames} frames, {registro.num_muestras} scans.",
        "",
    ]
    for num_ch in registro.canales_seleccionados:
        if num_ch not in registro.canales:
            continue
        ch = registro.canales[num_ch]
        lineas.append(
            f"Channel {num_ch:2d} ({ch.chan_id}): Fullscale={ch.fullscale_v:.2f}V, "
            f"Sensitivity={ch.sensibilidad_vg:.4f}V/g, Gain={ch.ganancia}, "
            f"Damping={ch.amortiguamiento:.4f}, NatFreq={ch.frecuencia_natural_hz:.2f}Hz"
        )
    lineas.append("")
    return "\n".join(lineas)


def _codigo_canal_kw(num_ch: int) -> str:
    """Convierte canal 1..18 al código de extensión de KW2CNTS32: 1..9, a(10)..i(18)."""
    if 1 <= num_ch <= 9:
        return str(num_ch)
    if 10 <= num_ch <= 18:
        return chr(ord("a") + (num_ch - 10))
    return str(num_ch)


def exportar_kw2asc(
    ruta_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    generar_hdr: bool = True,
    generar_shd: bool = True,
    generar_canales: bool = True,
    motor: str = "kw_re",
) -> Dict[str, Path]:
    """Equivalente por ingeniería inversa de KW2ASC32.exe / KW2ASC.EXE."""
    reg = leer_evt(ruta_evt, motor=motor)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    stem = reg.ruta_archivo.stem
    generados: Dict[str, Path] = {}

    if generar_canales and not reg.solo_cabecera:
        for num_ch in reg.canales_seleccionados:
            ch = reg.canales[num_ch]
            voltios = ch.obtener_voltios(bits_ad=reg.bits_ad)
            archivo_ch = dir_out / f"{stem}.{num_ch:03d}"
            with archivo_ch.open("w", encoding="ascii", newline="\n") as fp:
                for val in voltios:
                    fp.write(f"{val:.9f}\n")
            generados[f"ch_{num_ch:03d}"] = archivo_ch

    if generar_hdr:
        archivo_hdr = dir_out / f"{stem}.HDR"
        archivo_hdr.write_text(generar_texto_hdr(reg, prefijo="KW2ASC32"), encoding="latin-1")
        generados["hdr"] = archivo_hdr

    if generar_shd:
        archivo_shd = dir_out / f"{stem}.SHD"
        archivo_shd.write_text(generar_texto_shd(reg, prefijo="KW2ASC32"), encoding="latin-1")
        generados["shd"] = archivo_shd

    return generados


def exportar_kw2cnts(
    ruta_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    en_gales: bool = True,
    generar_shg: bool = True,
    gravedad_gal: float = GRAVEDAD_KW_GAL,
    sumar_acq_offset: bool = False,
    motor: str = "kw_re",
) -> Dict[str, Path]:
    """Equivalente por ingeniería inversa de KW2CNTS32.exe / KW2CNTS.EXE."""
    reg = leer_evt(ruta_evt, motor=motor)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    stem = reg.ruta_archivo.stem
    generados: Dict[str, Path] = {}

    if not reg.solo_cabecera:
        for num_ch in reg.canales_seleccionados:
            ch = reg.canales[num_ch]
            cod = _codigo_canal_kw(num_ch)
            if en_gales:
                datos = ch.obtener_gales(
                    bits_ad=reg.bits_ad,
                    gravedad_gal=gravedad_gal,
                    sumar_acq_offset=sumar_acq_offset,
                )
                ext = f"{cod}g{cod}"
                archivo_ch = dir_out / f"{stem}.{ext}"
                with archivo_ch.open("w", encoding="ascii", newline="\n") as fp:
                    for val in datos:
                        fp.write(f"{val:13.5f}\n")
            else:
                datos = ch.cuentas_crudas
                ext = f"{cod}c{cod}"
                archivo_ch = dir_out / f"{stem}.{ext}"
                with archivo_ch.open("w", encoding="ascii", newline="\n") as fp:
                    for val in datos:
                        fp.write(f"{int(val):12d}\n")
            generados[f"ch_{ext}"] = archivo_ch

    if generar_shg:
        ext_sh = "SHG" if en_gales else "SHC"
        archivo_sh = dir_out / f"{stem}.{ext_sh}"
        archivo_sh.write_text(generar_texto_shd(reg, prefijo="KW2CNTS32"), encoding="latin-1")
        generados[ext_sh.lower()] = archivo_sh

    return generados


def exportar_kwphf(
    ruta_evt: str | Path,
    directorio_salida: Optional[str | Path] = None,
    motor: str = "kw_re",
) -> Path:
    """Equivalente por ingeniería inversa de KWPHF32.exe / KWPHF.EXE."""
    reg = leer_evt(ruta_evt, motor=motor)
    dir_out = Path(directorio_salida) if directorio_salida else reg.ruta_archivo.parent
    dir_out.mkdir(parents=True, exist_ok=True)
    archivo_hdr = dir_out / f"{reg.ruta_archivo.stem}.HDR"
    archivo_hdr.write_text(generar_texto_hdr(reg, prefijo="KWPHF"), encoding="latin-1")
    return archivo_hdr


# =============================================================================
# SOPORTE COMPLETO DE PARÁMETROS (.PAR) Y ESCRITURA DE .EVT (KWHDRS.H)
# =============================================================================

@dataclass
class ParametrosAltusPAR:
    """Representación estructurada de un archivo binario Kinemetrics .PAR (K2/Etna/MW)."""
    ruta_archivo: Optional[Path]
    es_18ch: bool = False
    endian: str = ">"
    con_tag: bool = True
    version_header: str = "1.30"
    instrumento: str = "Etna"
    codigo_instrumento: int = 9
    numero_serie: int = 0
    station_id: str = ""
    site_id: str = ""
    comentario: str = ""
    elevacion_m: int = 0
    latitud: float = 0.0
    longitud: float = 0.0
    user_codes: Tuple[int, int, int, int] = (0, 0, 0, 0)
    min_battery_v: float = 12.0
    block_buf_256: bool = False
    external_trigger: bool = False
    channel_bitmap: int = 0
    canales_seleccionados: List[int] = field(default_factory=list)
    sps: int = 200
    pre_evento_seg: int = 10
    post_evento_seg: int = 10
    min_runtime_seg: int = 0
    apw_seg: int = 0
    votes_to_trigger: int = 1
    votes_to_detrigger: int = 0
    auto_ft: bool = False
    filter_type: int = 0
    gps_turn_on_interval_min: int = 0
    gps_max_turn_on_min: int = 0
    gps_master_slave: int = 0
    local_offset: int = 0
    canales: Dict[int, InfoCanalEVT] = field(default_factory=dict)
    cabecera_cruda: bytes = b""


def leer_par(ruta_o_bytes: str | Path | bytes) -> ParametrosAltusPAR:
    """
    Lee un archivo binario .PAR de Altus (K2/Etna/Mt.Whitney/Makalu/QDR) o un
    buffer crudo de cabecera (2040 o 2736 B, con o sin TAG de 16 B).
    """
    ruta: Optional[Path] = None
    if isinstance(ruta_o_bytes, (bytes, bytearray)):
        raw = bytes(ruta_o_bytes)
    else:
        ruta = Path(ruta_o_bytes)
        if not ruta.is_file():
            raise FileNotFoundError(f"No se encontró el archivo PAR/EVT: {ruta}")
        raw = ruta.read_bytes()

    if len(raw) < 2040:
        raise ValueError(f"Archivo PAR demasiado pequeño ({len(raw)} bytes; mínimo 2040).")

    # Detectar si comienza con TAG de 16 B ('K', byteOrder 0/1) o directo con 'KMI'
    con_tag = False
    endian_b = b">"
    endian_s = ">"
    if raw[0:3] == b"KMI":
        head_len = 2736 if len(raw) >= 2736 and unpack("<H", raw[6:8])[0] == 2728 else 2040
        if unpack(">H", raw[6:8])[0] in (2032, 2728):
            endian_b, endian_s = b">", ">"
            head_len = 2736 if unpack(">H", raw[6:8])[0] == 2728 else 2040
        elif unpack("<H", raw[6:8])[0] in (2032, 2728):
            endian_b, endian_s = b"<", "<"
            head_len = 2736 if unpack("<H", raw[6:8])[0] == 2728 else 2040
        head_buff = raw[:head_len]
    else:
        con_tag = True
        _sync, orden = unpack(b"cB", raw[0:2])
        endian_b = b">" if orden == 1 else b"<"
        endian_s = ">" if orden == 1 else "<"
        tag_vals = unpack(endian_b + TAG_STRUCT, raw[0:16])
        head_len = int(tag_vals[5])
        if head_len not in (2040, 2736):
            raise ValueError(f"Longitud de cabecera PAR inválida en TAG: {head_len}")
        head_buff = raw[16 : 16 + head_len]
        if len(head_buff) < head_len:
            raise ValueError(f"Cabecera PAR truncada ({len(head_buff)}/{head_len} B).")

    es_18ch = len(head_buff) == 2736
    n_slots = 18 if es_18ch else 12

    fd = unpack(endian_b + STRUCT_FILE_DESC, head_buff[0x000:0x008])
    off_cro = 0x07C
    off_sro = off_cro + (n_slots * 36)
    off_mrw = off_sro + 32
    off_trw = off_mrw + 92
    off_crw = off_trw + 32
    off_srw = off_crw + (n_slots * 76)

    mrw = unpack(endian_b + STRUCT_MISC_RW, head_buff[off_mrw:off_trw])
    trw = unpack(endian_b + STRUCT_TIMING_RW, head_buff[off_trw:off_crw])
    srw = unpack(endian_b + STRUCT_STREAM_RW_HDR, head_buff[off_srw : off_srw + 48])

    codigo_inst = int(fd[1])
    ver_num = int(fd[2])
    ver_str = f"{ver_num / 100.0:.2f}" if ver_num > 0 else "1.30"
    ch_bmap = int(mrw[16])
    canales_sel = _bits_activos_18(ch_bmap & 0xFFFF, (ch_bmap >> 16) & 0x03, max_canales=n_slots)
    if not canales_sel and int(mrw[1]) > 0:
        canales_sel = list(range(1, min(int(mrw[1]), n_slots) + 1))

    canales_dict: Dict[int, InfoCanalEVT] = {}
    for idx0 in range(n_slots):
        crw = unpack(endian_b + STRUCT_CHAN_RW_1CH, head_buff[off_crw + idx0 * 76 : off_crw + (idx0 + 1) * 76])
        num_ch = idx0 + 1
        fs_raw = float(crw[17])
        fullscale = fs_raw if (not math.isnan(fs_raw) and 2.5 <= fs_raw <= 40.0) else 2.5
        sens_raw = float(crw[18])
        sensib = sens_raw if (not math.isnan(sens_raw) and sens_raw > 0) else 1.25
        sensor_code = int(crw[8])
        canales_dict[num_ch] = InfoCanalEVT(
            numero_canal=num_ch,
            indice_dato=idx0,
            chan_id=_decodificar_cadena_nula(crw[0]) or f"Ch{num_ch}",
            tipo_sensor=sensor_code,
            nombre_sensor=SENSORES_KINEMETRICS.get(sensor_code, f"Sensor({sensor_code})"),
            desplazamiento_n=int(crw[3]),
            desplazamiento_e=int(crw[4]),
            desplazamiento_u=int(crw[5]),
            azimut=int(crw[7]),
            ganancia=int(crw[10]) if int(crw[10]) > 0 else 1,
            fullscale_v=fullscale,
            sensibilidad_vg=sensib,
            amortiguamiento=float(crw[19]),
            frecuencia_natural_hz=float(crw[20]),
            cal_coil=float(crw[24]),
            rango_g=int(crw[25]),
            sensor_gain=int(crw[26]) if int(crw[26]) > 0 else 1,
            sensor_serial=(int(crw[2]) << 16) | int(crw[9]),
            invertido=bool(int(crw[1]) & 0x80),
            trigger_type=int(crw[11]),
            iir_filter=int(crw[12]),
            sta_seg=int(crw[13]) / 10.0 if int(crw[13]) > 0 else 1.0,
            lta_seg=float(crw[14]) if int(crw[14]) > 0 else 60.0,
            sta_lta_ratio=int(crw[15]) / 10.0 if int(crw[15]) > 0 else 4.0,
            sta_lta_percent=int(crw[16]) if int(crw[16]) > 0 else 40,
            trigger_threshold=float(crw[21]),
            detrigger_threshold=float(crw[22]),
            alarm_threshold=float(crw[23]),
        )

    return ParametrosAltusPAR(
        ruta_archivo=ruta.resolve() if ruta else None,
        es_18ch=es_18ch,
        endian=endian_s,
        con_tag=con_tag,
        version_header=ver_str,
        instrumento=INSTRUMENTOS_KINEMETRICS.get(codigo_inst, f"Altus({codigo_inst})"),
        codigo_instrumento=codigo_inst,
        numero_serie=int(mrw[0]),
        station_id=_decodificar_cadena_nula(mrw[2]),
        site_id=_decodificar_cadena_nula(mrw[18]),
        comentario=_decodificar_cadena_nula(mrw[3]),
        elevacion_m=int(mrw[4]),
        latitud=float(mrw[5]),
        longitud=float(mrw[6]),
        user_codes=(int(mrw[7]), int(mrw[8]), int(mrw[9]), int(mrw[10])),
        min_battery_v=int(mrw[12]) / 10.0 if int(mrw[12]) > 0 else 12.0,
        block_buf_256=bool(int(mrw[20])),
        external_trigger=bool(int(mrw[19])),
        channel_bitmap=ch_bmap,
        canales_seleccionados=canales_sel,
        sps=int(srw[6]) if int(srw[6]) > 0 else 200,
        pre_evento_seg=int(srw[8]),
        post_evento_seg=int(srw[9]),
        min_runtime_seg=int(srw[10]),
        apw_seg=int(srw[7]),
        votes_to_trigger=int(srw[11]),
        votes_to_detrigger=int(srw[12]),
        auto_ft=bool(int(srw[0]) & 0x02),
        filter_type=int(srw[14]),
        gps_turn_on_interval_min=int(trw[0]),
        gps_max_turn_on_min=int(trw[1]),
        gps_master_slave=int(trw[2]),
        local_offset=int(trw[3]),
        canales=canales_dict,
        cabecera_cruda=head_buff,
    )


def formatear_par_fpr(par: ParametrosAltusPAR) -> str:
    """Genera texto .FPR equivalente a KWPARD.EXE."""
    ahora = datetime.now().strftime("%m/%d/%Y %H:%M")
    ch_sel_txt = " ".join(str(c) for c in par.canales_seleccionados)
    buf_txt = "Fixed 256 bytes" if par.block_buf_256 else "Dynamic 256 - 2048 bytes"
    ft_txt = "Auto FT after event" if par.auto_ft else "No Auto FT after event"
    filt_txt = "Causal" if par.filter_type == 1 else "Regular (Non-causal)"
    nombre_src = str(par.ruta_archivo) if par.ruta_archivo else "<buffer .PAR>"

    lineas = [
        f"KWPARD: {nombre_src}   {ahora}",
        f"Altus Header, Version. {par.version_header},  S/N {par.numero_serie}",
        f"{par.instrumento}  Stn: {par.station_id}  Site: {par.site_id}",
        f" {len(par.canales_seleccionados)} channel(s) selected:  {ch_sel_txt}",
        f"Comment: {par.comentario}",
        f"UserCodes:  {par.user_codes[0]:3d} {par.user_codes[1]:3d} {par.user_codes[2]:3d} {par.user_codes[3]:3d}",
        "",
        f"Minimum alarm voltage: {par.min_battery_v:.1f}V",
        f"Block File Transfer Buffer: {buf_txt}",
        f"External Trigger: {'ON' if par.external_trigger else 'OFF'}",
        "",
        f"Samples per second:  {par.sps}",
        f"   {ft_txt}",
        f"   DSP Filter: {filt_txt}",
        f"Pre-event:  {par.pre_evento_seg} seconds.",
        f"Minimum runtime:  {par.min_runtime_seg} seconds.",
        f"Post event:  {par.post_evento_seg} seconds.",
        f"Array Propagation Window:  {par.apw_seg} seconds.",
        f"Votes to Trigger: {par.votes_to_trigger},  Votes to Detrigger: {par.votes_to_detrigger}",
        "",
        f"Instrument latitude:  {par.latitud:.6f} Degrees North",
        f"Instrument longitude: {par.longitud:.6f} Degrees East",
        f"Instrument elevation: {par.elevacion_m} Meters relative sea level",
        f"GPS Turn-On Interval: {par.gps_turn_on_interval_min} min,  Max Turn-On: {par.gps_max_turn_on_min} min,  LocalOffset: {par.local_offset}",
        "",
    ]

    chs_mostrar = par.canales_seleccionados or list(sorted(par.canales.keys()))[:3]
    for bloque_ini in range(0, len(chs_mostrar), 3):
        grupo = [par.canales[c] for c in chs_mostrar[bloque_ini : bloque_ini + 3] if c in par.canales]
        if not grupo:
            continue
        lineas.append("Ch" + "".join(f"{ch.numero_canal:20d}" for ch in grupo))
        lineas.append("  Chan ID:      " + "".join(f"{ch.chan_id:>16s}    " for ch in grupo))
        lineas.append("  Sensor:       " + "".join(f"{ch.nombre_sensor:>16s}    " for ch in grupo))
        lineas.append("  Gain:         " + "".join(f"{ch.ganancia:16d}    " for ch in grupo))
        lineas.append("  Fullscale:    " + "".join(f"{ch.fullscale_v:15.2f}V    " for ch in grupo))
        lineas.append("  Sensitivity:  " + "".join(f"{ch.sensibilidad_vg:13.4f}V/g    " for ch in grupo))
        lineas.append("  Damping:      " + "".join(f"{ch.amortiguamiento:16.4f}    " for ch in grupo))
        lineas.append("  NatFreq:      " + "".join(f"{ch.frecuencia_natural_hz:14.2f}Hz    " for ch in grupo))
        lineas.append(
            "  Trigger Type: "
            + "".join(f"{('STA/LTA' if ch.trigger_type == 1 else 'Threshold'):>16s}    " for ch in grupo)
        )
        lineas.append(
            "  IIR Filter:   "
            + "".join(f"{FILTROS_IIR_TRIGGER.get(ch.iir_filter, str(ch.iir_filter)):>16s}    " for ch in grupo)
        )
        lineas.append("  Trig Thresh:  " + "".join(f"{ch.trigger_threshold * 100.0:15.3f}%    " for ch in grupo))
        lineas.append("  Detrig Thresh:" + "".join(f"{ch.detrigger_threshold * 100.0:15.3f}%    " for ch in grupo))
        lineas.append("  STA / LTA (s):" + "".join(f"{ch.sta_seg:7.1f}/{ch.lta_seg:<7.0f}     " for ch in grupo))
        lineas.append("  STA/LTA Ratio:" + "".join(f"{ch.sta_lta_ratio:16.1f}    " for ch in grupo))
        lineas.append("")

    return "\n".join(lineas)


def escribir_par(par: ParametrosAltusPAR, ruta_salida: str | Path, incluir_tag: bool = True) -> Path:
    """
    Escribe un archivo binario .PAR actualizando los campos editables principales
    sobre `par.cabecera_cruda` (preservando intactos el resto de parámetros de módem/voters).
    """
    ruta = Path(ruta_salida)
    n_slots = 18 if par.es_18ch else 12
    esperado = 2736 if par.es_18ch else 2040
    endian_b = b">" if par.endian == ">" else b"<"

    if len(par.cabecera_cruda) == esperado:
        buf = bytearray(par.cabecera_cruda)
    else:
        buf = bytearray(esperado)
        buf[0:8] = pack(
            endian_b + STRUCT_FILE_DESC,
            b"KMI",
            int(par.codigo_instrumento) & 0xFF,
            int(round(float(par.version_header) * 100)),
            esperado - 8,
        )

    off_cro = 0x07C
    off_sro = off_cro + (n_slots * 36)
    off_mrw = off_sro + 32
    off_trw = off_mrw + 92
    off_crw = off_trw + 32
    off_srw = off_crw + (n_slots * 76)

    # Actualizar MISC_RW_PARMS preservando campos de Cutler
    mrw_old = list(unpack(endian_b + STRUCT_MISC_RW, bytes(buf[off_mrw:off_trw])))
    mrw_old[0] = int(par.numero_serie) & 0xFFFF
    mrw_old[1] = len(par.canales_seleccionados) or mrw_old[1]
    mrw_old[2] = par.station_id.encode("latin-1", errors="ignore")[:4].ljust(5, b"\x00")
    mrw_old[3] = par.comentario.encode("latin-1", errors="ignore")[:32].ljust(33, b"\x00")
    mrw_old[4] = int(par.elevacion_m)
    mrw_old[5] = float(par.latitud)
    mrw_old[6] = float(par.longitud)
    mrw_old[7], mrw_old[8], mrw_old[9], mrw_old[10] = [int(x) for x in par.user_codes]
    mrw_old[12] = int(round(par.min_battery_v * 10.0)) & 0xFF
    bmap = 0
    for c in par.canales_seleccionados:
        if 1 <= c <= n_slots:
            bmap |= 1 << (c - 1)
    if bmap:
        mrw_old[16] = bmap
    mrw_old[18] = par.site_id.encode("latin-1", errors="ignore")[:16].ljust(17, b"\x00")
    mrw_old[19] = 1 if par.external_trigger else 0
    mrw_old[20] = 1 if par.block_buf_256 else 0
    buf[off_mrw:off_trw] = pack(endian_b + STRUCT_MISC_RW, *mrw_old)

    # Actualizar TIMING_RW_PARMS
    trw_old = list(unpack(endian_b + STRUCT_TIMING_RW, bytes(buf[off_trw:off_crw])))
    trw_old[0] = int(par.gps_turn_on_interval_min) & 0xFF
    trw_old[1] = int(par.gps_max_turn_on_min) & 0xFF
    trw_old[2] = int(par.gps_master_slave) & 0xFF
    trw_old[3] = int(par.local_offset)
    buf[off_trw:off_crw] = pack(endian_b + STRUCT_TIMING_RW, *trw_old)

    # Actualizar STREAM_RW_PARMS header
    srw_old = list(unpack(endian_b + STRUCT_STREAM_RW_HDR, bytes(buf[off_srw : off_srw + 48])))
    srw_old[0] = (srw_old[0] | 0x02) if par.auto_ft else (srw_old[0] & ~0x02)
    srw_old[6] = int(par.sps) & 0xFFFF
    srw_old[7] = int(par.apw_seg) & 0xFFFF
    srw_old[8] = int(par.pre_evento_seg) & 0xFFFF
    srw_old[9] = int(par.post_evento_seg) & 0xFFFF
    srw_old[10] = int(par.min_runtime_seg) & 0xFFFF
    srw_old[11] = int(par.votes_to_trigger)
    srw_old[12] = int(par.votes_to_detrigger)
    srw_old[14] = int(par.filter_type) & 0xFF
    buf[off_srw : off_srw + 48] = pack(endian_b + STRUCT_STREAM_RW_HDR, *srw_old)

    # Actualizar CHANNEL_RW_PARMS
    for num_ch, ch in par.canales.items():
        idx0 = num_ch - 1
        if idx0 < 0 or idx0 >= n_slots:
            continue
        pos = off_crw + idx0 * 76
        crw_old = list(unpack(endian_b + STRUCT_CHAN_RW_1CH, bytes(buf[pos : pos + 76])))
        crw_old[0] = ch.chan_id.encode("latin-1", errors="ignore")[:4].ljust(5, b"\x00")
        crw_old[3] = int(ch.desplazamiento_n)
        crw_old[4] = int(ch.desplazamiento_e)
        crw_old[5] = int(ch.desplazamiento_u)
        crw_old[7] = int(ch.azimut)
        crw_old[8] = int(ch.tipo_sensor) & 0xFFFF
        crw_old[10] = int(ch.ganancia) & 0xFFFF
        crw_old[11] = int(ch.trigger_type) & 0xFF
        crw_old[12] = int(ch.iir_filter) & 0xFF
        crw_old[13] = int(round(ch.sta_seg * 10.0)) & 0xFF
        crw_old[14] = int(round(ch.lta_seg)) & 0xFF
        crw_old[15] = int(round(ch.sta_lta_ratio * 10.0)) & 0xFFFF
        crw_old[16] = int(ch.sta_lta_percent) & 0xFF
        crw_old[17] = float(ch.fullscale_v)
        crw_old[18] = float(ch.sensibilidad_vg)
        crw_old[19] = float(ch.amortiguamiento)
        crw_old[20] = float(ch.frecuencia_natural_hz)
        crw_old[21] = float(ch.trigger_threshold)
        crw_old[22] = float(ch.detrigger_threshold)
        crw_old[23] = float(ch.alarm_threshold)
        crw_old[24] = float(ch.cal_coil)
        crw_old[25] = int(ch.rango_g) & 0xFF
        crw_old[26] = int(ch.sensor_gain) & 0xFF
        buf[pos : pos + 76] = pack(endian_b + STRUCT_CHAN_RW_1CH, *crw_old)

    head_bytes = bytes(buf)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if incluir_tag:
        orden_b = 1 if par.endian == ">" else 0
        tag = pack(
            endian_b + TAG_STRUCT,
            b"K",
            orden_b,
            1,
            1,
            int(par.numero_serie) & 0xFFFFFFFF,
            esperado,
            0,
            1,
            calcular_checksum_tag(head_bytes),
        )
        ruta.write_bytes(tag + head_bytes)
    else:
        ruta.write_bytes(head_bytes)
    return ruta


def escribir_evt_desde_series(
    ruta_salida: str | Path,
    series_por_canal: Dict[int, np.ndarray],
    frecuencia_muestreo: int,
    tiempo_inicio: datetime,
    tiempo_disparo: Optional[datetime] = None,
    station_id: str = "RSA",
    site_id: str = "",
    comentario: str = "",
    numero_serie: int = 0,
    codigo_instrumento: int = 9,
    latitud: float = 0.0,
    longitud: float = 0.0,
    elevacion_m: int = 0,
    pre_evento_seg: int = 0,
    post_evento_seg: int = 0,
    metadatos_canales: Optional[Dict[int, Dict[str, Any]]] = None,
    bits_ad: int = 24,
) -> Path:
    """
    Construye un archivo binario Kinemetrics .EVT (12 canales, big-endian, versión 1.30)
    100% compatible con KW2ASC32.exe, ObsPy y kinemetrics_evt.leer_evt().
    Utilizado por ssa2evt.py (conversión SSA-1/SSA-2 -> Altus EVT) y pruebas.
    """
    ruta = Path(ruta_salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    endian_b = b">"
    canales_ord = sorted(series_por_canal.keys())
    if not canales_ord or len(canales_ord) > 12:
        raise ValueError("escribir_evt_desde_series requiere entre 1 y 12 canales.")

    n_ch = len(canales_ord)
    n_muestras = min(int(np.asarray(series_por_canal[c]).size) for c in canales_ord)
    fs = int(round(frecuencia_muestreo))
    scans_por_frame = max(1, fs // 10)
    bytes_muestra = 2 if bits_ad == 16 else 3
    frame_status_base = 0x40 if bytes_muestra == 2 else 0x80

    t_disp = tiempo_disparo or tiempo_inicio
    start_sec = max(0, int((tiempo_inicio - EPOCA_ALTUS).total_seconds()))
    start_ms = int(tiempo_inicio.microsecond // 1000)
    trig_sec = max(0, int((t_disp - EPOCA_ALTUS).total_seconds()))
    trig_ms = int(t_disp.microsecond // 1000)

    n_frames = (n_muestras + scans_por_frame - 1) // scans_por_frame
    chan_bitmap = 0
    for c in canales_ord:
        if 1 <= c <= 12:
            chan_bitmap |= 1 << (c - 1)

    # Construir cabecera K2 de 2040 bytes
    head = bytearray(2040)
    head[0x000:0x008] = pack(endian_b + STRUCT_FILE_DESC, b"KMI", codigo_instrumento & 0xFF, 130, 2032)
    head[0x008:0x038] = pack(
        endian_b + STRUCT_MISC_RO,
        bits_ad, bytes_muestra, 0,
        n_ch, 12, 100, 100, 100, 100,
        125, 0xFFFF, 0, 200, 0, 0, 0, 0, 0, 0, 0,
    )
    # CHANNEL_RO_PARMS (indexado consecutivamente por idx_dato)
    off_cro = 0x07C
    for idx_dato, num_ch in enumerate(canales_ord):
        arr = np.asarray(series_por_canal[num_ch][:n_muestras], dtype=np.int32)
        if arr.size > 0:
            max_idx = int(np.argmax(arr))
            min_idx = int(np.argmin(arr))
            max_pk = int(arr[max_idx])
            min_pk = int(arr[min_idx])
            media = int(round(float(np.mean(arr))))
        else:
            max_idx = min_idx = max_pk = min_pk = media = 0
        pos = off_cro + idx_dato * 36
        head[pos : pos + 36] = pack(
            endian_b + STRUCT_CHAN_RO_1CH,
            max_pk, max_idx, min_pk, min_idx, media, 0, 0, 0, 0,
        )

    # STREAM_RO_PARMS
    off_sro = off_cro + 12 * 36
    head[off_sro : off_sro + 32] = pack(
        endian_b + STRUCT_STREAM_RO,
        start_sec, trig_sec, n_frames, 0, 0, start_ms, trig_ms, n_muestras, chan_bitmap, 0,
    )

    # MISC_RW_PARMS
    off_mrw = off_sro + 32
    head[off_mrw : off_mrw + 92] = pack(
        endian_b + STRUCT_MISC_RW,
        numero_serie & 0xFFFF,
        n_ch,
        station_id.encode("latin-1", errors="ignore")[:4].ljust(5, b"\x00"),
        comentario.encode("latin-1", errors="ignore")[:32].ljust(33, b"\x00"),
        int(elevacion_m),
        float(latitud),
        float(longitud),
        0, 0, 0, 0,
        0, 120, 0, 1,
        0, chan_bitmap, 0,
        site_id.encode("latin-1", errors="ignore")[:16].ljust(17, b"\x00"),
        0, 0,
    )

    # CHANNEL_RW_PARMS (indexado por canal físico idx0 = num_ch - 1)
    off_crw = off_mrw + 92 + 32
    meta_map = metadatos_canales or {}
    for num_ch in canales_ord:
        idx0 = num_ch - 1
        meta = meta_map.get(num_ch, {})
        cid = str(meta.get("chan_id", f"Ch{num_ch}")).encode("latin-1", errors="ignore")[:4].ljust(5, b"\x00")
        pos = off_crw + idx0 * 76
        head[pos : pos + 76] = pack(
            endian_b + STRUCT_CHAN_RW_1CH,
            cid,
            idx0,
            0,
            int(meta.get("n", 0)),
            int(meta.get("e", 0)),
            int(meta.get("u", 0)),
            0,
            int(meta.get("azimut", 0)),
            int(meta.get("tipo_sensor", 3)),
            0,
            int(meta.get("ganancia", 1)),
            0, 1, 10, 60, 40, 40,
            float(meta.get("fullscale_v", 2.5)),
            float(meta.get("sensibilidad_vg", 1.25)),
            float(meta.get("amortiguamiento", 0.7)),
            float(meta.get("frecuencia_natural_hz", 50.0)),
            0.01, 0.005, 0.1,
            float(meta.get("cal_coil", 0.0)),
            int(meta.get("rango_g", 2)),
            int(meta.get("sensor_gain", 1)),
        )

    # STREAM_K2_RW_PARMS
    off_srw = off_crw + 12 * 76
    head[off_srw : off_srw + 48] = pack(
        endian_b + STRUCT_STREAM_RW_HDR,
        0, 0, 1, 0, -1,
        1, fs, 0, pre_evento_seg, post_evento_seg, 0,
        1, 0, 0, 0, 0, 0, 0, 0, 0, fs, 0, b"\x00" * 7, 0,
    )

    head_bytes = bytes(head)
    tag_hdr = pack(
        endian_b + TAG_STRUCT,
        b"K", 1, 1, 1, numero_serie & 0xFFFFFFFF, 2040, 0, 1, calcular_checksum_tag(head_bytes),
    )

    # Preparar matriz (n_muestras, n_ch)
    matriz = np.column_stack([np.asarray(series_por_canal[c][:n_muestras], dtype=np.int32) for c in canales_ord])

    with ruta.open("wb") as fp:
        fp.write(tag_hdr)
        fp.write(head_bytes)

        for idx_f in range(n_frames):
            ini = idx_f * scans_por_frame
            fin = min(n_muestras, ini + scans_por_frame)
            bloque = matriz[ini:fin]  # (scans_f, n_ch)
            scans_f = bloque.shape[0]
            if bytes_muestra == 2:
                dbuff = np.clip(bloque, -32768, 32767).astype(">i2").tobytes()
            else:
                vals = np.clip(bloque, -(1 << 23), (1 << 23) - 1).astype(np.int32).ravel()
                b0 = ((vals >> 16) & 0xFF).astype(np.uint8)
                b1 = ((vals >> 8) & 0xFF).astype(np.uint8)
                b2 = (vals & 0xFF).astype(np.uint8)
                dbuff = np.column_stack((b0, b1, b2)).tobytes()

            f_sec = start_sec + (idx_f // 10)
            seq_no = idx_f % 10
            frame_size = 32 + len(dbuff)
            fbuff = pack(
                endian_b + FRAME_STRUCT,
                3,                  # frameType = 3 (data)
                seq_no,
                0,
                frame_size,
                f_sec,
                chan_bitmap & 0xFFFF,
                fs & 0x0FFF,
                frame_status_base,
                0,
                0,
                0,
                b"\x00" * 13,
            )
            f_ck = (calcular_checksum_tag(fbuff) + calcular_checksum_tag(dbuff)) & 0xFFFF
            ftag = pack(
                endian_b + TAG_STRUCT,
                b"K", 1, 1, 2, numero_serie & 0xFFFFFFFF, 32, len(dbuff), 1, f_ck,
            )
            fp.write(ftag)
            fp.write(fbuff)
            fp.write(dbuff)

    return ruta
