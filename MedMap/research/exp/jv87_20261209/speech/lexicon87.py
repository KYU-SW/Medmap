"""87회차: 한국어(영어 혼용) 의사 발화 → 판단 엔진 입력 어휘.

대상 어휘 = 엔진 지식 묶음(knowledge/diseases/*.yaml)의 질환·관찰 코드(MM:*, OBS:*) + 검사 카탈로그(b05·b09) 개념.
패턴은 정규식(소문자·공백 정규화 후 적용). 긴 패턴이 먼저 맞도록 parse87 이 길이순으로 정렬한다.
의학적 판정(임계값)은 여기서 하지 않는다 — 값은 그대로 엔진에 넘기고 판정은 엔진 기준(출처 있는 YAML)이 한다.
예외: 범주형 관찰(OBS:*)은 의사 발화의 범주 표현을 그 범주값으로만 옮긴다.
"""

# ---------------- 질환(판단 대상) ----------------
# key = 엔진 질환 개념. en = B19 영어 연결(대안·지식 그래프용). hx = 과거력으로 말할 때 대응 관찰 코드(있으면).
DISEASES = {
    "MM:PE": {"en": "pulmonary embolism", "hx": "MM:HX_VTE",
              "pat": [r"급성\s*폐색전증", r"폐색전증", r"폐\s*색전", r"폐동맥\s*색전증?", r"\bpte\b", r"\bpe\b", r"pulmonary\s+embolism", r"\bpthe\b"]},
    "MM:HEART_FAILURE": {"en": "heart failure", "hx": None,
                         "pat": [r"급성\s*심부전", r"울혈성\s*심부전", r"심부전", r"심장\s*기능\s*상실", r"\bchf\b", r"\bahf\b", r"\badhf\b", r"\bhf\b", r"heart\s+failure"]},
    "MM:PNEUMONIA": {"en": "pneumonia", "hx": "MM:HX_RECURRENT_LRTI",
                     "pat": [r"지역\s*사회\s*획득\s*폐렴", r"폐렴", r"\bcap\b", r"pneumonia"]},
    "MM:MYOCARDIAL_INFARCTION": {"en": "acute myocardial infarction", "hx": None,
                                 "pat": [r"급성\s*심근\s*경색증?", r"심근\s*경색증?", r"\bnstemi\b", r"\bstemi\b", r"\bami\b", r"\bmi\b", r"myocardial\s+infarction",
                                         r"급성\s*관상\s*동맥\s*증후군", r"\bacs\b"]},
    "MM:COPD_EXACERBATION": {"en": "copd exacerbation", "hx": None,
                             "pat": [r"copd\s*(?:급성\s*)?악화", r"만성\s*폐쇄성\s*폐\s*질환\s*(?:급성\s*)?악화", r"copd\s*exacerbation", r"\baecopd\b", r"copd\s*ae\b"]},
    "MM:COPD": {"en": "chronic obstructive pulmonary disease", "hx": "MM:HX_COPD_DIAGNOSED",
                "pat": [r"만성\s*폐쇄성\s*폐\s*질환", r"\bcopd\b", r"폐기종"]},
    "MM:LUNG_CANCER": {"en": "lung cancer", "hx": None,
                       "pat": [r"원발성\s*폐암", r"비소세포\s*폐암", r"소세포\s*폐암", r"폐암", r"lung\s+cancer", r"\bnsclc\b", r"\bsclc\b"]},
    "MM:T2D": {"en": "type 2 diabetes mellitus", "hx": None,
               "pat": [r"제?\s*2\s*형\s*당뇨병?", r"당뇨병", r"당뇨", r"\bt2dm?\b", r"\bdm\b", r"diabetes"]},
    "MM:IRON_DEFICIENCY_ANEMIA": {"en": "iron deficiency anemia", "hx": None,
                                  "pat": [r"철\s*결핍성?\s*빈혈", r"\bida\b", r"iron\s+deficiency\s+an(?:a)?emia"]},
    "MM:IRON_DEFICIENCY": {"en": "iron deficiency", "hx": None, "pat": [r"철\s*결핍", r"iron\s+deficiency"]},
    # 감별·동반에만 쓰이는 질환(엔진 기준 묶음 없음 — 판단으로 들어오면 B19 일반 경로)
    "MM:AORTIC_DISSECTION": {"en": "aortic dissection", "hx": None, "pat": [r"대동맥\s*박리", r"aortic\s+dissection"]},
    "MM:PNEUMOTHORAX": {"en": "pneumothorax", "hx": None, "pat": [r"기흉", r"pneumothorax"]},
    "MM:TAKOTSUBO": {"en": "takotsubo cardiomyopathy", "hx": None, "pat": [r"타코츠보", r"takotsubo"]},
    "MM:CKD": {"en": "chronic kidney disease", "hx": "MM:CKD", "pat": [r"만성\s*신장\s*병", r"만성\s*신부전", r"만성\s*콩팥\s*병", r"\bckd\b"]},
    "MM:AKI": {"en": "acute kidney injury", "hx": None, "pat": [r"급성\s*신\s*손상", r"급성\s*신부전", r"\baki\b"]},
    "DVT": {"en": "deep vein thrombosis", "hx": "MM:HX_VTE", "pat": [r"심부\s*정맥\s*혈전증?", r"\bdvt\b"]},
}

# ---------------- 판단 단계 ----------------
STAGE_CUES = [  # (정규식, 단계) — 질환 언급 뒤 같은 절 안에서 찾음. 앞쪽 목록이 우선.
    (r"아닌\s*것\s*같(?:진|지는|지\s*않|진\s*않)|아니(?:라고|라곤)\s*(?:보기|하기)\s*어렵|배제\s*(?:를\s*)?(?:못|할\s*수\s*없|하기\s*어렵|안\s*됨|안\s*돼)|못\s*배제|배제\s*불가|감별\s*(?:이\s*)?필요|r\s*/\s*o\s*필요|확인\s*(?:이\s*)?필요", "SUSPECTED"),
    (r"배제\s*(?:됨|했|합니다|해|할\s*수|된|함|하겠|하자|하려|할\s*(?:게|께|거|예정|계획)|\s*$|\s*[,.;])|룰\s*아웃\s*(?:됐|됨|했)|ruled?\s*out|아닌\s*것\s*같|아니(?:다|에요|야|라고|고|네)|가능성\s*(?:은\s*)?(?:낮|없)|제외\s*(?:됨|했|합니다)|빼도\s*될", "RULED_OUT"),
    (r"확진|진단\s*(?:됨|했|합니다|하겠|내렸|됐)|확정|맞(?:습니다|네요|아요|다)|으로\s*진단|로\s*진단|confirmed", "CONFIRMED"),
    (r"으?로\s*보고\s*치료|치료\s*시작|working|워킹|잠정|추정\s*진단|로\s*보고|으?로\s*(?:봅니다|봐요|봅시다|보입니다|보여요|보이네요|보겠습니다)|으?로\s*판단(?:합니다|됩니다|돼요|했습니다|해요)?", "WORKING"),   # 90회차: '폐렴으로 봅니다·보입니다·판단합니다'
    (r"의심|생각|가능성|r\s*/\s*o|룰\s*아웃|rule\s*out|고려|같(?:다|아요|습니다|은데)|추정|염두|감별|suspect|가\s*능|봐야", "SUSPECTED"),
]
HISTORY_CUES = r"병력|과거력|기왕력|앓았|있었던|진단\s*받|진단받|치료\s*받았|history|\bhx\b|예전에|과거에|전에\s*있"

# ---------------- 증상·소견(MM 코드) ----------------
# en = B19 연결용 영어(cid). cat = 엔진에서의 성격(참고).
FINDINGS = {
    "MM:CC_CHEST_PAIN": {"en": "chest pain", "pat": [r"흉통", r"가슴\s*(?:이|가|쪽이?|부위가?)?\s*(?:아프|아파|통증|뻐근|조이|쥐어짜|답답|압박|무겁)", r"가슴\s*통증", r"chest\s*pain", r"\bcp\b"]},
    "MM:CC_DYSPNEA": {"en": "dyspnea", "pat": [r"호흡\s*곤란", r"숨\s*(?:이|가)?\s*(?:차|찬|찼|가쁘|가빠|막|답답)", r"숨\s*참", r"\bdoe\b", r"dyspn(?:o)?ea", r"\bsob\b", r"shortness\s+of\s+breath", r"호흡\s*(?:이|가)?\s*(?:힘들|불편)"]},
    "MM:DYSPNEA_WORSENING": {"en": "dyspnea worsening", "pat": [r"호흡\s*곤란\s*(?:이|가)?\s*(?:악화|심해|증가|늘)", r"숨\s*(?:이|가)?\s*(?:더|점점)\s*차", r"평소보다\s*숨"]},
    "MM:CC_HEMOPTYSIS": {"en": "hemoptysis", "pat": [r"객혈", r"피\s*(?:가)?\s*섞인\s*(?:가래|기침|객담)", r"혈담", r"hemoptysis", r"haemoptysis"]},
    "MM:CC_SYNCOPE": {"en": "syncope", "pat": [r"전?\s*실신", r"기절", r"의식\s*(?:을\s*)?(?:잃|소실)", r"쓰러졌", r"syncope", r"\bloc\b"]},
    "MM:CC_COUGH": {"en": "cough", "pat": [r"기침", r"\bcough\b"]},
    "MM:WORSENING_COUGH": {"en": "cough worsening", "pat": [r"기침\s*(?:이|가)?\s*(?:악화|심해|늘|증가)"]},
    "MM:COUGH_SPUTUM_INCREASE": {"en": "sputum increased", "pat": [r"(?:가래|객담)\s*(?:양\s*)?(?:이|가)?\s*(?:증가|늘|많아|심해)", r"화농성\s*(?:가래|객담)", r"purulent\s+sputum"]},
    "MM:CHRONIC_COUGH_OR_SPUTUM": {"en": "chronic cough", "pat": [r"만성\s*(?:기침|가래|객담)", r"오래된\s*기침", r"chronic\s+cough"]},
    "FIND:SPUTUM": {"en": "sputum", "pat": [r"가래", r"객담", r"sputum"]},
    "FIND:FEVER": {"en": "fever", "pat": [r"발열", r"고열", r"(?<![가-힣])열(?=\s*(?:이|은|도)?\s*(?:나|있|난|오르|없|안|도\s*없))", r"fever", r"febrile", r"오한\s*(?:과|이랑)?\s*열"]},
    "FIND:CHILLS": {"en": "chills", "pat": [r"오한", r"chills?"]},
    "FIND:PALPITATION": {"en": "palpitations", "pat": [r"두근거", r"심계\s*항진", r"palpitation"]},
    "FIND:LEG_SWELLING": {"en": "leg swelling", "pat": [r"(?:다리|하지|종아리|발목)\s*(?:가|이)?\s*(?:부종|붓|부었|부어)", r"하지\s*부종", r"(?:pitting\s*)?(?:leg|pedal)\s+edema", r"부종"]},
    "FIND:UNILATERAL_LEG_SWELLING": {"en": "unilateral leg swelling", "pat": [r"(?:한쪽|편측|왼쪽|오른쪽|좌측|우측)\s*(?:다리|하지|종아리)\s*(?:가|이|만)?\s*(?:부종|붓|부었|부어|통증|아프)"]},
    "FIND:ORTHOPNEA": {"en": "orthopnea", "pat": [r"기좌\s*호흡", r"누우면\s*숨", r"누워서\s*숨", r"orthopn(?:o)?ea"]},
    "FIND:PND": {"en": "paroxysmal nocturnal dyspnea", "pat": [r"발작성\s*야간\s*호흡\s*곤란", r"야간\s*(?:발작성\s*)?호흡\s*곤란", r"밤에\s*(?:자다가\s*)?숨\s*(?:이|가)?\s*차", r"자다가\s*숨\s*(?:이|가)?\s*차", r"\bpnd\b"]},
    "FIND:CRACKLES": {"en": "crackles", "pat": [r"수포음", r"악설음", r"crackles?", r"rales?", r"나음"]},
    "FIND:WHEEZE": {"en": "wheezing", "pat": [r"천명", r"쌕쌕", r"wheez"]},
    "FIND:JVD": {"en": "jugular venous distension", "pat": [r"경정맥\s*(?:팽대|확장|怒張|노장)", r"\bjvd\b", r"\bjvp\b\s*(?:상승|높)"]},
    "FIND:S3": {"en": "third heart sound", "pat": [r"\bs3\b", r"제\s*3\s*심음", r"gallop"]},
    "FIND:DIAPHORESIS": {"en": "diaphoresis", "pat": [r"식은\s*땀", r"발한", r"diaphoresis"]},
    "FIND:FATIGUE": {"en": "fatigue", "pat": [r"피로", r"피곤", r"기운\s*(?:이|가)?\s*없", r"fatigue"]},
    "MM:WEIGHT_LOSS": {"en": "weight loss", "pat": [r"체중\s*(?:이|가)?\s*(?:감소|줄|빠)", r"살\s*(?:이|가)?\s*빠", r"weight\s+loss"]},
    "MM:ISCHAEMIC_SYMPTOMS": {"en": "angina", "pat": [r"협심\s*(?:증|통)\s*양상", r"전형적\s*(?:인\s*)?흉통", r"허혈\s*(?:성\s*)?(?:증상|흉통)", r"typical\s+angina", r"angina", r"쥐어짜는\s*(?:듯한\s*)?흉통", r"방사통", r"왼팔로\s*뻗", r"턱으로\s*뻗"]},
    "MM:NEW_ISCHAEMIC_ECG_CHANGES": {"en": "ST elevation", "pat": [r"st\s*(?:분절\s*)?(?:상승|하강|elevation|depression|변화|change)", r"새로운?\s*(?:lbbb|좌각\s*차단)", r"t\s*파\s*역위", r"t\s*wave\s*inversion", r"허혈성\s*(?:심전도|ecg|ekg)\s*변화", r"(?:심전도|ecg|ekg)\s*(?:상\s*|에서\s*)?(?:허혈성\s*)?(?:변화|이상)"]},
    "MM:NEW_PATHOLOGICAL_Q_WAVES": {"en": "pathological q wave", "pat": [r"병적\s*q\s*파", r"새로운?\s*q\s*파", r"pathologic(?:al)?\s+q\s*waves?", r"q\s*wave"]},
    "MM:IMAGING_NEW_ISCHAEMIC_WALL_MOTION_OR_VIABILITY_LOSS": {"en": "regional wall motion abnormality", "pat": [r"(?:국소\s*)?벽\s*운동\s*(?:이상|저하)", r"rwma", r"wall\s*motion\s*abnormal"]},
    "MM:CORONARY_THROMBUS_IDENTIFIED": {"en": "coronary thrombosis", "pat": [r"관상\s*동맥\s*(?:조영\s*(?:술|에서)?\s*)?혈전", r"cag\s*(?:에서|상)?\s*(?:혈전|폐색|협착)", r"coronary\s+thromb"]},
    "MM:HAEMODYNAMIC_INSTABILITY": {"en": "shock", "pat": [r"혈역학\s*(?:적으로\s*)?불안정", r"쇼크", r"승압제", r"hemodynamic(?:ally)?\s+unstable", r"\bshock\b", r"저혈압\s*지속"]},
    "MM:HX_VTE": {"en": "history of venous thromboembolism", "pat": [r"(?:dvt|pe|vte|심부\s*정맥\s*혈전|폐색전)\s*(?:증\s*)?(?:병력|과거력|기왕력)", r"이전\s*(?:에\s*)?(?:dvt|vte|혈전)", r"정맥\s*혈전\s*색전증\s*병력"]},
    "MM:HX_LOWER_LIMB_FRACTURE": {"en": "fracture of lower limb", "pat": [r"(?:하지|다리|대퇴|고관절|경골|발목)\s*(?:뼈\s*)?골절", r"lower\s+limb\s+fracture", r"hip\s+fracture"]},
    "FIND:RECENT_SURGERY_OR_IMMOBILISATION": {"en": "recent surgery", "pat": [r"최근\s*(?:\d+\s*주\s*(?:내|이내)?\s*)?수술", r"수술\s*(?:후|받은\s*지)", r"(?:장기간\s*)?(?:침상\s*안정|부동|와상)", r"immobili[sz]", r"post\s*-?\s*op"]},
    "FIND:ACTIVE_MALIGNANCY": {"en": "malignant neoplastic disease", "pat": [r"(?:활동성\s*)?암\s*(?:환자|치료\s*중|으로\s*항암)", r"항암\s*(?:치료|중)", r"악성\s*종양", r"active\s+(?:cancer|malignancy)"]},
    "FIND:DVT_SIGNS": {"en": "clinical signs of DVT", "pat": [r"(?:dvt|심부\s*정맥\s*혈전(?:증)?)\s*(?:의\s*)?(?:임상\s*)?(?:징후|소견)", r"(?:종아리|하지|다리)\s*(?:심부\s*정맥\s*)?압통"]},
    "FIND:PE_MOST_LIKELY": {"en": "alternative diagnosis less likely than PE", "pat": [r"(?:다른|대체|대안)\s*(?:진단|질환)(?:은|는|의)?\s*(?:가능성\s*(?:이|은)?\s*)?(?:낮|떨어|덜)", r"alternative\s+(?:diagnosis\s+)?(?:is\s+)?less\s+likely"]},
    "MM:HX_COPD_DIAGNOSED": {"en": "history of copd", "pat": [r"copd\s*(?:병력|과거력|진단\s*받|환자)", r"만성\s*폐쇄성\s*폐\s*질환\s*(?:병력|환자)"]},
    "MM:HX_RISK_EXPOSURE": {"en": "smoker", "pat": [r"흡연(?:자|력)?", r"담배", r"\d+\s*갑\s*년", r"pack\s*-?\s*years?", r"smok", r"분진\s*노출", r"직업적\s*노출"]},
    "MM:HX_RECURRENT_LRTI": {"en": "recurrent lower respiratory tract infection", "pat": [r"반복\s*(?:적인|되는)?\s*(?:하기도|폐)\s*(?:감염|렴)"]},
    "MM:LUNG_MASS_OR_NODULE_ON_IMAGING": {"en": "lung mass", "pat": [r"폐\s*(?:종괴|결절|덩어리|mass)", r"(?:종괴|결절)\s*(?:가|이)?\s*(?:보|있)", r"lung\s+(?:mass|nodule)", r"\bspn\b"]},
    "MM:OBJECTIVE_CONGESTION": {"en": "pulmonary congestion", "pat": [r"폐\s*울혈", r"폐\s*부종", r"울혈\s*(?:소견|징후)", r"흉수", r"pleural\s+effusion", r"pulmonary\s+(?:edema|congestion)", r"케\s*이\s*비\s*라인|kerley", r"b\s*-?\s*lines?"]},
    "MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED": {"en": "left ventricular hypertrophy", "pat": [r"좌심실\s*(?:비대|확장)", r"좌심방\s*확장", r"심장\s*구조\s*이상", r"lvh\b", r"la\s*enlargement", r"이완\s*기능\s*(?:장애|이상|저하)", r"diastolic\s+dysfunction"]},
    "MM:HEART_FAILURE_SIGNS": {"en": "signs of heart failure", "pat": [r"심부전\s*(?:징후|소견)"]},
    "MM:HF_SYMPTOMS_SIGNS_DOCUMENTED": {"en": "heart failure symptoms", "pat": [r"심부전\s*(?:증상|양상)"]},
    "MM:HF_SETTING_ACUTE": {"en": "acute onset", "pat": [r"급성\s*(?:으로\s*)?(?:발현|발생|악화)", r"갑자기\s*(?:생긴|시작)", r"응급실\s*(?:로\s*)?내원", r"새로\s*생긴"]},
    "MM:HF_SETTING_NONACUTE": {"en": "chronic", "pat": [r"외래\s*(?:에서|로)", r"서서히", r"만성\s*(?:적으로|경과)", r"수\s*(?:주|개월)\s*(?:에\s*걸쳐|동안\s*서서히)"]},
    "MM:OBESITY": {"en": "obesity", "pat": [r"비만", r"\bobes", r"bmi\s*(?:3\d|4\d)"]},
    "MM:ADVANCED_DECOMPENSATED_HF": {"en": "end stage heart failure", "pat": [r"말기\s*(?:비대상성\s*)?심부전", r"advanced\s+heart\s+failure"]},
    "MM:FLASH_PULMONARY_OEDEMA": {"en": "flash pulmonary edema", "pat": [r"급성\s*폐부종", r"flash\s+pulmonary"]},
    "MM:RIGHT_SIDED_AHF": {"en": "right heart failure", "pat": [r"우심\s*부전", r"우심실\s*부전", r"right\s*-?\s*sided\s+(?:heart\s+)?failure"]},
    "MM:INFECTION_OR_INFLAMMATION_DOCUMENTED": {"en": "infection", "pat": [r"감염\s*(?:소견|상태|의심|증거)", r"염증\s*(?:소견|수치\s*(?:가|이)?\s*(?:높|상승))", r"패혈증", r"sepsis"]},
    "MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED": {"en": "pneumonia symptoms", "pat": [r"폐렴\s*(?:증상|징후|소견\s*(?:의\s*)?증상)"]},
    "MM:SEPTIC_SHOCK_VASOPRESSORS": {"en": "septic shock", "pat": [r"패혈성\s*쇼크", r"septic\s+shock", r"승압제\s*(?:가\s*)?필요"]},
    "MM:RESP_FAILURE_MECH_VENT": {"en": "respiratory failure", "pat": [r"기계\s*환기", r"인공\s*호흡기", r"삽관", r"intubat", r"mechanical\s+ventilation"]},
    "MM:IMMUNOCOMPROMISED": {"en": "immunocompromised", "pat": [r"면역\s*(?:저하|억제)", r"immunocompromised", r"스테로이드\s*장기\s*복용"]},
    "MM:HOSPITAL_ONSET": {"en": "hospital acquired", "pat": [r"입원\s*(?:중|후\s*\d+\s*일)\s*(?:에\s*)?(?:발생|생긴)", r"원내\s*(?:발생|감염)", r"hospital\s*-?\s*acquired"]},
    "MM:CLASSIC_HYPERGLYCEMIA_SYMPTOMS": {"en": "polyuria", "pat": [r"다뇨", r"다음", r"다갈", r"갈증\s*(?:이|가)?\s*심", r"polyuria", r"polydipsia"]},
    "MM:HYPERGLYCEMIC_CRISIS": {"en": "diabetic ketoacidosis", "pat": [r"케톤산증", r"\bdka\b", r"\bhhs\b", r"고삼투압", r"고혈당\s*위기"]},
    "MM:ISLET_AUTOANTIBODY_POSITIVE": {"en": "islet autoantibody", "pat": [r"(?:gad|섬|췌도)\s*(?:세포\s*)?(?:자가\s*)?항체\s*(?:양성|positive|\(\+\))"]},
    "MM:A1C_INTERFERENCE_CONDITION": {"en": "anemia", "pat": [r"빈혈", r"수혈", r"실혈", r"비장\s*절제", r"헤모글로빈\s*변이", r"anemi"]},
    "FIND:TACHYCARDIA": {"en": "tachycardia", "pat": [r"빈맥", r"tachycardi"]},
    "FIND:HEPATOJUGULAR_REFLUX": {"en": "hepatojugular reflux", "pat": [r"간\s*경정맥\s*역류", r"hepatojugular", r"\bhjr\b"]},
    "FIND:HYPOXIA": {"en": "hypoxemia", "pat": [r"저산소", r"산소\s*포화도\s*(?:가|이)?\s*(?:낮|떨어)", r"hypox", r"desat"]},
    "FIND:CONSOLIDATION": {"en": "consolidation", "pat": [r"경화", r"consolidation"]},
}

# 엔진이 직접 쓰지 않는 보조 소견(FIND:*) → 엔진 코드로 옮길 때 쓰는 대응(근거 있는 동일 개념만). 없으면 cid 로만 전달.
# ESC HF 2021 Table 6 'Symptoms and signs typical of heart failure'(로컬 원문 esc_hf_2021_dl/ESC-HF-2021.txt)에 있는 항목만
# → MM:HF_SYMPTOMS_SIGNS_DOCUMENTED(심부전 기준 '증상·징후' 조건). 원 관측은 그대로 두고 파생 관측을 따로 붙인다(출처 표시).
# 88회차 일반화: 질환별 '의사 기록 증상·징후' 파생 목록은 지식 파일(knowledge/derived_documentation.yaml)에 둔다.
# 아래 이름(HF_TABLE6·PNA_DOCTOR_CITED 등)은 기존 호출부 호환을 위해 그 파일에서 읽어 만든다.
def _load_derived_rules():
    import yaml
    from pathlib import Path as _P
    f = _P(__file__).resolve().parents[1] / "knowledge" / "derived_documentation.yaml"
    return yaml.safe_load(f.read_text(encoding="utf-8"))["rules"]


DERIVED_RULES = _load_derived_rules()
_RULE = {r["id"]: r for r in DERIVED_RULES}
HF_TABLE6 = {**dict(_RULE["HF_TABLE6"]["from"]), **{k: None for k in _RULE["HF_TABLE6"].get("exclude") or []}}   # 제외 항목 = None(기존 의미 그대로)
HF_TABLE6_SOURCE = dict(_RULE["HF_TABLE6"]["source"])
PNA_DOCTOR_CITED = set(_RULE["PNA_DOCTOR_CITED"]["from"])
PNA_DOCTOR_CITED_SOURCE = dict(_RULE["PNA_DOCTOR_CITED"]["source"])
FIND_TO_ENGINE = {}

# ---------------- 범주형 관찰(OBS:*) ----------------
# (관찰 코드, 범주값, 패턴들) — 패턴은 절 안에서 찾음. 특정 범주가 먼저(목록 순서).
CATEGORIES = [
    ("OBS:CTPA_RESULT", "ISOLATED_SUBSEGMENTAL_DEFECT", [r"(?:단독\s*)?아\s*분절\s*(?:성\s*)?(?:결손|혈전|색전)", r"subsegmental"]),
    ("OBS:CTPA_RESULT", "SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT",
     [r"(?:ctpa|ct\s*angio(?:graphy)?|폐동맥\s*(?:ct|조영)|흉부\s*조영\s*ct|조영\s*ct|ct)\s*(?:에서|상|결과)?\s*(?:양성|positive|(?:충만|충전)\s*결손|filling\s*defect|혈전\s*(?:이|가)?\s*(?:보|확인|있)|색전\s*(?:이|가)?\s*(?:보|확인|있))",
      r"(?:주|분절|엽|폐동맥|양측\s*폐동맥|안장)\s*(?:성\s*)?(?:폐동맥\s*)?(?:충만|충전)?\s*결손", r"filling\s*defect", r"saddle\s*(?:pe|embol)", r"분절\s*(?:폐동맥\s*)?(?:색전|혈전)", r"폐동맥\s*(?:내\s*)?(?:혈전|색전)"]),
    ("OBS:CTPA_RESULT", "NON_DIAGNOSTIC", [r"(?:ctpa|ct\s*angio|폐동맥\s*ct|조영\s*ct)\s*(?:가|는|이)?\s*(?:판독\s*)?(?:불충분|비진단|애매|모호|non\s*-?\s*diagnostic|조영\s*불량)"]),
    ("OBS:CTPA_RESULT", "NORMAL", [r"(?:ctpa|ct\s*angio(?:graphy)?|폐동맥\s*(?:ct|조영)|흉부\s*조영\s*ct|조영\s*ct)\s*(?:는|에서|상|결과)?\s*(?:정상|음성|negative|(?:결손|혈전|색전)\s*(?:은\s*)?(?:없|안\s*보))"]),
    ("OBS:VQ_SCAN_RESULT", "HIGH_PROBABILITY", [r"(?:v\s*/\s*q|환기\s*관류|폐\s*관류)\s*(?:스캔|scan)?\s*(?:에서|상)?\s*(?:고\s*확률|high\s*prob)"]),
    ("OBS:VQ_SCAN_RESULT", "NORMAL_PERFUSION", [r"(?:v\s*/\s*q|환기\s*관류|관류)\s*(?:스캔|scan)?\s*(?:는|에서|상)?\s*정상"]),
    ("OBS:VQ_SCAN_RESULT", "NON_DIAGNOSTIC", [r"(?:v\s*/\s*q|환기\s*관류|관류)\s*(?:스캔|scan)?\s*(?:는|에서|상)?\s*(?:비진단|애매|중간\s*확률|indeterminate)"]),
    ("OBS:DDIMER_INTERPRETATION", "NEGATIVE", [r"(?:d\s*-?\s*dimer|디\s*-?\s*다이머|디디머|d\s*다이머)\s*(?:는|가|이|도)?\s*(?:음성|negative|정상|\(-\)|안\s*올|낮|컷\s*오프\s*미만|기준\s*(?:치\s*)?(?:미만|이하))"]),
    ("OBS:DDIMER_INTERPRETATION", "POSITIVE", [r"(?:d\s*-?\s*dimer|디\s*-?\s*다이머|디디머|d\s*다이머)\s*(?:는|가|이|도)?\s*(?:양성|positive|\(\+\)|상승|높|올라)"]),
    ("OBS:PE_CLINICAL_PROBABILITY", "HIGH", [r"(?:임상\s*(?:적\s*)?)?(?:확률|가능성|사전\s*확률|pretest)\s*(?:이|은|는)?\s*(?:높|high)", r"wells\s*high", r"pe\s*likely", r"\bpe\s*-?\s*likely"]),
    ("OBS:PE_CLINICAL_PROBABILITY", "INTERMEDIATE", [r"(?:임상\s*(?:적\s*)?)?(?:확률|가능성|사전\s*확률|pretest)\s*(?:이|은|는)?\s*(?:중간|중등도|intermediate|moderate)"]),
    ("OBS:PE_CLINICAL_PROBABILITY", "LOW", [r"(?:임상\s*(?:적\s*)?)?(?:확률|사전\s*확률|pretest)\s*(?:이|은|는)?\s*(?:낮|low)"]),
    ("OBS:PE_CLINICAL_PROBABILITY", "UNLIKELY", [r"pe\s*-?\s*unlikely"]),
    ("OBS:CHEST_IMAGING_PNEUMONIA", "NEW_INFILTRATE",
     [r"(?:x\s*-?\s*ray|엑스\s*레이|흉부\s*(?:사진|촬영|x선|ct)|cxr|chest\s*(?:x|pa|ct)|ct|사진)\s*(?:에서|상)?\s*(?:새로운?\s*)?(?:폐\s*)?(?:침윤|경화|음영|consolidation|infiltrat|opacity)",
      r"(?:새로운?\s*)?(?:폐\s*)?(?:침윤|침윤影|consolidation|infiltrat)\s*(?:이|가)?\s*(?:보|있|확인|관찰)?", r"(?:우|좌|양)\s*(?:하|중|상)?\s*엽\s*(?:에\s*)?(?:침윤|경화|폐렴)"]),
    ("OBS:CHEST_IMAGING_PNEUMONIA", "NO_INFILTRATE",
     [r"(?:x\s*-?\s*ray|엑스\s*레이|흉부\s*(?:사진|촬영|x선)|cxr|chest\s*(?:x|pa))\s*(?:는|에서|상)?\s*(?:정상|깨끗|clear|이상\s*없|특이\s*(?:소견\s*)?없|침윤\s*(?:은\s*)?없)", r"(?:침윤|경화)\s*(?:은\s*)?(?:없|안\s*보)"]),
    ("OBS:CHEST_IMAGING_PNEUMONIA", "INDETERMINATE", [r"(?:x\s*-?\s*ray|흉부\s*사진|cxr)\s*(?:는|에서|상)?\s*(?:애매|불분명|모호)"]),
    ("OBS:CTN_RISE_FALL", "PRESENT", [r"(?:트로포닌|troponin|trop|tni|tnt)\s*(?:이|가)?\s*(?:상승\s*(?:후\s*)?하강|올랐다\s*내려|rise\s*(?:and|&)\s*fall|동적\s*변화|계속\s*(?:오르|상승)|추적\s*(?:에서|상)?\s*(?:상승|증가))", r"(?:트로포닌|troponin)\s*(?:이|가)?\s*(?:\d+\s*(?:시간|h)\s*(?:후|뒤))\s*(?:상승|올라|증가)"]),
    ("OBS:CTN_RISE_FALL", "ABSENT", [r"(?:트로포닌|troponin|trop)\s*(?:이|가)?\s*(?:변화\s*없|동적\s*변화\s*없|추적\s*(?:에서|상)?\s*(?:변화\s*없|그대로))"]),
    ("OBS:LUNG_PATHOLOGY", "NSCLC_ADENOCARCINOMA", [r"선암", r"adenocarcinoma"]),
    ("OBS:LUNG_PATHOLOGY", "NSCLC_SQUAMOUS", [r"편평\s*상피\s*(?:세포)?\s*암", r"squamous\s+cell\s+carcinoma"]),
    ("OBS:LUNG_PATHOLOGY", "SCLC", [r"소세포\s*(?:폐)?\s*암\s*(?:조직|병리|확인)", r"small\s+cell\s+carcinoma"]),
    ("OBS:LUNG_PATHOLOGY", "NO_MALIGNANCY_IN_SAMPLE", [r"(?:조직|생검|병리)\s*(?:검사)?\s*(?:에서|상)?\s*(?:악성\s*(?:세포\s*)?(?:은\s*)?없|암\s*(?:세포\s*)?(?:은\s*)?없|음성)"]),
]

# ---------------- 수치 관찰(OBS 임계값 대상) ----------------
NUMERIC_OBS = {
    "OBS:LVEF": {"pat": [r"(?:lvef|\bef\b|박출\s*률|구혈\s*률|좌심실\s*(?:박출|구혈)\s*률)"], "unit": "%", "range": (5, 90)},
    "OBS:SPIRO_POSTBD_FEV1_FVC": {"pat": [r"(?:기관지\s*확장제\s*(?:투여\s*)?후|post\s*-?\s*bd|post\s*-?\s*bronchodilator)\s*(?:fev1\s*/\s*fvc|fev1/fvc)"], "unit": "ratio", "range": (0.1, 1.5)},
    "OBS:SPIRO_PREBD_FEV1_FVC": {"pat": [r"(?:fev1\s*/\s*fvc|fev1/fvc)"], "unit": "ratio", "range": (0.1, 1.5)},
}

# ---------------- 검사(엔진 검사 카탈로그 개념) ----------------
# key = b09_test. pat = 검사 이름. units = 발화 단위 표기 → 카탈로그 단위 표기.
LABS = {
    "TROPONIN_I_HS": {"pat": [r"(?:고감도\s*)?트로포닌\s*i", r"hs\s*-?\s*tn\s*i", r"hs\s*-?\s*troponin\s*i", r"troponin\s*i", r"\btni\b", r"트로포닌", r"troponin", r"\btrop\b"],
                      "units": {"ng/l": "ng/L", "pg/ml": "pg/mL", "ng/ml": "ng/mL"}},
    "TROPONIN_T_HS": {"pat": [r"(?:고감도\s*)?트로포닌\s*t", r"hs\s*-?\s*tn\s*t", r"troponin\s*t", r"\btnt\b"], "units": {"ng/l": "ng/L", "ng/ml": "ng/mL"}},
    "NTPROBNP": {"pat": [r"nt\s*-?\s*pro\s*-?\s*bnp", r"엔티\s*프로\s*비엔피", r"프로\s*비엔피"], "units": {"pg/ml": "pg/mL", "ng/l": "ng/L"}},
    "BNP": {"pat": [r"(?<!pro)(?<!pro-)(?<!pro )\bbnp\b", r"(?<!프로 )(?<!프로)비엔피"], "units": {"pg/ml": "pg/mL", "ng/l": "ng/L"}},
    "DDIMER": {"pat": [r"d\s*-?\s*dimer", r"디\s*-?\s*다이머", r"디디머", r"d\s*다이머"], "units": {"ng/ml feu": "ng/mL FEU", "ng/ml ddu": "ng/mL DDU", "ug/ml feu": "ug/mL FEU", "μg/ml feu": "ug/mL FEU", "ng/ml": "ng/mL", "ug/ml": "ug/mL FEU", "mg/l feu": "ug/mL FEU", "mg/l": "ug/mL FEU"}},
    "CRP": {"pat": [r"\bcrp\b", r"씨알피", r"c\s*-?\s*반응성\s*단백"], "units": {"mg/l": "mg/L", "mg/dl": "mg/dL"}},
    "HBA1C": {"pat": [r"hba1c", r"\ba1c\b", r"당화\s*혈색소", r"당화\s*헤모글로빈"], "units": {"%": "%", "mmol/mol": "mmol/mol"}},
    "GLUCOSE_FASTING": {"pat": [r"공복\s*(?:혈당|글루코스)", r"\bfbs\b", r"\bfpg\b", r"fasting\s+glucose"], "units": {"mg/dl": "mg/dL", "mmol/l": "mmol/L"}},
    "GLUCOSE_2H_OGTT": {"pat": [r"(?:75\s*g\s*)?(?:ogtt|경구\s*당\s*부하)\s*(?:2\s*시간)?", r"식후\s*2\s*시간\s*혈당"], "units": {"mg/dl": "mg/dL", "mmol/l": "mmol/L"}},
    "GLUCOSE": {"pat": [r"(?:무작위\s*|랜덤\s*|random\s*)?혈당", r"글루코스", r"glucose", r"\bbst\b"], "units": {"mg/dl": "mg/dL", "mmol/l": "mmol/L"}},
    "FERRITIN": {"pat": [r"페리틴", r"ferritin"], "units": {"ng/ml": "ng/mL", "ug/l": "ug/L", "μg/l": "ug/L"}},
    "HEMOGLOBIN": {"pat": [r"혈색소", r"헤모글로빈", r"\bhb\b", r"\bhgb\b", r"hemoglobin"], "units": {"g/dl": "g/dL", "g/l": "g/L"}},
    "CREATININE": {"pat": [r"크레아티닌", r"크레아틴", r"\bcr\b", r"creatinine", r"\bscr\b"], "units": {"mg/dl": "mg/dL", "umol/l": "umol/L", "μmol/l": "umol/L"}},
    "EGFR": {"pat": [r"\begfr\b", r"사구체\s*여과율"], "units": {"ml/min/1.73m2": "mL/min/1.73m2", "ml/min": "mL/min/1.73m2"}},
    "BUN": {"pat": [r"\bbun\b", r"요소\s*질소"], "units": {"mg/dl": "mg/dL"}},
    "SODIUM": {"pat": [r"나트륨", r"소디움", r"\bna\b", r"sodium"], "units": {"mmol/l": "mmol/L", "meq/l": "mEq/L"}},
    "POTASSIUM": {"pat": [r"칼륨", r"포타슘", r"\bk\b(?=\s*\d)", r"potassium"], "units": {"mmol/l": "mmol/L", "meq/l": "mEq/L"}},
    "ALT": {"pat": [r"\balt\b", r"\bgpt\b"], "units": {"u/l": "U/L", "iu/l": "IU/L"}},
    "AST": {"pat": [r"\bast\b", r"\bgot\b"], "units": {"u/l": "U/L", "iu/l": "IU/L"}},
    "WBC": {"pat": [r"백혈구", r"\bwbc\b"], "units": {"/ul": "/uL", "x10^3/ul": "10*3/uL", "k/ul": "10*3/uL", "/mm3": "/uL"}},
    "PROCALCITONIN": {"pat": [r"프로\s*칼시토닌", r"procalcitonin", r"\bpct\b"], "units": {"ng/ml": "ng/mL"}},
    "LACTATE": {"pat": [r"젖산", r"락테이트", r"lactate"], "units": {"mmol/l": "mmol/L"}},
    "PCO2": {"pat": [r"pco2", r"이산화\s*탄소\s*분압"], "units": {"mmhg": "mmHg"}},
    "BLOOD_PH": {"pat": [r"(?<![a-z])ph(?![a-z])"], "units": {}},
}

# 활력징후(검사 카탈로그 HR·RR·SAO2 + 혈압·체온)
VITALS = {
    "HR": {"pat": [r"심박\s*(?:수)?", r"맥박", r"\bhr\b", r"\bpr\b", r"heart\s+rate", r"pulse"], "unit": "/min", "range": (20, 250)},
    "RR": {"pat": [r"호흡\s*수", r"\brr\b", r"resp(?:iratory)?\s+rate"], "unit": "/min", "range": (4, 70)},
    "SPO2": {"pat": [r"산소\s*포화도", r"\bspo2\b", r"\bsat\b", r"새츄레이션", r"포화도"], "unit": "%", "range": (40, 100)},
    "SAO2": {"pat": [r"\bsao2\b", r"동맥혈\s*산소\s*포화도"], "unit": "%", "range": (40, 100)},
    "TEMP": {"pat": [r"체온", r"\bbt\b", r"temp(?:erature)?", r"(?<![가-힣])(?:고)?열(?=\s*(?:이|은|도)?\s*\d)"], "unit": "Cel", "range": (30, 43)},
    "BP": {"pat": [r"혈압", r"\bbp\b", r"\bsbp\b"], "unit": "mmHg", "range": (30, 260)},
}

NEG_CUES = r"없(?:고|음|어|다|었|으며|는|습니다|네|이|구|던)?|없음|아니|아닌|음성(?!\s*으로)|negative|\(-\)|부정|안\s*(?:보|나|되|함|했|하)|않|못\s*(?:했|함)|\bno\b|\bnot\b|\bdenies?\b|호소\s*안|부인|미관찰|관찰되지"
POS_CUES = r"있(?:고|음|어|다|었|으며|는|습니다|네|구)?|있음|보이|보임|관찰|확인|호소|양성|positive|\(\+\)|동반|나타|생겼|심해|악화|증가|상승|높"
CAUSE_CUES = r"때문|해서|라서|이라|여서|있어서|어서|으로\s*봐서|로\s*봐서|근거|보아|보여서|봤을\s*때|고\s*해서|니까|으니|므로|이므로|길래|이어서"

# ---------------- 개념 번호(cid) 수동 보정 ----------------
# speech/build_cids87.py 자동 연결 결과(cids87.json)에서 틀리거나 비어 있는 항목만 보정. None = 의도적으로 cid 없음(코드로만 전달 — 잘못된 개념보다 없음이 안전).
CID_OVERRIDE = {
    "MM:LUNG_CANCER": "CUI_REDACTED",            # Malignant neoplasm of lung(유일 후보)
    "MM:DYSPNEA_WORSENING": "CUI_REDACTED",      # 상위 개념 Dyspnea(악화 여부는 코드로)
    "MM:WORSENING_COUGH": "CUI_REDACTED",        # Coughing
    "FIND:UNILATERAL_LEG_SWELLING": "CUI_REDACTED",
    "FIND:S3": "CUI_REDACTED",                   # S3 - Third heart sound(유일 후보)
    "MM:HX_VTE": "CUI_REDACTED",                 # Venous Thromboembolism(과거력 표시는 temporality)
    "MM:HX_COPD_DIAGNOSED": "CUI_REDACTED",      # 자동 연결 'Medical History' 는 틀림 → COPD
    "MM:HEART_FAILURE_SIGNS": None,          # 자동 연결이 질환(Heart failure) — 소견 코드에 질환 cid 금지
    "MM:HF_SYMPTOMS_SIGNS_DOCUMENTED": None,
    "MM:INFECTION_OR_INFLAMMATION_DOCUMENTED": None,
    "MM:A1C_INTERFERENCE_CONDITION": None,
    "MM:IMAGING_NEW_ISCHAEMIC_WALL_MOTION_OR_VIABILITY_LOSS": None,
    "OBS:CTPA_RESULT": "CUI_REDACTED",           # CT pulmonary angiogram
    "OBS:DDIMER_INTERPRETATION": "CUI_REDACTED", # D-dimer assay
    "OBS:PE_CLINICAL_PROBABILITY": None,
}

# 단위를 말하지 않은 검사값 → 엔진 검사 카탈로그 기본 단위(canonical_unit)로 '가정'하고 표시(unit_status=ASSUMED_CATALOG_UNIT).
# 카탈로그(base05 lab_catalog_b05.yaml + base10b lab_catalog_b09_add.yaml)의 canonical_unit 값만 사용. 기본 단위가 없거나 단위 의미가 갈리는 검사(D-dimer FEU/DDU 등)는 가정하지 않음.
DEFAULT_UNIT = {"TROPONIN_I_HS": "ng/L", "TROPONIN_T_HS": "ng/L", "NTPROBNP": "pg/mL", "BNP": "pg/mL", "CRP": "mg/L", "HBA1C": "%",
                "GLUCOSE_FASTING": "mg/dL", "GLUCOSE_2H_OGTT": "mg/dL", "GLUCOSE": "mg/dL", "FERRITIN": "ug/L", "HEMOGLOBIN": "g/dL", "CREATININE": "mg/dL",
                "BUN": "mg/dL", "SODIUM": "mmol/L", "POTASSIUM": "mmol/L", "ALT": "U/L", "AST": "U/L", "EGFR": "mL/min/{1.73_m2}"}

# 다른 사람의 증상(가족력·보호자 진술) — 절 안에 이 주어가 있으면 그 절의 증상·소견은 환자 관측으로 넣지 않음(사유 기록)
OTHER_PERSON = r"(?:어머니|아버지|엄마|아빠|부모님?|가족|보호자|남편|아내|부인|아들|딸|동생|형|누나|언니|오빠|할머니|할아버지|친구|동료|배우자|자녀)\s*(?:가|이|는|은|께서|도|분이?)"

# 한 언급이 다른 코드도 함께 뜻하는 경우(같은 극성으로 추가). 예: '쥐어짜는 흉통' = 허혈 증상 + 흉통
IMPLIES = {"MM:ISCHAEMIC_SYMPTOMS": [("MM:CC_CHEST_PAIN", r"흉통|가슴|chest")], "MM:DYSPNEA_WORSENING": [("MM:CC_DYSPNEA", r".")],
           "MM:WORSENING_COUGH": [("MM:CC_COUGH", r".")], "FIND:UNILATERAL_LEG_SWELLING": [("FIND:LEG_SWELLING", r"붓|부종|부었|부어|swell|edema")],
           "FIND:PND": [("MM:CC_DYSPNEA", r".")], "FIND:ORTHOPNEA": [("MM:CC_DYSPNEA", r".")]}
