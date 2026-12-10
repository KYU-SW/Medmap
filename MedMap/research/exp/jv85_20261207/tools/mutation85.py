"""85회차 표적 변이 시험(지시 20절 12단계 · 4-8): 85회차에서 고친 결함·검사기를 임시 사본에 하나씩 되살려 넣고 시험이 잡는지(killed) 확인.
정상 코드는 건드리지 않음(시작·끝 해시 대조). 사본: exp/_mut85_<ID>(형제 폴더 — vcore 가 parents[2] 기준 자원 사용). 끝나면 그 폴더만 삭제.
시험 순서: test_contract85 · test_scoring85 · test_r85 → (생존 시) test_e2e85. 사용: python tools/mutation85.py [ID…]"""
from __future__ import annotations

import hashlib
import os
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

H = Path(__file__).resolve().parents[1]
EXP = H.parent
PY = str(Path.home() / "ai_env/bin/python")
COPY = ["vcore", "jv", "tests", "tools", "knowledge"]

MUTANTS = [
    ("M01", "4-1 기준 NOT_MET 전이를 배제(exclude)로", "jv/bidir.py", '            trans.append("CRITERIA_NOT_MET")\n', '            trans.append("CRITERIA_NOT_MET")\n            excl = True\n'),
    ("M02", "4-2 관계 미확인 한쪽 지지를 STRONG 으로", "jv/bidir.py", '                labels.add("NONSPECIFIC_ONE_SIDE")\n            up("UNVERIFIED")\n        if cb and not ca:', '                labels.add("NONSPECIFIC_ONE_SIDE")\n            up("STRONG")\n        if cb and not ca:'),
    ("M03", "4-3 확인 방법 불명 경로를 검사 필수로", "jv/acquire.py", '    if "UNKNOWN_METHOD" in methods:\n        return "METHOD_UNKNOWN"', '    if "UNKNOWN_METHOD" in methods:\n        return "TEST_REQUIRED"'),
    ("M04", "4-4 미시행(NOT_DONE)을 결과 대기로", "vcore/record.py", '"NOT_DONE": "NOT_PERFORMED"}', '"NOT_DONE": "RESULT_PENDING"}'),
    ("M05", "4-5 충족된 동반 질환 종료 상태 제거", "jv/acquire.py", '        if p["type"] == "COMORB" and alt_state.get(p["alt"]) == "MET":', '        if False:'),
    ("M06", "4-6 수치 경계점 응답 제거", "vcore/mds.py", '        if ok(t):\n            out.append({"value": t, "region": "POINT"', '        if False:\n            out.append({"value": t, "region": "POINT"'),
    ("M07", "4-6 참고범위+수치 결합 응답 제거", "jv/bidir.py", '    if nums and flags:', '    if False:'),
    ("M08", "4-7 BNP 비급성 기준값 오류(35→350)", "knowledge/diseases/heart_failure.yaml", 'concept: BNP, op: ">=", value: 35,', 'concept: BNP, op: ">=", value: 350,'),
    ("M09", "4-8 적용 제한 조건(requires_absent) 무시", "jv/acquire.py", '                    for x in ii.get("requires_absent") or []:', '                    for x in []:'),
    ("M10", "84 K05 재시험: 적용 조건 불충족 판정 제거", "jv/acquire.py", '        elif any(v == "F" for v in req_states):', '        elif False:'),
    ("M11", "계약 검사기 STRONG 근거 규칙 제거", "jv/contract85.py", '                if d.get("discrimination") == "STRONG" and not lab & STRONG_BASIS:', '                if False:'),
    ("M12", "설명 검사기 '기존 검사를 새 검사로' 규칙 제거", "jv/explain85.py", 'and key_concepts & resulted_concepts:', 'and False:'),
    ("M13", "채점기 금지 항목 검사 제거", "tools/score85.py", '    if bad:\n        errs.append(("FORBIDDEN_PRESENT", bad))', '    if False:\n        errs.append(("FORBIDDEN_PRESENT", bad))'),
    ("M14", "4-2 출처 배제 조합 무시(exclude 계산 제거)", "jv/bidir.py", '        if after["refuted"] and not before["refuted"]:\n            excl = True', '        if False:\n            excl = True'),
]
SUITES1 = [("contract", ["tests/test_contract85.py"], 600), ("scoring", ["tests/test_scoring85.py"], 600), ("r85", ["tests/test_r85.py"], 3600)]
SUITES2 = [("e2e", ["tests/test_e2e85.py"], 5400)]


def tree_hash(root):
    h = hashlib.sha256()
    for d in COPY:
        for p in sorted((root / d).rglob("*.py")) + sorted((root / d).rglob("*.yaml")):
            if "__pycache__" in p.parts:
                continue
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def run_one(mid, title, rel, old, new):
    dst = EXP / f"_mut85_{mid}"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir()
    for d in COPY:
        shutil.copytree(H / d, dst / d, ignore=shutil.ignore_patterns("__pycache__"))
    (dst / "outputs").mkdir()
    (dst / "docs").mkdir()
    (dst / "logs").mkdir()
    f = dst / rel
    s = f.read_text()
    res = {"id": mid, "title": title, "file": rel, "applied": s.count(old) == 1, "suites": {}}
    if not res["applied"]:
        res["note"] = f"원 코드 조각 {s.count(old)}회 — 적용 안 함"
        shutil.rmtree(dst)
        return res
    f.write_text(s.replace(old, new))
    killed_by = []
    for stage in (SUITES1, SUITES2):
        if killed_by:
            break
        for name, args, to in stage:
            t0 = time.time()
            try:
                rc = subprocess.run([PY, "-I", *args], cwd=dst, capture_output=True, timeout=to).returncode
            except subprocess.TimeoutExpired:
                rc = "TIMEOUT"
            res["suites"][name] = {"rc": rc, "detected": rc != 0, "sec": round(time.time() - t0)}
            if rc != 0:
                killed_by.append(name)
    res["killed"] = bool(killed_by)
    res["killed_by"] = killed_by
    shutil.rmtree(dst)
    return res


def main():
    ids = set(sys.argv[1:])
    h0 = tree_hash(H)
    todo = [m for m in MUTANTS if not ids or m[0] in ids]
    ctrl = run_one("CTRL", "변이 없음(대조) — 모든 시험 통과해야 함", "jv/bidir.py", "from __future__ import annotations", "from __future__ import annotations")
    if ctrl.get("killed"):
        res = {"invalid": True, "why": "변이 없는 사본에서 시험 실패 — 검증 환경 고장(변이 결과 무효)", "control": ctrl}
        (H / "outputs" / "mutation85.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print("CONTROL_FAILED", ctrl)
        return
    with ThreadPoolExecutor(max_workers=2) as ex:
        out = list(ex.map(lambda m: run_one(*m), todo))
    h1 = tree_hash(H)
    res = {"clean_tree_hash_before": h0, "clean_tree_hash_after": h1, "clean_unchanged": h0 == h1, "control": ctrl, "mutants": out}
    (H / "outputs" / "mutation85.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    md = ["# 85회차 표적 변이 시험(임시 사본, 자체 개발 시험)", "", f"정상 코드 해시 시작 = 끝: {h0 == h1}", "",
          f"대조(변이 없음 사본) 통과: {not ctrl.get('killed')} · 묶음별 초 {[(k, v['sec']) for k, v in ctrl['suites'].items()]}", "",
          "| ID | 변이 | 검출 | 검출한 시험 |", "|---|---|---|---|"]
    for r in out:
        md.append(f"| {r['id']} | {r['title']} | {'예' if r.get('killed') else ('적용 안 됨' if not r['applied'] else '아니오(생존)')} | {', '.join(r.get('killed_by', [])) or '-'} |")
    md += ["", f"검출 {sum(1 for r in out if r.get('killed'))}/{sum(1 for r in out if r['applied'])}"]
    (H / "docs" / "MUTATION85_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
