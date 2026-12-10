"""EXP-DO-03A-R1 실데이터 구조 검증 실행기(PART B). 진단 성능 평가 아님.

모드
  --dry-run          합성 사례(01A synthetic_cases 의 행만 + 합성 COPD 기록)로 전체 구조 경로를 실행하고 집계만 표준출력. 파일 쓰지 않음.
  --real RUN_ID      실데이터. 아래 조건이 **모두** 참일 때만 실행:
                     (0) 테스트 프로세스가 아님(unittest/pytest/doctest 모듈 없음, DO03A_R1_UNDER_TEST 없음, 실데이터 가드 미설치,
                         python run_r1.py 로 직접 실행) — 테스트 안에서는 다른 조건과 무관하게 무조건 거부
                     (1) 명시 플래그: --real RUN_ID 와 환경변수 DO03A_R1_APPROVED=1
                     (2) RG manifest(EXP-DO-03A-R1) review_status == RUN 이고 protocol.lock.json 존재
                     (3) 실제 사용자 승인 기록 governance/approvals/USER_APPROVAL_EXP-DO-03A-R1.json 이 유효하고 실행 범위(DATA_SCOPE)가 승인 범위 안
                     (4) FREEZE_R1.json 의 사전 고정 SHA 와 현재 코드·계약·지식·프로토콜 SHA 일치
                     (5) 같은 RUN_ID 출력 없음
출력(실데이터): 봉인 ~/medmap_exp_do03a_r1_sealed/<RUN_ID>/{r1_sealed.json, provenance.json}(폴더 700, 파일 600)
              공개 outputs/<RUN_ID>/r1_public.json(600) — 수치 없음: run_id·interpretation_verdict 라벨·interpretation_scope·cohort_matches_01a·공개 정책 문구만.
              코호트 일치 ∧ n_excluded=0 ∧ 모든 변형·시점 n_failed=0 일 때만 작성(라벨 무관 조건). 모든 수치는 봉인. 공개 저장소 반출은 별도 승인.
참조 라벨: cohort.py 에서 코호트 크기 확인(봉인)에만 쓰고 버린다. 구조 평가(structural)·집계(aggregate)는 라벨을 받지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import resource
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENT = "EXP-DO-03A-R1"
TEST_MODULES = ("unittest", "pytest", "_pytest", "doctest")
DATA_SCOPE = (   # 이 실행기가 실제로 쓰는 범위 — 승인 파일 allowed 에 모두 있어야 한다(문자열 일치)
    "기존 MIMIC-IV 및 MIMIC-IV-ED 자료", "기존 Ext-PE DEV 코호트", "기존 승인된 이전 COPD 환자 분석 범위", "기존 T0 및 T1 판단 시점",
    "기존 EXP-DO-01A 대상 환자·방문 선택 규칙", "CPU 기반 제한된 구조 검증", "환자별 그래프 생성", "질병별 판단 상태 분포 집계",
    "근거 가용성 및 데이터 계약 검사", "기존 구조와 신규 구조의 공학적 비교")
MUST_BE_FORBIDDEN = ("Ext-PE TEST 접근", "MC-MED VALIDATION 또는 TEST 접근", "기존 holdout 접근", "새 알고리즘의 임상 성능 평가",
                     "양성·음성 참조 라벨에 따른 성능 최적화")
VARIANTS_RUN = ("LOCAL_TERM_CONFIRMED", "COHORT_DEFINITION")       # 사전 등록: 주(판정 변형) = LOCAL_TERM_CONFIRMED(UMLS CUI·SNOMED IS_A 로컬 확인 — 공식 ICD 맵 아님), 민감도 = COHORT_DEFINITION


class Refused(SystemExit):
    pass


ABORT_ERRORS: tuple = ()
INTERPRETATION_SCOPE = ("구조 검증 전용. 판정 변형 LOCAL_TERM_CONFIRMED(UMLS CUI·SNOMED IS_A 로컬 확인, 공식 ICD 맵 아님).  진단 성능(민감도·특이도·AUC·양성군 비율) 해석 금지. 그래프 생성 ≠ 진단 정확도, 경고 묶음 ≠ 불필요 경고 감소. "
                        "COPD 기록 미전달 ≠ COPD 부재(로컬 용어 확인 실패일 수 있음). D-dimer 는 검사실 abnormal flag(원천 범주)일 뿐 배제 컷오프·단위 해석 금지. "
                        "SpO2 <90% 연구자 관습 기준은 COPD 기저 저산소를 반영하지 않음 — 해석 금지. 0건은 이 관측 집합 한정. 방법별 판정 분포는 봉인(공개 안 함). "
                        "'악화 가설 활성 ∧ COPD_PRESENT 비활성'은 전 사례 실험적 가설 부여 × COPD 기록 미전달의 산물이며 그 조건의 방법 간 차이는 구조 효과 아님. "
                        "ICD-9→ICD-10 전환(2015-10)으로 코드 체계가 기록 시기와 교락. COHORT_DEFINITION 의 COPD 기록 도달 100% 는 코호트 정의상 당연. "
                        "interpretation_verdict 는 사전 고정 규칙(RULE_TEXT)의 결과 라벨만 공개하며 근거 수치는 봉인 — 독립 검증에서 봉인 수치와 대조. "
                        "모듈 추가 ≠ CDSS 완성. 후향·단일기관(MIMIC/BIDMC) DEV 자료 — 외부 검증·임상 사용 근거 아님. 사례×시점 356 은 독립 표본 아님. "
                        "판정 범례: A = 구조 처리 기준 충족(진단 능력 아님) / B = 미확인·보류 다수 = 데이터·지식 병목(성능 아님) / C = 무결성 위반 / "
                        "NONE_OF_A_B = A·B 어느 것도 아님 / B_WITHHELD_FAILURES = 실패 다수로 B 보류. 공개 조건(실패 0·제외 0)에서 verdict 는 {C}, {A}, {A, B} 만 가능. "
                        "verdict 는 전체 집계에 대한 임계 비트이며 군별 분해 없음. cohort_matches_01a 는 작성 조건 표지(파일이 있으면 항상 true)")
PUBLIC_POLICY = ("공개 파일에는 수치를 쓰지 않는다(run_id·판정 라벨·해석 범위·코호트 일치 여부만). 모든 구조 지표 수치·흐름·사분위·비율은 봉인 전용. "
                 "공개 파일은 코호트 일치 ∧ T1 제외 0 ∧ 모든 변형·시점 사례 실패 0 일 때만 작성(라벨과 무관한 조건). 파일 권한 600, outputs/ 는 .gitignore, "
                 "공개 저장소 반출은 별도 사용자 승인 필요. 봉인 파일·가림 미리보기·실행 로그·done marker 는 로컬 열람 전용(외부 전송·외부 LLM 검토 금지)")
PUBLIC_KEYS = ("run_id", "interpretation_verdict", "interpretation_scope", "cohort_matches_01a", "public_policy")


def test_process_reasons() -> list[str]:
    """테스트·import 맥락 표식. 하나라도 있으면 실데이터 모드를 거부한다(01B 사고 재발 방지: manifest 상태와 무관)."""
    why = [m for m in TEST_MODULES if m in sys.modules]
    if os.environ.get("DO03A_R1_UNDER_TEST"):
        why.append("ENV_DO03A_R1_UNDER_TEST")
    g = sys.modules.get("do02a_data_guard")
    if g is not None and getattr(g, "installed", lambda: False)():
        why.append("DO02A_GUARD_INSTALLED")
    g2 = sys.modules.get("ontology.data_guard")
    if g2 is not None and getattr(g2, "is_installed", lambda: False)():
        why.append("DO02B_GUARD_INSTALLED")
    main = sys.modules.get("__main__")
    mf = getattr(main, "__file__", None)
    if not mf or Path(mf).resolve() != Path(__file__).resolve():
        why.append("NOT_INVOKED_AS_SCRIPT")
    return why


def manifest_status(rg_dir: Path) -> tuple[str, bool]:
    m = rg_dir / "manifest.yaml"
    if not m.exists():
        return "MISSING", False
    x = re.search(r"^review_status:\s*(\S+)", m.read_text(encoding="utf-8"), re.M)
    return (x.group(1).strip("'\"") if x else "MISSING"), (rg_dir / "protocol.lock.json").exists()


def check_approval(path: Path) -> dict:
    if not Path(path).exists():
        raise Refused("BLOCKED: 사용자 승인 기록 없음")
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    probs = []
    if d.get("experiment") != EXPERIMENT:
        probs.append("experiment")
    if d.get("approved_by") != "user" or not d.get("user_confirmed_at"):
        probs.append("approved_by/user_confirmed_at")
    miss = [s for s in DATA_SCOPE if s not in (d.get("allowed") or [])]
    if miss:
        probs.append(f"scope_not_approved:{miss}")
    nf = [s for s in MUST_BE_FORBIDDEN if s not in (d.get("not_allowed") or [])]
    if nf:
        probs.append(f"forbidden_list_incomplete:{nf}")
    if probs:
        raise Refused(f"BLOCKED: 승인 기록 불충분 {probs}")
    return d


def gate(argv_real: str | None, env: dict, rg_dir: Path, approval_path: Path, freeze_diff, out_dirs, in_test: list) -> dict:
    """실행 조건 검사(순수 함수 — 데이터 접근 없음). 테스트 프로세스 표식이 있으면 무조건 거부(첫 검사)."""
    if in_test:
        raise Refused(f"BLOCKED_TEST_PROCESS: 테스트·import 맥락에서는 실데이터 모드 금지 {in_test}")
    if not argv_real:
        raise Refused("BLOCKED: --real RUN_ID 플래그 없음")
    if env.get("DO03A_R1_APPROVED") != "1":
        raise Refused("BLOCKED: DO03A_R1_APPROVED=1 없음")
    st, locked = manifest_status(rg_dir)
    if st != "RUN" or not locked:
        raise Refused(f"BLOCKED: RG review_status={st} lock={locked} (RUN + protocol.lock.json 필요)")
    appr = check_approval(approval_path)
    diff = freeze_diff()
    if diff:
        raise Refused(f"BLOCKED: 사전 고정 SHA 불일치 {diff[:5]}")
    for p in out_dirs:
        if Path(p).exists():
            raise Refused("BLOCKED: 같은 RUN_ID 출력 존재")
    return appr


# ── 사전 고정(FREEZE) ──────────────────────────────────────────────────────────────────────
def frozen_files() -> dict:
    from r1 import _paths as P
    code = ([HERE / "run_r1.py", HERE / "make_freeze_r1.py"] + sorted((HERE / "r1").glob("*.py")) + sorted((HERE / "tests").glob("*.py"))
            + [HERE / "tools" / "extract_copd_terminology_ids.py"])
    dep = ([P.D03A / "md03a" / f for f in ("core.py", "engine.py", "integration.py", "evidence_fusion.py", "patient_graph.py",
                                          "alert_management.py", "conflict_resolution.py", "baselines_m0.py", "module_loader.py", "_paths.py",
                                          "guards.py")]
           + [P.D02B / "ontology" / f for f in ("schema.py", "store.py", "codes.py", "patient_kg.py", "migrate_relations.py", "m3m4_adapter.py",
                                               "validators.py", "query.py", "data_guard.py", "__init__.py", "builder.py")]
           + [P.D01B / f for f in ("coexistence_audit.py", "baseline_m1.py", "knowledge_loader.py", "provenance.py", "FREEZE.json")]
           + [P.D01A / f for f in ("run_dev_pilot.py", "asof_adapter.py", "do01_baselines.py", "do01_failure_types.py", "knowledge_pe_copd.py")]
           + [P.GE_DIR / "graph_engine.py", P.EXP / "medmap_final_demo/medmap_demo/events.py", P.EXP / "medmap_final_demo/medmap_demo/replay.py"])
    contract = [P.COMMON / "contract.py", HERE / "r1" / "contract_r1.py"]
    knowledge = [P.D03A / "disease_modules" / "copd.yaml", P.D03A / "disease_modules" / "pe.yaml", P.D02B / "modules" / "core_copd_pe.yaml",
                 P.D01B / "knowledge" / "relations.yaml", P.KNOWLEDGE / "copd_terminology_ids.json",
                 Path.home() / "medmap/data/dismech/raw/dismech/kb/disorders/Pulmonary_Embolism.yaml",
                 Path.home() / "medmap/data/dismech/raw/dismech/kb/disorders/Chronic_Obstructive_Pulmonary_Disease.yaml",
                 Path.home() / "medmap/data/hpo/hp.obo"]
    protocol = [HERE / "PROTOCOL.md", P.APPROVAL]
    return {"code": code, "dependencies": dep, "contract": contract, "knowledge": knowledge, "protocol": protocol}


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else "MISSING"


def freeze_state() -> dict:
    from r1 import _paths as P
    return {grp: {str(Path(p).resolve().relative_to(P.WT)) if str(Path(p).resolve()).startswith(str(P.WT)) else str(p): _sha(p)
                  for p in ps} for grp, ps in frozen_files().items()}


def freeze_diff(path: Path = HERE / "FREEZE_R1.json") -> list:
    if not path.exists():
        return ["FREEZE_R1.json 없음"]
    want, now = json.loads(path.read_text(encoding="utf-8")), freeze_state()
    out = []
    for grp in set(want) | set(now):
        for k in set(want.get(grp, {})) | set(now.get(grp, {})):
            if want.get(grp, {}).get(k) != now.get(grp, {}).get(k):
                out.append(f"{grp}:{k}")
    return sorted(out)


# ── 실행 ───────────────────────────────────────────────────────────────────────────────────
def evaluate(struct_cases: list, variant: str, log=lambda m: None) -> list:
    from md03a.module_loader import default_modules, index_modules
    from ontology.migrate_relations import build_core_store
    from r1.copd_mapping import StandardMappingTable
    from r1.structural import run_case, timepoints
    global ABORT_ERRORS
    ABORT_ERRORS = _abort_errors()
    store, _ = build_core_store()
    mis = index_modules(store, default_modules())
    table = StandardMappingTable()
    out, fails = [], 0
    for i, c in enumerate(struct_cases):
        for tp, T in timepoints(c):
            try:
                s = run_case(store, mis, c, tp, T, table, variant)
            except ABORT_ERRORS:                         # 환자 혼입·참조 기준 누수: 사례 실패로 계속하지 않고 실행 전체 즉시 중단
                raise
            except Exception as e:                       # 그 밖의 사례 실패는 계수하고 계속(조용히 버리지 않음 — 종류를 남김)
                fails += 1
                s = {"case_key": c.case_key, "tp": tp, "FAILED": type(e).__name__}
            out.append(s)
        if (i + 1) % 25 == 0:
            log(f"{variant} {i + 1} cases")
    return out


def _abort_errors():
    from r1.copd_mapping import PatientMixError
    from r1.structural import ReferenceLeak
    return (PatientMixError, ReferenceLeak)


def split_failed(summ: list) -> tuple[list, dict]:
    ok = [s for s in summ if "FAILED" not in s]
    fail = {}
    for s in summ:
        if "FAILED" in s:
            fail[f"{s['tp']}|{s['FAILED']}"] = fail.get(f"{s['tp']}|{s['FAILED']}", 0) + 1
    return ok, fail


def build_flow(n_loader: int, n_excl: int, n_struct: int, failed: dict, results: dict) -> dict:
    """흐름(봉인 전용, 공정 계수): 01A 로더 사례 → T1 제외 → n_struct → 변형·시점별 실패 / n_ok. 공개하지 않는다
    (공개 파일은 verdict 라벨만). n_excluded ≠ 0 또는 n_failed ≠ 0 이면 공개 파일 미작성(public_blockers)."""
    out = {"n_cohort_from_01a_loader": n_loader, "n_excluded_t1_not_before_reference": n_excl, "n_struct": n_struct}
    for v in results:
        out[v] = {tp: {"n_ok": sum(1 for s in results[v] if s["tp"] == tp),
                       "n_failed": sum(n for k, n in failed[v].items() if k.startswith(tp + "|")),
                       "failed_by_type": {k.split("|", 1)[1]: n for k, n in failed[v].items() if k.startswith(tp + "|")}} for tp in ("T0", "T1")}
        for tp in ("T0", "T1"):
            assert out[v][tp]["n_ok"] + out[v][tp]["n_failed"] == n_struct, "흐름 불일치"
    return out


def public_blockers(cohort_check: dict, flow: dict, results: dict) -> list:
    """공개 파일 작성 조건(라벨 무관): 코호트 일치 ∧ T1 제외 0 ∧ 모든 변형·시점 n_failed 0. 막는 이유 목록(비면 작성)."""
    why = []
    if not cohort_check.get("matches_01a_reported_counts"):
        why.append("COHORT_MISMATCH")
    if flow.get("n_excluded_t1_not_before_reference", 0) != 0:
        why.append("T1_EXCLUSION_NONZERO")
    if any(flow[v][tp]["n_failed"] != 0 for v in results for tp in ("T0", "T1")):
        why.append("CASE_FAILURE_NONZERO")
    return why


def build_outputs(run_id, struct, cohort_check, flow01a, ext, results, failed, cost):
    """봉인·공개 문서 생성(순수 함수). 공개 작성 조건(public_blockers)을 못 맞추면 공개 문서 None. 공개 문서에는 수치 없음."""
    from r1.aggregate import interpret, paired_tables, public_aggregate, sealed_aggregate
    main_v, sens_v = VARIANTS_RUN
    flow = build_flow(cohort_check["n_cases_from_01a_loader"], cohort_check["excluded_t1_not_before_reference"], len(struct), failed, results)
    interp = {v: interpret(results[v], len(struct), failed[v]) for v in VARIANTS_RUN}
    from r1.aggregate import sealed_rates
    sealed_doc = {"run_id": run_id, "experiment": EXPERIMENT, "cohort_check": cohort_check, "flow_01a": flow01a, "flow": flow, "failed": failed,
                  "cost": cost, "decision_variant": main_v, "interpretation": interp, "sealed_rates": sealed_rates(results),
                  "paired": paired_tables(results[main_v], results[sens_v], main_v, sens_v),
                  "aggregate": {v: sealed_aggregate(results[v]) for v in VARIANTS_RUN}, "cases": results}
    sealed_doc["masked_preview_internal"] = public_aggregate(results, flow, external_cells=ext, struct_keys=[c.case_key for c in struct])
    sealed_doc["public_suppression"] = sealed_doc["masked_preview_internal"].pop("_sealed_suppression")
    why = public_blockers(cohort_check, flow, results)
    sealed_doc["public_file"] = {"written": not why, "blocked_by": why}
    if why:
        return sealed_doc, None
    public_doc = {"run_id": run_id, "interpretation_verdict": {v: list(interp[v]["verdict"]) for v in VARIANTS_RUN},
                  "interpretation_scope": INTERPRETATION_SCOPE, "cohort_matches_01a": True, "public_policy": PUBLIC_POLICY}
    assert tuple(public_doc) == PUBLIC_KEYS
    return sealed_doc, public_doc


def dry_run_cases() -> list:
    """01A 합성 사례의 행만(라벨·참조 시각 버림) + 합성 COPD 기록. 구조 경로 점검용."""
    import run_dev_pilot as P01
    from datetime import timedelta
    from r1.copd_mapping import DiagnosisRecord
    from r1.structural import StructCase
    out = []
    codes = (("ICD10CM", "J449"), ("ICD10CM", "J441"), ("ICD9CM", "496"), ("ICD9CM", "49121"))
    for n, c in enumerate(P01.synthetic_cases()):
        key = c["key"]
        rows = tuple(r for r in c["rows"] if r["concept"] != "CTPA")      # 참조 행은 코호트 층에서 이미 없음(01A real_cases 와 같게)
        sysn, code = codes[n % len(codes)]
        rec = DiagnosisRecord(key, f"{key}:prior_adm_0:{code}", sysn, code, c["intime"] - timedelta(days=200), "SYNTHETIC", "prior_adm_0")
        out.append(StructCase(key, c["intime"], c["t1"], rows, (rec,)))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--real", metavar="RUN_ID")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    from r1 import _paths as P
    if a.dry_run:
        res, fails = {}, {}
        cases = dry_run_cases()
        for v in VARIANTS_RUN:
            res[v], fails[v] = split_failed(evaluate(cases, v))
        chk = {"n_cases_from_01a_loader": len(cases), "excluded_t1_not_before_reference": 0, "matches_01a_reported_counts": True}
        sd, pd = build_outputs("DRY_RUN", cases, chk, {}, [], res, fails, {})
        sd.pop("cases")
        print(json.dumps({"mode": "DRY_RUN_SYNTHETIC", "sealed_style": sd, "public_style": pd}, ensure_ascii=False, indent=1, default=str)[:20000])
        return 0
    run_id = a.real
    if not re.fullmatch(r"[A-Za-z0-9_\-]{6,80}", run_id or ""):
        raise Refused("BLOCKED: RUN_ID 형식")
    sealed = P.SEALED_ROOT / run_id
    pub = HERE / "outputs" / run_id
    appr = gate(run_id, dict(os.environ), P.RG_DIR, P.APPROVAL, freeze_diff, (sealed, pub), test_process_reasons())
    import provenance as PV
    from r1.cohort import load_cohort
    sealed.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(sealed.parent, 0o700)
    sealed.mkdir()
    os.chmod(sealed, 0o700)
    import run_dev_pilot as P01
    fz = frozen_files()
    rec = PV.RunRecord(run_id, sealed / "provenance.json", code_files=fz["code"] + fz["dependencies"] + fz["contract"],
                       protocol_files=fz["protocol"] + fz["knowledge"] + [P.RG_DIR / "manifest.yaml", P.RG_DIR / "protocol.lock.json",
                                                                         HERE / "FREEZE_R1.json"],
                       input_files=[P01.EXTPE, P01.RAD, P01.ED, P01.H / "admissions.csv.gz", P01.H / "diagnoses_icd.csv.gz",
                                    P01.H / "patients.csv.gz", P01.H / "d_labitems.csv.gz", P01.H / "labevents.csv.gz"],
                       command=[sys.executable] + sys.argv, log_path=os.environ.get("DO03A_R1_LOG"), packages=("pyyaml", "numpy", "pandas"))
    rec.start()
    rec.data["approval"] = {"path": str(P.APPROVAL), "sha256": _sha(P.APPROVAL), "user_confirmed_at": appr.get("user_confirmed_at"),
                            "scope_checked": list(DATA_SCOPE)}
    rec.data["data_scope"] = {"cohort": "Ext-PE DEV(01A 규칙) × 이전 COPD 코드 × CTPA 방문(01A 방문 선택)", "timepoints": ["T0", "T1"],
                              "not_accessed": list(MUST_BE_FORBIDDEN)}
    rec.data["resource_limits"] = {"timeout_s": 3600, "ram_guard_pct": 90, "cpu_only": True}
    t0 = time.time()

    def log(msg):
        print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)
    rc = 1
    outs = []
    try:
        if test_process_reasons():                         # 로더 직전 재확인
            raise Refused("BLOCKED_TEST_PROCESS(재확인)")
        struct, cohort_check, flow, ext = load_cohort(log)
        log(f"cohort n={len(struct)} matches_01a={cohort_check['matches_01a_reported_counts']}")
        results, failed = {}, {}
        for v in VARIANTS_RUN:
            ok, fail = split_failed(evaluate(struct, v, log))
            results[v] = ok
            failed[v] = fail
        peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        cost = {"elapsed_s": round(time.time() - t0, 1), "peak_rss_mib": round(peak_kb / 1024, 1)}
        sealed_doc, public_doc = build_outputs(run_id, struct, cohort_check, flow, ext, results, failed, cost)
        del ext
        sp = sealed / "r1_sealed.json"
        fd = os.open(sp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sealed_doc, f, ensure_ascii=False, indent=1, default=str)
        outs = [sp]
        if public_doc is not None:                          # 작성 조건(코호트 일치 ∧ T1 제외 0 ∧ 실패 0)을 만족할 때만, 권한 600
            pub.mkdir(parents=True)
            pp = pub / "r1_public.json"
            fd2 = os.open(pp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd2, "w", encoding="utf-8") as f:
                json.dump(public_doc, f, ensure_ascii=False, indent=1)
            outs.append(pp)
        else:
            log(f"public file NOT written (sealed only): {sealed_doc['public_file']['blocked_by']}")
        rc = 0
        log(f"done elapsed={cost['elapsed_s']}s peak_rss={cost['peak_rss_mib']}MiB")
    finally:
        rec.data["cost_final"] = {"elapsed_s": round(time.time() - t0, 1),
                                  "peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}
        rec.finish(rc, outs)
    return rc


if __name__ == "__main__":
    sys.exit(main())
