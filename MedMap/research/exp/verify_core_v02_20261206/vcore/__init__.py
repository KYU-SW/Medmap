"""MedMap 의료진 판단 근거 검증 코어 v0.1 (81회차, 2026-12-06).

범위: 전체 기술 1(판단·환자 근거 구조화) + 2(인용 근거 사실 검증 · 의학적 근거 검토).
진단 후보 순위 계산(BASE-19 finish)과 분리 — 순위를 읽지도 쓰지도 않는다.
기존 자산 재사용(수정 없음, import 만): b19fp_engine_20261206 의 extractor_b19·labs_b19·knowledge_b19·criteria_b09_bridge.
"""
from __future__ import annotations

import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2]
ENG = EXP / "b19fp_engine_20261206"
for p in (ENG, ENG / "extract"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

VERSION = "vcore-0.1.0"
