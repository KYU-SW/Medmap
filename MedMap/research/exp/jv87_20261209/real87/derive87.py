"""87회차 사후 추가(평가 1차 실행 뒤 작성 — 결과 보고에서 '사후' 로 분리): 기록 자료로 만들 수 있는 기준 관찰 2개. 출처 = 로컬 지침 원문.

1) OBS:PE_CLINICAL_PROBABILITY — 간이 Geneva 점수(ESC PE 2019 Table 5, sources_local/ESC_PE2019.txt 1323–1380행).
   항목(각 1점, 심박수 75–94 = 1·≥95 = 2): 이전 PE/DVT · 심박수 · 1개월 이내 수술 또는 골절 · 객혈 · 활동성 암 · 한쪽 하지 통증 · 하지 심부정맥 촉진 통증+한쪽 부종 · 65세 초과.
   3단계: 낮음 0–1 · 중간 2–4 · 높음 ≥5. 기록에 없는 항목(진찰 소견 2개 등)은 0~최대로 두고, 점수 범위 전체가 한 단계에 들 때만 범주를 정한다(추정 안 함).
   적용 조건(ESC): 혈역학 불안정이면 고위험 경로(점수 미적용) — 이 경우 만들지 않음.
2) OBS:CTN_RISE_FALL — 트로포닌 연속 측정(UDMI4 2018 Figure 6 주석 "Stable denotes ≤20% variation of troponin values", sources_local/UDMI4_2018.txt 920행).
   같은 검사(같은 b09_test) 값 2개 이상: 최고값이 검사실 참고 상한 초과이고 (최고−첫값)/첫값 > 20% 또는 하강 > 20% → PRESENT, 변동 ≤ 20% → ABSENT(안정).
   참고 상한 없으면 만들지 않음. 기존 트로포닌 검사법 표시(assay_note)는 그대로 남김."""
from __future__ import annotations


def geneva_simplified(obs, age):
    pts_lo = pts_hi = 0
    have = {}

    def present(code):
        return any((o.get("b09_code") == code or o.get("finding_code") == code) and o.get("polarity") == "PRESENT" for o in obs)

    if present("MM:HAEMODYNAMIC_INSTABILITY"):
        return None, "HIGH_RISK_PATH"
    # 이전 PE/DVT
    have["prev_vte"] = present("MM:HX_VTE")
    # 심박수: 기록된 최고값
    hrs = [o["value"] for o in obs if (o.get("vital") == "HR" or o.get("b09_test") == "HR") and isinstance(o.get("value"), (int, float))]
    hr = max(hrs) if hrs else None
    # 수술·골절 1개월
    have["surg_fx"] = present("FIND:RECENT_SURGERY_OR_IMMOBILISATION") or present("MM:HX_LOWER_LIMB_FRACTURE")
    have["haemoptysis"] = present("MM:CC_HEMOPTYSIS")
    have["cancer"] = present("FIND:ACTIVE_MALIGNANCY")
    for k in ("prev_vte", "surg_fx", "haemoptysis", "cancer"):
        if have[k]:
            pts_lo += 1
            pts_hi += 1
        # 기록에 없음 = 없음으로 보지 않음? — 병력·수술은 기록 기반(이전 입원 진단·시술)이라 '기록 없음'을 0점으로 둔다(기록 범위 한계는 보고에 명시).
    if hr is None:
        pts_hi += 2
    elif hr >= 95:
        pts_lo += 2; pts_hi += 2
    elif hr >= 75:
        pts_lo += 1; pts_hi += 1
    # 진찰 항목 2개: 한쪽 하지 통증, 촉진 통증+한쪽 부종 — 주호소·발화에 한쪽 다리 부종/통증이 있으면 1, 없으면 0~1(미상)
    if present("FIND:UNILATERAL_LEG_SWELLING"):
        pts_lo += 1; pts_hi += 2
    else:
        pts_hi += 2
    if age is None:
        pts_hi += 1
    elif age > 65:
        pts_lo += 1; pts_hi += 1

    def lvl(p):
        return "LOW" if p <= 1 else ("INTERMEDIATE" if p <= 4 else "HIGH")
    if lvl(pts_lo) == lvl(pts_hi):
        return lvl(pts_lo), f"GENEVA_SIMPLIFIED[{pts_lo},{pts_hi}]"
    return None, f"GENEVA_SIMPLIFIED_RANGE[{pts_lo},{pts_hi}]"


def ctn_rise_fall(obs):
    by = {}
    for o in obs:
        if o.get("obs_type") == "lab" and str(o.get("b09_test", "")).startswith("TROPONIN") and isinstance(o.get("value"), (int, float)):
            by.setdefault(o["b09_test"], []).append(o)
    for test, xs in by.items():
        xs = sorted(xs, key=lambda o: o.get("observed_at") or "")
        if len(xs) < 2:
            continue
        ref = next((o.get("ref") for o in xs if o.get("ref")), None)
        if not ref:
            continue
        first, vals = xs[0]["value"], [o["value"] for o in xs]
        mx, mn = max(vals), min(vals)
        if mx <= ref[1] or first <= 0:
            continue
        rel = max(abs(mx - first), abs(first - mn)) / first
        return ("PRESENT" if rel > 0.20 else "ABSENT"), xs[-1], f"UDMI4_FIG6_20PCT(rel={rel:.2f})"
    return None, None, None


def add_derived(case, age):
    obs = case["observations"]
    out = []
    if case["judgment"].get("disease_code") == "MM:PE" or True:   # 모든 판단에 계산(대안 비교에도 쓰임)
        cat, why = geneva_simplified(obs, age)
        if cat:
            t = case["judgment"]["at"]
            out.append({"oid": "DERIVED:GENEVA", "obs_type": "symptom_finding", "b09_code": "OBS:PE_CLINICAL_PROBABILITY", "name": "simplified Geneva",
                        "polarity": "PRESENT", "value": cat, "observed_at": t, "available_at": t, "origin": "REAL_RECORD", "subject": "PATIENT",
                        "derived": {"rule": why, "source": "ESC PE 2019 Table 5 (local ESC_PE2019.txt)"}})
    st, last, why = ctn_rise_fall(obs)
    if st:
        out.append({"oid": "DERIVED:CTN_RISE_FALL", "obs_type": "symptom_finding", "b09_code": "OBS:CTN_RISE_FALL", "name": "troponin rise/fall", "polarity": "PRESENT",
                    "value": st, "observed_at": last.get("observed_at"), "available_at": last.get("available_at"), "origin": "REAL_RECORD", "subject": "PATIENT",
                    "derived": {"rule": why, "source": "UDMI4 2018 Figure 6 footnote (local UDMI4_2018.txt)"}})
    case["observations"] = obs + out
    return [o["b09_code"] for o in out]
