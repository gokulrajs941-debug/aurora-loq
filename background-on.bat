@echo off
rem Starts Aurora LOQ hidden now, and every time you sign in to Windows.
cd /d "%~dp0"
if not exist .venv\ready (
  echo Run start.bat once first.
  pause
  exit /b 1
)
set "AURORA=%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Startup')+'\Aurora LOQ.lnk'); $s.TargetPath=$env:AURORA+'.venv\Scripts\pythonw.exe'; $s.Arguments='run.py --no-window'; $s.WorkingDirectory=$env:AURORA; $s.Save()" || (pause & exit /b 1)
start "" .venv\Scripts\pythonw.exe run.py --no-window
echo Aurora LOQ now runs in the background and starts with Windows.
echo Ctrl+Alt+O opens the controls.
