// 진료 종료: 환자용 진료 기록 미리보기·승인·저장(시연 파일 저장소) + 의사 내부 기록. buildPatientSummary 는 이전 요약 형식(호환용으로 유지).
import { useEffect, useMemo, useRef, useState } from 'react'
import { TIER_SHORT } from './engine.js'
import { CARE_AFTER, TESTS } from './catalog.js'
import { mmss } from './Transcript.jsx'
import PatientMedMapFrame from './PatientMedMap.jsx'
import { activeGuidelines, buildDoctorNote, buildPatientRecord, jargonIn, latestStatements, unverifiedStatements } from './record.js'
import CarePlanEditor, { ConditionEditor, plainOf, validGuide } from './CarePlanEditor.jsx'
import { approvedStatement } from './conditions.js'
import { relay, saveVisitRecord } from '../api/integrationClient.js'
import { openShareChannel } from './shareChannel.js'

const DECISION_KO = { SHARED: '설명 보냄', ACCEPT: '환자 동의', DECLINE: '환자 거절', MORE: '추가 설명 요청' }

// 의사가 '확정'으로 말한 병 중 주의 사항이 등록된 병
export function confirmedWithCare(state) {
  const latest = new Map()
  state.statements.forEach((s) => { if (s.verified !== false) latest.set(s.label, s) }) // 의사가 확인한 판단만
  return [...latest.values()].filter((s) => s.certainty === 'CONFIRMED' && CARE_AFTER[s.label]).map((s) => s.label)
}

export function buildPatientSummary(state, plan, careFor = []) {
  const symptoms = [...state.findings.values()].filter((f) => f.status === 'PRESENT').map((f) => {
    const name = f.symptom || f.label
    if (f.history) return `예전 병력: ${f.label}`
    return `${name}${f.baseline ? ' (평소부터)' : ''}${f.onset ? ` (${f.onset})` : ''}`
  })
  const latest = new Map()
  state.statements.forEach((s) => latest.set(s.label, s))
  const doctorSaid = [...new Set([...latest.values()].map((s) => `“${s.text}”`))]
  const tests = [
    ...Object.values(state.results).map((r) => TESTS[r.key]?.resultPlain?.[r.value] || `${r.testLabel}: ${r.label}`),
    ...Object.entries(state.shares).filter(([k]) => !Object.values(state.results).some((r) => r.key === k)).map(([k, s]) => `${TESTS[k]?.patient?.title || TESTS[k]?.label}: ${s.status === 'ACCEPT' ? '받기로 함, 결과 대기' : DECISION_KO[s.status]}`),
  ]
  const d = state.date
  const care = careFor.map((dz) => ({ disease: dz, ...CARE_AFTER[dz] }))
  return { date: `${Number(d.slice(5, 7))}월 ${Number(d.slice(8, 10))}일`, name: state.patient.name, symptoms, doctorSaid, tests, plan: plan.trim(), care }
}

// 진료 종료: 의사 입력(치료·약·다음 진료·주의 사항) → 환자용 진료 기록(기준 데이터 1개) → 환자 MedMap 화면 미리보기 → 의사 승인 → 서버 저장.
// 같은 내용을 다시 저장하면 서버가 DUPLICATE 로 거부(판 추가 없음). 내용을 고치면 새 판으로 쌓인다(이전 판 보존).
// 진료 마무리 시작 시 질환 상태 초안: 지난 상태(있으면) → 기존 질환(만성) → 오늘 승인된 확정(치료 중)·배제 → 오늘 확인 대기(내부)
export function initialConditions(state) {
  const map = new Map()
  for (const c of state.patient.conditions || []) map.set(c.label, { ...c, prevStatus: c.status, reason: '' })
  for (const k of state.patient.known_conditions) if (!map.has(k.label)) map.set(k.label, { label: k.label, status: 'CHRONIC', prevStatus: null, since: k.since, reason: '', history: [] })
  for (const s of latestStatements(state)) {
    const cur = map.get(s.label)
    if (!approvedStatement(s)) { if (!cur) map.set(s.label, { label: s.label, status: 'PENDING', prevStatus: null, since: state.date, reason: '', history: [] }); continue }
    if (s.certainty === 'CONFIRMED' && (!cur || !['ACTIVE_TREATMENT', 'CHRONIC', 'RECURRED'].includes(cur.status))) map.set(s.label, { ...(cur || { history: [] }), label: s.label, status: cur && ['RECOVERED', 'TREATMENT_DONE', 'HISTORY'].includes(cur.status) ? 'RECURRED' : 'ACTIVE_TREATMENT', prevStatus: cur?.prevStatus ?? null, since: cur?.since || state.date, reason: cur?.prevStatus ? `${state.date} 진료에서 의사 확인` : '' })
    if (s.certainty === 'RULED_OUT' && !cur) map.set(s.label, { label: s.label, status: 'RULED_OUT', prevStatus: null, since: state.date, reason: '', history: [] })
  }
  return [...map.values()]
}

export default function Summary({ state, engine, visit, onBack, onSaved, api = saveVisitRecord, relayApi = relay, priorVisits = [] }) {
  const unverified = unverifiedStatements(state)
  const confirmed = confirmedWithCare(state)
  const [input, setInput] = useState(() => ({
    treatment: '', medicines: '', nextDate: '', nextReason: '',
    care: Object.fromEntries(confirmed.map((d) => [d, true])),
  }))
  const [conds, setConds] = useState(() => initialConditions(state))
  const [guides, setGuides] = useState([])
  const priorGuides = useMemo(() => activeGuidelines(priorVisits, visit.date), [priorVisits, visit.date])
  const [priorActions, setPriorActions] = useState({})
  const condsOut = conds.map((c) => ({ label: c.label, status: c.status, since: c.since || visit.date, changed_at: c.prevStatus && c.prevStatus !== c.status ? visit.date : (c.changed_at || visit.date), reason: c.reason || '', history: c.prevStatus && c.prevStatus !== c.status ? [...(c.history || []), { from: c.prevStatus, to: c.status, at: visit.date, reason: c.reason || '' }] : (c.history || []) }))
  const condMissingReason = conds.some((c) => c.prevStatus && c.prevStatus !== c.status && !(c.reason || '').trim())
  const unapprovedGuides = guides.filter((g) => !g.approved).length
  const fullInput = { ...input, conditions: condsOut, carePlan: { guides, plainOf }, guidelineChanges: Object.entries(priorActions).filter(([, a]) => a === 'END').map(([id]) => ({ id, action: 'END', at: visit.date, reason: '의사가 종료' })) }
  void validGuide
  const [approver, setApprover] = useState('담당 의사')
  const [checked, setChecked] = useState(false)
  const [save, setSave] = useState({ status: 'idle' })
  const lines = state.transcript
  const nDoc = lines.filter((l) => l.extraction.used && l.extraction.speaker === 'doctor').length
  const nPat = lines.filter((l) => l.extraction.used && l.extraction.speaker === 'patient').length
  const latest = new Map()
  state.statements.forEach((s) => latest.set(s.label, s))
  const view = engine.view
  const history = (engine.history || []).filter((h, i, a) => i === 0 || JSON.stringify(h.cands) !== JSON.stringify(a[i - 1].cands))
  const record = useMemo(() => buildPatientRecord(state, fullInput, visit), [state, input, conds, guides, priorActions, visit]) // eslint-disable-line react-hooks/exhaustive-deps
  const recordKey = JSON.stringify(record)
  const savedKey = useRef(null)
  const dirty = save.status === 'saved' && savedKey.current !== recordKey
  const jargon = jargonIn(`${input.treatment}\n${input.medicines}\n${input.nextReason}`)
  const set = (k) => (e) => { setInput({ ...input, [k]: e.target.value }); setChecked(false) }
  const ch = useRef(null)
  useEffect(() => {
    ch.current = openShareChannel(() => {})
    return () => ch.current?.close()
  }, [])

  const approveAndSave = async () => {
    setSave({ status: 'saving' })
    try {
      const vmeta = { visit_no: visit.visit_no, date: visit.date, kind: visit.kind }
      const pr = await api(state.patient.id, visit.visit_id, { record_kind: 'PATIENT', visit: vmeta, content: record, approved_by: approver.trim() })
      const dr = await api(state.patient.id, visit.visit_id, { record_kind: 'DOCTOR', visit: vmeta, content: buildDoctorNote(state, fullInput, visit, view), approved_by: approver.trim() })
      savedKey.current = recordKey
      // 환자 앱에 알림(서버 중계). 저장은 됐는데 알림만 실패하면 그렇게 표시한다(환자 앱은 다음 열 때 저장본을 읽음).
      let notify = 'SENT'
      try {
        await relayApi.toPatient(state.patient.id, { visit_id: visit.visit_id, kind: 'RECORD_SAVED', payload: { version: pr.version } })
        await relayApi.toPatient(state.patient.id, { visit_id: visit.visit_id, kind: 'VISIT_RECORD', payload: { version: pr.version, sha256: pr.sha256 } }) // 실제 환자 앱: 받으면 승인 기록을 내려받아 저장
      } catch { notify = 'FAILED' }
      setSave({ status: 'saved', patient: pr, doctor: dr, notify })
      ch.current?.send({ type: 'RECORD_SAVED', patientId: state.patient.id })
      onSaved?.()
    } catch (e) {
      setSave({ status: 'error', error: e?.code || e?.message || 'SAVE_FAILED' })
    }
  }
  const openPatient = () => {
    ch.current?.send({ type: 'PATIENT', patientId: state.patient.id, name: state.patient.name })
    window.open('#/share', 'medmap-share', 'width=760,height=920')
  }

  return (
    <section className="cs-page cs-page--wide" aria-labelledby="cs-sum-title">
      <div className="cs-pagehead">
        <h1 id="cs-sum-title">진료 마무리, {state.patient.name} {state.patient.age}세</h1>
        <span className="muted num">{{ FIRST: '초진', RESULT: '결과 확인', REVISIT: '재진' }[visit.kind]} {visit.visit_no}회차 · {visit.date} · 발화 {lines.length}개(의사 {nDoc}, 환자 {nPat}, 화자 미확정 {lines.length - nDoc - nPat})</span>
      </div>
      {unverified.length > 0 && (
        <div className="cl-unverified" role="status">
          <b>말에서 뽑았지만 아직 확인하지 않은 판단 {unverified.length}건은 환자 기록에 넣지 않았습니다</b>
          <ul>{unverified.map((u) => <li key={u.label}>{u.label} {u.certainty_ko}: “{u.text}”</li>)}</ul>
          <button type="button" className="cs-btn" onClick={onBack}>진료 화면에서 확인하기</button>
        </div>
      )}
      <ol className="cl-steps" aria-label="진료 마무리 순서">
        <li data-done="true">① 환자용 기록 만들기</li>
        <li data-done={checked || save.status === 'saved' || undefined}>② 미리보기로 확인</li>
        <li data-done={save.status === 'saved' && !dirty ? 'true' : undefined}>③ 승인하고 환자 앱으로 보내기</li>
      </ol>
      <div className="cs-sumgrid">
        <div className="cs-summary">
          <section className="cs-summary__wide">
            <h2>질환 상태</h2>
            <ConditionEditor conditions={conds} onChange={(c) => { setConds(c); setChecked(false) }} />
            {condMissingReason && <p className="cs-error" role="alert">상태를 바꾼 질환은 변경 이유를 적어 주세요.</p>}
          </section>
          <section className="cs-summary__wide">
            <h2>진료 후 관리 지침</h2>
            <p className="muted">약·생활·재방문·응급 안내는 담당 의사가 입력하고 하나씩 승인한 것만 환자 앱으로 갑니다. 승인 안 된 지침 {unapprovedGuides}개.</p>
            <CarePlanEditor guides={guides} onChange={(g) => { setGuides(g); setChecked(false) }} ctx={{ visit, patientId: state.patient.id, related: conds.filter((c) => c.status !== 'RULED_OUT').map((c) => c.label) }} prior={priorGuides} priorActions={priorActions} onPriorAction={(id, a) => { setPriorActions({ ...priorActions, [id]: a }); setChecked(false) }} />
          </section>
          <section className="cs-summary__wide">
            <h2>환자에게 알려 줄 치료·약·다음 진료</h2>
            <div className="cl-form">
              <label className="cs-field"><span>치료 안내</span>
                <textarea value={input.treatment} onChange={set('treatment')} rows={3} placeholder="예: 폐 혈관의 혈전을 치료하는 약을 오늘부터 시작합니다." aria-label="치료 안내" />
              </label>
              <label className="cs-field"><span>드실 약(한 줄에 하나)</span>
                <textarea value={input.medicines} onChange={set('medicines')} rows={3} placeholder={'예: 피를 묽게 하는 약, 하루 2번\n흡입기는 지금처럼 하루 1번'} aria-label="드실 약" />
              </label>
              <div className="cl-next">
                <label className="cs-field"><span>다음 진료 날짜</span><input type="date" value={input.nextDate} onChange={set('nextDate')} aria-label="다음 진료 날짜" /></label>
                <label className="cs-field"><span>다음 진료 목적</span><input type="text" value={input.nextReason} onChange={set('nextReason')} placeholder="예: 약이 잘 맞는지, 가슴 통증이 나아졌는지 확인" aria-label="다음 진료 목적" /></label>
              </div>
              {jargon.length > 0 && (
                <div className="cl-jargon" role="status">
                  <b>환자가 어려워할 수 있는 말</b>
                  <ul>{jargon.map((j) => <li key={j.term}>{j.term} → {j.plain}</li>)}</ul>
                </div>
              )}
              {confirmed.length > 0 && confirmed.map((d) => (
                <label key={d} className="cs-check">
                  <input type="checkbox" checked={Boolean(input.care[d])} onChange={(e) => { setInput({ ...input, care: { ...input.care, [d]: e.target.checked } }); setChecked(false) }} />
                  <span><b>{d}</b> 주의 사항과 '바로 연락할 때'를 넣기 ({CARE_AFTER[d].source})</span>
                </label>
              ))}
            </div>
          </section>
          <details className="cs-summary__wide cl-internal">
            <summary>의사 내부 기록(환자에게 보내지 않음)</summary>
            <div className="cl-internal__grid">
              <section>
                <h3>증상과 병력</h3>
                <ul className="cs-lines">
                  {[...state.findings.values()].map((f) => (
                    <li key={f.id}><span>{f.status === 'ABSENT' ? `${f.label} 없음` : f.label}{f.baseline && f.status === 'PRESENT' ? ', 평소부터' : ''}{f.onset ? `, ${f.onset}` : ''}</span><span className="muted">{f.source === 'PREVISIT' ? '환자 앱' : '진료 대화'}</span></li>
                  ))}
                </ul>
              </section>
              <section>
                <h3>의사 판단</h3>
                <ul className="cs-lines">
                  {[...latest.values()].map((s) => {
                    const j = view?.judgments.find((x) => x.label === s.label)
                    return <li key={s.label}><span><strong>{s.label}</strong>, {s.certainty_ko}</span><span className="muted">{j ? j.statusKo : ''}</span></li>
                  })}
                </ul>
              </section>
              <section>
                <h3>MedMap 검토가 바뀐 과정</h3>
                <ul className="cs-lines">
                  {history.map((h, i) => <li key={i}><span>{h.cands.map(([l, t]) => `${l}: ${TIER_SHORT[t] || t}`).join(', ') || '새로 검토할 병 없음'}</span><span className="muted num">{mmss(h.t)}</span></li>)}
                </ul>
              </section>
              <section>
                <h3>검사</h3>
                <ul className="cs-lines">
                  {Object.entries(state.shares).map(([k, s]) => <li key={k}><span>{TESTS[k]?.label || k}</span><span className="muted">{DECISION_KO[s.status]}{s.by === 'AUTO' ? ' (시연 자동)' : ''}</span></li>)}
                  {Object.values(state.results).map((r) => <li key={r.key}><span>{r.testLabel}</span><strong>{r.label}</strong></li>)}
                </ul>
              </section>
              {(state.pinned || []).length > 0 && (
                <section>
                  <h3>기록에 연결한 발화</h3>
                  <ul className="cs-lines">{state.pinned.map((p) => <li key={p.segment_id}><span>“{p.text}”</span><span className="muted num">{mmss(p.t)}</span></li>)}</ul>
                </section>
              )}
            </div>
          </details>
        </div>
        <aside className="cs-sumgrid__patient" aria-label="환자 MedMap 화면 미리보기">
          <div className="cs-sumgrid__bar">
            <h2>환자 화면 미리보기</h2>
            <button type="button" className="cs-btn" onClick={() => window.print()}>인쇄</button>
          </div>
          <div className="cl-phone"><PatientMedMapFrame patientName={state.patient.name} draft={save.status === 'saved' && !dirty ? null : record} records={save.status === 'saved' && !dirty ? [record] : []} /></div>
          <div className="cl-approve">
            <label className="cs-check"><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} /><span>미리보기 내용을 확인했습니다</span></label>
            <label className="cs-field cl-approver"><span>승인한 의사</span><input type="text" value={approver} onChange={(e) => setApprover(e.target.value)} maxLength={40} aria-label="승인한 의사" /></label>
            <button type="button" className="cs-btn cs-btn--primary" disabled={!checked || !approver.trim() || condMissingReason || save.status === 'saving' || (save.status === 'saved' && !dirty)} onClick={approveAndSave}>
              {save.status === 'saved' && dirty ? '수정본 승인하고 다시 보내기' : '승인하고 환자 앱으로 보내기'}
            </button>
            {save.status === 'saving' && <p role="status">저장 중입니다.</p>}
            {save.status === 'saved' && (
              <p role="status" className="cl-saved">
                {save.patient.status === 'DUPLICATE' ? '같은 내용이 이미 저장돼 있어 새로 저장하지 않았습니다' : `환자 앱으로 보냈습니다(환자 MedMap 기록 ${save.patient.version}판)`}
                {save.notify === 'FAILED' ? '. 환자 앱 알림은 실패(저장은 됨, 앱을 열면 보임)' : ''}
                {dirty ? '. 이후 고친 내용은 아직 저장 전입니다' : ''}
                <button type="button" className="cs-btn cs-btn--quiet" onClick={openPatient}>환자 화면 열기</button>
              </p>
            )}
            {save.status === 'error' && <p className="cs-error" role="alert">저장하지 못했습니다({save.error}). 환자에게 전달되지 않았습니다.</p>}
          </div>
        </aside>
      </div>
      <div className="cs-actions"><button type="button" className="cs-btn" onClick={onBack}>진료 화면으로</button></div>
    </section>
  )
}
