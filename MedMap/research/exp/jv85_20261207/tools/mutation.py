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
    ("M01", "미래 정보 필터 제거", "vcore/timepolicy.py", "    return AVAILABLE if av <= jt else AFTER", "    return AVAILABLE"),
    ("M02", "시간 비교 연산자 변경(공통 cmp 방향 반전)", "vcore/timepolicy.py", "    return (x > y) - (x < y)", "    return (x < y) - (x > y)"),
    ("M03", "가족·환자 관측 구분 제거(근거 장부·검증 입력)", "vcore/evidence.py", '        if o.get("subject") != "PATIENT":   # 가족·타인 관측', '        if False:   # 가족·타인 관측'),
    ("M04", "같은 채취 중복 제거 비활성화", "vcore/instances.py", "        if c == 0:\n            return \"SAME_COLLECTION_TIME\"", "        if False:\n            return \"SAME_COLLECTION_TIME\""),
    ("M05", "미확인을 음성으로 변경(기준 조건)", "vcore/criteria_logic.py", "    v = fl.get(n)\n    if v is None:\n        return \"U\", flags", "    v = fl.get(n)\n    if v is None:\n        return \"F\", flags"),
    ("M06", "기준 불충족을 질환 배제로 처리", "jv/validity.py", "        if refuted and cs != \"MET\":\n            S.add(\"SUPPORTED\")", "        if (refuted or cs in (\"NOT_MET\", \"UNDETERMINED\")) and cs != \"MET\":\n            S.add(\"SUPPORTED\")"),
    ("M07", "비특이 증상 하나를 충분한 확정 근거로 처리", "jv/validity.py", "        if cs == \"MET\" and not refuted:\n            S.add(\"SUPPORTED\")\n            trace.append(\"확정 단계 — 출처 진단 기준 충족\")",
     "        if (cs == \"MET\" or trig) and not refuted:\n            S.add(\"SUPPORTED\")\n            trace.append(\"확정 단계 — 출처 진단 기준 충족\")"),
    ("M08", "개수상 최소 경로를 필수 조건으로 처리", "vcore/criteria_logic.py", '    out["necessary_all"] = sorted(sem)', '    out["necessary_all"] = sorted(inter_min)'),
    ("M09", "대안 질환 입력을 질문·검사 함수에서 제거", "jv/pipeline.py", "        dq = DF.distinguishing_items(case, led, S, alts)\n        dt = DF.distinguishing_tests(led, alts)",
     "        dq = DF.distinguishing_items(case, led, S, [])\n        dt = DF.distinguishing_tests(led, [])"),
    ("M10", "검사 적용 조건 검사 제거", "jv/pipeline.py", '            if test_mode == "G1" and any(v == "F" for v in req_state.values()):\n                continue   # 적용 조건 불충족',
     '            if False:\n                continue   # 적용 조건 불충족'),
    ("M11", "필요한 결과만 포함되면 잘못된 추가 결과를 허용하는 평가", "tools/eval_validity.py", "    return (not miss and not bad and not extra), ", "    return (not miss), "),
    ("M12", "일반 지식 관계만으로 의심 '뒷받침'(V0 방식)", "jv/validity.py", '    elif gen:\n        S.add("RELATED_UNCLEAR")', '    elif gen:\n        S.add("SUPPORTED")'),
    ("M13", "결과 시각 < 채취 시각 점검 제거", "vcore/timepolicy.py", "    if time_order(o, tz) == ORDER_INVALID:\n        return ORDER_INVALID", "    if False:\n        return ORDER_INVALID"),
    ("M14", "반복 검사 시각을 원 문자열로 비교(시간대 정규화 제거)", "vcore/instances.py", '        c = TP.cmp(o["observed_at"], p["observed_at"], tz)', '        c = 0 if o["observed_at"] == p["observed_at"] else 1'),
    ("M15", "이전 검사 없음 점검 제거", "vcore/instances.py", "    if require_prior and not priors:", "    if False:"),
    ("M16", "인용 근거만의 장부에 불일치 인용 관측도 포함", "jv/pipeline.py", '    keep = {o["oid"] for c in cited if c["status"] == "MATCH" for o in c.get("matched_observations") or []}',
     '    keep = {o["oid"] for c in cited for o in (c.get("matched_observations") or []) + (c.get("later_info") or [])}'),
    ("M17", "논증: 인용 전제 공격(undermine) 제거", "vcore/argumentation.py", '            if x.rule is None and x.premise_kind == "CITED" and not x.premise_ok:', '            if False:'),
    ("M19", "검사 단위 정규화를 BASE-04 기본 카탈로그(이름만)로 되돌림", "vcore/instances.py", '    if code:\n        raw["code"] = code\n    else:\n        raw["name"] = o.get("name") or ""',
     '    if False:\n        raw["code"] = code\n    else:\n        raw["name"] = o.get("name") or ""'),
    ("M20", "대안 특이 근거를 지식 관계(EXACT)만으로 인정", "jv/differential.py", "        own = bool(crit_spec) or bool(own_spec)", '        own = bool(crit_spec) or bool(own_spec) or any(v == "EXACT" for v in sup.values())'),
    ("M21", "후보 기준 조건이 현재 판단의 공유 관측으로만 충족돼도 '후보 특이'로 인정", "jv/differential.py", "        own = bool(crit_spec) or bool(own_spec)", "        own = bool(crit_T) or bool(own_spec)"),
    ("M18", "검증 입력 view 가 대기 검사를 사용 가능 관측으로 둠", "vcore/core.py", '        elif o.get("obs_type") in ("lab", "test") and o.get("test_status") in ("PENDING", "NOT_DONE"):\n            pending.append(o)\n            continue',
     '        elif False:\n            pending.append(o)\n            continue'),
]
SUITES = [("followup_v2", ["tests/test_followup_v2.py"], 300), ("roles", ["tests/test_roles.py"], 900), ("argumentation", ["tests/test_argumentation.py"], 300),
          ("evaluator", ["tests/test_evaluator.py"], 300), ("integration", ["tests/test_integration.py"], 1500), ("properties", ["tests/test_properties.py", "8"], 1500),
          ("validity", ["tools/eval_validity.py", "validity_mut"], 1500)]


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
    dst = EXP / f"_mut{os.environ.get('MUT_TAG', '')}_jv02_{mid}"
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
    clean = json.loads((H / "outputs/validity_eval_r4.json").read_text())["agg"]
    clean_v4 = sum(clean.get(f"{s}|V4", {}).get(m, {}).get("pass", 0) for s in ("VALIDITY", "CTRL47") for m in ("STATE", "CITED_REASONING", "D3"))
    todo = [m for m in MUTANTS if not ids or m[0] in ids]
    with ThreadPoolExecutor(max_workers=3) as ex:
        out = list(ex.map(lambda m: run_one(*m, clean_v4), todo))
    h1 = tree_hash(H)
    res = {"clean_tree_hash_before": h0, "clean_tree_hash_after": h1, "clean_unchanged": h0 == h1, "clean_v4_pass": clean_v4, "mutants": out}
    tag = os.environ.get("MUT_TAG", "")
    (H / "outputs" / f"mutation{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    md = ["# 변이 시험(임시 사본, 자체 개발 시험)", "", f"정상 코드 해시 시작 = 끝: {h0 == h1}", "",
          "| ID | 변이 | 검출 | 검출한 시험 |", "|---|---|---|---|"]
    for r in out:
        md.append(f"| {r['id']} | {r['title']} | {'예' if r.get('killed') else ('적용 안 됨' if not r['applied'] else '아니오(생존)')} | {', '.join(r.get('killed_by', [])) or '-'} |")
    md.append("")
    md.append(f"검출 {sum(1 for r in out if r.get('killed'))}/{sum(1 for r in out if r['applied'])}")
    (H / "docs" / f"MUTATION{tag}_TABLES.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
