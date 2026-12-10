// 지난 방문 기록 정정·늦게 도착한 결과 추가(V8). 이전 판을 덮어쓰지 않고 새 판으로 저장(서버가 판 이력 보존).
// 환자에게 공개는 '의료진 확인' + '환자에게 알림'을 둘 다 고른 경우만. 결과 시각은 입력한 값만(모르면 비움, 만들지 않음).
import { useState } from 'react'
import { relay, saveVisitRecord } from '../api/integrationClient.js'
import { TESTS } from './catalog.js'
import { CONDITION_STATUS_KO } from './conditions.js'
import { RESULT_TONE } from './record.js'

const COND_PLAIN = { ACTIVE_TREATMENT: '지금 치료하고 있어요', CHRONIC: '오래 관리하는 병이에요', RECURRED: '다시 생겼어요', TREATMENT_DONE: '치료를 마쳤어요', RECOVERED: '나았어요', HISTORY: '예전에 앓았던 병이에요', REVISED: '진단이 바뀌었어요', RULED_OUT: '아닌 것으로 확인됐어요' }

export function applyCorrection(visit, c, nowIso) {
  const doc = structuredClone(visit.doctor?.content || {})
  const pat = visit.patient ? structuredClone(visit.patient.content) : null
  doc.corrections = [...(doc.corrections || [])]
  if (c.kind === 'TEST_RESULT') {
    const T = TESTS[c.test]
    const label = (T.engine.options.find(([v]) => v === c.value) || [])[1] || c.value
    const prev = (doc.tests || []).find((t) => t.key === c.test)
    const entry = {
      key: c.test, label: T.label, status: 'RESULTED', tone: RESULT_TONE[c.value] || null, result: { value: c.value, label },
      times: { ordered_at: prev?.times?.ordered_at || null, performed_at: prev?.times?.performed_at || null, result_at: c.resultAt || null, reviewed_at: c.reviewed ? nowIso : null, recorded_at: nowIso, time_source: c.resultAt ? 'ENTERED' : 'UNKNOWN' },
      entered_by: 'DOCTOR',
    }
    doc.tests = [...(doc.tests || []).filter((t) => t.key !== c.test), entry]
    doc.corrections.push({ at: nowIso, kind: 'TEST_RESULT', test: c.test, from: prev?.result || null, to: entry.result, reason: c.reason, reviewed: c.reviewed, shared: c.share })
    if (pat && c.share && c.reviewed && T.patient) {
      const row = { title: T.patient.title, why: T.patient.why, status: '결과가 나왔습니다', result: T.resultPlain?.[c.value] || null }
      pat.tests = [...(pat.tests || []).filter((t) => t.title !== T.patient.title), row]
      pat.unconfirmed = (pat.unconfirmed || []).filter((u) => u.name !== T.patient.title)
      pat.updates = [...(pat.updates || []), { at: nowIso, text: `${T.patient.title} 결과가 ${prev?.result ? '바뀌었습니다' : '추가되었습니다'}. 담당 의사가 확인했습니다.` }]
    }
  }
  if (c.kind === 'CONDITION') {
    const prev = (doc.conditions || []).find((x) => x.label === c.label)
    const next = { label: c.label, status: c.status, since: prev?.since || visit.date, changed_at: nowIso.slice(0, 10), reason: c.reason, history: [...(prev?.history || []), { from: prev?.status || null, to: c.status, at: nowIso, reason: c.reason }] }
    doc.conditions = [...(doc.conditions || []).filter((x) => x.label !== c.label), next]
    doc.corrections.push({ at: nowIso, kind: 'CONDITION', label: c.label, from: prev?.status || null, to: c.status, reason: c.reason, shared: c.share })
    if (pat && c.share) {
      pat.conditions = [...(pat.conditions || []).filter((x) => x.name !== c.label), ...(c.status === 'PENDING' ? [] : [{ name: c.label, status: c.status, status_ko: COND_PLAIN[c.status] }])]
      pat.updates = [...(pat.updates || []), { at: nowIso, text: `${c.label}: ${COND_PLAIN[c.status] || CONDITION_STATUS_KO[c.status]}(담당 의사가 고침)` }]
    }
  }
  return { doc, pat }
}

export default function CorrectionForm({ patient, visit, onDone, api = saveVisitRecord, relayApi = relay }) {
  const [kind, setKind] = useState('TEST_RESULT')
  const [test, setTest] = useState('ctpa')
  const [value, setValue] = useState('')
  const [resultAt, setResultAt] = useState('')
  const [label, setLabel] = useState((visit.doctor?.content?.conditions || [])[0]?.label || '')
  const [status, setStatus] = useState('RECOVERED')
  const [reviewed, setReviewed] = useState(false)
  const [share, setShare] = useState(false)
  const [reason, setReason] = useState('')
  const [st, setSt] = useState(null)
  const testKeys = Object.keys(TESTS).filter((k) => TESTS[k].engine)
  const ok = reason.trim() && (kind === 'TEST_RESULT' ? value : label && status)
  const save = async () => {
    setSt('saving')
    const now = new Date().toISOString()
    const { doc, pat } = applyCorrection(visit, { kind, test, value, resultAt: resultAt ? new Date(resultAt).toISOString() : null, label, status, reviewed, share: share && (kind !== 'TEST_RESULT' || reviewed), reason: reason.trim() }, now)
    const meta = { visit_no: visit.visit_no, date: visit.date, kind: visit.kind }
    try {
      await api(patient.id, visit.visit_id, { record_kind: 'DOCTOR', visit: meta, content: doc, approved_by: '담당 의사' })
      if (pat && share && (kind !== 'TEST_RESULT' || reviewed)) {
        const r = await api(patient.id, visit.visit_id, { record_kind: 'PATIENT', visit: meta, content: pat, approved_by: '담당 의사' })
        await relayApi.toPatient(patient.id, { visit_id: visit.visit_id, kind: 'RECORD_UPDATED', payload: { version: r.version } }).catch(() => null)
      }
      setSt('saved')
      onDone?.()
    } catch (e) { setSt(`실패(${e?.code || 'ERROR'})`) }
  }
  return (
    <div className="crr" role="group" aria-label={`${visit.visit_no}회차 기록 정정`}>
      <label>무엇을 <select value={kind} onChange={(e) => setKind(e.target.value)}><option value="TEST_RESULT">검사 결과 추가·정정</option><option value="CONDITION">질환 상태 정정</option></select></label>
      {kind === 'TEST_RESULT' ? (
        <>
          <label>검사 <select value={test} onChange={(e) => { setTest(e.target.value); setValue('') }}>{testKeys.map((k) => <option key={k} value={k}>{TESTS[k].label}</option>)}</select></label>
          <label>결과 <select aria-label="정정 결과" value={value} onChange={(e) => setValue(e.target.value)}><option value="">선택</option>{TESTS[test].engine.options.map(([v, ko]) => <option key={v} value={v}>{ko}</option>)}</select></label>
          <label>결과 도착 시각 <input type="datetime-local" value={resultAt} onChange={(e) => setResultAt(e.target.value)} /></label>
          <label><input type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} /> 의료진 확인함</label>
        </>
      ) : (
        <>
          <label>질환 <input aria-label="정정 질환" value={label} onChange={(e) => setLabel(e.target.value)} /></label>
          <label>새 상태 <select value={status} onChange={(e) => setStatus(e.target.value)}>{Object.entries(CONDITION_STATUS_KO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </>
      )}
      <label><input type="checkbox" checked={share} disabled={kind === 'TEST_RESULT' && !reviewed} onChange={(e) => setShare(e.target.checked)} /> 환자 앱에 알림</label>
      <label className="crr-reason">이유(필수) <input aria-label="정정 이유" value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      <button type="button" className="cs-btn cs-btn--primary" disabled={!ok || st === 'saving'} onClick={save}>새 판으로 저장</button>
      {st && <span role="status">{st === 'saved' ? '저장했습니다(이전 판 보존)' : st === 'saving' ? '저장 중' : st}</span>}
    </div>
  )
}
