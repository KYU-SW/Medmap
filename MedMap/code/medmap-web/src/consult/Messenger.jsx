// 진료 대화 메시지 창(독립 열). 환자 = 왼쪽 말풍선, 의사 = 오른쪽, 화자 미확정 = 가운데 회색(판단에 쓰지 않음).
// 인식 중(부분) 문장은 점선 말풍선 하나로만 갱신하고, 확정되면 그 자리에 기록 1개가 생긴다(중간 결과로 기록을 중복 생성하지 않음).
// 창 안에서만 스크롤. 위로 올려 이전 대화를 보는 중에는 자동으로 내리지 않고 '새 발화' 버튼을 띄운다. 접기·폭 조절 가능.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { REASON_KO } from './extract.js'
import { mmss } from './Transcript.jsx'

const SPK = { doctor: '의사', patient: '환자', unknown: '화자 미확정' }
const MIN_W = 300
const MAX_W = 560

function chips(ex) {
  if (!ex?.used) return []
  if (ex.speaker === 'patient') {
    return ex.findings.map((f) => ({
      key: f.id,
      text: f.status === 'ABSENT' ? `${f.label} 없음` : [f.label, f.baseline ? '평소부터' : null, f.onset, f.history ? '과거력' : null].filter(Boolean).join(' · '),
      tone: f.status === 'ABSENT' ? 'neg' : f.engine ? 'pos' : 'off',
    }))
  }
  return [
    ...ex.statements.map((s) => ({ key: `dx-${s.label}`, text: `판단 ${s.label} · ${s.certainty_ko} · 확인 대기`, tone: 'dx' })),
    ...(ex.mentions || []).map((m) => ({ key: `mn-${m.label}`, text: `${m.label} · ${m.kind_ko}(판단 아님)`, tone: 'off' })),
    ...ex.tests.map((t) => ({ key: `t-${t}`, text: `검사 언급 ${t}`, tone: 'test' })),
  ]
}

function Bubble({ line, pinned, onPin }) {
  const who = line.extraction.used ? line.extraction.speaker : 'unknown'
  const cs = chips(line.extraction)
  return (
    <li className="ms-row" data-speaker={who}>
      <div className="ms-meta">
        <span className="ms-who">{SPK[who]}</span>
        <time className="num">{mmss(line.start_time)}</time>
      </div>
      <div className="ms-bubble" data-pinned={pinned || undefined}>
        <p>{line.text}</p>
        {cs.length > 0 && (
          <ul className="ms-chips" aria-label="이 발화에서 뽑은 정보">
            {cs.map((c) => <li key={c.key} data-tone={c.tone}>{c.text}</li>)}
          </ul>
        )}
        {!line.extraction.used && <p className="ms-note">{REASON_KO[line.extraction.reason]}</p>}
      </div>
      {who !== 'unknown' && (
        <button type="button" className="ms-pin" aria-pressed={pinned} onClick={() => onPin(line)} title={pinned ? '진료 기록 연결 해제' : '진료 기록에 연결'}>
          {pinned ? '기록됨' : '기록에 연결'}
        </button>
      )}
    </li>
  )
}

export default function Messenger({ lines, partial, pinned = [], onPin, live, collapsed, onToggle }) {
  const box = useRef(null)
  const [atBottom, setAtBottom] = useState(true)
  const [unread, setUnread] = useState(0)
  const [width, setWidth] = useState(() => Number(sessionStorage.getItem('medmap.msgW')) || 320)
  const seen = useRef(lines.length)
  const pinnedIds = new Set(pinned.map((p) => p.segment_id))

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    if (atBottom) {
      el.scrollTop = el.scrollHeight
      seen.current = lines.length
      setUnread(0)
    } else {
      setUnread(lines.length - seen.current)
    }
  }, [lines.length, partial?.text]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { sessionStorage.setItem('medmap.msgW', String(width)) }, [width])

  const onScroll = () => {
    const el = box.current
    const bottom = el.scrollHeight - el.scrollTop - el.clientHeight < 24
    setAtBottom(bottom)
    if (bottom) {
      seen.current = lines.length
      setUnread(0)
    }
  }
  const jump = () => {
    const el = box.current
    el.scrollTop = el.scrollHeight
    setAtBottom(true)
    seen.current = lines.length
    setUnread(0)
  }
  const startDrag = (e) => {
    e.preventDefault()
    const x0 = e.clientX
    const w0 = width
    const move = (ev) => setWidth(Math.max(MIN_W, Math.min(MAX_W, w0 + ev.clientX - x0)))
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up) }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }
  const onKeyResize = (e) => {
    if (e.key === 'ArrowLeft') setWidth((w) => Math.max(MIN_W, w - 20))
    if (e.key === 'ArrowRight') setWidth((w) => Math.min(MAX_W, w + 20))
  }

  if (collapsed) {
    return (
      <aside className="ms ms--rail" aria-label="진료 대화(접힘)">
        <button type="button" className="ms-rail" onClick={onToggle} aria-expanded="false">
          <span className="cs-live" data-on={live} aria-hidden="true" />
          <span className="ms-rail__label">진료 대화</span>
          <span className="ms-rail__n num">{lines.length}</span>
        </button>
      </aside>
    )
  }
  return (
    <aside className="ms" style={{ '--ms-w': `${width}px` }} aria-labelledby="ms-title">
      <header className="ms-head">
        <span className="cs-live" data-on={live} aria-hidden="true" />
        <h2 id="ms-title">진료 대화</h2>
        <span className="ms-head__n num">{lines.length}개 발화{pinned.length ? ` · 기록 연결 ${pinned.length}` : ''}</span>
        <button type="button" className="cs-btn cs-btn--quiet" onClick={onToggle} aria-expanded="true">접기</button>
      </header>
      <ol ref={box} className="ms-list" onScroll={onScroll} aria-live="polite" aria-label="진료 대화 기록">
        {lines.length === 0 && !partial && <li className="ms-empty">대화가 시작되면 말한 순서대로 여기에 쌓입니다. 확정된 문장만 판단에 쓰입니다.</li>}
        {lines.map((l) => <Bubble key={l.segment_id} line={l} pinned={pinnedIds.has(l.segment_id)} onPin={onPin} />)}
        {partial && (
          <li className="ms-row ms-row--partial" data-speaker={partial.speaker_id === 'doctor' || partial.speaker_id === 'patient' ? partial.speaker_id : 'unknown'}>
            <div className="ms-meta"><span className="ms-who">{SPK[partial.speaker_id] || SPK.unknown}</span><span>인식 중</span></div>
            <div className="ms-bubble"><p>{partial.text}<span className="cs-caret" aria-hidden="true" /></p></div>
          </li>
        )}
      </ol>
      {!atBottom && unread > 0 && (
        <button type="button" className="ms-jump" onClick={jump}>새 발화 {unread}개 보기</button>
      )}
      <div className="ms-resize" role="separator" aria-orientation="vertical" aria-label="대화 창 폭 조절" aria-valuemin={MIN_W} aria-valuemax={MAX_W} aria-valuenow={width} tabIndex={0} onPointerDown={startDrag} onKeyDown={onKeyResize} />
    </aside>
  )
}
