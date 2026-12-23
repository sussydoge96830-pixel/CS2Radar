@echo off
cd /d "%LOCALAPPDATA%\CS2Radar\Desktop4"
where py >nul 2>&1
if errorlevel 1 (python radar-4.1.0.py) else (py -3 radar-4.1.0.py)
pause
