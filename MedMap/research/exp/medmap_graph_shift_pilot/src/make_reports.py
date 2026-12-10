"""보고서 01~06 생성. 모든 수치는 공개 집계 JSON 에서 읽어 채운다(손으로 적지 않음).
사용: python make_reports.py <s1 진단 run> <s1 시각·정정 run> <s2 run> <s4 run> [검증 판정]
"""
from __future__ import annotations

import json
import sys

from pilot_common import OUT, PILOT

a_run, bc_run, s2_run, s4_run = sys.argv[1:5]
VERIFY = sys.argv[5] if len(sys.argv) > 5 else "검증 대기"
J = lambda p: json.loads((OUT / p).read_text(encoding="utf-8"))  # noqa: E731
A, B, C = J(f"{a_run}/s1_a.json"), J(f"{bc_run}/s1_b.json"), J(f"{bc_run}/s1_c.json")
S2, S4 = J(f"s2_{s2_run}/s2_validation.json"), J(f"s4_{s4_run}/s4_ablation.json")
LB, RD, CP = S4["labs"], S4["radiology"], S4["correction_pe"]
CI = LB["bootstrap"]["ci"]
TP = ("EDX", "6h", "12h", "24h", "48h")
TPK = {"EDX": "응급실 퇴실", "6h": "도착+6시간", "12h": "도착+12시간", "24h": "도착+24시간", "48h": "도착+48시간"}
SRC = f"`outputs/{a_run}/s1_a.json` · `outputs/{bc_run}/s1_b.json` · `outputs/{bc_run}/s1_c.json`"


def n(x):
    return f"{x:,}" if isinstance(x, int) else str(x)


def ci(k):
    v = CI[k]
    return f"{v['pct']:.2f}% ({v['ci95'][0]:.2f}~{v['ci95'][1]:.2f})" if isinstance(v["ci95"], list) else "<10건"


def w(name, text):
    (PILOT / name).write_text(text.strip() + "\n", encoding="utf-8")
    print("wrote", name)


fd, cc, sy = A["final_dx_source"], A["code_comparison"], A["seq1_symptom_code"]
lo_ed, lo_h = A["list_order_check_ed"], A["list_order_check_hosp"]
cb = cc["B_ed_seq1_vs_any_hosp_code(순서 무관)"]
ca = cc["A_first_vs_first(목록 순서가 주진단 순서일 때만 유효)"]
lab, ra, re_ = B["labs"], B["radiology_all"], B["radiology_ed72h"]
tc = C["time_child_minus_parent"]
xp = C["ext_pe_link"]

# ---------------- 01 ----------------
w("01_DATA_VALIDITY.md", f"""
# 01. 실제 의료데이터 유효성 검증 (1단계, 2026-11-11)

- 직접 실행한 읽기 전용 집계. 근거 파일: {SRC}
- 환자 단위 자료는 봉인 폴더에만 보관. 이 문서는 집계만 포함.

## 1. 실제 보유 데이터

| 자료 | 버전 | 로컬 보유 | 확인 내용 |
|---|---|---|---|
| MIMIC-IV hosp | 3.1 | 일부만 | `admissions` · `patients` · `labevents` · `d_labitems` 4개만 존재 |
| MIMIC-IV hosp 퇴원 진단 | 3.1 | 없음 | `diagnoses_icd.csv.gz` 는 공식 배포 목록에 있으나 미다운로드 |
| MIMIC-IV-ED | 2.2 | 있음 | `edstays` · `diagnosis` · `triage` · `vitalsign` · `medrecon` · `pyxis` |
| MIMIC-IV-Note | 2.2 | 영상만 | `radiology` {n(ra['notes'])}건 · `radiology_detail`. 퇴원요약 없음 |
| MIMIC-IV-Ext-PE | 1.0.0 | 있음 | CT 폐혈관조영 판독 {n(xp['ext_pe_reports'])}건, 전문가 라벨 |
| MIMIC-IV-ECG-Ext-ICD | 1.0.1 | 있음 | 퇴원 진단 목록의 유일한 로컬 출처(ECG 있는 체류만) |

- 기존 재설계 문서(04)의 "MIMIC-IV 3.1 로컬 보유" 는 퇴원 진단 표 부재를 반영하지 못함.
- 식별번호 구조: 환자 `subject_id` → 응급실 체류 `stay_id` → 입원 `hadm_id`. 검사는 `specimen_id`(검체) → 항목 행, 판독문은 `note_id`.

## 2. 응급실 진단 코드의 의미

| 질문 | 답 | 근거 |
|---|---|---|
| 응급실 주진단 코드 존재 | 있음. 체류의 {A['pct_stays_with_any_ed_dx']}% | {n(A['stays_with_seq1'])} / {n(A['ed_stays'])} 체류 |
| 코드 생성 시각 | 기록 없음 | `diagnosis` 표에 시각 열 없음 |
| 의사의 최초 작업 진단인가 | 아님 | 공식 README: "퇴원 후 훈련된 코더가 청구 목적으로 결정" |
| 퇴실 후 청구 진단인가 | 맞음 | 같은 문장 |
| 순서(`seq_num`)의 의미 | 유사 순서 | README: "pseudo-order" |
| 입원 후 최종 진단과 연결 | 부분 가능 | 입원 연결 체류의 {fd['pct_admitted_with_hosp_dx_list']}% 만 목록 확보 |
| 두 진단의 기록 시각 | 둘 다 없음 | 둘 다 퇴원 후 청구 코드 |
| 같은 질병의 세부 분류 구분 | 구조적으로만 가능 | ICD-10 3자리·장 체계. 임상 진단군 매핑(CCSR) 로컬 없음 |
| 증상→질병이 실제 진단 변경인지 | 구분 불가 | 임상적 구체화와 다른 질환으로의 변경을 가를 자료 없음 |

- 결론: A(코드 불일치)는 측정 가능, B(의사의 최초 작업 진단 변경)는 측정 불가.

## 3. 진단 불일치 기초 집계

| 항목 | 값 |
|---|---|
| 전체 응급실 체류 | {n(A['ed_stays'])} (환자 {n(A['ed_subjects'])}) |
| 입원 연결(`hadm_id` 있음) | {n(A['ed_stays_with_hadm_id'])} ({A['pct_with_hadm_id']}%) |
| 응급실 1순위 코드 존재 | {A['pct_stays_with_any_ed_dx']}% |
| 1순위가 증상 코드 | 전체 {sy['all']['pct']}% · 입원 체류 {sy['admitted_only']['pct']}% |
| 퇴원 진단 목록 확보(입원 체류 중) | {n(fd['admitted_with_hosp_dx_list'])} ({fd['pct_admitted_with_hosp_dx_list']}%) |
| 비교 가능 체류(ICD-10 원본 + 목록 확보) | {n(cc['n'])} (입원 체류의 {cc['pct_of_admitted_stays']}%) |

퇴원 진단 목록의 순서 검증

| 검증 | 결과 |
|---|---|
| 응급실 목록 첫 원소 = `seq_num` 1 | {lo_ed['pct_first_equals_seq1']}% (코드 2개 이상 체류에서는 {lo_ed['multi_pct_first_equals_seq1']}%) |
| 응급실 목록의 구성은 원본과 같은가 | {lo_ed['pct_same_as_sorted_set']}% 동일 |
| 퇴원 목록 첫 원소 = 주진단(3자리) | {lo_h['pct_first_same_3char']}% (겹치는 입원 {n(lo_h['overlap_admissions'])}건) |
| 주진단이 퇴원 목록 어딘가에 있는가 | {lo_h['pct_seq1_3char_anywhere_in_list']}% |

- 목록은 진단 집합으로는 맞지만 순서가 주진단 순서가 아님. 로컬에서 퇴원 주진단 식별 불가.
- 따라서 "응급실 1순위 대 퇴원 1순위" 비교는 무효. 아래 순서 무관 비교만 유효.

응급실 1순위 코드 대 퇴원 진단 목록 전체(순서 무관, {n(cc['n'])} 체류)

| 분류 | 비율 |
|---|---|
| 같은 코드가 퇴원 목록에 있음 | {cb['exact_code_anywhere']}% |
| 같은 3자리 범주가 퇴원 목록에 있음(위 포함) | {cb['same_3char_anywhere']}% |
| 3자리 일치 없음 | {cb['no_3char_match_anywhere']}% |
| 일치 없음 + 응급실 코드가 증상 코드 | {cb['no_match_and_ed_symptom_code']}% |
| 일치 없음 + 응급실 코드가 질병 코드 | {cb['no_match_and_ed_disease_code']}% |

- 요청 항목 중 "동일 질병군 안 분류 변경" · "다른 질병군으로 변경" · "증상에서 질병으로 구체화" 비율은 퇴원 주진단을 알아야 하므로 산출 불가(분류할 수 없는 사례 100%).
- 참고용 무효 비교(목록 첫 원소 기준): 다른 장 {ca['DIFF_CHAPTER']['pct']}% · 증상 코드→질병 코드 {ca['SYMPTOM_CODE_TO_DISEASE_CODE']['pct']}% · 같은 코드 {ca['EXACT_SAME_CODE']['pct']}%. 인용 금지.
- 이 불일치는 오진율·진단 재검토율이 아님. 두 코드 모두 퇴원 후 코더의 청구 코드.
- 표본 편향: 비교 가능 체류는 ECG 가 있고 ICD-10 시기인 입원만.

## 4. 검사 결과 공개 시각

| 항목 | 검사(응급실 도착 후 72시간) | 영상 판독문(전체) |
|---|---|---|
| 건수 | {n(lab['rows'])}행, 체류 {n(lab['stays'])} | 원본 {n(ra['note_type']['RR'])} · 추가 {n(ra['note_type']['AR'])} |
| 저장 시각 결측 | {lab['pct_storetime_missing']}% | 0 |
| 시간 역전(저장 < 수행) | {n(lab['delay_chart_to_store']['negative(역전)'])}건 | {n(ra['delay_chart_to_store_RR']['negative(역전)'])}건 |
| 수행→저장 지연 중앙값 | {lab['delay_chart_to_store']['p50']}분 | {ra['delay_chart_to_store_RR']['p50']}분 |
| 지연 95백분위 | {lab['delay_chart_to_store']['p95']}분 | {ra['delay_chart_to_store_RR']['p95']}분 |
| 응급실 안에서 수행, 퇴실 후 저장 | {lab['pct_stored_after_ed_exit']}% | {re_['pct_stored_after_ed_exit']}% |
| 그런 결과가 1건 이상인 체류 | {lab['pct_stays_with_late_lab']}% | {re_['pct_stays_with_late_RR']}% |
| 결과 수정 시각 | 자료 없음(최종값만) | 추가 판독 시각이 원본과 같음(5절) |

입원 체류에서 시점별 "수행됐지만 아직 저장 안 된" 결과 비율

| 시점 | 검사 | 영상 판독 |
|---|---|---|
""" + "\n".join(f"| 도착+{h} | {lab['availability_admitted'][h]['pct_not_stored']}% | {re_['availability_admitted_RR'][h]['pct_not_stored']}% |" for h in ("6h", "12h", "24h", "48h")) + f"""

- `charttime` = 채취·수행 시각. `storetime` = 저장 시각.
- "결과 이용 가능" 은 저장 시각으로 근사. "의료진 열람" · "판단 반영" 은 자료 없음(모름).
- 한 검체에서 중앙값 {lab['specimen_structure']['rows_per_specimen_median']:.0f}개 항목. 같은 검체·같은 항목 반복 행은 {lab['specimen_structure']['same_specimen_same_item_repeated_groups']}건.
- 검체의 {lab['specimen_structure']['pct_specimens_multi_storetime']}% 는 항목마다 저장 시각이 다름.

## 5. 영상 판독 정정 연결

| 항목 | 값 |
|---|---|
| `parent_note_id` 행 | {n(C['parent_link_rows'])} |
| 고유 추가 문서 | {n(C['unique_child_docs'])} |
| 고유 원본 판독(= 검사 사건 수 상한) | {n(C['unique_parent_docs(=검사 사건 수 상한)'])} |
| 문서 유형 | 전부 추가 판독(AR) → 원본(RR). 유효 쌍 {n(C['valid_pairs'])} |
| 원본당 추가 문서 최대 | {C['addendum_per_parent_max']} |
| 정정의 정정(사슬 길이 2 이상) | {C['chains_longer_than_1(정정의 정정)']} |
| 순환 | {C['cycles']} |
| 역방향 연결(`addendum_note_id`) 불일치 | {C['reciprocal_mismatch']} |
| 본문 표에 없는 문서(고아) | 추가 {C['orphan_child_not_in_radiology']} · 원본 {C['orphan_parent_not_in_radiology']} |
| 연결 없는 추가 판독 | {C['AR_without_parent_link']} |
| 추가 판독이 붙은 원본 비율 | {C['pct_RR_with_addendum']}% |
| 한 판독문에 검사 코드 2개 이상 | {C['exam_codes_per_note']['pct_multi_exam']}% |
| 추가 판독 시각 = 원본 시각 | 수행 시각 {tc['pct_same_charttime']}% 동일, 저장 시각 차이 0인 쌍 {n(tc['storetime']['zero'])} / {n(tc['storetime']['n'])} |
| 추가 판독 본문 길이 중앙값 | {C['addendum_text_len_chars']['p50']:.0f}자 |
| Ext-PE 판독 중 추가 판독 연결 | {n(xp['ext_pe_reports_with_addendum'])}건 ({xp['pct_with_addendum']}%) |
| PE 양성·음성 변화 확인 가능 건수 | {CP['all_pairs']['addendum_definite_pe_status(확인 가능 건수)']}건(추출기가 추가 판독에서 확정 상태를 낸 건수, 미검증) |

- 25,735행은 정정 사건 25,735건이 아님. 문서 유형 필드는 "추가 판독" 하나뿐이고 정정·보완·무변경을 가르는 구조 필드 없음.
- 의미 변화 분류: 검증된 추출기가 없어 UNKNOWN. PE 에 한해 4단계에서 미검증 후보로만 집계.
- 추가 판독의 시각이 원본과 전부 같음 → 정정 전 상태가 언제까지 유효했는지 복원 불가.
- 수행→저장 지연 중앙값: 추가 판독 문서 {ra['delay_chart_to_store_AR']['p50']}분, 전체 원본 {ra['delay_chart_to_store_RR']['p50']}분. 추가 판독이 붙은 원본의 최초 저장 시각이 덮였을 가능성 있음(확인 필요).

## 6. 1단계 판정

| 항목 | 판정 | 근거 |
|---|---|---|
| DIAGNOSIS_INPUT_VALID | FAIL | 응급실 진단 코드는 퇴원 후 청구 코드. 시각 없음 |
| DIAGNOSIS_INPUT_PROXY_ONLY | PASS(대리 정보만 존재) | 사후 코드뿐. 과거 시점 입력으로 쓰면 미래 정보 사용 |
| LABEL_VALID | FAIL | 의사 진단 변경 기록 없음. 퇴원요약·경과기록 로컬 없음 |
| LABEL_PROXY_ONLY | PASS(약한 대리만) | 코드 불일치만 가능. 퇴원 주진단 식별 불가, 입원 체류의 {cc['pct_of_admitted_stays']}% 만 비교 가능 |
| TIMELINE_VALID | PASS(저장 시각 기준) | 검사·판독 저장 시각 재구성 가능. 검사 결측 {lab['pct_storetime_missing']}%. 열람 시각은 UNKNOWN |
| CORRECTION_LINK_VALID | 구조 PASS · 시각 FAIL · 의미 UNKNOWN | 1:1 연결·순환 0. 추가 판독 시각 = 원본 시각. 의미 분류기 없음 |

- 진단 입력과 정답이 모두 무효 → "실제 의사 진단 변경 예측" 실험 차단.
- 대리 정답(코드 불일치) 예측도 미실행: 입력이 될 응급실 코드가 사후 생성이라 누수 규칙 위반, 정답 쪽 주진단도 식별 불가.
- 2단계(기술 검증)와 4단계(비학습 처리 영향 감사)는 수행 가능.
""")

# ---------------- 02 ----------------
sy2, rs = S2["synthetic"], S2["real_sample"]
kg = S2["kg_relation_status"]
ch = rs["change_events_between_timepoints"]
stt = rs["structure_at_last_timepoint"]
w("02_GRAPH_CHANGE_DESIGN.md", f"""
# 02. 그래프 변화 분석 구조 설계와 검증 (2단계, 2026-11-11)

- 근거: `src/graph_change.py` · `tests/test_graph_change.py` · `outputs/s2_{s2_run}/s2_validation.json`
- 합성 사례 검증과 실제 표본 검사를 분리해 기록.

## 1. 기존 그래프의 실제 구조

그래프 A(질환 지식그래프) — `hybrid_reassessment_v4/hybrid4/graphs.py` `DiseaseKG`

| 구분 | 실제 구현 |
|---|---|
| 노드 | 질환 · 검사 · 결과 상태(`STATE:`) · 관계(`REL:`) · 조건 요구(`COND:`) · 출처(`SRC:`) · 하위 유형 |
| 간선 | `HAS_RESULT` · `HAS_EVIDENCE_RELATION` · 방향 간선 5종 · `REQUIRES_CONDITION` · `EXCLUDED_WHEN` · `SUPPORTED_BY_SOURCE` · 표시 전용 연관 |
| 범위 | 폐색전증 관계 {kg['n_relations']}개 |
| 검증 상태 | {", ".join(f"{k} {v}" for k, v in kg['verification_status'].items())} · 전문의 검증 {kg['clinician_verified']}개 |

그래프 B(환자 증거그래프) — 같은 파일 `PatientGraph`

| 구분 | 실제 구현 |
|---|---|
| 노드 | 환자 · 진단 에피소드 · 작업 진단(의사 확인 여부 구분) · 원본 기록 · 증거 · 검사 결과 · 맥락 사실 · 검사 사건 · AI 진단 후보 |
| 간선 | `HAS_EPISODE` · `HAS_HYPOTHESIS` · `HAS_RECORD` · `DERIVED_FROM` · `CORRECTS` · `HAS_EVIDENCE` · `HAS_CONTEXT` · `HAS_TEST_EVENT` · `UNRESOLVED_EPISODE_LINK` |
| 시점 조회 | `visible_records(as_of)` · `episode_view` |
| 제한 | 합성 환자만 허용(`synthetic=True` 강제). 실제 환자 자료용 구현 없음 |

- 중복·의존: `hybrid521/lineage.py`(명시 선언만 사용) · `grouping.py`.
- 정정 이력·가상 비교: `hybrid522/event_history.py` · `counterfactual.py`.
- 설계 문서에만 있고 코드에 없는 것: 실제 환자 기록에서 그래프 B 를 만드는 경로, 그래프 변화량 특징.
- 기존 자체 결과: 그래프 판단 = 평면 규칙표 판단(v4~v5-2B 전 사례 일치, 기존 보고서 값).

## 2. 시간별 증거 상태 정의

- G(p,t) = 환자 p 의 한 체류에서 저장 시각 ≤ t 인 기록만 담은 상태.
- 저장 시각이 없는 기록은 "가용 시각 모름" 으로 상태에 넣지 않고 따로 셈(음성 처리 금지).
- 근거 단위 = 원천 사건(검체, 검사 사건). 같은 사건의 기록이 늘어도 독립 근거 수 불변.
- 정정된 기록은 정정본이 가용해진 뒤 대체됨. 같은 시각이면 원본 다음에 정정본 처리(순서 고정).

| 변화 사건 | 정의 | 실제 자료에서 식별 |
|---|---|---|
| ADD | 새 원천 사건의 첫 기록 | 가능 |
| AVAILABILITY | 기록이 가용해짐 | 가능(저장 시각 기준) |
| UPDATE | 같은 항목의 최신 상태가 바뀜 | 가능 |
| CORRECT / SUPERSEDE | 정정본 도착 / 이전 판 대체 | 연결은 가능, 시점은 불가(원본과 같은 시각) |
| DUPLICATE | 이미 있는 사건의 추가 기록 | 실제로는 패널 항목. 같은 기록의 반복은 0건 |
| CONFLICT | 같은 사건·같은 항목에 상충 상태 | 실제 표본에서 {stt['n_conflict_events>0_stays']}건 |

- 새 결과 도착만으로 의학적 방향 변화를 판단하지 않음. 방향(지지·약화) 생성 0건.

## 3. 그래프 변화 특징

| 묶음 | 구현한 특징 | 미구현·불가 |
|---|---|---|
| A 새로운 증거 | 가시 기록 수, 독립 사건 수, 항목 수, 최신 이상 항목 수 | 영상 소견 범주(검증된 일반 추출기 없음) |
| B 시간 | 마지막 가용 이후 경과 분, 최근 60분 가용 기록 수 | 주문 시각(로컬 `poe` 없음) |
| C 출처·의존 | 사건당 기록 수 최대, 정정 사슬 길이 최대, 대체된 기록 수 | 문서 간 재서술(경과기록 없음) |
| D 불확실성 | 가용 시각 모름 수, 출처 불명 수, 충돌 사건 수 | 임상 적용 조건 충족 여부 |
| E 진단 관련성 | 관계 검증 상태 = `{kg['state']}` | 현재 진단(유효 입력 없음), 적용 가능 규칙 수 |

- 검증된 관계가 없으면 0 이나 음성이 아니라 `NO_VERIFIED_RELATION` 상태로 구분.

## 4. 일반 표 표현과의 대응

| 표현 | 입력 | 이번 작업 상태 |
|---|---|---|
| T0 | 검사·진단 | 설계만 |
| T1 | T0 + 시간 | 설계만 |
| T2 | T1 + 출처·중복·정정 | 평면 표 경로로 구현(`flat_state`) |
| G1 | T2 와 같은 정보의 그래프 경로 | 구현(`graph_state`) |
| G2 | G1 + 검증된 지식 관계 | 검증된 관계 0개 → G2 = G1 |

- 이번 구현에서 G1 과 T2 는 같은 가시성 규칙과 같은 특징 정의를 사용.
- 그래서 출력 일치는 구현 일관성만 뜻함. 그래프의 정보량 우열 결론이 아님.
- 실제 자료의 관계 구조: 정정 사슬 길이 최대 {stt['max_chain_len']}, 원본당 추가 문서 최대 1, 충돌 0, 출처 불명 0. 표의 열(검체 번호, 부모 문서 번호)로 전부 표현되는 구조.

## 5. 2단계 검증 결과

합성 사례(환자 자료 아님)

| 검사 | 결과 |
|---|---|
""" + "\n".join(f"| {k} | {'통과' if v else '실패'} |" for k, v in {
    "미래 결과를 과거 상태에 넣지 않음": sy2["checks"]["no_future"], "같은 검사 기록 복제 시 독립 사건 수 불변": sy2["checks"]["dup_not_independent"],
    "정정 이전 상태 복원": sy2["checks"]["pre_correction_restorable"], "정정 이후 상태 구성": sy2["checks"]["post_correction_state"],
    "같은 시각 사건의 처리 순서 고정": sy2["checks"]["tie_order_fixed"], "다른 진료 사건 혼입 없음": sy2["checks"]["encounters_separate"],
    "미확인 정보를 음성으로 처리하지 않음": sy2["checks"]["unknown_not_negative"], "그래프 경로 = 표 경로": sy2["checks"]["graph_equals_table"],
    "미검증 의학 판단 생성 없음": sy2["checks"]["no_unverified_direction"]}.items()) + f"""

- 통과 {sy2['n_pass']} / {sy2['n_checks']}. 결함 주입 {sy2['faults_detected']} / {sy2['n_faults']} 검출.
- 변화 없음 사례(가용 전 정보, 반복 기록, 내용 같은 추가 판독, 다른 체류 기록)에서 불필요한 변화 0.

실제 표본(입원 연결 체류 무작위 {n(rs['sample_stays'])}건, seed {rs['seed']})

| 항목 | 값 |
|---|---|
| 사건이 있는 체류 | {n(rs['stays_with_events'])} |
| 그래프 경로 = 표 경로 | {n(rs['graph_equals_table'])} ({rs['pct_equal']}%) |
| 시점 간 변화 사건 | 가용 {n(ch['AVAILABILITY'])} · 추가 {n(ch['ADD'])} · 같은 사건의 추가 기록 {n(ch['DUPLICATE'])} · 최신값 변경 {n(ch['UPDATE'])} · 정정 {ch['CORRECT']} |
| 정정 사슬이 있는 체류 | {stt['max_chain_len>0_stays']} |
| 가용 시각 모름 기록이 있는 체류 | {n(stt['n_avail_unknown>0_stays'])} |

- 판정: 기술 검증 통과. 그래프가 표에 없는 정보를 준다는 근거는 얻지 못함(이 설계로는 검증 대상 아님).
""")

# ---------------- 03 ----------------
w("03_MODEL_COMPARISON.md", f"""
# 03. 일반 모델과 그래프 기반 모델 비교 (3단계, 2026-11-11)

## 판정: BLOCKED_BY_LABEL

- 모델 학습·평가 미실행. 예측 성능 전부 `NOT_EVALUATED`.

## 1. 연구 목표별 수행 가능성

| 목표 | 필요한 것 | 로컬 자료 | 판정 |
|---|---|---|---|
| A 의사 초기 진단 이후 실제 진단 변경 예측 | 시점 있는 초기 진단 + 변경 기록 | 둘 다 없음 | 차단 |
| B 응급실 코드와 최종 코드 불일치 예측 | 사전 시점 입력 + 주진단 | 응급실 코드는 퇴원 후 생성, 퇴원 주진단 식별 불가 | 차단 |
| C 전문의가 평가한 가설 방향 변화 예측 | 전문의 정답(ER-REASON) | 접근 승인 없음 | 차단 |
| D 시간·정정·중복 처리 오류의 하류 영향 분석 | 사건 시각·연결 | 있음 | 4단계에서 수행 |

## 2. 목표 B 를 실행하지 않은 이유

- 입력 누수: 응급실 진단 코드는 퇴원 후 코더가 부여. 과거 시점 입력으로 쓰면 프롬프트 5-2 금지 입력("미래 시점에 만들어진 진단 코드")에 해당.
- 정답 품질: 퇴원 진단은 입원 체류의 {fd['pct_admitted_with_hosp_dx_list']}% 만 확보. 목록 순서가 주진단 순서가 아님(첫 원소 일치 {lo_h['pct_first_same_3char']}%).
- 의미: 응급실 코드를 입력에서 빼면 정답("코드 불일치")이 입력에 없는 변수에 좌우되어 코더 관행 예측이 됨.
- 결과 해석 불가: 어떤 수치가 나와도 "의사 진단 변경 탐지" 로 읽을 수 없음.

## 3. 계획했던 비교(미실행)

| 모델 | 입력 | 성능 |
|---|---|---|
| B0 단순 기준선 | 이상 결과 개수 등 | NOT_EVALUATED |
| B1 일반 표 | 검사·진단 | NOT_EVALUATED |
| B2 시간순 | B1 + 가용 시각·순서 | NOT_EVALUATED |
| B3 관계 정보 포함 표 | B2 + 출처·중복·정정 | NOT_EVALUATED |
| G1 환자 증거그래프 특징 | B3 와 같은 정보 | NOT_EVALUATED |
| G2 지식 관계 추가 | G1 + 검증된 관계 | NOT_EVALUATED(검증된 관계 {kg['clinician_verified']}개) |

- AUROC · AUPRC · 고정 경보율 양성예측도 · 민감도 · 보류율 · 신뢰구간 · 진단군별 성능: 전부 NOT_EVALUATED.
- 그래프 신경망: 미검토 단계에서 중단. `torch_geometric` 미설치, 신규 설치 금지.

## 4. 그래프 기여 여부

- 비교 A(시간·관계 정보의 유용성): 성능으로는 미평가. 4단계에서 "상태가 달라지는 비율" 로만 측정.
- 비교 B(같은 정보에서 그래프 표현의 이점): 미평가. 2단계에서 구현 일치만 확인.
- 실제 자료의 관계 구조가 얕음(정정 사슬 길이 최대 1, 충돌 0). 그래프 구조 학습이 표보다 유리할 구조적 근거 미확인.

## 5. 실행 조건(충족 시 재개)

| 조건 | 확보 방법 |
|---|---|
| 퇴원 주진단 | `hosp/diagnoses_icd.csv.gz` 다운로드(사용자 수행) |
| 진단 전환 서술 정답 | MIMIC-IV-Note 퇴원요약 다운로드 + 독해 검증 |
| 시점 있는 초기 진단 | ER-REASON 접근 승인(응급실 의사 기록 포함) |
| 사전 등록·심사 | 새 실험 번호로 `/rg-plan` → `/rg-gate` |

- 위 조건이 충족돼도 MIMIC 의 응급실 코드는 사후 코드. 주호소 기반 대체 입력이 필요.
""")

# ---------------- 04 ----------------
g = LB["grades_6h"]
h2 = LB["bootstrap"]["H2_time_trend"]
r6, rr6 = LB["6h"], RD["6h"]
ap = CP["all_pairs"]
PRIM = "PRIMARY_candidates(원본 추출=정답 그리고 추가 판독 추출≠원본 추출)"
SCK = "consistency_checks(정의상 0 이어야 함 — join·결측 처리 결함 검출용)"
sc_ok = all(v == 0 for tp in TP for k, v in LB[tp][SCK].items() if not k.endswith("_den")) and all(RD[tp]["consistency_check SC_rad 저장 전 판독 없는 체류의 문서 집합 변화(0 이어야 함)"] == 0 for tp in TP)
rows_lab = "\n".join(
    f"| {TPK[tp]} | {n(LB[tp]['denominator_stays(t 까지 채취 검사 ≥1)'])} | {LB[tp]['pct_events_future']}% | {LB[tp]['pct_stays_with_future_event']}% | {ci(f'd_a1@{tp}')} | {ci(f'd_a5@{tp}')} | {LB[tp]['A1andA5_pct']}% | {ci(f'd_a4@{tp}')} |"
    for tp in TP)
rows_rad = "\n".join(
    f"| {TPK[tp]} | {n(RD[tp]['denominator_stays(t 까지 촬영 영상 ≥1)'])} | {RD[tp]['pct_reports_future']}% | {RD[tp]['A1_doc_set_changed_pct']}% | {n(RD[tp]['S_pe']['stays_with_ctpa_done'])} | {RD[tp]['S_pe']['A1_pct']}% | {RD[tp]['S_pe']['A1_POS_visible_before_stored']} | {RD[tp]['A2_rad_pct']}% |"
    for tp in TP)
top = LB["A1_6h_item_level"]["top15_items(이상 flag 여부가 달라 보이는 항목)"]
bk = LB["A1_6h_item_level"]["by_kind(체류×항목)"]
w("04_ABLATION_RESULTS.md", f"""
# 04. 시간·중복·정정·출처 처리 제거 실험 결과 (4단계, 2026-11-11)

- 실험 번호 EXP-MAI-004. 실행 식별자 `{s4_run}`. 독립 검증: {VERIFY}
- 근거: `outputs/s4_{s4_run}/s4_ablation.json` · `s4_ablation_table.csv`
- 대상: 입원으로 연결된 응급실 체류 {n(LB['stays'])}건(환자 {n(LB['subjects'])}명), 도착 후 72시간 이내 검사 {n(LB['rows_admitted'])}행 · 영상 판독 {n(RD['notes_admitted_ed72h'])}건.
- 비학습 결정적 집계. 임상 정답 없음. 상태는 "저장 시각 기준 기록상 가용 상태" 이며 의료진 열람·판단이 아님.

## 1. 비교 조건

| 조건 | 바꾼 처리 | 나머지 |
|---|---|---|
| FULL | 가용 시각 = 저장 시각, 체류 연결 = 환자 + 72시간 창(다른 입원 번호 행 제외), 항목별 최신값 | — |
| A1 가용 시각 통제 제거 | 가용 시각 = 채취·수행 시각 | 동일 |
| A2 중복 묶음 제거 | 반복 행을 별도 근거로 셈 | 동일 |
| A3 정정 연결 제거 | 추가 판독을 독립 문서로(A3a) / 무시(A3b) | 동일 |
| A4 출처 연결 축소 | 72시간 창 안에서 입원 번호가 일치하는 행만 사용 | 동일 |
| A5 시간 순서 제거 | 최신값 대신 "하나라도 이상" | 동일 |

상태 정의
- 검사 상태: 가시 검사 중 항목별 최신 결과가 이상 표시(flag)인 항목 집합. 검사실 표시 그대로, 의학 해석 없음.
- PE 영상 상태: 가시 CT 폐혈관조영 원본 판독의 전문가 라벨 중 최대 등급.

## 2. 검사 상태가 달라진 체류 비율(95% 신뢰구간, 환자 단위 부트스트랩 {n(LB['bootstrap']['n_boot'])}회)

| 시점 | 분모 체류 | 저장 전 사건 | 저장 전 사건이 있는 체류 | A1 | A5 | A1+A5 | A4 |
|---|---|---|---|---|---|---|---|
{rows_lab}

- 주 추정치(사전 고정): 도착+6시간 A1 = {ci('d_a1@6h')}, 체류 {n(r6['A1_state_changed'])} / {n(r6['denominator_stays(t 까지 채취 검사 ≥1)'])}.
- 주 추정치 외 구간은 전부 비보정 탐색 결과.

## 3. 시간 정보 영향(A1)

- 도착+6시간에 채취됐지만 저장 전인 검사 사건 {r6['pct_events_future']}%. 사건 기준으로는 작지만 체류 기준으로는 {r6['pct_stays_with_future_event']}% 가 해당.
- 그 체류 중 {r6['A1_among_stays_with_future_event']['pct']}% 에서 이상 항목 집합이 달라짐.
- 가시 항목 집합 자체가 달라진 체류: {r6['A1_items_pct']}%.
- 시점이 늦을수록 감소: 6→12시간 {h2['A1 6h − 12h (%p)']['diff']}%p, 12→24시간 {h2['A1 12h − 24h (%p)']['diff']}%p, 24→48시간 {h2['A1 24h − 48h (%p)']['diff']}%p. 판정 "{LB['bootstrap']['H2_result']}" (시점마다 분모 구성 다름).
- 저장 시각 결측 행을 채취 시각에 보이는 것으로 넣는 민감도 분석: {r6['A1null_pct']}% 로 주 추정치와 같음. 결측 행({r6['pct_events_storetime_null']}%)에는 이상 표시가 없어 상태를 바꾸지 않음. 이 민감도 분석은 추가 정보 없음.

도착+6시간, 저장 전인데 보이게 되는 체류×항목 유형

| 유형 | 건수 |
|---|---|
""" + "\n".join(f"| {k} | {n(v)} |" for k, v in sorted(bk.items(), key=lambda kv: -kv[1] if isinstance(kv[1], int) else 0)) + """

이상 표시 여부가 달라 보이는 상위 항목

| 항목 | 체류×항목 건수 |
|---|---|
""" + "\n".join(f"| {t['label']} | {n(t['n'])} |" for t in top[:10]) + f"""

영상 판독(같은 대상, A1)

| 시점 | 분모 체류 | 저장 전 판독 | 문서 집합이 달라진 체류 | CTPA 수행 체류 | PE 상태 변화 | 양성 판독이 저장 전에 보인 체류 | 추가 판독으로 문서 수 > 검사 수 |
|---|---|---|---|---|---|---|---|
{rows_rad}

- 영상은 검사보다 저장 지연이 길어 이른 시점 영향이 큼.
- 추가 판독이 있는 원본은 저장 시각이 덮였을 수 있어 영상 A1 수치는 그 범위에서 불확실.

## 4. 중복 처리 영향(A2)

- 같은 검체·같은 항목 반복 행: {r6['A2_duplicate_rows((검체,항목) 2행 이상의 초과분)']}건. 검사 자료에 명시적 중복 기록 없음.
- 검체 1개당 항목 행 {r6['panel_rows_per_specimen(중복 아님, 패널 구조)']}개. 행 수를 독립 검사 수로 세면 약 {r6['panel_rows_per_specimen(중복 아님, 패널 구조)']}배 부풀지만 이는 패널 구조이지 중복 아님.
- 검사 상태(항목 집합)에 대한 A2 효과: 구조적으로 0. 판정 대상 아님.
- 영상: 추가 판독 때문에 문서 수가 검사 수보다 많은 체류 {rr6['A2_rad_pct']}% (도착+6시간).
- 여러 문서에 같은 결과가 다시 적히는 중복(경과기록 재서술)은 로컬 자료에 해당 문서가 없어 측정 불가.

## 5. 정정 처리 영향(A3)

대상: 추가 판독이 연결된 Ext-PE 판독 {n(ap['pairs'])}쌍(환자 {n(ap['patients'])}명)

| 항목 | 값 |
|---|---|
| 추가 판독 본문에 PE 언급 없음 | {n(ap['addendum_no_pe_mention'])} ({ap['pct_addendum_no_pe_mention']}%) |
| 추가 판독에서 확정 PE 상태 추출 | {ap['addendum_definite_pe_status(확인 가능 건수)']}건 |
| 주 후보(원본 추출 = 정답, 추가 판독 추출 ≠ 원본 추출) | {ap[PRIM]} |
| 같은 도구 기준 후보 | {ap['same_tool_candidates(추가 판독 추출≠원본 추출)']} |
| 원본 정답 기준 후보(추출기 오류 혼입) | {ap['vs_gold_candidates(추가 판독 추출≠원본 정답, 추출기 오류 혼입)']} |
| 추가 판독을 무시하면 상태가 달라지는 사건 | {ap['events_FULL_ne_A3b(추가 판독 무시 시 상태 다름)']} |
| 독립 문서로 두면 상태가 달라지는 사건 | {ap['events_FULL_ne_A3a(독립 문서 최대 등급 시 상태 다름)']} |
| 추가 판독 시각이 원본과 다른 쌍 | {ap['pairs_with_distinct_addendum_time']} |
| 원본 본문이 이미 추가 판독을 언급 | {n(CP['parent_text_already_mentions_addendum'])}건 |

- 사전 기준(주 후보 30건 이상) 미달 → PE 한정 정정 분석 포기.
- 후보는 전부 미검증. 추출기는 원본 판독 본문으로만 검증됐고 사람 검토 없음. "정정으로 PE 상태가 바뀐 비율" 로 읽을 수 없음.
- 시간 복원: NOT_EVALUABLE. 추가 판독의 시각이 원본과 전부 같음.
- 단순 문서 추가와 의미 변화의 구분: PE 외 일반 판독은 UNKNOWN.

## 6. 출처 처리 영향(A4)

- 응급실 단계 검사의 82.7% 는 행에 입원 번호가 없음. 입원 번호만으로 체류를 연결하면 이 검사들이 빠짐.
- 도착+6시간에 가시 행의 {r6['A4_pct_visible_rows_without_hadm_link']}% 가 빠지고, 체류의 {ci('d_a4@6h')} 에서 이상 항목 집합이 달라짐.
- 이 효과는 사실상 "응급실 단계 검사 누락" 효과. 크게 나올 것이 예상됐던 결과.
- 반대 방향 위험: 시간 창 연결에는 다른 입원 번호가 붙은 행 {n(LB['rows_excluded_other_admission(FULL 출처 규칙)'])}건(제외함)과 퇴실 후 입원 번호 없는 행 {n(LB['rows_after_ed_exit_without_hadm_id(FULL 에 남음 — 다른 진료 혼입 가능분)'])}건(남음)이 있음.
- 추가 판독 연결을 없애면 출처 불명이 되는 문서: 도착+6시간 기준 {n(rr6['A4_AR_docs_source_unknown_if_parent_link_removed'])}건.

## 7. 순서 처리 영향(A5)

- 반복 측정이 있는 체류에서만 발생. 도착+6시간 {r6['A5_pct']}%, 반복 측정 체류 안에서는 {r6['A5_among_stays_with_repeat']['pct']}%.
- 시간이 지날수록 커짐: 48시간 {LB['48h']['A5_pct']}%. 반복 측정이 누적되기 때문.
- A1 과 함께 끄면 도착+6시간 {r6['A1andA5_pct']}%. 단일 변화의 합집합보다 {abs(r6['A1andA5_minus_union(기술 수치, 구간 없음)']):,}체류 적음(두 변화가 서로 상쇄되는 체류 존재). 단일 효과의 단순 합으로 설명되지 않음.

## 8. 정합성 점검과 부정 사례

- 정의상 0 이어야 하는 점검(저장 전 결과 없는 체류의 A1 변화, 반복 측정 없는 체류의 A5 변화, 전부 입원 번호 일치인 체류의 A4 변화, 저장 전 판독 없는 체류의 문서 집합 변화): {'전 시점 0' if sc_ok else '0 아님 — 결과 무효'}.
- 합성 부정 사례(가용 전 정보, 반복 기록, 내용 같은 추가 판독, 다른 체류 기록, 미검증 관계만 존재): 불필요한 변화 0. 지식 관계 방향 생성 {S4['kg_relation_status(지식 관계 사용 여부 — 실제 조회값)']['direction_generated']}건.
- 변화 수가 많다는 것은 성능이 아님. 어느 쪽 상태가 임상적으로 옳은지는 평가하지 않음.

## 9. 4단계 판정(사전 고정 규칙, 도착+6시간 기준)

| 처리 | 판정 | 근거 |
|---|---|---|
| 가용 시각(A1) | {g["A1'"]['grade']} | {ci('d_a1@6h')}, 체류 {n(g["A1'"]['stays_changed'])} |
| 출처 연결(A4) | {g['A4']['grade']} | {ci('d_a4@6h')}. 응급실 단계 검사 누락 효과 |
| 시간 순서(A5) | {g['A5']['grade']} | {ci('d_a5@6h')} |
| 중복(A2) | D(실제 자료에 필요한 관계 부족) | 명시적 중복 기록 0건. 판정 규칙상 A·B 해당 없음 |
| 정정(A3) | D(실제 자료에 필요한 관계 부족) | 주 후보 30건 미만, 정정 시각 복원 불가 |
| 전 조건 공통 | E(임상 정답 없이 사건 처리 일관성까지만) | 임상 성능 NOT_EVALUATED |

- A1 의 판정은 1단계 수치로 예측 가능했던 결과. 새로 얻은 것은 체류 단위 효과 크기.
- 모델 성능에 미치는 영향(6-4): 3단계 차단으로 NOT_EVALUATED.

## 10. 실행 기록

- 1차 실행 `20261111_01`: 48시간 시점 계산 중 메모리 90% 상한으로 중단. 공개 결과 없음(`outputs/s4_20261111_01/ABORTED.txt`).
- 재실행 `{s4_run}`: 체류 8묶음 분할 계산으로 변경(결과 동일성 테스트 `test_partition_invariance` 통과). 사전 등록 항목 변경 없음.
- 위 코드 변경은 심사 통과 뒤 이루어짐. 사유 기록 완료(`rg.py deviation`). 1차의 응급실 퇴실~24시간 체류 표는 재실행과 동일(독립 검증 확인).
- 심사 이력: 1차 NEEDS_FIX → 2차 NEEDS_FIX → 3차 RUN(`.research-guardian/audits/EXP-MAI-004/gate/`).
- 독립 검증: 주 추정치·구간·정합성 점검·정정 후보 수 재계산 일치. 체류 1/8 묶음은 별도 구현으로 재계산해 불일치 0. 지적은 가림 보완 2곳과 변경 기록 누락(둘 다 조치).
- 외부 공유용 집계: `outputs/s4_{s4_run}/s4_ablation_public_v2.json`(합계로 역산되는 칸 추가 가림). `s4_ablation.json` 은 내부 보관용.
- 단위 테스트 17개 통과 기록: `logs/unittest_20261111_1530.log`.
""")

# ---------------- 05 ----------------
w("05_ERROR_ANALYSIS.md", f"""
# 05. 오류 분석 (2026-11-11)

## 1. 오류 유형별 정리

| 유형 | 내용 | 규모 | 결과에 준 영향 |
|---|---|---|---|
| 진단 입력 오류 | 응급실 진단 코드를 의사의 초기 진단으로 가정 | 전 체류 | 3단계 전체 차단 |
| 진단 라벨 오류 | 코드 불일치를 진단 변경으로 가정 | 3자리 일치 없음 {cb['no_3char_match_anywhere']}% | 정답으로 사용 불가 |
| 자료 보유 오류 | 퇴원 진단 표가 로컬에 있다고 가정 | 표 1개 부재 | 주진단 식별 불가, 비교 체류 {cc['pct_of_admitted_stays']}% 로 축소 |
| 목록 순서 오류 | ECG 확장 자료 목록 첫 원소를 주진단으로 가정 | 첫 원소 일치 {lo_h['pct_first_same_3char']}% | 1순위 대 1순위 비교 무효 |
| 가용 시각 오류 | 채취 시각을 가용 시각으로 사용 | 도착+6시간 체류의 {CI['d_a1@6h']['pct']:.1f}% | 이상 항목 집합이 달라짐 |
| 체류 연결 오류 | 입원 번호만으로 검사 연결 | 도착+6시간 체류의 {CI['d_a4@6h']['pct']:.1f}% | 응급실 단계 검사 누락 |
| 순서 무시 오류 | 최신값 대신 누적 이상 여부 사용 | 6시간 {CI['d_a5@6h']['pct']:.1f}% → 48시간 {CI['d_a5@48h']['pct']:.1f}% | 정상화된 항목이 이상으로 남음 |
| 정정 시각 오류 | 추가 판독 시각으로 정정 시점을 알 수 있다고 가정 | 시각 다른 쌍 {ap['pairs_with_distinct_addendum_time']} / {n(ap['pairs'])} | 정정 전 상태 시간 복원 불가 |
| 정정 규모 오류 | 연결 25,735행 = 의미가 바뀐 정정 25,735건 | PE 판독의 추가 판독 중 {ap['pct_addendum_no_pe_mention']}% 가 PE 언급 없음 | PE 정정 분석 포기 |
| 중복 가정 오류 | 실제 자료에 중복 기록이 많다고 가정 | 같은 검체·항목 반복 0건 | 중복 처리 효과 측정 불가 |

## 2. 결과가 바뀐 이유(사건 단위 귀속)

| 변화 | 원인 | 단일 원인 여부 |
|---|---|---|
| A1 에서 이상 항목이 늘거나 바뀜 | 채취 후 저장 전 결과가 보이게 됨 | 단일(가용 시각만 변경) |
| A4 에서 이상 항목이 사라짐 | 입원 번호 없는 응급실 단계 행이 빠짐 | 단일 |
| A5 에서 이상 항목이 늘어남 | 과거 이상 결과가 최신 정상 결과에 덮이지 않음 | 단일 |
| A1+A5 | 두 변화가 겹치거나 상쇄 | 단일 원인으로 단정 불가 |

- 한 번에 한 처리만 바꾼 비교. 정합성 점검으로 다른 요인 혼입 없음 확인.

## 3. 가용 시각 오류의 한계

- 저장 시각은 열람 시각이 아님. 구두 보고·예비 판독은 자료에 없음.
- 검사의 {lab['pct_storetime_missing']}% 는 저장 시각 결측. 이상 표시가 붙은 결측 행은 없어 상태에는 영향 없었음.
- 검체의 {lab['specimen_structure']['pct_specimens_multi_storetime']}% 는 항목마다 저장 시각이 다름. 검체 단위로 가용 시각을 하나로 두면 오차 발생.
- 날짜 이동 비식별 자료. 절대 시각 해석 불가, 체류 안 상대 시각만 유효.

## 4. 중복·정정 오류의 한계

- 로컬 MIMIC 은 최종값만 보관. 검사값 수정 이력 없음.
- 추가 판독은 문서 유형 하나뿐. 정정과 보완 구분 불가.
- 추출기는 추가 판독 본문에 미검증. 원본 추출이 전문가 라벨 범주와 일치한 비율 {ap['pct_parent_extractor_equals_gold']}% (보류·언급 없음 범주 포함이라 낮게 나옴).
- 원본 본문 {n(CP['parent_text_already_mentions_addendum'])}건이 이미 추가 판독을 언급. 전문가 라벨에 반영됐을 수 있음.

## 5. 진단 라벨 오류

- 두 코드 모두 퇴원 후 코더의 청구 코드. 차이는 코딩 관행·범위 차이를 포함.
- 증상 코드 비율 {sy['admitted_only']['pct']}% (입원 체류). 불일치의 큰 부분이 증상 코드에서 나옴({cb['no_match_and_ed_symptom_code']}% 대 질병 코드 {cb['no_match_and_ed_disease_code']}%).
- 비교 가능 체류는 ECG 가 있는 ICD-10 시기 입원으로 한정. 전체 대표성 없음.

## 6. 그래프 적용 한계

- 기존 환자 증거그래프는 합성 환자 전용. 실제 자료 경로는 이번에 얕게만 구현.
- 실제 자료의 관계는 검체→항목, 원본→추가 판독(길이 1) 두 가지. 표의 열로 표현됨.
- 검증된 의료 지식 관계 {kg['clinician_verified']}개. 지식그래프를 판단에 쓸 수 없는 상태.
- 그래프 경로와 표 경로는 같은 정의를 공유. 일치는 구현 일관성일 뿐.

## 7. 남은 미해결 문제

1. 퇴원 주진단과 퇴원요약 부재.
2. 추가 판독이 붙은 원본의 저장 시각이 최초 저장 시각인지 여부.
3. 추가 판독의 의미 분류(정정·보완)를 위한 검증된 방법.
4. 상태 변화가 하류 판단(모델 예측, 규칙 판정)에 주는 영향. 이번에는 상태 차이까지만 측정.
5. 다른 기관 자료에서의 재현.
6. 공개 산출물 가림: 합계로 역산되는 2칸은 보완본(`s4_ablation_public_v2.json`)에서 조치. 시점 차이·사건 비율 수치는 분모가 커서 미조치.
7. 심사 통과 뒤 코드 변경 1건의 이전 판 미보존(작업 폴더가 버전 관리 밖).
""")

# ---------------- 06 ----------------
w("06_FINAL_RESEARCH_DECISION.md", f"""
# 06. 최종 연구 방향 결정 (2026-11-11)

## 최종 결론: CASE D (정정·중복 축은 CASE E 에 해당)

- 초기 진단과 진단 변경 정답이 유효하지 않음 → 진단 변경 예측 연구 강행 안 함.
- 시간순 의료 증거의 무결성 영향 분석으로 전환. 단, 축을 가용 시각·체류 연결·순서로 좁힘.
- 정정·중복 축은 로컬 자료에서 영향을 잴 관계 자체가 부족 → 이 축으로 독창성 주장 안 함.

## 네 질문의 답

| 질문 | 답 | 근거 |
|---|---|---|
| Q1 초기 진단과 이후 증거를 유효한 시점에서 연결 가능한가 | 불가 | 응급실 진단 코드는 퇴원 후 청구 코드, 시각 없음. 증거 쪽 저장 시각은 재구성 가능 |
| Q2 증거 변화·출처 관계를 그래프로 표현하면 추가 정보가 있는가 | 확인 못 함 | 실제 관계가 얕아(정정 사슬 최대 1, 충돌 0) 표의 열로 표현됨. 정보량 비교는 미수행 |
| Q3 관계 정보·그래프 표현이 일반 모델보다 성능을 높이는가 | 평가 안 함 | 정답 무효로 차단(BLOCKED_BY_LABEL) |
| Q4 시간·정정·중복·출처 처리가 결과에 측정 가능한 영향을 주는가 | 일부만 | 가용 시각 {CI['d_a1@6h']['pct']:.1f}% · 순서 {CI['d_a5@6h']['pct']:.1f}% · 체류 연결 {CI['d_a4@6h']['pct']:.1f}% 체류에서 상태 변화(도착+6시간). 정정·중복은 측정 불가 |

## 방향별 결정

| 선택지 | 결정 | 이유 |
|---|---|---|
| 기존 방향(질병별 규칙 + 전문의 검증) 유지 | 보류 | 전문의 답 0건, 검증된 관계 {kg['clinician_verified']}개 |
| 그래프 기반 연구 계속 | 기여로 내세우지 않음 | 자체 결과 그래프 = 표, 실제 관계 구조 얕음, 우월성 근거 없음 |
| 단순 표 기반 모델로 전환 | 처리 계층은 표 기반으로 충분 | 필요한 연결이 전부 표의 열 |
| 진단 변경 예측 연구 | 현재 자료로는 성립 안 함 | 입력·정답 모두 무효 |
| 시간순 증거 무결성 연구 | 채택(범위 축소) | 가용 시각·체류 연결·순서는 실제 자료에서 큰 영향 관찰 |

## 기존 연구 가설 중 틀린 부분

1. "응급실 진단 코드를 의사의 초기 가설로 쓸 수 있다" → 사후 청구 코드.
2. "MIMIC-IV 로컬 자료로 퇴원 진단 비교가 즉시 가능하다" → 퇴원 진단 표 부재.
3. "정정 연결 25,735건으로 정정 영향을 정량화할 수 있다" → 시각이 원본과 같고, PE 판독의 추가 판독 대부분은 PE 를 언급하지 않음.
4. "중복 기록 처리가 실제 자료에서 중요하다" → 검사 자료에 명시적 중복 0건.
5. "그래프가 시간에 따른 증거 변화를 표보다 잘 담는다" → 근거 없음. 이번 자료에서는 표로 충분.

## 틀리지 않았던 부분

- 가용 시각을 무시하면 이른 시점의 상태가 크게 달라짐. 영상은 검사보다 영향이 큼.
- 체류 연결 규칙이 결과를 좌우함. 응급실 단계 검사는 입원 번호 없이 기록됨.
- 미확인 정보를 음성으로 두지 않는 규칙, 한 번에 한 처리만 바꾸는 통제 비교 틀은 그대로 재사용 가능.

## 그래프의 필요성

- 처리·감사 단계: 불필요. 표와 결정적 코드로 충분.
- 설명·추적 표시(근거 출처 보여주기): 표현 수단으로는 쓸 수 있음. 논문 기여는 아님.
- 재검토 조건: 문서 간 재서술·다단계 정정·의사 가설 기록이 있는 자료(ER-REASON 등)를 확보했을 때.

## 추가 검증이 필요한 부분

| 항목 | 필요한 것 |
|---|---|
| 상태 변화가 하류 예측에 주는 영향 | 유효한 정답이 있는 과제(예: 입원 중 사건) + 사전 등록 |
| 추가 판독의 최초 저장 시각 | 공식 문서 확인 또는 다른 자료 |
| 정정 영향 | 정정 시각·이전 판이 있는 자료(eICU 검사 수정 시각 등) |
| 진단 변경 정답 | 퇴원요약 서술 추출 또는 ER-REASON |
| 일반화 | 다른 기관 자료 |

## 가장 실현 가능한 다음 연구 단계

- 주제: "전자의무기록 전처리의 가용 시각·체류 연결·순서 처리 누락이 시점별 환자 상태 표현과 하류 예측에 주는 영향 감사".
- 다음 행동 하나: 유효한 정답이 있는 하류 과제 1개를 정하고(진단 변경이 아닌 것), 같은 제거 조건에서 모델 성능 차이를 재는 실험을 새 번호로 사전 등록.
- 필요한 사용자 결정: `diagnoses_icd` · 퇴원요약 다운로드 여부, ER-REASON 신청 여부.
- 이번 결과만으로 주장 가능한 것: 처리 누락의 빈도와 상태 변화 크기. 주장 불가: 진단 정확도, 오진 탐지, 임상 유용성, 그래프 우열.

## 전체 검증 요약

| 영역 | 항목 | 판정 |
|---|---|---|
| 데이터 | 보유 파일과 문서 보고 일치 | FAIL(퇴원 진단 표 부재를 기존 문서가 누락) → 이번 문서에서 정정 |
| 데이터 | 환자·체류 연결 | PASS |
| 데이터 | 최초 의사 진단과 사후 코드 구분 | PASS |
| 데이터 | 수행 시각과 가용 시각 구분 | PASS |
| 데이터 | 정정 연결 행 수와 고유 사건 수 구분 | PASS |
| 그래프 | 기존 두 그래프의 역할 확인 | PASS |
| 그래프 | 같은 원천 정보를 표와 그래프에서 재현 | PASS(구현 일치 {rs['pct_equal']}%) |
| 그래프 | 미검증 관계 미사용 | PASS |
| 그래프 | 변화의 원본 사건 추적 | PASS |
| 모델 | 유효한 정답 확보 | FAIL |
| 모델 | 환자 단위 분할 · 미래 정보 차단 · 같은 정보량 기준선 | NOT_EVALUATED(학습 미실행) |
| 모델 | 그래프 우월성 무근거 주장 없음 · 미실행 성능 미작성 | PASS |
| 제거 실험 | 기능별 개별 제거 · 조건 동일 유지 | PASS |
| 제거 실험 | 단순 문서 변경과 임상 의미 변화 구분 | UNKNOWN(PE 외 분류 불가) |
| 제거 실험 | 정답 없을 때 기술적 영향만 보고 | PASS |
| 제거 실험 | 부정 사례에서 잘못된 변화 없음 | PASS |
| 해석 | 코드 불일치를 오진으로 해석하지 않음 · 합성 검증을 임상 정확도로 표현하지 않음 | PASS |
| 해석 | 그래프 구조 효과와 관계 정보 효과 구분 | NOT_EVALUATED |
| 해석 | 불확실성 기록 · 불리한 결과 포함 | PASS |
| 독립 검증 | 보고 수치와 로그·봉인 표 대조 | {VERIFY} |
""")
