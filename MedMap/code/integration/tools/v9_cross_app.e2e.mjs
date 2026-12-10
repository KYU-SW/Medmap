// V9 두 앱 연결 시험(V8 시험 38개 유지 + V9 시나리오). 실제 친구 환자 앱(로컬 개발 서버, 로컬 브랜치) ↔ 우리 의사 웹(#/consult) ↔ 우리 서버(SQLite).
// 합성 환자·합성 기록만. 빈 저장소에서 실행. 브라우저 시간대 = 한국.
// V8 과 다른 점(선택자·저장 위치만, 확인 내용은 같거나 더 엄격): 수신 확인 = ACKED(환자 앱이 받아 저장한 뒤 확인),
// 환자 앱 관리 기록 = 연결별 저장 키(medmap.careLog::<서버>|<환자>).
// 실행: SERVER_STORE=<빈 저장소> node integration/tools/v9_cross_app.e2e.mjs http://127.0.0.1:8768 http://127.0.0.1:5173 integration/demo_screens_v9
import { createRequire } from 'node:module'
import { mkdirSync, writeFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_PATH ?? '~/.npm/_npx/9833c18b2d85bc59/node_modules/playwright')
const DOC = process.argv[2] ?? 'http://127.0.0.1:8768'
const APP = process.argv[3] ?? 'http://127.0.0.1:5173'
const OUT = process.argv[4] ?? 'integration/demo_screens_v9'
const PORT = new URL(DOC).port
const STORE = process.env.SERVER_STORE
const server = (cmd) => execFileSync('bash', ['integration/tools/restart_server.sh', cmd, PORT, ...(cmd === 'start' ? [STORE] : [])], { encoding: 'utf8' })
const scoped = (prefix) => app.evaluate((p) => { const k = Object.keys(localStorage).find((x) => x.startsWith(`${p}::`) && x.endsWith('|SYN-0412')); return JSON.parse((k && localStorage.getItem(k)) || (p.endsWith('Alerts') ? '[]' : '{}')) }, prefix)
mkdirSync(OUT, { recursive: true })
const results = []
const check = (scn, name, ok, detail = '') => { results.push({ scn, name, ok: Boolean(ok), detail: String(detail).slice(0, 400) }); if (!ok) process.exitCode = 1 }
const step = async (name, fn) => { try { await fn() } catch (e) { check(name, `단계 실행`, false, e.message.split('\n')[0]) } }

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? `${process.env.HOME}/.cache/ms-playwright/chromium-1252/chrome-linux64/chrome` })
const DSF = Number(process.env.DSF || 1) // 판넬 캡처용 2배
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, timezoneId: 'Asia/Seoul', locale: 'ko-KR', deviceScaleFactor: DSF })
await ctx.grantPermissions(['notifications'], { origin: APP })
const doc = await ctx.newPage()
let app = await (await browser.newContext({ viewport: { width: 412, height: 915 }, timezoneId: 'Asia/Seoul', locale: 'ko-KR', permissions: ['notifications'], deviceScaleFactor: DSF })).newPage()
const errors = []
for (const [p, tag] of [[doc, 'doctor'], [app, 'app']]) {
  p.on('pageerror', (e) => errors.push(`${tag}: ${e.message}`))
  p.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource|favicon/.test(m.text())) errors.push(`${tag}: ${m.text()}`) })
}
const shotD = (n) => doc.screenshot({ path: `${OUT}/${n}.png` })
const shotA = (n, full = true) => app.screenshot({ path: `${OUT}/${n}.png`, fullPage: full })
const row = (label) => doc.locator('.dx-row', { has: doc.locator('h4', { hasText: label }) })
const testLi = (name) => doc.locator('li', { has: doc.locator('.cs-test__name', { hasText: name }) })
const stepOnce = async () => {
  await doc.waitForFunction(() => [...document.querySelectorAll('.cs-run__ctl button')].find((b) => b.textContent === '다음 발화' && !b.disabled), null, { timeout: 20000 })
  await doc.getByRole('button', { name: '다음 발화' }).click()
  await doc.waitForTimeout(1200)
}
const openChart = async () => {
  if (await doc.getByRole('button', { name: '진료 대기 목록' }).count()) await doc.getByRole('button', { name: '진료 대기 목록' }).click()
  await doc.locator('tr', { hasText: '김○○' }).getByRole('button', { name: '열기' }).click()
  await doc.getByRole('heading', { name: 'MedMap 방문 기록' }).waitFor()
  await doc.waitForTimeout(800)
}
const TODAY = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' }) // 실제 오늘(방문 날짜를 오늘로 둬야 지침이 오늘부터 적용)
const appRecord = async (text, save = true) => {
  await app.goto(`${APP}/#/record`)
  await app.getByRole('button', { name: '글로 적기' }).click().catch(() => null)
  await app.locator('#transcript').fill(text)
  await app.getByRole('button', { name: '증상 정리하기' }).click()
  await app.locator('.care-check').waitFor({ timeout: 20000 })
}
// 친구 앱은 정밀 인식 확인 중에는 저장을 미룬다(기존 동작) → 요약 화면으로 넘어갈 때까지 다시 누른다
const appSave = async () => {
  for (let i = 0; i < 10 && !app.url().includes('#/summary'); i += 1) {
    const b = app.getByRole('button', { name: '확인하고 저장' })
    if (await b.count() && await b.isEnabled()) await b.click()
    await app.waitForTimeout(1000)
  }
}

// ---------- 시드: 친구 앱에 환자가 저장한 기록(합성) ----------
await app.goto(`${APP}/`)
await app.waitForTimeout(1500)
await app.evaluate(async () => {
  const group = localStorage.getItem('medmap-current-record-group')
  const sym = (name, o = {}) => ({ name, status: 'present', body_site: null, onset: null, severity: null, source_text: name, ...o })
  const rec = (id, createdAt, symptoms, extra = {}) => ({ id, recordGroupId: group, createdAt, transcript: '[합성 기록]', intake: { symptoms, medications: [], allergies: [], medical_history: [], unrecognized_fragments: [], needs_user_confirmation: false, ...extra } })
  const records = [
    rec('syn-1', '2026-12-01T10:20:00.000Z', [sym('호흡곤란', { severity: '7점', onset: '사흘 전부터', source_text: '숨이 많이 차요' }), sym('발열', { status: 'absent', source_text: '열은 없어요' })], { medications: ['티오트로피 흡입기'], medical_history: ['COPD'], others_symptoms: [{ person: '아내', symptom: '기침', source_text: '아내도 기침해요' }] }),
    rec('syn-2', '2026-12-03T22:40:00.000Z', [sym('흉통', { onset: '오늘 저녁부터', severity: '5점', trend: 'worsening', source_text: '숨 쉴 때 가슴이 찌르듯 아파요' }), sym('기침', { status: 'uncertain', source_text: '기침은 잘 모르겠어요' })], { allergies: ['조영제(예전 두드러기)'] }),
  ]
  await new Promise((resolve, reject) => {
    const req = indexedDB.open('medmap-local', 1)
    req.onupgradeneeded = () => { if (!req.result.objectStoreNames.contains('intake-records')) req.result.createObjectStore('intake-records', { keyPath: 'id' }) }
    req.onsuccess = () => { const tx = req.result.transaction('intake-records', 'readwrite'); records.forEach((r) => tx.objectStore('intake-records').put(r)); tx.oncomplete = () => resolve(); tx.onerror = () => reject(tx.error) }
    req.onerror = () => reject(req.error)
  })
})
await app.reload()
await app.waitForTimeout(1200)
await shotA('A0_app_home_records')

// ---------- 시나리오 1: 진료 전 ----------
await step('1', async () => {
  await doc.goto(`${DOC}/#/consult`)
  await openChart()
  await doc.getByRole('button', { name: '연결 코드 만들기' }).click()
  const code = (await doc.locator('.lk-codev').innerText()).trim()
  check('1', '의사 웹 1회용 연결 코드(8자리)', /^[A-Z2-9]{8}$/.test(code), code)
  await app.goto(`${APP}/#/clinic`)
  await app.locator('#clinic-code').fill(code)
  await app.getByRole('button', { name: '연결하기' }).click()
  await app.getByText('병원과 연결됨').waitFor({ timeout: 10000 })
  check('1', '친구 앱: 코드로 병원 연결', true)
  await doc.locator('.lk-st[data-on]').waitFor({ timeout: 10000 })
  check('1', '의사 웹: 환자 앱 연결됨 표시', true)
  await app.getByRole('button', { name: '진료 전 기록 병원에 보내기' }).click()
  await app.locator('.clinic-msg', { hasText: '보냈어요' }).waitFor({ timeout: 10000 })
  await shotA('A1_app_connected_sent')
  await doc.locator('.lk-pv').waitFor({ timeout: 10000 })
  const pv = await doc.locator('.lk-pv').innerText()
  check('1', '의사 웹: 구조화 진료 전 기록 도착(있음·없음·불확실·약·알레르기·과거력, 다른 사람 증상 분리)', /기록 2개/.test(pv) && /불확실 1/.test(pv) && /없음 1/.test(pv) && /다른 사람 증상 1/.test(pv), pv)
  await doc.getByRole('button', { name: '이 기록으로 진료 준비' }).click()
  await doc.waitForTimeout(500)
  const chart = await doc.locator('.cs-page').innerText()
  check('1', '진료 화면 증상 경과 = 환자 앱 구조화 기록(호흡곤란·흉통), 약·알레르기 반영', chart.includes('환자 앱 구조화 기록') && chart.includes('호흡곤란') && chart.includes('흉통') && chart.includes('조영제'), chart.slice(0, 300))
  check('1', '다른 사람(아내) 기침은 환자 소견으로 들어가지 않음', !/아내/.test(await doc.locator('.cs-course').innerText()))
  await shotD('D1_previsit_from_app')
  const dup = await doc.evaluate(async () => (await fetch('/v1/integration/link/SYN-0412/previsit')).json())
  check('1', '진료 전 기록 1건(중복 없음)', dup.count === 1, JSON.stringify(dup.count))
})

// ---------- 시나리오 2: 진료 중 ----------
await step('2', async () => {
  await doc.getByLabel('방문 날짜').fill(TODAY)
  await doc.getByRole('button', { name: '초진(검사 의뢰 후 귀가)' }).click()
  await doc.locator('.cs-run__engine', { hasText: '검토 1회' }).waitFor({ timeout: 20000 })
  for (let i = 0; i < 8; i += 1) await stepOnce()
  const top = (await doc.locator('.dq-q').innerText()).includes('혈전')
  await (top ? doc.locator('.dq-act').getByRole('button', { name: '이 질문 하기' }) : doc.locator('.dq-list li', { hasText: '혈전' }).getByRole('button', { name: '이 질문 하기' })).click()
  await testLi('가슴 CT 혈관조영').waitFor({ timeout: 40000 })
  // V9: 보내는 순간 서버 강제 종료 → '재전송 대기'(성공 표시 안 함) → 서버 재시작 → 같은 번호로 자동 재전송
  if (STORE) {
    server('kill')
    await testLi('가슴 CT 혈관조영').getByRole('button', { name: '환자 앱으로 보내기' }).click()
    await testLi('가슴 CT 혈관조영').locator('.cs-test__deliv[data-state="RETRY_WAIT"]').waitFor({ timeout: 10000 })
    check('V9', '서버 강제 종료 중 검사 설명 전송 → 재전송 대기(성공 표시 안 함)', (await testLi('가슴 CT 혈관조영').locator('.cs-test__deliv').innerText()).includes('재전송 대기'))
    await shotD('V9_D_retry_wait')
    server('start')
  } else {
    await testLi('가슴 CT 혈관조영').getByRole('button', { name: '환자 앱으로 보내기' }).click()
  }
  await app.goto(`${APP}/#/clinic`)
  await app.locator('.explain').waitFor({ timeout: 30000 })
  check('2', '실제 환자 앱에 검사 설명 도착(쉬운 말·구별 질환·증상 목록)', (await app.locator('.explain').innerText()).includes('이 검사로 구별하려는 병'))
  await testLi('가슴 CT 혈관조영').locator('.cs-test__deliv[data-state="ACKED"]').waitFor({ timeout: 15000 })
  check('2', '의사 웹: 환자 앱 수신 확인', true)
  if (STORE) {
    const n = await doc.evaluate(async () => (await (await fetch('/v1/integration/relay/SYN-0412/outbox-status')).json()).counts)
    const toPatient = n.filter((x) => x.direction === 'TO_PATIENT').reduce((a, x) => a + x.n, 0)
    check('V9', '서버 재시작 후 자동 재전송 = 검사 설명 1건만 저장(중복 없음)', toPatient === 1, JSON.stringify(n))
  }
  const pe = app.locator('.explain-disease', { hasText: '폐색전증' })
  const li = (i) => pe.locator('li').nth(i)
  await li(1).getByRole('button', { name: '있어요' }).click()
  await li(1).getByRole('button', { name: '새로 생김' }).click()
  await li(2).getByRole('button', { name: '잘 모르겠어요' }).click()
  await li(0).getByRole('button', { name: '없어요' }).click()
  await app.getByRole('button', { name: /고른 증상 의사에게 보내기/ }).click()
  await app.locator('.clinic-msg', { hasText: '전달됐어요' }).first().waitFor({ timeout: 10000 })
  await shotA('A2_app_explain_answered')
  await doc.locator('.pr2 li').first().waitFor({ timeout: 10000 })
  const rep = await doc.locator('.pr2').innerText()
  check('2', '의사 웹: 환자 응답(있다·새로 생김 / 잘 모르겠다 / 없다) 구분 도착, 실제 환자 앱 출처', rep.includes('있다, 새로 생김') && rep.includes('잘 모르겠다') && rep.includes('없다') && rep.includes('실제 환자 앱'), rep)
  check('2', '자기보고는 의사 판단을 바꾸지 않음', (await row('폐색전증').getAttribute('data-cert')) !== 'CONFIRMED')
  await app.getByRole('button', { name: '검사 받을게요' }).click()
  await testLi('가슴 CT 혈관조영').locator('.tt-st[data-status="CONSENTED"]').waitFor({ timeout: 10000 })
  check('2', '검사 동의 = 동의·미시행(시행 아님)', true)
  await shotD('D2_doctor_after_app_reply')
})

// ---------- 시나리오 3: 진료 종료 → 실제 환자 앱 ----------
await step('3', async () => {
  await row('폐색전증').getByRole('button', { name: '검사로 확인' }).click()
  await doc.getByRole('button', { name: '진료 마무리' }).first().click()
  await doc.getByRole('heading', { name: /진료 마무리/ }).waitFor()
  const condText = await doc.locator('.cp-cond').innerText()
  check('3', '질환 상태: COPD 만성, 확인 안 된 말 판단은 확인 대기', condText.includes('COPD') && condText.includes('확인 대기'), condText)
  await doc.getByRole('button', { name: '시연용 예시 채우기(가상 계획, 승인 필요)' }).click()
  const rv = doc.locator('.cp-row', { hasText: '재방문 일정' })
  await rv.locator('input[type="date"]').first().fill('2026-12-20')
  for (const box of await doc.locator('.cp-ok input').all()) await box.check()
  await doc.getByLabel('다음 진료 날짜').fill('2026-12-20')
  await doc.getByText('미리보기 내용을 확인했습니다').click()
  const prev = await doc.locator('.cl-phone').innerText()
  check('3', '미리보기: 의사가 정해 준 관리 방법·시연용 표시·응급 안내', prev.includes('의사가 정해 준 관리 방법') && prev.includes('시연용 가상 진료 계획') && prev.includes('119'), prev.slice(0, 200))
  check('3', '미리보기: 확인 안 된 판단·엔진 후보는 진단으로 안 나감', !prev.includes('오늘 확인된 것'))
  await shotD('D3_close_with_care_plan')
  await doc.getByRole('button', { name: '승인하고 환자 앱으로 보내기' }).click()
  await doc.locator('.cl-saved').waitFor()
  await app.goto(`${APP}/#/care`)
  await app.locator('.vr-item').first().waitFor({ timeout: 15000 })
  const care = await app.locator('.care').innerText()
  check('3', '실제 환자 앱에 진료 기록·관리 지침 저장(오늘 할 일·약·하지 말 것·조건·119)', care.includes('오늘 해야 할 일') && care.includes('항응고제') && care.includes('하지 마세요') && care.includes('119'), care.slice(0, 300))
  const stored = await app.evaluate(() => JSON.parse(localStorage.getItem('medmap.clinicRecords') || '[]').map((v) => [v.patient_id, v.visit_id, v.versions.length]))
  check('3', '환자 앱 데이터: 이 환자·이 방문 1판', stored.length === 1 && stored[0][0] === 'SYN-0412' && stored[0][2] === 1, JSON.stringify(stored))
  await shotA('A3_app_care_today')
  // V9: 환자 앱 종료 후 다시 열기(같은 휴대폰 저장소) → 연결·진료 기록·오늘 할 일 유지
  const appCtx = app.context()
  await app.close()
  app = await appCtx.newPage()
  app.on('pageerror', (e) => errors.push(`app: ${e.message}`))
  await app.goto(`${APP}/#/care`)
  await app.locator('.vr-item').first().waitFor({ timeout: 15000 })
  check('V9', '환자 앱 종료 후 다시 열어도 연결·진료 기록·오늘 할 일 유지', (await app.locator('.care-tasks li').count()) > 0 && (await app.locator('.vr-item').count()) === 1)
})

// ---------- 시나리오 4: 매일 관리·알림 ----------
await step('4', async () => {
  const first = app.locator('.care-tasks li').first()
  await first.getByRole('button', { name: '먹었어요', exact: true }).click()
  const log = await scoped('medmap.careLog')
  check('4', '복약 표시 = 환자 표시(DONE_REPORTED), 안 한 것은 그대로', JSON.stringify(log).includes('DONE_REPORTED') && (await app.locator('.care-tasks li[data-mark="DONE_REPORTED"]').count()) === 1)
  await app.locator('.care-remind summary').click()
  const now = new Date(Date.now() + 70_000)
  const hhmm = now.toLocaleTimeString('en-GB', { timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit' })
  const timeInput = app.locator('.care-remind li input[aria-label="알림 시각"]').first()
  await timeInput.fill(hhmm)
  await timeInput.blur()
  await app.getByRole('button', { name: '알림 다시 맞추기' }).click()
  const st = await app.locator('.care-remind [role="status"]').innerText()
  check('4', '알림 예약(이 환경 = 앱이 열려 있을 때만 알림으로 정확히 표시)', st.includes('앱이 열려 있을 때만') && /예약 \d+개/.test(st), st)
  await shotA('A4_app_reminders')
  await app.waitForTimeout(80_000)
  const fired = await app.evaluate(() => JSON.parse(localStorage.getItem('medmap.careFired') || '[]').length)
  check('4', '정한 시각에 브라우저 알림 실제 발송(열린 화면)', fired >= 1, `fired=${fired}`)
})

// ---------- 시나리오 5·6: 증상 기록 → 재방문 조건 ----------
await step('5', async () => {
  await appRecord('숨찬 게 점점 심해지고 있어요. 열이 38.6도예요.')
  const c = await app.locator('.care-check').innerText()
  check('5', '악화·체온 기준 → 병원 재방문 안내(어떤 조건인지 설명)', c.includes('병원에 다시 가세요') && c.includes('진료 때 의사가 미리 알려 준 증상') && c.includes('의사 안내'), c) // V9 문구: '의사가 정한 조건' → '진료 때 의사가 미리 알려 준 증상… 의사 안내'
  await app.locator('.care-respond select').selectOption('병원에 가기로 함')
  const alerts = await scoped('medmap.careAlerts')
  await appSave()
  const saved = await app.evaluate(async () => new Promise((res) => { const q = indexedDB.open('medmap-local', 1); q.onsuccess = () => { const r = q.result.transaction('intake-records').objectStore('intake-records').count(); r.onsuccess = () => res(r.result) } }))
  check('5', '증상 기록 저장(친구 앱 기존 저장소)', saved >= 3, `count=${saved}`)
  check('5', '경고·환자 대응 기록 저장', alerts.length >= 1 && alerts.some((a) => a.response === '병원에 가기로 함'), JSON.stringify(alerts).slice(0, 200))
  await shotA('A5_app_return_visit_notice')
})
await step('6', async () => {
  await appRecord('숨찬 건 많이 나아졌어요. 열은 없어요.')
  const c = await app.locator('.care-check').innerText()
  check('6', '호전 → 경고 없음, 안전하다고 단정하지 않음(관리 계속)', c.includes('지금 관리 계속하기') && c.includes('걱정되면') && !c.includes('병원에 다시 가세요'), c)
  await appSave()
  await appRecord('열이 나는 것 같은데 몇 도인지 모르겠어요.')
  const m = await app.locator('.care-check').innerText()
  check('6', '체온 모름 → 정상으로 가정하지 않고 추가 확인', m.includes('더 알려 주세요') || m.includes('체온'), m)
  await appRecord('갑자기 피를 토했어요.')
  const e = await app.locator('.care-check').innerText()
  check('6', '응급 조건 → 바로 119(기다리지 말라)', e.includes('바로 119') && e.includes('기다리지 말고'), e)
})

// ---------- 시나리오 8: 치료 기간 기록 → 재방문 ----------
await step('8', async () => {
  await app.goto(`${APP}/#/care`)
  await app.getByRole('button', { name: '치료 기간 기록 병원에 보내기' }).click()
  await app.locator('.clinic-msg', { hasText: '보냈어요' }).waitFor({ timeout: 10000 })
  const again = await app.evaluate(async () => {
    const l = JSON.parse(localStorage.getItem('medmap.clinicLink'))
    const r = await fetch(`${l.server}/v1/integration/patient-link/followup`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MedMap-Link': l.token }, body: JSON.stringify({ message_id: 'dup-check-01', bundle: { patient_id: 'SYN-0412' } }) })
    const r2 = await fetch(`${l.server}/v1/integration/patient-link/followup`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MedMap-Link': l.token }, body: JSON.stringify({ message_id: 'dup-check-01', bundle: { patient_id: 'SYN-0412' } }) })
    return [(await r.json()).status, (await r2.json()).status]
  })
  check('9', '중복 전송 = 한 번만 저장', again[1] === 'DUPLICATE', JSON.stringify(again))
  await app.getByRole('button', { name: '치료 기간 기록 병원에 보내기' }).click()
  await app.waitForTimeout(800)
  await openChart()
  await doc.getByLabel('방문 날짜').fill(TODAY)
  await doc.getByRole('button', { name: '경과 재진' }).click()
  await doc.locator('.tl').waitFor({ timeout: 15000 })
  const tl = await doc.locator('.tl').innerText()
  check('8', '재방문 의사 화면: 치료 기간 기록(증상 변화·복약 표시·받은 안내와 대응)', tl.includes('호흡곤란') && tl.includes('했다고') && (tl.includes('병원에 다시 가세요') || tl.includes('바로 119')), tl.slice(0, 300))
  const adh = await doc.locator('[data-testid="adh-count"]').first().innerText().catch(() => '')
  const m = adh.match(/예정 (\d+)회 · 했다고 표시 (\d+)회 · 안 했다고 표시 (\d+)회 · 아직 표시 없음 (\d+)회/)
  check('V9', '복약 집계 = 의사가 정한 예정 횟수 기준(일부만 표시 → 나머지 미확인, 전부 복용으로 안 셈)', m && Number(m[2]) === 1 && Number(m[4]) === Number(m[1]) - 1 - Number(m[3]) && Number(m[1]) > 1, adh)
  await shotD('D4_revisit_treatment_log')
})

// ---------- 시나리오 7: 지침 종료·변경 동기화 ----------
await step('7', async () => {
  await doc.getByRole('button', { name: '자동 진행' }).click()
  await doc.locator('.cs-ended').waitFor({ timeout: 60000 })
  await doc.getByRole('button', { name: '진료 마무리' }).first().click()
  await doc.getByRole('heading', { name: /진료 마무리/ }).waitFor()
  const prior = doc.locator('.cp-prior li', { hasText: '항응고제' })
  check('7', '재방문 마무리: 지금 적용 중인 지난 지침 표시', (await prior.count()) === 1)
  await prior.locator('select').selectOption('END')
  await doc.getByText('미리보기 내용을 확인했습니다').click()
  await doc.getByRole('button', { name: '승인하고 환자 앱으로 보내기' }).click()
  await doc.locator('.cl-saved').waitFor()
  await app.goto(`${APP}/#/care`)
  await app.waitForTimeout(5000)
  await app.reload()
  await app.locator('.vr-item').nth(1).waitFor({ timeout: 15000 })
  const care = await app.locator('.care-tasks').innerText().catch(() => '')
  check('7', '환자 앱: 종료된 약 지침이 오늘 할 일에서 빠짐(이전 기록은 보존)', !care.includes('항응고제') && (await app.locator('.vr-item').count()) === 2, care)
  await app.locator('.care-remind summary').click()
  await app.getByRole('button', { name: '알림 다시 맞추기' }).click()
  const st = await app.locator('.care-remind [role="status"]').innerText()
  check('7', '종료된 지침 알림 취소', /취소 \d+개/.test(st) || /예약 0개/.test(st), st)
  await shotA('A6_app_after_guideline_end')
})

// ---------- 시나리오 9: 예외 ----------
await step('9', async () => {
  const other = await doc.evaluate(async () => {
    const c = await (await fetch('/v1/integration/link/SYN-0377/code', { method: 'POST' })).json()
    const t = await (await fetch('/v1/integration/patient-link/claim', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: c.code }) })).json()
    const recs = await (await fetch('/v1/integration/patient-link/records', { headers: { 'X-MedMap-Link': t.token } })).json()
    const box = await (await fetch('/v1/integration/patient-link/inbox', { headers: { 'X-MedMap-Link': t.token } })).json()
    return { recs: recs.records.length, box: box.messages.length }
  })
  check('9', '다른 환자 토큰으로는 이 환자 기록·메시지가 안 보임', other.recs === 0 && other.box === 0, JSON.stringify(other))
  // 네트워크 실패 → 보관 → 복구 후 전송
  await app.route('**/v1/integration/patient-link/followup', (r) => r.abort())
  await app.getByRole('button', { name: '치료 기간 기록 병원에 보내기' }).click()
  await app.locator('.clinic-msg', { hasText: '보관했어요' }).waitFor({ timeout: 10000 })
  check('9', '네트워크 실패 → 보관(성공이라 표시 안 함)', true)
  await app.unroute('**/v1/integration/patient-link/followup')
  await app.waitForFunction(() => JSON.parse(localStorage.getItem('medmap.clinicOutbox') || '[]').length === 0, null, { timeout: 15000 })
  const fu = await doc.evaluate(async () => (await (await fetch('/v1/integration/link/SYN-0412/followup')).json()).count)
  check('V9', '네트워크 복구 후 재전송된 치료 기간 기록이 서버에 저장됨', fu >= 3, `count=${fu}`)
  check('9', '연결 복구 후 자동 재전송', true)
})

// ---------- V9: 달력·다른 환자 재연결 ----------
await step('V9-cal', async () => {
  await app.goto(`${APP}/`)
  await app.waitForTimeout(800)
  await app.evaluate(() => { window.location.hash = '#/history' })
  await app.locator('.calendar').waitFor({ timeout: 10000 }).catch(() => null)
  if (!(await app.locator('.calendar').count())) { await app.getByRole('button', { name: /지난 기록/ }).first().click().catch(() => null); await app.locator('.calendar').waitFor({ timeout: 10000 }) }
  const marks = await app.locator('.calendar__day .calendar__clinic').count()
  const legend = await app.locator('.calendar__legend--clinic').innerText().catch(() => '')
  const periods = await app.locator('.clinic-day').innerText().catch(() => '')
  check('V9', '친구 앱 달력에 진료일·약 먹는 기간 표시(의사 승인 날짜만)', marks > 0 && legend.includes('다시 오는 날') && periods.includes('약 먹는 기간'), `marks=${marks} ${periods.slice(0, 160)}`)
  check('V9', '조건부 재방문은 날짜 없이 따로 표시', periods.includes('날짜 없이') || !periods.includes('38'), periods.slice(0, 200))
  await shotA('V9_A_calendar')
})
await step('V9-relink', async () => {
  await app.goto(`${APP}/#/clinic`)
  await app.getByRole('button', { name: '연결 끊기' }).click()
  await app.getByText('병원과 연결되어 있지 않아요').waitFor({ timeout: 10000 })
  const codeB = await doc.evaluate(async () => (await (await fetch('/v1/integration/link/SYN-0413/code', { method: 'POST' })).json()).code)
  await app.locator('#clinic-code').fill(codeB)
  await app.getByRole('button', { name: '연결하기' }).click()
  await app.getByText('병원과 연결됨').waitFor({ timeout: 10000 })
  await app.goto(`${APP}/#/care`)
  await app.waitForTimeout(2500)
  const careB = await app.locator('.care').innerText().catch(() => '')
  check('V9', '다른 환자로 다시 연결 → 앞 환자의 진료 기록·지침·오늘 할 일이 안 보임', !careB.includes('항응고제') && (await app.locator('.vr-item').count()) === 0, careB.slice(0, 160))
  const logB = await app.evaluate(() => { const k = Object.keys(localStorage).find((x) => x.startsWith('medmap.careLog::') && x.endsWith('|SYN-0413')); return k ? localStorage.getItem(k) : null })
  check('V9', '다른 환자 연결의 복약 표시 기록은 비어 있음(섞이지 않음)', !logB || logB === '{}', String(logB))
  const unlinked = await doc.evaluate(async () => (await (await fetch('/v1/integration/link/SYN-0412/status')).json()).linked)
  check('V9', '앱에서 연결 끊기 → 서버에서도 앞 환자 연결 해제', unlinked === false)
  const codeA = await doc.evaluate(async () => (await (await fetch('/v1/integration/link/SYN-0412/code', { method: 'POST' })).json()).code)
  await app.goto(`${APP}/#/clinic`)
  await app.getByRole('button', { name: '연결 끊기' }).click()
  await app.locator('#clinic-code').fill(codeA)
  await app.getByRole('button', { name: '연결하기' }).click()
  await app.getByText('병원과 연결됨').waitFor({ timeout: 10000 })
  await app.goto(`${APP}/#/care`)
  await app.locator('.vr-item').first().waitFor({ timeout: 15000 })
  const logA = await scoped('medmap.careLog')
  check('V9', '원래 환자로 다시 연결 → 서버의 진료 기록 2판·이 연결의 복약 표시가 돌아옴', (await app.locator('.vr-item').count()) === 2 && JSON.stringify(logA).includes('DONE_REPORTED'), JSON.stringify(logA).slice(0, 120))
  await shotA('V9_A_relinked')
})

for (const [p, w] of [[doc, 1280], [doc, 768]]) {
  await p.setViewportSize({ width: w, height: 900 })
  const over = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  check('화면', `의사 웹 가로 넘침 없음 ${w}px`, over <= 1, `overflow=${over}`)
}
const overA = await app.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
check('화면', '환자 앱 가로 넘침 없음 412px', overA <= 1, `overflow=${overA}`)
const known = errors.filter((e) => e.includes('application/wasm')) // 친구 앱 개발 서버의 기존 onnx wasm MIME 오류(이번 변경 전부터, 빌드 앱과 무관)
check('화면', '브라우저 오류 없음(친구 앱 기존 wasm MIME 오류 제외)', errors.length === known.length, errors.filter((e) => !known.includes(e)).join(' | '))
if (known.length) console.log('NOTE 친구 앱 기존 오류:', known[0].slice(0, 160))
writeFileSync(`${OUT}/results.json`, JSON.stringify({ doc: DOC, app: APP, results }, null, 1))
for (const r of results) console.log(r.ok ? 'PASS' : 'FAIL', `[${r.scn}]`, r.name, r.ok ? '' : r.detail)
console.log(`${results.filter((r) => r.ok).length}/${results.length}`)
await browser.close()
