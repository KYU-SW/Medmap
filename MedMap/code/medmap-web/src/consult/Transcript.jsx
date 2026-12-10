// 진료 대화 기록(시각 | 화자 | 발화). 인식 중인 문장은 흐리게 + 커서, 확정된 발화 아래에 추출 결과.
import { useEffect, useRef } from 'react'
import { REASON_KO } from './extract.js'

const SPK = { doctor: '의사', patient: '환자', unknown: '미확정' }
export const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`

function Extracted({ ex }) {
  if (!ex.used) return <div className="cs-log__x muted">{REASON_KO[ex.reason]}</div>
  if (ex.speaker === 'patient') {
    if (!ex.findings.length) return null
    return (
      <div className="cs-log__x">
        {ex.findings.map((f) => {
          const detail = [f.status === 'PRESENT' && f.baseline ? '평소부터' : null, f.onset, f.history ? '과거력' : null].filter(Boolean).join(', ')
          const text = f.status === 'ABSENT' ? `${f.label} 없음` : `${f.label}${detail ? ` (${detail})` : ''}`
          return (
            <span key={f.id} className={`cs-x-item ${f.status === 'ABSENT' ? 'cs-x-item--neg' : ''}`}>
              {f.engine ? text : <span className="cs-x-off" title="엔진 어휘에 없어 판단에 넣지 않음">{text}</span>}
            </span>
          )
        })}
      </div>
    )
  }
  if (!ex.statements.length && !ex.tests.length) return null
  return (
    <div className="cs-log__x">
      {ex.statements.map((s) => <span key={s.label} className="cs-x-item cs-x-dx">판단: {s.label}, {s.certainty_ko}</span>)}
      {ex.tests.map((t) => <span key={t} className="cs-x-item">검사 언급: {t}</span>)}
    </div>
  )
}

export default function Transcript({ lines, partial }) {
  const box = useRef(null)
  useEffect(() => {
    const el = box.current
    if (el) el.scrollTop = el.scrollHeight // 대화 칸 안에서만 아래로
  }, [lines.length, partial?.text])
  return (
    <ol ref={box} className="cs-log" aria-live="polite" aria-label="진료 대화">
      {lines.length === 0 && !partial && <li className="cs-log__row"><span /><span /><p className="cs-empty">대화가 시작되면 여기에 기록됩니다. 확정된 문장만 판단에 쓰입니다.</p></li>}
      {lines.map((l, i) => {
        const who = l.extraction.used ? l.extraction.speaker : 'unknown'
        return (
          <li key={l.segment_id} className={`cs-log__row ${i === lines.length - 1 ? 'cs-log__row--new' : ''}`} data-speaker={who}>
            <time>{mmss(l.start_time)}</time>
            <span className="cs-log__spk">{SPK[who]}</span>
            <p className="cs-log__text">{l.text}</p>
            <Extracted ex={l.extraction} />
          </li>
        )
      })}
      {partial && (
        <li className="cs-log__row cs-log__row--partial" data-speaker={partial.speaker_id}>
          <time>{mmss(partial.start_time)}</time>
          <span className="cs-log__spk">{SPK[partial.speaker_id]}</span>
          <p className="cs-log__text">{partial.text}<span className="cs-caret" aria-hidden="true" /></p>
        </li>
      )}
    </ol>
  )
}
