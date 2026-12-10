// V9: 환자 앱 기록의 시간 경과 상태 8종이 의사 화면에서 구분되는지, 과거 시점이 현재 증상으로 넘어가지 않는지(합성 자료).
import { describe, expect, it } from 'vitest'
import { handoffToPrevisit } from './previsitImport.js'
import { previsitFindings } from './session.js'

const sym = (name, status, o = {}) => ({ name, status, body_site: null, onset: null, severity: null, source_text: name, ...o })
const rec = (id, at, symptoms) => ({ id, recordedAt: at, intake: { symptoms, medications: [], allergies: [] } })
const handoff = (records) => ({ handoffId: 'h', contentDigest: 'd', records })

describe('previsit time-course states (V9)', () => {
  const pv = handoffToPrevisit(handoff([
    rec('r1', '2026-12-01T01:00:00Z', [sym('기침', 'present'), sym('발열', 'present', { trend: 'worsening' })]),
    rec('r2', '2026-12-02T01:00:00Z', [sym('기침', 'present', { trend: 'improving' }), sym('발열', 'present'), sym('발열', 'absent'), sym('흉통', 'uncertain')]),
    rec('r3', '2026-12-03T01:00:00Z', [sym('기침', 'absent'), sym('호흡곤란', 'absent'), sym('객혈', 'present')]),
  ]), '2026-12-03T02:00:00Z')
  const ch = (name) => pv.timeline.filter((e) => e.symptom === name).map((e) => e.change)
  it('new, worse, better, past-then-gone, uncertain, gone, never-there, present', () => {
    expect(ch('기침')).toEqual(['시작', '좋아짐', '없어짐'])
    expect(ch('발열')).toEqual(['심해짐', '과거에 있었음', '없어짐'])
    expect(ch('흉통')).toEqual(['불확실'])
    expect(ch('호흡곤란')).toEqual(['없음'])
    expect(ch('객혈')).toEqual(['시작'])
  })
  it('a past moment never becomes today\'s finding', () => {
    const only = handoffToPrevisit(handoff([rec('r1', '2026-12-02T01:00:00Z', [sym('발열', 'present', { onset: '어제' }), sym('발열', 'absent')])]), 'x')
    expect(only.timeline.map((e) => e.change)).toEqual(['과거에 있었음', '없어짐'])
    const f = [...previsitFindings({ previsit: { timeline: only.timeline } }).values()].find((x) => x.symptom === '발열')
    expect(f).toBeDefined()
    expect(f.status).toBe('ABSENT')
  })
})
