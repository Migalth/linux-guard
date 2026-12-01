"""
Cliente HTTP simples para a GUI conversar com o backend Linux Guard.
Usa apenas a lib padrão (urllib) para não depender de 'requests' —
menos uma dependência para o usuário instalar.
"""

import json
import urllib.request
import urllib.error
import os

BASE_URL = "http://127.0.0.1:8756"
TOKEN_PATH = os.path.expanduser("~/.config/linuxguard/api.token")


def _api_token() -> str:
    try:
        with open(TOKEN_PATH, "r", encoding="ascii") as token_file:
            token = token_file.read().strip()
    except OSError as e:
        raise ApiError(f"Segredo local do Linux Guard indisponível: {e}")
    if len(token) < 40:
        raise ApiError("Segredo local do Linux Guard inválido; reinicie o backend para recriá-lo")
    return token


class ApiError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _request(method: str, path: str, payload: dict = None, timeout: float = 10.0) -> dict:
    url = f"{BASE_URL}{path}"
    data = None
    headers = {"Content-Type": "application/json", "X-LinuxGuard-Token": _api_token()}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            detail = json.loads(body).get("detail", body)
        except json.JSONDecodeError:
            detail = body
        raise ApiError(detail, status_code=e.code)
    except urllib.error.URLError as e:
        raise ApiError(f"Não foi possível conectar ao backend em {url}: {e.reason}")
    except (TimeoutError, ConnectionError, OSError) as e:
        # urllib pode levantar isso "cru" (fora de URLError) quando o socket
        # aceita a conexão mas nunca responde, ou quando o processo cai no
        # meio da leitura. Sem este catch, o tray/GUI podia travar com uma
        # exceção não tratada exatamente quando o backend está instável —
        # o pior momento possível para isso acontecer.
        raise ApiError(f"Backend não respondeu a tempo em {url}: {e}")


def _request_text(path: str, timeout: float = 15.0) -> str:
    """Como _request, mas para endpoints que devolvem texto puro (CSV/JSON de export)."""
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, headers={"X-LinuxGuard-Token": _api_token()}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise ApiError(e.read().decode("utf-8"), status_code=e.code)
    except urllib.error.URLError as e:
        raise ApiError(f"Não foi possível conectar ao backend em {url}: {e.reason}")
    except (TimeoutError, ConnectionError, OSError) as e:
        raise ApiError(f"Backend não respondeu a tempo em {url}: {e}")


class LinuxGuardClient:
    """Wrapper fino sobre os endpoints do backend FastAPI."""

    def health(self) -> dict:
        return _request("GET", "/api/health")

    def version(self) -> dict:
        return _request("GET", "/api/version")

    def file_report(self, path: str) -> dict:
        return _request("POST", "/api/file-report", {"path": path}, timeout=135.0)

    def start_scan(self, path: str, recursive: bool = True) -> dict:
        """Varredura personalizada num caminho específico."""
        return _request("POST", "/api/scan", {"scan_type": "custom", "path": path, "recursive": recursive})

    def start_scan_typed(self, scan_type: str, path: str = None, recursive: bool = True) -> dict:
        """scan_type: 'quick' | 'full' | 'custom'. Para 'quick'/'full', path é ignorado pelo backend."""
        payload = {"scan_type": scan_type, "recursive": recursive}
        if path is not None:
            payload["path"] = path
        return _request("POST", "/api/scan", payload)

    def get_scan_status(self, scan_id: str) -> dict:
        return _request("GET", f"/api/scan/{scan_id}")

    def cancel_scan(self, scan_id: str) -> dict:
        return _request("POST", f"/api/scan/{scan_id}/cancel")

    def list_scans(self) -> list:
        return _request("GET", "/api/scans")

    def start_update(self) -> dict:
        return _request("POST", "/api/update")

    def get_update_status(self, update_id: str) -> dict:
        return _request("GET", f"/api/update/{update_id}")

    def list_quarantine(self) -> list:
        return _request("GET", "/api/quarantine")

    def restore_quarantine_item(self, item_id: str) -> dict:
        return _request("POST", f"/api/quarantine/{item_id}/restore")

    def delete_quarantine_item(self, item_id: str) -> dict:
        return _request("DELETE", f"/api/quarantine/{item_id}")

    def get_settings(self) -> dict:
        return _request("GET", "/api/settings")

    def patch_settings(self, patch: dict) -> dict:
        return _request("PATCH", "/api/settings", patch)

    def list_events(self, limit: int = 200) -> list:
        return _request("GET", f"/api/events?limit={limit}")

    def status_summary(self) -> dict:
        return _request("GET", "/api/status/summary")

    def export_events(self, fmt: str = "csv") -> str:
        return _request_text(f"/api/events/export?fmt={fmt}")

    def get_realtime_status(self) -> dict:
        return _request("GET", "/api/realtime")

    def enable_realtime(self) -> dict:
        return _request("POST", "/api/realtime/enable")

    def disable_realtime(self) -> dict:
        return _request("POST", "/api/realtime/disable")
