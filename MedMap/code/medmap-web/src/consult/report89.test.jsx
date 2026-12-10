// 89회차: 환자 증상 답(요즘 있음·평소에도 있음·없음) → 소견·엔진 입력
import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { reportFindings, applyReport } from './session.js'
import { PatientShareCard } from './ShareView.jsx'
import { PATIENT_SYMPTOM_CONCEPTS, DISEASE_PATIENT } from './catalog.js'

const R = (items) => ({ test: 'ctpa', msg_id: 1, items })

describe('환자 증상 답 → 소견', () => {
  it('요즘 있음 → 엔진 코드 있음', () => {
    const { findings, applied } = reportFindings(new Map(), R([{ disease: '폐색전증', symptom: '피 섞인 가래', state: 'NOW' }]), 10)
    expect(findings.get('hemoptysis')).toMatchObject({ engine: 'MM:CC_HEMOPTYSIS', status: 'PRESENT', source: 'PATIENT_CHECK' })
    expect(applied).toHaveLength(1)
  })
  it("변화형 문구를 '평소에도 있던 증상'이라 하면 늘어남 없음 + 상위 증상은 평소부터 있음", () => {
    const { findings } = reportFindings(new Map(), R([{ disease: 'COPD 급성 악화', symptom: '평소보다 숨이 더 참', state: 'BASELINE' }]), 10)
    expect(findings.get('sx_dyspnea_worsening')).toMatchObject({ engine: 'MM:DYSPNEA_WORSENING', status: 'ABSENT' })
    expect(findings.get('dyspnea')).toMatchObject({ engine: 'MM:CC_DYSPNEA', status: 'PRESENT', baseline: true })
  })
  it('흉막성 통증 있음 → 흉통 있음(함의)', () => {
    const { findings } = reportFindings(new Map(), R([{ disease: '폐색전증', symptom: '숨 쉴 때 찌르는 가슴 통증', state: 'NOW' }]), 10)
    expect(findings.get('chest_pain')).toMatchObject({ engine: 'MM:CC_CHEST_PAIN', status: 'PRESENT' })
  })
  it("'A 또는 B' 문구와 여러 개념 문구의 '없음'은 엔진에 넣지 않음", () => {
    const { applied } = reportFindings(new Map(), R([{ symptom: '열 또는 오한', state: 'NOW' }, { symptom: '기침과 가래', state: 'NO' }]), 10)
    expect(applied).toEqual([])
  })
  it('진료 중 대화로 확인한 소견은 바꾸지 않음, 사전 입력은 최신 답으로 바꿈', () => {
    const base = new Map([['hemoptysis', { id: 'hemoptysis', status: 'ABSENT', source: 'CONVERSATION' }], ['cough', { id: 'cough', status: 'ABSENT', source: 'PREVISIT' }]])
    const { findings } = reportFindings(base, R([{ symptom: '피 섞인 가래', state: 'NOW' }, { symptom: '기침과 가래', state: 'NOW' }]), 10)
    expect(findings.get('hemoptysis').status).toBe('ABSENT')
    expect(findings.get('cough')).toMatchObject({ status: 'PRESENT', source: 'PATIENT_CHECK' })
  })
  it('기존 형식(answer+onset)도 읽고, 상태 없는 옛 체크는 기록만', () => {
    const a = reportFindings(new Map(), R([{ symptom: '피 섞인 가래', answer: 'YES', onset: 'BASELINE' }]), 1)
    expect(a.findings.get('hemoptysis')).toMatchObject({ status: 'PRESENT', baseline: true })
    expect(reportFindings(new Map(), R([{ symptom: '피 섞인 가래' }]), 1).applied).toEqual([])
  })
  it('applyReport 는 반영 내용을 기록에 남김', () => {
    const st = applyReport({ findings: new Map(), reports: [], events: [], clock: 5 }, R([{ symptom: '피 섞인 가래', state: 'NOW' }]))
    expect(st.reports[0].applied[0]).toMatchObject({ label: '객혈', status: 'PRESENT' })
  })
  it('환자용 문구는 전부 대응표에 있음(빠진 문구 없음)', () => {
    const all = Object.values(DISEASE_PATIENT).flatMap((d) => d.symptoms)
    expect(all.filter((x) => !(x in PATIENT_SYMPTOM_CONCEPTS))).toEqual([])
  })
})

describe('환자 화면 3가지 선택', () => {
  it('증상마다 요즘 있음·평소에도 있던 증상·없음 중 하나를 골라 보냄(기존 answer·onset 형식 함께)', async () => {
    const user = userEvent.setup()
    let sent = null
    render(<PatientShareCard testKey="ctpa" onSendSymptoms={(x) => { sent = x }} />)
    await user.click(screen.getAllByRole('button', { name: '평소에도 있던 증상' })[0])
    await user.click(screen.getAllByRole('button', { name: '없음' })[1])
    await user.click(screen.getByRole('button', { name: /고른 증상 의사에게 보내기\(2\)/ }))
    expect(sent).toHaveLength(2)
    expect(sent[0]).toMatchObject({ state: 'BASELINE', answer: 'YES', onset: 'BASELINE' })
    expect(sent[1]).toMatchObject({ state: 'NO', answer: 'NO' })
  })
})

describe('빠른 연속 선택', () => {
  it('여러 증상을 연달아 골라도 모두 남음(이전 값 기준 갱신)', async () => {
    let sent = null
    render(<PatientShareCard testKey="ctpa" onSendSymptoms={(x) => { sent = x }} />)
    const groups = screen.getAllByRole('group').filter((g) => /상태$/.test(g.getAttribute('aria-label') || ''))
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.click(groups[0].querySelectorAll('button')[0])
    fireEvent.click(groups[1].querySelectorAll('button')[1])
    fireEvent.click(groups[2].querySelectorAll('button')[2])
    fireEvent.click(screen.getByRole('button', { name: /고른 증상 의사에게 보내기\(3\)/ }))
    expect(sent).toHaveLength(3)
  })
})
