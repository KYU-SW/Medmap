// V9 판: consult_visits.e2e.mjs 와 같고, 대본에 없는 질문 단계만 V9 방식(진료 대화 표시·답 인식·못 알아들을 때만 버튼)으로 바꾸고 확인 2개 추가.
// 진료 흐름 실제 브라우저 확인(76회차 2차, 방문 4종). 합성 환자·시연 대본, MedMap 검토 = 서버 연구 엔진 실제 호출, 방문 기록 = 서버 시연 파일 저장소.
// 빈 저장소에서 시작해야 함(MEDMAP_VISIT_STORE 를 새 폴더로). 방문 흐름:
//   A 초진(검사 의뢰 후 귀가): 질문 카드·질문 선택 진행·답 버튼·판단 버튼(검사 없이 확정)·미리보기에서 환자 앱으로 보내기·결과 대기로 종료·저장
//   B 검사 결과 확인 방문(다음 날): 지난 방문 의뢰 검사 이어 받기·결과 도착·말로 확정·저장
//   C 경과 재진(1주 뒤): 지난 방문 비교·지난 결과로 엔진 판단·수정본 새 판
//   D 초진(당일 검사·결과): 같은 날 결과까지
// 실행: node integration/tools/consult_visits.e2e.mjs http://127.0.0.1:8768 integration/demo_screens_consult_v3
// (1차 배치용 consult_flow.e2e.mjs 는 질문·판단 영역 선택자가 바뀌어 기록으로만 남김)
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const BASE = process.argv[2] ?? 'http://127.0.0.1:8768'
const OUT = process.argv[3] ?? 'integration/demo_screens_consult_v3'
mkdirSync(OUT, { recursive: true })
const results = []
const check = (scn, name, ok, detail = '') => { results.push({ scn, name, ok: Boolean(ok), detail: String(detail).slice(0, 300) }); if (!ok) process.exitCode = 1 }

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await ctx.newPage()
const errors = []
const engineCalls = []
const saves = []
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errors.push(m.text()) })
page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('/favicon.ico')) errors.push(`HTTP ${r.status()} ${r.url()}`) })
page.on('response', async (r) => {
  if (r.url().includes('/v1/integration/cdss/review')) engineCalls.push(r.status())
  if (r.url().includes('/records') && r.request().method() === 'POST') saves.push(await r.json().catch(() => ({})))
})
const shot = (n, full = false) => page.screenshot({ path: `${OUT}/${n}.png`, fullPage: full })
const row = (label) => page.locator('.dx-row', { has: page.locator('h4', { hasText: label }) })
const msgs = (who) => page.locator(`.ms-list .ms-row:not(.ms-row--partial)[data-speaker="${who}"]`)
const mmTop = () => page.$eval('.ws-col--mm', (el) => { el.scrollTop = 0 })
const stepOnce = async () => {
  await page.waitForFunction(() => [...document.querySelectorAll('.cs-run__ctl button')].find((b) => b.textContent === '다음 발화' && !b.disabled), null, { timeout: 20000 })
  await page.getByRole('button', { name: '다음 발화' }).click()
  await page.waitForTimeout(1200)
}
const openPatient = async () => {
  await page.getByRole('button', { name: '진료 대기 목록' }).click()
  await page.locator('tr', { hasText: '김○○' }).getByRole('button', { name: '열기' }).click()
  await page.getByRole('heading', { name: 'MedMap 방문 기록' }).waitFor()
  await page.waitForTimeout(800)
}
const closeAndSend = async (fill) => {
  await page.locator('.cs-ended').getByRole('button', { name: '진료 마무리' }).click()
  await page.getByRole('heading', { name: /진료 마무리/ }).waitFor()
  await fill()
  await page.getByText('미리보기 내용을 확인했습니다').click()
  await page.getByRole('button', { name: '승인하고 환자 앱으로 보내기' }).click()
  await page.locator('.cl-saved').waitFor()
}
const pt = await ctx.newPage()
await pt.setViewportSize({ width: 430, height: 900 })

// ===== A. 초진(검사 의뢰 후 귀가) =====
await page.goto(`${BASE}/#/consult`)
await page.getByRole('heading', { name: '오늘 진료 대기' }).waitFor()
await page.locator('tr', { hasText: '김○○' }).getByRole('button', { name: '열기' }).click()
await page.getByText('MedMap 에 저장된 방문 기록이 없습니다').waitFor({ timeout: 10000 })
check('A', '기록 없을 때 결과 확인 방문·경과 재진 시작 불가', (await page.getByRole('button', { name: /검사 결과 확인 방문/ }).isDisabled()) && (await page.getByRole('button', { name: /경과 재진/ }).isDisabled()))
await page.getByRole('button', { name: '초진(검사 의뢰 후 귀가)' }).click()
await page.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
const band = await page.locator('.pb').innerText()
check('A', '상단 환자 띠·활력징후', ['COPD', '흡연', '티오트로피', '초진 1회차', '진료 중'].every((x) => band.includes(x)) && (await page.locator('.vt li').count()) === 5, band)
for (let i = 0; i < 8; i += 1) await stepOnce()
await row('COPD 급성 악화').waitFor({ timeout: 20000 })
check('A', '말로 한 판단 자동 기록: COPD 급성 악화 = 추정', (await row('COPD 급성 악화').locator('.dx-cell--doc .dx-v').innerText()).startsWith('추정'))
await page.locator('.dq-q').waitFor()
await mmTop()
const dq = await page.locator('.dq').innerText()
check('A', '지금 물어볼 질문 크게 + 근거(지금 단계·예/아니요 변화·의심 근거)', (await page.locator('.dq-q').evaluate((el) => parseFloat(getComputedStyle(el).fontSize))) >= 22 && dq.includes("'예'라면") && dq.includes('의심 근거'), dq.slice(0, 200))
await shot('A1_question_card')
const fxTop = (await page.locator('.dq-q').innerText().catch(() => '')).includes('골절')
const fxBtn = fxTop ? page.locator('.dq-act').getByRole('button', { name: '이 질문 하기' }) : page.locator('.dq-list li', { hasText: '골절' }).getByRole('button', { name: '이 질문 하기' })
if (await fxBtn.count()) {
  await fxBtn.click()
  // V9: 고른 질문이 진료 대화에 의사 말로 들어감 → 환자 답(들은 말)을 넣으면 예·아니요를 자동 인식 → 목록에서 내림. 버튼은 못 알아들었을 때만.
  await page.locator('.ms-list .ms-row[data-speaker="doctor"]', { hasText: '다리를 다치거나 골절' }).waitFor({ timeout: 10000 })
  const box = fxTop ? page.locator('.dq-act') : page.locator('.dq-list li', { hasText: '골절' })
  check('A', 'V9 질문 고르면 진료 대화에 의사 질문이 뜨고, 답을 듣기 전에는 예·아니요 버튼 없음', (await box.locator('.dq-answer').count()) === 0)
  await box.getByLabel('환자 답(들은 말)').fill('음… 그게…')
  await box.getByRole('button', { name: '환자 답 넣기' }).click()
  await box.locator('.dq-miss').waitFor({ timeout: 10000 })
  check('A', 'V9 모호한 답 → "답을 알아듣지 못했어요" + 그때만 직접 고르기 버튼', (await box.locator('.dq-answer').count()) === 1)
  await shot('V9_A_unheard_answer')
  // 못 알아들었을 때 의사가 다시 물어 분명한 답을 들은 상황: 같은 질문을 버튼 대신 다시 들은 말로 넣어도 인식된다(여기서는 버튼으로 마무리 — 기존 경로 유지)
  await box.getByLabel('환자 답 기록').getByRole('button', { name: '아니요' }).click()
  await page.waitForTimeout(2500)
  check('A', '대본에 없는 질문 → 의사 답 버튼 기록 → 목록에서 내림', !(await page.locator('.dq').innerText()).includes('골절'))
} else check('A', '대본에 없는 질문 → 의사 답 버튼 기록 → 목록에서 내림', false, '골절 질문 없음')
const nBefore = await msgs('patient').count()
const vteTop = page.locator('.dq > .dq-act').filter({ has: page.locator('xpath=..', { hasText: '혈전' }) })
const vteBtn = (await page.locator('.dq-q').innerText()).includes('혈전') ? page.locator('.dq-act').getByRole('button', { name: '이 질문 하기' }) : page.locator('.dq-list li', { hasText: '혈전' }).getByRole('button', { name: '이 질문 하기' })
void vteTop
await vteBtn.click()
await page.waitForFunction((n) => document.querySelectorAll('.ms-list .ms-row:not(.ms-row--partial)[data-speaker="patient"]').length > n, nBefore, { timeout: 15000 })
await page.waitForTimeout(1500)
check('A', 'V9 질문 다음 환자 말("작년에 다리에 혈전…")을 답으로 인식 → 버튼 없이 질문 목록에서 내림', !(await page.locator('.dq').innerText()).includes('다리나 폐에 혈전') && (await page.locator('.dq-answer').count()) === 0)
check('A', '질문 선택 → 그 문답 바로 진행(환자 답 기록)', (await msgs('patient').last().innerText()).includes('혈전'))
await page.locator('.dx-row[data-tier="T2"]', { has: page.locator('h4', { hasText: '폐색전증' }) }).waitFor({ timeout: 30000 })
check('A', '답 반영 → 폐색전증 MedMap = 기존 병으로 설명 안 됨(T2)', true)
await page.waitForTimeout(1500)
await row('COPD 급성 악화').getByRole('button', { name: '확정' }).click()
await page.waitForTimeout(500)
check('A', '판단 버튼 확정(검사 결과 없이 확정 표시)', (await row('COPD 급성 악화').locator('.dx-notest').count()) === 1 && (await row('COPD 급성 악화').getAttribute('data-cert')) === 'CONFIRMED')
await mmTop()
await shot('A2_judge_buttons')
await row('COPD 급성 악화').getByRole('button', { name: '의심' }).click()
await page.waitForTimeout(400)
check('A', '판단 버튼 변경 = 마지막 선택 기준', (await row('COPD 급성 악화').getAttribute('data-cert')) === 'SUSPECT')
await page.locator('.cs-test__name', { hasText: '가슴 CT 혈관조영' }).waitFor({ timeout: 30000 })
await page.locator('li', { has: page.locator('.cs-test__name', { hasText: '가슴 CT 혈관조영' }) }).getByRole('button', { name: '환자 화면 미리보기' }).click()
const dlg = page.getByRole('dialog', { name: '환자 화면 미리보기' })
await dlg.waitFor()
const dlgText = await dlg.innerText()
check('A', '미리보기 = 환자 MedMap 틀, 쉬운 말, 확률·엔진 판정 없음', dlgText.includes('내 MedMap') && dlgText.includes('이 검사로 구별하려는 병') && !dlgText.match(/%|T1|T2|진단 기준 충족|CTPA/))
await page.screenshot({ path: `${OUT}/A3_preview.png` })
await pt.goto(`${BASE}/#/share`)
await pt.waitForTimeout(800)
await dlg.getByRole('button', { name: '환자 앱으로 보내기' }).click()
await pt.locator('.pm-live #cs-share-title').waitFor({ timeout: 10000 })
check('A', '미리보기에서 환자 앱으로 보내기 → 환자 앱에 검사 설명 도착', true)
await pt.getByRole('button', { name: '검사 받겠습니다' }).click()
await page.locator('.cs-test__status', { hasText: '환자 동의' }).waitFor({ timeout: 10000 })
check('A', '환자 앱에서 고른 결정이 의사 화면에 도착', true)
await page.getByRole('button', { name: '자동 진행' }).click()
await page.locator('.cs-ended').waitFor({ timeout: 90000 })
await page.waitForTimeout(1500)
check('A', '결과 대기로 진료 종료(상태 표: 결과 대기)', (await page.locator('.tt').first().innerText()).includes('결과 대기'))
const minFont = await page.evaluate(() => { let m = 99; for (const el of document.querySelectorAll('.ws *')) { if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue; const r = el.getBoundingClientRect(); if (!r.width) continue; m = Math.min(m, parseFloat(getComputedStyle(el).fontSize)) } return m })
check('A', '의사 화면 글자 13px 이상', minFont >= 13, `min=${minFont}`)
check('A', '엔진 코드(MM:)·영문 근거 노출 없음', !(await page.locator('.ws').innerText()).match(/MM:|B09-|ESC19|recommended/))
await shot('A4_end_pending')
await closeAndSend(async () => {
  await page.getByLabel('다음 진료 날짜').fill('2026-12-07')
  await page.getByLabel('다음 진료 목적').fill('CT 결과 듣기')
})
const recA = await page.locator('.cl-phone').innerText()
check('A', '환자 기록: 결과 대기·확인 중 구분, 의사용 점수 없음', recA.includes('결과를 기다리고 있습니다') && recA.includes('아직 확인 중인 것') && !recA.match(/Wells|Geneva|%/))
check('A', '저장: 공개·내부 각 1판', saves.length === 2 && saves.every((s) => s.status === 'SAVED' && s.version === 1), JSON.stringify(saves))

// ===== B. 검사 결과 확인 방문(다음 날) =====
await openPatient()
check('B', '결과 대기 기록이 있으면 결과 확인 방문 시작 가능', await page.getByRole('button', { name: /검사 결과 확인 방문/ }).isEnabled())
await page.getByRole('button', { name: /검사 결과 확인 방문/ }).click()
await page.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
check('B', '결과 확인 2회차·상태 검사 결과 대기', (await page.locator('.pb').innerText()).includes('결과 확인 2회차') && (await page.locator('.pb-status').innerText()) === '검사 결과 대기')
check('B', '지난 방문 의뢰 검사 이어 받음', (await page.locator('.cs-test__status', { hasText: '지난 방문 의뢰' }).count()) === 1)
check('B', '지난 방문 판단 이어 보기', (await row('폐색전증').locator('.dx-src').innerText()).includes('지난 방문'))
await page.getByRole('button', { name: '자동 진행' }).click()
await page.locator('.cs-ended').waitFor({ timeout: 60000 })
await page.waitForTimeout(2500)
check('B', '말로 설명하며 확정(“폐색전증입니다”) → 의사 판단 확정, 검사 근거 있음', (await row('폐색전증').getAttribute('data-cert')) === 'CONFIRMED' && (await row('폐색전증').locator('.dx-notest').count()) === 0)
await row('폐색전증').getByRole('button', { name: '맞음(확인)' }).click() // V7: 말에서 뽑은 확정은 의사 확인 뒤에 환자 기록에 들어감
check('B', '결과 도착 → MedMap 폐색전증 진단 기준 충족(T1)', (await row('폐색전증').getAttribute('data-tier')) === 'T1', await row('폐색전증').getAttribute('data-tier'))
check('B', '지난 방문과 비교 표시', (await page.locator('.pc').count()) === 1)
await mmTop()
await shot('B1_result_visit')
await closeAndSend(async () => {
  await page.getByLabel('치료 안내').fill('폐 혈관의 혈전을 치료하는 약을 오늘부터 시작합니다.')
  await page.getByLabel('드실 약').fill('피를 묽게 하는 약, 하루 2번')
  await page.getByLabel('다음 진료 날짜').fill('2026-12-13')
})
const recB = await page.locator('.cl-phone').innerText()
check('B', '환자 기록: 오늘 확인된 것 폐색전증·CT 결과 쉬운 말', recB.includes('오늘 확인된 것') && recB.includes('폐 혈관에서 혈전이 보였습니다'))

// ===== C. 경과 재진(1주 뒤) =====
await openPatient()
check('C', '방문 기록 2건(서버)', (await page.locator('.cs-table--tight tbody tr').count()) === 2)
await page.getByRole('button', { name: /경과 재진/ }).click()
await page.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
check('C', '재진 3회차·기존 질환에 폐색전증', (await page.locator('.pb').innerText()).includes('재진 3회차') && (await page.locator('.pb').innerText()).includes('폐색전증'))
await page.getByRole('button', { name: '자동 진행' }).click()
await page.locator('.cs-ended').waitFor({ timeout: 60000 })
await page.waitForTimeout(2000)
check('C', '지난 방문 ↔ 오늘: 가슴 통증 좋아짐', (await page.locator('.pc').innerText()).includes('좋아짐'))
check('C', '지난 CT 결과가 이전 검사로 이어지고 폐색전증은 기존 질환으로 표시(V7: 과거 진단 발화는 판단 아님)', (await page.locator('.tt--prior').innerText()).includes('혈전 보임') && (await page.locator('.kc').innerText()).includes('폐색전증'))
await mmTop()
await shot('C1_revisit')
await closeAndSend(async () => {
  await page.getByLabel('치료 안내').fill('혈전 치료 약은 지금처럼 계속 드세요.')
  await page.getByLabel('다음 진료 날짜').fill('2027-01-10')
})
await page.getByLabel('다음 진료 목적').fill('약을 계속 먹을지 정하기')
await page.getByText('미리보기 내용을 확인했습니다').click()
await page.getByRole('button', { name: '수정본 승인하고 다시 보내기' }).click()
await page.locator('.cl-saved', { hasText: '2판' }).waitFor()
check('C', '수정본 = 새 판(이전 판 보존)', saves.filter((s) => s.record_kind === 'PATIENT').map((s) => s.version).join(',') === '1,1,1,2', JSON.stringify(saves.map((s) => [s.record_kind, s.version])))
await pt.reload()
await pt.locator('.pm-item').nth(2).waitFor({ timeout: 10000 })
const heads = await pt.locator('.pm-item > summary').allInnerTexts()
check('C', '환자 앱: 방문 3건 최신순(재진·검사 결과·첫 진료)', heads.length === 3 && heads[0].includes('12월 13일') && heads[1].includes('12월 7일') && heads[2].includes('12월 6일'), heads.join(' | '))
check('C', '환자 앱: 의사 내부 정보 노출 없음', !(await pt.locator('.pm').innerText()).match(/T1|T2|진단 기준|화면에서 선택|기록에 연결/))
await pt.screenshot({ path: `${OUT}/C2_patient_app_3.png` })

// ===== D. 초진(당일 검사·결과) =====
await openPatient()
await page.getByRole('button', { name: '초진(당일 검사·결과)' }).click()
await page.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
await page.getByRole('button', { name: '자동 진행' }).click()
await page.locator('.cs-ended').waitFor({ timeout: 120000 })
await page.waitForTimeout(2500)
check('D', '당일 결과 → 폐색전증 T1·의사 확정', (await row('폐색전증').getAttribute('data-tier')) === 'T1' && (await row('폐색전증').getAttribute('data-cert')) === 'CONFIRMED')

for (const [w, h] of [[1280, 800], [768, 1024], [375, 812]]) {
  await page.setViewportSize({ width: w, height: h })
  await page.waitForTimeout(300)
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check('화면', `가로 넘침 없음 ${w}px`, over <= 1, `overflow=${over}`)
  await shot(`R_${w}`)
}
check('화면', '화면 문자열에 긴 대시(—) 없음', !(await page.locator('body').innerText()).match(/[—–]/))
check('화면', '엔진 호출 모두 200', engineCalls.length >= 8 && engineCalls.every((s) => s === 200), engineCalls.join(','))
check('화면', '브라우저 오류 없음', !errors.length, errors.join(' | '))
writeFileSync(`${OUT}/results.json`, JSON.stringify({ base: BASE, results, engineCalls, saves }, null, 1))
for (const r of results) console.log(r.ok ? 'PASS' : 'FAIL', `[${r.scn}]`, r.name, r.ok ? '' : r.detail)
console.log(`${results.filter((r) => r.ok).length}/${results.length}`)
await browser.close()
