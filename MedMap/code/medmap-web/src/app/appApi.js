// 환자 앱 웹판 → 서버(integration/medmap_integration/api_link.py). 연결 뒤 모든 요청은 기기 토큰(X-MedMap-Link)으로만 환자를 정한다
// (경로에 환자 번호를 받지 않음 → 다른 환자 자료 혼입 차단). 증상 문장 해석은 제품 증상 매퍼(/v1/intake/extract, 규칙 사전·결정적).
import { post, request } from '../api/client.js'

const P = '/v1/integration/patient-link'
const withToken = (token, init = {}) => ({ ...init, headers: { ...(init.headers || {}), 'X-MedMap-Link': token } })
const postT = (token, path, body) => request(path, withToken(token, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }))

export const appApi = {
  claim: (code, deviceLabel = '환자 앱(웹)') => post(`${P}/claim`, { code: code.replace(/[^0-9A-Za-z]/g, '').toUpperCase(), device_label: deviceLabel }),
  me: (token) => request(`${P}/me`, withToken(token, { method: 'GET' })),
  sendPrevisit: (token, body) => postT(token, `${P}/previsit`, body),
  records: (token) => request(`${P}/records`, withToken(token, { method: 'GET' })),
  inbox: (token, after = 0) => request(`${P}/inbox?after=${after}`, withToken(token, { method: 'GET' })),
  ackInbox: (token, ids) => postT(token, `${P}/inbox/ack`, { ids }),
  unlink: (token) => postT(token, `${P}/unlink`, {}),
  // 의사가 보낸 검사 설명에 대한 응답(결정·평소 증상 체크). 같은 환자·같은 방문 메시지에만(서버 규칙).
  reply: (token, body) => postT(token, `${P}/reply`, { message_id: globalThis.crypto.randomUUID(), ...body }),
  sendFollowup: (token, body) => postT(token, `${P}/followup`, body),
  extract: (text) => post('/v1/intake/extract', { text }),
}
