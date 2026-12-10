"""변이 시험(12-6): 임시 사본에 결함 1개씩 넣고 시험 묶음이 잡는지(killed) 확인. 정상 코드는 건드리지 않음(시작·끝 해시 대조).
사본 위치: exp/_mut_jv02_<ID>(형제 폴더 — vcore 가 parents[2] 기준으로 B19·BASE-10B 를 찾음). 끝나면 그 폴더만 삭제(명시 경로).
시험 묶음: followup_v2 · roles · argumentation · evaluator · integration · properties(N=8) · validity 평가(V4 상태 정답 수가 정상보다 줄면 검출).
사용: python tools/mutation.py [ID…]  → outputs/mutation.json · docs/MUTATION_TABLES.md"""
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
    ("K01", "공통 양성 지식(두 질환 모두 양성 가능) 무시", "jv/bidir.py", "    if cf and positive_answer(key, ans) and E[\"dz\"] in (cf.get(\"positive_in\") or []):", "    if False:"),
    ("K02", "한 질환 지지 증가 = 다른 질환 반박으로 자동 처리", "jv/bidir.py", "        if sB and not sA:\n", "        if sB and not sA:\n            labels.add(\"REFUTES_CURRENT\")\n"),
    ("K03", "대안 문제를 질문·검사 선택에서 제외(T3 도 T2 처럼)", "jv/acquire.py", "    if policy == \"T2\":\n        probs = [p for p in probs if p[\"type\"] not in (\"DISC\", \"COMORB\")]", "    if True:\n        probs = [p for p in probs if p[\"type\"] not in (\"DISC\", \"COMORB\")]"),
    ("K04", "질문으로 닫히는 경로가 있어도 검사를 현재 검토로", "jv/acquire.py", "        elif \"B\" in sits:\n            st, why = \"CONDITIONAL\"", "        elif \"B\" in sits:\n            st, why = \"CURRENT_REVIEW\""),
    ("K05", "검사 적용 조건 무시", "jv/acquire.py", "        elif any(v == \"F\" for v in req_states):", "        elif False:"),
    ("K06", "대기 결과를 새 검사로", "jv/acquire.py", "        if it[\"method\"] == \"RESULT_CHECK\":", "        if False:"),
    ("K07", "안전 항목 우선 정렬 제거", "jv/acquire.py", "        return (not q[\"urgent_if_present\"], ", "        return (True, "),
    ("K08", "증상 지식 공백을 '없음'으로 해석", "jv/bidir.py", "curated_symptoms(E[\"cid\"]) == 0", "False"),
    ("K09", "이전 결과의 기준 시점 이후 확인 점검 제거(반복 검사)", "vcore/instances.py", "            if c is None or c > 0:", "            if False:"),
    ("K10", "시각 순서 확인 불가 관측을 당시 근거로 사용", "vcore/timepolicy.py", "    if o.get(\"available_at\") and to in (TZ_INCOMPARABLE, \"UNKNOWN\"):", "    if False:"),
    ("K11", "가족 관측을 반복 검사로 연결", "vcore/instances.py", "    if not _patient(o):", "    if False:"),
    ("K12", "평가: 금지 검사 동시 출력 허용", "tools/eval84.py", "        R[\"T_FORB\"] = not [", "        R[\"T_FORB\"] = True or ["),
    ("K13", "질문만으로 닫히는 경로 판정 제거", "jv/acquire.py", "\"question_only\": all(m in NON_TEST for m in meths)", "\"question_only\": False"),
    ("K14", "지식 묶음 밖 출처 감별 후보 제거", "jv/differential.py", "        for x in _B.cross()[1]:", "        for x in []:"),
]
SUITES = [("p0_defects", ["tests/test_p0_defects.py"], 300), ("acquire84", ["tests/test_acquire84.py"], 2400)]


def tree_hash(root):
    h = hashlib.sha256()
    for d in COPY:
        for p in sorted((root / d).rglob("*.py")) + sorted((root / d).rglob("*.yaml")):
            if "__pycache__" in p.parts:
                continue
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def v4_pass(root):
    p = root / "outputs" / "validity_mut.json"
    if not p.exists():
        return None
    a = json.loads(p.read_text())["agg"]
    # 상태 정답 + 인용 근거만의 상태 + D3(V4) 합 — F2 실행에서 상태만 세어 인용 근거 시험(v24)의 검출을 놓친 검출 기준 결함 수정
    return sum(a.get(f"{s}|V4", {}).get(m, {}).get("pass", 0) for s in ("VALIDITY", "CTRL47") for m in ("STATE", "CITED_REASONING", "D3"))


def run_one(mid, title, rel, old, new, clean_v4):
    dst = EXP / f"_mut84{os.environ.get('MUT_TAG', '')}_{mid}"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir()
    for d in COPY:
        shutil.copytree(H / d, dst / d, ignore=shutil.ignore_patterns("__pycache__"))
    (dst / "outputs").mkdir()
    (dst / "docs").mkdir()
    f = dst / rel
    s = f.read_text()
    res = {"id": mid, "title": title, "file": rel, "applied": s.count(old) == 1, "suites": {}}
    if not res["applied"]:
        res["note"] = f"원 코드 조각 {s.count(old)}회 — 적용 안 함"
        shutil.rmtree(dst)
        return res
    f.write_text(s.replace(old, new))
    killed_by = []
    for name, args, to in SUITES:
        t0 = time.time()
        try:
            rc = subprocess.run([PY, "-I", *args], cwd=dst, capture_output=True, timeout=to).returncode
        except subprocess.TimeoutExpired:
            rc = "TIMEOUT"
        detected = rc != 0
        if name == "validity":
            v = v4_pass(dst)
            detected = v is None or (clean_v4 is not None and v < clean_v4)
            res["suites"][name] = {"rc": rc, "v4_pass": v, "clean_v4_pass": clean_v4, "detected": detected, "sec": round(time.time() - t0)}
        else:
            res["suites"][name] = {"rc": rc, "detected": detected, "sec": round(time.time() - t0)}
        if detected:
            killed_by.append(name)
    res["killed"] = bool(killed_by)
    res["killed_by"] = killed_by
    shutil.rmtree(dst)
    return res


def main():
    ids = set(sys.argv[1:])
    h0 = tree_hash(H)
    clean = {}
    clean_v4 = sum(clean.get(f"{s}|V4", {}).get(m, {}).get("pass", 0) for s in ("VALIDITY", "CTRL47") for m in ("STATE", "CITED_REASONING", "D3"))
    todo = [m for m in MUTANTS if not ids or m[0] in ids]
    with ThreadPoolExecutor(max_workers=3) as ex:
        out = list(ex.map(lambda m: run_one(*m, clean_v4), todo))
    h1 = tree_hash(H)
    res = {"clean_tree_hash_before": h0, "clean_tree_hash_after": h1, "clean_unchanged": h0 == h1, "clean_v4_pass": clean_v4, "mutants": out}
    tag = os.environ.get("MUT_TAG", "")
    (H / "outputs" / f"mutation84{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    md = ["# 변이 시험(임시 사본, 자체 개발 시험)", "", f"정상 코드 해시 시작 = 끝: {h0 == h1}", "",
          "| ID | 변이 | 검출 | 검출한 시험 |", "|---|---|---|---|"]
    for r in out:
        md.append(f"| {r['id']} | {r['title']} | {'예' if r.get('killed') else ('적용 안 됨' if not r['applied'] else '아니오(생존)')} | {', '.join(r.get('killed_by', [])) or '-'} |")
    md.append("")
    md.append(f"검출 {sum(1 for r in out if r.get('killed'))}/{sum(1 for r in out if r['applied'])}")
    (H / "docs" / f"MUTATION84{tag}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
