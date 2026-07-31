#!/usr/bin/env bash
# Launches the dashboard on Linux/macOS, creating the venv on first run.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    ./.venv/bin/pip install --quiet --upgrade pip
    ./.venv/bin/pip install --quiet -r requirements.txt
fi

echo "Starting dashboard at http://localhost:8501 ..."
exec ./.venv/bin/python -m streamlit run app.py
