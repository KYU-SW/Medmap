"""BASE-15 트랙 E — MIMIC CTA 판독 결론 PE 정답 재추출(강화 규칙, 원문 출력 없음, 2026-12-04).
BASE-14 e3_build.label_pe 대비 추가: PE 언급 주변(앞 60자·뒤 30자)에 불확실 표현이 있으면 UNCERTAIN —
'cannot be excluded / not excluded / cannot exclude / suspicious for / concern(ing) for / possible / possibly / probable / questionable /
equivocal / indeterminate / may represent / limited / nondiagnostic / suboptimal / ?'. 과거·만성 문맥 처리는 기존 규칙 유지.
여전히 사람 검증 없음 — 자동 추출 정답.
입력: BASE-14 local_protected/e3_events.parquet(DEV2 CTA 사건 note_id) · 출력: local_protected/f5_labels.parquet · outputs/f5/relabel_summary.json(집계)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import polars as pl

HERE = Path(__file__).resolve().parents[1]
B14 = HERE.parent / "base14_eval"
sys.path.insert(0, str(B14 / "tools"))
import e3_build as E3  # noqa: E402

UNC = re.compile(r"(?i)cannot be (?:excluded|ruled out)|not (?:be )?excluded|can ?not exclude|cannot rule out|suspicious for|concern(?:ing)? for|"
                 r"\bpossible\b|\bpossibly\b|\bprobable\b|questionable|equivocal|indeterminate|may represent|\blimited\b|non-?diagnostic|suboptimal|\?")


def label2(text: str) -> str:
    base = E3.label_pe(text)
    if base != "POS":
        return base
    m = E3.IMP.search(text or "")
    t = (m.group(1) if m else (text or ""))[:2500]
    neg_spans = [mm.span(2) for mm in E3.NEG.finditer(t)]
    for mm in E3.POS.finditer(t):
        s, e = mm.span()
        if any(a <= s < b for a, b in neg_spans):
            continue
        if UNC.search(t[max(0, s - 60):e + 30]):
            continue                      # 이 언급은 불확실 — 다른 확실한 양성 언급이 있으면 POS
        return "POS"
    return "UNCERTAIN"


def main():
    ev = pl.read_parquet(B14 / "local_protected" / "e3_events.parquet").select(["note_id", "pe_label"])
    need = set(ev["note_id"].to_list())
    lab = {}
    rd = pl.read_csv_batched(E3.M / "mimic-iv-note_2.2/note/radiology.csv.gz", columns=["note_id", "text"], batch_size=50000)
    while len(lab) < len(need):
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            for nid, t in b.select(["note_id", "text"]).filter(pl.col("note_id").is_in(list(need))).iter_rows():
                lab[nid] = label2(t)
    out = ev.with_columns(pl.col("note_id").replace_strict(lab, default="MISSING").alias("pe_label_v2"))
    trans = {f"{a}->{b}": int(n) for a, b, n in out.group_by(["pe_label", "pe_label_v2"]).len().iter_rows()}
    lp = HERE / "local_protected"
    lp.mkdir(parents=True, exist_ok=True)
    lp.chmod(0o700)
    out.select(["note_id", pl.col("pe_label_v2").alias("pe_label")]).write_parquet(lp / "f5_labels.parquet")
    (HERE / "outputs" / "f5").mkdir(parents=True, exist_ok=True)
    summ = {"transitions_v1_to_v2": trans, "v2_counts": dict(out["pe_label_v2"].value_counts().iter_rows()), "uncertain_rule": UNC.pattern}
    (HERE / "outputs" / "f5" / "relabel_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False))


if __name__ == "__main__":
    main()
