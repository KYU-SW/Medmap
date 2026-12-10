#!/usr/bin/env bash
# Docker 빌드에 들어갈 파일만 모아 실제 파일로 복사한다(심볼릭 링크는 내용으로 바꿈 — 모델·근거 목록이 저장소 밖 링크이므로).
# 합성·공개 자료와 코드만. 환자 기록·DB·로그·연구 실험 폴더는 넣지 않는다.
# 사용: bash integration/docker/stage_context.sh   (저장소 루트 어디서든)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/integration/docker/.context"
rm -rf "$OUT.tmp" && mkdir -p "$OUT.tmp"
cd "$ROOT"
copy() { mkdir -p "$OUT.tmp/$(dirname "$1")"; cp -rL "$1" "$OUT.tmp/$1"; }
copy medmap
copy integration/medmap_integration
copy integration/fixtures
copy data/ddxplus/en/release_evidences.json
for f in ig_table_step16b_train.npz model_k3.pkl model_k5.pkl model_k10.pkl; do copy "exp/step16b_next_information_validation/$f"; done
for f in package.json package-lock.json index.html vite.config.js; do copy "medmap-web/$f"; done
copy medmap-web/src
[ -d medmap-web/public ] && copy medmap-web/public
cp integration/docker/Dockerfile integration/docker/requirements-docker.txt "$OUT.tmp/"
find "$OUT.tmp" -name __pycache__ -type d -prune -exec rm -rf {} +
find "$OUT.tmp" \( -name '*.sqlite3*' -o -name '.demo_visit_store' -o -name '*.log' \) -prune -exec rm -rf {} +
rm -rf "$OUT" && mv "$OUT.tmp" "$OUT"
( cd "$OUT" && find . -type f | sort | xargs sha256sum > ../context_manifest.sha256 )
echo "staged: $OUT ($(find "$OUT" -type f | wc -l) files, $(du -sh "$OUT" | cut -f1))"
