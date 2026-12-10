// 89회차 최소 설명(가장 적은 질환 조합) 시험
import { describe, it, expect } from 'vitest'
import { minimalExplanations, relationsOf, observedEvidence } from './explain89.js'
import rel from '../generated/symptom_relations89.json'

const F = (concept, status = 'PRESENT', label = concept) => ({ id: concept, concept, status, label })

describe('최소 설명', () => {
  it('정확 계산: 반환한 조합은 모두 관찰 개념을 전부 덮고, 더 작은 조합은 없다(49질환 범위)', () => {
    const fs = [F('SX:HEMOPTYSIS'), F('SX:DYSPNEA'), F('SX:RHINORRHEA'), F('SX:SORE_THROAT'), F('SX:WEIGHT_LOSS')]
    const r = minimalExplanations(fs, 3, { scope: 'ALL' })
    expect(r.covers.length).toBeGreaterThan(0)
    for (const c of r.covers) {
      expect(c.conditions).toHaveLength(r.k)
      const u = new Set(c.conditions.flatMap((x) => x.explains))
      expect(r.findings_used.every((l) => u.has(l))).toBe(true)
    }
    if (r.k >= 2) {   // 크기 k-1 로는 안 됨: 질환 하나가 다 덮는 경우가 없어야
      const one = minimalExplanations(fs, 1, { scope: 'ALL' })
      expect(one.covers).toEqual([])
    }
  })
  it('판단 지식 질환은 지침 기준 관찰(흉통)도 설명 — DDXPlus 에 흉통 항목이 없어도', () => {
    const r = minimalExplanations([F('SX:CHEST_PAIN'), F('SX:HEMOPTYSIS')])
    expect(r.findings_used).toContain('SX:CHEST_PAIN')
    expect(r.covers.some((c) => c.conditions.some((x) => x.via_guideline.includes('SX:CHEST_PAIN')))).toBe(true)
    const all = minimalExplanations([F('SX:CHEST_PAIN')], 3, { scope: 'ALL' })
    expect(all.findings_used).toContain('SX:CHEST_PAIN')
  })
  it('없음·불확실은 설명 대상이 아니다', () => {
    const r = minimalExplanations([F('SX:HEMOPTYSIS', 'ABSENT'), F('SX:DYSPNEA', 'UNCERTAIN')])
    expect(r.k).toBe(0)
  })
  it('확률·가중치 없이 순서는 이름순(입력 순서 무관)', () => {
    const a = minimalExplanations([F('SX:DYSPNEA'), F('SX:FEVER')])
    const b = minimalExplanations([F('SX:FEVER'), F('SX:DYSPNEA')])
    expect(a.covers.map((c) => c.conditions.map((x) => x.name))).toEqual(b.covers.map((c) => c.conditions.map((x) => x.name)))
  })
  it('발화 추출 소견 id(dyspnea)도 통합 개념으로 연결', () => {
    const r = minimalExplanations([{ id: 'dyspnea', status: 'PRESENT', label: '호흡곤란' }])
    expect(r.n_evidence).toBe(1)
    expect(r.findings_used).toEqual(['호흡곤란'])
  })
  it('소견 → 역할 → 출처: 호흡곤란은 폐색전증에서 나타날 수 있음(DDXPlus·지침), 진단 기준 관찰은 COPD 쪽', () => {
    const xs = relationsOf('SX:DYSPNEA')
    expect(xs.some((x) => x.mm === 'MM:PE' && x.role === 'MAY_PRESENT' && x.source === 'DDXPlus')).toBe(true)
    expect(xs.some((x) => x.mm === 'MM:PE' && x.role === 'GUIDELINE_COMPATIBLE')).toBe(true)   // ESC §4.1: PE is suspected in a patient with dyspnoea…
    expect(xs.some((x) => x.mm === 'MM:PE' && x.role === 'CRITERION_FINDING')).toBe(false)      // PE 진단 기준(CTPA·임상 확률·V/Q)에는 없음
    expect(xs.some((x) => x.mm === 'MM:COPD' && x.role === 'CRITERION_FINDING')).toBe(true)    // COPD 진단 기준(임상 맥락) 안에는 있음
  })
  it('기본 범위 = 판단 지식 질환만, 그 밖 증상은 범위 밖으로 알림', () => {
    const fs = [F('SX:HEMOPTYSIS'), F('SX:DYSPNEA'), F('SX:EYE_ITCH')]
    const r = minimalExplanations(fs)
    expect(r.scope).toBe('KNOWLEDGE')
    expect(r.covers.every((c) => c.conditions.every((x) => x.mm))).toBe(true)
    expect(r.out_of_scope).toEqual(['SX:EYE_ITCH'])
    const all = minimalExplanations(fs, 3, { scope: 'ALL' })
    expect(all.out_of_scope).toEqual([])
  })
  it('기존·판단 질환을 포함한 조합을 앞에(순서만)', () => {
    const fs = [F('SX:HEMOPTYSIS'), F('SX:WEIGHT_LOSS'), F('SX:FEVER')]
    const a = minimalExplanations(fs)
    const b = minimalExplanations(fs, 3, { prefer: ['MM:PE'] })
    expect(new Set(a.covers.map((c) => c.conditions.map((x) => x.name).join('+')))).toEqual(new Set(b.covers.map((c) => c.conditions.map((x) => x.name).join('+'))))
    if (b.covers.some((c) => c.conditions.some((x) => x.mm === 'MM:PE'))) expect(b.covers[0].conditions.some((x) => x.mm === 'MM:PE')).toBe(true)
  })
})

describe('설명 대상', () => {
  it('위험 요인·과거력(RF:)은 설명 대상이 아니다', () => {
    const r = minimalExplanations([{ id: 'hx_vte', concept: 'RF:VTE_HISTORY', status: 'PRESENT', label: '이전 VTE' }, { id: 'x', concept: 'RF:SMOKING', status: 'PRESENT', label: '흡연' }])
    expect(r.k).toBe(0)
    expect(r.findings_used).toEqual([])
  })
})
