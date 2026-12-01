"""
Linux Guard - Interface Gráfica (PySide6)
==========================================
Fala apenas com o backend local (FastAPI, api_client.py).
Não chama o ClamAV diretamente: toda lógica de motor vive no backend.
"""

import sys
import os
import time

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QIcon, QAction, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QTabWidget,
    QMessageBox,
    QLineEdit,
    QCheckBox,
    QComboBox,
    QStatusBar,
    QFrame,
    QRadioButton,
    QButtonGroup,
    QTextEdit,
)

from api_client import LinuxGuardClient, ApiError
from notifications import notify
from i18n import t
import i18n as i18n_mod
import theme

POLL_INTERVAL_MS = 700
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")


# ----------------------------------------------------------------------
# Threads de background (para não travar a UI durante polling/scan)
# ----------------------------------------------------------------------

class ScanPollWorker(QThread):
    """Consulta periodicamente /api/scan/{id} e emite o status."""
    status_updated = Signal(dict)
    finished_scan = Signal(dict)
    error = Signal(str)

    def __init__(self, client: LinuxGuardClient, scan_id: str):
        super().__init__()
        self.client = client
        self.scan_id = scan_id
        self._running = True

    def run(self):
        while self._running:
            try:
                status = self.client.get_scan_status(self.scan_id)
            except ApiError as e:
                self.error.emit(str(e))
                return
            self.status_updated.emit(status)
            if status["status"] in ("completed", "error", "cancelled"):
                self.finished_scan.emit(status)
                return
            time.sleep(POLL_INTERVAL_MS / 1000)

    def stop(self):
        self._running = False


class UpdatePollWorker(QThread):
    status_updated = Signal(dict)
    finished_update = Signal(dict)
    error = Signal(str)

    def __init__(self, client: LinuxGuardClient, update_id: str):
        super().__init__()
        self.client = client
        self.update_id = update_id

    def run(self):
        while True:
            try:
                status = self.client.get_update_status(self.update_id)
            except ApiError as e:
                self.error.emit(str(e))
                return
            self.status_updated.emit(status)
            if status["status"] in ("completed", "error"):
                self.finished_update.emit(status)
                return
            time.sleep(POLL_INTERVAL_MS / 1000)


def format_elapsed(seconds: float) -> str:
    if seconds is None:
        return "—"
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


# ----------------------------------------------------------------------
# Aba: Varredura
# ----------------------------------------------------------------------

class ScanTab(QWidget):
    def __init__(self, client: LinuxGuardClient, status_bar: QStatusBar):
        super().__init__()
        self.client = client
        self.status_bar = status_bar
        self.current_scan_id = None
        self.poll_worker = None
        self._cancel_requested_at = None

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        # Proteção em tempo real: monitora pastas sensíveis e escaneia
        # arquivos novos automaticamente, sem precisar iniciar um scan manual.
        realtime_row = QHBoxLayout()
        self.realtime_btn = QPushButton(t("scan.realtime_enable"))
        self.realtime_btn.setObjectName("accentButton")
        self.realtime_btn.setCheckable(True)
        self.realtime_btn.setMinimumWidth(320)
        self.realtime_btn.clicked.connect(self.toggle_realtime)
        self.realtime_status_label = QLabel(t("scan.realtime_inactive"))
        self.realtime_status_label.setStyleSheet("color: #9aa0b4; font-size: 11px;")
        realtime_row.addWidget(self.realtime_btn)
        realtime_row.addWidget(self.realtime_status_label, stretch=1)
        layout.addLayout(realtime_row)

        # Aviso de escopo: evita que o usuário confunda "proteção em tempo
        # real ativada" com "todo o disco monitorado o tempo todo" — ela só
        # cobre as pastas listadas em MONITORED_PATHS (ver backend).
        self.realtime_scope_label = QLabel(t("scan.realtime_scope_hint_generic"))
        self.realtime_scope_label.setWordWrap(True)
        self.realtime_scope_label.setStyleSheet("color: #6f7488; font-size: 11px; margin-top: -6px;")
        layout.addWidget(self.realtime_scope_label)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(sep)

        # Tipo de varredura: rápida / completa / personalizada
        type_label = QLabel(t("scan.type_label"))
        type_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(type_label)

        type_row = QHBoxLayout()
        self.type_group = QButtonGroup(self)
        self.radio_quick = QRadioButton(t("scan.type_quick"))
        self.radio_full = QRadioButton(t("scan.type_full"))
        self.radio_custom = QRadioButton(t("scan.type_custom"))
        self.radio_quick.setChecked(True)
        for i, rb in enumerate([self.radio_quick, self.radio_full, self.radio_custom]):
            self.type_group.addButton(rb, i)
            type_row.addWidget(rb)
        self.type_group.idClicked.connect(self._on_type_changed)
        layout.addLayout(type_row)

        # Seletor de caminho (só relevante para "Personalizada")
        path_row = QHBoxLayout()
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText(t("scan.path_placeholder"))
        self.path_input.setEnabled(False)
        self.browse_btn = QPushButton(t("scan.browse"))
        self.browse_btn.setEnabled(False)
        self.browse_btn.clicked.connect(self.browse_path)
        path_row.addWidget(self.path_input)
        path_row.addWidget(self.browse_btn)
        layout.addLayout(path_row)

        self.recursive_check = QCheckBox(t("scan.recursive"))
        self.recursive_check.setChecked(True)
        layout.addWidget(self.recursive_check)

        # Botões de ação
        action_row = QHBoxLayout()
        self.scan_btn = QPushButton(t("scan.start"))
        self.scan_btn.setObjectName("primaryButton")
        self.scan_btn.clicked.connect(self.start_scan)
        self.cancel_btn = QPushButton(t("scan.cancel"))
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_scan)
        action_row.addWidget(self.scan_btn)
        action_row.addWidget(self.cancel_btn)
        layout.addLayout(action_row)

        # Progresso detalhado: arquivo atual, tempo decorrido, %
        self.progress_label = QLabel(t("scan.ready"))
        layout.addWidget(self.progress_label)

        self.current_file_label = QLabel("")
        self.current_file_label.setStyleSheet("color: #9aa0b4; font-size: 11px;")
        self.current_file_label.setWordWrap(True)
        layout.addWidget(self.current_file_label)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        self.elapsed_label = QLabel("")
        self.elapsed_label.setStyleSheet("color: #9aa0b4; min-width: 70px;")
        progress_row.addWidget(self.progress_bar, stretch=1)
        progress_row.addWidget(self.elapsed_label)
        layout.addLayout(progress_row)

        # Resultados
        results_label = QLabel(t("scan.results_title"))
        results_label.setStyleSheet("font-weight: 600; margin-top: 10px;")
        layout.addWidget(results_label)
        self.results_list = QListWidget()
        layout.addWidget(self.results_list, stretch=1)

        self.refresh_realtime_status()

    def refresh_realtime_status(self):
        try:
            status = self.client.get_realtime_status()
        except ApiError:
            self.realtime_status_label.setText(t("scan.realtime_backend_down"))
            return
        active = status.get("active", False)
        self.realtime_btn.setChecked(active)
        self.realtime_btn.setText(t("scan.realtime_disable") if active else t("scan.realtime_enable"))
        if active:
            self.realtime_status_label.setText(t("scan.realtime_active"))
        elif not status.get("available", True):
            self.realtime_status_label.setText(t("scan.realtime_unavailable", error=status.get("error")))
        else:
            self.realtime_status_label.setText(t("scan.realtime_inactive"))

        # Lista as pastas monitoradas de verdade (vindas do backend) em vez de
        # um texto fixo na GUI, para não desatualizar se MONITORED_PATHS mudar.
        # Encurta o $HOME de volta para "~" só na exibição (o backend precisa
        # do caminho absoluto para o watchdog, mas "~/Downloads" lê melhor
        # na interface do que "/home/usuario/Downloads").
        monitored = status.get("monitored_paths") or []
        if monitored:
            home = os.path.expanduser("~")
            display_paths = [
                p.replace(home, "~", 1) if home and p.startswith(home) else p
                for p in monitored
            ]
            paths_str = ", ".join(display_paths)
            self.realtime_scope_label.setText(t("scan.realtime_scope_hint", paths=paths_str))
        else:
            self.realtime_scope_label.setText(t("scan.realtime_scope_hint_generic"))

    def toggle_realtime(self, checked: bool):
        self.realtime_btn.setEnabled(False)
        try:
            if checked:
                self.client.enable_realtime()
                notify(t("app.title"), t("scan.realtime_on_notify"))
            else:
                self.client.disable_realtime()
                notify(t("app.title"), t("scan.realtime_off_notify"))
        except ApiError as e:
            QMessageBox.critical(self, t("scan.comm_error_title"), t("scan.realtime_toggle_error", error=e))
        self.realtime_btn.setEnabled(True)
        self.refresh_realtime_status()

    def _on_type_changed(self, _id):
        is_custom = self.radio_custom.isChecked()
        self.path_input.setEnabled(is_custom)
        self.browse_btn.setEnabled(is_custom)

    def browse_path(self):
        path = QFileDialog.getExistingDirectory(self, t("scan.browse"))
        if path:
            self.path_input.setText(path)

    def _selected_scan_type(self) -> str:
        if self.radio_quick.isChecked():
            return "quick"
        if self.radio_full.isChecked():
            return "full"
        return "custom"

    def start_scan(self):
        scan_type = self._selected_scan_type()
        path = None
        if scan_type == "custom":
            path = self.path_input.text().strip()
            if not path:
                QMessageBox.warning(self, t("scan.path_empty_title"), t("scan.path_empty_body"))
                return

        if scan_type == "full":
            confirm = QMessageBox.question(
                self, t("scan.full_confirm_title"), t("scan.full_confirm_body")
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        try:
            result = self.client.start_scan_typed(scan_type, path, self.recursive_check.isChecked())
        except ApiError as e:
            QMessageBox.critical(self, t("scan.start_error_title"), str(e))
            return

        self.current_scan_id = result["scan_id"]
        self._cancel_requested_at = None
        self.results_list.clear()
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText(t("scan.status_scanning"))
        self.current_file_label.setText("")
        self.scan_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText(t("scan.cancel"))
        self.status_bar.showMessage(t("scan.status_scanning"))

        self.poll_worker = ScanPollWorker(self.client, self.current_scan_id)
        self.poll_worker.status_updated.connect(self.on_status_update)
        self.poll_worker.finished_scan.connect(self.on_scan_finished)
        self.poll_worker.error.connect(self.on_scan_error)
        self.poll_worker.start()

    def on_status_update(self, status: dict):
        pct = status.get("progress_pct")
        if pct is not None:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(pct)
        else:
            # Sem estimativa de total ainda (pasta grande ou acabou de começar):
            # modo indeterminado em vez de uma barra parada em 0%, que parece travada.
            self.progress_bar.setRange(0, 0)

        self.elapsed_label.setText(format_elapsed(status.get("elapsed_seconds")))

        status_word = t("scan.status_cancelling") if status["status"] == "stopping" else t("scan.status_scanning")
        self.progress_label.setText(
            t("scan.progress_summary", status=status_word, files=status['files_scanned'], threats=len(status['threats']))
        )

        current_file = status.get("current_file")
        self.current_file_label.setText(t("scan.current_file", file=current_file) if current_file else "")

        self.results_list.clear()
        for threat in status["threats"]:
            label = f"⚠  {threat['file_path']}  —  {threat['threat_name']}"
            if threat.get("quarantined"):
                label += t("scan.quarantined_suffix")
            self.results_list.addItem(QListWidgetItem(label))

    def on_scan_finished(self, status: dict):
        self.progress_bar.setVisible(False)
        self.scan_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.current_file_label.setText("")

        if status["status"] == "completed":
            n = len(status["threats"])
            if n == 0:
                self.progress_label.setText(t("scan.completed_clean"))
                notify(t("app.title"), t("scan.notify_clean"))
            else:
                self.progress_label.setText(t("scan.completed_threats", n=n))
                notify(t("app.title"), t("scan.notify_threats", n=n), urgency="critical")
        elif status["status"] == "cancelled":
            self.progress_label.setText(t("scan.cancelled"))
        else:
            self.progress_label.setText(t("scan.error", error=status.get('error')))
            notify(t("app.title"), t("scan.notify_error", error=status.get('error')), urgency="critical")

        self.status_bar.showMessage(t("scan.ready"), 3000)

    def on_scan_error(self, message: str):
        self.progress_bar.setVisible(False)
        self.scan_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_label.setText(t("scan.comm_error_title"))
        QMessageBox.critical(self, t("scan.comm_error_title"), message)

    def cancel_scan(self):
        if not self.current_scan_id:
            return
        # Feedback imediato: o cancelamento é assíncrono no backend (estado
        # 'stopping' até o processo realmente morrer), então avisamos a
        # intenção na hora em vez de deixar o botão parado sem resposta —
        # é exatamente o tipo de coisa que fazia a UI parecer travada.
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText(t("scan.cancelling"))
        try:
            self.client.cancel_scan(self.current_scan_id)
        except ApiError as e:
            QMessageBox.warning(self, t("settings.service_ctl_warning_title"), t("scan.realtime_toggle_error", error=e))
            self.cancel_btn.setEnabled(True)
            self.cancel_btn.setText(t("scan.cancel"))


# ----------------------------------------------------------------------
# Aba: Quarentena
# ----------------------------------------------------------------------

class QuarantineTab(QWidget):
    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(t("quarantine.title"))
        title.setStyleSheet("font-weight: 600; font-size: 15px;")
        layout.addWidget(title)

        hint = QLabel(t("quarantine.hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #9aa0b4; font-size: 11px;")
        layout.addWidget(hint)

        self.list_widget = QListWidget()
        self.list_widget.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        layout.addWidget(self.list_widget, stretch=1)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton(t("quarantine.refresh"))
        refresh_btn.clicked.connect(self.refresh)
        restore_btn = QPushButton(t("quarantine.restore"))
        restore_btn.clicked.connect(self.restore_selected)
        delete_btn = QPushButton(t("quarantine.delete"))
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self.delete_selected)
        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(restore_btn)
        btn_row.addWidget(delete_btn)
        layout.addLayout(btn_row)

        self._items_cache = []
        self.refresh()

    def refresh(self):
        try:
            items = self.client.list_quarantine()
        except ApiError as e:
            QMessageBox.critical(self, t("scan.comm_error_title"), str(e))
            return
        self._items_cache = items
        self.list_widget.clear()
        for item in items:
            when = item.get("quarantined_at")
            when_str = time.strftime("%d/%m/%Y %H:%M", time.localtime(when)) if when else "—"
            label = f"{item['original_path']}  —  {item['threat_name']}  ({when_str})"
            list_item = QListWidgetItem(label)
            list_item.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.list_widget.addItem(list_item)

    def _selected_ids(self):
        selected = self.list_widget.selectedItems()
        if not selected:
            QMessageBox.information(self, t("quarantine.none_selected_title"), t("quarantine.none_selected_body"))
            return []
        return [item.data(Qt.ItemDataRole.UserRole) for item in selected]

    def restore_selected(self):
        ids = self._selected_ids()
        if not ids:
            return
        confirm = QMessageBox.question(
            self, t("quarantine.restore_confirm_title"),
            t("quarantine.restore_confirm_body", n=len(ids))
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        errors = []
        for item_id in ids:
            try:
                self.client.restore_quarantine_item(item_id)
            except ApiError as e:
                errors.append(str(e))
        if errors:
            QMessageBox.warning(self, t("quarantine.partial_failures_title"), "\n".join(errors))
        self.refresh()

    def delete_selected(self):
        ids = self._selected_ids()
        if not ids:
            return
        confirm = QMessageBox.question(
            self, t("quarantine.delete_confirm_title"),
            t("quarantine.delete_confirm_body", n=len(ids))
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        errors = []
        for item_id in ids:
            try:
                self.client.delete_quarantine_item(item_id)
            except ApiError as e:
                errors.append(str(e))
        if errors:
            QMessageBox.warning(self, t("quarantine.partial_failures_title"), "\n".join(errors))
        self.refresh()


# ----------------------------------------------------------------------
# Aba: Histórico / Logs
# ----------------------------------------------------------------------

class HistoryTab(QWidget):
    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(t("history.title"))
        title.setStyleSheet("font-weight: 600; font-size: 15px;")
        layout.addWidget(title)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet("font-family: monospace; font-size: 11px;")
        layout.addWidget(self.log_view, stretch=1)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton(t("history.refresh"))
        refresh_btn.clicked.connect(self.refresh)
        export_csv_btn = QPushButton(t("history.export_csv"))
        export_csv_btn.clicked.connect(lambda: self.export("csv"))
        export_json_btn = QPushButton(t("history.export_json"))
        export_json_btn.clicked.connect(lambda: self.export("json"))
        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(export_csv_btn)
        btn_row.addWidget(export_json_btn)
        layout.addLayout(btn_row)

        self.refresh()

    LEVEL_ICONS = {"info": "ℹ️", "warning": "⚠️", "error": "❌", "threat": "🛑"}

    def refresh(self):
        try:
            events = self.client.list_events(limit=300)
        except ApiError as e:
            self.log_view.setPlainText(t("history.load_error", error=e))
            return

        lines = []
        for e in events:
            when = time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(e["timestamp"]))
            icon = self.LEVEL_ICONS.get(e["level"], "•")
            lines.append(f"[{when}] {icon} ({e['category']}) {e['message']}")
        self.log_view.setPlainText("\n".join(lines) if lines else t("history.empty"))

    def export(self, fmt: str):
        try:
            content = self.client.export_events(fmt)
        except ApiError as e:
            QMessageBox.critical(self, t("history.export_error_title"), str(e))
            return

        default_name = f"linuxguard_historico.{fmt}"
        path, _ = QFileDialog.getSaveFileName(self, t("history.export_csv") if fmt == "csv" else t("history.export_json"), default_name)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        except OSError as e:
            QMessageBox.critical(self, t("history.save_error_title"), str(e))
            return
        QMessageBox.information(self, t("history.exported_title"), t("history.exported_body", path=path))


# ----------------------------------------------------------------------
# Aba: Configurações
# ----------------------------------------------------------------------

class SettingsTab(QWidget):
    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        title = QLabel(t("settings.title"))
        title.setStyleSheet("font-weight: 600; font-size: 15px;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)

        self.background_check = QCheckBox(t("settings.background"))
        self.background_check.stateChanged.connect(self.on_background_toggled)
        form.addRow(self.background_check)

        self.autostart_check = QCheckBox(t("settings.autostart"))
        self.autostart_check.stateChanged.connect(self.on_autostart_toggled)
        form.addRow(self.autostart_check)

        self.throttle_combo = QComboBox()
        self.throttle_combo.addItem(t("settings.cpu_low"), "low")
        self.throttle_combo.addItem(t("settings.cpu_normal"), "normal")
        self.throttle_combo.addItem(t("settings.cpu_high"), "high")
        self.throttle_combo.currentIndexChanged.connect(self.on_throttle_changed)
        form.addRow(t("settings.cpu_label"), self.throttle_combo)

        self.notifications_check = QCheckBox(t("settings.notifications"))
        self.notifications_check.stateChanged.connect(self.on_notifications_toggled)
        form.addRow(self.notifications_check)

        self.auto_update_check = QCheckBox(t("settings.auto_update"))
        self.auto_update_check.stateChanged.connect(self.on_auto_update_toggled)
        form.addRow(self.auto_update_check)

        layout.addLayout(form)

        # Estado visível dos serviços de background — item explícito do pedido
        # ("o estado dessas opções deve ficar visível e reversível").
        self.service_status_label = QLabel(t("settings.service_status", status="…"))
        self.service_status_label.setWordWrap(True)
        self.service_status_label.setStyleSheet("color: #9aa0b4; margin-top: 8px;")
        layout.addWidget(self.service_status_label)

        hint = QLabel(t("settings.hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6f7488; font-size: 11px; margin-top: 4px;")
        layout.addWidget(hint)

        layout.addStretch(1)

        self._loading = True
        self.refresh()
        self._loading = False

    def refresh(self):
        try:
            cfg = self.client.get_settings()
        except ApiError as e:
            self.service_status_label.setText(t("settings.load_error", error=e))
            return
        self._loading = True
        self.background_check.setChecked(cfg.get("run_in_background", False))
        self.autostart_check.setChecked(cfg.get("start_on_login", False))
        self.notifications_check.setChecked(cfg.get("notifications_enabled", True))
        self.auto_update_check.setChecked(cfg.get("auto_update_signatures", True))
        idx = self.throttle_combo.findData(cfg.get("cpu_throttle", "normal"))
        if idx >= 0:
            self.throttle_combo.setCurrentIndex(idx)
        self._loading = False
        self._update_service_status_label()

    def _update_service_status_label(self):
        import subprocess
        try:
            result = subprocess.run(
                ["systemctl", "--user", "is-active", "linuxguard-backend.service"],
                capture_output=True, text=True, timeout=3
            )
            backend_state = result.stdout.strip() or "unknown"
        except (FileNotFoundError, subprocess.TimeoutExpired):
            backend_state = "systemd unavailable"
        self.service_status_label.setText(t("settings.service_status", status=backend_state))

    def _patch(self, key, value):
        if self._loading:
            return
        try:
            self.client.patch_settings({key: value})
        except ApiError as e:
            QMessageBox.warning(self, t("settings.save_error_title"), str(e))

    def _run_service_ctl(self, action: str):
        import subprocess
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "service_ctl.sh")
        try:
            result = subprocess.run([script, action], capture_output=True, text=True, timeout=20)
            if result.returncode != 0:
                QMessageBox.warning(
                    self, t("settings.service_ctl_warning_title"),
                    f"{result.stdout}\n{result.stderr}"
                )
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            QMessageBox.warning(self, t("settings.service_ctl_error_title"), str(e))
        self._update_service_status_label()

    def on_background_toggled(self, _state):
        checked = self.background_check.isChecked()
        self._patch("run_in_background", checked)
        self._run_service_ctl("start" if checked else "stop")

    def on_autostart_toggled(self, _state):
        checked = self.autostart_check.isChecked()
        self._patch("start_on_login", checked)
        self._run_service_ctl("enable" if checked else "disable")

    def on_throttle_changed(self, _index):
        self._patch("cpu_throttle", self.throttle_combo.currentData())

    def on_notifications_toggled(self, _state):
        self._patch("notifications_enabled", self.notifications_check.isChecked())

    def on_auto_update_toggled(self, _state):
        self._patch("auto_update_signatures", self.auto_update_check.isChecked())


# ----------------------------------------------------------------------
# Aba: Status / Atualização
# ----------------------------------------------------------------------

class StatusTab(QWidget):
    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client
        self.update_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        self.health_label = QLabel(t("status.checking"))
        self.health_label.setWordWrap(True)
        layout.addWidget(self.health_label)

        self.version_label = QLabel("")
        self.version_label.setWordWrap(True)
        layout.addWidget(self.version_label)

        self.last_update_label = QLabel("")
        self.last_update_label.setWordWrap(True)
        layout.addWidget(self.last_update_label)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(sep)

        update_row = QHBoxLayout()
        self.update_btn = QPushButton(t("status.update_now"))
        self.update_btn.clicked.connect(self.start_update)
        update_row.addWidget(self.update_btn)
        layout.addLayout(update_row)

        self.update_status_label = QLabel("")
        self.update_status_label.setWordWrap(True)
        layout.addWidget(self.update_status_label)

        layout.addStretch(1)
        self.refresh_status()

    def refresh_status(self):
        try:
            health = self.client.health()
        except ApiError as e:
            self.health_label.setText(t("status.backend_unreachable", error=e))
            return

        if health["clamav_installed"]:
            self.health_label.setText(t("status.installed"))
            try:
                v = self.client.version()
                self.version_label.setText(
                    t("status.engine_info",
                      engine=v.get('engine_version', '?'),
                      db=v.get('database_version', '?'),
                      date=v.get('database_date', '?'))
                )
                last_update = v.get("last_signature_update")
                if last_update:
                    when_str = time.strftime("%d/%m/%Y %H:%M", time.localtime(last_update))
                    self.last_update_label.setText(t("status.last_update_known", when=when_str))
                else:
                    self.last_update_label.setText(t("status.last_update_never"))
            except ApiError:
                pass
        else:
            hint = health.get("details", {}).get("hint", "")
            self.health_label.setText(t("status.not_installed", hint=hint))
            self.update_btn.setEnabled(False)

    def start_update(self):
        try:
            result = self.client.start_update()
        except ApiError as e:
            QMessageBox.critical(self, t("scan.comm_error_title"), str(e))
            return
        self.update_btn.setEnabled(False)
        self.update_status_label.setText(t("status.updating"))

        self.update_worker = UpdatePollWorker(self.client, result["update_id"])
        self.update_worker.finished_update.connect(self.on_update_finished)
        self.update_worker.error.connect(self.on_update_error)
        self.update_worker.start()

    def on_update_finished(self, status: dict):
        self.update_btn.setEnabled(True)
        if status["status"] == "completed":
            self.update_status_label.setText(t("status.update_success"))
            notify(t("app.title"), t("status.notify_update_success"))
        else:
            error_tail = (status.get("output") or "")[-300:]
            self.update_status_label.setText(t("status.update_failure", error=error_tail))
            notify(t("app.title"), t("status.notify_update_failure"), urgency="critical")
        self.refresh_status()

    def on_update_error(self, message: str):
        self.update_btn.setEnabled(True)
        self.update_status_label.setText(t("status.comm_error", error=message))



class FileReportWorker(QThread):
    report_ready = Signal(dict)
    error = Signal(str)

    def __init__(self, client: LinuxGuardClient, path: str):
        super().__init__()
        self.client = client
        self.path = path

    def run(self):
        try:
            self.report_ready.emit(self.client.file_report(self.path))
        except ApiError as e:
            self.error.emit(str(e))
        except Exception as e:
            self.error.emit(str(e))


class FileIntelligenceTab(QWidget):
    """Single-file metadata and local scan report; no external service."""
    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client
        self.worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        intro = QLabel("Relatório local de arquivo — hashes, metadados e resultado do ClamAV. Nada é enviado para serviços externos.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        row = QHBoxLayout()
        self.path_label = QLabel("Nenhum arquivo selecionado")
        self.path_label.setWordWrap(True)
        self.choose_btn = QPushButton("Selecionar arquivo…")
        self.choose_btn.clicked.connect(self.choose_file)
        self.analyze_btn = QPushButton("Gerar relatório local")
        self.analyze_btn.setObjectName("primaryButton")
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.clicked.connect(self.analyze_file)
        row.addWidget(self.path_label, stretch=1)
        row.addWidget(self.choose_btn)
        row.addWidget(self.analyze_btn)
        layout.addLayout(row)

        self.status_label = QLabel("Relatório estilo inteligência de arquivo: reputação externa não é consultada.")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        self.report_view = QTextEdit()
        self.report_view.setReadOnly(True)
        self.report_view.setPlaceholderText("Escolha um arquivo para ver o relatório de hashes e análise local.")
        layout.addWidget(self.report_view, stretch=1)
        self.selected_path = None

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Selecionar arquivo para análise")
        if path:
            self.selected_path = path
            self.path_label.setText(path)
            self.analyze_btn.setEnabled(True)
            self.report_view.clear()
            self.status_label.setText("Arquivo selecionado. Pronto para análise local.")

    def analyze_file(self):
        if not self.selected_path:
            return
        self.analyze_btn.setEnabled(False)
        self.choose_btn.setEnabled(False)
        self.status_label.setText("Calculando hashes e verificando com ClamAV…")
        self.report_view.setPlainText("Análise em andamento. Aguarde…")
        self.worker = FileReportWorker(self.client, self.selected_path)
        self.worker.report_ready.connect(self.on_report)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_report(self, report):
        self.choose_btn.setEnabled(True)
        self.analyze_btn.setEnabled(True)
        f = report.get("file", {})
        h = report.get("hashes", {})
        a = report.get("analysis", {})
        verdicts = {
            "no_detection": "NENHUMA DETECÇÃO (não é garantia de segurança)",
            "detected": "AMEAÇA DETECTADA",
            "scan_error": "ERRO NA ANÁLISE",
        }
        text = [
            "LINUX GUARD — RELATÓRIO DE INTELIGÊNCIA LOCAL",
            "=" * 52,
            f"Arquivo: {f.get('name', '?')}",
            f"Caminho: {f.get('path', '?')}",
            f"Tamanho: {f.get('size_bytes', 0):,} bytes",
            f"Tipo: {f.get('mime_type', '?')}",
            "",
            "HASHES",
            f"MD5:    {h.get('md5', '?')}",
            f"SHA-1:  {h.get('sha1', '?')}",
            f"SHA256: {h.get('sha256', '?')}",
            "",
            "ANÁLISE LOCAL",
            f"Motor: {a.get('engine', '?')}",
            f"Veredito: {verdicts.get(a.get('verdict'), a.get('verdict', '?'))}",
            f"Resumo: {a.get('summary', '?')}",
            f"Detecções: {', '.join(a.get('detections', [])) or 'Nenhuma'}",
            f"Tempo: {a.get('elapsed_seconds', '?')} s",
            f"Código de saída: {a.get('exit_code', '?')}",
            "",
            "PRIVACIDADE",
            report.get("privacy_note", "Relatório local."),
            "",
            "Limitação: análise baseada apenas no ClamAV local; sem reputação multi-engine ou consulta externa.",
        ]
        self.report_view.setPlainText("\n".join(text))
        self.status_label.setText("Relatório concluído. Revise o resultado e a limitação indicada.")

    def on_error(self, message):
        self.choose_btn.setEnabled(True)
        self.analyze_btn.setEnabled(True)
        self.status_label.setText("Não foi possível gerar o relatório.")
        self.report_view.setPlainText(message)



# ----------------------------------------------------------------------
# Cabeçalho: card de status no topo da janela (logo, título, badge)
# ----------------------------------------------------------------------

class HeaderCard(QWidget):
    """Card fixo no topo da janela mostrando o estado geral de proteção,
    inspirado em painéis de suites de segurança modernas: uma frase de
    status em destaque + um badge colorido (verde/âmbar/vermelho)."""

    def __init__(self, client: LinuxGuardClient):
        super().__init__()
        self.client = client

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("headerCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)

        # "Logo" simplificada: badge circular verde-neon (evita depender de
        # um asset extra recortado; usa a cor de marca já definida no tema)
        self.logo_badge = QLabel()
        self.logo_badge.setObjectName("logoBadge")
        self.logo_badge.setFixedSize(56, 56)
        icon_path = os.path.join(ASSETS_DIR, "icon.png")
        if os.path.exists(icon_path):
            pix = QPixmap(icon_path).scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.logo_badge.setPixmap(pix)
            self.logo_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.logo_badge)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        self.eyebrow_label = QLabel(f"{t('app.title').upper()}  /  {t('app.tagline')}")
        self.eyebrow_label.setObjectName("headerEyebrow")
        text_col.addWidget(self.eyebrow_label)
        self.title_label = QLabel(t("header.title_protected"))
        self.title_label.setObjectName("headerTitle")
        text_col.addWidget(self.title_label)
        self.subtitle_label = QLabel(t("header.subtitle"))
        self.subtitle_label.setObjectName("headerSubtitle")
        text_col.addWidget(self.subtitle_label)
        row.addLayout(text_col, stretch=1)

        self.badge_label = QLabel(t("header.badge_active"))
        self.badge_label.setObjectName("statusBadge")
        self.badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.badge_label, alignment=Qt.AlignmentFlag.AlignVCenter)

        outer.addWidget(card)

    def refresh(self):
        try:
            summary = self.client.status_summary()
        except ApiError:
            self.title_label.setText(t("header.title_not_installed"))
            self.badge_label.setText(t("header.badge_not_installed"))
            self.badge_label.setObjectName("statusBadgeAlert")
            self._reapply_badge_style()
            return

        if not summary.get("clamav_installed", True):
            self.title_label.setText(t("header.title_not_installed"))
            self.badge_label.setText(t("header.badge_not_installed"))
            self.badge_label.setObjectName("statusBadgeAlert")
        else:
            last_scan = summary.get("last_scan")
            n_threats = len(last_scan.get("threats", [])) if last_scan else 0
            if n_threats > 0:
                self.title_label.setText(t("header.title_at_risk"))
                self.badge_label.setText(t("header.badge_alert"))
                self.badge_label.setObjectName("statusBadgeAlert")
            else:
                self.title_label.setText(t("header.title_protected"))
                self.badge_label.setText(t("header.badge_active"))
                self.badge_label.setObjectName("statusBadge")
        self._reapply_badge_style()

    def _reapply_badge_style(self):
        # Qt não reaplica QSS por objectName automaticamente após trocado
        # em runtime; forçar um refresh de estilo evita o badge "ficar preso"
        # na cor antiga depois de uma mudança de estado (ex: limpo -> ameaça).
        self.badge_label.style().unpolish(self.badge_label)
        self.badge_label.style().polish(self.badge_label)


# ----------------------------------------------------------------------
# Janela principal
# ----------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(t("app.title"))
        self.resize(880, 680)

        icon_path = os.path.join(ASSETS_DIR, "icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.client = LinuxGuardClient()

        central = QWidget()
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(16, 16, 16, 16)
        outer_layout.setSpacing(14)

        self.header = HeaderCard(self.client)
        outer_layout.addWidget(self.header)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)

        tabs = QTabWidget()
        self.scan_tab = ScanTab(self.client, status_bar)
        self.quarantine_tab = QuarantineTab(self.client)
        self.history_tab = HistoryTab(self.client)
        self.settings_tab = SettingsTab(self.client)
        self.status_tab = StatusTab(self.client)
        self.file_intelligence_tab = FileIntelligenceTab(self.client)

        tabs.addTab(self.scan_tab, t("tabs.scan"))
        tabs.addTab(self.quarantine_tab, t("tabs.quarantine"))
        tabs.addTab(self.history_tab, t("tabs.history"))
        tabs.addTab(self.settings_tab, t("tabs.settings"))
        tabs.addTab(self.status_tab, t("tabs.status"))
        tabs.addTab(self.file_intelligence_tab, "Relatório de arquivo")

        outer_layout.addWidget(tabs, stretch=1)
        self.setCentralWidget(central)

        self.setStyleSheet(theme.qss())
        if i18n_mod.is_rtl():
            self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        # Mantém o card de status do topo sincronizado com o resultado de
        # varreduras/ativação de proteção sem exigir que cada aba conheça
        # o header — um timer leve de repaint é mais simples e robusto do
        # que espalhar callbacks manuais entre abas.
        self.header.refresh()
        self.header_timer = QTimer()
        self.header_timer.timeout.connect(self.header.refresh)
        self.header_timer.start(4000)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(t("app.title"))
    icon_path = os.path.join(ASSETS_DIR, "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

