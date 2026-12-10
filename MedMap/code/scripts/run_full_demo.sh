#!/usr/bin/env bash
# MedMap 전체 시연(연구용) — 이 저장소만으로: 웹 빌드 → 통합 서버(진단 검토 엔진·환자 연결·인계 번호·판단 검증 공개 코어) 실행.
# 사용: bash MedMap/code/scripts/run_full_demo.sh [포트, 기본 8790]   → 브라우저에서 http://127.0.0.1:<포트>/
#   의사 상담 화면 #/consult · 의사 화면 #/doctor · 환자 앱 #/app(휴대폰 폭) · 환자 인계 #/handoff · 판단 검증 #/verify · 진료 기록 #/share
# 자료: 합성 시연 환자(SYN-0412·SYN-0377)와 DDXPlus 질문 사전(CC BY 4.0)만. 실제 환자 자료·UMLS 없음. 127.0.0.1 에서만 연다.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-8790}"
RUN="${MEDMAP_DEMO_DIR:-$HERE/.demo_run}"
mkdir -p "$RUN/visits"
cd "$HERE/medmap-web"
[ -d node_modules ] || npm ci --no-audit --no-fund
npm run build
cd "$HERE"
export PYTHONPATH="$HERE/integration:$HERE"
export MEDMAP_RESEARCH_JV=1 MEDMAP_RESEARCH_CDSS=1 MEDMAP_HANDOFF_CODES=1 MEDMAP_API_LOG_PAYLOAD=0
export MEDMAP_SERVE_WEB_DIST="$HERE/medmap-web/dist" MEDMAP_DB_PATH="$RUN/demo.sqlite3" MEDMAP_VISIT_STORE="$RUN/visits"
echo "MedMap 시연: http://127.0.0.1:${PORT}/#/consult  (환자 앱: /#/app)"
exec python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port "$PORT" --no-access-log
