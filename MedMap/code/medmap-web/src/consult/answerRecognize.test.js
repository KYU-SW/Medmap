// V9: 질문 다음 환자 말 → 예·아니요·모름 인식, 모호하거나 잘 안 들리면 의사 확인(합성 문장).
import { describe, expect, it } from 'vitest'
import { classifyAnswer } from './answerRecognize.js'
import { applyAnswer, applyAsked, applyUnheard, initialState } from './session.js'
import { SYMPTOMS } from './lexicon.js'

const v = (t, asr) => classifyAnswer(t, asr).verdict

describe('answer recognition', () => {
  it('yes / no / unknown from plain speech', () => {
    expect(v('네, 작년에 한 번 있었어요')).toBe('YES')
    expect(v('예 다리를 다쳤었어요')).toBe('YES')
    expect(v('아니요, 그런 적 없어요')).toBe('NO')
    expect(v('다친 적은 없습니다')).toBe('NO')
    expect(v('잘 모르겠어요')).toBe('UNKNOWN')
    expect(v('기억이 잘 안 나요')).toBe('UNKNOWN')
  })
  it('ambiguous, unrelated or badly heard → null (doctor chooses)', () => {
    expect(v('아니요, 근데 작년에 있었어요')).toBe(null)
    expect(v('가래는 평소랑 비슷해요')).toBe(null)
    expect(v('네 있었어요', 0.5)).toBe(null)
    expect(classifyAnswer('네 있었어요', 0.5).reason).toContain('잘 안 들림')
  })
  it('heard answer becomes a finding from speech; unheard keeps waiting for the doctor', () => {
    const meta = SYMPTOMS.find((s) => s.id === 'hx_fracture')
    let s = applyAsked({ ...initialState({ id: 'SYN-0001', known_conditions: [], previsit: null }, null) }, 'hx_fracture', meta.label)
    expect(s.awaiting).toBe('hx_fracture')
    const miss = applyUnheard(s, 'hx_fracture', '음…', '예·아니요로 판단 못 함')
    expect(miss.unheard.hx_fracture.text).toBe('음…')
    const out = applyAnswer(miss, 'hx_fracture', 'NO', { ...meta, heard: { text: '아니요 없어요', reason: '부정으로 들림' } }).state
    expect(out.findings.get('hx_fracture')).toMatchObject({ status: 'ABSENT', source: 'SPEECH_ANSWER' })
    expect(out.unheard.hx_fracture).toBeUndefined()
    expect(out.awaiting).toBe(null)
  })
})
