// 진료 화면 상태 → 판단 검증 코어 요청(/v1/integration/jv/verify) — 서버가 학습판(learned90) 결과를 덧붙여 준다.
// 의사 판단 중 학습판 대상 질환(5개)이고 배제가 아닌 가장 최근 판단 하나를 검토한다. 값은 진료 상태에 있는 것만(만들지 않음).
import { isoAt, KNOWN_TO_HISTORY } from './engine.js'

export const DZ_EN = {
  폐색전증: 'pulmonary embolism', 심부전: 'heart failure', 폐렴: 'pneumonia', '지역사회 획득 폐렴': 'pneumonia',
  심근경색: 'myocardial infarction', '급성 심근경색': 'myocardial infarction', 'COPD 급성 악화': 'COPD exacerbation',
}
const STAGE = { SUSPECT: 'SUSPECTED', TO_TEST: 'SUSPECTED', CONFIRMED: 'CONFIRMED' }
const iso = (t) => new Date(t).toISOString().replace('.000Z', '+00:00')

export function targetJudgment(state) {
  const latest = new Map()
  for (const s of state.statements || []) latest.set(s.label, s)
  const cands = [...latest.values()].filter((s) => DZ_EN[s.label] && s.certainty !== 'RULED_OUT')
  return cands.length ? cands[cands.length - 1] : null
}

export function toJvRequest(state, vitals) {
  const j = targetJudgment(state)
  if (!j) return null
  const { date, clock } = state
  const at = isoAt(date, clock + 1)
  const obs = []
  for (const kc of state.patient?.known_conditions || []) {
    const lit = KNOWN_TO_HISTORY[kc.label]
    if (lit) obs.push({ obs_type: 'symptom_finding', b09_code: lit, polarity: 'PRESENT', observed_at: `${kc.since}T00:00:00+00:00`, available_at: `${kc.since}T00:00:00+00:00` })
  }
  for (const f of state.findings?.values?.() || []) {
    if (!f.engine || !['PRESENT', 'ABSENT'].includes(f.status)) continue
    const t = f.at ? iso(f.at) : isoAt(date, f.t ?? 0)
    obs.push({ obs_type: 'symptom_finding', b09_code: f.engine, polarity: f.status, observed_at: t, available_at: t })
  }
  for (const [code, r] of Object.entries(state.results || {})) {
    const t = r.at ? iso(r.at) : isoAt(date, r.t ?? clock)
    if (typeof r.value === 'number') obs.push({ obs_type: 'lab', b09_test: code.replace(/^(LAB|OBS):/, ''), value: r.value, observed_at: t, available_at: t })
    else if (r.value != null) obs.push({ obs_type: 'symptom_finding', b09_code: code, value: String(r.value), polarity: 'PRESENT', observed_at: t, available_at: t })
  }
  if (vitals) {
    const vt = isoAt(date, 0)
    const lab = (test, value) => (Number.isFinite(Number(value)) ? obs.push({ obs_type: 'lab', b09_test: test, value: Number(value), observed_at: vt, available_at: vt }) : null)
    lab('HR', vitals.hr); lab('RR', vitals.rr); lab('SPO2', vitals.spo2); lab('TEMP', vitals.temp)
    const sbp = String(vitals.bp || '').split('/')[0]
    lab('BP', sbp)
  }
  return {
    judgment: { disease_text: DZ_EN[j.label], stage: STAGE[j.certainty] || 'SUSPECTED', at, reasons: [] },
    observations: obs.slice(0, 300),
    source: 'STRUCTURED_DEMO',
  }
}
