import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { test, expect, vi } from 'vitest'
import CdssReviewSection from './sections/CdssReviewSection.jsx'

// 컴포넌트 단위 시험: 응답은 실제 서비스(service_b08) 출력 형태의 축약본. 실제 엔진 실행 확인은 integration/tests/test_cdss_api.py 와 브라우저 e2e.
const RESP = {
  status: 'OK', version: 'base08-cdss-0.1.0(research)', not_for_clinical_use: '연구용 — 임상 승인 제품 아님', input_dropped: [{ index: 2, reason: 'AFTER_AS_OF(판단 시점 이후 — 사용 안 함)' }],
  reviews: [{ hypothesis_id: 'w1', label: '급성 신손상', concept: 'MM:AKI', support_level: 'SUPPORTED_RESEARCH', existence: { status: 'CRITERIA_MET' },
    certainty: { criteria_unconfirmed: ['소변량 <0.5 mL/kg/h 6시간'] },
    supporting: [{ event_id: 'L0:raw', category_label: '현재 진단을 지지', source_input: { kind: 'LAB', test: 'LOINC:2160-0', value: 1.6, unit: 'mg/dL', collected_at: '2150-03-10T07:00:00+00:00' } }],
    weakening: [], contradicting: [], unexplained: [], not_evaluable: [], differential: { candidates: [] },
    aki_state: { status: 'ACTIVE_EARLY', current_stage: 1, peak_stage_observed: 1, history_7d: true } }],
  next_information: { top: [{ item: 'REPEAT_SCR', label: '크레아티닌 반복 측정', why: ['[STAGING] 병기 감시'] }], safety: [] },
  safety_review: { evaluable: false, items: [] },
}

test('입력 → 서버 호출 → 결과·원본 근거·연구용 표시', async () => {
  const api = { cdssReview: vi.fn().mockResolvedValue(RESP) }
  render(<CdssReviewSection api={api} demographics={{ age: 70, sex: 'M' }} />)
  expect(screen.getByTestId('cdss-run')).toBeDisabled()
  fireEvent.change(screen.getByTestId('cdss-wd-input'), { target: { value: '급성 신손상' } })
  fireEvent.click(screen.getByTestId('cdss-wd-add'))
  fireEvent.change(screen.getByTestId('cdss-lab-value'), { target: { value: '1.6' } })
  fireEvent.change(screen.getByTestId('cdss-lab-time'), { target: { value: '2150-03-10T07:00' } })
  fireEvent.click(screen.getByTestId('cdss-lab-add'))
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(screen.getByTestId('cdss-result')).toBeInTheDocument())
  const req = api.cdssReview.mock.calls[0][0]
  expect(req.labs[0]).toMatchObject({ test: 'SCR', value: 1.6, unit: 'mg/dL' })
  expect(req.working_diagnoses[0].label).toBe('급성 신손상')
  expect(screen.getByTestId('cdss-research-badge').textContent).toContain('연구용')
  expect(screen.getByTestId('cdss-source').textContent).toContain('크레아티닌 1.6 mg/dL')
  expect(screen.getByTestId('cdss-safety').textContent).toContain('평가 불가')
  expect(screen.getByTestId('cdss-dropped')).toBeInTheDocument()
  expect(screen.getByTestId('cdss-run').textContent).toContain('재평가')
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(api.cdssReview).toHaveBeenCalledTimes(2))
  expect(api.cdssReview.mock.calls[1][0].previous.labs.length).toBe(1)           // 재평가는 이전 요청을 함께 보냄
})

test('환자 혼입 차단 표시', async () => {
  const api = { cdssReview: vi.fn().mockResolvedValue({ status: 'BLOCKED_PATIENT_MIX' }) }
  render(<CdssReviewSection api={api} />)
  fireEvent.click(screen.getAllByRole('button', { name: '급성 신손상' })[0])
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(screen.getByTestId('cdss-blocked')).toBeInTheDocument())
})

// BASE-09: 지원 표·관찰 어휘는 서버(/support)에서, 관찰 입력이 요청에 들어가고 기각 권고·세부 유형·추가 정보가 표시된다(응답은 service_b09 출력 형태의 축약본).
const SUPPORT = { support: { 'MM:PE': { label: '급성 폐색전증', level: 'L3' }, 'MM:PNEUMONIA': { label: '지역사회 획득 폐렴', level: 'L3' } },
  observations_by_disease: { 'MM:PE': { label: '급성 폐색전증', observations: [{ code: 'OBS:CTPA_RESULT', label: 'CTPA 결과(...)', value_type: 'CATEGORY', options: ['NORMAL', 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT'] }] } } }
const RESP9 = { status: 'OK', version: 'base09-general-cdss-0.1.0(research)', not_for_clinical_use: '연구용 — 임상 승인 제품 아님', input_dropped: [],
  reviews: [{ hypothesis_id: 'WD0', label: '폐색전증', concept: 'MM:PE', support_level: 'L3', existence: { status: 'GUIDELINE_REJECTION_CRITERIA_MET(지침이 진단 기각을 권고하는 조합 — 자동 배제 아님, 의사 확인)' },
    certainty: { criteria_unconfirmed: [], criteria_paths: [{ id: 'C1', label: 'CTPA 분절 이상 근위부 결손 + 임상 확률 중간·높음', status: 'NOT_MET_OBSERVED' }] },
    contradicting_rules: [{ observed: 'CTPA 정상 + 임상 확률 낮음·중간', limit: '지침의 진단 기각 권고 조합 — 자동 배제·확정 아님(의사 판단)' }],
    supporting: [], compatible: [], weakening: [], unexplained: [], not_evaluable: [],
    contradicting: [{ event_id: 'O0:obs', category_label: '현재 진단(주장 속성)과 모순', source_input: { kind: 'OBS', code: 'OBS:CTPA_RESULT', value: 'NORMAL', status: 'PRESENT', at: '2150-03-10T08:00:00+00:00' } }],
    differential: { candidates: [{ candidate: 'MM:PNEUMONIA', why: '등록 관계' }] }, info_needs: { criteria: [{ item: 'D-dimer(임상 확률 낮음·중간일 때)' }] }, severity: { items: [] } }],
  next_information: { top: [], safety: [] }, safety_review: { evaluable: false, items: [], pack_items: [] } }

test('BASE-09 관찰 입력 → 요청 포함 · 기각 권고·감별 이름·추가 정보 표시 · 금지 문구 없음', async () => {
  const api = { cdssReview: vi.fn().mockResolvedValue(RESP9), cdssSupport: vi.fn().mockResolvedValue(SUPPORT) }
  render(<CdssReviewSection api={api} />)
  await waitFor(() => expect(screen.getByTestId('cdss-support-list').textContent).toContain('급성 폐색전증'))
  fireEvent.click(screen.getByRole('button', { name: '급성 폐색전증' }))
  fireEvent.change(screen.getByTestId('cdss-obs-dz'), { target: { value: 'MM:PE' } })
  fireEvent.change(screen.getByTestId('cdss-obs-code'), { target: { value: 'OBS:CTPA_RESULT' } })
  fireEvent.change(screen.getByTestId('cdss-obs-value'), { target: { value: 'NORMAL' } })
  fireEvent.change(screen.getByTestId('cdss-obs-time'), { target: { value: '2150-03-10T08:00' } })
  fireEvent.click(screen.getByTestId('cdss-obs-add'))
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(screen.getByTestId('cdss-result')).toBeInTheDocument())
  const req = api.cdssReview.mock.calls[0][0]
  expect(req.observations[0]).toMatchObject({ code: 'OBS:CTPA_RESULT', value: 'NORMAL', status: 'PRESENT' })
  expect(screen.getByTestId('cdss-existence').textContent).toContain('자동 배제 아님')
  expect(screen.getByTestId('cdss-rejection')).toBeInTheDocument()
  expect(screen.getByTestId('cdss-differential').textContent).toContain('지역사회 획득 폐렴')
  expect(screen.getByTestId('cdss-info-needs').textContent).toContain('D-dimer')
  expect(screen.getByTestId('cdss-source').textContent).toContain('CTPA 결과 NORMAL')
  const { FORBIDDEN_CLAIMS } = await import('./copy.js')
  const txt = screen.getByTestId('cdss-section').textContent
  for (const w of FORBIDDEN_CLAIMS) expect(txt).not.toContain(w)
})

test('BASE-10B 의심 질환 검토: 잠정 진단·기준 상태·의심 상태·구별 정보·추가 행동·판단 변화 구분 표시', async () => {
  const susp = { concept: 'MM:PE', label: '폐색전증', state: 'INFO_NEEDED', rules: [{ id: 'Q1', status: 'PARTIAL', label: 'PE 의심 증상 + 강한 VTE 위험인자', source: { id: 'B09-ESC19', location: '§4.1' } }],
    against: [], missing_for_distinction: ['MM:HX_VTE'], missing_for_distinction_labels: ['이전 정맥혈전색전증'], actions: [{ kind: 'ASK', kind_ko: '추가 질문', item: 'VTE 위험인자 확인' }], safety_actions: [] }
  const R2 = { ...RESP, reviews: [{ ...RESP.reviews[0], hypothesis_id: 'w2', label: '폐색전증', concept: 'MM:PE', existence: { status: 'INSUFFICIENT_DATA' }, aki_state: null, suspicion: susp }],
    suspicion_review: { candidates: [], by_disease: { 'MM:PE': susp } },
    changes_from_previous: { changes: [], suspicion_changes: [{ concept: 'MM:PE', label: '폐색전증', before: 'NOT_ASSESSABLE', after: 'INFO_NEEDED' }] } }
  const api = { cdssReview: vi.fn().mockResolvedValue(R2) }
  render(<CdssReviewSection api={api} demographics={{ age: 70, sex: 'M' }} />)
  fireEvent.change(screen.getByTestId('cdss-wd-input'), { target: { value: '폐색전증' } })
  fireEvent.click(screen.getByTestId('cdss-wd-add'))
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(screen.getByTestId('cdss-result')).toBeInTheDocument())
  expect(screen.getByTestId('cdss-working-dx').textContent).toContain('폐색전증')
  expect(screen.getByTestId('cdss-existence').textContent).toContain('기준 평가')
  expect(screen.getByTestId('cdss-suspicion-state').textContent).toBe('구별에 필요한 정보 부족')
  expect(screen.getByTestId('cdss-suspicion-missing').textContent).toContain('이전 정맥혈전색전증')
  expect(screen.getByTestId('cdss-suspicion-actions').textContent).toContain('추가 질문: VTE 위험인자 확인')
  expect(screen.getByTestId('cdss-suspicion-summary').textContent).toContain('근거 있는 의심 질환 없음')
  expect(screen.getByTestId('cdss-suspicion-info-needed').textContent).toContain('폐색전증')
  expect(screen.getByTestId('cdss-suspicion-changes').textContent).toContain('검토 필요성을 평가할 수 없음 → 구별에 필요한 정보 부족')
  expect(document.body.textContent).not.toMatch(/확진|진단 확정/)
})

test('BASE-11 복합질환 검토: 기존 질환 입력 전송 · 기존 질환·잠정 진단·새 질환 후보·설명 관계·가설·구별 정보·판단 변화 표시', async () => {
  const combo = { existing: [{ concept: 'MM:COPD', label: 'COPD', current_state: 'BASELINE' }], working_diagnoses: [{ label: 'COPD 급성 악화' }],
    candidates: [{ concept: 'MM:PE', label: '급성 폐색전증', tier: 'T3', distinguishing: [], shared: ['MM:CC_DYSPNEA'], contradicts_existing: [], against: [] }],
    not_candidates: [{ concept: 'MM:HEART_FAILURE', label: '심부전', tier: 'INFO_ONLY' }],
    findings: [{ literal: 'MM:CC_DYSPNEA', label: '호흡곤란', relations: ['EXPLAINED_BY:MM:COPD', 'SHARED:MM:PE'] }],
    hypotheses: [{ id: 'H0:MM:COPD', kind: 'H0_EXISTING_ONLY', label: 'COPD 단독(기저 상태)', status: 'SUPPORTED_BY_EXPLAINED' }, { id: 'H2:MM:COPD+MM:PE', kind: 'H2_COEXISTING_NEW', label: 'COPD + 급성 폐색전증 공존', status: 'T3' }],
    information: [{ literal: 'pe_prob_intermediate_or_high', label: '임상 확률 중간 또는 높음', effect: ['있으면 공존 가설(H2: MM:PE) 지지 강화'] }],
    changes_from_previous: [{ concept: 'MM:PE', before: 'INFO_ONLY', after: 'T3' }] }
  const api = { cdssReview: vi.fn().mockResolvedValue({ ...RESP, combo_review: combo }) }
  render(<CdssReviewSection api={api} demographics={{ age: 70, sex: 'M' }} />)
  fireEvent.change(screen.getByTestId('cdss-wd-input'), { target: { value: 'COPD 급성 악화' } })
  fireEvent.click(screen.getByTestId('cdss-wd-add'))
  fireEvent.change(screen.getByTestId('cdss-known-input'), { target: { value: 'COPD' } })
  fireEvent.click(screen.getByTestId('cdss-known-add'))
  fireEvent.click(screen.getByTestId('cdss-run'))
  await waitFor(() => expect(screen.getByTestId('cdss-combo')).toBeInTheDocument())
  expect(api.cdssReview.mock.calls[0][0].known_conditions).toEqual([{ label: 'COPD' }])
  expect(screen.getByTestId('cdss-combo-existing').textContent).toContain('COPD(기저 상태)')
  expect(screen.getByTestId('cdss-combo-wd').textContent).toContain('근거로 쓰지 않음')
  expect(screen.getByTestId('cdss-combo-candidates').textContent).toContain('기존 질환에 가려질 수 있음')
  expect(screen.getByTestId('cdss-combo-candidates').textContent).toContain('공유 소견: 호흡곤란')
  expect(screen.getByTestId('cdss-combo-findings').textContent).toContain('기존 질환으로 설명 가능 · 여러 질환 공유')
  expect(screen.getByTestId('cdss-combo-hypotheses').textContent).toContain('COPD + 급성 폐색전증 공존')
  expect(screen.getByTestId('cdss-combo-info').textContent).toContain('임상 확률')
  expect(screen.getByTestId('cdss-combo-changes').textContent).toContain('급성 폐색전증 새 질환 검토')
  const { FORBIDDEN_CLAIMS } = await import('./copy.js')
  for (const w of FORBIDDEN_CLAIMS) expect(screen.getByTestId('cdss-section').textContent).not.toContain(w)
})
