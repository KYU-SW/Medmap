// 환자 앱 웹판 — 치료 기간 관리(88회차). 의사가 승인해 보낸 진료 기록의 관리 지침(care_plan.guidelines)에서 오늘 할 일을 만들고,
// 환자 표시(먹었어요/못 먹었어요)와 몸 상태 기록을 '치료 기간 기록' 묶음으로 병원에 보낸다.
// 규칙은 서버(integration/medmap_integration/store_sqlite.py)와 같다: 방문 순서대로 지침을 덮어쓰고, 뒤 방문의 END 변경이 있으면 뺀다.
// 약 시각이 덜 정해졌으면 남은 횟수는 순번(#2, #3). 종료일 없는 지침은 시작일부터 30일만 일정으로 본다. 환자 표시는 자기보고(실제 복약 확인 아님).

export const SCHEDULE_DAYS_WITHOUT_END = 30
const TYPES = ['MED', 'LIFESTYLE', 'REVISIT', 'CONDITIONAL', 'EMERGENCY']
const dkey = (d) => d.toISOString().slice(0, 10)
const addDays = (iso, n) => { const d = new Date(`${iso}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return dkey(d) }

export function activeGuidelines(visits) {
  const out = new Map()
  for (const v of [...visits].sort((a, b) => (a.date + String(a.visit_no ?? '')).localeCompare(b.date + String(b.visit_no ?? '')))) {
    const c = v.content || {}
    for (const g of c.care_plan?.guidelines || []) {
      if (g?.id && TYPES.includes(g.type) && g.approved) out.set(g.id, { ...g, visit_date: v.date })
    }
    for (const ch of c.guideline_changes || []) if (ch?.action === 'END') out.delete(ch.id)
  }
  return [...out.values()]
}

export function slotsOf(g) {
  if (g.type === 'MED') {
    const times = (g.med?.times || []).filter((t) => typeof t === 'string' && t)
    const n = g.med?.per_day || 0
    if (times.length && times.length >= n) return times
    return [...times, ...Array.from({ length: Math.max(n, 1) - times.length }, (_, i) => `#${times.length + i + 1}`)]
  }
  if (g.type === 'LIFESTYLE' && g.repeat === 'DAILY') return ['DAY']
  return []
}

export function inRange(g, day) {
  const start = g.start || g.visit_date
  const end = g.end || addDays(start, SCHEDULE_DAYS_WITHOUT_END - 1)
  return start <= day && day <= end
}

// 오늘 할 일 = 그날 일정이 있는 약·생활 지침의 칸들. 그 밖(재방문·조건부 재방문·응급)은 안내로.
export function dayPlan(visits, day) {
  const gs = activeGuidelines(visits)
  const tasks = gs.filter((g) => slotsOf(g).length && inRange(g, day)).flatMap((g) => slotsOf(g).map((slot) => ({ gid: g.id, plain: g.plain, type: g.type, slot })))
  tasks.sort((a, b) => (a.slot === 'DAY') - (b.slot === 'DAY') || a.slot.localeCompare(b.slot))
  const revisit = gs.filter((g) => g.type === 'REVISIT').map((g) => ({ plain: g.plain, date: g.revisit?.date || null })).sort((a, b) => String(a.date).localeCompare(String(b.date)))
  return { tasks, revisit, conditional: gs.filter((g) => g.type === 'CONDITIONAL').map((g) => g.plain), emergency: gs.filter((g) => g.type === 'EMERGENCY').map((g) => g.plain) }
}

export const markKey = (gid, day, slot) => `${gid}|${day}|${slot}`

const KIND = { worsening: 'WORSE', improving: 'BETTER', unchanged: 'SAME' }

// 치료 기간 기록 묶음(서버 project_followup · 의사 화면 TreatmentLog 형식).
export function buildFollowup({ patientId, visits, records, marks, from, to }) {
  const inWin = (iso) => { const d = iso.slice(0, 10); return from <= d && d <= to }
  const rs = records.filter((r) => inWin(r.recordedAt)).sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))
  const series = new Map()
  for (const r of rs) {
    for (const s of r.symptoms) {
      if (!series.has(s.name)) series.set(s.name, { name: s.name, points: [] })
      series.get(s.name).points.push({ at: r.recordedAt, status: s.status, ...(s.trend ? { trend: s.trend } : {}) })
    }
  }
  for (const s of series.values()) {
    const first = s.points[0]
    const last = s.points[s.points.length - 1]
    s.kind = last.status === 'absent' ? 'GONE' : KIND[last.trend] || (s.points.length === 1 && first.status === 'present' ? 'NEW' : 'SAME')
  }
  const adherence = []
  for (const g of activeGuidelines(visits)) {
    const slots = slotsOf(g)
    if (!slots.length) continue
    const days = []
    for (let d = from; d <= to; d = addDays(d, 1)) {
      if (!inRange(g, d)) continue
      const sl = slots.map((slot) => ({ slot, mark: marks[markKey(g.id, d, slot)] || null }))
      days.push({ date: d, planned: sl.length, done_reported: sl.filter((x) => x.mark === 'DONE_REPORTED').length,
        not_done_reported: sl.filter((x) => x.mark === 'NOT_DONE_REPORTED').length, unchecked: sl.filter((x) => !x.mark).length,
        slots: sl.filter((x) => x.mark) })
    }
    if (days.length) adherence.push({ guideline_id: g.id, plain: g.plain, days })
  }
  return { patient_id: patientId, from, to, records_count: rs.length, symptom_series: [...series.values()], adherence, alerts: [], source: 'patient_app_web' }
}
