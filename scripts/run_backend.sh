#!/bin/bash
# Executa apenas o backend (FastAPI/uvicorn), sem GUI.
# Usado pelo serviço systemd --user linuxguard-backend.service.

cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

if [ -d "$PROJECT_DIR/.venv" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
fi

cd "$PROJECT_DIR/backend"
exec python3 -m uvicorn main:app --host 127.0.0.1 --port 8756 --log-level warning
