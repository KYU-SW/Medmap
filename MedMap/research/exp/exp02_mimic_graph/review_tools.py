"""EXP-02 영상 문장 80개 수동 검토 도구(로컬 전용, 세션 비열람).

make  : 기존 검토표(v1 자동 판정) → v2 검토표(SEALED). v1·v2 자동 판정과 사람 입력 칸을 분리. 공개 = 상태·유형 집계만.
score : 사람 입력이 채워진 검토표 → 혼동행렬·오류 유형(공개 = 집계). 입력이 없으면 REVIEW_PENDING(검증 완료 아님).

주의: 같은 80문장을 보고 규칙을 고치면 이후 같은 80문장 결과는 독립 성능이 아니다(score 출력에 고정 표시).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import mimic_adapter as A
from mimic_paths import SEALED

LABELS = ("POSITIVE", "NEGATIVE", "UNCERTAIN")
HUMAN_COLS = ["human_status", "human_category", "expert_needed", "reviewer", "review_date", "note"]
GUIDE = """# 영상 판독 문장 수동 검토 안내(로컬 전용)

- 파일: radiology_review_80_v2.csv (Excel 에서 열기 가능, UTF-8 BOM). 환자 원문 포함 — 외부 전송·업로드 금지.
- 자동 판정 칸(auto_*)은 수정하지 말고, 오른쪽 사람 칸만 채운다.
- human_status: POSITIVE(해당 소견이 현재 명시적으로 있음) / NEGATIVE(현재 명시적으로 없음, 범위 제한 없음) /
  UNCERTAIN(배제 불가·의심·부분 범위만 음성·과거력·품질 제한 등 확정 불가)
- human_category: EXPLICIT_POSITIVE · PERSISTENT_POSITIVE · CHRONIC_POSITIVE · EXPLICIT_NEGATIVE · PARTIAL_NEGATIVE ·
  CANNOT_EXCLUDE · SUSPECTED · HISTORY_MENTION · QUALITY_LIMITED · INDICATION_ONLY · OTHER
- expert_needed: Y = 의학적 판단이 필요해 비전문가가 확정할 수 없음(이 행은 혼동행렬에서 따로 센다).
- node 의미: CONCEPT:ctpa_filling_defect=폐동맥 충만 결손(PE) · HP:0001698=심낭 삼출 · HP:0002716=림프절 비대 · HP:0002625=심부정맥혈전증
- 검토가 끝나면: ~/ai_env/bin/python -B review_tools.py score --csv <이 파일> --public-out outputs/review_score_<시각>
"""


def classify_sentence(node: str, sent: str):
    pat = A.RAD_TERMS[node][0]
    st, found = A.mention_status(sent, pat, node)
    cats = "/".join(dict.fromkeys(f[2] for f in found))
    return (st.value if st else "NO_MATCH"), cats, len(found)


def make(src_csv: Path, public_out: Path):
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    sdir = SEALED / f"review_v2_{ts}"
    sdir.mkdir(parents=True, exist_ok=False)
    public_out.mkdir(parents=True, exist_ok=False)
    rows = list(csv.DictReader(open(src_csv, encoding="utf-8")))
    out, trans, cats, expert = [], Counter(), Counter(), 0
    for i, r in enumerate(rows, 1):
        v2, cat, n_m = classify_sentence(r["node"], r["sentence"])
        need = any(A.CATEGORY.get(c, (None, False))[1] for c in cat.split("/") if c)
        expert += need
        trans[(r["node"], r["extracted_status"], v2)] += 1
        cats[(r["node"], cat)] += 1
        out.append({"row_id": i, "pid": r["pid"], "node": r["node"], "exam_class": r["exam_class"], "sentence": r["sentence"],
                    "n_mentions_in_sentence": n_m,
                    "auto_v1_status": r["extracted_status"], "auto_v2_status": v2, "auto_v2_category": cat,
                    "auto_v2_expert_suggested": "Y" if need else "", **{c: "" for c in HUMAN_COLS}})
    with open(sdir / "radiology_review_80_v2.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    (sdir / "REVIEW_GUIDE_ko.md").write_text(GUIDE, encoding="utf-8")
    (public_out / "REVIEW_GUIDE_ko.md").write_text(GUIDE, encoding="utf-8")
    pub = {"created": datetime.now().isoformat(timespec="seconds"), "sealed_dir_name": sdir.name, "n_rows": len(out),
           "review_status": "REVIEW_PENDING — 사람 판정 0/%d, 검증 완료 아님" % len(out),
           "v1_to_v2_status": {f"{n}|{a}->{b}": c for (n, a, b), c in sorted(trans.items())},
           "v2_category": {f"{n}|{c_}": c for (n, c_), c in sorted(cats.items())},
           "auto_expert_suggested_rows": expert,
           "rows_with_multiple_mentions": sum(1 for x in out if x["n_mentions_in_sentence"] > 1),
           "granularity_note": "v1 auto 는 언급 1개 단위 행, v2 auto 는 문장 전체 결합(양성>불확실>음성) — 언급이 2개 이상인 행은 v1·v2 차이가 단위 차이일 수 있음",
           "sample_note": "80문장은 4질환 코호트 전체 판독 문장에서 해시 순 추출 — PE 양성 문장 비중이 큼, 음성·CTA 비진단군 대표성 없음",
           "note": "건수는 문장 단위 판정 라벨 집계(환자 정보 없음). v2 규칙은 이 80문장의 원문·사람 판정을 보지 않고 작성."}
    (public_out / "review_v2_public.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE", sdir.name, public_out)


def make_targeted(timeline: str, extract: str, public_out: Path, n: int = 40):
    """B-A(CTA 시행, PE 진단 코드 없음) 체류에서 CTA '양성' 판독 문장 n개(해시 순) → 별도 검토표(SEALED).
    목적: 자동 추출 위양성 vs ED 진단 코드 누락 구분. 사람 판정 전에는 어느 쪽인지 결론 없음."""
    import hashlib
    import pandas as pd
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    sdir = SEALED / f"review_targeted_{ts}"
    sdir.mkdir(parents=True, exist_ok=False)
    public_out.mkdir(parents=True, exist_ok=False)
    node = "CONCEPT:ctpa_filling_defect"
    want = {}
    for f in sorted((SEALED / timeline / "stays").glob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        tags = set(r["cohort_diseases_posthoc"].split("|"))
        if "GROUP:B_CTA_IN_ED" not in tags or "GROUP:A_ED_DX_PE" in tags:
            continue
        for x in r["records"]:
            if x["node_id"] == node and x["status"] == "POSITIVE":
                want[re.search(r"note=(\S+)", x["provenance"]).group(1)] = r["pid"]
    rad = pd.read_parquet(SEALED / extract / "radiology.parquet", columns=["note_id", "text", "exam_name"])
    rad = rad[rad["note_id"].astype(str).isin(want)]
    rows = []
    for t in rad.itertuples(index=False):
        body = A.report_sections(t.text) or ""
        st, found = A.mention_status(body, A.RAD_TERMS[node][0], node)
        for s_, sent, cat in found:
            if s_ == A.Status.POSITIVE:
                rows.append((want[str(t.note_id)], sent, cat))
    rows.sort(key=lambda z: hashlib.sha256(("EXP02T|" + z[0] + z[1][:60]).encode()).hexdigest())
    rows = rows[:n]
    cats = Counter(c for _, _, c in rows)
    with open(sdir / "radiology_review_targeted_BminusA.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["row_id", "pid", "node", "sentence", "auto_v2_status", "auto_v2_category", "human_status",
                    "human_reason(추출 오류 유형 또는 '진짜 양성')", "expert_needed", "reviewer", "review_date", "note"])
        for i, (pid, sent, cat) in enumerate(rows, 1):
            w.writerow([i, pid, node, sent, "POSITIVE", cat, "", "", "", "", "", ""])
    (sdir / "REVIEW_GUIDE_ko.md").write_text(GUIDE, encoding="utf-8")
    pub = {"created": datetime.now().isoformat(timespec="seconds"), "sealed_dir_name": sdir.name,
           "source": "B-A 체류 CTA 양성 판독 문장", "n_candidate_notes": len(want), "n_rows": len(rows),
           "v2_category": dict(cats), "review_status": f"REVIEW_PENDING — 사람 판정 0/{len(rows)}"}
    (public_out / "review_targeted_public.json").write_text(json.dumps(pub, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(pub, ensure_ascii=False))


def score(csv_path: Path, public_out: Path):
    public_out.mkdir(parents=True, exist_ok=False)
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    done = [r for r in rows if r["human_status"].strip().upper() in LABELS]
    expert = [r for r in done if r["expert_needed"].strip().upper() == "Y"]
    usable = [r for r in done if r not in expert]
    res = {"created": datetime.now().isoformat(timespec="seconds"), "n_rows": len(rows), "n_human_labeled": len(done),
           "n_expert_needed": len(expert), "n_scored": len(usable),
           "review_status": ("REVIEW_PENDING" if not done else "PARTIAL" if len(done) < len(rows) else "COMPLETE"),
           "independence": "같은 80문장 — 이 결과를 보고 규칙을 고치면 이후 수치는 독립 성능 아님(새 문장 표본 필요)"}
    for ver in ("auto_v1_status", "auto_v2_status"):
        cm = Counter((r["human_status"].strip().upper(), r[ver]) for r in usable)
        res[f"confusion_{ver}"] = {f"human={h}|auto={a}": c for (h, a), c in sorted(cm.items())}
        res[f"agreement_{ver}"] = (sum(c for (h, a), c in cm.items() if h == a), len(usable))
    err = Counter((r["auto_v2_category"], r["human_status"].strip().upper(), r["auto_v2_status"]) for r in usable
                  if r["human_status"].strip().upper() != r["auto_v2_status"])
    res["v2_errors_by_category"] = {f"{c}|human={h}|auto={a}": n for (c, h, a), n in sorted(err.items())}
    (public_out / "review_score_public.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("review_status", "n_human_labeled", "n_scored")}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("make")
    m.add_argument("--src", required=True)
    m.add_argument("--public-out", required=True)
    t = sp.add_parser("targeted")
    t.add_argument("--timeline", required=True)
    t.add_argument("--extract", required=True)
    t.add_argument("--public-out", required=True)
    s = sp.add_parser("score")
    s.add_argument("--csv", required=True)
    s.add_argument("--public-out", required=True)
    a = ap.parse_args()
    if a.cmd == "make":
        make(Path(a.src), Path(a.public_out))
    elif a.cmd == "targeted":
        make_targeted(a.timeline, a.extract, Path(a.public_out))
    else:
        score(Path(a.csv), Path(a.public_out))


if __name__ == "__main__":
    main()
