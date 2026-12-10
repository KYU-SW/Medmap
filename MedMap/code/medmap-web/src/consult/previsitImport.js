// 친구 환자 앱의 구조화 인계(MM2 형식 JSON, medmap.clinical-handoff v2) → 진료 화면 사전 입력. 요약문을 다시 읽지 않고 구조화 값만 쓴다.
// 환자가 확인한 기록(patientConfirmed)이며 의료진 확인 전 자기보고다. 다른 사람의 증상(others_symptoms)은 환자 소견에 넣지 않는다.

const pad = (n) => String(n).padStart(2, '0')
// 기록 저장 시각(recordedAt)은 증상 시작 시각이 아니다(친구 앱 규칙). 표에는 '기록한 날'로 놓고, 시작 시점은 onset 원문으로 따로 둔다.
function localParts(iso) {
  const d = new Date(iso)
  const k = new Date(d.getTime() + 9 * 3600 * 1000) // 한국 시각
  return { date: `${k.getUTCFullYear()}-${pad(k.getUTCMonth() + 1)}-${pad(k.getUTCDate())}`, time: `${pad(k.getUTCHours())}:${pad(k.getUTCMinutes())}` }
}

const TREND = { worsening: '심해짐', improving: '좋아짐', unchanged: '비슷' }
const score = (severity) => {
  const m = String(severity || '').match(/(\d{1,2})\s*(?:\/\s*10|점)/)
  return m ? Math.min(10, Number(m[1])) : null
}

export function handoffToPrevisit(handoff, receivedAt) {
  const seen = new Set()
  const timeline = []
  const meds = new Set()
  const allergies = new Set()
  const history = new Set()
  const others = []
  for (const r of [...(handoff.records || [])].sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))) {
    const { date, time } = localParts(r.recordedAt)
    const syms = r.intake.symptoms || []
    for (const [i, s] of syms.entries()) {
      // V9: 한 기록 안에서 같은 증상이 '있음 → 없음' 순서로 오면 앞의 것은 과거 시점(친구 앱 시간 경과 규칙: "기침은 없어졌어요").
      // 과거 시점은 현재 증상으로 넘기지 않는다(마지막 상태만 현재). 전에 있던 증상이 없어지면 '없어짐'(소실).
      const pastMoment = s.status === 'present' && syms.slice(i + 1).some((x) => x.name === s.name && x.status === 'absent')
      const wasThere = seen.has(s.name) || syms.slice(0, i).some((x) => x.name === s.name && x.status === 'present')
      const first = s.status === 'present' && !seen.has(s.name)
      if (s.status === 'present' && !pastMoment) seen.add(s.name)
      const change = pastMoment ? '과거에 있었음'
        : s.status === 'absent' ? (wasThere ? '없어짐' : '없음')
          : s.status === 'uncertain' ? '불확실' : TREND[s.trend] || (first ? '시작' : '있음')
      if (s.status === 'absent') seen.delete(s.name)
      timeline.push({
        date, time, symptom: s.name, change, intensity: score(s.severity), words: s.source_text,
        detail: { onset: s.onset || null, onset_date: s.onset_date || null, severity: s.severity || null, body_site: s.body_site || null, frequency: s.frequency || null, trend: s.trend || null, details: s.details || [] },
        record_id: r.id, source: 'PATIENT_APP',
      })
    }
    ;(r.intake.medications || []).forEach((x) => meds.add(x))
    ;(r.intake.allergies || []).forEach((x) => allergies.add(x))
    ;(r.intake.medical_history || []).forEach((x) => history.add(x))
    ;(r.intake.others_symptoms || []).forEach((x) => others.push({ ...x, date }))
  }
  return {
    source: '환자 앱(구조화 기록, 환자 확인·의료진 확인 전)',
    received_at: receivedAt,
    handoff_id: handoff.handoffId,
    content_digest: handoff.contentDigest,
    record_count: handoff.records?.length || 0,
    first_recorded: handoff.recordGroup?.firstRecordedAt || null,
    last_recorded: handoff.recordGroup?.lastRecordedAt || null,
    profile: handoff.profile || {},
    timeline,
    medications: [...meds],
    allergies: [...allergies],
    medical_history: [...history],
    others_symptoms: others,
  }
}

// 사전 입력을 환자 정보에 합친다(기존 기록은 지우지 않고, 환자 앱에서 온 것은 따로 표시)
export function withAppPrevisit(patient, pv) {
  const add = (base, extra, tag) => [...base, ...extra.filter((x) => !base.includes(x)).map((x) => `${x}${tag}`)]
  return {
    ...patient,
    previsit: { source: pv.source, received_at: pv.received_at, timeline: pv.timeline, from_app: true },
    previsit_from_app: { source: pv.source, received_at: pv.received_at, timeline: pv.timeline, from_app: true },
    medications: add(patient.medications, pv.medications, ' (환자 앱)'),
    history: add(patient.history, pv.medical_history, ' (환자 앱)'),
    allergies: pv.allergies.length ? `${patient.allergies}; 환자 앱: ${pv.allergies.join(', ')}` : patient.allergies,
    app_previsit: pv,
  }
}
