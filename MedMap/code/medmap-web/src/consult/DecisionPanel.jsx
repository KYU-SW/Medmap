import { useState } from 'react'
// 오른쪽 열 위쪽: ① 지금 물어볼 질문(가장 위 1개를 크게, 근거와 함께) ② 진단 판단표(질환마다 의사 판단·MedMap 검토·근거·맞지 않는 소견·미확인, 판단 버튼).
// 근거는 엔진 출력(판단 변화·구별 소견·위험 병력·설명 안 되는 소견)만 옮긴다. 새 판정을 만들지 않는다.
import { CERTAINTY_KO, INFO_ITEMS, TESTS } from './catalog.js'
import { TIER_SHORT } from './engine.js'
import { SYMPTOMS } from './lexicon.js'
import { mmss } from './Transcript.jsx'

const ANSWER_META = Object.fromEntries(SYMPTOMS.map((s) => [s.id, s]))
const STEPS = ['SUSPECT', 'TO_TEST', 'CONFIRMED', 'RULED_OUT']
const STEP_KO = { SUSPECT: '의심', TO_TEST: '검사로 확인', CONFIRMED: '확정', RULED_OUT: '배제' }

function reasonsOf(info, view) {
  const out = []
  for (const [concept, d] of Object.entries(info.change || {})) {
    const c = view.candidates.find((x) => x.concept === concept)
    const name = view.labelOf[concept] || concept.replace('MM:', '')
    out.push({ kind: 'now', text: `구별하려는 질환: ${name}(MedMap 지금 '${TIER_SHORT[d.now] || d.now}')` })
    if (d.if_present !== d.now) out.push({ kind: 'yes', text: `'예'라면 ${name} → ${TIER_SHORT[d.if_present] || d.if_present}` })
    if (d.if_absent !== d.now) out.push({ kind: 'no', text: `'아니요'라면 ${name} → ${TIER_SHORT[d.if_absent] || d.if_absent}` })
    if (c?.distinguishing.length) out.push({ kind: 'why', text: `의심 근거(${name}): ${c.distinguishing.map((x) => view.labelOf[x] || x).join(', ')}` })
  }
  return out
}

export function questionList(view, state) {
  const asked = new Set(state.asked || [])
  const heard = new Set([...state.findings.values()].filter((f) => f.source !== 'PREVISIT').map((f) => f.id))
  const qs = (view?.information || []).filter((i) => INFO_ITEMS[i.literal]?.kind === 'QUESTION' && i.changes)
  return qs
    .map((i, order) => ({ info: i, item: INFO_ITEMS[i.literal], order }))
    .filter((q) => !heard.has(q.item.answerKey)) // 이미 예·아니요 답을 들은 질문은 내린다
    .map((q) => ({ ...q, asked: asked.has(q.item.answerKey), unknown: state.answers?.[q.item.answerKey] === 'UNKNOWN' }))
    // '모름'은 아니요와 다르다: 목록에 남기되 맨 뒤로(다시 묻지 않도록 위에 올리지 않음)
    .sort((a, b) => a.unknown - b.unknown || (b.item.answerKey === state.suggestedAsk) - (a.item.answerKey === state.suggestedAsk) || a.order - b.order)
}

function AnswerButtons({ q, onAnswer, label = '환자 답' }) {
  const meta = ANSWER_META[q.item.answerKey]
  if (!meta) return null
  return (
    <div className="dq-answer" role="group" aria-label="환자 답 기록">
      <span>{label}</span>
      <button type="button" className="cs-btn" onClick={() => onAnswer(q.item.answerKey, 'YES', meta)}>예</button>
      <button type="button" className="cs-btn" onClick={() => onAnswer(q.item.answerKey, 'NO', meta)}>아니요</button>
      <button type="button" className="cs-btn cs-btn--quiet" onClick={() => onAnswer(q.item.answerKey, 'UNKNOWN', meta)}>모름</button>
    </div>
  )
}

const MODE_KO = { SCRIPT: '질문을 고르면 진료 대화에 들어가고, 환자 답을 듣고 예·아니요를 자동으로 읽습니다', VOICE: '실제 음성: 환자 답을 듣고 자동 반영, 못 알아들으면 직접 고름' }

// V9: 질문한 뒤 — 환자 답을 기다림(대본에 답이 없으면 들은 말을 적는 칸) → 자동 인식. 못 알아들었을 때만 예·아니요·모름 버튼.
function Awaiting({ q, state, onAnswer, onSay, mode }) {
  const [text, setText] = useState('')
  const miss = state.unheard?.[q.item.answerKey]
  if (miss) {
    return (
      <div className="dq-miss" role="status">
        <p className="dq-miss__t">답을 알아듣지 못했어요{miss.text ? <> “{miss.text}”</> : null} <span className="muted">({miss.reason})</span></p>
        <AnswerButtons q={q} onAnswer={onAnswer} label="직접 고르기" />
      </div>
    )
  }
  return (
    <div className="dq-wait">
      <span className="dq-asked">질문함, 환자 답을 듣는 중</span>
      {mode === 'SCRIPT' && onSay && (
        <form className="dq-say" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { onSay(text.trim()); setText('') } }}>
          <input aria-label="환자 답(들은 말)" placeholder="환자가 한 말 (예: 아니요, 그런 적 없어요)" value={text} onChange={(e) => setText(e.target.value)} />
          <button type="submit" className="cs-btn" disabled={!text.trim()}>환자 답 넣기</button>
        </form>
      )}
    </div>
  )
}

export function BestQuestion({ view, state, busy, onAsk, onAnswer, onSay, nextTest, mode = 'SCRIPT' }) {
  const list = view ? questionList(view, state) : []
  const fresh = list.filter((q) => !q.unknown)
  const [top, ...restFresh] = fresh
  const rest = [...restFresh, ...list.filter((q) => q.unknown)]
  return (
    <section className="dq" aria-labelledby="dq-title">
      <p className="dq-kicker" id="dq-title">지금 물어볼 질문 <span className="dq-mode">{MODE_KO[mode]}</span></p>
      {!top ? (
        <div className="dq-none">
          <p className="dq-q dq-q--none">판단을 바꿀 질문이 지금은 없습니다</p>
          {nextTest && <p className="dq-next">다음 단계: <b>{TESTS[nextTest]?.label}</b> 결정</p>}
        </div>
      ) : (
        <>
          <p className="dq-q">“{top.item.ask}”</p>
          <ul className="dq-why" aria-label="근거">
            {reasonsOf(top.info, view).map((r) => <li key={r.text} data-kind={r.kind}>{r.text}</li>)}
          </ul>
          <div className="dq-act">
            {!top.asked && <button type="button" className="cs-btn cs-btn--primary dq-btn" disabled={busy} onClick={() => onAsk(top.item.answerKey, top.item.label)}>이 질문 하기</button>}
            {top.asked && <Awaiting q={top} state={state} onAnswer={onAnswer} onSay={onSay} mode={mode} />}
          </div>
        </>
      )}
      {rest.length > 0 && (
        <ol className="dq-list" aria-label="다른 질문">
          {rest.map((q) => (
            <li key={q.item.answerKey}>
              <span className="dq-list__q">{q.item.ask}</span>
              <span className="dq-list__why">{reasonsOf(q.info, view).filter((r) => r.kind === 'yes' || r.kind === 'no').map((r) => r.text).join(' · ')}</span>
              {q.unknown ? <span className="dq-unknown">모름으로 기록됨</span> : q.asked ? <Awaiting q={q} state={state} onAnswer={onAnswer} onSay={onSay} mode={mode} /> : <button type="button" className="cs-btn" disabled={busy} onClick={() => onAsk(q.item.answerKey, q.item.label)}>이 질문 하기</button>}
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}

function testedFor(state, label) {
  return Object.values(state.results).some((r) => (TESTS[r.key]?.distinguishes || []).includes(label) && r.key !== 'pe_probability')
}

const TIER_RANK = { REFUTED: -1, NONE: 0, INFO_ONLY: 1, T3: 2, T2: 3, T1: 4 }

// 의사가 배제한 병에 대해: 배제 시점의 MedMap 근거·단계와 지금을 비교. 새 근거가 생겼거나 단계가 올라갔을 때만 알림.
// 같은 근거로 의사가 이미 확인(ack)했으면 다시 알리지 않는다. 의사 판단은 바꾸지 않는다.
export function reconsiderOf(label, s, c, history, acks, labelOf) {
  if (!s || s.certainty !== 'RULED_OUT' || !c) return null
  const snaps = (history || []).filter((h) => h.t <= (s.t ?? 0))
  const base = (snaps[snaps.length - 1]?.cands || []).find(([l]) => l === label)
  const baseTier = base ? base[1] : 'NONE'
  const baseEv = new Set(base ? base[2] || [] : [])
  const nowEv = [...c.distinguishing, ...c.risk]
  const added = nowEv.filter((x) => !baseEv.has(x))
  const rose = (TIER_RANK[c.tier] ?? 0) > (TIER_RANK[baseTier] ?? 0)
  if (!added.length && !rose) return null
  const key = `${c.tier}|${nowEv.slice().sort().join(',')}`
  if (acks?.[label] === key) return null
  return { key, added: added.map((x) => labelOf[x] || x), rose, from: TIER_SHORT[baseTier] || baseTier, to: TIER_SHORT[c.tier] || c.tier }
}

const SRC_KO = { SPEECH: '말에서 추출', BUTTON: '화면에서 선택', PRIOR: '지난 방문' }

export function DxBoard({ view, state, history, onJudge, onVerify, onAck }) {
  const latest = new Map()
  state.statements.forEach((s) => latest.set(s.label, s))
  const labels = [...new Set([...latest.keys(), ...(view?.candidates || []).map((c) => c.label)])]
  if (!labels.length) return <p className="cs-empty dx-empty">의사가 진단을 말하거나 MedMap 이 새 병을 찾으면 여기에 질환별로 정리됩니다.</p>
  return (
    <div className="dx-board">
      {labels.map((label) => {
        const s = latest.get(label)
        const j = view?.judgments.find((x) => x.label === label)
        const c = view?.candidates.find((x) => x.label === label)
        const support = c ? [...c.distinguishing, ...c.risk].map((x) => view.labelOf[x] || x) : []
        const against = [...(j?.unexplained || []).map((u) => `${view.labelOf[u.concept] || u.concept}(설명 안 됨)`), ...(c?.shared || []).map((x) => `${view.labelOf[x] || x}(기존 병과 겹침)`)]
        const missing = [...new Set([...(j?.infoNeeds || []).map((i) => i.item), ...(c?.missing || [])])]
        const criteria = j ? j.statusKo : c ? c.criteriaKo : '검토 전'
        const noTest = s?.certainty === 'CONFIRMED' && !testedFor(state, label)
        const recon = reconsiderOf(label, s, c, history, state.acks, view?.labelOf || {})
        const src = s ? (s.prior ? 'PRIOR' : s.source || 'SPEECH') : null
        const pendingVerify = s && s.verified === false
        return (
          <article key={label} className="dx-row" data-cert={s?.certainty || undefined} data-tier={c?.tier || undefined} data-recon={recon ? 'true' : undefined}>
            <header className="dx-row__head">
              <h4>{label}</h4>
              {c?.safetyAcute && <span className="cs-flag">급성 확인 대상</span>}
            </header>
            {recon && (
              <div className="dx-recon" role="alert">
                <b>MedMap 재검토 필요</b>
                <span>의사 배제 이후 {recon.added.length ? `새 근거: ${recon.added.join(', ')}` : ''}{recon.added.length && recon.rose ? ', ' : ''}{recon.rose ? `단계 ${recon.from} → ${recon.to}` : ''}. 의사 판단은 그대로입니다.</span>
                <button type="button" className="cs-btn" onClick={() => onAck(label, recon.key)}>확인함</button>
              </div>
            )}
            <div className="dx-three">
              <section className="dx-cell dx-cell--doc" aria-label="의사 판단">
                <p className="dx-k">의사 판단</p>
                <p className="dx-v">{s ? CERTAINTY_KO[s.certainty] || s.certainty_ko : '없음'}{noTest && <em className="dx-notest">검사 결과 없이 확정</em>}</p>
                {s && <p className="dx-src">{SRC_KO[src]}{pendingVerify ? ', 확인 대기' : s.source === 'SPEECH' ? ', 의사 확인' : ''}{s.source === 'SPEECH' || s.prior ? <> · <span className="num">{s.prior ? '' : mmss(s.t)}</span> “{s.text.replace(/^지난 방문: /, '')}”</> : ''}</p>}
                {pendingVerify && <button type="button" className="cs-btn dx-verify" onClick={() => onVerify(label)}>맞음(확인)</button>}
              </section>
              <section className="dx-cell" aria-label="MedMap 독립 검토">
                <p className="dx-k">MedMap 독립 검토</p>
                <p className="dx-v"><span className="dx-mm" data-tier={c?.tier || undefined}>{c ? TIER_SHORT[c.tier] || c.tier : '새 후보 아님'}</span></p>
              </section>
              <section className="dx-cell" aria-label="진단 기준">
                <p className="dx-k">진단 기준(객관)</p>
                <p className="dx-v" data-met={criteria === '진단 기준 충족' || undefined}>{criteria}</p>
              </section>
            </div>
            <div className="dx-steps" role="group" aria-label={`${label} 의사 판단`}>
              {STEPS.map((lv) => (
                <button key={lv} type="button" aria-pressed={s?.certainty === lv && s?.verified !== false} data-step={lv} onClick={() => !(s?.certainty === lv && s?.verified !== false) && onJudge(label, lv, CERTAINTY_KO[lv])}>{STEP_KO[lv]}</button>
              ))}
            </div>
            <dl className="dx-facts">
              <div><dt>지지 근거</dt><dd>{support.length ? support.join(', ') : '없음'}</dd></div>
              <div><dt>반대·맞지 않는 소견</dt><dd data-warn={against.length > 0 || undefined}>{against.length ? against.join(', ') : '없음'}</dd></div>
              <div><dt>미확인</dt><dd>{missing.length ? missing.join('; ') : '없음'}</dd></div>
            </dl>
          </article>
        )
      })}
    </div>
  )
}

// 엔진 기존 질환 상태 코드(combo_b11: BASELINE / EXACERBATION_SUPPORTED) → 한국어. 모르는 코드는 '확인 필요'로만.
const EXISTING_STATE_KO = { BASELINE: '평소 상태(악화 표지 없음)', EXACERBATION_SUPPORTED: '악화를 뒷받침하는 소견 있음' }

// 기존 질환(엔진 existing): 지금 상태. 치료 중인 병과 새 증상을 구분해 보게 한다.
export function KnownConditions({ view }) {
  const ex = view?.existing || []
  if (!ex.length) return null
  return (
    <ul className="kc" aria-label="기존 질환 상태(MedMap)">
      {ex.map((e) => <li key={e.concept}><b>{view.labelOf[e.concept] || e.label}</b><span data-state={e.state || undefined}>{e.state ? EXISTING_STATE_KO[e.state] || '확인 필요' : '상태 정보 없음'}</span></li>)}
    </ul>
  )
}
