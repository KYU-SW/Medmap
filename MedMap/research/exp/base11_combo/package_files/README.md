# MedMap BASE-11 재현 패키지 — 외부 CDSS 직접 비교·복합질환 진단 누락 검토(연구용, 임상 승인 제품 아님)

동결 기본 CDSS(MEDMAP-BASE-CDSS-B10B, `exp/base10b_general` 무수정) 위에 ① 공통 결함 수정 계층(`exp/base11_combo/suspicion_b11.py`) ② 복합질환 공통 알고리즘(`combo_b11.py`)을 얹었다.
기존 예측·결과 파일은 넣지 않았다 — 아래 명령으로 처음부터 만든다.

## 1. 설치
```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-eval.txt
```
## 2. 시험
`bash run_all_tests.sh` — BASE-10B 기준선 시험 + BASE-11 시험(공통 결함 A·B 재현·해소, 복합질환 사례 45개, 질병 이름 하드코딩 없음, 입력·등록 순서 무관, 자기 지지 없음, 기준선 동결 유지).

## 3. 공개 평가
```bash
bash scripts/fetch_mimic_demo.sh                                   # MIMIC-IV Demo 2.2(공개, ODbL) — 해시 대조
DDXPLUS_DIR=/경로/DDXPlus bash external/fetch_and_train_basd.sh    # 선택: BASD 공식 코드 확보(commit 69e8cf5)·학습·비교 표본 추론(GPU, 수 시간)
bash run_public_eval.sh                                            # 과제 1(MIMIC) + 과제 2(DDXPlus — BASD 포획 파일이 있으면 채점)
```
- 결과: `exp/base11_combo/outputs/mimic/<RUN>/`, `outputs/ddxplus/<RUN>/`, `outputs/tables_b11.md`
- BASD 가중치는 배포하지 않음(공개 가중치 없음, 저장소에 라이선스 표기 없음 — 공식 코드는 내려받아 실행, 수정 없음). 학습 명령·호환 보정(shim) 은 `external/`.

## 4. 재현할 수 없는 것
MIMIC-IV 3.1·Ext-PE(인증·사용자 승인 필요), DDXPlus 시험·검증 분할(이 연구에서 봉인), 지침 원문 인용 대조(저작권), 외부 LLM 기반 CDSS(Dual-Inf·SDBench 기본 에이전트 — 외부 API 과금·자료 전송 필요해 실행 안 함).

## 5. 자료 상태
MIMIC Demo·DDXPlus holdout 은 개발 자료 — 독립 임상 성능 아님.
