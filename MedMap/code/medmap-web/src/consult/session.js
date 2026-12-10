// 진료 세션 상태(순수 함수). 발화 조각·사건 → 상태 갱신. 엔진 호출은 useConsult(훅)가 담당.
import { extractSegment } from './extract.js'
import { TESTS } from './catalog.js'
import { symptomMeta, impliedMeta, concept } from './symptomVocab.js'
import { PATIENT_SYMPTOM_CONCEPTS } from './catalog.js'

const md = (d) => `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`
const isoOf = (e) => `${e.date}T${e.time || '12:00'}:00+09:00`

// 환자 앱 시계열 기록 → 증상별 최신 상태 소견(사전 입력). 원 기록은 previsit.timeline 그대로 화면 '증상 경과'에 쓴다.
export function previsitFindings(patient) {
  const out = new Map()
  // 89회차: 이름 → 통합 어휘(symptomVocab) → 소견. 같은 소견의 다른 이름('숨이 참'·'숨참'·'호흡곤란')은 한 소견으로 묶어 가장 최근 기록을 쓴다.
  const bySym = new Map()
  for (const e of patient.previsit?.timeline || []) {
    const meta = symptomMeta(e.symptom, { words: e.words, body_site: e.detail?.body_site })
    if (!meta) continue
    if (!bySym.has(meta.id)) bySym.set(meta.id, { meta, es: [] })
    bySym.get(meta.id).es.push(e)
  }
  for (const { meta: meta0, es } of bySym.values()) {
    const sorted = [...es].sort((a, b) => isoOf(a).localeCompare(isoOf(b)))
    const last = sorted[sorted.length - 1]
    const sym = last.symptom
    const meta = symptomMeta(sym, { words: last.words, body_site: last.detail?.body_site }) || meta0 // 가장 최근 기록 이름의 상태 규칙(absentWhen 등)을 쓴다
    // '불확실'(환자가 잘 모르겠다고 함)은 있음·없음 어느 쪽으로도 넣지 않는다. unknownWhen = 변화 정보가 없어 엔진 판단에 못 쓰는 값
    if (last.change === '불확실') { out.set(meta.id, { id: meta.id, label: meta.label, engine: null, status: 'UNCERTAIN', source: 'PREVISIT', at: isoOf(last), t: 0, symptom: sym }); continue }
    const absent = last.change === '없음' || last.change === '없어짐' || (meta.absentWhen || []).includes(last.change) // V9: 없어짐 = 소실(지금 없음)
    const start = sorted.find((e) => e.change === '시작')
    out.set(meta.id, {
      id: meta.id, label: meta.label, engine: (meta.unknownWhen || []).includes(last.change) ? null : meta.engine, status: absent ? 'ABSENT' : 'PRESENT', source: 'PREVISIT',
      baseline: !absent && sorted.some((e) => e.change === '평소와 같음'), onset: start ? `${md(start.date)} 시작` : null,
      at: isoOf(last), t: 0, intensity: last.intensity, symptom: sym, concept: meta.concept || null, implies: meta.implies || [],
    })
  }
  // 상위 개념 함의(있음일 때만): '조금만 움직여도 숨이 참' 있음 → 호흡곤란 있음. 없음은 전파하지 않는다(세부 증상 없음 ≠ 상위 증상 없음).
  // 환자가 상위 증상을 따로 기록했으면 그 기록이 우선이다.
  for (const f of [...out.values()]) {
    if (f.status !== 'PRESENT' || !f.concept) continue
    for (const cid of f.implies || []) {
      const m = impliedMeta(cid)
      if (!m || out.has(m.id)) continue
      out.set(m.id, { id: m.id, label: m.label, engine: m.engine, status: 'PRESENT', source: 'PREVISIT', at: f.at, t: 0, symptom: f.symptom, concept: cid, implied_from: f.label })
    }
  }
  return out
}

export function initialState(patient, scenario) {
  const findings = previsitFindings(patient) // 사전 입력(환자 앱 → MM2 시계열)을 진료 시작 시 소견으로
  // 재방문: 지난 방문 검사 결과(서버 저장본)를 원래 시각 그대로 엔진 입력에 넣는다. prior=true 는 '오늘 검사'로 세지 않는다.
  const results = {}
  for (const r of patient.prior_results || []) {
    const test = TESTS[r.key]
    if (test?.engine && r.at) results[test.engine.code] = { key: r.key, value: r.value, label: r.label, testLabel: test.label, at: r.at, time_source: r.time_source, prior: true } // 시각 없는 결과는 엔진에 넣지 않음(만들지 않음)
  }
  // 지난 방문에 의뢰하고 결과를 못 받은 검사 → 오늘 '결과 대기'(지난 방문 의뢰)로 이어 받는다.
  const shares = {}
  const orders = {}
  for (const p of patient.prior_pending || []) {
    const k = typeof p === 'string' ? p : p.key
    if (!TESTS[k]) continue
    shares[k] = { status: 'ACCEPT', by: 'PRIOR', t: 0, prior: true }
    if (typeof p === 'string' || p.status === 'PENDING') orders[k] = { t: 0, by: 'PRIOR', prior: true } // 시행했고 결과 대기. 동의만 했으면 '동의, 미시행'으로 이어짐
  }
  // 바로 앞 방문의 확정 전 의사 판단(결과 확인 방문에서 이어 보기). 확정된 병은 기존 질환으로 들어가므로 여기 넣지 않는다.
  const statements = (patient.prior_statements || []).map((s) => ({ ...s, t: 0, prior: true, segment_id: null, verified: s.verified !== false, text: `지난 방문: ${s.text}` }))
  return {
    patient, scenario, date: scenario?.as_of_date || '2026-12-06', clock: 0,
    transcript: [], partial: null, findings, statements, results, suggestedAsk: null,
    events: [{ t: 0, kind: 'START', text: '진료 시작' }], ended: false, engineVersion: 0, pinned: [], shares, asked: [], answers: {}, acks: {}, reports: [], orders,
  }
}

// 조각 반영. 반환 { state, changed } — changed=true 면 엔진 재평가 필요
export function applySegment(state, seg) {
  if (!seg.is_final) return { state: { ...state, partial: seg }, changed: false }
  const ex = extractSegment(seg)
  const line = { ...seg, extraction: ex }
  const transcript = [...state.transcript.filter((x) => x.segment_id !== seg.segment_id), line]
  let changed = false
  const findings = new Map(state.findings)
  let statements = state.statements
  if (ex.used && ex.speaker === 'patient') {
    for (const f of ex.findings) {
      const prev = findings.get(f.id)
      const next = { ...prev, ...f, baseline: f.baseline || prev?.baseline, onset: f.onset || prev?.onset, t: seg.start_time, source: 'CONVERSATION', segment_id: seg.segment_id }
      if (f.engine && (!prev || prev.status !== next.status)) changed = true // 엔진 입력이 바뀔 때만 재평가
      findings.set(f.id, next)
    }
  }
  if (ex.used && ex.speaker === 'doctor' && ex.statements.length) { // 말에서 뽑은 판단 = 확인 대기(환자 기록에는 의사 확인 뒤에만)
    statements = [...statements, ...ex.statements.map((s) => ({ ...s, source: 'SPEECH', verified: false, t: seg.start_time, segment_id: seg.segment_id, text: seg.text }))]
    changed = true
  }
  return { state: { ...state, transcript, partial: null, findings, statements, clock: Math.max(state.clock, seg.end_time) }, changed }
}

export function applyResult(state, key, value, t, by = 'DOCTOR') {
  const test = TESTS[key]
  if (!test?.engine) return { state, changed: false }
  const label = (test.engine.options.find(([v]) => v === value) || [])[1] || value
  // by: DOCTOR = 의사가 화면에서 입력(입력 시각 = 의료진 확인 시각으로 기록), AUTO = 시연 자동(확인 시각 없음)
  const tt = t ?? state.clock
  const results = { ...state.results, [test.engine.code]: { key, value, label, t: tt, testLabel: test.label, by, reviewed_t: by === 'DOCTOR' ? tt : null } }
  return { state: { ...state, results, events: [...state.events, { t: t ?? state.clock, kind: 'RESULT', text: `${test.label}: ${label}` }] }, changed: true }
}

export function applyShare(state, test, status, by) {
  const shares = { ...state.shares, [test]: { status, by, t: state.clock } }
  const ko = { SHARED: '환자에게 검사 설명 공유', ACCEPT: '환자: 검사 받기로 함', DECLINE: '환자: 검사 받지 않기로 함', MORE: '환자: 더 설명 듣고 싶음' }
  return { ...state, shares, events: [...state.events, { t: state.clock, kind: 'SHARE', text: `${ko[status]}${by === 'AUTO' ? ' (시연 자동 응답)' : ''}` }] }
}

export function applyAskSuggested(state, key) {
  return { ...state, suggestedAsk: key }
}

export function endSession(state) {
  return { ...state, ended: true, events: [...state.events, { t: state.clock, kind: 'END', text: '진료 종료' }] }
}

// 중요한 발화를 진료 기록에 연결(의사 내부 기록에만 들어감). 같은 발화를 다시 누르면 연결 해제.
export function applyPin(state, line) {
  const pinned = state.pinned || []
  if (pinned.some((x) => x.segment_id === line.segment_id)) return { ...state, pinned: pinned.filter((x) => x.segment_id !== line.segment_id) }
  const who = line.extraction?.used ? line.extraction.speaker : 'unknown'
  return { ...state, pinned: [...pinned, { segment_id: line.segment_id, speaker: who, text: line.text, t: line.start_time }] }
}

// 의사가 화면 버튼으로 판단 단계를 정함(말하지 않아도). 검사 결과 없이 확정하는 경우도 그대로 기록한다.
export function applyJudgment(state, label, level, levelKo) {
  const st = { label, certainty: level, certainty_ko: levelKo, t: state.clock, segment_id: null, source: 'BUTTON', verified: true, text: '의사가 화면에서 선택' }
  return { ...state, statements: [...state.statements, st], events: [...state.events, { t: state.clock, kind: 'JUDGMENT', text: `의사 판단: ${label} ${levelKo}(화면 선택)` }] }
}

// 의사가 질문 목록에서 고름(대본에 그 질문이 없으면 답을 의사가 버튼으로 기록).
export function applyAsked(state, key, label) {
  if ((state.asked || []).includes(key)) return state
  // awaiting = 답을 기다리는 질문(다음 환자 말을 이 질문의 답으로 읽는다)
  return { ...state, asked: [...(state.asked || []), key], awaiting: key, events: [...state.events, { t: state.clock, kind: 'ASK', text: `질문 선택: ${label}` }] }
}

// 환자 말에서 답을 못 읽음(모호·잘 안 들림) → 의사가 직접 고르도록 표시. 소견은 바꾸지 않는다.
export function applyUnheard(state, key, text, reason) {
  return { ...state, unheard: { ...(state.unheard || {}), [key]: { text, reason } }, events: [...state.events, { t: state.clock, kind: 'ANSWER', text: `답 인식 못 함: “${text}”(${reason}) → 의사 확인 필요` }] }
}

// 같은 환자 말에서 추출기가 이미 그 소견(있음·없음)을 뽑았으면 그것을 답으로 기록(소견은 그대로 = 대화 출처)
export function applyHeardFromFinding(state, key, verdict, meta, text) {
  const unheard = { ...(state.unheard || {}) }
  delete unheard[key]
  return { ...state, answers: { ...(state.answers || {}), [key]: verdict }, unheard, awaiting: state.awaiting === key ? null : state.awaiting,
    events: [...state.events, { t: state.clock, kind: 'ANSWER', text: `답 인식(환자 말): ${meta.label} ${verdict === 'YES' ? '예' : '아니요'} — “${text}”` }] }
}

// 의사가 기록한 답(예/아니요/모름). 예·아니요만 소견이 되고, 모름은 소견을 바꾸지 않는다.
// V9: meta.heard = { text, reason } 이면 환자 말에서 읽은 답(출처 SPEECH_ANSWER), 없으면 의사가 버튼으로 기록(DOCTOR_ENTRY).
export function applyAnswer(state, key, answer, meta) {
  const answers = { ...(state.answers || {}), [key]: answer }
  const unheard = { ...(state.unheard || {}) }
  delete unheard[key]
  const awaiting = state.awaiting === key ? null : state.awaiting
  const word = answer === 'YES' ? '예' : answer === 'NO' ? '아니요' : '모름'
  const events = [...state.events, { t: state.clock, kind: 'ANSWER', text: meta.heard ? `답 인식(환자 말): ${meta.label} ${word} — “${meta.heard.text}”` : `답 기록: ${meta.label} ${word}` }]
  if (answer === 'UNKNOWN') return { state: { ...state, answers, unheard, awaiting, events }, changed: false }
  const findings = new Map(state.findings)
  findings.set(meta.id, { id: meta.id, label: meta.label, engine: meta.engine, history: Boolean(meta.history), status: answer === 'YES' ? 'PRESENT' : 'ABSENT', source: meta.heard ? 'SPEECH_ANSWER' : 'DOCTOR_ENTRY', t: state.clock })
  return { state: { ...state, findings, answers, unheard, awaiting, events }, changed: Boolean(meta.engine) }
}

// 말에서 뽑은 판단을 의사가 '맞음'으로 확인(원문 그대로). 확인된 판단만 환자 기록의 진단으로 쓴다.
export function applyVerify(state, label) {
  let idx = -1
  state.statements.forEach((x, i) => { if (x.label === label) idx = i })
  if (idx < 0 || state.statements[idx].verified) return state
  const statements = state.statements.map((x, i) => (i === idx ? { ...x, verified: true } : x))
  return { ...state, statements, events: [...state.events, { t: state.clock, kind: 'VERIFY', text: `의사 확인: ${label} ${state.statements[idx].certainty_ko}(말에서 추출)` }] }
}

// MedMap 재검토 알림을 의사가 확인함(같은 근거로는 다시 알리지 않음, 근거가 바뀌면 다시 알림)
export function applyAck(state, label, key) {
  return { ...state, acks: { ...(state.acks || {}), [label]: key }, events: [...state.events, { t: state.clock, kind: 'ACK', text: `재검토 알림 확인: ${label}` }] }
}

// 환자 자기보고(검사 설명 화면에서 증상마다 '요즘 있음/평소에도 있던 증상/없음'). 진단이 아니다.
// 89회차: 상태가 있는 항목은 통합 어휘 개념으로 소견에 넣어 엔진이 다시 계산하게 한다(검사 추천이 환자 답을 반영).
//   요즘 있음 → 있음 · 평소에도 있던 증상 → 있음(평소부터) — 단 변화형('평소보다 숨이 더 참' 등)은 '늘어남 없음'으로 보고 상위 증상만 평소부터 있음
//   없음 → 없음(개념이 하나인 문구만) · 진료 중 대화·의사 입력으로 이미 확인한 소견은 바꾸지 않는다(그쪽이 우선).
//   상태 없는 옛 형식(체크만)은 기록에만 남긴다.
export function reportFindings(findings, report, clock) {
  const out = new Map(findings)
  const applied = []
  const put = (m, cid, status, baseline, item) => {
    const prev = out.get(m.id)
    if (prev && !['PREVISIT', 'PATIENT_CHECK'].includes(prev.source)) return false
    out.set(m.id, { id: m.id, label: m.label, engine: m.engine, status, baseline, source: 'PATIENT_CHECK', t: clock, symptom: item.symptom, concept: cid })
    applied.push({ symptom: item.symptom, label: m.label, status, baseline, engine: m.engine })
    return true
  }
  // 상태 읽기: 새 형식 state(NOW·BASELINE·NO) 또는 기존 형식 answer(YES·NO·UNSURE)+onset(BASELINE·NEW·WORSE)
  const stateOf = (it) => it.state || (it.answer === 'YES' ? (it.onset === 'BASELINE' ? 'BASELINE' : 'NOW') : it.answer === 'NO' ? 'NO' : null)
  for (const it0 of report.items || []) {
    const it = { ...it0, state: stateOf(it0) }
    if (!it.state) continue
    const cids = PATIENT_SYMPTOM_CONCEPTS[it.symptom] || []
    if (!cids.length || (it.state === 'NO' && cids.length !== 1)) continue
    for (const cid of cids) {
      const m = impliedMeta(cid)
      if (!m) continue
      const ch = Boolean(concept(cid)?.change)
      const status = it.state === 'NO' || (it.state === 'BASELINE' && ch) ? 'ABSENT' : 'PRESENT'
      put(m, cid, status, status === 'PRESENT' && it.state === 'BASELINE', it)
      // 있음이면 상위 개념도 있음(없을 때만) · 변화형을 '평소에도 있음'이라 하면 상위 증상은 평소부터 있음
      if (it.state !== 'NO' && (status === 'PRESENT' || ch)) {
        for (const p of m.implies || []) {
          const pm = impliedMeta(p)
          if (pm && !out.has(pm.id)) put(pm, p, 'PRESENT', it.state === 'BASELINE', it)
        }
      }
    }
  }
  return { findings: out, applied }
}

export function applyReport(state, report) {
  const reports = [...(state.reports || []).filter((r) => !(r.test === report.test && r.msg_id === report.msg_id))]
  const { findings, applied } = reportFindings(state.findings, report, state.clock)
  reports.push({ ...report, applied })
  const nEng = applied.filter((a) => a.engine).length
  return { ...state, findings, reports, events: [...state.events, { t: state.clock, kind: 'REPORT', text: `환자 자기보고: ${report.items.length}개 증상(${report.test})${nEng ? ` — 판단 엔진에 ${nEng}개 반영` : ''}` }] }
}

// 검사 시행(의뢰) — 환자 동의와 따로 기록한다. 동의만으로는 시행으로 보지 않는다.
export function applyOrder(state, test, by = 'DOCTOR') {
  return { ...state, orders: { ...(state.orders || {}), [test]: { t: state.clock, by } }, events: [...state.events, { t: state.clock, kind: 'ORDER', text: `검사 시행(의뢰): ${TESTS[test]?.label || test}${by === 'AUTO' ? ' (시연 자동)' : ''}` }] }
}
