# Manual de Uso — QuickTalk RSA Python (Windows 11)

**QuickTalk RSA Python** es el reemplazo moderno en Python para Windows 11 de la suite clásica de comunicaciones y utilidades de **Kinemetrics** (`QTWIN`, `KWSUM`, `KWPARD`, `KW2V1`, `KWTC`, `KWTRIG`, `SSA2ASC` y `ConverSSAtoEVT`).

Está diseñado para operar con acelerógrafos **Altus** (*Etna, K2, Mt. Whitney, Makalu, QDR, Rock*) y para leer/convertir registros históricos **SSA-1 / SSA-2** (`.SSA`).

---

## 1. Conexión con el Acelerógrafo (Barra Superior)

En la barra superior puede elegir entre tres modos de conexión:

1. **Serial (RS-232 / USB)**:
   - Conecte el cable serial o adaptador USB-Serial al acelerógrafo.
   - Haga clic en **Refrescar** para detectar los puertos `COM` disponibles en Windows 11.
   - Seleccione el puerto `COMx` y la velocidad en baudios (por defecto `19200` o `38400` en Etna/K2).
   - Haga clic en **Conectar**.
2. **TCP/IP (Serial-Ethernet)**:
   - Para equipos conectados mediante servidores seriales en red (Moxa, Lantronix, Digi, etc.).
   - Escriba la dirección IP en *Puerto / IP* (ejemplo: `192.168.1.50`) y el puerto TCP en *Baudios / Puerto TCP* (ejemplo: `4001`).
   - Haga clic en **Conectar**.
3. **Simulador Altus (Offline)**:
   - Permite probar todas las funciones del programa (estado, terminal, descarga de archivos, edición de `.PAR`) sin tener un acelerógrafo conectado físicamente.

---

## 2. Descripción de cada Pestaña

### Pestaña 1: Estado y Control
Permite supervisar y controlar rápidamente el equipo:
- **Consultar Estado**: pide al equipo su información en vivo (*Station ID, número de serie, reloj interno, fuente de reloj, estado de adquisición ON/OFF, voltaje de batería, cantidad de eventos y espacio libre en discos A/B*).
- **Adquisición ON / Adquisición OFF**: enciende o detiene el modo de grabación/disparo del acelerógrafo.
- **Sincronizar Reloj UTC**: ajusta la hora interna del acelerógrafo usando el reloj UTC del computador.
- **Voltajes (AQ DVM)**: consulta el voltímetro digital interno (niveles DC de cada canal y batería) vía *Monitor Mode*.
- **Test Funcional (FT)**: ejecuta una prueba funcional rápida del equipo (`AQ FT`).
- **Test Sensor (SRT)**: ejecuta la prueba de respuesta de los sensores (`AQ SRT`).

---

### Pestaña 2: Terminal Monitor Mode
Consola interactiva directa con el firmware del equipo (prompts `*`, `EDIT>`, `DG>`):
- **Entrar Monitor (`\\\`)**: envía la secuencia de escape `\\\` + `Enter` para despertar el prompt `*` del equipo.
- **Comandos frecuentes**:
  - `STATUS` — estado general del equipo.
  - `DIR` — lista de archivos almacenados en la tarjeta/disco.
  - `SUMMARY` — resumen de eventos registrados.
  - `TIME` — consultar o cambiar fecha/hora.
  - `AQ ON` / `AQ OFF` — activar o detener adquisición.
  - `AQ DVM` — lectura de voltajes en vivo.
  - `DISPLAY *` — mostrar configuración actual.
  - `BLOCKMODE` — volver al protocolo binario rápido de transferencia.

---

### Pestaña 3: Archivos y Descarga (.EVT)
Permite ver y descargar los eventos almacenados en el acelerógrafo:
1. Elija la **Carpeta destino** donde se guardarán los archivos descargados.
2. Presione **Actualizar Lista (DIR)** para cargar los archivos presentes en el equipo.
3. Seleccione un archivo de la tabla y elija el método de descarga:
   - **Descargar (Block Mode)**: protocolo binario rápido nativo de Altus con verificación de checksum en cada paquete (recomendado).
   - **Descargar (XMODEM-CRC)**: transferencia clásica vía Monitor Mode (`TX <archivo>`) con verificación CRC-16, útil si el equipo está en modo consola o con enlaces seriales lentos.

---

### Pestaña 4: Parámetros (.PAR)
Reemplaza al editor de parámetros de `QTWIN` y a `KWPARD.EXE`:
- **Leer del Equipo**: descarga la configuración actual (`.PAR`) desde el acelerógrafo conectado.
- **Abrir .PAR / .EVT...**: abre un archivo `.PAR` guardado en disco o extrae la configuración desde la cabecera de cualquier archivo `.EVT`.
- Permite editar directamente *Station ID, Site ID, Comentario, Frecuencia de muestreo (sps), Pre-evento, Post-evento, Latitud, Longitud y Elevación*, mientras muestra a la derecha el reporte completo legible (`.FPR`).
- **Guardar .PAR...**: guarda el archivo binario `.PAR` listo para archivo o carga posterior.
- **Exportar .FPR (KWPARD)**: guarda el reporte legible en texto plano `.FPR`.
- **Enviar al Equipo**: transmite los parámetros editados al acelerógrafo conectado (`PKC_SETPARMS`).

---

### Pestaña 5: Utilidades Kinemetrics (EVT / SSA)
Reúne en un solo lugar las herramientas de procesamiento y conversión que antes requerían programas DOS/Win16:
- **Resumen (KWSUM)**: muestra fechas de inicio/disparo, duración, frames, scans, picos en Voltios y PGA en gales.
- **Timecode / GPS (KWTC)**: verifica los checksums de cabecera y de cada frame, decodifica el estado del GPS y busca/decodifica señales **IRIG-E/H** incrustadas.
- **Disparo IIR (KWTRIG)**: aplica el filtro digital de disparo (A, B o C) configurado en la cabecera y evalúa el disparo *Threshold* o *STA/LTA* por canal.
- **Exportar VOL1 (.V1)**: convierte el archivo `.EVT` al formato estándar de tarjetas VOL1 (`.V1`).
- **SSA -> ASCII (.001/.HED)**: convierte archivos antiguos **SSA-1 / SSA-2** (`.SSA`) a series ASCII en Voltios (`.001..004`), cabecera `.HED` y resumen `.HDR`.
- **SSA -> EVT + MiniSEED**: reemplazo directo de `ConverSSAtoEVT`; convierte un `.SSA` a formato moderno **Altus `.EVT`** (exacto en Voltios) y a **MiniSEED** (`reclen=512`, `STEIM1`).

---

## 3. Utilidades por Línea de Comandos (Opcional)

Todos los módulos también pueden ejecutarse desde PowerShell o CMD usando el entorno `C:\entornos\sismologia_py39_v2\Scripts\python.exe`:
- `kwsum.py archivo.EVT -S --gales`
- `kwpard.py archivo.PAR -H --json`
- `kw2v1.py archivo.EVT`
- `kwtc.py archivo.EVT -C`
- `kwtrig.py archivo.EVT`
- `ssa2asc.py archivo.SSA --hdr`
- `ssa2evt.py archivo.SSA --mseed --hdr`
