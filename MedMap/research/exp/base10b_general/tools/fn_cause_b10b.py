"""BASE-10B §2 위음성 원인 분해(개발 자료 — MIMIC-IV Demo, 참조 = 퇴원 진단 코드). 채점(score_b10b.json) 뒤에만 실행.
대상: 참조 양성(질환·입원 쌍) 중 BASE-10A(M10A)가 '기준 충족'을 내지 않은 경우. 원인은 아래 고정 순서 규칙으로 1개(주 원인) + 해당하는 부 원인 목록.
분류 규칙은 결과를 보기 전에 정한 순서(docs/PREREG_B10B.md §4) — 퇴원 진단 코드를 의사 확정 진단과 같게 보지 않으며, 근거 없이 알고리즘 결함으로 분류하지 않는다.
알고리즘 결함·지나친 구현 조건 후보 = 단순 기준(FLAT)은 양성인데 MedMap 이 아닌 경우 → 사례별 규칙 출력(why)을 남겨 수동 판정(manual_review 표).
투약 기록(prescriptions, 공개 데모 같은 판본)은 '이미 치료 중' 원인 확인에만 쓰고 예측 입력에는 쓰지 않는다.
사용: python -I tools/fn_cause_b10b.py --run RUN"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "tools"))
import eval_mimic_demo_b10b as EV  # noqa: E402

EXTRA = Path(os.environ.get("MIMIC_DEMO_EXTRA", str(Path.home() / "medmap_b10b_data" / "mimic_demo_hosp_extra")))
CAUSES = {
    "NO_TEST": "검사 자체가 없음", "UNIT_METHOD_UNCLEAR": "검사 단위 또는 방법이 불명확함", "NO_REPEAT_TEST": "진단 기준에 필요한 반복 검사가 없음",
    "NO_SYMPTOM_HISTORY_INPUT": "환자 증상 및 과거력이 입력되지 않음", "NO_IMAGING_PATHOLOGY": "영상 및 병리 자료가 없음",
    "CHRONIC_ON_TREATMENT": "이미 치료 중인 만성질환", "PAST_VS_ACTIVE": "과거 질병과 현재 활성 상태 차이", "TIMING_AVAILABILITY": "검사 시점 또는 가용 시각 문제",
    "DISCHARGE_CODE_VS_JUDGMENT_TIME": "퇴원 진단 코드와 실제 판단 시점의 차이", "KNOWLEDGE_GAP": "의료 지식 부족", "OVERLY_STRICT_IMPLEMENTATION": "지나치게 엄격한 구현 조건",
    "ALGORITHM_DEFECT": "실제 알고리즘 결함", "OTHER_UNKNOWN": "기타 또는 원인 불명"}
DM_DRUGS = ("metformin", "glipizide", "glyburide", "glimepiride", "sitagliptin", "linagliptin", "saxagliptin", "pioglitazone", "rosiglitazone", "empagliflozin",
            "dapagliflozin", "canagliflozin", "liraglutide", "dulaglutide", "semaglutide", "exenatide", "glargine", "detemir", "degludec", "nph", "70/30", "humalog mix")
IRON_DRUGS = ("ferrous", "iron sucrose", "ferric", "iron dextran", "polysaccharide iron", "venofer", "feraheme")
RAWTEST = {"MM:AKI": ("SCR",), "MM:CKD": ("SCR",), "MM:T2D": ("HBA1C", "GLU"), "MM:IRON_DEFICIENCY": ("FERRITIN",), "MM:IRON_DEFICIENCY_ANEMIA": ("FERRITIN", "HB"),
           "MM:MYOCARDIAL_INFARCTION": ("TNT",), "MM:HEART_FAILURE": ("NTPROBNP",)}
NONLAB = {  # 기준 경로의 첫 미입력 항목(지식 묶음 criteria 순서) → 주 원인, 나머지 → 부 원인
    "MM:HEART_FAILURE": ["NO_SYMPTOM_HISTORY_INPUT", "NO_IMAGING_PATHOLOGY"], "MM:PE": ["NO_IMAGING_PATHOLOGY", "NO_SYMPTOM_HISTORY_INPUT"],
    "MM:PNEUMONIA": ["NO_SYMPTOM_HISTORY_INPUT", "NO_IMAGING_PATHOLOGY"], "MM:COPD": ["NO_TEST"], "MM:COPD_EXACERBATION": ["NO_SYMPTOM_HISTORY_INPUT"],
    "MM:LUNG_CANCER": ["NO_IMAGING_PATHOLOGY"]}


def _rx():
    import pandas as pd
    p = EXTRA / "prescriptions.csv.gz"
    if not p.exists():
        return None
    df = pd.read_csv(p, usecols=["subject_id", "hadm_id", "starttime", "drug"])
    out = defaultdict(list)
    for r in df.itertuples():
        if isinstance(r.drug, str) and isinstance(r.starttime, str):
            out[int(r.subject_id)].append((EV._ts(r.starttime), r.drug.lower()))
    return out


def _raw_labs(subject, T, t0):
    """판단 시점 이전 채취(가용 시각 무관) 원자료 — 가용 시각 때문에 빠진 검사 확인용."""
    import pandas as pd
    if not hasattr(_raw_labs, "df"):
        lab = pd.read_csv(EV.DATA / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum"])
        _raw_labs.df = lab[lab.itemid.isin(EV.LABMAP) & lab.valuenum.notna()]
    d = _raw_labs.df[_raw_labs.df.subject_id == subject]
    out = defaultdict(int)
    for r in d.itertuples():
        c = EV._ts(r.charttime)
        if T - timedelta(days=730) <= c <= T:
            out[EV.LABMAP[r.itemid]] += 1
    return out


def main(run):
    od = EV.OUTD / run
    if not (od / "score_b10b.json").exists():
        raise SystemExit("채점 결과 없음 — 동결 대조를 통과한 채점 뒤에만 실행")
    reqs, _, _ = EV.build_requests()
    R = {x["hadm_id"]: x for x in reqs}
    pred = {m: {r["hadm_id"]: r for r in map(json.loads, (od / f"pred_{m}.jsonl").read_text(encoding="utf-8").splitlines())} for m in ("M10A", "FLAT", "M10B")}
    import pandas as pd
    dx = pd.read_csv(EV.DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    rx = _rx()
    sys.path.insert(0, str((HERE / EV.SERVICE["M10A"]).resolve()))
    import b09paths  # noqa: F401  (BASE-10A 경로)
    import service_b09 as S
    import service_b08 as S8
    rows = []
    for h, x in R.items():
        for c in EV.LABELS:
            if not any(z.startswith(p) for z in codes[h] for p in EV.ICD[c]):
                continue
            if EV._cat(pred["M10A"][h]["pred"][c]) == "POS":
                continue
            req = x["req"]
            T, t0 = EV._ts(req["as_of"]), EV._ts(req["encounter_start"])
            L = defaultdict(list)
            for lb in req["labs"]:
                L[lb["test"]].append(lb)
            raw = _raw_labs(x["subject_id"], T, t0)
            st = pred["M10A"][h]["pred"][c]
            flat_pos = EV._cat(pred["FLAT"][h]["pred"][c]) == "POS"
            secondary, why = [], {}
            primary = None
            if c in RAWTEST and c not in ("MM:MYOCARDIAL_INFARCTION", "MM:HEART_FAILURE"):
                need = RAWTEST[c]
                if all(not L[t] for t in need):
                    primary = "TIMING_AVAILABILITY" if any(raw[t] for t in need) else "NO_TEST"
            if primary is None and c in ("MM:AKI", "MM:CKD"):
                case = S.to_case(json.loads(json.dumps(req)))
                v, r, _ = S._run(case)
                a = r["assessment"]["diseases"].get(c) or {}
                why = {k: (vv.get("status"), vv.get("why")) for k, vv in (a.get("criteria_applied") or {}).items()}
                scr_t = sorted({EV._ts(lb["collected_at"]) for lb in L["SCR"]})
                if c == "MM:AKI":
                    ak = S8._aki_state(r, T) or {}
                    why["aki_state"] = {k: ak.get(k) for k in ("current_stage", "history_7d", "n_episodes", "onset_time", "status")}
                    if len(scr_t) <= 1:
                        primary = "NO_REPEAT_TEST"
                    elif (ak.get("n_episodes") or 0) >= 1 and ak.get("current_stage") is None and not ak.get("history_7d"):
                        on = EV._ts(ak["onset_time"]) if ak.get("onset_time") else None
                        primary = "DISCHARGE_CODE_VS_JUDGMENT_TIME" if on and on >= t0 else "PAST_VS_ACTIVE"
                    elif flat_pos:
                        primary = "MANUAL_REVIEW"
                    else:
                        primary, secondary = "NO_TEST", ["OTHER_UNKNOWN"]
                        why["note"] = "SCr 기준 관측 미충족 · 소변량 기록 없음(입력 자료에 없음) — 소변량 기준 AKI 인지 코드 근거 차이인지 구분 불가"
                else:
                    eg = [EV._egfr(lb["value"], req["demographics"]["age"], req["demographics"]["sex"]) for lb in L["SCR"]]
                    lowt = [EV._ts(lb["collected_at"]) for lb, e in zip(L["SCR"], eg) if e < 60]
                    if not lowt:
                        primary = "NO_TEST"
                        why["note"] = "eGFR 모두 ≥ 60 — 알부민뇨(ACR) 등 손상 표지는 입력 매핑에 없음"
                    elif max(lowt) - min(lowt) < timedelta(days=90):
                        primary = "NO_REPEAT_TEST"
                    elif flat_pos:
                        primary = "MANUAL_REVIEW"
                    else:
                        primary = "OTHER_UNKNOWN"
            if primary is None and c == "MM:T2D":
                a1 = [lb["value"] for lb in L["HBA1C"]]
                glu = [lb["value"] for lb in L["GLU"]]
                on_tx = bool(rx) and any(t <= T and any(k in d for k in DM_DRUGS) for t, d in rx.get(x["subject_id"], []))
                why = {"a1c": a1[-5:], "max_glucose": max(glu) if glu else None, "on_diabetes_drug_rx": on_tx}
                if sum(v >= 6.5 for v in a1) == 1:
                    primary = "NO_REPEAT_TEST"
                elif any(v >= 6.5 for v in a1):
                    primary = "MANUAL_REVIEW" if flat_pos else "OTHER_UNKNOWN"
                elif on_tx and a1:
                    primary = "CHRONIC_ON_TREATMENT"
                elif glu and max(glu) >= 200:
                    primary = "NO_SYMPTOM_HISTORY_INPUT"
                    secondary = ["NO_TEST"] if not a1 else []
                elif not a1:
                    primary = "NO_TEST"
                    secondary = ["CHRONIC_ON_TREATMENT"] if on_tx else []
                else:
                    primary = "OTHER_UNKNOWN"
            if primary is None and c in ("MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA"):
                f = sorted(L["FERRITIN"], key=lambda z: z["collected_at"])
                last = f[-1] if f else None
                on_fe = bool(rx) and any(t <= T and any(k in d for k in IRON_DRUGS) for t, d in rx.get(x["subject_id"], []))
                why = {"ferritin_last": last and (last["value"], last.get("ref")), "crp_n": len(L["CRP"]), "hb_n": len(L["HB"]), "on_iron_rx": on_fe}
                if c == "MM:IRON_DEFICIENCY_ANEMIA" and not L["HB"]:
                    primary = "NO_TEST"
                elif last and not last.get("ref"):
                    primary = "UNIT_METHOD_UNCLEAR"
                elif flat_pos:
                    primary = "MANUAL_REVIEW"
                elif last and last["value"] < 70 and not L["CRP"]:
                    primary = "NO_TEST"
                    why["note"] = "페리틴 < 70 이지만 참고범위 이상 · 염증 표지(CRP) 없음 — 염증 기준 판정 불가"
                elif on_fe:
                    primary = "CHRONIC_ON_TREATMENT"
                else:
                    primary = "OTHER_UNKNOWN"
                    why["note"] = "페리틴이 기준(참고범위·70+염증) 밖 — 코드 근거(다른 검사·임상 판단)와 차이"
            if primary is None and c == "MM:MYOCARDIAL_INFARCTION":
                primary = "UNIT_METHOD_UNCLEAR" if L["TNT"] else ("TIMING_AVAILABILITY" if raw["TNT"] else "NO_TEST")
                secondary = ["NO_SYMPTOM_HISTORY_INPUT"]
                why["note"] = "MIMIC 51003 cTnT — 고감도 여부 미확인(검사법 계약 미통과 → 결과 미사용) · 허혈 증상·ECG 입력 없음"
            if primary is None and c in NONLAB:
                primary, secondary = NONLAB[c][0], NONLAB[c][1:]
            rows.append({"hadm_id": h, "subject_id": x["subject_id"], "disease": c, "m10a_status": st, "flat_pos": flat_pos, "primary": primary, "secondary": secondary,
                         "why": why, "m10b_suspicion": (pred["M10B"][h].get("suspicion") or {}).get(c)})
    manual = [r for r in rows if r["primary"] == "MANUAL_REVIEW"]
    out = {"run": run, "data_status": "개발 자료(MIMIC-IV Demo — BASE-10A 결과 확인 뒤 분석)", "reference": "퇴원 진단 ICD — 의사 확정 진단과 같지 않음",
           "n_false_negative_pairs": len(rows), "causes_ko": CAUSES, "manual_review": manual, "rows": rows}

    def tab(rs):
        cnt = Counter(r["primary"] for r in rs)
        return {k: {"n": cnt.get(k, 0), "pct": round(cnt.get(k, 0) / len(rs), 3) if rs else None, "label": CAUSES.get(k, "수동 판정 대기")} for k in list(CAUSES) + ["MANUAL_REVIEW"]
                if cnt.get(k, 0) or k in CAUSES}
    out["by_cause_all"] = tab(rows)
    lab = [r for r in rows if r["disease"] in EV.LAB_EVALUABLE]
    out["by_cause_lab_evaluable"] = tab(lab)
    out["by_disease"] = {c: {"n": sum(r["disease"] == c for r in rows), "causes": dict(Counter(r["primary"] for r in rows if r["disease"] == c))} for c in EV.LABELS}
    out["n_patients_with_fn"] = len({r["subject_id"] for r in rows})
    out["m10b_suspicion_on_fn"] = dict(Counter(r["m10b_suspicion"] for r in rows))
    (od / "fn_cause_b10b.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("FN pairs", len(rows), "manual", len(manual))
    for k, v in out["by_cause_all"].items():
        if v["n"]:
            print(k, v)
    print(out["m10b_suspicion_on_fn"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    main(ap.parse_args().run)
