// 실시간 진료 대화 — 화자 분리 결과 '발화 조각' 연결 규격 v0.1 (친구 화자 분리 모듈과 합의 전 초안, integration/CONSULT_DEMO.md §3).
// 화자 분리 알고리즘은 여기서 만들지 않는다. 받은 조각을 검사하고, 다른 형식이면 어댑터(adaptExternal)로 바꾼다.
// 화자가 불확실한 조각(unknown 또는 신뢰 낮음)은 환자·의사 어느 쪽에도 배정하지 않는다.

export const CONTRACT_VERSION = 'consult-segment-v0.1'
export const SPEAKERS = ['patient', 'doctor', 'unknown']
export const DIARIZATION_MIN = 0.6 // 이보다 낮으면 화자 미확정으로 취급(초안 값 — 친구 모듈 실측 후 조정, 지금은 시연 대본 값만 들어옴)

export class SegmentError extends Error {
  constructor(code) {
    super(code)
    this.name = 'SegmentError'
    this.code = code
  }
}

const num = (v) => typeof v === 'number' && Number.isFinite(v)

// 필수 항목: session_id · segment_id · speaker_id · text · start_time · end_time · is_final · asr_confidence · diarization_confidence
export function validateSegment(s) {
  if (!s || typeof s !== 'object') throw new SegmentError('NOT_OBJECT')
  for (const k of ['session_id', 'segment_id', 'text']) {
    if (typeof s[k] !== 'string' || (k !== 'text' && !s[k])) throw new SegmentError(`BAD_${k.toUpperCase()}`)
  }
  if (!SPEAKERS.includes(s.speaker_id)) throw new SegmentError('BAD_SPEAKER')
  if (!num(s.start_time) || !num(s.end_time) || s.end_time < s.start_time) throw new SegmentError('BAD_TIME')
  if (typeof s.is_final !== 'boolean') throw new SegmentError('BAD_FINAL')
  for (const k of ['asr_confidence', 'diarization_confidence']) {
    if (s[k] !== null && !(num(s[k]) && s[k] >= 0 && s[k] <= 1)) throw new SegmentError(`BAD_${k.toUpperCase()}`)
  }
  return s
}

// 판단에 쓸 화자: 확정 조각이고 화자 신뢰가 기준 이상일 때만. 아니면 'unknown'.
export function effectiveSpeaker(s) {
  if (s.speaker_id === 'unknown') return 'unknown'
  // 실제 대화 PC판(pcTalkSource): 팀원 규칙(환자 목소리 샘플과 유사도)으로 정한 화자. 확률이 없고, 못 정한 발화는 이미 unknown.
  if (s.speaker_rule === 'VOICE_SAMPLE') return s.speaker_id
  if (s.diarization_confidence === null || s.diarization_confidence < DIARIZATION_MIN) return 'unknown'
  return s.speaker_id
}

// 친구 모듈 출력이 다른 이름을 쓰면 여기서 바꾼다(실제 출력 형식 확인 전 — 알려진 형식 없음). 모르는 형식은 거부.
export function adaptExternal(raw, mapping) {
  if (!mapping) return validateSegment(raw)
  const out = {}
  for (const [ours, theirs] of Object.entries(mapping)) out[ours] = typeof theirs === 'function' ? theirs(raw) : raw[theirs]
  return validateSegment(out)
}
