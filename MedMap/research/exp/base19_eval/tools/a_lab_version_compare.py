"""검사 통계 v2(공백·부등호 점값 결함 포함) ↔ v3(정성 상태 세분·부등호 구간·취소·시점 잔류 환자) 처리 전후 비교(보고 JSON 숫자만, 79회차 2차 지시 4항).
처리 가능 = 수치 정상/이상 판정 + 정성 해석 상태(양성·음성·검출·미검출·정상·비정상). '용어를 찾음' ≠ '임상적으로 올바른 해석'(검증 아님)."""
import json
from pathlib import Path
D = Path(__file__).resolve().parents[1] / "outputs" / "s3_lab_full"
INTERP4 = ("ABNORMAL_HIGH", "ABNORMAL_LOW", "ABNORMAL", "NORMAL")
Q = ("QPOS", "QNEG", "QDET", "QNOTDET", "QNORMAL", "QABNORMAL")
out = {}
for c in ("MIMIC4_INPT_T06", "MIMIC4_INPT_T24", "MIMIC4_INPT_T48", "MIMIC4_INPT_EDOUT", "MCMED_ED_A2H", "MCMED_ED_A4H", "MCMED_ED_DISPO"):
    r = {}
    for tag, f in (("v2_blankbug", D / "stopped_blankbug" / f"lablik_v2_{c}.json"), ("v2", D / f"lablik_v2_{c}.json"), ("v3", D / f"lablik_v3_{c}.json")):
        if not f.exists():
            continue
        j = json.loads(f.read_text())
        vs = j.get("visit_group_states", {})
        avail = sum(n for k, n in vs.items() if k not in ("ORDERED", "CANCELLED"))
        proc = sum(vs.get(k, 0) for k in INTERP4 + Q)
        r[tag] = {"visits": j.get("visits"), "visit_test_pairs_available": avail, "processable_rate": round(proc / avail, 4) if avail else None,
                  "unknown_rate": round(vs.get("UNKNOWN", 0) / avail, 4) if avail else None, "ordered_pending": vs.get("ORDERED"), "cancelled": vs.get("CANCELLED"),
                  "states": vs, "lab_groups_with_estimable_row": j.get("lab_groups_with_estimable_row"),
                  "excluded_not_present_at_tau": j.get("visits_discharged_before_tau_excluded", j.get("visits_left_ed_before_tau_excluded")),
                  "text_states": {k: v for k, v in j.get("reasons", {}).items() if k.startswith(("text_state:", "not_result:"))}}
    out[c] = r
(D / "lab_version_compare.json").write_text(json.dumps(out, indent=1))
