// 진료 전: 실제 환자 앱(친구 앱) 연결. 1회용 연결 코드 → 환자 앱이 입력 → 환자 앱이 보낸 구조화 진료 전 기록을 받아 진료에 쓴다.
// 치료 기간 기록(재방문 전 환자 앱이 보냄)도 여기서 받는다. 모두 환자 자기보고이며 의료진 확인 전이다.
import { useEffect, useState } from 'react'
import { linkApi } from '../api/integrationClient.js'
import { handoffToPrevisit } from './previsitImport.js'

export default function LinkPanel({ patient, onUsePrevisit, usedHandoffId, api = linkApi }) {
  const [code, setCode] = useState(null)
  const [st, setSt] = useState(null)
  const [pv, setPv] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    let stop = false
    let timer
    const tick = async () => {
      try {
        const [s, p] = await Promise.all([api.status(patient.id), api.previsit(patient.id)])
        if (stop) return
        setSt(s)
        setPv(p.latest || null)
        setErr(null)
      } catch (e) { if (!stop) setErr(e?.code || 'NETWORK_ERROR') }
      if (!stop) timer = setTimeout(tick, 2000)
    }
    tick()
    return () => { stop = true; clearTimeout(timer) }
  }, [patient.id, api])
  const make = async () => {
    try { setCode(await api.makeCode(patient.id)) } catch (e) { setErr(e?.code || 'CODE_FAILED') }
  }
  const view = pv ? handoffToPrevisit(pv.handoff, pv.received_at) : null
  return (
    <section className="lk" aria-label="환자 앱 연결">
      <div className="lk-head">
        <h2>환자 앱 연결</h2>
        <span className="lk-st" data-on={st?.linked || undefined}>{st?.linked ? `연결됨 · 기기 ${st.devices.length}대` : '연결 안 됨'}</span>
        {st?.linked && api.revoke && <button type="button" className="cs-btn cs-btn--quiet" onClick={() => api.revoke(patient.id).catch((e) => setErr(e?.code || 'REVOKE_FAILED'))}>연결 해제</button>}
      </div>
      <div className="lk-code">
        <button type="button" className="cs-btn" onClick={make}>연결 코드 만들기</button>
        {code && <span>환자 앱의 '병원 연결'에 입력: <b className="lk-codev num">{code.code}</b> <span className="muted">15분 안에 1번만</span></span>}
      </div>
      {err && <p className="cs-error" role="alert">서버 연결 실패({err})</p>}
      {view ? (
        <div className="lk-pv">
          <p><b>환자 앱 진료 전 기록 도착</b> <span className="muted num">{new Date(pv.received_at).toLocaleString('ko-KR')}</span></p>
          <p className="muted">기록 {view.record_count}개 · 증상 관찰 {view.timeline.length}개(있음 {view.timeline.filter((e) => !['없음', '없어짐', '불확실', '과거에 있었음'].includes(e.change)).length}, 없음 {view.timeline.filter((e) => e.change === '없음' || e.change === '없어짐').length}, 불확실 {view.timeline.filter((e) => e.change === '불확실').length}{view.timeline.some((e) => e.change === '과거에 있었음') ? `, 과거에 있었음 ${view.timeline.filter((e) => e.change === '과거에 있었음').length}` : ''}) · 약 {view.medications.length} · 알레르기 {view.allergies.length} · 과거력 {view.medical_history.length}{view.others_symptoms.length ? ` · 다른 사람 증상 ${view.others_symptoms.length}(환자 소견 아님)` : ''}</p>
          {pv.summary_text && (
            <details className="lk-sum"><summary>환자 앱 '진료 전 요약' 원문 보기(환자가 본 그대로, 다시 분석하지 않음)</summary><pre>{pv.summary_text}</pre></details>
          )}
          {usedHandoffId === view.handoff_id ? <p className="lk-used">이 기록을 진료에 쓰는 중입니다</p> : <button type="button" className="cs-btn cs-btn--primary" onClick={() => onUsePrevisit(view)}>이 기록으로 진료 준비</button>}
        </div>
      ) : <p className="muted">환자 앱에서 '진료 전 기록 보내기'를 누르면 여기에 도착합니다. 받기 전에는 합성 사전 입력을 씁니다.</p>}
    </section>
  )
}
