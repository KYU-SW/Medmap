import { useLayoutEffect } from 'react'
import QuestionPanel from '../../components/QuestionPanel.jsx'
import { perfMark } from '../../voice/perf.js'
import { COPY } from '../copy.js'
import { MM2_COPY } from '../mm2/mm2Status.js'

const STOPPED = { BUDGET_REACHED: COPY.budgetReached, NONE_ELIGIBLE: COPY.noneEligible, UNSUPPORTED_SESSION_SHAPE: COPY.unsupported }

// 기존 Internal IG 가 고른 질문 1개. 환자가 intake 에서 이미 말한 답이 있으면 보여주되, 의사가 눌러야만 제출한다.
// accounting(선택): 구조화 인계로 연 상담에서 '실제 질문 수'와 '인계된 관측 수'를 나눠 표시(질문 한도 규칙은 그대로).
export default function NextInformationSection({ info, patientSaid, onAnswer, pending = false, accounting = null }) {
  // M5 계측(숫자만): 새 view(후보·다음 질문 또는 한도 도달)가 화면에 그려진 시각. 질문 id·답은 기록하지 않는다
  useLayoutEffect(() => {
    if (info.status !== 'LOCKED') perfMark('doctor_next_render', { questions_used: info.questions_used ?? null })
  }, [info])
  if (info.status === 'LOCKED') return null
  return (
    <section className="sheet doctor-section doctor-next" aria-labelledby="doctor-next-title" data-testid="doctor-next">
      <div className="doctor-section__head">
        <div>
          <h2 id="doctor-next-title">{COPY.nextTitle}</h2>
          <p className="doctor-section__sub">{COPY.nextSub}</p>
        </div>
        {accounting ? (
          <p className="doctor-chip doctor-chip--accent" data-testid="doctor-next-counter">
            {MM2_COPY.questionCounter(accounting.engineAsked, accounting.max, accounting.importedCount)}
          </p>
        ) : info.max_questions != null && info.questions_used != null && (
          <p className="doctor-chip doctor-chip--accent" data-testid="doctor-next-counter">{COPY.nextCounter(info.questions_used, info.max_questions)}</p>
        )}
      </div>
      {info.status === 'QUESTION' ? (
        <>
          {patientSaid && (
            <div className="doctor-patient-said" data-testid="doctor-patient-said">
              <p>{`${COPY.patientSaid}: ${COPY.patientAnswer[patientSaid.status]}`}</p>
              <button type="button" className="button button--primary" disabled={pending}
                onClick={() => onAnswer({ kind: patientSaid.status, value: null })}>
                {COPY.confirmPatient}
              </button>
            </div>
          )}
          <QuestionPanel question={info.question} onAnswer={onAnswer} pending={pending} searchable />
          {pending && <p className="hint" role="status">{COPY.answering}</p>}
        </>
      ) : (
        <p role="status">{accounting?.displayStatus === 'IMPORTED_OBSERVATIONS_FILL_BUDGET' ? MM2_COPY.importedFillBudget : STOPPED[info.status]}</p>
      )}
    </section>
  )
}
