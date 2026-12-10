"""EXP-DO-06 보고서 생성 — 공개 가림 집계만 읽는다(봉인 결과 미열람)."""
import json
from pathlib import Path

H = Path(__file__).resolve().parent
A = json.loads((H / "outputs/audit_public_RUN_06_AUDIT_20261128d.json").read_text(encoding="utf-8"))
A1 = json.loads((H / "outputs/audit_public_RUN_06_AUDIT_20261128c_LABEL_COLLISION_DO_NOT_SHARE.json").read_text(encoding="utf-8"))
R = json.loads((H / "outputs/run06_public_RUN_06_REANALYSIS_20261128.json").read_text(encoding="utf-8"))["groups"]
N = A["n_cases"]


def lab(itemid):
    k = next(k for k in A["labs"] if k.startswith(f"itemid {itemid} |"))
    v = A["labs"][k]
    return f"{k.split(' | ', 1)[1]}: 창 안 {v['patients_window']}명·{v['rows_window']}행, 단위 {v['uom']}, 값 형식 {v['value_form_window']}, 참고범위 {v['ref_upper_present_window']}행, 창 안 2회 이상 {v['patients_ge2_window']}명"


def pts(itemid):
    return A["labs"][next(k for k in A["labs"] if k.startswith(f"itemid {itemid} |"))]["patients_window"]


def g(key):
    v = R.get(key, {})
    return "가림(1~9명 칸)" if "MASKED_GROUP" in v else ", ".join(f"{k.split(':')[-1]} {n}" for k, n in sorted(v.items(), key=lambda t: -t[1]))


def gv(key):
    return R.get(key, {})


W = A["wells_geneva"]
T = A["time_audit"]
F = A["cohort_flow"]
spec = A1["specimen_type_values"]
ti = A["t1_interpretation"]
eg = {k: v for k, v in ti.items() if k.startswith("egfr")}
txt = f"""# EXP-DO-06 실제 의료정보 활용률 개선 — 보고서(2026-11-28)

자체 검증이며 독립 검증 아님. COPD DEV {N}명 × T0·T1. 봉인 결과는 에이전트가 읽지 않았고 아래 수치는 모두 공개 가림 집계(1~9 칸이 있는 묶음 전체·연결 묶음·T0/T1 차분·조건 간 차분 가림)에서 생성. 참조 라벨 기반 성능·최적화 없음. Ext-PE TEST·봉인 holdout 미사용. 커밋 없음.

## 0. 실행 기록(실패 포함)
| 실행 | 결과 | 원인·처리 |
|---|---|---|
| 감사 a | FAILED(import, 데이터 접근 전) | python -I 가 스크립트 폴더를 경로에 넣지 않음 → 경로 추가 + 시험 |
| 감사 b | FAILED:ModuleNotFoundError(관문 뒤, 데이터 적재 전) | 경로 설정(CtxV4) 순서 → 순서 수정 + 시험 |
| 감사 c | 성공 | **검사명|검체로 묶어 같은 이름 itemid 덮어쓰기** → 검사 사전 항목은 폐기(공개 금지 보존). 해석 사유·Wells/Geneva·시점·검체 값은 영향 없음. Ext-PE TEST 행 수 집계가 섞여 있어 공개 제외 |
| 감사 d | 봉인 저장 후 FAILED:KeyError | 반환문 주석이 다음 항목을 삼킴 → 수정 + 시험, 봉인 결과에서 공개본만 재생성 |
| 재분석 | 성공(R1·R3) | B4·B5 = B3 {gv('R1|F6|F6')} / {gv('R1|F7|F7')}, 복귀 {gv('R1|fallback|fallback')} |
- 승인: EXP-DO-06 승인 파일은 사용자가 작성(에이전트 작성 시도는 보호 분류기가 차단 — 우회하지 않음). 이후 에이전트는 계산 항목(고정본·사전 등록 해시)만 갱신. 사전 등록 단계 2 는 재분석 결과 전 고정.

## 1. 핵심 결과
| # | 질문 | 판정 | 결과 |
|---|---|---|---|
| 1 | D-dimer 해석 실패 이유 | 실제 확인 완료 | 결과 단위는 FEU 표기(14행)·체계 표기 없음(19행)이 같은 itemid 에 섞임, 참고범위는 모든 행에 있으나 참고범위의 체계 미기재(BASIS_MISMATCH:FEU/None·None/None), 검사 방법 필드 없음, 검사 전 확률 178명 모두 없음 |
| 2 | 단위·방법 추가 확인 | 부분 확인 | 단위 문자열·참고범위 유무·값 형식 확인. 검사 방법·제조사는 원천에 없음 — 기관 검사 사전 필요 |
| 3 | 안전하게 쓸 수 있는 D-dimer 정보 | 부분 확인 | 1단계(시행) 2단계(값) 3단계(단위 문자열)까지. 4단계(종류: FEU 표기 행만) 일부. 5단계(검사실 참고범위 대비)는 서술 정보로만 가능하고 배제 판단 아님. 6·7단계 불가 |
| 4 | Wells·Geneva 구성 | 실제 확인 완료 | 범주 결정 가능 Wells {W.get('wells_category:UNDETERMINED')}명 모두 UNDETERMINED, Geneva {W.get('geneva_category:UNDETERMINED')}명 모두 UNDETERMINED. 확보: 심박수({N - W.get('component:HR_GT_100:UNKNOWN', 0)}명), 나이 >65(PRESENT {W.get('component:AGE_GT_65:PRESENT')}), 이전 VTE 코드(PRESENT {W.get('component:PRIOR_VTE:PRESENT')}, 나머지 UNKNOWN — 코드 부재 ≠ 병력 없음). 항상 UNKNOWN: 활성 암·수술/부동·일측 하지 통증·DVT 징후·'PE 가 가장 가능' |
| 5 | 트로포닌 | 부분 확인·미해결 | {lab('51003')}. 고감도 표지 없음 → 종류만 'Troponin T'. 수치 없는 행이 많음(값이 자유 텍스트에 있을 가능성 — 확인 필요). 기준 해석 규칙 미적용 유지 |
| 6 | eGFR 단위 오류였나 | 실제 확인 완료 — 아니오 | {lab('50920')}. **구조화 값 자체가 비어 있음**(단위 문제 아님). T1 해석 사유: {", ".join(f"{k.split('|')[0]} {k.split('|',1)[1]} {v}" for k, v in list(eg.items())[:1])} 등 9개 literal 모두 같은 사유. 크레아티닌은 {lab('50912')} → 검증된 식(CKD-EPI 2021)으로 계산하려면 성별·정확한 나이 필요(patients 표 — 승인 범위 MIMIC-IV hosp 안, 이번 미적재) |
| 7 | 흉통·NT-proBNP 규칙 | 판단 보류 | 흉통(주호소) {gv('R1|avail|T1:CC_CHEST_PAIN').get('T1:CC_CHEST_PAIN:RULE_MISSING')}명·NT-proBNP T1 해석 가능 {gv('R1|avail|T1:NTPROBNP').get('T1:NTPROBNP:RULE_MISSING')}명이나 이를 쓰는 활성 규칙 없음. NT-proBNP 는 심부전 진단·PE 위험도 평가(발생 근거 아님) 역할 — 지침 원문 확인 전 규칙 추가 안 함 |
| 8 | 추가 활용 가능 정보 | 부분 확인 | 크레아티닌 {pts('50912')}명·헤모글로빈 {pts('51222')}명·혈소판 {pts('51265')}명(수치·참고범위 있음, 규칙 없음), 혈액가스 pO2 {pts('50821')}명(검체 VEN. {spec.get('VEN.')} / ART. {spec.get('ART.')} / MIX. {spec.get('MIX.')}행 — 동맥 소수). 항응고제(prescriptions·emar)·patients 는 승인 범위 안이나 미조사 |
| 9 | 활용률 변화 | 실제 확인 완료 | 분류 수정(R1)으로 '추출 실패'였던 이전 방문 전용 결과가 EXCLUDED_BY_DESIGN 으로 분리(NT-proBNP {gv('R1|avail|T1:NTPROBNP').get('T1:NTPROBNP:EXCLUDED_BY_DESIGN')}, D-dimer {gv('R1|avail|T1:DDIMER').get('T1:DDIMER:EXCLUDED_BY_DESIGN')}명). 실제 해석 가능 정보 수는 늘지 않음. HR·RR 단위 대응(R3)은 Rome literal 해석 불가 원인(178명 모두 UNIT_MISMATCH)을 없앴으나 판단·발화 변화 없음 |
| 10 | 같은 모듈에서 기존 대 신규 지식 | 실제 확인 완료 | F3a(공통 모듈만): {gv('R1|F3a_base_vs_K1shared|F3a_base_vs_K1shared')} — 발화 규칙만 다르고 판단·처분·행동 변화 0. F3b(신규 모듈이 공통 모듈에 미치는 영향): {gv('R1|F3b_K1shared_vs_K1|F3b_K1shared_vs_K1')}. F3c(신규 모듈 자체): CKD·당뇨 모두 UNKNOWN {gv('R1|F3c_new_module_status|T1:ckd04a').get('T1:ckd04a:UNKNOWN')}명. → STEP 3-B 의 'TYPE1 100%' 는 전부 구조적 착시 |
| 11 | 추출기 대 지식 개선 영향 | 실제 확인 완료 | 둘 다 판단 변화 0(F0 {gv('R1|F0_shared|F0_shared')}, F3a 판단 차이 0, R3 = R1) |
| 12 | 근거 제거 시험 | 실제 확인 완료(수정) | 원본+하위 파생 제거 후 재해석: 호흡곤란 {g('R1|l5_removal|CC_DYSPNEA')}, COPD 진단 {g('R1|l5_removal|COPD_DX')}, 심박수 {g('R1|l5_removal|HR')}. 이전 L5e('같은 결론의 다른 규칙')는 제거 시험이 아니었음 — 폐기 |
| 13 | 주문 이전 판단 시점 | 부분 확인 | radiology charttime = 노트 기록 시각(MIMIC 문서). poe 영상 주문이 T1 이전에 있는 환자 {T.get('first_radiology_order_before_T1')}명(T1 까지 <60분 {T.get('T1_minus_first_order_min:<60')}·60–180분 {T.get('T1_minus_first_order_min:60-180')}·≥180분 {T.get('T1_minus_first_order_min:>=180')}), 창 안 주문 없음 {T.get('no_radiology_order_in_window')}명. → **T1 은 주문 이후 시점**. 첫 영상 주문 시각으로 주문 전 시점을 만들 수 있으나 CTPA 주문인지 구분 필요(poe_detail) |
| 14 | COPD·PE 구별 정보 충분? | 원천 자료 부족 | 흉막성 흉통 0, 의사 가설·검사 전 확률 구조화 원천 없음, D-dimer 해석 불가, 일측 하지 소견 없음. PE 판단 상태 분포는 소수 칸 때문에 비공개, COPD 는 {gv('R1|pe_copd_status|T1:copd')} |
| 15 | 개발 코호트 확대 | 추가 자료 필요(계획) | 01A 흐름: 이전 COPD 엄격 조건 ED 방문 {F.get('dev_ed_visits_prior_copd_strict')}, 그중 방문 안 CTPA 없음 {F.get('visit_status:no_ctpa_in_visit')}, 24시간 넘은 CTPA {F.get('visit_status:excluded_first_ctpa_after_24h')}, PE 양성 방문 {F.get('visit_status:PE_POS')}·음성 {F.get('visit_status:PE_NEG')}. Ext-PE DEV 전체 판독 유형: acute {F.get('type_of_pe:acute')}·subsegmental {F.get('type_of_pe:subsegmental')}·chronic {F.get('type_of_pe:chronic')}·equivocal {F.get('type_of_pe:equivocal')}·negative {F.get('type_of_pe:negative')}(판독 단위, 환자 단위 아님) |
| 16 | 다음 핵심 검증 | — | §3 |

## 2. 의료정보별 실패 단계(R1, T1, 분모 {N}명)
| 정보 | 상태 분포 | 주 실패 단계 |
|---|---|---|
| 의사 초기 가설 | {g('R1|avail|T1:PHYSICIAN_COPD_EXAC_HYPOTHESIS')} | L0 원천 구조 없음 |
| 검사 전 임상 확률 | {g('R1|avail|T1:PRETEST_PROBABILITY')} | L0 |
| 최근 수술·부동 | {g('R1|avail|T1:HX_SURGERY_IMMOBILIZATION')} | L1 추출 미구현 |
| 흉막성 흉통 | {g('R1|avail|T1:PLEURITIC_CHEST_PAIN')} | L0(주호소에 없음) |
| 흉통 | {g('R1|avail|T1:CC_CHEST_PAIN')} | L4 규칙 없음 |
| 호흡곤란 | {g('R1|avail|T1:CC_DYSPNEA')} | 사용됨(판단 영향 없음 — 제거 시험) |
| 이전 VTE | {g('R1|avail|T1:HX_VTE')} | 사용됨 |
| 악성종양 | {g('R1|avail|T1:HX_MALIGNANCY')} | 활성 여부 미상 |
| D-dimer | {g('R1|avail|T1:DDIMER')} | L3 메타데이터(체계·방법·배제 기준) + 검사 전 확률 |
| NT-proBNP | {g('R1|avail|T1:NTPROBNP')} | L4 규칙 없음 |
| BNP | {g('R1|avail|T1:BNP')} | L0 |
| eGFR | {g('R1|avail|T1:EGFR')} | L1 값 없음(구조화 값 공란) — 상태 이름 METADATA_MISSING 은 부정확, 다음 분류기 수정 대상 |
| 트로포닌·CRP·SaO2·체온·크레아티닌·활력징후 | 가림 | 소수 칸 |

## 3. 다음 연구에서 검증할 것(우선순위)
1. 시점: CTPA 주문 시각(poe+poe_detail)으로 주문 전 판단 시점을 별도 등록 — 지금 T1 결과는 검사 전 판단 성능으로 해석 불가.
2. 입력: eGFR(크레아티닌+성별+나이, CKD-EPI 2021) 계산 추가, eGFR 분류 상태 수정, 트로포닌·eGFR 자유 텍스트 값 여부 확인(로컬 집계).
3. 코호트: COPD 한정을 유지하면 PE 양성 10명 — 같은 경고 예산 비교에 부족. 대안(별도 등록): DEV 의 CTPA 시행 환자 전체를 만성질환 유무로 층화, 또는 심부전 코호트(Ly 외 2023 과 같은 가림 구조). 선정 기준은 성능을 보기 전에 고정.
4. 알고리즘: STEP 4 M_ADI 는 여전히 독립 CDSS 대비 우위 없음. 기준선(독립 CDSS·FLAT·Wells/Geneva 경로·정보이득)과 같은 입력으로만 비교. 입력 부족을 알고리즘 복잡도로 메우지 않음.
"""
(H / "REPORT_06.md").write_text(txt, encoding="utf-8")
print("written", len(txt))
