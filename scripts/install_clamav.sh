#!/bin/bash
# Linux Guard - Instalação do ClamAV e dependências
# Suporta distros baseadas em Debian/Ubuntu (apt), Fedora (dnf) e Arch (pacman).

set -e

echo "=== Linux Guard: instalando ClamAV e dependências do sistema ==="

if command -v apt-get >/dev/null 2>&1; then
    echo "Detectado apt (Debian/Ubuntu/Mint/Pop!_OS)"
    sudo apt-get update
    sudo apt-get install -y clamav clamav-daemon python3-pip python3-venv

elif command -v dnf >/dev/null 2>&1; then
    echo "Detectado dnf (Fedora)"
    sudo dnf install -y clamav clamav-update python3-pip

elif command -v pacman >/dev/null 2>&1; then
    echo "Detectado pacman (Arch/Manjaro)"
    sudo pacman -Sy --needed --noconfirm clamav python-pip

else
    echo "Gerenciador de pacotes não reconhecido. Instale manualmente:"
    echo "  - clamav (clamscan, freshclam)"
    echo "  - python3-pip"
    exit 1
fi

echo ""
echo "=== Atualizando banco de definições de vírus (freshclam) ==="
sudo systemctl stop clamav-freshclam 2>/dev/null || true
sudo freshclam || echo "Aviso: freshclam falhou (talvez precise configurar o serviço). Você pode tentar novamente pelo app."
sudo systemctl start clamav-freshclam 2>/dev/null || true

echo ""
echo "ClamAV instalado com sucesso."
