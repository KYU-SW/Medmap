// 발표용 안내 시연: 주소 분기와 단계 정의 점검(화면 조작 자체는 브라우저에서 확인).
import { expect, test } from 'vitest'
import { routeOf } from '../main.jsx'
import { STEPS } from './presentTour.js'

test('#/present 는 발표 시연 화면으로 간다', () => {
  expect(routeOf('#/present')).toBe('present')
  expect(routeOf('#/presentx')).toBe('patient')
})

test('단계: 처음은 소개, 끝은 정리, 고르는 단계는 선택지와 처리 함수가 있다', () => {
  expect(STEPS[0].id).toBe('intro')
  expect(STEPS.at(-1).kind).toBe('end')
  for (const s of STEPS) {
    expect(['info', 'choice', 'end']).toContain(s.kind)
    expect(typeof s.describe).toBe('function')
    if (s.kind === 'choice') {
      expect(typeof s.choices).toBe('function')
      expect(typeof s.afterChoice).toBe('function')
    }
  }
  expect(new Set(STEPS.map((s) => s.id)).size).toBe(STEPS.length)
})

test('화면이 비어 있어도 설명 함수가 오류 없이 배열을 돌려준다', () => {
  for (const s of STEPS) expect(Array.isArray(s.describe())).toBe(true)
})
