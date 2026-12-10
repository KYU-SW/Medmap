# 86회차 재현 — 개발 사본

작업 위치: `~/medmap-worktrees/main-ai/exp/jv86_20261208`.
원본 85회차 및 공유 자산은 변경하지 않는다. 이 사본은 기존 B19·BASE04/05/08/09/10B/11·02A 코드, 로컬 지식/통계/어휘 및 공개 지침 자산을 재사용한다. 봉인 환자 자료는 사용하지 않는다.

## 순수 합성 회귀

```bash
python3 -m unittest discover -s tests -p '*86.py' -q
python3 -I tests/test_scoring85.py
```

## 실제 공통 코어 및 동일 계산 비교

장시간 명령은 `~/scripts/wait_for_resources.sh --no-gpu` 및 백그라운드 실행으로 감싼다. 아래는 래퍼에 넘길 payload 명령이다. 실제 실행 로그는 `logs/wait_*.log`에 남긴다. 확인한 CPU 허용 수 12에 대해 기존 래퍼 규칙 12×0.6인 `--max-load 7.2`를 사용했다. RAM guard는 90%이다.

```bash
~/ai_env/bin/python -I tools/profile86.py
~/ai_env/bin/python -I tools/bench_exhaustive86.py
~/ai_env/bin/python -I tools/compare_backends86.py --tag r2 --worldmask
```

기존 산출물은 덮어쓰지 않는다. 위 profile/bench 및 r2는 이미 사용한 태그이므로 재현 시 출력 태그를 새로 마련한다. 실제 실행하지 않은 것을 완료로 처리하지 않는다. 실제 임상 정확도는 이 명령으로 측정하지 않는다.

## 고정된 합성 A/B

```bash
MEDMAP_EXHAUSTIVE_BACKEND=bitmask MEDMAP_SUFFICIENT_BACKEND=worldmask \
  ~/ai_env/bin/python -I eval85/compare_inputs86.py --tag NEW_TAG
```

이 명령도 반드시 자원 래퍼와 백그라운드 실행으로 감싼다. 신규 태그만 허용하며 같은 코드·자산·fixture·두 backend 설정에서 중단된 실행만 `--resume`할 수 있다. 지식/통계 SQLite와 WAL, 어휘 캐시를 로컬 스트리밍 해시로 기록한다. 종료 시 소스 및 자산 변경이면 결과를 invalid로 표시한다. 외부 지침 원문·환경 전체까지 고정한 완전 재현성은 아니다.

`r1`은 사전 자산 고정·항목별 분모의 설계 결함 때문에 중단했다. 부분 결과 3쌍과 로그 및 중단 이유를 보존했다. r2는 실제 `verify_full`과 strict 채점을 사용한다. 두 입력 모두 같은 초기 판단 항목만 평가하며 UPDATE는 별도 미평가다. 실제 환자 정보추출 정확도·전체 임상 성공률을 뜻하지 않는다.

## 제품 개발 사본

경로: `~/medmap_product_jv86/cdss-jv86`.
기존 서버와 독립된 `127.0.0.1:8779`를 사용한다. source/API/UI 기본 정책은 T2이고 공통 코어는 이 86회차 사본이다. 원본 모델·표시 사전 5개만 개별 심볼릭 링크로 재사용하며 봉인 환자 파일은 연결하지 않는다. 새로운 런타임 저장소는 `~/medmap_product_jv86/runtime`이다.

```bash
cd ~/medmap_product_jv86/cdss-jv86
PYTHONPATH=integration MEDMAP_RESEARCH_JV=1 \
MEDMAP_JV_CORE=~/medmap-worktrees/main-ai/exp/jv86_20261208 \
MEDMAP_SERVE_WEB_DIST=medmap-web/dist \
MEDMAP_API_LOG_PAYLOAD=0 MEDMAP_STT_PREWARM=0 \
MEDMAP_VISIT_STORE=~/medmap_product_jv86/runtime/visits \
MEDMAP_DB_PATH=~/medmap_product_jv86/runtime/jv86_dev.sqlite3 \
MEDMAP_EXHAUSTIVE_BACKEND=bitmask MEDMAP_SUFFICIENT_BACKEND=worldmask \
~/ai_env/bin/python -m uvicorn medmap_integration.app:app \
  --host 127.0.0.1 --port 8779 --no-access-log --no-proxy-headers
```

서버도 백그라운드 자원 래퍼로 시작한다. 같은 포트 서버가 있으면 새로 띄우거나 기존 서버를 종료하지 않는다. 합성 자료 개발 시연용이며 임상 배포가 아니다. 현재 실행 상태와 검증 여부는 REPORT.md를 따른다.

## 실제 SCT 방향 파일럿 및 감사

제한 자료의 로컬 사용 권한이 있는 환경에서만 실행한다. 기존 태그를 덮어쓰지 않는다. 아래 payload는 반드시 위 자원 래퍼로 백그라운드 실행하며 `umask 077`, BLAS/OMP/MKL 스레드 1을 적용한다. safe_run의 보호 로그는 세션에서 열지 않는다. 새 실행은 신규 태그와 해당 입력 해시를 고정한 신규 프로토콜을 사용해야 한다.

```bash
~/ai_env/bin/python -I tools/safe_run.py er_context_NEW -- \
  ~/ai_env/bin/python -I tools/real/er_context86.py --tag NEW
~/ai_env/bin/python -I tools/safe_run.py er_direction_NEW -- \
  ~/ai_env/bin/python -I tools/real/er_direction86.py --tag NEW --protocol docs/NEW_PROTOCOL.json
```

기존 r1 감사 코드는 `tools/real/verify_direction_recipe86.py`이며 해당 r1 경로와 값에 고정돼 있다. 재실행하면 기존 감사 집계를 덮어쓰지 않고 실패한다. 원 실행은 `safe_run.py er_direction86_audit_r1 -- ... verify_direction_recipe86.py`를 사용했고 공개 집계만 열람했다. 모델 joblib에는 환자 텍스트 어휘가 있어 공유하지 않는다. SCT 순서와 데이터셋 요약을 실제 진료 시각으로 해석하지 않는다.

## 갱신 재사용 후보와 검토 ZIP

`tools/compare_updates86.py`는 고정 합성 사례 7·15의 reference/reuse 전체 공개 출력을 비교한다. `reuse_updated_run=True`는 개발 코어의 선택 인자이며 제품 서비스는 아직 이를 사용하지 않는다. 일시적 worker 실패를 포함한 오류 경로 동등성과 일반 환자 지연 분포는 미검증이다. 실행은 자원 래퍼로 감싸며 `outputs/compare_updates86_r1.json`을 덮어쓰지 않는다.

`tools/package_review86.py`는 85 사본과 다른 Python 코드, 선택한 제품 코드, 문서와 공개 집계만 allowlist로 묶는다. 원본·공유 지식·환경은 별도 필요하다. 제한 자료·개별 예측·모델·어휘·보호 로그·라이선스 지식 원문은 포함하지 않는다. 생성된 ZIP은 검토 스냅샷이며 독립 임상 검증 완료본이 아니다.
