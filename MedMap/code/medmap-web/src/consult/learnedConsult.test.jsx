import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import LearnedConsult from './LearnedConsult.jsx'
import { targetJudgment, toJvRequest } from './learnedBridge.js'

const state = {
  date: '2026-12-06', clock: 120,
  patient: { known_conditions: [{ label: 'COPD', since: '2019-01-01' }] },
  findings: new Map([['a', { engine: 'MM:CC_CHEST_PAIN', status: 'PRESENT', t: 30 }], ['b', { engine: null, status: 'PRESENT' }], ['c', { engine: 'MM:CC_DYSPNEA', status: 'UNCERTAIN' }]]),
  results: { 'OBS:CTPA_RESULT': { value: 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT', t: 100 } },
  statements: [{ label: 'COPD 급성 악화', certainty: 'SUSPECT', t: 10 }, { label: '폐색전증', certainty: 'TO_TEST', t: 50 }, { label: '폐렴', certainty: 'RULED_OUT', t: 60 }],
}
const vitals = { bp: '132/78', hr: 104, rr: 22, spo2: 91, temp: 36.8 }

describe('진료 화면 → 학습판 요청', () => {
  it('배제 아닌 가장 최근 대상 판단 하나, 진료 상태에 있는 값만 보낸다', () => {
    expect(targetJudgment(state).label).toBe('폐색전증')
    const req = toJvRequest(state, vitals)
    expect(req.judgment).toMatchObject({ disease_text: 'pulmonary embolism', stage: 'SUSPECTED' })
    const codes = req.observations.map((o) => o.b09_code || o.b09_test)
    expect(codes).toEqual(['MM:HX_COPD_DIAGNOSED', 'MM:CC_CHEST_PAIN', 'OBS:CTPA_RESULT', 'HR', 'RR', 'SPO2', 'TEMP', 'BP'])
    expect(req.observations.find((o) => o.b09_test === 'BP').value).toBe(132)
    expect(req.observations.every((o) => !('vital' in o))).toBe(true)   // 서버 형식(extra 금지)에 없는 칸은 보내지 않음
  })
  it('대상 판단이 없으면 요청하지 않는다', () => {
    expect(toJvRequest({ ...state, statements: [{ label: '폐렴', certainty: 'RULED_OUT' }] }, vitals)).toBe(null)
  })
  it('누르면 서버 결과의 학습판 카드를 그리고, 모델이 없으면 그렇다고 말한다', async () => {
    const l = { applicable: true, judgment_ko: '폐색전증', risk: 0.3, percentile: 0.9, alert: true, n_train: 4321, alternatives: [], tests: [], medmap_concern: false, inputs_used: 9 }
    render(<LearnedConsult state={state} vitals={vitals} verify={async () => ({ learned90: l })} />)
    fireEvent.click(screen.getByTestId('cs-learned-run'))
    await waitFor(() => expect(screen.getByTestId('jv-learned-risk').textContent).toContain('재검토 권고'))
  })
  it('학습판 모델이 없는 서버', async () => {
    render(<LearnedConsult state={state} vitals={vitals} verify={async () => ({ learned90: {} })} />)
    fireEvent.click(screen.getByTestId('cs-learned-run'))
    await waitFor(() => expect(screen.getByTestId('cs-learned').textContent).toContain('설치되어 있지 않습니다'))
  })
})
