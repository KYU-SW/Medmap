"""BASE-13 4단계 ③ — 의뢰 사유 판정 시트(사람 판정용) + 로컬 자동 문맥 판정(2026-12-03, 사용자 승인 76회차).

- 표본: local_protected/rad_flags_b13_4.parquet(DEV2) 에서 범주별 '의뢰 사유에 질환 언급 + 의심 표현' 판독문,
  환자당 1건, seed 20261203, 범주별 50건. 범주는 명령행 인자(4개).
- 원문(의뢰 사유)은 사용자 판정 시트(Windows 로컬 폴더)에만 쓴다. 이 스크립트는 원문을 표준 출력에 내지 않는다.
- 자동 판정은 시트에 넣지 않는다(판정자 편향 방지) — local_protected/auto_labels_b13_4.parquet.
- 대응표(sheet_id ↔ note_id)는 local_protected 에만.
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_audit_b13 as SA

HERE = Path(__file__).resolve().parents[1]
LP = HERE / "local_protected"
FLAGS = LP / "rad_flags_b13_4.parquet"
SHEET_DIR = Path("<WINDOWS_HOME>/Downloads/MedMap_B13_label_LOCAL_ONLY_DO_NOT_SHARE")
SEED = 20261203
N = 50
LABELS = ["1 실제 검사 목적·감별 대상", "2 현재 의심과 무관한 언급", "3 부정·과거·가족력", "4 모호·판정 불가"]

NEG = re.compile(r"(?i)\b(no|not|without|negative for|denies|ruled out)\b[^.;]{0,40}")
HIST = re.compile(r"(?i)\b(h/o|hx|history of|s/p|status post|known|prior|previous|recent|chronic)\b[^.;]{0,40}")
FAM = re.compile(r"(?i)family (history|hx)|\bFHx\b")


def auto_label(ind: str, dis_re: re.Pattern) -> str:
    """문맥 규칙(로컬, 미검증): 질환 언급 직전 40자 안에 가족력·부정·과거 표지가 있으면 그 범주, 의심 표현이 있으면 SUSPECT."""
    m = dis_re.search(ind)
    if not m:
        return "NO_MENTION"
    pre = ind[max(0, m.start() - 45):m.start()]
    if FAM.search(pre):
        return "FAMILY"
    if re.search(r"(?i)\b(no|not|without|negative for|denies)\b", pre):
        return "NEGATED"
    if re.search(r"(?i)\b(h/o|hx|history of|s/p|status post|known|prior|previous|chronic)\b", pre):
        return "HISTORY"
    if SA.SUSP.search(ind):
        return "SUSPECT"
    return "MENTION_ONLY"


def main(cats: list[str]):
    assert len(cats) == 4 and all(c in SA.DIS_RE for c in cats), cats
    f = pl.read_parquet(FLAGS)
    rng = random.Random(SEED)
    picks = []
    for c in cats:
        d = f.filter(pl.col(f"d_{c}") & pl.col("susp")).select(["note_id", "subject_id"]).sort("note_id")
        by_pt: dict = {}
        for nid, sid in d.iter_rows():
            by_pt.setdefault(sid, []).append(nid)
        pts = sorted(by_pt)
        rng.shuffle(pts)
        for sid in pts[:N]:
            picks.append((c, rng.choice(sorted(by_pt[sid])), sid))
    ids = {p[1] for p in picks}
    import split_guard_b12c as SG  # noqa: E402 (경로는 아래에서 추가)
    texts = {}
    rd = pl.read_csv_batched(SA.M / "mimic-iv-note_2.2/note/radiology.csv.gz", columns=["note_id", "subject_id", "text"],
                             schema_overrides={"subject_id": pl.Int64}, batch_size=50000)
    while len(texts) < len(ids):
        bs = rd.next_batches(4)
        if not bs:
            break
        for b in bs:
            b = b.select(["note_id", "subject_id", "text"]).filter(pl.col("note_id").is_in(list(ids)))
            for nid, sid, t in b.iter_rows():
                m = SA.IND.search(t or "")
                texts[nid] = (sid, m.group(1).strip() if m else "")
    # 시험군 재확인(이중 방어)
    sids = [texts[n][0] for n in ids if n in texts]
    sys.path.insert(0, str(SA.B12 / "tools"))
    import split_guard_test2 as SG2
    SG2.assert_dev2_only(sids)

    order = list(range(len(picks)))
    rng.shuffle(order)  # 범주 순서 섞기(판정자가 범주를 덜 의식하도록)
    rows, keymap, autos = [], [], []
    for k, i in enumerate(order, 1):
        c, nid, sid = picks[i]
        ind = texts.get(nid, ("", ""))[1]
        sheet_id = f"B13L{k:03d}"
        rows.append((sheet_id, c, ind))
        keymap.append({"sheet_id": sheet_id, "category": c, "note_id": nid})
        autos.append({"sheet_id": sheet_id, "category": c, "auto": auto_label(ind, SA.DIS_RE[c])})

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = Workbook()
    ws = wb.active
    ws.title = "판정"
    ws.append(["번호", "질환 범주", "의뢰 사유(INDICATION) 원문", "판정(목록에서 선택)", "메모(선택)"])
    for r in rows:
        ws.append([r[0], r[1], r[2], "", ""])
    dv = DataValidation(type="list", formula1='"' + ",".join(LABELS) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"D2:D{len(rows) + 1}")
    for col, w in zip("ABCDE", (10, 22, 90, 30, 30)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        row[2].alignment = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font = Font(bold=True)
    g = wb.create_sheet("판정 기준")
    guide = [
        ["질문: 이 의뢰 사유에서, 검사를 주문한 의사가 그 시점에 이 '질환 범주'를 의심·감별하려 했는가?"],
        ["1 실제 검사 목적·감별 대상", "이 검사로 그 질환을 확인·배제하려는 목적이 문장에 드러남 (예: 'r/o PE', 'eval for pneumonia', '?stroke')"],
        ["2 현재 의심과 무관한 언급", "질환명이 있지만 이번 검사 목적이 아님 (예: 다른 이유의 검사에 배경으로 언급, 키워드 오인 — 'PE' 가 다른 뜻 등)"],
        ["3 부정·과거·가족력", "이미 배제됨·과거 병력·가족력으로만 언급 (예: 'h/o PE on coumadin', 'no pneumonia on prior')"],
        ["4 모호·판정 불가", "문장만으로 판단 불가, 의뢰 사유가 비었거나 잘림"],
        ["주의", "이 파일은 MIMIC 원문을 포함합니다. 외부(ChatGPT·클라우드·메신저)에 올리지 마세요. 판정 끝나면 같은 이름으로 저장만."],
    ]
    for r in guide:
        g.append(r)
    g.column_dimensions["A"].width = 30
    g.column_dimensions["B"].width = 110
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    out = SHEET_DIR / "B13_indication_label_sheet.xlsx"
    if out.exists():
        raise FileExistsError(f"{out} 이미 있음 — 덮어쓰지 않음")
    wb.save(out)
    pl.DataFrame(keymap).write_parquet(LP / "label_keymap_b13_4.parquet")
    pl.DataFrame(autos).write_parquet(LP / "auto_labels_b13_4.parquet")
    summ = {"categories": cats, "seed": SEED, "per_category": N, "n_rows": len(rows),
            "missing_text": sum(1 for r in rows if not r[2]),
            "auto_label_counts": {c: dict(pl.DataFrame(autos).filter(pl.col("category") == c)["auto"].value_counts().iter_rows())
                                  for c in cats},
            "sheet": str(out), "note": "자동 판정은 로컬 규칙(미검증) — 사람 판정 전 정밀도 아님"}
    (HERE / "outputs" / "label_sheet_b13_4.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summ.items()}, ensure_ascii=False))


if __name__ == "__main__":
    sys.path.insert(0, str(SA.B12 / "tools"))
    main(sys.argv[1:])
