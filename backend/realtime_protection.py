"""
Proteção em tempo real: monitora pastas sensíveis (Downloads, Desktop, /tmp,
Home) e dispara uma varredura automática assim que um arquivo novo é criado
ou modificado — sem esperar o usuário rodar uma varredura manual.

Usa a biblioteca 'watchdog' (inotify no Linux) em vez de polling manual:
é o mecanismo padrão e eficiente do ecossistema Python para isso.
"""

import os
import time
import threading
from typing import Optional, Callable

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False
    Observer = None
    FileSystemEventHandler = object

MONITORED_PATHS = [
    os.path.expanduser("~/Downloads"),
    os.path.expanduser("~/Desktop"),
    os.path.expanduser("~/Documents"),
    "/tmp",
]

# Evita escanear o mesmo arquivo dezenas de vezes enquanto ele ainda está
# sendo escrito (downloads grandes disparam vários eventos "modified").
DEBOUNCE_SECONDS = 2.0


class _Handler(FileSystemEventHandler):
    def __init__(self, on_suspicious_file: Callable[[str], None]):
        self._on_suspicious_file = on_suspicious_file
        self._pending: dict[str, float] = {}
        self._lock = threading.Lock()

    def _schedule(self, path: str):
        if not os.path.isfile(path):
            return
        with self._lock:
            self._pending[path] = time.time()

    def on_created(self, event):
        if not event.is_directory:
            self._schedule(event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            self._schedule(event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            self._schedule(event.dest_path)

    def flush_ready(self):
        """Retorna arquivos cujo debounce já expirou (escrita provavelmente
        terminou) e os remove da fila de pendentes."""
        now = time.time()
        ready = []
        with self._lock:
            for path, ts in list(self._pending.items()):
                if now - ts >= DEBOUNCE_SECONDS:
                    ready.append(path)
                    del self._pending[path]
        for path in ready:
            self._on_suspicious_file(path)


class RealtimeProtection:
    """Liga/desliga o monitoramento em tempo real. Cada arquivo novo/alterado
    nas pastas monitoradas dispara scan_callback(path) automaticamente."""

    def __init__(self, scan_callback: Callable[[str], None]):
        self.scan_callback = scan_callback
        self.observer: Optional[Observer] = None
        self.handler: Optional[_Handler] = None
        self._flush_thread: Optional[threading.Thread] = None
        self._running = False
        self.available = WATCHDOG_AVAILABLE
        self.error: Optional[str] = None

    def is_active(self) -> bool:
        return self._running

    def start(self) -> bool:
        if not self.available:
            self.error = "Biblioteca 'watchdog' não instalada. Rode: pip install watchdog"
            return False
        if self._running:
            return True

        self.handler = _Handler(self.scan_callback)
        self.observer = Observer()
        watched_any = False
        for path in MONITORED_PATHS:
            if os.path.isdir(path):
                try:
                    self.observer.schedule(self.handler, path, recursive=True)
                    watched_any = True
                except OSError as e:
                    self.error = f"Não foi possível monitorar {path}: {e}"

        if not watched_any:
            self.error = "Nenhuma pasta válida para monitorar."
            return False

        self.observer.start()
        self._running = True

        def flush_loop():
            while self._running:
                if self.handler:
                    self.handler.flush_ready()
                time.sleep(1.0)

        self._flush_thread = threading.Thread(target=flush_loop, daemon=True)
        self._flush_thread.start()
        return True

    def stop(self):
        self._running = False
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.observer = None
        self.handler = None
