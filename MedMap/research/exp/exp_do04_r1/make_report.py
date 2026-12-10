"""보고서 생성(숫자는 결과 파일에서 계산). 합성 자료 결과만."""
import json, sys
from pathlib import Path
import pandas as pd
E = Path(__file__).resolve().parents[1]
F = E / "exp_do04b_fix"
rb = json.load(open(F / "outputs/repro_before_20261125_2022_v2/repro_before.json"))
n = {k: (sum(bool(r.get("defect", r.get("leak"))) for r in v), len(v)) for k, v in rb.items()}
run = F / "outputs/run_20261125_2348_v2"
s1, s2, s3, s4 = (pd.read_csv(run / f"{x}.csv") for x in ("s1_semantic", "s2_random480", "s3_incremental", "s4_performance"))
u = s3[(s3.step > 0) | s3.scenario.isin(["INC-ASOF", "INC-KNOWLEDGE-CHANGE-SAME-VERSION"])]
d = json.load(open(E / "exp_do04_r1/outputs/dry_20261125_235047/dry_run.json"))
o, ru = d["ops"], d["rule_use"]
m = lambda i: sum(x[i] for x in o) / len(o)  # noqa: E731
z = lambda c, s=s1: int((s[c] != "[]").sum())  # noqa: E731
L5 = {k: sum(v[k] > 0 for v in ru.values()) for k in ("L5a_active_rule", "input_any", "L5b", "L5c")}
t = d["time"]
reuse = {tp: sum(x[8] for x in o if x[9] == tp) for tp in ("T0", "T1")}
table = "\n".join(["| " + " | ".join(s4.columns) + " |", "|" + "---|" * len(s4.columns)] + ["| " + " | ".join(map(str, r)) + " |" for r in s4.fillna("").values.tolist()])
P = []
w = P.append
w(f"""# EXP-DO-04B-FIX + EXP-DO-04-R1 결과 보고서

- PHASE A: 합성 자료로 수행, 자체 검증(독립 검증 아님). 단일 에이전트.
- PHASE B: **실제 환자 데이터 미실행(BLOCKED)**. 실행기·사전 등록·합성 dry-run 까지 완료. 아래 PHASE B 수치는 전부 합성 사례이며 실제 환자 결과가 아니다.

## 1. 질문 답

| # | 질문 | 판정 | 답 |
|---|---|---|---|
| 1 | 재현된 오류 | CONFIRMED | 4개 모두 재현. 캐시 {n['cache'][0]}/{n['cache'][1]}(C01·C02·C13), 행동 {n['action'][0]}/{n['action'][1]}, 지식 {n['kb'][0]}/{n['kb'][1]}, 기준값 {n['ref'][0]}/{n['ref'][1]}. 추가: documented_at 무시, 검사 외 철회·정정 무시 |
| 2 | 캐시 시간 누수 | CONFIRMED(합성) | 수정. 17사례(+지식 변경 별도) 캐시=미사용=전체 |
| 3 | 행동 계산 불가 | CONFIRMED(합성) | 수정. 12시험, B0·B6s·증분의 실제 출력(res.actions 포함)에 적용 |
| 4 | 지식 변경·인덱스 | CONFIRMED(합성) | 내용 해시로 수정. 환자별 재계산 없음 |
| 5 | 기준값 검증 | CONFIRMED(합성) | 반례 18종 해석 불가 처리. D-dimer 조건 완화 없음 |
| 6 | 경고·순환 | CONFIRMED(합성) | 돌연변이 2종 검출. 기존 11종은 다시 돌리지 않음. C23 원래 실패 기록 유지 |
| 7 | 필수 안전 조건 | 통과(합성 자체 검증) | A~J 충족. 단 실데이터 실행에는 RG 관문이 별도로 필요 |
| 8 | 실데이터 실행 | BLOCKED | RG RUN 은 심사 에이전트 없이 얻을 수 없음(직접 판정 금지). 상태 조작·우회 안 함 |
| 9 | 코호트 유지 | BLOCKED | 03A-R1 로더 재사용 코드만 작성, 접근 없음. T0 정의는 01A=03A-R1 구현 일치, 04 계획서 표기만 부정확 |
| 10 | ICD-9 매핑 | NOT_EVALUABLE(실제) | 합성: {d['map']}. 사례 구성이 임의라 개선율 아님 |
| 11 | 실제 사용 지식 | NOT_EVALUABLE(실제) | 합성: 추가 {len(ru)}규칙 중 실행 상태 {L5['L5a_active_rule']}, 전제 기록 있음 {L5['input_any']}, 적용 조건 활성 {L5['L5b']}, 성립 {L5['L5c']} |
| 12 | D-dimer 메타데이터 | BLOCKED | 실제 확인 안 함. 기존 경로는 검사실 flag 로 음성을 만듦 → 04-R1 에서 UNCERTAIN 처리(합성 {d['avail'].get('LAB_FLAG_RESULT_BLOCKED')}건) |
| 13 | eGFR·기타 | BLOCKED | 01A 로더에 eGFR·CRP 등 추출기 없음(EXTRACTION_MISSING) |
| 14 | 구별 근거 부족 | NOT_EVALUABLE | 미해결 |
| 15 | 독립 대 통합 | NOT_EVALUABLE(실제) | 합성: {d['independent_vs_integrated']} — 추가 판단 효과 없음 |
| 16 | 전체 대 부분 | SUPPORTED_EXPLORATORY(합성) | {d['compare']} |
| 17 | 계산량·시간 | SUPPORTED_EXPLORATORY(합성) | 규칙 {m(0):.0f}→{m(1):.1f}, 사실 조회 {m(2):.1f}→{m(3):.1f}, 중앙값 {t['B3']['median_s']*1000:.2f}→{t['B4']['median_s']*1000:.2f} ms. 그래프 구성 {t['graph_build']['median_s']*1000:.2f} ms·검사 해석 {t['lab_interpret']['median_s']*1000:.2f} ms 가 더 큼 |
| 18 | 증분=전체 | 의미 일치 CONFIRMED(합성), 절감 REFUTED(T0→T1) | {d['inc']}. T1 재사용 규칙 {reuse['T1']} — 판단 시점이 캐시 키에 있어 시점이 바뀌면 전부 재계산. 04B 의 7% 는 같은 시점 값이라 T0→T1 이득이 아님 |
| 19 | 경고 | NOT_EVALUABLE | 합성 dry-run 경고 {d['alerts'] or 0}건 — 경고 구조 평가 불가 |
| 20 | STEP 4 | — | §5. 실데이터 R1 이 먼저이며 STEP 4 는 시작하지 않음 |

## 2. PHASE A 오류 수정

| 문제 | 수정 전 반례 | 수정 전 결과 | 수정 | 수정 후 | 테스트 | 남은 한계 |
|---|---|---|---|---|---|---|
| 캐시 시간 누수 | C01·C02·C13 | 이전 사실 재사용 | 개념별 전 필드 내용 해시 | 전체와 일치 | T1 | 철회·정정 지시 하나가 그 환자 모든 개념을 무효화(안전하나 과함) |
| 작성 시점·철회 | C03·C10 | 무시 | FixRecord | 반영 | T1 | 세 시각 모두 없는 사건은 기존 정책대로 포함 |
| 행동 계산 불가 | 15행동+미확인 금지, 3행동 MUTEX | REC 유지 | 제약 성분별 8상태 | REVIEW, 독립 행동 REC 유지 | T2 | 3행동 이상 MUTEX 는 미지원→검토 |
| 지식 변경 | K02·K04·K05·K11b | 이전 인덱스 사용 | 내용 해시·저장소 깊은 복사 | 재구축 | T3 | 저장소 내부 직접 수정은 verify() 감사로만 발견 |
| 기준값 | R01~R06·R11~R14·R16 | 확정 또는 예외 | labs_v3 사전 검사 | 해석 불가 | T4 | eGFR 계산식 구분은 사양에 없음 |

자체 재검토에서 **FIX 1차 코드의 결함**을 찾아 고침(9시험 중 8 실패 → 전부 통과, 1차 코드는 outputs/fix_code_v1_before_review 보존): 판단 시점 이후 정정·철회의 소급 적용, 미평가 행동 기본 FEASIBLE, res.actions 잔존 권고, 예외 처리, 기준값 0, 시간대 없는 시각, 파생 가용 시점.

회귀(v2): 사례 {len(s1)}개 차이 B6s {z('B6s_diff')}·공유 캐시 {z('B6s_shared_cache_diff')}·증분 {z('INC_diff')}, 수정 전 B0 대비 {z('old_B0_vs_fix_B0')}. 무작위 {len(s2)}개 B6s {z('B6s_diff', s2)}·증분 {z('INC_diff', s2)}. 증분 갱신 {int(u.equal_B0.sum())}/{len(u)}(초기 계산 {len(s3)-len(u)} 별도). 테스트 04 20·04A 15·04B 12·FIX 39·R1 5 통과.

04A K1 사례 {int(s4.cases[0])}개 합계(초):

{table}

시간은 5회 중앙값이며 변동이 커서 FIX 가 04B 보다 빨라졌다고 해석하지 않는다. B0 는 사실 캐시를 쓰지 않는다(공통 캐시 조건 미충족).

비교 범위: 04B 비교기는 근거 시점·출처, 파생 부모, 최종 출력 행동을 비교하지 않았다. v2 에서 추가. 지연 조회 상세 사유는 여전히 비교하지 않는다.

## 3. PHASE B 완료·미완료

- 완료: 사전 등록 초안, 실행기(B0~B5, 매핑 4종, H0·H1), 실행 보호 5시험, 합성 dry-run {d['n_cases']}사례 × 4매핑 × 2가설 × 2시점 = {len(o)}회.
- 미완료: 실제 데이터 전 항목, RG 등록, R1-FLAT, L0~L4·L5d·L5e, 단계별 세부 시간·최대 메모리, 실데이터 분기 동작 확인, 01A 로더 밖 검사 추출.
- B0(03A-R1) 대 B1 상태(합성): {d['b0_vs_b1']}

## 4. BLOCKED 해제 조건

1. RG 실험 등록(rg-plan 은 current 를 바꿈)과 rg-gate 심사 에이전트 호출을 사용자가 허락, RUN 획득
2. EXP-DO-04-R1 사용자 승인 파일
3. FREEZE 일치

## 5. 병목(코드로 확인된 것만)

| 분류 | 내용 | 해결 가능 | 우선순위 |
|---|---|---|---|
| B 추출 못함 | eGFR·CRP·NT-proBNP 등 01A 로더 밖 | 추출기 추가로 가능(원천 존재는 확인 필요) | 1 |
| D 메타데이터 | FEU/DDU·방법·배제 기준 | 원천 확인 필요, 없으면 미확인 유지 | 2 |
| I 증분 | 판단 시점이 바뀌면 재사용 0 | 사실 변화 기준 키로 재설계 가능(STEP 6) | 3 |
| F 통합 | 합성에서 판단 변화 없음 | 교차 규칙 지식 필요 | 4 |
| J 전문가 | 검증 없음 | 전문가 필요 | 병행 |
| A·C·E·G·H | 실데이터 미실행 | 확인 필요 | — |
""")
(Path(__file__).resolve().parent / "REPORT_04R1.md").write_text("\n".join(P), encoding="utf-8")
