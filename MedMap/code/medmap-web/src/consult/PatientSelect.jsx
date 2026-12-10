import { useState } from 'react'
import CorrectionForm from './Correction.jsx'
// 진료 시작: 오늘 진료 대기 목록 → 환자 기본 정보·과거력·사전 입력. 합성 환자만.
import { PATIENTS, SCENARIO_COPD_PE } from './scenario.js'
import { previsitFindings } from './session.js'
import ExplainPanel from './ExplainPanel.jsx'
import SymptomCourse from './SymptomCourse.jsx'

const sexKo = (s) => (s === 'M' ? '남' : s === 'F' ? '여' : '')

export function PatientList({ onSelect }) {
  return (
    <section className="cs-page" aria-labelledby="cs-list-title">
      <div className="cs-pagehead"><h1 id="cs-list-title">오늘 진료 대기</h1><span className="cs-flag cs-flag--sim">합성 환자</span></div>
      <table className="cs-table">
        <thead><tr><th>환자</th><th>나이·성별</th><th>기존 질환</th><th>사전 입력</th><th /></tr></thead>
        <tbody>
          {PATIENTS.map((p) => {
            const open = Boolean(p.previsit)
            return (
              <tr key={p.id} data-open={open} onClick={open ? () => onSelect(p) : undefined}>
                <td><strong>{p.name}</strong> <span className="muted num">{p.id}</span></td>
                <td className="num">{p.age}세 {sexKo(p.sex)}</td>
                <td>{p.known_conditions.map((k) => k.label).join(', ')}</td>
                <td>{open ? `도착 (${p.previsit.received_at})` : '없음'}</td>
                <td style={{ textAlign: 'right' }}>
                  {open ? <button type="button" className="cs-btn" onClick={(e) => { e.stopPropagation(); onSelect(p) }}>열기</button> : <span className="muted">시연 대본 없음</span>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </section>
  )
}

const KIND_KO = { FIRST: '초진', RESULT: '결과 확인', REVISIT: '경과 재진' }

// 저장된 방문 기록(서버). visits = /v1/integration/visits/{id} 의 visits, 또는 오류.
function VisitHistory({ visits, patient, onChanged }) {
  const [open, setOpen] = useState(null)
  if (visits.status === 'loading') return <p className="cs-empty">방문 기록을 불러오는 중입니다.</p>
  if (visits.status === 'error') return <p className="cs-error" role="alert">방문 기록을 불러오지 못했습니다({visits.error}). 재방문 시연은 기록이 있어야 시작할 수 있습니다.</p>
  if (!visits.list.length) return <p className="cs-empty">MedMap 에 저장된 방문 기록이 없습니다. 첫 진료를 마치고 저장하면 여기에 쌓입니다.</p>
  return (
    <>
    <table className="cs-table cs-table--tight">
      <thead><tr><th>회차</th><th>날짜</th><th>구분</th><th>의사 판단</th><th>환자 기록</th><th /></tr></thead>
      <tbody>
        {visits.list.map((v) => (
          <tr key={v.visit_id}>
            <td className="num">{v.visit_no}</td>
            <td className="num">{v.date}</td>
            <td>{KIND_KO[v.kind]}</td>
            <td>{v.doctor?.content?.statements?.map((s) => `${s.label}(${s.certainty_ko})`).join(', ') || '없음'}</td>
            <td>{v.patient ? `저장됨 ${v.patient.n_versions}판` : '없음'}{v.doctor?.content?.corrections?.length ? ` · 정정 ${v.doctor.content.corrections.length}` : ''}</td>
            <td><button type="button" className="cs-btn cs-btn--quiet" onClick={() => setOpen(open === v.visit_id ? null : v.visit_id)}>정정·결과 추가</button>
              {v.patient && <a className="cs-btn cs-btn--quiet" href={`/v1/integration/visits/${encodeURIComponent(patient.id)}/${encodeURIComponent(v.visit_id)}/fhir`} download={`${patient.id}_${v.visit_id}_fhir.json`} data-testid="fhir-export" title="의사 승인 환자 기록을 HL7 FHIR R4 Bundle 로 내보내기">FHIR 내보내기</a>}</td>
          </tr>
        ))}
      </tbody>
    </table>
    {open && <CorrectionForm patient={patient} visit={visits.list.find((v) => v.visit_id === open)} onDone={onChanged} />}
    </>
  )
}

export function PatientChart({ patient, onStart, onBack, visits = { status: 'ok', list: [] }, options = { FIRST_SAME_DAY: true, FIRST_ORDER: true }, top = null, onVisitsChanged }) {
  const [date, setDate] = useState('') // 비우면 시연 기본 날짜(초진 12/6, 결과 확인 12/7, 재진 12/13)
  return (
    <section className="cs-page" aria-labelledby="cs-chart-title">
      <div className="cs-pagehead">
        <h1 id="cs-chart-title">{patient.name}, {patient.age}세 {sexKo(patient.sex)}</h1>
        <span className="cs-flag cs-flag--sim">합성 환자</span>
      </div>
      {top}
      <div className="cs-chart">
        <section>
          <h2>기록</h2>
          <dl className="cs-dl">
            <dt>기존 질환</dt>
            <dd>{patient.known_conditions.map((k) => <div key={k.label}><strong>{k.label}</strong>, {k.since} 진단. {k.note}</div>)}</dd>
            <dt>과거력</dt><dd>{patient.history.join(', ')}</dd>
            <dt>복용 약</dt><dd>{patient.medications.join(', ')}</dd>
            <dt>알레르기</dt><dd>{patient.allergies}</dd>
            <dt>지난 진료</dt><dd>{patient.last_visit}</dd>
            {(patient.prior_tests || []).length > 0 && <><dt>이전 검사</dt><dd>{patient.prior_tests.map((t) => <div key={t.label}>{t.date} {t.label}: {t.value}</div>)}</dd></>}
          </dl>
        </section>
        <section>
          <h2>지금 상태</h2>
          <ul className="cs-previsit">
            {[...previsitFindings(patient).values()].map((f) => (
              <li key={f.id}><strong>{f.label}</strong><span>{f.status === 'UNCERTAIN' ? '잘 모르겠다고 함' : f.status === 'ABSENT' ? '없음' : [f.baseline ? '평소부터 있음' : '있음', f.onset, f.intensity != null ? `점수 ${f.intensity}` : null].filter(Boolean).join(', ')}</span>
                <em className={f.engine ? 'cs-tag cs-tag--engine' : 'cs-tag'} data-testid="previsit-engine">{f.status === 'UNCERTAIN' ? '판단에 안 씀' : f.engine ? '판단 엔진 입력' : '엔진 미반영'}</em>
                {f.implied_from && <span className="muted">'{f.implied_from}' 기록에서</span>}
                {f.symptom && f.symptom !== f.label && !f.implied_from && <span className="muted">환자 표현 '{f.symptom}'</span>}</li>
            ))}
          </ul>
        </section>
        <section className="cs-chart__wide">
          <div className="cs-block__head"><h2>증상 설명 조합</h2><span className="muted">가장 적은 질환으로 설명 · 동반 질환 검토</span></div>
          <ExplainPanel findings={[...previsitFindings(patient).values()]} preferLabels={(patient.known_conditions || []).map((k) => k.label)} />
        </section>
        <section className="cs-chart__wide">
          <div className="cs-block__head"><h2>MedMap 방문 기록</h2><span className="muted">서버 저장본</span></div>
          <VisitHistory visits={visits} patient={patient} onChanged={onVisitsChanged} />
        </section>
        <section className="cs-chart__wide">
          <div className="cs-block__head"><h2>증상 경과</h2><span className="muted">{patient.previsit?.from_app ? `환자 앱 구조화 기록, ${new Date(patient.previsit.received_at).toLocaleString('ko-KR')} 받음` : `합성 사전 입력, ${patient.previsit?.received_at} 받음`}</span></div>
          <SymptomCourse timeline={patient.previsit?.timeline} findings={previsitFindings(patient)} transcript={[]} today={patient.previsit?.from_app ? new Date().toLocaleDateString('sv-SE') : SCENARIO_COPD_PE.as_of_date} />
        </section>
      </div>
      <div className="cs-actions">
        <button type="button" className="cs-btn" onClick={onBack}>목록으로</button>
        <label className="vs-date"><span>방문 날짜</span><input type="date" value={date} min={options.lastDate || undefined} onChange={(e) => setDate(e.target.value)} aria-label="방문 날짜" /></label>
        <div className="vs-start" role="group" aria-label="방문 시작">
          <button type="button" className="cs-btn cs-btn--primary" onClick={() => onStart('FIRST_SAME_DAY', date)}>초진(당일 검사·결과)</button>
          <button type="button" className="cs-btn" onClick={() => onStart('FIRST_ORDER', date)}>초진(검사 의뢰 후 귀가)</button>
          <button type="button" className="cs-btn" onClick={() => onStart('RESULT', date)} disabled={!options.RESULT} title={options.RESULT ? '' : '지난 방문에 결과 대기·미시행 검사가 있어야 합니다'}>검사 결과 확인 방문</button>
          <button type="button" className="cs-btn" onClick={() => onStart('REVISIT', date)} disabled={!options.REVISIT} title={options.REVISIT ? '' : '지난 방문 기록이 있어야 합니다'}>경과 재진</button>
        </div>
      </div>
    </section>
  )
}
