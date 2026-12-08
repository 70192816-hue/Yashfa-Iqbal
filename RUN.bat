@echo off
cd /d "%~dp0"
set "PYTHON="
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    "%LocalAppData%\Programs\Python\Python312\python.exe" -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PYTHON="%LocalAppData%\Programs\Python\Python312\python.exe""
)
if not defined PYTHON (
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PYTHON=py -3"
    )
)
if not defined PYTHON (
    where python3 >nul 2>nul
    if not errorlevel 1 (
        python3 -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PYTHON=python3"
    )
)
if not defined PYTHON (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PYTHON=python"
    )
)
if not defined PYTHON (
    echo Could not find a working Python 3 installation.
    echo Install Python 3 from python.org, then run RUN.bat again.
    goto :done
)
%PYTHON% -c "import json,urllib.request; data=json.load(urllib.request.urlopen('http://127.0.0.1:8080/api/content',timeout=2)); assert isinstance(data.get('modules'),list)" >nul 2>nul
if not errorlevel 1 (
    echo Nexora is already running at http://localhost:8080/
    start "" "http://localhost:8080/"
    goto :done
)
echo Starting Nexora at http://localhost:8080/
%PYTHON% server.py
:done
pause
