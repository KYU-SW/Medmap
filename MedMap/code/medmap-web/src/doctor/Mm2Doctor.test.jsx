// 의사 화면 MM2 입력 흐름(가짜 API·가짜 복호화기). 실제 복호화는 mm2/mm2Crypto.test.js, 실제 서버·브라우저는 Playwright 시연.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import DoctorApp from './DoctorApp.jsx'
import { Mm2OpenError } from './mm2/mm2Crypto.js'
import { MM2_COPY, questionAccounting, splitReport } from './mm2/mm2Status.js'

const NUMBER = '482109375562'
const CANDIDATES = Array.from({ length: 8 }, (_, i) => ({ code: `D${i}`, label_ko: `질환${i}` }))
const SESSION = {
  schema_version: 'medmap-session-v1',
  patient_state: { age: 68, sex: 'M', model_context: 'k3', initial_evidence: null,
    answers: [], asked_question_ids: ['E_53', 'E_66', 'E_79', 'E_91', 'E_123', 'E_151', 'E_191', 'E_201'], n_additional_questions: 8 },
}
const CONVERSION = {
  session: SESSION, blocked: [],
  mapped: ['E_53', 'E_66', 'E_79', 'E_91', 'E_123', 'E_151', 'E_191', 'E_201'].map((e) => ({ evidence_id: e, status: 'POSITIVE' })),
  symptom_report: [
    { name: '호흡곤란', reported_status: 'present', mapping_status: 'MAPPED', used_by_model: true },
    { name: '발열', reported_status: 'absent', mapping_status: 'EXPLICIT_NEGATIVE', used_by_model: true },
    { name: '흉통', reported_status: 'uncertain', mapping_status: 'UNCERTAIN', used_by_model: false },
    { name: '창백함', reported_status: 'absent', mapping_status: 'EXPLICIT_NEGATIVE', used_by_model: false },
    { name: '딸꾹질', reported_status: 'present', mapping_status: 'MODEL_UNSUPPORTED', used_by_model: false },
    { name: '야간 호흡곤란', reported_status: 'present', mapping_status: 'SYNONYM_MAPPABLE', used_by_model: false },
  ],
  history_report: [{ name: '만성 폐쇄성 폐질환', mapping_status: 'MAPPED', used_by_model: true },
    { name: '고혈압', mapping_status: 'MODEL_UNSUPPORTED', used_by_model: false }],
  display_only: { medications: ['흡입기'], allergies: [] },
  receipt: { handoff_id: 'hid-1', content_digest: 'abc', created_at: '2026-11-21T10:00:00Z', age_s: 7200, created_in_future: false },
}
const SUMMARY = { age: 68, sex: 'M', chief_complaint: null, confirmed_positive: [], confirmed_negative: [], confirmed_values: [],
  not_applicable: [], unknown: [], answered_questions: [], questions_used: null }
const EXT = Object.fromEntries(['timeline', 'episode', 'diagnosis_coverage', 'unexplained_findings', 'alternatives',
  'turning_points', 'visit', 'recovery'].map((k) => [k, { status: 'NOT_AVAILABLE', reason: 'X' }]))

function makeView(wd, session) {
  const locked = wd.state === 'PENDING'
  return {
    schema_version: 'medmap-doctor-view-v1', patient_summary: SUMMARY,
    working_diagnosis: { state: wd.state, value: wd.value ? { ...wd.value, label: '라벨' } : null },
    independent_assessment: locked ? { status: 'LOCKED' } : { status: 'AVAILABLE', candidates: CANDIDATES, scope_ko: '모델이 학습한 49개 질환 안에서만 고려합니다', model: { context: 'k3' } },
    next_information: locked ? { status: 'LOCKED' } : { status: 'BUDGET_REACHED', question: null, questions_used: 3, max_questions: 3 },
    extensions: EXT, session,
  }
}

function setup({ conversion = CONVERSION, opener, convertError } = {}) {
  const api = {
    getDoctorDiagnoses: vi.fn(async () => ({ diagnoses: [{ code: 'Bronchitis', label_ko: '기관지염' }] })),
    getDoctorView: vi.fn(async ({ session, workingDiagnosis }) => makeView(workingDiagnosis, session)),
    submitDoctorAnswer: vi.fn(),
  }
  const integrationApi = { convertMm2: vi.fn(async () => { if (convertError) throw convertError; return conversion }) }
  const mm2Opener = opener ?? vi.fn(async () => ({ kind: 'handoff_qr', wire: { f: 'mmh', v: 2 } }))
  render(<DoctorApp api={api} integrationApi={integrationApi} mm2Opener={mm2Opener} />)
  return { api, integrationApi, mm2Opener }
}

async function fill(text = 'MM2.synthetic', number = NUMBER) {
  const user = userEvent.setup()
  const form = await screen.findByTestId('mm2-import')
  if (text) await user.type(within(form).getByTestId('mm2-text'), text)
  await user.type(within(form).getByTestId('mm2-number'), number)
  return { user, form, button: within(form).getByRole('button', { name: MM2_COPY.submit }) }
}

beforeEach(() => sessionStorage.clear())

test('normal MM2: open → patient info split → locked before hypothesis → candidates after', async () => {
  const { api, integrationApi, mm2Opener } = setup()
  const log = vi.spyOn(console, 'log')
  const { user, button } = await fill()
  await user.click(button)
  expect(await screen.findByTestId('mm2-conversion')).toBeInTheDocument()
  expect(mm2Opener).toHaveBeenCalledWith('MM2.synthetic', NUMBER)
  // 번호는 서버로 가지 않는다
  expect(JSON.stringify(integrationApi.convertMm2.mock.calls)).not.toContain(NUMBER)
  expect(JSON.stringify(api.getDoctorView.mock.calls)).not.toContain(NUMBER)
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(NUMBER)
  expect(log).not.toHaveBeenCalled()
  // 사용함 / 사용 못 함 구분
  const used = screen.getByTestId('mm2-used')
  const unused = screen.getByTestId('mm2-unused')
  expect(within(used).getByText('호흡곤란')).toBeInTheDocument()
  expect(within(used).getByText('발열')).toBeInTheDocument()
  for (const name of ['흉통', '창백함', '딸꾹질', '야간 호흡곤란']) expect(within(unused).getByText(name)).toBeInTheDocument()
  expect(within(unused).getByText(/고혈압/)).toBeInTheDocument()
  expect(within(unused).getByText(/흡입기/)).toBeInTheDocument()
  expect(screen.getByTestId('mm2-age')).toHaveTextContent('약 2시간')
  // 가설 전 잠금: 후보 없음
  expect(screen.queryByText('질환0')).not.toBeInTheDocument()
  expect(api.getDoctorView).toHaveBeenLastCalledWith({ session: SESSION, workingDiagnosis: { state: 'PENDING' } })
  // 가설 입력(건너뛰기) 후 후보와 질문 수 구분
  await user.click(screen.getByRole('button', { name: '건너뛰기' }))
  expect(await screen.findByText('질환0')).toBeInTheDocument()
  expect(screen.getByTestId('doctor-next-counter')).toHaveTextContent('실제 질문 0 / 3 · 인계된 관측 8개')
  expect(screen.getByText(MM2_COPY.importedFillBudget)).toBeInTheDocument()
})

test('submit is disabled for empty text or short number', async () => {
  setup()
  const { button } = await fill('', '1234')
  expect(button).toBeDisabled()
})

test('MM1 text is refused as a summary, with the real opener (no decryption attempted)', async () => {
  const { integrationApi } = setup({ opener: (await import('./mm2/mm2Crypto.js')).openMm2 })
  const { user, button } = await fill('MM1.abcdef')
  await user.click(button)
  expect(await screen.findByTestId('mm2-message')).toHaveTextContent(MM2_COPY.errors.MM1_NOT_STRUCTURED)
  expect(integrationApi.convertMm2).not.toHaveBeenCalled()
})

test.each([
  ['CORRUPT', MM2_COPY.errors.CORRUPT],
  ['WRONG_NUMBER_OR_TAMPERED', MM2_COPY.errors.WRONG_NUMBER_OR_TAMPERED],
  ['UNSUPPORTED_VERSION', MM2_COPY.errors.UNSUPPORTED_VERSION],
  ['NEWER_VERSION', MM2_COPY.errors.NEWER_VERSION],
])('browser open error %s → fixed message, number field cleared', async (codeName, text) => {
  const { integrationApi } = setup({ opener: vi.fn(async () => { throw new Mm2OpenError(codeName) }) })
  const { user, button, form } = await fill()
  await user.click(button)
  expect(await screen.findByTestId('mm2-message')).toHaveTextContent(text)
  expect(within(form).getByTestId('mm2-number')).toHaveValue('')
  expect(integrationApi.convertMm2).not.toHaveBeenCalled()
})

test('server validation failure (digest/counts) → server-invalid message', async () => {
  setup({ convertError: Object.assign(new Error('x'), { status: 400, code: 'MM2_INVALID:digest' }) })
  const { user, button } = await fill()
  await user.click(button)
  expect(await screen.findByTestId('mm2-message')).toHaveTextContent(MM2_COPY.errors.SERVER_INVALID)
})

test('server down → server-error message', async () => {
  setup({ convertError: Object.assign(new Error('x'), { status: 0, code: 'NETWORK_ERROR' }) })
  const { user, button } = await fill()
  await user.click(button)
  expect(await screen.findByTestId('mm2-message')).toHaveTextContent(MM2_COPY.errors.SERVER_ERROR)
})

test('age missing → blocked, no doctor view requested', async () => {
  const { api } = setup({ conversion: { ...CONVERSION, session: null, blocked: ['PROFILE_AGE_MISSING'] } })
  const { user, button } = await fill()
  await user.click(button)
  expect(await screen.findByTestId('mm2-blocked')).toHaveTextContent(MM2_COPY.blocked.PROFILE_AGE_MISSING)
  expect(api.getDoctorView).not.toHaveBeenCalled()
})

test('same handoff opened again after restart → duplicate notice, not reopened', async () => {
  const { api } = setup()
  let { user, button } = await fill()
  await user.click(button)
  await screen.findByTestId('mm2-conversion')
  await user.click(screen.getByRole('button', { name: '다른 상담 불러오기' }))
  ;({ user, button } = await fill())
  const callsBefore = api.getDoctorView.mock.calls.length
  await user.click(button)
  expect(await screen.findByTestId('mm2-message')).toHaveTextContent(MM2_COPY.duplicate)
  expect(api.getDoctorView.mock.calls.length).toBe(callsBefore)
})

test('existing 8-digit and JSON import sections still render next to MM2', async () => {
  setup()
  expect(await screen.findByTestId('mm2-import')).toBeInTheDocument()
  expect(screen.getByText('불러올 상담이 없습니다')).toBeInTheDocument()
})

test('status helpers: split and accounting', () => {
  const split = splitReport(CONVERSION)
  expect(split.used.map((i) => i.name)).toEqual(['호흡곤란', '발열'])
  expect(split.historyUnused.map((h) => h.name)).toEqual(['고혈압'])
  const view = makeView({ state: 'SKIPPED' }, SESSION)
  expect(questionAccounting(view, CONVERSION.mapped.map((m) => m.evidence_id)))
    .toEqual({ engineAsked: 0, importedCount: 8, max: 3, displayStatus: 'IMPORTED_OBSERVATIONS_FILL_BUDGET' })
  const asked = { ...SESSION, patient_state: { ...SESSION.patient_state, asked_question_ids: [...SESSION.patient_state.asked_question_ids, 'E_77'] } }
  expect(questionAccounting(makeView({ state: 'SKIPPED' }, asked), CONVERSION.mapped.map((m) => m.evidence_id)).engineAsked).toBe(1)
  expect(questionAccounting(makeView({ state: 'PENDING' }, SESSION), [])).toBeNull()
  expect(Object.keys(MM2_COPY.status).sort()).toEqual(
    ['EXPLICIT_NEGATIVE', 'FORMAT_ERROR', 'MAPPED', 'MODEL_UNSUPPORTED', 'SYNONYM_MAPPABLE', 'UNCERTAIN'])
})
