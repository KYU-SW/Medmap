"""BASE-12 제출 ZIP 정정판 v2(원본 ZIP·make_zip_b12.py 보존) — 이번 실험(BASE-12A·12C·12D)에서 만든 보고서·코드·집계 결과만. 환자 단위 파일·원문 사본·예측 행 파일 제외.
출력: Windows Downloads/MedMap_BASE-12_submission_20261203_v2_corrected.zip + 파일 목록·SHA256."""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXP = HERE.parent
OUT = Path("<WINDOWS_HOME>/Downloads/MedMap_BASE-12_submission_20261203_v2_corrected.zip")
EXCL_DIRS = {"local_protected", "sources_local", "__pycache__", "logs"}
EXCL_SUFFIX = {".jsonl", ".parquet", ".pyc"}
EXCL_NAMES = {".SESSION_LOCK", "trace_156_admissions.jsonl", "fn_pairs_300.jsonl", "fn_cause_by_pair.jsonl", "cause_by_patient.csv", "synth_cases_b12d.csv",
              "devA_sample.csv", "e_candidates_masked.json", "rerun_vs_stored_M10A.csv", "manual_adjudication.json"}
SETS = [("BASE-12C_eval_design", HERE), ("BASE-12A_fn_reaudit", EXP / "base12_fn_reaudit"), ("BASE-12D_ddxplus", EXP / "base12d_ddxplus")]


def keep(p: Path, root: Path) -> bool:
    rel = p.relative_to(root)
    if set(rel.parts) & EXCL_DIRS or p.suffix in EXCL_SUFFIX or p.name in EXCL_NAMES:
        return False
    return p.is_file() and p.stat().st_size < 20_000_000


def main():
    if OUT.exists():
        raise SystemExit(f"이미 있음(덮어쓰지 않음): {OUT}")
    rows = []
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        rep = HERE / "REPORT_BASE12_FINAL_v2.md"
        z.write(rep, "00_REPORT_BASE12_FINAL_v2_corrected.md")
        rows.append(("00_REPORT_BASE12_FINAL_v2_corrected.md", hashlib.sha256(rep.read_bytes()).hexdigest()))
        for name, root in SETS:
            for p in sorted(root.rglob("*")):
                if keep(p, root) and p != rep:
                    arc = f"{name}/{p.relative_to(root)}"
                    z.write(p, arc)
                    rows.append((arc, hashlib.sha256(p.read_bytes()).hexdigest()))
        man = "\n".join(f"{h}  {a}" for a, h in rows) + "\n"
        z.writestr("SHA256SUMS.txt", man)
        z.writestr("README.txt", "MedMap BASE-12 제출본 정정판 v2(2026-12-03). 00_REPORT_BASE12_FINAL_v2_corrected.md 부터 읽는다. v1 보고서(REPORT_BASE12_FINAL.md)는 BASE-12C_eval_design/ 안에 보존 — v1 의 '성공 조건 3개 충족' 판정은 v2 에서 철회.\n"
                   "포함: 이번 실험의 보고서·사전 등록·코드·집계 결과. 제외: 환자 단위 파일(MIMIC 약관)·지침 원문 사본(저작권)·예측 행 파일·로그.\n"
                   "MIMIC-IV 원자료는 포함하지 않음 — PhysioNet 자격으로 받아야 재실행 가능.\n")
    print(OUT, len(rows), round(OUT.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
