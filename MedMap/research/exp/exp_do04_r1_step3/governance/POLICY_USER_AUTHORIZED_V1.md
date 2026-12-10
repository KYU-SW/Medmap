# RG 내부 정책 변경 기록 — USER_AUTHORIZED_AUTOMATED_VALIDATION v1 (2026-11-27)

## 1. 근거
- 사용자 지시(2026-11-27, FINAL 프롬프트 §9): 프로젝트 내부의 별도 AI 심사자 의무를 '사용자 서면 승인 + 자동 검증 증거' 절차로 변경하는 것을 승인. 대상은 프로젝트 자체 RG 정책. 데이터 제공기관·소속 기관·연구윤리 외부 규정 변경은 승인 범위 밖.
- 이 기록은 정책 변경이며 **실데이터 실행 승인이 아니다.**

## 2. 요구 출처 구분(변경 전 확인)

| 구분 | 요구 | 출처(확인일 2026-11-27) | 별도 AI 심사자 요구 | 이번 변경 |
|---|---|---|---|---|
| A 프로젝트 자체 정책 | 실험 전 `/rg-gate` 심사 에이전트(설계·통계·의료) 병렬 판정 → RUN·protocol.lock → 실행 | `~/.claude/rules/research-guardian.md` 1번, `~/.claude/skills/rg-gate/SKILL.md` 절차 3~4, `exp_do04_patient_kg_reasoning/governance/realdata_guard.py`(RG lock 요구), `exp_do04_r1/run_04r1.py gate()`(review_status RUN 요구) | **예(프로젝트 정책)** | 대체 경로 추가(기존 경로 유지) |
| B 데이터 제공기관 계약 | PhysioNet Credentialed Health Data License 1.5.0·DUA 1.5.0, CITI 'Data or Specimens Only Research', 제3자 접근 공유 금지, LLM 지침(2025-09-24) | `governance/DATA_USE_CONDITIONS_V5.md` | 없음 | 변경 없음(그대로 적용) |
| C 소속 기관 연구 승인 | 기관 승인·IRB·면제 확인 | 로컬 기록 없음 | 확인 필요 | 변경 없음 — **미확인** |
| D 데이터 접근 권한·정보보호 | 자격 인증 사용자 본인만 접근, 보안 유지, 재식별 금지 | 라이선스 1·3·4항 | 없음 | 변경 없음 |

결론: 별도 AI 심사자는 A(프로젝트 자체 정책)에만 있다. B·C·D 에서 독립 심사자·별도 승인자 요구는 확인되지 않았다. 단 C 는 확인 자체가 안 됐으므로 '요구 없음'이 아니라 '미확인'.

## 3. 변경 내용

| 파일 | 변경 | 변경 전 원본 |
|---|---|---|
| `~/.claude/rules/research-guardian.md` | 7번 추가(대체 경로 정의·적용 조건·RUN 위조 금지·소급 금지·현재 적용 실험 1개) | `~/.claude/research-guardian/audits/policy_changes/2026-11-27_user_authorized_path/research-guardian.md.before`(sha256 c4c29e6e…) |
| `~/.claude/skills/rg-gate/SKILL.md` | '대체 경로' 절 추가(그 실험은 심사 에이전트 미호출·RUN 미기록) | 같은 폴더 `rg-gate_SKILL.md.before`(sha256 cb0345aa…) |
| `exp_do04_r1_step3/governance_v5.py` | 신규 관문(C01~C14) | 신규 |
| `exp_do04_r1_step3/run_04r1_v5.py` | 실제 분기가 gate_v5 사용 | 신규(v4 보존) |
| `rg.py`, `rg_gate_hook.py`, `realdata_guard.py`, 기존 승인·lock 파일, `.research-guardian/current` | **변경 없음** | — |

## 4. 신규 경로

```
사용자 서면 승인(승인 파일, 사용자가 직접 작성)
→ 데이터 이용 조건 확인(사용자가 '확인됨' 기록 + 조건 문서 해시)
→ 기관·IRB 조건 확인(사용자가 상태·증빙 위치 기록)
→ 사전 등록(PREREG_04R1_v5.md 해시)
→ 코드·지식 고정(FROZEN_V5.json — 실제 적재 모듈 목록 측정)
→ 자동 안전 시험(SAFETY_TESTS_V5.json — 고정본 해시와 연결)
→ 승인 범위 일치(데이터셋·코호트·시점·출력)
→ 제한된 로컬 실행(에이전트 세션 밖, 봉인 출력 600)
→ 결과 공개 검사(작은 셀·차분 역산)
```

- 승인 유형 `USER_AUTHORIZED_AUTOMATED_VALIDATION`. 감사 기록 = 승인 파일 + FROZEN + SAFETY + 이 문서. RG manifest 의 review_status·lock 은 만들지 않는다(자동 검증을 심사 RUN 으로 위조하지 않음).
- 에이전트는 승인 파일을 작성·서명·수정하지 않는다. `USER_APPROVAL_TEMPLATE_v5.json` 은 서식 견본이며 관문이 거부한다(시험 `test_template_is_refused`).
- 유지되는 보호: 실데이터 접근 권한, 명시적 사용자 승인, 허용 코호트, 금지 데이터 차단(로더 테이블·열 정적 검사), 사전 등록, 코드·지식 해시, 판단 시점 보호(01A T0/T1·R2 시간 정책), 환자 혼입 차단(merge_v3·link_guard), 참조 라벨 입력 차단(loader 미적재), 봉인 보호, 외부 전송 차단(C12: 에이전트 세션 안 실행 거부), 중요 불일치 중단, 작은 셀·역산 방지, 환자별 결과 비공개.
- 실행·검증 분리(규칙 4번)는 그대로: 이 세션의 자체 검증은 독립 검증이 아니다.

## 5. 소급·전역 영향
- 다른 실험·기존 판정(EXP-DO-03A current 포함)에 적용하지 않는다. 다른 실험은 기존 rg-gate 절차.
- 전역 보호 수준을 낮추지 않았다: 신규 경로의 조건이 기존 경로보다 적지 않다(심사 에이전트 → 자동 시험 + 사용자 서면 승인 + 기관 조건 확인 의무화).

## 6. 개정 1 (2026-11-28, 사용자 지시)
- 사용자 지시('STEP 3-B 실제 환자 데이터 검증 집중 실행' §4)에 따라, 승인 파일의 **내부 승인 항목**(approved_by·user_statement·user_confirmed_at·범위·해시·목적)은 에이전트가 사용자 지시를 근거로 기재할 수 있다. 근거는 승인 파일 `approval_evidence` 에 남긴다. 사용자 서명·자격·기관 확인 결과는 여전히 에이전트가 쓰지 않는다.
- 사용자 직접 항목으로 남는 것: `data_use_conditions.confirmed_by_user`, `institution_irb.status·evidence_ref`.
- C12(에이전트 세션 안 실행 거부)는 유지 — 사용자 지시로 '감지를 속이거나 우회하지 않음'.

## 7. 개정 2 (2026-11-28, 소유자 지시 — C06·C12 재검토)
### C06 기관·IRB
| 구분 | 확인 결과 | 근거 |
|---|---|---|
| A 데이터 제공기관 | PhysioNet Credentialed Health Data License 1.5.0 9개 조항에 IRB·기관 승인 요구 없음(교육 유지만). 자료는 비식별 공개 배포 | 라이선스 원문(2026-11-27 조회) |
| B 국내 법령 | 생명윤리법 제2조 제1호: 인간대상연구 = 물리적 개입·상호작용 연구 또는 **개인을 식별할 수 있는 정보를 이용하는 연구**. 비식별 공개 자료의 2차 분석은 이 정의의 개인식별정보 이용에 해당하지 않는다고 판단 가능(연구자 판단) | 법 정의(2차 자료로 확인, 법제처 원문 본문 조회 실패) |
| B' 시행규칙 제13조 제1항 제3호 | 원문 미확보 — **판단 근거로 쓰지 않음** | — |
| B'' 소속 기관 규정 | **확인 안 함**. 국내 여러 기관은 면제 여부도 IRB 가 판단하도록 운영(학계에 법적 근거 이견) | 대학 IRB 안내 자료 |
| C 프로젝트 | '모든 실데이터 분석에 IRB 확인서'는 A·B 보다 엄격한 자체 조건이었음 | — |
- 개정: 상태 `STATUTE_BASED_RESEARCHER_DETERMINATION_NOT_IRB_CONFIRMED` 추가. 조건 = determined_by=user, irb_confirmed=false(허위 승인·면제 기재 방지), basis 에 라이선스 1.5.0·법 제2조 제1호, institution_rule_checked 기록, 증빙 위치. IRB 승인·면제 상태로 쓰지 않는다.
- 남는 위험(사용자 책임): 소속 기관이 비식별 공개 자료에도 IRB 판단을 요구하는 규정을 두고 있다면 그 의무는 이 개정과 무관하게 남는다.
### C12 실행 환경
- 핵심은 실제 환자 정보의 외부 전송. 개정: 에이전트 세션 안이어도 **실행기의 표준 출력·오류가 봉인 폴더(700) 안 일반 파일**임을 실행기가 /proc/self/fd 로 직접 확인하면 통과. 에이전트는 봉인 폴더의 파일을 읽지 않고, 완료 표시(rc·시각·명령)와 안전한 한 줄 결과 형식(SEALED_WRITTEN / FAILED:<종류> / REFUSED:<코드>)만 본다. 공개는 public_summary_v5 의 가림 집계만.
- 유지: DEV 코호트, 봉인 보호, DUA, 시간 누수 방지, 테스트 과정 차단, 해시 고정, 안전 시험.
- 변경 전 파일: governance/archive_20261128_before_amend2/
