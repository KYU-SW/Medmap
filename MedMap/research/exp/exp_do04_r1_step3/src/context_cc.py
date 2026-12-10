"""주호소·증상 문맥 판정(FINAL PHASE A-D). 02A 문맥 추출기(exp_do02a_temporal_extraction/extractor.py)의 정규화·문장·절·문맥 함수를
수정 없이 재사용한다. 이 모듈이 더하는 것은 두 가지뿐:
  1) '아직 평가하지 않음'(evaluate for / assess for / work-up for …) 단서 — 02A 에는 없음(02A 는 PRESENT 로 읽음) → NOT_EVALUATED
  2) 02A 판정 → 엔진 사건 상태 대응표(아래 TO_EVENT). 정보 부족을 '없음'으로 바꾸지 않는다.
02A 상태: PRESENT / ABSENT / UNCERTAIN / HISTORICAL / NOT_PATIENT / CONDITIONAL (+ 이 모듈 NOT_EVALUATED).
알려진 한계(02A 문서 그대로): 긴 나열의 부정 범위, 이중 부정, 가족 주어 생략, 약어 오탐. 사람 검증 전 정확도 주장 금지.
"""
from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from types import SimpleNamespace

EXP = Path(__file__).resolve().parents[2]
D02A = EXP / "exp_do02a_temporal_extraction"
_NEED = (D02A, EXP / "exp_do02_common", EXP / "exp01b_graph_engine", EXP / "exp02_mimic_graph")


def _load_02a():
    for d in reversed(_NEED):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    for name in ("concepts", "time_policy"):            # 다른 폴더의 같은 이름 모듈이 먼저 적재돼 있으면 거부(조용한 오적재 방지)
        m = sys.modules.get(name)
        if m is not None and Path(getattr(m, "__file__", "")).resolve().parent != D02A:
            raise ImportError(f"모듈 이름 충돌: {name} = {m.__file__}")
    saved = sys.path[:]
    sys.path.insert(0, str(D02A))
    try:
        spec = importlib.util.spec_from_file_location("do02a_extractor", D02A / "extractor.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["do02a_extractor"] = mod             # dataclass 가 모듈을 sys.modules 에서 찾는다
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved
    for name in ("concepts", "time_policy"):
        if Path(sys.modules[name].__file__).resolve().parent != D02A:
            raise ImportError(f"02A 의존 모듈 오적재: {name}")
    return mod


X = _load_02a()
NOT_EVAL_PRE = re.compile(r"\b(?:evaluate|evaluation|eval|assess|assessment|work-?up|w/u|screen(?:ing)?)\s+(?:for|of)\b")
# 02A 판정 → (엔진 개념 접두어, 사건 상태). 접두어가 있으면 엔진 규칙이 쓰지 않는 보존 전용 개념.
TO_EVENT = {
    "PRESENT": ("", "PRESENT"),                   # 현재 증상 존재
    "ABSENT": ("", "ABSENT"),                     # 명시적 부정(문서에 '없음'이 적힘) — 정보 부족과 다름
    "UNCERTAIN": ("", "UNCERTAIN"),               # 의심·불확실(사실값 미확인)
    "HISTORICAL": ("HIST:", "PRESENT"),           # 과거 증상 — 현재 사실 아님, 보존만
    "NOT_PATIENT": ("CTX:NOT_PATIENT:", "PRESENT"),   # 가족력·타인
    "CONDITIONAL": ("CTX:CONDITIONAL:", "PRESENT"),   # 조건부·교육 문구
    "NOT_EVALUATED": ("CTX:NOT_EVALUATED:", "PRESENT"),  # 평가 요청(아직 평가하지 않음)
}


def assess(text: str, rx: re.Pattern, concept_key: str) -> list[dict]:
    """text 안의 rx 일치마다 02A 문맥 판정. 반환 [{span, surface, assertion, temporality, experiencer, cues}]."""
    if not text:
        return []
    norm = X.normalize(text)
    sents = X.sentences(norm)
    out = []
    for m in rx.finditer(norm):
        sent = next(((s, e) for s, e in sents if s <= m.start() < e), (0, len(norm)))
        mm = SimpleNamespace(start=m.start(), end=m.end())
        pre, post, _ = X._clause(norm, sent, mm)
        a, tmp, exp_, cues = X.context(pre, post, None, SimpleNamespace(key=concept_key))
        if a == "PRESENT" and NOT_EVAL_PRE.search(pre):
            a, cues = "NOT_EVALUATED", cues + ["NOT_YET_EVALUATED"]
        if a == "ABSENT":
            negs = list(X.NEG_PRE.finditer(X.PSEUDO_NEG.sub(" ", pre)))
            if negs and "," in pre[negs[-1].end():]:
                # 'no X, Y' — 주호소 나열에서 부정 범위가 Y 까지인지 불명(02A 알려진 한계). 거짓 '없음'을 막기 위해 불확실로 낮춘다.
                a, cues = "UNCERTAIN", cues + ["NEGATION_SCOPE_AMBIGUOUS_LIST"]
        out.append(dict(span=(m.start(), m.end()), surface=text[m.start():m.end()], assertion=a, temporality=tmp, experiencer=exp_, cues=cues))
    return out


def summarize(found: list[dict]) -> str | None:
    """한 문서에 같은 개념 언급이 여럿이면: 현재 존재가 하나라도 있으면 PRESENT, 아니면 명시 부정, 그다음 불확실 … (정보 손실 없이 전부 보존은 호출자 몫)."""
    order = ("PRESENT", "ABSENT", "UNCERTAIN", "NOT_EVALUATED", "HISTORICAL", "CONDITIONAL", "NOT_PATIENT")
    got = {f["assertion"] for f in found}
    for o in order:
        if o in got:
            return o
    return None
