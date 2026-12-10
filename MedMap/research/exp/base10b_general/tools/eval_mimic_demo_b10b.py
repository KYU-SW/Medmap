"""BASE-10B MIMIC-IV Demo 2.2 재평가(개발 자료 — BASE-10A 결과를 본 뒤 이 자료로 원인 분석·수정을 했으므로 독립 시험 아님). 사전 등록: docs/PREREG_B10B.md.

  predict --method M --run RUN [--service-dir 폴더] : 예측만. 정답 파일(diagnoses_icd) 열람 차단(감사 훅). 동결 대조 실패 시 예측 거부.
                                                     결과 outputs/mimic/RUN/pred_M.jsonl + pred_M.meta.json(동결 해시·입력 해시·예측 해시)
  score --run RUN                                    : ① 동결 대조(freeze_b10b --check) 실패 → 정답 읽기 전에 종료 코드 2 로 중단
                                                     ② 이 RUN 폴더에서 새로 만든 예측만 채점(필수 방법 전부 있어야 함 — 다른 실행의 예측 재사용 금지)
                                                     ③ 모든 방법의 입력 해시가 같아야 함(같은 환자·같은 시점·같은 입력)
방법(PREREG §2):
  FLAT    A 수정된 독립 단순 진료지침 기준(현재 입원 안 AKI 사건만 · 원본 단위 없는 결과 미사용)
  FLAT0   BASE-10A 의 단순 기준 그대로(결함 수정 전후 비교용 — 성능 비교 대상 아님)
  M10A    B 기존 MedMap BASE-10A(../base10a_general)
  M10B    C BASE-10B(확정 진단 = BASE-10A 판정 + 의심 질환 검토)
  M09·M08 기존 MedMap BASE-09·BASE-08(이전 판 — 회귀 확인)
같은 입력: 입원별 판단 시점(퇴원 시각)까지 가용(storetime ≤ 판단 시점)한 검사(사전 고정 8종). 단위 = 원본 valueuom(없으면 None — 기본 단위 가정 금지)."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
DATA = Path(os.environ.get("MIMIC_DEMO_HOSP", str(Path.home() / "medmap_b10a_data" / "mimic_demo_hosp")))
OUTD = HERE / "outputs" / "mimic"
LABMAP = {50912: "SCR", 50852: "HBA1C", 50931: "GLU", 50924: "FERRITIN", 51222: "HB", 51003: "TNT", 50963: "NTPROBNP", 50889: "CRP"}
LABELS = {"MM:AKI": "급성 신손상", "MM:CKD": "만성 신장병", "MM:T2D": "제2형 당뇨병", "MM:IRON_DEFICIENCY": "철결핍", "MM:IRON_DEFICIENCY_ANEMIA": "철결핍성 빈혈",
          "MM:HEART_FAILURE": "심부전", "MM:MYOCARDIAL_INFARCTION": "급성 심근경색", "MM:PE": "폐색전증", "MM:PNEUMONIA": "폐렴", "MM:COPD": "COPD",
          "MM:COPD_EXACERBATION": "COPD 급성 악화", "MM:LUNG_CANCER": "폐암"}
LAB_EVALUABLE = ("MM:AKI", "MM:CKD", "MM:T2D", "MM:IRON_DEFICIENCY", "MM:IRON_DEFICIENCY_ANEMIA")
ICD = {  # BASE-10A 사전 고정 표 그대로(정답 정의 변경 금지)
    "MM:AKI": ["N17", "584"], "MM:CKD": ["N18", "585"], "MM:T2D": ["E11", "T2D9"], "MM:HEART_FAILURE": ["I50", "428"],
    "MM:PNEUMONIA": ["J12", "J13", "J14", "J15", "J16", "J18", "480", "481", "482", "483", "485", "486"], "MM:PE": ["I26", "4151"],
    "MM:MYOCARDIAL_INFARCTION": ["I21", "I22", "410"], "MM:COPD": ["J44", "4912", "492", "496"], "MM:COPD_EXACERBATION": ["J440", "J441", "49121", "49122"],
    "MM:IRON_DEFICIENCY": ["D50", "E611", "280"], "MM:IRON_DEFICIENCY_ANEMIA": ["D50", "280"], "MM:LUNG_CANCER": ["C34", "1622", "1623", "1624", "1625", "1628", "1629"]}
CRITICAL = ("MM:AKI", "MM:PE", "MM:MYOCARDIAL_INFARCTION", "MM:PNEUMONIA", "MM:HEART_FAILURE", "MM:COPD_EXACERBATION")   # 중요 질환 = 급성(지식 묶음 activity ACUTE + AKI) — 사전 고정
SERVICE = {"M10A": "../base10a_general", "M10B": ".", "M09": "../base09_general", "M08": "../base08_cdss"}
REQUIRED = ("FLAT", "FLAT0", "M10A", "M10B")      # 필수 비교 방법(A·참고·B·C)
OPTIONAL = ("M09", "M08")                        # 이전 판 참고(회귀 확인) — 그 RUN 에 있으면 같은 검사 후 채점. BASE-09 는 지침 원문 사본이 없으면 실행 불가(보존 코드 무수정)
SEED = 20261201


def _ts(s):
    return datetime.fromisoformat(str(s)).replace(tzinfo=timezone.utc)


def protected_subjects(subjects):
    reg = json.loads((EXP / "base07b2_aki_state" / "EXCLUSION_REGISTRY.json").read_text(encoding="utf-8"))
    hs = {e["subject_hash"] for e in reg["entries"]}
    return {s for s in subjects if hashlib.sha256(("B07B2-EXCL|" + str(s)).encode()).hexdigest()[:16] in hs}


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
    reqs, n_unit_missing = [], 0
    for a in ad.sort_values(["subject_id", "admittime"]).itertuples():
        if a.subject_id in prot:
            continue
        T = _ts(a.dischtime)
        labs = []
        for r in by[a.subject_id]:
            if not isinstance(r.storetime, str):
                continue
            c, s = _ts(r.charttime), _ts(r.storetime)
            if s > T or c > T or c < T - timedelta(days=730):
                continue
            unit = r.valueuom if isinstance(r.valueuom, str) and r.valueuom.strip() else None     # BASE-10B 수정: 원본 단위 없으면 None(기본 단위 가정 금지)
            n_unit_missing += unit is None
            x = {"test": LABMAP[r.itemid], "value": float(r.valuenum), "unit": unit, "collected_at": c.isoformat(), "available_at": s.isoformat()}
            if not (math.isnan(r.ref_range_lower) or math.isnan(r.ref_range_upper)):
                x["ref"] = [float(r.ref_range_lower), float(r.ref_range_upper)]
            if x["test"] == "TNT":
                x["method"] = "cTnT(MIMIC 51003 — 고감도 여부 미확인)"
            labs.append(x)
        aa, ay, g = age[a.subject_id]
        reqs.append({"hadm_id": int(a.hadm_id), "subject_id": int(a.subject_id),
                     "req": {"patient_id": f"S{a.subject_id}", "as_of": T.isoformat(), "encounter_start": _ts(a.admittime).isoformat(),
                             "demographics": {"age": int(min(aa + (T.year - ay), 120)), "sex": "M" if g == "M" else "F"},
                             "labs": labs, "working_diagnoses": [{"label": v, "entered_at": T.isoformat()} for v in LABELS.values()]}})
    return reqs, sorted(prot), n_unit_missing


# ── 단순 진료지침 기준(엔진 미사용 · 닫힌 세계) ──
def _egfr(scr, age, sex):
    k, a = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    return 142 * min(scr / k, 1) ** a * max(scr / k, 1) ** -1.200 * 0.9938 ** age * (1.012 if sex == "F" else 1)


UNIT_OK = {"SCR": "mg/dl", "HBA1C": "%", "GLU": "mg/dl", "FERRITIN": "ng/ml", "HB": "g/dl", "TNT": "ng/ml", "NTPROBNP": "pg/ml", "CRP": "mg/l"}


def flat(req, fixed=True):
    """fixed=True(A, BASE-10B): ① AKI = 현재 입원(encounter_start~판단 시점) 안에서 끝나는 SCr 상승만 ② 원본 단위가 기대 단위가 아니면(없음 포함) 사용 안 함.
    fixed=False = BASE-10A 의 C 그대로(전 기간 SCr 쌍 — 100일 전 회복된 AKI 도 양성)."""
    T = _ts(req["as_of"]) if isinstance(req["as_of"], str) else req["as_of"]
    L = defaultdict(list)
    for x in req["labs"]:
        if fixed and str(x.get("unit") or "").strip().lower() != UNIT_OK.get(x["test"]):
            continue
        L[x["test"]].append((datetime.fromisoformat(x["collected_at"]), x["value"], x.get("ref")))
    for k in L:
        L[k].sort()
    out = {}
    s = L["SCR"]
    t0 = datetime.fromisoformat(req["encounter_start"]) if fixed and req.get("encounter_start") else None
    out["MM:AKI"] = any(((v2 - v1 >= 0.3 and timedelta(0) < t2 - t1 <= timedelta(hours=48)) or (v2 >= 1.5 * v1 and timedelta(0) < t2 - t1 <= timedelta(days=7)))
                        and (t0 is None or t0 <= t2 <= T) for t1, v1, _ in s for t2, v2, _ in s)
    age, sex = req["demographics"]["age"], req["demographics"]["sex"]
    low = [t for t, v, _ in s if _egfr(v, age, sex) < 60]
    out["MM:CKD"] = bool(low) and (max(low) - min(low)) >= timedelta(days=90)
    ab = [t for t, v, _ in L["HBA1C"] if v >= 6.5]
    out["MM:T2D"] = len(set(ab)) >= 2
    fer = L["FERRITIN"][-1] if L["FERRITIN"] else None
    idf = bool(fer and fer[2] and fer[1] < fer[2][0])
    out["MM:IRON_DEFICIENCY"] = idf
    hb = L["HB"][-1] if L["HB"] else None
    out["MM:IRON_DEFICIENCY_ANEMIA"] = idf and bool(hb and hb[2] and hb[1] < hb[2][0])
    for c in ("MM:HEART_FAILURE", "MM:MYOCARDIAL_INFARCTION", "MM:PE", "MM:PNEUMONIA", "MM:COPD", "MM:COPD_EXACERBATION", "MM:LUNG_CANCER"):
        out[c] = False
    return {c: ("CRITERIA_MET" if v else "CRITERIA_NOT_MET") for c, v in out.items()}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _freeze_check():
    import subprocess
    fz = subprocess.run([sys.executable, "-I", str(HERE / "tools" / "freeze_b10b.py"), "--check"], capture_output=True, text=True)
    return fz.returncode == 0, json.loads(fz.stdout or "{}"), fz.stderr[-500:]


def predict(method, run, service_dir):
    import builtins
    real_open = builtins.open

    def guard(event, args):
        if event == "open" and args and "diagnoses_icd" in str(args[0]):
            raise PermissionError("정답 파일 열람 차단(예측 단계)")
    sys.addaudithook(guard)
    ok, fz, err = _freeze_check()
    if not ok:
        print("FREEZE_CHECK_FAILED — 예측 거부", fz, err, file=sys.stderr)
        raise SystemExit(2)
    reqs, prot, n_unit_missing = build_requests()
    in_hash = _sha(json.dumps([x["req"] for x in reqs], sort_keys=True, ensure_ascii=False).encode())
    od = OUTD / run
    od.mkdir(parents=True, exist_ok=True)
    if (od / f"pred_{method}.jsonl").exists():
        raise SystemExit(f"이미 예측 있음(덮어쓰지 않음): {od / f'pred_{method}.jsonl'}")
    S = None
    if method not in ("FLAT", "FLAT0"):
        sd = Path(service_dir or (HERE / SERVICE[method])).resolve()
        sys.path.insert(0, str(sd))
        try:
            import b09paths  # noqa: F401
        except ImportError:
            pass
        S = __import__("service_b09" if (sd / "service_b09.py").exists() else "service_b08")
    rows = []
    for i, x in enumerate(reqs):
        extra = {}
        if method in ("FLAT", "FLAT0"):
            pred = flat(x["req"], fixed=(method == "FLAT"))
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
                if method == "M10B":
                    sv = S.suspicion_view(v, r, case)
                    extra = {"suspicion": {c: sv["by_disease"][c]["state"] for c in LABELS if c in sv["by_disease"]},
                             "candidates": [[x2["concept"], x2["tier"]] for x2 in sv["candidates"]],
                             "n_actions": sum(len(s["actions"]) for s in sv["by_disease"].values()),
                             "n_safety_actions": sum(len(s["safety_actions"]) for s in sv["by_disease"].values()),
                             "actions": {c: [a["kind"] for a in s["actions"] + s["safety_actions"]] for c, s in sv["by_disease"].items() if s["actions"] or s["safety_actions"]}}
        rows.append({"hadm_id": x["hadm_id"], "subject_id": x["subject_id"], "n_labs": len(x["req"]["labs"]), "pred": pred, **extra})
        if i % 50 == 0:
            print(method, i, len(reqs), flush=True)
    p = od / f"pred_{method}.jsonl"
    with real_open(p, "w", encoding="utf-8") as f:
        for r_ in rows:
            f.write(json.dumps(r_, ensure_ascii=False) + "\n")
    meta = {"method": method, "run": run, "pred_sha256": _sha(p.read_bytes()), "input_sha256": in_hash, "freeze": fz, "n_rows": len(rows),
            "protected_excluded": len(prot), "lab_rows_unit_missing": n_unit_missing, "created_at": datetime.now(timezone.utc).isoformat()}
    (od / f"pred_{method}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", p, len(rows), meta["pred_sha256"][:16], "input", in_hash[:16])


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


def _boot(by_subject, fn, n=2000, seed=SEED):
    rnd = random.Random(seed)
    subs = sorted(by_subject)
    vals = []
    for _ in range(n):
        smp = [r for s in (rnd.choice(subs) for _ in subs) for r in by_subject[s]]
        m = fn(smp)
        if m is not None:
            vals.append(m)
    if not vals:
        return None
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)]


def _topk_hit(cands, positives, k):
    """묶음(tier) 순위 — 묶음 안 순서 없음. (낙관, 비관, 기대값[무작위 동률 순서]) 반환."""
    tiers = defaultdict(list)
    for c, t in cands:
        tiers[t].append(c)
    slots, p_nohit, opt, pes = k, 1.0, False, False
    for t in sorted(tiers):
        g = tiers[t]
        npos = sum(c in positives for c in g)
        if slots <= 0:
            break
        if len(g) <= slots:
            if npos:
                return 1.0, 1.0, 1.0
            slots -= len(g)
            continue
        opt = opt or npos > 0
        pes = pes or (len(g) - npos) < slots
        p_nohit *= comb(len(g) - npos, slots) / comb(len(g), slots)
        slots = 0
    return float(opt), float(pes), 1.0 - p_nohit


def score(run):
    ok, fz, err = _freeze_check()
    if not ok:                                                     # BASE-10B 수정: 동결 불일치 → 정답 접근 전 즉시 중단
        print(json.dumps({"FREEZE_CHECK_FAILED": fz, "stderr": err}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
    od = OUTD / run
    metas = {}
    methods = list(REQUIRED) + [m for m in OPTIONAL if (od / f"pred_{m}.jsonl").exists()]
    for m in methods:
        p, mp = od / f"pred_{m}.jsonl", od / f"pred_{m}.meta.json"
        if not p.exists() or not mp.exists():
            raise SystemExit(f"이 실행({run})의 예측 없음: {m} — 다른 실행의 예측을 재사용하지 않음")
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if _sha(p.read_bytes()) != meta["pred_sha256"]:
            raise SystemExit(f"예측 파일 변경됨 {m}")
        if meta["freeze"].get("digest") != fz.get("digest"):
            raise SystemExit(f"예측 시점 동결 해시와 채점 시점 해시 다름 {m}")
        metas[m] = meta
    if len({m["input_sha256"] for m in metas.values()}) != 1:
        raise SystemExit("방법별 입력이 다름(같은 입력 원칙 위반)")
    import pandas as pd
    dx = pd.read_csv(DATA / "diagnoses_icd.csv.gz", dtype=str)
    codes = defaultdict(set)
    for r in dx.itertuples():
        c = r.icd_code
        if r.icd_version == "9" and c.startswith("250") and len(c) >= 5 and c[4] in "02":
            codes[int(r.hadm_id)].add("T2D9")
        codes[int(r.hadm_id)].add(c)

    def ref(h, c):
        return any(x.startswith(p) for x in codes[h] for p in ICD[c])

    out = {"run": run, "freeze": fz, "freeze_ok": True, "input_sha256": next(iter(metas.values()))["input_sha256"], "metas": metas,
           "reference": "퇴원 진단 ICD(입원 단위) — 코드 기반 일치도(의사 확정 진단과 같지 않음, 불완전 참조)", "data_status": "개발 자료(BASE-10A 결과 확인 뒤 원인 분석에 사용 — 독립 시험 아님)",
           "confirm_task": {}, "suspicion_task": {}}
    out["methods_scored"] = methods
    preds = {}
    for m in methods:
        rows = [json.loads(x) for x in (od / f"pred_{m}.jsonl").read_text(encoding="utf-8").splitlines()]
        preds[m] = rows
        res = {}
        for c in LABELS:
            allr = [(_cat(r["pred"][c]), ref(r["hadm_id"], c), r["subject_id"]) for r in rows]
            n = len(allr)
            app = [(p_, y, s) for p_, y, s in allr if p_ in ("POS", "NEG")]
            byS, byA = defaultdict(list), defaultdict(list)
            for p_, y, s in allr:
                byS[s].append((p_, y))
            for p_, y, s in app:
                byA[s].append((p_, y))
            mt = _metrics([(p_, y) for p_, y, _ in allr])
            res[c] = {"reference_positive": sum(y for _, y, _ in allr), "n": n, "applicable_rate": len(app) / n, "deferral_rate": sum(p_ == "DEFER" for p_, _, _ in allr) / n,
                      "all_denominator_deferral_as_negative": {**mt, "ci95_sensitivity": _boot(byS, lambda x: _metrics(x)["sensitivity"]),
                                                               "ci95_specificity": _boot(byS, lambda x: _metrics(x)["specificity"]), "ci95_f1": _boot(byS, lambda x: _metrics(x)["f1"])},
                      "applicable_subset": _metrics([(p_, y) for p_, y, _ in app])}
        for grp, cs in (("pooled_lab_evaluable", LAB_EVALUABLE), ("pooled_all_12", tuple(LABELS))):
            allr = [(_cat(r["pred"][c]), ref(r["hadm_id"], c), r["subject_id"]) for r in rows for c in cs]
            byS = defaultdict(list)
            for p_, y, s in allr:
                byS[s].append((p_, y))
            app = [(p_, y) for p_, y, _ in allr if p_ in ("POS", "NEG")]
            res[grp] = {**_metrics([(p_, y) for p_, y, _ in allr]), "deferral_rate": sum(p_ == "DEFER" for p_, _, _ in allr) / len(allr),
                        "applicable_rate": len(app) / len(allr), "applicable_subset": _metrics(app),
                        "ci95_sensitivity": _boot(byS, lambda x: _metrics(x)["sensitivity"]), "ci95_specificity": _boot(byS, lambda x: _metrics(x)["specificity"]),
                        "ci95_f1": _boot(byS, lambda x: _metrics(x)["f1"])}
        out["confirm_task"][m] = {"n_admissions": len(rows), "n_subjects": len({r["subject_id"] for r in rows}), "per_disease": res}
    # ── 의심 질환 탐지 과제(코드 기반 탐지 일치도) — 후보 = 진단 기준 충족(1묶음) + 의심 근거 있음(2묶음, M10B 만). 다른 방법의 후보 = 기준 충족만 ──
    for m in methods:
        rows = preds[m]
        per = []
        for r in rows:
            if m == "M10B":
                cands = [tuple(x) for x in r["candidates"]]
            else:
                cands = [(c, 1) for c in LABELS if _cat(r["pred"][c]) == "POS"]
            pos = {c for c in LABELS if ref(r["hadm_id"], c)}
            per.append({"s": r["subject_id"], "h": r["hadm_id"], "cands": cands, "pos": pos,
                        "n_actions": r.get("n_actions", 0), "n_safety": r.get("n_safety_actions", 0),
                        "susp": r.get("suspicion") or {}})

        def inc(xs, cs=tuple(LABELS)):
            num = sum(1 for x in xs for c in x["pos"] if c in cs and c in {a for a, _ in x["cands"]})
            den = sum(1 for x in xs for c in x["pos"] if c in cs)
            return num / den if den else None

        def false_alarm(xs, cs=tuple(LABELS)):
            num = sum(1 for x in xs for c in cs if c not in x["pos"] and c in {a for a, _ in x["cands"]})
            den = sum(1 for x in xs for c in cs if c not in x["pos"])
            return num / den if den else None
        byS = defaultdict(list)
        for x in per:
            byS[x["s"]].append(x)
        withpos = [x for x in per if x["pos"]]
        tk = {}
        for k in (1, 3):
            hits = [_topk_hit(x["cands"], x["pos"], k) for x in withpos]
            tk[f"top{k}"] = {"optimistic": sum(h[0] for h in hits) / len(hits), "pessimistic": sum(h[1] for h in hits) / len(hits),
                             "expected_random_ties": sum(h[2] for h in hits) / len(hits), "n_admissions_with_reference": len(hits)}
        perd = {}
        for c in LABELS:
            refpos = [x for x in per if c in x["pos"]]
            perd[c] = {"reference_positive": len(refpos), "candidate_inclusion": inc(per, (c,)), "false_alert_rate": false_alarm(per, (c,)),
                       "suspicion_state_counts_ref_pos": ({st: sum(1 for x in refpos if x["susp"].get(c) == st) for st in ("SUPPORTED", "INFO_NEEDED", "WEAK", "NOT_ASSESSABLE")}
                                                          if m == "M10B" else None)}
        n = len(per)
        out["suspicion_task"][m] = {
            "candidate_inclusion_all12": inc(per), "ci95_candidate_inclusion_all12": _boot(byS, lambda xs: inc(xs)),
            "candidate_inclusion_lab_evaluable": inc(per, LAB_EVALUABLE),
            "critical_miss_rate": (lambda v: None if v is None else 1 - v)(inc(per, CRITICAL)), "critical_set": list(CRITICAL),
            "false_alert_rate_all12": false_alarm(per), "ci95_false_alert_rate_all12": _boot(byS, lambda xs: false_alarm(xs)),
            "candidates_per_admission": sum(len(x["cands"]) for x in per) / n,
            "actions_per_admission": sum(x["n_actions"] for x in per) / n, "safety_actions_per_admission": sum(x["n_safety"] for x in per) / n,
            "deferral_rate_suspicion": (sum(1 for x in per for c in LABELS if x["susp"].get(c) in ("INFO_NEEDED", "NOT_ASSESSABLE")) / (n * len(LABELS))
                                        if m == "M10B" else None),
            **tk, "per_disease": perd,
            "note": "참조 = 퇴원 진단 코드 → '코드 기반 탐지 일치도'. 임상적으로 적절한 의심·검사 권고인지(전문가 정답)는 평가 불가."}
    p = od / "score_b10b.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for m in methods:
        c = out["confirm_task"][m]["per_disease"]["pooled_lab_evaluable"]
        s = out["suspicion_task"][m]
        print(m, "confirm5", round(c["sensitivity"] or 0, 3), round(c["specificity"] or 0, 3), round(c["f1"] or 0, 3), "defer", round(c["deferral_rate"], 3),
              "| susp incl", round(s["candidate_inclusion_all12"] or 0, 3), "FA", round(s["false_alert_rate_all12"] or 0, 4), "cand/adm", round(s["candidates_per_admission"], 2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["predict", "score"])
    ap.add_argument("--method", default="M10B")
    ap.add_argument("--run", required=True)
    ap.add_argument("--service-dir", default=None)
    a = ap.parse_args()
    if a.mode == "predict":
        if a.method not in REQUIRED + OPTIONAL:
            raise SystemExit(f"방법 {a.method} 없음")
        predict(a.method, a.run, a.service_dir)
    else:
        score(a.run)
