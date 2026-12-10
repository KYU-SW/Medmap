// 질문·검사 설명 카드와 엔진 출력 한국어 표시. 문구는 시연용 설명문(의료진 검수 전) — 지침 근거 문장은 출처 id·원문으로 붙인다.
// 출처: B09-ESC19 = ESC 2019 급성 폐색전증 지침(로컬 원문 대조), B09-GOLD26 = GOLD 2026 pocket, B12D-KSHF19-AHF = 대한심부전학회 2019, B12D-PRIMCARE18-PNA = Prim Care 2018 리뷰.

export const DRAFT_NOTE = '시연용 설명문, 의료진 검수 전'

// 엔진 정보 항목(literal) → 질문/진찰/검사 종류
export const INFO_ITEMS = {
  'MM:HX_VTE': { kind: 'QUESTION', kind_ko: '질문', label: '이전 다리·폐 혈전(정맥혈전색전증) 병력', ask: '예전에 다리나 폐에 혈전이 생긴 적 있으세요?', answerKey: 'hx_vte' },
  'MM:HX_LOWER_LIMB_FRACTURE': { kind: 'QUESTION', kind_ko: '질문', label: '최근 다리 골절', ask: '최근에 다리를 다치거나 골절된 적 있으세요?', answerKey: 'hx_fracture' },
  'MM:HAEMODYNAMIC_INSTABILITY': { kind: 'EXAM', kind_ko: '진찰', label: '혈역학 불안정(혈압 저하·쇼크 징후)', ask: '혈압·맥박·산소포화도 확인' },
  'MM:OBJECTIVE_CONGESTION': { kind: 'EXAM', kind_ko: '진찰·영상', label: '폐·전신 울혈의 객관 소견', ask: '청진(수포음)·목정맥·하지 부종, 흉부 X선' },
  'MM:CARDIAC_STRUCTURAL_ABNORMALITY_DOCUMENTED': { kind: 'IMAGING', kind_ko: '영상', label: '심장 구조 이상', ask: '심초음파' },
  ctn_above_99th: { kind: 'BLOOD', kind_ko: '혈액', label: '고감도 트로포닌', ask: '고감도 트로포닌(심근 손상)' },
  np_elevated: { kind: 'BLOOD', kind_ko: '혈액', label: '나트륨이뇨펩타이드(BNP·NT-proBNP)', ask: 'BNP 또는 NT-proBNP' },
}

const ESC = (location, quote) => ({ id: 'B09-ESC19', title: 'ESC 2019 급성 폐색전증 지침', location, quote })

// 검사 카드: 의사용 5항목 + 환자용 설명. engine_result 키 → 엔진 관찰 코드와 값.
export const TESTS = {
  pe_probability: {
    label: '폐색전증 가능성 점수(Wells 또는 Geneva)',
    kind_ko: '진찰·점수',
    why: '폐색전증 검사를 무엇부터 할지(피검사 또는 CT) 이 점수로 정합니다',
    what: '증상과 위험 병력으로 매기는 가능성 점수(낮음·중간·높음)',
    distinguishes: ['폐색전증'],
    effect: '중간·높음이면 CT 혈관조영, 낮음·중간이면 D-dimer 피검사부터',
    harms: '없음(묻고 진찰해서 매기는 점수)',
    limits: '의사가 매겨서 입력합니다. MedMap 이 계산하지 않습니다',
    source: ESC('§4.11', 'It is recommended that the diagnostic strategy be based on clinical probability'),
    engine: { code: 'OBS:PE_CLINICAL_PROBABILITY', options: [['LOW', '낮음'], ['INTERMEDIATE', '중간'], ['HIGH', '높음']] },
    resultPlain: { LOW: '폐색전증 가능성 점수: 낮음', INTERMEDIATE: '폐색전증 가능성 점수: 중간', HIGH: '폐색전증 가능성 점수: 높음' },
  },
  ctpa: {
    label: '가슴 CT 혈관조영(CTPA)',
    kind_ko: '영상',
    why: '새로 생긴 가슴 통증과 예전 다리 혈전은 COPD 로 설명되지 않습니다. 폐 혈관이 막혔는지 확인해야 합니다',
    what: '조영제를 넣고 찍어 폐 혈관 안의 혈전을 봅니다',
    distinguishes: ['폐색전증', 'COPD 급성 악화', '지역사회 획득 폐렴'],
    effect: '혈전이 보이면(가능성 점수 중간·높음일 때) 지침상 폐색전증으로 진단. 깨끗하면(점수 낮음·중간일 때) 폐색전증 배제. 폐렴 같은 다른 이상도 함께 보입니다',
    harms: '방사선 노출. 조영제 알레르기, 갑상선 기능 항진, 심한 신부전, 임신·수유 중에는 주의 또는 다른 검사',
    limits: '아주 작은 혈관의 혈전은 치료가 필요한지 따로 판단해야 합니다',
    source: ESC('§4.11', 'It is recommended to accept the diagnosis of PE (without further testing) if CTPA shows a segmental or more proximal ﬁlling defect in a patient with intermediate or high clinical probability'),
    source2: ESC('Table 6 (CTPA 장단점)', 'Exposure to iodine contrast'),
    engine: { code: 'OBS:CTPA_RESULT', options: [['SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT', '혈전 보임(분절 이상)'], ['NORMAL', '혈전 없음'], ['ISOLATED_SUBSEGMENTAL_DEFECT', '아주 작은 혈관에만 혈전'], ['NON_DIAGNOSTIC', '판정 어려움']] },
    resultPlain: {
      SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT: '가슴 CT 혈관조영: 폐 혈관에서 혈전이 보였습니다',
      NORMAL: '가슴 CT 혈관조영: 폐 혈관에서 혈전이 보이지 않았습니다',
      ISOLATED_SUBSEGMENTAL_DEFECT: '가슴 CT 혈관조영: 아주 작은 혈관에서만 혈전이 보였습니다',
      NON_DIAGNOSTIC: '가슴 CT 혈관조영: 결과를 판단하기 어려워 다시 확인이 필요합니다',
    },
    patient: {
      title: '가슴 CT 혈관조영 검사',
      why: '숨 쉴 때 아픈 가슴 통증이 새로 생겼고, 예전에 다리에 혈전이 있었습니다. 폐 혈관이 혈전으로 막혔는지 확인하려고 합니다. 평소 COPD 만으로는 이 통증이 잘 설명되지 않습니다.',
      what: '팔 혈관으로 조영제를 넣고 CT 를 찍습니다. 10~15분 정도 걸립니다.',
      can: ['폐 혈관이 혈전으로 막혔는지', '폐렴 같은 다른 폐 이상이 같이 있는지'],
      cannot: ['아주 작은 혈전이 꼭 치료가 필요한지는 의사가 따로 판단합니다', 'COPD 가 나빠졌는지는 이 검사로 알 수 없습니다'],
      sideEffects: ['방사선에 노출됩니다.', '조영제 때문에 알레르기 반응이 생길 수 있습니다. 예전에 조영제로 두드러기 같은 반응이 있었다면 꼭 말씀해 주세요.', '콩팥 기능이 많이 나쁘면 조영제를 쓰기 어렵습니다.'],
      tellUs: ['조영제나 요오드 알레르기', '갑상선 질환', '콩팥 질환', '임신했거나 수유 중'],
    },
  },
  ddimer: {
    label: 'D-dimer 피검사',
    kind_ko: '혈액',
    why: '폐색전증 가능성 점수가 낮거나 중간일 때, 폐색전증이 아닌지 먼저 거르는 데 씁니다',
    what: '혈전이 녹을 때 피에 생기는 물질',
    distinguishes: ['폐색전증'],
    effect: '정상이면 폐색전증 가능성이 낮습니다. 높게 나와도 확진은 아니며 CT 가 필요합니다',
    harms: '보통 피검사와 같음',
    limits: '다른 이유로도 자주 높아집니다. 나이가 많을수록 덜 정확합니다(80세 넘으면 특이도 약 10%)',
    source: ESC('§4.4', 'a normal D-dimer level renders acute PE or DVT unlikely'),
    engine: null,
  },
}

// 환자 공유 화면: 검사로 구별하는 질환과 흔한 증상(환자가 평소 증상을 떠올리도록)
export const DISEASE_PATIENT = {
  폐색전증: {
    plain: '폐 혈관이 혈전으로 막히는 병',
    symptoms: ['갑자기 심해지는 숨참', '숨 쉴 때 찌르는 가슴 통증', '한쪽 다리가 붓거나 아픔', '피 섞인 가래', '어지럽거나 정신을 잃음'],
    source: ESC('§4.1', 'PE is suspected in a patient with dyspnoea, chest pain, pre- syncope or syncope, or haemoptysis'),
  },
  'COPD 급성 악화': {
    plain: '원래 있던 COPD 가 며칠 사이 나빠지는 것',
    symptoms: ['평소보다 숨이 더 참', '기침이 늘어남', '가래가 많아지거나 색이 변함'],
    source: { id: 'B09-GOLD26', title: 'GOLD 2026', location: 'pdf p.44', quote: 'characterized by increased dyspnea and/or cough and sputum' },
  },
  '지역사회 획득 폐렴': {
    plain: '폐에 생긴 감염',
    symptoms: ['열 또는 오한', '기침과 가래', '숨 쉴 때 아픈 가슴'],
    source: { id: 'B12D-PRIMCARE18-PNA', title: 'Prim Care 2018 리뷰', location: 'Diagnosis', quote: 'acute onset fever or chills and cough' },
  },
}

// 엔진 상태 → 쉬운 한국어
export const HYP_STATUS_KO = {
  WEAKENED: '설명되지 않는 소견이 있음',
  NO_SUPPORT_OBSERVED: '뒷받침하는 소견이 아직 없음',
  SUPPORTED: '뒷받침하는 소견 있음',
  SUPPORTED_BY_EXPLAINED: '기존 질환으로 설명되는 소견으로만 뒷받침',
  EXACERBATION_SUPPORTED: '악화를 뒷받침하는 소견 있음',
  REFUTED: '반대 근거 있음',
}
export const HYP_KIND_KO = {
  H0_EXISTING_ONLY: '기존 질환만으로 설명',
  H1_EXISTING_EXACERBATION: '기존 질환의 악화',
  H2_COEXISTING_NEW: '기존 질환 + 새 질환 공존',
  H3_NEW_PRIMARY: '새 질환이 주원인',
}
export const EXISTENCE_KO = {
  CRITERIA_MET: '진단 기준 충족',
  INSUFFICIENT_DATA: '판단에 필요한 정보 부족',
  CRITERIA_NOT_MET: '진단 기준 미충족',
  GUIDELINE_REJECTION: '지침상 기각 조합 관측',
  CONFLICTING_EVIDENCE: '서로 다른 근거',
  NOT_ASSESSABLE: '평가 불가',
}
export const existenceKo = (s) => {
  const k = String(s || '')
  const hit = Object.keys(EXISTENCE_KO).find((x) => k.startsWith(x))
  return hit ? EXISTENCE_KO[hit] : k ? '확인 필요' : '없음'
}
export const TIER_TONE = { T1: 'met', T2: 'flag', T3: 'watch' }
export const CERTAINTY_ORDER = ['POSSIBLE', 'SUSPECT', 'LIKELY', 'DIFFERENTIAL', 'TO_TEST', 'CONFIRMED']
// 의사 판단 단계(버튼·말 모두). 배제는 단계 밖(판단 목록에서 '배제'로 표시, 엔진 검토 대상에서 뺌).
export const CERTAINTY_KO = { POSSIBLE: '추정', SUSPECT: '의심', LIKELY: '높은 가능성', DIFFERENTIAL: '감별 필요', TO_TEST: '검사로 확인 예정', CONFIRMED: '확정', RULED_OUT: '배제' }

// 기존 질환 개념 표시 이름(엔진 응답에 이름이 없을 때) — 엔진 지원 질환 이름과 같게
export const CONCEPT_KO = {
  'MM:COPD': 'COPD', 'MM:HEART_FAILURE': '심부전', 'MM:CKD': '만성 신장병', 'MM:T2D': '제2형 당뇨병', 'MM:PE': '폐색전증',
  'MM:COPD_EXACERBATION': 'COPD 급성 악화', 'MM:PNEUMONIA': '지역사회 획득 폐렴', 'MM:MYOCARDIAL_INFARCTION': '급성 심근경색', 'MM:LUNG_CANCER': '폐암',
}

// 병명이 확정됐을 때 환자에게 주는 주의 사항. 원문 = 미국 국립의학도서관 MedlinePlus 환자 안내(공공 저작물), 2026-12-03 받음,
// 로컬 사본 integration/sources_patient/. 원문 내용을 쉬운 한국어로 옮긴 것(새 내용 추가 없음). 의료진 검수 전.
export const CARE_AFTER = {
  폐색전증: {
    source: 'MedlinePlus(미국 국립의학도서관) 환자 안내: 정맥 혈전 퇴원 안내(000027), 혈액 희석제',
    doList: [
      '피를 묽게 하는 약(항응고제)은 처방받은 그대로 드세요. 한 번 빠뜨렸을 때 어떻게 할지 미리 물어 두세요.',
      '오래 같은 자세로 앉거나 누워 있지 마세요. 다리를 오래 꼬고 앉지 마세요.',
      '차로 이동할 때는 자주 내려서 걸으세요. 버스·기차·비행기에서는 자주 일어나 걸으세요.',
      '앉아 있을 때는 발가락을 움직이고 종아리에 힘을 줬다 풀었다 하세요.',
      '담배는 끊으세요.',
      '의사가 괜찮다고 하면 물을 하루 1.5~2리터 드세요.',
      '어떤 운동과 활동이 괜찮은지 의사에게 물어보세요.',
    ],
    whileOnMeds: [
      '다른 약, 영양제, 비타민, 술과 함께 먹어도 되는지 의사·약사에게 꼭 알리세요.',
      '약이 알맞게 듣는지 피검사를 자주 할 수 있습니다.',
    ],
    callNow: [
      '숨이 차요',
      '숨을 크게 쉴 때 더 심해지는 가슴 통증',
      '기침할 때 피가 나와요',
      '다리가 더 붓거나, 피부가 창백하거나 파랗거나 차가워요',
      '열이나 오한이 있어요',
      '잇몸이나 코의 피가 잘 멈추지 않아요',
      '소변이 붉거나 갈색, 변이 붉거나 검어요',
      '생리 양이 평소보다 훨씬 많아요',
      '심한 두통이나 복통, 이유 없는 멍',
      '넘어지거나 머리를 부딪혔어요',
    ],
  },
}

// 89회차: 검사 설명 화면의 환자용 증상 문구 → 통합 어휘 개념(엔진 입력). 문구마다 사람이 정한 대응(추정 연결 없음).
// 'A 또는 B' 처럼 하나로 정할 수 없는 문구는 빈 목록 = 엔진에 넣지 않고 의사 화면 기록에만 남긴다.
// 여러 개념에 걸친 문구('기침과 가래')는 '있음'일 때만 넣고 '없음'은 넣지 않는다(둘 중 하나만 있을 수 있음).
export const PATIENT_SYMPTOM_CONCEPTS = {
  '갑자기 심해지는 숨참': ['SX:DYSPNEA'],
  '숨 쉴 때 찌르는 가슴 통증': ['SX:PLEURITIC_PAIN'],
  '한쪽 다리가 붓거나 아픔': [],
  '피 섞인 가래': ['SX:HEMOPTYSIS'],
  '어지럽거나 정신을 잃음': [],
  '평소보다 숨이 더 참': ['SX:DYSPNEA_WORSENING'],
  '기침이 늘어남': ['SX:COUGH_WORSENING'],
  '가래가 많아지거나 색이 변함': ['SX:SPUTUM_INCREASE'],
  '열 또는 오한': [],
  '기침과 가래': ['SX:COUGH', 'SX:SPUTUM'],
  '숨 쉴 때 아픈 가슴': ['SX:PLEURITIC_PAIN'],
}
