@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
if not exist "ml\outputs\models_india\logs" mkdir "ml\outputs\models_india\logs"
set "START_FROM=%~1"
set "RUNNING=0"
if "%START_FROM%"=="" set "RUNNING=1"
if not "%START_FROM%"=="" echo Resuming from %START_FROM%...

call :run gru A delta
call :run gru B delta
call :run lstm A delta
call :run lstm B delta
echo Stage 1 finished. Review logs in ml\outputs\models_india\logs.
exit /b 0

:run
set "MODEL=%~1"
set "FEATURES=%~2"
set "TARGET=%~3"
set "STEM=%MODEL%_%FEATURES%_%TARGET%_s42"
if "!RUNNING!"=="0" if /i not "!STEM!"=="!START_FROM!" (
  echo Skipping !STEM!.
  exit /b 0
)
set "RUNNING=1"
echo Starting %STEM%...
python ml\51_train_india.py --model %MODEL% --features %FEATURES% --target %TARGET% --seed 42 --max-epochs 30 > "ml\outputs\models_india\logs\%STEM%.log" 2>&1
set "RESULT=!errorlevel!"
if errorlevel 1 (
  echo FAILED %STEM% with exit code !RESULT!; continuing. See ml\outputs\models_india\logs\%STEM%.log
) else (
  echo DONE %STEM%. See ml\outputs\models_india\logs\%STEM%.log
)
exit /b 0
