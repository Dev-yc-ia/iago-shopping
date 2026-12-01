@echo off
setlocal
cd /d "%~dp0"
set "THIAGO_URL=http://127.0.0.1:8006"
set "THIAGO_PY=.venv-web\Scripts\python.exe"

if not exist "%THIAGO_PY%" (
  echo Crie o ambiente .venv-web seguindo docs\FUNDACAO_THIAGO.md.
  goto :erro
)
"%THIAGO_PY%" -c "import uvicorn; import app.main" || goto :erro

set "THIAGO_CHROME="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "THIAGO_CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not defined THIAGO_CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "THIAGO_CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not defined THIAGO_CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "THIAGO_CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if not defined THIAGO_CHROME for %%G in (chrome.exe) do if not "%%~$PATH:G"=="" set "THIAGO_CHROME=%%~$PATH:G"
if not defined THIAGO_CHROME (
  echo Chrome nao encontrado.
  goto :erro
)

call :health
if not errorlevel 1 goto :chrome
start "Thiago Personal API 8006" /D "%CD%" cmd /k "%THIAGO_PY% -m uvicorn app.main:app --host 127.0.0.1 --port 8006 --no-access-log"
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r=Invoke-RestMethod ($env:THIAGO_URL+'/api/health') -TimeoutSec 1; if ($r.service -eq 'thiago-personal' -and $r.status -eq 'ok') { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"
if errorlevel 1 (
  echo A API do Thiago nao respondeu na porta 8006. Confira a janela do backend e a porta.
  goto :erro
)

:chrome
for /f %%G in ('powershell -NoProfile -Command "[Guid]::NewGuid().ToString('N')"') do set "THIAGO_PROFILE=%TEMP%\Thiago_Chrome_8006_%%G"
if not defined THIAGO_PROFILE goto :erro
mkdir "%THIAGO_PROFILE%" || goto :erro
start "Thiago Personal Chrome" "%THIAGO_CHROME%" --user-data-dir="%THIAGO_PROFILE%" --disk-cache-dir="%THIAGO_PROFILE%\Cache" --disk-cache-size=1 --new-window "%THIAGO_URL%"
exit /b 0

:health
powershell -NoProfile -Command "try { $r=Invoke-RestMethod ($env:THIAGO_URL+'/api/health') -TimeoutSec 1; if ($r.status -eq 'ok' -and $r.service -eq 'thiago-personal') { exit 0 } } catch {}; exit 1"
exit /b %ERRORLEVEL%

:erro
pause
exit /b 1
