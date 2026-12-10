// 환자에게 보여 주는 면: ① 검사 설명·결정 ② 진료 결과 요약. 의사가 보낸 것만 보인다(일반 환자 화면의 진단 후보 비공개 원칙 유지).
// 쉬운 말, 확률 없음. 진단 내용은 의사가 한 말을 그대로 옮긴다(MedMap 판정을 환자에게 진단처럼 보이지 않음).
import { useCallback, useEffect, useRef, useState } from 'react'
import { patientAppRecords, relay } from '../api/integrationClient.js'
import PatientMedMapFrame from './PatientMedMap.jsx'
import '../doctor/fonts/wanted-sans/WantedSansVariable.css'
import './consult.css'
import { DISEASE_PATIENT, TESTS } from './catalog.js'
import { openShareChannel } from './shareChannel.js'

const SYM_STATES = [['NOW', '요즘 있음'], ['BASELINE', '평소에도 있던 증상'], ['NO', '없음']]
const SEND_KO = { SENDING: '보내는 중입니다', SENT: '의사에게 전달됐습니다', FAILED: '전달하지 못했습니다. 다시 보내 주세요' }

export function PatientShareCard({ testKey, onDecide, decided, onSendSymptoms, symptomSend, decideSend }) {
  const t = TESTS[testKey]
  const p = t?.patient
  const [ticked, setTicked] = useState({})
  // 89회차: 증상마다 '요즘 있음 / 평소에도 있던 증상 / 없음' 중 하나(다시 누르면 해제). 의사 화면이 판단 엔진에 반영한다.
  const tickedItems = Object.entries(ticked).filter(([, v]) => v).map(([k, v]) => { const [disease, symptom] = k.split(':'); return { disease, symptom, state: v, answer: v === 'NO' ? 'NO' : 'YES', ...(v === 'BASELINE' ? { onset: 'BASELINE' } : {}) } })
  if (!p) return null
  return (
    <article className="cs-share" aria-labelledby="cs-share-title">
      <header>
        <p className="cs-share__from">담당 의사가 보낸 검사 설명</p>
        <h2 id="cs-share-title">{p.title}</h2>
      </header>
      <section><h3>왜 이 검사를 하나요?</h3><p>{p.why}</p></section>
      <section><h3>어떻게 하나요?</h3><p>{p.what}</p></section>
      <section>
        <h3>이 검사로 구별하려는 병</h3>
        <p className="cs-share__note">아직 어느 병인지 정해지지 않았습니다. 아래 증상마다 요즘 있는지, 원래부터 있던 증상인지, 없는지 골라서 의사에게 보내 주세요. 의사가 검사를 정할 때 참고합니다. 고른다고 병이 정해지지는 않습니다.</p>
        <div className="cs-share__diseases">
          {t.distinguishes.map((d) => {
            const info = DISEASE_PATIENT[d]
            if (!info) return null
            return (
              <div key={d} className="cs-share__disease">
                <h4>{d}</h4>
                <p>{info.plain}</p>
                <ul>
                  {info.symptoms.map((s) => (
                    <li key={s} className="cs-share__sym">
                      <span>{s}</span>
                      <span className="cs-share__seg" role="group" aria-label={`${s} 상태`}>
                        {SYM_STATES.map(([v, ko]) => (
                          <button key={v} type="button" aria-pressed={ticked[`${d}:${s}`] === v}
                            onClick={() => setTicked((cur) => ({ ...cur, [`${d}:${s}`]: cur[`${d}:${s}`] === v ? undefined : v }))}>{ko}</button>))}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )
          })}
        </div>
      </section>
      {onSendSymptoms && (
        <div className="cs-share__symsend">
          <button type="button" className="cs-btn" disabled={!tickedItems.length || symptomSend === 'SENDING'} onClick={() => onSendSymptoms(tickedItems)}>고른 증상 의사에게 보내기({tickedItems.length})</button>
          {symptomSend && <span role="status" data-state={symptomSend}>{SEND_KO[symptomSend]}</span>}
        </div>
      )}
      <section className="cs-share__two">
        <div><h3>알 수 있는 것</h3><ul>{p.can.map((x) => <li key={x}>{x}</li>)}</ul></div>
        <div><h3>알 수 없는 것</h3><ul>{p.cannot.map((x) => <li key={x}>{x}</li>)}</ul></div>
      </section>
      <section className="cs-share__two">
        <div><h3>부작용</h3><ul>{p.sideEffects.map((x) => <li key={x}>{x}</li>)}</ul></div>
        <div><h3>해당하면 미리 말씀해 주세요</h3><ul>{p.tellUs.map((x) => <li key={x}>{x}</li>)}</ul></div>
      </section>
      {onDecide && (
        <div className="cs-share__decide" role="group" aria-label="검사 결정">
          <p className="cs-share__ask">검사를 받을지 정해 주세요. 궁금한 점은 담당 의사가 설명합니다.</p>
          <button type="button" className="cs-btn cs-btn--primary" onClick={() => onDecide('ACCEPT')} aria-pressed={decided === 'ACCEPT'}>검사 받겠습니다</button>
          <button type="button" className="cs-btn" onClick={() => onDecide('MORE')} aria-pressed={decided === 'MORE'}>설명을 더 듣고 싶어요</button>
          <button type="button" className="cs-btn" onClick={() => onDecide('DECLINE')} aria-pressed={decided === 'DECLINE'}>받지 않겠습니다</button>
          {decideSend && <span role="status" className="cs-share__sendst" data-state={decideSend}>{SEND_KO[decideSend]}</span>}
        </div>
      )}
    </article>
  )
}

// 진료 결과 요약(환자용). summary = { date, name, symptoms[], doctorSaid[], tests[], plan }
export function PatientVisitSummary({ summary, onPrint }) {
  if (!summary) return null
  return (
    <article className="cs-share cs-visit" aria-labelledby="cs-visit-title">
      <header>
        <p className="cs-share__from">{summary.date} 진료 결과</p>
        <h2 id="cs-visit-title">{summary.name} 님, 오늘 진료 요약입니다</h2>
      </header>
      <section>
        <h3>말씀하신 증상</h3>
        <ul>{summary.symptoms.map((x) => <li key={x}>{x}</li>)}</ul>
      </section>
      <section>
        <h3>의사 설명</h3>
        {summary.doctorSaid.length ? <ul>{summary.doctorSaid.map((x) => <li key={x}>{x}</li>)}</ul> : <p>의사 설명이 아직 기록되지 않았습니다.</p>}
      </section>
      <section>
        <h3>받은 검사와 결과</h3>
        {summary.tests.length ? <ul>{summary.tests.map((x) => <li key={x}>{x}</li>)}</ul> : <p>오늘 받은 검사가 없습니다.</p>}
      </section>
      <section>
        <h3>앞으로 할 일</h3>
        {summary.plan ? <p className="cs-visit__plan">{summary.plan}</p> : <p>담당 의사가 알려 드린 대로 따라 주세요.</p>}
      </section>
      {(summary.care || []).map((c) => (
        <section key={c.disease} className="cs-visit__care">
          <h3>{c.disease}: 집에서 지킬 것</h3>
          <ul>{c.doList.map((x) => <li key={x}>{x}</li>)}</ul>
          <h3>약을 먹는 동안</h3>
          <ul>{c.whileOnMeds.map((x) => <li key={x}>{x}</li>)}</ul>
          <div className="cs-visit__call">
            <h3>이럴 때는 바로 병원에 연락하세요</h3>
            <ul>{c.callNow.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
          <p className="cs-visit__src">{c.source}를 바탕으로 정리했습니다.</p>
        </section>
      ))}
      <section className="cs-visit__note">
        <p>{summary.care?.length ? '이 요약은 오늘 진료 내용을 정리한 것입니다. 궁금한 점은 담당 의사에게 물어보세요.' : '증상이 갑자기 심해지거나 숨이 많이 차면 바로 병원에 연락하세요. 이 요약은 오늘 진료 내용을 정리한 것이며, 자세한 설명은 담당 의사에게 들으세요.'}</p>
      </section>
      {onPrint && <div className="cs-share__decide"><button type="button" className="cs-btn cs-btn--primary" onClick={onPrint}>인쇄하기</button></div>}
    </article>
  )
}

// #/share: 환자 MedMap 화면(연구용 시연). 의사와 환자가 연결된 환경을 가정한다.
// - 진료 중 의사가 보낸 검사 설명: 같은 PC 의 창끼리 BroadcastChannel(서버 전송 없음).
// - 진료 기록: 서버 환자 경로(/v1/integration/patient-app/{id}/records)에서 의사가 승인·저장한 환자 공개 기록만 읽는다.
//   의사가 저장하면 RECORD_SAVED 신호로 다시 읽는다. 환자 식별 = 의사 화면이 마지막으로 연 합성 환자(시연 한정).
export default function ShareApp({ api = patientAppRecords, relayApi = relay }) {
  const [test, setTest] = useState(null)
  const [msg, setMsg] = useState(null) // 지금 보고 있는 검사 설명 메시지 {id, visit_id}
  const [summary, setSummary] = useState(null)
  const [decided, setDecided] = useState(null)
  const [decideSend, setDecideSend] = useState(null)
  const [symptomSend, setSymptomSend] = useState(null)
  const [pid, setPid] = useState(() => localStorage.getItem('medmap.sharePid'))
  const [name, setName] = useState(() => localStorage.getItem('medmap.shareName'))
  const [records, setRecords] = useState([])
  const [load, setLoad] = useState({ loading: false, error: null })
  const after = useRef(0)
  const ch = useRef(null)
  const refresh = useCallback(async (id) => {
    if (!id) return
    setLoad({ loading: true, error: null })
    try {
      const r = await api(id)
      setRecords((r.records || []).map((v) => v.patient?.content).filter(Boolean))
      setLoad({ loading: false, error: null })
    } catch (e) {
      setLoad({ loading: false, error: e?.code || e?.message || 'LOAD_FAILED' })
    }
  }, [api])
  useEffect(() => {
    ch.current = openShareChannel((m) => {
      if (m.type === 'SUMMARY' && m.summary) {
        setSummary(m.summary)
        setTest(null)
      }
      if (m.type === 'PATIENT' && m.patientId && m.patientId !== pid) {
        after.current = 0
        setPid(m.patientId)
        setName(m.name || null)
        setTest(null)
      }
      if (m.type === 'RECORD_SAVED' && m.patientId) refresh(m.patientId)
    })
    return () => ch.current?.close()
  }, [refresh, pid])
  useEffect(() => { refresh(pid) }, [pid, refresh])
  // 서버 중계에서 이 환자 메시지만 가져옴(가져가면 의사 화면에 '환자 앱 수신 확인')
  useEffect(() => {
    if (!pid) return undefined
    let stop = false
    let timer
    const tick = async () => {
      try {
        const r = await relayApi.fetchForPatient(pid, after.current)
        for (const m of r.messages || []) {
          after.current = Math.max(after.current, m.id)
          if (m.patient_id !== pid) continue
          if (m.kind === 'TEST_EXPLAIN' && TESTS[m.payload?.test]) {
            setTest(m.payload.test)
            setMsg({ id: m.id, visit_id: m.visit_id })
            setSummary(null)
            setDecided(null)
            setDecideSend(null)
            setSymptomSend(null)
          }
          if (m.kind === 'RECORD_SAVED') {
            setTest(null)
            refresh(pid)
          }
        }
        // V9: 화면에 반영한 뒤 수신 확인 → 의사 화면 '환자 앱 수신 확인'(가져가기만 한 것은 '환자 앱 전달')
        const ids = (r.messages || []).filter((m) => m.patient_id === pid && m.state !== 'ACKED').map((m) => m.id)
        if (ids.length && relayApi.ackPatientDemo) await relayApi.ackPatientDemo(pid, ids)
      } catch { /* 다음 확인 때 다시 */ }
      if (!stop) timer = setTimeout(tick, 1000)
    }
    tick()
    return () => { stop = true; clearTimeout(timer) }
  }, [pid, relayApi, refresh])
  const reply = async (kind, payload, setSt) => {
    setSt('SENDING')
    try {
      await relayApi.toDoctor(pid, { visit_id: msg.visit_id, kind, reply_to: msg.id, payload })
      setSt('SENT')
    } catch {
      setSt('FAILED')
    }
  }
  const decide = (d) => {
    setDecided(d)
    if (msg) reply('DECISION', { test, decision: d }, setDecideSend)
    else ch.current?.send({ type: 'DECISION', test, decision: d })
  }
  const sendSymptoms = (items) => msg && reply('SYMPTOM_CHECK', { test, items }, setSymptomSend)
  return (
    <main className="consult">
      <div className="cs-share-page">
        {summary ? <PatientVisitSummary summary={summary} onPrint={() => window.print()} /> : (
          <PatientMedMapFrame patientName={name} records={records} liveTest={test ? { key: test, decided, onDecide: decide, onSendSymptoms: msg ? sendSymptoms : null, symptomSend, decideSend } : null} loading={load.loading} error={load.error} />
        )}
      </div>
    </main>
  )
}
