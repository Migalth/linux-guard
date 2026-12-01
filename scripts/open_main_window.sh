#!/bin/bash
# Abre a janela principal do Linux Guard. Usado pelo ícone de bandeja.
# Se o backend já estiver rodando (via serviço systemd), app.py detecta
# isso e não sobe uma segunda instância — só abre a GUI.

cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

if [ -d "$PROJECT_DIR/.venv" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
fi

exec python3 "$PROJECT_DIR/app.py"
