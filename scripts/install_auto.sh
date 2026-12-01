#!/bin/bash
# Linux Guard - Instalação 100% automática
# ==========================================
# Detecta sua distro, instala o ClamAV pelo gerenciador de pacotes certo,
# cria o ambiente Python, instala as dependências, registra o atalho no
# menu de aplicativos e deixa tudo pronto para uso — sem passos manuais.
#
# Cobre:
#   - Família Debian  (apt/apt-get): Debian, Ubuntu, Mint, Pop!_OS, Elementary...
#   - Família Red Hat (dnf/yum):     Fedora, RHEL, CentOS, Rocky, AlmaLinux...
#   - Família Arch    (pacman):      Arch, Manjaro, EndeavourOS, Garuda...
#   - Família SUSE    (zypper):      openSUSE (Leap/Tumbleweed), SLES...
#   - Independente:   sem gerenciador de pacotes reconhecido (ex: distro
#                      minimalista, Nix, contêiner) — instala o que dá via
#                      pip/venv e orienta a instalar o ClamAV manualmente.
#
# Uso:
#   bash scripts/install_auto.sh
#
# Não precisa rodar como root: o script pede "sudo" só nos pontos pontuais
# que realmente exigem (instalar pacotes do sistema). O resto roda como o
# seu usuário normal.

set -u
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

# --------------------------------------------------------------------------
# Cores só se o terminal suportar (evita "lixo" ANSI em logs/pipes)
# --------------------------------------------------------------------------
if [ -t 1 ]; then
    C_BLUE="\033[1;34m"; C_GREEN="\033[1;32m"; C_YELLOW="\033[1;33m"
    C_RED="\033[1;31m"; C_RESET="\033[0m"
else
    C_BLUE=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_RESET=""
fi

step()  { echo -e "\n${C_BLUE}==> $1${C_RESET}"; }
ok()    { echo -e "${C_GREEN}✅ $1${C_RESET}"; }
warn()  { echo -e "${C_YELLOW}⚠️  $1${C_RESET}"; }
fail()  { echo -e "${C_RED}❌ $1${C_RESET}"; }

FAILED_STEPS=()

echo "=================================================================="
echo "  Linux Guard — Instalação automática"
echo "  Diretório do projeto: $PROJECT_DIR"
echo "=================================================================="

# --------------------------------------------------------------------------
# 0/6: detecta a arquitetura. PySide6 tem wheel oficial pré-compilada no
# PyPI para x86_64 e ARM64/aarch64 (Raspberry Pi 4/5, Armbian, Arch Linux
# ARM em modo 64-bit) — instala normal, sem baixar nada fora do pip. Em
# ARM de 32-bit (armv7l e afins) não existe wheel pronta: o pip tentaria
# compilar tudo na hora, o que é lento e pode falhar. Avisamos antes.
ARCH="$(uname -m)"
case "$ARCH" in
    x86_64|amd64)
        ok "Arquitetura: $ARCH (PC comum) — suporte completo."
        ;;
    aarch64|arm64)
        ok "Arquitetura: $ARCH (ARM 64-bit — Raspberry Pi, Armbian, Arch Linux ARM...) — suporte completo."
        ;;
    armv7l|armv6l|arm)
        warn "Arquitetura: $ARCH (ARM 32-bit)."
        echo "    O PySide6 (interface gráfica) não tem pacote pronto para ARM de 32-bit;"
        echo "    o pip tentaria compilar do zero, o que é lento e pode falhar nesta placa."
        echo "    O motor de varredura (ClamAV) funciona normalmente. Se quiser só a"
        echo "    proteção sem a janela gráfica, ou tiver uma imagem ARM64 (aarch64)"
        echo "    disponível para essa placa, é o caminho recomendado."
        ;;
    *)
        warn "Arquitetura: $ARCH (não testada por este instalador). Seguindo mesmo assim."
        ;;
esac

# --------------------------------------------------------------------------
# 1/6: já está instalado?
# --------------------------------------------------------------------------
if command -v clamscan >/dev/null 2>&1 && [ -d "$PROJECT_DIR/.venv" ]; then
    warn "ClamAV e o ambiente virtual já parecem instalados."
    echo "    Rodando mesmo assim para garantir que tudo está atualizado..."
fi

# --------------------------------------------------------------------------
# 2/6: detecta a família da distro e instala o ClamAV + dependências de sistema
# --------------------------------------------------------------------------
step "1/6: Detectando distribuição e instalando ClamAV"

DISTRO_FAMILY="desconhecida"

install_debian_family() {
    DISTRO_FAMILY="Debian"
    echo "Detectada família Debian (apt/apt-get) — Debian, Ubuntu, Mint, Pop!_OS, Armbian..."
    sudo apt-get update -y
    sudo apt-get install -y clamav clamav-daemon python3 python3-venv python3-pip
}

install_redhat_family() {
    DISTRO_FAMILY="Red Hat"
    local pm="$1"
    echo "Detectada família Red Hat ($pm) — Fedora, RHEL, CentOS, Rocky, AlmaLinux..."
    # clamav-update é o pacote do freshclam nessa família; nem toda versão
    # tem clamav-daemon como pacote separado, então tenta com fallback.
    sudo "$pm" install -y clamav clamav-update python3 python3-pip || \
        sudo "$pm" install -y clamav python3 python3-pip
}

install_arch_family() {
    DISTRO_FAMILY="Arch"
    echo "Detectada família Arch (pacman) — Arch, Manjaro, EndeavourOS, Arch Linux ARM..."
    sudo pacman -Sy --needed --noconfirm clamav python python-pip
}

install_suse_family() {
    DISTRO_FAMILY="SUSE"
    echo "Detectada família SUSE (zypper) — openSUSE Leap/Tumbleweed, SLES..."
    sudo zypper --non-interactive install clamav python3 python3-pip
}

if command -v apt-get >/dev/null 2>&1; then
    install_debian_family

elif command -v dnf >/dev/null 2>&1; then
    install_redhat_family dnf

elif command -v yum >/dev/null 2>&1; then
    install_redhat_family yum

elif command -v pacman >/dev/null 2>&1; then
    install_arch_family

elif command -v zypper >/dev/null 2>&1; then
    install_suse_family

else
    DISTRO_FAMILY="independente"
    warn "Nenhum gerenciador de pacotes conhecido foi encontrado (apt/dnf/yum/pacman/zypper)."
    echo "    Isso é comum em distros minimalistas, imagens de contêiner, ou sistemas"
    echo "    baseados em outro gerenciador (ex: Nix, Guix, apk/Alpine)."
    echo ""
    if command -v apk >/dev/null 2>&1; then
        echo "    Detectado 'apk' (Alpine) — tentando instalar mesmo assim:"
        sudo apk add --no-cache clamav clamav-libunrar python3 py3-pip || \
            warn "Falha ao instalar via apk. Instale manualmente: clamav, python3, py3-pip."
    else
        warn "Pulando a instalação automática do ClamAV nesta etapa."
        echo "    Instale manualmente o pacote do ClamAV para a sua distro (procure por"
        echo "    'clamav' e 'clamav-daemon'/'clamav-update' no gerenciador dela) e rode"
        echo "    este script de novo — ele detecta o ClamAV já instalado e continua."
    fi
fi

if command -v clamscan >/dev/null 2>&1; then
    ok "ClamAV encontrado no sistema ($(command -v clamscan))."
else
    fail "ClamAV não foi encontrado após a tentativa de instalação."
    FAILED_STEPS+=("Instalação do ClamAV (família: $DISTRO_FAMILY)")
fi

# --------------------------------------------------------------------------
# 3/6: atualiza o banco de assinaturas (freshclam) — não trava o script
# se falhar, porque o app também tenta atualizar sozinho depois.
# --------------------------------------------------------------------------
step "2/6: Atualizando banco de assinaturas de vírus (freshclam)"
if command -v freshclam >/dev/null 2>&1; then
    sudo systemctl stop clamav-freshclam 2>/dev/null || true
    if sudo freshclam 2>&1 | tail -5; then
        ok "Banco de assinaturas atualizado."
    else
        warn "freshclam não conseguiu atualizar agora (rede lenta ou serviço ocupado)."
        echo "    Sem problema: o Linux Guard tenta atualizar sozinho ao abrir, e você"
        echo "    também pode rodar 'sudo freshclam' manualmente depois."
    fi
    sudo systemctl start clamav-freshclam 2>/dev/null || true
else
    warn "freshclam não encontrado — pulando atualização de assinaturas por agora."
fi

# --------------------------------------------------------------------------
# 4/6: ambiente virtual Python + dependências do projeto
# --------------------------------------------------------------------------
step "3/6: Preparando o ambiente Python (.venv)"

PYTHON_BIN="$(command -v python3 || true)"
if [ -z "$PYTHON_BIN" ]; then
    fail "python3 não encontrado no PATH. Instale o Python 3.9+ e rode este script de novo."
    FAILED_STEPS+=("python3 ausente")
else
    if [ ! -d "$PROJECT_DIR/.venv" ]; then
        "$PYTHON_BIN" -m venv "$PROJECT_DIR/.venv" 2>/tmp/linuxguard_venv_err.txt
        if [ ! -f "$PROJECT_DIR/.venv/bin/activate" ]; then
            fail "Não foi possível criar o virtualenv (módulo 'venv' pode estar faltando)."
            cat /tmp/linuxguard_venv_err.txt 2>/dev/null
            echo "    Debian/Ubuntu: sudo apt-get install python3-venv"
            FAILED_STEPS+=("Criação do virtualenv")
        fi
    fi

    if [ -f "$PROJECT_DIR/.venv/bin/activate" ]; then
        # shellcheck disable=SC1091
        source "$PROJECT_DIR/.venv/bin/activate"
        step "4/6: Instalando dependências Python (fastapi, uvicorn, PySide6, watchdog)"
        pip install --upgrade pip --quiet
        if pip install -r "$PROJECT_DIR/requirements.txt" --quiet; then
            ok "Dependências Python instaladas no ambiente virtual."
            if [ -x "$PROJECT_DIR/engine/native/build_native.sh" ]; then
                "$PROJECT_DIR/engine/native/build_native.sh" || echo "Aviso: helper nativo opcional não compilado; fallback ativado."
            fi
        else
            fail "Falha ao instalar dependências Python via pip."
            FAILED_STEPS+=("pip install -r requirements.txt")
        fi
        deactivate 2>/dev/null || true
    fi
fi

# --------------------------------------------------------------------------
# 5/6: atalho no menu de aplicativos (mesma lógica do install_desktop_entry.sh,
# incorporada aqui para o processo ficar num único comando)
# --------------------------------------------------------------------------
step "5/6: Registrando o atalho no menu de aplicativos"
chmod +x scripts/*.sh 2>/dev/null || true

if [ -f "$PROJECT_DIR/linuxguard.desktop" ]; then
    mkdir -p "$HOME/.local/share/applications"
    DESKTOP_DEST="$HOME/.local/share/applications/linuxguard.desktop"
    sed "s|__INSTALL_DIR__|$PROJECT_DIR|g" "$PROJECT_DIR/linuxguard.desktop" > "$DESKTOP_DEST"
    chmod +x "$DESKTOP_DEST"
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    fi
    ok "Atalho instalado: procure por 'Linux Guard' no seu menu de aplicativos."
else
    warn "Arquivo linuxguard.desktop não encontrado — pulando criação do atalho."
fi

# --------------------------------------------------------------------------
# 6/6: resumo final
# --------------------------------------------------------------------------
echo ""
echo "=================================================================="
if [ ${#FAILED_STEPS[@]} -eq 0 ]; then
    ok "Instalação concluída com sucesso! (família: $DISTRO_FAMILY, arquitetura: $ARCH)"
    echo "=================================================================="
    echo ""
    echo "Para abrir o Linux Guard agora:"
    echo "  ./scripts/run.sh"
    echo ""
    echo "Ou procure por 'Linux Guard' no menu de aplicativos do seu sistema."
    echo ""
    echo "Para rodar em segundo plano e iniciar com o sistema (opcional):"
    echo "  ./scripts/service_ctl.sh enable"
    echo ""
    echo "Para validar que tudo está funcionando de ponta a ponta:"
    echo "  ./scripts/test.sh"
else
    fail "Instalação concluída com pendências (família: $DISTRO_FAMILY, arquitetura: $ARCH):"
    for item in "${FAILED_STEPS[@]}"; do
        echo "   - $item"
    done
    echo "=================================================================="
    echo ""
    echo "Resolva os pontos acima e rode este script de novo — ele reaproveita"
    echo "o que já deu certo e só refaz o que faltou."
    exit 1
fi
