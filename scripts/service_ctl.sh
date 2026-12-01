#!/bin/bash
# Linux Guard - Controle dos serviços de usuário (systemd --user)
#
# Todos os comandos aqui operam em "systemctl --user": não precisam de root
# nem em nenhum momento, e o efeito é sempre visível/reversível via:
#   systemctl --user status linuxguard-backend linuxguard-tray
#
# Uso:
#   scripts/service_ctl.sh install     # copia as units para ~/.config/systemd/user
#   scripts/service_ctl.sh enable      # ativa autostart no login (background + tray)
#   scripts/service_ctl.sh disable     # desativa autostart (reversível a qualquer momento)
#   scripts/service_ctl.sh start       # inicia agora, sem mexer no autostart
#   scripts/service_ctl.sh stop        # para agora
#   scripts/service_ctl.sh status      # mostra o estado atual
#   scripts/service_ctl.sh uninstall   # remove as units completamente

set -e
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

USER_SYSTEMD_DIR="$HOME/.config/systemd/user"
SERVICES=(linuxguard-backend.service linuxguard-tray.service)

install_units() {
    mkdir -p "$USER_SYSTEMD_DIR"
    chmod +x scripts/run_backend.sh scripts/run_tray.sh
    for svc in "${SERVICES[@]}"; do
        sed "s|__INSTALL_DIR__|$PROJECT_DIR|g" "systemd/$svc" > "$USER_SYSTEMD_DIR/$svc"
    done
    systemctl --user daemon-reload
    echo "✅ Units systemd instaladas em $USER_SYSTEMD_DIR"
}

case "${1:-}" in
    install)
        install_units
        ;;
    enable)
        install_units
        systemctl --user enable --now linuxguard-backend.service
        systemctl --user enable --now linuxguard-tray.service
        # loginctl linger permite que o serviço --user continue rodando mesmo
        # sem uma sessão gráfica ativa (ex: logout/login rápido). Não exige
        # root permanente: é uma chamada pontual, e é reversível com
        # 'loginctl disable-linger'.
        if command -v loginctl >/dev/null 2>&1; then
            loginctl enable-linger "$USER" 2>/dev/null || \
                echo "⚠️  Não foi possível habilitar 'linger' automaticamente (pode pedir sudo manualmente: loginctl enable-linger \$USER). Sem isso, o serviço para ao encerrar a sessão gráfica, o que já é o comportamento padrão."
        fi
        echo "✅ Linux Guard configurado para iniciar automaticamente com o sistema."
        ;;
    disable)
        systemctl --user disable --now linuxguard-backend.service 2>/dev/null || true
        systemctl --user disable --now linuxguard-tray.service 2>/dev/null || true
        if command -v loginctl >/dev/null 2>&1; then
            loginctl disable-linger "$USER" 2>/dev/null || true
        fi
        echo "✅ Autostart desativado. O Linux Guard não vai mais iniciar sozinho com o sistema."
        ;;
    start)
        install_units
        systemctl --user start linuxguard-backend.service
        systemctl --user start linuxguard-tray.service
        echo "✅ Linux Guard iniciado em segundo plano (sem alterar o autostart)."
        ;;
    stop)
        systemctl --user stop linuxguard-backend.service 2>/dev/null || true
        systemctl --user stop linuxguard-tray.service 2>/dev/null || true
        echo "✅ Linux Guard parado."
        ;;
    status)
        systemctl --user status linuxguard-backend.service linuxguard-tray.service --no-pager 2>&1 || true
        ;;
    uninstall)
        systemctl --user disable --now linuxguard-backend.service 2>/dev/null || true
        systemctl --user disable --now linuxguard-tray.service 2>/dev/null || true
        for svc in "${SERVICES[@]}"; do
            rm -f "$USER_SYSTEMD_DIR/$svc"
        done
        systemctl --user daemon-reload
        if command -v loginctl >/dev/null 2>&1; then
            loginctl disable-linger "$USER" 2>/dev/null || true
        fi
        echo "✅ Serviços do Linux Guard removidos completamente."
        ;;
    *)
        echo "Uso: $0 {install|enable|disable|start|stop|status|uninstall}"
        exit 1
        ;;
esac
