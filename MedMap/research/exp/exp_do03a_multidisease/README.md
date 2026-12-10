# EXP-DO-03A 질병별 독립 CDSS 병렬 실행 + 환자별 지식 그래프 통합 (연구용, 합성 구조 검증만)

사용자 사양: `SPEC_USER_EXP-DO-03A.md`. 임상 성능 주장 없음. **실데이터 실험 BLOCKED**(03A 실데이터 실행 승인 없음). RG: EXP-DO-03A manifest DRAFT 생성만(gate 미실행).

## 실행
```bash
cd exp/exp_do03a_multidisease
PYTHONDONTWRITEBYTECODE=1 ~/ai_env/bin/python evaluation/run_synthetic.py        # 약 8 s, outputs/results_synthetic_<ts>.json + docs/RESULTS_SYNTHETIC.md
cd tests && PYTHONDONTWRITEBYTECODE=1 ~/ai_env/bin/python -m unittest discover -s . -p "test_*.py"   # 58 tests
```
회귀(무수정 재사용 대상): 01B `tests/`(82), 02A `python -m unittest discover -s tests -t tests`(80), 02B `tests/`(88) — 로그 `logs/regress_*`.

## 구성
| 경로 | 내용 |
|---|---|
| md03a/core.py | §6 표준 출력·상태 의미 |
| md03a/module_loader.py | 질병 모듈 파일 로더·모듈별 지식 선택·모듈 지식 해시 |
| md03a/engine.py | 공통 질병 CDSS 엔진(질병·관계 id 하드코딩 없음) |
| md03a/evidence_fusion.py | 독립 근거 묶음(graph_engine union-find 재사용) |
| md03a/integration.py | M1 합집합 / M2 비배타 처분 / M3 판단층 KG·근거 분류·충돌·경고 |
| md03a/patient_graph.py | 환자 판단층 KG(02B PatientKG 위, 확장 관계 5) + 검증기 |
| md03a/conflict_resolution.py, alert_management.py | 충돌 기록, 경고(§8) |
| md03a/baselines_m0.py | M0a(assess_working_dx)·M0b(01B M3)·M0c(PCT) 무수정 호출 + 코드 SHA + 제품 엔진 점검 |
| md03a/guards.py | 02A·02B 실데이터 가드 재사용 |
| disease_modules/copd.yaml, pe.yaml, extra/*.yaml | 질병 모듈(데이터만) |
| scenarios/synthetic_scenarios.py | 합성 시나리오 12 + 변형 5(구조 검증용) |
| evaluation/run_synthetic.py, report.py | 비교·추가 실험 A~F·지표·성능, 보고서 자동 생성 |
| governance/realdata_runner.py | 실데이터 실행기 골격(승인 파일 없으면 exit 3) |
| tools/split_modules.py | relations.yaml disease 필드 기계적 분할 |
| docs/ | EXISTING_AUDIT, M0_DEFINITION, DESIGN, METRICS(계산 전 정의), RELATION_CROSSWALK, DATA_STATUS, M4_BAYES_DESIGN, RESULTS_SYNTHETIC(자동), FINAL_REPORT(§17) |
| outputs/ | 결과 JSON(최종: results_synthetic_20261124_200430.json, 앞선 4개는 수정 전 실행 보존), e3_pe_minus_R035.yaml(실험 E3 임시 모듈) |

외부 변경: `exp_do02_common/CONTRACT_CHANGES.md` 에 03A 제안 절 추가(계약 파일 수정 없음), `.research-guardian/experiments/EXP-DO-03A/manifest.yaml` 생성·current 를 EXP-DO-03A 로 변경(rg.py new-exp 동작).
