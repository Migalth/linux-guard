#!/usr/bin/env python3
"""
Linux Guard - Ícone de bandeja
================================
Processo leve e independente da janela principal: mostra o estado de
proteção (ativo/pausado/alerta), o resultado do último escaneamento, e dá
acesso rápido para pausar a proteção ou abrir a janela principal.

Fica de pé mesmo com a janela principal fechada — é isso que viabiliza
"executar em segundo plano" sem manter uma janela grande aberta.
"""

import sys
import os
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QMessageBox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_client import LinuxGuardClient, ApiError
from notifications import notify
from i18n import t

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "icons")
POLL_INTERVAL_MS = 5000  # status geral muda devagar; não precisa de polling agressivo


def icon_path(name: str) -> str:
    return os.path.join(ASSETS_DIR, f"{name}.png")


class LinuxGuardTray:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)  # o tray É a "janela" persistente

        self.client = LinuxGuardClient()
        self.paused = False
        self._last_threat_count_seen = 0
        self._backend_was_reachable = True

        self.tray = QSystemTrayIcon()
        self.tray.setIcon(QIcon(icon_path("tray-idle")))
        self.tray.setToolTip(t("tray.tooltip_checking"))

        self._build_menu()
        self.tray.show()

        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start(POLL_INTERVAL_MS)
        self.refresh_status()  # primeira checagem imediata, não espera o 1º intervalo

    def _build_menu(self):
        menu = QMenu()

        self.status_action = QAction(t("tray.checking"))
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)

        self.last_scan_action = QAction(t("tray.last_scan_none"))
        self.last_scan_action.setEnabled(False)
        menu.addAction(self.last_scan_action)

        menu.addSeparator()

        self.quick_scan_action = QAction(t("tray.menu_quick_scan"))
        self.quick_scan_action.triggered.connect(self.trigger_quick_scan)
        menu.addAction(self.quick_scan_action)

        menu.addSeparator()

        self.realtime_action = QAction(t("tray.menu_realtime_enable"))
        self.realtime_action.setCheckable(True)
        self.realtime_action.triggered.connect(self.toggle_realtime)
        menu.addAction(self.realtime_action)

        self.open_action = QAction(t("tray.menu_open"))
        self.open_action.triggered.connect(self.open_main_window)
        menu.addAction(self.open_action)

        menu.addSeparator()

        self.pause_action = QAction(t("tray.menu_pause"))
        self.pause_action.setCheckable(True)
        self.pause_action.triggered.connect(self.toggle_pause)
        menu.addAction(self.pause_action)

        menu.addSeparator()

        quit_action = QAction(t("tray.menu_quit"))
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)

    def _on_activated(self, reason):
        # Clique simples (Trigger) ou duplo abre a janela principal, como a
        # maioria dos usuários espera de um ícone de bandeja.
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_main_window()

    def refresh_status(self):
        try:
            summary = self.client.status_summary()
        except ApiError:
            if self._backend_was_reachable:
                notify(t("app.title"), t("tray.notify_backend_down"), urgency="critical")
            self._backend_was_reachable = False
            self.tray.setIcon(QIcon(icon_path("tray-disabled")))
            self.tray.setToolTip(t("tray.tooltip_backend_down"))
            self.status_action.setText(t("tray.backend_unreachable"))
            return

        self._backend_was_reachable = True

        self.realtime_action.setChecked(summary.get("realtime_protection_active", False))
        self.realtime_action.setText(
            t("tray.menu_realtime_disable") if summary.get("realtime_protection_active") else t("tray.menu_realtime_enable")
        )

        if not summary["clamav_installed"]:
            self.tray.setIcon(QIcon(icon_path("tray-disabled")))
            self.tray.setToolTip(t("tray.tooltip_not_installed"))
            self.status_action.setText(t("tray.not_installed"))
            return

        if self.paused:
            self.tray.setIcon(QIcon(icon_path("tray-paused")))
            self.tray.setToolTip(t("tray.tooltip_paused"))
            self.status_action.setText(t("tray.paused"))
        elif summary["scan_in_progress"]:
            cur = summary.get("current_scan") or {}
            pct = cur.get("progress_pct")
            pct_str = f" ({pct}%)" if pct is not None else ""
            self.tray.setIcon(QIcon(icon_path("tray-active")))
            self.tray.setToolTip(t("tray.tooltip_scanning", pct=pct_str))
            self.status_action.setText(t("tray.scanning", pct=pct_str))
        else:
            self.tray.setIcon(QIcon(icon_path("tray-active")))
            self.tray.setToolTip(t("tray.tooltip_active"))
            self.status_action.setText(t("tray.active"))

        last_scan = summary.get("last_scan")
        if last_scan:
            n_threats = len(last_scan.get("threats", []))
            when = last_scan.get("finished_at") or last_scan.get("started_at")
            when_str = time.strftime("%d/%m %H:%M", time.localtime(when)) if when else "—"
            if n_threats > 0:
                self.last_scan_action.setText(t("tray.last_scan_threats", when=when_str, n=n_threats))
                # Notifica só quando o NÚMERO de ameaças aumenta desde a última
                # checagem, para não repetir a mesma notificação a cada poll.
                if n_threats > self._last_threat_count_seen:
                    notify(
                        t("tray.notify_threat_title"),
                        t("tray.notify_threat_body", n=n_threats),
                        urgency="critical",
                    )
                    self.tray.setIcon(QIcon(icon_path("tray-alert")))
                self._last_threat_count_seen = n_threats
            else:
                self.last_scan_action.setText(t("tray.last_scan_clean", when=when_str))
                self._last_threat_count_seen = 0
        else:
            self.last_scan_action.setText(t("tray.last_scan_none"))

    def trigger_quick_scan(self):
        try:
            self.client.start_scan_typed("quick", recursive=True)
            notify(t("app.title"), t("tray.notify_quick_scan_started"))
        except ApiError as e:
            notify(t("app.title"), t("tray.notify_quick_scan_error", error=e), urgency="critical")

    def toggle_realtime(self, checked: bool):
        try:
            if checked:
                self.client.enable_realtime()
                notify(t("app.title"), t("tray.notify_realtime_on"))
            else:
                self.client.disable_realtime()
                notify(t("app.title"), t("tray.notify_realtime_off"))
        except ApiError as e:
            notify(t("app.title"), t("tray.notify_realtime_error", error=e), urgency="critical")
            self.realtime_action.setChecked(not checked)  # reverte o toggle visual se a chamada falhou

    def open_main_window(self):
        # Evita depender de D-Bus/activation complexa: reaproveita o mesmo
        # app.py usado no atalho .desktop, lançando-o como processo separado
        # se ainda não estiver rodando. Simples e robusto entre DEs distintos.
        import subprocess
        project_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        run_script = os.path.join(project_dir, "scripts", "open_main_window.sh")
        subprocess.Popen([run_script], start_new_session=True)

    def toggle_pause(self, checked: bool):
        self.paused = checked
        self.pause_action.setText(t("tray.menu_resume") if checked else t("tray.menu_pause"))
        notify(t("app.title"), t("tray.notify_paused") if checked else t("tray.notify_resumed"))
        self.refresh_status()

    def quit(self):
        self.tray.hide()
        self.app.quit()

    def run(self):
        return self.app.exec()


def main():
    tray = LinuxGuardTray()
    sys.exit(tray.run())


if __name__ == "__main__":
    main()
