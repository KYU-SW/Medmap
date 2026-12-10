"""코호트 층(참조 기준을 아는 유일한 R1 모듈). 실데이터 실행기 run_r1.py 만 import 한다 — 구조 평가 모듈(structural·aggregate)은 이 모듈을
import 하지 않는다(정적 테스트가 확인).

역할(사양 §8 '코호트 식별·범위 검증 최소 접근')
  1 01A 로더 real_cases(읽기 전용 import, 코드 무수정, 01B FREEZE SHA 로 고정)를 그대로 호출한다 — DEV 해시·T0/T1·방문 선택 규칙 그대로.
  2 01A 로더 안의 두 순수 함수 호출만 '관찰'한다(동작 변경 없음, 원 함수 결과를 그대로 반환):
       prior_available(…, is_copd, latest=True)  → 사례마다 이전 COPD 코드 기록(원 코드·버전·이용 가능 시각·출처) — 01A 사례 순서와 1:1 대조
       choose_visits(visits)                     → 선택된 환자 식별자 → R1 독자 DEV 해시로 재확인(DEV 외 환자면 중단). 식별자는 메모리에서 버림
  3 사례를 StructCase(참조 기준 없음)로 바꾸고 **라벨 무관 새 키(실행별 무작위 순열, 대응표 미저장)** 를 붙인다(01A 키는 라벨→시각 순이라 라벨을 드러냄).
     참조 라벨은 코호트 크기 확인(01A 보고 10/168 과 대조, 봉인)과 봉인 내부 가림 미리보기용 '이름 없는 외부 집합'에만 쓴 뒤 버린다(공개 파일은 verdict 라벨만).
     T1 ≥ 참조 결과 이용 가능 시각인 사례는 01A 어댑터 규칙대로 제외(계수).
"""
from __future__ import annotations

import collections
import hashlib
from contextlib import contextmanager
from datetime import timezone

from . import _paths  # noqa: F401
from .copd_mapping import DiagnosisRecord
from .structural import StructCase

EXPECTED_01A = {"PE_POS": 10, "PE_NEG": 168}          # 01A RESULTS_DO01A_PILOT / 01B 보고(사양 §8)
SRC_TYPE = {"adm": "HOSP_DIAGNOSES_ICD(available=dischtime)", "ed": "ED_DIAGNOSIS(available=ed outtime)"}


class CohortError(RuntimeError):
    pass


def r1_is_dev(subject_id: str) -> bool:
    """01A is_dev 와 독립 구현(같은 사전 등록 규칙): sha256('EXTPE|'+subject_id) 첫 16진 문자가 0~3 이면 DEV."""
    return hashlib.sha256(("EXTPE|" + str(subject_id)).encode()).hexdigest()[0] in "0123"


def verify_dev_scope(subject_ids) -> None:
    bad = sum(1 for s in subject_ids if not r1_is_dev(s))
    if bad:
        raise CohortError(f"DEV 외 환자 {bad}명이 선택됨 — 실행 중단(Ext-PE TEST 접근 금지)")


@contextmanager
def observe_01a(P01):
    """01A 모듈 전역 함수 두 개를 같은 결과를 돌려주는 관찰자로 잠시 바꾼다(코드 파일 무수정, 종료 시 원복)."""
    orig_prior, orig_choose = P01.prior_available, P01.choose_visits
    cap = {"copd_latest": [], "chosen_subjects": None}

    def prior_obs(entries, t, pred, latest=False):
        out = orig_prior(entries, t, pred, latest)
        if latest and pred is P01.is_copd:
            recs = []
            for j, (dt, src, cs) in enumerate(entries):
                if dt is not None and dt < t:
                    for code, ver in cs:
                        if P01.is_copd(code, ver):
                            recs.append((j, src, code, ver, dt))
            cap["copd_latest"].append((t, out, recs))
        return out

    def choose_obs(visits):
        chosen, stat = orig_choose(visits)
        cap["chosen_subjects"] = [v["subject"] for v in chosen]
        return chosen, stat
    P01.prior_available, P01.choose_visits = prior_obs, choose_obs
    try:
        yield cap
    finally:
        P01.prior_available, P01.choose_visits = orig_prior, orig_choose


def new_keys(n: int, rng=None) -> list:
    """라벨 무관 재키: 실행마다 무작위 순열(rng 기본 = OS 난수). 01A 사례 순서(라벨→도착 시각 정렬)와 독립. 대응표는 저장하지 않는다."""
    import secrets
    rng = rng or secrets.SystemRandom()
    perm = list(range(n))
    rng.shuffle(perm)
    return [f"r1c_{p + 1:04d}" for p in perm]


def to_struct(cases: list, cap: dict, rng=None) -> tuple[list, dict, list]:
    """01A 사례 → StructCase(새 키). 반환 (구조 입력 목록(새 키 순 정렬), 코호트 점검 dict — 봉인 전용,
    외부 집합 목록 — 01A 공개물이 드러내는 군 크기 집합을 이름 없이(봉인 미리보기 교차 가림 전용, 저장 안 함))."""
    if len(cap["copd_latest"]) != len(cases):
        raise CohortError(f"COPD 기록 관찰 수 {len(cap['copd_latest'])} ≠ 사례 수 {len(cases)} — 01A 로더 구조 변경 의심")
    utc = timezone.utc
    out, check = [], collections.Counter()
    groups = collections.defaultdict(set)
    nk = new_keys(len(cases), rng)
    for c, (t, latest, recs), key in zip(cases, cap["copd_latest"], nk):
        if t.replace(tzinfo=utc) != c["intime"]:
            raise CohortError("COPD 기록 관찰 순서가 사례 순서와 다름")
        if latest is None or not recs:
            raise CohortError("코호트 사례인데 이전 COPD 코드 없음 — 01A 규칙 불일치")
        check[f"label:{c['label']}"] += 1
        if not (c["t1"] < c["ref_available_at"]):
            check["excluded_t1_not_before_reference"] += 1
            continue
        groups[c["label"]].add(key)
        drs = tuple(DiagnosisRecord(patient_key=key, source_record_key=f"{key}:prior_{src}_{j}:{code}", event_key=f"{key}:prior_{src}_{j}",
                                    code_system="ICD10CM" if ver == "10" else "ICD9CM" if ver == "9" else f"ICD?{ver}", original_code=code,
                                    available_at=dt.replace(tzinfo=utc), source_type=SRC_TYPE.get(src, src), encounter_key=f"prior_{src}_{j}",
                                    source_version="MIMIC-IV 3.1 diagnoses_icd / MIMIC-IV-ED 2.2 diagnosis")
                    for j, src, code, ver, dt in recs)
        out.append(StructCase(key, c["intime"], c["t1"], tuple({**r, "case_key": key} for r in c["rows"]), drs))
    out.sort(key=lambda x: x.case_key)
    n = {k.split(":", 1)[1]: v for k, v in check.items() if k.startswith("label:")}
    chk = {"n_cases_from_01a_loader": len(cases), "n_struct_cases": len(out),
           "excluded_t1_not_before_reference": check.get("excluded_t1_not_before_reference", 0),
           "matches_01a_reported_counts": n == EXPECTED_01A, "label_counts_sealed_only": n,
           "rekey": "실행별 무작위 순열(라벨 무관), 대응표 미저장"}
    ext = [frozenset(g) for _l, g in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
    return out, chk, ext


def load_cohort(log) -> tuple[list, dict, dict, list]:
    """실데이터: 01A 로더 호출 → (StructCase 목록, 코호트 점검(봉인), 01A 흐름표(봉인)). 참조 라벨은 여기서 버린다."""
    import run_dev_pilot as P01
    with observe_01a(P01) as cap:
        cases, flow = P01.real_cases(log)
    if cap["chosen_subjects"] is None:
        raise CohortError("방문 선택 관찰 실패")
    verify_dev_scope(cap["chosen_subjects"])
    if len(cap["chosen_subjects"]) != len(cases):
        raise CohortError("선택 방문 수 ≠ 사례 수")
    cap["chosen_subjects"] = None
    struct, chk, ext = to_struct(cases, cap)
    chk["dev_scope_verified_independent_hash"] = True
    del cases
    return struct, chk, flow, ext
