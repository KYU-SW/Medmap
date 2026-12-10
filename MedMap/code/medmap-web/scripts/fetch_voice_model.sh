#!/usr/bin/env bash
# 진료 대화 PC판(consult/pcTalkSource.js)의 목소리 모델 받기 — 팀원 설정(minu2246/MedMap scripts/setup_api.ps1)과 같은 파일·같은 SHA-256.
# 3D-Speaker ERes2Net base(sherpa-onnx 배포). 라이선스는 사용 전 원 배포처에서 확인할 것(팀원 기록: 확인 필요).
set -euo pipefail
cd "$(dirname "$0")/../public" && mkdir -p models && cd models
URL='https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx'
SHA='f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498'
curl -fsSL -o voice.onnx.part "$URL"
echo "$SHA  voice.onnx.part" | sha256sum -c -
mv voice.onnx.part voice.onnx
echo "public/models/voice.onnx 준비됨"
