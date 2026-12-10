// 환자 앱 웹판 — 진료 전 요약(88회차). 팀원 앱 규칙과 같은 순서: 지금 있는 증상을 위험 → 악화 중 → 새로 생김 → 그 밖 순으로 5개만 먼저,
// 나머지는 펼쳐 보기. 없다고 한 증상은 맨 아래. 확실하지 않은 위험 증상은 버리지 않고 '확인이 필요한 위험 신호'로 남긴다.
import { DANGER_NAMES } from './danger.js'

const isDanger = (name) => DANGER_NAMES.some((n) => name.includes(n))
const RANK = (s) => (isDanger(s.name) ? 0 : s.trend === 'worsening' ? 1 : !s.trend ? 2 : 3)

export function previsitSummary(records, profile = {}) {
  const last = new Map()
  const first = new Map()
  for (const r of [...records].sort((a, b) => a.recordedAt.localeCompare(b.recordedAt))) {
    for (const s of r.symptoms) {
      if (!first.has(s.name)) first.set(s.name, r.recordedAt)
      last.set(s.name, { ...s, at: r.recordedAt })
    }
  }
  const all = [...last.values()]
  const present = all.filter((s) => s.status === 'present').sort((a, b) => RANK(a) - RANK(b) || b.at.localeCompare(a.at))
  return {
    top: present.slice(0, 5).map((s) => ({ ...s, since: first.get(s.name), danger: isDanger(s.name) })),
    more: present.slice(5),
    uncertainDanger: all.filter((s) => s.status === 'uncertain' && isDanger(s.name)),
    uncertain: all.filter((s) => s.status === 'uncertain' && !isDanger(s.name)),
    absent: all.filter((s) => s.status === 'absent'),
    medications: profile.medications || [],
    allergies: profile.allergies || [],
    history: profile.history || [],
  }
}

export function summaryPlainText(sum, profile = {}) {
  const md = (iso) => { const d = new Date(iso); return `${d.getMonth() + 1}/${d.getDate()}` }
  const L = ['[진료 전 요약 — 환자 기록, 의료진 확인 전]']
  if (profile.age || profile.sex) L.push(`${profile.age ? `${profile.age}세` : ''} ${profile.sex === 'male' ? '남성' : profile.sex === 'female' ? '여성' : ''}`.trim())
  if (sum.allergies.length) L.push(`알레르기: ${sum.allergies.join(', ')}`)
  for (const s of [...sum.top, ...sum.more]) L.push(`- ${s.danger ? '[위험] ' : ''}${s.name}${s.trend === 'worsening' ? ' ↑악화' : s.trend === 'improving' ? ' ↓호전' : ''} (${md(s.since)}부터)`)
  if (sum.uncertainDanger.length) L.push(`확인이 필요한 위험 신호: ${sum.uncertainDanger.map((s) => s.name).join(', ')}`)
  if (sum.medications.length) L.push(`복용약: ${sum.medications.join(', ')}`)
  if (sum.history.length) L.push(`과거력: ${sum.history.join(', ')}`)
  if (sum.absent.length) L.push(`없다고 한 증상: ${sum.absent.map((s) => s.name).join(', ')}`)
  return L.join('\n')
}
