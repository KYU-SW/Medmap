"""STEP 3·4 보고서 생성(REPORT_STEP3_STEP4.md). 수치는 outputs/step4_*/results.json, STEP 3 의 SAFETY·관문 로그에서 읽는다."""
import glob
import json
from pathlib import Path

H = Path(__file__).resolve().parent
S3 = H.parent / "exp_do04_r1_step3"
R = json.loads(Path(sorted(glob.glob(str(H / "outputs/step4_*/results.json")))[-1]).read_text(encoding="utf-8"))
SF = json.loads((S3 / "governance/SAFETY_TESTS_V5.json").read_text(encoding="utf-8"))
gate = next(l for l in Path(sorted(glob.glob(str(S3 / "logs/gov_v5*_*.log")))[-1]).read_text(encoding="utf-8").splitlines() if l.startswith("GATE_"))
ntest = sum(int(v["summary"][0].split()[1]) for v in SF["tests"].values())
sm, inv, ab, tr, st = R["summary"], R["invariance"], R["ablation"], R["tiers"], R["sets"]


def oc(m):
    return ", ".join(f"{k} {v}" for k, v in sorted(sm[m].items()))


rows = "\n".join(f"| {c['id']} | {c['desc']} | {c['required']} | " + " | ".join(c["methods"][m]["review"] for m in ("M_GEN", "M_RESID", "M_PCT", "M_ADI"))
                 + f" | {','.join(c['methods']['M_ADI']['hyps'])} |" for c in R["cases"])
abl = "\n".join(f"| {k} | {v['n_cases_changed']} | {', '.join(f'{a} {b}' for a, b in sorted(v['outcomes'].items()))} |" for k, v in ab.items())
txt = f"""# MedMap STEP 3 실제 데이터 검증 + STEP 4 신규 질환 누락 방지 — 보고서(2026-11-28)

자체 검증(이 세션)이며 독립 검증이 아니다. 실제 환자 데이터 접근 없음. TRACK B·C·제품 코드·추론 엔진 무변경. 커밋·push 없음.

## 0. 핵심 결과

| 구분 | 판정 |
|---|---|
| STEP 3 실제 실행 | **보류** — 관문 `{gate}`. 사용자 연구 승인(이번 지시)은 받았으나 승인 파일 서명·기관/IRB 확인은 사용자만 할 수 있고, Claude Code 안 실행은 PhysioNet LLM 지침상 차단(우회하지 않음). 사용자 직접 실행 절차 준비 완료 |
| STEP 3 범위 오류 1건 수정 | 01A 코호트 로더가 T1 산정에 MIMIC-IV-Note 2.2 radiology 시각을 읽는데 승인 데이터셋 목록에 빠져 있었음 → 목록·견본·사전 등록 정정(결과 확인 전) |
| STEP 4 후보 | **결정 수준 신규성 없음** — 후보 검토 집합 = 질병별 독립 CDSS 검토 집합(합성 17종 일치 {st['ADI_review_eq_GEN_review']}). 차이는 등급·가설 집합·정보 요청·가림 위험 표시 |
| STEP 4 확인된 사실 | 잔여 근거(coexistence_audit 원리)는 '만성으로 설명 가능'을 반박처럼 써서 필요한 검토를 놓치고(MISSED {sm['M_RESID'].get('MISSED', 0)}/17), 같은 관측에서 만성 악화 가설만 바꿔도 결정이 바뀜({inv['M_RESID']['n_cases_decision_changes_with_chronic_hypothesis']}/17) — 진단 가림의 논리 구조 재현 |
| 다음 핵심 | 실제 PE 참조 진단이 있는 코호트에서 '공통 근거만(등급 2)' 군의 신규 질환 비율 측정(사전 등록 필요) — 등급화가 같은 경고 예산에서 이득인지가 유일한 검증 가능한 기여 |

사용자 할 일(하나): 기관·IRB 서면 확인 → `exp_do04_r1_step3/RUN_STEP3B_USER.md` 순서대로 일반 터미널에서 실행.

## A. STEP 3

- 실행기: `exp_do04_r1_step3/run_04r1_v5.py`(FINAL 판, 재구현 없음). 관문 `governance_v5.py`. 안전 시험 {len(SF['tests'])}파일 {ntest}건 통과={SF['passed']}(고정본 해시 연결).
- 승인 파일: `governance/USER_APPROVAL_DRAFT_v5.json`(계산 항목 채운 초안, 관문은 읽지 않음). 사용자 작성 5항목: approved_by · user_statement · user_confirmed_at · data_use_conditions.confirmed_by_user · institution_irb(status·evidence_ref).
- 기관 확인 인정 범위: 승인 · 심의 면제 확인 · 기관의 '심의 대상 아님' 서면 확인(CONFIRMED_NOT_REQUIRED_IN_WRITING) — 모두 증빙 위치 필수. 확인 안 됨 = UNCONFIRMED → 거부.
- 실행 후: 봉인 결과는 Claude 가 읽지 않음. `public_summary_v5.py` 가 1~9 칸 묶음 전체를 가린 공개 후보를 만든다(합성 시험: 노출된 1~9 칸 0).
- 실제 의료정보 가용성·기존 대 확장 지식·독립 대 통합·전체 대 부분 그래프: 전부 **NOT_EVALUABLE**(실행 전). 실제 데이터를 읽지 않았으므로 '정보 없음'으로 확정하지 않는다. 공식 스키마상 구조적 제한(의사 초기 가설·검사 전 확률·D-dimer 방법/배제 기준 필드 없음)은 FINAL 보고서 §3 그대로.

## B. STEP 4

### B1. 직접 관련 선행연구
| 연구 | 원리 | 데이터·비교 | 결과·한계 | MedMap 과의 관계 |
|---|---|---|---|---|
| Ly, Shekelle, Song. Evidence for Anchoring Bias During Physician Decision-Making. JAMA Intern Med 2023;183(8):818-823 ([PubMed](https://pubmed.ncbi.nlm.nih.gov/37358843/)) | 분류 단계 방문 사유에 기존 심부전 언급 여부 → PE 검사 여부·시간 | VA 응급실 2011–2018, 호흡곤란 + CHF 108,019명, 관찰 연구 | 언급 시 PE 검사 약 1/3 감소, 30일 PE 진단률 차이 불명. 제안: 진단명 대신 증상 제시 | 기존 질환에 의한 평가 지연을 **검사 오더 행동**으로 측정 — FINAL 의 '오더 시각 대리 지표'는 신규가 아님(재현 목표) |
| Reggia·Peng 절약 피복 이론(1986~1990) ([요약](https://www.umiacs.umd.edu/publications/modeling-diagnostic-reasoning-summary-parsimonious-covering-theory)) | 소견을 덮는 최소 질병 집합(최소 기수·비중복) | 형식 모델 | 해가 너무 많음, 타당성 판단 미해결 → 확률 확장 | 최소성은 '기존 질환으로 다 설명되면 신규 질환 제외'를 구조적으로 만든다(사례 17) |
| QMR-DT noisy-OR(Shwe 외 1991; Heckerman 1990) ([PDF](https://www.dbmi.pitt.edu/wp-content/uploads/2022/10/A-probabilistic-reformulation-of-the-Quick-Medical-Reference-System.pdf)) | 질병-소견 이분 그래프, 다중 질병 허용 | QMR 지식 | 한 질병이 소견을 설명하면 경쟁 질병 사후 확률 감소(구조적 귀결 — 원문에서 '설명 제거' 명시 여부는 미확인) | 확률 모델에서도 가림과 같은 방향. 근거 있는 연결 확률이 없어 MedMap 에 적용 안 함 |
| Richens·Lee·Johri. Nature Commun 2020;11:3923 ([PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC7419549)) | 반사실 진단(질병 개입 시 소견 설명 정도로 순위) | 같은 질병 모델, 임상 사례 문제·의사 44명 비교 | 희귀 질환에서 정확도 향상 | 연관 대 인과 질의 차이. 경쟁 질병의 공통 소견 처리 방식은 원문 미확인 |
| 진단 가림 개념 분석(Hallyburton 2022, [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9796883/)) · CDSS 공존질환(Fan 외 2017, [PMC](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5361053/)) | 개념 정의 · 지침 병합 | — | 가림 전용 CDSS 알고리즘 평가는 찾지 못함 | — |
| PE CDS 경고 조정(트리거 분석 [PMC10658942](https://pmc.ncbi.nlm.nih.gov/articles/PMC10658942)) | 증상 + Wells 요소 트리거 | 관찰 | 민감도 유지·경고 감소 | 경고 예산 비교의 선행 방법 |

질문별 답(조사 범위 안): A 기존 질환이 신규 질환 판단을 방해하는 문제를 '알고리즘으로' 해결·평가한 연구는 찾지 못함(행동 측정 연구는 있음). B 다중 질병 공통 증상: 피복(최소성)·noisy-OR(확률) — 둘 다 설명된 소견을 경쟁 질병 근거에서 약화. C 공통 대 구별 근거 구분: EXP-DO-01B coexistence_audit(잔여 분류)에 있음 — MedMap 자체 선행. D 설명 가능한 증상을 신규 질환 근거로 보존: 질병별 독립 평가(일반 CDSS)는 결과적으로 보존한다 — 새로운 방법이 아님. E 남은 한계: 보존하면 경고가 늘고, 줄이면 놓친다 — 같은 경고 예산에서 무엇을 먼저 보일지에 대한 근거 있는 기준이 없다. F MedMap 이 개선할 수 있는 곳: E 의 등급화와 정보 요청(무엇을 확인하면 구분되는가).

### B2. 기존 알고리즘 실패 원인(합성 논리 시험)
- 잔여 근거: 악화 가설이 있으면 공통 소견을 제외 → 공통 근거만 있는 신규 질환 검토 누락(사례 4·10·11·15·17), 필수 검토 유발 소견도 제외(12), 미확인 반박 검사가 있으면 HOLD 로 미룸(7·8). 결정이 가설 출처·유무에 의존(불변성 위반 {inv['M_RESID']['n_cases_decision_changes_with_chronic_hypothesis']}/17).
- 절약 피복: 만성 악화 특이 소견이 함께 있으면 최소 피복이 {{C_EXAC}} 하나 → 신규 질환 제외(17). 미확인만 있을 때 보류 대신 '신호 없음'(14).
- 질병별 독립·FLAT: 놓침 없음, 대신 공통 근거만 있는 경우와 구별 근거가 있는 경우를 구분하지 않음(경고 등급 없음). FLAT = 같은 규칙(구조적 동일).

### B3. 신규 연구 문제 정의
기존 질환이 있는 환자에서, **'기존 질환으로 설명 가능함'을 신규 질환의 반박으로 쓰지 않으면서**, 같은 경고 예산 안에서 신규 질환 검토를 근거 종류(구별·공통·필수·미확인)에 따라 배열할 수 있는가. 경쟁 가설(H00·H10·H01·H11·HU)은 최소성으로 하나를 고르지 않고 가능한 것을 모두 보존한다. 관측만으로 인과 귀속은 식별하지 않는다(가능 집합으로만 표현).

### B4. 후보 M_ADI(최소 구현 `exp_do05_step4/adi.py`)
- 원리: (1) 설명 가능성 ≠ 반박 (2) 근거 있는 구성원만 갖는 전 피복 가설 집합 (3) 원본 사건 단위 중복 제거, 독립은 선언 시에만 (4) 미확인 ≠ 음성 → 정보 요청 (5) 만성 맥락이 검토 결정을 바꾸지 않음(불변성) (6) 등급: 필수 > 구별(다원본) > 공통만 > 보류.
- 기존 방법과의 논리적 차이: 잔여 근거와 절약 피복은 만성 맥락을 '근거 제거'에 쓰고, M_ADI 는 '설명·등급'에만 쓴다. 질병별 독립과는 결정이 같고 등급·가설·정보 요청이 추가된다.
- 점수·확률·임계값·의료 가중치 없음(기호 지식 — 실제 의학 지식 아님).

### B5. 합성 반례 17종(기대 실행 전 고정, `cases.py`)
판정 원칙(REQUIRED 등)은 후보의 안전 원칙을 담고 있으므로 이 표는 '원칙을 지키는가'의 논리 시험이다. 임상적 옳음·진단 성능의 증거가 아니다.

| # | 사례 | 기준 | M_GEN | M_RESID | M_PCT | M_ADI | ADI 가설 |
|---|---|---|---|---|---|---|---|
{rows}

- 방법별: M_GEN {oc('M_GEN')} · M_FLAT {oc('M_FLAT')} · M_RESID {oc('M_RESID')} · M_PCT {oc('M_PCT')} · M_ADI {oc('M_ADI')}. 사전 고정 기대 불일치 {R['adi_expected_mismatch']}.
- 만성 가설만 바꿨을 때 결정이 바뀐 사례 수: {", ".join(f"{m} {v['n_cases_decision_changes_with_chronic_hypothesis']}" for m, v in inv.items())}.
- 경고: ADI 등급1 {tr['ADI_tier1_reviews']} · 등급2 {tr['ADI_tier2_reviews']} · 보류 {tr['ADI_hold']} / GEN 검토 {tr['GEN_reviews']} · RESID {tr['RESID_reviews']} · PCT {tr['PCT_reviews']}. ADI 등급1 대 RESID 차이: {st['ADI_tier1_minus_RESID']}(필수 검토 사례).
- 후보가 더 나쁜 조건: 사례 15(신규 질환 없는 공통 증상)는 사례 4 와 관측이 같아 구분 불가 → 등급 2 경고 발생. RESID 는 이 경고를 내지 않는다(대신 사례 4 를 놓친다). 관측으로 구분할 수 없는 상황의 비용이며 실제 데이터에서 등급 2 의 신규 질환 비율로만 판단 가능.

### B6. 구성요소 제거 시험
| 제거 | 결과가 바뀐 사례 수 | 판정 결과 |
|---|---|---|
{abl}

- 결정에 영향: 공통 근거 보존(제거 시 놓침 7), 반박 처리(제거 시 과잉 1), 불확실성 처리(제거 시 보류 사례가 '신호 없음'으로 1).
- 결정 영향 없음(표시만): 복합질환 가설(가설 집합만 변함), 중복 제거·의존성(다원본·독립 표시만), 경고 선택(등급만). → 이 구성요소들은 **추가 효과 없음**(결정 수준). 설명·예산 배열 효과는 실제 데이터 평가 전 미확인.

### B7. 신규성 평가
- 판정: **신규성 미확인.** 결정 수준에서 후보 = 질병별 독립 CDSS. 공통·구별 근거 구분은 EXP-DO-01B 에 이미 있고, 최소성 비채택·다중 가설은 피복 이론의 비최소 해와 같다. 새로 남는 것은 '불변성 + 등급 배열'의 조합뿐이며, 그 가치는 같은 경고 예산에서 실제 신규 질환을 더 일찍 보이는지로만 입증된다(미실행).
- 채택 보류. 알고리즘을 더 복잡하게 만들지 않는다.

### B8. 실제 성능 평가 계획(다음 사전 등록 대상, 이번에 실행 안 함)
- 코호트: 01A·03A-R1 COPD DEV(실측 후), 참조 = Ext-PE Type_of_PE(CTPA 받은 환자만 — 확인 편향: 결과를 전체 COPD 의 PE 발생률·임상 성능으로 확대하지 않음). TEST 는 별도 승인 후 1회.
- 입력: T0·T1 판단 시점 정보만, 실제 지식(K1)을 M_ADI 역할(구별·공통·반박·필수)로 대응하는 어댑터 필요 — 역할 대응표는 출처 있는 지식에서만(없으면 해당 소견 '역할 미정').
- 주 지표 후보: (1) PE 양성 중 등급 2(공통 근거만)에만 걸리는 비율 — RESID 가 놓치는 양성 (2) 같은 경고 수(등급1만 = RESID 수준 예산)에서 PE 양성 발견 수 (3) 같은 발견 수준에서 경고 수 (4) 만성 가설 변형에 대한 결정 안정성 (5) 미확인 정보 사례의 보류 비율. 환자 단위 부트스트랩.
- 하지 않는 주장: 의사 오진·진단 가림·진단 지연·치료 결과 개선(초기 의사 판단 기록 없음).
- 추가로 필요한 의료정보: 판단 시점 이전 의사 초기 가설(H2), 검사 전 확률, 흉막성 흉통·일측 하지 소견 상세, D-dimer 방법·배제 기준, COPD 악화 참조 진단.

### B9. 자료별 연구 가능 범위
| 구분 | 연구 |
|---|---|
| A 기존 자료로 가능 | 등급별 PE 양성 비율·같은 예산 비교(Ext-PE 참조, 확인 편향 명시), 만성 가설 변형 안정성, Ly 외 2023 방식의 'COPD 언급 → PE 검사 오더' 관찰 재현(MIMIC poe·ED 주호소 — 별도 등록) |
| B 추가 추출 필요 | hosp.poe 검사 오더 시각, 혈액가스 검체 종류, 트로포닌 종류 |
| C 별도 데이터 | 의사 초기 가설·감별 시각(공개 자료 확인 안 됨, ER-REASON 은 연도만) |
| D 전문가 판정 | COPD 악화 여부 참조, 공통 소견의 기여 판정 |
| E 현재 검증 불가 | 실제 오진·가림·지연 감소 |
"""
(H / "REPORT_STEP3_STEP4.md").write_text(txt, encoding="utf-8")
print("REPORT_STEP3_STEP4.md", len(txt))
