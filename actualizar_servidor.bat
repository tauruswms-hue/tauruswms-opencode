@echo off
setlocal EnableExtensions
chcp 65001 >nul

rem ============================================================================
rem Taurus WMS - actualizar el servidor (Windows)
rem
rem Ejecutar como Administrador desde C:\taurus\app\actualizar_servidor.bat
rem
rem Requiere:
rem   C:\taurus\mysql.cnf con:
rem       [client]
rem       user=taurus
rem       password=CLAVE_PROPIA
rem   (NO poner la clave en este .bat ni en el repositorio)
rem
rem Si mysqldump o nssm no estan en el PATH, ajustar MYSQLDUMP y NSSM abajo.
rem ============================================================================

set "APP_DIR=C:\taurus\app"
set "LOG_DIR=C:\taurus\logs"
set "RESP_DIR=C:\taurus\respaldos"
set "NSSM=C:\herramientas\nssm.exe"
rem Ruta completa a mysqldump.exe si no esta en el PATH.
set "MYSQLDUMP=mysqldump"
where mysqldump >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\MySQL\MySQL Server 26.7\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MySQL\MySQL Server 26.7\bin\mysqldump.exe"
    if exist "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe"
    if exist "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe"
    if exist "C:\Program Files\MySQL\MySQL Server 5.7\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MySQL\MySQL Server 5.7\bin\mysqldump.exe"
    if exist "C:\Program Files\MariaDB 11.4\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MariaDB 11.4\bin\mysqldump.exe"
    if exist "C:\Program Files\MariaDB 10.11\bin\mysqldump.exe" set "MYSQLDUMP=C:\Program Files\MariaDB 10.11\bin\mysqldump.exe"
    if exist "C:\xampp\mysql\bin\mysqldump.exe" set "MYSQLDUMP=C:\xampp\mysql\bin\mysqldump.exe"
)
set "MYSQL_CNF=C:\taurus\mysql.cnf"
set "PY=%APP_DIR%\.venv\Scripts\python.exe"
set "PIP=%APP_DIR%\.venv\Scripts\pip.exe"

if not exist "%APP_DIR%" (
    echo No existe %APP_DIR%
    exit /b 1
)
if not exist "%PY%" (
    echo Falta el entorno virtual: %PY%
    exit /b 1
)
if not exist "%MYSQL_CNF%" (
    echo Falta %MYSQL_CNF%
    echo Debe contener:
    echo   [client]
    echo   user=taurus
    echo   password=CLAVE_PROPIA
    exit /b 1
)
if not exist "%NSSM%" (
    echo Falta NSSM en %NSSM%
    exit /b 1
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
if not exist "%RESP_DIR%" mkdir "%RESP_DIR%"

cd /d "%APP_DIR%" || exit /b 1

echo === Commit actual ===
git rev-parse --short HEAD

for /f "delims=" %%L in ('git status --porcelain') do (
    echo Cambio local detectado: %%L
    goto :cambios_locales
)
goto :seguir_actualizacion

:cambios_locales
echo.
echo ATENCION: hay cambios locales en el repositorio.
echo En el servidor no deberia haber modificaciones locales.
echo.
echo === Cambios locales ===
git -C "%APP_DIR%" status --short
echo.
echo Si continua, git pull --ff-only podria fallar si hay conflicto.
choice /C SN /N /M "Continuar de todas formas? [S/N]: "
if errorlevel 2 (
    echo Actualizacion cancelada por el usuario.
    echo Ejecutar git status y resolver antes de actualizar.
    goto :cancelar
)
echo Continuando bajo responsabilidad del operador...

:seguir_actualizacion
echo === Deteniendo servicios ===
"%NSSM%" stop TaurusWMS   >nul 2>&1
"%NSSM%" stop TaurusAdmin >nul 2>&1

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%I"
set "BACKUP=%RESP_DIR%\taurus_%STAMP%.sql"

echo === Backup de las tres bases ===
rem Con GTID activo, sin --set-gtid-purged=OFF mysqldump pide el permiso global
rem RELOAD o FLUSH_TABLES (ver respaldar_bases.bat). MariaDB no tiene la opcion.
set "OPC_GTID="
"%MYSQLDUMP%" --help 2>nul | findstr /C:"set-gtid-purged" >nul && set "OPC_GTID=--set-gtid-purged=OFF"
"%MYSQLDUMP%" --defaults-extra-file="%MYSQL_CNF%" --single-transaction --no-tablespaces --routines --events --triggers --add-drop-database %OPC_GTID% --databases taurus_admin taurus_wms taurus_intercambio > "%BACKUP%"
if errorlevel 1 (
    echo Fallo el backup. No se aplica la actualizacion.
    goto :abort
)
echo Backup: %BACKUP%

echo === Actualizando codigo (git pull) ===
git -C "%APP_DIR%" fetch --all --prune
git -C "%APP_DIR%" pull --ff-only
if errorlevel 1 (
    echo Fallo git pull.
    goto :abort
)

echo === Dependencias ===
"%PIP%" install -r requirements.txt waitress
if errorlevel 1 (
    echo Fallo pip install.
    goto :abort
)

echo === Migraciones pendientes (dry-run) ===
"%PY%" migrate.py --db admin       --dry-run
"%PY%" migrate.py --db wms         --dry-run
"%PY%" migrate.py --db intercambio --dry-run

choice /C SN /N /M "Aplicar las migraciones mostradas? [S/N]: "
if errorlevel 2 (
    echo Actualizacion cancelada por el usuario.
    goto :abort
)

echo === Aplicando migraciones ===
"%PY%" migrate.py --db admin
if errorlevel 1 goto :abort
"%PY%" migrate.py --db wms
if errorlevel 1 goto :abort
"%PY%" migrate.py --db intercambio
if errorlevel 1 goto :abort

echo === Iniciando servicios ===
"%NSSM%" start TaurusWMS
"%NSSM%" start TaurusAdmin

echo === Commit desplegado ===
git rev-parse --short HEAD
echo OK.
pause
endlocal
exit /b 0

:cancelar
echo CANCELADO.
pause
endlocal
exit /b 1

:abort
echo === Restaurando servicios tras abortar ===
"%NSSM%" start TaurusWMS   >nul 2>&1
"%NSSM%" start TaurusAdmin >nul 2>&1
echo ABORTADO.
pause
endlocal
exit /b 1
