// 실제 브라우저(Chromium) 시연: 의사 화면 #/doctor → MM2 붙여넣기·번호 → 서버 검사·변환 → 가설 전 잠금 → 가설 후 후보.
// 기존 medmap-web/e2e/*.e2e.mjs 와 같은 방식(Playwright 라이브러리 + 로컬 Chromium). 합성 벡터만 사용.
// 실행: node integration/tools/mm2_browser_demo.e2e.mjs http://127.0.0.1:8766 integration/demo_screens
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const BASE = process.argv[2] ?? 'http://127.0.0.1:8766'
const OUT = process.argv[3] ?? 'integration/demo_screens'
const V = JSON.parse(readFileSync(new URL('../fixtures/mm2_vectors_synthetic.json', import.meta.url)))
const NUMBER = V.number.replace(/\D/g, '')
const results = []
const check = (name, ok, detail = '') => { results.push({ name, ok: Boolean(ok), detail }); if (!ok) process.exitCode = 1 }

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const page = await browser.newPage({ viewport: { width: 1366, height: 900 } })
const consoleLines = []
const requests = []
page.on('console', (m) => consoleLines.push(m.text()))
page.on('request', (r) => requests.push({ url: r.url(), body: r.postData() ?? '' }))
const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png`, fullPage: true })
const form = () => page.getByTestId('mm2-import')

async function openMm2(text, number) {
  await form().getByTestId('mm2-text').fill(text)
  await form().getByTestId('mm2-number').fill(number)
  await form().getByRole('button', { name: '인계 열기' }).click()
}

await page.goto(`${BASE}/#/doctor`)
await form().waitFor()
check('01 load screen shows MM2 + 8-digit + JSON import', await page.getByTestId('handoff-code-import').count() === 1)
await shot('01_load_screen')

await openMm2('MM1.abcdefgh', NUMBER)
await page.getByTestId('mm2-message').waitFor()
check('02 MM1 refused as summary', (await page.getByTestId('mm2-message').textContent()).includes('MM1'))
await shot('02_mm1_refused')

await openMm2(V.cases.full_qr.sealed, '000000000000')
await page.getByTestId('mm2-message').filter({ hasText: '번호가 맞지 않거나' }).waitFor()
check('03 wrong number refused', true)
check('03 number field cleared after attempt', (await form().getByTestId('mm2-number').inputValue()) === '')
await shot('03_wrong_number')

await openMm2(V.cases.noage_qr.sealed, NUMBER)
await page.getByTestId('mm2-blocked').waitFor()
check('04 age missing blocked', (await page.getByTestId('mm2-blocked').textContent()).includes('나이'))
await shot('04_age_missing_blocked')

await form().getByTestId('mm2-text').fill(V.cases.full_qr.sealed)
await form().getByTestId('mm2-number').fill(NUMBER)
check('05 number input is masked', (await form().getByTestId('mm2-number').getAttribute('type')) === 'password')
await shot('05_mm2_filled_before_open')
await form().getByRole('button', { name: '인계 열기' }).click()
await page.getByTestId('mm2-conversion').waitFor({ timeout: 20000 })
check('06 conversion panel shown', true)
check('06 candidates locked before hypothesis', (await page.getByText('함께 확인할 질환 후보').count()) === 0)
await shot('06_opened_locked_before_hypothesis')

await page.getByRole('button', { name: '건너뛰기' }).click()
await page.getByText('함께 확인할 질환 후보').waitFor()
const counter = await page.getByTestId('doctor-next-counter').textContent()
check('07 candidates after hypothesis step', true)
check('07 counter separates real questions and imported observations', counter.includes('실제 질문 0') && counter.includes('인계된 관측'), counter)
await shot('07_candidates_after_hypothesis')

// 같은 자료 다시 열기 → 중복 알림
await page.getByRole('button', { name: '다른 상담 불러오기' }).click()
await openMm2(V.cases.full_qr.sealed, NUMBER)
await page.getByTestId('mm2-message').filter({ hasText: '이미 열었습니다' }).waitFor()
check('08 duplicate handoff notice', true)
await shot('08_duplicate_notice')

// 8자리 회귀: 같은 MM2 를 서버에서 세션으로 바꿔 제품 8자리 코드로 넘기고, 화면의 기존 '환자 번호로 불러오기'로 연다
const convRes = await page.request.post(`${BASE}/v1/integration/mm2/convert`, { data: { handoff: V.cases.full_qr.handoff } })
const session = (await convRes.json()).session
const codeRes = await page.request.post(`${BASE}/v1/handoff/codes`, { data: { session, cache: [] } })
const { code } = await codeRes.json()
await page.getByTestId('handoff-code-import').getByRole('textbox').fill(code)
await page.getByRole('button', { name: '번호로 불러오기' }).click()
await page.getByRole('button', { name: '건너뛰기' }).waitFor()
check('09 8-digit handoff still opens doctor view', true)
await shot('09_8digit_regression')

check('10 number never in console', !consoleLines.some((l) => l.includes(NUMBER)))
check('10 number never in any request URL/body', !requests.some((r) => r.url.includes(NUMBER) || r.body.includes(NUMBER)))
check('10 no ciphertext sent to server', !requests.some((r) => r.body.includes(V.cases.full_qr.sealed.slice(4, 40))))
const sessionStore = await page.evaluate(() => JSON.stringify({ ...sessionStorage, ...localStorage }))
check('10 number not in browser storage', !sessionStore.includes(NUMBER))
check('10 no console errors', !consoleLines.some((l) => /error/i.test(l)), consoleLines.filter((l) => /error/i.test(l)).join(' | '))

await browser.close()
writeFileSync(`${OUT}/RESULTS.json`, JSON.stringify({ base: BASE, results, requests: requests.filter((r) => r.url.includes('/v1/')).map((r) => r.url.replace(BASE, '')) }, null, 1))
for (const r of results) console.log(`${r.ok ? 'PASS' : 'FAIL'} ${r.name}${r.detail ? ` — ${r.detail}` : ''}`)
