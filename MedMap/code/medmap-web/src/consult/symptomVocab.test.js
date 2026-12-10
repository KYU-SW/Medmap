// 89회차 통합 증상 어휘: 환자 앱 이름 → 엔진 입력 연결 시험
import { describe, it, expect } from 'vitest'
import { symptomMeta, conceptIdOf } from './symptomVocab.js'
import { previsitFindings } from './session.js'
import friend from './friendSymptoms.json'

const tl = (rows) => ({ previsit: { timeline: rows.map(([symptom, change, date = '2026-12-08', time = '09:00']) => ({ symptom, change, date, time })) } })

describe('통합 증상 어휘', () => {
  it("'숨이 참'(문진 DDXPlus 이름) → 호흡곤란 엔진 코드(88회차 결함 수정)", () => {
    expect(symptomMeta('숨이 참')).toMatchObject({ id: 'dyspnea', engine: 'MM:CC_DYSPNEA' })
    expect(symptomMeta('숨이  참')).toMatchObject({ engine: 'MM:CC_DYSPNEA' }) // 띄어쓰기 차이
    const f = previsitFindings(tl([['숨이 참', '시작']]))
    expect(f.get('dyspnea')).toMatchObject({ status: 'PRESENT', engine: 'MM:CC_DYSPNEA', concept: 'SX:DYSPNEA' })
  })
  it('기존 대응표가 우선(가래 평소와 같음 → 가래 증가 없음 규칙 유지)', () => {
    const f = previsitFindings(tl([['가래', '평소와 같음']]))
    expect(f.get('sputum_increase')).toMatchObject({ status: 'ABSENT', engine: 'MM:COUGH_SPUTUM_INCREASE' })
  })
  it('같은 소견의 다른 이름은 한 줄로, 가장 최근 기록 기준', () => {
    const f = previsitFindings(tl([['숨이 참', '시작', '2026-12-06'], ['호흡곤란', '좋아짐', '2026-12-07'], ['숨참', '없어짐', '2026-12-08']]))
    expect([...f.values()].filter((x) => x.id === 'dyspnea')).toHaveLength(1)
    expect(f.get('dyspnea').status).toBe('ABSENT')
  })
  it('상위 개념 함의는 있음일 때만', () => {
    const on = previsitFindings(tl([['조금만 움직여도 숨이 참', '시작']]))
    expect(on.get('dyspnea')).toMatchObject({ status: 'PRESENT', engine: 'MM:CC_DYSPNEA', implied_from: '조금만 움직여도 숨이 참' })
    const off = previsitFindings(tl([['조금만 움직여도 숨이 참', '없음']]))
    expect(off.has('dyspnea')).toBe(false)
    const own = previsitFindings(tl([['조금만 움직여도 숨이 참', '시작'], ['호흡곤란', '없음']]))
    expect(own.get('dyspnea').status).toBe('ABSENT') // 환자가 직접 기록한 상위 증상이 우선
  })
  it('엔진 코드는 의미가 같은 것만 — 엔진 미반영 소견은 engine null', () => {
    expect(symptomMeta('두통')).toMatchObject({ engine: null, concept: 'SX:HEADACHE' })
    expect(symptomMeta('가슴 답답함').engine).toBeNull()   // 직접 코드 없음 — 아래 함의로 흉통
    expect(symptomMeta('쓰러질 것 같은 어지러움')).toMatchObject({ id: 'syncope', engine: 'MM:CC_SYNCOPE' })
    expect(symptomMeta('모르는 이름')).toBeNull()
  })
  it('팀원 환자 앱 어휘 105개 전부 개념 연결', () => {
    const miss = friend.names.filter((n) => !conceptIdOf(n))
    expect(miss).toEqual([])
    expect(friend.names.length).toBe(105)
  })
  it("위치 없는 '통증'(추출기 E_53)은 환자 원문 부위로만 해석 — 부위 없거나 여러 곳이면 정하지 않음", () => {
    const tlw = (words, body_site) => ({ previsit: { timeline: [{ symptom: '통증', change: '시작', date: '2026-12-08', time: '09:00', words, detail: { body_site } }] } })
    expect(previsitFindings(tlw('가슴이 아파')).get('chest_pain')).toMatchObject({ engine: 'MM:CC_CHEST_PAIN', status: 'PRESENT' })
    expect(previsitFindings(tlw('', '가슴')).get('chest_pain')).toBeDefined()
    expect(previsitFindings(tlw('아파요')).size).toBe(0)
    expect(previsitFindings(tlw('가슴이랑 머리가 아파')).size).toBe(0)
  })
  it('DDXPlus 한국어 이름(선행요인 포함)도 개념으로 찾음', () => {
    expect(conceptIdOf('1개월 내 수술')).toBe('RF:RECENT_SURGERY')
    expect(conceptIdOf('가족의 폐암')).toBe('RF:DDX_E_224')
  })
  it("가슴 답답함 '있음' → 흉통 있음(AHA/ACC 2021), 환자가 흉통을 따로 없음으로 기록하면 그쪽 우선", () => {
    expect(previsitFindings(tl([['가슴 답답함', '시작']])).get('chest_pain')).toMatchObject({ engine: 'MM:CC_CHEST_PAIN', status: 'PRESENT', implied_from: '가슴 답답함' })
    expect(previsitFindings(tl([['가슴 답답함', '시작'], ['흉통', '없음']])).get('chest_pain').status).toBe('ABSENT')
    expect(previsitFindings(tl([['가슴 답답함', '없음']])).has('chest_pain')).toBe(false)
  })
})
