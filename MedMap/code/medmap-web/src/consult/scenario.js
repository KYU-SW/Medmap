// 시연 시나리오(합성 — 실제 환자 아님). 기존 COPD 환자에게 새로 폐색전증이 생겼을 가능성을 검토하는 진료.
// 대본 줄 = 화자 분리 결과 조각의 원본(speaker·text·t 초). event 줄 = 비발화 진행(의사가 버튼을 누르는 대신 자동 실행에서 수행할 동작).

export const PATIENTS = [
  {
    id: 'SYN-0412',
    name: '김○○',
    age: 68,
    sex: 'M',
    synthetic: true,
    known_conditions: [{ label: 'COPD', since: '2018-03-02', note: '폐활량 검사로 진단, 흡입기 사용 중' }],
    history: ['흡연 40갑년(3년 전 금연)', '고혈압(약 복용)'],
    medications: ['티오트로피 흡입기 1일 1회', '암로디핀 5mg 1일 1회'],
    allergies: '없음(자가 보고)',
    previsit: {
      source: '환자 앱 사전 입력(MM2 형식, 시연은 합성 자료)',
      received_at: '진료 20분 전',
      // 환자 앱이 날짜·시각별로 쌓은 기록(시계열). change: 시작·심해짐·비슷·좋아짐·평소와 같음·없음. intensity 0~10(환자 자가 점수, 없으면 null)
      timeline: [
        { date: '2026-11-27', time: null, symptom: '숨참', change: '평소와 같음', intensity: null, words: '계단 오르면 숨이 차요. 늘 이 정도예요.' },
        { date: '2026-11-27', time: null, symptom: '기침', change: '평소와 같음', intensity: null, words: '아침에 기침 조금, 늘 하던 정도.' },
        { date: '2026-12-01', time: '19:20', symptom: '종아리 당김', change: '시작', intensity: 2, words: '오른쪽 종아리가 좀 당겨요.' },
        { date: '2026-12-02', time: '08:10', symptom: '종아리 당김', change: '비슷', intensity: 2, words: '종아리 당기는 건 그대로예요.' },
        { date: '2026-12-03', time: '07:30', symptom: '가슴 통증', change: '시작', intensity: 3, words: '숨 쉴 때 가슴이 찌르듯이 아파요.' },
        { date: '2026-12-04', time: '21:40', symptom: '가슴 통증', change: '심해짐', intensity: 5, words: '저녁에 더 아파요. 숨 크게 못 쉬겠어요.' },
        { date: '2026-12-04', time: '21:40', symptom: '열', change: '없음', intensity: null, words: '열은 없어요.' },
        { date: '2026-12-05', time: '08:00', symptom: '가슴 통증', change: '비슷', intensity: 5, words: '어제랑 비슷하게 아파요.' },
        { date: '2026-12-05', time: '08:00', symptom: '숨참', change: '평소와 같음', intensity: null, words: '숨찬 건 평소랑 비슷해요.' },
        { date: '2026-12-05', time: '08:00', symptom: '가래', change: '평소와 같음', intensity: null, words: '가래는 평소랑 같아요.' },
      ],
    },
    last_visit: '2026-09-14 정기 진료. COPD 안정, 흡입기 유지',
    // 이전 검사(합성). 오늘 검사와 구분해 '이전 검사'로만 표시한다.
    prior_tests: [
      { date: '2026-09-14', label: '폐기능 검사', value: 'FEV1/FVC 0.58, FEV1 62%(예측치 대비)', note: '기류 제한, COPD 진단과 일치' },
      { date: '2026-09-14', label: '흉부 X선', value: '폐 과팽창', note: '급성 병변 없음' },
    ],
  },
  {
    id: 'SYN-0377',
    name: '이○○',
    age: 54,
    sex: 'F',
    synthetic: true,
    known_conditions: [{ label: '제2형 당뇨병', since: '2015-06-11', note: '경구약 복용' }],
    history: ['이상지질혈증'],
    medications: ['메트포르민 1000mg 1일 2회'],
    allergies: '없음(자가 보고)',
    previsit: null,
    last_visit: '2026-10-02 정기 진료',
    scenario: null, // 시연 대본 없음(목록 예시)
  },
]

export const SCENARIO_COPD_PE = {
  id: 'copd-pe-v1',
  patient_id: 'SYN-0412',
  title: '초진, 당일 검사·결과',
  visit_kind: 'FIRST',
  as_of_date: '2026-12-06',
  chief_complaint: '사흘 전 시작한 흉통(흡기 시 악화), 기저 호흡곤란',
  reason_plain: '사흘 전부터 가슴이 아파서 오셨습니다.',
  // 오늘 활력징후(합성, 간호 기록 입력 가정). 엔진 입력 아님 — 화면 표시만.
  vitals: { at: '09:00', bp: '132/78', hr: 104, rr: 22, spo2: 91, temp: 36.8 },
  script: [
    { speaker: 'doctor', t: 0, text: '안녕하세요, 오늘은 어디가 불편해서 오셨어요?' },
    { speaker: 'patient', t: 4, dur: 5, text: '원래 숨이 좀 찬데요, 사흘 전부터 가슴이 아파요.' },
    { speaker: 'doctor', t: 11, text: '숨 쉴 때 더 아프세요?' },
    { speaker: 'patient', t: 14, dur: 4, text: '네, 숨을 크게 쉬면 찌르듯이 아파요.' },
    { speaker: 'doctor', t: 19, text: '가래는 평소보다 늘었나요?' },
    { speaker: 'patient', t: 22, text: '가래는 평소랑 비슷해요.' },
    { speaker: 'unknown', t: 25, dur: 2, diar: 0.41, text: '음, 네.' },
    { speaker: 'doctor', t: 28, dur: 5, text: 'COPD가 좀 나빠진 것 같네요. 급성 악화 같습니다.' },
    { event: 'ASK_SUGGESTED', ask: 'hx_vte' },
    { speaker: 'doctor', t: 40, dur: 5, ask: 'hx_vte', text: '혹시 예전에 다리에 혈전이 생긴 적 있으세요?' },
    { speaker: 'patient', t: 46, dur: 5, answer: 'hx_vte', text: '작년에 다리에 혈전이 생겨서 약을 먹었었어요.' },
    { speaker: 'doctor', t: 53, dur: 6, text: '그러면 폐색전증 가능성도 확인해 봐야겠네요. 검사를 해 보죠.' },
    { event: 'SHARE_TEST', test: 'ctpa' },
    { event: 'PATIENT_DECISION', test: 'ctpa', decision: 'ACCEPT' },
    { event: 'ORDER', test: 'ctpa' },
    { event: 'RESULT', key: 'pe_probability', value: 'INTERMEDIATE' },
    { event: 'RESULT', key: 'ctpa', value: 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT' },
    { speaker: 'doctor', t: 140, dur: 6, text: '검사에서 폐색전증이 확인됐습니다. 치료를 바로 시작하겠습니다.' },
    { event: 'END' },
  ],
}

// 재방문(1주 뒤). 이전 방문 기록이 저장돼 있어야 시작할 수 있다(PatientChart 에서 서버 기록 확인).
export const SCENARIO_REVISIT = {
  id: 'copd-pe-revisit-v1',
  patient_id: 'SYN-0412',
  title: '폐색전증 치료 1주 뒤 재방문',
  visit_kind: 'REVISIT',
  as_of_date: '2026-12-13',
  chief_complaint: '폐색전증 치료 1주 경과 확인',
  reason_plain: '폐색전증 치료를 시작하고 1주가 지나 경과를 보러 오셨습니다.',
  vitals: { at: '09:00', bp: '128/76', hr: 84, rr: 18, spo2: 93, temp: 36.6 },
  // 첫 방문 뒤 환자 앱에 쌓인 기록(합성). 재방문 사전 입력으로 쓴다(첫 방문 기록과 섞지 않음).
  previsit_timeline: [
    { date: '2026-12-08', time: '08:30', symptom: '가슴 통증', change: '좋아짐', intensity: 2, words: '가슴 아픈 게 많이 줄었어요.' },
    { date: '2026-12-11', time: '08:30', symptom: '가슴 통증', change: '없음', intensity: 0, words: '이제 안 아파요.' },
    { date: '2026-12-12', time: '20:00', symptom: '숨참', change: '평소와 같음', intensity: null, words: '숨찬 건 원래 정도예요.' },
    { date: '2026-12-12', time: '20:00', symptom: '종아리 당김', change: '없음', intensity: null, words: '종아리도 괜찮아요.' },
    { date: '2026-12-10', time: '07:40', symptom: '기침', change: '시작', intensity: 3, words: '기침이 다시 나요.' },
    { date: '2026-12-10', time: '07:40', symptom: '가래', change: '심해짐', intensity: 3, words: '가래가 늘었어요.' },
  ],
  script: [
    { speaker: 'doctor', t: 0, text: '일주일 지났는데 좀 어떠세요?' },
    { speaker: 'patient', t: 4, dur: 5, text: '가슴 통증은 이제 없어요.' },
    { speaker: 'doctor', t: 10, text: '숨찬 건 어떠세요?' },
    { speaker: 'patient', t: 13, dur: 5, text: '원래 숨이 좀 찬 정도예요.' },
    { speaker: 'patient', t: 19, dur: 4, text: '다리가 붓는 건 없어요.' },
    { speaker: 'patient', t: 24, dur: 4, text: '피 섞인 가래는 없어요.' },
    { speaker: 'patient', t: 29, dur: 5, text: '그런데 사흘 전부터 기침이 나고 가래가 늘었어요.' },
    { speaker: 'doctor', t: 36, dur: 6, text: '폐색전증으로 진단받고 치료 중인데 좋아지고 있습니다. 약은 계속 드세요.' },
    { event: 'END' },
  ],
}

// 초진, 검사 의뢰 후 귀가(결과는 다음 방문에서). 앞부분은 당일 결과 초진과 같은 대본.
const FIRST_PREFIX = SCENARIO_COPD_PE.script.slice(0, SCENARIO_COPD_PE.script.findIndex((x) => x.event === 'RESULT' && x.key === 'ctpa'))
export const SCENARIO_FIRST_ORDER = {
  ...SCENARIO_COPD_PE,
  id: 'copd-pe-order-v1',
  title: '초진, 검사 의뢰 후 귀가',
  script: [
    ...FIRST_PREFIX,
    { speaker: 'doctor', t: 70, dur: 6, text: 'CT는 오늘 찍고, 결과는 내일 오셔서 들으세요.' },
    { event: 'END' },
  ],
}

// 검사 결과 확인 방문(다음 날). 지난 방문에 의뢰한 검사가 결과 대기로 남아 있어야 시작할 수 있다.
export const SCENARIO_RESULT_VISIT = {
  id: 'copd-pe-result-v1',
  patient_id: 'SYN-0412',
  title: '검사 결과 확인 방문',
  visit_kind: 'RESULT',
  as_of_date: '2026-12-07',
  chief_complaint: '어제 의뢰한 가슴 CT 혈관조영 결과 확인',
  reason_plain: '어제 찍은 검사 결과를 들으러 오셨습니다.',
  vitals: { at: '10:00', bp: '130/80', hr: 98, rr: 20, spo2: 92, temp: 36.7 },
  previsit_timeline: [
    { date: '2026-12-06', time: '21:00', symptom: '가슴 통증', change: '비슷', intensity: 5, words: '가슴 아픈 건 어제랑 비슷해요.' },
    { date: '2026-12-06', time: '21:00', symptom: '숨참', change: '평소와 같음', intensity: null, words: '숨찬 건 평소 정도예요.' },
  ],
  script: [
    { speaker: 'doctor', t: 0, text: '어제 찍은 CT 결과가 나왔습니다.' },
    { event: 'RESULT', key: 'ctpa', value: 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT' },
    { speaker: 'patient', t: 6, dur: 4, text: '가슴이 아파요, 어제랑 똑같이요.' },
    { speaker: 'doctor', t: 12, dur: 7, text: '폐 혈관에 혈전이 보여서 폐색전증입니다. 오늘부터 피를 묽게 하는 약을 시작하겠습니다.' },
    { event: 'END' },
  ],
}

export const VISIT_SCENARIOS = {
  FIRST_SAME_DAY: SCENARIO_COPD_PE,
  FIRST_ORDER: SCENARIO_FIRST_ORDER,
  RESULT: SCENARIO_RESULT_VISIT,
  REVISIT: SCENARIO_REVISIT,
}
