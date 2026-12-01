#!/bin/bash
# Executa apenas o ícone de bandeja (assume que o backend já está rodando,
# seja via serviço systemd, seja iniciado por ele mesmo se necessário).
# Usado pelo serviço systemd --user linuxguard-tray.service.

cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

if [ -d "$PROJECT_DIR/.venv" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
fi

cd "$PROJECT_DIR/frontend"
exec python3 tray.py
