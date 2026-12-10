// 진료 마무리: 질환 상태 + 진료 후 관리 지침(구조화). 값은 모두 담당 의사가 입력·승인한 것만 쓴다.
// 질환명만 보고 약·용량·운동 제한·재방문 기준을 만들지 않는다. '시연용 예시 채우기'는 가상 진료 계획이며 표시가 남는다.
import { useState } from 'react'
import friendSymptoms from './friendSymptoms.json'
import { CONDITION_STATUS_KO } from './conditions.js'

export const GUIDE_TYPE_KO = { MED: '약 복용', LIFESTYLE: '생활관리', REVISIT: '재방문 일정', CONDITIONAL: '조건부 재방문', EMERGENCY: '응급 안내' }
export const LIFE_KIND_KO = { DO: '해야 할 것', DONT: '하지 말 것', EXERCISE: '운동', DIET: '식사', SLEEP: '수면·휴식', DAILY: '일상생활' }
export const COND_KIND_KO = { FEVER_AT: '체온이 기준 이상', NEW_SYMPTOM: '새 증상이 생김', WORSENING: '기존 증상이 심해짐', NO_IMPROVEMENT: '정한 기간이 지나도 낫지 않음', MED_SIDE_EFFECT: '약 관련 이상 증상' }
export const ACTION_KO = { VISIT: '병원에 다시 오기', CALL: '담당 의료진에게 문의', EMERGENCY: '바로 119 또는 응급실' }

let seq = 0
const newId = (visitId) => `G-${visitId.slice(2, 10)}-${Date.now().toString(36)}${(seq += 1)}`

// 환자에게 보일 쉬운 설명: 의사가 입력한 값만 이어 붙인다(새 내용 없음)
export function plainOf(g) {
  if (g.type === 'MED') return `${g.med.name} ${g.med.dose}${g.med.unit}, 하루 ${g.med.per_day}번${g.med.times.length ? ` (${g.med.times.join(', ')})` : ''}${g.end ? `, ${g.end}까지` : ''}${g.med.note ? `. ${g.med.note}` : ''}`
  if (g.type === 'LIFESTYLE') return g.text
  if (g.type === 'REVISIT') return `${g.revisit.date}에 다시 오세요${g.revisit.purpose ? `. ${g.revisit.purpose}` : ''}${g.revisit.tests ? `. 검사: ${g.revisit.tests}` : ''}${g.revisit.prep ? `. 준비: ${g.revisit.prep}` : ''}`
  if (g.type === 'CONDITIONAL') {
    const c = g.condition
    const when = c.kind === 'FEVER_AT' ? `체온이 ${c.value}${c.unit} 이상이면` : c.kind === 'NEW_SYMPTOM' ? `${c.symptoms.join(', ')}이(가) 새로 생기면` : c.kind === 'WORSENING' ? `${c.symptoms.join(', ')}이(가) 더 심해지면` : c.kind === 'NO_IMPROVEMENT' ? `${c.days}일이 지나도 ${c.symptoms.join(', ')}이(가) 낫지 않으면` : `약을 먹고 ${c.symptoms.join(', ')}이(가) 생기면`
    return `${when} ${ACTION_KO[g.action]}`
  }
  if (g.type === 'EMERGENCY') return `${g.condition.symptoms.join(', ')}${g.text ? `, ${g.text}` : ''} → ${ACTION_KO.EMERGENCY}`
  return g.text || ''
}

const blank = (type, ctx) => ({
  id: newId(ctx.visit.visit_id), patient_id: ctx.patientId, visit_id: ctx.visit.visit_id, related: ctx.related[0] || '', type,
  text: '', start: ctx.visit.date, end: '', repeat: type === 'MED' ? 'DAILY' : 'NONE', reminder: type === 'MED',
  med: { name: '', dose: '', unit: 'mg', per_day: 1, times: ['08:00'], note: '' },
  life_kind: 'DO', revisit: { date: '', purpose: '', tests: '', prep: '' },
  condition: { kind: type === 'EMERGENCY' ? 'NEW_SYMPTOM' : 'FEVER_AT', value: '', unit: '°C', symptoms: [], days: '' },
  action: type === 'EMERGENCY' ? 'EMERGENCY' : 'VISIT', approved: false, created_at: new Date().toISOString(), approved_at: null, history: [], active: true, demo: false,
})

export function validGuide(g) {
  if (g.type === 'MED') return g.med.name && g.med.dose && Number(g.med.per_day) > 0
  if (g.type === 'LIFESTYLE') return Boolean(g.text.trim())
  if (g.type === 'REVISIT') return Boolean(g.revisit.date)
  if (g.type === 'CONDITIONAL') return g.condition.kind === 'FEVER_AT' ? Number(g.condition.value) > 30 && Number(g.condition.value) < 45 : g.condition.kind === 'NO_IMPROVEMENT' ? g.condition.symptoms.length > 0 && Number(g.condition.days) > 0 : g.condition.symptoms.length > 0
  if (g.type === 'EMERGENCY') return g.condition.symptoms.length > 0
  return false
}

// 시연용 가상 진료 계획(가상 환자 김○○, 폐색전증 치료 가정). 실제 처방·지침이 아니다 — demo:true 로 저장·표시.
export function demoPlan(ctx) {
  const mk = (type, patch) => ({ ...blank(type, ctx), ...patch, demo: true })
  return [
    mk('MED', { related: '폐색전증', end: '', med: { name: '(가상) 항응고제 A', dose: '1', unit: '정', per_day: 2, times: ['08:00', '20:00'], note: '시연용 가상 처방' } }),
    mk('LIFESTYLE', { related: '폐색전증', life_kind: 'DONT', text: '오래 같은 자세로 앉아 있지 않기(시연용 예시)' }),
    mk('REVISIT', { related: '폐색전증', revisit: { date: '', purpose: '약이 잘 맞는지 확인(시연용 예시)', tests: '', prep: '' } }),
    mk('CONDITIONAL', { related: '폐색전증', condition: { kind: 'FEVER_AT', value: '38', unit: '°C', symptoms: [], days: '' }, action: 'CALL' }),
    mk('CONDITIONAL', { related: '폐색전증', condition: { kind: 'WORSENING', value: '', unit: '', symptoms: ['호흡곤란'], days: '' }, action: 'VISIT' }),
    mk('EMERGENCY', { related: '폐색전증', condition: { kind: 'NEW_SYMPTOM', value: '', unit: '', symptoms: ['객혈'], days: '' }, text: '갑자기 숨이 많이 차면' }),
  ]
}

function SymptomPicker({ value, onChange, id }) {
  const [draft, setDraft] = useState('')
  const add = () => { const v = draft.trim(); if (v && !value.includes(v)) onChange([...value, v]); setDraft('') }
  return (
    <span className="cp-sym">
      {value.map((s) => <button type="button" key={s} className="cp-chip" onClick={() => onChange(value.filter((x) => x !== s))} aria-label={`${s} 빼기`}>{s} ×</button>)}
      <input list={`${id}-list`} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add() } }} placeholder="증상(환자 앱 어휘)" aria-label="증상 추가" />
      <datalist id={`${id}-list`}>{friendSymptoms.names.map((n) => <option key={n} value={n} />)}</datalist>
      <button type="button" className="cs-btn cs-btn--quiet" onClick={add}>추가</button>
    </span>
  )
}

function GuideRow({ g, onChange, onRemove, related }) {
  const set = (patch) => onChange({ ...g, ...patch, approved: false, approved_at: null })
  const setMed = (patch) => set({ med: { ...g.med, ...patch } })
  const setCond = (patch) => set({ condition: { ...g.condition, ...patch } })
  const ok = validGuide(g)
  return (
    <li className="cp-row" data-approved={g.approved || undefined}>
      <div className="cp-row__head">
        <b>{GUIDE_TYPE_KO[g.type]}</b>
        {g.demo && <span className="cp-demo">시연용 가상 계획</span>}
        <label>관련 <select value={g.related} onChange={(e) => set({ related: e.target.value })}>{related.map((r) => <option key={r} value={r}>{r}</option>)}<option value="">(전체)</option></select></label>
        <button type="button" className="cs-btn cs-btn--quiet" onClick={onRemove}>빼기</button>
      </div>
      {g.type === 'MED' && (
        <div className="cp-grid">
          <label>약 이름<input value={g.med.name} onChange={(e) => setMed({ name: e.target.value })} /></label>
          <label>1회 양<input value={g.med.dose} onChange={(e) => setMed({ dose: e.target.value })} /></label>
          <label>단위<input value={g.med.unit} onChange={(e) => setMed({ unit: e.target.value })} /></label>
          <label>하루 횟수<input type="number" min="1" max="6" value={g.med.per_day} onChange={(e) => setMed({ per_day: Number(e.target.value) })} /></label>
          <label>복용 시각(쉼표)<input value={g.med.times.join(', ')} onChange={(e) => setMed({ times: e.target.value.split(',').map((x) => x.trim()).filter(Boolean) })} /></label>
          <label>시작<input type="date" value={g.start} onChange={(e) => set({ start: e.target.value })} /></label>
          <label>종료<input type="date" value={g.end} onChange={(e) => set({ end: e.target.value })} /></label>
          <label className="cp-wide">추가 주의사항(의사 승인)<input value={g.med.note} onChange={(e) => setMed({ note: e.target.value })} /></label>
        </div>
      )}
      {g.type === 'LIFESTYLE' && (
        <div className="cp-grid">
          <label>종류<select value={g.life_kind} onChange={(e) => set({ life_kind: e.target.value })}>{Object.entries(LIFE_KIND_KO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="cp-wide">안내(쉬운 말)<input value={g.text} onChange={(e) => set({ text: e.target.value })} /></label>
          <label>시작<input type="date" value={g.start} onChange={(e) => set({ start: e.target.value })} /></label>
          <label>종료<input type="date" value={g.end} onChange={(e) => set({ end: e.target.value })} /></label>
        </div>
      )}
      {g.type === 'REVISIT' && (
        <div className="cp-grid">
          <label>날짜<input type="date" value={g.revisit.date} onChange={(e) => set({ revisit: { ...g.revisit, date: e.target.value } })} /></label>
          <label className="cp-wide">목적<input value={g.revisit.purpose} onChange={(e) => set({ revisit: { ...g.revisit, purpose: e.target.value } })} /></label>
          <label>필요한 검사<input value={g.revisit.tests} onChange={(e) => set({ revisit: { ...g.revisit, tests: e.target.value } })} /></label>
          <label>준비할 것<input value={g.revisit.prep} onChange={(e) => set({ revisit: { ...g.revisit, prep: e.target.value } })} /></label>
        </div>
      )}
      {(g.type === 'CONDITIONAL' || g.type === 'EMERGENCY') && (
        <div className="cp-grid">
          {g.type === 'CONDITIONAL' && <label>조건<select value={g.condition.kind} onChange={(e) => setCond({ kind: e.target.value })}>{Object.entries(COND_KIND_KO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>}
          {g.condition.kind === 'FEVER_AT' && g.type === 'CONDITIONAL' ? (
            <label>기준 체온<input type="number" step="0.1" value={g.condition.value} onChange={(e) => setCond({ value: e.target.value, unit: '°C' })} /> °C</label>
          ) : (
            <label className="cp-wide">증상<SymptomPicker id={g.id} value={g.condition.symptoms} onChange={(v) => setCond({ symptoms: v })} /></label>
          )}
          {g.condition.kind === 'NO_IMPROVEMENT' && <label>기간(일)<input type="number" min="1" value={g.condition.days} onChange={(e) => setCond({ days: e.target.value })} /></label>}
          {g.type === 'CONDITIONAL' && <label>해당하면<select value={g.action} onChange={(e) => set({ action: e.target.value })}><option value="VISIT">{ACTION_KO.VISIT}</option><option value="CALL">{ACTION_KO.CALL}</option></select></label>}
          {g.type === 'EMERGENCY' && <label className="cp-wide">덧붙일 말<input value={g.text} onChange={(e) => set({ text: e.target.value })} /></label>}
        </div>
      )}
      <div className="cp-row__foot">
        <label className="cp-remind"><input type="checkbox" checked={g.reminder} onChange={(e) => set({ reminder: e.target.checked, repeat: e.target.checked ? 'DAILY' : 'NONE' })} /> 매일 알림</label>
        <span className="cp-plain">환자에게: {ok ? plainOf(g) : <em>필수 값을 채워 주세요</em>}</span>
        <label className="cp-ok"><input type="checkbox" checked={g.approved} disabled={!ok} onChange={(e) => onChange({ ...g, approved: e.target.checked, approved_at: e.target.checked ? new Date().toISOString() : null })} /> 승인</label>
      </div>
    </li>
  )
}

export function ConditionEditor({ conditions, onChange }) {
  return (
    <table className="cp-cond">
      <thead><tr><th>질환</th><th>상태</th><th>변경 이유</th></tr></thead>
      <tbody>
        {conditions.map((c, i) => (
          <tr key={c.label}>
            <th scope="row">{c.label}{c.prevStatus && c.prevStatus !== c.status ? <small>이전 {CONDITION_STATUS_KO[c.prevStatus]}</small> : null}</th>
            <td><select aria-label={`${c.label} 상태`} value={c.status} onChange={(e) => onChange(conditions.map((x, j) => (j === i ? { ...x, status: e.target.value } : x)))}>{Object.entries(CONDITION_STATUS_KO).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
            <td><input aria-label={`${c.label} 변경 이유`} value={c.reason || ''} onChange={(e) => onChange(conditions.map((x, j) => (j === i ? { ...x, reason: e.target.value } : x)))} placeholder={c.prevStatus && c.prevStatus !== c.status ? '바꾼 이유(필수)' : ''} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// prior: 지난 방문에서 승인돼 지금 적용 중인 지침(환자 공개 기록). 유지·종료를 정한다(삭제하지 않고 종료 기록).
export default function CarePlanEditor({ guides, onChange, ctx, prior = [], priorActions = {}, onPriorAction }) {
  const add = (type) => onChange([...guides, blank(type, ctx)])
  return (
    <div className="cp">
      {prior.length > 0 && (
        <div className="cp-prior">
          <h3>지금 적용 중인 지난 지침</h3>
          <ul>
            {prior.map((g) => (
              <li key={g.id}>
                <span><b>{GUIDE_TYPE_KO[g.type]}</b> {g.plain}{g.demo ? ' (시연용)' : ''} <span className="muted">{g.visit_date} · {g.related || '전체'}</span></span>
                <select aria-label="지난 지침 처리" value={priorActions[g.id] || 'KEEP'} onChange={(e) => onPriorAction(g.id, e.target.value)}>
                  <option value="KEEP">유지</option><option value="END">종료(치료 완료·중단)</option>
                </select>
              </li>
            ))}
          </ul>
        </div>
      )}
      <ul className="cp-list">{guides.map((g, i) => <GuideRow key={g.id} g={g} related={ctx.related} onChange={(n) => onChange(guides.map((x, j) => (j === i ? n : x)))} onRemove={() => onChange(guides.filter((_, j) => j !== i))} />)}</ul>
      <div className="cp-add">
        {Object.entries(GUIDE_TYPE_KO).map(([k, v]) => <button key={k} type="button" className="cs-btn" onClick={() => add(k)}>+ {v}</button>)}
        <button type="button" className="cs-btn cs-btn--quiet" onClick={() => onChange([...guides, ...demoPlan(ctx)])}>시연용 예시 채우기(가상 계획, 승인 필요)</button>
      </div>
    </div>
  )
}
