import { useState } from 'react'
import { jvUpdate, jvVerify, jvVerifyUtterance } from '../api/integrationClient.js'
import StreamingVoiceInput from '../components/StreamingVoiceInput.jsx'
import './verify.css'

// 85회차 의료진 판단 검증 화면(연구용 개발·시연 — 임상 사용 아님). 계산은 서버 공통 코어가 하고 이 화면은 결과만 그린다.
// 입력 예시는 '시연용 합성 입력'일 뿐이며 결과는 매번 서버 실행 결과다(화면에 결과를 미리 넣어 두지 않음).
const T = '2026-01-01T'
const DEMOS = {
  pe: {
    label: '시연 입력 1 — 폐색전증 의심 · 흉통(합성)',
    judgment: { disease_text: 'pulmonary embolism', stage: 'SUSPECTED', at: `${T}10:00:00+00:00`, reasons: [{ text: 'chest pain' }] },
    observations: [{ obs_type: 'symptom_finding', b09_code: 'MM:CC_CHEST_PAIN', cid: 'CUI_REDACTED', name: 'chest pain', polarity: 'PRESENT', observed_at: `${T}09:00:00+00:00`, available_at: `${T}09:00:00+00:00` }],
  },
  t2d: {
    label: '시연 입력 2 — 제2형 당뇨병 의심 · 혈당 250 · A1C 해석 제한 상태(합성)',
    judgment: { disease_text: 'type 2 diabetes mellitus', stage: 'SUSPECTED', at: `${T}10:00:00+00:00`, reasons: [{ text: 'glucose', value: 250, unit: 'mg/dL', b09_test: 'GLU' }] },
    observations: [
      { obs_type: 'lab', name: 'glucose', b09_test: 'GLU', value: 250, unit: 'mg/dL', observed_at: `${T}08:00:00+00:00`, available_at: `${T}09:00:00+00:00` },
      { obs_type: 'symptom_finding', b09_code: 'MM:A1C_INTERFERENCE_CONDITION', name: 'A1C 해석 제한 상태', polarity: 'PRESENT', observed_at: `${T}09:00:00+00:00`, available_at: `${T}09:00:00+00:00` },
    ],
  },
  hf: {
    label: '시연 입력 3 — 심부전 의심 · 호흡곤란 악화(합성)',
    judgment: { disease_text: 'heart failure', stage: 'SUSPECTED', at: `${T}10:00:00+00:00`, reasons: [{ text: 'dyspnea' }] },
    observations: [
      { obs_type: 'symptom_finding', b09_code: 'MM:CC_DYSPNEA', name: 'dyspnea', polarity: 'PRESENT', observed_at: `${T}09:00:00+00:00`, available_at: `${T}09:00:00+00:00` },
      { obs_type: 'symptom_finding', b09_code: 'MM:DYSPNEA_WORSENING', name: 'dyspnea worsening', polarity: 'PRESENT', observed_at: `${T}09:00:00+00:00`, available_at: `${T}09:00:00+00:00` },
    ],
  },
}
const STAGE = { SUSPECTED: '의심', WORKING: '잠정', CONFIRMED: '확정', RULED_OUT: '배제', UNSPECIFIED: '미지정' }
const AXIS = {
  FACT: { CONSISTENT: '인용 사실이 기록과 일치', CONFLICT: '인용 사실이 기록과 상충', PARTLY_UNCONFIRMED: '일부 인용 사실 미확인', NO_CITED_REASON: '인용 근거 미기재(평가 대상 없음)' },
  SUPPORT: { DIRECT_DIAGNOSTIC_EVIDENCE: '진단 기준 조건 근거 있음', NONSPECIFIC_ONLY: '비특이 소견·의심 계기뿐', RISK_FACTOR_ONLY: '위험인자뿐', HAS_REFUTING_EVIDENCE: '반박 근거 있음', RELATION_UNKNOWN: '의료 지식으로 관계 미확인', NO_EVIDENCE: '근거 없음' },
  STAGE: { SUFFICIENT: '현재 단계에 충분', INSUFFICIENT: '현재 단계에 부족', CONTRADICTED: '상충 근거로 단계 유지 어려움', SUFFICIENT_WITH_CONFLICT: '충분하나 상충 근거 있음', UNDETERMINABLE: '판단 보류(지식·시점·자료 부족)' },
}
const DISC_ = { DISCRIMINABLE_WITH_SOURCED_KNOWLEDGE: '출처 있는 구별·배제 근거로 구별 가능', INDIVIDUAL_EVALUATION_ONLY: '각 질환 개별 평가에만 도움(구별 근거 아님)', SHARED_FINDINGS_ONLY: '공통 소견뿐', DISCRIMINATION_KNOWLEDGE_MISSING: '구별 지식 부족' }
const TSTAT = { RESULT_CHECK: '이미 시행한 검사 결과 확인', ORDER_STATUS_CHECK: '주문 검사 시행 여부 확인', CURRENT_REVIEW: '현재 검토 필요', CONDITIONAL: '질문 응답에 따라 필요', APPLICABILITY_UNKNOWN: '적용 조건 미확인', NOT_SUPPORTED_NOW: '현재 새 검사 근거 부족', UNJUDGEABLE: '지식으로 판단 불가', AFTER_QUESTIONS: '질문 뒤 검토', NOT_APPLICABLE: '적용 조건 불충족 — 제안 안 함' }
const METHOD = { Q1: '환자 질문', Q2: '기존 기록 확인', Q4: '대기 결과 확인', Q6: '추가 의료 지식', Q7: '의료진 직접 평가' }

function obsLine(o) {
  const what = o.b09_test || o.b09_code || o.name
  const v = o.value != null ? ` ${o.value}${o.unit ? ` ${o.unit}` : ''}` : ''
  return `${what}${v}${o.polarity ? ` (${o.polarity})` : ''}${o.test_state ? ` [${o.test_state}]` : ''}`
}

const KIND_KO = { symptom_finding: '증상·소견', lab: '검사', vital: '활력징후', disease: '질환', test: '검사(결과 없음)' }
const POL_KO = { PRESENT: '있음', ABSENT: '없음', UNCERTAIN: '불확실' }

function Understood({ p, timing }) {
  const obs = p?.observations ?? []
  return (
    <section className="jv-card" data-testid="jv-understood">
      <h2>알아들은 내용</h2>
      <p data-testid="jv-understood-judgment">{(p?.judgments ?? []).length === 0 ? '판단(질환·단계)을 찾지 못했습니다'
        : p.judgments.map((j) => `${j.said} → ${j.disease_code} · ${STAGE[j.stage] ?? j.stage}`).join(' / ')}</p>
      <ul data-testid="jv-understood-obs">{obs.map((o) => (
        <li key={o.oid}>{`${KIND_KO[o.obs_type] ?? o.obs_type}: ${o.source?.text ?? o.name} → ${o.b09_code ?? o.b09_test ?? o.finding_code ?? o.vital ?? o.disease_code ?? o.name}`
          + `${o.value != null ? ` = ${o.value}${o.value2 != null ? `/${o.value2}` : ''}${o.unit ? ` ${o.unit}` : ''}` : ''}${o.polarity ? ` (${POL_KO[o.polarity] ?? o.polarity})` : ''}`
          + `${o.unit_status === 'ASSUMED_CATALOG_UNIT' ? ' · 단위 말하지 않음 — 기본 단위로 가정' : ''}${o.derived ? ' · 지침 표 기반 파생' : ''}${o.dx_status === 'RULED_OUT' ? ' · 배제 판단' : ''}`}</li>))}</ul>
      {(p?.unparsed ?? []).length > 0 && <p className="jv-hint" data-testid="jv-unparsed">{`해석하지 못한 부분: ${p.unparsed.join(' / ')}`}</p>}
      {timing && <p className="jv-hint" data-testid="jv-timing">{`처리 시간: 해석 ${Math.round(timing.parse ?? 0)}ms · 검증 ${Math.round(timing.verify ?? 0)}ms · 서버 전체 ${Math.round(timing.server_total ?? 0)}ms`}</p>}
    </section>
  )
}

function Axes({ ax, names }) {
  return (
    <section className="jv-card" data-testid="jv-axes">
      <h2>판단 검증 4축</h2>
      <dl className="jv-axes">
        <dt>1. 사실 검증</dt><dd data-testid="jv-axis-fact">{AXIS.FACT[ax.FACT.status] ?? ax.FACT.status}</dd>
        <dt>2. 의료적 지지</dt><dd data-testid="jv-axis-support">{AXIS.SUPPORT[ax.SUPPORT.status] ?? ax.SUPPORT.status}</dd>
        <dt>3. 단계 충분성</dt><dd data-testid="jv-axis-stage">{`${STAGE[ax.STAGE.stage] ?? ax.STAGE.stage}: ${AXIS.STAGE[ax.STAGE.verdict] ?? ax.STAGE.verdict} · 진단 기준 ${ax.STAGE.criteria_state ?? '없음'}`}</dd>
        <dt>4. 대안 대비 구별</dt>
        <dd data-testid="jv-axis-disc">{ax.DISCRIM.length === 0 ? '검토 대상 대안 없음' : (
          <ul>{ax.DISCRIM.map((a) => <li key={a.alt}>{`${names?.[a.alt] ?? a.alt}: ${DISC_[a.status] ?? a.status}`}</li>)}</ul>)}</dd>
      </dl>
      <p className="jv-hint">진단 기준 충족은 임상 확정과 같지 않고, 기준 불충족은 배제가 아닙니다.</p>
    </section>
  )
}

// 90회차: 판단 검증 학습판 — 실제 응급실 자료(MIMIC-IV)로 학습한 모델의 재검토 위험도·대안 질환·확인할 검사(서버 MEDMAP_LEARNED90 이 있을 때만)
const pctx = (x) => `${Math.round(x * 100)}%`
export function Learned90({ l, title = true }) {
  if (!l || !Object.keys(l).length) return null
  if (!l.applicable) return <section className="jv-card" data-testid="jv-learned"><h2>판단 검증 학습판</h2><p>{l.reason}</p></section>
  return (
    <section className="jv-card" data-testid="jv-learned">
      {title ? <h2>판단 검증 학습판 <span className="jv-hint">실제 응급실 기록 {l.n_train?.toLocaleString?.() ?? l.n_train}건으로 학습</span></h2>
        : <p className="jv-hint">{`실제 응급실 기록 ${l.n_train?.toLocaleString?.() ?? l.n_train}건으로 학습`}</p>}
      <p data-testid="jv-learned-risk" className={l.alert ? 'jv-warn' : undefined}>
        {`'${l.judgment_ko}' 판단이 입원 뒤 바뀔 위험 ${pctx(l.risk)} — 학습 자료 중 ${l.percentile >= 0.5 ? `상위 ${pctx(1 - l.percentile)}` : `하위 ${pctx(l.percentile)}`}${l.alert ? ' · 재검토 권고' : ''}`}
      </p>
      {l.alternatives?.length > 0 && <p data-testid="jv-learned-alt">{`바뀐다면 가능성 높은 질환: ${l.alternatives.map((a) => `${a.label_ko} ${pctx(a.prob)}`).join(' · ')}`}</p>}
      {(() => {
        const useful = (l.tests ?? []).filter((t) => t.expected_change >= 0.01) // 위험도를 1%p 미만으로 바꾸는 검사는 추천하지 않음
        return <p data-testid="jv-learned-tests">{useful.length ? `결과에 따라 판단이 가장 크게 바뀌는 검사: ${useful.map((t) => `${t.label_ko}(위험도 ±${pctx(t.expected_change)})`).join(' · ')}` : '결과에 따라 이 판단을 크게(1%p 이상) 바꿀 추가 검사 없음'}</p>
      })()}
      <p className="jv-hint" data-testid="jv-learned-inputs">{`지침 근거 검토: ${l.medmap_concern ? '근거 부족·반대 근거 있음(아래 판정)' : '근거 문제 없음'} · 모델이 본 입력 ${l.inputs_used}종`}</p>
    </section>
  )
}

// 89회차: 판정 취약성(바뀌려면 틀려야 하는 기록 사실 최소 수)과 진단 기준·기각 동시 충족(상충). 공개·전체판 공통.
function Kb89({ fragility, conflict }) {
  if (!fragility?.min_flips && !conflict) return null
  return (
    <section className="jv-card" data-testid="jv-kb89">
      {conflict && (
        <div data-testid="jv-conflict">
          <p className="jv-warn">{`⚠ 상충: ${conflict.note}`}</p>
          {(conflict.criteria_met ?? []).length > 0 && (
            <ul>
              {conflict.criteria_met.map((c, i) => <li key={`c${i}`}>{`진단 쪽: ${c.label ?? c}${c.location ? ` [${c.source} ${c.location}]` : ''}`}</li>)}
              {conflict.refuting_met.map((c, i) => <li key={`r${i}`}>{`기각 쪽: ${c.label ?? c}${c.location ? ` [${c.source} ${c.location}]` : ''}`}</li>)}
            </ul>)}
          {(conflict.pivots ?? []).length > 0 && (
            <>
              <p><b>둘을 가르는 관찰</b></p>
              <ul data-testid="jv-conflict-pivots">{conflict.pivots.map((p, i) => (
                <li key={i}>{`${p.labels.join(' / ')} — ${p.current}. ${p.alternatives.map((a) => `${a.value_ko}이면 ${a.leaves_only === 'CRITERIA' ? '진단 쪽만' : '기각 쪽만'}`).join(', ')}`}</li>))}
              </ul>
            </>)}
          {(conflict.checks ?? []).length > 0 && <p data-testid="jv-conflict-checks">{`구별·재확인에 쓰는 정보: ${conflict.checks.map((c) => c.item).join(' · ')}`}</p>}
        </div>)}
      {fragility?.min_flips && <p data-testid="jv-fragility">{`판정 취약성: 기록된 사실 ${fragility.min_flips}개가 틀리면 이 판정이 바뀝니다 — ${fragility.flip_sets.map((f) => f.facts.join(' + ')).join(' / ')}`}</p>}
    </section>
  )
}

function Result({ r }) {
  const run = r.run
  const pl = r.plan
  const names = Object.fromEntries([...(run.alternatives ?? []), ...(run.comorbidity ?? [])].map((a) => [a.disease, a.label ?? a.disease]))
  const N = (d) => (names[d] ? `${names[d]}` : d)
  return (
    <>
      <Axes ax={r.axes} names={names} />
      <section className="jv-card" data-testid="jv-reasons">
        <h2>타당하거나 부족한 이유</h2>
        {(run.reasons ?? []).length === 0 ? <p>부족 이유 없음</p> : <ul>{run.reasons.map((x, i) => <li key={i}>{`${x.code} ${x.why ?? ''}`}</li>)}</ul>}
        {(run.cited_fact_checks ?? []).length > 0 && <ul data-testid="jv-cited">{run.cited_fact_checks.map((c, i) => <li key={i}>{`인용 '${c.raw}': ${c.status} — ${c.why ?? ''}`}</li>)}</ul>}
      </section>
      <section className="jv-card" data-testid="jv-alternatives">
        <h2>대안·동반 질환과 구별 근거</h2>
        {[...(run.alternatives ?? []), ...(run.comorbidity ?? [])].length === 0 ? <p>검토 대상 없음</p> : (
          <ul>{[...run.alternatives, ...run.comorbidity].map((a) => <li key={a.disease}>{`${a.label ?? a.disease} (${a.role === 'B_COMORBIDITY_REVIEW' ? '동반 검토' : '대안'}) · 공유 ${(a.shared ?? []).length} · 후보 특이 ${(a.candidate_specific ?? []).length}`}</li>)}</ul>)}
        {(r.analysis.items ?? []).some((it) => it.pairs.length > 0) && (
          <table className="jv-table" data-testid="jv-disc-table">
            <colgroup><col className="k" /><col className="a" /><col className="d" /><col /></colgroup>
            <thead><tr><th>확인 정보</th><th>대안</th><th>구별</th><th>근거 유형</th></tr></thead>
            <tbody>{r.analysis.items.flatMap((it) => it.pairs.map((p) => (
              <tr key={`${it.key}-${p.alt}`}><td>{it.key}</td><td>{N(p.alt)}</td><td>{p.D1.discrimination}</td><td>{p.D1.labels.join(', ')}</td></tr>)))}</tbody>
          </table>)}
      </section>
      <section className="jv-card" data-testid="jv-questions">
        <h2>질문·기록 확인과 이유</h2>
        {pl.questions.length === 0 ? <p>추가 질문 없음</p> : (
          <ul>{pl.questions.map((q) => <li key={q.key}>{`[${METHOD[q.method_q] ?? q.method_q}] ${q.key} — 다루는 문제: ${(q.addresses ?? []).join(', ')}`}
            {(q.cannot_resolve ?? []).length > 0 && <span className="jv-hint">{` · 이 질문으로 해결 못 함: ${q.cannot_resolve.join(', ')}`}</span>}</li>)}</ul>)}
      </section>
      <section className="jv-card" data-testid="jv-tests">
        <h2>검사 검토와 적용 조건</h2>
        {pl.tests.length === 0 ? <p>검토할 검사 없음</p> : (
          <ul>{pl.tests.map((t) => <li key={t.key} data-testid="jv-test">{`${(t.names ?? [t.key]).join(' · ')}: ${TSTAT[t.test_status] ?? t.test_status} — ${t.why}`}
            {(t.limits ?? []).length > 0 && <span className="jv-hint">{` · 한계: ${t.limits.join(' / ')}`}</span>}</li>)}</ul>)}
        {(pl.not_applicable_tests ?? []).length > 0 && <p className="jv-hint" data-testid="jv-na-tests">{`적용 조건 불충족으로 제안하지 않은 검사: ${pl.not_applicable_tests.map((t) => (t.names ?? [t.key]).join(' · ')).join(', ')}`}</p>}
        <p className="jv-hint">검사 시행 결정은 의료진이 합니다.</p>
      </section>
      <section className="jv-card" data-testid="jv-explanation">
        <h2>설명(계산 결과에서 조립)</h2>
        <ol>{r.explanation_text.map((x, i) => <li key={i}>{x}</li>)}</ol>
        <p data-testid="jv-claim-check">{`설명 주장 자동 점검: 오류 ${r.claim_errors.length}건 · 출력 계약 위반 ${r.contract_violations.length}건`}</p>
      </section>
    </>
  )
}

const CRIT_KO = { MET: '충족', NOT_MET: '불충족', UNDETERMINED: '판정 불가(정보 부족)' }

// 공개 저장소판 결과(서버가 UMLS 지식 DB 없이 공개 코어로 계산 — demo/medmap_demo: 같은 발화 해석기·3값 논리·지침 지식 묶음).
function PublicReview({ r }) {
  const c = r?.criteria ?? {}
  return (
    <section className="jv-card" data-testid="jv-public">
      <h2>{`진단 기준 검토 — ${r?.judgment?.disease ?? ''} · ${r?.judgment?.stage ?? ''}`}</h2>
      <p className="jv-hint">공개 코어 결과입니다(UMLS 개념 관계를 쓰는 대안 탐색·양방향 구별은 전체판에서만 계산). 충족은 확정과 같지 않고, 불충족은 배제가 아닙니다.</p>
      <p data-testid="jv-public-state"><b>{CRIT_KO[c.state] ?? c.state}</b></p>
      {(c.satisfied_or_missing_paths ?? []).length > 0 && c.state !== 'MET' && (
        <ul data-testid="jv-public-paths">{c.satisfied_or_missing_paths.map((p, i) => <li key={i}>{`충족하려면 필요: ${p.join(' + ')}`}</li>)}</ul>)}
      <Kb89 fragility={r?.fragility} conflict={r?.conflict} />
      {r?.next_checks?.first && (
        <p data-testid="jv-public-next">{`다음 확인(평균 확인 수 최소): ${r.next_checks.first} — 평균 ${r.next_checks.expected}개로 판정 확정 · 정해진 순서대로면 ${r.next_checks.fixed_order_expected}개`}</p>)}
      {(r?.next_checks?.decisive_set ?? []).length > 0 && (
        <p className="jv-hint" data-testid="jv-public-decisive">{`어떤 결과가 나와도 판정이 확정되는 최소 확인: ${r.next_checks.decisive_set.join(' + ')}`}</p>)}
      {Object.keys(c.evidence ?? {}).length > 0 && (
        <ul>{Object.entries(c.evidence).map(([k, v]) => <li key={k}>{`근거 ${k}: ${v}`}</li>)}</ul>)}
      {(r?.safety ?? []).length > 0 && (
        <ul data-testid="jv-public-safety">{r.safety.map((s, i) => <li key={i} className="jv-warn">{`⚠ ${s.label ?? s.rule ?? JSON.stringify(s)}${s.source ? ` [${s.source}]` : ''}`}</li>)}</ul>)}
      {(r?.differential ?? []).length > 0 && (
        <ul data-testid="jv-public-diff">{r.differential.map((d, i) => <li key={i}>{`감별: ${d.label ?? d.candidate}${d.why ? ` — ${d.why}` : ''}`}</li>)}</ul>)}
      {(r?.info_items ?? []).length > 0 && (
        <ul data-testid="jv-public-info">{r.info_items.map((x, i) => <li key={i}>{`확인 정보: ${x.item}${x.source ? ` [${x.source}]` : ''}`}</li>)}</ul>)}
    </section>
  )
}

export default function VerifyApp({ api = { jvVerify, jvUpdate, jvVerifyUtterance }, voice = true }) {
  const [utt, setUtt] = useState('')
  const [understood, setUnderstood] = useState(null)
  const [pub, setPub] = useState(null)
  const [demo, setDemo] = useState('pe')
  const [input, setInput] = useState(JSON.stringify({ judgment: DEMOS.pe.judgment, observations: DEMOS.pe.observations }, null, 2))
  const [policy, setPolicy] = useState('T2')
  const [res, setRes] = useState(null)
  const [hist, setHist] = useState([])
  const [err, setErr] = useState(null)
  const [pending, setPending] = useState(false)
  const [newObs, setNewObs] = useState('[]')
  const [reviewAt, setReviewAt] = useState(`${T}12:00:00+00:00`)

  const choose = (k) => {
    setDemo(k)
    setInput(JSON.stringify({ judgment: DEMOS[k].judgment, observations: DEMOS[k].observations }, null, 2))
  }
  const run = async () => {
    setErr(null); setPending(true)
    try {
      const body = { ...JSON.parse(input), policy, source: 'STRUCTURED_DEMO' }
      const r = await api.jvVerify(body)
      setRes(r); setHist([{ version: r.version, result: r.result }])
    } catch (e) { setErr(String(e?.message ?? e)) } finally { setPending(false) }
  }
  const runUtterance = async (text, source = 'TYPED') => {
    const t = (text ?? utt).trim()
    if (!t) return
    setErr(null); setPending(true); setUnderstood(null)
    try {
      const r = await api.jvVerifyUtterance({ text: t, policy, source })
      setUnderstood({ parsed: r.parsed, timing: r.timing_ms ?? { server_total: r.server_ms } })
      setPub(r.status === 'PUBLIC_CORE' ? r.public_review : null)
      if (r.status === 'OK') { setRes(r); setHist([{ version: r.version, result: r.result }]) } else { setRes(null); setHist([]) }
    } catch (e) { setErr(String(e?.message ?? e)) } finally { setPending(false) }
  }
  const onVoice = (text) => { setUtt(text); runUtterance(text, 'VOICE') }   // 음성 인식이 끝나면 확인 단계 없이 바로 검증(사용자 결정)
  const update = async () => {
    setErr(null); setPending(true)
    try {
      const r = await api.jvUpdate(res.session_id, { new_observations: JSON.parse(newObs), review_at: reviewAt })
      setRes(r); setHist((h) => [...h, { version: r.version, result: r.result }])
    } catch (e) { setErr(String(e?.message ?? e)) } finally { setPending(false) }
  }
  const cur = res?.result
  return (
    <div className="jv-app">
      <header className="jv-header">
        <h1>의료진 판단 검증</h1>
        <p className="jv-hint">연구용 개발·시연 화면 · 임상 사용 금지 · 결과는 서버 판단 검증 코어의 실제 실행 결과(UMLS 지식 DB 가 없는 공개판은 공개 코어 — 아래 패널에 표시)</p>
      </header>
      <section className="jv-card" data-testid="jv-speech">
        <h2>말로 판단 입력</h2>
        <p className="jv-hint">예: 흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다 · 음성은 이 컴퓨터 안에서만 글로 바뀝니다</p>
        {voice && <StreamingVoiceInput onTranscript={onVoice} disabled={pending} />}
        <textarea className="jv-input" value={utt} onChange={(e) => setUtt(e.target.value)} rows={3} data-testid="jv-utt" aria-label="의사 판단 문장" placeholder="말하거나 직접 입력하세요" />
        <button type="button" className="button" onClick={() => runUtterance()} disabled={pending || !utt.trim()} data-testid="jv-utt-run">문장으로 검증</button>
        {pending && <span role="status"> 계산 중…</span>}
      </section>
      {understood && <Understood p={understood.parsed} timing={understood.timing} />}
      {pub && <PublicReview r={pub} />}
      <section className="jv-card">
        <h2>구조화 입력(JSON, 개발용)</h2>
        <label>시연용 합성 입력 불러오기{' '}
          <select value={demo} onChange={(e) => choose(e.target.value)} data-testid="jv-demo">
            {Object.entries(DEMOS).map(([k, d]) => <option key={k} value={k}>{d.label}</option>)}
          </select></label>
        <textarea className="jv-input" value={input} onChange={(e) => setInput(e.target.value)} rows={14} data-testid="jv-input" aria-label="판단·관측 입력(JSON)" />
        <label>정책{' '}
          <select value={policy} onChange={(e) => setPolicy(e.target.value)} data-testid="jv-policy">
            <option value="T3">T3 — 현재 판단 + 대안·동반 구별</option>
            <option value="T2">T2 — 현재 판단만</option>
          </select></label>{' '}
        <button type="button" className="button" onClick={run} disabled={pending} data-testid="jv-run">검증 실행</button>
        {pending && <span role="status"> 계산 중…</span>}
        {err && <p role="alert" className="jv-error">{`오류: ${err}`}</p>}
      </section>
      {cur && (
        <>
          <p data-testid="jv-version">{`세션 ${res.session_id} · 판 ${res.version}`}</p>
          {cur.changes && (
            <section className="jv-card" data-testid="jv-changes">
              <h2>이전 판단과 달라진 점</h2>
              <ul>
                <li>{`상태: ${cur.changes.states.before.join(', ')} → ${cur.changes.states.after.join(', ')}`}</li>
                <li>{`진단 기준: ${cur.changes.criteria.before} → ${cur.changes.criteria.after}`}</li>
                {Object.entries(cur.changes.axes).map(([k, v]) => <li key={k}>{`${k}: ${v.before} → ${v.after}`}</li>)}
                <li>{`바뀐 이유(조건 변화): ${cur.changes.why.join(' / ')}`}</li>
                <li>{`반영한 정보: ${cur.changes.caused_by.join(', ')}`}</li>
              </ul>
            </section>)}
          <Learned90 l={res?.learned90} />
          <Kb89 fragility={res?.kb89?.fragility} conflict={res?.kb89?.conflict} />
          <Result r={cur} />
          <section className="jv-card" data-testid="jv-update">
            <h2>실제 응답·검사 결과 입력(판단 갱신)</h2>
            <textarea className="jv-input" value={newObs} onChange={(e) => setNewObs(e.target.value)} rows={6} aria-label="새 관측(JSON 배열)" data-testid="jv-newobs" />
            <label>검토 시각 <input value={reviewAt} onChange={(e) => setReviewAt(e.target.value)} data-testid="jv-reviewat" /></label>{' '}
            <button type="button" className="button" onClick={update} disabled={pending} data-testid="jv-update-run">반영</button>
          </section>
          <section className="jv-card" data-testid="jv-history">
            <h2>판단 기록(이전 판 보존)</h2>
            <ol>{hist.map((h) => <li key={h.version}>{`판 ${h.version}: ${h.result.run.states.join(', ')} · 단계 ${h.result.axes.STAGE.verdict}`}</li>)}</ol>
          </section>
        </>
      )}
      <p className="jv-hint">{`현재 입력 관측: ${(() => { try { return JSON.parse(input).observations.map(obsLine).join(' / ') } catch { return '입력 형식 오류' } })()}`}</p>
    </div>
  )
}
