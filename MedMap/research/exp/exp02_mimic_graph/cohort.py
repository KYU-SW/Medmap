"""4질환 코호트 정의(사전 고정, 2026-10-30 — 결과 보기 전).

ED 퇴실 진단(mimic-iv-ed diagnosis.csv)은 퇴실 시 코딩된 사후 정보다.
  - 사용처: 사례 선택(코호트)과 참고 표시만.
  - 금지: 모델 입력, 시점별 근거, working diagnosis 대체, 오진 정답.
코드는 점 없는 형식(MIMIC 저장 형식). 접두어 일치.
"""
from __future__ import annotations

DISEASE_ICD = {
    "DX:Pulmonary embolism": {"icd10": ["I26"], "icd9": ["4151"]},
    "DX:Pericarditis": {"icd10": ["I30", "I310", "I311", "I32"], "icd9": ["420", "4231", "4232"]},
    "DX:Myocarditis": {"icd10": ["I40", "I41", "I514"], "icd9": ["422", "4290"]},
    "DX:Tuberculosis": {"icd10": ["A15", "A16", "A17", "A18", "A19"],
                        "icd9": ["010", "011", "012", "013", "014", "015", "016", "017", "018"]},
}


def match_disease(code, version) -> str | None:
    if code is None or (isinstance(code, float)):
        return None
    c = str(code).strip().upper().replace(".", "")
    key = "icd10" if int(version) == 10 else "icd9"
    hits = [d for d, v in DISEASE_ICD.items() if any(c.startswith(p) for p in v[key])]
    if len(hits) > 1:
        raise ValueError(f"ICD {c} matches several diseases {hits}")
    return hits[0] if hits else None
