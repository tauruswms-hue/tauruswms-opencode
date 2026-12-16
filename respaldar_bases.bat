@echo off
setlocal EnableExtensions
chcp 65001 >nul

rem ============================================================================
rem Taurus WMS - copia de seguridad de las tres bases (Windows)
rem
rem Pensado para el Programador de tareas (sin preguntas ni pausas):
rem   C:\taurus\app\respaldar_bases.bat
rem
rem Hace:
rem   1. mysqldump de taurus_admin, taurus_wms y taurus_intercambio en
rem      C:\taurus\respaldos\taurus_AAAAMMDD_HHMMSS.sql
rem   2. Controla que el volcado este completo.
rem   3. Copia .env y conexiones.json (no estan en la base ni en git) en
rem      C:\taurus\respaldos\config_AAAAMMDD_HHMMSS\
rem   4. Si COPIA_EXTERNA esta definida, copia todo ahi (carpeta de red o
rem      disco externo): un respaldo que queda solo en el servidor no sirve
rem      si se pierde el servidor.
rem   5. Borra los respaldos locales de mas de DIAS_RETENCION dias.
rem   Deja el resultado en C:\taurus\logs\respaldo.log.
rem
rem Requiere C:\taurus\mysql.cnf (el mismo de actualizar_servidor.bat):
rem       [client]
rem       user=taurus
rem       password=CLAVE_PROPIA
rem
rem Primer parametro opcional: prefijo del archivo (default "taurus").
rem Codigo de salida: 0 = OK, 1 = fallo el respaldo, 2 = respaldo local OK
rem pero fallo la copia externa.
rem
rem Las variables de abajo se pueden definir antes de llamarlo (por ejemplo
rem en la tarea programada) para cambiar carpetas o la retencion.
rem ============================================================================

if not defined APP_DIR set "APP_DIR=C:\taurus\app"
if not defined RESP_DIR set "RESP_DIR=C:\taurus\respaldos"
if not defined LOG_DIR set "LOG_DIR=C:\taurus\logs"
if not defined MYSQL_CNF set "MYSQL_CNF=C:\taurus\mysql.cnf"
if not defined DIAS_RETENCION set "DIAS_RETENCION=14"
rem Ejemplo: set "COPIA_EXTERNA=\\nas\respaldos\taurus"
if not defined COPIA_EXTERNA set "COPIA_EXTERNA="

set "PREFIJO=%~1"
if "%PREFIJO%"=="" set "PREFIJO=taurus"

if not defined MYSQLDUMP (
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
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
set "LOG=%LOG_DIR%\respaldo.log"

if not exist "%MYSQL_CNF%" (
    call :log "FAIL: falta %MYSQL_CNF% (ver encabezado de este script)"
    exit /b 1
)
if not exist "%RESP_DIR%" mkdir "%RESP_DIR%"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%I"
set "BACKUP=%RESP_DIR%\%PREFIJO%_%STAMP%.sql"
set "CONFIG=%RESP_DIR%\config_%STAMP%"

call :log "Inicio del respaldo: %BACKUP%"

rem --set-gtid-purged=OFF (si el mysqldump lo soporta; MariaDB no): con GTID
rem activo, sin esto mysqldump pide el permiso global RELOAD o FLUSH_TABLES y
rem el respaldo falla con el usuario de la aplicacion. Tambien evita que la
rem restauracion choque con los GTID del servidor.
set "OPC_GTID="
"%MYSQLDUMP%" --help 2>nul | findstr /C:"set-gtid-purged" >nul && set "OPC_GTID=--set-gtid-purged=OFF"

rem --add-drop-database: al restaurar, cada base queda exactamente como en el
rem respaldo (sin tablas creadas despues).
"%MYSQLDUMP%" --defaults-extra-file="%MYSQL_CNF%" --single-transaction --no-tablespaces --routines --events --triggers --add-drop-database %OPC_GTID% --databases taurus_admin taurus_wms taurus_intercambio > "%BACKUP%" 2> "%BACKUP%.err"
if errorlevel 1 (
    call :log "FAIL: mysqldump termino con error:"
    type "%BACKUP%.err"
    type "%BACKUP%.err" >> "%LOG%"
    del "%BACKUP%" >nul 2>&1
    del "%BACKUP%.err" >nul 2>&1
    exit /b 1
)
del "%BACKUP%.err" >nul 2>&1

findstr /C:"-- Dump completed" "%BACKUP%" >nul
if errorlevel 1 (
    call :log "FAIL: el volcado no termino completo: %BACKUP%"
    del "%BACKUP%" >nul 2>&1
    exit /b 1
)
for %%F in ("%BACKUP%") do set "TAMANO=%%~zF"
call :log "OK: bases respaldadas (%TAMANO% bytes)"

mkdir "%CONFIG%" >nul 2>&1
if exist "%APP_DIR%\.env" copy /y "%APP_DIR%\.env" "%CONFIG%\" >nul
if exist "%APP_DIR%\conexiones.json" copy /y "%APP_DIR%\conexiones.json" "%CONFIG%\" >nul
call :log "OK: configuracion copiada en %CONFIG%"

set "SALIDA=0"
if not "%COPIA_EXTERNA%"=="" (
    if not exist "%COPIA_EXTERNA%" mkdir "%COPIA_EXTERNA%" >nul 2>&1
    copy /y "%BACKUP%" "%COPIA_EXTERNA%\" >nul 2>&1
    if errorlevel 1 (
        call :log "FAIL: no se pudo copiar a %COPIA_EXTERNA%"
        set "SALIDA=2"
    ) else (
        xcopy /e /i /y /q "%CONFIG%" "%COPIA_EXTERNA%\config_%STAMP%" >nul 2>&1
        call :log "OK: copia externa en %COPIA_EXTERNA%"
    )
) else (
    call :log "Aviso: sin COPIA_EXTERNA; el respaldo queda solo en este servidor"
)

rem Retencion: solo en la carpeta local (la externa la gestiona quien la administra).
forfiles /p "%RESP_DIR%" /m *.sql /d -%DIAS_RETENCION% /c "cmd /c del /q @path" >nul 2>&1
forfiles /p "%RESP_DIR%" /m config_* /d -%DIAS_RETENCION% /c "cmd /c if @isdir==TRUE rmdir /s /q @path" >nul 2>&1
call :log "Fin. Se conservan %DIAS_RETENCION% dias de respaldos locales."

endlocal & exit /b %SALIDA%

:log
echo %DATE% %TIME% %~1
echo %DATE% %TIME% %~1>> "%LOG%"
exit /b 0
