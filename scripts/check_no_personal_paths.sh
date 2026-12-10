#!/usr/bin/env bash
# 개인·절대 경로 검사(CI 에서 매 커밋 실행). 개인 홈 폴더(/hom[e]/사용자), WSL 의 윈도우 사용자 폴더(/mn[t]/드라이브/Users),
# 윈도우 사용자 폴더(X:\Users), 도구 임시 폴더(/tm[p]/claude-) 가 저장소에 있으면 실패한다.
# 예외: 사전 고정 문서(PREREG_*) — 결과를 보기 전에 고정한 원문이라 사후 수정하지 않는다(작성 세션 표기만 있음, 경로 아님).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PAT='/hom[e]/[A-Za-z0-9_]+/|/mn[t]/[a-z]/Users|[A-Z]:\\Use[r]s\\|/tm[p]/claude-'
if git grep -nIE "$PAT" -- . ':!scripts/check_no_personal_paths.sh' ':!**/PREREG_*'; then
  echo "개인·절대 경로 발견 — 환경변수나 Path.home() 기준 상대 경로로 바꾸세요" >&2
  exit 1
fi
echo "개인·절대 경로 없음"
