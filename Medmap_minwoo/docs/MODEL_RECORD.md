# 증상 구간 모델 학습 기록

앱에 들어가는 증상 구간 모델(`spans.onnx`)이 어떤 데이터와 설정으로 학습한 어떤 가중치에서 나왔는지 해시로 잇는 기록이다.
학습 문장과 모델 파일은 EXAONE 라이선스 때문에 공개하지 않는다([README의 EXAONE 라이선스 처리](../README.md#-exaone-라이선스-처리)). 그래서 파일 대신 해시를 적는다.
같은 해시의 학습 문장을 가진 사람은 아래 순서로 같은 설정의 모델을 다시 학습할 수 있다(그래픽카드 연산 차이로 가중치가 비트 단위까지 같지는 않을 수 있다).

## 지금 앱의 모델 (2026-12-02 학습, `what3`)

| 단계 | 파일 | SHA-256 |
|---|---|---|
| 1. 학습 문장 | `local-cache/intake-train/spans.jsonl` (4,133문장, EXAONE 3.5 7.8B가 씀) | `a194b63994049d91a07bcb8704b61e0e987ccc0d4a5350a274cb6f44dd14978c` |
| 2. 학습한 가중치 | `local-cache/intake-model/spans-koelectra-small-v3-discriminator-what3/model.safetensors` | `52a2a6903c6db13f9210d6ac23627a10bbf2c7b36290b82eebb797a9cf440e4d` |
| | 같은 폴더 `what_head.pt` (증상 이름 출력) | `74cf209122cccebbc4cd49ca7b245431ad1f4afe4dc93fac4cc909caa0ec2595` |
| 3. 폰용 int8 모델 | `apps/web/public/models/spans.onnx` (14.7MB) | `cc92c25345a8f485048b2cdea8f6272e8143d00e54db6dc1851cd815f4dba32a` |

3번 해시는 저장소의 [`apps/web/public/models/spans.onnx.sha256`](../apps/web/public/models/spans.onnx.sha256)과 같고, 앱을 만들 때 이 값으로 모델 파일을 확인한다(2026-12-11 세 파일 모두 다시 계산해 확인).

## 만든 순서

```powershell
# 1. 학습 문장 만들기 (apps/web에서, `ollama serve`로 EXAONE 3.5 7.8B를 띄운 뒤)
node train/generate_spans.ts <호출 수> [출력 파일] [작업자 수]
# 2. 학습: 처음부터 12회, 이름 출력 손실 비중 0.3, 시드 0, 계획 단위로 10%를 검증에 둠
local-cache\train-venv\Scripts\python.exe apps/web/train/train_spans.py --epochs 12 --what-weight 0.3 --suffix -what3
# 3. int8 변환
local-cache\train-venv\Scripts\python.exe apps/web/train/export_onnx.py local-cache/intake-model/spans-koelectra-small-v3-discriminator-what3
```

- 기준 모델: `monologg/koelectra-small-v3-discriminator`, AdamW(lr 1e-4, weight decay 0.01), 배치 32, 최대 128토큰.
- 검증 결과: 구간 위치 F1 86.3%, 증상 이름 68.9%. 원래 모델과 폰용 int8 모델의 토큰 태그 일치 98.8%, 이름 일치 93.0%.
- 학습 문장은 LLM 출력이라 같은 명령으로 다시 만들면 문장이 달라진다. 같은 조건으로 다시 학습하려면 1번 해시의 파일이 있어야 한다.
- 이 모델의 학습 로그(회차별 손실·검증 점수)는 파일로 남기지 않았다. 2026-12-11부터 `train_spans.py`가 모델 폴더에 `train_log.json`(설정, 학습 문장 해시, 회차별 점수)을 남긴다.

## 이전 모델

| 날짜 | 내용 | 검증 위치 F1 |
|---|---|---|
| 2026-10-25 | 2차 학습(2,971문장, 6회) | 83.4% |
| 2026-11-02 | 4,133문장, 6회 (이름 출력 없음) | 87.5% |
| 2026-12-02 | 지금 모델 `what3` (이름 출력 추가, 12회) | 86.3% |
