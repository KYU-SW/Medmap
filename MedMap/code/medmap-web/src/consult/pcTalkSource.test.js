import { describe, expect, it } from 'vitest'
import { createPcTalkSource } from './pcTalkSource.js'
import { effectiveSpeaker } from './contract.js'

const RATE = 16000
const tone = (sec, hz, amp = 0.3) => Float32Array.from({ length: Math.round(sec * RATE) }, (_, i) => amp * Math.sin((2 * Math.PI * hz * i) / RATE))
const quiet = (sec) => new Float32Array(Math.round(sec * RATE))
const join = (...xs) => {
  const out = new Float32Array(xs.reduce((a, x) => a + x.length, 0))
  let o = 0
  for (const x of xs) { out.set(x, o); o += x.length }
  return out
}
const toPackets = (f, ms = 100) => {
  const per = (RATE * ms) / 1000
  const out = []
  for (let i = 0; i < f.length; i += per) {
    const a = new Int16Array(Math.min(per, f.length - i))
    for (let k = 0; k < a.length; k++) a[k] = Math.round(f[i + k] * 32767)
    out.push(a.buffer)
  }
  return out
}
// 가짜 목소리 모델: 영점 교차율로 '낮은 목소리'(환자 200 Hz) / '높은 목소리'(의사 900 Hz) 구분. 1초 미만은 liveSpeaker 가 판정 안 함.
const fakeVoice = async (s) => {
  let z = 0
  for (let i = 1; i < s.length; i++) if ((s[i - 1] < 0) !== (s[i] < 0)) z += 1
  return z / s.length < 0.05 ? Float32Array.of(1, 0) : Float32Array.of(0, 1)
}

function fakeCaptureQueue(streams) {
  return async (onPacket) => {
    const packets = toPackets(streams.shift())
    for (const p of packets) onPacket({ pcm: p })
    return { stop() {} }
  }
}

describe('PC 진료 대화 입력원(팀원 화자 분리 연결)', () => {
  it('환자 목소리 등록 → 발화마다 화자·받아쓰기 → 연결 규격 조각', async () => {
    const said = ['가슴이 답답해요', '언제부터 그러셨어요?', '네']
    const conversation = join(quiet(1), tone(1.5, 200), quiet(1), tone(1.5, 900), quiet(1), tone(0.3, 200), quiet(1)) // 짧은 대답: 앞뒤 0.3초 포함 0.9초 → 판정 안 함
    const src = createPcTalkSource({
      sessionId: 'S1',
      loadVoice: async () => fakeVoice,
      startCapture: fakeCaptureQueue([tone(4.2, 200), conversation]),
      transcribe: async () => said.shift(),
    })
    const segs = []
    src.subscribe((s) => segs.push(s))
    expect(src.state).toBe('needs_enroll')
    await src.enroll()
    expect(src.state).toBe('idle')
    await src.play()
    src.pause()
    await src.settled()
    expect(segs.map((s) => [s.speaker_id, s.text])).toEqual([['patient', '가슴이 답답해요'], ['doctor', '언제부터 그러셨어요?'], ['unknown', '네']])
    expect(segs.map(effectiveSpeaker)).toEqual(['patient', 'doctor', 'unknown'])
    expect(segs.every((s) => s.is_final && s.diarization_confidence === null && s.speaker_rule === 'VOICE_SAMPLE')).toBe(true)
  })

  it('목소리 모델 파일이 없으면 등록 실패를 알리고 재생하지 않음', async () => {
    const src = createPcTalkSource({ sessionId: 'S2', loadVoice: async () => null, startCapture: fakeCaptureQueue([]), transcribe: async () => 'x' })
    await src.enroll()
    expect(src.state).toBe('error')
    expect(src.error).toBe('VOICE_MODEL_MISSING')
    await src.play()
    expect(src.state).toBe('error')
  })

  it('등록 중 소리가 안 들어오면 시간 제한 후 오류(등록 중에 멈추지 않음)', async () => {
    let stopped = false
    const src = createPcTalkSource({ sessionId: 'S4', loadVoice: async () => fakeVoice, enrollTimeoutMs: 300,
      startCapture: async () => ({ stop() { stopped = true } }), transcribe: async () => 'x' })
    await src.enroll()
    expect(src.state).toBe('error')
    expect(src.error).toBe('ENROLL_TIMEOUT')
    expect(stopped).toBe(true)
  })

  it('받아쓰기 실패는 조각을 만들지 않고 오류만 남김(지어내지 않음)', async () => {
    const src = createPcTalkSource({
      sessionId: 'S3',
      loadVoice: async () => fakeVoice,
      startCapture: fakeCaptureQueue([tone(4.2, 200), join(quiet(1), tone(1.5, 900), quiet(1))]),
      transcribe: async () => { throw new Error('STT_503') },
    })
    const segs = []
    src.subscribe((s) => segs.push(s))
    await src.enroll()
    await src.play()
    src.pause()
    await src.settled()
    expect(segs).toEqual([])
    expect(src.error).toBe('STT_FAILED')
  })
})
