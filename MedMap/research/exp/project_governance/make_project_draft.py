"""프로젝트 기록 '초안' 생성(관문은 초안을 읽지 않는다). 사실·근거 항목은 공식 원문 확인 결과와 사용자가 지시문에 적은 연구 특성으로 채우고,
사용자 확인 항목(confirmed_by_user·confirmed_at·user_statement·data_access 의 true)은 비워 둔다."""
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import governance_project as GP  # noqa: E402

d = {
    "record_type": "MEDMAP_PROJECT_DATA_GOVERNANCE", "version": 1, "created": "2026-11-30",
    "project": "MedMap TRACK A 연구 — 기존 비식별 MIMIC 계열 자료 후향 분석",
    "user_statement": "", "_user_statement_to_type": GP.USER_STATEMENT, "confirmed_by_user": None, "confirmed_at": "",
    "data_access": {"physionet_credentialed": None, "required_training_completed": None, "dua": "PhysioNet Credentialed Health Data Use Agreement(MIMIC-IV 3.1 view-dua, 2026-11-30 확인)",
                    "dua_obligations_checked": ["재식별 시도 금지(1)", "개인·기관 신원 노출 방지(2)", "접근 공유 금지(3)", "물리·전자 보안(4)", "식별 가능 정보 발견 시 PHI-report@physionet.org 신고(5)",
                                                "과학 연구 목적 사용(6)", "인간대상연구 보호·HIPAA 교육 이수(7)", "신청 시 일반 목적 기재(8)", "결과 공개 시 코드 공개(9)", "종료 후에도 의무 유지(10)"],
                    "dua_irb_clause": "없음 — IRB·윤리 승인 조항 확인 안 됨(2026-11-30 원문)"},
    "research_purpose": "기본 CDSS 연구: 의사 잠정 진단 검토를 위한 환자 정보·검사 해석·질병 지식 규칙의 실제 자료 적용 가능성·성능(DEV) 분석. 실제 진료 적용 없음",
    "study_characteristics_user_stated": ["신규 환자 모집 없음", "환자 직접 접촉 없음", "새로운 의료행위 없음", "개인 재식별 시도 없음", "실제 환자 치료에 적용하지 않음",
                                          "보호된 로컬 환경에서 분석", "외부에는 보호된 통계 집계만 공개"],
    "allowed_datasets": ["MIMIC-IV 3.1 hosp", "MIMIC-IV-ED 2.2", "MIMIC-IV-Ext-PE 1.0.0 DEV", "MIMIC-IV-Note 2.2 radiology (charttime·storetime only"],
    "privacy_conditions": ["환자 식별자는 메모리 안에서만, 봉인 출력은 개수·집계만", "공개본 1~9 칸·차분·보완 가림 + 기계 점검", "이전 공개본과 역산 가능성 점검"],
    "local_analysis": "WSL 로컬 + 봉인 폴더(권한 700), 실행기 표준출력 한 줄(출력 격리 검증)",
    "external_transfer": "환자 원본·환자별 결과의 외부 AI·서비스 전송 금지. 공개 가림 집계·코드·합성 자료만",
    "test_protection": "Ext-PE TEST 분할 읽자마자 버림·세지 않음, PE 참조 라벨 사용 금지(라벨 쓰는 실험은 별도 사전 등록), 기존 봉인 평가 자료 접근 금지",
    "ethics": {
        "sources": ["생명윤리 및 안전에 관한 법률 제2조 제1호·제15조(시행 2025-10-01, 국가법령정보센터 2026-11-30 열람)",
                    "같은 법 시행규칙 제2조(인간대상연구의 범위)·제13조(심의면제, 제1항 제3호 '기존의 자료나 문서를 이용하는 연구')(시행 2025-12-03)",
                    "PhysioNet Credentialed Health Data Use Agreement(IRB 조항 없음)"],
        "assessment": "시행규칙 제2조 ①: 인간대상연구 = 물리적 개입·상호작용·개인 식별 정보 이용 연구. 비식별 자료 후향 분석은 비해당 가능성. 해당하더라도 제13조 ①3 '기존 자료 이용 연구'는 심의면제 대상이 될 수 있음(면제 확인 주체는 법 제15조②·기관 규정)",
        "category": "인간대상연구 비해당 가능성(법령 해석 — 공식 판정 아님)",
        "irb_approval": "NOT_OBTAINED", "irb_exemption": "NOT_OBTAINED",
        "institution_rule": "UNCONFIRMED",
        "blocking_requirement_identified": False,
        "blocking_note": "법령·DUA 에서 이 범위 분석의 실행 전 IRB 승인 의무를 확인하지 못함. 소속 기관 자체 규정은 미확인(그대로 기록) — 확인되면 갱신"},
    "re_review_triggers": {"new_dataset": "프로젝트 허용 목록 밖 데이터셋", "out_of_scope_info": "허용 범위 밖 의료정보(예: 판독문 본문·약물 표)", "identifiable_info": "식별 가능 의료정보",
                           "new_recruitment": "신규 환자 모집", "clinician_or_patient_experiment": "의료진·환자 대상 실험", "external_transfer": "외부 시스템으로 의료정보 전송",
                           "clinical_use": "실제 임상 적용"},
}
(Path(__file__).resolve().parent / "PROJECT_DATA_GOVERNANCE_DRAFT.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print("PROJECT_DRAFT_WRITTEN (승인·확인 아님)")
