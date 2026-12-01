"""Local file-intelligence report (VirusTotal-inspired, without external uploads)."""
import hashlib
import mimetypes
import os
import subprocess
import time

HASH_CHUNK_SIZE = 1024 * 1024


def build_local_file_report(path: str, engine):
    """Hash and locally inspect one regular file; never uploads it anywhere."""
    if not isinstance(path, str) or not path:
        raise ValueError("Selecione um arquivo válido.")
    if os.path.islink(path):
        raise ValueError("Links simbólicos não são aceitos neste relatório.")
    absolute = os.path.abspath(path)
    if not os.path.isfile(absolute):
        raise ValueError("O caminho selecionado não é um arquivo regular.")
    if not engine.is_installed():
        raise RuntimeError("ClamAV não instalado; instale-o para gerar o relatório de análise.")

    stat = os.stat(absolute)
    hashes = {"md5": hashlib.md5(), "sha1": hashlib.sha1(), "sha256": hashlib.sha256()}
    with open(absolute, "rb") as f:
        while True:
            chunk = f.read(HASH_CHUNK_SIZE)
            if not chunk:
                break
            for digest in hashes.values():
                digest.update(chunk)

    scan_started = time.time()
    command = engine.build_scan_command(absolute, recursive=False, cpu_throttle="low")
    result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=120)
    output = (result.stdout or "") + (result.stderr or "")
    detections = []
    for line in output.splitlines():
        finding = engine.parse_scan_line(line.strip())
        if finding:
            detections.append(finding.threat_name)
    if result.returncode not in (0, 1):
        verdict = "scan_error"
        summary = "A análise local não foi concluída com sucesso."
    elif detections:
        verdict = "detected"
        summary = "O ClamAV identificou uma ameaça neste arquivo."
    else:
        verdict = "no_detection"
        summary = "Nenhuma ameaça foi detectada pelo ClamAV. Isso não garante que o arquivo seja seguro."

    try:
        engine_version = engine.get_version_info()
    except Exception:
        engine_version = {"raw": "Versão indisponível"}

    return {
        "report_type": "local_file_intelligence",
        "external_lookup": False,
        "privacy_note": "Relatório gerado localmente. Nenhum arquivo ou hash foi enviado a serviços externos.",
        "file": {
            "name": os.path.basename(absolute),
            "path": absolute,
            "size_bytes": stat.st_size,
            "mime_type": mimetypes.guess_type(absolute)[0] or "desconhecido",
            "modified_at": stat.st_mtime,
        },
        "hashes": {name: digest.hexdigest() for name, digest in hashes.items()},
        "analysis": {
            "engine": "ClamAV",
            "engine_info": engine_version,
            "verdict": verdict,
            "summary": summary,
            "detections": detections,
            "exit_code": result.returncode,
            "elapsed_seconds": round(time.time() - scan_started, 2),
        },
    }
