// 환자 앱 웹판 저장소: 이 브라우저(localStorage)에만 둔다. 서버로 가는 것은 환자가 '보내기'를 누른 진료 전 기록뿐이다.
export const STORE_KEY = 'medmap.app.v1'
const EMPTY = { profile: { age: null, sex: null }, records: [], link: null, sent: [] }

export function load(storage = globalThis.localStorage) {
  try {
    const v = JSON.parse(storage?.getItem(STORE_KEY) ?? 'null')
    return v && typeof v === 'object' ? { ...EMPTY, ...v } : { ...EMPTY }
  } catch {
    return { ...EMPTY }
  }
}

export function save(state, storage = globalThis.localStorage) {
  try {
    storage?.setItem(STORE_KEY, JSON.stringify(state))
    return true
  } catch {
    return false
  }
}

export const pad = (n) => String(n).padStart(2, '0')
export const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const recordDay = (r) => dayKey(new Date(r.recordedAt))

// 같은 날 같은 증상은 마지막 기록이 그날 상태(이번 주 칩·내 기록 요약에 쓰임).
export function dayStatus(records, key) {
  const m = new Map()
  for (const r of [...records].filter((x) => recordDay(x) === key).sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))) {
    for (const s of r.symptoms) m.set(s.name, s)
  }
  return [...m.values()]
}
