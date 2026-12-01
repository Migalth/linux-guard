#!/bin/bash
# Constrói um pacote .deb do Linux Guard.
# O pacote instala o código em /opt/linuxguard e depende do pacote "clamav"
# do próprio repositório da distro (o motor não é embutido no .deb).
#
# Uso: scripts/build_deb.sh
# Gera: dist/linuxguard_<versao>_all.deb

set -e
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"
VERSION="1.0.0"
PKG_NAME="linuxguard"
BUILD_DIR="$(mktemp -d)"
PKG_ROOT="$BUILD_DIR/${PKG_NAME}_${VERSION}_all"

echo "=== Construindo pacote .deb do Linux Guard v$VERSION ==="

mkdir -p "$PKG_ROOT/DEBIAN"
mkdir -p "$PKG_ROOT/opt/linuxguard"
mkdir -p "$PKG_ROOT/usr/share/applications"
mkdir -p "$PKG_ROOT/usr/share/icons/hicolor/256x256/apps"
mkdir -p "$PKG_ROOT/usr/bin"

# Copia o código-fonte (exclui artefatos de build/dev)
for item in backend frontend engine scripts systemd assets docs app.py requirements.txt README.md CHANGELOG.md LICENSE SECURITY.md linuxguard.desktop VERSION; do
    if [ -e "$PROJECT_DIR/$item" ]; then
        cp -a "$PROJECT_DIR/$item" "$PKG_ROOT/opt/linuxguard/"
    fi
done
find "$PKG_ROOT/opt/linuxguard" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find "$PKG_ROOT/opt/linuxguard" -name "*.pyc" -delete 2>/dev/null || true

# Ícone e atalho .desktop apontando para o caminho fixo de instalação
cp assets/icon.png "$PKG_ROOT/usr/share/icons/hicolor/256x256/apps/linuxguard.png"
sed "s|__INSTALL_DIR__|/opt/linuxguard|g" linuxguard.desktop > "$PKG_ROOT/usr/share/applications/linuxguard.desktop"
sed -i "s|Icon=.*|Icon=linuxguard|" "$PKG_ROOT/usr/share/applications/linuxguard.desktop"

# Wrapper em /usr/bin para permitir rodar "linuxguard" no terminal
cat > "$PKG_ROOT/usr/bin/linuxguard" << 'EOF'
#!/bin/bash
exec /opt/linuxguard/scripts/run.sh "$@"
EOF
chmod +x "$PKG_ROOT/usr/bin/linuxguard"

# Metadados do pacote
cat > "$PKG_ROOT/DEBIAN/control" << EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), python3-venv, python3-pip, clamav, clamav-daemon, python3-watchdog
Maintainer: Linux Guard Project <noreply@example.com>
Description: Antivírus com interface gráfica para Linux
 Linux Guard orquestra o motor ClamAV por trás de uma API em Python
 (FastAPI) e uma interface gráfica em Python (PySide6), com varredura
 rápida/completa/personalizada, quarentena, ícone de bandeja e
 atualização automática de assinaturas.
EOF

# postinst: cria o venv e instala dependências Python na primeira instalação,
# sem exigir que o usuário rode passos manuais depois do "apt install".
cat > "$PKG_ROOT/DEBIAN/postinst" << 'EOF'
#!/bin/bash
set -e
INSTALL_DIR=/opt/linuxguard
if [ ! -d "$INSTALL_DIR/.venv" ]; then
    python3 -m venv "$INSTALL_DIR/.venv"
fi
"$INSTALL_DIR/.venv/bin/pip" install --upgrade pip --quiet
"$INSTALL_DIR/.venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt" --quiet
chmod +x "$INSTALL_DIR"/scripts/*.sh
if [ -x "$INSTALL_DIR/engine/native/build_native.sh" ]; then
    "$INSTALL_DIR/engine/native/build_native.sh" || echo "Aviso: helper nativo indisponível; usando fallback Python/C."
fi
update-desktop-database /usr/share/applications 2>/dev/null || true
echo "Linux Guard instalado. Abra pelo menu de aplicativos ou rode: linuxguard"
exit 0
EOF
chmod +x "$PKG_ROOT/DEBIAN/postinst"

# prerm/postrm: desativa e remove os serviços de usuário antes de desinstalar
# (item pedido: "remoção limpa do serviço de inicialização"). Isso roda por
# usuário porque são serviços --user; não há como o pacote .deb (que roda
# como root) desativar serviços de sessões de usuário diretamente, então
# deixamos o aviso explícito — é a limitação real do modelo systemd --user.
cat > "$PKG_ROOT/DEBIAN/prerm" << 'EOF'
#!/bin/bash
echo "Nota: se você ativou 'Iniciar com o sistema', rode antes de continuar (como seu usuário normal, sem sudo):"
echo "  /opt/linuxguard/scripts/service_ctl.sh uninstall"
exit 0
EOF
chmod +x "$PKG_ROOT/DEBIAN/prerm"

cat > "$PKG_ROOT/DEBIAN/postrm" << 'EOF'
#!/bin/bash
rm -rf /opt/linuxguard/.venv
update-desktop-database /usr/share/applications 2>/dev/null || true
exit 0
EOF
chmod +x "$PKG_ROOT/DEBIAN/postrm"

mkdir -p dist
dpkg-deb --build --root-owner-group "$PKG_ROOT" "dist/${PKG_NAME}_${VERSION}_all.deb"

rm -rf "$BUILD_DIR"
echo ""
echo "✅ Pacote gerado em: dist/${PKG_NAME}_${VERSION}_all.deb"
echo "Instale com: sudo apt install ./dist/${PKG_NAME}_${VERSION}_all.deb"
