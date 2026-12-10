import { describe, expect, it } from 'vitest'
import { pickNextTest } from './Actions.jsx'

const view = { candidates: [{ actions: [{ item: 'CTPA 또는 D-dimer' }] }] }
const base = { shares: {}, results: {}, statements: [] }

describe('다음 단계 검사 고르기', () => {
  it('결과 없는 검사를 낸다', () => {
    expect(pickNextTest(view, base)).toBe('ctpa')
  })
  it('CT 결과가 있으면 다음은 D-dimer, 폐색전증을 확정하면 D-dimer 도 내지 않는다(CT 로 확정 뒤 거르는 검사 불필요)', () => {
    const withCt = { ...base, results: { r1: { key: 'ctpa' } } }
    expect(pickNextTest(view, withCt)).toBe('ddimer')
    const confirmed = { ...withCt, statements: [{ label: '폐색전증', certainty: 'SUSPECT' }, { label: '폐색전증', certainty: 'CONFIRMED' }] }
    expect(pickNextTest(view, confirmed)).toBe(null)
    const ruledOut = { ...withCt, statements: [{ label: '폐색전증', certainty: 'RULED_OUT' }] }
    expect(pickNextTest(view, ruledOut)).toBe(null)
  })
})
