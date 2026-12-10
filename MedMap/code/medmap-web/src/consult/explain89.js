// 89회차: 관찰 증상을 가장 적은 질환 조합으로 설명(최소 피복, 정확 계산 — 크기 1부터 전수). 진단이 아니라 '동반 질환 검토' 표시용.
// 질환 지식 = DDXPlus 질환 정의의 증상 목록(역할 MAY_PRESENT, CC-BY 4.0) + 판단 지식 질환은 진료 지침 근거 관계(진단 기준 관찰·지침상 나타날 수 있는 소견). 위험 요인은 설명 대상이 아니다. 확률·가중치 없음.
// 입력 = 사전 입력·발화 소견 중 '있음'인 것(통합 어휘 개념 → DDXPlus 증거 코드). '없음'·'불확실'은 이 계산에 쓰지 않는다.
import vocab from '../generated/symptom_vocab89.json'
import rel from '../generated/symptom_relations89.json'
import { conceptOfFinding } from './symptomVocab.js'

const SYMPTOM_EV = new Set(Object.values(rel.conditions).flatMap((c) => c.symptoms))

// 소견 목록 → {개념 → [소견 이름]} ('있음'만)
export function observedConcepts(findings) {
  const m = new Map()
  for (const f of findings) {
    const cid = conceptOfFinding(f)
    if (f.status !== 'PRESENT' || !cid || vocab.concepts[cid]?.kind !== 'SYMPTOM') continue   // 위험 요인·과거력은 설명 대상 아님
    if (!m.has(cid)) m.set(cid, [])
    if (!m.get(cid).includes(f.label)) m.get(cid).push(f.label)
  }
  return m
}

// 하위 호환: 개념 → DDXPlus 증거(질환 증상 목록에 있는 것만)
export function observedEvidence(findings) {
  const ev = new Map()
  for (const [cid, labels] of observedConcepts(findings)) {
    for (const e of vocab.concepts[cid]?.ddx || []) {
      if (!SYMPTOM_EV.has(e)) continue
      if (!ev.has(e)) ev.set(e, [])
      for (const l of labels) if (!ev.get(e).includes(l)) ev.get(e).push(l)
    }
  }
  return ev
}

// 지침 근거 관계: 질환 코드 → 개념 집합(진단 기준 논리식 안의 관찰 CRITERION_FINDING + 지침상 나타날 수 있는 소견 GUIDELINE_COMPATIBLE)
const CRITERION = (() => {
  const m = new Map()
  for (const [cid, rows] of Object.entries(rel.by_concept)) {
    for (const [, role, , mm] of rows) if ((role === 'CRITERION_FINDING' || role === 'GUIDELINE_COMPATIBLE') && mm) { if (!m.has(mm)) m.set(mm, new Set()); m.get(mm).add(cid) }
  }
  return m
})()

// 질환이 설명할 수 있는 개념: DDXPlus 질환 정의 증상(개념의 DDXPlus 코드가 겹침) + (판단 지식 질환이면) 지침 기준 안의 관찰
function explainsConcept(c, cid) {
  if ((vocab.concepts[cid]?.ddx || []).some((e) => c.symptoms.includes(e))) return 'DDXPLUS'
  if (c.mm && c.match !== 'BROADER' && CRITERION.get(c.mm)?.has(cid)) return 'GUIDELINE'
  return null
}

function* combos(arr, k, start = 0, acc = []) {
  if (acc.length === k) { yield acc; return }
  for (let i = start; i < arr.length; i++) yield* combos(arr, k, i + 1, [...acc, arr[i]])
}

// 최소 피복 전부(크기 ≤ maxK). 단위 = 관찰 개념. 반환 {k, covers:[{conditions:[{name, ko, mm, match, explains:[소견]}]}], n_evidence, findings_used, out_of_scope, scope}
// opts.scope = 'KNOWLEDGE'(기본: 판단 지식이 있는 질환만 — 그 질환들로 설명 안 되는 증상은 out_of_scope) | 'ALL'(DDXPlus 49질환)
// opts.prefer = 기존 질환·의사 판단 질환 코드(MM:) — 같은 크기 조합 중 이들을 포함한 조합을 앞에(순서만, 가중치 아님)
export function minimalExplanations(findings, maxK = 3, opts = {}) {
  const scope = opts.scope || 'KNOWLEDGE'
  const prefer = new Set(opts.prefer || [])
  const oc = observedConcepts(findings)
  const conds = Object.entries(rel.conditions).filter(([, c]) => scope === 'ALL' || c.mm)
  const rel1 = conds.map(([name, c]) => ({ name, c, hit: new Set([...oc.keys()].filter((cid) => explainsConcept(c, cid))) })).filter((x) => x.hit.size)
  rel1.sort((a, b) => a.c.ko.localeCompare(b.c.ko, 'ko'))
  const explainable = new Set(rel1.flatMap((x) => [...x.hit]))
  // 어떤 질환 지식에도 항목이 없는 개념(예: 종아리 당김) = 계산 제외 / 지식은 있으나 이 범위 질환으로 설명 안 됨 = 범위 밖
  const anyKnowledge = (cid) => Object.values(rel.conditions).some((c) => explainsConcept(c, cid))
  const outOfScope = [...oc].filter(([cid]) => !explainable.has(cid) && anyKnowledge(cid)).flatMap(([, ls]) => ls)
  const obs = [...oc.keys()].filter((cid) => explainable.has(cid))
  const used = [...new Set(obs.flatMap((cid) => oc.get(cid)))]
  const base = { n_evidence: obs.length, findings_used: used, out_of_scope: [...new Set(outOfScope)], scope }
  if (!obs.length) return { k: 0, covers: [], ...base }
  for (let k = 1; k <= maxK; k++) {
    const covers = []
    for (const cmb of combos(rel1, k)) {
      const u = new Set(cmb.flatMap((x) => [...x.hit]))
      if (obs.every((cid) => u.has(cid))) {
        covers.push({ conditions: cmb.map((x) => ({ name: x.name, ko: x.c.ko, mm: x.c.mm, match: x.c.match,
          explains: [...new Set([...x.hit].flatMap((cid) => oc.get(cid)))],
          via_guideline: [...x.hit].filter((cid) => explainsConcept(x.c, cid) === 'GUIDELINE').flatMap((cid) => oc.get(cid)) })) })
      }
    }
    if (covers.length) {
      const pref = (c) => -c.conditions.filter((x) => prefer.has(x.mm)).length
      covers.sort((a, b) => pref(a) - pref(b))   // 안정 정렬: 같은 값이면 이름순 유지
      return { k, covers, ...base }
    }
  }
  return { k: null, covers: [], ...base }
}

// 소견 → 역할 → 출처(탐색 화면용). 판단 엔진 질환 대응이 있는 질환을 앞에.
export function relationsOf(concept) {
  return [...(rel.by_concept[concept] || [])].map(([disease, role, source, mm, match]) => ({ disease, role, source, mm, match }))
    .sort((a, b) => (!a.mm) - (!b.mm) || a.disease.localeCompare(b.disease, 'ko'))
}

// 판단 엔진 질환과의 대응 성격(같은 질환 / DDXPlus 쪽이 더 좁은 한 형태 / 더 넓음)
export const matchTag = (mm, match) => (!mm ? null : match === 'NARROWER' ? '판단 지식 질환의 한 형태' : match === 'BROADER' ? '판단 지식 질환을 포함하는 넓은 질환' : '판단 지식 있음')

export const ROLE_KO = { MAY_PRESENT: '나타날 수 있음', RISK_FACTOR: '위험 요인', CRITERION_FINDING: '진단 기준 안의 관찰', GUIDELINE_COMPATIBLE: '지침상 나타날 수 있음', GUIDELINE_RISK: '지침상 위험 요인' }
