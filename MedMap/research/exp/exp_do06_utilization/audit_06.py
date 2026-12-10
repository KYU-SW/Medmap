"""EXP-DO-06 단계 1: 실데이터 메타데이터 감사(봉인 실행 전용). 기존 v5 로더·추출기·병합·기록 생성 재사용(재구현 없음).

산출(집계만 — 환자·방문 식별자, 개별 값 없음):
  A 검사 사전 감사: 대상 검사 이름 패턴에 맞는 itemid 별 label·fluid·category, 현재 방문 창(ED 도착~T1) 행 수·환자 수, 이전 행 수, valueuom 문자열 분포,
    참고범위 유무, comments 의 FEU/DDU 문자열 유무, flag 분포, storetime 결측, 창 안 2회 이상 측정 환자 수
  B 검체 종류 값 분포(혈액가스 'Specimen Type' 행)
  C T1 검사 해석 사유(labs 해석 literal 의 상태·사유 — UNIT_MISMATCH 는 실제 단위 문자열 포함)
  D Wells·개정 Geneva 구성 항목 상태(PRESENT/ABSENT/UNKNOWN)와 가능한 점수 범위로 범주가 결정되는 환자 수(출처: Wells 2000, Le Gal 2006 — 배점만 사용)
  E 판단 시점 감사: poe 영상(Radiology) 주문 시각과 T1 의 순서(현재 방문 창 안)
  F 코호트 흐름(01A 로더 flow 집계)
공개 파일: 0<칸<10 은 '<10'. 봉인 파일: 같은 집계의 원 수치(권한 600). 표준 출력: SEALED_WRITTEN 만.
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import json  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from collections import Counter, defaultdict  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
S3 = HERE.parent / "exp_do04_r1_step3"
sys.path.insert(0, str(S3))
sys.path.insert(0, str(HERE))                 # python -I 는 스크립트 폴더를 경로에 넣지 않음(2026-11-28 첫 실행 import 실패 — 데이터 접근 전)
import run_04r1_v5 as V5  # noqa: E402

SEALED = Path.home() / "medmap_exp_do06_sealed"
LAB_PAT = re.compile(r"d-?dimer|troponin|gfr|bnp|creatinine|c-?reactive|oxygen saturation|specimen type|hemoglobin|platelet|^po2$|^pco2$|^ph$|lactate", re.I)
MIN = 10


def mask(x):
    if isinstance(x, dict):
        return {k: mask(v) for k, v in x.items()}
    if isinstance(x, list):
        return [mask(v) for v in x]
    if isinstance(x, int) and not isinstance(x, bool) and 0 < x < MIN:
        return "<10"
    return x


def public(res: dict) -> dict:
    """공개본: 묶음(합이 환자 수가 되는 범주 집합) 안에 1~9 칸이 하나라도 있으면 묶음 전체를 가린다(차분 역산 방지). 검사 사전 항목은 칸별 가림."""
    def grp(d, keyf):
        g = defaultdict(dict)
        for k, v in d.items():
            g[keyf(k)][k] = v
        out = {}
        for gk, cells in g.items():
            if any(isinstance(v, int) and 0 < v < MIN for v in cells.values()):
                out[gk] = {"MASKED_GROUP": sorted(cells)}
            else:
                out.update(cells)
        return out
    o = {"n_cases": res["n_cases"], "labs": mask(res["labs"]), "specimen_type_values": mask(res.get("specimen_type_values", {"_NOT_IN_THIS_RUN": True}))}
    o["t1_interpretation"] = grp(res["t1_interpretation"], lambda k: k.split("|")[0])
    o["wells_geneva"] = grp(res["wells_geneva"], lambda k: k.rsplit(":", 1)[0])
    o["time_audit"] = grp(res["time_audit"], lambda k: "time")
    o["cohort_flow"] = mask(res["cohort_flow"])
    return o


def wells_geneva(st):
    """st: 구성 항목 → PRESENT/ABSENT/UNKNOWN. 배점만 출처에서. 반환 (Wells 범위, Geneva 범위, 결정 가능 범주)."""
    W = {"PRIOR_VTE": 1.5, "HR_GT_100": 1.5, "SURGERY_IMMOB": 1.5, "HEMOPTYSIS": 1, "ACTIVE_CANCER": 1, "DVT_SIGNS": 3, "PE_MOST_LIKELY": 3}
    Gv = {"AGE_GT_65": 1, "PRIOR_VTE": 3, "SURGERY_FRACTURE_1MO": 2, "ACTIVE_CANCER": 2, "UNILAT_LIMB_PAIN": 3, "HEMOPTYSIS": 2,
          "HR_75_94": 3, "HR_GE_95": 5, "PALPATION_EDEMA": 4}

    def rng(w, alias):
        lo = sum(p for k, p in w.items() if st.get(alias.get(k, k)) == "PRESENT")
        hi = lo + sum(p for k, p in w.items() if st.get(alias.get(k, k)) == "UNKNOWN")
        return lo, hi
    wl, wh = rng(W, {})
    gl, gh = rng(Gv, {"SURGERY_FRACTURE_1MO": "SURGERY_IMMOB", "PALPATION_EDEMA": "DVT_SIGNS"})
    wc = "UNLIKELY" if wh <= 4 else "LIKELY" if wl > 4 else "UNDETERMINED"
    gc = "LOW" if gh <= 3 else "HIGH" if gl >= 11 else "INTERMEDIATE" if (gl >= 4 and gh <= 10) else "UNDETERMINED"
    return (wl, wh), (gl, gh), wc, gc


def components(case3, rec):
    """구성 항목 상태. 기록 없음 = UNKNOWN(음성 아님). 주관 항목·신체검사·수술/부동은 원천 없음 → UNKNOWN."""
    st = {k: "UNKNOWN" for k in ("PRIOR_VTE", "HR_GT_100", "HR_75_94", "HR_GE_95", "SURGERY_IMMOB", "HEMOPTYSIS", "ACTIVE_CANCER",
                                 "DVT_SIGNS", "PE_MOST_LIKELY", "AGE_GT_65", "UNILAT_LIMB_PAIN")}
    rows = case3.rows
    if any(r["concept"] == "HX_VTE" for r in rows):
        st["PRIOR_VTE"] = "PRESENT"                                   # 이전 입원 코드 — 없으면 UNKNOWN(코드 부재 ≠ 병력 없음)
    tri = [r for r in rows if r["concept"] == "HR" and r.get("source") == "ED_TRIAGE_ASSUMED_AT_ARRIVAL" and r.get("value") not in (None, "")]
    if tri:
        hr = float(tri[0]["value"])
        st["HR_GT_100"] = "PRESENT" if hr > 100 else "ABSENT"
        st["HR_GE_95"] = "PRESENT" if hr >= 95 else "ABSENT"
        st["HR_75_94"] = "PRESENT" if 75 <= hr < 95 else "ABSENT"
    if rec.fact("MM:CC_HEMOPTYSIS").value == "TRUE":
        st["HEMOPTYSIS"] = "PRESENT"
    age = [r for r in rows if r["concept"] == "AGE_OVER_65"]
    if age:
        st["AGE_GT_65"] = "PRESENT" if age[0].get("value_category") == "PRESENT" else "ABSENT"
    return st


def run(log=lambda *_: None):
    cx = V5.V4.CtxV4()                            # 경로 설정이 여기서 일어난다(v5 _real 과 같은 순서 — 2026-11-28 두 번째 실행 import 실패 수정)
    import run_dev_pilot as P01
    from src import build as BL, loader_real as LR, loader_real_v3 as LR3
    cap = {}
    orig = P01.real_cases

    def obs(lg):
        c, f = orig(lg)
        cap["flow"] = dict(f)
        return c, f
    P01.real_cases = obs
    try:
        struct, chk, ids = LR.load_cohort_with_ids(log)
    finally:
        P01.real_cases = orig
    if not chk["matches_01a_reported_counts"]:
        raise V5.V1.Refused("COHORT_MISMATCH")
    subj = {v[0] for v in ids.values()}
    tabs = LR3.load_tables(subj, {v[1] for v in ids.values()}, P01.H, P01.ED)
    poe = defaultdict(list)
    for r in LR._gz(f"{P01.H}/poe.csv.gz", ["subject_id", "ordertime", "order_type"]):
        if r["subject_id"] in subj and (r["order_type"] or "").lower() == "radiology":
            poe[r["subject_id"]].append(r["ordertime"])
    items = {r["itemid"]: r for r in tabs["d_labitems"]}
    from src.extract_v2 import ts
    A = defaultdict(lambda: {"label": None, "fluid": None, "rows_window": 0, "patients_window": set(), "rows_before_window": 0, "uom": Counter(),
                             "ref_upper_present_window": 0, "comments_FEU": 0, "comments_DDU": 0, "uom_FEU": 0, "uom_DDU": 0, "flag": Counter(),
                             "storetime_missing_window": 0, "patients_ge2_window": set(), "value_form_window": Counter()})
    B, C, D, E = Counter(), Counter(), Counter(), Counter()
    per_win = Counter()
    for c in struct:
        s, stay, _h = ids[c.case_key]
        tp = LR.per_patient(tabs, s)
        for r in tp["labevents"]:
            lab = items.get(r["itemid"], {})
            if not LAB_PAT.search(lab.get("label") or ""):
                continue
            key = f"{r['itemid']}|{lab.get('label')}|{lab.get('fluid')}"
            a = A[key]
            ct = ts(r.get("charttime"))
            if ct is not None and c.intime <= ct <= c.t1:
                a["rows_window"] += 1
                a["patients_window"].add(c.case_key)
                per_win[(key, c.case_key)] += 1
                a["uom"][r.get("valueuom") or "(empty)"] += 1
                a["ref_upper_present_window"] += r.get("ref_range_upper") not in (None, "")
                cm, u = (r.get("comments") or "").upper(), (r.get("valueuom") or "").upper()
                a["comments_FEU"] += "FEU" in cm
                a["comments_DDU"] += "DDU" in cm
                a["uom_FEU"] += "FEU" in u
                a["uom_DDU"] += "DDU" in u
                a["flag"][(r.get("flag") or "(none)").strip().lower()] += 1
                a["storetime_missing_window"] += not r.get("storetime")
                vt = (r.get("value") or "").strip()
                a["value_form_window"]["NUMERIC" if r.get("valuenum") not in (None, "") else "COMPARATOR_NUMERIC_TEXT" if re.match(r"^[<>]=?\s*\d", vt)
                                       else "EMPTY" if not vt else "OTHER_TEXT"] += 1
                if re.match(r"(?i)specimen type", lab.get("label") or ""):
                    B[(r.get("value") or "(empty)").strip().upper()] += 1
            elif ct is not None and ct < c.intime:
                a["rows_before_window"] += 1
        C_ = V5.assemble(c, tp, s, stay)
        rec = BL.record(cx, C_["case3"], C_["extra"], c.t1, "MAP-04A", False, "v2")
        for e in rec.events:
            if e.concept.startswith(("egfr", "LAB:NTPROBNP", "LAB:TROPONIN", "MM:DDIMER", "rome_")):
                why = dict(e.provenance or ()).get("why") or ""
                C[f"{e.concept}|{e.status}|{why}"] += 1
        st = components(C_["case3"], rec)
        for k, v in st.items():
            D[f"component:{k}:{v}"] += 1
        (wl, wh), (gl, gh), wc, gc = wells_geneva(st)
        D[f"wells_category:{wc}"] += 1
        D[f"geneva_category:{gc}"] += 1
        D[f"wells_range_width:{wh - wl}"] += 1
        D[f"geneva_range_width:{gh - gl}"] += 1
        od = sorted(t for t in (ts(x) for x in poe.get(s, [])) if t is not None and c.intime <= t <= c.t1)
        if od:
            mins = (c.t1 - od[0]).total_seconds() / 60
            E["first_radiology_order_before_T1"] += 1
            E["T1_minus_first_order_min:" + ("<60" if mins < 60 else "60-180" if mins < 180 else ">=180")] += 1
        else:
            E["no_radiology_order_in_window"] += 1
    for (key, _ck), n in per_win.items():
        if n >= 2:
            A[key]["patients_ge2_window"].add(_ck)
    lab_out = {k: {**{x: y for x, y in v.items() if not isinstance(y, (set, Counter))}, "patients_window": len(v["patients_window"]),
                   "patients_ge2_window": len(v["patients_ge2_window"]), "uom": dict(v["uom"]), "flag": dict(v["flag"]),
                   "value_form_window": dict(v["value_form_window"])} for k, v in A.items()}
    for k, v in lab_out.items():
        v["label"], v["fluid"] = k.split("|")[1], k.split("|")[2]
    flow = {k: v for k, v in cap.get("flow", {}).items() if isinstance(v, int) and "test" not in k.lower()}   # TEST 분할 관련 집계 제외
    # itemid 유지(같은 이름 덮어쓰기 수정). 주의: 2026-11-28 2차 실행에서 이 줄 끝 주석이 다음 항목을 삼켜 specimen_type_values 누락 → KeyError(봉인 저장 후)
    return {"n_cases": len(struct), "labs": {f"itemid {k.split('|', 1)[0]} | {k.split('|', 1)[1]}": v for k, v in lab_out.items()},
            "specimen_type_values": dict(B),
            "t1_interpretation": dict(C), "wells_geneva": dict(D), "time_audit": dict(E), "cohort_flow": flow}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args()
    if _GUARD_AT_START is None:
        os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    import governance_06 as G6
    try:
        G6.G.gate_v5(a.real, a.i_have_approval, SEALED, approval=G6.G.APPROVAL, isolated_output=G6.G.isolated_output_ok(SEALED))
        res = run()
        d = SEALED / a.real
        d.mkdir(mode=0o700)
        fd = os.open(d / "audit_sealed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
        pub = HERE / "outputs" / f"audit_public_{a.real}.json"
        pub.write_text(json.dumps(public(res), ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    except G6.G.Refused as e:
        print(f"REFUSED:{str(e)[:300]}")
        return 2
    except Exception as e:  # noqa: BLE001
        fd = os.open(SEALED / f"_errors_{a.real}.txt", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"FAILED:{type(e).__name__}")
        return 1
    print("SEALED_WRITTEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
