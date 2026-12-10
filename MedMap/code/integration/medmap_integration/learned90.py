"""판단 검증 학습판(90회차) 실행 — 판단 검증 결과(jv 코어)에 학습 모델의 재검토 위험도·대안 질환·확인할 검사를 덧붙인다.
모델 파일(MIMIC-IV 로 학습, PhysioNet 자격 약정상 공개 안 함)은 환경변수 MEDMAP_LEARNED90 경로에서 읽는다. 없으면 아무것도 붙이지 않는다.
학습·평가 코드: MedMap/research/exp/jv90_20261210/tools/(export_learned90.py·final90.py). 특징 규칙은 학습 때와 같다(featurize·mm_feats 복제)."""
import logging
import os
import pickle
import threading
from pathlib import Path

LOG = logging.getLogger("medmap.learned90")
_LOCK = threading.Lock()
_ART = {"path": None, "art": None}
CONCERN_STAGE = {"INSUFFICIENT", "CONTRADICTED", "SUFFICIENT_WITH_CONFLICT"}
STAGES = ["SUFFICIENT", "INSUFFICIENT", "CONTRADICTED", "SUFFICIENT_WITH_CONFLICT", "UNDETERMINABLE"]
CRIT = ["MET", "NOT_MET", "UNDETERMINED"]
DZ_KO = {"MM:PNEUMONIA": "폐렴", "MM:HEART_FAILURE": "심부전", "MM:MYOCARDIAL_INFARCTION": "심근경색", "MM:COPD_EXACERBATION": "COPD 급성 악화", "MM:PE": "폐색전증"}
TEST_KO = {"NTPROBNP": "NT-proBNP", "TROPONIN_T_HS": "트로포닌 T", "LACTATE": "젖산", "PCO2": "동맥혈 가스(PCO2)", "PO2": "동맥혈 가스(PO2)", "CK": "CK", "DDIMER": "D-dimer"}


def _load():
    path = os.environ.get("MEDMAP_LEARNED90")
    if not path or not Path(path).is_file():
        return None
    with _LOCK:
        if _ART["path"] != path:
            _ART["art"] = pickle.loads(Path(path).read_bytes())
            _ART["path"] = path
        return _ART["art"]


def code_of(o):
    return o.get("b09_code") or o.get("b09_test") or o.get("finding_code") or o.get("vital") or o.get("disease_code") or "?"


def featurize_case(case, str_fields):
    """학습 때(same_budget90.featurize_case)와 같은 규칙."""
    num, cat, v2 = {}, set(), {}
    for o in case.get("observations") or []:
        c = code_of(o)
        cat.add(f"{c}|present")
        v = o.get("value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            num.setdefault(c, []).append(float(v))
        if isinstance(o.get("value2"), (int, float)):
            v2[c] = float(o["value2"])
        for fld in str_fields:
            x = o.get(fld)
            if isinstance(x, str) and x:
                cat.add(f"{c}|{fld}={x}")
    f = {}
    for c, xs in num.items():
        f[f"{c}|last"], f[f"{c}|max"], f[f"{c}|min"] = xs[-1], max(xs), min(xs)
    for c, x in v2.items():
        f[f"{c}|v2_last"] = x
    for k in cat:
        f[k] = 1.0
    # 발화·화면 입력의 정성 판정(예: OBS:DDIMER_INTERPRETATION = POSITIVE) → 학습 자료의 같은 검사 표현(검사 있음 + 비정상 표시)
    for o in case.get("observations") or []:
        c = str(o.get("b09_code") or "")
        if c.startswith("OBS:") and c.endswith("_INTERPRETATION"):
            t = c[4:-len("_INTERPRETATION")]
            f[f"{t}|present"] = 1.0
            if str(o.get("value") or "").upper() in ("POSITIVE", "ABNORMAL", "HIGH"):
                f[f"{t}|lab_flag=abnormal"] = 1.0
    return f


def summarize(r):
    """jv 코어 결과 → 학습 때 쓴 판정 요약(run_real87.summarize 와 같은 칸)."""
    run, ax, plan = r.get("run") or {}, r.get("axes") or {}, r.get("plan") or {}
    st, sup = ax.get("STAGE") or {}, ax.get("SUPPORT") or {}
    return {"stage": st.get("verdict"), "criteria_state": st.get("criteria_state"), "refuting": bool(sup.get("refuting_present")),
            "alts": [a.get("disease") for a in (run.get("alternatives") or [])], "comorb": [a.get("disease") for a in (run.get("comorbidity") or [])],
            "n_questions": len(plan.get("questions") or []), "n_tests": len(plan.get("tests") or [])}


def concern(m):
    return (m.get("stage") in CONCERN_STAGE) or bool(m.get("refuting")) or m.get("criteria_state") == "NOT_MET"


def mm_feats(m, dzs):
    f = {f"mm|stage={s}": 1.0 if m.get("stage") == s else 0.0 for s in STAGES}
    f.update({f"mm|crit={c}": 1.0 if m.get("criteria_state") == c else 0.0 for c in CRIT})
    f["mm|refuting"] = 1.0 if m.get("refuting") else 0.0
    f["mm|concern"] = 1.0 if concern(m) else 0.0
    f["mm|n_alts"], f["mm|n_comorb"] = float(len(m.get("alts") or [])), float(len(m.get("comorb") or []))
    f["mm|n_questions"], f["mm|n_tests"] = float(m.get("n_questions") or 0), float(m.get("n_tests") or 0)
    lst = set((m.get("alts") or []) + (m.get("comorb") or []))
    f.update({f"mmalt|{X}": 1.0 if X in lst else 0.0 for X in dzs})
    return f


def _vec(P, f, e, dz):
    import numpy as np
    x = []
    for k in P["keys"]:
        if k in P["med"]:
            x += [f.get(k, P["med"][k]), 0.0 if k in f else 1.0]
        else:
            x.append(f.get(k, 0.0))
    x += [e.get(k, 0.0) for k in P["ekeys"]]
    if P["add_dz"]:
        x += [1.0 if dz == d else 0.0 for d in P["dzs"]]
    return (np.array(x) - P["mu"]) / P["sd"]


def judgment_disease(result):
    for c in result.get("claims") or []:
        d = str(c.get("disease", ""))
        if d.startswith("MM:"):
            return d
    return None


def attach(case, result, art=None):
    """결과 dict(화면 표시용) 또는 {}(모델 없음·대상 질환 아님·실패). 판정 결과는 바꾸지 않는다."""
    try:
        art = art or _load()
        if not art or not case or not result:
            return {}
        import numpy as np
        dz = judgment_disease(result)
        if dz not in art["dzs"]:
            return {"applicable": False, "reason": "학습판 대상 질환(폐렴·심부전·심근경색·COPD 급성 악화·폐색전증)이 아닌 판단"}
        f = featurize_case(case, art["str_fields"])
        m = summarize(result)
        e1 = mm_feats(m, art["dzs"])
        P1, j1 = art["J1"]["params"], art["J1"]["model"]
        p0 = float(j1.predict_proba(_vec(P1, f, e1, dz)[None])[0, 1])
        ds = art["dev_scores_sorted"]
        pct = float(np.searchsorted(ds, p0) / len(ds))
        # 대안 질환(환자 자료만 본 모델 — 의사 판단 질환 제외)
        P0 = art["J0s"]["params"]
        x0 = _vec(P0, f, {}, dz)[None]
        alts = sorted(((X, float(mod.predict_proba(x0)[0, 1])) for X, mod in art["J0s"]["models"].items() if X != dz), key=lambda t: -t[1])
        # 확인할 검사(근시적 정보가치): 아직 결과 없는 후보 검사마다 흔한 값 5개를 넣어 본 위험도 변화 평균
        tests = []
        for c in art["voi"]["cand"]:
            if f"{c}|last" in f or f"{c}|present" in f:   # 숫자든 '양성' 같은 정성 결과든 이미 있으면 추천 안 함
                continue
            if c == "DDIMER" and "OBS:CTPA_RESULT|present" in f:   # 지침(ESC): D-dimer 는 CT 혈관조영 전 가능성 낮음·중간에서 거르는 검사 — 영상 결과가 있으면 추천 안 함
                continue
            q = art["voi"]["quantiles"].get(f"{dz}|{c}") or []
            if not q or any(v != v for v in q):
                continue
            ch = []
            for v in q:
                g = dict(f)
                g[f"{c}|last"] = g[f"{c}|max"] = g[f"{c}|min"] = float(v)
                g[f"{c}|present"] = 1.0
                ch.append(abs(float(j1.predict_proba(_vec(P1, g, e1, dz)[None])[0, 1]) - p0))
            tests.append({"test": c, "label_ko": TEST_KO.get(c, c), "expected_change": round(sum(ch) / len(ch), 3)})
        tests.sort(key=lambda t: -t["expected_change"])
        used = sum(1 for k in P1["keys"] if k in f)
        return {"applicable": True, "version": art.get("version"), "judgment": dz, "judgment_ko": DZ_KO.get(dz, dz),
                "risk": round(p0, 3), "percentile": round(pct, 3), "alert": p0 >= art["alert_threshold"],
                "alert_threshold": round(float(art["alert_threshold"]), 3), "alert_rate": round(float(art["alert_rate"]), 3),
                "alternatives": [{"disease": X, "label_ko": DZ_KO.get(X, X), "prob": round(p, 3)} for X, p in alts[:3]],
                "tests": tests[:3], "medmap_concern": concern(m), "inputs_used": used, "inputs_known": len(P1["keys"]),
                "trained_on": art.get("trained_on"), "n_train": art.get("n_train")}
    except Exception as e:  # noqa: BLE001 — 부가 표시 실패는 판정에 영향 없음(유형만 기록)
        LOG.warning("learned90_attach_failed type=%s", type(e).__name__)
        return {}
