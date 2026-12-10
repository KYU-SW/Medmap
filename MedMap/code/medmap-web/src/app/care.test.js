import { describe, expect, it } from 'vitest'
import { activeGuidelines, buildFollowup, dayPlan, markKey, slotsOf } from './care.js'
import { previsitSummary } from './summary.js'

const V = [
  { visit_id: 'V1', date: '2026-12-06', visit_no: 1, content: { care_plan: { guidelines: [
    { id: 'G1', type: 'MED', approved: true, plain: '약 A', med: { per_day: 3, times: ['08:00'] }, start: '2026-12-06', end: '2026-12-08' },
    { id: 'G2', type: 'REVISIT', approved: true, plain: '다시 오기', revisit: { date: '2026-12-20' } },
    { id: 'G3', type: 'MED', approved: false, plain: '승인 안 된 약' },
  ] } } },
  { visit_id: 'V2', date: '2026-12-08', visit_no: 2, content: { guideline_changes: [{ id: 'G2', action: 'END' }] } },
]

describe('치료 기간 관리 — 서버(store_sqlite)와 같은 규칙', () => {
  it('승인된 지침만, 뒤 방문 END 는 뺀다', () => {
    expect(activeGuidelines(V).map((g) => g.id)).toEqual(['G1'])
  })
  it('시각이 덜 정해진 약은 순번 칸(#2, #3)', () => {
    expect(slotsOf(activeGuidelines(V)[0])).toEqual(['08:00', '#2', '#3'])
  })
  it('기간 밖 날짜에는 할 일이 없다', () => {
    expect(dayPlan(V, '2026-12-07').tasks).toHaveLength(3)
    expect(dayPlan(V, '2026-12-09').tasks).toHaveLength(0)
  })
  it('치료 기간 기록 묶음: 예정·표시 집계와 증상 경과', () => {
    const recs = [{ id: 'r1', recordedAt: '2026-12-07T09:00:00Z', symptoms: [{ name: '기침', status: 'present', trend: 'worsening' }] }]
    const b = buildFollowup({ patientId: 'SYN-1', visits: V, records: recs, marks: { [markKey('G1', '2026-12-07', '08:00')]: 'DONE_REPORTED' }, from: '2026-12-06', to: '2026-12-08' })
    expect(b.adherence[0].days.map((d) => d.planned)).toEqual([3, 3, 3])
    expect(b.adherence[0].days[1]).toMatchObject({ done_reported: 1, unchecked: 2 })
    expect(b.symptom_series[0]).toMatchObject({ name: '기침', kind: 'WORSE' })
  })
})

describe('진료 전 요약 순서', () => {
  it('위험 → 악화 → 새로 생김, 확실하지 않은 위험 증상은 따로', () => {
    const recs = [{ id: 'r', recordedAt: '2026-12-07T09:00:00Z', symptoms: [
      { name: '기침', status: 'present' }, { name: '두통', status: 'present', trend: 'worsening' }, { name: '흉통', status: 'present' }, { name: '객혈', status: 'uncertain' }] }]
    const s = previsitSummary(recs, { allergies: ['페니실린'] })
    expect(s.top.map((x) => x.name)).toEqual(['흉통', '두통', '기침'])
    expect(s.uncertainDanger.map((x) => x.name)).toEqual(['객혈'])
    expect(s.allergies).toEqual(['페니실린'])
  })
})
