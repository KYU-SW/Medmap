"""BASE-09 §8 기본 성능 비교(개발 합성 과제 — 임상 성능 아님). 결과: outputs/compare_b09.json.

과제 = tests/cases_b09.py 사례(G-UNSUP·G-MULTI 포함), 기준 라벨 = tests/expected_b09.yaml(개발자가 지침에서 손 계산 — 같은 개발자가 지식 묶음도 작성했으므로
BASE-09 에 유리한 순환 위험이 있다. 독립 정답 아님 → 민감도·특이도를 내지 않고 '기준 적용 일치도(개발)'로만 보고).
비교 대상:
  M_DDX  기존 DDXPlus 49질환 모델 — 입력 체계(DDXPlus 증거 코드·합성 환자 질문)가 달라 같은 입력 실행 불가 → 지원 범위·출력 형식만 비교(실행 안 함, 수치 없음)
  M_FLAT 질병별 단순 진료지침 기준(이 파일 안 독립 구현, 엔진 미사용): 같은 출처의 진단 기준을 요청 원자료에 바로 적용, 자료 없음 = 미충족(닫힌 세계), 판단 보류·근거 추적·추가 정보 없음
  M_B08  기존 MedMap(BASE-08 서비스, 질병별 독립 규칙 — AKI·CKD 만)
  M_B09  이번 범용 MedMap(BASE-09 서비스)
지표: 지원 범위(가설 질환을 평가할 수 있는 사례 비율) · 존재 범주 일치(5범주: 충족/관측 미충족/일부 미충족·나머지 미확인/정보 부족/지침 기각) · 충족 여부 일치(2범주)
      · 판단 보류율 · 근거 추적(충족 판정 중 원본 사건 연결 비율) · 추가 정보 제시(정보 필요 사례 중 해당 항목 제시)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import b09paths  # noqa: E402,F401
import cases_b09 as CB  # noqa: E402
import service_b08 as S8  # noqa: E402
import service_b09 as S9  # noqa: E402

EXP = yaml.safe_load((HERE / "tests" / "expected_b09.yaml").read_text(encoding="utf-8"))["cases"]
CAT5 = ("CRITERIA_MET", "CRITERIA_NOT_MET", "OBSERVED_CRITERIA_NOT_MET", "INSUFFICIENT_DATA", "GUIDELINE_REJECTION")


def cat5(s):
    for c in CAT5:
        if str(s).startswith(c):
            return c
    if str(s).startswith("CHRONICITY_CRITERIA_MET"):
        return "CRITERIA_MET"
    return "NOT_EVALUABLE"


# ── M_FLAT: 단순 지침 기준(닫힌 세계) ──
def _obs(req, code):
    xs = [o for o in req.get("observations") or [] if o["code"] == code and o["at"] <= req["as_of"]]
    return xs[-1] if xs else None


def _present(req, code):
    o = _obs(req, code)
    return bool(o and o.get("status", "PRESENT") == "PRESENT")


def _val(req, code):
    o = _obs(req, code)
    return o.get("value") if o else None


def _labs(req, test):
    return [x for x in req.get("labs") or [] if x["test"] == test and x["collected_at"] <= req["as_of"]]   # 단순 규칙: 가용 시각 개념 없음(채취 시각만)


def flat(label, req):
    L = label.strip().lower()
    if L == "copd":
        v = _val(req, "OBS:SPIRO_POSTBD_FEV1_FVC")
        return v is not None and v < 0.7
    if L == "copd 급성 악화":
        d = _val(req, "OBS:SYMPTOM_WORSENING_DAYS")
        return _present(req, "MM:HX_COPD_DIAGNOSED") and (_present(req, "MM:DYSPNEA_WORSENING") or _present(req, "MM:COUGH_SPUTUM_INCREASE")) and d is not None and d <= 14
    if L == "폐색전증":
        return (_val(req, "OBS:CTPA_RESULT") == "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT" and _val(req, "OBS:PE_CLINICAL_PROBABILITY") in ("INTERMEDIATE", "HIGH")) or \
            _val(req, "OBS:VQ_SCAN_RESULT") == "HIGH_PROBABILITY"
    if L == "제2형 당뇨병":
        ab = [x for x in _labs(req, "HBA1C") if x["value"] >= 6.5] + [x for x in _labs(req, "FPG") if x["value"] >= 126] + [x for x in _labs(req, "OGTT2H") if x["value"] >= 200]
        rnd = any(x["value"] >= 200 for x in _labs(req, "GLU")) and _present(req, "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS")
        return len(ab) >= 2 or rnd
    if L == "심부전":
        lv = _val(req, "OBS:LVEF")
        np_ = any(x.get("ref") and x["value"] > x["ref"][1] for x in _labs(req, "BNP") + _labs(req, "NTPROBNP"))
        return _present(req, "MM:HF_SYMPTOMS_SIGNS_DOCUMENTED") and ((lv is not None and lv < 50) or _present(req, "MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED")) and \
            (np_ or _present(req, "MM:OBJECTIVE_CONGESTION"))
    if L == "폐렴":
        return _present(req, "MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED") and _val(req, "OBS:CHEST_IMAGING_PNEUMONIA") == "NEW_INFILTRATE"
    if L in ("철결핍", "철결핍성 빈혈"):
        f = _labs(req, "FERRITIN")
        idf = bool(f) and (f[-1]["value"] < f[-1]["ref"][0] or (f[-1]["value"] < 70 and _present(req, "MM:INFECTION_OR_INFLAMMATION_DOCUMENTED")))
        if L == "철결핍":
            return idf
        hb = _labs(req, "HB")
        return idf and bool(hb) and hb[-1]["value"] < hb[-1]["ref"][0]
    if L == "급성 심근경색":
        t = _labs(req, "TNI")
        isch = any(_present(req, c) for c in ("MM:ISCHAEMIC_SYMPTOMS", "MM:NEW_ISCHAEMIC_ECG_CHANGES", "MM:NEW_PATHOLOGICAL_Q_WAVES"))
        return any(x["value"] > x["ref"][1] for x in t) and _present(req, "OBS:CTN_RISE_FALL") and isch
    if L == "폐암":
        return str(_val(req, "OBS:LUNG_PATHOLOGY") or "").startswith(("NSCLC", "SCLC"))
    return None


def main():
    rows = []
    for cid, e in EXP.items():
        req = CB.CASES[cid]
        hyps = [e["hyp"]] if isinstance(e["hyp"], str) else e["hyp"]
        exp = e["expect"]
        o9 = S9.review(copy.deepcopy(req))
        try:
            o8 = S8.review(copy.deepcopy({k: v for k, v in req.items() if k != "observations"}))
        except Exception as ex:  # noqa: BLE001
            o8 = {"status": f"ERROR:{type(ex).__name__}", "reviews": []}
        for h in hyps:
            gold = (exp.get("multi") or {}).get(h) or exp.get("existence") or ("NOT_EVALUABLE" if exp.get("unsupported") else None)
            b9 = next((b for b in o9.get("reviews", []) if b["label"] == h), None)
            b8 = next((b for b in o8.get("reviews", []) if b["label"] == h), None)
            fl = flat(h, req)
            info_exp = exp.get("info_has") or []
            items9 = " | ".join(i["item"] for k in ("criteria", "severity", "interpretation") for i in ((b9 or {}).get("info_needs") or {}).get(k, []))
            rows.append({
                "case": cid, "hypothesis": h, "gold": cat5(gold) if gold else None,
                "M_FLAT": None if fl is None else ("CRITERIA_MET" if fl else "CRITERIA_NOT_MET"),
                "M_B08": cat5(b8["existence"]["status"]) if b8 and b8.get("support_level") not in ("NOT_SUPPORTED",) else "NOT_EVALUABLE",
                "M_B09": cat5(b9["existence"]["status"]) if b9 and b9.get("support_level") != "NOT_SUPPORTED" else "NOT_EVALUABLE",
                "b09_trace": bool(b9 and b9["supporting"]) if b9 and cat5(b9["existence"]["status"]) == "CRITERIA_MET" else None,
                "b09_info_expected": bool(info_exp), "b09_info_given": all(s in items9 for s in info_exp) if info_exp else None})
    ev = [r for r in rows if r["gold"] != "NOT_EVALUABLE"]

    def summary(m):
        sup = [r for r in ev if r[m] not in (None, "NOT_EVALUABLE")]
        return {"n_tasks": len(ev), "supported": len(sup), "support_coverage": round(len(sup) / len(ev), 3),
                "agree_5cat_all": sum(r[m] == r["gold"] for r in ev), "agree_met_binary_all": sum((r[m] == "CRITERIA_MET") == (r["gold"] == "CRITERIA_MET") for r in ev if r[m] not in (None, "NOT_EVALUABLE")),
                "deferral_rate_supported": round(sum(r[m] in ("INSUFFICIENT_DATA", "OBSERVED_CRITERIA_NOT_MET") for r in sup) / len(sup), 3) if sup else None,
                "gold_deferral_tasks": sum(r["gold"] in ("INSUFFICIENT_DATA", "OBSERVED_CRITERIA_NOT_MET") for r in ev),
                "false_met_vs_gold": sum(r[m] == "CRITERIA_MET" and r["gold"] != "CRITERIA_MET" for r in ev),
                "rejection_detected": sum(r[m] == "GUIDELINE_REJECTION" for r in ev if r["gold"] == "GUIDELINE_REJECTION"), "rejection_tasks": sum(r["gold"] == "GUIDELINE_REJECTION" for r in ev)}
    out = {"note": "개발 합성 과제 — 기준 라벨은 같은 개발자가 지침에서 손 계산(독립 정답 아님, BASE-09 유리한 순환 위험). 임상 민감도·특이도 아님.",
           "M_DDX": {"run": False, "reason": "입력 체계 불일치 — DDXPlus 모델은 DDXPlus 증거 코드(합성 환자 질문 응답)만 입력, 검사 수치·영상·병리·시각 정보를 받지 않음. 진단 기준·근거 추적·판단 보류 출력 없음(질환 확률 순위)",
                     "condition_overlap_with_b09_targets": ["Acute COPD exacerbation / infection", "Pneumonia", "Possible NSTEMI / STEMI", "Pulmonary embolism", "Pulmonary neoplasm",
                                                            "(부분) Anemia", "(부분) Acute pulmonary edema"],
                     "not_in_ddxplus": ["AKI", "CKD", "COPD(안정)", "T2D", "철결핍"]},
           "M_FLAT": summary("M_FLAT"), "M_B08": summary("M_B08"), "M_B09": summary("M_B09"),
           "B09_traceability_met": {"met": sum(r["b09_trace"] is not None for r in ev), "with_source_events": sum(bool(r["b09_trace"]) for r in ev)},
           "B09_info_selection": {"tasks_expecting_info": sum(r["b09_info_expected"] for r in ev), "given": sum(bool(r["b09_info_given"]) for r in ev)},
           "rows": rows}
    (HERE / "outputs" / "compare_b09.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in ("M_FLAT", "M_B08", "M_B09"):
        print(k, out[k])
    print(out["B09_traceability_met"], out["B09_info_selection"])


if __name__ == "__main__":
    main()
