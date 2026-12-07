---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/kinemetrics_comm.py
temas: [kinemetrics, altus, block_mode, monitor_mode, xmodem_crc, crc16_ccitt, checksum_16, pyserial, tcp_serial, simulador_altus, estado_equipo, directorio_remoto, parametros_par, evt, framing_c0, escape_5c, timeouts, quicktalk_rsa]
generado: 2026-12-05
---
# `kinemetrics_comm.py` — Contexto Técnico

> Motor de comunicaciones en Python puro para acelerógrafos Kinemetrics Altus (Etna/K2/Mt. Whitney/Makalu/QDR): Monitor Mode ASCII, Block Mode binario con framing `0xC0` y transferencia XMODEM-CRC, sobre transporte serial, TCP o simulador offline.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\kinemetrics_comm.py`
**LOC**: 901 | **Lenguaje**: Python 3.9 | **Dependencias**: `kinemetrics_evt` (local, obligatoria), `pyserial` (opcional tolerada), `socket`/`struct`/`time`/`dataclasses`/`datetime`/`pathlib`/`typing` (stdlib)
**Tipo**: biblioteca importable

---

## 1. Propósito y alcance

El módulo implementa, sin dependencias de binarios Kinemetrics (QTWIN/QuickTalk), las tres capas necesarias para operar un acelerógrafo Altus desde Windows 11:

1. **Transporte** (`TransporteBase` + 3 implementaciones): serial RS-232/USB-Serial vía `pyserial`, TCP/IP hacia un servidor Serial-to-Ethernet (Moxa/Lantronix/Digi) y un simulador offline completo.
2. **Monitor Mode** (`ClienteMonitorAltus`): comandos ASCII terminados en `CR` (`STATUS`, `DIR`, `SUMMARY`, `TIME`, `AQ ON|OFF|DVM|FT|SRT`, `TX`, `BLOCKMODE`), lectura hasta el prompt `*` / `EDIT>` / `DG>` y recepción de archivos por XMODEM-CRC / XMODEM-1K.
3. **Block Mode binario** (`ClienteBlockModeAltus`): paquetes `PKC_*` / `PKR_*` con cabecera big-endian de 8 B, checksum aditivo de 16 bits, escape de `0xC0`/`0x5C`, consulta de estado (`STATUS_INFO` de 24 B), descarga/carga de parámetros `.PAR`, listado de directorio, descarga paginada de archivos y sincronización de reloj.

**Uso real**: es consumido exclusivamente por `acel_rsa/src/quicktalk_rsa.py` (línea 21), que instancia un transporte según el combo de conexión y construye un `ClienteMonitorAltus` y un `ClienteBlockModeAltus` sobre el mismo objeto de transporte. No se encontró ningún otro importador dentro de `acel_rsa/` (verificado por grep).

**Fuera de alcance (declarado en el docstring, no implementado)**: el módulo *no* interpreta `.EVT`/`.SSA` (delegado a `kinemetrics_evt`/`kinemetrics_ssa`) ni formatea reportes tipo KWSUM/KWTC.

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    UI["quicktalk_rsa.py<br/>VentanaQuickTalkRSA"] --> SEL{"cmb_tipo_conexion"}
    SEL -->|"0 Serial"| TS["TransporteSerial<br/>pyserial 8N1"]
    SEL -->|"1 TCP"| TT["TransporteTCP<br/>socket.create_connection"]
    SEL -->|"2 Simulador"| TSM["TransporteSimuladorAltus<br/>offline"]
    TS --> BASE["TransporteBase<br/>abrir cerrar esta_abierto escribir leer"]
    TT --> BASE
    TSM --> BASE
    BASE --> MON["ClienteMonitorAltus"]
    BASE --> BLK["ClienteBlockModeAltus"]
    MON -->|"ASCII + CR"| PROMPT["_leer_hasta_prompt<br/>prompt * EDIT DG"]
    MON -->|"TX archivo"| XM["recibir_xmodem<br/>CRC-16/XMODEM 128 o 1024 B"]
    BLK --> PK["empaquetar_block_mode<br/>0xC0 ... 0xC0"]
    PK --> ESC["escape 0xC0 a 5C DD<br/>escape 5C a 5C DC"]
    PK --> CK["calcular_checksum_tag<br/>suma de bytes mod 65536"]
    BLK --> RX["_leer_trama + desempaquetar_block_mode"]
    RX --> DEC["decodificar_status_info"]
    DEC --> EST["EstadoEquipoAltus"]
    BLK --> DIRL["listar_archivos<br/>OPENDIR + GETDIR"]
    DIRL --> ENT["EntradaDirectorioAltus"]
    BLK --> FILE["descargar_archivo<br/>OPENFILE / GETFILE / CLOSEFILE"]
    FILE --> FS["Path destino en disco"]
```

**Secuencia típica de una operación Block Mode** (`intercambiar_paquete`, líneas 781-801):

1. `_siguiente_seq()` obtiene un `seqNo` de 1 byte que salta el valor 0.
2. `empaquetar_block_mode()` arma `0xC0 + escape(hdr8 + payload + cksum2) + 0xC0`.
3. `tx.escribir(trama_tx)` (bytes completos en una sola escritura).
4. `_leer_trama()` acumula bytes hasta ver un segundo `0xC0`.
5. `desempaquetar_block_mode()` des-escapa, valida checksum y devuelve `(tipo, seq, src, dst, payload)`.
6. Si algo falla, reintenta el **mismo** `seqNo` hasta `reintentos` veces; luego `TimeoutError`.

---

## 3. Dependencias

| Módulo | Tipo | Uso | Obligatoriedad |
|---|---|---|---|
| `dataclasses` (`dataclass`, `field`) | stdlib | Modelos `EstadoEquipoAltus` y `EntradaDirectorioAltus` | Obligatoria |
| `datetime` (`datetime`, `timedelta`) | stdlib | Reloj de sistema, conversión desde/hacia `EPOCA_ALTUS` | Obligatoria |
| `pathlib.Path` | stdlib | Rutas destino de descargas y archivo `.EVT` de muestra | Obligatoria |
| `socket` | stdlib | `TransporteTCP` (`create_connection`, `recv`, `sendall`) | Obligatoria (import incondicional) |
| `struct` (`pack`, `unpack`) | stdlib | Cabecera `>BBHHH`, `STATUS_INFO` `>LHHHHBBHH5sB`, CRC/paquetes XMODEM | Obligatoria |
| `time` | stdlib | `time.monotonic()` para deadlines y `sleep(0.05)` | Obligatoria |
| `typing` (`Callable`, `Dict`, `List`, `Optional`, `Tuple`) | stdlib | Anotaciones | Obligatoria |
| `kinemetrics_evt` (`EPOCA_ALTUS`, `FUENTES_RELOJ_ALTUS`, `ParametrosAltusPAR`, `calcular_checksum_tag`, `escribir_par`, `leer_par`) | Local del repo | Checksum oficial Altus, modelo `.PAR`, serialización/parseo `.PAR`, época y tabla de fuentes de reloj | **Obligatoria** (import duro, línea 31) |
| `serial`, `serial.tools.list_ports` | Terceros (`pyserial`) | `TransporteSerial` y `listar_puertos_seriales()` | **Opcional tolerada**: import en `try/except ImportError` (líneas 40-44) con `serial = None`. **No es import perezoso**: se intenta en la carga del módulo; si falta, el módulo sigue importable pero `TransporteSerial.abrir()` lanza `RuntimeError` y `listar_puertos_seriales()` devuelve `[]` |

Verificado: `serial` aparece referenciado **solo** dentro de `listar_puertos_seriales` (140-147), `TransporteSerial.abrir` (309-320) y el guard de `abrir`. Ningún otro camino del módulo requiere `pyserial`, por lo que el simulador y el transporte TCP funcionan sin él.

---

## 4. Protocolo y contratos de datos

### 4.1 Trama Block Mode (framing)

```
 0xC0 | ...cuerpo con escape...                                    | 0xC0
        hdr(8 B)          payload (0..N)          checksum (2 B)
```

- **Delimitador**: `PKT_FRAME = 0xC0` al inicio y al final, **sin escapar**.
- **Escape** (`PKT_ESC = 0x5C`), líneas 179-190 / 202-220:

| Byte original | Secuencia en línea |
|---|---|
| `0xC0` | `0x5C 0xDD` (`PKT_ESC_END_EQUIV` = `PKT_END_EQUIV`) |
| `0x5C` | `0x5C 0xDC` (`PKT_ESC_ESC_EQUIV`) |

- El decodificador, ante `0x5C` seguido de un byte **no** contemplado, lo copia literalmente (línea 216), sin error.
- **Cabecera `PACKET_HDR`** de 8 B, big-endian, `pack(">BBHHH", ...)` (línea 174):

| Offset | Campo | Tipo | Valor que envía el cliente |
|---|---|---|---|
| 0 | `typeCode` | `uint8` | opcode `PKC_*` |
| 1 | `seqNo` | `uint8` | 1..255, incremental, nunca 0 |
| 2 | `source` | `uint16` | `task_id` (default `1`) |
| 4 | `destination` | `uint16` | `0` (broadcast/equipo) |
| 6 | `dataLen` | `uint16` | `len(payload)` |

- **Checksum de la trama**: `calcular_checksum_tag(cuerpo)` = **suma aritmética de los bytes (sin signo) módulo 65536**, en 2 B big-endian. Está definido en `kinemetrics_evt.py:445-447` y se importa en la línea 35.

> **Corrección importante respecto a la premisa habitual:** el Block Mode **no** usa CRC16-CCITT. El CRC16-CCITT (polinomio `0x1021`, semilla `0x0000`, sin reflexión ni XOR final = variante **CRC-16/XMODEM**) se usa **únicamente** para los bloques XMODEM de Monitor Mode (`calcular_crc16_ccitt`, líneas 150-160, invocado en 567 y 733). Confundir ambos rompe la interoperabilidad con el equipo real.

### 4.2 Opcodes reales (`QTPKT.H`)

| Constante | Hex | Dec | Dirección | ¿Usado por el cliente? |
|---|---|---|---|---|
| `PKC_MSG` | 0x00 | 0 | comando | No |
| `PKC_GETPARMS` | 0x01 | 1 | comando | Sí (`descargar_parametros`) |
| `PKC_SETPARMS` | 0x02 | 2 | comando | Sí (`subir_parametros`) |
| `PKC_GETSTATUS` | 0x03 | 3 | comando | Sí (`obtener_status`) |
| `PKC_GETDIR` | 0x04 | 4 | comando | Sí (`listar_archivos`) |
| `PKC_GETFILE` | 0x05 | 5 | comando | Sí (`descargar_archivo`) |
| `PKC_DELETEFILE` | 0x06 | 6 | comando | **No** (constante muerta) |
| `PKC_PING` | 0x08 | 8 | comando | Sí (`ping`) |
| `PKC_ACQSTART` | 0x0A | 10 | comando | Sí (`adquisicion(True)`) |
| `PKC_ACQSTOP` | 0x0B | 11 | comando | Sí (`adquisicion(False)`) |
| `PKC_OPENDIR` | 0x0C | 12 | comando | Sí (`listar_archivos`) |
| `PKC_CLOSEDIR` | 0x0D | 13 | comando | **No** (constante muerta → riesgo, ver §9) |
| `PKC_OPENFILE` | 0x0E | 14 | comando | Sí (`descargar_archivo`) |
| `PKC_CLOSEFILE` | 0x0F | 15 | comando | Sí (`descargar_archivo`, en `finally`) |
| `PKC_FT` | 0x15 | 21 | comando | **No** (solo Monitor Mode `AQ FT`) |
| `PKC_TRIGGER` | 0x18 | 24 | comando | **No** |
| `PKC_DETRIGGER` | 0x19 | 25 | comando | **No** |
| `PKC_TIME` | 0x1A | 26 | comando | Sí (`sincronizar_hora`) |
| `PKC_GETEVENTSUMMARY` | 0x1B | 27 | comando | **No** |
| `PKC_EXTSTATUS` | 0x1E | 30 | comando | **No** (por eso `temperatura_c`/GPS quedan en `None`) |
| `PKR_ACK` | 0x80 | 128 | respuesta | Sí (validación de `SETPARMS`, `ACQ*`, `TIME`) |
| `PKR_PARMS` | 0x81 | 129 | respuesta | Sí |
| `PKR_STATUS` | 0x83 | 131 | respuesta | Sí |
| `PKR_DIR` | 0x84 | 132 | respuesta | Sí |
| `PKR_FILE` | 0x85 | 133 | respuesta | Sí |
| `PKR_EXTSTATUS` | 0x86 | 134 | respuesta | **No** (constante muerta) |
| `PKR_PING` | 0x88 | 136 | respuesta | Sí |
| `PKR_EVENT_SUMMARY` | 0x9B | 155 | respuesta | **No** (constante muerta) |

### 4.3 XMODEM (Monitor Mode)

| Constante | Hex | Dec | Significado |
|---|---|---|---|
| `XM_SOH` | 0x01 | 1 | inicio de bloque de 128 B |
| `XM_STX` | 0x02 | 2 | inicio de bloque de 1024 B (XMODEM-1K, solo recepción) |
| `XM_EOT` | 0x04 | 4 | fin de transferencia |
| `XM_ACK` | 0x06 | 6 | bloque aceptado |
| `XM_NAK` | 0x15 | 21 | bloque rechazado / solicitud |
| `XM_CAN` | 0x18 | 24 | cancelación remota |
| `XM_CRC_C` | `ord("C")` | 0x43 | arranque en modo CRC (no checksum de 1 B) |

Estructura de bloque recibida: `marca(1) + seq(1) + ~seq(1) + datos(128|1024) + crc16(2)`.

### 4.4 `STATUS_INFO` (24 bytes) — decodificación

`unpack(">LHHHHBBHH5sB", payload[:24])` (línea 253):

| Offset | Campo local | Struct | Bytes | Significado / transformación |
|---|---|---|---|---|
| 0 | `sys_sec` | `L` (uint32) | 4 | Segundos desde `EPOCA_ALTUS` (1980-01-01). Si `sys_sec >= 3_000_000_000` o negativo → se usa `EPOCA_ALTUS` como salvaguarda (umbral heurístico, no documentado) |
| 4 | `sn` | `H` uint16 | 2 | Número de serie → `numero_serie` |
| 6 | `evs` | `H` | 2 | N.º de eventos → `num_eventos` |
| 8 | `errs` | `H` | 2 | Errores de grabación → `errores_grabacion` |
| 10 | `trig` | `H` | 2 | Palabra de estado; bits usados: `0x01` adquisición activa, `0x02` disparo por stream, `0x08` alarma, `0x10` disparo externo (`0x04` no interpretado) |
| 12 | `bat` | `B` uint8 | 1 | Décimas de voltio: `134` → `13.4 V`; `0` se interpreta como **cargando** (y `bateria_v = 0.0`) |
| 13 | `hw` | `B` | 1 | `0` = hardware OK; distinto de 0 = falla |
| 14 | `drv0` | `H` | 2 | Espacio libre unidad A (ver 4.5) |
| 16 | `drv1` | `H` | 2 | Espacio libre unidad B |
| 18 | `stn_raw` | `5s` | 5 | `station_id` en Latin-1, truncado en el primer `\x00` y `strip()` |
| 23 | `clk` | `B` | 1 | Fuente de reloj, mapeada con `FUENTES_RELOJ_ALTUS` = `{0: RTC (cold start), 1: Keyboard, 2: External ref. pulse, 3: Internal GPS}`; otro valor → `Code(n)` |

**Campos del dataclass nunca poblados por esta función**: `temperatura_c`, `gps_latitud`, `gps_longitud`, `gps_altitud_m` quedan en su default `None`. Requerirían `PKC_EXTSTATUS`/`PKR_EXTSTATUS`, que están declarados pero jamás se envían.

### 4.5 Decodificación de espacio en disco (`_decodificar_espacio_disco`)

Máscara `word & 0x03FF` (10 bits → 0..1023) y bits de unidad:

| Bit | Prioridad | Resultado |
|---|---|---|
| 10 (`0x0400`) | 1.ª | `"No listo"` (ignora el valor) |
| 13 (`0x2000`) | 2.ª | `"{valor} GB"` |
| 12 (`0x1000`) | 3.ª | `"{valor} MB"` |
| 11 (`0x0800`) | 4.ª | `"{valor} KB"` |
| — | 5.ª | `"{valor} B"` |

El simulador fabrica `drv_a = (1 << 12) | 64` → `"64 MB"` y `drv_b = (1 << 10)` → `"No listo"`. **No documentado en el código**: la correspondencia oficial de estos bits con `KWHDRS.H`; aquí solo consta la implementación local.

### 4.6 Timeouts y parámetros de enlace (defaults reales)

| Parámetro | Valor | Dónde |
|---|---|---|
| Baudios serial | `19200`, 8N1, `rtscts=False` | `TransporteSerial.__init__` (302) |
| Timeout serial (apertura/lectura base) | `1.5 s` | idem |
| Timeout TCP | `2.0 s` | `TransporteTCP.__init__` (351) |
| Puerto TCP | `4001` | idem |
| Lectura Monitor (chunk) | `1024 B`, `timeout_s=0.15` por iteración | `_leer_hasta_prompt` (673) |
| Timeout prompt por defecto | `2.0 s` (`entrar_monitor_mode` usa `1.5 s`, la UI `0.6 s`) | 659, 664, 272 |
| Lectura Block (chunk) | `256 B`, `timeout_s=0.15` | `_leer_trama` (808) |
| Timeout Block por defecto | `3.0 s`; `GETPARMS`/`SETPARMS` `5.0 s`; `GETDIR`/`GETFILE` `4.0 s` | 785, 832, 846, 862, 889 |
| Reintentos Block | `3` | 786 |
| Reintentos XMODEM | `10` consecutivos | 692 |
| Timeout cabecera XMODEM | `2.0 s`; cuerpo `3.0 s` | 709, 724 |
| Pausa tras `TX` | `0.05 s` (`time.sleep`) | 701 |
| `task_id` Block | `1` | 770 |

### 4.7 Comandos Monitor Mode aceptados por el simulador

`BLOCKMODE`, `STATUS`, `DIR`, `SUMMARY`, `TIME`, `TIME <...>`, `AQ ON`, `AQ OFF`, `AQ DVM`, `AQ FT`, `AQ SRT`, `TX <archivo>`; cualquier otro texto responde `OK (<cmd>)`. Entrada/salida de Block Mode: la secuencia `\\\` + `CR` (tres barras invertidas) despierta el prompt `*`.

---

## 5. API — Clases

### 5.1 `EstadoEquipoAltus` (`@dataclass`, línea 103)

Propósito: instantánea del equipo tras `STATUS`. Sin herencia. Todos los campos tienen default, por lo que `EstadoEquipoAltus()` es válido.

| Atributo | Tipo | Default | Significado |
|---|---|---|---|
| `tiempo_sistema` | `datetime` | `EPOCA_ALTUS` (1980-01-01) | Reloj del equipo, **naive**, referido a época Altus |
| `numero_serie` | `int` | `0` | S/N |
| `num_eventos` | `int` | `0` | Eventos almacenados |
| `errores_grabacion` | `int` | `0` | Contador de errores |
| `adquisicion_activa` | `bool` | `False` | Bit `0x01` |
| `disparo_stream` | `bool` | `False` | Bit `0x02` |
| `disparo_externo` | `bool` | `False` | Bit `0x10` |
| `alarma_activa` | `bool` | `False` | Bit `0x08` |
| `bateria_v` | `float` | `0.0` | Voltios (décimas/10) |
| `bateria_cargando` | `bool` | `False` | `bat == 0` |
| `hardware_ok` | `bool` | `True` | `hw == 0` |
| `disco_a_libre` | `str` | `"N/A"` | Texto legible (4.5) |
| `disco_b_libre` | `str` | `"N/A"` | Texto legible |
| `station_id` | `str` | `""` | Hasta 5 caracteres Latin-1 |
| `fuente_reloj` | `str` | `"Unknown"` | Texto de `FUENTES_RELOJ_ALTUS` |
| `temperatura_c` | `Optional[float]` | `None` | **Nunca poblado** |
| `gps_latitud` | `Optional[float]` | `None` | **Nunca poblado** |
| `gps_longitud` | `Optional[float]` | `None` | **Nunca poblado** |
| `gps_altitud_m` | `Optional[int]` | `None` | **Nunca poblado** |

Sin métodos propios.

### 5.2 `EntradaDirectorioAltus` (`@dataclass`, línea 127)

Propósito: una fila del listado remoto. Sin herencia.

| Atributo | Tipo | Default | Significado |
|---|---|---|---|
| `nombre` | `str` | — (obligatorio) | Nombre remoto, p. ej. `IN001.EVT` |
| `tamano_bytes` | `int` | `0` | Tamaño declarado; `0` si el listado no lo trae |
| `fecha_texto` | `str` | `""` | **Nunca poblado** por `listar_archivos`; la UI muestra `unidad` en su lugar |
| `unidad` | `str` | `"A:"` | Unidad; `listar_archivos` no la modifica (siempre `"A:"`) |

Sin métodos propios.

### 5.3 `TransporteBase` (línea 279)

Interfaz abstracta "de facto" (no usa `abc.ABC`): todos los métodos lanzan `NotImplementedError` salvo `limpiar_buffers`, que es no-op. Atributos: ninguno. Contrato:

| Método (literal) | Comportamiento esperado |
|---|---|
| `abrir(self) -> None` | Abre el enlace; propaga la excepción del SO |
| `cerrar(self) -> None` | Cierra y libera; debe ser idempotente |
| `esta_abierto(self) -> bool` | Estado del enlace |
| `escribir(self, datos: bytes) -> int` | Envía todo; devuelve bytes escritos |
| `leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | Devuelve **hasta** `nbytes`; `b""` si no hay datos en el plazo |
| `limpiar_buffers(self) -> None` | Descarta buffers de entrada/salida (no-op por defecto) |

### 5.4 `TransporteSerial(TransporteBase)` (línea 300)

Propósito: RS-232 / USB-Serial con `pyserial`.

Atributos públicos: `puerto: str`, `baudios: int`, `timeout_s: float`, `rtscts: bool`; privado `_ser` (`serial.Serial | None`).

| Método (literal) | Comportamiento |
|---|---|
| `__init__(self, puerto: str, baudios: int = 19200, timeout_s: float = 1.5, rtscts: bool = False)` | Solo guarda parámetros; no abre el puerto |
| `abrir(self) -> None` | `RuntimeError("La librería 'pyserial' no está instalada en este entorno Python.")` si `serial is None`; si no, `serial.Serial(port=..., baudrate=..., bytesize=EIGHTBITS, parity=PARITY_NONE, stopbits=STOPBITS_ONE, timeout=..., rtscts=...)`. **No** captura `SerialException` (puerto ocupado/inexistente) |
| `cerrar(self) -> None` | Cierra si existe y fuerza `_ser = None` en `finally` |
| `esta_abierto(self) -> bool` | `_ser is not None and _ser.is_open` |
| `escribir(self, datos: bytes) -> int` | `RuntimeError("Puerto serial cerrado.")` si no está abierto; `int(self._ser.write(datos))` |
| `leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | Devuelve `b""` si está cerrado; **modifica `self._ser.timeout = timeout_s` en cada llamada** y lee bloqueando hasta ese plazo |
| `limpiar_buffers(self) -> None` | `reset_input_buffer()` + `reset_output_buffer()` si está abierto |

### 5.5 `TransporteTCP(TransporteBase)` (línea 349)

Propósito: enlace TCP a un Serial-to-Ethernet.

Atributos: `host: str`, `puerto: int`, `timeout_s: float`; privado `_sock: Optional[socket.socket]`.

| Método (literal) | Comportamiento |
|---|---|
| `__init__(self, host: str, puerto: int = 4001, timeout_s: float = 2.0)` | Guarda parámetros |
| `abrir(self) -> None` | `socket.create_connection((host, puerto), timeout)` + `settimeout`; propaga `ConnectionRefusedError`/`socket.gaierror` |
| `cerrar(self) -> None` | `close()` y `_sock = None` |
| `esta_abierto(self) -> bool` | **Solo** `_sock is not None`; no detecta cierre por el par |
| `escribir(self, datos: bytes) -> int` | `RuntimeError("Socket TCP cerrado.")`; `sendall` y devuelve `len(datos)` |
| `leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | Fija `settimeout`; `recv(nbytes)`; `socket.timeout` → `b""`. Un cierre del par también produce `b""` (indistinguible) |

No sobrescribe `limpiar_buffers` (hereda el no-op).

### 5.6 `TransporteSimuladorAltus(TransporteBase)` (línea 387) — ver §7

Atributos privados: `_abierto`, `_modo_bloque`, `_rx_buf: bytearray` (lo que "llega" al PC), `_tx_acum: bytearray` (lo que el PC escribió y aún no se procesó), `_acq_on`, `_station_id` (`"CUEN"`), `_serial_number` (`1042`), `_hora_sistema`, `_archivos: Dict[str, bytes]`, `_archivo_abierto`, `_offset_archivo`, `_xmodem_cola: Optional[List[bytes]]`, `_xmodem_idx`, `_par_bytes`.

| Método (literal) | Comportamiento |
|---|---|
| `__init__(self, archivo_evt_muestra: Optional[Path] = None)` | Si el archivo existe: lo publica como `IN001.EVT` y toma `datos_evt[16:16+2040]` como `.PAR`. Si no: construye un `ParametrosAltusPAR` (Etna, `CUEN`, `SIMULADOR RSA`, sps 200, pre 10, post 15, canales 1-3), lo serializa con `escribir_par(..., incluir_tag=False)` en un temporal y fabrica `SIM001.EVT` = TAG 16 B + 2040 B de `.PAR` |
| `abrir(self) -> None` | `_abierto = True`, limpia `_rx_buf` y `_tx_acum` |
| `cerrar(self) -> None` | `_abierto = False` |
| `esta_abierto(self) -> bool` | `_abierto` |
| `limpiar_buffers(self) -> None` | Solo limpia `_rx_buf` |
| `escribir(self, datos: bytes) -> int` | Máquina de estados completa: (a) si hay cola XMODEM, responde a `C`/`ACK`/`NAK`/`CAN`; (b) si detecta `0xC0` o está en modo bloque, acumula y procesa la trama; (c) si no, acumula y parte por `\r`/`\n` para `_procesar_monitor_cmd`. `RuntimeError("Simulador Altus cerrado.")` si `_abierto` es falso |
| `leer(self, nbytes: int = 1, timeout_s: float = 1.0)` | Devuelve hasta `nbytes` de `_rx_buf`; `b""` si vacío o cerrado. **Ignora `timeout_s`** (no bloquea) |
| `_procesar_monitor_cmd(self, linea: str) -> None` | Responde a los comandos ASCII de 4.7 y encola la respuesta en `_rx_buf` |
| `_procesar_block_mode(self, trama: bytes) -> None` | Desempaqueta la petición, genera la respuesta correspondiente (PING, GETSTATUS, GETPARMS, SETPARMS, ACQSTART/STOP, TIME, OPENDIR, GETDIR, OPENFILE, GETFILE, CLOSEFILE; default ACK) y la encola |

### 5.7 `ClienteMonitorAltus` (línea 653)

Propósito: cliente ASCII de Monitor Mode. **No** hereda de nada. Atributo: `tx: TransporteBase`.

| Método (literal) | Comportamiento |
|---|---|
| `__init__(self, transporte: TransporteBase)` | Guarda `tx` |
| `entrar_monitor_mode(self, timeout_s: float = 1.5) -> str` | Escribe `\\\` + `CR` (`b"\\\\\\\r"`, 3 barras) y lee hasta prompt |
| `enviar_comando(self, comando: str, timeout_s: float = 2.0) -> str` | `(comando.strip() + "\r").encode("latin-1", errors="ignore")` y lee hasta prompt |
| `_leer_hasta_prompt(self, timeout_s: float = 2.0) -> str` | Bucle con `time.monotonic()`; lee `1024 B` con `timeout_s=0.15`; termina si el texto acumulado, tras `rstrip()`, termina en `*`, `EDIT>` o `DG>`; si hubo buffer y una lectura devuelve vacío, corta y devuelve lo acumulado; devuelve `str` Latin-1 |
| `entrar_block_mode(self) -> str` | `enviar_comando("BLOCKMODE", timeout_s=1.0)` |
| `recibir_xmodem(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None, max_reintentos: int = 10) -> Path` | Envía `TX <nombre>\r`, `sleep(0.05)`, solicita `C`, y recibe bloques SOH/STX validando `seq+~seq == 0xFF` y CRC16; ACK por bloque, `NAK` ante error, `EOT` → ACK y fin; `CAN` → `RuntimeError`; bucle `while ... else` → `TimeoutError` si se agotan los reintentos. Escribe `bytes(recibido)` **tal cual** en `destino` y devuelve el `Path` |
| `_leer_exacto(self, n: int, timeout_s: float = 2.0) -> bytes` | Acumula hasta `n` bytes o deadline (`leer(restante, 0.2)`); devuelve lo que haya (puede ser incompleto) |

### 5.8 `ClienteBlockModeAltus` (línea 767)

Propósito: cliente binario Block Mode. Atributos: `tx: TransporteBase`, `task_id: int` (default 1), `_seq: int` (arranca en 0).

| Método (literal) | Comportamiento |
|---|---|
| `__init__(self, transporte: TransporteBase, task_id: int = 1)` | Guarda transporte y `task_id` |
| `_siguiente_seq(self) -> int` | `_seq = (_seq + 1) & 0xFF`; si resulta 0 lo fuerza a 1 (el 0 nunca se usa) |
| `intercambiar_paquete(self, tipo_cmd: int, payload: bytes = b"", timeout_s: float = 3.0, reintentos: int = 3) -> Tuple[int, bytes]` | Reenvía la **misma** trama hasta `reintentos` veces; devuelve `(tipo_rx, payload)`; `TimeoutError(f"Sin respuesta válida en Block Mode (cmd=0x{tipo_cmd:02X}): {ultimo_error}")` si todas fallan. **No** valida `seq`/`src`/`dst` de la respuesta ni purga el buffer entre intentos |
| `_leer_trama(self, timeout_s: float = 3.0) -> bytes` | Sincroniza en el primer `0xC0`, acumula hasta el siguiente `0xC0` y devuelve la trama con delimitadores; `TimeoutError("Timeout esperando cierre de trama Block Mode (0xC0).")` |
| `ping(self) -> bool` | `PKC_PING`; `True` si la respuesta es `PKR_PING` **o** `PKR_ACK` |
| `obtener_status(self) -> EstadoEquipoAltus` | `PKC_GETSTATUS`; exige `PKR_STATUS` o `ValueError("Respuesta inesperada a PKC_GETSTATUS: 0x..")`; delega en `decodificar_status_info` |
| `descargar_parametros(self) -> ParametrosAltusPAR` | `PKC_GETPARMS` con `timeout_s=5.0`; exige `PKR_PARMS`; `leer_par(payload)` |
| `subir_parametros(self, par: ParametrosAltusPAR) -> bool` | Serializa a temporal con `escribir_par(par, tmp, incluir_tag=False)` (2040/2736 B **sin** TAG), envía `PKC_SETPARMS` (`timeout_s=5.0`); `True` si `PKR_ACK` |
| `adquisicion(self, activar: bool) -> bool` | `PKC_ACQSTART`/`PKC_ACQSTOP`; `True` si `PKR_ACK` |
| `sincronizar_hora(self, dt: Optional[datetime] = None) -> bool` | `objetivo = dt or datetime.utcnow()`; `segs = max(0, int((objetivo - EPOCA_ALTUS).total_seconds()))`; envía `pack(">L", segs)` con `PKC_TIME`; `True` si `PKR_ACK` |
| `listar_archivos(self) -> List[EntradaDirectorioAltus]` | `PKC_OPENDIR` (sin leer respuesta) + `PKC_GETDIR` (`timeout_s=4.0`); parsea el payload como texto Latin-1 línea a línea: `NOMBRE:TAMANO` → `EntradaDirectorioAltus(nombre, tamano_bytes=int(...))`; línea sin `:` → `EntradaDirectorioAltus(nombre)`. **Nunca envía `PKC_CLOSEDIR`** |
| `descargar_archivo(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None) -> Path` | `mkdir(parents=True, exist_ok=True)`; `PKC_OPENFILE` con `nombre + b"\x00"` (respuesta **ignorada**); bucle `PKC_GETFILE` (`timeout_s=4.0`) acumulando hasta `tipo != PKR_FILE` o payload vacío; `finally` con `PKC_CLOSEFILE` (excepciones silenciadas); escribe el archivo y devuelve el `Path` |

---

## 6. API — Funciones

Tabla completa: 6 funciones de módulo + 47 métodos (incluidos privados y `__init__`). Total de definiciones `class`/`def`: **61** (8 clases, 53 callables).

| # | Firma (literal) | Parámetros | Retorno | Excepciones | Efectos secundarios |
|---|---|---|---|---|---|
| 1 | `listar_puertos_seriales() -> List[Tuple[str, str]]` | — | Lista `(device, description)` ordenada por puerto; `[]` si falta `pyserial` | Propaga errores de `serial.tools.list_ports` (no capturados) | Enumera hardware COM del sistema |
| 2 | `calcular_crc16_ccitt(datos: bytes) -> int` | `datos` | `int` 0..65535 (CRC-16/XMODEM) | — | CPU O(8n); sin E/S |
| 3 | `empaquetar_block_mode(tipo: int, seq_no: int, payload: bytes = b"", source: int = 1, destination: int = 0) -> bytes` | ver firma | Trama `bytes` completa con delimitadores | `struct.error` si `len(payload) > 65535` | Ninguno |
| 4 | `desempaquetar_block_mode(trama: bytes) -> Tuple[int, int, int, int, bytes]` | `trama` | `(typeCode, seqNo, source, destination, payload)` | `ValueError` (vacía; escape incompleto; `< 10 B`; checksum inválido) | Ninguno |
| 5 | `_decodificar_espacio_disco(word: int) -> str` | `word` | Texto (`"No listo"`, `"N KB"`, …) | — | Ninguno |
| 6 | `decodificar_status_info(payload: bytes) -> EstadoEquipoAltus` | `payload` ≥ 24 B | `EstadoEquipoAltus` | `ValueError(f"Payload STATUS_INFO incompleto ({n} < 24 B).")` | Ninguno |
| 7 | `TransporteBase.abrir(self) -> None` | — | — | `NotImplementedError` | — |
| 8 | `TransporteBase.cerrar(self) -> None` | — | — | `NotImplementedError` | — |
| 9 | `TransporteBase.esta_abierto(self) -> bool` | — | — | `NotImplementedError` | — |
| 10 | `TransporteBase.escribir(self, datos: bytes) -> int` | `datos` | — | `NotImplementedError` | — |
| 11 | `TransporteBase.leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | ver firma | — | `NotImplementedError` | — |
| 12 | `TransporteBase.limpiar_buffers(self) -> None` | — | `None` | — | **No-op** |
| 13 | `TransporteSerial.__init__(self, puerto: str, baudios: int = 19200, timeout_s: float = 1.5, rtscts: bool = False)` | ver firma | — | — | Ninguno (no abre) |
| 14 | `TransporteSerial.abrir(self) -> None` | — | `None` | `RuntimeError` sin `pyserial`; `serial.SerialException` (puerto ocupado/inexistente) | **Abre el puerto físico** |
| 15 | `TransporteSerial.cerrar(self) -> None` | — | `None` | Propaga errores de `close()` | Cierra el puerto |
| 16 | `TransporteSerial.esta_abierto(self) -> bool` | — | `bool` | — | — |
| 17 | `TransporteSerial.escribir(self, datos: bytes) -> int` | `datos` | Bytes escritos | `RuntimeError("Puerto serial cerrado.")` | **Escritura en puerto** |
| 18 | `TransporteSerial.leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | ver firma | `bytes` (posible `b""`) | — | **Lectura bloqueante** + muta `_ser.timeout` |
| 19 | `TransporteSerial.limpiar_buffers(self) -> None` | — | `None` | — | **Descarta buffers del driver** |
| 20 | `TransporteTCP.__init__(self, host: str, puerto: int = 4001, timeout_s: float = 2.0)` | ver firma | — | — | Ninguno |
| 21 | `TransporteTCP.abrir(self) -> None` | — | `None` | `ConnectionRefusedError`, `socket.gaierror`, `socket.timeout` | **Abre socket TCP** |
| 22 | `TransporteTCP.cerrar(self) -> None` | — | `None` | — | Cierra socket |
| 23 | `TransporteTCP.esta_abierto(self) -> bool` | — | `bool` (no fiable tras cierre remoto) | — | — |
| 24 | `TransporteTCP.escribir(self, datos: bytes) -> int` | `datos` | `len(datos)` | `RuntimeError("Socket TCP cerrado.")`, `BrokenPipeError` | **Envío por red** |
| 25 | `TransporteTCP.leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | ver firma | `bytes` (posible `b""`) | — | **Lectura de red** con `settimeout` |
| 26 | `TransporteSimuladorAltus.__init__(self, archivo_evt_muestra: Optional[Path] = None)` | ver firma | — | Propaga errores de `read_bytes`/`escribir_par`/`leer_par` | **Crea y borra un temporal `.PAR`** en `%TEMP%`; lee el `.EVT` de muestra |
| 27 | `TransporteSimuladorAltus.abrir(self) -> None` | — | `None` | — | Limpia buffers internos |
| 28 | `TransporteSimuladorAltus.cerrar(self) -> None` | — | `None` | — | — |
| 29 | `TransporteSimuladorAltus.esta_abierto(self) -> bool` | — | `bool` | — | — |
| 30 | `TransporteSimuladorAltus.limpiar_buffers(self) -> None` | — | `None` | — | Limpia `_rx_buf` |
| 31 | `TransporteSimuladorAltus.escribir(self, datos: bytes) -> int` | `datos` | `len(datos)` | `RuntimeError("Simulador Altus cerrado.")`, `ValueError` desde `desempaquetar_block_mode` | **Genera respuestas** en `_rx_buf` |
| 32 | `TransporteSimuladorAltus._procesar_monitor_cmd(self, linea: str) -> None` | `linea` | `None` | `UnicodeDecodeError` improbable (usa `latin-1`) | Encola respuesta ASCII |
| 33 | `TransporteSimuladorAltus._procesar_block_mode(self, trama: bytes) -> None` | `trama` | `None` | `ValueError` (checksum), `struct.error` | Muta `_acq_on`, `_hora_sistema`, `_archivo_abierto`, `_offset_archivo`, `_par_bytes`, `_station_id` |
| 34 | `TransporteSimuladorAltus.leer(self, nbytes: int = 1, timeout_s: float = 1.0) -> bytes` | ver firma | `bytes` | — | Consume `_rx_buf`; **no bloquea** |
| 35 | `ClienteMonitorAltus.__init__(self, transporte: TransporteBase)` | — | — | — | — |
| 36 | `ClienteMonitorAltus.entrar_monitor_mode(self, timeout_s: float = 1.5) -> str` | `timeout_s` | Texto recibido | Propaga errores del transporte | **Escritura/lectura de puerto** (bloqueante hasta timeout) |
| 37 | `ClienteMonitorAltus.enviar_comando(self, comando: str, timeout_s: float = 2.0) -> str` | ver firma | Texto recibido | idem | **Escritura/lectura bloqueante** |
| 38 | `ClienteMonitorAltus._leer_hasta_prompt(self, timeout_s: float = 2.0) -> str` | `timeout_s` | Texto acumulado | — | **Bucle de lectura** (CPU alta si el transporte no bloquea) |
| 39 | `ClienteMonitorAltus.entrar_block_mode(self) -> str` | — | Texto del prompt | idem 36 | Envía `BLOCKMODE` |
| 40 | `ClienteMonitorAltus.recibir_xmodem(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None, max_reintentos: int = 10) -> Path` | ver firma | `Path` del archivo escrito | `RuntimeError` (CAN remoto), `TimeoutError`, `OSError` de escritura | **E/S de puerto + escritura en disco**; invoca el callback con bytes acumulados |
| 41 | `ClienteMonitorAltus._leer_exacto(self, n: int, timeout_s: float = 2.0) -> bytes` | ver firma | `bytes` (posible incompleto) | — | **Lectura bloqueante** acotada |
| 42 | `ClienteBlockModeAltus.__init__(self, transporte: TransporteBase, task_id: int = 1)` | ver firma | — | — | — |
| 43 | `ClienteBlockModeAltus._siguiente_seq(self) -> int` | — | `1..255` | — | Muta `_seq` |
| 44 | `ClienteBlockModeAltus.intercambiar_paquete(self, tipo_cmd: int, payload: bytes = b"", timeout_s: float = 3.0, reintentos: int = 3) -> Tuple[int, bytes]` | ver firma | `(tipo_rx, payload_rx)` | `TimeoutError` | **Hasta `reintentos` escrituras + lecturas bloqueantes** (peor caso ≈ `reintentos × timeout_s`) |
| 45 | `ClienteBlockModeAltus._leer_trama(self, timeout_s: float = 3.0) -> bytes` | `timeout_s` | Trama con `0xC0` extremos | `TimeoutError` | **Lectura bloqueante** |
| 46 | `ClienteBlockModeAltus.ping(self) -> bool` | — | `bool` | `TimeoutError` | I/O de puerto |
| 47 | `ClienteBlockModeAltus.obtener_status(self) -> EstadoEquipoAltus` | — | `EstadoEquipoAltus` | `TimeoutError`, `ValueError` | I/O de puerto |
| 48 | `ClienteBlockModeAltus.descargar_parametros(self) -> ParametrosAltusPAR` | — | `ParametrosAltusPAR` | `TimeoutError`, `ValueError`, más las de `leer_par` | I/O de puerto |
| 49 | `ClienteBlockModeAltus.subir_parametros(self, par: ParametrosAltusPAR) -> bool` | `par` | `bool` | `TimeoutError`, las de `escribir_par` | **Temporal en `%TEMP%`** creado y borrado; I/O de puerto |
| 50 | `ClienteBlockModeAltus.adquisicion(self, activar: bool) -> bool` | `activar` | `bool` | `TimeoutError` | **Cambia el estado del equipo** |
| 51 | `ClienteBlockModeAltus.sincronizar_hora(self, dt: Optional[datetime] = None) -> bool` | `dt` | `bool` | `TimeoutError` | **Cambia el reloj del equipo**; usa `datetime.utcnow()` |
| 52 | `ClienteBlockModeAltus.listar_archivos(self) -> List[EntradaDirectorioAltus]` | — | Lista (posiblemente vacía) | `TimeoutError`, `ValueError` de `int()` si el tamaño no es numérico | I/O de puerto; deja el directorio abierto en el equipo |
| 53 | `ClienteBlockModeAltus.descargar_archivo(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None) -> Path` | ver firma | `Path` escrito | `TimeoutError`, `OSError` | **Crea directorios, escribe archivo**, I/O de puerto, callback de progreso |

---

## 7. Modo simulador

`TransporteSimuladorAltus` es un **doble de pruebas** que implementa el mismo contrato `TransporteBase` sin hardware, pensado para validar la UI y los clientes en Windows 11 (el docstring lo declara explícitamente, líneas 387-392). La UI lo selecciona con el índice 2 del combo de conexión (`quicktalk_rsa.py:200-201`) y **no** le pasa archivo de muestra, por lo que opera con datos sintéticos.

### 7.1 Datos que fabrica

| Elemento | Valor |
|---|---|
| `station_id` | `"CUEN"` |
| `numero_serie` | `1042` |
| Reloj | `datetime.now()` (hora **local**, no UTC) |
| Adquisición | `ON` por defecto (`_acq_on = True`) |
| Batería | 13.4 V (`bat = 134`), `hardware_ok = True` |
| Disco A / B | `"64 MB"` / `"No listo"` |
| Eventos | `STATUS` reporta `len(self._archivos)` (1 archivo) |
| Fuente de reloj | `3` → `"Internal GPS"` |
| Archivo por defecto | `SIM001.EVT` = TAG de 16 B (`>cBBBLHHHH`) + 2040 B de `.PAR` (Etna, sps 200, pre 10 s, post 15 s, canales 1-3, `site_id="SIMULADOR RSA"`, comentario `"ETNA SIMULADO WINDOWS 11"`) |
| Con `archivo_evt_muestra` | Publica el `.EVT` real como `IN001.EVT` y usa sus bytes `[16:2056]` como `.PAR` |

`SUMMARY` inventa `Peak=0.0124 g` y una fecha fija `2026-11-29 09:30`; `AQ DVM` devuelve voltajes fijos (`Ch1=+0.0012V`, `Ch2=-0.0008V`, `Ch3=+0.0005V`, `Batt=13.4V`); `AQ FT`/`AQ SRT` responden siempre `completed: PASS (0 errors)`.

### 7.2 Respuestas Block Mode

| Petición | Respuesta simulada |
|---|---|
| `PKC_PING` (0x08) | `PKR_PING` con payload `b"ALTUS_SIM"` |
| `PKC_GETSTATUS` (0x03) | `PKR_STATUS` con `STATUS_INFO` de 24 B coherente con 4.4 |
| `PKC_GETPARMS` (0x01) | `PKR_PARMS` con los 2040 B de `_par_bytes` |
| `PKC_SETPARMS` (0x02) | Si el payload mide 2040/2736 lo adopta y refresca `_station_id` vía `leer_par`; responde `PKR_ACK` + `pack(">H", 0)` |
| `PKC_ACQSTART` / `PKC_ACQSTOP` | Cambia `_acq_on`; `PKR_ACK` + `0` |
| `PKC_TIME` (0x1A) | Si el payload trae ≥ 4 B, fija `_hora_sistema` desde la época Altus; `PKR_ACK` |
| `PKC_OPENDIR` | `PKR_ACK` + `0` |
| `PKC_GETDIR` | `PKR_DIR` con texto `NOMBRE:TAMANO\n...` (formato propio, no binario oficial) |
| `PKC_OPENFILE` | `PKR_ACK` + `pack(">L", tamaño)` si existe; `PKR_ACK` + `pack(">H", 1)` si no |
| `PKC_GETFILE` | `PKR_FILE` con bloques de **1024 B**; vacío al agotar |
| `PKC_CLOSEFILE` | `PKR_ACK`; limpia `_archivo_abierto` |
| Cualquier otro | `PKR_ACK` + `0` |

### 7.3 XMODEM en el simulador

Al recibir `TX <nombre>` arma la cola de bloques de **128 B** (`SOH + seq + ~seq + datos rellenados con 0x1A + CRC16`) y luego responde a los bytes de control del cliente: `C`/`ACK` → entrega el bloque siguiente; al agotarse, entrega `EOT`; `NAK` → reenvía el bloque anterior; `CAN` → aborta. **Nunca emite bloques de 1024 B (`XM_STX`)**, aunque el cliente sí los soporta en recepción.

### 7.4 Para qué sirve

- Probar la UI completa (estado, adquisición, hora, terminal Monitor, listado, descarga Block y XMODEM, lectura/escritura de `.PAR`) sin riesgo operativo.
- Reproducir el flujo de descarga `SIM001.EVT` de punta a punta (el `.EVT` sintético debe ser legible por `kinemetrics_evt.leer_evt`).
- Servir de referencia ejecutable del protocolo (framing, checksum, paginación de `GETFILE`).

---

## 8. Ejemplos de uso

**a) Simulador + consulta de estado**

```python
from kinemetrics_comm import TransporteSimuladorAltus, ClienteBlockModeAltus

tx = TransporteSimuladorAltus()
tx.abrir()
try:
    block = ClienteBlockModeAltus(tx, task_id=1)
    est = block.obtener_status()
    print(est.station_id, est.numero_serie, est.bateria_v, est.disco_a_libre)
finally:
    tx.cerrar()
```

**b) Descarga por Block Mode**

```python
from pathlib import Path
tx = TransporteSimuladorAltus()
tx.abrir()
block = ClienteBlockModeAltus(tx)
for ent in block.listar_archivos():
    print(ent.nombre, ent.tamano_bytes)
block.descargar_archivo("SIM001.EVT", Path("C:/temp/SIM001.EVT"),
                        callback_progreso=lambda n: print(n, "bytes"))
tx.cerrar()
```

**c) Serial real con Monitor Mode + XMODEM**

```python
from kinemetrics_comm import TransporteSerial, ClienteMonitorAltus

tx = TransporteSerial(puerto="COM5", baudios=19200, timeout_s=1.5)
tx.abrir()
try:
    mon = ClienteMonitorAltus(tx)
    print(mon.entrar_monitor_mode(timeout_s=1.5))
    print(mon.enviar_comando("STATUS", timeout_s=2.0))
    mon.recibir_xmodem("IN001.EVT", "C:/temp/IN001.EVT")
finally:
    tx.cerrar()
```

**d) TCP (Serial-to-Ethernet)**

```python
from kinemetrics_comm import TransporteTCP, ClienteBlockModeAltus
tx = TransporteTCP(host="192.168.1.50", puerto=4001, timeout_s=2.0)
tx.abrir()
try:
    ok = ClienteBlockModeAltus(tx).ping()
finally:
    tx.cerrar()
```

**e) Framing de bajo nivel (sin transporte)**

```python
from kinemetrics_comm import empaquetar_block_mode, desempaquetar_block_mode, PKC_PING
trama = empaquetar_block_mode(PKC_PING, seq_no=7, payload=b"", source=1, destination=0)
assert trama[0] == 0xC0 and trama[-1] == 0xC0
tipo, seq, src, dst, payload = desempaquetar_block_mode(trama)
```

---

## 9. Riesgos, limitaciones y deuda técnica

### 9.1 Protocolo y framing

1. **Checksum Block Mode ≠ CRC16** (verificado, líneas 176-177 y 227): es suma de bytes mod 65536. Cualquier implementación que asuma CRC16-CCITT en Block Mode será incompatible con el firmware. El CRC16/XMODEM solo aplica a XMODEM.
2. **`desempaquetar_block_mode` usa `trama.strip(b"\xC0")`** (línea 198): elimina *todos* los `0xC0` iniciales y finales, no solo un par. Es tolerable con un solo frame porque un `0xC0` interno va escapado, pero impide procesar frames concatenados y enmascara tramas corruptas.
3. **`dataLen` no se valida** (línea 231-232): si el campo miente, `payload` queda truncado en silencio o el checksum falla; no hay comprobación `len(payload) == dlen`.
4. **`_leer_trama` corta en el primer `0xC0` "crudo"** (línea 810-816): correcto solo si el par escapa siempre; no valida que el byte siguiente a `0x5C` sea `0xDD`/`0xDC`.
5. **`intercambiar_paquete` no valida el `seqNo` de la respuesta** (línea 797 descarta `_seq_rx`) ni vacía el buffer entre reintentos: una respuesta tardía del intento *n* puede ser aceptada como respuesta del intento *n+1*, devolviendo un payload de otro comando.
6. **Aceptación de `PKR_ACK` genérico**: `ping()` acepta `PKR_ACK` como éxito, por lo que un equipo que responda ACK a todo (o el simulador, que responde ACK a opcodes desconocidos) produce falsos positivos.
7. **Constantes muertas**: `PKC_MSG`, `PKC_DELETEFILE`, `PKC_CLOSEDIR`, `PKC_FT`, `PKC_TRIGGER`, `PKC_DETRIGGER`, `PKC_GETEVENTSUMMARY`, `PKC_EXTSTATUS`, `PKR_EXTSTATUS`, `PKR_EVENT_SUMMARY` no se usan en ningún camino.

### 9.2 Directorio y descarga de archivos

8. **`PKC_CLOSEDIR` nunca se envía** (líneas 860-875): el directorio remoto queda abierto en el equipo; operaciones posteriores pueden fallar o degradarse.
9. **El parseo de `PKR_DIR` es texto `NOMBRE:TAMANO`** (línea 865-872): es una convención del **simulador**, no un registro binario documentado de Altus. Contra hardware real este parseo es una **suposición no verificada** y probablemente falle.
10. **`descargar_archivo` ignora la respuesta de `PKC_OPENFILE`** (línea 885): si el archivo no existe (el simulador responde `pack(">H", 1)`), el bucle `GETFILE` termina de inmediato y el método **escribe un archivo vacío y lo reporta como éxito**. La UI muestra "Descarga completa" con 0 B.
11. **Sin verificación de tamaño ni de integridad**: no se compara el total recibido con el `tamano_bytes` del listado ni con el `uint32` de `OPENFILE`.
12. **`EntradaDirectorioAltus.fecha_texto` y `.unidad` nunca se pueblan** (`unidad` queda `"A:"` fijo), aunque la UI muestra la columna "Unidad".

### 9.3 XMODEM

13. **Bucle potencialmente infinito** (líneas 720-721): un byte de cabecera no reconocido hace `continue` **sin** incrementar `errores` y sin enviar `NAK`; si el equipo (o un ruido de línea) emite bytes basura de forma continua, el bucle no termina nunca.
14. **Padding sin recorte**: los bloques de 128/1024 B se escriben tal cual; el relleno `0x1A` del último bloque queda en el archivo destino. No hay negociación de tamaño (no es YMODEM) y el nombre/tamaño remoto no se usa para truncar.
15. **`callback_progreso` recibe bytes acumulados**, no un porcentaje (la UI lo ignora: pasa `None`).
16. **`recibir_xmodem` no entra por sí solo en Monitor Mode**: exige que el llamador haya ejecutado `entrar_monitor_mode()` (la UI lo hace en `_descargar_seleccionado_xmodem`).
17. **Solo recepción**: no existe envío XMODEM (no hay `subir_archivo`).

### 9.4 Transportes y concurrencia

18. **`TransporteSerial.leer` muta `self._ser.timeout` en cada llamada** (línea 340): no es reentrante ni seguro si dos hilos comparten el transporte; además pisa el `timeout` configurado en `abrir`.
19. **`TransporteTCP.esta_abierto` solo comprueba `is not None`** (línea 369): tras un cierre remoto devuelve `True` y las escrituras fallan con `BrokenPipeError`.
20. **`TransporteTCP.leer` no distingue EOF de timeout** (líneas 381-384): ambos devuelven `b""`, lo que convierte una desconexión en un `TimeoutError` genérico de Block Mode.
21. **El simulador no bloquea en `leer`** (líneas 640-646) e ignora `timeout_s`: `_leer_hasta_prompt` y `_leer_trama` giran en un **busy-loop** hasta agotar el deadline (CPU al 100 % durante hasta 3 s por operación). En hardware real no ocurre porque el puerto/socket sí bloquea.
22. **Sin reconexión automática**: si el enlace cae, hay que cerrar y volver a `abrir()`; `quicktalk_rsa` lo hace manualmente (`_desconectar` / `_conectar`).
23. **Bloqueo del hilo de UI**: todos los clientes son síncronos y `quicktalk_rsa` los invoca desde el hilo de Qt; una consulta con 3 reintentos × 3 s congela la ventana ~9 s. No hay `QThread` para comunicaciones.
24. **Sin locks**: `_seq`, `_tx_acum` y `_rx_buf` no están protegidos; el módulo no es thread-safe.

### 9.5 Reloj, batería y estado

25. **Mezcla de relojes**: `sincronizar_hora` usa `datetime.utcnow()` (naive UTC) mientras el simulador usa `datetime.now()` (local) y `decodificar_status_info` produce un `datetime` naive en época Altus. Si un llamador pasa una `datetime` local a `sincronizar_hora`, el reloj del equipo queda desplazado por el offset horario (Ecuador, UTC-5).
26. **`bat == 0` se interpreta como "cargando"** (línea 266): un equipo con batería realmente agotada/desconectada se reporta como "Cargando" con 0.0 V.
27. **Umbral `sys_sec < 3_000_000_000`** (línea 254) es una salvaguarda heurística sin referencia documental; fechas posteriores a ~2075 caen al valor `EPOCA_ALTUS`.
28. **`temperatura_c` y los tres campos GPS nunca se llenan**: la UI no los muestra, pero un consumidor futuro obtendría siempre `None`.

### 9.6 Parámetros `.PAR`

29. **Asimetría TAG**: `subir_parametros` envía 2040/2736 B **sin** TAG de 16 B, mientras que `descargar_parametros` acepta payload con o sin TAG (`leer_par` autodetecta). No está documentado si el firmware exige el TAG en `SETPARMS`.
30. **`TransporteSimuladorAltus` con `.EVT` de 18 canales**: toma siempre `datos_evt[16:16+2040]` (línea 412), por lo que un `.EVT` de 2736 B produce un `.PAR` truncado y un `SIM001` incoherente. Limitación real del simulador.
31. **Temporales en `%TEMP%`**: `subir_parametros` y el `__init__` del simulador escriben un `.PAR` temporal; si el proceso muere entre `NamedTemporaryFile` y `unlink`, queda basura en disco (el `finally` cubre el caso normal).

### 9.7 Diferencias Windows/Linux y entorno

32. **`listar_puertos_seriales()` vacío** (sin `pyserial`) lleva a la UI a ofrecer `COM1` y `127.0.0.1` como *fallback* (`quicktalk_rsa.py:157-159`), lo que produce un error de conexión engañoso en vez de un aviso de dependencia faltante.
33. **Puertos ocupados**: `TransporteSerial.abrir` no captura `SerialException`; el mensaje crudo de `pyserial` (p. ej. "Acceso denegado") se muestra en un `QMessageBox` sin traducción ni guía.
34. **Nombres `COM10+`**: se pasan tal cual a `pyserial`, que en Windows moderno los acepta; **no documentado en el código** para el caso `\\.\COMx`.
35. **Python 3.9**: el módulo usa `str | Path` en anotaciones (PEP 604) pero está protegido por `from __future__ import annotations` (línea 21), por lo que es válido en 3.9. `datetime.utcnow()` está deprecado desde 3.12 (no afecta a 3.9, pero es deuda futura).
36. **`pack(">H", len(payload))`** sin límite explícito: un `.PAR` mayor de 65535 B provocaría `struct.error` poco descriptivo.

---

## 10. Checklist de verificación

Verificación estática (sin hardware) — ejecutable desde `acel_rsa/src`:

- [ ] `python -m py_compile kinemetrics_comm.py` sin errores.
- [ ] `python -c "import kinemetrics_comm"` funciona **sin** `pyserial` instalado (el import debe tolerar `ImportError`).
- [ ] Cobertura de definiciones: `Select-String -Path kinemetrics_comm.py -Pattern '^(class |def |    def )'` devuelve **8 clases + 53 callables** (6 funciones de módulo + 47 métodos), todas documentadas en §5/§6.
- [ ] `calcular_crc16_ccitt(b"123456789") == 0x31C3` (vector de prueba CRC-16/XMODEM).
- [ ] `calcular_checksum_tag(b"\x01\x02\x03") == 6` (suma, **no** CRC) — confirma §4.1.
- [ ] Ida y vuelta de framing con payload que contenga `0xC0` y `0x5C`: `desempaquetar_block_mode(empaquetar_block_mode(...))` restituye el payload original y la trama contiene `5C DD` / `5C DC`.
- [ ] `desempaquetar_block_mode` lanza `ValueError` con checksum alterado, con trama de < 10 B y con escape final incompleto.
- [ ] `decodificar_status_info` lanza `ValueError` con 23 B y decodifica correctamente un payload de 24 B fabricado con `pack(">LHHHHBBHH5sB", ...)` (comprobar batería `134 → 13.4`, `hw=0 → hardware_ok`, `clk=3 → "Internal GPS"`).
- [ ] `_decodificar_espacio_disco`: `(1<<10) → "No listo"`, `(1<<12)|64 → "64 MB"`, `(1<<13)|2 → "2 GB"`, `(1<<11)|8 → "8 KB"`, `7 → "7 B"`.
- [ ] Simulador: `abrir()` → `ClienteBlockModeAltus.ping() is True` → `obtener_status().station_id == "CUEN"`.
- [ ] Simulador: `listar_archivos()` devuelve `SIM001.EVT`; `descargar_archivo("SIM001.EVT", tmp)` produce 2056 B (16 TAG + 2040 PAR) y `leer_evt` lo abre sin excepción.
- [ ] Simulador: `descargar_archivo("NOEXISTE.EVT", tmp)` → **hoy** escribe 0 B sin error (bug §9.2-10): verificar y decidir corrección.
- [ ] Simulador Monitor: `entrar_monitor_mode()` devuelve texto con `*`; `STATUS`, `DIR`, `SUMMARY`, `TIME`, `AQ DVM`, `AQ FT` responden; `BLOCKMODE` conmuta el modo.
- [ ] Simulador XMODEM: `recibir_xmodem("SIM001.EVT", tmp)` produce un archivo cuyo contenido comienza con el TAG `K` y cuyo tamaño es múltiplo de 128 (padding `0x1A` incluido).
- [ ] `subir_parametros(par)` → `True`; después `descargar_parametros().station_id` refleja el cambio (idempotencia del ciclo).
- [ ] `_siguiente_seq()` nunca devuelve 0 en 300 llamadas consecutivas.
- [ ] Timeout: `intercambiar_paquete` con un transporte "mudo" lanza `TimeoutError` tras exactamente `reintentos × timeout_s` (±20 %).
- [ ] Documento: Mermaid renderiza sin errores (sin paréntesis ni comillas conflictivas en etiquetas) y el frontmatter YAML tiene las 5 claves.

**Pendientes de verificación contra hardware real** (no comprobables en este repositorio):

- Semántica oficial de los bits de `drv0`/`drv1` (KB/MB/GB/"No listo") frente a `KWHDRS.H`.
- Formato binario real del payload de `PKR_DIR` (hoy se asume texto `NOMBRE:TAMANO`).
- Necesidad de `PKC_CLOSEDIR` y de incluir el TAG en `SETPARMS`.
- Comportamiento real de `seqNo` (si el firmware exige monotonía estricta o admite 0).
- Unidades y escala de `bat` y del campo `trg` en distintos modelos (Etna vs K2 vs Mt. Whitney).
