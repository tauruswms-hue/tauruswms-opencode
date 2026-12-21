@echo off
setlocal EnableExtensions
chcp 65001 >nul

rem ============================================================================
rem Taurus WMS - restaurar las tres bases desde un respaldo (Windows)
rem
rem Ejecutar como Administrador:
rem   C:\taurus\app\restaurar_bases.bat C:\taurus\respaldos\taurus_AAAAMMDD_HHMMSS.sql
rem
rem Hace:
rem   1. Controla que el archivo sea un volcado completo.
rem   2. Pide confirmacion escribiendo RESTAURAR.
rem   3. Detiene los servicios TaurusWMS y TaurusAdmin.
rem   4. Respalda el estado actual (antes_de_restaurar_AAAAMMDD_HHMMSS.sql),
rem      por si hay que volver atras.
rem   5. Restaura: las tres bases quedan como en el respaldo (todo lo cargado
rem      despues se pierde).
rem   6. Muestra las migraciones pendientes (un respaldo viejo puede no tener
rem      las del codigo actual) y ofrece aplicarlas.
rem   7. Vuelve a iniciar los servicios.
rem
rem .env y conexiones.json no se tocan: si hace falta, copiarlos a mano desde
rem la carpeta config_AAAAMMDD_HHMMSS del mismo respaldo.
rem
rem Usa C:\taurus\mysql.cnf, igual que respaldar_bases.bat.
rem ============================================================================

if not defined APP_DIR set "APP_DIR=C:\taurus\app"
if not defined MYSQL_CNF set "MYSQL_CNF=C:\taurus\mysql.cnf"
if not defined NSSM set "NSSM=C:\herramientas\nssm.exe"
set "PY=%APP_DIR%\.venv\Scripts\python.exe"

set "ARCHIVO=%~1"
if "%ARCHIVO%"=="" (
    echo Uso: restaurar_bases.bat ^<archivo .sql del respaldo^>
    echo.
    echo Respaldos disponibles:
    dir /b /o-d C:\taurus\respaldos\*.sql 2>nul
    exit /b 1
)
if not exist "%ARCHIVO%" (
    echo No existe %ARCHIVO%
    exit /b 1
)
if not exist "%MYSQL_CNF%" (
    echo Falta %MYSQL_CNF%
    exit /b 1
)
findstr /C:"-- Dump completed" "%ARCHIVO%" >nul
if errorlevel 1 (
    echo El archivo no es un volcado completo de mysqldump: no se restaura.
    exit /b 1
)

if not defined MYSQL (
    set "MYSQL=mysql"
    where mysql >nul 2>&1
    if errorlevel 1 (
        if exist "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe" set "MYSQL=C:\Program Files\MySQL\MySQL Server 26.7\bin\mysql.exe"
        if exist "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe" set "MYSQL=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe"
        if exist "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" set "MYSQL=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"
        if exist "C:\Program Files\MySQL\MySQL Server 5.7\bin\mysql.exe" set "MYSQL=C:\Program Files\MySQL\MySQL Server 5.7\bin\mysql.exe"
        if exist "C:\Program Files\MariaDB 11.4\bin\mysql.exe" set "MYSQL=C:\Program Files\MariaDB 11.4\bin\mysql.exe"
        if exist "C:\Program Files\MariaDB 10.11\bin\mysql.exe" set "MYSQL=C:\Program Files\MariaDB 10.11\bin\mysql.exe"
        if exist "C:\xampp\mysql\bin\mysql.exe" set "MYSQL=C:\xampp\mysql\bin\mysql.exe"
    )
)

for %%F in ("%ARCHIVO%") do (
    set "TAMANO=%%~zF"
    set "FECHA=%%~tF"
)
echo === Restaurar bases de Taurus WMS ===
echo Respaldo: %ARCHIVO%
echo Fecha:    %FECHA%   Tamano: %TAMANO% bytes
echo.
echo ATENCION: taurus_admin, taurus_wms y taurus_intercambio van a quedar como
echo en ese respaldo. Todo lo cargado despues se pierde (antes se guarda una
echo copia del estado actual).
echo.
set "CONF="
set /p "CONF=Escriba RESTAURAR para continuar: "
if not "%CONF%"=="RESTAURAR" (
    echo Cancelado.
    exit /b 1
)

set "CON_SERVICIOS=0"
if exist "%NSSM%" set "CON_SERVICIOS=1"
if "%CON_SERVICIOS%"=="1" (
    echo === Deteniendo servicios ===
    "%NSSM%" stop TaurusVLM   >nul 2>&1
    "%NSSM%" stop TaurusWMS   >nul 2>&1
    "%NSSM%" stop TaurusAdmin >nul 2>&1
) else (
    echo Aviso: no se encontro NSSM en %NSSM%; detener las apps a mano antes de seguir.
    pause
)

echo === Respaldo del estado actual ===
call "%~dp0respaldar_bases.bat" antes_de_restaurar
if errorlevel 1 if not errorlevel 2 (
    echo No se pudo respaldar el estado actual: no se restaura.
    goto :iniciar
)

echo === Restaurando ===
"%MYSQL%" --defaults-extra-file="%MYSQL_CNF%" < "%ARCHIVO%"
if errorlevel 1 (
    echo FALLO la restauracion. El estado anterior quedo en el respaldo
    echo antes_de_restaurar_*.sql mas reciente de la carpeta de respaldos.
    goto :iniciar
)
echo Restauracion OK.

if exist "%PY%" (
    echo === Migraciones pendientes - dry run ===
    pushd "%APP_DIR%"
    "%PY%" migrate.py --db admin       --dry-run
    "%PY%" migrate.py --db wms         --dry-run
    "%PY%" migrate.py --db intercambio --dry-run
    choice /C SN /N /M "Aplicar las migraciones mostradas (si hay)? [S/N]: "
    if not errorlevel 2 (
        "%PY%" migrate.py --db admin
        "%PY%" migrate.py --db wms
        "%PY%" migrate.py --db intercambio
    )
    popd
)

:iniciar
if "%CON_SERVICIOS%"=="1" (
    echo === Iniciando servicios ===
    "%NSSM%" start TaurusWMS
    "%NSSM%" start TaurusAdmin
    "%NSSM%" start TaurusVLM >nul 2>&1
)
echo.
echo Listo. Verificar con verificar_servidor.bat.
pause
endlocal
exit /b 0
