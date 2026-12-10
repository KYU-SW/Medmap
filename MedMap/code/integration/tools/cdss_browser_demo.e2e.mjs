// BASE-08 연구용 기본 CDSS — 실제 Chromium 에서 사용자 입력 → 백엔드 추론 → 결과·원본 근거 확인(합성 입력만).
// 사용: node integration/tools/cdss_browser_demo.e2e.mjs http://127.0.0.1:8767 integration/demo_screens_b08
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const BASE = process.argv[2] ?? 'http://127.0.0.1:8767'
const OUT = process.argv[3] ?? 'integration/demo_screens_b08'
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
async function addLab(test, value, unit, time) {
  await page.getByTestId('cdss-lab-test').selectOption(test)
  await page.getByTestId('cdss-lab-value').fill(String(value))
  await page.getByTestId('cdss-lab-unit').fill(unit)
  await page.getByTestId('cdss-lab-time').fill(time)
  await page.getByTestId('cdss-lab-add').click()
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
await addLab('SCR', 3.2, 'mg/dL', '2150-03-10T09:30')
await run()
check('07 재평가 요청에 이전 요청 포함', Boolean(calls.at(-1)?.previous))
const chg = await page.getByTestId('cdss-changes').innerText()
check('08 이전 판단과의 차이 표시', chg.length > 10, chg.replace(/\n/g, ' ').slice(0, 120))
await shot('03_reassessment')

// 4. 미래 검사 차단 + 지원하지 않는 질환
await page.getByTestId('cdss-wd-input').fill('폐렴')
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
const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)
check('13 가로 넘침 없음(1440px)', !overflow)
await page.setViewportSize({ width: 390, height: 900 })
check('14 휴대폰 폭 가로 넘침 없음(390px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await shot('07_narrow')
await browser.close()
writeFileSync(`${OUT}/RESULTS.json`, JSON.stringify({ base: BASE, results, passed: results.filter((r) => r.ok).length, total: results.length }, null, 1))
console.log(`${results.filter((r) => r.ok).length}/${results.length} PASS`)
process.exit(results.every((r) => r.ok) ? 0 : 1)
