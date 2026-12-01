#!/bin/bash
# Linux Guard - Instala o atalho .desktop no menu de aplicativos do usuário.
# Substitui __INSTALL_DIR__ pelo caminho absoluto real do projeto.

set -e
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

chmod +x scripts/run.sh scripts/install.sh scripts/install_clamav.sh

mkdir -p "$HOME/.local/share/applications"
DEST="$HOME/.local/share/applications/linuxguard.desktop"

sed "s|__INSTALL_DIR__|$PROJECT_DIR|g" linuxguard.desktop > "$DEST"
chmod +x "$DEST"

# Atualiza o cache do menu de aplicativos, se o comando existir
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
fi

echo "Atalho instalado em: $DEST"
echo "Linux Guard já deve aparecer no seu menu de aplicativos (procure por 'Linux Guard')."
