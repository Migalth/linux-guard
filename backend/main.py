"""
Linux Guard - Backend
======================
API local (FastAPI) que expõe o motor ClamAV para a interface gráfica
(PySide6) e para o ícone de bandeja. Roda tipicamente como serviço de
usuário via systemd (veja backend/systemd/), sobrevivendo ao fechamento
da janela principal — é isso que permite "Executar em segundo plano".

O backend nunca reimplementa detecção de vírus: apenas orquestra os
binários oficiais do ClamAV (clamscan / freshclam) via subprocess.

Executar manualmente:
    uvicorn main:app --host 127.0.0.1 --port 8756
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic import BaseModel, Field
from typing import Optional, List
import uuid
import time
import threading
import os
import sys
import subprocess

from clamav_engine import ClamAVEngine, ClamAVNotInstalledError
from scan_manager import ScanManager
from store import Store, Settings, get_api_token
from realtime_protection import RealtimeProtection, MONITORED_PATHS
from file_intelligence import build_local_file_report

# Permite que o backend iniciado a partir de backend/ encontre o pacote engine/.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

APP_VERSION = "1.0.0"

app = FastAPI(
    title="Linux Guard Backend",
    description="Backend Python que expõe o motor ClamAV para o Linux Guard",
    version=APP_VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# A GUI e o tray rodam como apps desktop locais, não páginas servidas por
# terceiros — CORS liberado apenas para localhost.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost", "http://127.0.0.1"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def authenticate_local_api(request, call_next):
    """A API fica em localhost, mas localhost também é acessível por outros
    usuários locais. Exigir segredo por usuário impede chamadas HTTP anônimas.
    """
    if request.url.path.startswith("/api/"):
        supplied = request.headers.get("X-LinuxGuard-Token", "")
        if not __import__("hmac").compare_digest(supplied, get_api_token()):
            return JSONResponse(status_code=401, content={"detail": "Autenticação local necessária"})
    return await call_next(request)


engine = ClamAVEngine()
store = Store()
settings = Settings()
# Cria o token antes do servidor começar a aceitar conexões; assim GUI/tray
# já conseguem ler o segredo no primeiro request após o backend subir.
get_api_token()
scan_manager = ScanManager(engine, store)


def _auto_update_loop():
    """Roda em background durante toda a vida do processo do backend
    (que normalmente é o serviço systemd --user de longa duração).
    Verifica periodicamente se está na hora de rodar freshclam, sem
    depender de cron/systemd timers extras — mantém a lógica de agendamento
    num único lugar, mais simples de raciocinar e testar.
    """
    CHECK_INTERVAL_S = 300  # checa a cada 5 min; a decisão real usa o intervalo configurado
    while True:
        try:
            cfg = settings.load()
            if cfg.get("auto_update_signatures", True) and engine.is_installed():
                last = store.last_successful_update_time()
                interval_s = cfg.get("auto_update_interval_hours", 24) * 3600
                if last is None or (time.time() - last) >= interval_s:
                    update_id = str(uuid.uuid4())
                    scan_manager.create_update(update_id)
                    scan_manager.run_update(update_id)
        except Exception as e:
            store.log_event("error", "system", f"Falha no ciclo de auto-atualização: {e}")
        time.sleep(CHECK_INTERVAL_S)


_auto_update_thread = threading.Thread(target=_auto_update_loop, daemon=True)
_auto_update_thread.start()


def _on_suspicious_file(path: str):
    """Chamado pelo monitor em tempo real quando um arquivo novo/alterado
    aparece numa pasta monitorada. Dispara uma varredura pontual nesse
    arquivo — mesmo caminho de código de uma varredura manual, então
    quarentena/notificação/histórico funcionam automaticamente."""
    try:
        scan_id = str(uuid.uuid4())
        scan_manager.create_scan(scan_id, path, recursive=False, scan_type="realtime")
        # Não bloqueia o loop de debounce/inotify enquanto o ClamAV analisa
        # arquivos grandes; novos eventos continuam sendo processados.
        threading.Thread(target=scan_manager.run_scan, args=(scan_id,), daemon=True).start()
    except Exception as e:
        store.log_event("error", "realtime", f"Falha ao escanear {path} em tempo real: {e}")


realtime_protection = RealtimeProtection(_on_suspicious_file)


def _maybe_autostart_realtime():
    """Se o usuário deixou a proteção em tempo real ativada na sessão
    anterior, religa automaticamente quando o backend sobe (ex: no boot,
    via serviço systemd)."""
    cfg = settings.load()
    if cfg.get("realtime_protection", False):
        realtime_protection.start()


_maybe_autostart_realtime()


class ScanRequest(BaseModel):
    scan_type: str = "custom"  # quick | full | custom
    path: Optional[str] = None
    recursive: bool = True


class ScanResponse(BaseModel):
    scan_id: str
    status: str


class SettingsPatch(BaseModel):
    run_in_background: Optional[bool] = None
    start_on_login: Optional[bool] = None
    auto_update_signatures: Optional[bool] = None
    auto_update_interval_hours: Optional[int] = Field(default=None, ge=1, le=168)
    cpu_throttle: Optional[str] = None
    notifications_enabled: Optional[bool] = None
    realtime_protection: Optional[bool] = None


@app.get("/api/health")
def health():
    """Verifica se o backend está de pé e se o ClamAV foi encontrado."""
    installed, details = engine.check_installation()
    try:
        from engine.native_accel import backend_name
        native_backend = backend_name()
    except Exception:
        native_backend = "python-fallback"
    return {
        "backend": "ok",
        "app_version": APP_VERSION,
        "clamav_installed": installed,
        "native_helper": native_backend,
        "details": details,
        "server_time": time.time(),
    }


@app.get("/api/version")
def version():
    """Retorna a versão do ClamAV e do banco de definições (freshclam)."""
    try:
        info = engine.get_version_info()
    except ClamAVNotInstalledError as e:
        raise HTTPException(status_code=503, detail=str(e))
    info["app_version"] = APP_VERSION
    info["last_signature_update"] = store.last_successful_update_time()
    return info



class FileReportRequest(BaseModel):
    path: str = Field(min_length=1, max_length=4096)

@app.post("/api/file-report")
def create_file_report(req: FileReportRequest):
    """Hashes and scans a single file locally; no upload or quarantine action."""
    try:
        return build_local_file_report(req.path, engine)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="A análise local excedeu o limite de tempo.")
    except OSError as e:
        raise HTTPException(status_code=400, detail=f"Não foi possível ler o arquivo: {e}")

# ---------------------------------------------------------------- Scans

@app.post("/api/scan", response_model=ScanResponse)
def start_scan(req: ScanRequest, background_tasks: BackgroundTasks):
    """Inicia uma varredura assíncrona (rápida, completa ou personalizada)
    e devolve um scan_id para consulta de progresso em /api/scan/{scan_id}."""
    if not engine.is_installed():
        raise HTTPException(
            status_code=503,
            detail="ClamAV não está instalado. Rode scripts/install_clamav.sh",
        )

    try:
        paths = scan_manager.resolve_scan_paths(req.scan_type, req.path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not paths:
        raise HTTPException(
            status_code=400,
            detail="Nenhum caminho válido para escanear (verifique se as pastas existem).",
        )

    # Para simplificar o contrato da API, varreduras com múltiplos caminhos
    # (ex: "rápida" cobre Downloads + Desktop + /tmp) escaneiam o primeiro
    # caminho existente; caminhos adicionais ficam registrados para uma
    # futura extensão sem quebrar compatibilidade.
    path = paths[0]

    cfg = settings.load()
    scan_id = str(uuid.uuid4())
    scan_manager.create_scan(
        scan_id, path, req.recursive, scan_type=req.scan_type, cpu_throttle=cfg["cpu_throttle"]
    )
    store.log_event("info", "scan", f"Varredura '{req.scan_type}' iniciada em {path}")
    background_tasks.add_task(scan_manager.run_scan, scan_id)
    return ScanResponse(scan_id=scan_id, status="started")


@app.get("/api/scan/{scan_id}")
def get_scan_status(scan_id: str):
    status = scan_manager.get_status(scan_id)
    if status is None:
        raise HTTPException(status_code=404, detail="scan_id não encontrado")
    return status


@app.post("/api/scan/{scan_id}/cancel")
def cancel_scan(scan_id: str):
    """Pede o cancelamento. A varredura passa por 'stopping' até o processo
    realmente terminar — consulte /api/scan/{scan_id} para ver quando."""
    ok = scan_manager.cancel_scan(scan_id)
    if not ok:
        raise HTTPException(status_code=404, detail="scan_id não encontrado ou já finalizado")
    return {"status": "stopping"}


@app.get("/api/scans")
def list_scans():
    """Histórico de varreduras (persistido em disco, sobrevive a reinícios)."""
    return scan_manager.list_scans()


# ---------------------------------------------------------------- Updates

@app.post("/api/update")
def update_database(background_tasks: BackgroundTasks):
    """Dispara freshclam para atualizar o banco de assinaturas."""
    if not engine.is_installed():
        raise HTTPException(status_code=503, detail="ClamAV não está instalado.")
    update_id = str(uuid.uuid4())
    scan_manager.create_update(update_id)
    background_tasks.add_task(scan_manager.run_update, update_id)
    return {"update_id": update_id, "status": "started"}


@app.get("/api/update/{update_id}")
def get_update_status(update_id: str):
    status = scan_manager.get_update_status(update_id)
    if status is None:
        raise HTTPException(status_code=404, detail="update_id não encontrado")
    return status


# ------------------------------------------------------------- Quarentena

@app.delete("/api/quarantine/{item_id}")
def delete_quarantine_item(item_id: str):
    """Apaga definitivamente um arquivo em quarentena. A confirmação é
    responsabilidade da UI (deve perguntar antes de chamar este endpoint)."""
    ok = engine.quarantine.delete(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Item de quarentena não encontrado")
    store.log_event("info", "quarantine", f"Item excluído definitivamente: {item_id}")
    return {"status": "deleted"}


@app.post("/api/quarantine/{item_id}/restore")
def restore_quarantine_item(item_id: str):
    """Restaura um arquivo da quarentena para o local original."""
    ok, msg = engine.quarantine.restore(item_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    store.log_event("info", "quarantine", f"Item restaurado: {item_id}")
    return {"status": "restored"}


@app.get("/api/quarantine")
def list_quarantine():
    return engine.quarantine.list_items()


# -------------------------------------------------------------- Settings

@app.get("/api/settings")
def get_settings():
    return settings.load()


@app.patch("/api/settings")
def patch_settings(patch: SettingsPatch):
    patch_data = patch.model_dump(exclude_none=True) if hasattr(patch, "model_dump") else patch.dict(exclude_none=True)
    data = {k: v for k, v in patch_data.items() if v is not None}
    if "cpu_throttle" in data and data["cpu_throttle"] not in ("low", "normal", "high"):
        raise HTTPException(status_code=400, detail="cpu_throttle deve ser 'low', 'normal' ou 'high'")
    updated = settings.update(data)
    store.log_event("info", "system", f"Configurações atualizadas: {list(data.keys())}")
    return updated


# --------------------------------------------------------- Logs/Histórico

@app.get("/api/events")
def list_events(limit: int = 200):
    # Limite evita respostas gigantes quando o endpoint é consultado localmente.
    return store.list_events(limit=max(1, min(limit, 1000)))


@app.get("/api/events/export")
def export_events(fmt: str = "csv"):
    if fmt == "csv":
        return PlainTextResponse(store.export_events_csv(), media_type="text/csv")
    if fmt == "json":
        return PlainTextResponse(store.export_events_json(), media_type="application/json")
    raise HTTPException(status_code=400, detail="fmt deve ser 'csv' ou 'json'")


@app.get("/api/status/summary")
def status_summary():
    """Endpoint pensado para o ícone de bandeja: um resumo leve e rápido
    do estado geral, sem precisar bater em vários endpoints."""
    installed, details = engine.check_installation()
    last_update = store.last_successful_update_time()
    recent_scans = scan_manager.list_scans()[:1]
    last_scan = recent_scans[0] if recent_scans else None
    running_scans = [s for s in scan_manager.list_scans() if s["status"] in ("running", "stopping", "pending")]
    return {
        "clamav_installed": installed,
        "last_signature_update": last_update,
        "last_scan": last_scan,
        "scan_in_progress": len(running_scans) > 0,
        "current_scan": running_scans[0] if running_scans else None,
        "realtime_protection_active": realtime_protection.is_active(),
    }


# ------------------------------------------------------ Proteção em tempo real

@app.get("/api/realtime")
def get_realtime_status():
    return {
        "active": realtime_protection.is_active(),
        "available": realtime_protection.available,
        "error": realtime_protection.error,
        "monitored_paths": MONITORED_PATHS,
    }


@app.post("/api/realtime/enable")
def enable_realtime():
    ok = realtime_protection.start()
    settings.update({"realtime_protection": ok})
    if not ok:
        raise HTTPException(status_code=503, detail=realtime_protection.error or "Não foi possível ativar a proteção em tempo real.")
    store.log_event("info", "realtime", "Proteção em tempo real ativada")
    return {"active": True}


@app.post("/api/realtime/disable")
def disable_realtime():
    realtime_protection.stop()
    settings.update({"realtime_protection": False})
    store.log_event("info", "realtime", "Proteção em tempo real desativada")
    return {"active": False}
