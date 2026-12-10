// 통합 API(/v1/integration/*, integration/medmap_integration/api_integration.py). 기존 client.js 의 post 를 그대로 쓴다.
// 보내는 것: 브라우저에서 이미 연 wire JSON 과 접두어 종류. 12자리 번호·암호문은 보내지 않는다.
import { post, request } from './client.js'

export function convertMm2({ wire, receivedKind }) {
  return post('/v1/integration/mm2/convert', { handoff: wire, received_kind: receivedKind })
}

// BASE-08 연구용 기본 CDSS 진단 검토(/v1/integration/cdss/review, 서버 플래그 MEDMAP_RESEARCH_CDSS=1). 저장 없음.
export function cdssReview(body) {
  return post('/v1/integration/cdss/review', body)
}

// BASE-09 지원 질환 표·질환별 관찰 입력 어휘(서버 질병 지식 묶음에서 생성).
export function cdssSupport() {
  return request('/v1/integration/cdss/support', { method: 'GET' })
}

// 방문별 진료 기록(시연 파일 저장소, 합성 환자만 — integration/medmap_integration/api_visits.py).
// 환자 공개 기록(PATIENT)은 의사 승인(approved_by) 없으면 서버가 거부한다. 같은 내용 재전송 = DUPLICATE(저장 안 함).
export function saveVisitRecord(patientId, visitId, body) {
  return post(`/v1/integration/visits/${encodeURIComponent(patientId)}/${encodeURIComponent(visitId)}/records`, body)
}
export function listVisits(patientId) {
  return request(`/v1/integration/visits/${encodeURIComponent(patientId)}`, { method: 'GET' })
}
export function patientAppRecords(patientId) {
  return request(`/v1/integration/patient-app/${encodeURIComponent(patientId)}/records`, { method: 'GET' })
}

// 의사 화면 ↔ 환자 앱 중계(integration/medmap_integration/api_relay.py). 합성 환자만.
// V9: 서버 SQLite 에 저장(재시작해도 남음). 상태 = STORED(서버 저장 완료) → DELIVERED(환자 앱이 가져감) → ACKED(환자 앱 수신 확인).
// client_msg_id 를 붙여 보내면 같은 메시지를 여러 번 보내도 한 번만 저장된다(재전송 안전).
const rp = (pid) => `/v1/integration/relay/${encodeURIComponent(pid)}`
export const relay = {
  toPatient: (pid, body) => post(`${rp(pid)}/to-patient`, body),
  fetchForPatient: (pid, after = 0) => request(`${rp(pid)}/to-patient?after=${after}`, { method: 'GET' }),
  deliveryStatus: (pid, id) => request(`${rp(pid)}/to-patient/${id}`, { method: 'GET' }),
  toDoctor: (pid, body) => post(`${rp(pid)}/to-doctor`, body),
  fetchForDoctor: (pid, visitId, after = 0) => request(`${rp(pid)}/to-doctor?visit_id=${encodeURIComponent(visitId)}&after=${after}`, { method: 'GET' }),
  ackDoctor: (pid, ids) => post(`${rp(pid)}/to-doctor/ack`, { ids }),
  ackPatientDemo: (pid, ids) => post(`${rp(pid)}/to-patient/ack`, { ids }), // 시연용 환자 화면(#/share)만 — 실제 환자 앱은 토큰 경로
}

// 실제 환자 앱(친구 앱) 연결 — 의사 웹 쪽(integration/medmap_integration/api_link.py). 환자 앱 쪽은 토큰으로 따로 부른다.
const lp = (pid) => `/v1/integration/link/${encodeURIComponent(pid)}`
export const linkApi = {
  makeCode: (pid) => post(`${lp(pid)}/code`, {}),
  setVisit: (pid, visitId) => request(`${lp(pid)}/visit`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ visit_id: visitId }) }),
  status: (pid) => request(`${lp(pid)}/status`, { method: 'GET' }),
  previsit: (pid) => request(`${lp(pid)}/previsit`, { method: 'GET' }),
  followup: (pid) => request(`${lp(pid)}/followup`, { method: 'GET' }),
  revoke: (pid, linkId = null) => post(`${lp(pid)}/revoke`, linkId ? { link_id: linkId } : {}),
  adherence: (pid, from, to) => request(`${lp(pid)}/adherence?from=${from}&to=${to}`, { method: 'GET' }),
}

// 85회차 의료진 판단 검증(/v1/integration/jv/*, 서버 플래그 MEDMAP_RESEARCH_JV=1). 계산은 서버가 부르는 연구 공통 코어(jv85) — 화면은 결과만 그린다.
export function jvVerify(body) {
  return post('/v1/integration/jv/verify', body)
}
export function jvUpdate(sessionId, body) {
  return post(`/v1/integration/jv/${encodeURIComponent(sessionId)}/update`, body)
}
export function jvHistory(sessionId) {
  return request(`/v1/integration/jv/${encodeURIComponent(sessionId)}/history`, { method: 'GET' })
}

// 87회차: 의사 발화(음성 인식 결과·직접 입력 문장) → 해석 → 검증(/v1/integration/jv/verify_utterance). 계산은 서버 공통 코어(jv87).
export function jvVerifyUtterance(body) {
  return post('/v1/integration/jv/verify_utterance', body)
}

// 88회차: CT 판독문(영문) → 급성 PE·CTPA 범주 제안(EXP-02 v3b). 원문은 서버에 저장하지 않는다. 결과는 의사가 확인해 관찰에 추가.
export function ctpaReport(text) {
  return post('/v1/integration/report/ctpa', { text })
}
