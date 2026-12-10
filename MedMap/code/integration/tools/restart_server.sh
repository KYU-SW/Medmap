#!/usr/bin/env bash
# 시험용: 이 PC 의 통합 서버를 강제 종료(SIGKILL)하거나 같은 저장소로 다시 켠다. 합성 환자 저장소만.
# 사용: restart_server.sh kill <port>  |  restart_server.sh start <port> <store_dir>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cmd="$1"; port="$2"
pid_of() { ss -ltnp "sport = :$1" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2; }
if [ "$cmd" = kill ]; then
  p="$(pid_of "$port")"; [ -n "$p" ] && kill -9 "$p" && echo "killed $p"
  for i in $(seq 1 50); do [ -z "$(pid_of "$port")" ] && exit 0; sleep 0.2; done; exit 1
fi
store="$3"
cd "$ROOT"
nohup env PYTHONPATH=integration MEDMAP_RESEARCH_CDSS=1 MEDMAP_SERVE_WEB_DIST=medmap-web/dist MEDMAP_VISIT_STORE="$store" \
  "$HOME/ai_env/bin/python" -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port "$port" --no-proxy-headers >> integration/logs/consult_${port}_v9.log 2>&1 &
for i in $(seq 1 120); do curl -sf "http://127.0.0.1:$port/health" >/dev/null && { echo "started $(pid_of "$port")"; exit 0; }; sleep 0.5; done
exit 1
