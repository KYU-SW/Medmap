"""87회차 의사 발화 파싱 시험 사례(합성). 작성자 = 파서 작성자(같은 모델) — 독립 정답 아님, 개발용·회귀용.
DEV: 파서 수정 중 보는 사례. HOLDOUT: 파서 수정이 끝날 때까지 결과를 보지 않고 마지막에 한 번만 채점(같은 시각에 작성, 이후 수정 금지).
정답 형식: j = (질환 코드, 단계) 또는 None · obs = {코드: 극성 또는 값} (코드 = b09_code·b09_test·finding_code·vital) · absent_codes = 나오면 안 되는 코드.
값 정답: 범주는 문자열, 수치는 float. 극성 정답: "PRESENT"/"ABSENT"/"UNCERTAIN".
"""

DEV = [
    {"id": "d01", "u": "흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT", "MM:CC_DYSPNEA": "PRESENT", "OBS:DDIMER_INTERPRETATION": "POSITIVE"}},
    {"id": "d02", "u": "CT angio에서 분절 폐동맥에 filling defect 보여서 PE로 진단합니다. 심근경색은 아닌 것 같아요",
     "j": ("MM:PE", "CONFIRMED"), "obs": {"OBS:CTPA_RESULT": "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT"}, "ruled_out": ["MM:MYOCARDIAL_INFARCTION"]},
    {"id": "d03", "u": "NT-proBNP 3500 pg/mL, EF 35%, 양측 하지 부종 있어서 급성 심부전 생각합니다",
     "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"NTPROBNP": 3500.0, "OBS:LVEF": 35.0, "FIND:LEG_SWELLING": "PRESENT"}},
    {"id": "d04", "u": "기침 가래 심해지고 열 38.5도, 흉부 X-ray에서 우하엽 침윤 보여서 폐렴으로 보고 치료하겠습니다",
     "j": ("MM:PNEUMONIA", "WORKING"), "obs": {"MM:CC_COUGH": "PRESENT", "OBS:CHEST_IMAGING_PNEUMONIA": "NEW_INFILTRATE", "TEMP": 38.5, "FIND:FEVER": "PRESENT"}},
    {"id": "d05", "u": "트로포닌 0.5 ng/mL로 상승했고 ST 분절 상승 있어서 STEMI 의심, r/o 대동맥 박리",
     "j": ("MM:MYOCARDIAL_INFARCTION", "SUSPECTED"), "obs": {"TROPONIN_I_HS": 0.5, "MM:NEW_ISCHAEMIC_ECG_CHANGES": "PRESENT"}},
    {"id": "d06", "u": "호흡곤란, 객혈은 없음. 폐렴 의심",
     "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {"MM:CC_DYSPNEA": "PRESENT", "MM:CC_HEMOPTYSIS": "ABSENT"}},
    {"id": "d07", "u": "어머니가 기침을 해요. 환자는 열이 없었는데 어제부터 숨이 차요. 심부전 의심",
     "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"FIND:FEVER": "ABSENT", "MM:CC_DYSPNEA": "PRESENT"}, "absent_codes": ["MM:CC_COUGH"]},
    {"id": "d08", "u": "혈압 85/50, 맥박 120, 산소포화도 88% 입니다. 폐색전증 가능성 높아요",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"BP": 85.0, "HR": 120.0, "SPO2": 88.0}},
    {"id": "d09", "u": "CTPA 정상이고 임상 확률 낮아서 폐색전증 배제합니다",
     "j": ("MM:PE", "RULED_OUT"), "obs": {"OBS:CTPA_RESULT": "NORMAL", "OBS:PE_CLINICAL_PROBABILITY": "LOW"}},
    {"id": "d10", "u": "COPD 환자인데 호흡곤란 악화, 가래 증가해서 COPD 급성 악화로 생각",
     "j": ("MM:COPD_EXACERBATION", "SUSPECTED"), "obs": {"MM:HX_COPD_DIAGNOSED": "PRESENT", "MM:DYSPNEA_WORSENING": "PRESENT", "MM:COUGH_SPUTUM_INCREASE": "PRESENT"}},
    {"id": "d11", "u": "열이 삼십팔 도 반이고 디다이머 천이백 나왔어요. 폐색전증 의심",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"TEMP": 38.5, "DDIMER": 1200.0, "FIND:FEVER": "PRESENT"}},
    {"id": "d12", "u": "쥐어짜는 흉통 30분 지속, 고감도 트로포닌 I 85 ng/L, 심근경색 의심",
     "j": ("MM:MYOCARDIAL_INFARCTION", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT", "TROPONIN_I_HS": 85.0}},
    {"id": "d13", "u": "기좌호흡이랑 야간 호흡곤란, 경정맥 팽대 있고 BNP 850으로 심부전 생각합니다",
     "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"FIND:ORTHOPNEA": "PRESENT", "FIND:PND": "PRESENT", "FIND:JVD": "PRESENT", "BNP": 850.0}},
    {"id": "d14", "u": "왼쪽 다리가 붓고 종아리 통증, 최근 수술 받았고 맥박 115, 폐색전증 의심",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"FIND:UNILATERAL_LEG_SWELLING": "PRESENT", "FIND:RECENT_SURGERY_OR_IMMOBILISATION": "PRESENT", "HR": 115.0}},
    {"id": "d15", "u": "흉통은 없고 호흡곤란만 있어요. 심부전 의심. 폐색전증은 아닌 것 같아요",
     "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "ABSENT", "MM:CC_DYSPNEA": "PRESENT"}, "ruled_out": ["MM:PE"]},
    {"id": "d16", "u": "pneumonia r/o, CRP 120, WBC 15000, 흉부 사진 consolidation",
     "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {"CRP": 120.0, "WBC": 15000.0, "OBS:CHEST_IMAGING_PNEUMONIA": "NEW_INFILTRATE"}},
    {"id": "d17", "u": "DVT 병력 있고 객혈 있어서 PE 감별 필요합니다",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"MM:HX_VTE": "PRESENT", "MM:CC_HEMOPTYSIS": "PRESENT"}},
    {"id": "d18", "u": "당뇨 있고 흡연 30갑년, 호흡곤란 악화로 COPD 악화 의심합니다",
     "j": ("MM:COPD_EXACERBATION", "SUSPECTED"), "obs": {"MM:HX_RISK_EXPOSURE": "PRESENT", "MM:DYSPNEA_WORSENING": "PRESENT"}},
    {"id": "d19", "u": "x-ray는 깨끗하고 열도 없어서 폐렴은 아닌 것 같습니다",
     "j": ("MM:PNEUMONIA", "RULED_OUT"), "obs": {"OBS:CHEST_IMAGING_PNEUMONIA": "NO_INFILTRATE", "FIND:FEVER": "ABSENT"}},
    {"id": "d20", "u": "숨이 차고 기좌호흡 있어요. 심부전 의심합니다",
     "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"MM:CC_DYSPNEA": "PRESENT", "FIND:ORTHOPNEA": "PRESENT"}},
]

HOLDOUT = [
    {"id": "h01", "u": "환자분 이틀 전부터 가슴 답답하고 숨찬 증상으로 오셨고 디다이머 2.1 ug/mL FEU로 높아서 폐색전증 r/o 합니다",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT", "MM:CC_DYSPNEA": "PRESENT", "DDIMER": 2.1}},
    {"id": "h02", "u": "심초음파에서 EF 25%, 좌심실 확장 있고 NT-proBNP 8000이라 심부전으로 진단합니다",
     "j": ("MM:HEART_FAILURE", "CONFIRMED"), "obs": {"OBS:LVEF": 25.0, "MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED": "PRESENT", "NTPROBNP": 8000.0}},
    {"id": "h03", "u": "고열 39도, 오한, 누런 가래 많아졌고 CXR 좌하엽 경화 소견. CAP로 보고 항생제 시작합니다",
     "j": ("MM:PNEUMONIA", "WORKING"), "obs": {"TEMP": 39.0, "FIND:CHILLS": "PRESENT", "OBS:CHEST_IMAGING_PNEUMONIA": "NEW_INFILTRATE"}},
    {"id": "h04", "u": "흉통 없고, 트로포닌 정상, 심전도 변화 없어서 심근경색은 배제합니다",
     "j": ("MM:MYOCARDIAL_INFARCTION", "RULED_OUT"), "obs": {"MM:CC_CHEST_PAIN": "ABSENT", "MM:NEW_ISCHAEMIC_ECG_CHANGES": "ABSENT"}},
    {"id": "h05", "u": "아버지가 심근경색 있었고, 본인은 흉통이 30분째 지속돼서 ACS 의심합니다",
     "j": ("MM:MYOCARDIAL_INFARCTION", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT"}, "absent_codes": []},
    {"id": "h06", "u": "맥박 백십, 호흡수 이십육, 산소포화도 구십 퍼센트, 폐색전증 의심되고 CT 찍어봅시다",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"HR": 110.0, "RR": 26.0, "SPO2": 90.0}},
    {"id": "h07", "u": "실신으로 왔고 혈역학적으로 불안정해요. 고위험 폐색전증 의심",
     "j": ("MM:PE", "SUSPECTED"), "obs": {"MM:CC_SYNCOPE": "PRESENT", "MM:HAEMODYNAMIC_INSTABILITY": "PRESENT"}},
    {"id": "h08", "u": "기침은 있는데 가래는 없고 열도 안 나요. 폐렴 가능성은 낮아 보입니다",
     "j": ("MM:PNEUMONIA", "RULED_OUT"), "obs": {"MM:CC_COUGH": "PRESENT", "FIND:FEVER": "ABSENT"}},
    {"id": "h09", "u": "BNP 40 pg/mL로 낮아서 심부전은 아닌 것 같고 COPD 악화 쪽으로 생각합니다",
     "j": ("MM:COPD_EXACERBATION", "SUSPECTED"), "obs": {"BNP": 40.0}, "ruled_out": ["MM:HEART_FAILURE"]},
    {"id": "h10", "u": "V/Q 스캔 고확률 나와서 폐색전증 확진",
     "j": ("MM:PE", "CONFIRMED"), "obs": {"OBS:VQ_SCAN_RESULT": "HIGH_PROBABILITY"}},
]

# 심사(silent-failure-hunter, 2026-12-09)가 찾은 결함 재현 사례 — 수정 전 실패 확인 후 고침(개발용)
ADV = [
    {"id": "a01", "u": "폐색전증 의심 안 합니다 폐렴으로 생각합니다", "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {}, "ruled_out": ["MM:PE"]},
    {"id": "a02", "u": "폐색전증 배제 못 합니다", "j": ("MM:PE", "SUSPECTED"), "obs": {}, "absent_codes": ["MM:PE"]},
    {"id": "a03", "u": "어머니가 폐색전증 병력 있어서 폐색전증 의심합니다", "j": ("MM:PE", "SUSPECTED"), "obs": {}, "absent_codes": ["MM:HX_VTE"]},
    {"id": "a04", "u": "열 삼십팔 점 오도, 기침 있고 폐렴 의심", "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {"TEMP": 38.5, "MM:CC_COUGH": "PRESENT"}},
    {"id": "a05", "u": "이삼일 전부터 기침이 심해졌고 폐렴 의심", "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {"MM:CC_COUGH": "PRESENT"}, "text_must_not": ["23 일"]},
    {"id": "a06", "u": "혈압은 아침에 140에 90, 심부전 의심", "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"BP": 140.0}},
    {"id": "a07", "u": "호흡곤란 없다고 했는데 지금은 있어요. 심부전 의심", "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"MM:CC_DYSPNEA": "PRESENT"}},
    {"id": "a08", "u": "일이 많아서 피곤하다고 하고 숨이 차요, 사이에 흉통은 없었어요. 심부전 의심", "j": ("MM:HEART_FAILURE", "SUSPECTED"),
     "obs": {"MM:CC_DYSPNEA": "PRESENT", "MM:CC_CHEST_PAIN": "ABSENT"}, "text_must_not": ["12 많", "42에"]},
    {"id": "a09", "u": "심근경색은 생각 안 해요, 흉통 있고 폐색전증 의심", "j": ("MM:PE", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT"}, "ruled_out": ["MM:MYOCARDIAL_INFARCTION"]},
]

# 2차 심사 적대 발화(이중 부정·문장 끝 '배제')
ADV2 = [
    {"id": "b01", "u": "PE 아닌 것 같진 않아요, 폐색전증 의심", "j": ("MM:PE", "SUSPECTED"), "obs": {}},
    {"id": "b02", "u": "흉통 없지 않고 호흡곤란도 있음, 심근경색 의심", "j": ("MM:MYOCARDIAL_INFARCTION", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT", "MM:CC_DYSPNEA": "PRESENT"}},
    {"id": "b03", "u": "흉통 없진 않아요 폐렴 의심", "j": ("MM:PNEUMONIA", "SUSPECTED"), "obs": {"MM:CC_CHEST_PAIN": "PRESENT"}},
    {"id": "b04", "u": "호흡곤란 없는 건 아니에요 심부전 의심", "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {"MM:CC_DYSPNEA": "PRESENT"}},
    {"id": "b05", "u": "디다이머 0.5 ug/ml FEU 정상 범위라 폐색전증 배제", "j": ("MM:PE", "RULED_OUT"), "obs": {"DDIMER": 0.5}},
    {"id": "b06", "u": "폐색전증 배제함", "j": ("MM:PE", "RULED_OUT"), "obs": {}},
]

# 90회차 추가(브라우저 점검에서 발견: '폐렴으로 봅니다'를 판단으로 못 읽음) — 수정 전에 작성
ADV3 = [
    {"id": "c01", "u": "폐렴으로 봅니다", "j": ("MM:PNEUMONIA", "WORKING"), "obs": {}},
    {"id": "c02", "u": "심부전으로 보입니다", "j": ("MM:HEART_FAILURE", "WORKING"), "obs": {}},
    {"id": "c03", "u": "폐색전증으로 판단합니다", "j": ("MM:PE", "WORKING"), "obs": {}},
    {"id": "c04", "u": "폐렴으로 보기 어렵고 심부전 의심", "j": ("MM:HEART_FAILURE", "SUSPECTED"), "obs": {}},
]
