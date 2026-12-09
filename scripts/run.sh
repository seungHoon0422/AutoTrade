#!/usr/bin/env bash
# autoTrade 로컬 실행: 처음이면 설치부터, 그다음 API(FastAPI)와 웹(Vite)을 함께 띄운다.
#   ./scripts/run.sh          실제 시세 (apps/api/.env의 토스 키 사용)
#   ./scripts/run.sh fake     가짜 시세 (키·인터넷 없이 화면 확인, 별도 DB)
# 포트 바꾸기: API_PORT=8001 WEB_PORT=5174 ./scripts/run.sh fake
# 끄기: Ctrl+C (API도 같이 꺼진다)
set -euo pipefail

MODE="${1:-real}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API="$ROOT/apps/api"
WEB="$ROOT/apps/web"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-5173}"

case "$MODE" in
  real|fake) ;;
  *) echo "사용법: $0 [real|fake]" >&2; exit 2 ;;
esac

need() { command -v "$1" >/dev/null 2>&1 || { echo "필요: $1 ($2)" >&2; exit 1; }; }
need python3 "3.10 이상"
need node "20 이상"
need npm "node와 함께 설치"

python3 - <<'PY' || { echo "Python 3.10 이상이 필요해요" >&2; exit 1; }
import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)
PY
[ "$(node -p 'process.versions.node.split(".")[0]')" -ge 20 ] || { echo "Node 20 이상이 필요해요" >&2; exit 1; }

# 1) 백엔드 설치 (처음 한 번, requirements.txt가 바뀌면 다시)
if [ ! -x "$API/.venv/bin/python" ]; then
  echo "▶ 파이썬 가상환경 만드는 중"
  python3 -m venv "$API/.venv"
fi
STAMP="$API/.venv/.requirements.installed"
if [ ! -f "$STAMP" ] || [ "$API/requirements.txt" -nt "$STAMP" ]; then
  echo "▶ 백엔드 패키지 설치 중"
  "$API/.venv/bin/pip" install -q --upgrade pip
  "$API/.venv/bin/pip" install -q -r "$API/requirements.txt"
  touch "$STAMP"
fi

# 2) 프론트 설치 (처음 한 번, package-lock.json이 바뀌면 다시)
if [ ! -d "$WEB/node_modules" ] || [ "$WEB/package-lock.json" -nt "$WEB/node_modules/.package-lock.json" ]; then
  echo "▶ 프론트 패키지 설치 중"
  (cd "$WEB" && npm ci --no-audit --no-fund)
fi

# 3) 설정
if [ "$MODE" = "fake" ]; then
  export AUTOTRADE_PRICES=fake
  export AUTOTRADE_DB="${AUTOTRADE_DB:-$API/data/autotrade.fake.db}"  # 실제 DB와 섞이지 않게 (D34)
else
  if [ ! -f "$API/.env" ]; then
    cp "$API/.env.example" "$API/.env"
    chmod 600 "$API/.env"
    echo "▶ apps/api/.env를 만들었어요. TOSS_CLIENT_ID, TOSS_CLIENT_SECRET을 채워 주세요."
  fi
  if ! grep -Eq '^TOSS_CLIENT_ID=.+' "$API/.env" || ! grep -Eq '^TOSS_CLIENT_SECRET=.+' "$API/.env"; then
    echo "⚠ 토스 키가 비어 있어요. 지수 줄 말고는 화면이 거의 비어요."
    echo "  키 없이 화면만 보려면: $0 fake"
  fi
fi

# 4) 실행
cleanup() { [ -n "${API_PID:-}" ] && kill "$API_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "▶ API  http://127.0.0.1:$API_PORT  ($MODE)"
"$API/.venv/bin/uvicorn" --app-dir "$API" app.main:app \
  --host 127.0.0.1 --port "$API_PORT" --reload --reload-dir "$API/app" &
API_PID=$!

for _ in $(seq 1 60); do
  curl -sf "http://127.0.0.1:${API_PORT}/openapi.json" >/dev/null 2>&1 && break
  kill -0 "$API_PID" 2>/dev/null || { echo "API가 시작하지 못했어요. 위 로그를 확인해 주세요." >&2; exit 1; }
  sleep 0.5
done

echo "▶ 웹   http://localhost:$WEB_PORT"
cd "$WEB"
AUTOTRADE_API="http://127.0.0.1:$API_PORT" npx vite --port "$WEB_PORT" --strictPort
