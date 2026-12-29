@echo off
cd /d "%~dp0"
if not exist .venv\ready (
  echo First start: installing what Aurora LOQ needs...
  for %%v in (3.13 3.12 3.14 3.11) do if not exist .venv\Scripts\python.exe py -%%v -m venv .venv >nul 2>nul
  if not exist .venv\Scripts\python.exe python -m venv .venv || goto :fail
  .venv\Scripts\python -m pip install -r requirements.txt || goto :fail
  echo ok> .venv\ready
)
if "%~1"=="" (
  start "" .venv\Scripts\pythonw.exe run.py
  exit /b 0
)
.venv\Scripts\python run.py %*
if errorlevel 1 goto :fail
exit /b 0
:fail
echo.
echo Something went wrong. The message above says what.
pause
exit /b 1
