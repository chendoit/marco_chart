@echo off
echo === Stopping production Flask (port 5002) ===
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":5002.*LISTENING"') do (
    echo Killing PID %%a
    taskkill /F /PID %%a 2>nul
)
timeout /t 2 /nobreak >nul

echo === Starting production Flask ===
cd /d "%~dp0"
set "WORK_DIR=%CD%"
powershell -NoProfile -Command "$q=[char]34; $cmd='cmd.exe /c '+$q+'set FLASK_ENV=production&& set PYTHONUTF8=1&& ..\venv\Scripts\pythonw.exe main.py'+$q; $s=New-CimInstance -CimClass (Get-CimClass Win32_ProcessStartup) -Property @{ShowWindow=[uint16]0} -ClientOnly; $r=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$cmd; CurrentDirectory=$env:WORK_DIR; ProcessStartupInformation=$s}; if ($r.ReturnValue -ne 0) { exit $r.ReturnValue }"
ping -n 4 127.0.0.1 >nul

echo === Verifying ===
curl.exe -s -o nul -w "HTTP %%{http_code}" http://localhost:5002/
echo.
echo Done.
