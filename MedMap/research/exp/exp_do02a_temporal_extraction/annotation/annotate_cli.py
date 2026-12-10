"""로컬 라벨링 CLI(산출물 6). 표준 라이브러리만, 네트워크 없음.

사용
  python annotation/annotate_cli.py --task TASK.json --annotator A01 --out-dir DIR            (대화형)
  python annotation/annotate_cli.py --task TASK.json --annotator A01 --out-dir DIR --answers ANS.json   (일괄 입력)

- 화면에는 과제의 문서 본문·문서 시각·판단 시점·판정 개념만 나온다(PE 라벨·모델·추출기 결과 없음 — tasks.check_blind 재확인).
- 저장: DIR/<annotator>.jsonl 에 추가 전용. 같은 (task, concept) 재입력은 새 줄(revision+1)로 남고 이전 줄을 지우지 않는다.
- '표현 존재'(expression_present: 문서에 그 표현이 쓰여 있는가)와 '임상 의미 판정'(label)을 따로 묻는다.
- 실데이터 과제는 출력 경로가 봉인 폴더(~/medmap_exp_do02a_sealed/…)여야 한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from annotation import tasks as TK  # noqa: E402

SEALED_ROOT = Path.home() / "medmap_exp_do02a_sealed"


class AnnotationError(ValueError):
    pass


def _validate(rec: dict) -> None:
    if rec["label"] not in TK.LABELS:
        raise AnnotationError(f"bad label {rec['label']}")
    if rec.get("time_label") not in (None, *TK.TIME_LABELS):
        raise AnnotationError(f"bad time_label {rec.get('time_label')}")
    if rec.get("laterality") not in (None, *TK.LATERALITY_LABELS):
        raise AnnotationError(f"bad laterality {rec.get('laterality')}")
    if rec["label"] == "NOT_MENTIONED" and rec.get("expression_present"):
        raise AnnotationError("NOT_MENTIONED with expression_present=True is contradictory")


def _existing_revisions(path: Path) -> dict:
    rev: dict = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                k = (r["task_id"], r["concept_key"])
                rev[k] = max(rev.get(k, 0), r.get("revision", 1))
    return rev


def annotate(task: dict, annotator: str, out_dir: Path, answers: dict | None = None, input_fn=input,
             print_fn=print) -> Path:
    TK.check_blind(task)
    if not task.get("synthetic"):
        try:
            Path(out_dir).resolve().relative_to(SEALED_ROOT)
        except ValueError as exc:
            raise AnnotationError(f"real-data annotations must be stored under {SEALED_ROOT}") from exc
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{annotator}.jsonl"
    revs = _existing_revisions(path)
    doc = task["document"]
    if answers is None:
        print_fn(f"=== {task['task_id']}  ({doc['source_type']})  decision_time={task['decision_time']}")
        print_fn(f"document times: {doc['times']}")
        for i, line in enumerate(doc["text"].splitlines(), 1):
            print_fn(f"{i:4d} | {line}")
    rows = []
    for c in task["concepts_to_judge"]:
        if answers is not None:
            a = answers.get(c["key"], {"label": "NOT_MENTIONED", "expression_present": False})
        else:
            print_fn(f"\n[{c['group']}] {c['name']}  — {c['notes_for_annotator']}")
            lab = input_fn(f"label {TK.LABELS}: ").strip().upper() or "NOT_MENTIONED"
            ep = input_fn("expression present in text? (y/n): ").strip().lower().startswith("y")
            a = {"label": lab, "expression_present": ep}
            if lab not in ("NOT_MENTIONED",):
                a["time_label"] = input_fn(f"time {TK.TIME_LABELS} (blank=skip): ").strip().upper() or None
                a["laterality"] = input_fn(f"laterality {TK.LATERALITY_LABELS} (blank=skip): ").strip().upper() or None
                a["onset"] = input_fn("onset/duration as written (blank=skip): ").strip() or None
                a["span_quote"] = input_fn("quote the words (local only, blank=skip): ").strip() or None
            a["note"] = input_fn("note (blank=skip): ").strip() or None
        k = (task["task_id"], c["key"])
        rec = {"task_id": task["task_id"], "annotator_id": annotator, "guideline_version": task["guideline_version"],
               "concept_key": c["key"], "label": a["label"], "expression_present": bool(a.get("expression_present")),
               "time_label": a.get("time_label"), "laterality": a.get("laterality"), "onset": a.get("onset"),
               "span_quote": a.get("span_quote"), "note": a.get("note"), "synthetic": bool(task.get("synthetic")),
               "revision": revs.get(k, 0) + 1, "annotated_at": datetime.now(timezone.utc).isoformat()}
        _validate(rec)
        rows.append(rec)
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task", required=True)
    p.add_argument("--annotator", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--answers")
    a = p.parse_args(argv)
    task = json.loads(Path(a.task).read_text(encoding="utf-8"))
    answers = json.loads(Path(a.answers).read_text(encoding="utf-8")) if a.answers else None
    print(annotate(task, a.annotator, Path(a.out_dir), answers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
