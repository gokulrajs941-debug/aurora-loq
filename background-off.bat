@echo off
rem Stops Aurora LOQ from starting with Windows. A running copy keeps running until you press Quit.
powershell -NoProfile -Command "$f=[Environment]::GetFolderPath('Startup')+'\Aurora LOQ.lnk'; if (Test-Path $f) { Remove-Item $f }" || (pause & exit /b 1)
echo Aurora LOQ no longer starts with Windows.
