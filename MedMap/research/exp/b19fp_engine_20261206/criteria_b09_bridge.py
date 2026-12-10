"""BASE-19 ↔ BASE-09/10B 질환별 진단 기준 연결(기존 service_b09.review 무수정 호출, 2026-12-04).

대응표(어댑터 — 판단 규칙 아님):
  질환: BASE-09 묶음 라벨(working_diagnoses 로 넣는 이름) ↔ 엔진 개념(영문 질환명 → 통합 사전 연결; 동의 개념 묶음으로 비교)
  관찰: 엔진 소견(영문 이름 → 통합 사전) → BASE-09 관찰 코드(단순 증상·병력 코드만; 범주형 관찰(CTPA 결과·임상 확률 등)은 대응 안 함 = '미확인'으로 남음)
  검사: 엔진 검사 그룹 이름 → BASE-09 검사 짧은 이름(SCR·HB·BNP·TNT …), 수치·단위 그대로. 시각이 없는 자료는 판단 시점 직전 가용으로 둔다(합성 시각 표시).
출력(엔진에 반영): 질환 개념별 {met: 충족 기준 수, not_met: 관찰로 미충족 확인된 기준, unconfirmed: 미확인 기준, contradicting: 반대 규칙, level: 지원 수준}
"""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
B10 = EXP / "base11_combo"   # 실행 디렉터리(BASE-11 → 동결 BASE-10B 호출)
T = "2150-03-10T10:00:00+00:00"
W = "2150-03-10T09:00:00+00:00"
C_AT = "2150-03-10T06:00:00+00:00"
A_AT = "2150-03-10T07:00:00+00:00"
PACK_EN = {"COPD": ["chronic obstructive pulmonary disease", "copd"], "COPD 급성 악화": ["acute exacerbation of chronic obstructive airways disease", "copd exacerbation"],
           "심부전": ["heart failure", "congestive heart failure"], "철결핍": ["iron deficiency"], "철결핍성 빈혈": ["iron deficiency anemia"],
           "폐암": ["malignant neoplasm of lung", "lung cancer"], "급성 심근경색": ["acute myocardial infarction", "myocardial infarction"],
           "폐색전증": ["pulmonary embolism"], "폐렴": ["pneumonia"], "제2형 당뇨병": ["type 2 diabetes mellitus", "non insulin dependent diabetes mellitus"]}
OBS_EN = {"MM:CC_DYSPNEA": ["dyspnea"], "MM:CC_CHEST_PAIN": ["chest pain"], "MM:CC_HEMOPTYSIS": ["hemoptysis"], "MM:CC_SYNCOPE": ["syncope"],
          "MM:CC_COUGH": ["cough"], "MM:WEIGHT_LOSS": ["weight loss"], "MM:HX_VTE": ["venous thromboembolism", "deep vein thrombosis", "pulmonary embolism"],
          "MM:HX_COPD_DIAGNOSED": ["chronic obstructive pulmonary disease"]}
HISTORY_OBS = {"MM:HX_VTE", "MM:HX_COPD_DIAGNOSED"}
LAB_EN = {"SCR": r"^creatinine", "HB": r"^h(?:a)?emoglobin$|^hgb$", "BNP": r"^bnp$|natriuretic peptide b|^brain natriuretic", "NTPROBNP": r"nt.?pro.?bnp",
          "TNT": r"troponin t", "TNI": r"troponin i", "CRP": r"c.?reactive|^crp$", "GLU": r"^glucose", "HBA1C": r"a1c|glycated", "FERRITIN": r"ferritin",
          "K": r"^potassium", "BUN": r"urea nitrogen|^bun$", "ALT": r"alanine amino|^alt"}


_PROC = {}


def _review(req):
    """별도 상주 프로세스(b09_worker.py)로 service_b09.review 호출 — 02A 추출기와 모듈 이름(_paths·contract 등) 충돌을 피함."""
    import json
    import subprocess
    p = _PROC.get("p")
    if p is None or p.poll() is not None:
        p = subprocess.Popen([sys.executable, str(HERE / "b09_worker.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, cwd=str(B10))
        _PROC["p"] = p
    p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
    p.stdin.flush()
    r = json.loads(p.stdout.readline())
    if not r.get("ok"):
        raise RuntimeError(r.get("error"))
    r["out"]["_concept_label"] = r.get("concept_label", {})
    return r["out"]


@lru_cache(maxsize=1)
def maps():
    sys.path.insert(0, str(HERE / "extract"))
    import extractor_b19 as X
    import knowledge_b19 as K
    lex, _ = X.lexicon()

    def cids(names):
        out = set()
        for n in names:
            for s in lex.get(" ".join(re.findall(r"[a-z0-9]+", n)), ()):
                out |= set(K.equiv(s[0]))
        return out
    pack = {lab: cids(en) for lab, en in PACK_EN.items()}
    obs = {code: cids(en) for code, en in OBS_EN.items()}
    return pack, obs


def pack_of(cid):
    import knowledge_b19 as K
    pk, _ = maps()
    e = set(K.equiv(cid))
    return [lab for lab, cs in pk.items() if cs & e]


def build_request(st, labels, sex=None, age=None):
    import knowledge_b19 as K
    sys.path.insert(0, str(HERE / "extract"))
    import labs_b19 as LB
    _, ob = maps()
    obs = []
    for code, cs in ob.items():
        if code in HISTORY_OBS:
            if any(set(K.equiv(h)) & cs for h in st["history"]):
                obs.append({"code": code, "status": "PRESENT", "at": "2149-06-01T00:00:00+00:00"})
            continue
        if any(set(K.equiv(f)) & cs for f in st["present_all"]):
            obs.append({"code": code, "status": "PRESENT", "at": A_AT})
        elif any(set(K.equiv(f)) & cs for f in st["absent"]):
            obs.append({"code": code, "status": "ABSENT", "at": A_AT})
    labs = []
    for lg, (state, val, unit, eid) in st["labs"].items():
        if val is None:
            continue
        nm = (LB.lab_name(lg) or "").lower()
        for short, rx in LAB_EN.items():
            if re.search(rx, nm):
                labs.append({"test": short, "value": val, "unit": unit, "collected_at": C_AT, "available_at": A_AT})
                break
    known = []
    pk, _ = maps()
    for h in st["history"]:   # 기록된 기존 질환 → BASE-11 known_conditions(기록된 확진만)
        for lab, cs in pk.items():
            if set(K.equiv(h)) & cs:
                known.append({"label": lab, "since": "2149-06-01T00:00:00+00:00"})
    return {"patient_id": "B19", "as_of": T, "demographics": {"age": age or 60, "sex": sex or "U"}, "labs": labs, "observations": obs,
            "working_diagnoses": [{"label": lab, "entered_at": W} for lab in labels], "known_conditions": known}


def assess(st, candidate_cids, sex=None, age=None):
    """후보 중 BASE-09 묶음이 있는 질환만 모아 1회 호출. 반환: {cid: {...}}, 호출 정보."""
    lab_of = {}
    for c in candidate_cids:
        for lab in pack_of(c):
            lab_of.setdefault(lab, []).append(c)
    if not lab_of:
        return {}, {"called": False, "n_packs": 0}
    req = build_request(st, list(lab_of), sex, age)
    try:
        out = _review(req)
    except Exception as e:  # noqa: BLE001 — 실패를 숨기지 않고 호출 정보에 기록
        return {}, {"called": True, "error": f"{type(e).__name__}: {str(e)[:120]}", "n_packs": len(lab_of)}
    res = {}
    for rv in out.get("reviews", []):
        lab = rv.get("label")
        for c in lab_of.get(lab, []):
            cert = rv.get("certainty") or {}
            res[c] = {"pack": lab, "met": len(cert.get("criteria_met") or []), "not_met": len(cert.get("criteria_not_met_observed") or []),
                      "unconfirmed": cert.get("criteria_unconfirmed") or [], "contradicting": len(rv.get("contradicting") or []) + len(rv.get("contradicting_rules") or []),
                      "existence": rv.get("existence"), "level": rv.get("support_level"),
                      # BASE-05 검토층 분류(service_b09 → engine_b06 → engine_b05): A 지지 · B 양립 · C 약화 · D 모순 · E 미설명
                      "b05": {k: len(rv.get(k) or []) for k in ("supporting", "compatible", "weakening", "contradicting", "unexplained")}}
    c2l = out.get("_concept_label", {})
    combo = out.get("combo_review") or {}
    res["_combo"] = [{"label": c2l.get(x.get("concept"), x.get("concept")), "tier": x.get("tier")} for x in (combo.get("candidates") or [])]
    sus = ((out.get("suspicion_review") or {}).get("candidates")) or []
    res["_combo_hypotheses"] = combo.get("hypotheses") or []
    res["_suspicion"] = [{"label": c2l.get(x.get("concept"), x.get("concept")), "state": x.get("state") or x.get("tier")} for x in sus if isinstance(x, dict)]
    return res, {"called": True, "service": "BASE-11 service_b11.review", "n_packs": len(lab_of), "n_obs": len(req["observations"]), "n_labs": len(req["labs"]),
                 "n_known": len(req["known_conditions"]), "n_reviews": len(out.get("reviews", [])), "n_combo": len(res["_combo"]), "n_suspicion": len(res["_suspicion"]),
                 "n_combo_hypotheses": len(res["_combo_hypotheses"])}
