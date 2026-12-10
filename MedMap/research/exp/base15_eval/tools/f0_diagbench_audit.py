"""BASE-15 트랙 1 — DiagBench 구조·출처·중복 집계(원문 출력 없음, 2026-12-04).
입력: ~/medmap_ext_data/diagbench_raw/*.json (HF Henrychur/DiagBench, MIT).
MIMIC 유래: note_id 앞부분 = subject_id → BASE-12C 분할(DEV/TEST/제외)·TEST2 소속만 집계(봉인 자료 열람 없음 — 분할 id 목록만 대조).
출력: outputs/f0_diagbench_audit.json(집계)."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RAW = Path.home() / "medmap_ext_data" / "diagbench_raw"
B12 = HERE.parent / "base12_eval_design"
FILES = {"MIMICIV": "DiagBench_MIMICIV.json", "PMCOA": "DiagBench_PMCOA.json", "MTSamples": "DiagBench_MTSamples.json", "DDXPlus": "DiagBench_DDXPlus.json"}


def stats(d: dict) -> dict:
    n = len(d)
    keys = Counter(k for v in d.values() for k in v)
    steps = [len(v.get("stepwise_diagnostic_reasoning_timeline_list") or []) for v in d.values()]
    exams = [len(v.get("recommended_exam_names") or []) for v in d.values()]
    rub = [len(v.get("rubrics") or []) for v in d.values()]
    cur = sum(1 for v in d.values() for s in (v.get("stepwise_diagnostic_reasoning_timeline_list") or []) if s.strip().startswith("Current diagnosis"))
    q = lambda xs: {"min": min(xs), "median": sorted(xs)[len(xs) // 2], "max": max(xs)} if xs else {}
    sections = Counter()
    for v in d.values():
        for m in re.finditer(r"(?m)^- ([A-Za-z /]+):", v.get("case_summary", "")):
            sections[m.group(1).strip()] += 1
    return {"n_cases": n, "field_counts": dict(keys), "timeline_steps": q(steps), "exams": q(exams), "rubrics": q(rub),
            "steps_with_current_diagnosis": cur, "case_summary_sections_top": dict(sections.most_common(12)),
            "pertinent_results_keys_median": q([len(v.get("key_pertinent_results_dict") or {}) for v in d.values()])}


def main():
    out = {}
    for name, fn in FILES.items():
        d = json.loads((RAW / fn).read_text(encoding="utf-8"))
        s = stats(d)
        if name == "MIMICIV":
            sys.path.insert(0, str(B12 / "tools"))
            import split_guard_b12c as SG
            import split_guard_test2 as SG2
            sids = [k.split("-")[0] for k in d]
            c = Counter()
            for sid in sids:
                sp = SG.split_of(sid)
                if sp == "DEV" and SG2.is_test2(sid):
                    sp = "TEST2"
                c[sp] += 1
            s["overlap_with_our_splits"] = dict(c)
            s["unique_subjects"] = len(set(sids))
        else:
            s["note_id_examples"] = list(d)[:3]
            s["diagnosis_label_examples"] = [v.get("diagnosis_results") for v in list(d.values())[:8]]
        out[name] = s
    (HERE / "outputs").mkdir(parents=True, exist_ok=True)
    (HERE / "outputs" / "f0_diagbench_audit.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        print(k, {a: b for a, b in v.items() if a not in ("field_counts", "case_summary_sections_top")})


if __name__ == "__main__":
    main()
