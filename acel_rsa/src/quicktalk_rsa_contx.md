---
proyecto: rsa_sismologia
tipo: contexto_tecnico
archivo: acel_rsa/src/quicktalk_rsa.py
temas: [quicktalk, kinemetrics_comm, altus, monitor_mode, block_mode, xmodem_crc, parametros_par, ssa_legado, kwsum, kwtc, kwtrig, kw2v1, pyqt5, uic_loadui]
generado: 2026-12-05
---
# `quicktalk_rsa.py` — Contexto Técnico

> Reemplazo PyQt5 de Kinemetrics QuickTalk (QTWIN): conexión serial/TCP/simulada con acelerógrafos Altus, Monitor Mode, Block Mode, descarga XMODEM-CRC, edición de `.PAR` y utilidades `.EVT`/`.SSA` en una sola ventana.

**Ruta**: `C:\Proyectos\rsa_sismologia\acel_rsa\src\quicktalk_rsa.py`
**UI**: `acel_rsa/src/ui/quicktalk_rsa.ui` (ventana principal) y `acel_rsa/src/ui/ayuda_quicktalk_rsa.ui` (diálogo de ayuda), ambas con `uic.loadUi`
**LOC**: 580 | **Entorno**: Python 3.9 + PyQt5 (`C:\entornos\sismologia_py39_v2`)
**Lanzador**: `acel_rsa\lanzar_quicktalk_rsa.bat`
**Proceso**: `pythonw.exe ...\src\quicktalk_rsa.py` (sin consola); si `errorlevel` ≥ 1 el `.bat` reintenta con `python.exe` y hace `pause`. `main()` devuelve `app.exec_()` y `raise SystemExit(main())` propaga el código de salida. El `.bat` fija `cd /d "C:\Proyectos\rsa_sismologia\acel_rsa"` (importante: define la carpeta de trabajo por defecto de las descargas). No acepta argumentos.

---

## 1. Propósito y alcance

Interfaz gráfica única que sustituye a la suite Kinemetrics de comunicaciones y utilidades:

1. **Conexión**: `Serial (RS-232/USB)`, `TCP/IP (Serial-Ethernet)` o `Simulador Altus (Offline)`.
2. **Estado y control**: `STATUS` del equipo (estación, S/N, reloj y fuente, adquisición, batería, eventos, discos A/B), `AQ ON/OFF`, sincronización de reloj UTC, `AQ DVM`, `AQ FT`, `AQ SRT`.
3. **Terminal Monitor Mode**: consola libre con despertar por secuencia `\\\` + CR.
4. **Archivos**: listado remoto (`DIR`) y descarga por Block Mode o XMODEM-CRC.
5. **Parámetros `.PAR`**: leer del equipo, abrir `.PAR`/`.EVT`, editar los campos principales, guardar `.PAR`, exportar `.FPR` y enviar al equipo (`PKC_SETPARMS`).
6. **Utilidades offline**: `KWSUM`, `KWTC`, `KWTRIG`, `KW2V1`, `SSA → ASCII`, `SSA → EVT + MiniSEED`.

Fuera de alcance: análisis acelerográfico (eso es `app_acel_rsa.py`) y escritura de `.EVT` Altus salvo en la conversión SSA (delegada a `kinemetrics_ssa`).

---

## 2. Arquitectura y flujo

```mermaid
flowchart TD
    A["VentanaQuickTalkRSA (uic.loadUi)"] --> B["_refrescar_puertos(): listar_puertos_seriales()"]
    B --> C["_conectar()"]
    C -->|"cmb_tipo_conexion = 0"| D["TransporteSerial"]
    C -->|"= 1"| E["TransporteTCP"]
    C -->|"= 2"| F["TransporteSimuladorAltus"]
    D --> G["tx.abrir()"]
    E --> G
    F --> G
    G --> H["ClienteMonitorAltus + ClienteBlockModeAltus"]
    H --> I["Pestaña Estado: obtener_status / adquisicion / sincronizar_hora"]
    H --> J["Terminal: entrar_monitor_mode + enviar_comando"]
    H --> K["Archivos: listar_archivos + descargar_archivo o recibir_xmodem"]
    H --> L["Parámetros: descargar_parametros / subir_parametros"]
    M["Utilidades offline: leer_evt, leer_par, leer_ssa"] --> N["txt_salida_util / txt_vista_fpr"]
    O["Botón Ayuda o F1"] --> P["DialogoAyudaQuickTalk (ayuda_quicktalk_rsa.ui)"]
    P --> Q["MANUAL_DE_USO_QUICKTALK_RSA.md (setMarkdown)"]
```

Ciclo de vida:

1. `__init__` verifica `RUTA_UI`, `uic.loadUi`, icono, estado `None`, carpeta de descarga por defecto, `_refrescar_puertos()`, `_conectar_senales()`, `_actualizar_estado_controles(False)`.
2. Toda la E/S serie/TCP es **síncrona y en el hilo de la GUI**; no hay `QThread` ni `threading` (`grep QThread|threading` → sin coincidencias). Los timeouts de `kinemetrics_comm` (1,5–5 s por paquete, hasta 10 reintentos XMODEM) se suman y congelan la ventana.
3. `closeEvent` cierra el enlace antes de destruir la ventana.

---

## 3. Dependencias

**Biblioteca estándar**: `datetime`, `pathlib.Path`, `sys`, `typing.Optional`.

**Terceros**: `PyQt5` (`QtCore`, `QtGui`, `QtWidgets`, `uic`). No importa `numpy` directamente.

**Módulos locales** (insertando `RUTA_SRC` en `sys.path`):

| Módulo | Símbolos importados | Rol |
| :--- | :--- | :--- |
| `kinemetrics_comm` | `ClienteBlockModeAltus`, `ClienteMonitorAltus`, `TransporteBase`, `TransporteSerial`, `TransporteSimuladorAltus`, `TransporteTCP`, `listar_puertos_seriales` | Transportes y protocolos Altus |
| `kinemetrics_evt` | `ParametrosAltusPAR`, `escribir_par`, `formatear_par_fpr`, `leer_evt`, `leer_par` | `.EVT`/`.PAR` |
| `kinemetrics_ssa` | `exportar_ssa2asc`, `exportar_ssa_a_evt`, `exportar_ssa_a_mseed`, `generar_texto_ssa_hdr`, `leer_ssa` | Legado SSA-1/SSA-2 |
| `kw2v1` | `exportar_kw2v1` | `.EVT → .V1` (VOL1) |
| `kwsum` | `generar_texto_sum` | Resumen estilo `KWSUM.EXE` |
| `kwtc` | `generar_reporte_kwtc` | Timecode/checksums/GPS estilo `KWTC32` |
| `kwtrig` | `ejecutar_kwtrig` | Disparo IIR A/B/C |

**Constantes de módulo**

| Nombre | Valor real | Uso |
| :--- | :--- | :--- |
| `RUTA_SRC` | `Path(__file__).resolve().parent` (→ `...\acel_rsa\src`) | Base de rutas y de `sys.path` |
| `RUTA_UI` | `RUTA_SRC / "ui" / "quicktalk_rsa.ui"` | Ventana principal |
| `RUTA_UI_AYUDA` | `RUTA_SRC / "ui" / "ayuda_quicktalk_rsa.ui"` | Diálogo de ayuda |
| `RUTA_MANUAL` | `RUTA_SRC.parent / "MANUAL_DE_USO_QUICKTALK_RSA.md"` | Texto Markdown de la ayuda |
| `RUTA_ICONO` | `RUTA_SRC.parent.parent / "iconos" / "quicktalk_rsa.ico"` → `C:\Proyectos\rsa_sismologia\iconos\quicktalk_rsa.ico` | Icono de ventana y de aplicación |

**Estilos literales embebidos** (no hay QSS externa):

| Elemento | Valor |
| :--- | :--- |
| `lbl_estado_enlace` conectado | `font-weight: bold; color: #1B7F3A;` |
| `lbl_estado_enlace` desconectado | `font-weight: bold; color: #A61C1C;` |
| `txt_terminal` (en el `.ui`) | `QPlainTextEdit { background-color: #101418; color: #D8F3DC; font-family: Consolas, monospace; font-size: 10pt; }` |
| `txt_vista_fpr` y `txt_salida_util` (en el `.ui`) | `QPlainTextEdit { font-family: Consolas, monospace; font-size: 9pt; }` |
| Estilo de aplicación | `app.setStyle("Fusion")` (solo en `main()`) |

---

## 4. Contratos de datos

### 4.1 Estado interno de la ventana

| Atributo | Tipo | Significado |
| :--- | :--- | :--- |
| `_transporte` | `Optional[TransporteBase]` | Enlace de bajo nivel abierto (`TransporteSerial`/`TransporteTCP`/`TransporteSimuladorAltus`) |
| `_monitor` | `Optional[ClienteMonitorAltus]` | Cliente Monitor Mode (comandos ASCII + XMODEM) |
| `_block` | `Optional[ClienteBlockModeAltus]` | Cliente Block Mode (paquetes binarios `0xC0`, CRC-16) |
| `_par_actual` | `Optional[ParametrosAltusPAR]` | `.PAR` cargado/editado en memoria (fuente de verdad de la pestaña) |

Los tres primeros son `None` mientras la ventana está desconectada; todos los métodos de red/estado retornan sin hacer nada si el cliente correspondiente es `None`.

### 4.2 Archivos que lee

| Entrada | Cómo | Notas |
| :--- | :--- | :--- |
| `.EVT` / `.EVT` remoto | `leer_evt(ruta)` (motor por defecto `kw_re`) | En `KWSUM`/`KWTC`/`KWTRIG`/`KW2V1` |
| `.PAR` o `.EVT` (cabecera) | `leer_par(ruta)` | `_par_abrir_archivo` |
| `.SSA` | `leer_ssa(ruta)` | `SSA2ASC` y `SSA → EVT` |
| `.PAR` del equipo | `ClienteBlockModeAltus.descargar_parametros()` → `leer_par(bytes)` | `_par_leer_del_equipo` |
| Listado remoto | `ClienteBlockModeAltus.listar_archivos()` → `List[EntradaDirectorioAltus]` | `nombre`, `tamano_bytes`, `unidad` |
| `MANUAL_DE_USO_QUICKTALK_RSA.md` | `Path.read_text(encoding="utf-8", errors="replace")` | Solo en el diálogo de ayuda |
| `ui/quicktalk_rsa.ui`, `ui/ayuda_quicktalk_rsa.ui`, `iconos\quicktalk_rsa.ico` | `uic.loadUi` / `QIcon` | Recursos |

### 4.3 Archivos que escribe

| Salida | Nombre / ruta | Detalle |
| :--- | :--- | :--- |
| Descarga Block Mode | `txt_carpeta_descarga / nombre_remoto` | `descargar_archivo` → `write_bytes` (sobrescribe sin preguntar) |
| Descarga XMODEM-CRC | `txt_carpeta_descarga / nombre_remoto` | `recibir_xmodem` (CRC-16 por bloque de 128/1024 B) |
| `.PAR` | Diálogo `Guardar .PAR` (default `parametros.PAR`) | `escribir_par(par, ruta, incluir_tag=True)` |
| `.FPR` | Diálogo `Exportar .FPR` (default `parametros.FPR`) | `Path.write_text(formatear_par_fpr(par), encoding="latin-1")` |
| SSA → ASCII | Junto al `.SSA` | `<stem>.001…<stem>.004`, `<stem>.HED` y `<stem>.HDR` |
| SSA → EVT + MiniSEED | Junto al `.SSA` | `<stem>.EVT` y `<stem>.mseed` (`reclen=512`, `STEIM1`) |
| VOL1 | Junto al `.EVT` | `<stem>.V1` |
| Parámetros al equipo | Temporal + `PKC_SETPARMS` | `subir_parametros` (tempfile en `kinemetrics_comm`) |

`KWTRIG` desde la UI **no** genera `.TRG`: se llama `ejecutar_kwtrig(ruta)` con `directorio_salida=None`, por lo que solo devuelve resultados en memoria.

### 4.4 Unidades y parámetros de la UI

- `cmb_tipo_conexion` (índices fijos en código): `0` Serial, `1` TCP/IP, cualquier otro → Simulador.
- `cmb_puerto`: `userData` = dispositivo (`COM3`, …) o IP; editable (permite teclear).
- `cmb_baudios`: editable, ítems `19200` (default), `38400`, `57600`, `115200`, `9600`, `4001`. **En modo TCP el texto se interpreta como puerto TCP.**
- `txt_carpeta_descarga`: se inicializa con `str(Path.home() / "Downloads")`.
- `.PAR` editables: `Station ID` (máx. 4), `Site ID` (máx. 16), `Comentario` (máx. 32), `sps` 10–1000 (default 200), `pre` y `post` evento 0–300 s, latitud ±90 (5 decimales), longitud ±180 (5 decimales), elevación −500…9000 m.
- Comandos Monitor Mode usados por botones: `AQ DVM`, `AQ FT`, `AQ SRT`; comando libre desde `txt_comando_monitor`.

---

## 5. API — Clases principales

### 5.1 `class DialogoAyudaQuickTalk(QtWidgets.QDialog)`

Diálogo modal de ayuda; su nombre de clase coincide con el `<class>` de `ayuda_quicktalk_rsa.ui`.

#### `def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None`

1. `super().__init__(parent)` y `uic.loadUi(str(RUTA_UI_AYUDA), self)`.
2. Aplica `QIcon` si `RUTA_ICONO` existe.
3. Lee `RUTA_MANUAL` completo (`utf-8`, `errors="replace"`); si no existe usa el texto `"No se encontró el archivo MANUAL_DE_USO_QUICKTALK_RSA.md."`.
4. `visor_manual.setMarkdown(contenido)` si el método existe (Qt ≥ 5.14); si no, `setPlainText`.
5. Conecta `btn_cerrar_ayuda.clicked → self.accept` y `btn_abrir_manual_externo.clicked → self._abrir_manual_externo`.

Lectura de disco bloqueante (archivo pequeño) y sin `try/except` alrededor del `read_text`.

#### `def _abrir_manual_externo(self) -> None`

Si `RUTA_MANUAL.is_file()`: `QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(RUTA_MANUAL)))` (abre el `.md` con la aplicación asociada del sistema). Si no existe, no hace nada ni avisa.

---

### 5.2 `class VentanaQuickTalkRSA(QtWidgets.QMainWindow)`

#### `def __init__(self) -> None`

1. Si `not RUTA_UI.is_file()` lanza `FileNotFoundError(f"No se encontró el archivo de interfaz: {RUTA_UI}")`.
2. `uic.loadUi(str(RUTA_UI), self)`; icono de ventana si existe.
3. `_transporte`, `_monitor`, `_block`, `_par_actual` = `None`.
4. `txt_carpeta_descarga.setText(str(Path.home() / "Downloads"))`.
5. `_refrescar_puertos()` → `_conectar_senales()` → `_actualizar_estado_controles(conectado=False)`.

#### `def _conectar_senales(self) -> None`

Registra **34 conexiones** (todas las señales de la ventana):

| Señal | Slot | Efecto |
| :--- | :--- | :--- |
| `btn_refrescar_puertos.clicked` | `_refrescar_puertos` | Repuebla `cmb_puerto` |
| `btn_conectar.clicked` | `_conectar` | Abre el enlace |
| `btn_desconectar.clicked` | `_desconectar` | Cierra el enlace |
| `btn_ayuda.clicked` | `_mostrar_ayuda` | Diálogo de ayuda |
| `accion_manual_uso.triggered` | `_mostrar_ayuda` | Ídem (`F1`) |
| `accion_acerca_de.triggered` | `_mostrar_acerca_de` | *Acerca de* |
| `accion_salir.triggered` | `self.close` | Cierra la ventana (dispara `closeEvent`) |
| `btn_consultar_estado.clicked` | `_consultar_estado` | `PKC_GETSTATUS` |
| `btn_acq_on.clicked` | `lambda: _cambiar_adquisicion(True)` | `PKC_ACQSTART` |
| `btn_acq_off.clicked` | `lambda: _cambiar_adquisicion(False)` | `PKC_ACQSTOP` |
| `btn_sincronizar_hora.clicked` | `_sincronizar_hora` | `PKC_TIME` |
| `btn_leer_dvm.clicked` | `lambda: _comando_monitor_rapido("AQ DVM")` | Monitor Mode |
| `btn_prueba_ft.clicked` | `lambda: _comando_monitor_rapido("AQ FT")` | Monitor Mode |
| `btn_prueba_srt.clicked` | `lambda: _comando_monitor_rapido("AQ SRT")` | Monitor Mode |
| `btn_enviar_cmd.clicked` | `_enviar_comando_terminal` | Comando libre |
| `txt_comando_monitor.returnPressed` | `_enviar_comando_terminal` | Enter en el terminal |
| `btn_despertar_monitor.clicked` | `_despertar_monitor` | Secuencia `\\\` + CR |
| `btn_limpiar_terminal.clicked` | `self.txt_terminal.clear` | Limpia la consola |
| `btn_listar_archivos.clicked` | `_listar_archivos_remotos` | `PKC_GETDIR` |
| `btn_descargar_block.clicked` | `_descargar_seleccionado_block` | Block Mode |
| `btn_descargar_xmodem.clicked` | `_descargar_seleccionado_xmodem` | XMODEM-CRC |
| `btn_elegir_carpeta_descarga.clicked` | `_elegir_carpeta_descarga` | `QFileDialog` de carpeta |
| `btn_par_leer_equipo.clicked` | `_par_leer_del_equipo` | `PKC_GETPARMS` |
| `btn_par_abrir_archivo.clicked` | `_par_abrir_archivo` | `.PAR`/`.EVT` local |
| `btn_par_guardar_archivo.clicked` | `_par_guardar_archivo` | `escribir_par` |
| `btn_par_exportar_fpr.clicked` | `_par_exportar_fpr` | `.FPR` latin-1 |
| `btn_par_subir_equipo.clicked` | `_par_subir_al_equipo` | `PKC_SETPARMS` |
| `btn_examinar_util.clicked` | `_util_examinar` | Selector de archivo |
| `btn_util_kwsum.clicked` | `_util_kwsum` | `KWSUM` |
| `btn_util_kwtc.clicked` | `_util_kwtc` | `KWTC` |
| `btn_util_kwtrig.clicked` | `_util_kwtrig` | `KWTRIG` |
| `btn_util_kw2v1.clicked` | `_util_kw2v1` | `KW2V1` |
| `btn_util_ssa2asc.clicked` | `_util_ssa2asc` | `SSA2ASC` |
| `btn_util_ssa2evt.clicked` | `_util_ssa2evt` | `SSA → EVT + MiniSEED` |

#### `def _refrescar_puertos(self) -> None`

`cmb_puerto.clear()`; `listar_puertos_seriales() -> List[Tuple[str, str]]`; por cada `(dev, desc)` inserta `f"{dev} ({desc})"` con `userData = dev`. Si la lista está vacía inserta dos *fallbacks*: `"COM1"` y `"127.0.0.1"` (ambos con `userData` igual al texto).

#### `def _actualizar_estado_controles(self, conectado: bool) -> None`

- `btn_conectar.setEnabled(not conectado)`, `btn_desconectar.setEnabled(conectado)`.
- Habilita/deshabilita 14 botones: `btn_consultar_estado`, `btn_acq_on`, `btn_acq_off`, `btn_sincronizar_hora`, `btn_leer_dvm`, `btn_prueba_ft`, `btn_prueba_srt`, `btn_enviar_cmd`, `btn_despertar_monitor`, `btn_listar_archivos`, `btn_descargar_block`, `btn_descargar_xmodem`, `btn_par_leer_equipo`, `btn_par_subir_equipo`.
- `lbl_estado_enlace.setText("Conectado"/"Desconectado")` + estilo verde/rojo (§3).

No toca el terminal, `txt_comando_monitor`, `txt_archivo_util` ni los botones de utilidades: las funciones offline siguen disponibles sin conexión (por diseño).

#### `def _registrar_log(self, mensaje: str) -> None`

`txt_log_estado.appendPlainText(f"[{datetime.now():%H:%M:%S}] {mensaje}")`.

#### `def _conectar(self) -> None`

1. `modo = cmb_tipo_conexion.currentIndex()`.
2. `puerto_data = cmb_puerto.currentData() or cmb_puerto.currentText().split(" ")[0].strip()`.
3. `baudios_txt = cmb_baudios.currentText().strip() or "19200"`.
4. Ramas: `0` → `TransporteSerial(puerto=puerto_data, baudios=int(baudios_txt))`; `1` → `TransporteTCP(host=puerto_data, puerto=int(baudios_txt))`; resto → `TransporteSimuladorAltus()`.
5. `tx.abrir()`; guarda `_transporte = tx`, `_monitor = ClienteMonitorAltus(tx)`, `_block = ClienteBlockModeAltus(tx)`.
6. `_actualizar_estado_controles(True)`, `_registrar_log("Enlace abierto ({modo} — {puerto}).")`, `barra_estado.showMessage("Conectado al acelerógrafo.", 4000)`.
7. `except Exception as exc` → `QtWidgets.QMessageBox.critical(self, "Error de conexión", str(exc))` (el estado queda desconectado).

#### `def _desconectar(self) -> None`

Si hay transporte, `try: self._transporte.cerrar() except Exception: pass`; luego pone los tres clientes a `None`, `_actualizar_estado_controles(False)` y `_registrar_log("Enlace cerrado.")`. Se invoca también desde `closeEvent`.

#### `def _consultar_estado(self) -> None`

`est = self._block.obtener_status()` (`EstadoEquipoAltus`) y pinta:

| Widget | Texto |
| :--- | :--- |
| `lbl_val_stn` | `{station_id or '(sin ID)'}  \|  S/N {numero_serie}` |
| `lbl_val_reloj` | `{tiempo_sistema:%Y-%m-%d %H:%M:%S}  ({fuente_reloj})` |
| `lbl_val_acq` | `ACTIVA (ON)`/`DETENIDA (OFF)` + `Hardware: OK/FALLA` |
| `lbl_val_bat` | `"Cargando"` si `bateria_cargando`, si no `{bateria_v:.1f} V` |
| `lbl_val_discos` | `{num_eventos} evento(s)  \|  Unidad A: {disco_a_libre}  \|  Unidad B: {disco_b_libre}` |

Registra en el log un resumen `STATUS OK -> ...`; en `except` registra `"Error consultando estado (Block Mode): ..."` y muestra `QMessageBox.warning`. Sin `if self._block is None` retorna antes de cualquier efecto.

#### `def _cambiar_adquisicion(self, activar: bool) -> None`

`ok = self._block.adquisicion(activar)` → log `"Adquisición ON/OFF: OK/Sin ACK"` → `_consultar_estado()`. En error: `QMessageBox.warning`.

#### `def _sincronizar_hora(self) -> None`

`ahora_utc = datetime.utcnow()`; `ok = self._block.sincronizar_hora(ahora_utc)` (epoch Altus 1980, resolución de segundos) → log con la marca UTC → `_consultar_estado()`. En error: `QMessageBox.warning`.

#### `def _comando_monitor_rapido(self, cmd: str) -> None`

`self._monitor.entrar_monitor_mode(timeout_s=0.6)`; `resp = self._monitor.enviar_comando(cmd, timeout_s=2.0)`; log `"{cmd} -> {resp.strip()}"`; `txt_terminal.appendPlainText(f"> {cmd}\n{resp}")`. En error: `QMessageBox.warning(self, cmd, str(exc))`.

#### `def _despertar_monitor(self) -> None`

`resp = self._monitor.entrar_monitor_mode(timeout_s=1.0)`; escribe en `txt_terminal` la respuesta o `"[Enviado \\\\\\ + CR]"`. **Sin `try/except`** (ver §9).

#### `def _enviar_comando_terminal(self) -> None`

Lee y limpia `txt_comando_monitor`; si está vacío retorna; escribe `"> {cmd}"` en `txt_terminal`; `self._monitor.enviar_comando(cmd, timeout_s=2.0)`; anexa la respuesta. En error anexa `"[ERROR] {exc}"` (no abre diálogo).

#### `def _elegir_carpeta_descarga(self) -> None`

`QFileDialog.getExistingDirectory(self, "Seleccionar carpeta de descarga", txt_carpeta_descarga.text())`; si acepta, escribe la ruta en `txt_carpeta_descarga`.

#### `def _listar_archivos_remotos(self) -> None`

`entradas = self._block.listar_archivos()` → `tabla_archivos_remotos.setRowCount(len(entradas))` y por fila: columna 0 `nombre`, 1 `tamano_bytes`, 2 `unidad`; `resizeColumnsToContents()`; log `"Listado remoto actualizado: N archivo(s)."`. En error: `QMessageBox.warning`.

#### `def _nombre_archivo_remoto_seleccionado(self) -> Optional[str]`

`fila = tabla_archivos_remotos.currentRow()`; si `< 0` → `QMessageBox.information("Seleccione un archivo de la tabla primero.")` y `None`; si no, devuelve el texto de la columna 0 (o `None` si el ítem no existe).

#### `def _descargar_seleccionado_block(self) -> None`

Valida `_block` y nombre; `destino = Path(txt_carpeta_descarga.text().strip() or ".") / nombre`; `barra_descarga.setRange(0, 0)` (indeterminada); `self._block.descargar_archivo(nombre, destino)`; `setRange(0, 100)` + `setValue(100)`; log con `destino.stat().st_size`; `QMessageBox.information`. En `except`: restaura la barra a 0 y `QMessageBox.critical("Error en descarga Block Mode")`.

#### `def _descargar_seleccionado_xmodem(self) -> None`

Igual que el anterior pero `self._monitor.entrar_monitor_mode(timeout_s=0.6)` + `self._monitor.recibir_xmodem(nombre, destino)` (sin `callback_progreso`). Mensajes `"Descarga XMODEM completa"` / `"Error en descarga XMODEM"`.

#### `def _mostrar_par_en_ui(self, par: ParametrosAltusPAR) -> None`

Guarda `_par_actual = par` y vuelca: `txt_par_stn`, `txt_par_site`, `txt_par_comentario`, `spn_par_sps` (`int(par.sps)`), `spn_par_pre`, `spn_par_post`, `spn_par_lat` (`float`), `spn_par_lon`, `spn_par_elev`, y `txt_vista_fpr.setPlainText(formatear_par_fpr(par))`.

> Solo se exponen 9 de los campos de `ParametrosAltusPAR`; el resto (voters, GPS, tiempo mínimo, APW, filtro DSP, `user_codes`, canales) se conserva intacto en la cabecera cruda y se muestra en el `.FPR`.

#### `def _recoger_par_desde_ui(self) -> Optional[ParametrosAltusPAR]`

Si `_par_actual is None` → `QMessageBox.information("Abra o lea un archivo .PAR primero.")` y `None`. Si no, **muta** `_par_actual` con los 9 widgets (`.strip()` en textos, `int()`/`float()` en los spinboxes), refresca `txt_vista_fpr` y lo devuelve.

#### `def _par_leer_del_equipo(self) -> None`

`par = self._block.descargar_parametros()` (`PKC_GETPARMS`) → `_mostrar_par_en_ui(par)` → log `"Parámetros (.PAR) descargados desde el equipo."`. En error: `QMessageBox.critical("Leer parámetros")`.

#### `def _par_abrir_archivo(self) -> None`

`getOpenFileName(..., "Kinemetrics (*.par *.PAR *.evt *.EVT);;Todos (*.*)")` → `leer_par(ruta)` (acepta `.PAR` o la cabecera de un `.EVT`) → `_mostrar_par_en_ui` → `barra_estado.showMessage(f"Parámetros cargados desde {Path(ruta).name}", 4000)`. En error: `QMessageBox.critical`.

#### `def _par_guardar_archivo(self) -> None`

`_recoger_par_desde_ui()`; si `None` retorna. `getSaveFileName(..., "parametros.PAR", "Kinemetrics PAR (*.PAR)")` → `escribir_par(par, ruta, incluir_tag=True)` → `QMessageBox.information`. En error: `QMessageBox.critical`.

#### `def _par_exportar_fpr(self) -> None`

`_recoger_par_desde_ui()`; `getSaveFileName(..., "parametros.FPR", "Kinemetrics FPR (*.FPR)")`; `Path(ruta).write_text(formatear_par_fpr(par), encoding="latin-1")` → `QMessageBox.information`. **La escritura no está dentro de `try/except`**.

#### `def _par_subir_al_equipo(self) -> None`

Valida `_block`; `_recoger_par_desde_ui()`; `ok = self._block.subir_parametros(par)` (`PKC_SETPARMS` con la cabecera serializada sin TAG) → log `"Envío de parámetros al equipo: OK/Sin ACK"` → `QMessageBox.information("Parámetros enviados correctamente al equipo.")`. En error: `QMessageBox.critical`.

#### `def _util_examinar(self) -> None`

`getOpenFileName(..., "Kinemetrics (*.evt *.EVT *.ssa *.SSA *.par *.PAR);;Todos (*.*)")` → escribe la ruta en `txt_archivo_util` (no valida aún).

#### `def _ruta_util(self) -> Optional[Path]`

Lee `txt_archivo_util`; si está vacío o `not Path(txt).is_file()` → `QMessageBox.information("Seleccione un archivo válido primero.")` y `None`; si no, `Path(txt)`.

#### `def _util_kwsum(self) -> None`

`reg = leer_evt(ruta)` → `txt_salida_util.setPlainText(generar_texto_sum(reg, incluir_gales=True))`. En error: `QMessageBox.critical("KWSUM")`.

#### `def _util_kwtc(self) -> None`

`leer_evt(ruta)` → `generar_reporte_kwtc(reg, mostrar_checksums=True)`. En error: `QMessageBox.critical("KWTC")`.

#### `def _util_kwtrig(self) -> None`

`resultados, _ = ejecutar_kwtrig(ruta)`; compone líneas `"KWTRIG32 (Python): {ruta}"` + una por canal:
`Ch {numero_canal:2d} ({chan_id:4s}) | Filtro={filtro} | {algoritmo} | Pico={pico_filtrado_v:.6f} V | Disparo=SI/NO (t=... s, n=muestras_sobre_umbral)` (con `"N/A"` si `tiempo_primer_disparo_s is None`). No escribe `.TRG`. En error: `QMessageBox.critical("KWTRIG")`.

#### `def _util_kw2v1(self) -> None`

`out = exportar_kw2v1(ruta)` → texto `"[OK] Archivo VOL1 generado:\n{out}\n({out.stat().st_size} bytes)"`. En error: `QMessageBox.critical("KW2V1")`.

#### `def _util_ssa2asc(self) -> None`

`gen = exportar_ssa2asc(ruta, generar_hed=True, generar_hdr_texto=True)`; luego `generar_texto_ssa_hdr(leer_ssa(ruta))` (**segunda lectura del mismo `.SSA`**) + listado `"  - {clave}: {ruta}"` de cada archivo generado. En error: `QMessageBox.critical("SSA2ASC")`.

#### `def _util_ssa2evt(self) -> None`

`out_evt = exportar_ssa_a_evt(ruta)` y `out_ms = exportar_ssa_a_mseed(ruta)` → texto `"[OK] Conversión SSA completada:\n  - Altus EVT: ...\n  - MiniSEED (reclen=512, STEIM1): ..."`. En error: `QMessageBox.critical("SSA2EVT")`.

#### `def _mostrar_ayuda(self) -> None`

`DialogoAyudaQuickTalk(self).exec_()` → diálogo **modal** (bloquea la ventana principal hasta cerrar).

#### `def _mostrar_acerca_de(self) -> None`

`QMessageBox.about` con HTML: título "QuickTalk RSA Python (Windows 11)", lista de capacidades (comunicaciones Altus: Monitor/Block/XMODEM sobre RS-232/USB, TCP/IP y Simulador; utilidades `.EVT`/`.PAR`: KWSUM, KWPARD, KW2V1, KWTC, KWTRIG; soporte `.SSA`: SSA2ASC y reemplazo de ConverSSAtoEVT) y mención de los dos `.ui`.

#### `def closeEvent(self, event: QtGui.QCloseEvent) -> None`

`self._desconectar()` y luego `super().closeEvent(event)`. Garantiza el cierre del puerto/socket al cerrar con la X, con `accion_salir` o al terminar la sesión.

#### `def main() -> int`

```python
def main() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    if RUTA_ICONO.is_file():
        app.setWindowIcon(QtGui.QIcon(str(RUTA_ICONO)))
    win = VentanaQuickTalkRSA()
    win.show()
    return app.exec_()
```

### 5.3 Contratos externos consumidos (firmas literales)

| Función / método | Firma | Uso |
| :--- | :--- | :--- |
| `listar_puertos_seriales` | `() -> List[Tuple[str, str]]` | `_refrescar_puertos` |
| `TransporteSerial.__init__` | `(self, puerto: str, baudios: int = 19200, timeout_s: float = 1.5, rtscts: bool = False)` | `_conectar` (modo 0) |
| `TransporteTCP.__init__` | `(self, host: str, puerto: int = 4001, timeout_s: float = 2.0)` | `_conectar` (modo 1) |
| `ClienteMonitorAltus.entrar_monitor_mode` | `(self, timeout_s: float = 1.5) -> str` | 3 llamadas |
| `ClienteMonitorAltus.enviar_comando` | `(self, comando: str, timeout_s: float = 2.0) -> str` | Terminal y comandos rápidos |
| `ClienteMonitorAltus.recibir_xmodem` | `(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None, max_reintentos: int = 10) -> Path` | Descarga XMODEM (sin callback) |
| `ClienteBlockModeAltus.obtener_status` | `(self) -> EstadoEquipoAltus` | `_consultar_estado` |
| `ClienteBlockModeAltus.adquisicion` | `(self, activar: bool) -> bool` | `_cambiar_adquisicion` |
| `ClienteBlockModeAltus.sincronizar_hora` | `(self, dt: Optional[datetime] = None) -> bool` | `_sincronizar_hora` |
| `ClienteBlockModeAltus.listar_archivos` | `(self) -> List[EntradaDirectorioAltus]` | `_listar_archivos_remotos` |
| `ClienteBlockModeAltus.descargar_archivo` | `(self, nombre_remoto: str, ruta_destino: str \| Path, callback_progreso: Optional[Callable[[int], None]] = None) -> Path` | Descarga Block (sin callback) |
| `ClienteBlockModeAltus.descargar_parametros` | `(self) -> ParametrosAltusPAR` | `_par_leer_del_equipo` |
| `ClienteBlockModeAltus.subir_parametros` | `(self, par: ParametrosAltusPAR) -> bool` | `_par_subir_al_equipo` |
| `leer_par` | `(ruta_o_bytes: str \| Path \| bytes) -> ParametrosAltusPAR` | Abrir `.PAR`/`.EVT`, leer del equipo |
| `escribir_par` | `(par: ParametrosAltusPAR, ruta_salida: str \| Path, incluir_tag: bool = True) -> Path` | Guardar `.PAR` |
| `formatear_par_fpr` | `(par: ParametrosAltusPAR) -> str` | Vista previa y `.FPR` |
| `leer_evt` | `(ruta_archivo: str \| Path, motor: str = "kw_re") -> RegistroEVT` | KWSUM/KWTC/KWTRIG |
| `generar_texto_sum` | `(registro: RegistroEVT, incluir_gales: bool = False, gravedad_gal: float = GRAVEDAD_CUENCA_GAL) -> str` | `_util_kwsum` |
| `generar_reporte_kwtc` | `(registro: RegistroEVT, invertir: bool = False, solo_mapa: bool = False, mostrar_checksums: bool = False, mostrar_detalle: bool = False, solo_errores: bool = False) -> str` | `_util_kwtc` |
| `ejecutar_kwtrig` | `(ruta_evt: str \| Path, filtro_forzado: Optional[str] = None, solo_filtro: bool = False, directorio_salida: Optional[str \| Path] = None) -> Tuple[List[ResultadoDisparoCanal], Optional[Path]]` | `_util_kwtrig` |
| `exportar_kw2v1` | `(ruta_evt: str \| Path, directorio_salida: Optional[str \| Path] = None, motor: str = "kw_re") -> Path` | `_util_kw2v1` |
| `leer_ssa` | `(ruta_archivo: str \| Path) -> RegistroSSA` | SSA2ASC |
| `exportar_ssa2asc` | `(ruta_ssa: str \| Path, directorio_salida: Optional[str \| Path] = None, generar_hed: bool = True, generar_hdr_texto: bool = False) -> Dict[str, Path]` | `_util_ssa2asc` |
| `exportar_ssa_a_evt` | `(ruta_ssa: str \| Path, ruta_evt_salida: Optional[str \| Path] = None, station_id: Optional[str] = None) -> Path` | `_util_ssa2evt` |
| `exportar_ssa_a_mseed` | `(ruta_ssa: str \| Path, ruta_mseed_salida: Optional[str \| Path] = None, red: str = "RS", estacion: Optional[str] = None) -> Path` | `_util_ssa2evt` |

`EstadoEquipoAltus` aporta `station_id`, `numero_serie`, `tiempo_sistema`, `fuente_reloj`, `adquisicion_activa`, `hardware_ok`, `bateria_v`, `bateria_cargando`, `num_eventos`, `disco_a_libre`, `disco_b_libre`.

---

## 6. Inventario de widgets `.ui`

`quicktalk_rsa.ui` define **93 nodos `QWidget`** (incluida la raíz `VentanaQuickTalkRSA`): 92 widgets reales + 3 `QAction` + **15 layouts** con `objectName` (111 nombres en total; sin spacers). De los 92 widgets no-raíz, **58 se referencian desde el código** y **34 no** (contenedores, páginas de pestaña, menús y etiquetas de texto fijo).

`ayuda_quicktalk_rsa.ui` define **4 nodos `QWidget`**: raíz `DialogoAyudaQuickTalk` + 3 widgets (los 3 referenciados) + 2 layouts + 1 spacer = 7 nombres.

> ⚠️ **Ningún `objectName` de estas tablas debe renombrarse**: `uic.loadUi` inyecta atributos por nombre y el código usa `self.<objectName>`; además `QTabWidget`/`QSplitter` dependen del orden de sus hijos en el XML (no del nombre).

### 6.1 Barra de conexión (`grupo_conexion`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `grupo_conexion` | `QGroupBox` | "Conexión con Acelerógrafo Kinemetrics (Altus: Etna / K2 / Mt. Whitney / Makalu / QDR)" | **No** (contenedor) |
| `lbl_tipo_conexion` | `QLabel` | Rótulo "Modo:" | **No** |
| `cmb_tipo_conexion` | `QComboBox` | `Serial (RS-232 / USB)` = 0, `TCP/IP (Serial-Ethernet)` = 1, `Simulador Altus (Offline)` = 2 | Sí (`currentIndex`, `currentText`) |
| `lbl_puerto` | `QLabel` | Rótulo "Puerto / IP:" | **No** |
| `cmb_puerto` | `QComboBox` editable (mín. 160 px) | Puerto `COMx (descripción)` o IP; `userData` = dispositivo | Sí (`clear`, `addItem`, `currentData`) |
| `btn_refrescar_puertos` | `QPushButton` | "Refrescar" → `_refrescar_puertos` | Sí (`clicked`) |
| `lbl_baudios` | `QLabel` | Rótulo "Baudios / Puerto TCP:" | **No** |
| `cmb_baudios` | `QComboBox` editable | `19200`, `38400`, `57600`, `115200`, `9600`, `4001` | Sí (`currentText`) |
| `btn_conectar` | `QPushButton` | "Conectar" → `_conectar` | Sí (`clicked`, `setEnabled`) |
| `btn_desconectar` | `QPushButton` | "Desconectar" (`enabled=false` inicial) → `_desconectar` | Sí (`clicked`, `setEnabled`) |
| `lbl_estado_enlace` | `QLabel` | Estado del enlace ("Desconectado" inicial); recibe el `styleSheet` verde/rojo | Sí (`setText`, `setStyleSheet`) |
| `btn_ayuda` | `QPushButton` | "Ayuda (F1)" → `_mostrar_ayuda` | Sí (`clicked`) |

### 6.2 Pestaña 1 — Estado y Control (`tab_estado`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `tabs_principales` | `QTabWidget` | Contenedor de las 5 pestañas (`currentIndex=0`) | **No** (el código no fija pestaña) |
| `tab_estado` | `QWidget` | Página "Estado y Control" | **No** |
| `grupo_comandos_rapidos` | `QGroupBox` | "Acciones Rápidas (Block Mode / Monitor Mode)" | **No** (contenedor) |
| `btn_consultar_estado` | `QPushButton` | "Consultar Estado" → `_consultar_estado` | Sí |
| `btn_acq_on` | `QPushButton` | "Adquisición ON" → `_cambiar_adquisicion(True)` | Sí |
| `btn_acq_off` | `QPushButton` | "Adquisición OFF" → `_cambiar_adquisicion(False)` | Sí |
| `btn_sincronizar_hora` | `QPushButton` | "Sincronizar Reloj UTC" → `_sincronizar_hora` | Sí |
| `btn_leer_dvm` | `QPushButton` | "Voltajes (AQ DVM)" → `_comando_monitor_rapido("AQ DVM")` | Sí |
| `btn_prueba_ft` | `QPushButton` | "Test Funcional (FT)" → `AQ FT` | Sí |
| `btn_prueba_srt` | `QPushButton` | "Test Sensor (SRT)" → `AQ SRT` | Sí |
| `grupo_telemetria` | `QGroupBox` | "Estado del Instrumento" | **No** (contenedor) |
| `lbl_k_stn` | `QLabel` | Rótulo "Estación / S/N:" | **No** |
| `lbl_val_stn` | `QLabel` | Valor de estación/S-N ("—" inicial) | Sí (`setText`) |
| `lbl_k_reloj` | `QLabel` | Rótulo "Hora del Equipo / Fuente:" | **No** |
| `lbl_val_reloj` | `QLabel` | Valor de hora y fuente de reloj | Sí (`setText`) |
| `lbl_k_acq` | `QLabel` | Rótulo "Adquisición / Hardware:" | **No** |
| `lbl_val_acq` | `QLabel` | Estado de adquisición y hardware | Sí (`setText`) |
| `lbl_k_bat` | `QLabel` | Rótulo "Batería:" | **No** |
| `lbl_val_bat` | `QLabel` | Voltaje de batería o "Cargando" | Sí (`setText`) |
| `lbl_k_discos` | `QLabel` | Rótulo "Eventos / Espacio Libre:" | **No** |
| `lbl_val_discos` | `QLabel` | Nº de eventos y espacio libre A/B | Sí (`setText`) |
| `txt_log_estado` | `QPlainTextEdit` (read-only) | Registro cronológico de respuestas | Sí (`appendPlainText`) |

### 6.3 Pestaña 2 — Terminal Monitor Mode (`tab_terminal`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `tab_terminal` | `QWidget` | Página "Terminal Monitor Mode" | **No** |
| `txt_terminal` | `QPlainTextEdit` (read-only, fondo `#101418`) | Consola de comandos/respuestas | Sí (`appendPlainText`, `clear`) |
| `txt_comando_monitor` | `QLineEdit` | Comando libre (placeholder con `STATUS, DIR, SUMMARY, TIME, AQ DVM, DISPLAY *...`) | Sí (`text`, `clear`, `returnPressed`) |
| `btn_enviar_cmd` | `QPushButton` | "Enviar" → `_enviar_comando_terminal` | Sí |
| `btn_despertar_monitor` | `QPushButton` | "Entrar Monitor (\\\)" → `_despertar_monitor` | Sí |
| `btn_limpiar_terminal` | `QPushButton` | "Limpiar" → `txt_terminal.clear` | Sí |

### 6.4 Pestaña 3 — Archivos y Descarga (`tab_archivos`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `tab_archivos` | `QWidget` | Página "Archivos y Descarga (.EVT)" | **No** |
| `btn_listar_archivos` | `QPushButton` | "Actualizar Lista (DIR)" → `_listar_archivos_remotos` | Sí |
| `btn_descargar_block` | `QPushButton` | "Descargar (Block Mode)" | Sí |
| `btn_descargar_xmodem` | `QPushButton` | "Descargar (XMODEM-CRC)" | Sí |
| `lbl_carpeta_descarga` | `QLabel` | Rótulo "Carpeta destino:" | **No** |
| `txt_carpeta_descarga` | `QLineEdit` | Carpeta destino (inicial: `~/Downloads`) | Sí (`setText`, `text`) |
| `btn_elegir_carpeta_descarga` | `QPushButton` | "Elegir..." → `_elegir_carpeta_descarga` | Sí |
| `tabla_archivos_remotos` | `QTableWidget` | 3 columnas: `Archivo`, `Tamaño (bytes)`, `Unidad`; selección por filas | Sí (`setRowCount`, `setItem`, `currentRow`, `resizeColumnsToContents`) |
| `barra_descarga` | `QProgressBar` | Progreso de descarga (solo indeterminado/100) | Sí (`setRange`, `setValue`) |

### 6.5 Pestaña 4 — Parámetros `.PAR` (`tab_parametros`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `tab_parametros` | `QWidget` | Página "Parámetros (.PAR)" | **No** |
| `btn_par_leer_equipo` | `QPushButton` | "Leer del Equipo" → `_par_leer_del_equipo` | Sí |
| `btn_par_abrir_archivo` | `QPushButton` | "Abrir .PAR / .EVT..." → `_par_abrir_archivo` | Sí |
| `btn_par_guardar_archivo` | `QPushButton` | "Guardar .PAR..." → `_par_guardar_archivo` | Sí |
| `btn_par_exportar_fpr` | `QPushButton` | "Exportar .FPR (KWPARD)" → `_par_exportar_fpr` | Sí |
| `btn_par_subir_equipo` | `QPushButton` | "Enviar al Equipo" → `_par_subir_al_equipo` | Sí |
| `splitter_par` | `QSplitter` | Divide formulario (izq.) y vista `.FPR` (der.) | **No** (estructural) |
| `widget_form_par` | `QWidget` | Contenedor del formulario | **No** (estructural) |
| `lbl_p_stn` | `QLabel` | Rótulo "Station ID (4 chars):" | **No** |
| `txt_par_stn` | `QLineEdit` (`maxLength=4`) | Station ID | Sí (`setText`/`text`) |
| `lbl_p_site` | `QLabel` | Rótulo "Site ID:" | **No** |
| `txt_par_site` | `QLineEdit` (`maxLength=16`) | Site ID | Sí |
| `lbl_p_cmnt` | `QLabel` | Rótulo "Comentario:" | **No** |
| `txt_par_comentario` | `QLineEdit` (`maxLength=32`) | Comentario | Sí |
| `lbl_p_sps` | `QLabel` | Rótulo "Frecuencia (sps):" | **No** |
| `spn_par_sps` | `QSpinBox` (10–1000, default 200) | Muestras por segundo | Sí (`setValue`/`value`) |
| `lbl_p_pre` | `QLabel` | Rótulo "Pre-evento (s):" | **No** |
| `spn_par_pre` | `QSpinBox` (0–300) | Pre-evento | Sí |
| `lbl_p_post` | `QLabel` | Rótulo "Post-evento (s):" | **No** |
| `spn_par_post` | `QSpinBox` (0–300) | Post-evento | Sí |
| `lbl_p_lat` | `QLabel` | Rótulo "Latitud (°):" | **No** |
| `spn_par_lat` | `QDoubleSpinBox` (−90…90, 5 dec.) | Latitud | Sí |
| `lbl_p_lon` | `QLabel` | Rótulo "Longitud (°):" | **No** |
| `spn_par_lon` | `QDoubleSpinBox` (−180…180, 5 dec.) | Longitud | Sí |
| `lbl_p_elev` | `QLabel` | Rótulo "Elevación (m):" | **No** |
| `spn_par_elev` | `QSpinBox` (−500…9000) | Elevación | Sí |
| `txt_vista_fpr` | `QPlainTextEdit` (read-only, Consolas 9 pt) | Vista previa del reporte `.FPR` | Sí (`setPlainText`) |

### 6.6 Pestaña 5 — Utilidades Kinemetrics (`tab_utilidades`)

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `tab_utilidades` | `QWidget` | Página "Utilidades Kinemetrics (EVT / SSA)" | **No** |
| `lbl_arch_util` | `QLabel` | Rótulo "Archivo .EVT / .SSA / .PAR:" | **No** |
| `txt_archivo_util` | `QLineEdit` | Ruta del archivo a procesar | Sí (`setText`/`text`) |
| `btn_examinar_util` | `QPushButton` | "Examinar..." → `_util_examinar` | Sí |
| `btn_util_kwsum` | `QPushButton` | "Resumen (KWSUM)" | Sí |
| `btn_util_kwtc` | `QPushButton` | "Timecode / GPS (KWTC)" | Sí |
| `btn_util_kwtrig` | `QPushButton` | "Disparo IIR (KWTRIG)" | Sí |
| `btn_util_kw2v1` | `QPushButton` | "Exportar VOL1 (.V1)" | Sí |
| `btn_util_ssa2asc` | `QPushButton` | "SSA -> ASCII (.001/.HED)" | Sí |
| `btn_util_ssa2evt` | `QPushButton` | "SSA -> EVT + MiniSEED" | Sí |
| `txt_salida_util` | `QPlainTextEdit` (read-only, Consolas 9 pt) | Salida textual de las utilidades | Sí (`setPlainText`) |

### 6.7 Menú, barra de estado y raíz

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `widget_central` | `QWidget` | Contenedor raíz `QVBoxLayout` | **No** (estructural) |
| `barra_menu` | `QMenuBar` | Barra superior | **No** |
| `menu_archivo` | `QMenu` | `accion_salir` | **No** |
| `menu_ayuda` | `QMenu` | `accion_manual_uso`, `accion_acerca_de` | **No** |
| `barra_estado` | `QStatusBar` | Mensajes cortos (`showMessage(..., 4000)`) | Sí |

### 6.8 `QAction` de `quicktalk_rsa.ui` (todas conectadas)

| `objectName` | Texto | Atajo | Slot |
| :--- | :--- | :--- | :--- |
| `accion_salir` | Salir | — | `self.close` |
| `accion_manual_uso` | Manual de Uso | `F1` | `_mostrar_ayuda` |
| `accion_acerca_de` | Acerca de QuickTalk RSA Python... | — | `_mostrar_acerca_de` |

### 6.9 `ayuda_quicktalk_rsa.ui`

| `objectName` | Tipo | Función | ¿Nombrado en el código? |
| :--- | :--- | :--- | :--- |
| `DialogoAyudaQuickTalk` | `QDialog` (raíz, 860×640) | Ventana "Manual de Uso — QuickTalk RSA Python" | Sí (coincide con `class DialogoAyudaQuickTalk`) |
| `visor_manual` | `QTextBrowser` (`openExternalLinks=true`) | Renderiza el manual Markdown | Sí (`setMarkdown`/`setPlainText`) |
| `btn_abrir_manual_externo` | `QPushButton` | "Abrir manual (.md) en editor" → `_abrir_manual_externo` | Sí (`clicked`) |
| `btn_cerrar_ayuda` | `QPushButton` | "Cerrar" → `self.accept` | Sí (`clicked`) |

`layout_ayuda`, `layout_botones_ayuda` y `espaciador_ayuda` son nombres de layout/spacer sin referencia en el código.

### 6.10 Layouts y spacers de `quicktalk_rsa.ui` (sin referencia en código)

Nombres existentes que **no son widgets** y que el código no usa; se listan para completar el inventario de `objectName`:

`layout_principal`, `layout_conexion`, `layout_tab_estado`, `layout_acciones_rapidas`, `layout_form_estado`, `layout_tab_terminal`, `layout_cmd_terminal`, `layout_tab_archivos`, `layout_barra_archivos`, `layout_tab_par`, `layout_botones_par`, `layout_form_par`, `layout_tab_util`, `layout_sel_archivo_util`, `layout_botones_util`.

---

## 7. Flujo de usuario

1. **Conectar**: elegir `Modo` (Serial / TCP/IP / Simulador), `Puerto / IP`, `Baudios / Puerto TCP` → `Conectar`. El indicador `lbl_estado_enlace` pasa a verde y se habilita el bloque de acciones.
2. **Estado y Control**: `Consultar Estado` (telemetría en 5 etiquetas), `Adquisición ON/OFF`, `Sincronizar Reloj UTC`, `Voltajes (AQ DVM)`, `Test Funcional (FT)`, `Test Sensor (SRT)` (los tres últimos escriben la respuesta cruda en el terminal y en el log).
3. **Terminal Monitor Mode**: `Entrar Monitor (\\\)` para obtener el prompt, luego comandos libres (`STATUS`, `DIR`, `SUMMARY`, `TIME`, `DISPLAY *`, `BLOCKMODE`) con `Enter` o `Enviar`; `Limpiar` vacía la consola.
4. **Archivos y Descarga**: fijar `Carpeta destino` (`Elegir...`), `Actualizar Lista (DIR)`, seleccionar una fila y `Descargar (Block Mode)` (recomendado) o `Descargar (XMODEM-CRC)`. Al finalizar, diálogo con la ruta y la `barra_descarga` al 100 %.
5. **Parámetros `.PAR`**: `Leer del Equipo`, `Abrir .PAR / .EVT...`, editar los 9 campos (el `.FPR` de la derecha se regenera al guardar/exportar), `Guardar .PAR...`, `Exportar .FPR (KWPARD)`, `Enviar al Equipo`.
6. **Utilidades**: `Examinar...` un `.EVT`/`.SSA`/`.PAR` y pulsar la utilidad; el resultado aparece en el panel inferior. `SSA -> EVT + MiniSEED` y `SSA -> ASCII` escriben junto al archivo original.
7. **Ayuda**: `Ayuda (F1)`, `F1` o `Ayuda ▸ Manual de Uso`; `Abrir manual (.md) en editor` lanza el visor/editor del sistema.
8. **Salir**: `Archivo ▸ Salir` o la X → `closeEvent` cierra el enlace.

**Atajos de teclado**: `F1` (manual) y `Enter` en `txt_comando_monitor`; el resto de acciones no declara `shortcut`.

---

## 8. Ejemplos de uso / invocación

```bat
REM Lanzador oficial: pythonw (sin consola) y fallback a python.exe con pause
C:\Proyectos\rsa_sismologia\acel_rsa\lanzar_quicktalk_rsa.bat
```

```powershell
# Invocación directa (con consola, útil para ver trazas de error)
& "C:\entornos\sismologia_py39_v2\Scripts\python.exe" `
  "C:\Proyectos\rsa_sismologia\acel_rsa\src\quicktalk_rsa.py"
```

```python
# Uso programático del diálogo de ayuda o de la ventana (requiere QApplication)
from PyQt5.QtWidgets import QApplication
from quicktalk_rsa import VentanaQuickTalkRSA

app = QApplication([])
win = VentanaQuickTalkRSA()
win.show()
app.exec_()
```

Escenario típico sin hardware: `Modo = Simulador Altus (Offline)` → `Conectar` → probar `Consultar Estado`, terminal, listado/descarga y edición de `.PAR` sin riesgo sobre un equipo real.

---

## 9. Riesgos, limitaciones y deuda técnica

### 9.1 Concurrencia y bloqueo de la UI

1. **No hay `QThread` ni `threading`**. Todo el diálogo con el instrumento es síncrono: `TransporteSerial` (timeout 1,5 s), `TransporteTCP` (2,0 s), `intercambiar_paquete` (3–5 s con 3 reintentos), `recibir_xmodem` (lecturas de 1–3 s por bloque, hasta 10 reintentos). Durante una descarga la ventana queda congelada y Windows puede marcarla "no responde".
2. `barra_descarga` se usa como indicador indeterminado (`setRange(0, 0)`) y se fuerza a `100` al terminar: no refleja progreso real aunque `descargar_archivo` y `recibir_xmodem` aceptan `callback_progreso` (la UI no lo pasa).
3. `_mostrar_ayuda` es modal (`exec_()`): bloquea la ventana principal mientras el manual está abierto.

### 9.2 Errores de configuración de conexión

4. En modo **TCP/IP** se reutilizan los mismos widgets que en serie: `cmb_puerto` aporta el *host* y `cmb_baudios` el *puerto TCP*. Con los valores por defecto (`COM1`, `19200`) se intenta `socket.create_connection(("COM1", 19200))` y solo se ve el error genérico de conexión.
5. El *fallback* de `_refrescar_puertos` inserta `"127.0.0.1"` como si fuera un puerto (mezcla semántica host/puerto) y solo aparece cuando `pyserial` no detecta puertos.
6. `cmb_tipo_conexion` se interpreta por **índice** (`0`, `1`, resto → simulador): añadir un ítem intermedio cambia el comportamiento sin error visible.
7. `_conectar` no cierra un transporte previo si quedó abierto por un fallo posterior a `tx.abrir()` (el `except` muestra el diálogo pero no libera el recurso).

### 9.3 Excepciones no capturadas / silenciadas

8. `_despertar_monitor` llama a `entrar_monitor_mode` **sin `try/except`**: un fallo de E/S produce excepción no capturada dentro de un slot (en PyQt5 moderno, `qFatal` → cierre abrupto).
9. `_par_exportar_fpr` escribe el `.FPR` **fuera de `try/except`**: `PermissionError`/`OSError` no se notifican y pueden terminar el proceso.
10. `_desconectar` silencia cualquier error de `cerrar()` con `except Exception: pass`; un puerto que no se libera no deja rastro.
11. `_mostrar_acerca_de`, avisos de "seleccione un archivo" y errores de utilidades usan diálogos modales individuales; no hay registro persistente de diagnóstico (el log vive solo en `txt_log_estado`).

### 9.4 Semántica de datos y archivos

12. Las descargas sobrescriben el archivo local sin confirmación (`destino.write_bytes`).
13. Si `txt_carpeta_descarga` se vacía, el destino es `Path(".")`, es decir, la carpeta de trabajo del proceso (el `.bat` hace `cd /d acel_rsa`, pero una invocación directa usa el CWD real).
14. Los botones de utilidades no validan el tipo de archivo: `KWSUM`/`KWTC`/`KWTRIG` sobre un `.SSA` o `.PAR` fallan con `QMessageBox` genérico, aunque el selector permita esos tipos. `KW2V1` y `SSA2ASC`/`SSA2EVT` comparten el mismo campo.
15. `_util_ssa2asc` lee el `.SSA` **dos veces** (`exportar_ssa2asc` + `leer_ssa` para el `.HDR` textual).
16. `_recoger_par_desde_ui` muta `_par_actual` **antes** de que la operación tenga éxito: si `escribir_par` falla, el objeto en memoria queda alterado y el `.FPR` ya muestra los valores nuevos.
17. Solo se editan 9 campos del `.PAR` (los demás quedan en la cabecera cruda); no hay validación cruzada (por ejemplo `pre + post` frente a la duración mínima, o `sps` frente al tipo de instrumento).
18. `_sincronizar_hora` usa `datetime.utcnow()` (fecha/hora *naïve*, obsoleta desde Python 3.12) y resolución de segundos; el *offset* de milisegundos no se ajusta.
19. `_consultar_estado` asume que todos los atributos de `EstadoEquipoAltus` están presentes y numéricos (`bateria_v:.1f`); un valor `None` lanzaría excepción capturada por el `except` genérico que muestra el error.

### 9.5 Persistencia y experiencia de uso

20. No se persiste puerto, baudios, modo, carpeta de descarga ni último `.PAR`: todo se reintroduce en cada sesión (la carpeta vuelve a `~/Downloads`).
21. Los comandos del terminal se envían aunque el enlace esté caído si `_monitor` quedó obsoleto: los métodos con `if self._monitor is None: return` no dan retroalimentación al usuario (el botón simplemente no hace nada).
22. `_actualizar_estado_controles` no deshabilita el terminal ni las utilidades offline, de modo que el usuario puede escribir comandos que no se envían.
23. Los mensajes de error de Block Mode/XMODEM son genéricos (`str(exc)`); no se registran en `txt_log_estado` salvo en el caso de `_consultar_estado`.

### 9.6 Discrepancias código ↔ UI ↔ manual

| # | Manual (`MANUAL_DE_USO_QUICKTALK_RSA.md`) | UI / código real |
| :--- | :--- | :--- |
| D1 | Altus soportados: "Etna, K2, Mt. Whitney, Makalu, QDR, **Rock**" | El título del `QGroupBox` lista "Etna / K2 / Mt. Whitney / Makalu / QDR" (sin Rock) |
| D2 | "Por defecto `19200` o `38400`" | `19200` es el primer ítem; también `57600`, `115200`, `9600` y `4001` (puerto TCP) |
| D3 | Pestaña 5: "SSA -> ASCII (.001/.HED)" con series `.001..004`, `.HED` y `.HDR` | El botón dice `.001/.HED`; el código genera `.001..004` + `.HED` + `.HDR` (`generar_hdr_texto=True`) |
| D4 | "Voltajes (AQ DVM): consulta el voltímetro digital interno (niveles DC de cada canal y batería)" | La app solo muestra la **respuesta cruda** del comando en el terminal; no decodifica canales ni batería |
| D5 | §3 documenta CLIs `kwpard.py archivo.PAR -H --json`, `kwsum.py ... -S --gales`, etc. | La GUI no invoca esos CLIs ni `kwpard.py`; usa `kinemetrics_evt.leer_par`/`escribir_par`/`formatear_par_fpr` |
| D6 | Reemplazo de "QTWIN, KWSUM, KWPARD, KW2V1, KWTC, KWTRIG, SSA2ASC y ConverSSAtoEVT" | La ventana cubre Monitor/Block/XMODEM + KWSUM/KWTC/KWTRIG/KW2V1/SSA; `KW2ASC`/`KWPHF` viven en `app_acel_rsa.py` |
| D7 | El manual no documenta el modo `Simulador Altus` como tercera opción del combo | La UI lo expone como ítem 3 y el código lo usa para cualquier índice ≥ 2 |
| D8 | El manual indica que `Enviar al Equipo` transmite `PKC_SETPARMS` | Coincide, pero el envío usa la cabecera serializada **sin TAG** (detalle interno no documentado en el manual) |

---

## 10. Checklist de verificación

**Verificado estáticamente en esta sesión (solo lectura del código/UI/manuales):**

- [x] Cobertura total de definiciones: **2 clases + 39 `def`** (1 + 37 métodos + `main`), todas documentadas.
- [x] Las **34** conexiones de `_conectar_senales` y las **2** de `DialogoAyudaQuickTalk` están tabuladas (36 en total).
- [x] Los **58** `objectName` referenciados por el código existen literalmente en `quicktalk_rsa.ui`; los 34 restantes están marcados; los 3 widgets de `ayuda_quicktalk_rsa.ui` están referenciados y tabulados.
- [x] Firmas literales contrastadas con `kinemetrics_comm.py`, `kinemetrics_evt.py`, `kinemetrics_ssa.py`, `kwsum.py`, `kwtc.py`, `kwtrig.py`, `kw2v1.py`.
- [x] Constantes, rutas y estilos con valor real (§3); rangos y defaults de los controles (§4.4).
- [x] Diagrama Mermaid revisado (etiquetas entre comillas, sin caracteres conflictivos).
- [x] Discrepancias manual ↔ UI/código listadas en §9.6.

**Pendiente de verificación en ejecución (no ejecutado en esta sesión, por restricción):**

- [ ] `py_compile` limpio y arranque sin `FileNotFoundError` (requiere `ui/quicktalk_rsa.ui` y `ui/ayuda_quicktalk_rsa.ui`).
- [ ] `Refrescar` detecta los `COMx` reales; con `pyserial` ausente aparece el *fallback* `COM1`/`127.0.0.1`.
- [ ] Conexión Serial real contra un Altus (19200 y 38400) y `Consultar Estado` con datos coherentes.
- [ ] Conexión TCP contra un servidor serial-ethernet (host en `cmb_puerto`, puerto en `cmb_baudios`) — confirma el riesgo §9.2-4.
- [ ] Simulador: `Consultar Estado`, terminal, `DIR`, descarga Block y XMODEM sin hardware.
- [ ] `Adquisición ON/OFF` y `Sincronizar Reloj UTC` devuelven ACK y refrescan la telemetría.
- [ ] Descarga Block Mode y XMODEM-CRC de un `.EVT` real: tamaño y CRC correctos; comportamiento de `barra_descarga`.
- [ ] `Leer del Equipo` → editar los 9 campos → `Guardar .PAR` → reabrir con `Abrir .PAR / .EVT...` preserva el resto de parámetros.
- [ ] `Exportar .FPR`: contenido y codificación `latin-1`; comportamiento con archivo bloqueado (riesgo §9.3-9).
- [ ] `Enviar al Equipo`: ACK y verificación releyendo la configuración.
- [ ] `KWSUM`, `KWTC`, `KWTRIG`, `KW2V1` sobre un `.EVT` de prueba (y confirmar el error controlado al pulsarlos con un `.SSA`).
- [ ] `SSA -> ASCII` genera `.001..004`, `.HED`, `.HDR`; `SSA -> EVT + MiniSEED` genera `.EVT` y `.mseed` legible con `obspy.read` (`reclen=512`, `STEIM1`).
- [ ] `F1` y `Ayuda (F1)` abren el diálogo con el manual renderizado; `Abrir manual (.md) en editor` lanza el visor del sistema.
- [ ] Cierre con la X y con `Archivo ▸ Salir` libera el puerto (reabrir conexión sin reiniciar la app).
- [ ] Icono `C:\Proyectos\rsa_sismologia\iconos\quicktalk_rsa.ico` presente (si falta, se usa el icono por defecto).
