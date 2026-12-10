// @vitest-environment node
import { describe, expect, it } from 'vitest'
import { adaptExternal, effectiveSpeaker, SegmentError, validateSegment } from './contract.js'
import { extractDoctor, extractPatient, extractSegment } from './extract.js'
import { createSimulatedSource } from './simSource.js'
import { applyResult, applySegment, initialState } from './session.js'
import { buildRequest, toView } from './engine.js'
import { PATIENTS, SCENARIO_COPD_PE } from './scenario.js'

const seg = (o) => ({ session_id: 's', segment_id: 's-1', speaker_id: 'patient', text: '', start_time: 0, end_time: 1, is_final: true, asr_confidence: 0.9, diarization_confidence: 0.9, ...o })

describe('연결 규격', () => {
  it('필수 항목·화자·시간을 검사한다', () => {
    expect(() => validateSegment(seg({ speaker_id: 'nurse' }))).toThrow(SegmentError)
    expect(() => validateSegment(seg({ end_time: -1 }))).toThrow(SegmentError)
    expect(() => validateSegment(seg({ is_final: 'yes' }))).toThrow(SegmentError)
    expect(validateSegment(seg({})).speaker_id).toBe('patient')
  })
  it('화자 신뢰가 낮으면 환자·의사에 배정하지 않는다', () => {
    expect(effectiveSpeaker(seg({ diarization_confidence: 0.4 }))).toBe('unknown')
    expect(effectiveSpeaker(seg({ diarization_confidence: null }))).toBe('unknown')
    expect(effectiveSpeaker(seg({ speaker_id: 'doctor' }))).toBe('doctor')
  })
  it('어댑터는 다른 이름을 바꾸고 모르는 형식은 거부', () => {
    const m = { session_id: 'sid', segment_id: 'id', speaker_id: (r) => (r.spk === 'D' ? 'doctor' : 'patient'), text: 'txt', start_time: 'st', end_time: 'et', is_final: 'fin', asr_confidence: 'a', diarization_confidence: 'd' }
    expect(adaptExternal({ sid: 'x', id: 'y', spk: 'D', txt: '안녕하세요', st: 1, et: 2, fin: true, a: 0.9, d: 0.8 }, m).speaker_id).toBe('doctor')
    expect(() => adaptExternal({ sid: 'x' }, m)).toThrow(SegmentError)
  })
})

describe('추출', () => {
  it('환자: 평소 증상·발생 시점·부정·병력을 나눈다', () => {
    const a = extractPatient('원래 숨이 좀 찬데요, 사흘 전부터 가슴이 아파요.')
    const d = a.find((x) => x.id === 'dyspnea')
    const c = a.find((x) => x.id === 'chest_pain')
    expect(d.baseline).toBe(true)
    expect(c.onset).toBe('사흘 전부터')
    expect(c.baseline).toBe(false)
    expect(extractPatient('가래는 평소랑 비슷해요.')[0]).toMatchObject({ id: 'sputum_increase', status: 'ABSENT' })
    expect(extractPatient('작년에 다리에 혈전이 생겨서 약을 먹었었어요.')[0]).toMatchObject({ id: 'hx_vte', status: 'PRESENT', history: true })
  })
  it('의사: 추정과 확정을 구분하고 질문 속 질환명은 판단으로 쓰지 않는다', () => {
    expect(extractDoctor('폐렴 같네요.').statements[0]).toMatchObject({ label: '지역사회 획득 폐렴', certainty: 'POSSIBLE' })
    expect(extractDoctor('폐렴으로 확진했습니다.').statements[0].certainty).toBe('CONFIRMED')
    expect(extractDoctor('폐색전증 가능성도 확인해 봐야겠네요. 검사를 해 보죠.').statements[0].certainty).toBe('TO_TEST')
    expect(extractDoctor('혹시 폐렴 앓은 적 있으세요?').statements).toEqual([])
  })
  it('부분 인식·화자 미확정은 추출하지 않는다', () => {
    expect(extractSegment(seg({ is_final: false, text: '폐렴으로 확진' }))).toMatchObject({ used: false, reason: 'PARTIAL' })
    expect(extractSegment(seg({ speaker_id: 'unknown', text: '가슴이 아파요' }))).toMatchObject({ used: false, reason: 'SPEAKER_UNCERTAIN' })
  })
})

describe('시뮬레이션 입력', () => {
  it('부분 인식 뒤 확정, 다음 발화 단위 진행·초기화', () => {
    const queue = []
    const timers = { setTimeout: (f) => queue.push(f), clearTimeout: () => {} }
    const src = createSimulatedSource(SCENARIO_COPD_PE.script, { sessionId: 'T', timers })
    const got = []
    src.subscribe((s) => got.push(s))
    src.step()
    while (queue.length) queue.shift()()
    expect(got.at(-1).is_final).toBe(true)
    expect(got.slice(0, -1).every((s) => !s.is_final)).toBe(true)
    expect(src.state).toBe('paused')
    src.reset()
    expect(src.position).toBe(0)
  })
})

describe('세션·엔진 요청', () => {
  const p = PATIENTS[0]
  it('사전 입력 + 대화 + 의사 판단 + 결과가 요청에 들어가고, 기존 질환은 과거 진단 기록으로', () => {
    let st = initialState(p, SCENARIO_COPD_PE)
    st = applySegment(st, seg({ speaker_id: 'patient', segment_id: 'a', text: '작년에 다리에 혈전이 생겨서 약을 먹었었어요.', start_time: 46, end_time: 51 })).state
    const r1 = applySegment(st, seg({ speaker_id: 'doctor', segment_id: 'b', text: 'COPD가 좀 나빠진 것 같네요. 급성 악화 같습니다.', start_time: 28, end_time: 33 }))
    expect(r1.changed).toBe(true)
    st = applyResult(r1.state, 'ctpa', 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT').state
    const req = buildRequest(st)
    const codes = req.observations.map((o) => o.code)
    expect(codes).toEqual(expect.arrayContaining(['MM:HX_COPD_DIAGNOSED', 'MM:CC_DYSPNEA', 'MM:CC_CHEST_PAIN', 'MM:HX_VTE', 'OBS:CTPA_RESULT']))
    expect(req.working_diagnoses.map((w) => w.label)).toEqual(['COPD 급성 악화'])
    expect(req.known_conditions[0].label).toBe('COPD')
    expect(new Date(req.as_of) >= new Date(req.observations.at(-1).at)).toBe(true)
  })
  it('화자 미확정 발화는 상태를 바꾸지 않는다', () => {
    const st = initialState(p, SCENARIO_COPD_PE)
    const r = applySegment(st, seg({ speaker_id: 'unknown', text: '가슴이 아파요', diarization_confidence: 0.4 }))
    expect(r.changed).toBe(false)
    expect(r.state.findings.size).toBe(st.findings.size)
  })
  it('엔진 응답 요약은 엔진 판정을 그대로 옮긴다', () => {
    const v = toView({ combo_review: { findings: [{ literal: 'MM:CC_DYSPNEA', label: '호흡곤란', relations: ['EXPLAINED_BY:MM:COPD', 'SHARED:MM:PE'] }], candidates: [{ concept: 'MM:PE', label: '폐색전증', tier: 'T2', criteria_status: 'INSUFFICIENT_DATA' }] }, reviews: [] })
    expect(v.findings[0].kind).toBe('shared')
    expect(v.candidates[0]).toMatchObject({ tier: 'T2', criteriaKo: '판단에 필요한 정보 부족' })
  })
})

describe('엔진 관계 표지 해석', () => {
  it('UNEXPLAINED_BY_EXISTING 을 설명됨으로 읽지 않는다', async () => {
    const { relKind } = await import('./engine.js')
    expect(relKind(['DISTINGUISHING:MM:PE', 'UNEXPLAINED_BY_EXISTING'])).toBe('distinguishing')
    expect(relKind(['UNEXPLAINED_BY_EXISTING'])).toBe('unexplained')
    expect(relKind(['EXPLAINED_BY:MM:COPD'])).toBe('explained')
    expect(relKind(['EXPLAINED_BY:MM:COPD', 'SHARED:MM:PE'])).toBe('shared')
  })
})

describe('확정된 병의 주의 사항', () => {
  it('의사 발화가 확정일 때만 환자 요약에 들어간다', async () => {
    const { buildPatientSummary, confirmedWithCare } = await import('./Summary.jsx')
    const base = initialState(PATIENTS[0], SCENARIO_COPD_PE)
    const toTest = applySegment(base, seg({ speaker_id: 'doctor', segment_id: 'x1', text: '폐색전증 가능성도 확인해 봐야겠네요. 검사를 해 보죠.' })).state
    expect(confirmedWithCare(toTest)).toEqual([])
    const done = applySegment(toTest, seg({ speaker_id: 'doctor', segment_id: 'x2', text: '검사에서 폐색전증이 확인됐습니다.' })).state
    expect(confirmedWithCare(done)).toEqual([]) // V7: 말에서 뽑은 확정은 의사 확인 전까지 환자 요약에 안 들어감
    const { applyVerify } = await import('./session.js')
    const ok = applyVerify(done, '폐색전증')
    expect(confirmedWithCare(ok)).toEqual(['폐색전증'])
    const s = buildPatientSummary(ok, '', confirmedWithCare(ok))
    expect(s.care[0].callNow).toContain('숨을 크게 쉴 때 더 심해지는 가슴 통증')
    expect(buildPatientSummary(ok, '', []).care).toEqual([])
  })
})

describe('환자용 진료 기록(기준 데이터 1개)', () => {
  it('쉬운 말·의심/확정 구분·엔진 판정 없음·의사용 점수 제외·지난 방문 결과는 오늘 검사가 아님', async () => {
    const { buildPatientRecord, testStatuses, jargonIn } = await import('./record.js')
    const p = { ...PATIENTS[0], prior_results: [{ key: 'ctpa', value: 'NORMAL', label: '혈전 없음', at: '2026-11-01T09:00:00+09:00' }] }
    let st = initialState(p, SCENARIO_COPD_PE)
    expect(testStatuses(st)).toEqual([]) // 지난 방문 결과는 오늘 검사로 세지 않음
    expect(Object.values(st.results)[0].prior).toBe(true)
    st = applySegment(st, { session_id: 's', segment_id: 'd1', speaker_id: 'doctor', text: '폐색전증 가능성이 높습니다. 검사를 해 보죠.', start_time: 1, end_time: 2, is_final: true, asr_confidence: 0.9, diarization_confidence: 0.9 }).state
    st = applyResult(st, 'pe_probability', 'INTERMEDIATE').state
    const visit = { visit_id: 'V-20261206-x', visit_no: 1, date: '2026-12-06', kind: 'FIRST' }
    expect(buildPatientRecord(st, { treatment: '', medicines: '', care: {} }, visit).unconfirmed).toEqual([]) // 확인 전 말 판단은 환자 기록에 없음
    const { applyVerify } = await import('./session.js')
    st = applyVerify(st, '폐색전증')
    const r = buildPatientRecord(st, { treatment: '', medicines: '', care: {} }, visit)
    expect(r.confirmed).toEqual([])
    expect(r.unconfirmed[0].name).toBe('폐색전증')
    expect(r.unconfirmed[0].stage).not.toBe('확인됨')
    const text = JSON.stringify(r)
    expect(text).not.toMatch(/Wells|Geneva|T1|T2|진단 기준|%/)
    expect(buildPatientRecord(st, { treatment: '', medicines: '', care: {} }, visit)).toEqual(r) // 같은 입력 = 같은 기록(미리보기·저장 동일)
    expect(jargonIn('항응고제 bid').map((j) => j.term)).toEqual(['항응고제', 'bid'])
    expect(jargonIn('PE는 PET와 다름').map((j) => j.term)).toEqual(['PE'])
  })
})

describe('의사 판단: 말로 확정·배제, 버튼, 질문 진행', () => {
  it('설명형 확정·절별 배제·망설임은 확정 아님', () => {
    const c = (t) => Object.fromEntries(extractDoctor(t).statements.map((s) => [s.label, s.certainty]))
    expect(c('폐 혈관에 혈전이 보여서 폐색전증입니다.')).toEqual({ 폐색전증: 'CONFIRMED' })
    expect(c('폐렴은 아니고 폐색전증입니다.')).toEqual({ 폐색전증: 'CONFIRMED', '지역사회 획득 폐렴': 'RULED_OUT' })
    expect(c('폐색전증일 가능성이 높습니다.')).toEqual({ 폐색전증: 'LIKELY' }) // V7: 높은 가능성(의심과 구분)
    expect(c('COPD가 좀 나빠진 것 같네요. 급성 악화 같습니다.')).toEqual({ 'COPD 급성 악화': 'POSSIBLE' })
  })
  it('버튼 판단은 마지막 선택 기준, 배제해도 엔진 검토 대상으로 남음(V7)', async () => {
    const { applyJudgment } = await import('./session.js')
    let st = initialState(PATIENTS[0], SCENARIO_COPD_PE)
    st = applyJudgment(st, '폐색전증', 'CONFIRMED', '확정')
    expect(buildRequest(st).working_diagnoses.map((w) => w.label)).toEqual(['폐색전증'])
    st = applyJudgment(st, '폐색전증', 'RULED_OUT', '배제')
    expect(buildRequest(st).working_diagnoses.map((w) => w.label)).toEqual(['폐색전증'])
  })
  it('질문 선택 시 대본의 그 문답을 바로 재생(안내 사건 줄은 건너뜀)', async () => {
    const timers = { setTimeout: (f) => { f(); return 0 }, clearTimeout: () => {} }
    const src = createSimulatedSource(SCENARIO_COPD_PE.script, { sessionId: 'T', timers })
    const got = []
    src.subscribe((s) => s.is_final && got.push(s.text))
    expect(src.playAsk('hx_vte')).toBe(true)
    expect(got).toEqual(['혹시 예전에 다리에 혈전이 생긴 적 있으세요?', '작년에 다리에 혈전이 생겨서 약을 먹었었어요.'])
    expect(src.playAsk('hx_vte')).toBe(false)
  })
})

describe('V7: 판단 분리·재검토·검사 상태·자기보고·방문 이어 받기', () => {
  it('과거 진단·일반 설명은 판단이 아님, 감별 필요 구분', () => {
    const x = extractDoctor('폐색전증으로 진단받고 치료 중인데 좋아지고 있습니다.')
    expect(x.statements).toEqual([])
    expect(x.mentions[0]).toMatchObject({ label: '폐색전증', kind: 'HISTORY' })
    expect(extractDoctor('보통 폐렴은 열이 나요.').statements).toEqual([])
    expect(extractDoctor('폐렴과 감별이 필요합니다.').statements[0].certainty).toBe('DIFFERENTIAL')
  })
  it('배제 뒤 새 근거가 생기면 재검토 알림, 같은 근거로 확인하면 다시 안 알림, 의사 판단은 그대로', async () => {
    const { reconsiderOf } = await import('./DecisionPanel.jsx')
    const s = { label: '폐색전증', certainty: 'RULED_OUT', t: 10 }
    const hist = [{ t: 5, cands: [['폐색전증', 'T3', ['MM:CC_CHEST_PAIN']]] }]
    const same = { tier: 'T3', distinguishing: ['MM:CC_CHEST_PAIN'], risk: [] }
    expect(reconsiderOf('폐색전증', s, same, hist, {}, {})).toBeNull()
    const more = { tier: 'T2', distinguishing: ['MM:CC_CHEST_PAIN'], risk: ['MM:HX_VTE'] }
    const r = reconsiderOf('폐색전증', s, more, hist, {}, { 'MM:HX_VTE': '이전 정맥혈전색전증' })
    expect(r.added).toEqual(['이전 정맥혈전색전증'])
    expect(r.rose).toBe(true)
    expect(reconsiderOf('폐색전증', s, more, hist, { 폐색전증: r.key }, {})).toBeNull()
    expect(s.certainty).toBe('RULED_OUT')
  })
  it('검사: 동의 ≠ 시행, 거절·결과 정상/이상/불명확 구분', async () => {
    const { applyOrder, applyShare } = await import('./session.js')
    const { testStatuses } = await import('./record.js')
    let st = initialState(PATIENTS[0], SCENARIO_COPD_PE)
    st = applyShare(st, 'ctpa', 'ACCEPT', 'PATIENT')
    expect(testStatuses(st)[0].status).toBe('CONSENTED')
    st = applyOrder(st, 'ctpa')
    expect(testStatuses(st)[0].status).toBe('PENDING')
    for (const [v, tone] of [['NORMAL', 'NORMAL'], ['SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT', 'ABNORMAL'], ['NON_DIAGNOSTIC', 'UNCLEAR']]) {
      expect(testStatuses(applyResult(st, 'ctpa', v).state)[0]).toMatchObject({ status: 'RESULTED', tone })
    }
    expect(testStatuses(applyShare(initialState(PATIENTS[0], SCENARIO_COPD_PE), 'ctpa', 'DECLINE', 'PATIENT'))[0].status).toBe('DECLINED')
  })
  it('환자 자기보고는 엔진 입력에 들어가지 않음', async () => {
    const { applyReport } = await import('./session.js')
    const st = applyReport(initialState(PATIENTS[0], SCENARIO_COPD_PE), { test: 'ctpa', items: [{ disease: '폐색전증', symptom: '한쪽 다리가 붓거나 아픔' }], msg_id: 3 })
    expect(st.reports).toHaveLength(1)
    expect(JSON.stringify(buildRequest(st))).not.toContain('다리가 붓')
  })
  it('다음 방문: 동의만 하고 안 받은 검사 = 동의·미시행, 시행 후 결과 대기 = 결과 대기, 확정 없이도 재진 가능', async () => {
    const { followupPatient, visitOptions } = await import('./ConsultApp.jsx')
    const { testStatuses } = await import('./record.js')
    const note = (tests, statements = []) => ({ visit_id: 'V-20261206-a', visit_no: 1, date: '2026-12-06', doctor: { content: { tests, statements, findings: [] } } })
    const scenario = { visit_kind: 'RESULT', previsit_timeline: [] }
    const p1 = followupPatient(PATIENTS[0], [note([{ key: 'ctpa', label: 'CT', status: 'CONSENTED' }])], scenario)
    expect(testStatuses(initialState(p1, SCENARIO_COPD_PE))[0].status).toBe('CONSENTED')
    const p2 = followupPatient(PATIENTS[0], [note([{ key: 'ctpa', label: 'CT', status: 'PENDING' }])], scenario)
    expect(testStatuses(initialState(p2, SCENARIO_COPD_PE))[0].status).toBe('PENDING')
    expect(visitOptions([note([], [{ label: 'COPD 급성 악화', certainty: 'SUSPECT' }])]).REVISIT).toBe(true)
  })
})

describe('V8: 다음 방문 이월·검사 시각·질환 상태·정정·환자 앱 기록', () => {
  const visit = (date, content, n = 1) => ({ visit_id: `V-${date.replace(/-/g, '')}-a`, visit_no: n, date, kind: 'FIRST', doctor: { content } })
  const base = { findings: [], tests: [], statements: [] }
  it('확인 안 된 말 추출 확정은 다음 방문 기존 질환으로 안 넘어감(내부 기록으로만), 승인된 것만 넘어감', async () => {
    const { followupPatient } = await import('./ConsultApp.jsx')
    const un = followupPatient(PATIENTS[0], [visit('2026-12-06', { ...base, statements: [{ label: '폐색전증', certainty: 'CONFIRMED', source: 'SPEECH', verified: false, text: 'x' }] })], { visit_kind: 'REVISIT' })
    expect(un.known_conditions.map((k) => k.label)).toEqual(['COPD'])
    expect(un.prior_unverified.map((s) => s.label)).toEqual(['폐색전증'])
    const ok = followupPatient(PATIENTS[0], [visit('2026-12-06', { ...base, statements: [{ label: '폐색전증', certainty: 'CONFIRMED', source: 'BUTTON', verified: true, text: 'x' }] })], { visit_kind: 'REVISIT' })
    expect(ok.known_conditions.map((k) => k.label)).toEqual(['COPD', '폐색전증'])
  })
  it('검사 시각은 저장값 그대로, 없으면 만들지 않고 엔진에도 안 넣음', async () => {
    const { followupPatient } = await import('./ConsultApp.jsx')
    const withTime = { key: 'ctpa', label: 'CT', status: 'RESULTED', result: { value: 'NORMAL', label: '혈전 없음' }, times: { result_at: '2026-12-06T01:40:00.000Z', recorded_at: '2026-12-06T02:00:00Z', time_source: 'DEMO_CLOCK' } }
    const noTime = { key: 'ctpa', label: 'CT', status: 'RESULTED', result: { value: 'NORMAL', label: '혈전 없음' } }
    const p1 = followupPatient(PATIENTS[0], [visit('2026-12-06', { ...base, tests: [withTime] })], { visit_kind: 'REVISIT' })
    expect(p1.prior_results[0].at).toBe('2026-12-06T01:40:00.000Z')
    const p2 = followupPatient(PATIENTS[0], [visit('2026-12-06', { ...base, tests: [noTime] })], { visit_kind: 'REVISIT' })
    expect(p2.prior_results[0].at).toBeNull()
    expect(Object.keys(initialState(p2, SCENARIO_COPD_PE).results)).toEqual([])
    expect(JSON.stringify(p2)).not.toContain('T09:02')
  })
  it('질환 상태: 회복·치료 완료는 과거력, 만성·치료 중·재발만 현재 질환, 이전 상태 이력 보존', async () => {
    const { followupPatient } = await import('./ConsultApp.jsx')
    const conds = [{ label: '폐색전증', status: 'RECOVERED', since: '2026-12-06', changed_at: '2026-12-20', reason: '치료 종료', history: [{ from: 'ACTIVE_TREATMENT', to: 'RECOVERED', at: '2026-12-20', reason: '치료 종료' }] }, { label: 'COPD', status: 'CHRONIC', history: [] }]
    const p = followupPatient(PATIENTS[0], [visit('2026-12-20', { ...base, conditions: conds })], { visit_kind: 'REVISIT' })
    expect(p.known_conditions.map((k) => k.label)).toEqual(['COPD'])
    expect(p.history.join(' ')).toContain('폐색전증(회복')
    expect(p.conditions.find((c) => c.label === '폐색전증').history).toHaveLength(1)
  })
  it('정정: 늦게 온 결과 = 새 판 내용(이전 결과·이유 보존), 의료진 확인+알림일 때만 환자 기록 변경', async () => {
    const { applyCorrection } = await import('./Correction.jsx')
    const v = { visit_id: 'V-20261206-a', date: '2026-12-06', doctor: { content: { ...base, tests: [{ key: 'ctpa', label: 'CT', status: 'PENDING', result: null, times: { ordered_at: 'o' } }] } }, patient: { content: { tests: [], unconfirmed: [{ name: '가슴 CT 혈관조영 검사' }] } } }
    const a = applyCorrection(v, { kind: 'TEST_RESULT', test: 'ctpa', value: 'NORMAL', resultAt: null, reviewed: false, share: false, reason: '결과 도착' }, '2026-12-07T01:00:00Z')
    expect(a.doc.tests[0]).toMatchObject({ status: 'RESULTED', times: { ordered_at: 'o', result_at: null, reviewed_at: null, time_source: 'UNKNOWN' } })
    expect(a.doc.corrections[0]).toMatchObject({ from: null, reason: '결과 도착' })
    expect(a.pat.tests).toEqual([])
    const b = applyCorrection(v, { kind: 'TEST_RESULT', test: 'ctpa', value: 'NORMAL', resultAt: '2026-12-07T00:30:00Z', reviewed: true, share: true, reason: '결과 도착' }, '2026-12-07T01:00:00Z')
    expect(b.pat.tests[0].result).toContain('보이지 않았습니다')
    expect(b.pat.unconfirmed).toEqual([])
    expect(v.doctor.content.tests[0].status).toBe('PENDING') // 원본 그대로(새 판으로 저장)
  })
  it('환자 앱 구조화 기록 → 사전 입력: 있음·없음·불확실·심해짐, 다른 사람 증상 제외, 약·알레르기', async () => {
    const { handoffToPrevisit } = await import('./previsitImport.js')
    const s = (name, o) => ({ name, status: 'present', body_site: null, onset: null, severity: null, source_text: name, ...o })
    const pv = handoffToPrevisit({ handoffId: 'h', records: [
      { id: 'r1', recordedAt: '2026-12-01T10:00:00Z', intake: { symptoms: [s('호흡곤란', { severity: '7점' }), s('발열', { status: 'absent' })], medications: ['약'], allergies: [], medical_history: [], others_symptoms: [{ person: '아내', symptom: '기침', source_text: 'x' }] } },
      { id: 'r2', recordedAt: '2026-12-03T10:00:00Z', intake: { symptoms: [s('흉통', { trend: 'worsening' }), s('기침', { status: 'uncertain' })], medications: [], allergies: ['조영제'], medical_history: [] } },
    ] }, 't')
    expect(pv.timeline.map((e) => [e.symptom, e.change, e.intensity])).toEqual([['호흡곤란', '시작', 7], ['발열', '없음', null], ['흉통', '심해짐', null], ['기침', '불확실', null]])
    expect(pv.others_symptoms).toHaveLength(1)
    expect(pv.timeline.some((e) => e.symptom === '기침' && e.change !== '불확실')).toBe(false)
    const { previsitFindings } = await import('./session.js')
    const f = previsitFindings({ previsit: { timeline: pv.timeline } })
    expect(f.get('dyspnea').status).toBe('PRESENT')
    expect(f.get('cough').status).toBe('UNCERTAIN')
    expect(f.get('cough').engine).toBeNull()
  })
})
