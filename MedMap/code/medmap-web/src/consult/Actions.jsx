// 오른쪽 열: 다음 질문 · 검사 제안(왜/무엇/구별 질환/결과별 판단 변화/한계) · 환자 공유 · 환자 결정 · 결과 입력.
// 판단 변화는 엔진이 계산한 '있으면/없으면' 단계(확률 아님). 검사 설명 문구는 시연용 설명문.
import { useState } from 'react'
import { DISEASE_PATIENT, INFO_ITEMS, TESTS } from './catalog.js'
import { TIER_SHORT } from './engine.js'
import { RESULT_TONE, RESULT_TONE_KO, TEST_STATUS_KO, testStatuses } from './record.js'

const ACTION_TO_TESTS = [
  { has: '임상 확률', tests: ['pe_probability'] },
  { has: 'CTPA', tests: ['ctpa', 'ddimer'] },
]
const DECISION_KO = { ACCEPT: '환자 동의', DECLINE: '환자가 받지 않기로 함', MORE: '환자가 설명을 더 원함', SHARED: '환자에게 설명을 보냄' }

function changeText(change, labelOf, question = true) {
  const [yes, no] = question ? ["'예'라면", "'아니요'라면"] : ['이상이 있으면', '이상이 없으면']
  return Object.entries(change || {}).flatMap(([c, d]) => {
    const name = labelOf[c] || c.replace('MM:', '')
    const out = []
    if (d.if_present !== d.now) out.push(`${yes} ${name}: ${TIER_SHORT[d.if_present] || d.if_present}`)
    if (d.if_absent !== d.now) out.push(`${no} ${name}: ${TIER_SHORT[d.if_absent] || d.if_absent}`)
    return out
  })
}

function Question({ i, it, suggested, asked, labelOf }) {
  return (
    <li data-suggested={suggested ? 'true' : undefined} data-asked={asked ? 'true' : undefined}>
      <p className="cs-next__kind">질문{suggested ? ', 지금 묻기를 제안' : ''}{asked ? ', 답을 들음' : ''}</p>
      <p className="cs-next__ask">“{it.ask}”</p>
      <ul className="cs-change">{changeText(i.change, labelOf).map((t) => <li key={t}>{t}</li>)}</ul>
    </li>
  )
}

const DELIVERY_KO = { SENDING: '환자 앱으로 보내는 중', QUEUED: '서버 저장 완료, 환자 앱 수신 대기', DELIVERED: '환자 앱 전달됨, 수신 확인 대기', ACKED: '환자 앱 수신 확인', RETRY_WAIT: '연결이 끊겨 재전송 대기(자동으로 다시 보냄)', FAILED: '전송 실패' }

function TestItem({ k, state, onShare, onPreview, onResult, onOrder, delivery, onResend }) {
  const t = TESTS[k]
  const share = state.shares[k]
  const res0 = t.engine ? state.results[t.engine.code] : null
  const res = res0
  const ts = testStatuses(state).find((x) => x.key === k)
  const [val, setVal] = useState('')
  return (
    <li>
      <p className="cs-next__kind">{t.kind_ko} 검사</p>
      <h4 className="cs-test__name">{t.label}</h4>
      <dl className="cs-test__facts cs-test__facts--key">
        <dt>가를 수 있는 병</dt><dd><b>{t.distinguishes.join(', ')}</b></dd>
        <dt>결과에 따라</dt><dd>{t.effect}</dd>
      </dl>
      <details className="cs-test__more">
        <summary>왜·무엇을 보나·부작용·한계·평소 증상</summary>
        <dl className="cs-test__facts">
          <dt>왜</dt><dd>{t.why}</dd>
          <dt>무엇을 보나</dt><dd>{t.what}</dd>
          <dt>부작용</dt><dd>{t.harms}</dd>
          <dt>한계</dt><dd>{t.limits}</dd>
          {t.distinguishes.some((d) => DISEASE_PATIENT[d]) && (
            <>
              <dt>평소 증상</dt>
              <dd>{t.distinguishes.filter((d) => DISEASE_PATIENT[d]).map((d) => <div key={d}><b>{d}</b>: {DISEASE_PATIENT[d].symptoms.join(', ')}</div>)}</dd>
            </>
          )}
        </dl>
      </details>
      {t.patient && (
        <div className="cs-test__row">
          {!share && <button type="button" className="cs-btn cs-btn--primary" onClick={() => onShare(k)}>환자 앱으로 보내기</button>}
          <button type="button" className="cs-btn" onClick={() => onPreview(k)}>환자 화면 미리보기</button>
          {share && <span className="cs-test__status" role="status">{share.status === 'SHARED' && delivery && ['SENDING', 'RETRY_WAIT', 'FAILED'].includes(delivery.status) ? '설명함, 환자 앱 전송 전' /* V9: 서버 저장 전에는 '보냄'이라 하지 않음 */ : DECISION_KO[share.status]}{share.by === 'AUTO' ? ' (시연 자동)' : share.by === 'PRIOR' ? ' (지난 방문 의뢰)' : ''}</span>}
          {delivery && <span className="cs-test__deliv" data-state={delivery.status}>{DELIVERY_KO[delivery.status]}{delivery.status === 'FAILED' && <button type="button" className="cs-btn cs-btn--quiet" onClick={() => onResend(k)}>다시 보내기</button>}</span>}
        </div>
      )}
      <div className="cs-test__state">
        <span className="tt-st" data-status={ts?.status || 'NOT_DONE'}>{TEST_STATUS_KO[ts?.status || 'NOT_DONE']}</span>
        {(ts?.status === 'CONSENTED' || (!ts && !res) || ts?.status === 'EXPLAINED' || ts?.status === 'MORE') && onOrder && t.patient && <button type="button" className="cs-btn" onClick={() => onOrder(k)}>검사 시행(의뢰) 기록</button>}
      </div>
      {t.engine && (
        res ? (
          <div className="cs-result"><span className="muted">{res.prior ? '지난 방문 결과' : '결과'}</span> <strong>{res.label}</strong>{RESULT_TONE[res.value] && <span className="tone" data-tone={RESULT_TONE[res.value]}>{RESULT_TONE_KO[RESULT_TONE[res.value]]}</span>}</div>
        ) : (
          <form className="cs-result" onSubmit={(e) => { e.preventDefault(); if (val) onResult(k, val) }}>
            <label>
              결과
              <select value={val} onChange={(e) => setVal(e.target.value)} aria-label={`${t.label} 결과`}>
                <option value="">선택</option>
                {t.engine.options.map(([v, ko]) => <option key={v} value={v}>{ko}</option>)}
              </select>
            </label>
            <button type="submit" className="cs-btn" disabled={!val}>반영</button>
          </form>
        )
      )}
    </li>
  )
}

// 지금 보여 줄 검사: 엔진 후보의 권고 행동 + 오늘 결과가 들어온 검사 + 지난 방문 의뢰 검사
export function testKeys(view, state) {
  const keys = new Set()
  for (const c of view?.candidates || []) for (const a of c.actions) for (const m of ACTION_TO_TESTS) if (a.item.includes(m.has)) m.tests.forEach((x) => keys.add(x))
  Object.values(state.results).filter((r) => !r.prior).forEach((r) => keys.add(r.key)) // 지난 방문 결과는 가운데 '이전 검사'에만
  Object.entries(state.shares).filter(([, v]) => v.prior).forEach(([k]) => keys.add(k)) // 지난 방문에 의뢰한 검사(결과 입력용)
  return keys
}

// 다음 단계로 낼 검사: 아직 공유·결과가 없고, 가르는 병이 모두 의사가 이미 확정·배제한 병인 검사는 제외
// (예: CT 로 폐색전증 확정 뒤 D-dimer — 지침상 D-dimer 는 CT 전 가능성 낮음·중간일 때 거르는 검사)
export function pickNextTest(view, state) {
  const latest = new Map()
  for (const s of state.statements || []) latest.set(s.label, s)
  const settled = (d) => ['CONFIRMED', 'RULED_OUT'].includes(latest.get(d)?.certainty)
  return [...testKeys(view, state)].find((k) => !state.shares[k] && !Object.values(state.results).some((r) => r.key === k)
    && !((TESTS[k]?.distinguishes || []).length && TESTS[k].distinguishes.every(settled))) || null
}

export function NextSteps({ view, state, suggested, asked, onShare, onPreview, onResult, onOrder, delivery = {}, onResend, showQuestions = true }) {
  const qs = (view?.information || []).filter((i) => INFO_ITEMS[i.literal]?.kind === 'QUESTION' && i.changes)
  const keys = testKeys(view, state)
  const others = (view?.information || []).filter((i) => INFO_ITEMS[i.literal] && INFO_ITEMS[i.literal].kind !== 'QUESTION' && i.changes)
  const askedSet = new Set(asked)
  return (
    <>
      {showQuestions && <div className="cs-block">
        <div className="cs-block__head"><h3>물어볼 것</h3></div>
        {!qs.length ? <p className="cs-empty">판단을 바꿀 질문이 지금은 없습니다.</p> : (
          <ul className="cs-next">
            {qs.map((i) => {
              const it = INFO_ITEMS[i.literal]
              return <Question key={i.literal} i={i} it={it} suggested={suggested === it.answerKey && !askedSet.has(it.answerKey)} asked={askedSet.has(it.answerKey)} labelOf={view.labelOf} />
            })}
          </ul>
        )}
      </div>}
      <div className="cs-block">
        <div className="cs-block__head"><h3>검사</h3></div>
        {!keys.size ? <p className="cs-empty">새 질환 후보가 생기면 가를 검사가 여기에 나옵니다.</p> : (
          <ul className="cs-next">{[...keys].map((k) => <TestItem key={k} k={k} state={state} onShare={onShare} onPreview={onPreview} onResult={onResult} onOrder={onOrder} delivery={delivery[k]} onResend={onResend} />)}</ul>
        )}
        {others.length > 0 && (
          <details className="cs-more">
            <summary>그 밖에 판단을 바꿀 수 있는 확인 {others.length}개</summary>
            <ul>{others.map((i) => <li key={i.literal}>{INFO_ITEMS[i.literal].ask}: {changeText(i.change, view.labelOf, false).join('; ')}</li>)}</ul>
          </details>
        )}
      </div>
    </>
  )
}
