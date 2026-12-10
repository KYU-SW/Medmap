#!/usr/bin/env bash
# 시연 한 번에 켜기(로컬 방식, Docker 없이). 의사 웹+통합 서버(8768) + 친구 환자 앱 개발 화면(5173).
# 시연 기록은 시연 전용 DB(이름에 demo)에만 — 개발·시험 저장소와 따로.
#   bash integration/tools/run_demo.sh            켜기(기존 시연 기록 유지)
#   bash integration/tools/run_demo.sh --reset    시연 DB 를 백업한 뒤 비우고 켜기(개발·시험 기록은 건드리지 않음)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DEMO_DIR="${MEDMAP_DEMO_DIR:-$HOME/medmap_product_runtime/demo}"
DEMO_DB="$DEMO_DIR/medmap_demo.sqlite3"
FRIEND_APP_DIR="${FRIEND_APP_DIR:-$HOME/medmap-team/MedMap-v8/apps/web}"
mkdir -p "$DEMO_DIR" "$ROOT/integration/logs"
cd "$ROOT"
if [ "${1:-}" = "--reset" ]; then
  bash integration/tools/restart_server.sh kill 8768 || true
  PYTHONPATH=integration:. "$HOME/ai_env/bin/python" -m medmap_integration.dbtools reset-demo --db "$DEMO_DB" --confirm-demo
fi
if ! ss -ltn "sport = :8768" | grep -q LISTEN; then
  nohup env PYTHONPATH=integration MEDMAP_RESEARCH_CDSS="${MEDMAP_RESEARCH_CDSS:-1}" MEDMAP_SERVE_WEB_DIST=medmap-web/dist \
    MEDMAP_VISIT_STORE="$DEMO_DIR" MEDMAP_DB_PATH="$DEMO_DB" \
    "$HOME/ai_env/bin/python" -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8768 --no-proxy-headers >> integration/logs/demo_8768.log 2>&1 &
fi
if ! ss -ltn "sport = :5173" | grep -q LISTEN; then
  ( cd "$FRIEND_APP_DIR" && nohup npx vite --host 127.0.0.1 --port 5173 --strictPort >> "$ROOT/integration/logs/demo_5173.log" 2>&1 & )
fi
for i in $(seq 1 120); do curl -sf http://127.0.0.1:8768/health >/dev/null && curl -sf -o /dev/null http://127.0.0.1:5173/ && break; sleep 0.5; done
echo "의사 웹:   http://127.0.0.1:8768/#/consult"
echo "환자 앱:   http://127.0.0.1:5173/  (병원 연결 → 의사 웹의 연결 코드)"
echo "시연 DB:   $DEMO_DB"
echo "끄기:      bash integration/tools/restart_server.sh kill 8768 ; bash integration/tools/restart_server.sh kill 5173"
