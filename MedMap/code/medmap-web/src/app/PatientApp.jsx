// 환자 앱 웹판(#/app, 88회차). 팀원 휴대폰 앱(Capacitor)의 화면 구성·디자인 패턴(이번 주 달력 띠·카드·아래 탭 4개·떠 있는 기록 버튼·증상 상태 칩)을
// 따라 우리 웹에서 새로 구현했다. 흐름: 몸 상태 기록(말·글 → 증상 매퍼 → 환자 확인) → 병원 연결(1회용 코드) → 진료 전 기록 보내기(MM2, 서버 재검사)
// → 의사가 보낸 검사 설명에 응답 → 의사가 승인한 진료 기록 받기. 기록은 이 브라우저에만 저장되고, 서버로는 환자가 보낸 것만 간다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { evidenceShortLabel } from '../terminology/labels.js'
import { PatientRecordView } from '../consult/PatientRecord.jsx'
import { PatientShareCard } from '../consult/ShareView.jsx'
import friendSymptoms from '../consult/friendSymptoms.json'
import StreamingVoiceInput from '../components/StreamingVoiceInput.jsx'
import { appApi } from './appApi.js'
import { buildHandoff, summaryText } from './handoff.js'
import { dayKey, dayStatus, load, recordDay, save } from './store.js'
import { buildFollowup, dayPlan, markKey } from './care.js'
import { dangerCues, dangerInSymptoms } from './danger.js'
import { previsitSummary, summaryPlainText } from './summary.js'
import '../consult/consult.css'
import './app.css'

const WEEK = ['일', '월', '화', '수', '목', '금', '토']
// 상태 칩 = 친구 앱과 같은 말. MM2 로는 status(+trend)로 보낸다.
export const STATES = [
  { key: 'new', ko: '새로 생김', status: 'present' },
  { key: 'worse', ko: '심해짐', status: 'present', trend: 'worsening' },
  { key: 'better', ko: '좋아짐', status: 'present', trend: 'improving' },
  { key: 'same', ko: '비슷해요', status: 'present', trend: 'unchanged' },
  { key: 'gone', ko: '없어요', status: 'absent' },
  { key: 'unsure', ko: '잘 모르겠음', status: 'uncertain' },
]
const stateOf = (s) => STATES.find((x) => x.status === s.status && (x.trend ?? null) === (s.trend ?? null)) ?? STATES[0]
const QUICK = ['기침', '발열', '호흡곤란', '흉통', '가래', '두통', '복통', '어지러움', '피로', '부종', '두근거림', '오한']
const fmtDay = (d) => `${d.getMonth() + 1}월 ${d.getDate()}일 ${WEEK[d.getDay()]}요일`
const startOfWeek = (d) => { const x = new Date(d); x.setHours(0, 0, 0, 0); x.setDate(x.getDate() - x.getDay()); return x }
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }

function Icon({ name }) {
  const p = {
    week: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 14h2M12 14h2M16 14h2M8 17h2',
    list: 'M5 4h14v16H5zM8 8h8M8 12h8M8 16h5',
    care: 'M7 3v6a4 4 0 0 0 8 0V3M11 13v3a4 4 0 0 0 8 0v-2M19 12a2 2 0 1 0 0-.01',
    more: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12h.01M12 12h.01M16 12h.01',
    mic: 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3',
    kit: 'M4 8h16v12H4zM9 8V5h6v3M12 11v6M9 14h6',
  }[name]
  return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={p} /></svg>
}

export function SymptomChip({ s }) {
  const st = stateOf(s)
  return <span className="pa-chip" data-state={st.key}><b>{s.name}</b> <em>{st.ko}</em></span>
}

// 몸 상태 기록: 말·글 → 제품 증상 매퍼(/v1/intake/extract, 규칙 사전·결정적) → 환자가 증상마다 상태를 확인·수정 → 저장.
export function RecordSheet({ api, onSave, onClose, voice = true }) {
  const [text, setText] = useState('')
  const [items, setItems] = useState([])
  const [pending, setPending] = useState(false)
  const [err, setErr] = useState(null)
  const [q, setQ] = useState('')
  const add = (name, st = STATES[0], src = '') => setItems((xs) => (xs.some((x) => x.name === name) ? xs : [...xs, { name, ...st, source_text: src }]))
  const analyze = async (t = text) => {
    if (!t.trim()) return
    setPending(true); setErr(null)
    try {
      const r = await api.extract(t)
      for (const c of r.candidates || []) {
        add(evidenceShortLabel(c.evidence_id) || c.matched_text, c.status === 'NEGATIVE' ? STATES[4] : STATES[0], c.matched_text)
      }
      if (!(r.candidates || []).length) setErr('알아들은 증상이 없어요. 아래에서 골라 주세요.')
    } catch { setErr('지금은 문장을 해석하지 못했어요. 아래에서 증상을 골라 주세요.') } finally { setPending(false) }
  }
  const pool = (q ? friendSymptoms.names.filter((n) => n.includes(q)) : QUICK).filter((n) => !items.some((x) => x.name === n)).slice(0, 18)
  return (
    <div className="pa-sheet" role="dialog" aria-modal="true" aria-label="몸 상태 기록">
      <header className="pa-sheet__head"><button type="button" className="pa-back" onClick={onClose} aria-label="닫기">‹</button><h2>몸 상태 기록</h2></header>
      <label className="pa-field"><span>지금 몸 상태를 말하거나 적어 주세요</span>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} placeholder="예: 어제부터 기침이 심해지고 열이 나요" data-testid="pa-text" /></label>
      <div className="pa-row">
        {voice && <StreamingVoiceInput onTranscript={(t) => { const v = `${text} ${t}`.trim(); setText(v); analyze(v) }} disabled={pending} />}
        <button type="button" className="pa-btn pa-btn--ghost" onClick={() => analyze()} disabled={pending || !text.trim()} data-testid="pa-analyze">{pending ? '확인하는 중…' : '증상 찾기'}</button>
      </div>
      {err && <p className="pa-note" role="status">{err}</p>}
      {(() => {
        const d = [...new Set([...dangerCues(text), ...dangerInSymptoms(items).map((s) => s.name)])]
        return d.length > 0 && (
          <div className="pa-danger" role="alert" data-testid="pa-danger">
            <b>위험할 수 있는 증상이에요: {d.join(', ')}</b>
            <p>갑자기 심해지거나, 숨이 많이 차거나, 의식이 흐려지면 진료를 기다리지 말고 바로 119 또는 응급실로 가세요. 진료 때는 꼭 먼저 말씀해 주세요.</p>
            {d.filter((name) => !items.some((x) => x.name === name)).length > 0 && (   // 말에서 위험 증상처럼 들렸지만 증상 목록에 없으면 바로 추가할 수 있게
              <div className="pa-row">{d.filter((name) => !items.some((x) => x.name === name)).map((name) => (
                <button key={name} type="button" className="pa-btn pa-btn--ghost" onClick={() => add(name)} data-testid="pa-danger-add">+ {name} 기록에 넣기</button>))}</div>)}
          </div>)
      })()}
      <ul className="pa-items" data-testid="pa-items">
        {items.map((it) => (
          <li key={it.name} className="pa-item">
            <div className="pa-item__top"><b>{it.name}</b>{it.source_text && <span className="pa-quote">“{it.source_text}”</span>}
              <button type="button" className="pa-x" aria-label={`${it.name} 빼기`} onClick={() => setItems((xs) => xs.filter((x) => x.name !== it.name))}>×</button></div>
            <div className="pa-seg" role="group" aria-label={`${it.name} 상태`}>
              {STATES.map((st) => (
                <button key={st.key} type="button" aria-pressed={stateOf(it).key === st.key}
                  onClick={() => setItems((xs) => xs.map((x) => (x.name === it.name ? { ...x, status: st.status, trend: st.trend } : x)))}>{st.ko}</button>))}
            </div>
          </li>))}
      </ul>
      <div className="pa-pick">
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="증상 찾기(예: 가슴)" aria-label="증상 찾기" />
        <div className="pa-pick__list">{pool.map((n) => <button key={n} type="button" className="pa-chip pa-chip--add" onClick={() => add(n)}>+ {n}</button>)}</div>
      </div>
      <button type="button" className="pa-btn pa-btn--primary pa-btn--block" disabled={!items.length}
        onClick={() => onSave({ id: globalThis.crypto.randomUUID(), recordedAt: new Date().toISOString(), text,
          symptoms: items.map(({ name, status, trend, source_text }) => ({ name, status, ...(trend ? { trend } : {}), source_text: source_text || '' })) })}
        data-testid="pa-save">기록 저장</button>
    </div>
  )
}

function TodayCare({ state, setState, day }) {
  const plan = dayPlan(state.visits || [], day)
  if (!plan.tasks.length && !plan.revisit.length && !plan.emergency.length && !plan.conditional.length) return null
  const mark = (k, v) => setState((s) => ({ ...s, marks: { ...(s.marks || {}), [k]: s.marks?.[k] === v ? undefined : v } }))
  return (
    <div className="pa-care" data-testid="pa-today">
      {plan.tasks.length > 0 && <p className="pa-sub">{day === dayKey(new Date()) ? '오늘 해야 할 일' : '이날 할 일'}</p>}
      {plan.tasks.map((x) => {
        const k = markKey(x.gid, day, x.slot)
        const m = state.marks?.[k]
        return (
          <div key={k} className="pa-card pa-task">
            <p><b className="pa-time num">{x.slot === 'DAY' ? '하루' : x.slot.startsWith('#') ? `${x.slot.slice(1)}번째` : x.slot}</b> {x.plain}</p>
            <div className="pa-row">
              <button type="button" className="pa-btn pa-btn--ghost" aria-pressed={m === 'DONE_REPORTED'} onClick={() => mark(k, 'DONE_REPORTED')}>{x.type === 'MED' ? '먹었어요' : '했어요'}</button>
              <button type="button" className="pa-btn pa-btn--ghost" aria-pressed={m === 'NOT_DONE_REPORTED'} onClick={() => mark(k, 'NOT_DONE_REPORTED')}>{x.type === 'MED' ? '못 먹었어요' : '못 했어요'}</button>
            </div>
          </div>)
      })}
      {plan.revisit.map((r, i) => <p key={i} className="pa-card pa-revisit"><b>다음 진료{r.date ? ` ${r.date.slice(5).replace('-', '월 ')}일` : ''}</b> {r.plain}</p>)}
      {plan.conditional.length > 0 && <div className="pa-card pa-cond"><b>이럴 때는 병원에 다시 오거나 문의하세요</b><ul>{plan.conditional.map((c, i) => <li key={i}>{c}</li>)}</ul></div>}
      {plan.emergency.length > 0 && <div className="pa-card pa-emer"><b>이럴 때는 바로 119 또는 응급실</b><ul>{plan.emergency.map((c, i) => <li key={i}>{c}</li>)}</ul></div>}
    </div>
  )
}

function WeekTab({ state, setState, selected, setSelected, onConnect }) {
  const today = new Date()
  const [base, setBase] = useState(() => startOfWeek(today))
  const days = [...Array(7)].map((_, i) => addDays(base, i))
  const has = new Set(state.records.map(recordDay))
  const sel = new Date(`${selected}T00:00:00`)
  const list = dayStatus(state.records, selected)
  const isToday = selected === dayKey(today)
  return (
    <section className="pa-page" aria-label="이번 주 관리">
      <div className="pa-week__head"><p className="pa-muted">{`${days[0].getMonth() + 1}월 ${days[0].getDate()}일 - ${days[6].getMonth() + 1}월 ${days[6].getDate()}일`}</p><h1>이번 주 관리</h1></div>
      <div className="pa-strip">
        <button type="button" className="pa-arrow" aria-label="지난주" onClick={() => setBase(addDays(base, -7))}>‹</button>
        {days.map((d) => { const k = dayKey(d); return (
          <button key={k} type="button" className="pa-day" aria-pressed={k === selected} onClick={() => setSelected(k)}>
            <span className="pa-day__w">{WEEK[d.getDay()]}</span><span className="pa-day__d num">{d.getDate()}</span><span className="pa-dot" data-on={has.has(k) || undefined} />
          </button>) })}
        <button type="button" className="pa-arrow" aria-label="다음 주" onClick={() => setBase(addDays(base, 7))}>›</button>
      </div>
      <div className="pa-sheetcard">
        <h2>{`${isToday ? '오늘, ' : ''}${fmtDay(sel)}`}</h2>
        <p className="pa-muted">{state.link ? '병원과 연결됨' : '병원과 아직 연결 안 됨'}</p>
        {!state.link && (
          <div className="pa-card pa-card--soft"><span className="pa-ico"><Icon name="kit" /></span>
            <p>병원과 연결하면 진료 전에 적은 몸 상태를 의사에게 보내고, 의사가 확인한 진료 기록을 받을 수 있어요.</p>
            <button type="button" className="pa-btn pa-btn--primary" onClick={onConnect}>병원 연결하기</button></div>)}
        <TodayCare state={state} setState={setState} day={selected} />
        <p className="pa-sub"><span className="pa-reddot" />{isToday ? '오늘 적은 몸 상태' : '이날 적은 몸 상태'}</p>
        {list.length ? <div className="pa-chips" data-testid="pa-day-chips">{list.map((s) => <SymptomChip key={s.name} s={s} />)}</div>
          : <p className="pa-muted">아직 기록이 없어요. 아래 ‘몸 상태 기록’을 눌러 적어 보세요.</p>}
      </div>
    </section>
  )
}

function MonthCalendar({ records, month, setMonth, onPick, picked }) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  const cells = [...Array(first.getDay()).fill(null), ...Array.from({ length: days }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i + 1))]
  const tone = (k) => {   // 그날 변화: 악화·새 증상(빨강) > 호전(파랑) > 기록만(회색)
    const st = dayStatus(records, k)
    if (!st.length) return null
    if (st.some((s) => s.trend === 'worsening' || (s.status === 'present' && !s.trend))) return 'warn'
    if (st.some((s) => s.trend === 'improving' || s.status === 'absent')) return 'good'
    return 'plain'
  }
  return (
    <div className="pa-card pa-month" data-testid="pa-month">
      <div className="pa-row pa-month__head">
        <button type="button" className="pa-arrow" aria-label="지난달" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>‹</button>
        <b>{month.getFullYear()}년 {month.getMonth() + 1}월</b>
        <button type="button" className="pa-arrow" aria-label="다음 달" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>›</button>
      </div>
      <div className="pa-month__grid">
        {WEEK.map((w) => <span key={w} className="pa-muted">{w}</span>)}
        {cells.map((d, i) => d ? (
          <button key={i} type="button" className="pa-mday num" aria-pressed={picked === dayKey(d)} data-tone={tone(dayKey(d)) || undefined} onClick={() => onPick(dayKey(d))}>{d.getDate()}</button>
        ) : <span key={i} />)}
      </div>
      <p className="pa-muted"><span className="pa-legend" data-tone="warn" /> 새 증상·악화 <span className="pa-legend" data-tone="good" /> 호전·없어짐</p>
    </div>
  )
}

function SymptomCourse({ records }) {
  const names = [...new Set(records.flatMap((r) => r.symptoms.map((s) => s.name)))]
  const [pick, setPick] = useState(names[0] || null)
  if (!names.length) return null
  const pts = [...records].sort((a, b) => a.recordedAt.localeCompare(b.recordedAt)).flatMap((r) => r.symptoms.filter((s) => s.name === pick).map((s) => ({ ...s, at: r.recordedAt })))
  return (
    <div className="pa-card" data-testid="pa-course">
      <h2 className="pa-h2">증상별 경과</h2>
      <div className="pa-chips">{names.map((n) => <button key={n} type="button" className="pa-chip pa-chip--add" aria-pressed={n === pick} onClick={() => setPick(n)}>{n}</button>)}</div>
      <ol className="pa-course">{pts.map((s, i) => (
        <li key={i}><span className="num pa-muted">{new Date(s.at).toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' })}</span> <SymptomChip s={s} /></li>))}</ol>
      {pts.length > 1 && <p className="pa-muted">{`처음 → 지금: ${stateOf(pts[0]).ko} → ${stateOf(pts[pts.length - 1]).ko}`}</p>}
    </div>
  )
}

function RecordsTab({ state }) {
  const [month, setMonth] = useState(() => new Date())
  const [picked, setPicked] = useState(null)
  const groups = useMemo(() => {
    const m = new Map()
    for (const r of [...state.records].sort((a, b) => b.recordedAt.localeCompare(a.recordedAt))) {
      const k = recordDay(r); if (!m.has(k)) m.set(k, []); m.get(k).push(r)
    }
    return [...m.entries()]
  }, [state.records])
  return (
    <section className="pa-page" aria-label="내 기록">
      <h1>내 기록</h1>
      <p className="pa-muted">이 휴대폰(브라우저)에만 저장돼요. 병원에는 ‘진료’ 탭에서 보낼 때만 전달됩니다.</p>
      <MonthCalendar records={state.records} month={month} setMonth={setMonth} picked={picked} onPick={(k) => setPicked(picked === k ? null : k)} />
      <SymptomCourse records={state.records} />
      {!groups.length && <p className="pa-card">아직 기록이 없어요.</p>}
      {groups.filter(([k]) => !picked || k === picked).map(([k, rs]) => (
        <div key={k} className="pa-card">
          <h2 className="pa-h2">{fmtDay(new Date(`${k}T00:00:00`))}</h2>
          {rs.map((r) => (
            <div key={r.id} className="pa-rec">
              <p className="pa-muted num">{new Date(r.recordedAt).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}</p>
              <div className="pa-chips">{r.symptoms.map((s) => <SymptomChip key={s.name} s={s} />)}</div>
              {r.text && <p className="pa-quote">“{r.text}”</p>}
            </div>))}
        </div>))}
    </section>
  )
}

function CareTab({ state, setState, api }) {
  const [code, setCode] = useState('')
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [visits, setVisits] = useState([])
  const [tests, setTests] = useState([])
  const [decided, setDecided] = useState({})
  const after = useRef(0)
  const token = state.link?.token
  const unsent = state.records.filter((r) => !state.sent.some((s) => s.ids.includes(r.id)))
  const refresh = useCallback(async () => {
    if (!token) return
    try {
      const r = await api.records(token); setVisits(r.records || [])
      setState((s) => (JSON.stringify(s.visits || []) === JSON.stringify(r.records || []) ? s : { ...s, visits: r.records || [] }))   // 오늘 할 일(이번 주 탭)에 씀
      const ib = await api.inbox(token, after.current)
      const got = (ib.messages || []).filter((m) => m.kind === 'TEST_EXPLAIN')
      for (const m of ib.messages || []) after.current = Math.max(after.current, m.id)
      if (got.length) {
        setTests((t) => {   // 같은 방문·같은 검사 설명은 가장 최근 것 하나만(다시 보낸 설명이 겹쳐 보이지 않게)
          const m = new Map()
          for (const x of [...t, ...got].sort((a, b) => a.id - b.id)) m.set(`${x.visit_id}:${x.payload?.test}`, x)
          return [...m.values()].sort((a, b) => b.id - a.id).slice(0, 3)
        })
      }
      const ids = (ib.messages || []).map((m) => m.id)
      if (ids.length) await api.ackInbox(token, ids)
    } catch (e) { if (e?.status === 401) setMsg('병원 연결이 끝났어요. 다시 연결해 주세요.') }
  }, [api, token])
  useEffect(() => { refresh(); if (!token) return undefined; const t = setInterval(refresh, 3000); return () => clearInterval(t) }, [refresh, token])
  const claim = async () => {
    setBusy(true); setMsg(null)
    try {
      const r = await api.claim(code)
      setState((s) => ({ ...s, link: { token: r.token, patient_id: r.patient_id, at: new Date().toISOString() } }))
      setMsg('병원과 연결됐어요.'); setCode('')
    } catch (e) { setMsg(e?.code === 'CODE_INVALID' ? '연결 코드가 맞지 않거나 시간이 지났어요. 의사에게 새 코드를 받아 주세요.' : '연결하지 못했어요. 잠시 후 다시 해 주세요.') } finally { setBusy(false) }
  }
  const send = async () => {
    setBusy(true); setMsg(null)
    try {
      const handoff = await buildHandoff({ profile: state.profile, records: state.records })
      const r = await api.sendPrevisit(token, { message_id: handoff.handoffId, handoff, patient_id: state.link.patient_id, summary_text: summaryText(state.records) })
      setState((s) => ({ ...s, sent: [...s.sent, { at: new Date().toISOString(), ids: state.records.map((x) => x.id), digest: handoff.contentDigest }] }))
      setMsg(r.status === 'DUPLICATE' ? '이미 보낸 기록이에요.' : `진료 전 기록 ${state.records.length}개를 병원에 보냈어요.`)
    } catch (e) { setMsg(`보내지 못했어요(${e?.code || '네트워크'}). 다시 눌러 주세요.`) } finally { setBusy(false) }
  }
  const sendFollowup = async () => {
    setBusy(true); setMsg(null)
    try {
      const vs = state.visits || []
      const lastVisit = vs.map((v) => v.date).sort().pop()
      const to = dayKey(new Date())
      const from = lastVisit && lastVisit <= to ? lastVisit : to
      const bundle = buildFollowup({ patientId: state.link.patient_id, visits: vs, records: state.records, marks: state.marks || {}, from, to })
      await api.sendFollowup(token, { message_id: globalThis.crypto.randomUUID(), bundle })
      setMsg(`치료 기간 기록(${from} ~ ${to}, 몸 상태 ${bundle.records_count}개 · 관리 지침 ${bundle.adherence.length}개)을 병원에 보냈어요.`)
    } catch (e) { setMsg(`보내지 못했어요(${e?.code || '네트워크'}).`) } finally { setBusy(false) }
  }
  const unlink = async () => {
    try { await api.unlink(token) } catch { /* 이미 끊김 */ }
    setState((s) => ({ ...s, link: null })); setVisits([]); setTests([]); setMsg('연결을 끊었어요.')
  }
  const decide = async (m, d) => {
    setDecided((x) => ({ ...x, [m.id]: { d, st: 'SENDING' } }))
    try { await api.reply(token, { visit_id: m.visit_id, kind: 'DECISION', reply_to: m.id, payload: { test: m.payload.test, decision: d } }); setDecided((x) => ({ ...x, [m.id]: { d, st: 'SENT' } })) } catch { setDecided((x) => ({ ...x, [m.id]: { d, st: 'FAILED' } })) }
  }
  const [symSend, setSymSend] = useState({})   // 89회차: 메시지별 증상 전송 상태(보내는 중·전달됨·실패) — 전에는 환자에게 결과가 안 보였음
  const symptoms = async (m, items) => {
    setSymSend((x) => ({ ...x, [m.id]: 'SENDING' }))
    try {
      await api.reply(token, { visit_id: m.visit_id, kind: 'SYMPTOM_CHECK', reply_to: m.id, payload: { test: m.payload.test, items } })
      setSymSend((x) => ({ ...x, [m.id]: 'SENT' }))
    } catch { setSymSend((x) => ({ ...x, [m.id]: 'FAILED' })) }   // 다시 보낼 수 있음
  }
  return (
    <section className="pa-page" aria-label="진료">
      <h1>병원 연결</h1>
      {!token ? (
        <div className="pa-card">
          <p>진료실에서 받은 8자리 연결 코드를 넣어 주세요. 코드는 15분 동안 한 번만 쓸 수 있어요.</p>
          <div className="pa-row"><input className="pa-code num" value={code} onChange={(e) => setCode(e.target.value)} maxLength={9} placeholder="예: ABCD2345" aria-label="연결 코드" data-testid="pa-code" />
            <button type="button" className="pa-btn pa-btn--primary" onClick={claim} disabled={busy || code.replace(/\W/g, '').length !== 8} data-testid="pa-claim">연결</button></div>
        </div>
      ) : (
        <div className="pa-card">
          <p><b className="pa-ok">병원과 연결됨</b> <span className="pa-muted">확인됨</span></p>
          <button type="button" className="pa-btn pa-btn--primary pa-btn--block pa-btn--big" onClick={send} disabled={busy || !state.records.length} data-testid="pa-send">진료 전 기록 병원에 보내기</button>
          <p className="pa-muted">{state.records.length ? `확인한 몸 상태 기록 ${state.records.length}개(새 기록 ${unsent.length}개)와 ‘진료 전 요약’을 함께 보냅니다. 받는 쪽은 담당 의사 화면입니다.` : '먼저 몸 상태를 기록해 주세요.'}</p>
          <button type="button" className="pa-btn pa-btn--ghost pa-btn--block" onClick={unlink}>연결 끊기</button>
        </div>
      )}
      {msg && <p className="pa-msg" role="status" data-testid="pa-msg">{msg}</p>}
      {state.records.length > 0 && <PrevisitCard state={state} />}
      {token && visits.length > 0 && (
        <button type="button" className="pa-btn pa-btn--ghost pa-btn--block" onClick={sendFollowup} disabled={busy} data-testid="pa-followup">치료 기간 기록 병원에 보내기</button>)}
      {tests.map((m) => (
        <div key={m.id} className="pa-card">
          <PatientShareCard testKey={m.payload?.test} decided={decided[m.id]?.d} decideSend={decided[m.id]?.st}
            onDecide={(d) => decide(m, d)} onSendSymptoms={(items) => symptoms(m, items)} symptomSend={symSend[m.id]} />
        </div>))}
      {token && (
        <>
          <h1 className="pa-mt">내가 받은 진료 기록</h1>
          {!visits.length && <p className="pa-card pa-muted">아직 받은 진료 기록이 없어요. 진료가 끝나면 의사가 확인한 기록이 여기에 와요.</p>}
          {visits.slice().reverse().map((v) => (
            <details key={`${v.visit_id}-${v.version}`} className="pa-card" open data-testid="pa-visit">
              <summary className="pa-h2">{`${v.date} · ${{ FIRST: '첫 진료', RESULT: '검사 결과', REVISIT: '다시 온 진료' }[v.kind] || '진료'}`}</summary>
              <div className="pm"><PatientRecordView record={v.content} /></div>
            </details>))}
        </>)}
    </section>
  )
}

function PrevisitCard({ state }) {
  const sum = previsitSummary(state.records, state.profile)
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState(false)
  const row = (s) => (
    <li key={s.name} data-danger={s.danger || undefined}><b>{s.name}</b> <SymptomChip s={s} />{s.since && <span className="pa-muted num"> · {new Date(s.since).toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' })}부터</span>}</li>)
  return (
    <div className="pa-card pa-sum" data-testid="pa-summary">
      <h2 className="pa-h2">진료 전 요약</h2>
      <p className="pa-muted">의사에게 먼저 보여 줄 내용이에요(위험 → 악화 → 새로 생김 순). 진단이 아니라 내가 기록한 내용입니다.</p>
      <ol className="pa-sum__list">{sum.top.map(row)}{open && sum.more.map(row)}</ol>
      {sum.more.length > 0 && <button type="button" className="pa-btn pa-btn--ghost" onClick={() => setOpen(!open)}>{open ? '접기' : `나머지 증상 ${sum.more.length}개 더 보기`}</button>}
      {sum.uncertainDanger.length > 0 && <p className="pa-danger-soft">확인이 필요한 위험 신호: {sum.uncertainDanger.map((s) => s.name).join(', ')} — 진료 때 꼭 말씀해 주세요.</p>}
      {(sum.allergies.length + sum.medications.length + sum.history.length) > 0 && (
        <ul className="pa-mah">
          {sum.allergies.length > 0 && <li data-kind="allergy"><b>알레르기</b> {sum.allergies.join(', ')}</li>}
          {sum.medications.length > 0 && <li data-kind="med"><b>복용약</b> {sum.medications.join(', ')}</li>}
          {sum.history.length > 0 && <li data-kind="hx"><b>과거력</b> {sum.history.join(', ')}</li>}
        </ul>)}
      {sum.absent.length > 0 && <p className="pa-muted">없다고 한 증상: {sum.absent.map((s) => s.name).join(', ')}</p>}
      <div className="pa-row">
        <button type="button" className="pa-btn pa-btn--ghost" onClick={async () => { try { await navigator.clipboard.writeText(summaryPlainText(sum, state.profile)); setCopied(true) } catch { setCopied(false) } }}>{copied ? '복사했어요' : '복사'}</button>
        <button type="button" className="pa-btn pa-btn--ghost" onClick={() => window.print()}>인쇄·PDF 저장</button>
      </div>
    </div>
  )
}

function ListField({ label, values, onChange, placeholder }) {
  const [v, setV] = useState('')
  const add = () => { const x = v.trim(); if (x && !values.includes(x)) onChange([...values, x]); setV('') }
  return (
    <div className="pa-field">
      <span>{label}</span>
      <div className="pa-chips">{values.map((x) => <span key={x} className="pa-chip">{x} <button type="button" className="pa-x" aria-label={`${x} 빼기`} onClick={() => onChange(values.filter((y) => y !== x))}>×</button></span>)}</div>
      <div className="pa-row"><input value={v} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') add() }} placeholder={placeholder} aria-label={label} />
        <button type="button" className="pa-btn pa-btn--ghost" onClick={add}>추가</button></div>
    </div>
  )
}

function MoreTab({ state, setState }) {
  const p = state.profile
  return (
    <section className="pa-page" aria-label="더 보기">
      <h1>내 정보</h1>
      <div className="pa-card">
        <label className="pa-field"><span>나이</span><input type="number" min="0" max="120" value={p.age ?? ''} onChange={(e) => setState((s) => ({ ...s, profile: { ...s.profile, age: e.target.value === '' ? null : Number(e.target.value) } }))} /></label>
        <div className="pa-seg" role="group" aria-label="성별">{[['male', '남성'], ['female', '여성']].map(([k, ko]) => (
          <button key={k} type="button" aria-pressed={p.sex === k} onClick={() => setState((s) => ({ ...s, profile: { ...s.profile, sex: k } }))}>{ko}</button>))}</div>
      </div>
      <h1 className="pa-mt">약 · 알레르기 · 과거력</h1>
      <div className="pa-card">
        {[['medications', '복용 중인 약', '예: 아스피린 100mg 하루 1번'], ['allergies', '알레르기', '예: 페니실린'], ['history', '과거에 앓은 병·수술', '예: 고혈압, 3년 전 무릎 수술']].map(([k, label, ph]) => (
          <ListField key={k} label={label} placeholder={ph} values={p[k] || []} onChange={(xs) => setState((s) => ({ ...s, profile: { ...s.profile, [k]: xs } }))} />))}
        <p className="pa-muted">진료 전 기록을 보낼 때 함께 갑니다.</p>
      </div>
      <h1 className="pa-mt">이 앱에 대해</h1>
      <div className="pa-card pa-muted">
        <p>연구용 시연 앱입니다. 진단을 하지 않으며 진료를 대신하지 않습니다.</p>
        <p>기록은 이 브라우저에만 저장되고, ‘진료 전 기록 보내기’를 누를 때만 연결된 병원으로 갑니다. 서버는 받은 기록의 형식과 내용 해시를 다시 확인합니다.</p>
      </div>
      <button type="button" className="pa-btn pa-btn--danger pa-btn--block" onClick={() => { if (globalThis.confirm?.('이 브라우저의 기록을 모두 지울까요?') ?? true) setState(() => ({ ...load({ getItem: () => null }) })) }}>내 기록 모두 지우기</button>
    </section>
  )
}

export default function PatientApp({ api = appApi, storage = globalThis.localStorage, voice = true }) {
  const [state, setStateRaw] = useState(() => load(storage))
  const setState = useCallback((f) => setStateRaw((s) => { const n = typeof f === 'function' ? f(s) : f; save(n, storage); return n }), [storage])
  const [tab, setTab] = useState('week')
  const [sheet, setSheet] = useState(false)
  const [selected, setSelected] = useState(() => dayKey(new Date()))
  const TABS = [['week', '이번 주'], ['list', '내 기록'], ['care', '진료'], ['more', '더 보기']]
  return (
    <div className="pa">
      <main className="pa-main">
        {tab === 'week' && <WeekTab state={state} setState={setState} selected={selected} setSelected={setSelected} onConnect={() => setTab('care')} />}
        {tab === 'list' && <RecordsTab state={state} />}
        {tab === 'care' && <CareTab state={state} setState={setState} api={api} />}
        {tab === 'more' && <MoreTab state={state} setState={setState} />}
      </main>
      {!sheet && tab !== 'more' && (
        <button type="button" className="pa-fab" onClick={() => setSheet(true)} data-testid="pa-fab"><Icon name="mic" /> 몸 상태 기록</button>)}
      {sheet && <RecordSheet api={api} voice={voice} onClose={() => setSheet(false)}
        onSave={(r) => { setState((s) => ({ ...s, records: [...s.records, r] })); setSelected(dayKey(new Date(r.recordedAt))); setSheet(false); setTab('week') }} />}
      <nav className="pa-tabs" aria-label="아래 메뉴">
        {TABS.map(([k, ko]) => (
          <button key={k} type="button" aria-current={tab === k ? 'page' : undefined} onClick={() => { setSheet(false); setTab(k) }}>
            <Icon name={k} /><span>{ko}</span></button>))}
      </nav>
    </div>
  )
}
