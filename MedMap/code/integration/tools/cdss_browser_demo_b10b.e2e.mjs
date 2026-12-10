// BASE-10B 의심 질환 검토 화면 시연(cdss_browser_demo_b09 의 도구 함수 재사용). BASE-09 원문 설명:\n// BASE-09 범용 CDSS — 실제 Chromium 에서 사용자 입력 → 백엔드(service_b09) 추론 → 결과·원본 근거 확인(합성 입력만).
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
// BASE-10B 의심 질환 검토 화면(합성 입력, 서버 실제 추론)
await freshCase()
await page.getByRole('button', { name: '급성 폐색전증', exact: true }).click()
await addObs('MM:PE', 'MM:CC_DYSPNEA', null, '2150-03-10T07:30')
await run()
const s1 = await page.getByTestId('cdss-suspicion-state').first().innerText()
check('S1 호흡곤란 단독 — 의심 검토 = 구별 정보 부족(경고 아님)', s1.includes('구별에 필요한 정보 부족') && (await page.getByTestId('cdss-suspicion-summary').innerText()).includes('근거 있는 의심 질환 없음'), s1)
check('S2 잠정 진단·기준 평가·의심 검토 구분 표시', (await page.getByTestId('cdss-working-dx').first().innerText()).includes('잠정 진단') && (await page.getByTestId('cdss-existence').first().innerText()).includes('기준 평가'))
check('S3 추가 질문 표시(위험인자)', (await page.getByTestId('cdss-suspicion-actions').first().innerText()).includes('추가 질문'))
await shot('S1_dyspnea_only')
await addObs('MM:PE', 'MM:HX_VTE', null, '2150-03-10T07:40')
await run()
const s2 = await page.getByTestId('cdss-suspicion-state').first().innerText()
check('S4 위험인자 추가 후 재평가 — 근거 있음·후보 표시·판단 변화', s2.includes('근거 있음') && (await page.getByTestId('cdss-suspicion-summary').innerText()).includes('폐색전증') &&
  (await page.getByTestId('cdss-suspicion-changes').innerText()).includes('구별에 필요한 정보 부족 → 추가 검토를 뒷받침하는 근거 있음'), s2)
check('S5 의심 상태가 기준 충족으로 바뀌지 않음', !(await page.getByTestId('cdss-existence').first().innerText()).includes('진단 기준 충족'))
await shot('S2_dyspnea_vte_reeval')
const bodyText = await page.locator('body').innerText()
const FORBIDDEN = ['오진', '틀렸', '틀린 진단', '확실합니다', '최종 진단', '확정 진단', '불일치', '진단 오류', '예방합니다', '진단했습니다']
check('S6 금지 문구 없음', !FORBIDDEN.some((w) => bodyText.includes(w)))
check('S7 가로 넘침 없음(1440px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await page.setViewportSize({ width: 390, height: 900 })
check('S8 휴대폰 폭 가로 넘침 없음(390px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await shot('S3_mobile')
writeFileSync(`${OUT}/results.json`, JSON.stringify(results, null, 1))
console.log(`${results.filter((r) => r.ok).length}/${results.length} PASS`)
await browser.close()
process.exit(results.every((r) => r.ok) ? 0 : 1)
