"""
Gerencia o ciclo de vida das varreduras (scans) e atualizações (updates) em
background. Estado ao vivo fica em memória (para polling de baixa latência
pela GUI/tray); cada mudança relevante também é persistida via Store, para
sobreviver a reinícios do backend e alimentar o histórico/logs.
"""

import subprocess
import threading
import time
import os
from dataclasses import dataclass, field
from typing import Dict, Optional, List

from clamav_engine import ClamAVEngine, QUICK_SCAN_PATHS, FULL_SCAN_PATH
from store import Store

# Tempo de espera entre o pedido de cancelamento (SIGTERM) e o SIGKILL, caso
# o clamscan não saia sozinho. Sem isso a UI podia parecer travada esperando
# um processo que nunca terminava (um dos pontos pedidos para corrigir).
CANCEL_GRACE_PERIOD_S = 3.0


@dataclass
class ScanState:
    scan_id: str
    path: str
    recursive: bool
    scan_type: str = "custom"  # quick | full | custom
    status: str = "pending"  # pending | running | stopping | completed | error | cancelled
    files_scanned: int = 0
    total_estimate: Optional[int] = None
    current_file: Optional[str] = None
    threats: List[dict] = field(default_factory=list)
    error: Optional[str] = None
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    process: Optional[object] = None  # subprocess.Popen, não serializado


@dataclass
class UpdateState:
    update_id: str
    status: str = "pending"
    output: str = ""
    returncode: Optional[int] = None
    started_at: Optional[float] = None
    finished_at: Optional[float] = None


def _scan_to_dict(s: ScanState) -> dict:
    elapsed = None
    if s.started_at:
        end = s.finished_at or time.time()
        elapsed = round(end - s.started_at, 1)
    progress_pct = None
    if s.total_estimate and s.total_estimate > 0:
        progress_pct = min(100, round(100 * s.files_scanned / s.total_estimate))
    return {
        "scan_id": s.scan_id,
        "scan_type": s.scan_type,
        "path": s.path,
        "recursive": s.recursive,
        "status": s.status,
        "files_scanned": s.files_scanned,
        "total_estimate": s.total_estimate,
        "progress_pct": progress_pct,
        "current_file": s.current_file,
        "elapsed_seconds": elapsed,
        "threats": s.threats,
        "error": s.error,
        "started_at": s.started_at,
        "finished_at": s.finished_at,
    }


class ScanManager:
    def __init__(self, engine: ClamAVEngine, store: Optional[Store] = None):
        self.engine = engine
        self.store = store or Store()
        self._scans: Dict[str, ScanState] = {}
        self._updates: Dict[str, UpdateState] = {}
        self._lock = threading.Lock()

    # ---------- Scans ----------

    def resolve_scan_paths(self, scan_type: str, custom_path: Optional[str] = None) -> List[str]:
        """Traduz um tipo de scan ('quick'/'full'/'custom') numa lista de
        caminhos a percorrer."""
        if scan_type == "quick":
            # O gerenciador atual executa uma raiz por scan. A home inclui
            # Downloads/Desktop/Documentos e mantém a varredura previsível.
            return [p for p in QUICK_SCAN_PATHS if os.path.isdir(p)]
        if scan_type == "full":
            return [FULL_SCAN_PATH]
        if scan_type == "custom":
            if not custom_path:
                raise ValueError("scan_type 'custom' requer um path.")
            return [custom_path]
        raise ValueError(f"scan_type desconhecido: {scan_type}")

    def create_scan(
        self,
        scan_id: str,
        path: str,
        recursive: bool,
        scan_type: str = "custom",
        cpu_throttle: str = "normal",
    ):
        with self._lock:
            state = ScanState(
                scan_id=scan_id, path=path, recursive=recursive, scan_type=scan_type
            )
            self._scans[scan_id] = state
        self._persist(state)
        self._cpu_throttle_for = getattr(self, "_cpu_throttle_for", {})
        self._cpu_throttle_for[scan_id] = cpu_throttle

    def _persist(self, state: ScanState):
        try:
            self.store.upsert_scan(_scan_to_dict(state))
        except Exception:
            pass  # a persistência não deve derrubar o scan em andamento

    def run_scan(self, scan_id: str):
        state = self._scans[scan_id]
        state.status = "running"
        state.started_at = time.time()
        self._persist(state)

        if not os.path.exists(state.path):
            state.status = "error"
            state.error = f"Caminho não existe: {state.path}"
            state.finished_at = time.time()
            self._persist(state)
            self.store.log_event("error", "scan", state.error)
            return

        # Estimativa de progresso: melhora bastante a percepção de "não travou",
        # mas não pode atrasar o início do scan em pastas enormes — por isso
        # roda em paralelo e simplesmente não define total_estimate se demorar.
        def estimate():
            total = self.engine.estimate_file_count(state.path, state.recursive)
            if total:
                state.total_estimate = total
                self._persist(state)

        threading.Thread(target=estimate, daemon=True).start()

        cpu_throttle = getattr(self, "_cpu_throttle_for", {}).get(scan_id, "normal")
        cmd = self.engine.build_scan_command(state.path, state.recursive, cpu_throttle)

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            state.process = proc

            last_persist = 0.0
            for line in proc.stdout:
                if state.status == "stopping":
                    break
                state.files_scanned += 1
                stripped = line.strip()

                threat = self.engine.parse_scan_line(stripped)
                if threat:
                    item_id = self.engine.quarantine.quarantine_file(
                        threat.file_path, threat.threat_name
                    )
                    threat_entry = {
                        "file_path": threat.file_path,
                        "threat_name": threat.threat_name,
                        "quarantine_id": item_id,
                        "quarantined": item_id is not None,
                    }
                    state.threats.append(threat_entry)
                    self.store.log_event(
                        "threat", "scan",
                        f"Ameaça detectada: {threat.threat_name} em {threat.file_path}"
                        + (" (colocada em quarentena)" if item_id else " (falha ao colocar em quarentena)")
                    )
                else:
                    # Linha "arquivo: OK" — usamos para mostrar "arquivo atual"
                    if ": OK" in stripped:
                        state.current_file = stripped.rsplit(": OK", 1)[0]

                # Evita golpear o SQLite a cada linha em varreduras grandes;
                # persiste no máximo ~4x por segundo.
                now = time.time()
                if now - last_persist > 0.25:
                    self._persist(state)
                    last_persist = now

            if state.status == "stopping":
                proc.terminate()
                try:
                    proc.wait(timeout=CANCEL_GRACE_PERIOD_S)
                except subprocess.TimeoutExpired:
                    proc.kill()  # não deixa processo zumbi nem a UI "presa" esperando
                    proc.wait(timeout=2)
                state.status = "cancelled"
            else:
                proc.wait()
                if proc.returncode in (0, 1):
                    state.status = "completed"
                    self.store.log_event(
                        "info", "scan",
                        f"Varredura concluída: {state.files_scanned} arquivo(s), "
                        f"{len(state.threats)} ameaça(s)"
                    )
                else:
                    state.status = "error"
                    state.error = f"clamscan saiu com código {proc.returncode}"
                    self.store.log_event("error", "scan", state.error)

        except FileNotFoundError:
            state.status = "error"
            state.error = "Binário clamscan não encontrado."
            self.store.log_event("error", "scan", state.error)
        except Exception as e:
            state.status = "error"
            state.error = f"Erro inesperado durante a varredura: {e}"
            self.store.log_event("error", "scan", state.error)
        finally:
            state.finished_at = time.time()
            state.current_file = None
            self._persist(state)

    def get_status(self, scan_id: str) -> Optional[dict]:
        state = self._scans.get(scan_id)
        if state is not None:
            return _scan_to_dict(state)
        # Não está mais em memória (backend reiniciou) — tenta o histórico persistido.
        return self.store.get_scan(scan_id)

    def cancel_scan(self, scan_id: str) -> bool:
        """Pede o cancelamento e retorna imediatamente. O estado passa por
        'stopping' até o processo realmente morrer — a UI deve mostrar
        'Cancelando…' nesse meio-tempo em vez de travar esperando, e não
        assumir que já parou só porque o pedido foi aceito."""
        state = self._scans.get(scan_id)
        if state is None or state.status not in ("pending", "running"):
            return False
        state.status = "stopping"
        self._persist(state)
        return True

    def list_scans(self) -> List[dict]:
        live = {s.scan_id: _scan_to_dict(s) for s in self._scans.values()}
        persisted = {s["scan_id"]: s for s in self.store.list_scans()}
        persisted.update(live)  # o estado em memória é mais atual que o persistido
        return sorted(persisted.values(), key=lambda s: s.get("started_at") or 0, reverse=True)

    # ---------- Updates (freshclam) ----------

    def create_update(self, update_id: str):
        self._updates[update_id] = UpdateState(update_id=update_id)

    def run_update(self, update_id: str):
        state = self._updates[update_id]
        state.status = "running"
        state.started_at = time.time()
        try:
            returncode, output = self.engine.run_freshclam()
            state.returncode = returncode
            state.output = output
            state.status = "completed" if returncode == 0 else "error"
            if state.status == "completed":
                self.store.log_event("info", "update", "Assinaturas de vírus atualizadas com sucesso")
            else:
                self.store.log_event("error", "update", f"Falha ao atualizar assinaturas: {output[-300:]}")
        except Exception as e:
            state.status = "error"
            state.output = str(e)
            self.store.log_event("error", "update", f"Erro ao atualizar assinaturas: {e}")
        finally:
            state.finished_at = time.time()
            try:
                self.store.upsert_update({
                    "update_id": state.update_id,
                    "status": state.status,
                    "output": state.output,
                    "returncode": state.returncode,
                    "started_at": state.started_at,
                    "finished_at": state.finished_at,
                })
            except Exception:
                pass

    def get_update_status(self, update_id: str) -> Optional[dict]:
        state = self._updates.get(update_id)
        if state is None:
            return self.store.get_update(update_id)
        return {
            "update_id": state.update_id,
            "status": state.status,
            "output": state.output,
            "returncode": state.returncode,
            "started_at": state.started_at,
            "finished_at": state.finished_at,
        }
