#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${ROOT_DIR}/.venv-kronos-server"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-7860}"
WORKERS="${WORKERS:-1}"
TIMEOUT="${TIMEOUT:-240}"

if [[ ! -d "${VENV_DIR}" ]]; then
  echo "Creating virtual environment at ${VENV_DIR}"
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi

echo "Installing / checking server dependencies..."
"${VENV_DIR}/bin/python" -m pip install --upgrade pip "setuptools<82" wheel >/dev/null
"${VENV_DIR}/bin/pip" install -r "${ROOT_DIR}/requirements-server.txt" >/dev/null

echo "Starting Kronos Crypto Research Lab with gunicorn on ${HOST}:${PORT}"
cd "${ROOT_DIR}"
exec "${VENV_DIR}/bin/gunicorn" \
  --bind "${HOST}:${PORT}" \
  --workers "${WORKERS}" \
  --threads 2 \
  --timeout "${TIMEOUT}" \
  --access-logfile "-" \
  --error-logfile "-" \
  "local_kronos_lab.app:app"
