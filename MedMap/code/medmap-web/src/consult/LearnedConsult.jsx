// 진료 화면의 '판단 검증 학습판' — 의사 판단(대상 5질환) 하나를 판단 검증 코어로 보내 학습판 결과(서버 MEDMAP_LEARNED90)를 받아 보여 준다.
// 누를 때만 요청(진료 중 자동 요청으로 화면을 늦추지 않음). 결과 카드는 판단 검증 화면과 같은 것.
import { useState } from 'react'
import { jvVerify } from '../api/integrationClient.js'
import { Learned90 } from '../verify/VerifyApp.jsx'
import { targetJudgment, toJvRequest } from './learnedBridge.js'

export default function LearnedConsult({ state, vitals, verify = jvVerify }) {
  const [r, setR] = useState({ status: 'idle', res: null, label: null, error: null })
  const j = targetJudgment(state)
  const run = async () => {
    const req = toJvRequest(state, vitals)
    if (!req) return
    setR({ status: 'running', res: null, label: j.label, error: null })
    try {
      const res = await verify(req)
      setR({ status: 'ok', res, label: j.label, error: null })
    } catch (e) {
      setR({ status: 'error', res: null, label: j.label, error: e?.code || e?.message || 'ERROR' })
    }
  }
  return (
    <section className="cs-block" data-testid="cs-learned">
      <div className="cs-block__head">
        <h3>판단 검증 학습판</h3>
        <button type="button" className="cs-btn" onClick={run} disabled={!j || r.status === 'running'} data-testid="cs-learned-run">
          {r.status === 'running' ? '검토 중' : j ? `'${j.label}' 판단 검토` : '검토할 판단 없음'}
        </button>
      </div>
      {!j && <p className="cs-empty">폐렴·심부전·심근경색·COPD 급성 악화·폐색전증 판단이 있으면 실제 응급실 기록으로 학습한 모델이 검토합니다.</p>}
      {r.status === 'error' && <p className="cs-empty" role="alert">{`학습판 검토 실패(${r.error}) — 판단 검증 서버 연결을 확인하세요`}</p>}
      {r.status === 'ok' && (r.res?.learned90 && Object.keys(r.res.learned90).length
        ? <Learned90 l={r.res.learned90} title={false} />
        : <p className="cs-empty">이 서버에는 학습판 모델이 설치되어 있지 않습니다.</p>)}
    </section>
  )
}
