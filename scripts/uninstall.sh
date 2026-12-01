#!/bin/bash
# Linux Guard - Desinstalação
#
# Remove os serviços de segundo plano, o atalho do menu de aplicativos e,
# opcionalmente, todos os dados do usuário (histórico, quarentena, configs).
#
# Isto NÃO desinstala o ClamAV do sistema (ele pode estar sendo usado por
# outras ferramentas) nem remove esta pasta do projeto — depois de rodar
# este script, você pode simplesmente apagar a pasta manualmente.

set -e
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

echo "=== Desinstalando o Linux Guard ==="

echo "1/3: Parando e removendo os serviços de segundo plano…"
if command -v systemctl >/dev/null 2>&1; then
    bash scripts/service_ctl.sh uninstall || true
else
    echo "   systemctl não encontrado, pulando (nada para remover)."
fi

echo "2/3: Removendo o atalho do menu de aplicativos…"
DESKTOP_FILE="$HOME/.local/share/applications/linuxguard.desktop"
if [ -f "$DESKTOP_FILE" ]; then
    rm -f "$DESKTOP_FILE"
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    fi
    echo "   Removido: $DESKTOP_FILE"
else
    echo "   Nenhum atalho encontrado em $DESKTOP_FILE (já removido ou nunca instalado)."
fi

echo "3/3: Dados do usuário (histórico, quarentena, configurações)"
DATA_DIR="$HOME/.local/share/linuxguard"
CONFIG_DIR="$HOME/.config/linuxguard"
QUARANTINE_DIR="$HOME/.linuxguard"

echo "   Os seguintes diretórios contêm seus dados (histórico, arquivos em quarentena, configurações):"
[ -d "$DATA_DIR" ] && echo "     - $DATA_DIR"
[ -d "$CONFIG_DIR" ] && echo "     - $CONFIG_DIR"
[ -d "$QUARANTINE_DIR" ] && echo "     - $QUARANTINE_DIR"

read -r -p "   Deseja apagar esses dados também? Isso é IRREVERSÍVEL. [s/N] " resposta
case "$resposta" in
    [sS]|[sS][iI][mM])
        rm -rf "$DATA_DIR" "$CONFIG_DIR" "$QUARANTINE_DIR"
        echo "   Dados removidos."
        ;;
    *)
        echo "   Dados mantidos. Remova manualmente quando quiser."
        ;;
esac

echo ""
echo "✅ Linux Guard desinstalado."
echo "   O ambiente virtual Python (.venv) e o código-fonte continuam em:"
echo "   $PROJECT_DIR"
echo "   Você pode apagar essa pasta manualmente se não for mais usar o Linux Guard."
echo ""
echo "   O ClamAV NÃO foi removido do sistema (pode estar em uso por outras ferramentas)."
echo "   Para removê-lo manualmente: sudo apt remove clamav clamav-daemon  (ou dnf/pacman equivalente)"
