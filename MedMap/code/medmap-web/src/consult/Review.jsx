// 가운데 열: 의사 판단 검토 · MedMap 독립 검토 · 소견 설명 지도(소견 × 질환 격자). 엔진 출력만 표시(판정을 새로 만들지 않음).
import { useRef } from 'react'
import { CERTAINTY_ORDER } from './catalog.js'
import { TIER_SHORT } from './engine.js'
import { mmss } from './Transcript.jsx'

const PLAIN_WHY = { T1: '지침의 진단 기준을 충족했습니다.', T2: '기존 병으로 설명되지 않는 증상이 있습니다.', T3: '기존 병과 겹치는 증상 때문에 놓칠 수 있습니다.' }
const CERT_KO = { POSSIBLE: '추정', SUSPECT: '의심', TO_TEST: '검사로 확인', CONFIRMED: '확정' }
const listOf = (rels, prefix) => rels.filter((r) => r.startsWith(prefix)).flatMap((r) => r.slice(prefix.length).split(','))

export function Verdicts({ statements, view }) {
  const latest = new Map()
  statements.forEach((s) => latest.set(s.label, s))
  const rows = [...latest.values()]
  return (
    <div className="cs-block">
      <div className="cs-block__head"><h3>의사 판단이 증상을 설명하는가</h3></div>
      {!rows.length ? <p className="cs-empty">의사가 진단을 말하면 자동으로 기록되고, 그 판단이 소견을 설명하는지 바로 검토합니다.</p> : (
        <table className="cs-verdicts">
          <thead><tr><th style={{ width: '38%' }}>의사가 말한 판단</th><th>MedMap 검토</th></tr></thead>
          <tbody>
            {rows.map((s) => {
              const j = view?.judgments.find((x) => x.label === s.label)
              const now = CERTAINTY_ORDER.indexOf(s.certainty)
              return (
                <tr key={s.label}>
                  <td>
                    <div className="dx">{s.label}</div>
                    <div className="cs-cert" aria-label={`확실성 ${CERT_KO[s.certainty]}`}>
                      {CERTAINTY_ORDER.map((lv, i) => <span key={lv} data-on={i <= now} data-now={i === now}>{CERT_KO[lv]}</span>)}
                    </div>
                    <p className="cs-quote">{mmss(s.t)} “{s.text}”</p>
                  </td>
                  <td>
                    {j ? (
                      <dl className="cs-kv" style={{ marginTop: 0 }}>
                        <dt>진단 기준</dt><dd>{j.statusKo}</dd>
                        {j.unexplained.length > 0 && <><dt>설명 안 되는 증상</dt><dd><b>{j.unexplained.map((u) => view.labelOf[u.concept] || u.concept).join(', ')}</b></dd></>}
                        {j.infoNeeds.length > 0 && <><dt>더 필요한 정보</dt><dd>{j.infoNeeds.map((i) => i.item).join('; ')}</dd></>}
                      </dl>
                    ) : <span className="muted">검토 중</span>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}

function trailOf(history, label) {
  const out = []
  for (const h of history || []) {
    const t = (h.cands.find(([l]) => l === label) || [])[1]
    if (!t) continue
    if (!out.length || out[out.length - 1].tier !== t) out.push({ t: h.t, tier: t })
  }
  return out
}

export function IndependentReview({ view, prevView, engine }) {
  const cands = view?.candidates || []
  const prevTier = Object.fromEntries((prevView?.candidates || []).map((c) => [c.concept, c.tier]))
  return (
    <div className="cs-block">
      <div className="cs-block__head"><h3>기존 병에 가려질 수 있는 새 병</h3></div>
      {engine.status === 'error' && <p className="cs-error" role="alert">엔진에 연결하지 못했습니다({engine.error}). 결과를 표시하지 않습니다. 서버를 켠 뒤 다시 시도하세요.</p>}
      {!cands.length && engine.status !== 'error' && <p className="cs-empty">{engine.status === 'ok' ? '지금 정보로는 새로 검토할 질환이 없습니다.' : '검토 중입니다.'}</p>}
      <div>
        {cands.map((c) => {
          const was = prevTier[c.concept]
          const trail = trailOf(engine.history, c.label)
          return (
            <article key={c.concept} className="cs-cand" data-changed={was && was !== c.tier ? 'true' : undefined}>
              <div className="cs-cand__line">
                <h4 className="cs-cand__name">{c.label}</h4>
                <span className="cs-step" data-tier={c.tier}><i aria-hidden="true" />{TIER_SHORT[c.tier] || c.tier}</span>
                {c.safetyAcute && <span className="cs-flag">급성 확인 대상</span>}
              </div>
              <p className="cs-cand__why">{PLAIN_WHY[c.tier] || c.tierKo}{c.tier !== 'T1' ? ` 진단 기준은 아직 ${c.criteriaKo === '판단에 필요한 정보 부족' ? '판단할 정보가 부족합니다' : c.criteriaKo}.` : ''}</p>
              <dl className="cs-kv">
                {c.distinguishing.length > 0 && <><dt>의심하는 이유</dt><dd>{c.distinguishing.map((x) => view.labelOf[x] || x).join(', ')}</dd></>}
                {c.risk.length > 0 && <><dt>위험을 높이는 병력</dt><dd>{c.risk.map((x) => view.labelOf[x] || x).join(', ')}</dd></>}
                {c.shared.length > 0 && <><dt>기존 병과 겹치는 증상</dt><dd>{c.shared.map((x) => view.labelOf[x] || x).join(', ')}</dd></>}
                {c.missing.length > 0 && <><dt>아직 확인 안 한 것</dt><dd>{c.missing.join(', ')}</dd></>}
              </dl>
              {trail.length > 1 && (
                <div className="cs-trail" aria-label="판단 변화">
                  {trail.map((x) => <span key={`${x.t}-${x.tier}`}><b className="num">{mmss(x.t)}</b> {TIER_SHORT[x.tier]}</span>)}
                </div>
              )}
            </article>
          )
        })}
      </div>
      {view?.hypotheses?.length > 0 && (
        <details className="cs-hyp">
          <summary>가설 {view.hypotheses.length}개 비교</summary>
          <table>
            <thead><tr><th>가설</th><th>상태</th><th>설명 안 되는 소견</th></tr></thead>
            <tbody>
              {view.hypotheses.map((h) => (
                <tr key={h.id}><td>{h.label}<br /><span className="muted">{h.kindKo}</span></td><td>{h.statusKo}</td><td>{h.unexplained.map((x) => view.labelOf[x] || x).join(', ') || '없음'}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </div>
  )
}

const REL_KO = { explained: '설명됨', shared: '둘 다 가능', distinguishing: '이 병을 의심', unexplained: '설명 안 됨', risk: '위험 높임' }

// 소견 × 질환 격자: 행 순서는 처음 나타난 순서로 고정(격자 불변), 열 = 기존 질환 + 검토 후보.
export function FindingsGrid({ view, findings }) {
  const order = useRef(new Map())
  const fs = view?.findings || []
  fs.forEach((f) => { if (!order.current.has(f.literal)) order.current.set(f.literal, order.current.size) })
  const rows = [...fs].sort((a, b) => order.current.get(a.literal) - order.current.get(b.literal))
  const existing = view?.existing || []
  const cands = view?.candidates || []
  const byCode = new Map([...findings.values()].filter((f) => f.engine).map((f) => [f.engine, f]))
  const off = [...findings.values()].filter((f) => !f.engine && f.status === 'PRESENT')
  const cell = (f, col, isExisting) => {
    if (isExisting) {
      if (listOf(f.relations, 'EXPLAINED_BY:').includes(col)) return 'explained'
      if (f.relations.includes('UNEXPLAINED_BY_EXISTING')) return 'unexplained'
      return ''
    }
    if (listOf(f.relations, 'DISTINGUISHING:').includes(col)) return 'distinguishing'
    if (listOf(f.relations, 'SHARED:').includes(col)) return 'shared'
    if ((cands.find((c) => c.concept === col)?.risk || []).includes(f.literal)) return 'risk'
    return ''
  }
  return (
    <div className="cs-block">
      <div className="cs-block__head"><h3>증상마다 어느 병으로 설명되나</h3></div>
      {!rows.length ? <p className="cs-empty">증상이 들어오면 기존 병으로 설명되는지, 새 병을 의심하게 하는지 칸이 채워집니다.</p> : (
        <table className="cs-grid">
          <thead>
            <tr>
              <th scope="col">증상·검사 결과</th>
              {existing.map((e) => <th key={e.concept} scope="col">{view.labelOf[e.concept] || e.concept}<small>기존 병</small></th>)}
              {cands.map((c) => <th key={c.concept} scope="col">{c.label}<small>새로 검토</small></th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((f) => {
              const src = byCode.get(f.literal)
              const sub = src ? [src.baseline ? '평소부터' : null, src.onset, src.source === 'PREVISIT' ? '사전 입력' : null].filter(Boolean).join(', ') : ''
              return (
                <tr key={f.literal}>
                  <th scope="row">{f.label}{sub && <small>{sub}</small>}</th>
                  {existing.map((e) => { const r = cell(f, e.concept, true); return <td key={e.concept} data-rel={r || undefined}>{REL_KO[r] || ''}</td> })}
                  {cands.map((c) => { const r = cell(f, c.concept, false); return <td key={c.concept} data-rel={r || undefined}>{REL_KO[r] || ''}</td> })}
                </tr>
              )
            })}
            {off.map((f) => (
              <tr key={f.id} data-off="true">
                <th scope="row">{f.label}<small>MedMap 미반영</small></th>
                <td colSpan={existing.length + cands.length}>판단에 넣지 않음</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
