// 진료 세션 훅: 대화 입력원(시뮬레이션 또는 실제 모듈) 구독 → 상태 갱신 → 엔진 재평가(차례대로, 마지막 상태 기준).
import { useCallback, useEffect, useRef, useState } from 'react'
import { buildRequest, runEngine, toView } from './engine.js'
import { applyAck, applyAnswer, applyAsked, applyAskSuggested, applyHeardFromFinding, applyJudgment, applyOrder, applyPin, applyReport, applyResult, applySegment, applyShare, applyUnheard, applyVerify, endSession, initialState } from './session.js'
import { classifyAnswer } from './answerRecognize.js'
import { effectiveSpeaker } from './contract.js'
import { INFO_ITEMS } from './catalog.js'
import { SYMPTOMS } from './lexicon.js'

const META_OF = Object.fromEntries(SYMPTOMS.map((x) => [x.id, x]))
const ASK_TEXT = Object.fromEntries(Object.values(INFO_ITEMS).filter((i) => i.answerKey).map((i) => [i.answerKey, i.ask]))
import { createSimulatedSource } from './simSource.js'
import { createPcTalkSource } from './pcTalkSource.js'
import { openShareChannel } from './shareChannel.js'
import { DISEASE_PATIENT, TESTS } from './catalog.js'
import { relay as relayClient } from '../api/integrationClient.js'

// 재전송 대기 중인 검사 설명(환자·방문·검사별). 브라우저를 닫았다 열어도 같은 메시지 번호로 이어서 보낸다.
const PENDING_KEY = 'medmap.doctorPendingExplain'
const pendingOut = {
  all: () => { try { return JSON.parse(globalThis.localStorage?.getItem(PENDING_KEY) || '[]') } catch { return [] } },
  save: (xs) => { try { globalThis.localStorage?.setItem(PENDING_KEY, JSON.stringify(xs)) } catch { /* 저장 불가 환경 */ } },
  list: (pid, vid) => pendingOut.all().filter((x) => x.pid === pid && x.vid === vid),
  put: (pid, vid, test, clientId) => pendingOut.save([...pendingOut.all().filter((x) => !(x.pid === pid && x.vid === vid && x.test === test)), { pid, vid, test, client_msg_id: clientId }]),
  remove: (pid, vid, test) => pendingOut.save(pendingOut.all().filter((x) => !(x.pid === pid && x.vid === vid && x.test === test))),
}

export function useConsult(patient, scenario, { api, speed = 1, visit = null, relayApi = relayClient, inputMode = 'SCRIPT' } = {}) {
  // 환자 앱 전송 상태(검사별, V9): SENDING(보내는 중) → QUEUED(서버 저장 완료) → DELIVERED(환자 앱 전달) → ACKED(환자 앱 수신 확인)
  // 네트워크·서버 장애 = RETRY_WAIT(재전송 대기, 자동으로 같은 메시지 번호로 다시 보냄 — 서버가 중복 저장하지 않음),
  // 서버가 거절(4xx) = FAILED(전송 실패, '다시 보내기'). 브라우저를 다시 열어도 재전송 대기는 이어진다(localStorage).
  const [delivery, setDelivery] = useState({})
  const deliveryRef = useRef({})
  const doctorAfter = useRef(0)
  const doctorEpoch = useRef(null)
  const [state, setState] = useState(() => initialState(patient, scenario))
  const [engine, setEngine] = useState({ status: 'idle', view: null, prevView: null, error: null, n: 0, updatedAt: null, history: [] })
  const stateRef = useRef(state)
  const lastReq = useRef(null)
  const busy = useRef(false)
  const pending = useRef(false)
  const [source, setSource] = useState(null)
  const sourceRef = useRef(null)
  const [srcState, setSrcState] = useState('idle')
  const channel = useRef(null)

  const commit = useCallback((next) => {
    stateRef.current = next
    setState(next)
  }, [])

  const evaluate = useCallback(async () => {
    if (busy.current) {
      pending.current = true
      return
    }
    busy.current = true
    try {
      do {
        pending.current = false
        const req = buildRequest(stateRef.current)
        setEngine((e) => ({ ...e, status: 'running' }))
        try {
          const resp = await runEngine(req, lastReq.current, api)
          lastReq.current = req
          const view = toView(resp)
          const snap = { t: stateRef.current.clock, cands: view.candidates.map((c) => [c.label, c.tier, [...c.distinguishing, ...c.risk]]), wd: view.judgments.map((j) => [j.label, j.statusKo]) } // 근거 목록은 재검토 알림(배제 뒤 새 근거) 비교용
          setEngine((e) => ({ status: 'ok', view, prevView: e.view, error: null, n: e.n + 1, updatedAt: stateRef.current.clock, history: [...(e.history || []), snap] }))
        } catch (err) {
          setEngine((e) => ({ ...e, status: 'error', error: err?.code || err?.message || 'ENGINE_ERROR' }))
        }
      } while (pending.current)
    } finally {
      busy.current = false
    }
  }, [api])

  // V9: 의사가 고른 질문을 기다리는 중이면, 다음 환자 말을 그 질문의 답으로 읽는다.
  // 추출기가 같은 말에서 그 소견을 뽑았으면 그대로, 아니면 예·아니요·모름 인식, 못 읽으면(모호·잘 안 들림) 의사 확인으로 남긴다.
  const onSegment = useCallback((seg) => {
    let { state: next, changed } = applySegment(stateRef.current, seg)
    const key = next.awaiting
    if (seg.is_final && key && META_OF[key] && seg.speaker_id !== 'doctor') {
      const meta = META_OF[key]
      const who = effectiveSpeaker(seg)
      const f = next.findings.get(meta.id)
      if (who === 'patient' && f && f.segment_id === seg.segment_id && (f.status === 'PRESENT' || f.status === 'ABSENT')) {
        next = applyHeardFromFinding(next, key, f.status === 'PRESENT' ? 'YES' : 'NO', meta, seg.text)
      } else if (who !== 'patient') {
        next = applyUnheard(next, key, seg.text, '누가 말했는지 확실하지 않음')
      } else {
        const r = classifyAnswer(seg.text, seg.asr_confidence)
        if (r.verdict) {
          const out = applyAnswer(next, key, r.verdict, { ...meta, heard: { text: seg.text, reason: r.reason } })
          next = out.state
          changed = changed || out.changed
        } else next = applyUnheard(next, key, seg.text, r.reason)
      }
    }
    commit(next)
    if (changed) evaluate()
  }, [commit, evaluate])

  const setDel = useCallback((test, v) => {
    deliveryRef.current = { ...deliveryRef.current, [test]: v }
    setDelivery(deliveryRef.current)
  }, [])

  // 검사 설명 보내기: 서버 중계로 환자 앱에 전달(방문 정보가 있을 때). 성공·실패를 실제 응답으로 표시한다.
  const sendExplain = useCallback(async (test) => {
    if (!visit) {
      channel.current?.send({ type: 'SHARE', test, patient: { age: patient.age, sex: patient.sex } }) // 방문 정보 없는 옛 경로(같은 PC 창)
      return
    }
    const prev = deliveryRef.current[test]
    // 같은 검사 설명의 재전송은 같은 번호(서버가 한 번만 저장). '다시 보내기'로 새로 보내는 것은 새 번호.
    const clientId = prev?.status === 'RETRY_WAIT' && prev.client_msg_id ? prev.client_msg_id : `ex-${visit.visit_id}-${test}-${Date.now().toString(36)}`
    setDel(test, { status: prev?.status === 'RETRY_WAIT' ? 'RETRY_WAIT' : 'SENDING', client_msg_id: clientId, tries: (prev?.tries || 0) + 1 })
    try {
      const T = TESTS[test]
      // 실제 환자 앱은 우리 설명문을 갖고 있지 않으므로 환자용 설명(쉬운 말, 시연용 설명문)을 그대로 실어 보낸다
      const explain = T?.patient ? { ...T.patient, diseases: (T.distinguishes || []).filter((d) => DISEASE_PATIENT[d]).map((d) => ({ name: d, plain: DISEASE_PATIENT[d].plain, symptoms: DISEASE_PATIENT[d].symptoms })) } : null
      const r = await relayApi.toPatient(patient.id, { visit_id: visit.visit_id, kind: 'TEST_EXPLAIN', payload: { test, explain, patient: { age: patient.age, sex: patient.sex } }, client_msg_id: clientId })
      setDel(test, { status: r.state === 'DELIVERED' ? 'DELIVERED' : r.state === 'ACKED' ? 'ACKED' : 'QUEUED', id: r.id, sent_at: r.sent_at, client_msg_id: clientId })
      pendingOut.remove(patient.id, visit.visit_id, test)
    } catch (e) {
      const status = e?.status
      const retry = status == null || status === 0 || status >= 500 || e?.name === 'TypeError'
      setDel(test, { status: retry ? 'RETRY_WAIT' : 'FAILED', error: e?.code || e?.message || 'SEND_FAILED', client_msg_id: clientId, tries: (prev?.tries || 0) + 1 })
      if (retry) pendingOut.put(patient.id, visit.visit_id, test, clientId)
      else pendingOut.remove(patient.id, visit.visit_id, test)
    }
  }, [patient, visit, relayApi, setDel])

  const share = useCallback((test, by = 'DOCTOR') => {
    commit(applyShare(stateRef.current, test, 'SHARED', by))
    sendExplain(test)
  }, [commit, sendExplain])
  const resend = useCallback((test) => sendExplain(test), [sendExplain])

  const decide = useCallback((test, decision, by = 'PATIENT') => {
    commit(applyShare(stateRef.current, test, decision, by))
  }, [commit])

  const enterResult = useCallback((key, value, by = 'DOCTOR') => {
    const { state: next, changed } = applyResult(stateRef.current, key, value, undefined, by)
    commit(next)
    if (changed) evaluate()
  }, [commit, evaluate])

  const pin = useCallback((line) => commit(applyPin(stateRef.current, line)), [commit])

  // 의사 판단 버튼(의심·검사로 확인·확정·배제). 말하지 않아도 판단이 기록되고 엔진이 다시 검토한다.
  const judge = useCallback((label, level, levelKo) => {
    commit(applyJudgment(stateRef.current, label, level, levelKo))
    evaluate()
  }, [commit, evaluate])

  // 질문 선택: 기록 → 대본에 그 질문이 있으면 그 문답을 바로 재생(시연), 없으면 의사가 답을 버튼으로 기록
  // 질문 선택: 대본에 그 문답이 있으면 다음 차례로 재생(자동 진행 중이어도). 없으면 의사 질문을 진료 대화에 바로 넣고 환자 답을 기다린다.
  const ask = useCallback((key, label) => {
    commit(applyAsked(stateRef.current, key, label))
    const played = sourceRef.current?.playAsk ? sourceRef.current.playAsk(key) : false
    if (played) { setSrcState(sourceRef.current.state); return played }
    // 대본에 없는 질문: 시연 대본의 다음 말이 이 질문의 답으로 잘못 읽히지 않게 자동 진행을 멈추고 환자 답을 기다린다
    if (sourceRef.current?.state === 'playing') { sourceRef.current.pause(); setSrcState(sourceRef.current.state) }
    const t = stateRef.current.clock
    onSegment({ session_id: 'doctor-ask', segment_id: `ask-${key}-${Date.now().toString(36)}`, speaker_id: 'doctor', text: ASK_TEXT[key] || label, start_time: t, end_time: t + 3, is_final: true, asr_confidence: 1, diarization_confidence: 1, selected_question: key })
    return false
  }, [commit, onSegment])

  // 환자 답 입력(시연: 음성 받아쓰기 대신 의사가 들은 말을 그대로 적음 → 같은 인식 경로). 실제 음성 연결 뒤에는 받아쓰기가 이 자리를 대신한다.
  const sayPatient = useCallback((text, asr = 0.93) => {
    const t = stateRef.current.clock
    onSegment({ session_id: 'typed-answer', segment_id: `say-${Date.now().toString(36)}`, speaker_id: 'patient', text, start_time: t, end_time: t + 3, is_final: true, asr_confidence: asr, diarization_confidence: 0.95 })
  }, [onSegment])

  const verify = useCallback((label) => commit(applyVerify(stateRef.current, label)), [commit])
  const ack = useCallback((label, key) => commit(applyAck(stateRef.current, label, key)), [commit])
  const order = useCallback((test, by = 'DOCTOR') => commit(applyOrder(stateRef.current, test, by)), [commit])
  const report = useCallback((r) => {   // 89회차: 환자 답이 소견을 바꾸면 엔진을 다시 돌려 검사 추천에 반영
    const prev = stateRef.current
    const next = applyReport(prev, r)
    commit(next)
    if (next.findings !== prev.findings && (next.reports.at(-1)?.applied || []).some((a) => a.engine)) evaluate()
  }, [commit, evaluate])

  const answer = useCallback((key, value, meta) => {
    const { state: next, changed } = applyAnswer(stateRef.current, key, value, meta)
    commit(next)
    if (changed) evaluate()
  }, [commit, evaluate])

  const onEvent = useCallback((ev) => {
    if (ev.event === 'ASK_SUGGESTED') commit(applyAskSuggested(stateRef.current, ev.ask))
    if (ev.event === 'SHARE_TEST') share(ev.test, 'AUTO')
    if (ev.event === 'PATIENT_DECISION') decide(ev.test, ev.decision, 'AUTO')
    if (ev.event === 'ORDER') order(ev.test, 'AUTO')
    if (ev.event === 'RESULT') enterResult(ev.key, ev.value, 'AUTO')
    if (ev.event === 'END') commit(endSession(stateRef.current))
  }, [commit, share, decide, enterResult, order])

  // 환자 화면(별도 창)과의 연결 — 같은 PC 의 브라우저 창끼리만(BroadcastChannel, 서버·외부 전송 없음)
  useEffect(() => {
    channel.current = openShareChannel((msg) => {
      if (msg.type === 'DECISION' && TESTS[msg.test]) decide(msg.test, msg.decision, 'PATIENT')
      if (msg.type === 'HELLO' && !stateRef.current.ended) {
        const shared = Object.entries(stateRef.current.shares).filter(([, v]) => v.status === 'SHARED').map(([k]) => k)
        if (shared.length) channel.current?.send({ type: 'SHARE', test: shared[shared.length - 1], patient: { age: patient.age, sex: patient.sex } })
      }
    })
    return () => channel.current?.close()
  }, [decide, patient])

  // 서버 중계 확인(1초마다): 환자 앱이 가져갔는지, 환자 앱에서 온 결정·증상 체크(이 환자·이 방문 것만)
  useEffect(() => {
    if (!visit) return undefined
    let stop = false
    const tick = async () => {
      for (const [test, d] of Object.entries(deliveryRef.current)) {
        if (d.status === 'RETRY_WAIT') { await sendExplain(test); continue } // 재전송 대기: 같은 번호로 다시
        if (d.status !== 'QUEUED' && d.status !== 'DELIVERED') continue
        try {
          const st = await relayApi.deliveryStatus(patient.id, d.id)
          const next = st.state === 'ACKED' ? 'ACKED' : (st.state === 'DELIVERED' || st.status === 'DELIVERED') ? 'DELIVERED' : 'QUEUED'
          if (next !== d.status) setDel(test, { ...d, status: next, delivered_at: st.delivered_at, acked_at: st.acked_at || null })
        } catch { /* 다음 확인 때 다시 */ }
      }
      try {
        let r = await relayApi.fetchForDoctor(patient.id, visit.visit_id, doctorAfter.current)
        if (r.epoch && doctorEpoch.current && r.epoch !== doctorEpoch.current) { doctorAfter.current = 0; r = await relayApi.fetchForDoctor(patient.id, visit.visit_id, 0) } // 서버 재시작
        doctorEpoch.current = r.epoch || doctorEpoch.current
        const seen = []
        for (const m of r.messages || []) {
          doctorAfter.current = Math.max(doctorAfter.current, m.id)
          if (m.patient_id !== patient.id || m.visit_id !== visit.visit_id) continue // 혼입 방지(서버도 거르지만 한 번 더)
          if (m.kind === 'DECISION' && TESTS[m.payload?.test]) decide(m.payload.test, m.payload.decision, 'PATIENT')
          if (m.kind === 'SYMPTOM_CHECK' && TESTS[m.payload?.test]) report({ test: m.payload.test, items: m.payload.items || [], at: m.sent_at, msg_id: m.id, source: m.payload.source || 'DEMO_SHARE' })
          if (m.state !== 'ACKED') seen.push(m.id)
        }
        if (seen.length && relayApi.ackDoctor) await relayApi.ackDoctor(patient.id, seen) // 의사 화면에 반영한 뒤 수신 확인
      } catch { /* 서버 연결 실패: 다음 확인 때 다시 */ }
      if (!stop) timer = setTimeout(tick, 1000)
    }
    let timer = setTimeout(tick, 600)
    return () => { stop = true; clearTimeout(timer) }
  }, [visit, patient, relayApi, decide, report, setDel, sendExplain])

  // 브라우저를 다시 열었을 때: 이 환자·이 방문의 재전송 대기 메시지를 이어서 보낸다
  useEffect(() => {
    if (!visit) return
    for (const x of pendingOut.list(patient.id, visit.visit_id)) {
      if (!deliveryRef.current[x.test]) setDel(x.test, { status: 'RETRY_WAIT', client_msg_id: x.client_msg_id, tries: 0 })
    }
  }, [visit, patient, setDel])

  // 입력원 준비(시연 대본) + 첫 평가(사전 입력 기준)
  useEffect(() => {
    if (!scenario) return undefined
    // inputMode PC_TALK = 실제 대화(PC 마이크 + 팀원 화자 분리, pcTalkSource) — 시연 대본과 같은 입력원 인터페이스
    const sessionId = `${scenario.id}-${patient.id}`
    const src = inputMode === 'PC_TALK' ? createPcTalkSource({ sessionId }) : createSimulatedSource(scenario.script, { sessionId, speed })
    const u1 = src.subscribe((seg) => {
      onSegment(seg)
      setSrcState(src.state)
    })
    const u2 = src.onEvent((ev) => onEvent(ev))
    const u3 = src.onState ? src.onState((st) => setSrcState(st)) : () => {}
    setSrcState(src.state || 'idle')
    setSource(src)
    sourceRef.current = src
    evaluate()
    return () => {
      u1()
      u2()
      u3()
      src.pause()
    }
  }, [scenario, patient, speed, onSegment, onEvent, evaluate, inputMode])

  const control = {
    play: () => { source?.play(); setSrcState(source?.state) },
    pause: () => { source?.pause(); setSrcState(source?.state) },
    step: () => { source?.step(); setSrcState(source?.state) },
    enroll: () => source?.enroll?.(),
    reset: () => {
      source?.reset()
      lastReq.current = null
      commit(initialState(patient, scenario))
      setEngine({ status: 'idle', view: null, prevView: null, error: null, n: 0, updatedAt: null, history: [] })
      setSrcState('idle')
      evaluate()
    },
    end: () => commit(endSession(stateRef.current)),
    retry: () => evaluate(),
  }
  return { state, engine, control, srcState: source?.state || srcState, share, decide, enterResult, pin, judge, ask, answer, sayPatient, verify, ack, order, report, delivery, resend, sourceKind: source?.kind, sourceError: source?.error || null }
}
