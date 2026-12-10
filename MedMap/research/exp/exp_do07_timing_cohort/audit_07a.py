"""EXP-DO-07 단계 1 감사(봉인 실행 전용): Ext-PE DEV 전체 코호트 규모·만성질환별 분포·영상 주문 어휘. 01A 로더 함수(is_dev·classify_visit·choose_visits·
prior_available·visit_end·in_window·is_copd·ts·norm·_gz·_ed)를 import 만 해서 재사용(무수정).

TEST 보호: Ext-PE CSV 의 TEST 행은 subject_id 판정 직후 버리고 '세지도 않는다'(EXP-DO-06 감사 1차에서 TEST 행 수가 집계된 사고 재발 방지).
MIMIC hosp·ED·Note 표는 DEV subject 의 행만 읽는다. 참조 라벨(Type_of_PE)은 코호트 규모·평가 가능성 집계에만 쓰고 추론 입력이 아니다.
만성질환 정의(연구자 조작적 정의, 판단 시점 이전 기록만 — 엄격 '<' ED 도착): COPD = 01A is_copd 그대로. 심부전 = ICD-10 I50*, ICD-9 428*.
  천식 = ICD-10 J45*, ICD-9 493*. 만성 신장질환 = ICD-10 N18*, ICD-9 585*. 현재 방문 퇴원 진단은 쓰지 않는다(이용 가능 시각 = 퇴원·퇴실).
산출: 봉인(원 수치) + 공개(1~9 칸 묶음 가림). 표준 출력 SEALED_WRITTEN 만.
"""
from __future__ import annotations

import os
_GUARD_AT_START = os.environ.get("MEDMAP_UNITTEST_NEVER_REALDATA")
import collections  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXP / "exp_do04_r1_step3"))
SEALED = Path.home() / "medmap_exp_do07_sealed"
MIN = 10
VALUE_FIELD_RX = re.compile(r"study|exam|procedure|modality|test name|order name", re.I)   # 자유 텍스트(사유·지시) 항목 값은 공개하지 않음
CHRONIC_RX = {"HF": {"10": re.compile(r"^I50"), "9": re.compile(r"^428")}, "ASTHMA": {"10": re.compile(r"^J45"), "9": re.compile(r"^493")},
              "CKD": {"10": re.compile(r"^N18"), "9": re.compile(r"^585")}}


def chronic_pred(name, P01):
    if name == "COPD":
        return P01.is_copd
    rx = CHRONIC_RX[name]
    return lambda c, v: bool(rx.get(str(v).strip(), re.compile(r"$^")).match(c or ""))


def mask_counter(d: dict) -> dict:
    return {k: ("<10" if isinstance(v, int) and 0 < v < MIN else v) for k, v in d.items()}


def group_mask(d: dict, keyf) -> dict:
    g = collections.defaultdict(dict)
    for k, v in d.items():
        g[keyf(k)][k] = v
    out = {}
    for gk, cells in g.items():
        if any(isinstance(v, int) and 0 < v < MIN for v in cells.values()):
            out[gk] = {"MASKED_GROUP": sorted(cells)}
        else:
            out.update(cells)
    return out


def run(log=lambda *_: None):
    import run_04r1_v5 as V5
    V5.V4.CtxV4()                                              # 경로 설정(v5 와 같은 순서)
    import run_dev_pilot as P01
    # 1) Ext-PE DEV — TEST 행은 세지 않고 버림
    ext = collections.defaultdict(list)
    with open(P01.EXTPE, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        hdr = next(rd)
        i_sid, i_nid, i_lab = hdr.index("subject_id"), hdr.index("note_id"), hdr.index("Type_of_PE")
        for row in rd:
            if not P01.is_dev(row[i_sid]):
                continue
            ext[row[i_sid]].append((row[i_nid], row[i_lab].strip().lower()))
    dev = set(ext)
    R = collections.Counter()
    R["dev_subjects_with_ctpa_report"] = len(dev)
    R["dev_reports"] = sum(len(v) for v in ext.values())
    for s, v in ext.items():
        labs = {l for _n, l in v}
        R["subject_any_acute"] += "acute" in labs
        R["subject_any_subsegmental"] += "subsegmental" in labs
        R["subject_subsegmental_without_acute"] += ("subsegmental" in labs and "acute" not in labs)
        R["subject_chronic_only"] += labs == {"chronic"}
        R["subject_negative_only"] += labs == {"negative"}
        R["subject_any_equivocal"] += "equivocal" in labs
        R["subject_ge2_reports"] += len(v) >= 2
    need = {n for v in ext.values() for n, _ in v}
    rad_t = {r["note_id"]: (P01.ts(r["charttime"]), P01.ts(r["storetime"])) for r in P01._gz(P01.RAD, ["note_id", "charttime", "storetime"]) if r["note_id"] in need}
    adm = {r["hadm_id"]: (r["subject_id"], P01.ts(r["dischtime"])) for r in P01._gz(P01.H / "admissions.csv.gz", ["hadm_id", "subject_id", "dischtime"])
           if r["subject_id"] in dev}
    dx = collections.defaultdict(list)
    for r in P01._gz(P01.H / "diagnoses_icd.csv.gz", ["subject_id", "hadm_id", "icd_code", "icd_version"]):
        if r["subject_id"] in dev:
            dx[r["hadm_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    codes = collections.defaultdict(list)
    for h, (s, dt) in adm.items():
        if dt and dx.get(h):
            codes[s].append((dt, "adm", dx[h]))
    stays = {}
    for r in P01._ed("edstays", ["subject_id", "hadm_id", "stay_id", "intime", "outtime"]):
        if r["subject_id"] in dev:
            stays[r["stay_id"]] = (r["subject_id"], r["hadm_id"], P01.ts(r["intime"]), P01.ts(r["outtime"]))
    eddx = collections.defaultdict(list)
    for r in P01._ed("diagnosis", ["stay_id", "icd_code", "icd_version"]):
        if r["stay_id"] in stays:
            eddx[r["stay_id"]].append((P01.norm(r["icd_code"]), r["icd_version"].strip()))
    for st, (s, h, i, o) in stays.items():
        if o and eddx.get(st):
            codes[s].append((o, "ed", eddx[st]))
    preds = {n: chronic_pred(n, P01) for n in ("COPD", "HF", "ASTHMA", "CKD")}
    visits = collections.defaultdict(list)
    V = collections.Counter()
    for st, (s, h, i, o) in stays.items():
        if not i:
            continue
        end = P01.visit_end(o, adm[h][1] if h and h in adm else None)
        cts = [(rad_t[n][0], rad_t[n][1], lab) for n, lab in ext[s] if n in rad_t and P01.in_window(rad_t[n][0], i, end)]
        cv = P01.classify_visit(i, o, cts)
        groups = [n for n, p in preds.items() if P01.prior_available(codes.get(s, []), i, p) is not None]
        key = "+".join(groups) if groups else "NONE_OF_4"
        V[f"visits:{key}:{cv['status']}"] += 1
        if cv["status"] in ("PE_POS", "PE_NEG", "DISCORDANT_FIRST_NEG_LATER_POS"):
            v = {"stay": st, "subject": s, "intime": i, "end": end, "hadm": h, **cv, "label": cv["status"]}
            for gname in (groups or ["NONE_OF_4"]):
                visits[gname].append(v)
            visits["ANY_CHRONIC" if groups else "NONE_OF_4_ALL"].append(v)
            if len(groups) >= 2:
                visits["MULTI_CHRONIC"].append(v)
    P = collections.Counter()
    chosen_all = {}
    for gname, vs in visits.items():
        ch, _stat = P01.choose_visits(vs)
        for v in ch:
            P[f"patients:{gname}:{v['label']}"] += 1
            P[f"patients:{gname}:subsegmental_only"] += v.get("label_subtype") == "SUBSEGMENTAL_ONLY"
            chosen_all[v["stay"]] = v
    # 영상 주문 어휘(선택 방문 창 안 = ED 도착 ~ T1)
    by_subj = collections.defaultdict(list)
    for v in chosen_all.values():
        by_subj[v["subject"]].append(v)
    O, ids = collections.Counter(), {}
    for r in P01._gz(P01.H / "poe.csv.gz", ["poe_id", "subject_id", "ordertime", "order_type", "order_subtype", "transaction_type", "discontinue_of_poe_id",
                                             "discontinued_by_poe_id", "order_status"]):
        if r["subject_id"] not in by_subj or (r["order_type"] or "").lower() != "radiology":
            continue
        t = P01.ts(r["ordertime"])
        for v in by_subj[r["subject_id"]]:
            if t is not None and v["intime"] <= t <= v["t1"]:
                O[f"subtype:{r['order_subtype'] or '(empty)'}"] += 1
                O[f"transaction:{r['transaction_type'] or '(empty)'}"] += 1
                O[f"status:{r['order_status'] or '(empty)'}"] += 1
                O["has_discontinue_of"] += bool(r["discontinue_of_poe_id"])
                O["has_discontinued_by"] += bool(r["discontinued_by_poe_id"])
                ids[r["poe_id"]] = True
    Dn, Dv = collections.Counter(), collections.Counter()
    for r in P01._gz(P01.H / "poe_detail.csv.gz", ["poe_id", "field_name", "field_value"]):
        if r["poe_id"] in ids:
            Dn[r["field_name"] or "(empty)"] += 1
            Dv[f"{r['field_name']}={(r['field_value'] or '')[:80]}"] += 1
    return {"reports": dict(R), "visits": dict(V), "patients": dict(P), "orders": dict(O), "poe_detail_fields": dict(Dn), "poe_detail_values": dict(Dv),
            "n_chosen_visits_any_group": len(chosen_all)}


def public(res):
    return {"reports": mask_counter(res["reports"]), "visits": group_mask(res["visits"], lambda k: k.rsplit(":", 1)[0]),
            "patients": group_mask(res["patients"], lambda k: k.split(":")[1] + (":sub" if k.endswith("subsegmental_only") else "")),   # 아분절 단독은 양성·음성 분할과 별도 묶음
            "orders": mask_counter(res["orders"]),
            "poe_detail_fields": mask_counter(res["poe_detail_fields"]),
            "poe_detail_values": {k: v for k, v in res["poe_detail_values"].items() if v >= MIN and VALUE_FIELD_RX.search(k.split("=", 1)[0])},   # 검사명 항목만·10회 이상
            "n_chosen_visits_any_group": res["n_chosen_visits_any_group"]}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", required=True, metavar="RUN_ID")
    ap.add_argument("--i-have-approval", action="store_true")
    a = ap.parse_args()
    if _GUARD_AT_START is None:
        os.environ.pop("MEDMAP_UNITTEST_NEVER_REALDATA", None)
    import governance_07 as G7
    SEALED.mkdir(mode=0o700, exist_ok=True)
    try:
        G7.G.gate_v5(a.real, a.i_have_approval, SEALED, approval=G7.G.APPROVAL, isolated_output=G7.G.isolated_output_ok(SEALED))
        res = run()
        d = SEALED / a.real
        d.mkdir(mode=0o700)
        fd = os.open(d / "audit07a_sealed.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1, default=str)
        (HERE / "outputs" / f"audit07a_public_{a.real}.json").write_text(json.dumps(public(res), ensure_ascii=False, indent=1), encoding="utf-8")
    except G7.G.Refused as e:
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
