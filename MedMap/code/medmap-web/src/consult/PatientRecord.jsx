// 환자용 진료 기록 화면(쉬운 말). 의사 미리보기·환자 MedMap 화면·인쇄가 모두 이 부품 하나를 쓴다.
// 입력은 record.js buildPatientRecord 가 만든 기준 데이터(또는 서버에 저장된 같은 객체) 그대로.
const GROUP = [
  ['MED', '약 먹는 법'], ['LIFESTYLE', '생활 속에서 지킬 것'], ['CONDITIONAL', '이럴 때는 병원에 다시 오거나 문의하세요'], ['EMERGENCY', '이럴 때는 바로 119 또는 응급실'],
]
const LIFE_KO = { DO: '해 주세요', DONT: '하지 마세요', EXERCISE: '운동', DIET: '식사', SLEEP: '수면·휴식', DAILY: '일상생활' }

// 의사가 승인한 관리 지침(쉬운 말). 문장은 의사가 입력한 값으로만 만든 plain.
export function CarePlanView({ plan }) {
  const gs = plan.guidelines || []
  return (
    <section className="pr-plan">
      <h3>의사가 정해 준 관리 방법</h3>
      {plan.demo && <p className="pr-demo">시연용 가상 진료 계획입니다. 실제 처방이 아닙니다.</p>}
      {GROUP.map(([type, title]) => {
        const items = gs.filter((g) => g.type === type)
        if (!items.length) return null
        return (
          <div key={type} className="pr-plan__grp" data-type={type}>
            <h4>{title}</h4>
            <ul className="pr-list pr-list--plain">{items.map((g) => <li key={g.id}>{type === 'LIFESTYLE' ? <b>{LIFE_KO[g.life_kind]} </b> : null}{g.plain}{g.related ? <span className="pr-rel"> · {g.related}</span> : null}</li>)}</ul>
          </div>
        )
      })}
      {gs.filter((g) => g.type === 'REVISIT').map((g) => <p key={g.id} className="pr-next"><b>다음 진료</b> {g.plain}</p>)}
    </section>
  )
}

const KIND_KO = { FIRST: '첫 진료', RESULT: '검사 결과 들으러 온 진료', REVISIT: '다시 온 진료' }

export function PatientRecordView({ record, compact = false }) {
  if (!record) return null
  const r = record
  return (
    <article className="pr" data-compact={compact || undefined} aria-label={`${r.visit.date_ko} 진료 기록`}>
      <header className="pr-head">
        <p className="pr-kicker">{r.visit.date_ko} · {KIND_KO[r.visit.kind] || '진료'}</p>
        <h2>{r.patient.name} 님의 진료 기록</h2>
        {r.reason && <p className="pr-reason">{r.reason}</p>}
      </header>

      {r.known?.some((k) => k.plain) && (
        <section>
          <h3>원래 있던 병</h3>
          <ul className="pr-list">{r.known.map((k) => <li key={k.name}><b>{k.name}</b>{k.plain && <p>{k.plain}</p>}</li>)}</ul>
        </section>
      )}

      {(r.updates || []).length > 0 && (
        <section className="pr-updates">
          <h3>진료 뒤에 바뀐 내용</h3>
          <ul className="pr-list pr-list--plain">{r.updates.map((u) => <li key={u.at}>{u.text}</li>)}</ul>
        </section>
      )}

      {r.symptoms.length > 0 && (
        <section>
          <h3>말씀하신 증상</h3>
          <ul className="pr-list">{r.symptoms.map((s) => <li key={s.name}><b>{s.name}</b>{s.detail ? <span>{s.detail}</span> : null}</li>)}</ul>
        </section>
      )}

      {r.confirmed.length > 0 && (
        <section className="pr-confirmed">
          <h3>오늘 확인된 것</h3>
          <ul className="pr-list">
            {r.confirmed.map((c) => <li key={c.name}><b>{c.name}</b><span className="pr-tag" data-stage="confirmed">{c.stage}</span>{c.plain && <p>{c.plain}</p>}
              {(c.reasons || []).length > 0 && <div className="pr-why"><span>이렇게 판단했어요</span><ul>{c.reasons.map((x) => <li key={x}>{x}</li>)}</ul></div>}</li>)}
          </ul>
        </section>
      )}

      {r.health_map && r.health_map.diseases.length > 0 && (
        <section className="hm" data-testid="health-map">
          <h3>내 건강 지도</h3>
          <p className="pr-lead">{r.health_map.note}</p>
          {r.health_map.diseases.map((d) => (
            <div key={d.name} className="hm-row">
              <div className="hm-col">
                <span className="hm-h">내 증상·검사</span>
                {d.symptoms.map((x) => <div key={x.name} className="hm-node"><b>{x.name}</b><span>{x.link_ko}</span></div>)}
                {d.tests.map((x) => <div key={x.title} className="hm-node"><b>{x.title}</b><span>{x.result}</span></div>)}
                {!d.symptoms.length && !d.tests.length && <div className="hm-node hm-node--empty">지식상 연결된 증상·검사 결과가 없어요</div>}
              </div>
              <div className="hm-arrow" aria-hidden="true">↓</div>
              <div className="hm-col"><span className="hm-h">{d.kind_ko || '의사가 확인한 병'}</span><div className="hm-node hm-node--dx"><b>{d.name}</b>{d.plain && <span>{d.plain}</span>}</div></div>
              <div className="hm-arrow" aria-hidden="true">↓</div>
              <div className="hm-col">
                <span className="hm-h">관리 방법</span>
                {d.guidelines.map((g) => <div key={g.id} className="hm-node"><b>{g.plain}</b></div>)}
                {!d.guidelines.length && <div className="hm-node hm-node--empty">의사가 정한 관리 지침이 아직 없어요</div>}
              </div>
            </div>))}
          {r.health_map.other_symptoms.length > 0 && <p className="pr-lead">이번에 확인된 병과 지식상 연결이 확인되지 않은 증상: {r.health_map.other_symptoms.join(', ')}. 진료 때 의사와 이야기해 주세요.</p>}
        </section>
      )}

      {r.unconfirmed.length > 0 && (
        <section>
          <h3>아직 확인 중인 것</h3>
          <p className="pr-lead">아직 정해진 것이 아닙니다. 검사 결과와 진료를 거쳐 의사가 알려 드립니다.</p>
          <ul className="pr-list">
            {r.unconfirmed.map((c) => <li key={c.name}><b>{c.name}</b><span className="pr-tag">{c.stage}</span>{c.plain && <p>{c.plain}</p>}</li>)}
          </ul>
        </section>
      )}

      {(r.ruled_out || []).length > 0 && (
        <section>
          <h3>아닌 것으로 확인된 것</h3>
          <ul className="pr-list">{r.ruled_out.map((c) => <li key={c.name}><b>{c.name}</b><span className="pr-tag">{c.stage}</span>{c.plain && <p>{c.plain}</p>}</li>)}</ul>
        </section>
      )}

      <section>
        <h3>검사</h3>
        {!r.tests.length ? <p>오늘 받은 검사가 없습니다.</p> : (
          <ul className="pr-tests">
            {r.tests.map((t) => (
              <li key={t.title}>
                <div className="pr-tests__top"><b>{t.title}</b><span className="pr-tag">{t.status}</span></div>
                {t.why && <p><span className="pr-k">왜 했나요</span>{t.why}</p>}
                {t.result && <p className="pr-result"><span className="pr-k">결과</span>{t.result.replace(/^[^:]+:\s*/, '')}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>

      {(r.treatment.length > 0 || r.medicines.length > 0) && (
        <section>
          <h3>치료와 약</h3>
          {r.treatment.length > 0 && <ul className="pr-list pr-list--plain">{r.treatment.map((x) => <li key={x}>{x}</li>)}</ul>}
          {r.medicines.length > 0 && (
            <>
              <h4>드실 약</h4>
              <ul className="pr-list pr-list--plain">{r.medicines.map((x) => <li key={x}>{x}</li>)}</ul>
            </>
          )}
        </section>
      )}

      {(r.conditions || []).length > 0 && (
        <section>
          <h3>내 병의 지금 상태</h3>
          <ul className="pr-list">{r.conditions.map((c) => <li key={c.name}><b>{c.name}</b><span>{c.status_ko}</span></li>)}</ul>
        </section>
      )}

      {r.care_plan && <CarePlanView plan={r.care_plan} />}

      {r.care.map((c) => (
        <section key={c.disease} className="pr-care">
          <h3>{c.disease}, 집에서 지킬 것</h3>
          <ul className="pr-list pr-list--plain">{c.doList.map((x) => <li key={x}>{x}</li>)}</ul>
          <h4>약을 먹는 동안</h4>
          <ul className="pr-list pr-list--plain">{c.whileOnMeds.map((x) => <li key={x}>{x}</li>)}</ul>
          <div className="pr-call">
            <h4>이럴 때는 바로 병원에 연락하세요</h4>
            <ul className="pr-list pr-list--plain">{c.callNow.map((x) => <li key={x}>{x}</li>)}</ul>
          </div>
        </section>
      ))}

      <section>
        <h3>다음 진료</h3>
        {r.next_visit ? <p className="pr-next"><b>{r.next_visit.date_ko}</b>{r.next_visit.reason ? `, ${r.next_visit.reason}` : ''}</p> : <p>담당 의사가 알려 드린 대로 따라 주세요.</p>}
      </section>

      {!r.care.length && <p className="pr-foot">증상이 갑자기 심해지거나 숨이 많이 차면 바로 병원에 연락하세요.</p>}
    </article>
  )
}
