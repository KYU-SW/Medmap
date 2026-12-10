# EXP-DO-01B PHASE 9 실행 계획 — **미실행, 승인 대기**

## 실행 전 조건(모두 필요)
0. gate 전에 `~/ai_env/bin/python -B make_freeze.py` 로 `FREEZE.json`(판정 코드 16개·relations.yaml·V1_TABLE SHA)을 만든다. manifest `software_environment` 에도 같은 SHA 를 적는다. 실행기는 현재 SHA 가 다르면 BLOCKED 로 멈춘다.
1. `knowledge/relations.yaml` 이 생성되고 `knowledge_loader.load_relations()` 스키마 검사를 통과할 것(출처 없는 관계 0)
2. `/rg-gate EXP-DO-01B` → RUN(코디네이터 실행)
3. 사용자 승인 → 환경변수 `DO01B_APPROVED=1`
4. `~/scripts/wait_for_resources.sh --check --no-gpu`

## 명령
```bash
cd ~/medmap-worktrees/main-ai/exp/exp_do01b_coexistence
RUN_ID=do01b_reapply_$(date +%Y%m%d_%H%M)
mkdir -p logs
# 1단계(포그라운드, 로그 파일로 남김 — 01A 잔여 항목 2 대응): 01B + 01A 테스트
{ ~/ai_env/bin/python -B -m unittest discover -s tests && \
  (cd ../exp_do01_overshadowing && ~/ai_env/bin/python -B -m unittest discover -s tests); } > logs/tests_$RUN_ID.log 2>&1 \
  || { echo "TESTS FAILED — 중단"; exit 1; }
# 2단계(백그라운드): provenance 는 실행기 안에서 시작·종료 기록
DO01B_APPROVED=1 DO01B_LOG=logs/$RUN_ID.log DO01B_TEST_LOG=logs/tests_$RUN_ID.log \
nohup ~/scripts/run_with_done_marker.sh logs/$RUN_ID.done logs/$RUN_ID.log -- \
  timeout 3600 ~/ai_env/bin/python -B run_do01b_reapply.py --real $RUN_ID > /dev/null 2>&1 &
sleep 2; JOB_PID=$(sed -n 's/.*pid=\([0-9]*\).*/\1/p' logs/$RUN_ID.done.started)
nohup bash ~/scripts/ram_guard.sh "$JOB_PID" 90 60 logs/ram_guard_$RUN_ID.log > /dev/null 2>&1 &
# 완료 감시: until [ -e logs/$RUN_ID.done ]; do sleep 15; done; cat logs/$RUN_ID.done
```

## 입력(읽기 전용)
- 01A 와 같은 파일이다(Ext-PE, radiology 시각, hosp 표, labevents 스트리밍, ED zip). 01A `real_cases` 를 재사용한다.
- `knowledge/relations.yaml`(지식 출처 감사 담당 작성)

## 출력
- 봉인: `~/medmap_exp_do01b_sealed/<RUN_ID>/reapply_sealed.json`(폴더 700, 파일 600)
  - `run_index`(FIRST_RUN = 주 결과), `freeze`(SHA), 동작점·Q2·주 칸·교차표, `stop_condition_5` 자동 표시, 비교 B(01A C1·C2 봉인값 인용), NOT_EVALUABLE 사유, 사례별 판정·사유·지지 노드·덮개·잔여·위험요인·개념 상태
  - `consistency_with_01a`(코호트·라벨·M0=01A A·**개념 상태** 사례 단위 대조)
  - M0·M1·M3·M4 판정, M3 잔여 분류, 짝 교차표
- 봉인: `~/medmap_exp_do01b_sealed/<RUN_ID>/provenance.json`(600)
  - 코드(01B 판정 코드 + 01A 로더·어댑터·기준선 + graph_engine·knowledge_pe_copd·medmap_demo events/replay·lineage) SHA
  - 프로토콜·manifest·01B lock·relations.yaml·FREEZE.json·01A pilot_sealed.json·01A protocol.lock.json SHA, 환경, 명령
  - 입력 사전·사후 크기·mtime, 로그·테스트 로그
- 공개 파일은 만들지 않는다(PROTOCOL §6).

## 예상 자원(01A 실측: 약 2분 30초, RAM 감시 정상)
- 01A 로딩 + 사례당 기준선 4개 × 시점 2. 5~15분 예상, RAM 1~3GB(01A 와 같은 로더), GPU 없음

## 실행 후
- 다음을 먼저 확인한다. 하나라도 아니면 해석을 BLOCKED 로 둔다.
  - `consistency_with_01a.status == CONSISTENT`
  - provenance `integrity.status == INTACT`
- 그다음 `/rg-verify`(독립 agent)를 받는다.
