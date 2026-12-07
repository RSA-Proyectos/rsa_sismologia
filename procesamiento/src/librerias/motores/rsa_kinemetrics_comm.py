# -*- coding: utf-8 -*-
"""
Motor de comunicaciones Kinemetrics Altus (Etna / K2 / Mt. Whitney / Makalu / QDR)
en Python puro para Windows 11 — reemplazo moderno de QuickTalk (QTWIN).

Basado en:
- Doc 302219 Rev P (Altus Monitor Mode Communications, `302219p.pdf`).
- Fuentes C oficiales `QTPKT.H`, `SUBPACK.C`, `KMICOMM.C` y `KWHDRS.H` (`302217-046.zip`).

Soporta:
1. Transporte RS-232 / USB-Serial (`pyserial`), TCP/IP (Serial-to-Ethernet) y
   un Simulador Altus offline integrado para pruebas sin equipo físico.
2. Monitor Mode (`*`, `EDIT>`, `DG>`): comandos interactivos, `STATUS`, `DIR`,
   `SUMMARY`, `TIME`, `AQ ON/OFF`, `AQ DVM`, `AQ FT`, `AQ SRT`, y transferencia
   de archivos XMODEM-CRC / XMODEM-1K (`TX` / `RX`).
3. Block Mode binario (`PKC_*` / `PKR_*` con framing `0xC0`, escape `0x5C`,
   `PACKET_HDR` big-endian y checksum de 16 bits): estado, descarga/carga de
   parámetros `.PAR`, listado de archivos, descarga de `.EVT` y reloj.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
import socket
from struct import pack, unpack
import time
from typing import Callable, Dict, List, Optional, Tuple

from motores.rsa_kinemetrics_evt import (
    EPOCA_ALTUS,
    FUENTES_RELOJ_ALTUS,
    ParametrosAltusPAR,
    calcular_checksum_tag,
    escribir_par,
    leer_par,
)

try:
    import serial
    import serial.tools.list_ports
except ImportError:  # pragma: no cover
    serial = None


# =============================================================================
# CONSTANTES DE PROTOCOLO (QTPKT.H / SUBPACK.C / XMODEM)
# =============================================================================

# Block Mode framing (SUBPACK.C líneas 104-118)
PKT_FRAME = 0xC0
PKT_ESC = 0x5C
PKT_END_EQUIV = 0xDD
PKT_ESC_EQUIV = 0xDC

# Opcodes de comandos (QTPKT.H)
PKC_MSG = 0x00
PKC_GETPARMS = 0x01
PKC_SETPARMS = 0x02
PKC_GETSTATUS = 0x03
PKC_GETDIR = 0x04
PKC_GETFILE = 0x05
PKC_DELETEFILE = 0x06
PKC_PING = 0x08
PKC_ACQSTART = 0x0A
PKC_ACQSTOP = 0x0B
PKC_OPENDIR = 0x0C
PKC_CLOSEDIR = 0x0D
PKC_OPENFILE = 0x0E
PKC_CLOSEFILE = 0x0F
PKC_FT = 0x15
PKC_TRIGGER = 0x18
PKC_DETRIGGER = 0x19
PKC_TIME = 0x1A
PKC_GETEVENTSUMMARY = 0x1B
PKC_EXTSTATUS = 0x1E

# Opcodes de respuestas (QTPKT.H)
PKR_ACK = 0x80
PKR_PARMS = 0x81
PKR_STATUS = 0x83
PKR_DIR = 0x84
PKR_FILE = 0x85
PKR_EXTSTATUS = 0x86
PKR_PING = 0x88
PKR_EVENT_SUMMARY = 0x9B

# XMODEM-CRC / XMODEM-1K
XM_SOH = 0x01
XM_STX = 0x02
XM_EOT = 0x04
XM_ACK = 0x06
XM_NAK = 0x15
XM_CAN = 0x18
XM_CRC_C = ord("C")


# =============================================================================
# MODELOS DE ESTADO
# =============================================================================

@dataclass
class EstadoEquipoAltus:
    """Decodificación de `struct STATUS_INFO` (KWHDRS.H) + estado extendido."""
    tiempo_sistema: datetime = field(default_factory=lambda: EPOCA_ALTUS)
    numero_serie: int = 0
    num_eventos: int = 0
    errores_grabacion: int = 0
    adquisicion_activa: bool = False
    disparo_stream: bool = False
    disparo_externo: bool = False
    alarma_activa: bool = False
    bateria_v: float = 0.0
    bateria_cargando: bool = False
    hardware_ok: bool = True
    disco_a_libre: str = "N/A"
    disco_b_libre: str = "N/A"
    station_id: str = ""
    fuente_reloj: str = "Unknown"
    temperatura_c: Optional[float] = None
    gps_latitud: Optional[float] = None
    gps_longitud: Optional[float] = None
    gps_altitud_m: Optional[int] = None


@dataclass
class EntradaDirectorioAltus:
    """Entrada de archivo reportada por el equipo Altus."""
    nombre: str
    tamano_bytes: int = 0
    fecha_texto: str = ""
    unidad: str = "A:"


# =============================================================================
# UTILIDADES CRC-16, FRAMING BLOCK MODE Y PUERTOS COM
# =============================================================================

def listar_puertos_seriales() -> List[Tuple[str, str]]:
    """Retorna lista de `(puerto, descripcion)` disponibles en Windows."""
    if serial is None:
        return []
    resultado: List[Tuple[str, str]] = []
    for p in serial.tools.list_ports.comports():
        resultado.append((p.device, p.description or p.device))
    return sorted(resultado, key=lambda x: x[0])


def calcular_crc16_ccitt(datos: bytes) -> int:
    """CRC-16/XMODEM (polinomio 0x1021, valor inicial 0x0000)."""
    crc = 0
    for b in datos:
        crc ^= b << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def empaquetar_block_mode(
    tipo: int,
    seq_no: int,
    payload: bytes = b"",
    source: int = 1,
    destination: int = 0,
) -> bytes:
    """
    Construye una trama binaria Altus Block Mode según SUBPACK.C (`assypacket` + `spc`):
      [0xC0] + escape(PACKET_HDR(8B) + payload + checksum(2B)) + [0xC0]
    """
    hdr = pack(">BBHHH", tipo & 0xFF, seq_no & 0xFF, source & 0xFFFF, destination & 0xFFFF, len(payload))
    cuerpo = hdr + payload
    cksum = calcular_checksum_tag(cuerpo)
    crudo = cuerpo + pack(">H", cksum)

    salida = bytearray([PKT_FRAME])
    for b in crudo:
        if b == PKT_FRAME:
            salida.append(PKT_ESC)
            salida.append(PKT_END_EQUIV)
        elif b == PKT_ESC:
            salida.append(PKT_ESC)
            salida.append(PKT_ESC_EQUIV)
        else:
            salida.append(b)
    salida.append(PKT_FRAME)
    return bytes(salida)


def desempaquetar_block_mode(trama: bytes) -> Tuple[int, int, int, int, bytes]:
    """
    Decodifica una trama Altus Block Mode y valida su checksum de 16 bits.
    Retorna `(typeCode, seqNo, source, destination, payload)`.
    """
    datos = trama.strip(bytes([PKT_FRAME]))
    if not datos:
        raise ValueError("Trama Block Mode vacía.")

    crudo = bytearray()
    i = 0
    n = len(datos)
    while i < n:
        b = datos[i]
        if b == PKT_ESC:
            if i + 1 >= n:
                raise ValueError("Secuencia de escape incompleta en trama Block Mode.")
            nxt = datos[i + 1]
            if nxt == PKT_END_EQUIV:
                crudo.append(PKT_FRAME)
            elif nxt == PKT_ESC_EQUIV:
                crudo.append(PKT_ESC)
            else:
                crudo.append(nxt)
            i += 2
        else:
            crudo.append(b)
            i += 1

    if len(crudo) < 10:
        raise ValueError(f"Trama Block Mode demasiado corta ({len(crudo)} bytes).")

    cuerpo = bytes(crudo[:-2])
    cksum_rx = unpack(">H", bytes(crudo[-2:]))[0]
    cksum_calc = calcular_checksum_tag(cuerpo)
    if cksum_rx != cksum_calc:
        raise ValueError(f"Checksum Block Mode inválido: rx=0x{cksum_rx:04X}, calc=0x{cksum_calc:04X}.")

    tipo, seq_no, src, dst, dlen = unpack(">BBHHH", cuerpo[:8])
    payload = cuerpo[8 : 8 + dlen]
    return tipo, seq_no, src, dst, payload


def _decodificar_espacio_disco(word: int) -> str:
    if word & (1 << 10):
        return "No listo"
    valor = word & 0x03FF
    if word & (1 << 13):
        return f"{valor} GB"
    if word & (1 << 12):
        return f"{valor} MB"
    if word & (1 << 11):
        return f"{valor} KB"
    return f"{valor} B"


def decodificar_status_info(payload: bytes) -> EstadoEquipoAltus:
    """Decodifica `struct STATUS_INFO` (24 bytes, KWHDRS.H)."""
    if len(payload) < 24:
        raise ValueError(f"Payload STATUS_INFO incompleto ({len(payload)} < 24 B).")
    sys_sec, sn, evs, errs, trig, bat, hw, drv0, drv1, stn_raw, clk = unpack(">LHHHHBBHH5sB", payload[:24])
    t_sys = EPOCA_ALTUS + timedelta(seconds=int(sys_sec)) if 0 <= sys_sec < 3_000_000_000 else EPOCA_ALTUS
    stn = stn_raw.split(b"\x00", 1)[0].decode("latin-1", errors="replace").strip()
    return EstadoEquipoAltus(
        tiempo_sistema=t_sys,
        numero_serie=int(sn),
        num_eventos=int(evs),
        errores_grabacion=int(errs),
        adquisicion_activa=bool(trig & 0x01),
        disparo_stream=bool(trig & 0x02),
        alarma_activa=bool(trig & 0x08),
        disparo_externo=bool(trig & 0x10),
        bateria_v=0.0 if bat == 0 else bat / 10.0,
        bateria_cargando=(bat == 0),
        hardware_ok=(hw == 0),
        disco_a_libre=_decodificar_espacio_disco(drv0),
        disco_b_libre=_decodificar_espacio_disco(drv1),
        station_id=stn,
        fuente_reloj=FUENTES_RELOJ_ALTUS.get(int(clk), f"Code({clk})"),
    )


# =============================================================================
# CAPA DE TRANSPORTE (SERIAL, TCP/IP Y SIMULADOR ALTUS OFFLINE)
# =============================================================================

class TransporteBase:
    """Interfaz común de comunicación de bajo nivel."""
    def abrir(self) -> None:
        raise NotImplementedError

    def cerrar(self) -> None:
        raise NotImplementedError

    def esta_abierto(self) -> bool:
        raise NotImplementedError

    def escribir(self, datos: bytes) -> int:
        raise NotImplementedError

    def leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes:
        raise NotImplementedError

    def limpiar_buffers(self) -> None:
        pass


class TransporteSerial(TransporteBase):
    """Transporte RS-232 / USB-Serial mediante pyserial."""
    def __init__(self, puerto: str, baudios: int = 19200, timeout_s: float = 1.5, rtscts: bool = False):
        self.puerto = puerto
        self.baudios = int(baudios)
        self.timeout_s = float(timeout_s)
        self.rtscts = bool(rtscts)
        self._ser = None

    def abrir(self) -> None:
        if serial is None:
            raise RuntimeError("La librería 'pyserial' no está instalada en este entorno Python.")
        self._ser = serial.Serial(
            port=self.puerto,
            baudrate=self.baudios,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=self.timeout_s,
            rtscts=self.rtscts,
        )

    def cerrar(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            finally:
                self._ser = None

    def esta_abierto(self) -> bool:
        return bool(self._ser is not None and self._ser.is_open)

    def escribir(self, datos: bytes) -> int:
        if not self.esta_abierto():
            raise RuntimeError("Puerto serial cerrado.")
        return int(self._ser.write(datos))

    def leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes:
        if not self.esta_abierto():
            return b""
        self._ser.timeout = timeout_s
        return bytes(self._ser.read(nbytes))

    def limpiar_buffers(self) -> None:
        if self.esta_abierto():
            self._ser.reset_input_buffer()
            self._ser.reset_output_buffer()


class TransporteTCP(TransporteBase):
    """Transporte TCP/IP para servidores Serial-a-Ethernet (Moxa/Lantronix/Digi)."""
    def __init__(self, host: str, puerto: int = 4001, timeout_s: float = 2.0):
        self.host = host
        self.puerto = int(puerto)
        self.timeout_s = float(timeout_s)
        self._sock: Optional[socket.socket] = None

    def abrir(self) -> None:
        self._sock = socket.create_connection((self.host, self.puerto), timeout=self.timeout_s)
        self._sock.settimeout(self.timeout_s)

    def cerrar(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def esta_abierto(self) -> bool:
        return self._sock is not None

    def escribir(self, datos: bytes) -> int:
        if self._sock is None:
            raise RuntimeError("Socket TCP cerrado.")
        self._sock.sendall(datos)
        return len(datos)

    def leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes:
        if self._sock is None:
            return b""
        self._sock.settimeout(timeout_s)
        try:
            return self._sock.recv(nbytes)
        except socket.timeout:
            return b""


class TransporteSimuladorAltus(TransporteBase):
    """
    Simulador offline de un acelerógrafo Kinemetrics Etna/K2 para probar
    QuickTalk RSA Python (Monitor Mode, Block Mode, XMODEM-CRC y editor .PAR)
    en Windows 11 sin requerir conexión física a un equipo.
    """
    def __init__(self, archivo_evt_muestra: Optional[Path] = None):
        self._abierto = False
        self._modo_bloque = False
        self._rx_buf = bytearray()
        self._tx_acum = bytearray()
        self._acq_on = True
        self._station_id = "CUEN"
        self._serial_number = 1042
        self._hora_sistema = datetime.now()
        self._archivos: Dict[str, bytes] = {}
        self._archivo_abierto: Optional[str] = None
        self._offset_archivo = 0
        self._xmodem_cola: Optional[List[bytes]] = None
        self._xmodem_idx = 0

        # Cargar un archivo .EVT real de muestra o generar cabecera .PAR válida
        if archivo_evt_muestra and Path(archivo_evt_muestra).is_file():
            datos_evt = Path(archivo_evt_muestra).read_bytes()
            self._archivos["IN001.EVT"] = datos_evt
            self._par_bytes = datos_evt[16 : 16 + 2040] if len(datos_evt) >= 2056 else bytearray(2040)
        else:
            par = ParametrosAltusPAR(
                ruta_archivo=None,
                es_18ch=False,
                station_id=self._station_id,
                site_id="SIMULADOR RSA",
                comentario="ETNA SIMULADO WINDOWS 11",
                numero_serie=self._serial_number,
                canales_seleccionados=[1, 2, 3],
                sps=200,
                pre_evento_seg=10,
                post_evento_seg=15,
            )
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".PAR", delete=False) as tf:
                tmp_p = Path(tf.name)
            try:
                escribir_par(par, tmp_p, incluir_tag=False)
                self._par_bytes = tmp_p.read_bytes()
            finally:
                tmp_p.unlink(missing_ok=True)
            self._archivos["SIM001.EVT"] = (
                pack(">cBBBLHHHH", b"K", 1, 1, 1, self._serial_number, 2040, 0, 1, calcular_checksum_tag(self._par_bytes))
                + self._par_bytes
            )

    def abrir(self) -> None:
        self._abierto = True
        self._rx_buf.clear()
        self._tx_acum.clear()

    def cerrar(self) -> None:
        self._abierto = False

    def esta_abierto(self) -> bool:
        return self._abierto

    def limpiar_buffers(self) -> None:
        self._rx_buf.clear()

    def escribir(self, datos: bytes) -> int:
        if not self._abierto:
            raise RuntimeError("Simulador Altus cerrado.")

        # Si hay una transferencia XMODEM activa, responder a 'C'/ACK/NAK
        if self._xmodem_cola is not None:
            for b in datos:
                if b == XM_CRC_C or b == XM_ACK:
                    if self._xmodem_idx < len(self._xmodem_cola):
                        self._rx_buf.extend(self._xmodem_cola[self._xmodem_idx])
                        self._xmodem_idx += 1
                    else:
                        self._rx_buf.append(XM_EOT)
                        self._xmodem_cola = None
                elif b == XM_NAK and self._xmodem_idx > 0:
                    self._rx_buf.extend(self._xmodem_cola[self._xmodem_idx - 1])
                elif b == XM_CAN:
                    self._xmodem_cola = None
            return len(datos)

        # Detectar tramas Block Mode (empiezan y terminan con 0xC0)
        if datos.startswith(bytes([PKT_FRAME])) or self._modo_bloque:
            if datos == b"\\\\\\\r" or datos == b"\\\r":
                self._modo_bloque = False
                self._rx_buf.extend(b"\r\nALTUS ETNA MONITOR (SIM)\r\n* ")
                return len(datos)
            self._tx_acum.extend(datos)
            if self._tx_acum.count(PKT_FRAME) >= 2:
                ini = self._tx_acum.find(PKT_FRAME)
                fin = self._tx_acum.find(PKT_FRAME, ini + 1)
                trama = bytes(self._tx_acum[ini : fin + 1])
                del self._tx_acum[: fin + 1]
                self._procesar_block_mode(trama)
            return len(datos)

        # Monitor Mode ASCII
        self._tx_acum.extend(datos)
        while b"\r" in self._tx_acum or b"\n" in self._tx_acum:
            idx_r = self._tx_acum.find(b"\r")
            idx_n = self._tx_acum.find(b"\n")
            cands = [i for i in (idx_r, idx_n) if i >= 0]
            pos = min(cands)
            linea = bytes(self._tx_acum[:pos]).decode("latin-1", errors="replace").strip()
            del self._tx_acum[: pos + 1]
            self._procesar_monitor_cmd(linea)
        return len(datos)

    def _procesar_monitor_cmd(self, linea: str) -> None:
        cmd = linea.upper().strip()
        if not cmd or cmd in ("\\", "\\\\\\"):
            self._rx_buf.extend(b"\r\n* ")
            return
        if cmd == "BLOCKMODE":
            self._modo_bloque = True
            self._rx_buf.extend(b"\r\nEntering Block Mode...\r\n")
            return
        if cmd == "STATUS":
            st = (
                f"\r\nEtna S/N {self._serial_number}  Stn: {self._station_id}\r\n"
                f"Time: {self._hora_sistema.strftime('%Y/%m/%d %H:%M:%S')}\r\n"
                f"Acq: {'ON' if self._acq_on else 'OFF'}  Battery: 13.4V  Temp: 21.5 C\r\n"
                f"Events: {len(self._archivos)}  Drive A: 64 MB free\r\n* "
            )
            self._rx_buf.extend(st.encode("ascii"))
            return
        if cmd == "DIR":
            lineas = ["\r\nDirectory of A:\\"]
            for nom, data in self._archivos.items():
                lineas.append(f"  {nom:<14s} {len(data):8d}  2026-11-29 09:30")
            lineas.append(f"  {len(self._archivos)} file(s)\r\n* ")
            self._rx_buf.extend("\r\n".join(lineas).encode("ascii"))
            return
        if cmd == "SUMMARY":
            lineas = ["\r\nEvent Summary:"]
            for idx, (nom, data) in enumerate(self._archivos.items(), start=1):
                lineas.append(f"  #{idx:03d} {nom:<12s} {len(data):8d} B  Peak=0.0124 g")
            lineas.append("* ")
            self._rx_buf.extend("\r\n".join(lineas).encode("ascii"))
            return
        if cmd.startswith("TIME"):
            partes = cmd.split()
            if len(partes) == 1:
                self._rx_buf.extend(f"\r\n{self._hora_sistema.strftime('%Y/%m/%d %H:%M:%S')}\r\n* ".encode("ascii"))
            else:
                self._hora_sistema = datetime.now()
                self._rx_buf.extend(b"\r\nTime updated OK.\r\n* ")
            return
        if cmd == "AQ ON":
            self._acq_on = True
            self._rx_buf.extend(b"\r\nAcquisition ON\r\n* ")
            return
        if cmd == "AQ OFF":
            self._acq_on = False
            self._rx_buf.extend(b"\r\nAcquisition OFF\r\n* ")
            return
        if cmd == "AQ DVM":
            self._rx_buf.extend(
                b"\r\nDVM: Ch1=+0.0012V  Ch2=-0.0008V  Ch3=+0.0005V  Batt=13.4V\r\n* "
            )
            return
        if cmd in ("AQ FT", "AQ SRT"):
            self._rx_buf.extend(f"\r\n{cmd} completed: PASS (0 errors)\r\n* ".encode("ascii"))
            return
        if cmd.startswith("TX "):
            nombre = linea.split(None, 1)[1].strip().upper()
            datos_f = self._archivos.get(nombre)
            if datos_f is None:
                self._rx_buf.extend(f"\r\nFile not found: {nombre}\r\n* ".encode("ascii"))
                return
            # Preparar paquetes XMODEM-CRC de 128 bytes
            bloques: List[bytes] = []
            pkt_num = 1
            for off in range(0, len(datos_f), 128):
                chunk = datos_f[off : off + 128].ljust(128, b"\x1A")
                crc = calcular_crc16_ccitt(chunk)
                bloques.append(pack(">BBB", XM_SOH, pkt_num & 0xFF, (255 - (pkt_num & 0xFF)) & 0xFF) + chunk + pack(">H", crc))
                pkt_num += 1
            self._xmodem_cola = bloques
            self._xmodem_idx = 0
            return
        self._rx_buf.extend(f"\r\nOK ({cmd})\r\n* ".encode("ascii"))

    def _procesar_block_mode(self, trama: bytes) -> None:
        tipo, seq, src, _dst, payload = desempaquetar_block_mode(trama)
        if tipo == PKC_PING:
            resp = empaquetar_block_mode(PKR_PING, seq, b"ALTUS_SIM", source=self._serial_number, destination=src)
        elif tipo == PKC_GETSTATUS:
            sys_sec = max(0, int((self._hora_sistema - EPOCA_ALTUS).total_seconds()))
            trig_bits = 0x01 if self._acq_on else 0x00
            drv_a = (1 << 12) | 64  # 64 MB
            drv_b = (1 << 10)       # Not ready
            st_pay = pack(
                ">LHHHHBBHH5sB",
                sys_sec, self._serial_number, len(self._archivos), 0, trig_bits,
                134, 0, drv_a, drv_b,
                self._station_id.encode("latin-1")[:4].ljust(5, b"\x00"),
                3,
            )
            resp = empaquetar_block_mode(PKR_STATUS, seq, st_pay, source=self._serial_number, destination=src)
        elif tipo == PKC_GETPARMS:
            resp = empaquetar_block_mode(PKR_PARMS, seq, bytes(self._par_bytes), source=self._serial_number, destination=src)
        elif tipo == PKC_SETPARMS:
            if len(payload) in (2040, 2736):
                self._par_bytes = bytes(payload)
                par_n = leer_par(self._par_bytes)
                self._station_id = par_n.station_id or self._station_id
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        elif tipo == PKC_ACQSTART:
            self._acq_on = True
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        elif tipo == PKC_ACQSTOP:
            self._acq_on = False
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        elif tipo == PKC_TIME:
            if len(payload) >= 4:
                sec = unpack(">L", payload[:4])[0]
                self._hora_sistema = EPOCA_ALTUS + timedelta(seconds=int(sec))
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        elif tipo == PKC_OPENDIR:
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        elif tipo == PKC_GETDIR:
            # Devolver listado simple "NOMBRE:TAMANO\n"
            texto = "\n".join(f"{n}:{len(d)}" for n, d in self._archivos.items()).encode("ascii")
            resp = empaquetar_block_mode(PKR_DIR, seq, texto, source=self._serial_number, destination=src)
        elif tipo == PKC_OPENFILE:
            nom = payload.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip().upper()
            if nom in self._archivos:
                self._archivo_abierto = nom
                self._offset_archivo = 0
                resp = empaquetar_block_mode(PKR_ACK, seq, pack(">L", len(self._archivos[nom])), source=self._serial_number, destination=src)
            else:
                resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 1), source=self._serial_number, destination=src)
        elif tipo == PKC_GETFILE:
            if self._archivo_abierto and self._archivo_abierto in self._archivos:
                datos_f = self._archivos[self._archivo_abierto]
                chunk = datos_f[self._offset_archivo : self._offset_archivo + 1024]
                self._offset_archivo += len(chunk)
                resp = empaquetar_block_mode(PKR_FILE, seq, chunk, source=self._serial_number, destination=src)
            else:
                resp = empaquetar_block_mode(PKR_FILE, seq, b"", source=self._serial_number, destination=src)
        elif tipo == PKC_CLOSEFILE:
            self._archivo_abierto = None
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        else:
            resp = empaquetar_block_mode(PKR_ACK, seq, pack(">H", 0), source=self._serial_number, destination=src)
        self._rx_buf.extend(resp)

    def leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes:
        if not self._abierto or not self._rx_buf:
            return b""
        tomar = min(nbytes, len(self._rx_buf))
        out = bytes(self._rx_buf[:tomar])
        del self._rx_buf[:tomar]
        return out


# =============================================================================
# CLIENTE MONITOR MODE + XMODEM-CRC / XMODEM-1K
# =============================================================================

class ClienteMonitorAltus:
    """Cliente de alto nivel para Monitor Mode (Doc 302219 Rev P)."""

    def __init__(self, transporte: TransporteBase):
        self.tx = transporte

    def entrar_monitor_mode(self, timeout_s: float = 1.5) -> str:
        """Envía secuencia `\\\\\\` + CR para despertar el prompt `*`."""
        self.tx.escribir(b"\\\\\\\r")
        return self._leer_hasta_prompt(timeout_s=timeout_s)

    def enviar_comando(self, comando: str, timeout_s: float = 2.0) -> str:
        """Envía un comando ASCII terminado en CR y lee la respuesta hasta el prompt."""
        self.tx.escribir((comando.strip() + "\r").encode("latin-1", errors="ignore"))
        return self._leer_hasta_prompt(timeout_s=timeout_s)

    def _leer_hasta_prompt(self, timeout_s: float = 2.0) -> str:
        fin = time.monotonic() + timeout_s
        buf = bytearray()
        while time.monotonic() < fin:
            chunk = self.tx.leer(1024, timeout_s=0.15)
            if chunk:
                buf.extend(chunk)
                txt = buf.decode("latin-1", errors="replace")
                if txt.rstrip().endswith(("*", "EDIT>", "DG>")):
                    return txt
            elif buf:
                # Dar un pequeño margen y salir si ya llegó texto completo
                break
        return buf.decode("latin-1", errors="replace")

    def entrar_block_mode(self) -> str:
        return self.enviar_comando("BLOCKMODE", timeout_s=1.0)

    def recibir_xmodem(
        self,
        nombre_remoto: str,
        ruta_destino: str | Path,
        callback_progreso: Optional[Callable[[int], None]] = None,
        max_reintentos: int = 10,
    ) -> Path:
        """
        Descarga un archivo desde el acelerógrafo usando Monitor Mode `TX <archivo>`
        y protocolo XMODEM-CRC / XMODEM-1K.
        """
        destino = Path(ruta_destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        self.tx.escribir(f"TX {nombre_remoto.strip()}\r".encode("ascii"))
        time.sleep(0.05)

        recibido = bytearray()
        seq_esperada = 1
        errores = 0
        self.tx.escribir(bytes([XM_CRC_C]))

        while errores < max_reintentos:
            cab = self.tx.leer(1, timeout_s=2.0)
            if not cab:
                errores += 1
                self.tx.escribir(bytes([XM_CRC_C if not recibido else XM_NAK]))
                continue
            marca = cab[0]
            if marca == XM_EOT:
                self.tx.escribir(bytes([XM_ACK]))
                break
            if marca == XM_CAN:
                raise RuntimeError("Transferencia XMODEM cancelada por el equipo.")
            if marca not in (XM_SOH, XM_STX):
                continue

            tam_bloque = 128 if marca == XM_SOH else 1024
            resto = self._leer_exacto(2 + tam_bloque + 2, timeout_s=3.0)
            if len(resto) < 2 + tam_bloque + 2:
                errores += 1
                self.tx.escribir(bytes([XM_NAK]))
                continue

            pkt_seq, pkt_inv = resto[0], resto[1]
            bloque = resto[2 : 2 + tam_bloque]
            crc_rx = unpack(">H", resto[2 + tam_bloque : 4 + tam_bloque])[0]
            crc_calc = calcular_crc16_ccitt(bloque)

            if ((pkt_seq + pkt_inv) & 0xFF) != 0xFF or crc_rx != crc_calc:
                errores += 1
                self.tx.escribir(bytes([XM_NAK]))
                continue

            if pkt_seq == (seq_esperada & 0xFF):
                recibido.extend(bloque)
                seq_esperada = (seq_esperada + 1) & 0xFF
                if callback_progreso:
                    callback_progreso(len(recibido))
            self.tx.escribir(bytes([XM_ACK]))
            errores = 0
        else:
            raise TimeoutError(f"Transferencia XMODEM fallida tras {max_reintentos} reintentos.")

        destino.write_bytes(bytes(recibido))
        return destino

    def _leer_exacto(self, n: int, timeout_s: float = 2.0) -> bytes:
        fin = time.monotonic() + timeout_s
        buf = bytearray()
        while len(buf) < n and time.monotonic() < fin:
            chunk = self.tx.leer(n - len(buf), timeout_s=0.2)
            if chunk:
                buf.extend(chunk)
        return bytes(buf)


# =============================================================================
# CLIENTE BLOCK MODE BINARIO (QTPKT.H / SUBPACK.C)
# =============================================================================

class ClienteBlockModeAltus:
    """Cliente binario Block Mode de Kinemetrics (QTPKT / QuickTalk)."""

    def __init__(self, transporte: TransporteBase, task_id: int = 1):
        self.tx = transporte
        self.task_id = int(task_id)
        self._seq = 0

    def _siguiente_seq(self) -> int:
        self._seq = (self._seq + 1) & 0xFF
        if self._seq == 0:
            self._seq = 1
        return self._seq

    def intercambiar_paquete(
        self,
        tipo_cmd: int,
        payload: bytes = b"",
        timeout_s: float = 3.0,
        reintentos: int = 3,
    ) -> Tuple[int, bytes]:
        """Envía un paquete Block Mode y espera la respuesta validando checksum."""
        seq = self._siguiente_seq()
        trama_tx = empaquetar_block_mode(tipo_cmd, seq, payload, source=self.task_id, destination=0)

        ultimo_error: Optional[Exception] = None
        for _ in range(reintentos):
            self.tx.escribir(trama_tx)
            try:
                trama_rx = self._leer_trama(timeout_s=timeout_s)
                tipo_rx, _seq_rx, _src, _dst, pay_rx = desempaquetar_block_mode(trama_rx)
                return tipo_rx, pay_rx
            except Exception as exc:
                ultimo_error = exc
        raise TimeoutError(f"Sin respuesta válida en Block Mode (cmd=0x{tipo_cmd:02X}): {ultimo_error}")

    def _leer_trama(self, timeout_s: float = 3.0) -> bytes:
        fin = time.monotonic() + timeout_s
        buf = bytearray()
        en_trama = False
        while time.monotonic() < fin:
            chunk = self.tx.leer(256, timeout_s=0.15)
            for b in chunk:
                if b == PKT_FRAME:
                    if not en_trama:
                        en_trama = True
                        buf = bytearray([PKT_FRAME])
                    elif len(buf) > 1:
                        buf.append(PKT_FRAME)
                        return bytes(buf)
                elif en_trama:
                    buf.append(b)
        raise TimeoutError("Timeout esperando cierre de trama Block Mode (0xC0).")

    def ping(self) -> bool:
        tipo, _ = self.intercambiar_paquete(PKC_PING)
        return tipo in (PKR_PING, PKR_ACK)

    def obtener_status(self) -> EstadoEquipoAltus:
        tipo, pay = self.intercambiar_paquete(PKC_GETSTATUS)
        if tipo != PKR_STATUS:
            raise ValueError(f"Respuesta inesperada a PKC_GETSTATUS: 0x{tipo:02X}")
        return decodificar_status_info(pay)

    def descargar_parametros(self) -> ParametrosAltusPAR:
        tipo, pay = self.intercambiar_paquete(PKC_GETPARMS, timeout_s=5.0)
        if tipo != PKR_PARMS:
            raise ValueError(f"Respuesta inesperada a PKC_GETPARMS: 0x{tipo:02X}")
        return leer_par(pay)

    def subir_parametros(self, par: ParametrosAltusPAR) -> bool:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".PAR", delete=False) as tf:
            tmp_p = Path(tf.name)
        try:
            escribir_par(par, tmp_p, incluir_tag=False)
            raw = tmp_p.read_bytes()
        finally:
            tmp_p.unlink(missing_ok=True)
        tipo, _ = self.intercambiar_paquete(PKC_SETPARMS, raw, timeout_s=5.0)
        return tipo == PKR_ACK

    def adquisicion(self, activar: bool) -> bool:
        cmd = PKC_ACQSTART if activar else PKC_ACQSTOP
        tipo, _ = self.intercambiar_paquete(cmd)
        return tipo == PKR_ACK

    def sincronizar_hora(self, dt: Optional[datetime] = None) -> bool:
        objetivo = dt or datetime.utcnow()
        segs = max(0, int((objetivo - EPOCA_ALTUS).total_seconds()))
        tipo, _ = self.intercambiar_paquete(PKC_TIME, pack(">L", segs))
        return tipo == PKR_ACK

    def listar_archivos(self) -> List[EntradaDirectorioAltus]:
        self.intercambiar_paquete(PKC_OPENDIR)
        tipo, pay = self.intercambiar_paquete(PKC_GETDIR, timeout_s=4.0)
        entradas: List[EntradaDirectorioAltus] = []
        if tipo == PKR_DIR and pay:
            txt = pay.decode("latin-1", errors="replace")
            for ln in txt.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                if ":" in ln:
                    nom, tam = ln.split(":", 1)
                    entradas.append(EntradaDirectorioAltus(nombre=nom.strip(), tamano_bytes=int(tam.strip() or 0)))
                else:
                    entradas.append(EntradaDirectorioAltus(nombre=ln))
        return entradas

    def descargar_archivo(
        self,
        nombre_remoto: str,
        ruta_destino: str | Path,
        callback_progreso: Optional[Callable[[int], None]] = None,
    ) -> Path:
        destino = Path(ruta_destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        self.intercambiar_paquete(PKC_OPENFILE, nombre_remoto.encode("ascii") + b"\x00")
        recibido = bytearray()
        try:
            while True:
                tipo, chunk = self.intercambiar_paquete(PKC_GETFILE, timeout_s=4.0)
                if tipo != PKR_FILE or not chunk:
                    break
                recibido.extend(chunk)
                if callback_progreso:
                    callback_progreso(len(recibido))
        finally:
            try:
                self.intercambiar_paquete(PKC_CLOSEFILE)
            except Exception:
                pass
        destino.write_bytes(bytes(recibido))
        return destino
