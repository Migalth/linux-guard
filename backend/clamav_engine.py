"""
Camada de integração com o ClamAV instalado no sistema.

Não reimplementa o motor de antivírus: chama os binários oficiais
(clamscan, freshclam) via subprocess e faz parsing da saída.
"""

import subprocess
import shutil
import re
import os
import time
import json
from dataclasses import dataclass, asdict
from typing import Optional


class ClamAVNotInstalledError(Exception):
    pass


QUARANTINE_DIR = os.path.expanduser("~/.linuxguard/quarantine")
QUARANTINE_META = os.path.join(QUARANTINE_DIR, "meta.json")

# Locais padrão para a "varredura rápida": onde malware costuma cair
# (downloads, área de trabalho, diretórios temporários), evitando
# percorrer o sistema inteiro quando o usuário só quer uma checagem ágil.
# A pasta pessoal cobre Downloads, Desktop, Documentos e diretórios ocultos
# do usuário em uma única chamada do ClamAV.
QUICK_SCAN_PATHS = [os.path.expanduser("~")]

FULL_SCAN_PATH = "/"


@dataclass
class ThreatFound:
    file_path: str
    threat_name: str


class QuarantineManager:
    """Isola arquivos detectados e mantém metadados com gravação atômica."""

    ITEM_ID_RE = re.compile(r"^[a-f0-9]{32}$")
    LEGACY_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,255}$")

    def __init__(self):
        os.makedirs(QUARANTINE_DIR, mode=0o700, exist_ok=True)
        try:
            os.chmod(QUARANTINE_DIR, 0o700)
        except OSError:
            pass
        if not os.path.exists(QUARANTINE_META):
            self._save_meta({})

    def _load_meta(self) -> dict:
        try:
            with open(QUARANTINE_META, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def _save_meta(self, meta: dict):
        tmp_path = QUARANTINE_META + ".tmp"
        fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, QUARANTINE_META)
            os.chmod(QUARANTINE_META, 0o600)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def _item_path(self, item_id: str) -> Optional[str]:
        if not isinstance(item_id, str):
            return None
        # Aceita IDs UUID atuais e IDs antigos (basename sanitizado) sem
        # permitir separadores de diretório ou componentes especiais.
        safe_id = self.ITEM_ID_RE.fullmatch(item_id) or self.LEGACY_ITEM_ID_RE.fullmatch(item_id)
        if not safe_id or item_id in (".", "..") or os.path.basename(item_id) != item_id:
            return None
        return os.path.join(QUARANTINE_DIR, item_id)

    def quarantine_file(self, original_path: str, threat_name: str) -> Optional[str]:
        if not os.path.isfile(original_path) or os.path.islink(original_path):
            return None
        item_id = __import__("uuid").uuid4().hex
        dest = self._item_path(item_id)
        try:
            shutil.move(original_path, dest)
            meta = self._load_meta()
            meta[item_id] = {
                "original_path": os.path.abspath(original_path),
                "threat_name": str(threat_name)[:512],
                "quarantined_at": time.time(),
            }
            self._save_meta(meta)
            return item_id
        except (PermissionError, OSError, TypeError, ValueError):
            # Não deixa arquivo isolado sem registro recuperável.
            if dest and os.path.exists(dest) and not os.path.exists(original_path):
                try:
                    shutil.move(dest, original_path)
                except OSError:
                    pass
            return None

    def list_items(self):
        meta = self._load_meta()
        return [{"id": k, **v} for k, v in meta.items() if self._item_path(k)]

    def delete(self, item_id: str) -> bool:
        path = self._item_path(item_id)
        if path is None:
            return False
        meta = self._load_meta()
        if item_id not in meta:
            return False
        try:
            if os.path.isfile(path) or os.path.islink(path):
                os.remove(path)
            elif os.path.exists(path):
                return False
            del meta[item_id]
            self._save_meta(meta)
            return True
        except OSError:
            return False

    def restore(self, item_id: str):
        src = self._item_path(item_id)
        if src is None:
            return False, "Identificador de quarentena inválido"
        meta = self._load_meta()
        if item_id not in meta:
            return False, "Item não encontrado"
        entry = meta[item_id]
        dest = entry.get("original_path")
        if not isinstance(dest, str) or not os.path.isabs(dest):
            return False, "Caminho original inválido; restauração bloqueada"
        if not os.path.isfile(src):
            return False, "Arquivo em quarentena não existe mais no disco"
        if os.path.lexists(dest):
            return False, "Já existe um arquivo no local original; ele não será sobrescrito"
        try:
            parent = os.path.dirname(dest)
            os.makedirs(parent, exist_ok=True)
            shutil.move(src, dest)
            try:
                del meta[item_id]
                self._save_meta(meta)
            except Exception:
                # Se a atualização do índice falhar, devolve o arquivo à
                # quarentena para não perder a referência recuperável.
                if os.path.exists(dest) and not os.path.exists(src):
                    shutil.move(dest, src)
                return False, "Falha ao atualizar o índice da quarentena"
            return True, "Restaurado com sucesso"
        except (PermissionError, OSError) as e:
            return False, str(e)


class ClamAVEngine:
    def __init__(self):
        self.quarantine = QuarantineManager()

    def is_installed(self) -> bool:
        return shutil.which("clamscan") is not None

    def check_installation(self):
        clamscan = shutil.which("clamscan")
        freshclam = shutil.which("freshclam")
        clamd = shutil.which("clamd")
        installed = clamscan is not None
        details = {
            "clamscan": clamscan,
            "freshclam": freshclam,
            "clamd": clamd,
        }
        if not installed:
            details["hint"] = (
                "ClamAV não encontrado no PATH. Instale com scripts/install_clamav.sh "
                "ou manualmente (Debian/Ubuntu: sudo apt install clamav; "
                "Fedora: sudo dnf install clamav; Arch: sudo pacman -S clamav)."
            )
        return installed, details

    def get_version_info(self):
        if not self.is_installed():
            raise ClamAVNotInstalledError(
                "clamscan não encontrado no PATH. Instale com: sudo apt install clamav clamav-daemon"
            )
        result = subprocess.run(
            ["clamscan", "--version"], capture_output=True, text=True, timeout=10
        )
        raw = result.stdout.strip()
        # Formato típico: "ClamAV 1.0.3/27075/Wed Jan 22 07:35:00 2026"
        match = re.match(r"ClamAV ([\d.]+)/(\d+)/(.+)", raw)
        if match:
            return {
                "engine_version": match.group(1),
                "database_version": match.group(2),
                "database_date": match.group(3),
                "raw": raw,
            }
        return {"raw": raw}

    def build_scan_command(self, path: str, recursive: bool = True, cpu_throttle: str = "normal"):
        """Monta o comando clamscan. cpu_throttle controla nice/ionice para
        reduzir o impacto da varredura em máquinas em uso (item pedido:
        reduzir consumo de CPU/IO durante verificações)."""
        clamscan_path = shutil.which("clamscan") or "clamscan"
        # --verbose é necessário para contar arquivos limpos e atualizar o
        # progresso. Com -i, o ClamAV só imprime ameaças e o contador ficava
        # permanentemente em zero nas varreduras sem detecções.
        cmd = [clamscan_path, "--stdout", "--verbose"]
        if path == FULL_SCAN_PATH:
            # Evita percorrer pseudo-filesystems e pontos virtuais que podem
            # gerar loops, erros e falsos alarmes numa varredura do sistema.
            for excluded in ("^/proc(/|$)", "^/sys(/|$)", "^/dev(/|$)", "^/run(/|$)", "^/var/lib/docker(/|$)"):
                cmd.append(f"--exclude-dir={excluded}")
        if recursive:
            cmd.append("-r")
        cmd.append(path)

        # nice: prioridade de CPU (19 = mínima). ionice: prioridade de I/O
        # (classe 3 = "idle", só usa disco quando mais nada precisa).
        prefix = []
        if cpu_throttle == "low":
            if shutil.which("nice"):
                prefix = ["nice", "-n", "19"] + prefix
            if shutil.which("ionice"):
                prefix = ["ionice", "-c", "3"] + prefix
        elif cpu_throttle == "normal":
            if shutil.which("nice"):
                prefix = ["nice", "-n", "10"] + prefix
        # "high": sem prefixo, roda com prioridade padrão do sistema.

        return prefix + cmd if prefix else cmd

    def estimate_file_count(self, path: str, recursive: bool = True) -> Optional[int]:
        """Estima quantos arquivos serão escaneados, para calcular % de progresso.
        Em pastas muito grandes isso pode ser lento, então tem timeout implícito
        via limite de contagem (não percorremos além de ~200k entradas)."""
        if os.path.isfile(path):
            return 1
        count = 0
        limit = 200_000
        try:
            if recursive:
                for _root, _dirs, files in os.walk(path):
                    count += len(files)
                    if count > limit:
                        return None  # desiste de estimar; pasta grande demais
            else:
                count = len([f for f in os.listdir(path) if os.path.isfile(os.path.join(path, f))])
            return count
        except (PermissionError, OSError):
            return None

    def parse_scan_line(self, line: str) -> Optional[ThreatFound]:
        """Parseia uma linha de saída do clamscan como:
        '/home/user/arquivo.exe: Win.Trojan.Generic-12345 FOUND'
        """
        line = line.strip()
        if line.endswith("FOUND"):
            m = re.match(r"^(.*): (.+) FOUND$", line)
            if m:
                return ThreatFound(file_path=m.group(1), threat_name=m.group(2))
        return None

    def run_freshclam(self):
        """Executa freshclam para atualizar o banco de assinaturas.
        Retorna (returncode, output).

        Não roda o processo inteiro como root: tenta sem privilégios primeiro
        (funciona se o usuário tiver permissão de escrita no diretório de
        banco de dados do ClamAV, comum em instalações via venv/usuário).
        Se falhar por permissão, tenta com 'sudo -n' (non-interactive) — se
        não houver sudo sem senha configurado, retorna erro explicando a
        situação em vez de travar pedindo senha em um processo em background.
        """
        if shutil.which("freshclam") is None:
            raise ClamAVNotInstalledError("freshclam não encontrado no PATH.")

        result = subprocess.run(
            ["freshclam"], capture_output=True, text=True, timeout=300
        )
        output = (result.stdout or "") + (result.stderr or "")

        permission_denied = result.returncode != 0 and (
            "Permission denied" in output or "ERROR" in output and "permission" in output.lower()
        )
        if permission_denied and shutil.which("sudo"):
            sudo_check = subprocess.run(
                ["sudo", "-n", "true"], capture_output=True, timeout=5
            )
            if sudo_check.returncode == 0:
                result = subprocess.run(
                    ["sudo", "-n", "freshclam"], capture_output=True, text=True, timeout=300
                )
                output = (result.stdout or "") + (result.stderr or "")
            else:
                output += (
                    "\n[Linux Guard] Sem permissão de escrita na base de assinaturas e "
                    "sem sudo configurado para rodar sem senha. Rode manualmente: "
                    "sudo freshclam — ou ajuste as permissões de /var/lib/clamav para seu usuário."
                )

        return result.returncode, output
