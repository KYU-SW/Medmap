// 시뮬레이션 대화 입력(시연용). 실제 음성 모듈과 같은 인터페이스: subscribe(listener) → 조각(segment)을 차례로 보낸다.
// 실제 모듈로 바꿀 때는 같은 subscribe/start/pause/reset 을 가진 객체(예: WebSocket 수신기)를 넘기면 된다.
// 대본 조각마다 '부분 인식(is_final=false)' 몇 번 → '확정' 순서로 보내 실제 실시간 자막처럼 보이게 한다.
import { validateSegment } from './contract.js'

export const SOURCE_KIND = 'SIMULATED_SCRIPT' // 화면에 '시연 대본' 표시용

export function partialsOf(text, n = 3) {
  const words = text.split(' ')
  if (words.length < 3) return []
  const out = []
  for (let i = 1; i <= n; i += 1) {
    const cut = Math.max(1, Math.floor((words.length * i) / (n + 1)))
    out.push(words.slice(0, cut).join(' '))
  }
  return [...new Set(out)]
}

function line_gap(a, b) {
  if (b.event || a.event) return 1400
  return Math.max(600, ((b.t ?? 0) - (a.t ?? 0)) * 280)
}

export function createSimulatedSource(scriptIn, { sessionId, speed = 1, timers = globalThis } = {}) {
  let script = [...scriptIn] // 의사가 질문을 고르면 그 질문·답 묶음을 앞으로 당겨 오므로 사본을 쓴다
  let stepsLeft = 0
  const listeners = new Set()
  const eventListeners = new Set() // 대본의 비발화 사건(예: 검사 결과 도착) — 시연 진행용
  let idx = 0
  let state = 'idle' // idle | playing | paused | done
  let timer = null
  let clock = 0
  let active = null // 지금 재생 중인 대본 줄(일시정지 시 그 줄을 처음부터 다시)

  const emit = (seg) => listeners.forEach((l) => l(validateSegment(seg)))
  const base = (line, i, text, isFinal) => ({
    session_id: sessionId,
    segment_id: `${sessionId}-${String(i + 1).padStart(3, '0')}`,
    speaker_id: line.speaker,
    text,
    start_time: line.t,
    end_time: line.t + (line.dur ?? 3),
    is_final: isFinal,
    asr_confidence: isFinal ? (line.asr ?? 0.93) : null,
    diarization_confidence: isFinal ? (line.diar ?? 0.9) : null,
  })

  function playLine(i, onDone) {
    const line = script[i]
    if (line.event) {
      eventListeners.forEach((l) => l(line))
      onDone()
      return
    }
    active = i
    const parts = partialsOf(line.text)
    let k = 0
    const step = () => {
      if (state !== 'playing' && state !== 'stepping') return
      if (k < parts.length) {
        emit(base(line, i, parts[k], false))
        k += 1
        timer = timers.setTimeout(step, 260 / speed)
      } else {
        emit(base(line, i, line.text, true))
        clock = (line.t ?? clock) + (line.dur ?? 3)
        active = null
        onDone()
      }
    }
    step()
  }

  function next(auto) {
    if (idx >= script.length) {
      state = 'done'
      return
    }
    const i = idx
    idx += 1
    playLine(i, () => {
      if (state === 'stepping') {
        if (stepsLeft > 1 && idx < script.length) {
          stepsLeft -= 1
          timer = timers.setTimeout(() => next(false), 500 / speed)
          return
        }
        stepsLeft = 0
        state = idx >= script.length ? 'done' : 'paused'
        return
      }
      if (auto && state === 'playing') {
        const gap = script[i + 1] ? (line_gap(script[i], script[i + 1])) : 0
        timer = timers.setTimeout(() => next(true), gap / speed)
      }
      if (idx >= script.length) state = 'done'
    })
  }

  return {
    kind: SOURCE_KIND,
    subscribe(l) {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    onEvent(l) {
      eventListeners.add(l)
      return () => eventListeners.delete(l)
    },
    play() {
      if (state === 'playing' || state === 'done') return
      state = 'playing'
      next(true)
    },
    pause() {
      if (timer) timers.clearTimeout(timer)
      if (active !== null) {
        idx = active
        active = null
      }
      if (state === 'playing' || state === 'stepping') state = 'paused'
    },
    step() {
      if (state === 'playing' || state === 'stepping' || state === 'done') return // 한 발화가 끝나기 전 겹쳐 시작하지 않음
      state = 'stepping'
      stepsLeft = 1
      next(false)
    },
    // 의사가 질문 목록에서 고른 질문: 대본에 그 질문(ask=key)과 답(answer=key)이 아직 남아 있으면 지금 재생. 없으면 false.
    playAsk(key) {
      const qi = script.findIndex((x, i) => i >= idx && !x.event && x.ask === key)
      if (qi < 0) return false
      let end = qi + 1
      while (end < script.length && script[end].answer === key) end += 1
      const block = script.slice(qi, end)
      script = [...script.slice(0, idx), ...block, ...script.slice(idx, qi), ...script.slice(end)]
      // V9: 자동 진행·한 발화 진행 중이면 지금 발화가 끝난 다음 차례로 끼워 넣는다(무시하지 않음)
      if (state === 'playing') return 'QUEUED'
      if (state === 'stepping') { stepsLeft += block.length; return 'QUEUED' }
      state = 'stepping'
      stepsLeft = block.length
      next(false)
      return true
    },
    reset() {
      if (timer) timers.clearTimeout(timer)
      script = [...scriptIn]
      stepsLeft = 0
      idx = 0
      clock = 0
      active = null
      state = 'idle'
    },
    get state() {
      return state
    },
    get position() {
      return idx
    },
    get clock() {
      return clock
    },
  }
}
