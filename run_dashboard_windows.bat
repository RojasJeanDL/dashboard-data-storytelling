@echo off
REM Launches the dashboard on Windows 10/11, creating the venv on first run.
cd /d "%~dp0"

if not exist ".venv" (
    echo Creating virtual environment...
    python -m venv .venv
    call .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
    call .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
)

echo Starting dashboard at http://localhost:8501 ...
.venv\Scripts\python.exe -m streamlit run app.py
pause
