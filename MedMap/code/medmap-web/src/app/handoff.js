// 환자 앱 웹판(#/app) → 진료 전 기록(MM2 구조화 인계, medmap.clinical-handoff v2) 만들기.
// 서버(integration/medmap_integration/mm2_schema.py)가 형식·개수·contentDigest 를 다시 계산해 하나라도 다르면 거부하므로,
// canonical() 은 서버 canonical() 과 같은 바이트를 만든다: 모든 단계에서 키 정렬, 원소는 JSON 직렬화, 정수 값 실수는 정수로.

export const HANDOFF_FORMAT = 'medmap.clinical-handoff'
export const HANDOFF_VERSION = 2
export const STATUSES = ['present', 'absent', 'uncertain']
export const TRENDS = ['improving', 'worsening', 'unchanged']

export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(',')}]`
  if (value && typeof value === 'object') {
    return `{${Object.keys(value).filter((k) => value[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${canonical(value[k])}`).join(',')}}`
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new Error('canonical.number')
    return Number.isInteger(value) ? String(value) : JSON.stringify(value)
  }
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return JSON.stringify(value)
  throw new Error('canonical.type')
}

export async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text)
  const buf = await globalThis.crypto.subtle.digest('SHA-256', bytes)
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export function countHandoff(records) {
  const symptoms = records.flatMap((r) => r.intake.symptoms)
  return {
    records: records.length,
    symptomObservations: symptoms.length,
    present: symptoms.filter((s) => s.status === 'present').length,
    absent: symptoms.filter((s) => s.status === 'absent').length,
    uncertain: symptoms.filter((s) => s.status === 'uncertain').length,
    othersReports: records.reduce((n, r) => n + (r.intake.others_symptoms?.length ?? 0), 0),
    medications: records.reduce((n, r) => n + r.intake.medications.length, 0),
    allergies: records.reduce((n, r) => n + r.intake.allergies.length, 0),
    medicalHistory: records.reduce((n, r) => n + (r.intake.medical_history?.length ?? 0), 0),
    unrecognizedFragments: records.reduce((n, r) => n + r.intake.unrecognized_fragments.length, 0),
  }
}

// 앱 기록 1개 → MM2 기록. 기록 시각(recordedAt)은 증상 시작 시각이 아니다(시작 시점은 onset 원문으로 따로).
export function toMm2Record(rec) {
  return {
    id: rec.id,
    recordedAt: rec.recordedAt,
    source: 'patient_confirmed_entry',
    patientConfirmed: true,
    intake: {
      symptoms: rec.symptoms.map((s) => ({
        name: s.name,
        status: s.status,
        body_site: s.body_site ?? null,
        onset: s.onset ?? null,
        severity: s.severity ?? null,
        ...(TRENDS.includes(s.trend) ? { trend: s.trend } : {}),
        source_text: s.source_text ?? '',
      })),
      medications: rec.medications ?? [],
      allergies: rec.allergies ?? [],
      medical_history: rec.medical_history ?? [],
      unrecognized_fragments: [],
      needs_user_confirmation: false,
    },
  }
}

export function profileOf(p) {
  const out = {}
  if (Number.isInteger(p?.age) && p.age >= 0 && p.age < 150) out.age = p.age
  if (p?.sex === 'female' || p?.sex === 'male') out.sex = p.sex
  return out
}

export async function buildHandoff({ profile, records, now = new Date(), id = globalThis.crypto.randomUUID() }) {
  if (!records.length) throw new Error('NO_RECORDS')
  const sorted = [...records].sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))
  // 88회차: '더 보기'에서 적은 약·알레르기·과거력은 가장 최근 기록에 붙인다(기록에 이미 있으면 합침, 중복 제거).
  const lists = { medications: profile?.medications || [], allergies: profile?.allergies || [], medical_history: profile?.history || [] }
  if (lists.medications.length + lists.allergies.length + lists.medical_history.length) {
    const last = sorted[sorted.length - 1]
    const merge = (a, b) => [...new Set([...(a || []), ...b])]
    sorted[sorted.length - 1] = { ...last, medications: merge(last.medications, lists.medications), allergies: merge(last.allergies, lists.allergies), medical_history: merge(last.medical_history, lists.medical_history) }
  }
  const mm = sorted.map(toMm2Record)
  const times = mm.map((r) => r.recordedAt).sort()
  const handoff = {
    format: HANDOFF_FORMAT,
    version: HANDOFF_VERSION,
    handoffId: id,
    createdAt: now.toISOString(),
    transport: 'direct_link',
    transcriptIncluded: false,
    provenance: { clinicallyVerified: false, records: 'patient_confirmed_entry', notMentioned: 'unknown', medicationCurrentUse: 'unknown' },
    profile: profileOf(profile),
    recordGroup: { id: `grp-${id}`, patientConfirmed: true, firstRecordedAt: times[0], lastRecordedAt: times[times.length - 1], recordCount: mm.length },
    records: mm,
    counts: countHandoff(mm),
  }
  handoff.contentDigest = await sha256Hex(canonical({ recordGroup: handoff.recordGroup, profile: handoff.profile, records: handoff.records }))
  return handoff
}

// 의사 화면 '진료 전 요약' 원문 칸에 보이는 짧은 요약(환자가 본 그대로, 서버는 다시 분석하지 않음).
export function summaryText(records) {
  const last = new Map()
  for (const r of [...records].sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))) {
    for (const s of r.symptoms) last.set(s.name, s)
  }
  const ko = { present: '있음', absent: '없음', uncertain: '잘 모르겠음' }
  return [...last.values()].map((s) => `${s.name}: ${ko[s.status]}${s.trend === 'worsening' ? '(심해짐)' : s.trend === 'improving' ? '(좋아짐)' : ''}`).join(' · ')
}
