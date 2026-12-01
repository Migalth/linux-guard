"""
Persistência do Linux Guard: histórico de varreduras, atualizações e
configurações do usuário, em SQLite (arquivo único, sem dependências extras).

Guardar em SQLite em vez de JSON solto dá:
- Histórico consultável e exportável (CSV/JSON) sem reimplementar filtros.
- Resistência a corrupção parcial (transações), importante porque o backend
  pode ser encerrado a qualquer momento (fechamento de sessão, kill -9).
"""

import sqlite3
import json
import os
import time
import csv
import io
import secrets
from contextlib import contextmanager
from typing import Optional, List

DATA_DIR = os.path.expanduser("~/.local/share/linuxguard")
DB_PATH = os.path.join(DATA_DIR, "linuxguard.db")
CONFIG_DIR = os.path.expanduser("~/.config/linuxguard")
CONFIG_PATH = os.path.join(CONFIG_DIR, "settings.json")

DEFAULT_SETTINGS = {
    "run_in_background": False,
    "start_on_login": False,
    "auto_update_signatures": True,
    "auto_update_interval_hours": 24,
    "cpu_throttle": "normal",  # "low" | "normal" | "high"
    "notifications_enabled": True,
    "realtime_protection": False,
    "last_signature_update": None,
    "last_quick_scan_locations": [
        os.path.expanduser("~/Downloads"),
        os.path.expanduser("~/Desktop"),
        "/tmp",
    ],
}


def get_api_token() -> str:
    """Cria/retorna um segredo local para autenticar clientes do backend."""
    os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass
    token_path = os.path.join(CONFIG_DIR, "api.token")
    try:
        with open(token_path, "r", encoding="ascii") as f:
            token = f.read().strip()
        if len(token) >= 40:
            return token
    except FileNotFoundError:
        pass
    token = secrets.token_urlsafe(48)
    try:
        fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        with open(token_path, "r", encoding="ascii") as f:
            return f.read().strip()
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(token)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass
    return token


def _init_db(conn: sqlite3.Connection):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS scans (
            scan_id TEXT PRIMARY KEY,
            scan_type TEXT NOT NULL,
            path TEXT NOT NULL,
            recursive INTEGER NOT NULL,
            status TEXT NOT NULL,
            files_scanned INTEGER DEFAULT 0,
            total_estimate INTEGER,
            current_file TEXT,
            threats_json TEXT DEFAULT '[]',
            error TEXT,
            started_at REAL,
            finished_at REAL
        );

        CREATE TABLE IF NOT EXISTS updates (
            update_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            output TEXT,
            returncode INTEGER,
            started_at REAL,
            finished_at REAL
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp REAL NOT NULL,
            level TEXT NOT NULL,       -- info | warning | error | threat
            category TEXT NOT NULL,    -- scan | update | quarantine | system
            message TEXT NOT NULL
        );
        """
    )
    conn.commit()


@contextmanager
def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        _init_db(conn)
        yield conn
    finally:
        conn.close()


class Store:
    """Fachada usada pelo resto do backend para não espalhar SQL por toda parte."""

    # ---------- Scans ----------

    def upsert_scan(self, scan: dict):
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO scans (scan_id, scan_type, path, recursive, status,
                                    files_scanned, total_estimate, current_file,
                                    threats_json, error, started_at, finished_at)
                VALUES (:scan_id, :scan_type, :path, :recursive, :status,
                        :files_scanned, :total_estimate, :current_file,
                        :threats_json, :error, :started_at, :finished_at)
                ON CONFLICT(scan_id) DO UPDATE SET
                    status=excluded.status,
                    files_scanned=excluded.files_scanned,
                    total_estimate=excluded.total_estimate,
                    current_file=excluded.current_file,
                    threats_json=excluded.threats_json,
                    error=excluded.error,
                    started_at=excluded.started_at,
                    finished_at=excluded.finished_at
                """,
                {
                    "scan_id": scan["scan_id"],
                    "scan_type": scan.get("scan_type", "custom"),
                    "path": scan["path"],
                    "recursive": int(scan.get("recursive", True)),
                    "status": scan["status"],
                    "files_scanned": scan.get("files_scanned", 0),
                    "total_estimate": scan.get("total_estimate"),
                    "current_file": scan.get("current_file"),
                    "threats_json": json.dumps(scan.get("threats", [])),
                    "error": scan.get("error"),
                    "started_at": scan.get("started_at"),
                    "finished_at": scan.get("finished_at"),
                },
            )
            conn.commit()

    def get_scan(self, scan_id: str) -> Optional[dict]:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM scans WHERE scan_id = ?", (scan_id,)).fetchone()
            return self._row_to_scan(row) if row else None

    def list_scans(self, limit: int = 100) -> List[dict]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM scans ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_scan(r) for r in rows]

    @staticmethod
    def _row_to_scan(row) -> dict:
        return {
            "scan_id": row["scan_id"],
            "scan_type": row["scan_type"],
            "path": row["path"],
            "recursive": bool(row["recursive"]),
            "status": row["status"],
            "files_scanned": row["files_scanned"],
            "total_estimate": row["total_estimate"],
            "current_file": row["current_file"],
            "threats": json.loads(row["threats_json"] or "[]"),
            "error": row["error"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        }

    # ---------- Updates ----------

    def upsert_update(self, update: dict):
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO updates (update_id, status, output, returncode, started_at, finished_at)
                VALUES (:update_id, :status, :output, :returncode, :started_at, :finished_at)
                ON CONFLICT(update_id) DO UPDATE SET
                    status=excluded.status, output=excluded.output,
                    returncode=excluded.returncode, finished_at=excluded.finished_at
                """,
                update,
            )
            conn.commit()

    def get_update(self, update_id: str) -> Optional[dict]:
        with get_db() as conn:
            row = conn.execute("SELECT * FROM updates WHERE update_id = ?", (update_id,)).fetchone()
            return dict(row) if row else None

    def last_successful_update_time(self) -> Optional[float]:
        with get_db() as conn:
            row = conn.execute(
                "SELECT finished_at FROM updates WHERE status='completed' ORDER BY finished_at DESC LIMIT 1"
            ).fetchone()
            return row["finished_at"] if row else None

    # ---------- Events / log ----------

    def log_event(self, level: str, category: str, message: str):
        with get_db() as conn:
            conn.execute(
                "INSERT INTO events (timestamp, level, category, message) VALUES (?, ?, ?, ?)",
                (time.time(), level, category, message),
            )
            conn.commit()

    def list_events(self, limit: int = 500) -> List[dict]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def export_events_csv(self) -> str:
        events = self.list_events(limit=100000)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["timestamp", "date", "level", "category", "message"])
        for e in reversed(events):  # ordem cronológica no export
            date_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["timestamp"]))
            writer.writerow([e["timestamp"], date_str, e["level"], e["category"], e["message"]])
        return buf.getvalue()

    def export_events_json(self) -> str:
        events = list(reversed(self.list_events(limit=100000)))
        for e in events:
            e["date"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["timestamp"]))
        return json.dumps(events, indent=2, ensure_ascii=False)


class Settings:
    """Configurações do usuário, persistidas em JSON simples (poucas chaves,
    lidas com frequência pela GUI/tray — JSON é suficiente e legível)."""

    def __init__(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        if not os.path.exists(CONFIG_PATH):
            self._write(DEFAULT_SETTINGS.copy())

    def _write(self, data: dict):
        tmp_path = CONFIG_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_path, CONFIG_PATH)  # escrita atômica: evita config corrompida

    def load(self) -> dict:
        try:
            with open(CONFIG_PATH, "r") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        merged = DEFAULT_SETTINGS.copy()
        merged.update(data)
        return merged

    def update(self, patch: dict) -> dict:
        current = self.load()
        current.update(patch)
        self._write(current)
        return current
