// 의사 화면 부품: 상단 환자 띠 · 가운데 임상 정보(주호소·활력징후·지난 방문 비교·검사 상태·기록 연결 발화) · 위험 신호.
// 표시만 한다. 활력징후 범위 밖 표시는 일반 성인 참고 범위 비교일 뿐 판정이 아니며 엔진 입력에도 넣지 않는다.
import { useEffect, useState } from 'react'
import { TESTS } from './catalog.js'
import { RESULT_TONE_KO, TEST_STATUS_KO, testStatuses } from './record.js'
import { mmss } from './Transcript.jsx'

const sexKo = (s) => (s === 'M' ? '남' : s === 'F' ? '여' : '')
const KIND_KO = { FIRST: '초진', RESULT: '결과 확인', REVISIT: '재진' }

export function visitStatus(state) {
  if (state.ended) return { key: 'ENDED', ko: '진료 종료' }
  const ts = testStatuses(state)
  if (ts.some((t) => t.status === 'PENDING')) return { key: 'PENDING', ko: '검사 결과 대기' }
  if (ts.some((t) => t.status === 'RESULTED')) return { key: 'RESULTED', ko: '검사 결과 확인' }
  if (ts.some((t) => t.status === 'CONSENTED')) return { key: 'CONSENTED', ko: '검사 동의, 미시행' }
  return { key: 'ACTIVE', ko: '진료 중' }
}

export function PatientBand({ patient, visit, status }) {
  return (
    <div className="pb" role="region" aria-label="환자 기본 정보">
      <div className="pb-id">
        <strong className="pb-name">{patient.name}</strong>
        <span className="num">{patient.age}세 {sexKo(patient.sex)}</span>
        <span className="muted num">{patient.id}</span>
      </div>
      <dl className="pb-facts">
        <div><dt>기존 질환</dt><dd><b>{patient.known_conditions.map((k) => k.label).join(', ')}</b></dd></div>
        <div><dt>과거력</dt><dd>{patient.history.join(', ')}</dd></div>
        <div><dt>복용 약</dt><dd>{patient.medications.join(', ')}</dd></div>
        <div><dt>알레르기</dt><dd>{patient.allergies}</dd></div>
      </dl>
      <div className="pb-visit">
        {visit && <span className="num">{KIND_KO[visit.kind]} {visit.visit_no}회차 · {Number(visit.date.slice(5, 7))}/{Number(visit.date.slice(8, 10))}</span>}
        <span className="pb-status" data-status={status.key}>{status.ko}</span>
      </div>
    </div>
  )
}

// 일반 성인 참고 범위(표시용). COPD 환자의 목표 산소포화도는 다를 수 있어 판정 문구는 쓰지 않는다.
const VITALS = [
  { k: 'bp', label: '혈압', unit: 'mmHg', flag: (v) => { const s = Number(String(v).split('/')[0]); return s >= 140 ? 'high' : s < 90 ? 'low' : null } },
  { k: 'hr', label: '맥박', unit: '회/분', flag: (v) => (v > 100 ? 'high' : v < 60 ? 'low' : null) },
  { k: 'rr', label: '호흡수', unit: '회/분', flag: (v) => (v > 20 ? 'high' : v < 12 ? 'low' : null) },
  { k: 'spo2', label: '산소포화도', unit: '%', flag: (v) => (v < 95 ? 'low' : null) },
  { k: 'temp', label: '체온', unit: '°C', flag: (v) => (v >= 37.5 ? 'high' : v < 36 ? 'low' : null) },
]
export const vitalFlags = (vitals) => (vitals ? VITALS.map((x) => ({ ...x, v: vitals[x.k], f: x.flag(vitals[x.k]) })).filter((x) => x.f) : [])

export function Vitals({ vitals }) {
  if (!vitals) return <p className="cs-empty">오늘 활력징후 기록이 없습니다.</p>
  return (
    <ul className="vt" aria-label={`활력징후 ${vitals.at}`}>
      {VITALS.map((x) => {
        const f = x.flag(vitals[x.k])
        return (
          <li key={x.k} data-flag={f || undefined}>
            <span className="vt-l">{x.label}</span>
            <span className="vt-v num">{vitals[x.k]}{f === 'high' ? ' ▲' : f === 'low' ? ' ▼' : ''}</span>
            <span className="vt-u">{x.unit}</span>
          </li>
        )
      })}
    </ul>
  )
}

export function TestsPanel({ state, priorTests = [] }) {
  const today = testStatuses(state)
  return (
    <>
      <table className="tt">
        <thead><tr><th>오늘 검사</th><th>상태</th><th>결과</th></tr></thead>
        <tbody>
          {!today.length && <tr><td colSpan={3} className="muted">아직 의뢰한 검사가 없습니다.</td></tr>}
          {today.map((t) => (
            <tr key={t.key} data-status={t.status}>
              <td>{t.label}</td>
              <td><span className="tt-st" data-status={t.status}>{TEST_STATUS_KO[t.status]}</span></td>
              <td>{t.result ? <><b>{t.result.label}</b>{t.tone && <span className="tone" data-tone={t.tone}>{RESULT_TONE_KO[t.tone]}</span>}</> : <span className="muted">{t.status === 'PENDING' ? '대기 중' : '없음'}</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {priorTests.length > 0 && (
        <table className="tt tt--prior">
          <thead><tr><th>이전 검사</th><th>날짜</th><th>결과</th></tr></thead>
          <tbody>
            {priorTests.map((t) => (
              <tr key={`${t.date}-${t.label}`}><td>{t.label}</td><td className="num">{t.date}</td><td>{t.value}{t.note ? <span className="muted">, {t.note}</span> : null}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  )
}

const STATUS_KO = (f) => (!f ? '기록 없음' : f.status === 'UNCERTAIN' ? '잘 모르겠다고 함' : f.status === 'ABSENT' ? '없음' : [f.baseline ? '평소 수준' : '있음', f.onset].filter(Boolean).join(', '))

// 재방문: 지난 방문들의 의사 기록(서버 저장본) ↔ 오늘 소견. 증상마다 그 증상이 마지막으로 기록된 방문과 비교한다
// (바로 앞 방문이 결과만 본 짧은 방문이어도 그 전 기록을 놓치지 않게). 지난 기록과 오늘 기록은 섞지 않고 열로 나눈다.
export function PrevCompare({ prev, prevs, findings }) {
  const list = (prevs && prevs.length ? prevs : prev ? [prev] : []).filter((v) => v.doctor?.content)
  if (!list.length) return prev ? <p className="cs-empty">지난 방문의 의사 기록이 없습니다.</p> : null
  const last = list[list.length - 1]
  const note = last.doctor.content
  const prevBy = new Map()
  for (const v of list) for (const f of v.doctor.content.findings.filter((x) => !x.history)) prevBy.set(f.id, { ...f, date: v.date })
  const ids = [...new Set([...prevBy.keys(), ...[...findings.values()].filter((f) => !f.history).map((f) => f.id)])]
  const now = new Map([...findings.values()].map((f) => [f.id, f]))
  const md = (d) => `${Number(d.slice(5, 7))}/${Number(d.slice(8, 10))}`
  const trend = (a, b) => {
    if (!b) return ''
    if (!a) return b.status === 'PRESENT' ? '새로 보고됨' : ''
    if (a.status === 'PRESENT' && !a.baseline && b.status === 'ABSENT') return '좋아짐'
    if (a.status === 'ABSENT' && b.status === 'PRESENT') return '새로 생김'
    if (a.status === 'PRESENT' && a.baseline && b.status === 'PRESENT' && !b.baseline && b.onset) return '평소와 달리 새로 시작'
    if (a.status === b.status) return '변화 없음'
    return '달라짐'
  }
  return (
    <>
      <table className="pc">
        <thead><tr><th>증상</th><th>지난 기록</th><th>오늘</th><th>변화</th></tr></thead>
        <tbody>
          {ids.map((id) => {
            const a = prevBy.get(id)
            const b = now.get(id)
            const tr = trend(a, b)
            return (
              <tr key={id}>
                <th scope="row">{(b || a).symptom || (b || a).label}</th>
                <td>{a ? <>{STATUS_KO(a)} <span className="muted num">{md(a.date)}</span></> : <span className="muted">기록 없음</span>}</td>
                <td>{b ? STATUS_KO(b) : <span className="muted">미확인</span>}</td>
                <td data-trend={tr || undefined}>{tr}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <dl className="cs-kv pc-kv">
        <dt>지난 판단 <span className="num">{md(last.date)}</span></dt><dd>{note.statements.map((s) => `${s.label}(${s.certainty_ko})`).join(', ') || '없음'}</dd>
        <dt>지난 검사</dt><dd>{list.flatMap((v) => v.doctor.content.tests.map((t) => `${t.label}: ${t.result ? t.result.label : TEST_STATUS_KO[t.status] || t.status}`)).join('; ') || '없음'}</dd>
        <dt>시작한 치료</dt><dd>{list.map((v) => [v.doctor.content.treatment, v.doctor.content.medicines].filter(Boolean).join(' / ')).filter(Boolean).join(' · ') || '기록 없음'}</dd>
      </dl>
    </>
  )
}

export function PinnedList({ pinned }) {
  if (!pinned?.length) return <p className="cs-empty">대화 창에서 '기록에 연결'을 누른 발화가 여기 모입니다.</p>
  return (
    <ul className="pn">
      {pinned.map((p) => <li key={p.segment_id}><span className="num muted">{mmss(p.t)}</span><b>{p.speaker === 'doctor' ? '의사' : '환자'}</b><span>“{p.text}”</span></li>)}
    </ul>
  )
}

// 위험 신호: 엔진이 급성 확인 대상으로 표시한 후보 + 활력징후 참고 범위 밖. 새 판정을 만들지 않는다.
export function RiskSignals({ view, vitals }) {
  const acute = (view?.candidates || []).filter((c) => c.safetyAcute)
  const vf = vitalFlags(vitals)
  if (!acute.length && !vf.length) return null
  return (
    <div className="rs" role="region" aria-label="위험 신호">
      <h3>위험 신호</h3>
      <ul>
        {acute.map((c) => <li key={c.concept}><b>{c.label}</b> 급성으로 확인이 필요한 후보(MedMap)</li>)}
        {vf.map((x) => <li key={x.k}><b>{x.label} {x.v}{x.unit === '%' ? '%' : ''}</b> 참고 범위 {x.f === 'high' ? '위' : '아래'}</li>)}
      </ul>
    </div>
  )
}

const ANS_KO = { YES: '있다', NO: '없다', UNSURE: '잘 모르겠다' }
const ONSET_KO = { BASELINE: '평소부터', NEW: '새로 생김', WORSE: '전보다 심해짐' }

// 환자 자기보고: 검사 설명 화면에서 환자가 고른 증상 상태(서버 중계로 받음). 환자가 병을 정한 것이 아니다.
// 89회차: 판단 엔진에 반영된 것(applied)을 함께 표시 — 진료 중 대화로 이미 확인한 소견은 바뀌지 않는다.
export function PatientReports({ reports }) {
  if (!reports?.length) return <p className="cs-empty">환자가 검사 설명에서 증상마다 요즘 있음·평소에도 있음·없음을 골라 보내면 여기에 모이고 판단에 반영됩니다.</p>
  return (
    <ul className="pr2">
      {reports.map((r) => (
        <li key={`${r.test}-${r.msg_id}`}>
          <span className="muted">{TESTS[r.test]?.label || r.test} 설명에서</span>
          <span>{r.items.map((i) => `${i.symptom}(${i.disease} 쪽 증상): ${ANS_KO[i.answer || 'YES']}${i.onset ? `, ${ONSET_KO[i.onset]}` : ''}`).join(' · ')}</span>
          {(r.applied || []).length > 0 && <span data-testid="report-applied">{`판단에 반영: ${r.applied.map((a) => `${a.label} ${a.status === 'ABSENT' ? '없음' : a.baseline ? '있음(평소부터)' : '있음'}${a.engine ? '' : '(엔진 미반영)'}`).join(' · ')}`}</span>}
          {r.source === 'PATIENT_APP' && <span className="muted">실제 환자 앱에서 받음</span>}
        </li>
      ))}
    </ul>
  )
}

// 치료 기간 기록(환자 앱이 재방문 전에 보낸 묶음, 환자 자기보고). 증상별 변화(점수·상태), 복약·생활관리 체크, 받은 안내와 대응.
// 의료진이 확인한 내용이 아니며 진단을 바꾸지 않는다.
export function TreatmentLog({ bundle }) {
  if (!bundle) return null
  const md = (iso) => { const d = new Date(iso); return `${d.getMonth() + 1}/${d.getDate()}` }
  return (
    <div className="tl">
      <p className="muted num">{bundle.from ? `${md(bundle.from)} ~ ${md(bundle.to)}` : ''} · 증상 기록 {bundle.records_count ?? 0}개</p>
      {(bundle.symptom_series || []).length > 0 && (
        <table className="tl-sym">
          <thead><tr><th>증상</th><th>치료 기간 변화</th><th>지금</th><th>구분</th></tr></thead>
          <tbody>
            {bundle.symptom_series.map((s) => {
              const pts = s.points || []
              const last = pts[pts.length - 1]
              return (
                <tr key={s.name} data-kind={s.kind}>
                  <th scope="row">{s.name}</th>
                  <td className="num">{pts.map((p) => `${md(p.at)} ${p.status === 'absent' ? '없음' : p.status === 'uncertain' ? '?' : p.score != null ? `${p.score}점` : p.severity || '있음'}`).join(' → ')}</td>
                  <td>{last ? (last.status === 'absent' ? '없음' : last.status === 'uncertain' ? '불확실' : last.severity || (last.score != null ? `${last.score}점` : '있음')) : ''}</td>
                  <td><span className="tl-kind" data-kind={s.kind}>{{ NEW: '새로 생김', WORSE: '악화', BETTER: '호전', SAME: '지속', GONE: '없어짐' }[s.kind] || ''}</span></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
      {(bundle.adherence || []).length > 0 && (
        <ul className="tl-adh">
          {bundle.adherence.map((a) => {
            const c = (k) => a.days.filter((d) => d.done === k).length
            // V9: 날짜별 예정 횟수 기준(환자 표시 = 자기보고, 실제 복약 확인 아님). V8 묶음(횟수 없음)은 날짜 수만.
            const has = a.days.some((d) => d.planned != null)
            const sum = (k) => a.days.reduce((n, d) => n + (d[k] || 0), 0)
            return <li key={a.guideline_id}><b>{a.plain}</b>{has
              ? <span className="num" data-testid="adh-count">예정 {sum('planned')}회 · 했다고 표시 {sum('done_reported')}회 · 안 했다고 표시 {sum('not_done_reported')}회 · 아직 표시 없음 {sum('unchecked')}회</span>
              : <span className="num">했다고 {c('DONE_REPORTED')}일 · 안 했다고 {c('NOT_DONE_REPORTED')}일 · 기록 없음 {c('NO_ENTRY')}일</span>}</li>
          })}
        </ul>
      )}
      {(bundle.alerts || []).length > 0 && (
        <ul className="tl-alerts">
          {bundle.alerts.map((a, i) => <li key={i} data-level={a.level}><span className="num">{new Date(a.at).toLocaleString('ko-KR')}</span> <b>{a.level_ko}</b> {a.items.map((x) => x.reason).join('; ')}{a.response ? ` · 환자 대응: ${a.response}` : ''}</li>)}
        </ul>
      )}
    </div>
  )
}

// 88회차: 서버 일정 대조 복약·생활 체크(/v1/integration/link/{pid}/adherence) — 의사가 승인한 지침 일정(예정 횟수)과 환자 표시를 서버가 맞춘 값.
// 환자 앱 묶음의 자기 계산과 따로 보여 준다(지침이 바뀌거나 끝난 칸은 '변경·종료'). 환자 표시는 자기보고이며 실제 복약 확인이 아니다.
export function AdherenceServer({ patientId, from, to, api }) {
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    if (!patientId || !from || !to || !api?.adherence) return
    let live = true
    api.adherence(patientId, from.slice(0, 10), to.slice(0, 10)).then((r) => live && setRes(r)).catch((e) => live && setErr(e?.code || 'LOAD_FAILED'))
    return () => { live = false }
  }, [patientId, from, to, api])
  if (err) return <p className="muted">서버 일정 대조를 불러오지 못했습니다({err}).</p>
  if (!res) return null
  const by = new Map()
  for (const d of res.days || []) {
    const x = by.get(d.guideline_id) || { plain: d.plain, state: d.guideline_state, planned: 0, done: 0, notDone: 0, unchecked: 0, changed: 0 }
    x.planned += d.planned; x.done += d.done_reported; x.notDone += d.not_done_reported; x.unchecked += d.unchecked; x.changed += d.changed
    by.set(d.guideline_id, x)
  }
  if (!by.size) return <p className="muted" data-testid="adh-server-empty">이 기간에 서버 일정이 있는 관리 지침이 없습니다.</p>
  return (
    <table className="tl-sym" data-testid="adh-server">
      <caption className="muted">서버 일정 대조(의사 승인 지침 기준) · {res.note}</caption>
      <thead><tr><th>지침</th><th>예정</th><th>했다고 표시</th><th>안 했다고 표시</th><th>표시 없음</th><th>변경·종료</th></tr></thead>
      <tbody>{[...by.entries()].map(([gid, x]) => (
        <tr key={gid}><th scope="row">{x.plain}{x.state === 'ENDED_BY_DOCTOR' ? ' (종료)' : ''}</th><td className="num">{x.planned}</td><td className="num">{x.done}</td><td className="num">{x.notDone}</td><td className="num">{x.unchecked}</td><td className="num">{x.changed}</td></tr>))}
      </tbody>
    </table>
  )
}
