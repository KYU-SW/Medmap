import { MM2_COPY, splitReport } from '../mm2/mm2Status.js'

function SymptomRow({ item }) {
  const reported = MM2_COPY.reported[item.reported_status] ?? ''
  const label = item.mapping_status === 'EXPLICIT_NEGATIVE' && !item.used_by_model
    ? MM2_COPY.negativeNotUsed : MM2_COPY.status[item.mapping_status]
  return (
    <li data-testid="mm2-symptom" data-status={item.mapping_status} data-used={String(Boolean(item.used_by_model))}>
      <strong>{item.name}</strong>{reported && ` · ${reported}`}
      <span className="hint"> — {label}</span>
    </li>
  )
}

// 구조화 인계로 받은 정보 중 무엇이 모델 입력에 들어갔고 무엇이 못 들어갔는지 나눠 보여 준다(표시 전용, 서버 변환 보고 그대로).
export default function Mm2ConversionSection({ conversion }) {
  const { used, unused, historyUsed, historyUnused } = splitReport(conversion)
  const shown = conversion.display_only ?? {}
  const receipt = conversion.receipt ?? {}
  const hours = receipt.age_s != null ? Math.max(0, Math.floor(receipt.age_s / 3600)) : null
  return (
    <section className="sheet doctor-section" aria-labelledby="mm2-conv-title" data-testid="mm2-conversion">
      <h2 id="mm2-conv-title">구조화 인계 내용</h2>
      <p className="hint">{MM2_COPY.sourceNote}</p>
      {hours != null && <p className="hint" data-testid="mm2-age">{MM2_COPY.age(hours)}</p>}
      {receipt.created_in_future && <p role="alert">{MM2_COPY.futureCreated}</p>}

      <h3>{MM2_COPY.usedTitle}</h3>
      <ul data-testid="mm2-used">
        {used.map((item) => <SymptomRow key={item.name} item={item} />)}
        {historyUsed.map((h) => <li key={`h-${h.name}`} data-testid="mm2-history" data-used="true">{`${MM2_COPY.historyTitle}: ${h.name}`}</li>)}
      </ul>

      <h3>{MM2_COPY.unusedTitle}</h3>
      <p className="hint">{MM2_COPY.unusedNote}</p>
      <ul data-testid="mm2-unused">
        {unused.map((item) => <SymptomRow key={item.name} item={item} />)}
        {historyUnused.map((h) => <li key={`h-${h.name}`} data-testid="mm2-history" data-used="false">{`${MM2_COPY.historyTitle}: ${h.name} — ${MM2_COPY.status[h.mapping_status]}`}</li>)}
        {(shown.medications ?? []).length > 0 && <li>{`${MM2_COPY.medsTitle}: ${shown.medications.join(', ')}`}</li>}
        {(shown.allergies ?? []).length > 0 && <li>{`${MM2_COPY.allergyTitle}: ${shown.allergies.join(', ')}`}</li>}
      </ul>
    </section>
  )
}
