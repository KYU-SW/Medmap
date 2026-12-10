// 시연용 규칙 추출 어휘(한국어 진료 대화). 실제 의료정보 추출 모듈이 아님 — 시연 대본 범위의 표현만 다룬다(integration/CONSULT_DEMO.md §4).
// engine: 연구 엔진(BASE-11)이 읽는 관찰 코드. null = 엔진에 넣지 않는 소견(엔진 어휘 없음 — 화면에 '엔진 미반영'으로 표시).

export const SYMPTOMS = [
  { id: 'dyspnea', label: '호흡곤란', engine: 'MM:CC_DYSPNEA', any: ['숨이 차', '숨이 좀 차', '숨이 찬', '숨이 좀 찬', '숨차', '숨참', '호흡곤란', '숨쉬기 힘들', '숨이 가빠'] },
  { id: 'chest_pain', label: '흉통', engine: 'MM:CC_CHEST_PAIN', any: ['가슴이 아파', '가슴 통증', '흉통', '가슴이 찌르'] },
  { id: 'pleuritic', label: '숨 들이쉴 때 심해지는 통증', engine: null, any: ['크게 쉬면', '깊게 쉬면', '숨 쉴 때 더 아프', '들이쉴 때'] },
  { id: 'cough', label: '기침', engine: 'MM:CC_COUGH', any: ['기침이 나', '기침을 해', '기침이 있'] },
  { id: 'hemoptysis', label: '객혈', engine: 'MM:CC_HEMOPTYSIS', any: ['피가래', '피 섞인 가래', '객혈', '피를 토'] },
  { id: 'sputum_increase', label: '가래 증가', engine: 'MM:COUGH_SPUTUM_INCREASE', any: ['가래가 늘', '가래가 많아', '가래는 평소', '가래가 평소', '가래 색'] },
  { id: 'syncope', label: '실신·실신할 것 같은 느낌', engine: 'MM:CC_SYNCOPE', any: ['기절', '쓰러', '정신을 잃'] },
  { id: 'leg_swelling', label: '다리 부종', engine: null, any: ['다리가 붓', '다리 부', '발목이 붓'] },
  { id: 'hx_vte', label: '이전 정맥혈전색전증(다리 혈전)', engine: 'MM:HX_VTE', any: ['혈전', '피떡'], history: true },
  { id: 'hx_fracture', label: '하지 골절', engine: 'MM:HX_LOWER_LIMB_FRACTURE', any: ['다리가 부러', '다리 골절'], history: true },
]

// 부정·변화 없음 표현(같은 절 안). '평소랑 비슷' = 증가 없음.
export const NEGATION = ['없어요', '없습니다', '안 나', '안 아', '아니요', '아니에요', '비슷해요', '비슷합니다', '그대로', '안 늘', '늘지 않']
export const BASELINE = ['원래', '평소에도', '늘 ', '항상', '예전부터', '오래전부터']
export const ONSET_RE = /(하루|이틀|사흘|나흘|\d+\s*일|\d+\s*주|어제|오늘|일주일)\s*(전부터|전에|부터|째)/

// 의사 발화의 진단 표현(엔진 지원 질환 이름 — 서버 /v1/integration/cdss/support 의 이름과 같게).
export const DIAGNOSES = [
  { label: 'COPD 급성 악화', any: ['copd가 좀 나빠', 'copd 급성 악화', '급성 악화', 'copd 악화'] },
  { label: '폐색전증', any: ['폐색전증', '폐동맥 색전', '폐에 혈전'] },
  { label: '지역사회 획득 폐렴', any: ['폐렴'] },
  { label: '심부전', any: ['심부전', '심장 기능이 떨어'] },
  { label: '급성 심근경색', any: ['심근경색', '심장마비'] },
  { label: '폐암', any: ['폐암'] },
]

// 확실성(문장 단위). 위에서부터 먼저 맞는 것: 배제 > 확정(강) > 검사로 확인 > 의심 > 추정 > 확정(설명형).
// '확정(설명형)' = 환자에게 설명하며 '~입니다/~이에요'로 말하는 경우. 앞의 어떤 망설임 표현도 없을 때만 확정으로 본다
// (예: '폐색전증입니다' = 확정, '폐색전증일 가능성이 높습니다' = 의심).
export const CERTAINTY = [
  // 판단이 아닌 언급(판단 목록에 넣지 않고 대화 창에만 표시): 일반 설명·다른 사람 이야기, 과거 진단
  { level: 'GENERAL', ko: '일반 설명', judgment: false, any: ['보통 ', '일반적으로', '환자분들은', '분들은', '대부분', '흔히', '이라는 병은', '라는 병은'] },
  { level: 'HISTORY', ko: '과거 진단', judgment: false, any: ['진단받', '진단 받', '진단을 받', '앓으셨', '앓았', '예전에 걸리'] },
  { level: 'RULED_OUT', ko: '배제', any: ['아닙니다', '아니에요', '아니네요', '배제됐', '배제되었', '배제합니다', '은 아니고', '는 아니고'] },
  { level: 'CONFIRMED', ko: '확정', any: ['확진', '확인됐', '확인되었', '진단합니다', '으로 진단'] },
  { level: 'TO_TEST', ko: '검사로 확인 예정', any: ['확인해 봐야', '검사를 해', '검사해 보', '검사로 확인', '배제해야', '확인해 보죠'] },
  { level: 'DIFFERENTIAL', ko: '감별 필요', any: ['감별', '구별해야', '구분해야'] },
  { level: 'LIKELY', ko: '높은 가능성', any: ['가능성이 높', '가능성이 큽', '가능성이 커', '거의 확실'] },
  { level: 'SUSPECT', ko: '의심', any: ['의심'] },
  { level: 'POSSIBLE', ko: '추정', any: ['같네요', '같습니다', '것 같아', '가능성', '일 수도', '아닐까'] },
  // 설명형 확정: 앞의 어떤 표현도 없을 때만
  { level: 'CONFIRMED', ko: '확정', any: ['입니다', '이에요', '예요', '이 맞습니다', '가 맞습니다'] },
]

// 의사 발화 속 검사 계획(표시용)
export const TEST_MENTIONS = [
  { id: 'ctpa', label: '흉부 CT 혈관조영(CTPA)', any: ['ct', '씨티', '혈관조영'] },
  { id: 'ddimer', label: 'D-dimer 혈액검사', any: ['d-dimer', '디다이머'] },
  { id: 'xray', label: '흉부 X선', any: ['엑스레이', 'x선', 'x-ray'] },
  { id: 'ecg', label: '심전도', any: ['심전도'] },
]

// 환자 앱 시계열 기록의 증상 이름 → 소견(엔진 코드). absentWhen: 이 변화면 엔진에는 ABSENT 로(예: 가래 '평소와 같음' = 가래 증가 없음)
export const TIMELINE_SYMPTOMS = {
  숨참: { id: 'dyspnea', label: '호흡곤란', engine: 'MM:CC_DYSPNEA' },
  기침: { id: 'cough', label: '기침', engine: 'MM:CC_COUGH' },
  '가슴 통증': { id: 'chest_pain', label: '흉통', engine: 'MM:CC_CHEST_PAIN' },
  '종아리 당김': { id: 'leg_swelling', label: '종아리 당김', engine: null },
  가래: { id: 'sputum_increase', label: '가래 증가', engine: 'MM:COUGH_SPUTUM_INCREASE', absentWhen: ['평소와 같음', '없음', '좋아짐', '비슷'], unknownWhen: ['있음'] },
  // 친구 환자 앱 증상 이름(V8, 구조화 기록 수신). 같은 소견으로 묶는다.
  호흡곤란: { id: 'dyspnea', label: '호흡곤란', engine: 'MM:CC_DYSPNEA' },
  흉통: { id: 'chest_pain', label: '흉통', engine: 'MM:CC_CHEST_PAIN' },
  '가슴 답답함': { id: 'chest_tightness', label: '가슴 답답함', engine: null },
  발열: { id: 'fever', label: '발열', engine: null },
  객혈: { id: 'hemoptysis', label: '객혈', engine: 'MM:CC_HEMOPTYSIS' },
  기절: { id: 'syncope', label: '실신', engine: 'MM:CC_SYNCOPE' },
  부종: { id: 'leg_swelling', label: '부종', engine: null },
  열: { id: 'fever', label: '발열', engine: null },
}
