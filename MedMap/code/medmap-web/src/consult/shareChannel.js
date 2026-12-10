// 의사 화면 ↔ 환자 검사 설명 화면(같은 PC 의 다른 창). BroadcastChannel 만 사용 — 서버·외부 전송 없음, 환자 식별 정보 보내지 않음(나이·성별만).
export const CHANNEL = 'medmap-consult-share-v1'

export function openShareChannel(onMessage) {
  if (typeof BroadcastChannel === 'undefined') return { send() {}, close() {} }
  const ch = new BroadcastChannel(CHANNEL)
  ch.onmessage = (e) => onMessage?.(e.data)
  return { send: (m) => ch.postMessage(m), close: () => ch.close() }
}
