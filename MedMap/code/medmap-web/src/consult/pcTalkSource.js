// 실제 진료 대화 입력(PC 마이크) — 팀원 화자 분리(pctalk/, minu2246/MedMap)를 시연 대본과 같은 입력원 인터페이스로 감싼다.
// 흐름: 환자 목소리 등록(몇 초) → 마이크 16 kHz → 쉼에서 발화 나누기(UtteranceSplitter) → 목소리 모델로 환자 샘플과 비교(liveSpeaker)
//       → 한 발화를 서버(/v1/stt/utterance)에서 받아쓰기 → 연결 규격(contract.js) 조각으로 보낸다.
// 화자 판정은 확률이 아닌 규칙(팀원 기준: 목소리 유사도 0.4, 1초 미만은 판정 안 함)이라 diarization_confidence 는 null,
// speaker_rule = 'VOICE_SAMPLE' 로 표시한다. 판정 못 한 발화는 'unknown'(어느 쪽에도 배정하지 않음).
// 오디오는 메모리에서만 쓰고 저장하지 않는다.
import { validateSegment } from './contract.js'
import { UtteranceSplitter, liveSpeaker } from './pctalk/conversation.ts'

export const SOURCE_KIND = 'LIVE_PC_TALK'
export const ENROLL_SECONDS = 4
export const ENROLL_TIMEOUT_MS = 10000 // 마이크가 열렸는데 소리가 안 들어오면 '등록 중'에 멈추지 않게

const int16ToFloat = (buf) => {
  const a = new Int16Array(buf)
  const out = new Float32Array(a.length)
  for (let i = 0; i < a.length; i++) out[i] = a[i] / 32768
  return out
}

const floatToPcm16 = (f) => {
  const out = new Int16Array(f.length)
  for (let i = 0; i < f.length; i++) out[i] = Math.max(-32768, Math.min(32767, Math.round(f[i] * 32767)))
  return out.buffer
}

export async function transcribeUtterance(samples, { fetchImpl = globalThis.fetch } = {}) {
  const r = await fetchImpl('/v1/stt/utterance', { method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: floatToPcm16(samples) })
  if (!r.ok) throw new Error(`STT_${r.status}`)
  return (await r.json()).text || ''
}

async function defaultVoice() {
  const { loadVoiceModel } = await import('./pctalk/voiceModel.ts')
  return loadVoiceModel()
}

async function defaultCapture(onPacket) {
  const { startPcmCapture } = await import('../voice/pcmCapture.js')
  return startPcmCapture({ onPacket })
}

export function createPcTalkSource({ sessionId, transcribe = transcribeUtterance, loadVoice = defaultVoice, startCapture = defaultCapture, enrollTimeoutMs = ENROLL_TIMEOUT_MS } = {}) {
  const listeners = new Set()
  let state = 'needs_enroll' // needs_enroll | enrolling | idle | playing | paused | error
  let error = null
  let patientSample = null
  let voiceOf = null
  let capture = null
  let splitter = null
  let n = 0
  let pending = Promise.resolve()
  const stateListeners = new Set()
  const notify = () => stateListeners.forEach((l) => l(state))

  const emit = (seg) => listeners.forEach((l) => l(validateSegment(seg)))

  async function handle(utt) {
    const end = utt.start + utt.samples.length / 16000
    const voice = await voiceOf(utt.samples, true).catch(() => null)
    const who = liveSpeaker(voice, utt.samples, patientSample) // patient | doctor | unsure
    let text = ''
    try {
      text = (await transcribe(utt.samples)).trim()
    } catch {
      error = 'STT_FAILED'
      return
    }
    if (!text) return
    n += 1
    emit({
      session_id: sessionId,
      segment_id: `${sessionId}-pc-${String(n).padStart(3, '0')}`,
      speaker_id: who === 'unsure' ? 'unknown' : who,
      text,
      start_time: utt.start,
      end_time: end,
      is_final: true,
      asr_confidence: null,
      diarization_confidence: null,
      speaker_rule: 'VOICE_SAMPLE',
    })
  }

  async function ensureVoice() {
    voiceOf ??= await loadVoice()
    if (!voiceOf) throw Object.assign(new Error('VOICE_MODEL_MISSING'), { code: 'VOICE_MODEL_MISSING' })
  }

  return {
    kind: SOURCE_KIND,
    get state() { return state },
    get error() { return error },
    subscribe(l) {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    onEvent() { return () => {} },
    onState(l) {
      stateListeners.add(l)
      return () => stateListeners.delete(l)
    },
    // 환자가 ENROLL_SECONDS 초 동안 말한 목소리를 기준으로 삼는다(팀원 앱과 같은 방식).
    async enroll() {
      if (state === 'playing') return
      state = 'enrolling'
      error = null
      notify()
      try {
        await ensureVoice()
        const parts = []
        let total = 0
        const cap = await startCapture(({ pcm }) => { parts.push(int16ToFloat(pcm)); total += pcm.byteLength / 2 })
        const started = Date.now()
        try {
          await new Promise((resolve, reject) => {
            const t = setInterval(() => {
              if (total >= ENROLL_SECONDS * 16000) { clearInterval(t); resolve() }
              else if (Date.now() - started > enrollTimeoutMs) { clearInterval(t); reject(Object.assign(new Error('ENROLL_TIMEOUT'), { code: 'ENROLL_TIMEOUT' })) }
            }, 100)
          })
        } finally {
          cap.stop()
        }
        const all = new Float32Array(total)
        let o = 0
        for (const p of parts) { all.set(p, o); o += p.length }
        patientSample = await voiceOf(all, true)
        if (!patientSample) throw Object.assign(new Error('ENROLL_TOO_SHORT'), { code: 'ENROLL_TOO_SHORT' })
        state = 'idle'
      } catch (e) {
        state = 'error'
        error = e?.code || e?.type || 'ENROLL_FAILED'
      }
      notify()
    },
    async play() {
      if (!patientSample || state === 'playing') return
      error = null
      splitter ??= new UtteranceSplitter()
      try {
        capture = await startCapture(({ pcm }) => {
          for (const utt of splitter.push(int16ToFloat(pcm))) pending = pending.then(() => handle(utt))
        })
        state = 'playing'
      } catch (e) {
        state = 'error'
        error = e?.type || 'MIC_FAILED'
      }
      notify()
    },
    pause() {
      if (state !== 'playing') return
      capture?.stop()
      capture = null
      for (const utt of splitter?.flush() || []) pending = pending.then(() => handle(utt))
      state = 'paused'
      notify()
    },
    step() { /* 실제 대화는 한 발화씩 진행이 없다 */ },
    reset() {
      capture?.stop()
      capture = null
      splitter = null
      n = 0
      state = patientSample ? 'idle' : 'needs_enroll'
      notify()
    },
    // 시험용: 처리 대기 중인 발화가 끝날 때까지
    settled: () => pending,
  }
}
