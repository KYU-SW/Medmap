// 발표용 안내 시연 카드(#/present). 단계 정의는 presentTour.js. 설명 단계는 읽는 시간이 지나면 자동으로 넘어가고,
// 고르는 단계(질문·환자 결정·판단 확인)는 발표자가 누를 때까지 기다린다. 진료 화면 기능은 그대로 쓴다.
import { useCallback, useEffect, useRef, useState } from 'react'
import { READ_MS, STEPS } from './presentTour.js'
import './presentTour.css'

export default function PresentTour() {
  const [i, setI] = useState(-1) // -1 = 시작 전
  const [busy, setBusy] = useState(false)
  const [auto, setAuto] = useState(true)
  const [lines, setLines] = useState([])
  const [choices, setChoices] = useState([])
  const [left, setLeft] = useState(READ_MS)
  const [mini, setMini] = useState(false)
  const ctl = useRef(null)
  const focused = useRef(null)
  const step = i >= 0 ? STEPS[i] : null

  const unfocus = () => { focused.current?.classList.remove('pt-focus'); focused.current = null }
  const show = useCallback((s) => {
    unfocus()
    const el = s.target?.()
    if (el) {
      el.classList.add('pt-focus')
      focused.current = el
      el.scrollIntoView({ block: 'center', behavior: 'smooth' })
    }
    setLines(s.describe?.() || [])
    setChoices(s.kind === 'choice' ? (s.choices?.() || []) : [])
    setLeft(READ_MS)
  }, [])

  const go = useCallback(async (n) => {
    if (n >= STEPS.length) return
    ctl.current?.abort()
    const ac = new AbortController()
    ctl.current = ac
    setI(n)
    setBusy(true)
    setLines([])
    setChoices([])
    unfocus()
    try {
      if (STEPS[n].run) await STEPS[n].run({ signal: ac.signal })
    } catch (e) {
      if (ac.signal.aborted) return
    }
    if (ac.signal.aborted) return
    setBusy(false)
    show(STEPS[n])
  }, [show])

  // 설명이 화면 값을 읽으므로, 보여 주는 동안 잠시 뒤 한 번 더 읽어 늦게 뜬 값을 반영
  useEffect(() => {
    if (!step || busy) return undefined
    const t = setTimeout(() => { setLines(step.describe?.() || []); if (step.kind === 'choice') setChoices(step.choices?.() || []) }, 1800)
    return () => clearTimeout(t)
  }, [step, busy])

  // 자동 넘김(설명 단계만)
  useEffect(() => {
    if (!step || busy || !auto || step.kind !== 'info') return undefined
    const t0 = Date.now()
    const id = setInterval(() => {
      const l = READ_MS - (Date.now() - t0)
      setLeft(Math.max(0, l))
      if (l <= 0) { clearInterval(id); go(i + 1) }
    }, 200)
    return () => clearInterval(id)
  }, [step, busy, auto, i, go])

  useEffect(() => () => { ctl.current?.abort(); unfocus() }, [])

  const choose = async (c) => {
    setBusy(true)
    setChoices([])
    const ac = new AbortController()
    ctl.current = ac
    let r = 'next'
    try { r = await step.afterChoice(c, { signal: ac.signal }) } catch { if (ac.signal.aborted) return }
    if (ac.signal.aborted) return
    if (r === 'repeat') { setBusy(false); show(step) } else go(i + 1)
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest('input, textarea, select')) return
      if ((e.key === 'ArrowRight' || e.key === 'PageDown') && step && !busy && step.kind === 'info') { e.preventDefault(); go(i + 1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step, busy, i, go])

  if (mini) {
    return <button type="button" className="pt-pill" onClick={() => setMini(false)}>발표 안내 {i >= 0 ? `${i + 1}/${STEPS.length}` : ''} 펼치기</button>
  }

  return (
    <aside className="pt" role="dialog" aria-label="발표 안내" aria-live="polite">
      <div className="pt-top">
        <span className="pt-tag">발표 시연</span>
        {i >= 0 && <span className="pt-count">{i + 1} / {STEPS.length}</span>}
        <button type="button" className="pt-link" onClick={() => setMini(true)}>접기</button>
      </div>
      {i < 0 ? (
        <>
          <h2 className="pt-title">MedMap 발표 시연</h2>
          <p className="pt-lead">진료 화면을 자동으로 진행하며 핵심 장면마다 멈춰 설명합니다. 질문·환자 결정·판단 확인은 직접 고릅니다.</p>
          <div className="pt-act">
            <button type="button" className="pt-btn pt-btn--primary" onClick={() => go(0)}>시작</button>
            <label className="pt-auto"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> 설명 자동 넘김({Math.round(READ_MS / 1000)}초)</label>
          </div>
        </>
      ) : (
        <>
          <h2 className="pt-title">{step.title}</h2>
          {busy ? (
            <p className="pt-busy"><span className="pt-dot" />화면 진행 중…</p>
          ) : (
            <ul className="pt-lines">{lines.map((l, k) => <li key={k}>{l}</li>)}</ul>
          )}
          {!busy && step.kind === 'choice' && (
            <div className="pt-choices" role="group" aria-label="선택">
              {choices.map((c, k) => (
                <button key={k} type="button" className={`pt-btn ${c.scripted ? 'pt-btn--primary' : ''}`} onClick={() => choose(c)}>
                  {c.label}{c.scripted && choices.length > 1 ? ' — 추천' : ''}
                </button>
              ))}
            </div>
          )}
          <div className="pt-act">
            {step.kind === 'info' && !busy && (
              <>
                <button type="button" className="pt-btn pt-btn--primary" onClick={() => go(i + 1)}>다음 →</button>
                <label className="pt-auto"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> 자동 넘김</label>
                {auto && <span className="pt-bar" aria-hidden="true"><span style={{ width: `${(left / READ_MS) * 100}%` }} /></span>}
              </>
            )}
            {step.kind === 'end' && <button type="button" className="pt-btn pt-btn--primary" onClick={() => { window.location.hash = '#/present'; window.location.reload() }}>처음부터 다시</button>}
          </div>
        </>
      )}
    </aside>
  )
}
