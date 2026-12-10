// BASE-11 복합질환 검토 화면 시연(cdss_browser_demo_b09 의 도구 함수 재사용). BASE-09 원문 설명:\n// BASE-09 범용 CDSS — 실제 Chromium 에서 사용자 입력 → 백엔드(service_b09) 추론 → 결과·원본 근거 확인(합성 입력만).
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
// BASE-11 복합질환 검토 화면(합성 입력, 서버 실제 추론). [실행 후 정정] C1 확인 문자열 — 화면 이름이 '만성 폐쇄성 폐질환(COPD)' 이라 정규식으로(1차 실패 기록 demo_screens_b11_try1_C1fail)
await freshCase()
await page.getByRole('button', { name: 'COPD 급성 악화', exact: true }).click()
await page.getByTestId('cdss-known-input').fill('COPD')
await page.getByTestId('cdss-known-add').click()
await addObs('MM:PE', 'MM:CC_DYSPNEA', null, '2150-03-10T07:30')
await addObs('MM:PE', 'MM:HX_VTE', null, '2150-03-10T07:40')
await run()
const c1 = await page.getByTestId('cdss-combo').innerText()
check('C1 기존 질환·잠정 진단 구분 표시', /기존 질환: [^\n]*COPD[^\n]*기저 상태/.test(c1) && (await page.getByTestId('cdss-combo-wd').innerText()).includes('근거로 쓰지 않음'))
check('C2 공유 소견 + 공존 관계 → 폐색전증 "가려질 수 있음" 후보', (await page.getByTestId('cdss-combo-candidates').innerText()).includes('기존 질환에 가려질 수 있음'), c1.slice(0, 160).replace(/\n/g, ' '))
check('C3 소견 설명 관계(설명 가능·공유) 표시', (await page.getByTestId('cdss-combo-findings').innerText()).includes('기존 질환으로 설명 가능'))
check('C4 가설 비교(H0·H2) 표시', (await page.getByTestId('cdss-combo-hypotheses').innerText()).includes('공존'))
check('C5 가설 구별 정보 표시(의료 행위 지시 아님)', (await page.getByTestId('cdss-combo-info').innerText()).length > 0)
await shot('C1_copd_pe_masked')
await addObs('MM:PE', 'MM:CC_HEMOPTYSIS', null, '2150-03-10T08:10')
await run()
const cand2 = await page.getByTestId('cdss-combo-candidates').innerText()
check('C6 구별 소견(객혈) 입력 후 재평가 → 구별 근거 단계·판단 변화 표시', cand2.includes('기존 질환으로 설명되지 않는 구별 근거') && (await page.getByTestId('cdss-combo-changes').innerText()).includes('→'), cand2.slice(0, 160).replace(/\n/g, ' '))
await shot('C2_reeval_hemoptysis')
const bodyText = await page.locator('body').innerText()
const FORBIDDEN = ['오진', '틀렸', '틀린 진단', '확실합니다', '최종 진단', '확정 진단', '불일치', '진단 오류', '예방합니다', '진단했습니다']
check('C7 금지 문구 없음', !FORBIDDEN.some((w) => bodyText.includes(w)))
check('C8 가로 넘침 없음(1440px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await page.setViewportSize({ width: 390, height: 900 })
check('C9 휴대폰 폭 가로 넘침 없음(390px)', !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)))
await shot('C3_mobile')
writeFileSync(`${OUT}/results_combo_b11.json`, JSON.stringify(results, null, 1))
console.log(`${results.filter((r) => r.ok).length}/${results.length} PASS`)
await browser.close()
process.exit(results.every((r) => r.ok) ? 0 : 1)
