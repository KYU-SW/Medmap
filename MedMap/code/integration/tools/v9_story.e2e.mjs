// V9 처음부터 끝까지(합성 환자): 환자가 앱에 직접 적은 증상 → 진료 전 기록·요약 전송 → 의사 웹 도착 → 진료(당일 검사·결과·확정)
// → 진료 마무리(판정·근거·약·하지 말 것·주의 증상·재방문) 승인 → 환자 앱 진료 기록·달력 → 환자가 새 증상 기록 → 의사가 알려 준 주의 증상 안내.
// 음성은 이 PC 헤드리스 브라우저에서 마이크를 쓸 수 없어 '글로 적기'(같은 추출기)로 대신한다 → 음성 자체는 미검증.
// 실행: SERVER_STORE=<빈 저장소> node integration/tools/v9_story.e2e.mjs http://127.0.0.1:8768 http://127.0.0.1:5173 integration/demo_screens_v9_story
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const DOC = process.argv[2] ?? 'http://127.0.0.1:8768'
const APP = process.argv[3] ?? 'http://127.0.0.1:5173'
const OUT = process.argv[4] ?? 'integration/demo_screens_v9_story'
mkdirSync(OUT, { recursive: true })
const results = []
const check = (scn, name, ok, detail = '') => { results.push({ scn, name, ok: Boolean(ok), detail: String(detail).slice(0, 500) }); if (!ok) process.exitCode = 1 }
const step = async (name, fn) => { try { await fn() } catch (e) { check(name, '단계 실행', false, e.message.split('\n')[0]) } }
const TODAY = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })
const back14 = () => new Date(Date.now() + 14 * 86400e3).toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })
const DSF = Number(process.env.DSF || 1)

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const doc = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, timezoneId: 'Asia/Seoul', locale: 'ko-KR', deviceScaleFactor: DSF })).newPage()
const app = await (await browser.newContext({ viewport: { width: 390, height: 844 }, timezoneId: 'Asia/Seoul', locale: 'ko-KR', permissions: ['notifications'], deviceScaleFactor: DSF })).newPage()
const errors = []
for (const [p, tag] of [[doc, 'doctor'], [app, 'app']]) p.on('pageerror', (e) => errors.push(`${tag}: ${e.message}`))
const shotA = (n) => app.screenshot({ path: `${OUT}/${n}.png`, fullPage: true })
const shotD = (n) => doc.screenshot({ path: `${OUT}/${n}.png` })
const row = (label) => doc.locator('.dx-row', { has: doc.locator('h4', { hasText: label }) })

const appWrite = async (text) => {
  await app.goto(`${APP}/#/record`)
  await app.getByRole('button', { name: '글로 적기' }).click().catch(() => null)
  await app.locator('#transcript').fill(text)
  await app.getByRole('button', { name: '증상 정리하기' }).click()
  await app.getByRole('button', { name: '확인하고 저장' }).waitFor({ timeout: 20000 })
}
const appSave = async () => {
  for (let i = 0; i < 12 && !app.url().includes('#/summary'); i += 1) {
    const b = app.getByRole('button', { name: '확인하고 저장' })
    if (await b.count() && await b.isEnabled()) await b.click()
    await app.waitForTimeout(1000)
  }
}
const openChart = async () => {
  if (await doc.getByRole('button', { name: '진료 대기 목록' }).count()) await doc.getByRole('button', { name: '진료 대기 목록' }).click()
  await doc.locator('tr', { hasText: '김○○' }).getByRole('button', { name: '열기' }).click()
  await doc.getByRole('heading', { name: 'MedMap 방문 기록' }).waitFor()
  await doc.waitForTimeout(600)
}

// ---------- 1. 환자가 앱에 직접 적음(진료 전) ----------
await step('1', async () => {
  await app.goto(`${APP}/`)
  await app.waitForTimeout(1200)
  await appWrite('사흘 전부터 숨이 많이 차요. 어제 저녁부터 숨 쉴 때 가슴이 찌르듯 아파요. 기침은 없어졌어요. 열은 없어요.')
  const review = await app.locator('main').innerText()
  check('1', '앱: 적은 말에서 증상 정리(호흡곤란·흉통·발열 없음)', /호흡곤란/.test(review) && /흉통/.test(review) && /발열/.test(review), review.slice(0, 300))
  await appSave()
  check('1', '앱: 확인하고 저장 → 진료 전 요약 화면', app.url().includes('#/summary'), app.url())
  const sum = await app.locator('main').innerText()
  check('1', '앱: 진료 전 요약에 적은 증상이 나옴', /호흡곤란/.test(sum) && /흉통/.test(sum), sum.slice(0, 300))
  await shotA('S1_app_summary')
  const stored = await app.evaluate(async () => new Promise((res) => { const q = indexedDB.open('medmap-local', 1); q.onsuccess = () => { const r = q.result.transaction('intake-records').objectStore('intake-records').getAll(); r.onsuccess = () => res(r.result.map((x) => x.intake.symptoms.map((s) => [s.name, s.status]))) } }))
  const cough = (stored[0] || []).filter(([n]) => n === '기침').map(([, s]) => s)
  check('1', "앱 저장: '기침은 없어졌어요' = 과거에 있었음 → 지금 없음(두 시점)", JSON.stringify(cough) === '["present","absent"]', JSON.stringify(stored))
})

// ---------- 2. 병원 연결·진료 전 기록과 요약 보내기 → 의사 웹 ----------
await step('2', async () => {
  await doc.goto(`${DOC}/#/consult`)
  await openChart()
  await doc.getByRole('button', { name: '연결 코드 만들기' }).click()
  const code = (await doc.locator('.lk-codev').innerText()).trim()
  await app.goto(`${APP}/#/clinic`)
  await app.locator('#clinic-code').fill(code)
  await app.getByRole('button', { name: '연결하기' }).click()
  await app.getByText('병원과 연결됨').waitFor({ timeout: 10000 })
  await app.getByRole('button', { name: '진료 전 기록 병원에 보내기' }).click()
  await app.locator('.clinic-msg', { hasText: '보냈어요' }).waitFor({ timeout: 10000 })
  await doc.locator('.lk-pv').waitFor({ timeout: 10000 })
  const pv = await doc.locator('.lk-pv').innerText()
  check('2', '의사 웹: 환자가 직접 적은 기록 도착(과거에 있었음 1 = 기침)', /기록 1개/.test(pv) && /과거에 있었음 1/.test(pv), pv)
  await doc.locator('.lk-sum summary').click()
  const sumText = await doc.locator('.lk-sum pre').innerText()
  check('2', "의사 웹: 환자 앱 '진료 전 요약' 원문 도착(환자가 본 그대로)", /호흡곤란/.test(sumText) && /흉통/.test(sumText), sumText.slice(0, 300))
  await doc.getByRole('button', { name: '이 기록으로 진료 준비' }).click()
  await doc.waitForTimeout(600)
  const course = await doc.locator('.cs-course').innerText()
  check('2', '진료 화면 증상 경과에 환자 앱 기록 반영(호흡곤란·흉통·기침)', /호흡곤란|숨/.test(course) && /흉통|가슴/.test(course) && /기침/.test(course), course.slice(0, 300))
  await shotD('S2_doctor_previsit')
})

// ---------- 3. 진료: 당일 검사·결과 → 폐색전증 확정 ----------
await step('3', async () => {
  await doc.getByLabel('방문 날짜').fill(TODAY)
  await doc.getByRole('button', { name: '초진(당일 검사·결과)' }).click()
  await doc.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
  await doc.getByRole('button', { name: '자동 진행' }).click()
  await doc.locator('.cs-ended').waitFor({ timeout: 150000 })
  await doc.waitForTimeout(3000)
  check('3', '의사 판단: 폐색전증 확정(말에서 뽑음 = 확인 대기)', (await row('폐색전증').getAttribute('data-cert')) === 'CONFIRMED')
  // 말에서 뽑은 확정은 의사 확인 전에는 환자 기록에 안 들어감(기존 규칙) → 의사가 '확정' 버튼으로 확인
  await row('폐색전증').getByRole('button', { name: '확정', exact: true }).click()
  await doc.waitForTimeout(800)
})

// ---------- 4. 진료 마무리: 판정·근거·약·하지 말 것·주의 증상·재방문 → 승인 ----------
await step('4', async () => {
  await doc.getByRole('button', { name: '진료 마무리' }).first().click()
  await doc.getByRole('heading', { name: /진료 마무리/ }).waitFor()
  await doc.getByRole('button', { name: '시연용 예시 채우기(가상 계획, 승인 필요)' }).click()
  const rv = doc.locator('.cp-row', { hasText: '재방문 일정' })
  const back = new Date(Date.now() + 14 * 86400e3).toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' })
  await rv.locator('input[type="date"]').first().fill(back)
  for (const box of await doc.locator('.cp-ok input').all()) await box.check()
  await doc.getByLabel('다음 진료 날짜').fill(back)
  await doc.getByText('미리보기 내용을 확인했습니다').click()
  const prev = await doc.locator('.cl-phone').innerText()
  check('4', '미리보기: 판정 근거(이렇게 판단했어요)가 쉬운 말로 보임', prev.includes('이렇게 판단했어요'), prev.slice(0, 400))
  check('4', '미리보기: MedMap 점수·후보는 환자에게 안 나감', !/T1|T2|가능성 점수: 중간|확률/.test(prev))
  await shotD('S4_doctor_close_preview')
  await doc.getByRole('button', { name: '승인하고 환자 앱으로 보내기' }).click()
  await doc.locator('.cl-saved').waitFor()
})

// ---------- 5. 환자 앱: 진료 결과·근거·약·주의 증상·달력 ----------
await step('5', async () => {
  await app.goto(`${APP}/#/care`)
  await app.locator('.vr-item').first().waitFor({ timeout: 20000 })
  await app.locator('.vr-item summary').first().click()
  const care = await app.locator('main').innerText()
  check('5', '앱: 의사가 확인한 병 = 폐색전증 + 이렇게 판단했어요(근거)', /폐색전증/.test(care) && care.includes('이렇게 판단했어요'), care.slice(0, 500))
  check('5', '앱: 근거에 검사 결과 쉬운 말(가슴 CT 혈관조영…) 또는 말한 증상', /가슴 CT 혈관조영|진료 때 말씀하신 증상/.test(care))
  check('5', '앱: 약 = 얼마나·하루 몇 번·언제부터 언제까지', /하루 \d번/.test(care) && /부터/.test(care) && /(까지|끝나는 날은)/.test(care))
  check('5', '앱: 하지 말 것', care.includes('하지 마세요'))
  check('5', '앱: 이런 증상이 생기면 병원(치료 중 생길 수 있는 증상) + 119', /치료 중 생길 수 있는 증상/.test(care) && /119/.test(care))
  await shotA('S5_app_visit_record')
  await app.goto(`${APP}/`)
  await app.waitForTimeout(1500)
  const home = await app.locator('.wk').innerText()
  check('5', '앱 홈(이번 주): 오늘 약 시각·지킬 것·병원 일정이 날짜에 저장되어 나옴', /08:00/.test(home) && /항응고제/.test(home) && /지킬 것/.test(home) && /오래 같은 자세/.test(home) && /진료한 날/.test(home), home.slice(0, 400))
  const target = `${Number(back14().slice(5, 7))}월 ${Number(back14().slice(8))}일`
  for (let i = 0; i < 4; i += 1) {
    const day = app.locator(`.wk-day[aria-label^="${target} "]`)
    if (await day.count()) { await day.click(); break }
    await app.getByRole('button', { name: '다음 주' }).click()
  }
  await app.waitForTimeout(300)
  const rvDay = await app.locator('.wk-sheet').innerText()
  check('5', '앱 달력: 의사가 정한 재방문일에 다시 오는 날·검사 예정', /다시 오는 날/.test(rvDay), rvDay.slice(0, 300))
  await shotA('S5_app_revisit_day')
  check('5', '앱 홈: 다음 진료까지 남은 날', /다음 진료까지 1[34]일/.test(home), home.slice(0, 200))
  await shotA('S5_app_week')
})

// ---------- 6. 환자가 새 증상 기록 → 의사가 알려 준 주의 증상 안내 ----------
await step('6', async () => {
  await appWrite('오늘은 숨찬 게 점점 더 심해지고 있어요.')
  await app.locator('.care-check').waitFor({ timeout: 20000 })
  const c = await app.locator('.care-check').innerText()
  check('6', "앱: '진료 때 의사가 미리 알려 준 증상' + 어떤 병 관련인지", c.includes('진료 때 의사가 미리 알려 준 증상') && c.includes('폐색전증'), c)
  check('6', "앱: '병원 진료를 받아 보세요' 안내(병원에 다시 가세요 단계)", c.includes('병원 진료를 받아 보세요') && c.includes('병원에 다시 가세요'), c)
  await shotA('S6_app_warning')
  await appWrite('갑자기 피를 토했어요.')
  const e = await app.locator('.care-check').innerText()
  check('6', '앱: 응급 증상 → 바로 119(기다리지 말라)', e.includes('바로 119') && e.includes('기다리지 말고'), e)
})

check('화면', '브라우저 오류 없음(친구 앱 기존 wasm MIME 오류 제외)', errors.filter((x) => !x.includes('application/wasm')).length === 0, errors.join(' | '))
writeFileSync(`${OUT}/results.json`, JSON.stringify({ doc: DOC, app: APP, voice: '미검증(헤드리스 마이크 없음, 글로 적기로 대신)', results }, null, 1))
for (const r of results) console.log(r.ok ? 'PASS' : 'FAIL', `[${r.scn}]`, r.name, r.ok ? '' : r.detail)
console.log(`${results.filter((r) => r.ok).length}/${results.length}`)
await browser.close()
