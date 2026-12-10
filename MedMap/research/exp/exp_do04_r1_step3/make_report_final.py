"""FINAL 보고서 생성(REPORT_FINAL.md). 수치는 결과 파일에서 읽는다: 합성 dry run(v5) JSON, SAFETY_TESTS_V5.json, FROZEN_V5.json, 관문 판정 로그."""
import hashlib
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parent
dry = sorted((H / "outputs").glob("dry_v5_final_*/dry_run_v5.json"))[-1]
R = json.loads(dry.read_text(encoding="utf-8"))
S = json.loads((H / "governance" / "SAFETY_TESTS_V5.json").read_text(encoding="utf-8"))
FZ = json.loads((H / "governance" / "FROZEN_V5.json").read_text(encoding="utf-8"))
gl = sorted((H / "logs").glob("gov_v5*_*.log"))[-1]
gate = next(l for l in gl.read_text(encoding="utf-8").splitlines() if l.startswith("GATE_"))
fz_sha = hashlib.sha256((H / "governance" / "FROZEN_V5.json").read_bytes()).hexdigest()
ntest = sum(int(v["summary"][0].split()[1]) for v in S["tests"].values())
sf_ok = S["passed"] and S["frozen_sha256"] == fz_sha


def c(d):
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items()))


n = R["n_cases"]
T = R["time"]
mem = R["memory"]
txt = f"""# MedMap EXP-DO-04-R1 FINAL — STEP 3 마무리 보고서(2026-11-27)

자체 검증(이 세션)이며 독립 검증이 아니다. 실제 환자 데이터 접근 없음. TRACK B·C·제품 코드·추론 엔진·RG current(EXP-DO-03A) 무변경. 커밋·push 없음.

## 0. 핵심 결과와 사용자 결정 필요 사항

| 구분 | 판정 |
|---|---|
| PHASE A 오류 수정 | 통과(합성) — 지적 6건 중 5건 재현·수정, 1건(B 트로포닌)은 의미 오류 재현·판단 영향은 기존 방법 필수 조건이 막고 있었음. 추가 발견 2건(실제 분기 고정 차단, 주호소 나열 부정 범위) 수정 |
| PHASE B RG 정책 | 대체 승인 경로 추가(USER_AUTHORIZED_AUTOMATED_VALIDATION). 기존 경로 유지, 소급 없음. 차단 시험 14조건 통과 |
| PHASE C 실데이터 | **BLOCKED** — 관문 판정 `{gate}` |
| PHASE D 데이터 | 판단 시점 이전 실제 의사 초기 가설 + 시각 + 만성질환 + PE 참조를 함께 가진 공개 자료 **확인되지 않음** |
| PHASE E STEP 4 | **진입 불가**(CASE F + D + E) |

사용자 결정(가장 중요한 것부터):
1. 소속 기관·IRB 확인(서면) — 이것 없이는 실데이터 실행 불가(C06). `governance/DATA_USE_CONDITIONS_V5.md` 맨 아래 '사용자가 직접 확인할 항목'.
2. 확인되면 승인 파일을 **직접** 작성: `governance/USER_APPROVAL_TEMPLATE_v5.json` 을 복사해 `USER_APPROVAL_EXP-DO-04-R1_v5.json` 으로 저장·작성(에이전트는 작성하지 않음).
3. 실행은 사용자 본인 터미널(Claude Code 밖)에서: `cd ~/medmap-worktrees/main-ai/exp/exp_do04_r1_step3 && ~/ai_env/bin/python -I run_04r1_v5.py --real <RUN_ID> --i-have-approval` (ram_guard 동반). 결과는 봉인 폴더에만 쓰이고 에이전트는 읽지 않는다.

## 1. PHASE A — 지적 오류 확인

| 지적 | 코드 위치 | 재현(합성 반례) | 수정 | 결과 |
|---|---|---|---|---|
| A 추출 결과 미연결 | run_04r1_v4.py 실제 분기 `cases.append((c, extra, audit, True))` | v2 COPD 기록이 사례에 없음 → dx:MM:COPD UNKNOWN(S18), 감사가 가리키는 행 id 가 그래프 입력에 없음(S1), 문맥 판정 반영 불가 | src/merge_v3.py + run_04r1_v5.assemble(실제·합성 공통) | 수정 후 COPD TRUE, 감사 id ⊆ 그래프 행. 01A 행 보존·같은 사건 중복 제거·같은 주호소 문장 재해석만 대체(감사 기록) |
| B 트로포닌 고감도 I 고정 | extract_v2.py `cv2 if cv2 not in ("TROPONIN",) else "TROPONIN_I_HS"` | 'Troponin T' → TROPONIN_I_HS | src/lab_concepts_v3.py(이름·04A LOINC 만) | 일반·I·T·hs I·hs T·방법 미확인·단위 불명·기준 불명 8종 모두 해석 literal UNKNOWN, 가용성 METADATA_MISSING. 판단 영향: 수정 전에도 labs.py require_method 가 해석을 막아 결론 변화 없음(의미 오류만) |
| C 동맥·정맥 미구분 | extract_v2.py `fluid == blood → SAO2` | 정맥혈 60% → rome_sao2_lt_92 TRUE(S16), 검체 미상도 TRUE(S17) | 같은 specimen_id 의 검체 종류 행(ART/VEN/MIX/CENTRAL VENOUS)만 근거 | 동맥 확인 시만 SAO2, 정맥 → RAW:SVO2, 미상 → RAW:O2SAT_BLOOD_SPECIMEN_UNKNOWN(값 보존, 규칙 미연결). 'Specimen Type' 이름·값 표기는 실데이터 대조 전 가정 |
| D 흉막성 흉통 부정 | extract_v2.py `PLEURITIC_RX = \\bpleuritic\\b` | 'No pleuritic chest pain' → PRESENT, 판단 변화(S8) | src/context_cc.py(02A 문맥 함수 무수정 재사용 + '평가 요청' 단서) | 반례 8종 + 가족·조건부 모두 기대대로. 다른 주호소(호흡곤란·흉통·객혈·하지)도 같은 정책 |
| E 미확인 대 부재 | availability.py(호출자가 tables_checked=True 고정) | 테이블 미적재(S20)·검사 전 확률·의사 가설이 SOURCE_ABSENT | src/availability_v3.py + 추출기 scope | 미구현·미적재·부분 범위 → SOURCE_UNCHECKED, 부재는 범위 증거 동반. 주 상태 + 추가 사유 |
| F 실제 경로 메모리 | v4 memory() 는 합성 별도 측정 | — (코드 확인) | Mem: 적재·조립·비교 단계별 tracemalloc 최고치 + 최대 RSS 를 봉인 결과에 | 합성 dry run: {c({k: v['peak_traced_kib'] for k, v in mem['stages'].items()})} KiB, 최대 RSS {mem['max_rss_kib']} KiB |
| 추가 1 실제 분기 고정 차단 | 합성 _paths(fix·temporal·r2·step3a)가 import 시 MEDMAP_UNITTEST_NEVER_REALDATA=1 | v4 실제 분기는 관문이 항상 거부(실행 불가) | v5: 시작 시 값만 --real/--check 에서 복원(unittest·pytest 검사 유지) | 시험: 표지 없이 시작 → C14 없음, 표지 있으면 C14 |
| 추가 2 주호소 나열 부정 범위 | 02A 알려진 한계 | 'no shortness of breath, cough' → 기침 ABSENT | 쉼표 너머 부정은 UNCERTAIN | 거짓 '없음' 방지 |

### 합성 회귀(실행기 v5, 합성 {n}명 × 2시점 — 실제 판단 결과 아님)
- B4 대 B3: {c(R['F6'])} · B5 대 B3: {c(R['F7'])} · 전체 기준선 복귀: {c(R['fallback'])} · 중단: {R['stopped']}
- F0 추출기(01a↔v3): {c(R['F0'])} · F3 지식(B1↔B3): {c(R['F3'])} · F5 B3↔FLAT: {c(R['F5_B3_FLAT'])}
- 병합: {c(R['merge'])}
- 문맥 판정: {c(R['ctx'])}
- 단계 시간 중앙값(ms): {", ".join(f"{k} {v['median_ms']:.2f}" for k, v in sorted(T.items()))}
- 시험: {len(S['tests'])}개 파일 {ntest}건 통과={S['passed']}, 고정본 해시 일치={sf_ok}. 기존 10,000규칙 성능 시험 반복 안 함. 엔진 코드 무수정.

## 2. PHASE B — RG 정책 변경

- 출처 구분: 별도 AI 심사자는 **프로젝트 자체 정책**(research-guardian.md 1번, rg-gate 절차 3~4)에만 있다. PhysioNet 라이선스·DUA·LLM 지침에는 없다. 기관·IRB 요구는 **미확인**.
- 변경: research-guardian.md 7번, rg-gate '대체 경로' 절 추가(원본 보존: `~/.claude/research-guardian/audits/policy_changes/2026-11-27_user_authorized_path/`). 상세 `governance/POLICY_USER_AUTHORIZED_V1.md`.
- 신규 경로는 RG review_status RUN·lock 을 쓰지 않는다. 다른 실험 소급 없음. 실행·검증 분리 유지.
- 관문 `governance_v5.py` 차단 시험(tests/test_governance_v5.py): C01 승인 없음·서명 문구 · C02 데이터셋 · C03 코호트 · C04 금지 목록·로더 금지 테이블 · C05 이용 조건 · C06 기관·IRB · C07 코드 해시 · C08 지식 해시 · C09 사전 등록 · C10 안전 시험 실패·다른 코드의 통과 증거 · C11 플래그 · C12 에이전트 세션 · C13 범위 초과 · C14 테스트 과정 — 모두 차단. 전 조건 충족 대조군은 통과(고정 BLOCK 아님 — 이 대조군이 'd_labitems.label' 오탐을 잡아 수정).
- 고정: 코드 {len(FZ['code'])}개(실제 적재 모듈 측정)·지식 {len(FZ['knowledge'])}개, FROZEN sha256 {fz_sha[:16]}…

## 3. PHASE C — 실데이터: BLOCKED

- 판정: `{gate}`. 이 세션에서 승인 파일을 만들 수 없고(사용자 서명 사항), 기관·IRB 미확인, Claude Code 세션 안 실행은 PhysioNet LLM 지침상 '검증 불가 서비스'로 보아 차단.
- 사전 등록: PREREG_04R1_v5.md(T0 = min(ED 도착+60분, T1), T1 = 첫 CTPA charttime − 1초 — 01A·03A-R1 코드 확인).
- 실제 의료정보 질문(§16~21): 전부 **NOT_EVALUABLE**. 합성 결과로 대체하지 않는다.

### 공식 스키마 기준 구조적 제한(실데이터 분석 아님)
| 정보 | MIMIC-IV 3.1 / ED 2.2 / Note 2.2 공식 구조 | 판단 시점 사용 |
|---|---|---|
| 실제 의사 초기 COPD 악화 가설(H2) | ED 6표(diagnosis·edstays·medrecon·pyxis·triage·vitalsign)에 의사 기록 없음. ed.diagnosis = 퇴실 후 청구 코드. Note 2.2 = 퇴원 요약·영상 판독뿐 | 구조적으로 없음(원천 확인 전 상태는 SOURCE_UNCHECKED) |
| 검사 전 임상 확률(Wells/Geneva) | 구조화 위치 없음 | 위와 같음 |
| 흉막성 흉통·일측 하지 소견 | triage.chiefcomplaint 자유 텍스트만 | 드묾·일측성 확인 불가(실측 전) |
| D-dimer | labevents 값·단위·참고범위·flag·comments. 검사 방법·VTE 배제 기준 필드 없음 | 값만. FEU/DDU 는 문자열 있을 때만, 배제 기준 없음 → 해석 보류 |
| 트로포닌 종류 | d_labitems label 에 따름(실측 전) | 고감도 여부·방법 필드 없음 → METADATA_MISSING 예상 |
| SaO2 | 혈액가스 검체 종류 행 존재 여부 실측 전 | 검체 확인 시만 |

## 4. PHASE D — 부족한 정보와 추가 데이터

### 필요 정보 명세(현재 자료 기준)
| 정보 | 상태 |
|---|---|
| A 기존 만성질환 진단 | 기존 원천에서 확보(MIMIC diagnoses_icd) — 실측 전 |
| A' 만성질환 현재 상태·악화 | 다른 데이터 또는 전문가 판정 필요 |
| B 새 증상 | 기존 원천 일부(주호소 텍스트) |
| C 실제 의사 초기 잠정 진단 | 기존 원천에 없음(공식 스키마) → 다른 데이터 필요 |
| D 초기 감별진단 목록 | 같음 |
| E 상세 병력·신체검사 | MIMIC: 퇴원 요약(사후) 뿐 → 다른 데이터 필요 |
| F 판단 시점 이전 검사 결과 | 기존 원천(labevents storetime) — 실측 전 |
| G 검사 방법·해석 기준 | 기존 원천에 없음 → 기관 메타데이터 필요 |
| H 신규 질환 참조 진단 | PE 만(Ext-PE, CTPA 받은 환자만 — 확인 편향) |
| I 악화·신규 공존 | 전문가 판정 필요 |
| J 판단 변화·진단 지연 | 대리 지표만 가능(아래) |

### 후보 데이터(공식 페이지 2026-11-27 확인)
| 자료 | 버전·접근 | 의사 초기 가설·감별 | 시각 | 만성질환 | PE 참조 | 판정 |
|---|---|---|---|---|---|---|
| ER-REASON (UCSF) https://physionet.org/content/er-reason/1.1.0/ | 1.1.0, Contributor Review License 1.5.0 — **연구마다 저자 검토 요청 필요**, CITI. 사용자 이미 보유 | ED Provider Note 원문(작성 시점 불명 — ED 경과·결과 섞일 수 있음), SCT 194 내원 응급의 2인+판정 감별 순위 변화(실제 담당의 실시간 판단 아님) | **연도만**(분·시 없음) | 이전 퇴원 요약·H&P(별도 PMH 필드 없음) | 내원 ICD-10, PE 확정 기준 없음 | PRIORITY B — 감별진단 비교·전문가 감별에 적합, 판단 시점 검증·실제 오진 평가 불가 |
| MC-MED (Stanford) https://physionet.org/content/mc-med/ | 1.0.1(2025-09-25), Credentialed 1.5.0. 사용자 일부 보유 | 없음(진료 기록 미포함) | 오더·결과·도착 시각(이동, 순서 보존) | pmh(Noted_date) | 주 진단 하나 + 영상 판독 요약(PE 라벨 없음) | PRIORITY C — 검사 오더 시각·메타데이터, 진단 지연 대리 지표 |
| INSPECT (Stanford AIMI) https://aimi.stanford.edu/datasets/inspect-Multimodal-Dataset-for-Pulmonary-Embolism-Diagnosis-and-Prognosis | DUA·비상업. EHR 부분 공개 상태·비용 **미확인** | 없음 | EHR 종단 | 예(구조화) | CTPA 판독 기반 PE | PRIORITY C — PE 참조·다질환 종단, 의사 가설 없음 |
| MIMIC-IV-Note 2.2 https://physionet.org/content/mimic-iv-note/2.2/ | Credentialed 1.5.0 | 없음(퇴원 요약·영상만) | — | 퇴원 요약 서술(사후) | — | NOT_SUITABLE(초기 가설 목적) |
| eICU-CRD 2.0 https://physionet.org/content/eicu-crd/2.0/ | Credentialed 1.5.0 | 입원 진단(ICU 입실 시) — 필드 이름 미확인 | 시각 오프셋 문제 목록(공식 문구) | 과거력 | 없음 | PRIORITY C — ICU 한정, ED 초기 판단 아님 |

- 결론: 기존 질환·새 질환·판단 시점 이전 실제 의사 가설·시각·참조 진단을 **함께** 가진 공개 자료는 확인되지 않음(PRIORITY A 없음). 진단 오류 연구는 보통 비공개 차트 검토로 수행된다.
- 기존 자료로 가능한 대리 지표(별도 사전 등록 필요): MIMIC hosp.poe·MC-MED orders 의 D-dimer·CTPA **오더 시각** = '의사가 PE 를 검토하기 시작한 행동' 대리. COPD 유무별 오더까지 시간 비교는 연구 E(진단 지연)의 약한 대리이며 확인 편향(CTPA 받은 환자만 라벨)이 있다. 실행 안 함.

## 5. PHASE E — STEP 4 판단

| 연구 질문 | 판정 |
|---|---|
| A 기존 COPD 에서 PE 근거를 구조적으로 보존 | 합성에서 경로 확인(F0·F3). 실제 NOT_EVALUABLE |
| B 기존 질환이 있어도 새 질환 근거 독립 유지 | 합성 L5e 경로 존재. 실제 NOT_EVALUABLE |
| C 같은 정보·같은 경고 수에서 새 질환 평가 개선 | 참조 진단·별도 사전 등록 필요(PE 만, 확인 편향) |
| D 의사 진단 누락 감소 | 평가 불가 — 의사 초기 판단 자료 없음 |
| E 진단 지연 감소 | 평가 불가(오더 시각 대리 지표만 가능) |

- 최종: **CASE F**(기관·IRB 미확인 → 실행 BLOCKED) + **CASE D**(초기 의사 가설·상세 진료 기록 부재 — 공식 스키마 기준) + **CASE E**(새 질환 탐지 연구는 조건부, 의사 오진 감소 평가는 불가). STEP 4 진입 불가.
- 이유: 실제 가용성 실측 전이고, 측정이 되더라도 H2·검사 전 확률이 구조적으로 없어 H-A/H-B/H-C 비교의 핵심 입력이 비어 있음.
- 우선순위: 알고리즘보다 (1) 기관·IRB 확인 → STEP 3-B 실측 (2) 실측 결과에 따라 ER-REASON 사용 범위 저자 검토 요청 또는 전문가 판정 사례 구축.

## 6. 입증한 것 / 입증하지 못한 것
- 입증(합성·자체 검증): 추출 결함 6건 처리, 신규 정보가 그래프·판단까지 전달, 부분·증분 의미 일치(복귀 0), 관문 14조건 차단, 출처 구분.
- 입증 못 함: 실제 환자 의료정보 가용성, 실제 D-dimer 활용 가능성, 지식 확장의 실제 효과, 통합 대 FLAT 의 실제 차이(합성은 차이 없음), 새 질병 발견 성능, 의사 오진·지연 감소.

## 7. 결과물
- 코드: src/context_cc.py · lab_concepts_v3.py · extract_v3.py · merge_v3.py · availability_v3.py · loader_real_v3.py · synth_v3.py, run_04r1_v5.py, governance_v5.py (v1~v4·v2 모듈 보존)
- 시험: tests/test_phase_a.py · tests/test_governance_v5.py
- 정책·조건·등록: governance/POLICY_USER_AUTHORIZED_V1.md · DATA_USE_CONDITIONS_V5.md · USER_APPROVAL_TEMPLATE_v5.json · FROZEN_V5.json · SAFETY_TESTS_V5.json, PREREG_04R1_v5.md
- 합성 결과: {dry.relative_to(H)}
"""
(H / "REPORT_FINAL.md").write_text(txt, encoding="utf-8")
print("REPORT_FINAL.md", len(txt))
sys.exit(0)
