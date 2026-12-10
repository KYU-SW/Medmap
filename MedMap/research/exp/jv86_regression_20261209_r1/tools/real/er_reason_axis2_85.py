"""85회차 ER-REASON 축 2(의료적 지지 방향) 평가 — docs/PREREG_ER85_AXIS2.md 고정 규칙. 제한 자료: safe_run 으로만 실행.
행 단위 결과 = local_protected/er_reason85_axis2_rows.jsonl, 집계 = outputs/real/er_reason85_axis2.json(숫자만)."""
import hashlib, json, math, sys, time
from collections import Counter
from pathlib import Path
H = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(H))
from jv import pipeline as P  # noqa: E402
from jv import differential as DF  # noqa: E402
from vcore import kbx  # noqa: E402
SUP = {"DIRECT_DIAGNOSTIC", "NONSPECIFIC_TRIGGER", "GENERAL_SUPPORT", "RISK_FACTOR", "INDIRECT"}
T = "2026-01-01T10:00:00+00:00"


def code_hash():
    h = hashlib.sha256()
    for p in sorted(list((H / "jv").glob("*.py")) + list((H / "vcore").glob("*.py")) + list((H / "knowledge").rglob("*.yaml"))):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def wilson(k, n):
    if not n:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - w, 3), round(c + w, 3)]


rows = [json.loads(l) for l in (H / "local_protected" / "er_reason85_rows.jsonl").open()]
rows = [r for r in rows if len(r["dz"]) == 1]
packs = P.packs()
out_rows, C = [], Counter()
t0 = time.time()
for i, r in enumerate(rows):
    dz = r["dz"][0]
    label = (packs[dz].get("labels") or [dz])[0]
    dname = kbx.name(DF.pack_cid(dz)) or label
    case = {"case_id": f"er{i}", "judgment": {"disease_text": dname, "stage": "SUSPECTED", "at": T, "reasons": []},
            "records": [{"record_id": f"ev{i}", "text": r["ev"] or "", "observed_at": T, "available_at": T}]}
    try:
        o = P.run2(case, light=True)
        cls = [e["value_class"] for e in o["evidence_value"]]
        pred = "-" if "EXPLICIT_REFUTE" in cls else ("+" if set(cls) & SUP else "ABSTAIN")
        st = None
    except Exception as e:  # noqa: BLE001
        pred, cls, st = "ERROR", [], type(e).__name__
    u = int(r["upd"])
    gold = "+" if u > 0 else ("-" if u < 0 else "0")
    C["n"] += 1
    C[f"pred_{pred}"] += 1
    if pred in ("+", "-"):
        C["covered"] += 1
        C["agree"] += int(pred == gold)
        C["false_support"] += int(pred == "+" and gold == "-")
        C["gold_minus_covered"] += int(gold == "-")
        C[f"pair_{pred}_{gold}"] += 1
    out_rows.append({"i": i, "dz": dz, "gold": gold, "pred": pred, "classes": cls, "err": st, "enc": r["enc"]})
with (H / "local_protected" / "er_reason85_axis2_rows.jsonl").open("w") as f:
    for x in out_rows:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")
cov_enc = len({x["enc"] for x in out_rows if x["pred"] in ("+", "-")})
agg = {"prereg": "docs/PREREG_ER85_AXIS2.md", "code_hash": code_hash(), "n_rows": C["n"], "n_encounters": len({x["enc"] for x in out_rows}),
       "covered_rows": C["covered"], "covered_encounters": cov_enc, "coverage": round(C["covered"] / C["n"], 3) if C["n"] else None,
       "agree_in_covered": C["agree"], "agreement": round(C["agree"] / C["covered"], 3) if C["covered"] else None, "agreement_wilson95": wilson(C["agree"], C["covered"]),
       "false_support": C["false_support"], "false_support_rate_among_gold_minus_covered": round(C["false_support"] / C["gold_minus_covered"], 3) if C["gold_minus_covered"] else None,
       "pred_counts": {k[5:]: v for k, v in C.items() if k.startswith("pred_")}, "confusion_pred_gold": {k[5:]: v for k, v in C.items() if k.startswith("pair_")},
       "gold_counts": dict(Counter(x["gold"] for x in out_rows)), "by_pack": dict(Counter(x["dz"] for x in out_rows)), "sec": round(time.time() - t0),
       "limits": ["사후 전문의 판단 갱신(조건부) — 실제 진료 당시 판단 아님", "시각 정보 없음 — 시점 검증 평가 불가", "행은 같은 진료 안에서 상관(독립 표본 아님)"]}
(H / "outputs" / "real" / "er_reason85_axis2.json").write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding="utf-8")
print("done")
