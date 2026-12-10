// BASE-09 범용 CDSS — 실제 Chromium 에서 사용자 입력 → 백엔드(service_b09) 추론 → 결과·원본 근거 확인(합성 입력만).
// BASE-08 시연 14항목(결과 확인 시각 입력 추가 — BASE-09 는 확인 시각 없는 검사를 쓰지 않음, 10번 미지원 예시는 폐렴→기흉: 폐렴이 지원 질환이 됨) + 신규 질환 항목.
// 사용: node integration/tools/cdss_browser_demo_b09.e2e.mjs http://127.0.0.1:8767 integration/demo_screens_b09
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const BASE = process.argv[2] ?? 'http://127.0.0.1:8767'
const OUT = process.argv[3] ?? 'integration/demo_screens_b09'
const SESSION = JSON.parse(readFileSync(new URL('../../medmap-web/src/test/fixtures/turn.start.json', import.meta.url))).session
const results = []
const check = (name, ok, detail = '') => { results.push({ name, ok: Boolean(ok), detail }); console.log(`${ok ? 'PASS' : 'FAIL'} ${name} ${detail}`) }
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const calls = []
page.on('request', (r) => { if (r.url().includes('/v1/integration/cdss/review')) calls.push(r.postDataJSON()) })

async function openDoctor() {
  await page.goto(`${BASE}/#/doctor`)
  await page.evaluate(() => sessionStorage.clear())
  await page.reload()                                                       // 같은 해시 이동은 다시 로드되지 않음 — 이전 상담이 남지 않게
  await page.locator('section[aria-labelledby="doctor-load-title"] textarea').fill(JSON.stringify({ session: SESSION }))
  await page.locator('section[aria-labelledby="doctor-load-title"] button').click()
  await page.getByTestId('cdss-section').waitFor({ timeout: 30000 })
}
const plus40 = (t) => { const d = new Date(`${t}:00Z`); d.setUTCMinutes(d.getUTCMinutes() + 40); return d.toISOString().slice(0, 16) }
async function addLab(test, value, unit, time, { avail = 'auto', ref = null, method = '' } = {}) {
  await page.getByTestId('cdss-lab-test').selectOption(test)
  await page.getByTestId('cdss-lab-value').fill(String(value))
  await page.getByTestId('cdss-lab-unit').fill(unit)
  await page.getByTestId('cdss-lab-time').fill(time)
  await page.getByTestId('cdss-lab-available').fill(avail === 'auto' ? plus40(time) : (avail ?? ''))
  await page.getByTestId('cdss-lab-reflow').fill(ref ? String(ref[0]) : '')
  await page.getByTestId('cdss-lab-refhigh').fill(ref ? String(ref[1]) : '')
  await page.getByTestId('cdss-lab-method').fill(method)
  await page.getByTestId('cdss-lab-add').click()
}
async function addObs(dz, code, value, time, status = 'PRESENT') {
  await page.getByTestId('cdss-obs-dz').selectOption(dz)
  await page.getByTestId('cdss-obs-code').selectOption(code)
  await page.getByTestId('cdss-obs-status').selectOption(status)
  if (value != null) {
    const el = page.getByTestId('cdss-obs-value')
    if (await el.evaluate((n) => n.tagName) === 'SELECT') await el.selectOption(String(value)); else await el.fill(String(value))
  }
  await page.getByTestId('cdss-obs-time').fill(time)
  await page.getByTestId('cdss-obs-add').click()
}
async function freshCase(asOf = '2150-03-10T10:00') {
  await openDoctor()
  await page.getByTestId('cdss-support-list').waitFor({ timeout: 30000 })
  await page.getByTestId('cdss-asof').fill(asOf)
}
async function run() {
  const resp = page.waitForResponse((r) => r.url().includes('/v1/integration/cdss/review'), { timeout: 60000 })
  await page.getByTestId('cdss-run').click()
  await resp
  await page.waitForTimeout(400)
}
const shot = (name) => page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })

// 1. 기존 제품 화면 회귀: 의사 화면 기본 영역 유지
await openDoctor()
check('01 기존 의사 화면 영역 유지(잠정 진단 입력·환자 요약·연구용 영역 공존)', await page.getByText('의사가 현재 의심하는 진단').count() === 1 && await page.getByText('환자 증상 요약').count() === 1 && await page.getByTestId('cdss-research-badge').count() === 1)
await shot('01_doctor_with_cdss')

// 2. AKI 의심
await page.getByTestId('cdss-asof').fill('2150-03-10T10:00')
await page.getByRole('button', { name: '급성 신손상', exact: true }).click()
await addLab('SCR', 1.0, 'mg/dL', '2150-03-09T04:00')
await addLab('SCR', 1.6, 'mg/dL', '2150-03-10T07:00')
await run()
const ex = await page.getByTestId('cdss-existence').first().innerText()
check('02 AKI 기준 충족(백엔드 추론)', ex.includes('진단 기준 충족'), ex)
check('03 원본 검사 근거 연결', (await page.getByTestId('cdss-source').allInnerTexts()).some((t) => t.includes('크레아티닌 1.6 mg/dL')))
check('04 현재 상태·발생 이력 분리 표시', (await page.getByTestId('cdss-aki-state').innerText()).includes('현재'))
check('05 안전성 평가 불가 표시(문제 없음 아님)', (await page.getByTestId('cdss-safety').innerText()).includes('평가 불가'))
check('06 실제 요청 전송(검사 2건·가설 1건)', calls.at(-1)?.labs?.length === 2 && calls.at(-1)?.working_diagnoses?.[0]?.label === '급성 신손상')
await shot('02_aki_review')

// 3. 새 검사 결과 → 재평가·변화
await addLab('SCR', 3.2, 'mg/dL', '2150-03-10T09:00', { avail: '2150-03-10T09:40' })
await run()
check('07 재평가 요청에 이전 요청 포함', Boolean(calls.at(-1)?.previous))
const chg = await page.getByTestId('cdss-changes').innerText()
check('08 이전 판단과의 차이 표시(실제 변화 있음)', chg.length > 10 && !chg.includes('달라진 점 없음'), chg.replace(/\n/g, ' ').slice(0, 120))
await shot('03_reassessment')

// 4. 미래 검사 차단 + 지원하지 않는 질환
await page.getByTestId('cdss-wd-input').fill('기흉')
await page.getByTestId('cdss-wd-add').click()
await addLab('SCR', 4.5, 'mg/dL', '2150-03-10T12:00')
await run()
check('09 판단 시점 이후 검사는 사용 안 함 표시', (await page.getByTestId('cdss-dropped').innerText()).includes('판단 시점 이후'))
const levels = await page.getByTestId('cdss-support-level').allInnerTexts()
check('10 지원하지 않는 질환 = 미지원 표시', levels.includes('미지원'), levels.join(','))
await shot('04_future_and_unsupported')

// 5. CKD 의심 + 잘못된 단위
await openDoctor()
await page.getByTestId('cdss-asof').fill('2150-03-10T10:00')
await page.getByRole('button', { name: '만성 신장병', exact: true }).click()
for (const [v, t] of [[1.6, '2149-11-10T08:00'], [1.7, '2150-01-09T08:00'], [1.65, '2150-03-08T08:00']]) await addLab('SCR', v, 'mg/dL', t)
await addLab('UACR', 45, 'mg/g', '2149-12-01T08:00')
await addLab('UACR', 50, 'mg/g', '2150-03-07T08:00')
await run()
check('11 CKD 만성성 기준 충족·기준별 상태', (await page.getByTestId('cdss-existence').first().innerText()).includes('만성성 기준 충족') && (await page.getByTestId('cdss-ckd-criteria').innerText()).includes('충족'))
await shot('05_ckd_review')
await openDoctor()
await page.getByTestId('cdss-asof').fill('2150-03-10T10:00')
await page.getByRole('button', { name: '급성 신손상', exact: true }).click()
await addLab('SCR', 1.0, 'mg/dL', '2150-03-09T04:00')
await addLab('SCR', 1.6, 'g/L', '2150-03-10T07:00')
await run()
check('12 잘못된 단위 값으로 기준 충족하지 않음', !(await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족'),
  await page.getByTestId('cdss-existence').first().innerText())
await shot('06_wrong_unit')

// ── BASE-09 신규 질환(관찰 입력 포함, 서버 실제 추론) ──
await freshCase()
await page.getByRole('button', { name: '급성 폐색전증', exact: true }).click()
await addObs('MM:PE', 'OBS:PE_CLINICAL_PROBABILITY', 'INTERMEDIATE', '2150-03-10T08:00')
await addObs('MM:PE', 'OBS:CTPA_RESULT', 'SEGMENTAL_OR_PROXIMAL_FILLING_DEFECT', '2150-03-10T08:30')
await addObs('MM:PE', 'MM:CC_DYSPNEA', null, '2150-03-10T07:30')
await run()
check('15 폐색전증 진단 수용 조합(ESC) — 기준 충족·관찰 근거 연결', (await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족')
  && (await page.getByTestId('cdss-supporting').innerText()).includes('CTPA'), calls.at(-1)?.observations?.length)
await shot('08_pe_accept')
await freshCase()
await page.getByRole('button', { name: '급성 폐색전증', exact: true }).click()
await addObs('MM:PE', 'OBS:PE_CLINICAL_PROBABILITY', 'LOW', '2150-03-10T08:00')
await addObs('MM:PE', 'OBS:CTPA_RESULT', 'NORMAL', '2150-03-10T08:30')
await run()
check('16 의사 가설 오류 사례 — 지침상 기각 권고(자동 배제 아님) 표시', (await page.getByTestId('cdss-existence').first().innerText()).includes('자동 배제 아님') && await page.getByTestId('cdss-rejection').count() > 0)
await shot('09_pe_rejection')
await freshCase()
await page.getByRole('button', { name: '제2형 당뇨병', exact: true }).click()
await addLab('HBA1C', 7.0, '%', '2150-02-01T08:00')
await run()
check('17 당뇨 — 이상 결과 1회는 판단 보류 + 확인 검사 안내', (await page.getByTestId('cdss-existence').first().innerText()).includes('판단 보류') && (await page.getByTestId('cdss-info-needs').innerText()).includes('확인 검사'))
await addLab('FPG', 140, 'mg/dL', '2150-02-01T08:00')
await run()
check('18 당뇨 — 새 결과 도착 후 재평가로 기준 충족·변화 표시', (await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족') && (await page.getByTestId('cdss-changes').innerText()).length > 5)
await shot('10_t2d_reassess')
await freshCase()
await page.getByRole('button', { name: 'COPD 급성 악화', exact: true }).click()
await addObs('MM:COPD_EXACERBATION', 'MM:HX_COPD_DIAGNOSED', null, '2149-06-01T00:00')
await addObs('MM:COPD_EXACERBATION', 'MM:DYSPNEA_WORSENING', null, '2150-03-10T07:00')
await addObs('MM:COPD_EXACERBATION', 'OBS:SYMPTOM_WORSENING_DAYS', 4, '2150-03-10T07:00')
await run()
const diff = await page.getByTestId('cdss-differential').innerText()
check('19 COPD 악화 — 기준 충족 + 지침 감별(폐렴·폐색전증·심부전) 이름 표시', (await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족') && diff.includes('폐렴') && diff.includes('폐색전증'), diff.replace(/\n/g, ' ').slice(0, 120))
await shot('11_ecopd')
await freshCase()
await page.getByRole('button', { name: '급성 심근경색', exact: true }).click()
await addLab('TNI', 120, 'ng/L', '2150-03-10T05:00', { ref: [0, 26], method: 'hs-cTnI' })
await addLab('TNI', 300, 'ng/L', '2150-03-10T07:00', { ref: [0, 26], method: 'hs-cTnI' })
await addObs('MM:MYOCARDIAL_INFARCTION', 'MM:ISCHAEMIC_SYMPTOMS', null, '2150-03-10T05:00')
await run()
check('20 심근경색 — 유의 변화 판정 없음 → 판단 보류 + 연속 cTn 안내', (await page.getByTestId('cdss-existence').first().innerText()).includes('판단 보류') && (await page.getByTestId('cdss-info-needs').innerText()).includes('연속 cTn'))
await addObs('MM:MYOCARDIAL_INFARCTION', 'OBS:CTN_RISE_FALL', null, '2150-03-10T07:50')
await run()
check('21 심근경색 — 상승·하강 판정 입력 후 기준 충족', (await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족'))
await shot('12_mi')
await freshCase()
await page.getByRole('button', { name: '제2형 당뇨병', exact: true }).click()
await addLab('HBA1C', 7.1, '%', '2150-02-01T08:00')
await addLab('FPG', 140, 'mg/dL', '2150-02-01T08:00', { avail: null })
await run()
check('22 결과 확인 시각 없는 검사 = 사용 안 함(채취 시각 대체 안 함)', (await page.getByTestId('cdss-dropped').innerText()).includes('채취 시각으로 대체하지 않고') && (await page.getByTestId('cdss-existence').first().innerText()).includes('판단 보류'))
await shot('13_available_missing')
const bodyText = await page.locator('body').innerText()
const FORBIDDEN = ['오진', '틀렸', '틀린 진단', '확실합니다', '최종 진단', '확정 진단', '불일치', '진단 오류', '예방합니다', '진단했습니다']
check('23 금지 문구 없음(의사 화면 전체)', FORBIDDEN.every((w) => !bodyText.includes(w)), FORBIDDEN.filter((w) => bodyText.includes(w)).join(','))
const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
check('24 가로 넘침 없음(1440px)', !overflow)
await page.setViewportSize({ width: 390, height: 900 })
check('25 휴대폰 폭 가로 넘침 없음(390px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await shot('14_narrow')
await browser.close()
writeFileSync(`${OUT}/RESULTS.json`, JSON.stringify({ base: BASE, results, passed: results.filter((r) => r.ok).length, total: results.length }, null, 1))
console.log(`${results.filter((r) => r.ok).length}/${results.length} PASS`)
process.exit(results.every((r) => r.ok) ? 0 : 1)
