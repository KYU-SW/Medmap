// 실시간 진료 지원 시연(#/consult) 실제 브라우저 확인 — 합성 환자·시연 대본, MedMap 검토는 서버 연구 엔진 실제 호출.
// 실행: 서버(MEDMAP_RESEARCH_CDSS=1, MEDMAP_SERVE_WEB_DIST=medmap-web/dist) 띄운 뒤
//   node integration/tools/consult_demo.e2e.mjs http://127.0.0.1:8767 integration/demo_screens_consult
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const BASE = process.argv[2] ?? 'http://127.0.0.1:8767'
const OUT = process.argv[3] ?? 'integration/demo_screens_consult'
mkdirSync(OUT, { recursive: true })
const results = []
const check = (name, ok, detail = '') => { results.push({ name, ok: Boolean(ok), detail: String(detail).slice(0, 300) }); if (!ok) process.exitCode = 1 }

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await ctx.newPage()
const errors = []
const engineCalls = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errors.push(m.text()) })
page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('/favicon.ico')) errors.push(`HTTP ${r.status()} ${r.url()}`) }) // favicon 404 = 기존 앱에 아이콘 없음(이번 변경과 무관)
page.on('response', async (r) => { if (r.url().includes('/v1/integration/cdss/review')) engineCalls.push(r.status()) })
const shot = (n, full = false) => page.screenshot({ path: `${OUT}/${n}.png`, fullPage: full })
const tierOf = async (label) => page.locator('.cs-cand', { hasText: label }).first().locator('.cs-step').getAttribute('data-tier').catch(() => null)
const cand = (tier, label) => page.locator(`.cs-cand:has(.cs-step[data-tier="${tier}"])`, { hasText: label })
const verdict = (label) => page.locator('.cs-verdicts tbody tr', { hasText: label })

// 1·2. 환자 선택 → 기본 정보
await page.goto(`${BASE}/#/consult`)
await page.getByRole('heading', { name: '오늘 진료 대기' }).waitFor()
await shot('01_patient_select')
check('합성 환자 표시', await page.getByText('합성 환자', { exact: true }).count())
await page.locator('tr', { hasText: '김○○' }).getByRole('button', { name: '열기' }).click()
await page.getByRole('heading', { name: '증상 경과' }).waitFor()
check('증상 경과: 날짜별 기록 표시(10일, 증상 6행)', (await page.locator('.cs-course__grid thead th').count()) === 11 && (await page.locator('.cs-course__grid tbody tr').count()) === 6)
await page.locator('.cs-mark[data-change="심해짐"]').first().click()
check('기록 누르면 환자 원문 표시', (await page.locator('.cs-course__said').innerText()).includes('저녁에 더 아파요'))
check('기존 질환 COPD 표시', await page.getByText('2018-03-02 진단').count())
await shot('02_patient_chart')
await page.getByRole('button', { name: '진료 시작' }).click()

// 사전 입력만으로 첫 엔진 검토
await page.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
check('사전 입력 기준 첫 검토 — 폐색전증 후보(가려질 수 있음)', (await tierOf('폐색전증')) === 'T3', await tierOf('폐색전증'))
await shot('03_consult_start')

// 3. 다음 발화 단위 진행(부분 인식 → 확정)
await page.getByRole('button', { name: '다음 발화' }).click()
await page.locator('.cs-log__row:not(.cs-log__row--partial)[data-speaker]').first().waitFor()
await page.locator('.cs-log__row:not(.cs-log__row--partial)[data-speaker="doctor"]').first().waitFor()
await page.getByRole('button', { name: '다음 발화' }).waitFor({ state: 'visible' })
await page.waitForFunction(() => !document.querySelector('.cs-run > div:nth-child(2) button:nth-child(3)').disabled)
await page.getByRole('button', { name: '다음 발화' }).click()
await page.locator('.cs-log__row:not(.cs-log__row--partial)[data-speaker="patient"]').first().waitFor()
const chips = await page.locator('.cs-log__row:not(.cs-log__row--partial)[data-speaker="patient"] .cs-x-item').allInnerTexts()
check('환자 발화 추출: 호흡곤란 평소부터 · 흉통 사흘 전부터', chips.some((t) => t.includes('호흡곤란') && t.includes('평소부터')) && chips.some((t) => t.includes('흉통') && t.includes('사흘 전부터')), chips.join(' | '))

// 나머지 자동 진행
await page.getByRole('button', { name: '자동 진행' }).click()
// 화자 미확정 발화
await page.locator('.cs-log__row[data-speaker="unknown"]').first().waitFor({ timeout: 30000 })
check('화자 미확정 발화는 판단 미사용 표시', await page.locator('.cs-log__row[data-speaker="unknown"]', { hasText: '판단에 쓰지 않음' }).count())
// 의사 판단(추정)
await verdict('COPD 급성 악화').waitFor({ timeout: 30000 })
check('의사 판단 COPD 급성 악화 = 추정', (await verdict('COPD 급성 악화').locator('.cs-cert span[data-now="true"]').innerText()) === '추정')
await page.locator('.cs-next li[data-suggested="true"]').waitFor({ timeout: 30000 })
await page.waitForTimeout(800)
await shot('04_doctor_judgment_and_question')
check('추천 질문: 이전 혈전 병력', await page.locator('.cs-next li[data-suggested="true"]', { hasText: '혈전' }).count())
check('판단 검토: 설명 안 되는 소견 흉통', await verdict('COPD 급성 악화').getByText('흉통').count())

// 환자 답변 → 폐색전증 T2
await cand('T2', '폐색전증').waitFor({ timeout: 40000 })
check('혈전 병력 답변 후 폐색전증 = 설명 안 되는 근거(T2)', true)
await page.locator('.cs-test__name', { hasText: '가슴 CT 혈관조영' }).waitFor({ timeout: 30000 })
await page.waitForTimeout(600)
await shot('05_review_T2_and_tests')
check('의사 검사 카드: 부작용·가르는 병의 평소 증상', (await page.locator('.cs-test__facts dt', { hasText: '부작용' }).count()) >= 2 && (await page.locator('.cs-test__facts dt', { hasText: '평소 증상' }).count()) >= 1)
const minFont = await page.evaluate(() => { let m = 99; for (const el of document.querySelectorAll('.cs-sheet *')) { if (!el.childNodes.length || ![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue; const r = el.getBoundingClientRect(); if (!r.width) continue; m = Math.min(m, parseFloat(getComputedStyle(el).fontSize)) } return m })
check('진료 화면 글자 13px 이상', minFont >= 13, `min=${minFont}`)
const gridRow = (label) => page.locator('.cs-grid tbody tr', { has: page.locator('th', { hasText: label }) })
check('소견 지도: 흉통 = COPD 로 설명 안 됨 + 폐색전증 구별, 호흡곤란 = COPD 설명 + 공유', (await gridRow('흉통').locator('td[data-rel="unexplained"]').count()) && (await gridRow('흉통').locator('td[data-rel="distinguishing"]').count()) && (await gridRow('호흡곤란').locator('td[data-rel="explained"]').count()) && (await gridRow('호흡곤란').locator('td[data-rel="shared"]').count()))
check('오늘 진료 대화가 증상 경과에 실시간 표시', (await page.locator('.cs-col .cs-mark[data-live]').count()) >= 2)
check('작은 글씨 근거 원문·영문 인용 없음', !(await page.locator('.cs-sheet').innerText()).match(/B09-|ESC19|“In patients|recommended/))
check('엔진 코드(MM:) 화면 노출 없음', !(await page.locator('.cs-sheet').innerText()).includes('MM:'))

// 환자 창(같은 PC 다른 창) — 공유 메시지 수신
const pt = await ctx.newPage()
await pt.setViewportSize({ width: 720, height: 900 })
await pt.goto(`${BASE}/#/share`)
await pt.locator('#cs-share-title').waitFor({ timeout: 40000 })
check('환자 창: 검사 설명·구별 질환 표시', (await pt.getByText('이 검사로 구별하려는 병').count()) && (await pt.locator('.cs-share__disease', { hasText: '폐색전증' }).count()))
check('환자 창: 부작용·미리 알릴 것 표시', (await pt.getByRole('heading', { name: '부작용' }).count()) && (await pt.getByText('조영제나 요오드 알레르기').count()))
check('환자 창: 확률·확정 진단 표현 없음', !(await pt.locator('body').innerText()).match(/%|확진|확정 진단/))
await pt.screenshot({ path: `${OUT}/06_patient_share_window.png`, fullPage: true })
await pt.getByRole('button', { name: '설명을 더 듣고 싶어요' }).click()
await page.locator('.cs-events', { hasText: '환자: 더 설명 듣고 싶음' }).waitFor({ timeout: 10000 })
check('환자 창 결정이 의사 화면에 전달', true)

// 결과 → 폐색전증 T1, 의사 확정 발화
await cand('T1', '폐색전증').waitFor({ timeout: 60000 })
check('CTPA 결과 반영 후 폐색전증 = 진단 기준 충족(T1)', true)
await page.locator('.cs-ended').waitFor({ timeout: 60000 })
check('의사 확정 발화 = 확정', (await verdict('폐색전증').locator('.cs-cert span[data-now="true"]').innerText()) === '확정')
await page.waitForTimeout(800)
await shot('07_reevaluated_T1')
await shot('07b_reevaluated_T1_full', true)

// 요약
await page.locator('.cs-ended').getByRole('button', { name: '요약 보기' }).click()
await page.getByRole('heading', { name: /진료 정리/ }).waitFor()
check('요약: 판단 변화 기록', (await page.locator('section', { hasText: 'MedMap 검토가 바뀐 과정' }).locator('.cs-lines li').count()) >= 3)
check('의사 정리: 확정된 병 주의 사항 넣기 선택(기본 선택)', await page.getByLabel(/폐색전증 주의 사항/).isChecked())
await page.getByLabel('앞으로 할 일').fill('혈전을 녹이는 약을 시작합니다. 1주 뒤 다시 오세요.')
await page.getByRole('button', { name: '환자 화면으로 보내기' }).click()
await pt.locator('#cs-visit-title').waitFor({ timeout: 10000 })
const ptText = await pt.locator('body').innerText()
check('환자 창: 진료 결과 요약(증상·의사 설명·쉬운 검사 결과·앞으로 할 일)', ptText.includes('오늘 진료 요약') && ptText.includes('폐 혈관에서 혈전이 보였습니다') && ptText.includes('1주 뒤 다시 오세요') && ptText.includes('가슴 통증'), ptText.slice(0, 200))
check('환자 요약: 확정된 폐색전증 주의 사항·바로 연락할 때 포함', ptText.includes('집에서 지킬 것') && ptText.includes('바로 병원에 연락하세요') && ptText.includes('기침할 때 피가 나와요'))
check('환자 요약: 확률·MedMap 판정 노출 없음', !ptText.match(/%|진단 기준 충족|기존 병으로 설명 안 됨/))
await pt.screenshot({ path: `${OUT}/08b_patient_visit_summary.png`, fullPage: true })
await shot('08_summary', true)

// 반응형(같은 화면 다른 폭)
await page.getByRole('button', { name: '진료 화면으로' }).click()
for (const [w, h] of [[1280, 800], [768, 1024], [375, 812]]) {
  await page.setViewportSize({ width: w, height: h })
  await page.waitForTimeout(300)
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check(`가로 넘침 없음 ${w}px`, over <= 1, `overflow=${over}`)
  await shot(`09_consult_${w}`)
}

check('화면 문자열에 긴 대시(—) 없음', !(await page.locator('body').innerText()).match(/[—–]/))
check('엔진 호출 모두 200', engineCalls.length >= 4 && engineCalls.every((s) => s === 200), engineCalls.join(','))
check('브라우저 오류 없음', !errors.length, errors.join(' | '))
writeFileSync(`${OUT}/results.json`, JSON.stringify({ base: BASE, results, engineCalls }, null, 1))
for (const r of results) console.log(r.ok ? 'PASS' : 'FAIL', r.name, r.ok ? '' : r.detail)
console.log(`${results.filter((r) => r.ok).length}/${results.length}`)
await browser.close()
