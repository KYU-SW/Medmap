// 의사가 고른 질문 바로 다음의 환자 말에서 답(예·아니요·모름)을 읽는다. 규칙 기반(시연 어휘, 실제 의료정보 추출 모듈 아님).
// 확실할 때만 답으로 쓰고, 말이 모호하거나 예·아니요 신호가 함께 있거나 잘 안 들렸으면(받아쓰기 신뢰 낮음) null → 의사가 직접 고른다.

const ASR_MIN = 0.8 // 받아쓰기 신뢰가 이보다 낮으면 '잘 안 들림'

const UNKNOWN = [/모르겠/, /잘 모르/, /기억이 (안|잘)/, /기억 안/, /글쎄/, /확실하지/, /헷갈/]
const NO = [/^\s*(아니|아뇨|아니요|아니오|아닌데)/, /없었/, /없어요/, /없습니다/, /없는데/, /적(은|이)? 없/, /안 (했|났|생기|다쳤|먹었|아팠)/, /전혀/, /그런 적 없/]
const YES = [/^\s*(네|예|응|그래요|그렇|맞아|맞습니다|있어요)/, /있었/, /있어요/, /있습니다/, /생겼/, /했었/, /먹었/, /다쳤/, /부러졌/, /받았/]

const hit = (res, text) => res.some((re) => re.test(text))

/** @returns {{ verdict: 'YES'|'NO'|'UNKNOWN'|null, reason: string }} */
export function classifyAnswer(text, asrConfidence = 1) {
  const t = String(text || '').trim()
  if (!t) return { verdict: null, reason: '답이 없음' }
  if (asrConfidence != null && asrConfidence < ASR_MIN) return { verdict: null, reason: '잘 안 들림(받아쓰기 신뢰 낮음)' }
  if (hit(UNKNOWN, t)) return { verdict: 'UNKNOWN', reason: '모른다고 함' }
  const no = hit(NO, t)
  // '없었는데 작년에 있었어요'처럼 둘 다면 모호 → 의사 확인
  const yes = hit(YES, t.replace(/없었|없어요|없습니다|없는데/g, ''))
  if (no && yes) return { verdict: null, reason: '예·아니요가 함께 들림' }
  if (no) return { verdict: 'NO', reason: '부정으로 들림' }
  if (yes) return { verdict: 'YES', reason: '긍정으로 들림' }
  return { verdict: null, reason: '예·아니요로 판단 못 함' }
}
