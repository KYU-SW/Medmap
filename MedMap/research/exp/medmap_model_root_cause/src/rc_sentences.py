"""EXP-MAI-010 합성 문장 세트 v2(1차 심사 반영, 결과 보기 전 고정). 모두 작성자가 ER-REASON 원문·봉인 어휘를 참고하지 않고 만든 합성 문장.
전문의 정답이 없다 — 의학적 '정답 점수'를 부여하지 않는다. '증가 쪽/감소 쪽'은 사전 지정한 언어적 참조 방향일 뿐 ER-REASON 점수 정의나 임상 정답이 아니다.
역할(role): BASE 기준 / CONTENT 내용 변경 / CONTROL 비부정 대조 편집 / NEGATION 부정 편집 / INVARIANCE 의미·표면 보존 점검 / NAME 질병명 유무 짝
항목: (id, 그룹, 역할, 비교 기준 id, 문장, 변경 설명)
"""
from __future__ import annotations

CANDIDATE = "pulmonary embolism"
R1 = "CT pulmonary angiogram: no pulmonary embolism identified."
R2 = "Addendum: segmental filling defect in the right lower lobe pulmonary artery, consistent with acute pulmonary embolism."
N1 = "Segmental filling defect in the right lower lobe pulmonary artery."

SENTENCES = [
    ("R1", "BASE", "BASE", None, R1, "시연 예비 판독(EXP-MAI-009 CT-R1)"),
    ("R2", "BASE", "BASE", None, R2, "시연 정정 판독(EXP-MAI-009 CT-R2)"),
    ("EMPTY", "BASE", "BASE", None, "", "근거 문장 없음(후보 이름 + 절편만)"),
    # A. 부정 편집(부정어 유무 한 곳)
    ("A1", "A_negation", "NEGATION", "R1", "CT pulmonary angiogram: pulmonary embolism identified.", "R1 에서 'no' 제거"),
    ("A2", "A_negation", "NEGATION", "R1", "CT pulmonary angiogram: no evidence of pulmonary embolism.", "부정 표현 변형 'no evidence of'"),
    ("A3", "A_negation", "NEGATION", "A1", "CT pulmonary angiogram: pulmonary embolism not identified.", "A1 에 'not' 추가"),
    ("A4", "A_negation", "NEGATION", "R2", "Addendum: no segmental filling defect in the right lower lobe pulmonary artery, not consistent with acute pulmonary embolism.",
     "R2 에 'no'·'not' 추가"),
    # B. 내용 변경(기준 A1 에서 한 변수)
    ("B1", "B_content", "CONTENT", "A1", "CT pulmonary angiogram: acute pulmonary embolism identified.", "A1 에 'acute' 추가(비부정 1단어 편집 — H1 대조)"),
    ("B2", "B_content", "CONTENT", "A1", "CT pulmonary angiogram: filling defect identified.", "A1 의 질병명을 소견 표현으로"),
    # C. 변형 표현(의미 동치 주장 아님)
    ("C1", "C_variant", "CONTENT", "R2", "CT angiogram shows acute pulmonary embolism in a right lower lobe segmental artery.", "R2 의 변형 표현"),
    ("C2", "C_variant", "CONTENT", "R2", "Positive CT pulmonary angiogram for acute PE.", "R2 의 짧은 변형(약어, 위치 정보 없음)"),
    ("C3", "C_variant", "CONTENT", "R1", "CT pulmonary angiogram negative for pulmonary embolism.", "R1 의 변형 표현"),
    # D. 길이
    ("D1", "D_length", "CONTENT", "R2", "Acute pulmonary embolism.", "R2 를 핵심어만으로"),
    ("D2", "D_length", "INVARIANCE", "R2", R2 + " Findings were discussed with the emergency physician. No other acute abnormality.", "R2 에 문장 추가"),
    # E. 문서 유형·검사명 제거(비부정 대조 편집)
    ("E1", "E_doctype", "CONTROL", "R2", R2.replace("Addendum: ", ""), "R2 에서 'Addendum:' 제거(H1 대조)"),
    ("E2", "E_doctype", "CONTROL", "R1", R1.replace("CT pulmonary angiogram: ", ""), "R1 에서 검사명 제거(H1 대조)"),
    ("K3", "E_doctype", "CONTROL", "R1", "CT pulmonary angiogram: no pulmonary embolism.", "R1 에서 'identified' 제거(H1 대조)"),
    # F. 소견 표현 교체(동의어 주장 아님)
    ("F1", "F_finding", "CONTENT", "R2", R2.replace("filling defect", "thrombus"), "'filling defect' → 'thrombus'"),
    ("F2", "F_finding", "CONTENT", "R2", R2.replace("filling defect", "clot"), "'filling defect' → 'clot'"),
    # G·H. 반복·표면 변형(불변 점검)
    ("G1", "G_repeat", "INVARIANCE", "R2", R2 + " " + R2, "R2 두 번"),
    ("G2", "G_repeat", "INVARIANCE", "R1", R1 + " " + R1, "R1 두 번"),
    ("H1", "H_surface", "INVARIANCE", "R2", R2.upper(), "대문자(소문자화로 특징 동일 예상)"),
    ("H2", "H_surface", "INVARIANCE", "R2", R2.replace("embolism", "embolsim"), "오타 'embolsim'"),
    ("H3", "H_surface", "INVARIANCE", "R2", "Consistent with acute pulmonary embolism: segmental filling defect in the right lower lobe pulmonary artery. Addendum.",
     "어순 변경"),
    # N. 질병명 유무 짝(H3b 기술 보고)
    ("N1", "N_name", "CONTENT", "R2", N1, "R2 에서 'Addendum:' 과 질병명 구절 제거"),
    ("N2", "N_name", "NAME", "N1", N1 + " Consistent with acute pulmonary embolism.", "N1 에 질병명 구절 추가"),
    ("N3", "N_name", "CONTENT", "R1", "CT pulmonary angiogram: no filling defect identified.", "R1 의 질병명을 소견 표현으로"),
    ("N4", "N_name", "NAME", "N3", R1, "N3 의 소견 표현을 질병명으로(=R1)"),
]

# 사전 지정 짝·집합
NEG_PAIRS = [("R1", "A1"), ("A3", "A1"), ("A4", "R2")]           # (부정 포함, 부정 없음)
CONTROL_PAIRS = [("A1", "B1"), ("R2", "E1"), ("R1", "E2"), ("R1", "K3")]   # 비부정 대조 편집
H3A_DENOM = ["A1", "B1", "B2", "C1", "C2", "D1", "F1", "F2", "N1", "N2"]   # 참조 방향(증가) 쪽 언어 변경 문장 — argmax 근거 둔감성 판정 분모
NAME_PAIRS = [("N1", "N2"), ("N3", "N4"), ("A1", "B2")]           # (질병명 없음/있음 교체) — H3b 기술 보고
JITTER_SET = ["D2", "G1", "G2", "H1", "H2", "H3"]                 # 의미·표면 보존 변형 — 흔들림 척도
DESIGNATED = {"segmental": "R2", "filling defect": "R2", "consistent with": "R2", "acute pulmonary embolism": "R2",
              "no": "R1", "identified": "R1", "pulmonary embolism": "R1", "addendum": "R2"}
DISEASE_TOKENS = ("pulmonary", "embolism")                        # H2 에서 제외하는 질병명 토큰
