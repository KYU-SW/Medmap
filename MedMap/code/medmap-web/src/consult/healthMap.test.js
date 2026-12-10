// 89회차 내 건강 지도 시험
import { describe, it, expect } from 'vitest'
import { buildHealthMap } from './healthMap.js'

const f = (id, label, extra = {}) => ({ id, label, status: 'PRESENT', ...extra })

describe('내 건강 지도', () => {
  const map = buildHealthMap({
    findings: [f('dyspnea', '호흡곤란', { symptom: '숨이 참', concept: 'SX:DYSPNEA' }), f('hemoptysis', '객혈'), f('sx_headache', '두통', { concept: 'SX:HEADACHE' }),
      { id: 'cough', label: '기침', status: 'ABSENT' }, f('hx_vte', '이전 정맥혈전색전증', { history: true })],
    tests: [{ key: 'ctpa', title: '가슴 CT 혈관조영 검사', result: '폐 혈관에 혈전이 보였습니다' }, { key: 'ddimer', title: '피검사', result: null }],
    confirmed: [{ name: '폐색전증', plain: '폐 혈관이 혈전으로 막히는 병' }],
    guidelines: [{ id: 'g1', type: 'MED', related: '폐색전증', plain: '약 하루 2번' }, { id: 'g2', type: 'LIFESTYLE', related: 'COPD 급성 악화', plain: '다른 병 지침' }],
  })
  const pe = map.diseases[0]
  it('증상 → 확정 진단: 지식상 관련만, 역할을 구분해 표시', () => {
    expect(pe.mm).toBe('MM:PE')
    const by = Object.fromEntries(pe.symptoms.map((x) => [x.name, x.link]))
    expect(by['숨이 참']).toBe('GUIDELINE') // PE 진단 기준(CTPA·임상 확률·V/Q)에는 없고, 지침상 의심 소견(ESC §4.1 compatible)
    expect(by['객혈']).toBeDefined()
    expect(by['두통']).toBeUndefined()
  })
  it('없음·과거력은 넣지 않고, 연결 안 된 증상은 따로', () => {
    expect(pe.symptoms.map((x) => x.name)).not.toContain('기침')
    expect(map.other_symptoms).toEqual(['두통'])
  })
  it('검사는 결과가 나온 것 중 그 병을 가르는 검사만, 지침은 그 병에 연결된 승인 지침만', () => {
    expect(pe.tests.map((x) => x.title)).toEqual(['가슴 CT 혈관조영 검사'])
    expect(pe.guidelines.map((g) => g.id)).toEqual(['g1'])
  })
  it('원인 아님 안내 문구 포함', () => {
    expect(map.note).toMatch(/이 병 때문이라는 뜻은 아니에요/)
  })
  it('원래 있던 병도 지도에(오늘 확인된 병과 겹치면 한 번만)', () => {
    const m = buildHealthMap({ findings: [f('dyspnea', '호흡곤란', { concept: 'SX:DYSPNEA' })], tests: [], confirmed: [{ name: '폐색전증' }], guidelines: [],
      known: [{ name: 'COPD' }, { name: '폐색전증' }] })
    expect(m.diseases.map((d) => [d.name, d.kind])).toEqual([['폐색전증', 'CONFIRMED'], ['COPD', 'KNOWN']])
    expect(m.diseases[1].symptoms.map((x) => x.link)).toEqual(['CRITERION'])
  })
})

describe('함의 소견', () => {
  it('함의로 만든 소견은 출처 표시, 연결 안 된 증상 목록에는 안 넣음', () => {
    const m = buildHealthMap({ findings: [{ id: 'sx_pnd', label: '야간 호흡곤란', concept: 'SX:PND', status: 'PRESENT', symptom: '야간 호흡곤란' },
      { id: 'dyspnea', label: '호흡곤란', concept: 'SX:DYSPNEA', status: 'PRESENT', symptom: '야간 호흡곤란', implied_from: '야간 호흡곤란' }],
    tests: [], confirmed: [{ name: '심부전' }], guidelines: [] })
    const names = m.diseases[0].symptoms.map((x) => x.name)
    expect(new Set(names).size).toBe(names.length)
    expect(names).toContain("호흡곤란('야간 호흡곤란' 기록에서)")
  })
})
