// 환자용 진료 기록 = 기준 데이터 하나. 미리보기·환자 화면·저장이 모두 이 객체 하나를 쓴다(따로 만들지 않음).
// 쉬운 말만: 검사·질환 문구는 catalog 의 환자용 문장(출처 원문 기반, 의료진 검수 전)과 의사가 직접 쓴 안내만 넣는다.
// MedMap 엔진 판정·확률은 넣지 않는다(환자에게 진단처럼 보이지 않게). 질환명은 의사가 말한 단계(의심/확정)를 그대로 따른다.
import { CARE_AFTER, DISEASE_PATIENT, TESTS } from './catalog.js'
import { isoAt } from './engine.js'
import { buildHealthMap } from './healthMap.js'

export const RECORD_SCHEMA = 'medmap-patient-visit-record/v1'
export const DOCTOR_SCHEMA = 'medmap-doctor-visit-note/v1'

const md = (d) => `${Number(d.slice(5, 7))}월 ${Number(d.slice(8, 10))}일`

// 환자에게 보이는 질환 이름 풀이. 출처: DISEASE_PATIENT(ESC 2019·GOLD 2026·Prim Care 2018) + 기존 질환 COPD 는 GOLD 2026 정의 문장.
export const PLAIN_DISEASE = {
  COPD: '숨길과 폐에 오래 이상이 생겨 숨이 차고 기침·가래가 이어지는 폐 질환',
  ...Object.fromEntries(Object.entries(DISEASE_PATIENT).map(([k, v]) => [k, v.plain])),
}

// 의사가 직접 쓴 안내 속 어려운 말 → 쉬운 말 제안(자동으로 바꾸지 않고 의사에게 알려만 준다)
export const JARGON = [
  { term: '항응고제', plain: '피를 묽게 하는 약' },
  { term: 'CTPA', plain: '가슴 CT 혈관조영 검사' },
  { term: 'D-dimer', plain: '혈전이 있는지 보는 피검사' },
  { term: '정맥혈전색전증', plain: '다리나 폐 혈관에 생긴 혈전' },
  { term: 'VTE', plain: '다리나 폐 혈관에 생긴 혈전' },
  { term: 'PE', plain: '폐색전증(폐 혈관이 혈전으로 막히는 병)' },
  { term: 'DOAC', plain: '먹는 혈전 예방약' },
  { term: 'SpO2', plain: '혈액 속 산소 수치' },
  { term: 'f/u', plain: '다시 진료' },
  { term: 'PRN', plain: '필요할 때만' },
  { term: 'bid', plain: '하루 2번' },
  { term: 'qd', plain: '하루 1번' },
]
export function jargonIn(text) {
  const t = String(text || '')
  return JARGON.filter((j) => (/^[A-Za-z/0-9-]+$/.test(j.term) ? new RegExp(`(^|[^A-Za-z])${j.term.replace(/[/-]/g, '\\$&')}([^A-Za-z]|$)`, 'i').test(t) : t.includes(j.term)))
}

const STAGE_KO = { RULED_OUT: '아닌 것으로 확인', CONFIRMED: '확인됨', LIKELY: '가능성이 높아 확인하는 중', DIFFERENTIAL: '다른 병과 구별하는 중', TO_TEST: '검사로 확인하는 중', SUSPECT: '의심, 아직 확인 중', POSSIBLE: '가능성을 살펴보는 중' }

// 오늘 검사 상태(미시행·설명함·결과 대기·결과) — 의사 화면과 환자 기록이 같은 판정을 쓴다
// 결과 성격(표시용): 정상·이상·불명확·점수. 결과 값 이름에서만 정한다(새 판정 없음).
export const RESULT_TONE = {
  NORMAL: 'NORMAL', SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT: 'ABNORMAL', ISOLATED_SUBSEGMENTAL_DEFECT: 'ABNORMAL', NON_DIAGNOSTIC: 'UNCLEAR',
  LOW: 'SCORE', INTERMEDIATE: 'SCORE', HIGH: 'SCORE',
}
export const RESULT_TONE_KO = { NORMAL: '정상', ABNORMAL: '이상', UNCLEAR: '불명확', SCORE: '점수' }

// 검사 상태: 미시행·설명함·추가 설명 요청·동의(미시행)·거절·시행 후 결과 대기·결과(정상/이상/불명확). 동의 ≠ 시행.
export function testStatuses(state) {
  const out = []
  const orders = state.orders || {}
  const keys = new Set([...Object.keys(state.shares), ...Object.keys(orders), ...Object.values(state.results).filter((r) => !r.prior).map((r) => r.key)])
  for (const k of keys) {
    const t = TESTS[k]
    if (!t) continue
    const share = state.shares[k]
    const r0 = t.engine ? state.results[t.engine.code] : null
    const res = r0 && !r0.prior ? r0 : null
    const status = res ? 'RESULTED' : orders[k] ? 'PENDING' : share?.status === 'ACCEPT' ? 'CONSENTED' : share?.status === 'DECLINE' ? 'DECLINED' : share?.status === 'MORE' ? 'MORE' : share ? 'EXPLAINED' : 'NOT_DONE'
    out.push({ key: k, label: t.label, plainTitle: t.patient?.title || null, status, result: res, tone: res ? RESULT_TONE[res.value] || null : null, share, order: orders[k] || null, prior: Boolean(share?.prior || orders[k]?.prior) })
  }
  return out
}
export const TEST_STATUS_KO = { RESULTED: '결과 나옴', PENDING: '시행, 결과 대기', CONSENTED: '동의, 미시행', DECLINED: '거절', MORE: '추가 설명 요청', EXPLAINED: '설명함, 결정 전', NOT_DONE: '미시행' }

// 환자 기록용: 의사가 확인한 판단(버튼 선택, 또는 말에서 뽑은 뒤 '맞음' 확인)만, 질환별 마지막 것
export function latestVerified(state) {
  const latest = new Map()
  state.statements.forEach((s) => { if (s.verified !== false) latest.set(s.label, s) })
  return [...latest.values()]
}
export const unverifiedStatements = (state) => latestStatements(state).filter((s) => s.verified === false)

export function latestStatements(state) {
  const latest = new Map()
  state.statements.forEach((s) => latest.set(s.label, s))
  return [...latest.values()]
}

// input = { treatment, medicines, nextDate, nextReason, care: {질환: bool} }, visit = { visit_id, visit_no, date, kind }
export function buildPatientRecord(state, input, visit) {
  const p = state.patient
  const symptoms = [...state.findings.values()]
    .filter((f) => f.status === 'PRESENT' && !f.history && !f.implied_from) // 함의로 만든 소견은 환자가 말한 증상이 아님
    .map((f) => ({ name: f.symptom || f.label, detail: [f.baseline ? '평소부터 있던 증상' : null, f.onset ? f.onset.replace(/\s*시작$/, '부터') : null].filter(Boolean).join(', ') }))
  const stmts = latestVerified(state) // 확인 안 된 말 판단은 환자 기록에 넣지 않음
  const tests = testStatuses(state).filter((t) => t.plainTitle) // 환자용 설명이 있는 검사만(가능성 점수처럼 의사용 도구는 환자 기록에 넣지 않음)
  const testRows = tests.map((t) => {
    const T = TESTS[t.key]
    return {
      title: t.plainTitle || t.label,
      why: T.patient?.why || null,
      status: { RESULTED: '결과가 나왔습니다', PENDING: '검사를 받았고 결과를 기다리고 있습니다', CONSENTED: '받기로 했고 아직 받지 않았습니다', DECLINED: '받지 않기로 했습니다', MORE: '설명을 더 듣기로 했습니다', EXPLAINED: '설명을 들었고 아직 정하지 않았습니다', NOT_DONE: '아직 받지 않았습니다' }[t.status],
      result: t.result ? (T.resultPlain?.[t.result.value] || null) : null,
    }
  })
  // V9: 판정 근거(쉬운 말) = 이 병을 가르는 검사 중 결과가 나온 것 + 진료 때 환자가 말한 지금 증상. 의사가 미리보기에서 보고 승인한다.
  // MedMap 점수·후보·확률은 넣지 않는다. 근거가 없으면 '진찰과 말씀하신 증상으로 판단'.
  const presentNames = symptoms.map((x) => x.name)
  const reasonsFor = (label) => {
    const out = tests.filter((t) => t.result && (TESTS[t.key]?.distinguishes || []).includes(label) && TESTS[t.key]?.resultPlain?.[t.result.value]).map((t) => TESTS[t.key].resultPlain[t.result.value])
    if (presentNames.length) out.push(`진료 때 말씀하신 증상: ${presentNames.join(', ')}`)
    return out.length ? out : ['진찰과 말씀하신 내용으로 의사가 판단했어요']
  }
  const confirmed = stmts.filter((s) => s.certainty === 'CONFIRMED').map((s) => ({ name: s.label, plain: PLAIN_DISEASE[s.label] || null, stage: STAGE_KO.CONFIRMED, reasons: reasonsFor(s.label), without_test: !tests.some((t) => t.result && (TESTS[t.key]?.distinguishes || []).includes(s.label)) }))
  const confirmedNames = new Set(confirmed.map((c) => c.name))
  const unconfirmed = [
    ...stmts.filter((s) => s.certainty !== 'CONFIRMED' && s.certainty !== 'RULED_OUT' && !confirmedNames.has(s.label)).map((s) => ({ name: s.label, plain: PLAIN_DISEASE[s.label] || null, stage: STAGE_KO[s.certainty] || '확인 중' })),
    ...testRows.filter((t) => !t.result && /기다리고/.test(t.status)).map((t) => ({ name: t.title, plain: null, stage: '결과 대기' })),
  ]
  const ruledOut = stmts.filter((s) => s.certainty === 'RULED_OUT').map((s) => ({ name: s.label, plain: PLAIN_DISEASE[s.label] || null, stage: STAGE_KO.RULED_OUT }))
  const care = Object.entries(input.care || {}).filter(([d, on]) => on && confirmedNames.has(d) && CARE_AFTER[d]).map(([d]) => ({ disease: d, ...CARE_AFTER[d] }))
  const lines = (s) => String(s || '').split('\n').map((x) => x.trim()).filter(Boolean)
  const plan = carePlanOf(input.carePlan)
  // 89회차: 내 건강 지도(증상·검사 → 확정 진단 → 승인된 지침, 지식상 관련만 — 원인 아님). 확정 진단이 있을 때만.
  const known = p.known_conditions.map((k) => ({ name: k.label, plain: PLAIN_DISEASE[k.label] || null }))
  const healthMap = confirmed.length || known.length ? buildHealthMap({
    findings: [...state.findings.values()],
    tests: tests.map((t) => ({ key: t.key, title: t.plainTitle || t.label, result: t.result ? (TESTS[t.key]?.resultPlain?.[t.result.value] || null) : null })),
    confirmed, known, guidelines: plan?.guidelines || [],
  }) : null
  return {
    schema: RECORD_SCHEMA,
    patient: { id: p.id, name: p.name },
    visit: { visit_id: visit.visit_id, visit_no: visit.visit_no, date: visit.date, date_ko: md(visit.date), kind: visit.kind },
    reason: state.scenario?.reason_plain || null,
    known: p.known_conditions.map((k) => ({ name: k.label, plain: PLAIN_DISEASE[k.label] || null })),
    symptoms,
    confirmed,
    unconfirmed,
    ruled_out: ruledOut,
    tests: testRows,
    treatment: lines(input.treatment),
    medicines: lines(input.medicines),
    care,
    next_visit: input.nextDate ? { date: input.nextDate, date_ko: md(input.nextDate), reason: (input.nextReason || '').trim() || null } : null,
    // V8: 질환 상태(확인 대기는 환자에게 보이지 않음), 구조화 관리 지침(의사가 승인한 것만), 지난 지침 종료 기록
    conditions: (input.conditions || []).filter((c) => c.status !== 'PENDING').map((c) => ({ name: c.label, status: c.status, status_ko: COND_PLAIN[c.status] || c.status })),
    care_plan: plan,
    health_map: healthMap,
    guideline_changes: (input.guidelineChanges || []).map((x) => ({ id: x.id, action: x.action, at: x.at, reason: x.reason || null })),
  }
}

const COND_PLAIN = { ACTIVE_TREATMENT: '지금 치료하고 있어요', CHRONIC: '오래 관리하는 병이에요', RECURRED: '다시 생겼어요', TREATMENT_DONE: '치료를 마쳤어요', RECOVERED: '나았어요', HISTORY: '예전에 앓았던 병이에요', REVISED: '진단이 바뀌었어요', RULED_OUT: '아닌 것으로 확인됐어요' }

// 승인된 지침만, 환자 앱이 바로 쓸 수 있는 형태로(알림·오늘 할 일·재방문 조건 비교)
export function carePlanOf(plan) {
  if (!plan) return null
  const approved = (plan.guides || []).filter((g) => g.approved)
  if (!approved.length) return null
  return {
    demo: approved.some((g) => g.demo),
    guidelines: approved.map((g) => ({
      id: g.id, patient_id: g.patient_id, visit_id: g.visit_id, related: g.related || null, type: g.type, plain: plan.plainOf(g),
      start: g.start || null, end: g.end || null, repeat: g.repeat, reminder: Boolean(g.reminder),
      med: g.type === 'MED' ? { name: g.med.name, dose: g.med.dose, unit: g.med.unit, per_day: Number(g.med.per_day), times: g.med.times, note: g.med.note || null } : null,
      life_kind: g.type === 'LIFESTYLE' ? g.life_kind : null,
      revisit: g.type === 'REVISIT' ? g.revisit : null,
      condition: g.type === 'CONDITIONAL' || g.type === 'EMERGENCY' ? { kind: g.condition.kind, value: g.condition.value === '' ? null : Number(g.condition.value), unit: g.condition.unit || null, symptoms: g.condition.symptoms, days: g.condition.days === '' ? null : Number(g.condition.days) } : null,
      action: g.type === 'CONDITIONAL' || g.type === 'EMERGENCY' ? g.action : null,
      approved: true, created_at: g.created_at, approved_at: g.approved_at, demo: Boolean(g.demo), active: true, history: g.history || [],
    })),
  }
}

// 지난 방문들의 환자 공개 기록에서 지금 적용 중인 지침(종료 기록·종료일이 지난 것 제외). visits = 서버 방문 목록(오래된 순)
export function activeGuidelines(visits, today) {
  const all = new Map()
  for (const v of visits) {
    const c = v.patient?.content
    if (!c) continue
    for (const g of c.care_plan?.guidelines || []) all.set(g.id, { ...g, visit_date: v.date })
    for (const ch of c.guideline_changes || []) if (ch.action === 'END' && all.has(ch.id)) all.delete(ch.id)
  }
  return [...all.values()].filter((g) => !g.end || !today || g.end >= today)
}

// 의사 내부 기록(환자에게 내보내지 않음). 재방문 때 '지난 방문과 비교'의 원자료.
export function buildDoctorNote(state, input, visit, engineView) {
  return {
    schema: DOCTOR_SCHEMA,
    visit: { visit_id: visit.visit_id, visit_no: visit.visit_no, date: visit.date, kind: visit.kind },
    findings: [...state.findings.values()].map((f) => ({ id: f.id, label: f.label, symptom: f.symptom || null, status: f.status, baseline: Boolean(f.baseline), onset: f.onset || null, intensity: f.intensity ?? null, source: f.source, history: Boolean(f.history) })),
    statements: latestStatements(state).map((s) => ({ label: s.label, certainty: s.certainty, certainty_ko: s.certainty_ko, text: s.text, t: s.t, source: s.source || (s.prior ? 'PRIOR' : 'SPEECH'), verified: s.verified !== false })),
    // 검사 시각: 의뢰·결과 도착은 진료 중 기록된 값만(시연은 '시연 시계' = 방문일 09:00 + 진료 경과). 의료진 확인 시각은 기록된 경우만. 만들지 않는다.
    tests: testStatuses(state).map((t) => ({
      key: t.key, label: t.label, status: t.status, tone: t.tone,
      result: t.result ? { value: t.result.value, label: t.result.label } : null,
      times: {
        ordered_at: t.order && !t.order.prior ? isoAt(state.date, t.order.t) : null,
        performed_at: null,
        result_at: t.result ? (t.result.at || isoAt(state.date, t.result.t ?? 0)) : null,
        reviewed_at: t.result?.reviewed_t != null ? isoAt(state.date, t.result.reviewed_t) : null,
        recorded_at: new Date().toISOString(),
        time_source: 'DEMO_CLOCK',
      },
      entered_by: t.result?.by || null,
    })),
    patient_reports: (state.reports || []).map((r) => ({ test: r.test, items: r.items, at: r.at })),
    acks: state.acks || {},
    vitals: state.scenario?.vitals || null,
    pinned: (state.pinned || []).map((x) => ({ segment_id: x.segment_id, speaker: x.speaker, text: x.text, t: x.t })),
    engine_candidates: (engineView?.candidates || []).map((c) => ({ label: c.label, tier: c.tier })),
    conditions: input.conditions || [],
    care_plan: input.carePlan || null,
    treatment: input.treatment || '',
    medicines: input.medicines || '',
    next_visit: input.nextDate ? { date: input.nextDate, reason: input.nextReason || '' } : null,
  }
}

export const visitIdOf = (date, scenarioId) => `V-${date.replace(/-/g, '')}-${String(scenarioId).replace(/[^A-Za-z0-9]/g, '').slice(0, 16)}`
