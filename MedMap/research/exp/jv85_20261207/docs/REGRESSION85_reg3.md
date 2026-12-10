# 85회차 누적 회귀 시험 — reg3

시험 수 302 · 실패 1 · 설명되지 않은 실패 0 · 결함 등록부 43/43 통과

| 결함 | 잘못된 동작 | 담당 함수 | 시험(상태) | 판정 |
|---|---|---|---|---|
| D85-01 | 진단 기준 NOT_MET 전이를 반박(ref=True)으로 처리 → STRONG 구별 | jv/bidir.py effect·classify_pair | test_r85::D85-01(PASS)<br>test_r85::D85-01b(PASS)<br>test_r85::D85-01c(PASS) | PASS |
| D85-02 | A=의심 계기·B=관계 미확인 → STRONG/FAVORS_CURRENT | jv/bidir.py classify_pair·relation_known | test_r85::D85-02(PASS)<br>test_r85::D85-02b(PASS)<br>test_r85::D85-02c(PASS) | PASS |
| D85-03 | 질문+방법불명 경로와 질문+검사 경로 → '모든 경로 검사 필요(C)' | jv/acquire.py path_resolvability·classify_path | test_r85::D85-03(PASS)<br>test_r85::D85-03b(PASS)<br>test_r85::D85-03c(PASS) | PASS |
| D85-04 | 미시행(NOT_DONE)·주문됨 검사를 '이미 시행된 결과 대기'로 처리 | vcore/record.py canonical_test_state · bidir.candi | test_r85::D85-04(PASS)<br>test_r85::D85-04b(PASS)<br>test_r85::D85-04c(PASS)<br>test_r85::D85-04d(PASS) | PASS |
| D85-05 | 동반 질환 기준 이미 충족인데 해결 가능성 'E 결정 불가' | jv/acquire.py plan(문제별 상황) | test_r85::D85-05(PASS) | PASS |
| D85-06 | 수치 경계값(=6.5) 응답 누락 · 참고범위+수치 결합 무시 · 중점 분류 | vcore/mds.py num_cmp·num_partition · jv/bidir.py a | test_r85::D85-06(PASS)<br>test_r85::D85-06b(PASS)<br>test_r85::D85-06c(PASS)<br>test_r85::D85-06d(PASS)<br>test_r85::D85-06e(PASS) | PASS |
| D85-07 | BNP·NT-proBNP 조건 정의 없음 → 검사 결과로 심부전 기준 충족 불가 | knowledge/diseases/heart_failure.yaml · vcore/b09_ | test_r85::D85-07(PASS)<br>test_r85::D85-07b(PASS)<br>test_r85::D85-07c(PASS)<br>test_r85::D85-07d(PASS)<br>test_r85::D85-07e(PASS)<br>test_r85::D85-07f(PASS)<br>test_r85::D85-07g(PASS) | PASS |
| D85-08 | 검사 적용 조건을 무시해도 시험이 실패하지 않음(지식상 적용 조건이 결과에 영향 없음) | knowledge/diseases/t2d.yaml(I4 requires_absent) ·  | test_r85::D85-08(PASS)<br>test_r85::D85-08b(PASS) | PASS |
| R21-01 | 시간대 문자열과 날짜 객체 비교 결과 불일치 | vcore/timepolicy.py cmp | test_p0_defects::3-1a(PASS)<br>test_p0_defects::3-1c(PASS)<br>test_p0_defects::3-1d(PASS) | PASS |
| R21-02 | 시간대 미확인 비교를 확정 비교 | vcore/timepolicy.py | test_p0_defects::3-1e(PASS)<br>test_followup_v2::N4(PASS)<br>test_followup_v2::E4(PASS) | PASS |
| R21-03 | 관측·결과 시각 순서 오류를 유효 근거로 | vcore/timepolicy.py ORDER_INVALID·UNVERIFIABLE | test_p0_defects::3-2a(PASS)<br>test_p0_defects::3-2c(PASS)<br>test_integration::16(PASS)<br>test_followup_v2::N2(PASS) | PASS |
| R21-04 | 미래 정보 유입 | vcore/evidence.py after_judgment | test_v02::A4(PASS)<br>test_acquire84::K12(PASS)<br>test_followup_v2::O4(PASS) | PASS |
| R21-05 | 판단 시점 이후 검사 결과를 당시 근거로 | vcore/factcheck.py | test_v02::A5(PASS)<br>test_v03::X2(PASS) | PASS |
| R21-06 | 가족·환자 관측 혼동 | vcore/record.py FAMILY | test_v02::A1(PASS)<br>test_v02::A3(PASS)<br>test_v02::A3.1(PASS)<br>test_p0_defects::3-3c(PASS) | PASS |
| R21-07 | 검사 단위 변환 오류 | vcore/instances.py to_unit | test_v02::A12(PASS)<br>test_v02::A13(PASS)<br>test_integration::19(PASS)<br>test_catalog::단위(PASS) | PASS |
| R21-08 | 동일 검체 중복을 독립 결과로 | vcore/instances.py | test_p0_defects::3-3e(PASS)<br>test_followup_v2::O2(PASS)<br>test_followup_v2::E2(PASS) | PASS |
| R21-09 | 검사 결과 정정을 독립 결과로 | vcore/instances.py | test_v02::A10(PASS)<br>test_p0_defects::3-3f(PASS)<br>test_followup_v2::O1(PASS) | PASS |
| R21-10 | 독립 반복 검사 판정 오류 | jv/followup.py find_followup_v2 | test_p0_defects::3-3g(PASS)<br>test_followup_v2::O6(PASS) | PASS |
| R21-11 | 이전 유효 검사 부재를 반복 검사로 | jv/followup.py | test_followup_v2::N3(PASS)<br>test_p0_defects::3-3a(PASS)<br>test_p0_defects::3-3b(PASS) | PASS |
| R21-12 | 검사 대기와 미시행 혼동 | vcore/record.py canonical_test_state | test_acquire84::K18(PASS)<br>test_r85::D85-04(PASS)<br>test_r85::D85-04b(PASS)<br>test_v03::Q10(PASS) | PASS |
| R21-13 | 의료진 가설을 환자 관측으로 | vcore/b10_adapter.py build_request | test_v02::B1(PASS)<br>test_v02::A21(PASS) | PASS |
| R21-14 | 의료진 인용 근거가 자기 근거를 지지(순환) | vcore/factcheck.py·argumentation | test_argumentation::H1(PASS)<br>test_v03::Q19(PASS) | PASS |
| R21-15 | 미확인을 음성으로 | vcore/record.py·criteria_logic | test_v02::A14(PASS)<br>test_v03::Q9(PASS)<br>test_v02::D3(PASS) | PASS |
| R21-16 | 진단 기준과 배제 기준 혼동 | vcore/criteria_logic.py criteria·refuting | test_integration::10(PASS)<br>test_v03::Q4(PASS)<br>test_r85::D85-07d(PASS) | PASS |
| R21-17 | 필수조건과 최단 경로 혼동 | vcore/mds.py 필수 조건 | test_roles::H1(PASS)<br>test_roles::H2(PASS)<br>test_roles::R(PASS) | PASS |
| R21-18 | 비특이 소견 과대평가 | jv/validity.py evidence_values | test_integration::2(PASS)<br>test_integration::17(PASS)<br>test_r85::D85-02(PASS) | PASS |
| R21-19 | 지식 부재를 반박·구별 근거로 | jv/bidir.py relation_known·classify_pair | test_r85::D85-02(PASS)<br>test_r85::D85-02b(PASS)<br>test_acquire84::K19(PASS) | PASS |
| R21-20 | 기준 불충족을 질환 구별·배제로 | jv/bidir.py effect | test_r85::D85-01(PASS)<br>test_r85::D85-01b(PASS) | PASS |
| R21-21 | 양쪽 질환 독립 근거 비교 누락(한쪽 지지 = 다른 쪽 반박) | jv/bidir.py classify_pair | test_acquire84::K4(PASS)<br>test_acquire84::K16(PASS)<br>test_r85::D85-02c(PASS) | PASS |
| R21-22 | 공존 가능한 질환을 대체로 | jv/differential.py compare role | test_acquire84::K5(PASS)<br>test_integration::18(PASS) | PASS |
| R21-23 | 수치 조건 경계값 누락 | vcore/mds.py num_partition | test_r85::D85-06(PASS)<br>test_r85::D85-06c(PASS)<br>test_mds::C13(PASS) | PASS |
| R21-24 | 질문으로 해결 가능한 경로를 검사 필요로 | jv/acquire.py | test_r85::D85-03c(PASS)<br>test_acquire84::K6(PASS) | PASS |
| R21-25 | 확인 방법 불명 경로를 검사 필수로 | jv/acquire.py classify_path | test_r85::D85-03(PASS) | PASS |
| R21-26 | 이미 충족된 경로 재질문 | vcore/qvalue.py·acquire | test_v03::Q7(PASS)<br>test_r85::D85-05(PASS) | PASS |
| R21-27 | 검사 적용 조건 무시 | jv/acquire.py 적용 조건 | test_acquire84::K8b(PASS)<br>test_integration::12(PASS)<br>test_r85::D85-08(PASS) | PASS |
| R21-28 | 불필요한 검사 추천 | jv/acquire.py 검사 상태 | test_acquire84::K9(PASS)<br>test_acquire84::K14(PASS)<br>test_evaluator::C5(PASS) | PASS |
| R21-29 | 실제 응답과 가상 응답 혼동 | vcore/core.py reevaluate_conditions | test_v02::D6(PASS)<br>test_v03::Q20(PASS) | PASS |
| R21-30 | 원본 판단 기록 변경 | jv/pipeline.py update2 | test_integration::8(PASS)<br>test_integration::11(PASS)<br>test_acquire84::K13(PASS)<br>test_v02::D4(PASS) | PASS |
| R21-31 | 전체 평가 잘못된 성공 판정(필수+금지 동시) | tools/eval84.py·evaluator | test_evaluator::S3(PASS)<br>test_evaluator::C5(PASS)<br>test_acquire84::K14b(PASS)<br>test_scoring85::(PASS)<br>test_contract85::(PASS) | PASS |
| D85-09 | 기존 시험 X4 의 고장 주입 위치(criteria_b09_bridge._review)가 85회차 호출 경로(b10_adapt | vcore/b10_adapter.py _review85 | test_r85::D85-09(PASS) | PASS |
| D85-10 | BNP 비급성 기준값을 틀리게 바꿔도(35→350) 시험 통과 · 기준 불충족을 배제로 바꾸면 결함 시험이 못 잡음(통합 시험 | tests/test_r85.py | test_r85::D85-07g(PASS)<br>test_r85::D85-01c(PASS) | PASS |
| D85-11 | 로그 폴더 없는 사본에서 기준 실행기 시작 실패 → 기준 평가 전체 실패(변이 결과 14/14 를 허위 검출로 만듦) | vcore/b10_adapter.py _review85 · tools/mutation85. | test_r85::D85-09(PASS) | PASS |
| D85-12 | PE 임상 확률·심부전 급성/비급성 맥락 조건을 질환 근거(직접 진단 근거)로 분류 — 83회차 leaf_roles 누락 +  | knowledge/leaf_roles.yaml · jv/validity.py evidenc | test_r85::D85-12(PASS) | PASS |

## 설명된(기능 아닌) 기존 시험 실패

- test_v03::X4: 고장 주입 위치(criteria_b09_bridge._review)가 85회차 호출 경로(b10_adapter._review85)와 다름 — 현재 경로 주입 시 3조건 모두 참(대체 시험 test_r85::D85-09)

## 설명되지 않은 실패

- 없음

## 묶음별 실행

| 묶음 | 종료 코드 | 초 |
|---|---|---|
| test_p0_defects | 0 | 0.1 |
| test_followup_v2 | 0 | 0.1 |
| test_followup | 0 | 0.1 |
| test_roles | 0 | 0.2 |
| test_argumentation | 0 | 0.1 |
| test_evaluator | 0 | 0.1 |
| test_catalog | 0 | 0.2 |
| test_integration | 0 | 981.1 |
| test_acquire84 | 0 | 435.1 |
| test_mds | 0 | 3.6 |
| test_v02 | 0 | 42.2 |
| test_v03 | 1 | 168.7 |
| test_r85 | 0 | 413.3 |
| test_scoring85 | 0 | 0.0 |
| test_contract85 | 0 | 0.1 |
| test_e2e85 | 0 | 916.4 |
| test_properties | 0 | 4155.3 |
