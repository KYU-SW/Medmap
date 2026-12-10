import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import PatientApp from './PatientApp.jsx'
import { buildHandoff, canonical, countHandoff } from './handoff.js'

const RECS = [
  { id: 'r1', recordedAt: '2026-12-08T09:00:00.000Z', symptoms: [{ name: '기침', status: 'present', trend: 'worsening', source_text: '기침이 "심해"졌어요\n😷' }, { name: '발열', status: 'absent', source_text: '' }] },
  { id: 'r2', recordedAt: '2026-12-07T21:30:00.000Z', symptoms: [{ name: '가슴 답답함', status: 'uncertain', source_text: '잘 모르겠어요 \\ /' }], medications: ['아스피린 100mg'] },
]

function memStorage() {
  const m = new Map()
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, v) }
}

describe('진료 전 기록(MM2) 만들기 — 서버 mm2_schema 와 같은 바이트', () => {
  it('서버(파이썬 content_digest)가 계산한 다이제스트와 같다', async () => {
    const h = await buildHandoff({ profile: { age: 62, sex: 'male' }, records: RECS, now: new Date('2026-12-09T00:00:00Z'), id: 'fixed-id-0001' })
    // 기대값 = integration/medmap_integration/mm2_schema.content_digest(같은 입력) — 88회차 계산
    expect(h.contentDigest).toBe('e803e2c283c804dab9512502fff99a572be02b98a4276086e6be71e154a82bad')
    expect(h.records.map((r) => r.id)).toEqual(['r2', 'r1'])            // 기록 시각 순
    expect(h.recordGroup).toMatchObject({ recordCount: 2, firstRecordedAt: '2026-12-07T21:30:00.000Z', lastRecordedAt: '2026-12-08T09:00:00.000Z' })
    expect(h.counts).toEqual(countHandoff(h.records))
  })
  it('canonical: 키 정렬·정수·null 처리', () => {
    expect(canonical({ b: 1, a: [true, null, 'x'], c: 2.5 })).toBe('{"a":[true,null,"x"],"b":1,"c":2.5}')
  })
  it('프로필은 허용된 값만(서버 규칙)', async () => {
    const h = await buildHandoff({ profile: { age: 200, sex: 'other' }, records: RECS.slice(0, 1), id: 'x' })
    expect(h.profile).toEqual({})
  })
})

describe('환자 앱 웹판(#/app)', () => {
  const api = () => ({
    extract: vi.fn(async () => ({ candidates: [{ evidence_id: 'E_201', status: 'POSITIVE', matched_text: '기침' }] })),
    claim: vi.fn(async () => ({ token: 'tok', patient_id: 'SYN-0412' })),
    sendPrevisit: vi.fn(async () => ({ status: 'RECEIVED' })),
    records: vi.fn(async () => ({ records: [] })),
    inbox: vi.fn(async () => ({ messages: [] })),
    ackInbox: vi.fn(), unlink: vi.fn(), reply: vi.fn(),
  })

  it('몸 상태 기록 → 오늘 칩에 보인다(브라우저에만 저장)', async () => {
    const a = api(); const st = memStorage()
    render(<PatientApp api={a} storage={st} voice={false} />)
    fireEvent.click(screen.getByTestId('pa-fab'))
    fireEvent.change(screen.getByTestId('pa-text'), { target: { value: '기침이 나요' } })
    fireEvent.click(screen.getByTestId('pa-analyze'))
    await waitFor(() => expect(screen.getByTestId('pa-items').textContent).toContain('“기침”'))
    fireEvent.click(screen.getByRole('button', { name: '+ 발열' }))
    fireEvent.click(screen.getByTestId('pa-save'))
    await waitFor(() => expect(screen.getByTestId('pa-day-chips').textContent).toContain('발열'))
    expect(JSON.parse(st.getItem('medmap.app.v1')).records).toHaveLength(1)
  })

  it('병원 연결 → 진료 전 기록 보내기(토큰·MM2·요약)', async () => {
    const a = api(); const st = memStorage()
    st.setItem('medmap.app.v1', JSON.stringify({ profile: { age: 62, sex: 'male' }, records: RECS, link: null, sent: [] }))
    render(<PatientApp api={a} storage={st} voice={false} />)
    fireEvent.click(screen.getByRole('button', { name: '진료' }))
    fireEvent.change(screen.getByTestId('pa-code'), { target: { value: 'abcd2345' } })
    fireEvent.click(screen.getByTestId('pa-claim'))
    await waitFor(() => expect(screen.getByTestId('pa-msg').textContent).toContain('연결됐어요'))
    fireEvent.click(screen.getByTestId('pa-send'))
    await waitFor(() => expect(screen.getByTestId('pa-msg').textContent).toContain('2개를 병원에 보냈어요'))
    const [token, body] = a.sendPrevisit.mock.calls[0]
    expect(token).toBe('tok')
    expect(body.handoff.format).toBe('medmap.clinical-handoff')
    expect(body.patient_id).toBe('SYN-0412')
    expect(body.summary_text).toContain('기침: 있음(심해짐)')
  })
})

describe('환자 앱 관리 기능(88회차)', () => {
  it('위험 증상 안내 + 바로 증상에 넣기', async () => {
    const a = { extract: vi.fn(async () => ({ candidates: [] })) }
    render(<PatientApp api={a} storage={memStorage()} voice={false} />)
    fireEvent.click(screen.getByTestId('pa-fab'))
    fireEvent.change(screen.getByTestId('pa-text'), { target: { value: '가슴이 조이는 것처럼 아파요' } })
    expect(screen.getByTestId('pa-danger').textContent).toContain('흉통')
    fireEvent.click(screen.getByTestId('pa-danger-add'))
    expect(screen.getByTestId('pa-items').textContent).toContain('흉통')
  })
  it('부정이 붙으면 위험 안내를 띄우지 않는다', () => {
    render(<PatientApp api={{ extract: vi.fn() }} storage={memStorage()} voice={false} />)
    fireEvent.click(screen.getByTestId('pa-fab'))
    fireEvent.change(screen.getByTestId('pa-text'), { target: { value: '가슴은 안 아파요' } })
    expect(screen.queryByTestId('pa-danger')).toBeNull()
  })
})
