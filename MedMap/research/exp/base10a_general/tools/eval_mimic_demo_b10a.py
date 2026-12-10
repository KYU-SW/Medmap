"""BASE-10A 독립 자료 평가 — MIMIC-IV Clinical Database Demo 2.2(공개). 사전 등록: docs/PREREG_B10A.md §2.

  predict --method G|B|A|C [--service-dir 폴더]  : 예측만(정답 파일 diagnoses_icd 열람 차단 — 감사 훅). 결과 outputs/mimic/pred_<method>.jsonl(+sha256)
  score                                          : 동결 대조(freeze_b10a --check) 뒤 정답(ICD) 읽어 채점 → outputs/mimic/score_b10a.json
방법: G 범용 MedMap BASE-10A · B BASE-09 · A BASE-08 · C 독립 단순 지침 기준(이 파일, 엔진 미사용 · 닫힌 세계 — 자료 없음 = 미충족).
같은 입력: 입원별 판단 시점(퇴원 시각)까지 가용(storetime ≤ 판단 시점)한 검사(사전 고정 8종). 관찰(증상·영상·병리) 없음."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
import os  # noqa: E402
DATA = Path(os.environ.get("MIMIC_DEMO_HOSP", str(Path.home() / "medmap_b10a_data" / "mimic_demo_hosp")))     # 공개 데모 hosp 표(scripts/fetch_mimic_demo.sh)
OUTD = HERE / "outputs" / "mimic"
LABMAP = {50912: ("SCR", "mg/dL"), 50852: ("HBA1C", "%"), 50931: ("GLU", "mg/dL"), 50924: ("FERRITIN", "ng/mL"), 51222: ("HB", "g/dL"),
          51003: ("TNT", "ng/mL"), 50963: ("NTPROBNP", "pg/mL"), 50889: ("CRP", "mg/L")}
LABELS = {"MM:AKI": "급성 신손상", "MM:CKD": "만성 신장병", "MM:T2D": "제2형 당뇨병", "MM:IRON_DEFICIENCY": "철결핍", "MM:IRON_DEFICIENCY_ANEMIA": "철결핍성 빈혈",
          "MM:HEART_FAILURE": "심부전", "MM:MYOCARDIAL_INFARCTION": "급성 심근경색", "MM:PE": "폐색전증", "MM:PNEUMONIA": "폐렴", "MM:COPD": "COPD",
          "MM:COPD_EXACERBATION": "COPD 급성 악화", "MM:LUNG_CANCER": "폐암"}
LAB_EVALUABLE = ("MM:AKI", "MM:CKD", "MM:T2D", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA")      # 사전 등록: 검사만으로 기준 판정 가능한 질환
ICD = {  # 사전 고정(PREREG §2) — 접두 일치. T2D ICD-9 = 250.x0/250.x2(제2형·미상형)
    "MM:AKI": ["N17", "584"], "MM:CKD": ["N18", "585"], "MM:T2D": ["E11", "T2D9"], "MM:HEART_FAILURE": ["I50", "428"],
    "MM:PNEUMONIA": ["J12", "J13", "J14", "J15", "J16", "J18", "480", "481", "482", "483", "485", "486"], "MM:PE": ["I26", "4151"],
    "MM:MYOCARDIAL_INFARCTION": ["I21", "I22", "410"], "MM:COPD": ["J44", "4912", "492", "496"], "MM:COPD_EXACERBATION": ["J440", "J441", "49121", "49122"],
    "MM:IRON_DEFICIENCY": ["D50", "E611", "280"], "MM:IRON_DEFICIENCY_ANEMIA": ["D50", "280"], "MM:LUNG_CANCER": ["C34", "1622", "1623", "1624", "1625", "1628", "1629"]}


def _ts(s):
    return datetime.fromisoformat(str(s)).replace(tzinfo=timezone.utc)


def protected_subjects(subjects):
    reg = json.loads((EXP / "base07b2_aki_state" / "EXCLUSION_REGISTRY.json").read_text(encoding="utf-8"))
    hs = {e["subject_hash"] for e in reg["entries"]}
    return {s for s in subjects if hashlib.sha256(("B07B2-EXCL|" + str(s)).encode()).hexdigest()[:16] in hs}


def pyaki_dev_subjects():
    import csv
    import pandas as pd
    pd_dir = Path(os.environ.get("PYAKI_DATA", str(Path.home() / "medmap_b07b_data" / "pyaki_data")))
    if not pd_dir.exists():
        return set()                                              # pyAKI 공개 자료 없음 — AKI 개발 노출 표시만 생략(점수 무관)
    x = next(pd_dir.rglob("*.xlsx"))
    stays = set(pd.read_excel(x)["stay_id"].astype(int))
    with gzip.open(Path(os.environ.get("MIMIC_DEMO_ICU", str(Path.home() / "medmap_b07b_data" / "mimic_demo_icu"))) / "icustays.csv.gz", "rt") as f:
        return {int(r["subject_id"]) for r in csv.DictReader(f) if int(r["stay_id"]) in stays}


def build_requests():
    import pandas as pd
    ad = pd.read_csv(DATA / "admissions.csv.gz")
    pt = pd.read_csv(DATA / "patients.csv.gz")
    lab = pd.read_csv(DATA / "labevents.csv.gz", usecols=["subject_id", "itemid", "charttime", "storetime", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper"])
    lab = lab[lab.itemid.isin(LABMAP) & lab.valuenum.notna()]
    prot = protected_subjects(set(ad.subject_id))
    age = {r.subject_id: (r.anchor_age, r.anchor_year, r.gender) for r in pt.itertuples()}
    by = defaultdict(list)
    for r in lab.itertuples():
        by[r.subject_id].append(r)
    reqs = []
    for a in ad.sort_values(["subject_id", "admittime"]).itertuples():
        if a.subject_id in prot:
            continue
        T = _ts(a.dischtime)
        labs = []
        for r in by[a.subject_id]:
            if not isinstance(r.storetime, str):
                continue                                                  # 가용 시각 없음 — 사용 안 함
            c, s = _ts(r.charttime), _ts(r.storetime)
            if s > T or c > T or c < T - timedelta(days=730):
                continue
            test, unit = LABMAP[r.itemid]
            x = {"test": test, "value": float(r.valuenum), "unit": r.valueuom if isinstance(r.valueuom, str) else unit, "collected_at": c.isoformat(), "available_at": s.isoformat()}
            if not (math.isnan(r.ref_range_lower) or math.isnan(r.ref_range_upper)):
                x["ref"] = [float(r.ref_range_lower), float(r.ref_range_upper)]
            if test == "TNT":
                x["method"] = "cTnT(MIMIC 51003 — 고감도 여부 미확인)"
            labs.append(x)
        aa, ay, g = age[a.subject_id]
        yr = T.year
        reqs.append({"hadm_id": int(a.hadm_id), "subject_id": int(a.subject_id),
                     "req": {"patient_id": f"S{a.subject_id}", "as_of": T.isoformat(), "demographics": {"age": int(min(aa + (yr - ay), 120)), "sex": "M" if g == "M" else "F"},
                             "labs": labs, "working_diagnoses": [{"label": v, "entered_at": T.isoformat()} for v in LABELS.values()]}})
    return reqs, sorted(prot)


# ── C: 독립 단순 지침 기준(닫힌 세계, 엔진 미사용) ──
def _egfr(scr, age, sex):
    k, a = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    return 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.200 * 0.9938 ** age * (1.012 if sex == "F" else 1)


def flat(req):
    T = _ts(req["as_of"]) if isinstance(req["as_of"], str) else req["as_of"]
    L = defaultdict(list)
    for x in req["labs"]:
        L[x["test"]].append((datetime.fromisoformat(x["collected_at"]), x["value"], x.get("ref")))
    for k in L:
        L[k].sort()
    out = {}
    s = L["SCR"]
    aki = any((v2 - v1 >= 0.3 and timedelta(0) < t2 - t1 <= timedelta(hours=48)) or (v2 >= 1.5 * v1 and timedelta(0) < t2 - t1 <= timedelta(days=7)) for t1, v1, _ in s for t2, v2, _ in s)
    out["MM:AKI"] = aki
    age, sex = req["demographics"]["age"], req["demographics"]["sex"]
    low = [t for t, v, _ in s if _egfr(v, age, sex) < 60]
    out["MM:CKD"] = bool(low) and (max(low) - min(low)) >= timedelta(days=90)
    ab = [t for t, v, _ in L["HBA1C"] if v >= 6.5]
    out["MM:T2D"] = len(set(ab)) >= 2                                     # 혈당은 공복 표지 없음·증상 자료 없음 → A1C 2회(다른 시각)만
    fer = L["FERRITIN"][-1] if L["FERRITIN"] else None
    idf = bool(fer and fer[2] and fer[1] < fer[2][0])
    out["MM:IRON_DEFICIENCY"] = idf
    hb = L["HB"][-1] if L["HB"] else None
    out["MM:IRON_DEFICIENCY_ANEMIA"] = idf and bool(hb and hb[2] and hb[1] < hb[2][0])
    for c in ("MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION", "MM:PE", "MM:PNEUMONIA", "MM:COPD", "MM:COPD_EXACERBATION", "MM:LUNG_CANCER"):
        out[c] = False                                                     # 증상·영상·병리 자료 없음 → 닫힌 세계에서 미충족
    return {c: ("CRITERIA_MET" if v else "CRITERIA_NOT_MET") for c, v in out.items()}


def predict(method, service_dir):
    import builtins
    import io
    import os
    real_open = builtins.open

    def guard(event, args):
        if event == "open" and args and "diagnoses_icd" in str(args[0]):
            raise PermissionError("정답 파일 열람 차단(예측 단계)")
    sys.addaudithook(guard)
    reqs, prot = build_requests()
    OUTD.mkdir(parents=True, exist_ok=True)
    if method != "C":
        sys.path.insert(0, str(Path(service_dir).resolve()))
        try:
            import b09paths  # noqa: F401
        except ImportError:
            pass
        S = __import__("service_b09" if (Path(service_dir) / "service_b09.py").exists() else "service_b08")
    rows = []
    for i, x in enumerate(reqs):
        if method == "C":
            pred = flat(x["req"])
        else:
            case = S.to_case(json.loads(json.dumps(x["req"])))
            v, r, blocked = S._run(case)
            pred = {}
            if blocked:
                pred = {c: "BLOCKED" for c in LABELS}
            else:
                lab2c = {lb: c for c, lb in LABELS.items()}
                for b in v["reviews"]:
                    c = lab2c.get(b["label"])
                    if c:
                        pred[c] = b["existence"]["status"]
                for c in LABELS:
                    pred.setdefault(c, "NOT_EVALUABLE")
        rows.append({"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "n_labs": len(x["req"]["labs"]), "pred": pred})
        if i % 25 == 0:
            print(method, i, len(reqs), flush=True)
    p = OUTD / f"pred_{method}.jsonl"
    with real_open(p, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    (OUTD / f"pred_{method}.sha256").write_text(h, encoding="utf-8")
    print("written", p, len(rows), "protected_excluded", len(prot), h[:16])


def _cat(s):
    s = str(s)
    if s.startswith(("CRITERIA_MET", "CHRONICITY_CRITERIA_MET")):
        return "POS"
    if s.startswith(("CRITERIA_NOT_MET", "GUIDELINE_REJECTION")):
        return "NEG"
    if s.startswith(("NOT_EVALUABLE", "BLOCKED")):
        return "NA"
    return "DEFER"


def _metrics(rows):
    tp = sum(1 for p, y in rows if p == "POS" and y)
    fp = sum(1 for p, y in rows if p == "POS" and not y)
    fn = sum(1 for p, y in rows if p != "POS" and y)
    tn = sum(1 for p, y in rows if p != "POS" and not y)
    sens = tp / (tp + fn) if tp + fn else None
    spec = tn / (tn + fp) if tn + fp else None
    prec = tp / (tp + fp) if tp + fp else None
    f1 = 2 * prec * sens / (prec + sens) if prec and sens else (0.0 if prec == 0 or sens == 0 else None)
    return {"n": len(rows), "pos": tp + fn, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "sensitivity": sens, "specificity": spec, "precision": prec,
            "accuracy": (tp + tn) / len(rows) if rows else None, "f1": f1}


def _boot(rows_by_subject, key, n=2000, seed=20261201):
    rnd = random.Random(seed)
    subs = sorted(rows_by_subject)
    vals = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in rows_by_subject[s]]
        m = _metrics(smp)[key]
        if m is not None:
            vals.append(m)
    if not vals:
        return None
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)]


def score():
    import subprocess
    import pandas as pd
    fz = subprocess.run([sys.executable, "-I", str(HERE / "tools" / "freeze_b10a.py"), "--check"], capture_output=True, text=True)
    dx = pd.read_csv(DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)
    ref = lambda h, c: any(x.startswith(p) for x in codes[h] for p in ICD[c])  # noqa: E731
    dev = pyaki_dev_subjects()
    out = {"freeze_check": json.loads(fz.stdout or "{}"), "freeze_ok": fz.returncode == 0, "reference": "퇴원 진단 ICD(입원 단위) — 불완전 참조, 지침 알고리즘과 독립",
           "aki_dev_exposed_subjects": len(dev), "methods": {}}
    for m in ("G", "B", "A", "C"):
        p = OUTD / f"pred_{m}.jsonl"
        if not p.exists():
            continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != (OUTD / f"pred_{m}.sha256").read_text().strip():
            raise SystemExit(f"예측 파일 변경됨 {m}")
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
        res = {}
        for c in LABELS:
            allr = [(_cat(r["pred"][c]), ref(r["hadm_id"], c), r["subject_id"]) for r in rows]
            n = len(allr)
            app = [(p_, y, s) for p_, y, s in allr if p_ in ("POS", "NEG")]
            byS = defaultdict(list)
            for p_, y, s in allr:
                byS[s].append((p_, y))
            byA = defaultdict(list)
            for p_, y, s in app:
                byA[s].append((p_, y))
            mt = _metrics([(p_, y) for p_, y, _ in allr])
            res[c] = {"reference_positive": sum(y for _, y, _ in allr), "n": n,
                      "supported": sum(p_ != "NA" for p_, _, _ in allr) / n, "applicable_rate": len(app) / n,
                      "deferral_rate": sum(p_ == "DEFER" for p_, _, _ in allr) / n,
                      "applicable_rate_among_ref_pos": (sum(1 for p_, y, _ in app if y) / max(1, sum(y for _, y, _ in allr))),
                      "all_denominator_deferral_as_negative": {**mt, "ci95_sensitivity": _boot(byS, "sensitivity"), "ci95_specificity": _boot(byS, "specificity"),
                                                               "ci95_f1": _boot(byS, "f1")},
                      "applicable_subset": {**_metrics([(p_, y) for p_, y, _ in app]), "ci95_sensitivity": _boot(byA, "sensitivity") if app else None,
                                            "ci95_specificity": _boot(byA, "specificity") if app else None},
                      "dev_exposed": c == "MM:AKI"}
        for grp, cs in (("pooled_lab_evaluable", LAB_EVALUABLE), ("pooled_all_12", tuple(LABELS))):
            allr = [(_cat(r["pred"][c]), ref(r["hadm_id"], c), r["subject_id"]) for r in rows for c in cs]
            byS = defaultdict(list)
            for p_, y, s in allr:
                byS[s].append((p_, y))
            res[grp] = {**_metrics([(p_, y) for p_, y, _ in allr]), "deferral_rate": sum(p_ == "DEFER" for p_, _, _ in allr) / len(allr),
                        "applicable_rate": sum(p_ in ("POS", "NEG") for p_, _, _ in allr) / len(allr),
                        "ci95_sensitivity": _boot(byS, "sensitivity"), "ci95_specificity": _boot(byS, "specificity"), "ci95_f1": _boot(byS, "f1")}
        out["methods"][m] = {"n_admissions": len(rows), "n_subjects": len({r["subject_id"] for r in rows}), "per_disease": res}
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "score_b10a.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for m, v in out["methods"].items():
        print(m, v["n_admissions"], {c: (round(x["all_denominator_deferral_as_negative"]["sensitivity"] or 0, 2) if "all_denominator_deferral_as_negative" in x else None,
                                         round(x.get("deferral_rate", 0), 2)) for c, x in v["per_disease"].items() if c in LAB_EVALUABLE})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["predict", "score"])
    ap.add_argument("--method", default="G")
    ap.add_argument("--service-dir", default=str(HERE))
    a = ap.parse_args()
    predict(a.method, a.service_dir) if a.mode == "predict" else score()
