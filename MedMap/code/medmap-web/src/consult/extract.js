// 확정 발화 → 의료정보(시연용 규칙 추출). 부분 인식(is_final=false)·화자 미확정 조각은 추출하지 않는다.
// 환자 발화 = 증상·병력·부정·발생 시점·평소 여부. 의사 발화 = 진단 표현 + 확실성(추정/의심/검사로 확인/확정) + 검사 계획.
import { effectiveSpeaker } from './contract.js'
import { BASELINE, CERTAINTY, DIAGNOSES, NEGATION, ONSET_RE, SYMPTOMS, TEST_MENTIONS } from './lexicon.js'

const has = (t, words) => words.some((w) => t.includes(w))

// 문장을 절로 나눠(쉼표·'는데'·마침표) 증상별로 같은 절 안의 부정만 본다.
export function clauses(text) {
  return text
    .split(/[.,?!]|는데|지만|고요/)
    .map((c) => c.trim())
    .filter(Boolean)
}

export function extractPatient(text) {
  const out = []
  const onset = (text.match(ONSET_RE) || [])[0] || null
  const baselineAll = has(text, BASELINE)
  for (const c of clauses(text)) {
    for (const s of SYMPTOMS) {
      if (!has(c, s.any)) continue
      const negated = has(c, NEGATION)
      out.push({
        id: s.id, label: s.label, engine: s.engine, history: Boolean(s.history),
        status: negated ? 'ABSENT' : 'PRESENT',
        baseline: has(c, BASELINE) || (baselineAll && !onset && !negated),
        onset: !negated && onset && !has(c, BASELINE) ? onset : null,
        clause: c,
      })
    }
  }
  // 같은 증상이 여러 절에서 나오면 마지막 것(정정 반영)
  const byId = new Map()
  out.forEach((x) => byId.set(x.id, x))
  return [...byId.values()]
}

export function extractDoctor(text) {
  const t = text.toLowerCase()
  const certOf = (x) => CERTAINTY.find((c) => has(x, c.any)) || null
  const cert = certOf(t)
  const dxs = DIAGNOSES.filter((d) => has(t, d.any))
  const tests = TEST_MENTIONS.filter((m) => has(t, m.any)).map((m) => m.label)
  // 질환마다 그 질환이 나온 절의 확실성을 먼저 본다('폐렴은 아니고 폐색전증입니다' → 폐렴 배제, 폐색전증 확정). 절에 없으면 문장 전체.
  const parts = t.split(/[.,?!]|아니고|지만/).map((x) => x.trim()).filter(Boolean)
  const certFor = (d) => {
    const i = parts.findIndex((c) => has(c, d.any))
    if (i < 0) return cert
    const end = t.indexOf(parts[i]) + parts[i].length
    const negatedByNext = t.slice(end, end + 4).includes('아니고')
    return certOf(parts[i]) || (negatedByNext ? CERTAINTY.find((c) => c.level === 'RULED_OUT') : null) || cert
  }
  const isQuestion = /[?？]\s*$/.test(text.trim()) || /(있으세요|하세요|했나요|늘었나요|있었나요|아프세요)\s*\??$/.test(text.trim())
  // 진단 표현이 있고 질문이 아닐 때만 '의사 판단'(질문 속 질환명은 판단이 아님)
  const judged = isQuestion ? [] : dxs.map((d) => ({ d, c: certFor(d) })).filter((x) => x.c)
  // 판단(의심~확정·배제)과 판단 아닌 언급(일반 설명·과거 진단)을 나눈다. 말에서 뽑은 판단은 의사 확인 전까지 '확인 대기'.
  const statements = judged.filter((x) => x.c.judgment !== false).map(({ d, c }) => ({ label: d.label, certainty: c.level, certainty_ko: c.ko, source: 'SPEECH', verified: false }))
  const mentions = judged.filter((x) => x.c.judgment === false).map(({ d, c }) => ({ label: d.label, kind: c.level, kind_ko: c.ko }))
  return { statements, mentions, tests, isQuestion }
}

// 조각 하나 처리 → 추출 결과. 판단 입력에 쓰지 않는 이유가 있으면 reason.
export function extractSegment(seg) {
  if (!seg.is_final) return { used: false, reason: 'PARTIAL' }
  const who = effectiveSpeaker(seg)
  if (who === 'unknown') return { used: false, reason: 'SPEAKER_UNCERTAIN' }
  if (who === 'patient') return { used: true, speaker: who, findings: extractPatient(seg.text) }
  return { used: true, speaker: who, ...extractDoctor(seg.text) }
}

export const REASON_KO = { PARTIAL: '인식 중, 확정 후 처리', SPEAKER_UNCERTAIN: '화자 미확정, 판단에 쓰지 않음' }
