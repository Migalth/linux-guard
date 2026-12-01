#!/bin/bash
# Linux Guard - Teste automatizado
# Valida, no SEU sistema, que backend + ClamAV + GUI funcionam de ponta a ponta.
# Rode isso depois de scripts/install.sh

set -u  # trata variável não definida como erro; não usamos "set -e" porque
        # tratamos cada falha manualmente com mensagens de diagnóstico
cd "$(dirname "$0")/.."

FAILED=0
BACKEND_PID=""
SCAN_ID=""
PORT=8756
HEALTH_TIMEOUT_S=15
SCAN_TIMEOUT_S=60
TOKEN_FILE="$HOME/.config/linuxguard/api.token"
API_TOKEN=""

if [ -d ".venv" ]; then
    # shellcheck disable=SC1091
    source .venv/bin/activate
fi

cleanup() {
    # Remove a cópia EICAR que o teste pode ter colocado em quarentena antes
    # de encerrar o backend que expõe o endpoint de limpeza.
    if [ -n "$SCAN_ID" ] && [ -n "$BACKEND_PID" ] && [ -n "$API_TOKEN" ]; then
        curl -sf -m 2 -H "X-LinuxGuard-Token: $API_TOKEN" "http://127.0.0.1:$PORT/api/scan/$SCAN_ID" 2>/dev/null | \
            python3 -c "import json,sys; d=json.load(sys.stdin); [print(t.get('quarantine_id','')) for t in d.get('threats',[])]" 2>/dev/null | \
            while IFS= read -r qid; do
                [ -n "$qid" ] && curl -sf -m 2 -H "X-LinuxGuard-Token: $API_TOKEN" -X DELETE "http://127.0.0.1:$PORT/api/quarantine/$qid" >/dev/null 2>&1 || true
            done
    fi
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        kill "$BACKEND_PID" 2>/dev/null
        for _ in $(seq 1 25); do
            kill -0 "$BACKEND_PID" 2>/dev/null || break
            sleep 0.2
        done
        kill -9 "$BACKEND_PID" 2>/dev/null || true
    fi
    rm -f /tmp/linuxguard_health.json /tmp/eicar_test.txt /tmp/linuxguard_import_err.txt
}
trap cleanup EXIT

fail() {
    echo "❌ $1"
    FAILED=1
}

echo "=== 1/4: Checando se o ClamAV está instalado ==="
if ! command -v clamscan >/dev/null 2>&1; then
    fail "clamscan não encontrado. Rode: scripts/install_clamav.sh"
    exit 1
fi
clamscan --version
echo "✅ ClamAV encontrado."
echo ""

echo "=== 2/4: Checando dependências Python ==="
if ! python3 -c "import fastapi, uvicorn, PySide6" 2>/tmp/linuxguard_import_err.txt; then
    fail "Dependências Python faltando:"
    cat /tmp/linuxguard_import_err.txt
    echo "Rode: pip install -r requirements.txt"
    exit 1
fi
echo "✅ fastapi, uvicorn e PySide6 importam corretamente."
echo ""

echo "=== 3/4: Subindo o backend e testando os endpoints via HTTP real ==="

if command -v ss >/dev/null 2>&1 && ss -ltn "( sport = :$PORT )" 2>/dev/null | grep -q ":$PORT"; then
    fail "A porta $PORT já está em uso por outro processo. Feche-o e rode o teste de novo."
    echo "   Dica: lsof -i :$PORT   (ou)   fuser $PORT/tcp"
    exit 1
fi

(cd backend && python3 -m uvicorn main:app --host 127.0.0.1 --port "$PORT" --log-level warning) &
BACKEND_PID=$!

# Poll ativo em vez de "sleep 2" fixo: espera o backend responder de verdade,
# com timeout, em vez de assumir um tempo de boot arbitrário. Isso elimina a
# race condition original (falha intermitente em máquinas lentas ou na
# primeira importação do FastAPI, que é mais pesada que as seguintes).
backend_up=0
elapsed=0
while [ "$elapsed" -lt "$HEALTH_TIMEOUT_S" ]; do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        fail "O processo do backend morreu durante a inicialização. Rode manualmente para ver o erro:"
        echo "   cd backend && python3 -m uvicorn main:app --host 127.0.0.1 --port $PORT"
        exit 1
    fi
    if [ -z "$API_TOKEN" ] && [ -f "$TOKEN_FILE" ]; then API_TOKEN=$(cat "$TOKEN_FILE"); fi
    if [ -n "$API_TOKEN" ] && curl -sf -m 2 -H "X-LinuxGuard-Token: $API_TOKEN" "http://127.0.0.1:$PORT/api/health" -o /tmp/linuxguard_health.json 2>/dev/null; then
        backend_up=1
        break
    fi
    sleep 0.3
    elapsed=$((elapsed + 1))
done

if [ "$backend_up" -ne 1 ]; then
    fail "Backend não respondeu em ${HEALTH_TIMEOUT_S}s. Verifique se a porta $PORT está livre e se não há firewall bloqueando localhost."
    exit 1
fi

cat /tmp/linuxguard_health.json
echo ""
if ! python3 -c "
import json
data = json.load(open('/tmp/linuxguard_health.json'))
assert 'clamav_installed' in data
print('✅ /api/health respondeu corretamente:', data)
"; then
    fail "/api/health respondeu, mas com formato inesperado."
    exit 1
fi

echo ""
echo "=== Testando varredura real usando o arquivo de teste EICAR ==="
echo 'X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*' > /tmp/eicar_test.txt

SCAN_RESPONSE=$(curl -sf -m 5 -X POST "http://127.0.0.1:$PORT/api/scan" \
    -H "X-LinuxGuard-Token: $API_TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"path": "/tmp/eicar_test.txt", "recursive": false}') || {
    fail "Não foi possível iniciar a varredura (POST /api/scan falhou)."
    exit 1
}

SCAN_ID=$(echo "$SCAN_RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin)['scan_id'])" 2>/dev/null)
if [ -z "$SCAN_ID" ]; then
    fail "Resposta inesperada ao iniciar varredura: $SCAN_RESPONSE"
    exit 1
fi
echo "scan_id: $SCAN_ID"

# Poll com timeout real e tratamento de falha de rede em cada tentativa.
# Antes: se um único curl falhasse, a variável STATUS ficava vazia/inválida
# e o parsing final quebrava sem explicar o motivo real da falha.
STATUS=""
STATE="pending"
elapsed=0
while [ "$elapsed" -lt "$SCAN_TIMEOUT_S" ]; do
    RESP=$(curl -sf -m 3 -H "X-LinuxGuard-Token: $API_TOKEN" "http://127.0.0.1:$PORT/api/scan/$SCAN_ID" 2>/dev/null) || RESP=""
    if [ -n "$RESP" ]; then
        STATUS="$RESP"
        STATE=$(echo "$STATUS" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status','?'))" 2>/dev/null || echo "?")
        if [ "$STATE" = "completed" ] || [ "$STATE" = "error" ] || [ "$STATE" = "cancelled" ]; then
            break
        fi
    fi
    sleep 0.5
    elapsed=$((elapsed + 1))
done

if [ -z "$STATUS" ]; then
    fail "Nunca recebemos uma resposta válida de /api/scan/$SCAN_ID em ${SCAN_TIMEOUT_S}s."
    exit 1
fi

echo "$STATUS" | python3 -m json.tool

if [ "$STATE" != "completed" ]; then
    fail "Varredura não completou a tempo (estado final: $STATE, timeout ${SCAN_TIMEOUT_S}s)."
    echo "   Isso pode indicar que o clamscan está lento nesta máquina (a primeira execução"
    echo "   carrega toda a base de assinaturas na memória). Aumente SCAN_TIMEOUT_S no script se precisar."
    exit 1
fi

if ! echo "$STATUS" | python3 -c "
import json, sys
data = json.load(sys.stdin)
threats = data.get('threats', [])
assert len(threats) >= 1, 'EICAR deveria ter sido detectado como ameaça'
print('✅ EICAR detectado e tratado corretamente:', threats)
"; then
    fail "EICAR não foi detectado como ameaça — verifique se a base de assinaturas do ClamAV está atualizada (freshclam)."
    exit 1
fi

echo ""
echo "=== 4/4: Checando se a GUI (PySide6) consegue ao menos instanciar (modo offscreen) ==="
if ! (cd frontend && QT_QPA_PLATFORM=offscreen python3 -c "
from PySide6.QtWidgets import QApplication
from main_window import MainWindow
app = QApplication([])
win = MainWindow()
print('✅ Janela principal instanciada com sucesso:', win.windowTitle())
"); then
    fail "A GUI não conseguiu instanciar. Veja o erro acima."
fi

echo ""
if [ "$FAILED" -eq 0 ]; then
    echo "=================================================="
    echo "✅ TODOS OS TESTES PASSARAM. Linux Guard está funcionando."
    echo "=================================================="
    echo ""
    echo "Para abrir o app normalmente: ./scripts/run.sh"
else
    echo "=================================================="
    echo "❌ ALGUM TESTE FALHOU. Veja as mensagens acima."
    echo "=================================================="
    exit 1
fi
