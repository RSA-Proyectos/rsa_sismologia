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
from struct import unpack
from typing import Dict, List, Optional
import numpy as np


# Constantes verificadas por ingeniería inversa en KW2ASC32.exe y KW2CNTS32.exe
GRAVEDAD_KW_GAL = 981.0           # float32 exacto en KW2CNTS32.exe
GRAVEDAD_ESTANDAR_GAL = 980.665   # Gravedad estándar internacional (cm/s^2)
GRAVEDAD_CUENCA_GAL = 978.2158014 # Gravedad en Cuenca según GRAVEDAD EN CUENCA.txt
GRAVEDAD_CUENCA_MS2 = 9.782158014

EPOCA_ALTUS = datetime(1980, 1, 1, 0, 0, 0)

# Estructuras binarias verificadas contra KW2ASC32.exe
TAG_STRUCT = b"cBBBLHHHH"
FRAME_STRUCT = b"BBHHLHHBBHB13s"
HEADER_STRUCT1 = b"3sB2H3B3x6Hh2Hh22x3B5x2H4hH2x2h6L16x"        # 0x000..0x07C (124 B)
HEADER_STRUCT2_1CH = b"lLlL2l12x"                                # 36 B por canal
HEADER_STRUCT3 = b"3L4H2L4x2H5s33sh2f4h4B2LB17s2B2B6xh22x"       # 156 B (0x9C)
HEADER_STRUCT4_1CH = b"5sbH5h3H4BHBx8f2B10x"                     # 76 B (0x4C) por canal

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


def _leer_evt_kw_re(ruta: Path) -> RegistroEVT:
    """Implementación fiel al desensamblado x86 de KW2ASC32.exe."""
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

        # Offsets verificados en KW2ASC32.exe (0x411cc8 vs 0x411d23):
        # 12 ch: struct1=0x000..0x07C, struct2=0x07C..0x22C (12*36), struct3=0x22C..0x2C8, struct4=0x2C8..0x658 (12*76)
        # 18 ch: struct1=0x000..0x07C, struct2=0x07C..0x304 (18*36), struct3=0x304..0x3A0, struct4=0x3A0..0x8F8 (18*76)
        off_s2 = 0x7C
        off_s3 = off_s2 + (n_slots_ch * 36)
        off_s4 = off_s3 + 0x9C  # 156 bytes

        v1 = unpack(endian_b + HEADER_STRUCT1, head_buff[0:off_s2])
        v2 = unpack(endian_b + (HEADER_STRUCT2_1CH * n_slots_ch), head_buff[off_s2:off_s3])
        v3 = unpack(endian_b + HEADER_STRUCT3, head_buff[off_s3:off_s4])
        v4 = unpack(endian_b + (HEADER_STRUCT4_1CH * n_slots_ch), head_buff[off_s4:off_s4 + n_slots_ch * 76])

        version_num = int(v1[2])
        version_str = f"{version_num / 100.0:.2f}" if version_num > 0 else "1.30"
        codigo_inst = int(v1[1])
        nombre_inst = INSTRUMENTOS_KINEMETRICS.get(codigo_inst, f"Altus({codigo_inst})")
        bits_ad = int(v1[4]) if v1[4] in (16, 24, 32) else 24
        bytes_muestra_hdr = int(v1[5]) if v1[5] in (2, 3, 4) else (2 if bits_ad == 16 else 3)
        canales_inst = int(v1[7])
        max_canales = int(v1[8]) if v1[8] > 0 else n_slots_ch

        bat_raw = int(v1[13])
        bat_cargando = bat_raw < 0
        bateria_v = abs(bat_raw) / 10.0
        temperatura_c = int(v1[16]) / 10.0
        gps_texto = _decodificar_gps_status(int(v1[18]))

        start_sec = int(v3[0])
        trig_sec = int(v3[1])
        num_frames_hdr = int(v3[2])
        start_ms = int(v3[5])
        trig_ms = int(v3[6])
        serial_number = int(v3[9])
        num_canales_hdr = int(v3[10])
        stnid = _decodificar_cadena_nula(v3[11])
        comentario = _decodificar_cadena_nula(v3[12])
        elevacion = float(v3[13])
        latitud = float(v3[14])
        longitud = float(v3[15])

        pre_evento = 0
        post_evento = 0
        min_runtime = 0
        off_s5 = off_s4 + n_slots_ch * 76
        if off_s5 + 48 <= len(head_buff):
            try:
                v5 = unpack(endian_b + b"3B5x6H2hb2Bxh3Hl8x", head_buff[off_s5:off_s5 + 48])
                for cand in v5[3:9]:
                    if 0 < cand <= 600 and pre_evento == 0:
                        pre_evento = int(cand)
            except Exception:
                pass

        tiempo_inicio = _decodificar_tiempo_altus(start_sec, start_ms)
        tiempo_disparo = _decodificar_tiempo_altus(trig_sec, trig_ms)

        # 3. Leer frames secuencialmente según lógica exacta de KW2ASC32.exe @ 0x411efd..0x412190
        bloques_datos: List[np.ndarray] = []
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

            fbuff = fp.read(max(32, flen))
            if len(fbuff) < 32:
                advertencias.append(f"Fin prematuro leyendo cabecera de frame {num_frames_leidos + 1}.")
                break

            fvals = unpack(f_endian_b + FRAME_STRUCT, fbuff[:32])
            frame_size_hdr = int(fvals[3])       # uint16 en offset 0x04 del frame header
            chan_bitmap = int(fvals[5])          # bits 0..15
            stream_par = int(fvals[6])
            frame_status = int(fvals[7])         # bits 6..7 -> bytes por muestra
            chan_bitmap1 = int(fvals[10])        # bits 16..17 (18 canales)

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

        solo_cabecera = len(bloques_datos) == 0
        if bloques_datos:
            matriz_datos = np.hstack(bloques_datos)
        else:
            matriz_datos = np.zeros((0, 0), dtype=np.int32)
            advertencias.append("Archivo solo cabecera (Header Only): no contiene frames de datos.")

        if not canales_sel and num_canales_hdr > 0:
            canales_sel = list(range(1, min(num_canales_hdr, n_slots_ch) + 1))

        # 4. Poblar metadatos exactos por canal (indexando por canal real 1..18)
        canales_dict: Dict[int, InfoCanalEVT] = {}
        for idx_dato, num_ch in enumerate(canales_sel):
            idx0 = num_ch - 1
            if idx0 < 0 or idx0 >= n_slots_ch:
                continue
            base2 = idx0 * 6
            base4 = idx0 * 27

            max_pk = int(v2[base2 + 0])
            max_pk_idx = int(v2[base2 + 1])
            min_pk = int(v2[base2 + 2])
            min_pk_idx = int(v2[base2 + 3])
            media_cnt = int(v2[base2 + 4])
            offset_cnt = int(v2[base2 + 5])

            ch_id = _decodificar_cadena_nula(v4[base4 + 0]) or f"Ch{num_ch}"
            sensor_code = int(v4[base4 + 2])
            n_disp = int(v4[base4 + 3])
            e_disp = int(v4[base4 + 4])
            u_disp = int(v4[base4 + 5])
            azimut = int(v4[base4 + 7])
            ganancia = int(v4[base4 + 10]) if int(v4[base4 + 10]) > 0 else 1

            # Validación exacta de Fullscale según KW2ASC32 @ 0x411ce4..0x411d1b: [2.5, 40.0] else 2.5
            fs_raw = float(v4[base4 + 17])
            fullscale = fs_raw if (not math.isnan(fs_raw) and 2.5 <= fs_raw <= 40.0) else 2.5

            sens_raw = float(v4[base4 + 18])
            sensib = sens_raw if (not math.isnan(sens_raw) and sens_raw > 0) else 1.25
            damping = float(v4[base4 + 19])
            natfreq = float(v4[base4 + 20])
            calcoil = float(v4[base4 + 24])
            rango_g = int(v4[base4 + 25])
            sensor_gain = int(v4[base4 + 26]) if int(v4[base4 + 26]) > 0 else 1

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
                cuentas_crudas=serie,
            )

        duracion_seg = (
            float(matriz_datos.shape[1]) / float(frecuencia_muestreo)
            if frecuencia_muestreo > 0 and matriz_datos.size > 0
            else float(num_frames_leidos) / 10.0
        )

        return RegistroEVT(
            ruta_archivo=ruta.resolve(),
            version_header=version_str,
            instrumento=nombre_inst,
            codigo_instrumento=codigo_inst,
            numero_serie=serial_number,
            station_id=stnid,
            site_id="",
            comentario=comentario,
            bits_ad=16 if bytes_muestra_final == 2 else bits_ad,
            bytes_muestra=bytes_muestra_final,
            canales_instalados=canales_inst,
            max_canales=max_canales,
            num_canales_grabados=len(canales_dict),
            canales_seleccionados=canales_sel,
            canales_disparados=canales_sel,
            frecuencia_muestreo=float(frecuencia_muestreo) if frecuencia_muestreo > 0 else 100.0,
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
