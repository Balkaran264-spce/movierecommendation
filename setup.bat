@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo  CineMatch setup
echo ============================================================

where python >nul 2>&1
if errorlevel 1 goto no_python
for /f "delims=" %%v in ('python --version 2^>^&1') do echo Found %%v

if exist "venv\Scripts\activate.bat" goto have_venv
echo Creating virtual environment in .\venv ...
python -m venv venv
if errorlevel 1 echo [WARNING] Could not create a virtual environment. Continuing with your system Python.
:have_venv
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"

echo.
echo Installing dependencies with python -m pip ...
python -m pip install -r requirements.txt
if errorlevel 1 goto pip_failed

echo.
if exist "data\movies.csv" goto have_data
echo Downloading the MovieLens dataset ...
python data\download_data.py
:have_data
if not exist "data\movies.csv" goto no_data

echo.
echo Training the recommendation model ...
python -m ml.train_model
if errorlevel 1 goto train_failed

echo done> .setup_done
echo.
echo ============================================================
echo  Setup complete. Start CineMatch by double-clicking run.bat
echo ============================================================
goto end

:no_python
echo [ERROR] Python was not found on PATH.
echo Install Python 3.12 from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run setup.bat again.
goto fail
:pip_failed
echo [ERROR] Installing dependencies failed. Check your internet connection and read the messages above.
goto fail
:no_data
echo [ERROR] The MovieLens files are missing from the data folder.
echo Download ml-latest-small.zip from https://grouplens.org/datasets/movielens/latest/ and copy
echo movies.csv, ratings.csv, tags.csv and links.csv into the data folder, then run setup.bat again.
goto fail
:train_failed
echo [ERROR] Training the model failed. Read the messages above.
goto fail

:fail
if /i not "%~1"=="nopause" pause
exit /b 1

:end
if /i not "%~1"=="nopause" pause
exit /b 0
