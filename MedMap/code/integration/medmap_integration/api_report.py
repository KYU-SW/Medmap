"""CT 판독문(영문) → 급성 폐색전증 여부 · CTPA 결과 범주 제안(88회차, 연구용). 원문은 저장·로그하지 않는다.

엔진 = 연구 코드 EXP-02 판독문 규칙 v3b(MedMap/research/exp/exp02_mimic_graph/pe_rules_v3.py — 읽기 전용 import).
  v3b 검증 범위: 문장별 급성 PE 언급 분류(명시 양성·명시 음성·지속·만성). MIMIC-IV-Ext-PE TEST 1회 평가 F1 0.8750 · 특이도 0.9672(주차 기록 참고).
  이 API 가 더하는 것(검증 안 됨, 화면에 표시): 양성일 때 혈전 위치 단어(분절 이상 vs 아분절만) → 지식 묶음 CTPA 범주.
  위치를 알 수 없으면 범주를 만들지 않는다(의사가 고름). 결과는 '제안'이며 의사가 관찰에 추가해야 진단 검토에 들어간다.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter()
_V3 = None

PROX = re.compile(r"\b(saddle|main|central|lobar|(?<!sub)segmental)\b", re.I)
SUBSEG = re.compile(r"\bsubsegmental\b", re.I)
NONDX = re.compile(r"\b(non-?diagnostic|limited|suboptimal|indeterminate|motion artifact|poor(?:ly)? opacif)", re.I)


def _v3():
    global _V3
    if _V3 is None:
        repo = Path(__file__).resolve().parents[3] / "research" / "exp" / "exp02_mimic_graph"
        p = Path(os.environ.get("MEDMAP_EXP02_DIR") or (repo if repo.is_dir() else Path.home() / "medmap-worktrees" / "main-ai" / "exp" / "exp02_mimic_graph"))
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
        import pe_rules_v3 as V  # noqa: PLC0415
        _V3 = V
    return _V3


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20000)


def classify(text: str) -> dict:
    V = _v3()
    A = V.A
    sents = []
    for s in A.split_sentences(text):
        cats = [V.sentence_category_v3(s, m, V.NODE, "v3b") for m in re.finditer(A.RAD_TERMS[V.NODE][0], s, re.I)]
        if cats:
            sents.append({"sentence": s.strip(), "categories": list(dict.fromkeys(cats))})
    cats = {c for x in sents for c in x["categories"]}
    if "EXPLICIT_POSITIVE" in cats:
        acute = True
    elif cats and cats <= {"EXPLICIT_NEGATIVE"}:
        acute = False
    else:
        acute = None                                   # 만성·지속만, 또는 언급 없음 → 급성 여부 판단 안 함
    value, basis = None, None
    if acute is True:
        pos = " ".join(x["sentence"] for x in sents if "EXPLICIT_POSITIVE" in x["categories"])
        if PROX.search(pos):
            value, basis = "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT", f"위치 단어 '{PROX.search(pos).group(1)}'"
        elif SUBSEG.search(pos):
            value, basis = "ISOLATED_SUBSEGMENTAL_DEFECT", "위치 단어 'subsegmental'만"
        else:
            basis = "양성이나 혈전 위치 단어 없음 — 범주는 의사가 고름"
    elif acute is False:
        if NONDX.search(text):
            value, basis = "NON_DIAGNOSTIC", f"검사 질 단어 '{NONDX.search(text).group(1)}'"
        else:
            value, basis = "NORMAL", "급성 PE 명시 음성"
    return {"engine": "EXP-02 v3b(문장 분류) + 위치 단어(미검증)", "acute_pe": acute, "sentences": sents,
            "proposed": {"code": "OBS:CTPA_RESULT", "value": value, "basis": basis} if value else None,
            "note": "제안입니다. 의사가 확인해 관찰에 추가해야 진단 검토에 쓰입니다. 영문 판독문 기준."}


@router.post("/v1/integration/report/ctpa")
def ctpa_report(body: ReportIn) -> dict:
    return classify(body.text)
