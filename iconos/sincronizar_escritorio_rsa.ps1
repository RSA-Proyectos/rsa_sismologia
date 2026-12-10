# ===============================================================================
# Sincronizador Portable de Lanzadores 'RSA_Programacion' en el Escritorio
# ===============================================================================
# Detecta automaticamente el contexto de la computadora donde esta el repositorio:
#   - Ruta real del repositorio (sin rutas fijas)
#   - Escritorio del usuario actual de Windows (local u OneDrive)
#   - Entornos virtuales Python instalados (sismologia, geotecnia, estructuras, SISPRU)
#   - Repositorios hermanos opcionales (ej. ..\SISPRU)
# Genera los .bat locales faltantes/actualizados y crea todos los accesos directos
# .lnk con sus iconos .ico en <Escritorio>\RSA_Programacion\.
# ===============================================================================
param(
    [string]$RutaRepo = "",
    [string]$RutaDesktop = ""
)

$ErrorActionPreference = "Continue"

# 1. Detectar ruta del repositorio y escritorio del equipo actual
if ([string]::IsNullOrWhiteSpace($RutaRepo)) {
    $RutaRepo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}
if ([string]::IsNullOrWhiteSpace($RutaDesktop)) {
    $RutaDesktop = [Environment]::GetFolderPath("Desktop")
}

$CarpetaIconos = Join-Path $RutaRepo "iconos"
$Base = Join-Path $RutaDesktop "RSA_Programacion"
$CarpetaProyectos = Split-Path $RutaRepo -Parent

Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "  SINCRONIZADOR PORTABLE DE ESCRITORIO - RSA_Programacion" -ForegroundColor Cyan
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "[*] Equipo:      $env:COMPUTERNAME ($env:USERNAME)"
Write-Host "[*] Repositorio: $RutaRepo"
Write-Host "[*] Escritorio:  $Base"
Write-Host ""

# 2. Deteccion automatica de entornos Python en esta computadora
function Find-PythonVenv {
    param(
        [string[]]$NombresCandidatos
    )
    $Raices = @(
        "C:\entornos",
        "D:\entornos",
        (Join-Path $env:USERPROFILE "entornos"),
        (Join-Path $env:LOCALAPPDATA "entornos"),
        (Join-Path $RutaRepo ".venv")
    )
    foreach ($nombre in $NombresCandidatos) {
        foreach ($raiz in $Raices) {
            $py = Join-Path (Join-Path $raiz $nombre) "Scripts\python.exe"
            if (Test-Path $py) {
                return (Join-Path $raiz $nombre)
            }
        }
    }
    return ""
}

$VenvSismo = Find-PythonVenv @("sismologia_py39_v2", "sismologia_py39", "venv_py309", "sismologia", "sismologia_py310")
$VenvGeotecnia = Find-PythonVenv @("geotecnia")
$VenvEstructuras = Find-PythonVenv @("estructuras")
$VenvSispru = Find-PythonVenv @("SISPRU", "sispru")

Write-Host "--- Entornos Python detectados en $env:COMPUTERNAME ---" -ForegroundColor Yellow
Write-Host ("  Sismologia:  " + $(if ($VenvSismo) { $VenvSismo } else { "[NO ENCONTRADO]" }))
Write-Host ("  Geotecnia:   " + $(if ($VenvGeotecnia) { $VenvGeotecnia } else { "[NO ENCONTRADO]" }))
Write-Host ("  Estructuras: " + $(if ($VenvEstructuras) { $VenvEstructuras } else { "[NO ENCONTRADO]" }))
Write-Host ("  SISPRU:      " + $(if ($VenvSispru) { $VenvSispru } else { "[NO ENCONTRADO]" }))
Write-Host ""

# 3. Funciones auxiliares
$WshShell = New-Object -ComObject WScript.Shell
$script:TotalCreados = 0

function Set-FolderIcon {
    param([string]$Path, [string]$IconFile)
    if (-not (Test-Path $Path)) {
        New-Item -ItemType Directory -Path $Path -Force | Out-Null
    }
    $FullIconPath = Join-Path $CarpetaIconos $IconFile
    if (-not (Test-Path $FullIconPath)) { return }
    $IniPath = Join-Path $Path "desktop.ini"
    if (Test-Path $IniPath) { attrib -h -s -r "$IniPath" 2>$null }
    $Content = "[.ShellClassInfo]`r`nIconResource=$FullIconPath,0`r`n[ViewState]`r`nMode=`r`nVid=`r`nFolderType=Generic`r`n"
    [System.IO.File]::WriteAllText($IniPath, $Content, [System.Text.Encoding]::Default)
    attrib +h +s "$IniPath"
    attrib +r "$Path"
}

function Ensure-BatFile {
    param(
        [string]$BatPath,
        [string]$Title,
        [string]$VenvDir,
        [string]$ScriptRelPath,
        [switch]$SoloActivar
    )
    $BatDir = Split-Path $BatPath -Parent
    if (-not (Test-Path $BatDir)) { return $false }

    $PyExe = if ($VenvDir) { Join-Path $VenvDir "Scripts\python.exe" } else { "python" }
    $ActBat = if ($VenvDir) { Join-Path $VenvDir "Scripts\activate.bat" } else { "" }

    if ($SoloActivar) {
        $Contenido = @"
@echo off
title $Title
cd /d "%~dp0"
if not exist "$ActBat" (
    echo [ERROR] No se encontro el entorno en $VenvDir
    pause
    exit /b 1
)
call "$ActBat"
echo Entorno activado ($VenvDir).
cmd /k
"@
    } else {
        $Contenido = @"
@echo off
title $Title
setlocal
cd /d "%~dp0"
if not exist "$PyExe" (
    echo [ERROR] No se encontro Python en: $PyExe
    echo Ejecute sincronizar_escritorio_rsa.bat para detectar entornos en este equipo.
    pause
    exit /b 1
)
"$PyExe" "%~dp0$ScriptRelPath"
if errorlevel 1 pause
endlocal
"@
    }
    [System.IO.File]::WriteAllText($BatPath, $Contenido, [System.Text.Encoding]::Default)
    return $true
}

function New-ShortcutLnk {
    param(
        [string]$DestFolder,
        [string]$Name,
        [string]$TargetPath,
        [string]$WorkDir = "",
        [string]$IconFile = "",
        [string]$Description = ""
    )
    if (-not (Test-Path $TargetPath)) {
        Write-Host "  [OMITIDO] $Name (no existe destino: $TargetPath)" -ForegroundColor DarkGray
        return
    }
    if (-not (Test-Path $DestFolder)) {
        New-Item -ItemType Directory -Path $DestFolder -Force | Out-Null
    }
    $LnkPath = Join-Path $DestFolder "$Name.lnk"
    $Shortcut = $WshShell.CreateShortcut($LnkPath)
    $Shortcut.TargetPath = $TargetPath
    if ($WorkDir) { $Shortcut.WorkingDirectory = $WorkDir }
    if ($IconFile) {
        $IconFull = Join-Path $CarpetaIconos $IconFile
        if (Test-Path $IconFull) {
            $Shortcut.IconLocation = "$IconFull,0"
        }
    }
    $Shortcut.Description = $Description
    $Shortcut.WindowStyle = 1
    $Shortcut.Save()
    $script:TotalCreados++
    Write-Host "  [OK] $Name" -ForegroundColor Green
}

# 4. Jerarquia de carpetas e iconos
$Dir1        = Join-Path $Base "1_Sismologia"
$Dir1_ModExt = Join-Path $Dir1 "Modulos_Externos"
$Dir2        = Join-Path $Base "2_NIDAQ"
$Dir3        = Join-Path $Base "3_Geotecnia"
$Dir4        = Join-Path $Base "4_Firmware_y_Workspace"
$Dir5        = Join-Path $Base "5_HYPO"
$Dir6        = Join-Path $Base "6_SISPRU"

Set-FolderIcon $Base "dir_rsa_maestra.ico"
Set-FolderIcon $Dir1 "dir_sismologia.ico"
Set-FolderIcon $Dir1_ModExt "dir_modulos.ico"
Set-FolderIcon $Dir2 "dir_nidaq.ico"
Set-FolderIcon $Dir3 "dir_geotecnia.ico"
Set-FolderIcon $Dir4 "dir_firmware.ico"
Set-FolderIcon $Dir5 "dir_hypo.ico"

# 5. 1_Sismologia
Write-Host "--- 1_Sismologia ---" -ForegroundColor Yellow
$DirProc = Join-Path $RutaRepo "procesamiento"
$DirAcel = Join-Path $RutaRepo "acel_rsa"
$DirModExt = Join-Path $DirProc "modulos externos"

New-ShortcutLnk $Dir1 "Programa Principal RSA" (Join-Path $DirProc "Programa principal.bat") $DirProc "rsa_sismologia.ico" "Programa Principal Integrado RSA"

$BatAcel = Join-Path $DirAcel "lanzar_acel_rsa.bat"
if (-not (Test-Path $BatAcel)) { Ensure-BatFile $BatAcel "Acel-RSA Python" $VenvSismo "src\app_acel_rsa.py" | Out-Null }
New-ShortcutLnk $Dir1 "Acel-RSA Python" $BatAcel $DirAcel "acel_rsa.ico" "Analisis Acelerografico y Lotes .EVT"

$BatQT = Join-Path $DirAcel "lanzar_quicktalk_rsa.bat"
if (-not (Test-Path $BatQT)) { Ensure-BatFile $BatQT "QuickTalk RSA Python" $VenvSismo "src\quicktalk_rsa.py" | Out-Null }
New-ShortcutLnk $Dir1 "QuickTalk RSA Python" $BatQT $DirAcel "quicktalk_rsa.ico" "Comunicacion Serial Kinemetrics Altus (QuickTalk)"

# Modulos Externos (genera .bat si no existen en la segunda PC)
$ModulosExternos = @(
    @{ Name="Arbol de Directorios";                   Bat="Arbol_Directorios.bat";        Py="arbol_directorios.py";              Icon="arbol_dir.ico" },
    @{ Name="Caudales y Filtraciones";                Bat="Caudales_Filtraciones.bat";    Py="caudales_filtraciones.py";          Icon="agua_caudales.ico" },
    @{ Name="Consolidacion MSEED (Acelerografos)";    Bat="Consolidacion_MSEED.bat";      Py="consolidacion_mseed.py";            Icon="mseed.ico" },
    @{ Name="Correccion EVT por Reseteo";             Bat="Correccion_EVT_Reseteo.bat";   Py="Corrección de EVT por reseteo.py";  Icon="evt.ico" },
    @{ Name="Generar Shape";                          Bat="Generar_Shape.bat";            Py="generar_shape.py";                  Icon="gis_shape.ico" },
    @{ Name="Niveles de Embalses";                    Bat="Niveles_Embalses.bat";         Py="niveles_embalses.py";               Icon="embalses.ico" },
    @{ Name="Vigilante de Caudales";                  Bat="Vigilante_Caudales.bat";       Py="vigilante_caudales.py";             Icon="agua_caudales.ico" },
    @{ Name="Migrador Hidropaute";                    Bat="migrador_hidropaute.bat";      Py="migrador_hidropaute.py";            Icon="migrador_hidropaute.ico" },
    @{ Name="Migrador Historico RSA";                 Bat="migrador_historico_rsa.bat";   Py="migrador_historico_rsa.py";         Icon="migrador_historico.ico" },
    @{ Name="Topografia de Presas (RUIDE)";           Bat="Topografia_Presas.bat";        Py="topografia_presas.py";              Icon="estacion_total_ruide.ico" }
)
foreach ($m in $ModulosExternos) {
    $BatFull = Join-Path $DirModExt $m.Bat
    $PyFull  = Join-Path $DirModExt $m.Py
    if ((-not (Test-Path $BatFull)) -and (Test-Path $PyFull)) {
        Ensure-BatFile $BatFull $m.Name $VenvSismo $m.Py | Out-Null
    }
    New-ShortcutLnk $Dir1_ModExt $m.Name $BatFull $DirModExt $m.Icon $m.Name
}

# 6. 2_NIDAQ
Write-Host "`n--- 2_NIDAQ ---" -ForegroundColor Yellow
$DirNidaq = Join-Path $RutaRepo "nidaq"
$BatNidaq = Join-Path $DirNidaq "lanzar_adquisicion_estructuras.bat"
if ((-not (Test-Path $BatNidaq)) -and (Test-Path (Join-Path $DirNidaq "adquisicion_galgas_potenciometros.py"))) {
    Ensure-BatFile $BatNidaq "Adquisicion Galgas y Potenciometros" $VenvEstructuras "adquisicion_galgas_potenciometros.py" | Out-Null
}
New-ShortcutLnk $Dir2 "Adquisicion Galgas y Potenciometros" $BatNidaq $DirNidaq "nidaq.ico" "Adquisicion NI-USB-6210 Estructuras"

# 7. 3_Geotecnia (Geoeléctrico ERT + Entorno)
Write-Host "`n--- 3_Geotecnia ---" -ForegroundColor Yellow
$DirGeo = Join-Path $RutaRepo "geotecnia"
$AppsGeo = @(
    @{ Name="Resistividad ERT (Geoelectrico)";       Bat="lanzar_resistividad_ert.bat";       Py="src\app_resistividad_ert.py" },
    @{ Name="Time-Lapse ERT (Geoelectrico)";         Bat="lanzar_timelapse_ert.bat";          Py="src\app_timelapse_ert.py" },
    @{ Name="Reporte Trimestral ERT (Geoelectrico)"; Bat="lanzar_reporte_trimestral_ert.bat"; Py="src\app_reporte_trimestral_ert.py" }
)
foreach ($g in $AppsGeo) {
    $BatFull = Join-Path $DirGeo $g.Bat
    if (Test-Path (Join-Path $DirGeo $g.Py)) {
        Ensure-BatFile $BatFull $g.Name $VenvGeotecnia $g.Py | Out-Null
    }
    New-ShortcutLnk $Dir3 $g.Name $BatFull $DirGeo "geotecnia.ico" $g.Name
}
$BatActGeo = Join-Path $DirGeo "activar_entorno_geotecnia.bat"
if (-not (Test-Path $BatActGeo)) {
    Ensure-BatFile $BatActGeo "Entorno Geotecnia (Python 3.11)" $VenvGeotecnia "" -SoloActivar | Out-Null
}
New-ShortcutLnk $Dir3 "Entorno Geotecnia (Python 3.11)" $BatActGeo $DirGeo "geotecnia.ico" "Consola activada del entorno Geotecnia"
New-ShortcutLnk $Dir3 "Carpeta Geotecnia" $DirGeo "" "dir_geotecnia.ico" "Carpeta raiz de Geotecnia"

# 8. 4_Firmware_y_Workspace
Write-Host "`n--- 4_Firmware_y_Workspace ---" -ForegroundColor Yellow
$BatWs = Join-Path $RutaRepo "rsa_sismologia.bat"
if (-not (Test-Path $BatWs)) {
    $ContWs = "@echo off`r`ncd /d `"%~dp0`"`r`ncode .`r`n"
    [System.IO.File]::WriteAllText($BatWs, $ContWs, [System.Text.Encoding]::Default)
}
New-ShortcutLnk $Dir4 "Abrir Espacio RSA (VS Code)" $BatWs $RutaRepo "workspace_code.ico" "Abrir espacio de trabajo rsa_sismologia en VS Code"
New-ShortcutLnk $Dir4 "Carpeta ESP32" (Join-Path $RutaRepo "esp_32") "" "firmware.ico" "Firmware ESP32"
New-ShortcutLnk $Dir4 "Carpeta PICS" (Join-Path $RutaRepo "PICS") "" "firmware.ico" "Firmware Microcontroladores PIC"
New-ShortcutLnk $Dir4 "Carpeta Tarjeta Digitalizadora" (Join-Path $RutaRepo "tarjeta digitalizadora") "" "firmware.ico" "Diseno Tarjeta Digitalizadora"

# 9. 5_HYPO
Write-Host "`n--- 5_HYPO ---" -ForegroundColor Yellow
$DirHypo = Join-Path $RutaRepo "hypo"
$BatHypo = Join-Path $DirHypo "activar_entorno_hypo.bat"
if (-not (Test-Path $BatHypo)) {
    Ensure-BatFile $BatHypo "Entorno Python HYPO" $VenvSismo "" -SoloActivar | Out-Null
}
New-ShortcutLnk $Dir5 "Carpeta HYPO" $DirHypo "" "dir_hypo.ico" "Carpeta HYPO"
New-ShortcutLnk $Dir5 "Binarios Originales HYPO" (Join-Path $DirHypo "binarios_originales") "" "hypo.ico" "Binarios originales FastHypo"
New-ShortcutLnk $Dir5 "Entorno Python HYPO" $BatHypo $DirHypo "hypo.ico" "Consola activada para HYPO"

# 10. 6_SISPRU (opcional: solo si existe ..\SISPRU en esta computadora)
$DirSispru = Join-Path $CarpetaProyectos "SISPRU"
if (Test-Path $DirSispru) {
    Write-Host "`n--- 6_SISPRU (detectado en $DirSispru) ---" -ForegroundColor Yellow
    Set-FolderIcon $Dir6 "dir_rsa_maestra.ico"
    New-ShortcutLnk $Dir6 "SISPRU (Aplicacion)" (Join-Path $DirSispru "lanzar_sispru.bat") $DirSispru "rsa_sismologia.ico" "Aplicacion SISPRU"
    New-ShortcutLnk $Dir6 "Entorno SISPRU (VS Code + Python 3.11)" (Join-Path $DirSispru "SISPRU.bat") $DirSispru "workspace_code.ico" "Entorno de desarrollo SISPRU"
    New-ShortcutLnk $Dir6 "Carpeta SISPRU" $DirSispru $CarpetaProyectos "dir_rsa_maestra.ico" "Carpeta proyecto SISPRU"
}

Write-Host ""
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "  LISTO: $script:TotalCreados accesos directos sincronizados en:" -ForegroundColor Green
Write-Host "  $Base" -ForegroundColor White
Write-Host "===============================================================================" -ForegroundColor Cyan
