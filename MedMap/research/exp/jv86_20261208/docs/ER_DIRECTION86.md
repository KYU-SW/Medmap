# ER SCT 방향 비교: 고정 설계와 실행 기록

이미 개발에 노출된 ER-REASON 1.1.0의 SCT 항목에서 전문의 믿음 방향의 부호(-1, 0, 1)를 환자별 development/validation 분할로 비교한다. 최종 진단 분류 또는 13개 기능 전체 검증이 아니다. B19 지식 통제 C/D 실험도 아니다.

세 방법은 학습셋 다수 클래스, target+현재 증거 로지스틱 회귀, target+현재 증거+one-sentence+이전 증거 로지스틱 회귀다. 두 회귀는 같은 파이프라인과 설정을 쓰며 추가 문맥만 다르다. 어휘·IDF는 학습셋에서만 적합하며 validation을 조정에 쓰지 않는다. 확률은 의료 우도가 아니다. 기본 지표는 고정 3클래스 macro F1이며, 환자 단위 쌍체 bootstrap 1,000회로 전체 문맥과 현재 문맥의 차이에 대한 95% 백분위 구간을 계산한다.

입력·라벨 ID 정렬, 환자 중복과 전체 입력 텍스트 중복을 검사하고 중복 시 중단한다. 현재 증거만의 중복은 진단용 개수로 기록한다. 정답 평가 불가 행은 제외 수와 함께 보고한다. 모델과 예측은 환자 텍스트 기반이므로 비공개 경로에만 보관하며 외부 공유하지 않는다. 원본과 기존 결과는 덮어쓰지 않는다. 변경 시 코드는 출처 해시를 비교한다.

외부 동결 프로토콜 `docs/ER_DIRECTION86_PROTOCOL.json`이 없거나 입력·라벨·준비 출처 해시와 코호트 수가 다르면 중단한다. 프로토콜은 `summary_scope`, `file_sha256`(`inputs`, `labels`, `source_preparation`), `counts`(`rows`, `development_rows`, `validation_rows`, `patients`, `encounters`)를 포함해야 한다. 요약의 실제 가용 시점은 미확인으로, 실시간 초진 성능이라고 주장하지 않는다.

실행 예시(86 개발 사본 루트, 고유 TAG와 해당 입력을 동결한 프로토콜 필요):

```bash
~/scripts/wait_for_resources.sh --check --no-gpu --max-load 7.2
umask 077
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
nohup ~/scripts/wait_for_resources.sh --no-gpu --max-load 7.2 \
  --log logs/wait_direction_TAG.log --job-log logs/run_direction_TAG.log -- \
  ~/ai_env/bin/python -I tools/safe_run.py er_direction_TAG -- \
  ~/ai_env/bin/python -I tools/real/er_direction86.py --tag TAG \
  --protocol docs/PROTOCOL_TAG.json > /dev/null 2>&1 &
```

CPU 작업이며 OMP/BLAS 스레드는 실행 환경에서 1로 제한해야 한다. r1은 safe_run 내부 약 2초에 종료했다. 작은 데이터라도 어휘 크기와 공용 시스템 자원에 따라 RAM 사용이 달라진다. 이전 노출·단일 기관 자료 및 라벨의 제한 때문에 독립 임상 검증으로 해석할 수 없다.

r1 결과는 `outputs/real/er_direction86_20261209_r1.json`, 독립 검산은 `outputs/real/er_direction86_audit_r1.json`에 있다. 현재 증거 Macro-F1 0.464989, 전체 문맥 0.439617로 문맥의 추가 효과는 확인하지 못했다. 같은 validation에 대한 반복 튜닝이나 임상 제품 연결은 하지 않았다.
