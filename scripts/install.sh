#!/bin/bash
# Linux Guard - Instalação completa
# Cria um virtualenv, instala dependências Python e o ClamAV no sistema.

set -e
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

echo "=== Linux Guard: instalação completa ==="
echo "Diretório do projeto: $PROJECT_DIR"

# 1. Instala o ClamAV (motor de antivírus) no sistema
bash scripts/install_clamav.sh

# 2. Cria ambiente virtual Python isolado
echo ""
echo "=== Criando ambiente virtual Python (.venv) ==="
python3 -m venv .venv
source .venv/bin/activate

# 3. Instala dependências Python (backend + GUI)
echo ""
echo "=== Instalando dependências Python ==="
pip install --upgrade pip
pip install -r requirements.txt

# Helper C/Assembly opcional; ClamAV continua sendo o motor de detecção.
if [ -x "engine/native/build_native.sh" ]; then
    engine/native/build_native.sh || echo "Aviso: helper nativo não compilado; fallback habilitado."
fi

echo ""
echo "=== Instalação concluída! ==="
echo "Para rodar o Linux Guard:"
echo "  ./scripts/run.sh"
echo ""
echo "Ou para instalar o atalho no menu de aplicativos:"
echo "  ./scripts/install_desktop_entry.sh"
