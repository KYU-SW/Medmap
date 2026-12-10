# STEP 3-B 실데이터 실행 — 한 장 안내(2026-11-28 확인)

현재 관문: `C05 데이터 이용 조건 확인 · C06 기관·IRB · C12 Claude Code 안 실행` (C01 승인 파일은 사용자 지시로 해소).

## A. 외부 기관 확인이 필요한 항목
| 항목 | 출처 | 상태 |
|---|---|---|
| 소속 기관의 IRB 적용 여부(승인 / 심의면제 / 심의 대상 아님) | 국내 생명윤리법 시행규칙 제13조(심의면제 근거) — 실무상 면제 여부는 기관 IRB 가 판단. 소속 기관 규정 | **미확인** |
| PhysioNet DUA 준수 | 라이선스 1.5.0: 제3자 접근 공유 금지·재식별 금지·보안·공개 시 신원 보호·코드 공개. **IRB 승인서 요구 조항 없음** | 사용자 확인(C05) |

## B. 프로젝트 내부에서만 필요한 항목
- C12 Claude Code 안 실행 거부: PhysioNet LLM 지침(검증 불가한 AI 서비스와 데이터 공유 금지)을 보수적으로 구현한 **프로젝트 조건**. 외부 규정이 '터미널 종류'를 정하지는 않는다. 사용자 지시에 따라 우회하지 않음.
- 승인 파일·코드/지식/사전 등록 해시·안전 시험 증거(C01·C07~C10·C13): 프로젝트 조건.
- 기관 확인(C06)을 관문 조건으로 둔 것은 프로젝트 조건이지만, 확인 대상 자체(A 첫 행)는 외부 요구일 수 있어 유지.

## C. 이미 충족
승인 파일 내부 항목(사용자 지시 근거 기재) · 데이터셋·코호트·시점·출력 범위 · 금지 목록 · 코드 117개·지식 8개 해시 고정 · 안전 시험 49건 통과(고정본 연결) · 사전 등록 해시 · 입력 파일 존재(내용 미열람) · 로더 금지 테이블 없음.

## D. 미충족
C05 · C06 · C12(실행 위치).

## E. 사용자가 직접 작성할 항목(2개, 파일 하나)
`~/medmap-worktrees/main-ai/exp/exp_do04_r1_step3/governance/USER_APPROVAL_EXP-DO-04-R1_v5.json`
- `data_use_conditions.confirmed_by_user`: `governance/DATA_USE_CONDITIONS_V5.md` 를 읽고 `true`
- `institution_irb.status`: `CONFIRMED_APPROVED` | `CONFIRMED_EXEMPT` | `CONFIRMED_NOT_REQUIRED_IN_WRITING` 중 실제 확인된 것, `evidence_ref`: 증빙 위치(확인서·메일 제목·규정 조문). 확인 안 됐으면 `UNCONFIRMED` 그대로 → 실행 안 됨.
(다른 필드는 바꾸지 않는다 — 해시가 깨지면 관문이 거부)

## F. 일반 WSL 터미널(Windows 의 Ubuntu/WSL 창, Claude Code 밖)에 붙여넣기
```bash
cd ~/medmap-worktrees/main-ai/exp/exp_do04_r1_step3
nano governance/USER_APPROVAL_EXP-DO-04-R1_v5.json     # E 의 2개 항목 작성 후 저장
bash run_step3b_user.sh run                              # GATE_PASS 가 아니면 데이터 접근 없이 종료
```

## G. 확인
```bash
cd ~/medmap-worktrees/main-ai/exp/exp_do04_r1_step3
bash run_step3b_user.sh status    # 진행 중 / rc=0 + SEALED_WRITTEN / REFUSED:<코드> / FAILED:<종류>
```
소요 시간 실측 없음(labevents 2.6 GB 를 두 번 스트리밍 — 수십 분 이상 가능). RAM 90% 초과 시 ram_guard 가 종료. 실패 전문은 `~/medmap_exp_do04_r1_sealed_v5/_errors_RUN_V5_STEP3B_20261128.txt`(Claude 에게 보여 주지 않음).

## H. 공개용 결과 파일 경로
`~/medmap-worktrees/main-ai/exp/exp_do04_r1_step3/outputs/public_v5_RUN_V5_STEP3B_20261128.json` (status 가 성공 시 자동 생성. 1~9 칸이 있는 묶음 전체 가림)

## I. Claude 에게 전달할 것
H 의 파일 하나(먼저 직접 열어 환자 정보가 없는지 확인) + G 의 결과 한 줄. 봉인 폴더 `~/medmap_exp_do04_r1_sealed_v5/` 의 파일은 전달하지 않는다.
