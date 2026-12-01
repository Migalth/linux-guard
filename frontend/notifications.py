"""
Notificações do sistema para o Linux Guard.

Usa 'notify-send' (presente na grande maioria das distros com ambiente
gráfico — faz parte do libnotify-bin/notification-daemon) em vez de uma
biblioteca Python de D-Bus, para não adicionar mais uma dependência pip.
Se notify-send não existir, cai para um print no stderr: nunca derruba o
processo do tray por causa de uma notificação.
"""

import shutil
import subprocess

_notify_send_path = shutil.which("notify-send")


def notify(title: str, message: str, urgency: str = "normal"):
    """urgency: 'low' | 'normal' | 'critical'"""
    if _notify_send_path:
        try:
            subprocess.run(
                [_notify_send_path, "--app-name=Linux Guard", f"--urgency={urgency}", title, message],
                timeout=3,
                capture_output=True,
            )
            return
        except Exception:
            pass
    # Fallback silencioso-ish: não trava, não lança, só registra.
    print(f"[Linux Guard notify:{urgency}] {title}: {message}")
