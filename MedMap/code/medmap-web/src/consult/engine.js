// 진료 상태 → 연구 엔진 요청(/v1/integration/cdss/review, BASE-11 연구용 — 임상 승인 아님) → 화면 표시용 요약.
// 엔진 결과는 실제 엔진 출력 그대로 요약한다(가공해 새 판정을 만들지 않음). 엔진 연결 실패 시 결과를 꾸며 내지 않는다.
import { cdssReview } from '../api/integrationClient.js'
import { CONCEPT_KO, existenceKo, HYP_KIND_KO, HYP_STATUS_KO } from './catalog.js'

// 환자 기록의 기존 질환 → 엔진 과거 진단 기록 literal(판단 시점 이전 진단 기록 — 의사 잠정 진단 아님)
export const KNOWN_TO_HISTORY = { COPD: 'MM:HX_COPD_DIAGNOSED' }

export function isoAt(date, seconds) {
  const d = new Date(`${date}T09:00:00+09:00`)
  return new Date(d.getTime() + Math.round(seconds) * 1000).toISOString().replace('.000Z', '+00:00')
}

// state: { patient, date, clock, findings: Map(id → finding), statements: [], results: {key: value} }
export function buildRequest(state) {
  const { patient, date, clock } = state
  const asOf = isoAt(date, clock + 1)
  const obs = []
  for (const kc of patient.known_conditions) {
    const lit = KNOWN_TO_HISTORY[kc.label]
    if (lit) obs.push({ code: lit, status: 'PRESENT', at: `${kc.since}T00:00:00+00:00` })
  }
  for (const f of state.findings.values()) {
    if (!f.engine) continue
    obs.push({ code: f.engine, status: f.status, at: f.at ? new Date(f.at).toISOString().replace('.000Z', '+00:00') : isoAt(date, f.t ?? 0) })
  }
  for (const [code, r] of Object.entries(state.results || {})) {
    obs.push({ code, status: 'PRESENT', value: r.value, at: r.at ? new Date(r.at).toISOString().replace('.000Z', '+00:00') : isoAt(date, r.t ?? clock) })
  }
  const latest = new Map()
  for (const s of state.statements) latest.set(s.label, s)
  // 의사 판단은 단계와 상관없이(배제 포함) 모두 '검토 대상'으로 보낸다. 엔진은 이것을 근거로 쓰지 않고, 독립 후보 검토는 이와 별개로 돈다.
  const wd = [...latest.values()].map((s) => ({ label: s.label, entered_at: isoAt(date, s.t ?? clock) }))
  return {
    patient_id: patient.id,
    as_of: asOf,
    demographics: { age: patient.age, sex: patient.sex },
    observations: obs,
    working_diagnoses: wd,
    known_conditions: patient.known_conditions.map((k) => ({ label: k.label, since: `${k.since}T00:00:00+00:00` })),
  }
}

export async function runEngine(request, previous, api = cdssReview) {
  const body = previous ? { ...request, previous } : request
  return api(body)
}

// 엔진 관계 표지는 접두어로만 판정('UNEXPLAINED_BY_EXISTING' 안의 'EXPLAINED_BY' 를 설명됨으로 읽지 않게)
export const relKind = (rels) => {
  const has = (p) => rels.some((x) => x.startsWith(p))
  if (has('EXPLAINED_BY:')) return has('SHARED:') ? 'shared' : 'explained'
  if (has('DISTINGUISHING:')) return 'distinguishing'
  return 'unexplained'
}

// 엔진 응답 → 화면 요약(엔진이 낸 판정·문구만 사용)
export function toView(resp) {
  const cr = resp.combo_review || {}
  const findings = (cr.findings || []).map((f) => ({
    literal: f.literal, label: f.label, kind: relKind(f.relations || []), relations: f.relations || [], note: f.note || '',
    explainedBy: (f.relations || []).filter((x) => x.startsWith('EXPLAINED_BY:')).map((x) => x.slice(13)),
  }))
  const existing = (cr.existing || []).map((e) => ({ concept: e.concept, label: e.label || e.concept, state: e.current_state }))
  const candidates = (cr.candidates || []).map((c) => ({
    concept: c.concept, label: c.label, tier: c.tier, tierKo: c.tier_ko, why: c.why, criteriaKo: existenceKo(c.criteria_status),
    distinguishing: c.distinguishing || [], shared: c.shared || [], risk: c.risk_factors_present || [], explainedBy: c.explained_by || {},
    missing: c.missing_labels || [],
    relations: (c.relations || []).map((r) => ({ note: r.note_ko, source: r.source })),
    actions: (c.actions || []).map((a) => ({ kind: a.kind_ko || a.kind, item: a.item, source: a.source })),
    safetyAcute: Boolean(c.safety_acute),
  }))
  const judgments = (resp.reviews || []).map((b) => ({
    concept: b.concept, label: b.label, status: b.existence?.status, statusKo: existenceKo(b.existence?.status),
    unexplained: (b.unexplained || []).map((u) => ({ concept: u.concept, label: u.category_label })),
    // 엔진 info_state 에 아직 '미확인'이 있는 항목만(이미 확보된 정보는 다시 요청하지 않음)
    infoNeeds: ((b.info_needs && b.info_needs.criteria) || [])
      .filter((i) => !i.info_state || Object.values(i.info_state).every((v) => v === '미확인')) // 대안 중 하나라도 확보되면 다시 요청하지 않음
      .map((i) => ({ item: i.item, tierLabel: i.tier_label, change: i.judgment_change })),
    infoGap: (b.gaps && b.gaps.information_gap) || [],
  }))
  const hypotheses = (cr.hypotheses || []).map((h) => ({
    id: h.id, label: h.label, kind: h.kind, kindKo: HYP_KIND_KO[h.kind] || h.kind, status: h.status, statusKo: HYP_STATUS_KO[h.status] || '확인 필요',
    explains: h.explains || [], unexplained: h.unexplained || [], support: h.support || [],
  }))
  const information = (cr.information || []).map((i) => ({
    literal: i.literal, label: i.label, forHyp: i.for_hypotheses || [], change: i.decision_change || {}, effect: i.effect || [],
    changes: Boolean(i.changes_decision),
  }))
  return {
    version: resp.version, researchOnly: Boolean(resp.research_only), findings, existing, candidates, judgments, hypotheses, information,
    changes: cr.changes_from_previous || [],
    labelOf: Object.fromEntries([...Object.entries(CONCEPT_KO), ...findings.map((f) => [f.literal, f.label]), ...candidates.map((c) => [c.concept, c.label]), ...judgments.map((j) => [j.concept, j.label])]),
  }
}

export const TIER_SHORT = { T1: '진단 기준 충족', T2: '기존 병으로 설명 안 됨', T3: '기존 병에 가려질 수 있음', INFO_ONLY: '정보가 더 필요', NONE: '후보 아님', REFUTED: '반대 근거 있음' }
