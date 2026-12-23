@echo off
rem ======================================================================
rem  Simulador del PLC del VLM + VLM virtual en el navegador
rem  Herramienta de desarrollo y QA: NUNCA en produccion ni con el equipo
rem  real conectado (el PLC acepta un solo cliente).
rem
rem  Uso:  simulador_vlm.bat [EQUIPO] [PUERTO_WEB]
rem        simulador_vlm.bat                  equipo VLMQA, pagina en 8020
rem        simulador_vlm.bat VLM1             otro equipo
rem        simulador_vlm.bat -                sin equipo (solo numero de LED)
rem  Acceso directo: clic derecho sobre este archivo > Enviar a >
rem  Escritorio (crear acceso directo).
rem
rem  En la ficha del equipo (Almacen > VLM / Carruseles): Modbus TCP,
rem  IP 127.0.0.1, puerto PUERTO_PLC, con las mismas bocas y estaciones.
rem  El controlador (servicio TaurusVLM o vlm_controlador.py) tiene que
rem  estar corriendo. Ver docs\operacion\qa-vlm.html.
rem ======================================================================
setlocal
cd /d "%~dp0"

rem --- Configuracion (cambiar aca) ---
set "EQUIPO=VLMQA"
set "PUERTO_PLC=5020"
set "PUERTO_WEB=8020"
set "BOCA1=1,2"
set "BOCA2="
set "DURACION=3"
rem Para abrirlo desde una tablet u otra PC: set "WEB_HOST=0.0.0.0"
set "WEB_HOST=127.0.0.1"

if not "%~1"=="" set "EQUIPO=%~1"
if not "%~2"=="" set "PUERTO_WEB=%~2"
if "%EQUIPO%"=="-" set "EQUIPO="

title Simulador VLM %EQUIPO% - puerto %PUERTO_PLC%

if not exist ".venv\Scripts\python.exe" (
    echo No se encontro .venv\Scripts\python.exe en %CD%.
    echo Este archivo tiene que estar en la carpeta de Taurus WMS.
    pause
    exit /b 1
)

netstat -ano | findstr /r /c:":%PUERTO_PLC% .*LISTENING" >nul
if not errorlevel 1 (
    echo Ya hay un programa escuchando en el puerto %PUERTO_PLC%:
    echo probablemente el simulador ya esta abierto en otra ventana.
    pause
    exit /b 1
)
netstat -ano | findstr /r /c:":%PUERTO_WEB% .*LISTENING" >nul
if not errorlevel 1 (
    echo Ya hay un programa escuchando en el puerto %PUERTO_WEB% ^(pagina del VLM virtual^).
    pause
    exit /b 1
)

set "OPCIONES=--puerto %PUERTO_PLC% --boca1 %BOCA1% --duracion %DURACION% --web %PUERTO_WEB% --web-host %WEB_HOST%"
if defined BOCA2 set "OPCIONES=%OPCIONES% --boca2 %BOCA2%"
if defined EQUIPO set "OPCIONES=%OPCIONES% --equipo %EQUIPO%"

echo Abriendo http://127.0.0.1:%PUERTO_WEB% en el navegador...
start "" /b powershell -NoProfile -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:%PUERTO_WEB%'"

echo Comandos: v = Validar, a / r = alarma, pc 1 0 = modo PLC, q = salir.
".venv\Scripts\python.exe" vlm_simulador.py %OPCIONES%
if errorlevel 1 (
    echo.
    echo El simulador termino con error. Revisar el mensaje de arriba.
    pause
)
endlocal
