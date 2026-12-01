#!/bin/bash
# Linux Guard - Executa o aplicativo usando o virtualenv do projeto.

cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

if [ -d "$PROJECT_DIR/.venv" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
fi

exec python3 "$PROJECT_DIR/app.py" "$@"
