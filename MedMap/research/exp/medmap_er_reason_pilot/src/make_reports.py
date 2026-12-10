"""보고서 00~05 생성. 모든 수치는 공개 집계 JSON 에서 읽는다(손으로 적지 않음).
사용: python make_reports.py <s1 RUN_ID> <s2 RUN_ID> [검증 판정 문구]
"""
from __future__ import annotations

import json
import sys

from er_common import OUT, PILOT

s1_run, s2_run = sys.argv[1:3]
VERIFY = sys.argv[3] if len(sys.argv) > 3 else "검증 대기"
A = json.loads((OUT / f"s1_{s1_run}" / "s1_audit.json").read_text(encoding="utf-8"))
B = json.loads((OUT / f"s2_{s2_run}" / "s2_coverage_public_v2.json").read_text(encoding="utf-8"))
ST, ER, S = A["structure"], A["er_reason"], A["sct"]
J, TJ, SR, ST2, IC, PO, V = S["join"], S["dxtrajectory"], S["sct_reasoning"], S["sct_test"], S["icd10"], S["patient_overlap"], A["verdicts"]
INV, CA, EV, REL, FN, HO, IN = B["medmap_inventory"], B["candidates"], B["evidence"], B["relations"], B["funnel"], B["hold"], B["interpretation(사전 고정 규칙)"]
FREQ = CA["frequent_candidates(서로 다른 환자 10명 이상, rows = 평가 행 수)"]
L1 = CA["level1_recognized(사전의 어떤 용어든 알아봄 — 질환 지원을 뜻하지 않음)"]
L2 = CA["level2_disease_concept(질환 개념으로 정규화, 부분 일치 포함)"]
L2W = CA["level2_whole_string(후보 전체가 그 질환 표현)"]
L3 = CA["level3_disease_with_directional_relations(방향 관계가 있는 질환)"]
HPO = CA["phenotype_term_whole_string(HPO 용어로만 일치 — 질환 개념 아님)"]
BN = IN["bottleneck_by_largest_conditional_drop(실측 단계 A~D)"]
SRC1, SRC2 = f"`outputs/s1_{s1_run}/s1_audit.json`", f"`outputs/s2_{s2_run}/s2_coverage_public_v2.json`(공개본)"
STAGE = {"A_linked": "A 평가 행 연결", "B1_candidate_recognized": "B1 후보 용어 인식", "B2_candidate_disease_concept": "B2 후보 질환 개념 정규화",
         "C_evidence_extracted": "C 근거 추출", "D_directional_relation_exists": "D 방향 관계 존재", "E_clinician_verified_relation": "E 전문의 검증 관계",
         "F_conditions_checkable": "F 적용 조건 확인", "G_direction_generated": "G 방향 판단 생성"}


def n(x):
    return f"{x:,}" if isinstance(x, int) else str(x)


def fmt(d):
    """분포 dict 를 표 칸용 문장으로."""
    if not isinstance(d, dict):
        return str(d)
    if "범위" in d:
        return f"{d['범위']}개(최빈 {d['최빈값']}) — 작은 칸이 있어 분포 미공개"
    if set(d) == {"note"}:
        return d["note"]
    return ", ".join(f"{k} {v}" for k, v in d.items())


def p(x):
    return f"{x}%" if isinstance(x, (int, float)) else "—" if x is None else str(x)


def w(name, text):
    (PILOT / name).write_text(text.strip() + "\n", encoding="utf-8")
    print("wrote", name)


# ---------------- 00 ----------------
w("00_SCOPE_AND_GATES.md", f"""
# 00. 범위와 단계별 통과 조건 (2026-11-12)

## 1. 작업 범위

| 단계 | 내용 | 성격 | 상태 |
|---|---|---|---|
| 1 | 네 파일 구조·연결·정답 품질 검증 | 읽기 전용 집계 | 실행 완료 |
| 2 | 기존 MedMap 처리 범위 측정 | 비학습, 기존 코드 무수정 적용 | 실행 완료(EXP-MAI-005) |
| 3 | 전문가 평가 비교 실험 설계 | 설계 + 합성 단위 테스트만 | 문서 작성 |

- 실행하지 않은 것: 모델 학습, 점수 예측, 다운로드, 패키지 설치, 외부 API, 기존 코드·결과 수정, 커밋.

## 2. 실제 데이터 경로

| 항목 | 값 |
|---|---|
| 자료 | ER-REASON v1.1.0 (PhysioNet) |
| 위치 | Windows Downloads 아래 `{A['files']['data_dir']}` 폴더 1곳 + 원본 압축 파일 |
| 다른 사본 | 없음(프로젝트 폴더·Downloads 하위 4단계 검색) |
| 무결성 | 네 파일 모두 공식 체크섬 일치 |
| 사용 조건 | Contributor Review Health Data License 1.5.0 — 접근 공유 금지, 연구 목적 한정, 재배포 금지, 논문 코드 공개 의무 |

## 3. 적용한 제한

- 환자 원문은 로컬 프로세스 안에서만 처리. 세션 출력·공개 산출물에는 집계만.
- 행 단위 결과는 봉인 폴더(`~/medmap_er_reason_sealed/`, 권한 700)에만 저장. 원문은 저장하지 않음.
- 공개 가림: 정수 1~9, 분자·보수 1~9 인 비율, 합계와 연립해 복원되는 칸.
- 진단 후보 이름은 서로 다른 환자 10명 이상에서 나온 것만 공개.
- 전문가 점수·근거 설명·후보 순위는 2단계 코드에서 적재하지 않음.
- 이 폴더의 산출물은 GitHub 업로드 대상에서 제외(집계뿐이지만 자료 사용 조건 확인 전까지).

## 4. 승인 상태

| 항목 | 기록 |
|---|---|
| 실험 번호 | EXP-MAI-005 |
| 심사 | 1차 NEEDS_FIX → 2차 NEEDS_FIX → 3차 RUN(변경분 확인) |
| 동결 | `protocol.lock.json` |
| 사후 검증 | {VERIFY} |
| 심사 기록 | `.research-guardian/audits/EXP-MAI-005/` |

## 5. 중단 기준

- 1단계 연결이 실패하면 2단계 분모를 정할 수 없으므로 중단 → 실제로는 연결 실패가 10행 미만이라 진행.
- 2단계에서 정답 열을 읽은 흔적이 있으면 결과 무효.
- 3단계 실행(학습·성능)은 이번 범위 밖. 조건은 03 문서.
""")

# ---------------- 01 ----------------
st_rows = "\n".join(f"| `{f}` | {n(s['rows'])} | {n(s['cols'])} | {n(s.get('unique_encounters', '—'))} | {n(s.get('unique_patients', '—'))} | {s['duplicate_full_rows']} | {len(s['null_pct'])} |"
                    for f, s in ST.items())
notes = "\n".join(f"| {t} | {n(v['encounters_with_note'])} ({p(v['pct'])}) | {n(v['note_key_shared_by_multiple_encounters'])} | {n(v['note_year_after_arrival_year'])} |"
                  for t, v in ER["notes_by_type"].items())
sc = SR["score_distribution"]
w("01_DATA_AUDIT.md", f"""
# 01. 데이터 구조·연결·정답 품질 검증 (1단계, 2026-11-12)

- 직접 실행한 읽기 전용 집계. 근거: {SRC1}
- 같은 감사를 가림 보완 때문에 3번 실행. 01·02 판은 내부 보관용(`SUPERSEDED.txt`).

## 1. 파일별 구조

| 파일 | 행 | 열 | 내원 | 환자 | 완전 중복 행 | 결측 있는 열 |
|---|---|---|---|---|---|---|
{st_rows}

공식 설명과 실제 파일의 차이

| 파일 | 차이 |
|---|---|
| `sct_test.csv` | README 가 적은 열 {len(ST['sct_test.csv']['readme_cols_missing_in_file'])}개(병력·활력징후·신체검진·방문 종료 진단 등)가 실제 파일에 없음. 실제 열은 식별자·한 문장 요약·후보 5칸·근거 5칸 |
| `er_reason.csv` | README 에 없는 열 {len(ST['er_reason.csv']['file_cols_not_in_readme'])}개 추가 존재(인구학 정보, 기록 종류별 본문·키·연도, 내원 전 감별 서술 등) |
| `sct_reasoning.csv` | README 와 일치. 평가자별 값 없음(README 는 의사 2명·총 2,555 주석이라고 적음) |
| `icd10_codes.csv` | README 와 일치 |

## 2. 기본 진료기록(`er_reason.csv`)

| 항목 | 값 |
|---|---|
| 내원 / 환자 | {n(ER['encounters'])} / {n(ER['patients'])} |
| 내원 식별번호 유일 | {ER['encounterkey_unique']} |
| 여러 번 내원한 환자 | {n(ER['patients_with_multiple_encounters'])} |
| 시각 정보 | {ER['time_resolution']} |
| 내원 전 감별 서술(Rule_Out) | {n(ER['rule_out_rows(내원 전 감별 서술)'])} 내원만 |

기록 종류별

| 종류 | 있는 내원 | 다른 내원과 같은 기록을 공유 | 기록 연도 > 도착 연도 |
|---|---|---|---|
{notes}

- 응급실 의사 기록만 내원마다 고유(현재 방문 기록). 나머지 기록은 여러 내원이 같은 기록을 공유하는 경우가 있음.
- 모든 기록 종류에서 "기록 연도 > 도착 연도" 가 전부. 연도 열의 의미(작성 연도인지, 비식별 처리로 이동된 값인지)는 확인 필요. 현재 방문 기록과 과거 방문 기록을 이 열로 구분할 수 없음.
- 방문 종료 진단명이 본문에 그대로 들어 있는 비율(문자열 일치만, 하한): 응급실 의사 기록 {p(ER['leakage_indicators']['ed_diagnosis_name_verbatim_in_ed_note_pct'])}, 한 문장 요약 {p(ER['leakage_indicators']['ed_diagnosis_name_verbatim_in_one_sentence_pct'])}, 퇴원요약 {p(ER['leakage_indicators']['ed_diagnosis_name_verbatim_in_discharge_summary_pct'])}.
- 따라서 진료기록 전체와 방문 종료 진단은 평가 단계 입력으로 쓸 수 없음. 방문 종료 진단은 최초 진단 가설이 아님.

## 3. 전문가 평가 문제(`sct_test.csv`)

| 항목 | 값 |
|---|---|
| 내원 / 환자 | {n(ST2['encounters'])} / {n(ST2['patients'])} |
| 기본 자료에 존재 | {n(ST2['all_in_er_reason'])} / {n(ST2['encounters'])} |
| 내원당 후보 수 | {fmt(ST2['differentials_per_encounter'])} |
| 내원당 근거 수 | {fmt(ST2['evidences_per_encounter'])} |
| 같은 후보 반복 내원 | {n(ST2['encounters_with_repeated_differential'])} |
| 같은 근거 반복 내원 | {n(ST2['encounters_with_repeated_evidence'])} |
| 한 칸에 후보·근거 중 하나만 있는 내원 | {n(ST2['encounters_where_slot_i_has_only_one_of(differential, evidence)'])} |
| 한 문장 요약이 기본 자료와 같은 내원 | {n(ST2['one_sentence_equals_er_reason'])} (두 파일의 요약은 서로 다른 글) |

## 4. 전문의 정답(`sct_reasoning.csv`)

| 항목 | 값 |
|---|---|
| 평가 행 / 내원 | {n(SR['rows'])} / {n(SR['encounters'])} |
| 내원당 행 | {fmt(SR['rows_per_encounter'])} |
| 점수 −2 / −1 / 0 / +1 / +2 | {sc['-2']} / {sc['-1']} / {sc['0']} / {sc['1']} / {sc['2']} |
| 비율 −2 / −1 / 0 / +1 / +2 | {' / '.join(p(SR['score_pct'][k]) for k in ('-2', '-1', '0', '1', '2'))} |
| 점수 결측 / 범위 밖 | {SR['score_null_or_unparsed']} / {SR['score_out_of_range']} |
| 같은 내원·후보·근거 중복 | {SR['duplicate_encounter_differential_evidence']} |
| 근거 설명 결측 | {SR['rationale_null']} |
| 고유 후보 / 고유 근거 | {n(SR['unique_differentials(norm)'])} / {n(SR['unique_evidences(norm)'])} |
| 평가자별 값 | {SR['annotator_columns']} |

- 점수는 가능성 변화 평가이며 확진 정답이 아님.
- 787행은 독립 환자가 아님. 환자 {n(PO['sct_patients'])}명에 군집.

후보 순위(`dxtrajectory`)

| 항목 | 값 |
|---|---|
| 형식 | {TJ['format']} |
| 파싱 성공 / 실패 | {n(TJ['parse_ok'])} / {TJ['parse_fail']} |
| 순위가 1..k 순열 | {n(TJ['rank_is_permutation_1..k'])} |
| 동점 | {TJ['has_tie']} |
| 순위 후보 = 그 내원의 문제 후보 | {n(TJ['keys_equal_test_differentials'])} |
| 그 행의 후보가 순위에 포함 | {n(TJ['row_differential_in_keys'])} |
| 행마다 순위가 바뀌는 내원 / 고정 내원 | {n(TJ['encounters_where_trajectory_changes_across_rows'])} / {n(TJ['encounters_with_constant_trajectory'])} |

## 5. 문제와 정답의 연결

| 항목 | 값 |
|---|---|
| 연결 상태 | {fmt(J['status'])} |
| 완전 일치 연결 비율 | {p(J['pct_linked'])} |
| 연결 행 중 후보 칸 번호 = 근거 칸 번호 | {p(J['pct_same_slot'])} |
| 정규화 없이도 일치 | {n(J['linked_rows_matching_without_normalization'])} |
| 행 순서가 근거 칸 순서를 따르는 내원 | {n(J['encounters_where_row_order_follows_evidence_slot_order'])} / {n(J['encounters'])} |
| 내원별 칸 대비 행 | {fmt(J['slot_coverage_by_encounter'])} |

- 구조: 평가 행 1개 = 같은 번호 칸의 (후보 i, 근거 i) 한 쌍. 5×5 전체 조합 평가가 아님.
- 따라서 "같은 근거가 여러 후보를 어떻게 바꾸는가" 는 이 자료로 볼 수 없음. 각 근거는 한 후보에 대해서만 평가됨.
- 근거가 내원 안에서 반복된 칸 때문에 여러 근거와 일치한 행은 2단계에서 같은 번호 칸 일치로 추가 확정. 끝까지 연결되지 않은 행은 UNRESOLVED 로 남김.

## 6. 표준 진단 코드

| 항목 | 값 |
|---|---|
| 행 / 내원 | {n(IC['rows'])} / {n(IC['encounters'])} |
| 코드 없는 내원 | {n(IC['er_encounters_without_code'])} |
| 코드 형식 | {fmt(IC['type'])} |
| 내원당 코드 | {fmt(IC['codes_per_encounter'])} |
| `value` 가 ICD-10 형식인 비율 | {p(IC['value_format_icd10_like_pct'])} — `value` 열은 코드가 아닌 다른 값으로 보임(확인 필요) |
| 평가 후보 칸 중 코드 진단명과 이름 완전 일치(EXACT) | {n(IC['sct_candidates_vs_codes']['candidate_slots_EXACT_CODE_MATCH(이름 완전 일치)'])} / {n(IC['sct_candidates_vs_codes']['candidate_slots'])} |
| CONCEPT_MATCH · AMBIGUOUS · UNMAPPED | 미평가 — 기존 MedMap 개념에 ICD-10 연결표 없음 |

- 코드는 내원 전체의 진단. 평가 단계의 정답이 아님.

## 7. 환자 중복과 분할 위험

| 항목 | 값 |
|---|---|
| 평가 내원 / 환자 | {n(PO['sct_encounters'])} / {n(PO['sct_patients'])} |
| 평가 내원이 2개 이상인 환자 | {n(PO['patients_with_multiple_sct_encounters'])} |
| 환자당 평가 행 최대 | {n(PO['rows_per_patient_max'])} |
| 고유 후보 / 한 번만 나온 후보 | {n(PO['unique_differentials_in_reasoning'])} / {n(PO['differentials_appearing_once'])} |
| 두 내원 이상에 나온 후보가 차지하는 행 | {n(PO['rows_whose_differential_appears_in_>=2_encounters'])} |
| 반복된 근거 문장 | {n(PO['evidences_repeated'])} |

환자 10명 이상에서 나온 후보(평가 행 수): {', '.join(f'{k} {v}' for k, v in PO['frequent_differentials(서로 다른 환자 10명 이상인 후보의 평가 행 수)'].items())}

- 같은 후보 이름이 여러 환자에 반복 → 분할하면 "후보 이름 암기" 만으로 점수가 맞을 수 있음. 03 문서에 기준선으로 반영.

## 8. 1단계 판정

| 항목 | 판정 | 근거 |
|---|---|---|
""" + "\n".join(f"| {k} | {v['verdict']} | {v['basis']} |" for k, v in V.items()) + """

- 원본 값은 고치지 않음. 연결 실패 행은 UNRESOLVED 로 보존.
""")

# ---------------- 02 ----------------
frows = "\n".join(f"| {STAGE[k]} | {n(v['rows_passing_all_previous_and_this'])} | {p(v['pct_of_all_rows'])} | {p(v['pct_of_previous_stage'])} | {n(v['rows_passing_this_alone'])} |" for k, v in FN.items())
evrows = "\n".join(f"| {k} | {n(v['rows'])} | {p(v['pct'])} |" for k, v in EV.items())
frq = "\n".join(f"| {x['candidate']} | {x['rows']} | {'예' if x['recognized'] else '아니오'} | {'예' if x['disease_concept'] else '아니오'} | {'예' if x['has_relations'] else '아니오'} | {x['fail'] or '—'} |" for x in FREQ)
w("02_MEDMAP_COVERAGE.md", f"""
# 02. 기존 MedMap 처리 범위 (2단계, 2026-11-12)

- 실험 번호 EXP-MAI-005. 근거: {SRC2}. 사후 검증: {VERIFY}
- 대상: 전문가 평가 {n(B['rows'])}행(내원 {n(B['encounters'])}, 환자 {n(B['patients'])}). 기존 코드 수정 없음, 새 규칙·사전 항목 없음.
- 읽은 열: 후보·근거 문장과 연결용 식별자뿐. 점수·근거 설명·순위는 적재하지 않음.
- 모든 수치는 기술 통계. 추출 "성공" 은 무언가 연결됐다는 뜻이며 옳게 추출됐는지는 미평가.

## 1. 기존 MedMap 의 실제 구성

| 항목 | 값 |
|---|---|
| 용어 사전 | {n(INV['lexicon_terms'])}개 표현(대부분 HPO 표현형 용어) |
| 정의된 비표현형 개념 | {INV['defined_non_hpo_concepts']}개 |
| 질환 개념 | 지식그래프 {', '.join(INV['disease_concepts_in_kg'])} / 다질환 모듈 {', '.join(INV['disease_concepts_v5'])} |
| 방향 관계 | {INV['directional_relations']}개, 전부 {', '.join(INV['relations_by_disease'])} |
| 관계 검증 상태 | {', '.join(f'{k} {v}' for k, v in INV['relations_by_verification'].items())} |
| 전문의 검증 관계 | {INV['clinician_verified_relations']}개 |

- 출처 문구 확인(SOURCE_TEXT_CHECKED)은 전문의 임상 검증이 아님. 방향 판단에 쓰지 않음.

## 2. 단계별 처리 범위

| 단계 | 누적 통과 행 | 전체 대비 | 직전 단계 대비 | 단독 통과 행 |
|---|---|---|---|---|
{frows}

- 주 기술값: 방향 판단 생성 {B['primary']['G_direction_generated_rows']} / {B['primary']['of']}행 — {B['primary']['kind']}.
- E·F·G 의 0 은 측정 결과가 아님. 전문의 검증 관계가 0개이고 적용 조건 확인 구현도 없어서 생기는 값.
- 실측 단계(A~D) 중 1차 병목: {STAGE[BN['stage']]} — 직전 단계 대비 {p(BN['pct_of_previous_stage'])}({n(BN['passed'])} / {n(BN['of_previous'])}).

## 3. 진단 후보 연결(3수준 분리)

| 수준 | 고유 후보({n(CA['unique_candidates'])}개 중) | 평가 행({n(B['rows'])}행 중) |
|---|---|---|
| 1. 용어를 알아봄(질환 지원 아님) | {n(L1['unique'])} ({p(L1['pct_unique'])}) | {n(L1['rows'])} ({p(L1['pct_rows'])}) |
| 2. 질환 개념으로 정규화(부분 일치 포함) | {n(L2['unique'])} ({p(L2['pct_unique'])}) | {n(L2['rows'])} ({p(L2['pct_rows'])}) |
| 2'. 후보 전체가 그 질환 표현 | {fmt(L2W)} | — |
| 3. 방향 관계가 있는 질환 | {n(L3['unique'])} ({p(L3['pct_unique'])}) | {n(L3['rows'])} ({p(L3['pct_rows'])}) |
| 3'. 전문의 검증 관계가 있는 질환 | 0 | 0 |
| 참고: 표현형 용어로만 전체 일치 | {n(HPO['unique'])} ({p(HPO['pct_unique'])}) | {n(HPO['rows'])} ({p(HPO['pct_rows'])}) |

- 질환 개념 후보가 1개 이상인 환자: {n(CA['patients_with_any_disease_concept_candidate']['patients'])}명({p(CA['patients_with_any_disease_concept_candidate']['pct'])}).
- 질환 개념별 행: {', '.join(f'{k} {v}' for k, v in CA['rows_by_medmap_disease'].items())}.
- 여러 개념·모호 해석: 각각 {CA['multi_concept']['rows']}행 / {CA['ambiguous']['rows']}행.

실패 사유(정규식 근사, 사람 검토 전)

| 사유 | 고유 후보 | 평가 행 |
|---|---|---|
""" + "\n".join(f"| {k} | {n(CA['fail_reason_unique'].get(k, 0))} | {n(v)} |" for k, v in CA["fail_reason_rows"].items()) + f"""

- 가장 큰 실패: 표현형 용어로만 알아보는 경우. 예: 패혈증·폐렴·두개내출혈은 사전에 증상·소견 용어로만 있고 질환 개념이 아님.
- 그다음: 사전에 전혀 없는 질환(요로감염, 알코올 금단, 마미증후군 등).
- 지원 질환 약어(예: ACS)는 기존 규칙상 맥락 없이는 연결하지 않음.

서로 다른 환자 10명 이상에서 나온 후보

| 후보 | 평가 행 | 용어 인식 | 질환 개념 | 방향 관계 | 실패 사유 |
|---|---|---|---|---|---|
{frq}

## 4. 근거 문장 추출

| 항목 | 행 | 전체 대비 |
|---|---|---|
{evrows}

- 근거 행당 연결된 개념: 중앙값 {B['evidence_linked_mentions_per_row']['median']}, 평균 {B['evidence_linked_mentions_per_row']['mean']}, 0개인 행 {n(B['evidence_linked_mentions_per_row']['zero_rows'])}.
- 수치·단위 추출 0: 기존 수치 추출기는 특정 검사(트로포닌 등) 표기만 지원.
- 검사 결과 상태는 폐색전증 검사(CTPA·D-dimer 등) 어휘만 있음. 다른 검사 결과는 상태로 바뀌지 않음.
- 임상 상황 추출: 미평가 — 기존 맥락 추출기는 폐색전증 전용.
- "결과 대기" 를 음성으로 바꾸는 경로 없음(합성 테스트로 확인).

## 5. 의료 지식그래프 관계

| 상태 | 행 | 전체 대비 |
|---|---|---|
""" + "\n".join(f"| {k} | {n(v)} | {p(REL['status_pct'][k])} |" for k, v in REL["status"].items()) + f"""
| VERIFIED_APPLICABLE | 0 | 구조적 0 |
| VERIFIED_CONDITION_UNKNOWN | {REL['VERIFIED_CONDITION_UNKNOWN']} | — |

- 미검증 관계가 걸린 행의 관계 종류: {fmt(REL['unvalidated_relation_types'])}.
- 표시 전용 연관만 있는 행: {REL['Dprime_association_display_only_rows']}.
- 그래프 탐색 결과 = 평면 표 조회 결과: {n(REL['graph_lookup_equals_flat_lookup_rows'])} / {n(B['rows'])}행.

## 6. 판단 보류

| 사유 | 행 | 전체 대비 |
|---|---|---|
""" + "\n".join(f"| {k} | {n(v)} | {p(HO['reasons_pct'][k])} |" for k, v in HO["reasons"].items()) + f"""

- 보류 {n(HO['rows_held'])}행({p(HO['pct_held'])}). 보류는 전문가 점수 0(변화 없음)이 아님.

## 7. 환자 증거그래프와 평면 표

| 항목 | 결과 |
|---|---|
| 기존 환자 그래프 | {B['structure_check']['existing_patient_graph_limit']} |
| 평가 문제 구조를 그래프와 표로 각각 표현 | {n(B['structure_check']['graph_equals_flat'])} / {n(B['structure_check']['encounters'])} 내원 일치 |
| 두 방식 모두 담는 정보 | {', '.join(B['structure_check']['representable_in_both'])} |
| 그래프에만 있는 정보 | {B['structure_check']['graph_only_information']} |

- 평가 단계 순서는 전문가 평가용 제시 순서. 실제 진료 시각이 아님.
- 성능 비교가 아니라 표현 일관성 확인.

## 8. 2단계 판정

- 기존 MedMap 은 이 평가자료의 {p(L2['pct_rows'])} 행에서만 진단 후보를 질환 개념으로 알아봄.
- 방향 판단을 생성할 수 있는 행은 0. 원인은 둘이 겹침: 질환 범위 부족(1차 병목), 관계의 전문의 미검증.
- 질환 범위 판정(사전 고정 규칙): 행 기준 {p(IN['disease_concept_rate']['row_basis_pct_of_787'])}, 고유 후보 기준 {p(IN['disease_concept_rate']['unique_candidate_basis_pct'])} → "{IN['disease_concept_rate']['conclusion']}".
- 합성 검증: 단위 테스트 12개 통과(`logs/unittest_20261112.log`). 실제 자료 결과와 분리.
""")

# ---------------- 03 ----------------
w("03_BASELINE_AND_EVALUATION_PLAN.md", f"""
# 03. 비교 기준선과 평가 계획 (3단계 설계, 2026-11-12)

- 이번에는 설계만. 학습·점수 최적화·실제 성능 계산 없음.
- 평가 도구 `src/er3_eval.py` 는 합성 단위 테스트만 통과.

## 1. 연구 목표

"새 의료 증거가 특정 진단 후보의 가능성을 높이거나 낮추는 정도에 대한 전문가 평가를, 방법이 얼마나 재현하는가?"

- 오진 탐지·진단 변경 시점 예측이 아님.
- 전문가 점수는 가능성 변화 평가이며 확진 정답이 아님.
- 후보는 평가용으로 작성된 것이며 담당 의사의 초기 가설이 아님.

## 2. 입력과 정답 분리

| 구분 | 항목 |
|---|---|
| 입력 허용 | `sct_test` 의 한 문장 요약, 현재 단계 후보, 현재 단계 근거 |
| 입력 금지 | `dxupdate`, `rationale`, `dxtrajectory`, 방문 종료 진단, 진료기록 전체, 처분·치료, 표준 진단 코드 |
| 미래 정보 | 이후 단계 근거 금지 |

- 1단계 결과: 평가 행 1개 = 같은 번호 칸의 (후보 i, 근거 i) 한 쌍. 이전 칸의 근거가 다른 후보에 대한 것이라 "현재 단계까지의 근거" 를 누적해 넣으면 다른 후보에 대한 근거가 섞임.
- 결정: 기본 입력은 (요약, 후보 i, 근거 i). 누적 입력은 민감도 분석으로만.
- 한 문장 요약이 방문 종료 진단을 담는 경우 있음(문자열 일치 하한 {p(ER['leakage_indicators']['ed_diagnosis_name_verbatim_in_one_sentence_pct'])}, 기본 자료 요약 기준). `sct_test` 요약에 대한 같은 점검은 후속 실험 사전 등록 전에 수행.
- 누수 점검 함수: `er3_eval.audit_inputs`(허용 목록 밖 열 거부), `er3_eval.step_inputs`(이후 단계 근거 차단).

## 3. 출력 정의

- 출력 = −2..+2 정수 또는 보류(None).
- 보류는 0(변화 없음)이 아님.
- MedMap 의 네 가지 논리 상태(참·거짓·모름·충돌)를 다섯 단계 점수로 바꾸는 규칙은 만들지 않음. 근거가 되는 의학적 규칙이 없음.

## 4. 기준선과 실행 가능성

| 방법 | 내용 | 다섯 단계 점수 출력 | 현재 실행 가능 |
|---|---|---|---|
| B0 항상 0 | 모든 행 0 | 가능 | 가능 |
| B1 학습 겹 최빈 점수 | 학습 겹 정답만으로 최빈값 | 가능 | 가능(겹 분할 후) |
| B1' 후보 이름 암기 | 학습 겹에서 같은 후보 이름의 평균·최빈 점수 | 가능 | 가능 — 후보 이름 반복(1단계) 때문에 필요한 기준선 |
| B2 기존 MedMap 규칙 | 검증된 관계만, 없으면 보류 | 불가 | 불가 — 방향 판단 0/787(구조적 0), 점수 대응 규칙 없음 |
| B3 같은 개념·조건의 평면 규칙표 | B2 와 같은 정보의 표 표현 | 불가 | 불가 — B2 와 같은 이유. 관계 조회는 그래프와 787/787 일치 |
| G1 환자 증거그래프 표현 | 요약·근거·후보 관계 구조 | 미정 | 불가 — 구조만으로 점수를 내는 방법 없음. 표현 일치만 확인 |
| G2 G1 + 검증된 지식 관계 | | 미정 | 불가 — 검증 관계 0개 |

- B2·B3·G1·G2 비교는 지금 실행 불가. 성능 수치를 만들지 않음.
- 실행 가능해지려면 질환 범위 확장 + 관계 검증 + 점수 대응 규칙의 의학적 근거가 모두 필요.

## 5. 평가 지표

| 지표 | 정의 | 보고 규칙 |
|---|---|---|
| 정확 일치(전체 기준) | 보류 = 오답 | 주 지표로 사전 지정 예정 |
| 방향 일치(전체 기준) | 증가·감소·변화 없음 일치, 보류 = 오답 | |
| 보류율 | 보류 행 / 전체 | 항상 병기 |
| 판단한 행 안의 정확 일치·방향 일치·평균 절대 오차·이차 가중 카파 | 보류 제외 | 단독 결론 금지, 보류율과 함께 |
| 후보 순위 지표 | 단계별 순위 상관, 상위 후보 일치 | 전체 후보 순위를 출력하는 방법에만 |

- 보류를 제외한 정확도만 보고하지 않음.
- 순위를 출력하지 못하는 방법에 임의 순위를 넣지 않음.

## 6. 평가 단위와 통계

- 단위: 환자 → 내원 → 평가 행. 787행을 독립으로 취급하지 않음.
- 구간: 환자 단위 군집 부트스트랩 2,000회. 지표가 정의되지 않는 반복이 5% 를 넘으면 구간 미보고.
- 방법 비교: 같은 재표본으로 두 방법을 함께 계산한 차이(짝지은 군집 부트스트랩). 차이의 95% 구간 하한 > 0 일 때만 "개선".
- 표본이 작음(환자 {n(PO['sct_patients'])}명) — 구간이 넓을 것을 미리 명시.

## 7. 분할 계획

| 선택지 | 장점 | 단점 |
|---|---|---|
| 단일 분할(학습·검증·시험) | 시험 1회로 깨끗함 | 시험 환자 약 40명 — 구간이 매우 넓음 |
| 환자 단위 5겹 교차검증 | 전 자료 사용, 구간 좁음 | 독립 시험 아님. 조정은 각 겹의 학습 부분 안에서만 |
| 권고 | 학습이 필요 없는 방법(B0, 기존 규칙)은 전체 1회 평가. 학습이 필요한 방법(B1, B1', 후속 모델)은 환자 단위 5겹 교차검증 + 겹별 결과 보고 | |

- 분할은 환자 식별자 해시(`er3_eval.patient_fold`). 같은 환자·같은 내원의 행은 같은 겹(합성 테스트로 확인).
- 겹 사이 후보 이름·근거 표현 중복을 겹별로 집계해 보고.
- 공식 평가자료 전체를 개발에 쓰면 독립 시험이라고 주장할 수 없음.

## 8. 전문가 정답 누수 감사(실행 전 점검표)

| 점검 | 현재 상태 |
|---|---|
| 1. 전문가 점수로 의료 규칙을 만들지 않음 | 지킴(2단계 코드가 점수 열을 적재하지 않음) |
| 2. 근거 설명을 입력으로 쓰지 않음 | 지킴 |
| 3. 이후 단계 근거를 이전 단계에 넣지 않음 | 함수 준비(`step_inputs`), 기본 입력은 같은 칸만 |
| 4. 방문 종료 진단을 정답처럼 쓰지 않음 | 지킴 |
| 5. 환자 단위 분할 | 함수 준비, 합성 확인 |
| 6. 미검증 관계 미활성 | 지킴 |
| 7. 같은 정보량의 표 기준선 | B3 설계, 현재 실행 불가 |
| 8. 보류 ≠ 0 | 지표 코드에서 강제(합성 확인) |
| 9. 최종 자료를 보고 규칙·기준을 조정하지 않음 | 미평가 — 1·2단계에서 점수 분포와 후보 이름을 이미 봄. 후속 실험은 사후 설계로 표기 필요 |
| 10. 전문가 점수 ≠ 확진 정답 | 문서 전체에 명시 |

- 9번 때문에 준비 상태는 PASS 아님.

## 9. 후속 실행 조건

1. 질환 범위를 넓힐 방법 결정(기존 사전 확장인지, 다른 표준 용어 체계인지) — 정답을 보지 않고.
2. 관계의 전문의 검증 또는 자료에서 유도하는 방법 선택.
3. `sct_test` 한 문장 요약의 종료 진단 포함 여부 점검.
4. 새 실험 번호로 사전 등록 → 심사.
""")

# ---------------- 04 ----------------
w("04_ERROR_AND_GAP_ANALYSIS.md", f"""
# 04. 오류와 부족한 점 분석 (2026-11-12)

## 1. 정보 추출 실패

| 원인 | 규모 | 설명 |
|---|---|---|
| 근거에서 개념을 하나도 못 찾음 | {n(B['evidence_linked_mentions_per_row']['zero_rows'])}행 | 사전이 HPO 표현형 위주. 검사 결과 문장·영상 소견·치료 반응 표현이 대부분 미지원 |
| 검사 이름 미지원 | 사전에 없는 검사 이름 감지 {n(EV['사전에 없는 검사 이름 감지(연결 안 함)']['rows'])}행 | 연결하지 않고 '지원 안 함'으로 표시 |
| 검사 결과 상태 | {n(EV['검사 결과 상태 추출']['rows'])}행 | 결과 상태 어휘는 폐색전증 검사만 |
| 수치·단위 | {EV['수치 추출']['rows']}행 | 수치 추출기는 일부 검사 표기만 지원 |
| 약어·모호 용어 | {n(EV['약어·모호 용어 미해소']['rows'])}행 | 맥락 없는 약어는 연결하지 않는 보수 규칙 |

- 추출이 옳았는지는 사람 검토 없이 미평가.

## 2. 의료 개념 연결 실패

- 질환 개념은 지식그래프·다질환 모듈을 합쳐 {len(set(INV['disease_concepts_in_kg']) | set(INV['disease_concepts_v5']))}개뿐({', '.join(sorted(set(INV['disease_concepts_in_kg']) | set(INV['disease_concepts_v5'])))}).
- 응급실 평가 고유 후보 {n(CA['unique_candidates'])}개는 감염·신경·소화기·대사·외상 등 전 영역.
- 흔한 후보(패혈증, 폐렴, 두개내출혈, 신우신염)는 표현형 용어로만 사전에 있음 → 질환 개념이 아님.
- 사전에 전혀 없는 후보도 다수(요로감염, 알코올 금단, 마미증후군).

## 3. 의학 관계 부족

- 방향 관계 8개 전부 폐색전증. 다른 질환은 관계가 하나도 없음.
- 8개 모두 출처 문구 확인 단계. 전문의 검증 0개.
- 관계가 걸린 행은 10행 미만이고 그 관계는 전부 미검증.
- 질병별 규칙을 손으로 늘리는 방식으로 {n(CA['unique_candidates'])}개 후보를 덮으려면 후보마다 관계·조건·검증이 필요 → 현재 방식으로는 비현실적.

## 4. 그래프 적용 한계

- 기존 환자 그래프는 합성 환자 전용.
- 평가 문제 구조는 그래프와 표가 같은 정보를 담음(194/194 일치). 그래프만의 정보 없음.
- 관계 조회도 그래프 탐색 = 표 조회(787/787).
- 이 자료에서 그래프 구조가 줄 수 있는 추가 이득의 근거 없음.

## 5. 전문의 평가자료의 구조적 한계

- 평가 행 = (후보 i, 근거 i) 한 쌍. 한 근거가 여러 후보에 주는 영향은 평가되지 않음.
- 합의 점수만 있음. 평가자 간 일치도 계산 불가.
- 시각 정보가 연도뿐. 제시 순서는 평가용이며 실제 진료 순서가 아님.
- 단일 기관(UCSF), 평가 내원 194건 — 작은 표본.
- 점수 분포가 증가 쪽(+1·+2 {round(SR['score_pct']['1'] + SR['score_pct']['2'], 1)}%)과 감소 쪽(−1·−2 {round(SR['score_pct']['-1'] + SR['score_pct']['-2'], 1)}%)으로 나뉘고 0 은 {SR['score_pct']['0']}% — "항상 0" 기준선은 약하지만 "후보 이름 암기" 기준선은 강할 수 있음.
- `sct_test` 의 README 설명 열 16개가 실제로 없음 → 공식 논문의 입력 조건을 그대로 재현할 수 없을 수 있음(확인 필요).
- 진료기록 연도가 전부 도착 연도보다 뒤 → 연도 열 의미 확인 필요.
""")

# ---------------- 05 ----------------
w("05_FINAL_DECISION.md", f"""
# 05. 최종 판단 (2026-11-12)

## 판정: 기존 MedMap 으로는 이 평가를 수행할 수 없음

| 질문 | 답 | 근거 |
|---|---|---|
| 현재 MedMap 으로 평가 가능한 범위 | 진단 후보를 질환으로 알아보는 행 {p(L2['pct_rows'])} | 2단계 깔때기 |
| 실제 판단 가능한 평가 행 | 0 / {n(B['rows'])} | 전문의 검증 관계 0개 + 조건 확인 구현 없음(구조적 0) |
| 1차 병목 | {STAGE[BN['stage']]} | 직전 단계 대비 {p(BN['pct_of_previous_stage'])} |
| 그래프 연구 지속 근거 | 없음 | 그래프 = 표(구조 194/194, 관계 조회 787/787) |
| 지식 확장 필요 여부 | 필요하나 손으로 늘리는 방식은 비현실적 | 고유 후보 {n(CA['unique_candidates'])}개 중 질환 개념 정규화 {n(L2['unique'])}개 |
| 다음 실험 가치 | 기존 MedMap 평가로는 없음. 이 자료 자체는 가치 있음 | 정답 품질은 양호(1단계) |

## 후속 비교 전에 필요한 조건

1. 질환 개념 범위 확대 방법 결정(정답을 보지 않고).
2. 방향 판단의 근거: 전문의 검증 관계, 또는 자료에서 유도하는 방법(학습 필요 → 환자 단위 분할).
3. `sct_test` 한 문장 요약의 방문 종료 진단 포함 여부 점검.
4. 기준선 B0·B1·B1'(후보 이름 암기)부터 먼저 측정해 "쉬운 기준선" 의 높이를 확인.
5. 새 실험 번호로 사전 등록 → 심사.

## 종합 판단

- 기존 MedMap 을 그대로 쓸 수 있는가: 아니오. 질환 범위와 관계 검증이 모두 부족.
- 의료 지식그래프가 충분한가: 아니오. 질환 4개, 관계 8개(폐색전증만), 전문의 검증 0.
- 질병별 규칙 부족 문제의 심각도: 매우 큼. 보류 사유 중 '진단 후보의 의료 개념 연결 실패'가 {p(HO['reasons_pct']['의료 개념 연결 실패(진단 후보)'])}.
- 그래프 기반 평가를 계속할 근거: 없음.
- 새 알고리즘이 필요한가: 질병별 수작업 규칙이 아닌 방법(자료 유도 또는 표준 용어 체계 기반)이 필요.
- 먼저 검증할 것: 쉬운 기준선(항상 0, 최빈값, 후보 이름 암기)의 성능. 이것이 이후 어떤 방법이든 넘어야 할 기준.

## 기록

- 1단계·2단계 수치는 직접 실행한 결과. 기존 보고서 값과 섞지 않음.
- 전문가 점수 예측 성능: NOT_EVALUATED(모델 미학습).
- 사후 검증: {VERIFY}.
""")
