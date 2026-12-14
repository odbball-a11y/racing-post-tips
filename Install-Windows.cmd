@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
".venv\Scripts\python.exe" -m playwright install chromium || goto failed
".venv\Scripts\python.exe" -m unittest || goto failed
set "RP_ROOT=%CD%"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $action=New-ScheduledTaskAction -Execute (Join-Path $env:RP_ROOT '.venv\Scripts\python.exe') -Argument 'daily.py' -WorkingDirectory $env:RP_ROOT; $trigger=New-ScheduledTaskTrigger -Daily -At '08:17'; $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3); Register-ScheduledTask -TaskName 'Racing Post Tips' -Action $action -Trigger $trigger -Settings $settings -Description 'Save public racecard tips to Downloads' -Force" || goto failed
echo Daily task installed for 08:17 local time. Keep this folder in place.
echo Checking one race now.
".venv\Scripts\python.exe" daily.py --sample
pause
exit /b
:failed
echo Setup failed. Check the errors above and confirm Python 3.12 is installed.
pause
exit /b 1
