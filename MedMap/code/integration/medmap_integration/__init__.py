"""MedMap 통합 계층(TRACK B, 2026-11-23). 기존 제품 코드(medmap/)와 팀원 환자 앱 코드를 수정하지 않고 옆에 붙인다.

- mm_crypto: 팀 환자 앱 MM1/MM2/MM2F 암호 형식의 Python 판(교차 구현 검증용).
- mm2_schema: MM2 구조화 인계(ClinicalHandoffV2) 검사·wire 복원·digest 재계산(팀 TS 규칙 그대로).
- mm2_to_session: MM2 → 제품 세션 medmap-session-v1 변환(미확인≠음성 보존, 매핑 불가 항목 명시 보고).
- api_integration / app: 제품 API 에 변환 endpoint 를 붙인 별도 앱(원본 api.py 무수정).
- research_panel(P3), lab_results(P4): 설계·검증 함수 수준 인터페이스. 제품 완성 기능 아님.
"""
