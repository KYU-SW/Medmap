"""v5-0B 검증. STRUCTURE(구조)와 EVIDENCE_CONSISTENCY(의학 근거 표기 일관성)를 분리해 보고. 결과 knowledge/v5_0b_validation.json
EVIDENCE_CONSISTENCY 통과 ≠ 의학 검토 완료(전문의 검토는 별도)."""
import csv
import os
import tempfile
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parents[1]
EXP = H.parent
SCR = Path(os.environ.get("MEDMAP_SCRATCH") or tempfile.gettempdir())   # 작업 임시 폴더(환경변수로 지정)
K = H / "knowledge"
J = json.loads((K / "v5_0_evidence_candidates.json").read_text(encoding="utf-8"))
O = json.loads((K / "archive_v5_0_original/v5_0_evidence_candidates.json").read_text(encoding="utf-8"))
M = list(csv.DictReader(open(K / "v5_0_cross_disease_matrix.csv", encoding="utf-8")))
MO = list(csv.DictReader(open(K / "archive_v5_0_original/v5_0_cross_disease_matrix.csv", encoding="utf-8")))
S, C = J["sources"], J["candidates"]
st, ev = [], []                                                     # 구조 오류, 근거 일관성 오류
MAP = {"FULL_TEXT": "SOURCE_VERIFIED", "PARTIAL_BODY_TEXT": "SOURCE_PARTIAL", "ABSTRACT_ONLY": "ABSTRACT_ONLY", "LOCAL_READ_ONLY": "SOURCE_NOT_VERIFIED"}

# --- 구조 ---
ids, oids = [c["candidate_id"] for c in C], [c["candidate_id"] for c in O["candidates"]]
if sorted(ids) != sorted(oids) or len(ids) != 37:
    st.append("후보 ID 보존 실패")
if len(set(ids)) != len(ids):
    st.append("후보 ID 중복")
for c, o in zip(sorted(C, key=lambda x: x["candidate_id"]), sorted(O["candidates"], key=lambda x: x["candidate_id"])):
    miss = set(o) - set(c)
    if miss:
        st.append(f"{c['candidate_id']}: 기존 필드 삭제 {miss}")
if [(r["finding"], r["disease"]) for r in M] != [(r["finding"], r["disease"]) for r in MO]:
    st.append("매트릭스 행·질환 구조 변경")
if not set(MO[0]) <= set(M[0]):
    st.append("매트릭스 기존 열 삭제")
for sid, s in S.items():
    for u in s["urls"]:
        if not re.match(r"^https://[\w.-]+/", u):
            st.append(f"{sid}: URL 형식 {u}")

# --- 근거 표기 일관성 ---
for sid, s in S.items():
    if s.get("source_access_status") != MAP[s["access_level"]]:
        ev.append(f"{sid}: 출처 수준 표기 불일치")
for c in C:
    cid = c["candidate_id"]
    if c["source_access_status"] != MAP[S[c["source_id"]]["access_level"]]:
        ev.append(f"{cid}: 후보 출처 수준 ≠ 출처 접근 수준")
    if c["direction_candidate"] in ("SUPPORT", "WEAKEN") and c["source_access_status"] not in ("SOURCE_VERIFIED", "SOURCE_PARTIAL"):
        ev.append(f"{cid}: 원문 미확인 방향 후보")
    if c.get("guideline_grade") == "UNLIKELY_REJECTED" and c["direction_candidate"] == "WEAKEN":
        ev.append(f"{cid}: 지침 등급을 WEAKEN 으로 변환")
    if c["engine_active"] is not False or c["implementation_eligibility"] != "NOT_APPROVED" or c["engine_status"] != "NOT_IMPLEMENTED":
        ev.append(f"{cid}: 활성·승인 상태")
    if c["v5_0b_group"] == "A" and not (c["implementation_candidate_status"] == "STRUCTURALLY_READY" and c["interpretation_verdict"] == "INTERPRETATION_SUPPORTED"):
        ev.append(f"{cid}: A 그룹 조건 불충족")
    if (c["implementation_candidate_status"] == "DO_NOT_IMPLEMENT" or c["interpretation_verdict"] in ("INTERPRETATION_UNSUPPORTED", "SOURCE_CONFLICT")) and c["v5_0b_group"] != "C":
        ev.append(f"{cid}: 사용 금지 사유가 있는데 C 아님")
    if c["v5_0b_group"] == "A" and c["direction_candidate"] in ("SUPPORT", "WEAKEN"):
        ev.append(f"{cid}: A 그룹에 방향 후보(검토 필요)")
P = {c["candidate_id"]: c for c in C}
for cid, need, grade in (("PERI5-01", ">1 additional criterion", "DEFINITE"), ("PERI5-02", "with 1 additional criterion", "POSSIBLE"), ("PERI5-03", "without additional criteria", "UNLIKELY_REJECTED")):
    if need not in P[cid]["source_locator"] or P[cid].get("guideline_grade") != grade or "footnote b" not in P[cid]["source_locator"]:
        ev.append(f"{cid}: Table 4 등급·각주 표기 불일치")
docs = "\n".join(p.read_text(encoding="utf-8") for p in (H / "docs").glob("*.md"))
for bad in (r"0개\s*=\s*가능(?!성)", r"0\s*=\s*Possible", r"without additional criteri\w+[^\n]{0,30}Possible"):
    if re.search(bad, docs):
        ev.append(f"문서에 잘못된 심낭염 등급 표현: {bad}")
for r in M:
    if r["disease"] == "ACUTE_PERICARDITIS" and r["finding"] == "cardiac troponin elevation" and r["direction_candidate"] in ("SUPPORT", "CRITERION_COMPONENT"):
        ev.append("매트릭스: 트로포닌을 심낭염 기준으로 표기")
    if r["direction_candidate"] == "WEAKEN" and r["source_verified"] not in ("FULL_TEXT", "PARTIAL_BODY_TEXT"):
        ev.append(f"매트릭스 {r['finding']}/{r['disease']}: 원문 미확인 WEAKEN")


# --- 보존 ---
def chk(sha_file, cwd):
    if not Path(cwd).exists():                                       # 사본 검증(변이 시험) 등 기준 폴더가 없을 때
        return (-1, -1)
    p = subprocess.run(["sha256sum", "-c", str(SCR / sha_file)], cwd=cwd, capture_output=True, text=True)
    lines = p.stdout.splitlines()
    return sum(x.endswith(": OK") for x in lines), len(lines)


ref = EXP / "hybrid_reassessment_v4/docs/V4_REPORT.md"
newer = subprocess.run(["find", str(EXP), "-path", str(H), "-prune", "-o", "-type", "f", "-newer", str(ref), "-not", "-path", "*/__pycache__/*", "-print"], capture_output=True, text=True).stdout.split()
arc_ok = all(hashlib.sha256((K / "archive_v5_0_original" / f).read_bytes()).hexdigest() == h for h, f in
             (l.split("  ") for l in (SCR / "v5_0_before_0b.sha").read_text().splitlines()) if f.startswith("knowledge/") for f in [f.split("/", 1)[1]])
pres = {"v5_0_original_archived_identical": arc_ok, "p2_original_p1_hashes": "%d/%d" % chk("p2_preserve.sha", EXP / "hybrid_reassessment_v2"),
        "run1_frozen": "%d/%d" % chk("run1_before.sha", EXP / "hybrid_reassessment_v2"), "files_changed_outside_v5_0_since_v4_report": newer,
        "p2_catalog_unchanged_since_v4": str(EXP / "hybrid_reassessment_v2/knowledge/evidence_relations_p2.json") not in newer,
        "v4_code_unchanged_since_v4_report": not any("hybrid_reassessment_v4" in f for f in newer)}
res = {"STRUCTURE": {"errors": st, "pass": not st}, "EVIDENCE_CONSISTENCY": {"errors": ev, "pass": not ev, "note": "표기 일관성 검사일 뿐 의학 검토 완료 아님"},
       "PRESERVATION": pres, "MEDICAL_REVIEW": "NOT_COMPLETED(전문의 검토 없음)", "CLINICAL_PERFORMANCE": "NOT_EVALUATED",
       "groups": {g: sorted(c["candidate_id"] for c in C if c["v5_0b_group"] == g) for g in "ABC"},
       "counts": {"source_access_status": dict(Counter(c["source_access_status"] for c in C)), "interpretation_verdict": dict(Counter(c["interpretation_verdict"] for c in C)),
                  "implementation_candidate_status": dict(Counter(c["implementation_candidate_status"] for c in C)), "direction_candidate": dict(Counter(c["direction_candidate"] for c in C)),
                  "misinterpretation_risk": dict(Counter(c["misinterpretation_risk"] for c in C))},
       "matrix": {"rows": len(M), "unknown_cells": sum(r["direction_candidate"] == "UNKNOWN" for r in M), "changed_cells": [(r["finding"], r["disease"]) for r in M if r["v5_0b_change"]]},
       "change_log_entries": len(J["v5_0b"]["change_log"])}
(K / "v5_0b_validation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
