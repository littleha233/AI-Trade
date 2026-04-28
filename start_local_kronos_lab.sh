#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${ROOT_DIR}/.venv-kronos"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-7860}"

if [[ ! -d "${VENV_DIR}" ]]; then
  echo "Creating virtual environment at ${VENV_DIR}"
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi

echo "Installing / checking dependencies..."
"${VENV_DIR}/bin/python" -m pip install --upgrade pip "setuptools<82" wheel >/dev/null
"${VENV_DIR}/bin/pip" install -r "${ROOT_DIR}/Kronos/requirements.txt" >/dev/null
"${VENV_DIR}/bin/pip" install "flask>=3,<4" >/dev/null

echo "Starting Kronos Crypto Research Lab on http://${HOST}:${PORT}"
exec "${VENV_DIR}/bin/python" "${ROOT_DIR}/local_kronos_lab/app.py" --host "${HOST}" --port "${PORT}"
