"""STEP 3-B 실데이터 보고서 — 공개 가림 집계(outputs/public_v5_<RUN>.json)만 읽는다(봉인 결과 미열람)."""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
RUN = "RUN_V5_STEP3B_20261128"
d = json.loads((H / f"outputs/public_v5_{RUN}.json").read_text(encoding="utf-8"))
G = d["groups"]
def v(k):
    x = G.get(k, {})
    return None if "MASKED_GROUP" in x else x
def lab(k):
    x = G.get(k, {})
    return sorted({c.split(":")[-1] for c in (x["MASKED_GROUP"] if "MASKED_GROUP" in x else x)})
def av(tp, it):
    x = v(f"avail|{tp}:{it}")
    return ", ".join(f"{c.split(':')[-1]} {n}" for c, n in sorted(x.items(), key=lambda t: -t[1])) if x else "가림(1~9명 칸 포함) — 나온 상태: " + ", ".join(lab(f"avail|{tp}:{it}"))
N = sum(v("avail|T1:PRETEST_PROBABILITY").values())
items = [("COPD 과거 진단", "COPD_DX"), ("의사 초기 COPD 악화 가설(H2)", "PHYSICIAN_COPD_EXAC_HYPOTHESIS"), ("호흡곤란(주호소)", "CC_DYSPNEA"), ("흉통(주호소)", "CC_CHEST_PAIN"),
         ("흉막성 흉통", "PLEURITIC_CHEST_PAIN"), ("객혈", "CC_HEMOPTYSIS"), ("하지 통증·부종(일측성 미상)", "CC_LEG_PAIN_OR_SWELLING"), ("이전 VTE", "HX_VTE"),
         ("악성종양(활성 미상)", "HX_MALIGNANCY"), ("최근 수술·부동", "HX_SURGERY_IMMOBILIZATION"), ("심박수", "HR"), ("호흡수", "RR"), ("SpO2", "SPO2"), ("수축기 혈압", "SBP"),
         ("이완기 혈압", "DBP"), ("D-dimer", "DDIMER"), ("검사 전 임상 확률", "PRETEST_PROBABILITY"), ("BNP", "BNP"), ("NT-proBNP", "NTPROBNP"), ("트로포닌", "TROPONIN"),
         ("CRP", "CRP"), ("SaO2(동맥혈 가스)", "SAO2"), ("체온", "TEMP"), ("크레아티닌", "CREATININE"), ("eGFR", "EGFR")]
tbl = "\n".join(f"| {a} | {av('T0', b)} | {av('T1', b)} |" for a, b in items)
f = {k: v(f"{k}|{k}") for k in ("F0", "F3", "F5_B3_FLAT", "F6", "F7", "F9")}
mem = d["memory"]
txt = f"""# STEP 3-B 실제 환자 데이터 검증 결과(EXP-DO-04-R1 v5, {RUN}, 2026-11-28)

공개 가림 집계만으로 작성(1~9명 칸이 있는 묶음·연결 묶음·T0/T1 차분 1~9 묶음 전체 가림). 봉인 결과는 에이전트가 읽지 않음. 자체 검증이며 독립 검증 아님.

## 1. 실행 여부
**실행함·성공.** rc=0, SEALED_WRITTEN, 2026-11-28 17:58 → 18:38. 중요 불일치 중단 {d['stopped']}. 최대 RSS {mem['max_rss_kib']//1024} MB, 단계 시간(초): {", ".join(f"{k} {s['sec']:.0f}" for k, s in mem['stages'].items())}.

## 2. 접근 데이터 범위
기존 01A·03A-R1 COPD DEV 코호트 {N}명 × T0·T1. MIMIC-IV 3.1 hosp(d_labitems·labevents·admissions·diagnoses_icd), MIMIC-IV-ED 2.2(edstays·triage·vitalsign), 코호트·T1 산정용 Ext-PE DEV·Note 2.2 radiology 시각(01A 로더). Ext-PE TEST·MC-MED·봉인 holdout 미접근. 참조 라벨·판독문은 추론 입력 아님, 성능 평가 없음.

## 3. 실행 조건
관문 통과 근거: 사용자 내부 승인(지시 기재), 데이터 이용 조건 사용자 확인, C06 = 법령 정의 기반 연구자 판단(IRB 승인·면제 아님, 소속 기관 규정 미확인 — 기관 의무가 있으면 별도로 남음), C12 = 실행기 출력 봉인 폴더 격리(/proc/self/fd 검증).
공개 1차 출력에서 묶음 간 역산 경로 23개 발견 → 공개 스크립트 수정·재생성(1차 파일은 비공개 보존).

## 4·5. 의료정보 가용성(환자 수, 판단 시점별)
| 항목 | T0 | T1 |
|---|---|---|
{tbl}

해석(코드 근거):
- SOURCE_UNCHECKED = 구조화 원천 위치 없음 또는 검색 미구현(의사 가설·검사 전 확률·수술/부동). 실제 '없음'이 아님.
- SOURCE_ABSENT = 정의된 검색 범위를 다 읽었는데 행 없음. 흉막성 흉통은 ED 주호소 문구에서 {N}명 모두 없음. BNP(이름이 정확히 'bnp')는 {N}명 모두 없음(NT-proBNP 행은 별도로 있음).
- EXTRACTION_MISSING = 판단 시점 이전 원천 행은 있으나 추출 안 됨. 추출기는 현재 방문 창(ED 도착~T1)만 추출(eGFR 제외)하므로, 이 상태의 다수는 **이전 방문 결과만 있는 경우**로 보인다(분류기가 '설계상 제외'와 '추출 실패'를 구분하지 않음 — 다음 실행 전 수정 대상).
- eGFR: {N}명 모두 METADATA_MISSING, L4 0 — 임계값 literal 도 모두 미확인이므로 단위 문자열 불일치(사양 UCUM 대 실제 valueuom)로 추정(사유 문자열은 봉인 결과에만 있음 — 확인 필요).
- D-dimer·트로포닌·CRP·SaO2·체온·크레아티닌은 1~9명 칸 때문에 수치 비공개. D-dimer 는 두 시점 모두 나온 상태에 AVAILABLE 이 없다 = **어떤 환자에서도 해석 가능한 D-dimer 없음**(방법·FEU/DDU 기준 체계·배제 기준 필드 없음, 시각 불확실 추가 사유 존재). 트로포닌도 AVAILABLE 없음.
- 주호소 문맥 판정: 호흡곤란 {v('ctx|CC_DYSPNEA')}, 흉통 {v('ctx|CC_CHEST_PAIN')} — 부정·과거·의심 표현 없음(문맥 수정은 실제 주호소에 영향 없음).

## 6. 기존 대 확장 지식(F3, B1 대 B3)
{f['F3']} — **구조적 차이**: 확장 지식에만 있는 모듈(CKD·당뇨) 결정 키가 추가돼 모든 사례가 TYPE1·2·4 로 셈해진다. COPD·PE 모듈만의 판단 변화는 이 집계로 알 수 없음(다음 실행에서 공유 모듈만 비교 필요). 흉통(주호소) 양성 53명은 이를 쓰는 활성 규칙이 없어 RULE_MISSING, NT-proBNP 도 사용하는 활성 규칙 없음(L5a 0).
추출기 01a 대 v3(F0): {f['F0']} — 실제 자료에서 새 추출기가 판단·발화를 바꾼 사례 없음.

## 7. 독립 대 통합(F5)
B3 대 FLAT: {f['F5_B3_FLAT']} — 차이 없음. B2(질병별 독립) 대 B3: 1~9명 칸으로 비공개, 나온 유형 {lab('F5_B2_B3|F5_B2_B3')} = 일부 사례에서 근거·설명(TYPE5)만 다름, 판단 차이 유형 없음. 연구자 악화 가설 H0 대 H1(F9): {f['F9']} — 행동·발화만 바뀌고 판단(TYPE1)은 그대로.

## 8. 전체 대 부분·증분
B4 대 B3 {f['F6']}, B5 대 B3 {f['F7']}, 전체 기준선 복귀 {v('fallback|fallback')}. 실제 자료에서 의미 불일치 0.

## 9. STEP 4 가능성
1 COPD·PE 구별 정보: 매우 제한. 흉막성 흉통 0, 의사 가설·검사 전 확률 구조화 원천 없음, D-dimer 해석 가능 0, 객혈·하지 소견은 1~9명 수준. 이전 VTE(27)·악성종양 코드(60, 활성 미상)·활력징후·NT-proBNP(T1 추출 87)는 있음.
2 악화 대 공존 구분: 불가(악화 참조·의사 가설 없음).
3 지식 확장 효과: 미확인(F3 구조적 차이 제거 후 재비교 필요).
4 독립 대 통합: 판단 차이 없음(설명만 일부 차이), FLAT 과 동일.
5 신규 질환 탐지 성능 평가: 참조는 있으나 이 DEV 코호트의 PE 양성은 10명(01B 공개 집계) — 성능 추정에 너무 작음.
6 의사 초기 가설: 확인 불가.
7 가능한 연구: 신규 질환 탐지 보조(제한적). 의사 오진 감소 연구는 불가.
8 같은 경고 수 비교: 설계는 가능, DEV 양성 10명으로는 검정력 부족 — Ext-PE TEST 1회 사용 승인 또는 더 큰 코호트 필요.
9 추가 정보 선택 후보: NT-proBNP·활력징후·이전 VTE 는 실제 값 있음. D-dimer 는 존재하나 해석 메타데이터 없음.
10 가장 먼저 해결할 병목: D-dimer 해석 메타데이터(기준 체계·배제 기준)와 검사 전 확률 부재, 그다음 eGFR 단위 대응·흉통/NT-proBNP 규칙 공백·가용성 분류기의 이전 방문 구분.

## 10. 남은 문제
- 가용성 분류: 이전 방문 결과만 있는 경우를 EXTRACTION_MISSING 과 구분하는 상태 필요.
- F3 비교에서 확장 전용 모듈 제외.
- eGFR 단위 불일치 원인 확인(봉인 결과의 사유 집계를 공개 가능한 형태로 추가).
- 기관 IRB 규정 미확인(사용자 책임으로 남음).
## 11. 사용자 할 일
없음(이번 실행 기준). 다음 실행(분류기·F3 수정 후 재실행)과 Ext-PE TEST 사용 여부는 별도 결정.
"""
(H / "REPORT_STEP3B_REAL.md").write_text(txt, encoding="utf-8")
print("written", len(txt), "N", N)
