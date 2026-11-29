@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Missing venv Python: "%PY%"
  exit /b 2
)
if not exist "data\india" mkdir "data\india"
echo [%date% %time%] Starting India OpenAQ download>>"data\india\overnight.log"
"%PY%" "ml\10_download_india.py" --threads 8 >>"data\india\overnight.log" 2>&1
set "DOWNLOAD_CODE=%ERRORLEVEL%"
echo [%date% %time%] Download pass ended with exit code %DOWNLOAD_CODE%; starting aggregation>>"data\india\overnight.log"
"%PY%" "ml\11_aggregate_india.py" >>"data\india\overnight.log" 2>&1
set "AGG_CODE=%ERRORLEVEL%"
echo [%date% %time%] Aggregation ended with exit code %AGG_CODE%>>"data\india\overnight.log"
if not "%DOWNLOAD_CODE%"=="0" exit /b %DOWNLOAD_CODE%
exit /b %AGG_CODE%
