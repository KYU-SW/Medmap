# EXP-DO-01A DEV 파일럿 실행 계획 — **미실행, 승인 대기**

## 실행 전 조건
1. `/rg-gate EXP-DO-01A` → RUN (manifest `review_status: RUN`)
2. 사용자 승인(CLAUDE.md 1-2: ChatGPT 검토 후 승인). 승인 표시로 환경변수 `DO01_APPROVED=1` 을 준다.
3. `~/scripts/wait_for_resources.sh --check --no-gpu`(CPU 전용) 확인

## 명령(승인 후, 백그라운드 + 완료 파일 + RAM 감시)
```bash
cd ~/medmap-worktrees/main-ai/exp/exp_do01_overshadowing
RUN_ID=do01a_dev_$(date +%Y%m%d_%H%M)
mkdir -p logs
# 1단계(포그라운드, 수 초): 테스트 — 실패하면 2단계로 가지 않는다
~/ai_env/bin/python -B -m unittest discover -s tests || { echo "TESTS FAILED — 중단"; exit 1; }   # 전체 86개
# 2단계(백그라운드): 실데이터 파일럿
DO01_APPROVED=1 nohup ~/scripts/run_with_done_marker.sh logs/$RUN_ID.done logs/$RUN_ID.log -- \
  timeout 3600 ~/ai_env/bin/python -B run_dev_pilot.py --real $RUN_ID > /dev/null 2>&1 &   # 60분 상한(ram_guard 의 60 은 감시 간격 초)
sleep 2; JOB_PID=$(sed -n 's/.*pid=\([0-9]*\).*/\1/p' logs/$RUN_ID.done.started)   # 래퍼 PID(ram_guard 가 자식 트리까지 종료)
nohup bash ~/scripts/ram_guard.sh "$JOB_PID" 90 60 logs/ram_guard_$RUN_ID.log > /dev/null 2>&1 &
# 완료 감시: until [ -e logs/$RUN_ID.done ]; do sleep 15; done; cat logs/$RUN_ID.done
```
(`pgrep -f`·`pkill -f` 는 쓰지 않는다. PID 는 완료 표시 래퍼의 `.started` 파일에서 읽는다.)

## 입력(읽기 전용)
| 파일 | 크기 | 사용 열 |
|---|---|---|
| `Downloads/MIMIC-IV-Ext-PE.csv` | — | 줄 파싱 후 subject_id 먼저 판정 → TEST 행은 다른 열 참조 없이 폐기. DEV 행은 note_id, Type_of_PE 만. **text 미사용** |
| `mimic-iv-note_2.2/note/radiology.csv.gz` | 대용량 | note_id, charttime, storetime(본문 미사용) |
| `mimiciv_3.1/hosp/admissions·diagnoses_icd·patients·d_labitems` | ~57 MB | 헤더 확인 열만 |
| `mimiciv_3.1/hosp/labevents.csv.gz` | 2.6 GB(zcat+awk 스트리밍, itemid 필터) | subject_id, itemid, charttime, storetime, valuenum, valueuom, flag, ref_range_* |
| `mimic-iv-ed-2.2.zip` | edstays, diagnosis, triage, vitalsign | 헤더 확인 열만 |

## 출력
- 공개 집계: `outputs/<RUN_ID>/pilot_public.json` — 1차 1~9 가림 + 2차 행 단위 보완 가림(`MASKED`), 구조/관측 분리, 환자 ID·원문 없음. `outputs/` 는 .gitignore
- 봉인: `~/medmap_exp_do01_sealed/<RUN_ID>/pilot_sealed.json` — 폴더 700, 파일 600, 저장소 밖
  - 사례 키는 순번(`case_0001`)만 쓴다. 개념 상태·판정·태그만 담고 원문·ID 는 없다.
- 표준출력: 단계 로그와 사례 수(가림)만
- 같은 RUN_ID 가 있으면 거부한다. 기존 결과를 덮어쓰지 않는다.

## 예상 자원(실측 근거: 같은 표를 읽은 데이터 검증 run2 = 약 4분 15초, RAM 감시 정상 종료)
- 시간: 5~15분(labevents 스트리밍 + radiology 전체 스캔 + 사례 수백 개 × 기준선 6 × 시점 2 × 분석 변형 3(주·활력 마지막값·빈호흡 ≥30))
- RAM: DEV 환자 진단 코드 사전 + ED 표 필터. 1~3 GB 추정(확인 필요 — 30초 실측 후 판단)
- GPU: 사용 안 함
- 디스크: 출력 < 5 MB

## 중단 방법
- `kill <JOB_PID>`. ram_guard 는 90% 초과 시 자동으로 종료한다. `timeout 3600` 이 60분 초과 시 종료한다(rc=124 가 완료 파일에 남음).
- 출력 폴더는 끝까지 실행된 뒤에만 생성된다. 중단 시 남는 것은 로그뿐이다.

## 승인 범위 메모
- 데이터 검증 회차(54회차)의 승인은 집계 스크립트 실행에 대한 것이다. 이 파일럿(기준선 실행)의 승인으로 간주하지 않는다.
