import { useEffect, useState } from 'react'
import { cdssReview, cdssSupport, ctpaReport } from '../../api/integrationClient.js'

// BASE-08 연구용 기본 CDSS 진단 검토(TRACK A 엔진, /v1/integration/cdss/review). 기존 49질환 감별 후보와 별개.
// BASE-09: 지원 질환·관찰 입력 어휘는 서버(/support)의 질병 지식 묶음에서 받는다. 검사 결과 확인 시각을 따로 입력(없으면 서버가 사용하지 않음 — 채취 시각으로 대체 안 함).
// 확률·점수 없음. 화면은 서버가 실제로 낸 결과만 그린다(가상 결과 없음). 임상 승인 제품이 아니다.
const TESTS = [
  ['SCR', '크레아티닌', 'mg/dL'], ['UACR', '소변 알부민/크레아티닌 비', 'mg/g'], ['K', '칼륨', 'mEq/L'], ['BUN', '요소질소', 'mg/dL'],
  ['HCO3', '중탄산', 'mEq/L'], ['HB', '혈색소', 'g/dL'], ['EGFR', '검사실 보고 사구체여과율', 'mL/min/1.73m2'],
  ['HBA1C', '당화혈색소', '%'], ['FPG', '공복 혈당', 'mg/dL'], ['GLU', '혈당(무작위)', 'mg/dL'], ['OGTT2H', '75 g 당부하 2시간 혈당', 'mg/dL'],
  ['FERRITIN', '페리틴', 'ug/L'], ['CRP', 'C반응단백', 'mg/L'], ['BNP', 'BNP', 'pg/mL'], ['NTPROBNP', 'NT-proBNP', 'pg/mL'], ['TNI', '고감도 트로포닌 I', 'ng/L'],
  ['RR', '호흡수', '/min'], ['HR', '심박수', '/min'],
]
const TEST_LABEL = Object.fromEntries(TESTS.map(([k, l]) => [k, l]))
const LOINC_LABEL = { 'LOINC:2160-0': '크레아티닌', 'LOINC:9318-7': '소변 알부민/크레아티닌 비', 'LOINC:2823-3': '칼륨', 'LOINC:3094-0': '요소질소', 'LOINC:1963-8': '중탄산',
  'LOINC:718-7': '혈색소', 'LOINC:33914-3': '검사실 사구체여과율', 'LOINC:4548-4': '당화혈색소', 'LOINC:1558-6': '공복 혈당', 'LOINC:2345-7': '혈당', 'LOINC:1518-0': '당부하 2시간 혈당',
  'LOINC:2276-4': '페리틴', 'LOINC:1988-5': 'C반응단백', 'LOINC:30934-4': 'BNP', 'LOINC:33762-6': 'NT-proBNP', 'LOINC:89579-7': '고감도 트로포닌 I', 'LOINC:9279-1': '호흡수', 'LOINC:8867-4': '심박수' }
const CRIT = { MET: '충족', OBSERVED_NOT_MET: '관측 미충족(배제 아님)', INSUFFICIENT: '정보 부족', NOT_ASSESSED: '평가하지 않음(입력 범위 밖)' }
const DROP = (r) => (r.includes('(') ? r.slice(r.indexOf('(') + 1, r.lastIndexOf(')')) : ({ UNSUPPORTED_TEST_CODE: '지원하지 않는 검사 종류', WEIGHT_AFTER_AS_OF: '판단 시점 이후 체중',
  AVAILABLE_BEFORE_COLLECTED: '결과 시각이 채취보다 빠름', UNSUPPORTED_OBSERVATION_CODE: '등록되지 않은 관찰 항목' }[r] ?? '사용할 수 없는 입력'))
const SUGGEST = ['급성 신손상', '만성 신장병', '급성 신손상 3단계', 'COPD 악화']
const EXIST_PREFIX = [['GUIDELINE_REJECTION', '지침상 진단 기각 권고 조합 — 자동 배제 아님(의사 확인)'], ['CONFLICTING_EVIDENCE', '기준 충족과 기각 권고 조합이 함께 있음(의사 확인)'],
  ['CRITERIA_NOT_MET', '관측 자료에서 기준 미충족(배제 아님)'], ['OBSERVED_CRITERIA_NOT_MET', '일부 기준 관측 미충족·나머지 미확인(배제 아님)'], ['INSUFFICIENT_DATA', '정보 부족 — 판단 보류']]
const existLabel = (ex) => EXIST[ex] ?? (EXIST_PREFIX.find(([k]) => String(ex).startsWith(k))?.[1]) ?? ex
const PATH = { MET: '충족', NOT_MET_OBSERVED: '관측 미충족', UNKNOWN: '미확인', CONFLICT: '기록 충돌' }
const EXIST = {
  CRITERIA_MET: '진단 기준 충족(최종 판단은 의사)', CHRONICITY_CRITERIA_MET: '만성성 기준 충족(최종 판단은 의사)', INSUFFICIENT_DATA: '정보 부족 — 판단 보류',
  NOT_EVALUABLE: '평가 불가(지원 지식 없음)',
}
const LEVEL = { SUPPORTED_RESEARCH: '연구용 지원', PARTIAL_EXISTING_MODULE: '부분 지원(기존 모듈, 미검증)', NOT_SUPPORTED: '미지원',
  L0: 'L0 개념만', L1: 'L1 관계만', L2: 'L2 규칙 실행', L3: 'L3 연구용 진단 검토(독립 검증 없음)', L4: 'L4 독립 검증' }
const STATUS_AKI = {
  ACTIVE_EARLY: '현재 AKI 기준 충족(발생 48시간 이내)', ACTIVE_PERSISTENT: '현재 AKI 지속(48시간 초과)', ACTIVE_AKD_RANGE: '7일 이상 지속 — AKD 범위',
  REVERSAL_UNCONFIRMED: '현재 기준 미충족 또는 일부 미확인 — 회복 확정 안 함', SUSTAINED_REVERSAL: '48시간 이상 기준 미충족 유지(회복)',
  NO_AKI_OBSERVED: '관측 자료에서 AKI 기준 미충족', UNDETERMINED: '판정 불가(정보 부족)',
}

function nowIso() {
  return new Date().toISOString().slice(0, 16)
}
const toUtc = (local) => (local ? new Date(local).toISOString() : null)
const pad = (n) => String(n).padStart(2, '0')
const localTime = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}` }
const stripTag = (w) => String(w ?? '').replace(/^\[[A-Z_]+\]\s*/, '')
const ITEM_KO = { URINE_OUTPUT: '소변량 기록', REPEAT_SCR: '크레아티닌 반복', DIALYSIS_HISTORY: '투석 이력', PAST_SCR: '과거 크레아티닌', PAST_EGFR: '과거 사구체여과율',
  UACR: '소변 알부민', REPEAT_EGFR_ACR_3MO: '3개월 뒤 반복 검사', BODY_WEIGHT: '체중', MEDICATION_HISTORY: '약물 이력', ELECTROLYTES_ACIDBASE: '전해질' }
function describeChange(c) {
  if (c.item === '_next') return `추가 정보 목록: ${(c.before ?? []).map((x) => ITEM_KO[x] ?? '기타 항목').join(', ') || '없음'} → ${(c.after ?? []).map((x) => ITEM_KO[x] ?? '기타 항목').join(', ') || '없음'}`
  const b = c.before ?? {}, a = c.after ?? {}
  const parts = []
  if (b.existence !== a.existence) parts.push(`기준 평가 ${b.existence ? existLabel(b.existence) : '없음'} → ${a.existence ? existLabel(a.existence) : '없음'}`)
  if (b.aki_current !== a.aki_current) parts.push(`현재 병기 ${b.aki_current ?? '판정 불가'} → ${a.aki_current ?? '판정 불가'}`)
  if (b.ckd_overall !== a.ckd_overall) parts.push('만성 신장병 기준별 판단 변경')
  if ((b.unexplained ?? []).length !== (a.unexplained ?? []).length) parts.push(`설명되지 않는 소견 ${(b.unexplained ?? []).length} → ${(a.unexplained ?? []).length}건`)
  if ((b.contradicting ?? []).length !== (a.contradicting ?? []).length) parts.push(`모순 소견 ${(b.contradicting ?? []).length} → ${(a.contradicting ?? []).length}건`)
  if (String(b.criteria_met) !== String(a.criteria_met)) parts.push('충족 기준 변경')
  return `${c.item}: ${parts.join(' · ') || '세부 근거 변경'}`
}

function Source({ s, obsLabel }) {
  if (!s) return null
  if (s.kind === 'OBS') {
    return (
      <span className="cdss-src" data-testid="cdss-source">
        {`${obsLabel?.[s.code] ?? '관찰 항목'}${s.value != null ? ` ${s.value}` : ''}${s.status === 'ABSENT' ? ' 없음' : ''} · 기록 ${localTime(s.at)}`}
      </span>
    )
  }
  return (
    <span className="cdss-src" data-testid="cdss-source">
      {`${LOINC_LABEL[s.test] ?? s.kind} ${s.value ?? ''} ${s.unit ?? ''}`.trim()}
      {s.collected_at ? ` · 채취 ${localTime(s.collected_at)}` : ''}
    </span>
  )
}

function Findings({ title, rows, testid, obsLabel }) {
  return (
    <div className="cdss-findings" data-testid={testid}>
      <h4>{title}</h4>
      {rows.length ? (
        <ul>{rows.map((x) => <li key={x.event_id}><Source s={x.source_input} obsLabel={obsLabel} /> <span className="hint">{x.category_label}</span></li>)}</ul>
      ) : <p className="hint">없음</p>}
    </div>
  )
}

const SUSP = { SUPPORTED: '추가 검토를 뒷받침하는 근거 있음', INFO_NEEDED: '구별에 필요한 정보 부족', WEAK: '현재 확인된 근거가 약함', NOT_ASSESSABLE: '검토 필요성을 평가할 수 없음' }

function SuspicionBlock({ s, obsLabel }) {
  if (!s) return null
  const rules = (s.rules ?? []).filter((x) => x.status === 'SATISFIED' || x.status === 'PARTIAL')
  const missing = s.missing_for_distinction_labels ?? (s.missing_for_distinction ?? []).map((l) => obsLabel?.[l] ?? '등록 항목')
  return (
    <div className="cdss-findings" data-testid="cdss-suspicion">
      <h4>의심 질환 검토(진단 기준 평가와 별도)</h4>
      <p data-testid="cdss-suspicion-state">{SUSP[s.state] ?? s.state}</p>
      {rules.length > 0 && <ul>{rules.map((x) => <li key={x.id}>{`${x.status === 'SATISFIED' ? '근거' : '일부 관측'}: ${x.label}`}<span className="hint">{` — ${x.source?.id ?? ''} ${x.source?.location ?? ''}`}</span></li>)}</ul>}
      {(s.against ?? []).map((x) => <p key={x.id} className="hint" data-testid="cdss-suspicion-against">{`반대 근거: ${x.label}`}</p>)}
      {missing.length > 0 && <p className="hint" data-testid="cdss-suspicion-missing">{`구별에 필요한 정보: ${missing.join(', ')}`}</p>}
      {(s.actions ?? []).length > 0 && <ul data-testid="cdss-suspicion-actions">{s.actions.map((a, i) => <li key={i}>{`${a.kind_ko}: ${a.item}`}</li>)}</ul>}
    </div>
  )
}

const TIER = { T1: '진단 기준 충족', T2: '기존 질환으로 설명되지 않는 구별 근거', T3: '기존 질환에 가려질 수 있음', INFO_ONLY: '후보 아님 — 구별 정보 부족', REFUTED: '강한 반박 근거', NONE: '근거 없음' }
const REL = (r) => r.startsWith('EXPLAINED_BY') ? '기존 질환으로 설명 가능' : r.startsWith('SHARED') ? '여러 질환 공유' : r.startsWith('DISTINGUISHING') ? '새 질환 구별 소견'
  : r === 'UNEXPLAINED_BY_EXISTING' ? '기존 질환으로 설명 안 됨' : r.startsWith('CONTRADICTS') ? '기존 질환 경과와 모순' : r === 'NEW_OR_WORSENING' ? '새로 나타남·악화' : r

function ComboCard({ c, lbl }) {
  if (!c) return null
  const L = (l) => lbl?.[l] ?? l
  return (
    <div className="cdss-card" data-testid="cdss-combo">
      <h3>복합질환 검토(기존 질환에 가려진 새 질환 — 진단 기준 평가와 별도)</h3>
      <p data-testid="cdss-combo-existing"><strong>기존 질환: </strong>{c.existing.length ? c.existing.map((e) => `${e.label}(${e.current_state === 'EXACERBATION_SUPPORTED' ? '악화 표지 있음' : '기저 상태'})`).join(', ') : '입력 없음'}</p>
      <p className="hint" data-testid="cdss-combo-wd">{`현재 잠정 진단: ${c.working_diagnoses.length ? c.working_diagnoses.map((w) => w.label).join(', ') : '없음'} — 근거로 쓰지 않음`}</p>
      <h4>새 질환 후보(검토 순서 — 확률 아님)</h4>
      {c.candidates.length ? (
        <ol data-testid="cdss-combo-candidates">{c.candidates.map((x) => (
          <li key={x.concept}><strong>{x.label}</strong>{` — ${TIER[x.tier]}`}
            {x.distinguishing.length > 0 && <span className="hint">{` · 구별 소견: ${x.distinguishing.map(L).join(', ')}`}</span>}
            {x.shared.length > 0 && <span className="hint">{` · 공유 소견: ${x.shared.map(L).join(', ')}`}</span>}
            {x.contradicts_existing.length > 0 && <span className="hint">{` · 기존 질환 경과와 모순: ${x.contradicts_existing.map((z) => L(z.literal)).join(', ')}`}</span>}
            {x.against.length > 0 && <span className="hint">{` · 반박 근거: ${x.against.map((z) => z.label).join(', ')}`}</span>}
          </li>))}</ol>
      ) : <p className="hint" data-testid="cdss-combo-none">근거 있는 새 질환 후보 없음</p>}
      {c.not_candidates.filter((x) => x.tier === 'INFO_ONLY' || x.tier === 'REFUTED').length > 0 && (
        <p className="hint" data-testid="cdss-combo-info-only">{`후보 아님: ${c.not_candidates.filter((x) => x.tier === 'INFO_ONLY' || x.tier === 'REFUTED').map((x) => `${x.label}(${TIER[x.tier]})`).join(', ')}`}</p>
      )}
      <h4>소견별 설명 관계(설명 가능 ≠ 원인 확정)</h4>
      <ul data-testid="cdss-combo-findings">{c.findings.map((f) => <li key={f.literal}>{`${f.label}: ${[...new Set(f.relations.map(REL))].join(' · ') || '관계 없음'}`}</li>)}</ul>
      <h4>가설 비교</h4>
      <ul data-testid="cdss-combo-hypotheses">{c.hypotheses.map((h) => <li key={h.id}>{`${h.label} — ${h.kind === 'H2_COEXISTING_NEW' ? TIER[h.status] ?? h.status : h.status}`}</li>)}</ul>
      {(c.information ?? []).length > 0 && (
        <><h4>가설 구별에 필요한 정보(제안 — 의료 행위 지시 아님)</h4>
        <ul data-testid="cdss-combo-info">{c.information.map((i) => <li key={i.literal}>{`${i.label}: ${i.effect.join(' / ')}`}</li>)}</ul></>
      )}
      {(c.changes_from_previous ?? []).length > 0 && (
        <ul data-testid="cdss-combo-changes">{c.changes_from_previous.map((x) => <li key={x.concept}>{`${[...c.candidates, ...c.not_candidates].find((z) => z.concept === x.concept)?.label ?? '지원 질환'} 새 질환 검토: ${TIER[x.before] ?? x.before} → ${TIER[x.after] ?? x.after}`}</li>)}</ul>
      )}
    </div>
  )
}

function ReviewCard({ r, obsLabel, dzLabel }) {
  const ex = r.existence?.status ?? ''
  const aki = r.aki_state
  const ckd = r.ckd_criteria
  return (
    <article className="cdss-card" data-testid="cdss-review-card">
      <header className="cdss-card__head">
        <h3>{r.label}</h3>
        <span className="doctor-chip" data-testid="cdss-support-level">{LEVEL[r.support_level] ?? r.support_level}</span>
      </header>
      <p className="hint" data-testid="cdss-working-dx">{`의사가 입력한 잠정 진단: ${r.label}(근거로 쓰지 않음)`}</p>
      <p data-testid="cdss-existence"><strong>기준 평가: </strong>{existLabel(ex)}</p>
      {(r.certainty?.criteria_paths ?? []).length > 0 && (
        <ul className="cdss-paths" data-testid="cdss-criteria-paths">{r.certainty.criteria_paths.map((c) => <li key={c.id}>{`진단 경로 ${c.label}: ${PATH[c.status] ?? c.status}`}</li>)}</ul>
      )}
      {(r.contradicting_rules ?? []).map((c, i) => <p key={i} className="notice" data-testid="cdss-rejection">{`${c.observed} — ${c.limit}`}</p>)}
      {(r.applicability_exclusions ?? []).map((x) => <p key={x.literal} className="hint" data-testid="cdss-applicability">{`적용 범위 밖: ${x.label}`}</p>)}
      {(r.severity?.items ?? []).filter((x) => x.status === 'PRESENT').map((x) => <p key={x.id} data-testid="cdss-subtype">{`세부 유형·중증도: ${x.label}`}</p>)}
      {aki && (
        <p data-testid="cdss-aki-state"><strong>현재 상태: </strong>{STATUS_AKI[aki.status] ?? aki.status}
          {aki.current_stage != null ? ` · 현재 병기 ${aki.current_stage}` : ''}{` · 관측 최대 병기 ${aki.peak_stage_observed}`}
          {aki.history_7d ? ' · 최근 7일 발생 이력 있음' : ''}</p>
      )}
      {ckd && (
        <p data-testid="cdss-ckd-criteria"><strong>기준별: </strong>{`사구체여과율 기준 ${CRIT[ckd.criteria.gfr_lt_60_ge_3mo]} · 알부민뇨 기준 ${CRIT[ckd.criteria.albuminuria_ge_30_ge_3mo]} · 기타 손상 표지 ${CRIT[ckd.criteria.other_damage_markers]}`}</p>
      )}
      {r.note && <p className="hint">{r.note}</p>}
      <div className="cdss-grid">
        <Findings title="지지 근거" rows={r.supporting} testid="cdss-supporting" obsLabel={obsLabel} />
        <Findings title="양립 가능(비특이)" rows={r.compatible ?? []} testid="cdss-compatible" obsLabel={obsLabel} />
        <Findings title="약화 근거" rows={r.weakening} testid="cdss-weakening" obsLabel={obsLabel} />
        <Findings title="모순·기각 근거" rows={r.contradicting} testid="cdss-contradicting" obsLabel={obsLabel} />
        <Findings title="현재 진단만으로 설명되지 않는 소견" rows={r.unexplained} testid="cdss-unexplained" obsLabel={obsLabel} />
        <Findings title="해석·평가 불가" rows={r.not_evaluable} testid="cdss-not-evaluable" obsLabel={obsLabel} />
      </div>
      <div className="cdss-findings" data-testid="cdss-unconfirmed">
        <h4>미확인 기준(음성 아님)</h4>
        {(r.certainty?.criteria_unconfirmed ?? []).length ? (
          <ul>{r.certainty.criteria_unconfirmed.map((c, i) => { const k = typeof c === 'string' ? c : (c.literal ?? ''); return <li key={i}>{r.certainty.labels?.[k] ?? c.label ?? '등록 기준'}</li> })}</ul>
        ) : <p className="hint">없음</p>}
      </div>
      {(r.differential?.candidates ?? []).length > 0 && (
        <div className="cdss-findings" data-testid="cdss-differential">
          <h4>감별·공존 검토</h4>
          <ul>{r.differential.candidates.map((c) => <li key={c.candidate}>{`${dzLabel?.[c.candidate] ?? ({ 'MM:AKI': '급성 신손상', 'MM:CKD': '만성 신장병', 'MM:PE': '폐색전증' })[c.candidate] ?? '이 엔진 미지원 질환'} — ${c.why}`}</li>)}</ul>
        </div>
      )}
      <SuspicionBlock s={r.suspicion} obsLabel={obsLabel} />
      {(r.info_needs?.criteria ?? []).length > 0 && (
        <div className="cdss-findings" data-testid="cdss-info-needs">
          <h4>진단 기준 판단에 필요한 추가 정보</h4>
          <ul>{r.info_needs.criteria.map((x, i) => <li key={i}>{x.item}</li>)}</ul>
        </div>
      )}
    </article>
  )
}

const CAT_KO = { EXPLICIT_POSITIVE: '급성 PE 있음', EXPLICIT_NEGATIVE: 'PE 없음', PERSISTENT_POSITIVE: '이전과 같은 혈전(지속)', CHRONIC_POSITIVE: '만성 혈전' }

// 88회차: CT 판독문 붙여넣기 → EXP-02 v3b 문장 분류 + CTPA 범주 제안. 의사가 '관찰에 추가'를 눌러야 검토에 들어간다.
function CtpaFromReport({ onAdd, api = ctpaReport }) {
  const [text, setText] = useState('')
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const go = async () => { setErr(null); try { setRes(await api(text)) } catch (e) { setErr(e?.code || 'FAILED') } }
  return (
    <details className="cdss-lab" data-testid="cdss-ctpa">
      <summary>CT 판독문으로 채우기(영문, 연구용 제안)</summary>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} aria-label="CT 판독문" placeholder="예: Acute segmental pulmonary embolism in the right lower lobe." data-testid="cdss-ctpa-text" />
      <button type="button" className="button" onClick={go} disabled={!text.trim()} data-testid="cdss-ctpa-run">판독문 읽기</button>
      {err && <p role="alert">판독문을 읽지 못했습니다({err}).</p>}
      {res && (
        <div data-testid="cdss-ctpa-result">
          <ul>{res.sentences.map((s, i) => <li key={i}><b>{s.categories.map((c) => CAT_KO[c] ?? c).join(', ')}</b> — {s.sentence}</li>)}</ul>
          {res.proposed ? (
            <p>제안: CTPA 결과 = <b>{res.proposed.value}</b> <span className="hint">({res.proposed.basis})</span>{' '}
              <button type="button" className="button" onClick={() => onAdd(res.proposed)} data-testid="cdss-ctpa-add">관찰에 추가</button></p>
          ) : <p className="hint">범주를 제안하지 않습니다({res.acute_pe == null ? '급성 여부 판단 불가 — 만성·지속만 또는 언급 없음' : '혈전 위치가 없어 범주를 고를 수 없음'}). 위에서 직접 고르세요.</p>}
          <p className="hint">{res.engine} · {res.note}</p>
        </div>)}
    </details>
  )
}

export default function CdssReviewSection({ session, demographics, api }) {
  const call = api?.cdssReview ?? cdssReview
  const getSupport = api ? api.cdssSupport : cdssSupport
  const [support, setSupport] = useState(null)
  const [obs, setObs] = useState([])
  const [obsDraft, setObsDraft] = useState({ dz: '', code: '', status: 'PRESENT', value: '', at: '' })
  useEffect(() => { if (getSupport) getSupport().then(setSupport).catch(() => setSupport(null)) }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  const catalog = support?.observations_by_disease ?? {}
  const obsLabel = Object.fromEntries(Object.values(catalog).flatMap((d) => d.observations.map((o) => [o.code, o.label.split('(')[0]])))
  const dzLabel = Object.fromEntries(Object.entries(support?.support ?? {}).map(([k, v]) => [k, v.label]))
  const suggest = support ? Object.entries(support.support).filter(([, v]) => v.level === 'L3').map(([, v]) => v.label) : SUGGEST
  const obsRows = catalog[obsDraft.dz]?.observations ?? []
  const obsRow = obsRows.find((o) => o.code === obsDraft.code)
  const addObs = () => {
    if (!obsDraft.code || !obsDraft.at || (obsRow?.value_type !== 'NONE' && obsDraft.value === '')) return
    const v = obsRow?.value_type === 'NUMBER' ? Number(obsDraft.value) : (obsDraft.value || null)
    setObs([...obs, { code: obsDraft.code, status: obsDraft.status, value: v, at: toUtc(obsDraft.at), _local: obsDraft.at }])
    setObsDraft({ ...obsDraft, value: '' })
  }
  const [asOf, setAsOf] = useState(nowIso())
  const [wds, setWds] = useState([])
  const [wdText, setWdText] = useState('')
  const [known, setKnown] = useState([])
  const [knownText, setKnownText] = useState('')
  const [labs, setLabs] = useState([])
  const [draft, setDraft] = useState({ test: 'SCR', value: '', unit: 'mg/dL', collected: '', available: '', refLow: '', refHigh: '', method: '' })
  const [result, setResult] = useState(null)
  const [lastReq, setLastReq] = useState(null)
  const [error, setError] = useState(null)
  const [pending, setPending] = useState(false)

  const addWd = (label) => {
    const l = label.trim()
    if (!l || wds.some((w) => w.label === l)) return
    setWds([...wds, { label: l, entered_at: toUtc(asOf) }])
    setWdText('')
  }
  const addKnown = (label) => {
    const l = label.trim()
    if (!l || known.some((k) => k.label === l)) return
    setKnown([...known, { label: l }])
    setKnownText('')
  }
  const addLab = () => {
    if (draft.value === '' || !draft.collected) return
    const v = Number(draft.value)
    const ref = draft.refLow !== '' && draft.refHigh !== '' ? [Number(draft.refLow), Number(draft.refHigh)] : null
    setLabs([...labs, { test: draft.test, value: Number.isFinite(v) ? v : draft.value, unit: draft.unit || null, collected_at: toUtc(draft.collected), _local: draft.collected,
      ...(draft.available ? { available_at: toUtc(draft.available) } : {}), ...(ref ? { ref } : {}), ...(draft.method ? { method: draft.method } : {}) }])
    setDraft({ ...draft, value: '' })
  }
  const run = async () => {
    setPending(true); setError(null)
    const req = { patient_id: 'doctor-screen-patient', as_of: toUtc(asOf), demographics: demographics ?? {}, labs: labs.map(({ _local, ...l }) => l),
      ...(obs.length ? { observations: obs.map(({ _local, ...o }) => o) } : {}),
      working_diagnoses: wds.map((w) => ({ ...w, entered_at: w.entered_at <= toUtc(asOf) ? w.entered_at : toUtc(asOf) })),
      ...(known.length ? { known_conditions: known } : {}),
      ...(session ? { session } : {}), ...(lastReq ? { previous: lastReq } : {}) }
    try {
      const out = await call(req)
      setResult(out)
      setLastReq({ ...req, previous: null })
    } catch (e) {
      setError(e?.code ?? e?.message ?? 'CDSS_ERROR')
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="doctor-section cdss" aria-labelledby="cdss-title" data-testid="cdss-section">
      <h2 id="cdss-title">진단 검토 <span className="doctor-chip" data-testid="cdss-research-badge">연구용 · 임상 승인 아님</span></h2>
      <p className="hint">의사가 입력한 잠정 진단을 검사·관찰 기록과 진단 기준으로 검토합니다. 위의 49질환 감별 후보(합성 자료 모델)와 다른 엔진입니다. 지원 질환과 지원 수준은 아래 목록(연구용 — 독립 임상 검증 없음)이며, 목록 밖 질환은 평가 불가로 표시합니다.</p>
      {support && (
        <p className="hint" data-testid="cdss-support-list">{`지원 질환(L3 연구용): ${Object.values(support.support).filter((v) => v.level === 'L3').map((v) => v.label).join(', ')}`}</p>
      )}

      <div className="cdss-form">
        <label>판단 시점 <input type="datetime-local" value={asOf} onChange={(e) => setAsOf(e.target.value)} data-testid="cdss-asof" /></label>
        <div>
          <label>잠정 진단 <input value={wdText} onChange={(e) => setWdText(e.target.value)} placeholder="예: 급성 신손상" data-testid="cdss-wd-input" /></label>
          <button type="button" className="button" onClick={() => addWd(wdText)} data-testid="cdss-wd-add">추가</button>
          <span className="cdss-suggest">{suggest.map((s) => <button type="button" key={s} className="doctor-chip" onClick={() => addWd(s)}>{s}</button>)}</span>
          <ul data-testid="cdss-wd-list">{wds.map((w) => (
            <li key={w.label}>{w.label} <button type="button" className="cdss-x" aria-label={`${w.label} 삭제`} onClick={() => setWds(wds.filter((x) => x !== w))}>삭제</button></li>
          ))}</ul>
        </div>
        <div>
          <label>기존 진단 질환(기록) <input value={knownText} onChange={(e) => setKnownText(e.target.value)} placeholder="예: 만성 신장병" data-testid="cdss-known-input" /></label>
          <button type="button" className="button" onClick={() => addKnown(knownText)} data-testid="cdss-known-add">추가</button>
          <ul data-testid="cdss-known-list">{known.map((k) => (
            <li key={k.label}>{k.label} <button type="button" className="cdss-x" aria-label={`${k.label} 삭제`} onClick={() => setKnown(known.filter((x) => x !== k))}>삭제</button></li>
          ))}</ul>
          <p className="hint">의무기록에 이미 진단된 질환만 입력합니다. 잠정 진단과 구분되며 잠정 진단은 근거로 쓰지 않습니다.</p>
        </div>
        <fieldset className="cdss-lab">
          <legend>검사 결과 추가</legend>
          <select value={draft.test} onChange={(e) => { const t = TESTS.find(([k]) => k === e.target.value); setDraft({ ...draft, test: e.target.value, unit: t[2] }) }} data-testid="cdss-lab-test">
            {TESTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          <input value={draft.value} onChange={(e) => setDraft({ ...draft, value: e.target.value })} placeholder="값" aria-label="검사 값" data-testid="cdss-lab-value" />
          <input value={draft.unit} onChange={(e) => setDraft({ ...draft, unit: e.target.value })} aria-label="단위" data-testid="cdss-lab-unit" />
          <input type="datetime-local" value={draft.collected} onChange={(e) => setDraft({ ...draft, collected: e.target.value })} aria-label="채취 시각" data-testid="cdss-lab-time" />
          <label>결과 확인 시각 <input type="datetime-local" value={draft.available} onChange={(e) => setDraft({ ...draft, available: e.target.value })} aria-label="결과 확인 시각" data-testid="cdss-lab-available" /></label>
          <input value={draft.refLow} onChange={(e) => setDraft({ ...draft, refLow: e.target.value })} placeholder="참고범위 하한" aria-label="참고범위 하한" data-testid="cdss-lab-reflow" />
          <input value={draft.refHigh} onChange={(e) => setDraft({ ...draft, refHigh: e.target.value })} placeholder="참고범위 상한" aria-label="참고범위 상한" data-testid="cdss-lab-refhigh" />
          <input value={draft.method} onChange={(e) => setDraft({ ...draft, method: e.target.value })} placeholder="검사법(트로포닌 등)" aria-label="검사법" data-testid="cdss-lab-method" />
          <button type="button" className="button" onClick={addLab} data-testid="cdss-lab-add">검사 추가</button>
        </fieldset>
        <p className="hint">결과 확인 시각이 없는 검사는 판단에 쓰지 않습니다(채취 시각으로 대신하지 않음).</p>
        <ul data-testid="cdss-lab-list">{labs.map((l, i) => <li key={i}>{`${TEST_LABEL[l.test]} ${l.value} ${l.unit ?? ''} · ${l._local.replace('T', ' ')}${l.available_at ? '' : ' · 확인 시각 없음'}`}</li>)}</ul>
        {support && (
          <fieldset className="cdss-lab" data-testid="cdss-obs">
            <legend>관찰 기록 추가(증상·징후·병력·영상·병리·폐활량 등)</legend>
            <select value={obsDraft.dz} onChange={(e) => setObsDraft({ ...obsDraft, dz: e.target.value, code: '', value: '' })} aria-label="질환별 항목" data-testid="cdss-obs-dz">
              <option value="">질환 선택</option>
              {Object.entries(catalog).map(([k, d]) => <option key={k} value={k}>{d.label}</option>)}
            </select>
            <select value={obsDraft.code} onChange={(e) => setObsDraft({ ...obsDraft, code: e.target.value, value: '' })} aria-label="관찰 항목" data-testid="cdss-obs-code">
              <option value="">항목 선택</option>
              {obsRows.map((o) => <option key={o.code} value={o.code}>{o.label.split('(')[0]}</option>)}
            </select>
            <select value={obsDraft.status} onChange={(e) => setObsDraft({ ...obsDraft, status: e.target.value })} aria-label="있음 없음" data-testid="cdss-obs-status">
              <option value="PRESENT">있음</option><option value="ABSENT">없음(확인함)</option>
            </select>
            {obsRow?.value_type === 'CATEGORY' && (
              <select value={obsDraft.value} onChange={(e) => setObsDraft({ ...obsDraft, value: e.target.value })} aria-label="결과 범주" data-testid="cdss-obs-value">
                <option value="">결과 선택</option>{obsRow.options.map((x) => <option key={x} value={x}>{x}</option>)}
              </select>
            )}
            {obsRow?.value_type === 'NUMBER' && <input value={obsDraft.value} onChange={(e) => setObsDraft({ ...obsDraft, value: e.target.value })} placeholder="값" aria-label="관찰 값" data-testid="cdss-obs-value" />}
            <input type="datetime-local" value={obsDraft.at} onChange={(e) => setObsDraft({ ...obsDraft, at: e.target.value })} aria-label="기록 시각" data-testid="cdss-obs-time" />
            <button type="button" className="button" onClick={addObs} data-testid="cdss-obs-add">관찰 추가</button>
            <CtpaFromReport onAdd={(p) => setObs([...obs, { code: p.code, status: 'PRESENT', value: p.value, at: toUtc(asOf), _local: asOf }])} />   {/* 판독문 결과는 판단 시점에 확인된 것으로(시점 이후 정보는 엔진이 쓰지 않음) */}
            <ul data-testid="cdss-obs-list">{obs.map((o, i) => <li key={i}>{`${obsLabel[o.code] ?? o.code}${o.value != null ? ` ${o.value}` : ''}${o.status === 'ABSENT' ? ' 없음' : ''} · ${o._local.replace('T', ' ')}`}</li>)}</ul>
          </fieldset>
        )}
        <button type="button" className="button doctor-chip--accent" onClick={run} disabled={pending || !wds.length} data-testid="cdss-run">
          {lastReq ? '새 정보로 재평가' : '검토 실행'}
        </button>
      </div>

      {error && <p role="alert" data-testid="cdss-error">검토를 실행하지 못했습니다({error}).</p>}
      {result && result.status === 'BLOCKED_PATIENT_MIX' && <p role="alert" data-testid="cdss-blocked">다른 환자 정보가 섞여 검토를 중단했습니다.</p>}
      {result && result.status === 'OK' && (
        <div className="cdss-result" data-testid="cdss-result">
          {result.input_dropped?.length > 0 && (
            <div className="notice" data-testid="cdss-dropped"><p className="notice__title">사용하지 않은 입력</p>
              <ul>{result.input_dropped.map((d, i) => <li key={i}>{DROP(d.reason)}</li>)}</ul></div>
          )}
          {result.reviews.map((r) => <ReviewCard key={r.hypothesis_id} r={r} obsLabel={obsLabel} dzLabel={dzLabel} />)}
          <ComboCard c={result.combo_review} lbl={{ ...obsLabel, ...(result.combo_review?.findings ?? []).reduce((a, f) => ({ ...a, [f.literal]: f.label }), {}) }} />
          {result.suspicion_review && (
            <div className="cdss-card" data-testid="cdss-suspicion-summary">
              <h3>의심 질환 검토(근거 있는 경우만 · 진단 기준 평가와 별도)</h3>
              {result.suspicion_review.candidates.length ? (
                <ul>{result.suspicion_review.candidates.map((c) => <li key={c.concept}>{`${c.label} — ${c.tier === 1 ? '진단 기준 충족' : '추가 검토 근거 있음'}`}</li>)}</ul>
              ) : <p className="hint">근거 있는 의심 질환 없음</p>}
              {Object.values(result.suspicion_review.by_disease).filter((x) => x.state === 'INFO_NEEDED').length > 0 && (
                <p className="hint" data-testid="cdss-suspicion-info-needed">{`구별 정보 부족: ${Object.values(result.suspicion_review.by_disease).filter((x) => x.state === 'INFO_NEEDED').map((x) => x.label).join(', ')}`}</p>
              )}
            </div>
          )}
          <div className="cdss-card" data-testid="cdss-next">
            <h3>추가 질문·검사(우선순위 묶음, 확률·비용 없음)</h3>
            <ol>{(result.next_information?.top ?? []).map((x) => <li key={x.item}>{x.label}<span className="hint">{` — ${stripTag((x.why ?? [])[0])}`}</span></li>)}</ol>
          </div>
          <div className="cdss-card" data-testid="cdss-safety">
            <h3>안전성 검토(진단과 별도)</h3>
            <p>{result.safety_review.evaluable ? '평가함' : '평가 불가 — 약물·조영제 정보 없음(문제 없음이 아님)'}</p>
            <ul>{(result.safety_review.items ?? []).map((x, i) => <li key={i}>{x.action}</li>)}
              {(result.safety_review.pack_items ?? []).map((x) => <li key={x.id}>{x.label}</li>)}
              {(result.next_information?.safety ?? []).map((x) => <li key={x.item}>{x.label}</li>)}</ul>
          </div>
          {result.changes_from_previous && (
            <div className="cdss-card" data-testid="cdss-changes">
              <h3>이전 판단과 달라진 점</h3>
              {result.changes_from_previous.changes.length ? (
                <ul>{result.changes_from_previous.changes.map((c) => (
                  <li key={c.item}>{describeChange(c)}</li>
                ))}</ul>
              ) : <p className="hint">달라진 점 없음</p>}
              {(result.changes_from_previous.suspicion_changes ?? []).length > 0 && (
                <ul data-testid="cdss-suspicion-changes">{result.changes_from_previous.suspicion_changes.map((c) => <li key={c.concept}>{`${c.label} 의심 검토: ${SUSP[c.before] ?? c.before} → ${SUSP[c.after] ?? c.after}`}</li>)}</ul>
              )}
            </div>
          )}
          <p className="hint" data-testid="cdss-version">{`${result.version} · ${result.not_for_clinical_use}`}</p>
        </div>
      )}
    </section>
  )
}
