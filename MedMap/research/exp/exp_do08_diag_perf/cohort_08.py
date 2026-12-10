"""EXP-DO-08 코호트(PREREG_08 §1·§2·§3·§4). 01A 순수 함수는 import 만(무수정). 실데이터 함수 real_cohort 는 봉인 실행기에서만 호출.

01A 대비 수정(사전 등록 §1):
  - 방문 선택이 라벨과 무관: 도착 후 24시간 안 Ext-PE CTPA 가 있는 '첫' ED 방문. 그 방문 라벨이 주 분석 정의에 맞지 않아도 다른 방문으로 대체하지 않는다.
  - index 라벨을 ACUTE / NEGATIVE / DISCORDANT / SUBSEGMENTAL_ONLY / CHRONIC_ONLY / EQUIVOCAL / CONFLICT / OTHER / TIME_PROBLEM 으로 분리.
  - 고정 시점은 T1 으로 자르지 않는다(tp_status 가 REFERENCE_PERFORMED_BEFORE_T 로 분리).
  - 만성질환 4종(COPD·심부전·천식·CKD) 상태 CONFIRMED / NO_RECORD / HISTORY_INSUFFICIENT.
TEST 보호: Ext-PE TEST 행은 subject_id 판정 직후 버리고 세지 않는다.
"""
from __future__ import annotations

import collections
import csv
import re
import subprocess
from datetime import timedelta, timezone

CTPA_WINDOW = timedelta(hours=24)
T1_GAP = timedelta(seconds=1)
CHRONIC = ("COPD", "HF", "ASTHMA", "CKD")
CHRONIC_RX = {"HF": {"10": re.compile(r"^I50"), "9": re.compile(r"^428")}, "ASTHMA": {"10": re.compile(r"^J45"), "9": re.compile(r"^493")},
              "CKD": {"10": re.compile(r"^N18"), "9": re.compile(r"^585")}}
TIMEPOINTS = ("T_ED", "T_30", "T_60")
PRIMARY_TP = "T_60"
POS, NEG = "ACUTE", "NEGATIVE"
UTC = timezone.utc


def chronic_pred(name, P01):
    if name == "COPD":
        return P01.is_copd
    rx = CHRONIC_RX[name]
    nomatch = re.compile(r"$^")
    return lambda c, v: bool(rx.get(str(v).strip(), nomatch).match(c or ""))


def classify_index_08(intime, ed_outtime, ctpas, storetime_problem) -> dict:
    """ctpas = [(charttime, storetime, label_lower)] (방문 기간 안). 반환 status·t1·ref·ctpa_location.
    storetime_problem = 01A index_ctpa_time_problem(charttime, storetime) (None 이면 문제 없음)."""
    cs = sorted((c for c in ctpas if c[0] is not None), key=lambda c: (c[0], c[1] or c[0], c[2]))
    inwin = [c for c in cs if intime <= c[0] <= intime + CTPA_WINDOW]
    if not inwin:
        return {"status": "NO_CTPA_IN_24H"}
    t_idx = inwin[0][0]
    idx = [c for c in inwin if c[0] == t_idx]
    labs = {c[2] for c in idx}
    stores = [c[1] for c in idx if c[1] is not None]
    ref = min(stores) if len(stores) == len(idx) else None
    out = {"t1": t_idx - T1_GAP, "ctpa_time": t_idx, "ref": ref, "n_dup_at_index": len(idx) - 1,
           "ctpa_location": "ED_STAY" if ed_outtime is not None and t_idx <= ed_outtime else "AFTER_ED_DEPARTURE"}
    if storetime_problem(t_idx, ref):
        return {**out, "status": "TIME_PROBLEM"}
    later = {c[2] for c in inwin if c[0] > t_idx}
    if "acute" in labs and "negative" in labs:
        return {**out, "status": "CONFLICT"}
    if "acute" in labs:
        return {**out, "status": "ACUTE"}
    if labs == {"negative"}:
        return {**out, "status": "DISCORDANT" if later & {"acute", "subsegmental"} else "NEGATIVE"}
    if labs == {"subsegmental"}:
        return {**out, "status": "SUBSEGMENTAL_ONLY"}
    if labs == {"chronic"}:
        return {**out, "status": "CHRONIC_ONLY"}
    if labs == {"equivocal"}:
        return {**out, "status": "EQUIVOCAL"}
    return {**out, "status": "OTHER"}


def has_ctpa_24h(intime, ctpas) -> bool:
    """방문 적격(라벨 무관): 도착~도착+24h 안 CTPA 시각이 하나라도 있는가."""
    return any(c[0] is not None and intime <= c[0] <= intime + CTPA_WINDOW for c in ctpas)


def choose_first_visit(visits: list) -> list:
    """환자당 적격 방문 중 도착이 가장 이른 1개. visits: [{'subject','intime','eligible', ...}]. 라벨·status 를 보지 않는다."""
    by_s = collections.defaultdict(list)
    for v in visits:
        if v["eligible"]:
            by_s[v["subject"]].append(v)
    out = []
    for s in sorted(by_s):
        vs = sorted(by_s[s], key=lambda v: (v["intime"], v["stay"]))
        c = dict(vs[0])
        c["n_eligible_visits"] = len(vs)
        out.append(c)
    return out


def label_for(status: str, analysis: str = "PRIMARY"):
    """사전 등록 §2. 반환 1(양성)/0(음성)/None(제외)."""
    pos, neg = {"ACUTE"}, {"NEGATIVE"}
    if analysis == "S1_SUBSEG_POS":
        pos = pos | {"SUBSEGMENTAL_ONLY"}
    elif analysis == "S2_CHRONIC_NEG":
        neg = neg | {"CHRONIC_ONLY"}
    elif analysis == "S3_DISCORDANT_POS":
        pos = pos | {"DISCORDANT"}
    return 1 if status in pos else 0 if status in neg else None


def timepoint_time(tp, intime, t1, first_ct):
    if tp == "T_ED":
        return intime
    if tp == "T_30":
        return intime + timedelta(minutes=30)
    if tp == "T_60":
        return intime + timedelta(minutes=60)
    if tp == "T_PRECT":
        return None if first_ct is None else first_ct - T1_GAP
    if tp == "T_REPORT":
        return t1
    raise ValueError(tp)


def tp_status(T, t1, first_ct, ed_outtime) -> dict:
    """사전 등록 §4. T 를 T1 로 자르지 않는다."""
    if T is None:
        return {"included": False, "reference": "NOT_DEFINED", "order": "NOT_DEFINED", "departed": False}
    if T > t1:
        ref = "REFERENCE_PERFORMED_BEFORE_T"
    else:
        ref = "PRE_REFERENCE"
    order = "FIRST_CT_ORDER_TIME_UNKNOWN" if first_ct is None else ("AFTER_FIRST_CT_ORDER" if first_ct <= T else "BEFORE_FIRST_CT_ORDER")
    return {"included": ref == "PRE_REFERENCE", "reference": ref, "order": order, "departed": bool(ed_outtime is not None and ed_outtime < T)}


def primary_set(case) -> bool:
    """주 분석 집합: T_60 에서 참조 검사 전 + 첫 CT 주문 이후 아님."""
    t = case["tp"].get(PRIMARY_TP)
    if not t:
        return False
    st = t["st"]
    return st["included"] and st["order"] != "AFTER_FIRST_CT_ORDER"


def chronic_states(codes_s, intime, preds, P01) -> tuple[dict, int]:
    """codes_s = [(이용 가능 시각, 출처, [(code, ver)])]. 반환 ({질환: CONFIRMED/NO_RECORD/HISTORY_INSUFFICIENT}, 도착 전 이전 진료 기록 수)."""
    n_prior = sum(1 for dt, _s, _c in codes_s if dt is not None and dt < intime)
    out = {}
    for n, p in preds.items():
        if P01.prior_available(codes_s, intime, p) is not None:
            out[n] = "CONFIRMED"
        else:
            out[n] = "NO_RECORD" if n_prior else "HISTORY_INSUFFICIENT"
    return out, n_prior


def groups_of(chronic: dict) -> list:
    """G0~G7 소속(겹침)."""
    conf = [n for n in CHRONIC if chronic.get(n) == "CONFIRMED"]
    g = ["G7"]
    g.append("G1" if conf else "G0")
    if len(conf) >= 2:
        g.append("G2")
    g += [{"COPD": "G3", "HF": "G4", "ASTHMA": "G5", "CKD": "G6"}[n] for n in conf]
    return g


# ── 실데이터(봉인 실행기 전용) ───────────────────────────────────────────────────
def lab_itemids(P01, d_labitems_rows, lab_item_fn, specimen_rx) -> tuple[set, dict]:
    """labevents 사전 필터 itemid: v3 추출기가 쓰는 항목(어떤 검체 종류로든 대응되는 이름) ∪ 검체 종류 항목 ∪ 01A LAB_LABELS 항목.
    추출 결과는 전체 행을 넣은 것과 같아야 한다(tests 가 합성으로 확인). 반환 (itemid 집합, 01A 범주 대응)."""
    keep, item2c = set(), {}
    for r in d_labitems_rows:
        lab = (r.get("label") or "").lower().strip()
        if any(lab_item_fn(r.get("label"), r.get("fluid"), None, sp)[0] for sp in (None, "ARTERIAL", "VENOUS", "MIXED_VENOUS", "CENTRAL_VENOUS", "CONFLICT")) \
                or specimen_rx.match(r.get("label") or ""):
            keep.add(r["itemid"])
        for c, keys in P01.LAB_LABELS.items():
            if any(k in lab for k in keys) and not (c == "BNP" and lab not in ("bnp", "ntprobnp", "nt-probnp")):
                item2c[r["itemid"]] = c
                keep.add(r["itemid"])
    return keep, item2c


def real_cohort(log=lambda *_: None):
    """반환 (cases, flow, tables_by_subject). cases: 선택 방문 dict(식별자는 메모리에만). flow 는 봉인 전용 정수."""
    import gzip
    import io
    import run_dev_pilot as P01
    from src import extract_v3 as X3, lab_concepts_v3 as LC, loader_real as LR, loader_real_v3 as LR3
    flow = collections.Counter()
    ext = collections.defaultdict(list)
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        hdr = next(rd)
        i_sid, i_nid, i_lab = hdr.index("subject_id"), hdr.index("note_id"), hdr.index("Type_of_PE")
        for row in rd:
            if not P01.is_dev(row[i_sid]):
                continue                                          # TEST 행: 세지 않고 버림
            ext[row[i_sid]].append((row[i_nid], row[i_lab].strip().lower()))
    dev = set(ext)
    flow["s1_dev_reports"] = sum(len(v) for v in ext.values())
    flow["s2_dev_subjects"] = len(dev)
    need = {n for v in ext.values() for n, _ in v}
    rad_t = {r["note_id"]: (P01.ts(r["charttime"]), P01.ts(r["storetime"])) for r in P01._gz(P01.RAD, ["note_id", "charttime", "storetime"]) if r["note_id"] in need}
    log("extpe")
    adm = {r["hadm_id"]: (r["subject_id"], P01.ts(r["dischtime"])) for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"])
           if r["subject_id"] in dev}
    dx = collections.defaultdict(list)
    for r in P01._gz(P01.H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        if r["subject_id"] in dev:
            dx[r["hadm_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    codes = collections.defaultdict(list)
    for h, (s, dt) in adm.items():
        codes[s].append((dt, "adm", dx.get(h, [])))                  # 진단 없는 입원도 '이전 진료 기록'으로 센다(HISTORY_INSUFFICIENT 판정)
    stays = {}
    for r in P01._ed("edstays", ["subject_id", "hadm_id", "stay_id", "intime", "outtime"]):
        if r["subject_id"] in dev:
            stays[r["stay_id"]] = (r["subject_id"], r["hadm_id"], P01.ts(r["intime"]), P01.ts(r["outtime"]))
    eddx = collections.defaultdict(list)
    for r in P01._ed("diagnosis", ["stay_id", "icd_code", "icd_version"]):
        if r["stay_id"] in stays:
            eddx[r["stay_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    for st, (s, h, i, o) in stays.items():
        codes[s].append((o, "ed", eddx.get(st, [])))
    pat = {r["subject_id"]: r for r in P01._gz(P01.H / "patients.csv.gz", ["subject_id", "gender", "anchor_age", "anchor_year"]) if r["subject_id"] in dev}
    log("codes")
    preds = {n: chronic_pred(n, P01) for n in CHRONIC}
    visits = []
    subj_reports_linked = set()
    for st, (s, h, i, o) in stays.items():
        if not i:
            continue
        flow["s3_dev_ed_visits"] += 1
        end = P01.visit_end(o, adm[h][1] if h and h in adm else None)
        cts = [(rad_t[n][0], rad_t[n][1], lab) for n, lab in ext[s] if n in rad_t and P01.in_window(rad_t[n][0], i, end)]
        if cts:
            flow["s4_visits_with_ctpa_in_visit"] += 1
            subj_reports_linked.add(s)
        visits.append({"stay": st, "subject": s, "hadm": h, "intime": i, "outtime": o, "end": end, "cts": cts, "eligible": has_ctpa_24h(i, cts)})
    flow["s4_subjects_with_ctpa_in_visit"] = len(subj_reports_linked)
    chosen = choose_first_visit(visits)
    del visits
    flow["s5_subjects_first_eligible_visit"] = len(chosen)
    cases = []
    for v in chosen:
        cv = classify_index_08(v["intime"], v["outtime"], v["cts"], P01.index_ctpa_time_problem)
        flow[f"s6_index_status:{cv['status']}"] += 1
        if cv["status"] in ("TIME_PROBLEM", "NO_CTPA_IN_24H"):
            continue
        chronic, n_prior = chronic_states(codes.get(v["subject"], []), v["intime"], preds, P01)
        p = pat.get(v["subject"], {})
        try:
            aa, ay = int(p.get("anchor_age")), int(p.get("anchor_year"))
            age, capped = aa + (v["intime"].year - ay), aa >= 91
        except (TypeError, ValueError):
            age, capped = None, False
        cases.append({"subject": v["subject"], "stay": v["stay"], "hadm": v["hadm"], "intime": v["intime"], "outtime": v["outtime"], "end": v["end"],
                      "status": cv["status"], "t1": cv["t1"], "ref": cv["ref"], "ctpa_location": cv["ctpa_location"], "chronic": chronic, "n_prior": n_prior,
                      "age": age, "capped": capped, "sex": (p.get("gender") or "").strip().upper() or None, "n_eligible_visits": v["n_eligible_visits"],
                      "hx_codes": codes.get(v["subject"], [])})
    del codes, ext, rad_t
    subj = {c["subject"] for c in cases}
    sel_stays = {c["stay"] for c in cases}
    # 첫 CT 주문(poe Radiology / CT Scan / New) — 시점 정의·누수 검사 전용(입력 아님)
    cts = collections.defaultdict(list)
    for r in P01._gz(P01.H / "poe.csv.gz", ["subject_id", "ordertime", "order_type", "order_subtype", "transaction_type"]):
        if r["subject_id"] in subj and (r["order_type"] or "").lower() == "radiology" and r["order_subtype"] == "CT Scan" and r["transaction_type"] == "New":
            t = P01.ts(r["ordertime"])
            if t is not None:
                cts[r["subject_id"]].append(t)
    for c in cases:
        c["first_ct"] = min((t for t in cts.get(c["subject"], []) if c["intime"] <= t <= c["t1"] + T1_GAP), default=None)
    log("poe")
    # 원천 테이블(그 환자들만). labevents 는 추출기가 쓰는 itemid 만(lab_itemids) — 메모리 상한.
    d_lab = list(LR._gz(f"{P01.H}/d_labitems.csv.gz", LR3.COLS["d_labitems"]))
    keep, item2c = lab_itemids(P01, d_lab, X3._lab_item, LC.SPECIMEN_TYPE_RX)
    tabs = collections.defaultdict(lambda: collections.defaultdict(list))
    for t in ("admissions", "diagnoses_icd"):
        for r in LR._gz(f"{P01.H}/{t}.csv.gz", LR3.COLS[t]):
            if r["subject_id"] in subj:
                tabs[r["subject_id"]][t].append(r)
    items = ",".join(sorted(keep))
    cmd = f"zcat {P01.H}/labevents.csv.gz | awk -F, 'BEGIN{{split(\"{items}\",a,\",\");for(k in a)m[a[k]]=1}} NR==1||($5 in m)'"
    proc = subprocess.Popen(["bash", "-c", cmd], stdout=subprocess.PIPE, text=True)
    for r in csv.DictReader(proc.stdout):
        if None in r or any(x is None for x in r.values()) or r.get("itemid") not in keep:
            flow["labevents_malformed_or_unmatched"] += 1
            continue
        if r["subject_id"] in subj:
            tabs[r["subject_id"]]["labevents"].append({k: r.get(k, "") for k in LR3.COLS["labevents"]})
    proc.wait()
    flow["labevents_stream_returncode"] = proc.returncode
    if proc.returncode != 0:
        raise RuntimeError("LABEVENTS_STREAM_INCOMPLETE")
    log("labs")
    for t in LR.EDT:
        for r in LR._ed(P01.ED, t, LR3.COLS[t]):
            if r.get("stay_id") in sel_stays or (t == "edstays" and r.get("subject_id") in subj):
                tabs[r["subject_id"]][t].append(r)
    log("ed")
    return cases, dict(flow), tabs, d_lab, item2c


def rows_01a_style(c, tabs_s, item2c, P01):
    """01A real_cases 5) 와 같은 행 구성(활력 triage·vitalsign, 주호소, 과거력, 나이, 검사 범주) — 선택 방문 하나. key 는 호출자가 붙인다."""
    rows = []
    i = c["intime"]
    t = i.isoformat()

    def add(**k):
        k.setdefault("row_id", str(len(rows)))
        rows.append(k)
    for r in tabs_s.get("triage", []):
        if r.get("stay_id") != c["stay"]:
            continue
        for col, cc, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"), ("temperature", "TEMP", "degF")):
            if r.get(col) not in ("", None):
                add(concept=cc, performed_at=t, available_at=t, value=r[col], unit=u, source="ED_TRIAGE_ASSUMED_AT_ARRIVAL")
        for cc, rx in P01.CC_RX.items():
            if rx.search(r.get("chiefcomplaint") or ""):
                add(concept=cc, available_at=t, value_category="PRESENT", source="ED_TRIAGE_CHIEFCOMPLAINT")
    for r in tabs_s.get("vitalsign", []):
        if r.get("stay_id") != c["stay"] or not r.get("charttime"):
            continue
        for col, cc, u in (("heartrate", "HR", "bpm"), ("resprate", "RR", "insp/min"), ("o2sat", "SPO2", "%"), ("sbp", "SBP", "mmHg"), ("temperature", "TEMP", "degF")):
            if r.get(col) not in ("", None):
                add(concept=cc, performed_at=r["charttime"], available_at=r["charttime"], value=r[col], unit=u, source="ED_VITALSIGN")
    for cc, pred in P01.HX_PRED.items():
        dt = P01.prior_available(c["hx_codes"], i, pred)
        if dt is not None:
            add(concept=cc, available_at=dt.isoformat(), value_category="PRESENT", source="PRIOR_DX_CODE")
    if c["age"] is not None:
        add(concept="AGE_OVER_65", available_at=t, value_category="PRESENT" if c["age"] > 65 else "ABSENT", source="PATIENTS_ANCHOR")
    for r in tabs_s.get("labevents", []):
        if r.get("itemid") not in item2c:
            continue
        ct = P01.ts(r["charttime"])
        if P01.in_window(ct, i, c["end"]):
            flag = (r.get("flag") or "").strip().lower()
            add(concept=item2c[r["itemid"]], performed_at=r["charttime"], available_at=r.get("storetime") or None, value=r.get("valuenum") or None,
                unit=r.get("valueuom") or None, value_category=P01.lab_category(flag, r.get("valuenum"), r.get("ref_range_lower"), r.get("ref_range_upper"),
                                                                                  r.get("storetime")), source="LABEVENTS")
    return rows
