import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import VerifyApp, { Learned90 } from './VerifyApp.jsx'
import v1 from './__fixtures__/api_verify_v1.json'
import v2 from './__fixtures__/api_update_v2.json'

// 고정 자료 = 합성 시연 입력(PE 의심·흉통 → 임상확률 높음·CTPA 분절 결손)에 대한 실제 서버 응답(8778, 공통 코어 jv85) 저장본. 화면은 받은 결과만 그린다.
describe('의료진 판단 검증 화면(85회차)', () => {
  it('검증 결과 4축·검사·설명 점검을 서버 결과 그대로 표시한다', async () => {
    const api = { jvVerify: async () => v1, jvUpdate: async () => v2 }
    render(<VerifyApp api={api} />)
    fireEvent.click(screen.getByTestId('jv-run'))
    await waitFor(() => expect(screen.getByTestId('jv-axes')).toBeTruthy())
    expect(screen.getByTestId('jv-axis-fact').textContent).toContain('일치')
    expect(screen.getByTestId('jv-axis-stage').textContent).toContain('의심')
    expect(screen.getByTestId('jv-tests').textContent).toContain('현재 검토 필요')
    expect(screen.getByTestId('jv-claim-check').textContent).toBe(`설명 주장 자동 점검: 오류 ${v1.result.claim_errors.length}건 · 출력 계약 위반 ${v1.result.contract_violations.length}건`)
    expect(screen.getByTestId('jv-axis-disc').textContent).not.toContain('MM:AORTIC_DISSECTION: 출처')
  })

  it('실제 결과 반영 후 바뀐 점과 이전 판을 함께 보여준다', async () => {
    const api = { jvVerify: async () => v1, jvUpdate: async () => v2 }
    render(<VerifyApp api={api} />)
    fireEvent.click(screen.getByTestId('jv-run'))
    await waitFor(() => screen.getByTestId('jv-update-run'))
    fireEvent.change(screen.getByTestId('jv-newobs'), { target: { value: '[{"obs_type":"symptom_finding","b09_code":"OBS:CTPA_RESULT"}]' } })
    fireEvent.click(screen.getByTestId('jv-update-run'))
    await waitFor(() => expect(screen.getByTestId('jv-changes')).toBeTruthy())
    expect(screen.getByTestId('jv-changes').textContent).toContain(`진단 기준: ${v2.result.changes.criteria.before} → ${v2.result.changes.criteria.after}`)
    expect(screen.getByTestId('jv-history').querySelectorAll('li').length).toBe(2)
  })

  it('서버 오류는 결과 대신 오류로 표시한다(가짜 결과 없음)', async () => {
    const api = { jvVerify: async () => { throw new Error('JV_CORE_ERROR') }, jvUpdate: async () => v2 }
    render(<VerifyApp api={api} />)
    fireEvent.click(screen.getByTestId('jv-run'))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('JV_CORE_ERROR'))
    expect(screen.queryByTestId('jv-axes')).toBeNull()
  })

  it('학습판 결과를 서버가 준 값 그대로 표시하고, 없으면 카드를 그리지 않는다', () => {
    const l = { applicable: true, judgment_ko: '폐색전증', risk: 0.31, percentile: 0.8, alert: true, n_train: 4321,
      alternatives: [{ label_ko: '폐렴', prob: 0.22 }], tests: [{ label_ko: 'D-dimer', expected_change: 0.12 }], medmap_concern: true, inputs_used: 9 }
    const { unmount } = render(<Learned90 l={l} />)
    expect(screen.getByTestId('jv-learned-risk').textContent).toBe("'폐색전증' 판단이 입원 뒤 바뀔 위험 31% — 학습 자료 중 상위 20% · 재검토 권고")
    expect(screen.getByTestId('jv-learned-alt').textContent).toContain('폐렴 22%')
    expect(screen.getByTestId('jv-learned-tests').textContent).toContain('D-dimer(위험도 ±12%)')
    unmount()
    const low = render(<Learned90 l={{ ...l, risk: 0.02, percentile: 0.13, alert: false, tests: [{ label_ko: 'CK', expected_change: 0.004 }] }} />)
    expect(screen.getByTestId('jv-learned-risk').textContent).toBe("'폐색전증' 판단이 입원 뒤 바뀔 위험 2% — 학습 자료 중 하위 13%")
    expect(screen.getByTestId('jv-learned-tests').textContent).toBe('결과에 따라 이 판단을 크게(1%p 이상) 바꿀 추가 검사 없음')
    low.unmount()
    const { container } = render(<Learned90 l={{}} />)
    expect(container.innerHTML).toBe('')
  })
})
