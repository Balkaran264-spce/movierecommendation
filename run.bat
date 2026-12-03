@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo  CineMatch
echo ============================================================

where python >nul 2>&1
if errorlevel 1 goto no_python

if exist ".setup_done" goto ready
echo First run detected: running setup ...
call setup.bat nopause
if errorlevel 1 goto fail
:ready

if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"

python -c "import flask, flask_sqlalchemy, flask_login, sklearn, pandas, scipy, joblib" >nul 2>&1
if not errorlevel 1 goto deps_ok
echo Installing missing dependencies with python -m pip ...
python -m pip install -r requirements.txt
if errorlevel 1 goto fail
:deps_ok

if not exist "data\movies.csv" python data\download_data.py
if not exist "data\movies.csv" goto no_data

echo.
echo Starting CineMatch. The database and model are prepared automatically.
echo Open this address in your browser:  http://127.0.0.1:5000
echo Press Ctrl+C in this window to stop the server.
echo.
python app.py
goto end

:no_python
echo [ERROR] Python was not found on PATH. Install Python 3.12 and tick "Add python.exe to PATH".
goto fail
:no_data
echo [ERROR] MovieLens files are missing. See README.md, section "Dataset".
goto fail

:fail
pause
exit /b 1
:end
pause
