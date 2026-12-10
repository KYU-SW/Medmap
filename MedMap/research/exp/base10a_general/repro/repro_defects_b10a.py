"""BASE-09 핵심 결함 재현(GPT 검토 지적 9건). 사용: python -I repro_defects_b10a.py <서비스 폴더(base09_general|base10a_general)> → JSON 출력.
기대(올바른 동작)는 지침·설계 원칙에서 미리 정함(구현 출력 복사 아님):
  D1 음수 FEV1/FVC → COPD 기준 충족 아님(입력 값 오류 — 판단 보류)
  D2 음수 악화 기간 → COPD 악화 기준 충족 아님
  D3 30일 전 트로포닌 상승 → 현재 심근경색 근거로 쓰지 않음
  D4 반복 측정 없이(트로포닌 1회) 상승·하강 판정 입력만 → 상승·하강 인정 안 함
  D5 같은 채취 시각에 서로 다른 A1C(5.0·7.0) → 입력 순서와 무관하게 같은 판정, 충돌은 보류
  D6 지원 수준이 지식 파일 선언(target_level)이 아니라 실행 결과에서 나와야 함
  D7 질환별 감별 관계 0개인 질환이 없어야 함(근거 있는 관계 또는 근거 있는 N/A)
  D8 신규 질환 추가 정보가 단순 목록이 아니라 판단 변화 평가·순위를 가져야 함
  D9 AKI·CKD 검토에도 공통 소견 분석 출력(combination_view)이 있어야 함"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import b09paths  # noqa: E402,F401
import cases_b09 as CB  # noqa: E402
import registry_b09 as R  # noqa: E402
import service_b09 as S  # noqa: E402

o, lab, OLD, D1, D1A = CB.o, CB.lab, CB.OLD, CB.D1, CB.D1A


def ex(req, label=None):
    r = S.review(copy.deepcopy(req))
    b = r["reviews"][0] if label is None else next(x for x in r["reviews"] if x["label"] == label)
    return r, b


out = {"service_dir": ROOT.name, "defects": {}}
r, b = ex(CB.req("COPD", obs=[o("OBS:SPIRO_POSTBD_FEV1_FVC", -0.5, at=OLD), o("MM:CC_DYSPNEA")]))
out["defects"]["D1_NEGATIVE_FEV1_FVC"] = {"existence": b["existence"]["status"], "bad": b["existence"]["status"].startswith("CRITERIA_MET")}
r, b = ex(CB.req("COPD 급성 악화", obs=[o("MM:HX_COPD_DIAGNOSED", at=OLD), o("MM:DYSPNEA_WORSENING"), o("OBS:SYMPTOM_WORSENING_DAYS", -3)]))
out["defects"]["D2_NEGATIVE_DAYS"] = {"existence": b["existence"]["status"], "bad": b["existence"]["status"].startswith("CRITERIA_MET")}
old1, old1a, old2, old2a = "2150-02-08T05:00:00+00:00", "2150-02-08T05:40:00+00:00", "2150-02-08T09:00:00+00:00", "2150-02-08T09:40:00+00:00"
r, b = ex(CB.req("급성 심근경색", labs=[lab("TNI", 120, "ng/L", old1, old1a, ref=[0, 26], method="hs-cTnI"), lab("TNI", 300, "ng/L", old2, old2a, ref=[0, 26], method="hs-cTnI")],
                 obs=[o("OBS:CTN_RISE_FALL"), o("MM:ISCHAEMIC_SYMPTOMS")]))
out["defects"]["D3_OLD_TROPONIN"] = {"existence": b["existence"]["status"], "bad": b["existence"]["status"].startswith("CRITERIA_MET")}
r, b = ex(CB.req("급성 심근경색", labs=[lab("TNI", 300, "ng/L", ref=[0, 26], method="hs-cTnI")], obs=[o("OBS:CTN_RISE_FALL"), o("MM:ISCHAEMIC_SYMPTOMS")]))
out["defects"]["D4_RISE_FALL_SINGLE_VALUE"] = {"existence": b["existence"]["status"], "bad": b["existence"]["status"].startswith("CRITERIA_MET")}
A = [lab("HBA1C", 5.0, "%", D1, D1A), lab("HBA1C", 7.0, "%", D1, D1A), lab("FPG", 140, "mg/dL", D1, D1A)]
r1, b1 = ex(CB.req("제2형 당뇨병", labs=A))
r2, b2 = ex(CB.req("제2형 당뇨병", labs=[A[1], A[0], A[2]]))
out["defects"]["D5_SAME_TIME_CONFLICT"] = {"order1": b1["existence"]["status"], "order2": b2["existence"]["status"],
                                           "bad": b1["existence"]["status"] != b2["existence"]["status"] or b1["existence"]["status"].startswith("CRITERIA_MET")}
sup = S.support_table()
declared = {p["disease"]: p["target_level"] for p in R.packs()}
out["defects"]["D6_LEVEL_FROM_DECLARATION"] = {"support_equals_declared": all(sup[k]["level"] == v for k, v in declared.items()),
                                              "level_basis": sorted({str(v.get("level_basis", "target_level(선언)")) for v in sup.values()}),
                                              "levels": {k: v["level"] for k, v in sup.items()},
                                              "bad": any(str(v.get("level_basis", "")).startswith(("target_level", "")) and not str(v.get("level_basis", "")).startswith("실행 결과(") for k, v in sup.items() if v["level"] != "L0")}
zero = [p["disease"] for p in R.packs() if not (p.get("differential") or p.get("differential_gap"))]
out["defects"]["D7_MISSING_DIFFERENTIAL"] = {"packs_without_differential_or_na": zero, "bad": bool(zero)}
r, b = ex(CB.CASES["PE-Q"])
need = (b.get("info_needs") or {}).get("criteria", [])
out["defects"]["D8_INFO_LIST_ONLY"] = {"has_rank_and_change": bool(need) and all("judgment_change" in x and "rank" in x for x in need),
                                      "bad": not (bool(need) and all("judgment_change" in x and "rank" in x for x in need))}
r, b = ex({"patient_id": "A", "as_of": CB.T, "labs": [lab("SCR", 1.0, "mg/dL", "2150-03-09T04:00:00+00:00", "2150-03-09T05:00:00+00:00"), lab("SCR", 1.6, "mg/dL")],
           "working_diagnoses": [{"label": "급성 신손상", "entered_at": CB.W}]})
out["defects"]["D9_AKI_NO_COMBINATION_VIEW"] = {"has": bool(b.get("combination_view")), "bad": not b.get("combination_view")}
out["n_bad"] = sum(v["bad"] for v in out["defects"].values())
print(json.dumps(out, ensure_ascii=False, indent=1))
