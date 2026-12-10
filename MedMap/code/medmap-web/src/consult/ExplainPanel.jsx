// 89회차: 관찰 증상 → 가장 적은 질환 조합(최소 설명) + 소견 → 역할 → 출처 탐색. 진단 아님, 동반 질환 검토용.
import { useMemo, useState } from 'react'
import { minimalExplanations, relationsOf, ROLE_KO, matchTag } from './explain89.js'
import { conceptOfFinding } from './symptomVocab.js'
import { DX_MM } from './healthMap.js'

const MAX_SHOW = 6

// preferLabels = 기존 질환·의사 판단 질환 이름(상담 화면 이름) — 같은 크기 조합 중 이 질환을 포함한 조합을 앞에
export default function ExplainPanel({ findings, preferLabels = [] }) {
  const prefer = useMemo(() => preferLabels.map((l) => DX_MM[l]).filter(Boolean), [preferLabels.join('|')]) // eslint-disable-line react-hooks/exhaustive-deps
  const list = useMemo(() => [...findings], [findings])
  const [scope, setScope] = useState('KNOWLEDGE')
  const r = useMemo(() => minimalExplanations(list, 3, { scope, prefer }), [list, scope, prefer])
  const present = list.filter((f) => f.status === 'PRESENT')
  const isRisk = (f) => String(conceptOfFinding(f) || '').startsWith('RF:') || f.history
  const notUsed = present.filter((f) => !isRisk(f) && !r.findings_used.includes(f.label) && !(r.out_of_scope || []).includes(f.label)).map((f) => f.label)
  const [open, setOpen] = useState(null)
  const [all, setAll] = useState(false)
  const rows = open ? relationsOf(open) : []
  const shown = all ? rows : rows.filter((x) => x.mm)
  if (!present.length) return null
  return (
    <div className="ex89" data-testid="explain89">
      <div className="ex89-scope" role="group" aria-label="설명에 쓰는 질환 범위">
        <button type="button" aria-pressed={scope === 'KNOWLEDGE'} onClick={() => setScope('KNOWLEDGE')}>판단 지식 질환(7)</button>
        <button type="button" aria-pressed={scope === 'ALL'} onClick={() => setScope('ALL')}>DDXPlus 49질환 전체</button>
      </div>
      <p className="ex89-lead">
        {r.k === 0 ? '설명 계산에 쓸 수 있는 증상이 없습니다.'
          : r.k === 1 ? `있는 증상 ${r.findings_used.length}개를 질환 하나로 설명할 수 있는 조합 ${r.covers.length}개`
            : r.k && (r.out_of_scope || []).length ? `이 범위 질환으로 설명되지 않는 증상이 있습니다 — 동반 질환 조합보다 범위 밖 원인을 먼저 검토하세요(참고: 범위 안 가장 적은 조합은 질환 ${r.k}개)`
              : r.k ? `질환 하나로는 모두 설명되지 않습니다. 가장 적은 조합은 질환 ${r.k}개 — 동반 질환을 검토하세요(조합 ${r.covers.length}개)`
              : '질환 3개 이하로 설명되지 않습니다.'}
      </p>
      {r.covers.length > 0 && (
        <ul className="ex89-covers" data-testid="explain89-covers">
          {r.covers.slice(0, MAX_SHOW).map((c) => (
            <li key={c.conditions.map((x) => x.name).join('+')}>
              {c.conditions.map((x, i) => (
                <span key={x.name}>{i > 0 && <b className="ex89-plus"> + </b>}
                  <strong>{x.ko}</strong>{x.mm && <em className="cs-tag cs-tag--engine"> {matchTag(x.mm, x.match)}</em>}
                  <span className="muted"> ({x.explains.map((l) => (x.via_guideline || []).includes(l) ? `${l}·지침` : l).join(', ')})</span></span>))}
            </li>))}
          {r.covers.length > MAX_SHOW && <li className="muted">그 밖 {r.covers.length - MAX_SHOW}개 조합</li>}
        </ul>)}
      {(r.out_of_scope || []).length > 0 && <p className="ex89-out" data-testid="explain89-out">{`이 범위 질환으로는 설명되지 않는 증상: ${r.out_of_scope.join(', ')} — 범위 밖 다른 원인을 검토하세요`}</p>}
      {notUsed.length > 0 && <p className="muted">계산에 쓰지 않은 증상(질환 지식에 해당 증상 항목 없음): {notUsed.join(', ')}</p>}
      <p className="ex89-src">근거: DDXPlus 질환 정의의 증상 목록(나타날 수 있음)과, 판단 지식이 있는 질환은 진료 지침 근거(진단 기준 관찰·지침상 나타날 수 있는 소견, ‘지침’ 표시). 위험 요인·없음·불확실은 설명 대상이 아닙니다. 확률이 아니며 진단이 아닙니다.</p>
      <div className="ex89-explore" role="group" aria-label="소견별 관계 보기">
        {present.map((f) => {
          const cid = conceptOfFinding(f)
          if (!cid) return null
          return <button key={f.id} type="button" className="pa-chip" aria-pressed={open === cid} onClick={() => { setOpen(open === cid ? null : cid); setAll(false) }}>{f.label}</button>
        })}
      </div>
      {open && (
        <table className="ex89-rel" data-testid="explain89-rel">
          <thead><tr><th>질환</th><th>역할</th><th>출처</th></tr></thead>
          <tbody>{shown.map((x) => (
            <tr key={`${x.disease}|${x.role}|${x.source}`}><td>{x.disease}{x.mm && <em className="cs-tag cs-tag--engine"> {matchTag(x.mm, x.match)}</em>}</td><td>{ROLE_KO[x.role] || x.role}</td><td>{x.source}</td></tr>))}
          </tbody>
        </table>)}
      {open && rows.length > shown.length && <button type="button" className="cs-btn cs-btn--quiet" onClick={() => setAll(true)}>다른 질환 {rows.length - shown.length}개 더 보기</button>}
    </div>
  )
}
