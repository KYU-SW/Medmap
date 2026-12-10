// #/consult 실시간 진료 지원 의사 화면(연구용 시연). 진료 순서: 대기 목록 → 기록·방문 이력 → 진료(대화 창 | 임상 정보 | MedMap 진단 지원) → 마무리(환자 기록 승인·저장).
// 출처 구분: 대화·추출 = 시연 대본(시뮬레이션), MedMap 검토 = 연구 엔진 실제 출력(임상 검증 없음), 검사 설명 = 시연용 설명문, 방문 기록 = 시연 파일 저장소(서버).
import { useCallback, useEffect, useMemo, useState } from 'react'
import '../doctor/fonts/wanted-sans/WantedSansVariable.css'
import './consult.css'
import { linkApi, listVisits } from '../api/integrationClient.js'
import LinkPanel from './LinkPanel.jsx'
import { withAppPrevisit } from './previsitImport.js'
import { NextSteps, pickNextTest } from './Actions.jsx'
import { BestQuestion, DxBoard, KnownConditions } from './DecisionPanel.jsx'
import { AdherenceServer, PatientBand, PatientReports, PinnedList, PrevCompare, RiskSignals, TestsPanel, TreatmentLog, visitStatus, Vitals } from './Clinical.jsx'
import Messenger from './Messenger.jsx'
import PatientMedMapFrame from './PatientMedMap.jsx'
import { PatientChart, PatientList } from './PatientSelect.jsx'
import { visitIdOf } from './record.js'
import { FindingsGrid, IndependentReview } from './Review.jsx'
import ExplainPanel from './ExplainPanel.jsx'
import LearnedConsult from './LearnedConsult.jsx'
import { VISIT_SCENARIOS } from './scenario.js'
import { openShareChannel } from './shareChannel.js'
import Summary from './Summary.jsx'
import SymptomCourse from './SymptomCourse.jsx'
import { mmss } from './Transcript.jsx'
import { useConsult } from './useConsult.js'
import { ACTIVE_STATUSES, approvedStatement, CONDITION_STATUS_KO } from './conditions.js'

const SRC_KO = { idle: '대기', playing: '듣는 중', paused: '멈춤', stepping: '듣는 중', done: '대본 끝', needs_enroll: '환자 목소리 등록 필요', enrolling: '환자 목소리 등록 중 — 환자가 4초 말하기', error: '입력 오류' }
const ERR_KO = { VOICE_MODEL_MISSING: '목소리 모델 파일 없음(public/models/voice.onnx)', ENROLL_TOO_SHORT: '등록 음성이 너무 짧음', ENROLL_TIMEOUT: '등록 중 마이크 소리가 들어오지 않음', permission: '마이크 권한 거부', no_mic: '마이크 없음', unsupported: '이 브라우저는 마이크 입력 미지원', STT_FAILED: '받아쓰기 서버 응답 실패' }

function Block({ title, aside, children, id }) {
  return (
    <section className="dk" aria-labelledby={id}>
      <header className="dk-head"><h3 id={id}>{title}</h3>{aside}</header>
      {children}
    </section>
  )
}

function Workspace({ patient, scenario, visit, prevVisit, priorVisits, followup, onSummary, api }) {
  const [inputMode, setInputMode] = useState('SCRIPT')
  const { state, engine, control, srcState, share, decide, enterResult, pin, judge, ask, answer, sayPatient, verify, ack, order, delivery, resend, sourceKind, sourceError } = useConsult(patient, scenario, { api, visit, inputMode })
  const pc = inputMode === 'PC_TALK'
  const [preview, setPreview] = useState(null)
  const [chatOpen, setChatOpen] = useState(() => window.innerWidth >= 1100)
  const asked = [...state.findings.values()].filter((f) => f.source === 'CONVERSATION').map((f) => f.id)
  const live = srcState === 'playing' || srcState === 'stepping'
  const status = visitStatus(state)
  const nextTest = pickNextTest(engine.view, state) // 지난 방문 결과·의뢰가 있는 검사, 이미 확정·배제한 병만 가르는 검사는 다음 단계로 내지 않음
  const sendToPatient = (k) => {
    share(k)
    window.open('#/share', 'medmap-share', 'width=760,height=920')
  }
  return (
    <div className="ws">
      <PatientBand patient={patient} visit={visit} status={status} />
      <div className="cs-run" role="toolbar" aria-label="진료 진행">
        <div className="cs-run__src">
          <b>{SRC_KO[srcState] || srcState}</b>
          <span className="cs-run__clock num">진료 {mmss(state.clock)}</span>
          <span className="cs-run__honest">{pc ? '대화 = PC 마이크(팀원 화자 분리: 환자 목소리 샘플 비교, 1초 미만은 화자 미정)' : '대화 = 시연 대본'} · 판단 = 연구 엔진(임상 검증 전)</span>
          {pc && srcState === 'error' && sourceError && <span className="cs-run__honest" role="alert">{ERR_KO[sourceError] || sourceError}</span>}
        </div>
        <div className="cs-run__ctl">
          <span role="group" aria-label="대화 입력">
            <button type="button" className="cs-btn" aria-pressed={!pc} onClick={() => setInputMode('SCRIPT')} disabled={live}>시연 대본</button>
            <button type="button" className="cs-btn" aria-pressed={pc} onClick={() => setInputMode('PC_TALK')} disabled={live}>PC 마이크(실제 대화)</button>
          </span>
          {pc && <button type="button" className="cs-btn" onClick={control.enroll} disabled={live || srcState === 'enrolling'}>환자 목소리 등록</button>}
          <button type="button" className="cs-btn cs-btn--primary" onClick={control.play} disabled={srcState === 'playing' || srcState === 'done' || (pc && !['idle', 'paused'].includes(srcState))}>{pc ? '듣기 시작' : '자동 진행'}</button>
          <button type="button" className="cs-btn" onClick={control.pause} disabled={srcState !== 'playing'}>멈춤</button>
          {!pc && <button type="button" className="cs-btn" onClick={control.step} disabled={srcState === 'playing' || srcState === 'stepping' || srcState === 'done'}>다음 발화</button>}
          <button type="button" className="cs-btn cs-btn--quiet" onClick={control.reset}>처음부터</button>
        </div>
        <div className="cs-run__engine" data-status={engine.status}>
          {engine.status === 'running' ? '검토 중' : engine.status === 'ok' ? <span className="num">MedMap 검토 {engine.n}회</span> : engine.status === 'error' ? '엔진 연결 실패' : '검토 대기'}
          {engine.status === 'error' && <button type="button" className="cs-btn" onClick={control.retry}>다시 시도</button>}
          <button type="button" className="cs-btn" onClick={onSummary(state, engine)} disabled={!state.transcript.length && state.events.length <= 1}>진료 마무리</button>
        </div>
      </div>
      <div className="ws-body" data-chat={chatOpen ? 'open' : 'closed'}>
        <Messenger lines={state.transcript} partial={state.partial} pinned={state.pinned} onPin={pin} live={live} collapsed={!chatOpen} onToggle={() => setChatOpen((v) => !v)} />
        <section className="ws-col ws-col--clin" aria-label="환자 임상 정보">
          <div className="ws-colhead"><h2>환자 상태</h2></div>
          <div className="ws-cc">
            <div>
              <p className="ws-k">주호소</p>
              <p className="ws-cc__text">{scenario.chief_complaint}</p>
            </div>
            <div>
              <p className="ws-k">활력징후 <span className="num">{scenario.vitals?.at}</span></p>
              <Vitals vitals={scenario.vitals} />
            </div>
          </div>
          {prevVisit && (
            <Block id="b-prev" title="지난 방문과 비교" aside={<span className="muted num">{prevVisit.visit_no}회차 {prevVisit.date}</span>}>
              <PrevCompare prev={prevVisit} prevs={priorVisits} findings={state.findings} />
            </Block>
          )}
          {followup && (
            <Block id="b-treat" title="치료 기간 기록(환자 앱)" aside={<span className="muted">환자 자기보고 · {new Date(followup.received_at).toLocaleString('ko-KR')} 받음</span>}>
              <TreatmentLog bundle={followup.bundle} />
              <AdherenceServer patientId={patient.id} from={followup.bundle?.from} to={followup.bundle?.to} api={linkApi} />
            </Block>
          )}
          <Block id="b-course" title="증상 경과" aside={<span className="muted">환자 앱 기록 + 오늘 대화</span>}>
            <SymptomCourse timeline={patient.previsit?.timeline} findings={state.findings} transcript={state.transcript} today={scenario.as_of_date} compact />
          </Block>
          <Block id="b-tests" title="검사">
            <TestsPanel state={state} priorTests={patient.prior_tests} />
          </Block>
          <Block id="b-reports" title="환자 자기보고" aside={<span className="muted">검사 설명에서 환자가 고른 증상 상태 — 판단에 반영, 진단 아님</span>}>
            <PatientReports reports={state.reports} />
          </Block>
          <Block id="b-pinned" title="진료 기록에 연결한 발화">
            <PinnedList pinned={state.pinned} />
          </Block>
          {state.events.length > 1 && (
            <Block id="b-events" title="진행 기록">
              <ul className="cs-events" aria-label="진행 기록">{state.events.slice(1).map((e, i) => <li key={i}><time className="num">{mmss(e.t)}</time><span>{e.text}</span></li>)}</ul>
            </Block>
          )}
        </section>
        <section className="ws-col ws-col--mm" aria-label="MedMap 진단 지원">
          <div className="ws-colhead"><h2>MedMap 진단 지원</h2><span className="muted">연구 엔진, 임상 검증 전</span></div>
          <RiskSignals view={engine.view} vitals={scenario.vitals} />
          <BestQuestion view={engine.view} state={state} busy={false} /* V9: 자동 진행 중에도 질문 가능(다음 차례로 들어감) */ onAsk={ask} onAnswer={answer} onSay={sayPatient} nextTest={nextTest} mode={sourceKind === 'SIMULATED_SCRIPT' ? 'SCRIPT' : 'VOICE'} />
          <div className="cs-block">
            <div className="cs-block__head"><h3>진단 판단</h3><span className="muted">버튼 또는 말로 판단을 정합니다</span></div>
            <KnownConditions view={engine.view} />
            <DxBoard view={engine.view} state={state} history={engine.history} onJudge={judge} onVerify={verify} onAck={ack} />
            <LearnedConsult state={state} vitals={scenario.vitals} />
            {engine.status === 'error' && <p className="cs-error" role="alert">엔진에 연결하지 못했습니다({engine.error}). MedMap 검토를 표시하지 않습니다.</p>}
          </div>
          <NextSteps view={engine.view} state={state} suggested={state.suggestedAsk} asked={asked} onShare={sendToPatient} onPreview={setPreview} onResult={enterResult} onOrder={(k) => order(k)} delivery={delivery} onResend={resend} showQuestions={false} />
          <FindingsGrid view={engine.view} findings={state.findings} />
          <div className="cs-block" data-testid="consult-explain89">
            <div className="cs-block__head"><h3>증상 설명 조합</h3><span className="muted">가장 적은 질환으로 설명 · 동반 질환 검토(DDXPlus 질환 지식)</span></div>
            <ExplainPanel findings={[...state.findings.values()]} preferLabels={[...(patient.known_conditions || []).map((k) => k.label), ...(state.statements || []).filter((x) => x.certainty !== 'RULED_OUT').map((x) => x.label)]} />
          </div>
          <details className="cs-block mm-detail">
            <summary>MedMap 상세 검토(판단 변화·가설 비교)</summary>
            <IndependentReview view={engine.view} prevView={engine.prevView} engine={engine} />
          </details>
        </section>
      </div>
      {preview && (
        <div className="cs-dialog" role="dialog" aria-modal="true" aria-label="환자 화면 미리보기" onKeyDown={(e) => e.key === 'Escape' && setPreview(null)}>
          <div className="cs-dialog__body">
            <div className="cs-dialog__bar"><span>환자 MedMap 화면 미리보기, 아직 보내지 않음</span><button type="button" className="cs-btn" onClick={() => setPreview(null)} autoFocus>닫기</button></div>
            <PatientMedMapFrame patientName={patient.name} liveTest={{ key: preview, decided: state.shares[preview]?.status }} />
            <div className="cs-dialog__foot">
              {state.shares[preview] ? <span role="status">{{ SENDING: '보내는 중', QUEUED: '서버 저장 완료, 환자 앱 수신 대기', DELIVERED: '환자 앱 전달됨, 수신 확인 대기', ACKED: '환자 앱 수신 확인', RETRY_WAIT: '연결이 끊겨 재전송 대기(자동으로 다시 보냄)', FAILED: '전송 실패' }[delivery[preview]?.status] || '보냄'}</span> : <span>확인했으면 환자 앱으로 보내세요. 환자가 앱에서 증상을 체크하고 검사 여부를 고릅니다.</span>}
              {delivery[preview]?.status === 'FAILED'
                ? <button type="button" className="cs-btn cs-btn--primary" onClick={() => resend(preview)}>다시 보내기</button>
                : <button type="button" className="cs-btn cs-btn--primary" disabled={Boolean(state.shares[preview])} onClick={() => { sendToPatient(preview); setPreview(null) }}>환자 앱으로 보내기</button>}
            </div>
          </div>
        </div>
      )}
      {state.ended && (
        <div className="cs-ended" role="status">진료 대화가 끝났습니다 <button type="button" className="cs-btn cs-btn--primary" onClick={onSummary(state, engine)}>진료 마무리</button></div>
      )}
    </div>
  )
}

// 다음 방문 준비: 저장된 지난 방문들(서버)에서 확정 병 → 기존 질환, 결과 있는 검사 → 엔진 입력(원래 날짜),
// 바로 앞 방문의 결과 대기 검사 → 오늘 '결과 대기', 확정 전 판단 → 이어 보기. 사전 입력은 그 뒤 환자 앱 기록만.
export { ACTIVE_STATUSES, approvedStatement, CONDITION_STATUS_KO } from './conditions.js'
// 다음 방문 준비: 저장된 지난 방문들(서버)에서
// - 질환: 마지막으로 기록된 질환 상태 기준. 현재 치료 중·만성·재발만 기존 질환, 회복·치료 완료·과거력은 과거력. 상태 기록이 없으면 '승인된 확정'만 현재 질환.
// - 확인 대기(승인 안 된 말 추출)는 기존 질환으로 넘기지 않고 내부 기록(prior_unverified)으로만.
// - 검사 결과: 저장된 시각 그대로(결과 도착 > 의료진 확인 > 시스템 기록). 시각이 없으면 엔진에 넣지 않고 '시각 미상'으로 표시.
export function followupPatient(patient, priorVisits, scenario) {
  const notes = priorVisits.map((v) => ({ v, n: v.doctor?.content })).filter((x) => x.n)
  const last = notes[notes.length - 1]
  const condMap = new Map()
  for (const { v, n } of notes) {
    for (const s of n.statements || []) if (s.certainty === 'CONFIRMED' && approvedStatement(s) && !condMap.has(s.label)) condMap.set(s.label, { label: s.label, status: 'ACTIVE_TREATMENT', since: v.date, changed_at: v.date, reason: `${v.date} 진료에서 확정`, history: [] })
    for (const c of n.conditions || []) condMap.set(c.label, { ...c })
  }
  const known = [...patient.known_conditions.filter((k) => !condMap.has(k.label) || ACTIVE_STATUSES.has(condMap.get(k.label).status))]
  for (const c of condMap.values()) if (ACTIVE_STATUSES.has(c.status) && !known.some((k) => k.label === c.label)) known.push({ label: c.label, since: c.since, note: `${CONDITION_STATUS_KO[c.status]}, ${c.reason || ''}`.trim() })
  const pastConds = [...condMap.values()].filter((c) => !ACTIVE_STATUSES.has(c.status) && c.status !== 'PENDING' && c.status !== 'RULED_OUT').map((c) => `${c.label}(${CONDITION_STATUS_KO[c.status]} ${c.changed_at || ''})`.trim())
  const unverified = notes.flatMap(({ v, n }) => (n.statements || []).filter((s) => !approvedStatement(s)).map((s) => ({ ...s, date: v.date })))
  const timeOf = (t) => t.times?.result_at || t.times?.reviewed_at || t.times?.recorded_at || null
  const results = notes.flatMap(({ v, n }) => n.tests.filter((t) => t.result).map((t) => ({
    key: t.key, value: t.result.value, label: t.result.label, at: timeOf(t), time_source: t.times?.result_at ? (t.times.time_source || 'RECORDED') : t.times?.recorded_at ? 'SYSTEM_RECORD' : null,
    date: v.date, visit_no: v.visit_no, testLabel: t.label,
  })))
  const pending = last ? last.n.tests.filter((t) => t.status === 'PENDING' || t.status === 'CONSENTED').map((t) => ({ key: t.key, status: t.status })) : []
  const confirmedNames = new Set(known.map((k) => k.label))
  const priorStatements = scenario.visit_kind === 'RESULT' && last ? last.n.statements.filter((s) => s.certainty !== 'CONFIRMED' && s.certainty !== 'RULED_OUT' && !confirmedNames.has(s.label)) : []
  return {
    ...patient,
    known_conditions: known,
    history: [...patient.history, ...pastConds],
    conditions: [...condMap.values()],
    prior_unverified: unverified,
    prior_results: results,
    prior_pending: pending,
    prior_statements: priorStatements,
    prior_tests: [...results.map((t) => ({ date: t.date, label: t.testLabel, value: t.label, note: `${t.visit_no}회차 진료${t.at ? '' : ', 결과 시각 미상(엔진 미입력)'}` })), ...(patient.prior_tests || [])],
    previsit: patient.previsit_from_app || { source: '환자 앱 사전 입력(합성)', received_at: '진료 30분 전', timeline: scenario.previsit_timeline || [] },
    last_visit: last ? `${last.v.date} ${last.v.visit_no}회차 진료` : patient.last_visit,
  }
}

// 방문 유형별 시작 가능 조건(저장된 기록 기준)
export function visitOptions(visits) {
  const notes = visits.map((v) => v.doctor?.content).filter(Boolean)
  const last = notes[notes.length - 1]
  return {
    FIRST_SAME_DAY: true,
    FIRST_ORDER: true,
    RESULT: Boolean(last && last.tests.some((t) => t.status === 'PENDING' || t.status === 'CONSENTED')),
    REVISIT: notes.length > 0, // 확정 진단이 없어도 재진 가능
    lastDate: visits.length ? visits[visits.length - 1].date : null,
  }
}

export default function ConsultApp({ api, visitsApi = listVisits }) {
  const [stage, setStage] = useState('select')
  const [patient, setPatient] = useState(null)
  const [run, setRun] = useState(null) // { scenario, patient, visit, prevVisit }
  const [summary, setSummary] = useState(null)
  const [visits, setVisits] = useState({ status: 'idle', list: [] })
  const [appPv, setAppPv] = useState(null) // 환자 앱에서 받은 진료 전 기록(의사가 '이 기록으로 진료 준비'를 누른 것)
  const chartPatient = useMemo(() => (patient && appPv ? withAppPrevisit(patient, appPv) : patient), [patient, appPv])

  const loadVisits = useCallback(async (p) => {
    setVisits({ status: 'loading', list: [] })
    try {
      const r = await visitsApi(p.id)
      setVisits({ status: 'ok', list: r.visits || [] })
    } catch (e) {
      setVisits({ status: 'error', list: [], error: e?.code || e?.message || 'LOAD_FAILED' })
    }
  }, [visitsApi])

  useEffect(() => {
    if (!patient) return undefined
    localStorage.setItem('medmap.sharePid', patient.id)
    localStorage.setItem('medmap.shareName', patient.name)
    const ch = openShareChannel(() => {})
    ch.send({ type: 'PATIENT', patientId: patient.id, name: patient.name })
    ch.close()
    return undefined
  }, [patient])

  const options = useMemo(() => visitOptions(visits.list), [visits])

  // date: 의사가 정한 방문 날짜(비우면 시연 기본값). 방문 간격은 고정이 아니다.
  const start = (type, date) => {
    const base = VISIT_SCENARIOS[type]
    // 방문 날짜를 바꾸면 시연용(합성) 증상 기록 날짜도 같은 간격만큼 옮긴다(미래 날짜 기록이 보이지 않게). 환자 앱에서 받은 기록은 옮기지 않는다.
    const shift = date && date !== base.as_of_date ? Math.round((new Date(`${date}T00:00:00`) - new Date(`${base.as_of_date}T00:00:00`)) / 86_400_000) : 0
    const moveDate = (d) => { const x = new Date(`${d}T00:00:00`); x.setDate(x.getDate() + shift); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}` }
    const moveTl = (tl) => (tl || []).map((e) => ({ ...e, date: moveDate(e.date) }))
    const scenario = shift ? { ...base, as_of_date: date, previsit_timeline: moveTl(base.previsit_timeline) } : base
    const visit_id = visitIdOf(scenario.as_of_date, scenario.id)
    const existing = visits.list.find((v) => v.visit_id === visit_id)
    const prior = visits.list.filter((v) => v.visit_id !== visit_id && v.date <= scenario.as_of_date)
    const visit = { visit_id, visit_no: existing ? existing.visit_no : visits.list.length + 1, date: scenario.as_of_date, kind: scenario.visit_kind }
    const prevVisit = scenario.visit_kind === 'FIRST' ? null : prior[prior.length - 1] || null
    const firstPatient = shift && !chartPatient.previsit?.from_app && chartPatient.previsit ? { ...chartPatient, previsit: { ...chartPatient.previsit, timeline: moveTl(chartPatient.previsit.timeline) } } : chartPatient
    const p = scenario.visit_kind === 'FIRST' ? firstPatient : followupPatient(chartPatient, prior, scenario)
    linkApi.setVisit(patient.id, visit_id).catch(() => null) // 환자 앱 응답이 이 방문으로 묶이게(실패해도 진료는 진행)
    setRun({ scenario, patient: p, visit, prevVisit, priorVisits: scenario.visit_kind === 'FIRST' ? [] : prior, followup: null })
    if (scenario.visit_kind !== 'FIRST') linkApi.followup(patient.id).then((r) => r.latest && setRun((x) => (x && x.visit.visit_id === visit_id ? { ...x, followup: r.latest } : x))).catch(() => null)
    setStage('consult')
  }

  return (
    <div className="consult">
      <header className="cs-top">
        <div className="cs-brand">MedMap <small>진료 지원, 연구용 시연</small></div>
        {stage !== 'select' && <button type="button" className="cs-btn cs-btn--quiet cs-top__back" onClick={() => { setStage('select'); setRun(null); setPatient(null) }}>진료 대기 목록</button>}
      </header>
      <main className={stage === 'consult' ? 'cs-wrap cs-wrap--full' : 'cs-wrap'}>
        {stage === 'select' && <PatientList onSelect={(p) => { setPatient(p); setAppPv(null); setStage('chart'); loadVisits(p) }} />}
        {stage === 'chart' && patient && <PatientChart patient={chartPatient} visits={visits} options={options} onBack={() => setStage('select')} onStart={start} onVisitsChanged={() => loadVisits(patient)} top={<LinkPanel patient={patient} usedHandoffId={appPv?.handoff_id} onUsePrevisit={setAppPv} />} />}
        <div hidden={stage !== 'consult'}>
          {run && (stage === 'consult' || stage === 'summary') && (
            <Workspace key={run.visit.visit_id} patient={run.patient} scenario={run.scenario} visit={run.visit} prevVisit={run.prevVisit} priorVisits={run.priorVisits} followup={run.followup} api={api} onSummary={(st, en) => () => { setSummary({ state: st, engine: en }); setStage('summary') }} />
          )}
        </div>
        {stage === 'summary' && summary && run && <Summary state={summary.state} engine={summary.engine} visit={run.visit} priorVisits={run.priorVisits || []} onBack={() => setStage('consult')} onSaved={() => loadVisits(patient)} />}
      </main>
    </div>
  )
}
