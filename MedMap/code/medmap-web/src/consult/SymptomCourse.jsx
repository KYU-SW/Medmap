// 증상 경과(시계열): 환자 앱이 날짜·시각별로 보낸 기록 + 오늘 진료 대화에서 나온 말. 행 = 증상, 열 = 날짜.
// 칸 표시 = 변화(시작·심해짐·비슷·평소와 같음·좋아짐·없음)와 자가 점수. 증상이 이어진 날은 가로선으로 잇는다.
import { useMemo, useState } from 'react'
import { symptomMeta } from './symptomVocab.js'

const DOW = ['일', '월', '화', '수', '목', '금', '토']
const ROW_OF_FINDING = { dyspnea: '숨참', chest_pain: '가슴 통증', pleuritic: '가슴 통증', sputum_increase: '가래', cough: '기침', leg_swelling: '종아리 당김' }
const PRESENT = new Set(['시작', '심해짐', '비슷', '평소와 같음', '진료 중 말함', '있음', '좋아짐']) // 있음·좋아짐: 환자 앱 구조화 기록(V8)

function days(from, to) {
  const out = []
  const d = new Date(`${from}T00:00:00+09:00`)
  const end = new Date(`${to}T00:00:00+09:00`)
  while (d <= end) {
    const kst = new Date(d.getTime() + 9 * 3600e3)
    out.push({ key: kst.toISOString().slice(0, 10), label: `${kst.getUTCMonth() + 1}/${kst.getUTCDate()}`, dow: DOW[kst.getUTCDay()] })
    d.setTime(d.getTime() + 86400e3)
  }
  return out
}

const hhmm = (sec) => {
  const m = 9 * 60 + Math.floor(sec / 60)
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

export default function SymptomCourse({ timeline, findings, transcript, today, compact = false }) {
  const live = useMemo(() => {
    const out = []
    for (const l of transcript || []) {
      if (!l.extraction?.used || l.extraction.speaker !== 'patient') continue
      for (const f of l.extraction.findings) {
        const row = ROW_OF_FINDING[f.id]
        if (!row) continue
        out.push({ date: today, time: hhmm(l.start_time), symptom: row, change: f.status === 'ABSENT' ? '없음' : '진료 중 말함', intensity: null, words: l.text, live: true })
      }
    }
    return out
  }, [transcript, today])
  const all = useMemo(() => [...(timeline || []), ...live], [timeline, live])
  const cols = useMemo(() => {
    if (!all.length) return []
    const ds = all.map((e) => e.date).sort()
    const end = ds[ds.length - 1] > today ? ds[ds.length - 1] : today // 진료일 뒤에 온 환자 앱 기록(시연 날짜 고정 등)도 열이 있어야 보인다
    return days(ds[0], end)
  }, [all, today])
  const rows = useMemo(() => {
    // 같은 개념(통합 어휘)은 한 행 — 환자 앱 '숨이 참'·대본 '숨참', 가슴 부위 '통증'·'가슴 통증'. 행 이름 = 그 묶음에서 가장 많이 쓴 이름
    const keyOf = (e) => symptomMeta(e.symptom, { words: e.words, body_site: e.body_site })?.concept || `RAW:${e.symptom}`
    const groups = new Map()
    all.forEach((e) => { const k = keyOf(e); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e) })
    return [...groups.values()].map((es) => {
      const count = new Map()
      es.forEach((e) => count.set(e.symptom, (count.get(e.symptom) || 0) + 1))
      const name = [...count.entries()].reduce((a, b) => (b[1] > a[1] ? b : a))[0]
      const names = new Set(count.keys())
      const idx = (e) => cols.findIndex((c) => c.key === e.date)
      const sorted = [...es].sort((a, b) => `${a.date}${a.time || ''}`.localeCompare(`${b.date}${b.time || ''}`))
      const firstP = sorted.find((e) => PRESENT.has(e.change))
      const last = sorted[sorted.length - 1]
      const lastP = PRESENT.has(last.change)
      const engineOff = [...(findings?.values() || [])].some((f) => names.has(f.symptom) && !f.engine)
      return { name, es, band: firstP ? [idx(firstP), lastP ? cols.length - 1 : idx(last)] : null, engineOff }
    })
  }, [all, cols, findings])
  const latest = all.length ? [...all].sort((a, b) => `${b.date}${b.time || ''}`.localeCompare(`${a.date}${a.time || ''}`))[0] : null
  const [picked, setPicked] = useState(null)
  const sel = picked || latest
  if (!all.length) return <p className="cs-empty">환자 앱에서 받은 증상 기록이 없습니다.</p>
  return (
    <div className={`cs-course ${compact ? 'cs-course--compact' : ''}`}>
      <div className="cs-course__scroll" ref={(el) => { if (el && !el.dataset.init && el.scrollWidth > el.clientWidth) { el.scrollLeft = el.scrollWidth; el.dataset.init = '1' } }}>
        <table className="cs-course__grid" style={{ '--days': cols.length }}>
          <thead>
            <tr>
              <th scope="col" className="cs-course__corner">증상</th>
              {cols.map((c) => (
                <th key={c.key} scope="col" data-today={c.key === today || undefined}>
                  <span className="num">{c.label}</span>
                  <small>{c.key === today ? '오늘' : c.dow}</small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name} data-off={r.engineOff || undefined}>
                <th scope="row"><span className={r.engineOff ? 'cs-course__off' : undefined} title={r.engineOff ? 'MedMap 판단에 아직 쓰지 않는 증상' : undefined}>{r.name}</span></th>
                {cols.map((c, i) => {
                  const marks = r.es.filter((e) => e.date === c.key)
                  const band = r.band && i >= r.band[0] && i <= r.band[1] ? (r.band[0] === r.band[1] ? 'solo' : i === r.band[0] ? 'start' : i === r.band[1] ? 'end' : 'mid') : undefined
                  return (
                    <td key={c.key} data-band={band} data-today={c.key === today || undefined}>
                      {marks.map((e, k) => (
                        <button key={k} type="button" className="cs-mark" data-change={e.change} data-live={e.live || undefined}
                          aria-pressed={sel === e} onClick={() => setPicked(e)}
                          aria-label={`${c.label} ${e.time || ''} ${e.symptom} ${e.change}${e.intensity != null ? ` 점수 ${e.intensity}` : ''}`}>
                          <i aria-hidden="true" />
                          {e.intensity != null && <span className="num">{e.intensity}</span>}
                        </button>
                      ))}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sel && (
        <p className="cs-course__said" aria-live="polite">
          <span className="num">{sel.date.slice(5).replace('-', '/')}{sel.time ? ` ${sel.time}` : ''}</span>
          <b>{sel.symptom} {sel.change}{sel.intensity != null ? `, 점수 ${sel.intensity}` : ''}</b>
          <q>{sel.words}</q>
          <span className="muted">{sel.live ? '진료 대화' : '환자 앱'}</span>
        </p>
      )}
      {(
        <ul className="cs-course__legend" aria-label="표시 뜻">
          <li><i className="cs-mark-i" data-change="시작" />시작</li>
          <li><i className="cs-mark-i" data-change="심해짐" />심해짐</li>
          <li><i className="cs-mark-i" data-change="비슷" />비슷·평소와 같음</li>
          <li><i className="cs-mark-i" data-change="없음" />없음</li>
          <li><i className="cs-mark-i" data-change="진료 중 말함" />오늘 진료 중</li>
          <li><span className="num">5</span> 환자 점수(0~10)</li>
          {rows.some((r) => r.engineOff) && <li><span className="cs-course__off">점선 밑줄</span> MedMap 판단에 아직 안 쓰는 증상</li>}
        </ul>
      )}
    </div>
  )
}
