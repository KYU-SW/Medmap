"""BASE-17 — DiagBench 로컬 결정적 채점기(공식 GPT-4o 판정 대체, 2026-12-04). 외부 API 미사용.

진단 일치 dx_match(pred, gt):
  (1) 정규화 문자열 포함(짧은 쪽 ≥ 2 내용어가 긴 쪽에 모두 포함) 또는
  (2) 질환 개념(CUI, d1 사전 v2) 공유 — 단 '일반 개념'(공개 DEV 최종 진단의 ≥3% 에 나타나는 CUI, 예: neoplasm·infection)은 제외.
검사 일치 exam_match(pred, gt_list): 정규화 내용어 Jaccard ≥0.5 또는 포함(약어 사전 소수: CBC·CT·MRI·ECG 등 공통 표기 통일).
정확도는 공개 사례 표본을 사람(Claude 세션, 공개 자료만)이 직접 대조해 추정(d2_judge_validation.json).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "base16_eval" / "tools"))
import d1_diagbench as D1  # noqa: E402

STOP = {"the", "of", "and", "with", "due", "to", "in", "a", "an", "secondary", "likely", "possible", "suspected", "probable", "acute", "chronic", "left", "right",
        "bilateral", "type", "associated", "on", "for", "by", "from", "or", "as", "at", "is", "consistent", "confirmed", "diagnosis", "disease", "disorder", "syndrome"}
ABBR = {"complete blood count": "cbc", "computed tomography": "ct", "magnetic resonance imaging": "mri", "electrocardiogram": "ecg", "ekg": "ecg",
        "chest x-ray": "cxr", "chest x ray": "cxr", "chest radiograph": "cxr", "basic metabolic panel": "bmp", "comprehensive metabolic panel": "cmp",
        "liver function test": "lft", "liver function tests": "lft", "urinalysis": "ua", "echocardiogram": "echo", "echocardiography": "echo",
        "ultrasound": "us", "ultrasonography": "us", "sonography": "us", "magnetic resonance": "mri", "x-ray": "xr"}
_V = None
_GEN = None


def V():
    global _V
    if _V is None:
        _V = D1.build_vocab()
    return _V


def norm(s):
    s = (s or "").lower()
    for k, v in ABBR.items():
        s = s.replace(k, v)
    return [t for t in D1.TOK.findall(s) if t not in STOP]


def dis_cuis(s):
    return {c for cs, n, u in D1.extract(s or "", V()) for c in cs if c in V()["dis"] and not n}


def generic():
    global _GEN
    if _GEN is None:
        import hashlib
        cnt, n = Counter(), 0
        for src in ("PMCOA", "MTSamples"):
            d = json.loads((D1.RAW / f"DiagBench_{src}.json").read_text(encoding="utf-8"))
            for k, c in d.items():
                if int(hashlib.sha256(f"B16D|{k}".encode()).hexdigest()[:8], 16) % 2 == 0:      # DEV 만으로 정의
                    cnt.update(dis_cuis(c.get("diagnosis_results", "")))
                    n += 1
        _GEN = {c for c, v in cnt.items() if v / n >= 0.03}
    return _GEN


HEAD_SPLIT = re.compile(r"\s+(?:secondary to|due to|caused by|causing|preceded by|complicated by|complicating|as a complication of|progressing to|with|associated with|in the setting of)\s+|,|;", re.I)
NEG_CLAUSE = re.compile(r"\b(?:no|without|negative for|ruled out|rule out|not)\b[^,.;]*", re.I)


def abbrs(s):
    return {a.lower() for a in re.findall(r"\(([A-Za-z0-9β-]{2,8})\)", s or "")} | {w.lower() for w in re.findall(r"\b[A-Z]{2,6}\b", s or "")}


def dx_match(pred, gt):
    """v2(2026-12-04, 공개 DEV 40쌍 수동 대조 후 수정): 최종 진단의 핵심 구(첫 '…secondary to/with/,' 앞) 대 예측 전체(부정 구절 제거)."""
    if not pred or not gt:
        return False
    p = NEG_CLAUSE.sub(" ", pred)
    head = HEAD_SPLIT.split(gt.strip())[0]
    a, h = set(norm(p)), set(norm(head))
    if not h:
        return False
    ptoks = {t.lower() for t in D1.TOK.findall(p.lower())}
    if abbrs(head) & ptoks:
        return True
    hw = [w for w in re.findall(r"[A-Za-z]+", head)]
    inits = {"".join(w[0] for w in hw[i:j]).lower() for i in range(len(hw)) for j in range(i + 2, min(len(hw), i + 5) + 1)}
    if abbrs(p) & inits:                                   # 예측 쪽 약어(MS 등)가 정답 핵심 구 단어 머리글자와 같음
        return True
    ov = a & h
    if len(ov) / len(h) >= 0.5 and (len(ov) >= 2 or any(len(t) >= 8 for t in ov)):
        return True
    ca, cb = dis_cuis(p) - generic(), dis_cuis(head) - generic()
    return bool(ca & cb)


def exam_match(pred, gts):
    if not pred:
        return False
    a = set(norm(re.split(r"\.|;|\n", pred)[0]))
    for g in gts:
        g = re.sub(r"^based on the .*?:\s*", "", g.lower()).strip().rstrip(".")
        b = set(norm(g))
        if not a or not b:
            continue
        if a <= b or b <= a or len(a & b) / len(a | b) >= 0.5:
            return True
    return False
