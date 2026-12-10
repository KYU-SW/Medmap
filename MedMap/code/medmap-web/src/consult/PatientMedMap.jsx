// 환자 MedMap 화면 틀: 의사가 보낸 검사 설명(진료 중) + 방문별 진료 기록(저장된 것, 최신이 위).
// 의사 화면의 '환자 화면 미리보기'와 실제 환자 화면(#/share)이 이 틀 하나를 같이 쓴다. 미리보기 초안은 '아직 보내지 않음'으로만 보인다.
import { PatientRecordView } from './PatientRecord.jsx'
import { PatientShareCard } from './ShareView.jsx'

export default function PatientMedMapFrame({ patientName, records = [], draft = null, liveTest = null, loading = false, error = null }) {
  const list = [...(draft ? [{ draft: true, record: draft }] : []), ...records.map((r) => ({ draft: false, record: r }))]
  return (
    <div className="pm">
      <header className="pm-head">
        <span className="pm-brand">내 MedMap</span>
        {patientName && <span className="pm-who">{patientName} 님</span>}
      </header>
      {liveTest && (
        <section className="pm-live" aria-label="의사가 보낸 검사 설명">
          <PatientShareCard testKey={liveTest.key} decided={liveTest.decided} onDecide={liveTest.onDecide} onSendSymptoms={liveTest.onSendSymptoms} symptomSend={liveTest.symptomSend} decideSend={liveTest.decideSend} />
        </section>
      )}
      <section className="pm-records" aria-label="진료 기록">
        <h2 className="pm-h">진료 기록</h2>
        {loading && <p className="pm-empty">불러오는 중입니다.</p>}
        {error && <p className="cs-error" role="alert">기록을 불러오지 못했습니다({error}).</p>}
        {!loading && !error && !list.length && <p className="pm-empty">아직 받은 진료 기록이 없습니다. 진료가 끝나면 의사가 확인한 기록이 여기에 쌓입니다.</p>}
        {list.map((x, i) => (
          <details key={`${x.draft ? 'draft' : 'saved'}-${x.record.visit.visit_id}`} className="pm-item" open={i === 0} data-draft={x.draft || undefined}>
            <summary>
              <span className="num">{x.record.visit.date_ko}</span>
              <span>{{ FIRST: '첫 진료', RESULT: '검사 결과', REVISIT: '다시 온 진료' }[x.record.visit.kind] || '진료'}</span>
              {x.draft && <span className="pm-draft">미리보기, 아직 보내지 않음</span>}
            </summary>
            <PatientRecordView record={x.record} />
          </details>
        ))}
      </section>
    </div>
  )
}
