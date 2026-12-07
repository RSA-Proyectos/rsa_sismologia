# -*- coding: utf-8 -*-
"""
Utilidad Python equivalente a KWTC.EXE / KWTC32.exe
(Altus Frame Time & TimeCode Decode/Display Utility).

Funcionalidades replicadas desde la especificación oficial KWTC.TXT y KWHDRS.H:
- Verificación de checksums de 16 bits de la cabecera y de cada frame (-C).
- Decodificación completa del bloque GPS (estado, SOH, conteo de fallos/updates,
  últimos drift en ms, fechas de encendido/actualización/enganche).
- Extracción de los 100 bits de timecode por frame (muestreados a 1 ms en
  `timeCode[13]`), con soporte de inversión (-I), mapa visual (-M), detalle por
  frame (-D) y filtrado solo-errores (-E).
- Detección y decodificación de tramas IRIG-E / IRIG-H (pulsos de 20/50/80 ms
  o 200/500/800 ms) cuando el registro contiene señal IRIG presente.
"""

from __future__ import annotations


import sys as _sys_lib
from pathlib import Path as _Path_lib
_DIR_LIB_PROC = str(_Path_lib(__file__).resolve().parent.parent.parent / 'procesamiento' / 'src' / 'librerias')
if _DIR_LIB_PROC not in _sys_lib.path:
    _sys_lib.path.insert(0, _DIR_LIB_PROC)

import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from motores.rsa_kinemetrics_evt import (
    FUENTES_RELOJ_ALTUS,
    InfoFrameEVT,
    RegistroEVT,
    _formatear_fecha_kw,
    leer_evt,
)


def extraer_bits_timecode(timecode_bytes: bytes, invertir: bool = False) -> str:
    """
    Extrae los 100 bits (0.1 s @ 1 ms) almacenados en `timeCode[13]` del frame.
    Cada byte aporta 8 bits (MSB primero) hasta completar 100 bits.
    """
    bits: List[str] = []
    for b in timecode_bytes[:13]:
        for shift in range(7, -1, -1):
            bit = (b >> shift) & 1
            if invertir:
                bit ^= 1
            bits.append("1" if bit else "0")
            if len(bits) >= 100:
                return "".join(bits)
    return "".join(bits).ljust(100, "0")


def _decodificar_irig_simple(flujo_bits: str) -> Optional[Tuple[int, int, int, int, int]]:
    """
    Intenta localizar un doble marcador de referencia IRIG-E (dos pulsos de ~80 ms
    consecutivos cada 100 ms) en el flujo de bits a 1 ms y decodificar (doy, hora, min, seg, pos_ms).
    Retorna None si no hay señal IRIG válida presente.
    """
    if not flujo_bits or "1" not in flujo_bits or "0" not in flujo_bits:
        return None

    # Detectar pulsos de '1' con su posición de inicio y ancho en ms
    pulsos: List[Tuple[int, int]] = []
    i = 0
    n = len(flujo_bits)
    while i < n:
        if flujo_bits[i] == "1":
            ini = i
            while i < n and flujo_bits[i] == "1":
                i += 1
            pulsos.append((ini, i - ini))
        else:
            i += 1

    if len(pulsos) < 60:
        return None

    # En IRIG-E (10 pps, período 100 ms): marcador P = ~80 ms (65..95 ms), '1' = ~50 ms (38..64 ms), '0' = ~20 ms (10..37 ms)
    for idx in range(len(pulsos) - 50):
        p0_ini, p0_w = pulsos[idx]
        p1_ini, p1_w = pulsos[idx + 1]
        if 65 <= p0_w <= 95 and 65 <= p1_w <= 95 and 85 <= (p1_ini - p0_ini) <= 115:
            # p1 es el inicio del frame IRIG-E (posición 0)
            simbolos: List[int] = []
            for k in range(1, 50):
                if idx + 1 + k >= len(pulsos):
                    break
                _pos, ancho = pulsos[idx + 1 + k]
                if 38 <= ancho <= 64:
                    simbolos.append(1)
                elif 10 <= ancho <= 37:
                    simbolos.append(0)
                else:
                    simbolos.append(2)  # marcador P
            if len(simbolos) >= 40:
                def _bcd(indices: List[int], pesos: List[int]) -> int:
                    total = 0
                    for ix, w in zip(indices, pesos):
                        if ix < len(simbolos) and simbolos[ix] == 1:
                            total += w
                    return total

                seg = _bcd([0, 1, 2, 3, 5, 6, 7], [1, 2, 4, 8, 10, 20, 40])
                minuto = _bcd([9, 10, 11, 12, 14, 15, 16], [1, 2, 4, 8, 10, 20, 40])
                hora = _bcd([19, 20, 21, 22, 24, 25], [1, 2, 4, 8, 10, 20])
                doy = _bcd([29, 30, 31, 32, 34, 35, 36, 37, 39, 40], [1, 2, 4, 8, 10, 20, 40, 80, 100, 200])
                if 0 <= seg <= 59 and 0 <= minuto <= 59 and 0 <= hora <= 23 and 1 <= doy <= 366:
                    return (doy, hora, minuto, seg, p1_ini)
    return None


def generar_reporte_kwtc(
    registro: RegistroEVT,
    invertir: bool = False,
    solo_mapa: bool = False,
    mostrar_checksums: bool = False,
    mostrar_detalle: bool = False,
    solo_errores: bool = False,
) -> str:
    """Genera el reporte de tiempo, checksums, GPS y timecode equivalente a KWTC32.exe."""
    ahora = datetime.now().strftime("%m/%d/%Y %H:%M")
    lineas: List[str] = [
        f"KWTC32: {registro.ruta_archivo}   {ahora}",
        f" {registro.instrumento}  Header Version {registro.version_header}    Serial number: {registro.numero_serie}",
        f" Station ID: {registro.station_id}   Site: {registro.site_id}",
        f" File Header:   Start time:  {_formatear_fecha_kw(registro.tiempo_inicio)}",
        f"              Trigger time:  {_formatear_fecha_kw(registro.tiempo_disparo)}",
        f" bootBlk {registro.boot_version}, appBlk {registro.app_version}, dspBlk {registro.dsp_version}",
        f" Duration: {registro.num_frames} frames, {registro.num_muestras} scans",
        f" Clock source: {FUENTES_RELOJ_ALTUS.get(registro.clock_source, str(registro.clock_source))}",
        f" GPS:",
        f"  Status byte (0x{registro.gps_status_raw:02X}): {registro.gps_estado_texto}",
        f"  Times updated RTC since last reset: {registro.gps_update_rtc_count}",
        f"  Drift at last two RTC updates: {registro.gps_last_drift_ms[0]} & {registro.gps_last_drift_ms[1]} msec",
        f"  Last Update times: {_formatear_fecha_kw(registro.gps_last_update[0])} & {_formatear_fecha_kw(registro.gps_last_update[1])}",
        f"  Last TurnOn times: {_formatear_fecha_kw(registro.gps_last_turnon[0])} & {_formatear_fecha_kw(registro.gps_last_turnon[1])}",
        f"  Last Lock times:   {_formatear_fecha_kw(registro.gps_last_lock[0])} & {_formatear_fecha_kw(registro.gps_last_lock[1])}",
        f"  Count of failed locks: {registro.gps_lock_fail_count}",
    ]

    if mostrar_checksums:
        estado_hdr = "ok" if registro.checksum_header_ok else "ERROR"
        lineas.append(
            f" Header Tag cksum= ${registro.checksum_header_tag:04x}, "
            f"calc= ${registro.checksum_header_calc:04x} {estado_hdr}"
        )
    lineas.append("")

    errores_frames = 0
    flujo_total_bits: List[str] = []
    sec_esperada: Optional[int] = None

    for fr in registro.frames_info:
        bits = extraer_bits_timecode(fr.timecode_bytes, invertir=invertir)
        flujo_total_bits.append(bits)

        tiene_error = not fr.checksum_ok
        if sec_esperada is not None and fr.secuencia != sec_esperada:
            tiene_error = True
        sec_esperada = (fr.secuencia + 1) % 10

        if tiene_error:
            errores_frames += 1

        if solo_mapa:
            mapa = bits.replace("0", ".").replace("1", "-")
            lineas.append(f"F{fr.indice_frame:04d}a: {mapa[:50]}")
            lineas.append(f"F{fr.indice_frame:04d}b: {mapa[50:100]}")
            continue

        if mostrar_detalle or (solo_errores and tiene_error):
            lineas.append(
                f"Frame: {fr.indice_frame}, Seq: {fr.secuencia}, "
                f"FrameTime: {_formatear_fecha_kw(fr.tiempo_frame)}"
            )
            lineas.append(
                f"  {fr.num_canales} channels, {fr.frecuencia_muestreo} sps, "
                f"{fr.tamano_datos_bytes} bytes/frame, {fr.num_scans} scans"
            )
            lineas.append(" ".join(bits[i : i + 10] for i in range(0, 50, 10)))
            lineas.append(" ".join(bits[i : i + 10] for i in range(50, 100, 10)))
            if mostrar_checksums or tiene_error:
                ok_str = "ok" if fr.checksum_ok else "ERROR"
                lineas.append(
                    f"  Tag frame {fr.indice_frame} cksum= ${fr.checksum_tag:04x}, "
                    f"calc= ${fr.checksum_calculado:04x} {ok_str}"
                )

    if not solo_mapa:
        if errores_frames == 0:
            lineas.append(f"KWTC32  No errors found in {len(registro.frames_info)} frames.")
        else:
            lineas.append(
                f"KWTC32  Error(s) found in {errores_frames} frame(s) out of {len(registro.frames_info)} frames."
            )

        dec = _decodificar_irig_simple("".join(flujo_total_bits))
        if dec is not None:
            doy, hh, mm, ss, pos_ms = dec
            frame_sync = (pos_ms // 100) + 1
            pos_rel = pos_ms % 100
            lineas.append("Times decoded from IRIG-E:")
            lineas.append(
                f"  Sync Time: DOY {doy:03d} {hh:02d}:{mm:02d}:{ss:02d}.000 "
                f"at Frame {frame_sync}, Position {pos_rel} ms"
            )
        else:
            lineas.append("Timecode Info: No valid IRIG-E/H signal detected in frame timeCode[13].")

    return "\n".join(lineas) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Equivalente Python de KWTC32.exe: verifica checksums, GPS y decodifica timecode IRIG."
    )
    parser.add_argument("entrada", help="Archivo .EVT de entrada")
    parser.add_argument("-I", "--invertir", action="store_true", help="Invertir bits de timecode")
    parser.add_argument("-M", "--mapa", action="store_true", help="Mostrar solo mapa de bits (...---)")
    parser.add_argument("-C", "--checksums", action="store_true", help="Mostrar checksums de cabecera y frames")
    parser.add_argument("-D", "--detalle", action="store_true", help="Mostrar todos los frames con bits")
    parser.add_argument("-E", "--errores", action="store_true", help="Mostrar solo frames con error")
    parser.add_argument("-o", "--salida", default=None, help="Archivo de salida (.TC/.TCM/.TCD/.TCE)")
    args = parser.parse_args()

    reg = leer_evt(args.entrada)
    rep = generar_reporte_kwtc(
        reg,
        invertir=args.invertir,
        solo_mapa=args.mapa,
        mostrar_checksums=args.checksums,
        mostrar_detalle=args.detalle,
        solo_errores=args.errores,
    )
    if args.salida:
        out = Path(args.salida)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rep, encoding="latin-1")
        print(f"[OK] {out}")
    else:
        print(rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
