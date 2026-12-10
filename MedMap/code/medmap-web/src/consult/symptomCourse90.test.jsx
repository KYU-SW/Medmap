import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import SymptomCourse from './SymptomCourse.jsx'

describe('증상 경과 표 — 같은 개념은 한 행', () => {
  it("환자 앱 '숨이 참'과 대본 '숨참', 가슴 부위 '통증'과 '가슴 통증'을 각각 한 행으로", () => {
    const timeline = [
      { date: '2026-12-04', time: '08:00', symptom: '숨참', change: '평소와 같음' },
      { date: '2026-12-05', time: '08:00', symptom: '숨참', change: '심해짐' },
      { date: '2026-12-06', time: '07:00', symptom: '숨이 참', change: '새로 생김' },
      { date: '2026-12-04', time: '21:40', symptom: '가슴 통증', change: '시작', intensity: 3 },
      { date: '2026-12-06', time: '07:00', symptom: '통증', change: '새로 생김', words: '가슴이 아프' },
      { date: '2026-12-06', time: '07:00', symptom: '통증', change: '새로 생김', words: '허리가 아프' },
    ]
    render(<SymptomCourse timeline={timeline} findings={new Map()} transcript={[]} today="2026-12-06" />)
    const heads = screen.getAllByRole('rowheader').map((h) => h.textContent)
    expect(heads.filter((t) => /숨/.test(t))).toEqual(['숨참'])
    expect(heads.filter((t) => /가슴 통증/.test(t))).toHaveLength(1)
    expect(heads.some((t) => t.startsWith('통증'))).toBe(true)   // 허리 통증은 다른 개념 → 따로
  })
  it('진료일 뒤 날짜의 환자 앱 기록도 열이 생겨 표시된다', () => {
    const timeline = [
      { date: '2026-12-05', time: '08:00', symptom: '기침', change: '평소와 같음' },
      { date: '2026-12-08', time: '01:40', symptom: '통증', change: '새로 생김', words: '가슴이 아프' },
    ]
    render(<SymptomCourse timeline={timeline} findings={new Map()} transcript={[]} today="2026-12-06" />)
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent).join(' ')).toContain('12/8')
    expect(screen.getByRole('button', { name: /12\/8 01:40 통증/ })).toBeTruthy()
  })
})
