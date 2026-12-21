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
set "COMMIT_ANTERIOR="
for /f %%C in ('git rev-parse --short HEAD') do set "COMMIT_ANTERIOR=%%C"
echo %COMMIT_ANTERIOR%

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
"%NSSM%" stop TaurusVLM   >nul 2>&1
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
set "BASE_FALLIDA=admin"
"%PY%" migrate.py --db admin
if errorlevel 1 goto :fallo_migracion
set "BASE_FALLIDA=wms"
"%PY%" migrate.py --db wms
if errorlevel 1 goto :fallo_migracion
set "BASE_FALLIDA=intercambio"
"%PY%" migrate.py --db intercambio
if errorlevel 1 goto :fallo_migracion

echo === Iniciando servicios ===
"%NSSM%" start TaurusWMS
"%NSSM%" start TaurusAdmin
rem TaurusVLM es opcional: si no esta instalado (instalar_servicios.bat) no hay nada que iniciar.
"%NSSM%" status TaurusVLM >nul 2>&1 && "%NSSM%" start TaurusVLM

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

:fallo_migracion
rem Una migracion fallo: el codigo nuevo no funciona sobre la base a medio migrar.
rem Los servicios quedan DETENIDOS hasta que alguien lo resuelva.
set "AVISO=%LOG_DIR%\FALLO_MIGRACION_%STAMP%.txt"
(
    echo FALLO UNA MIGRACION - %DATE% %TIME%
    echo Base: %BASE_FALLIDA%
    echo Commit anterior: %COMMIT_ANTERIOR%
    echo Respaldo previo: %BACKUP%
    echo Servicios TaurusWMS, TaurusAdmin y TaurusVLM DETENIDOS.
) > "%AVISO%"
color 4F
echo.
echo ##########################################################################
echo ##                                                                      ##
echo ##        FALLO UNA MIGRACION - LOS SERVICIOS QUEDAN DETENIDOS          ##
echo ##                                                                      ##
echo ##########################################################################
echo.
echo   Base que fallo:   %BASE_FALLIDA%
echo   Commit anterior:  %COMMIT_ANTERIOR%
echo   Respaldo previo:  %BACKUP%
echo   Aviso guardado:   %AVISO%
echo.
echo   El error de la migracion esta mas arriba en esta ventana.
echo   Las migraciones anteriores a la que fallo SI quedaron aplicadas.
echo   TaurusWMS y TaurusAdmin NO se iniciaron: el WMS no esta disponible.
echo.
echo   Para seguir, una de dos:
echo    a) Corregir el problema y completar las migraciones:
echo         cd /d %APP_DIR%
echo         .venv\Scripts\python migrate.py --db %BASE_FALLIDA%
echo       (y las bases que siguen: admin, wms, intercambio)
echo       y despues iniciar los servicios:
echo         "%NSSM%" start TaurusWMS
echo         "%NSSM%" start TaurusAdmin
echo         "%NSSM%" start TaurusVLM
echo    b) Volver atras: restaurar el respaldo y el commit anterior
echo         %APP_DIR%\restaurar_bases.bat %BACKUP%
echo       (responder N a aplicar migraciones) y despues
echo         git -C %APP_DIR% checkout %COMMIT_ANTERIOR%
echo       e iniciar los servicios.
echo.
echo ##########################################################################
echo.
pause
color
endlocal
exit /b 2

:abort
echo === Restaurando servicios tras abortar ===
"%NSSM%" start TaurusWMS   >nul 2>&1
"%NSSM%" start TaurusAdmin >nul 2>&1
"%NSSM%" start TaurusVLM   >nul 2>&1
echo ABORTADO.
pause
endlocal
exit /b 1
