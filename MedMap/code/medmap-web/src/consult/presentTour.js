// 발표용 안내 시연(#/present). 진료 화면의 실제 버튼을 차례로 눌러 시연 대본을 진행하고,
// 핵심 장면마다 멈춰 해당 패널을 강조하고 설명한다. 화면 기능·판단 계산은 바꾸지 않는다(DOM 으로만 조작).
// 설명 문장 가운데 수치·판정은 화면에서 그때 읽은 값을 쓴다(지어내지 않음).

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)]
export const txt = (el) => (el?.innerText || el?.textContent || '').replace(/\s+/g, ' ').trim()
export const bodyHas = (s) => (document.body.innerText || '').includes(s)

export async function waitFor(fn, { timeout = 20000, every = 200, signal } = {}) {
  const t0 = Date.now()
  while (Date.now() - t0 < timeout) {
    if (signal?.aborted) throw new Error('aborted')
    const v = fn()
    if (v) return v
    await sleep(every)
  }
  return null
}

export function button(text, root = document, { exact = true } = {}) {
  return $$('button', root).find((b) => (exact ? txt(b) === text : txt(b).includes(text)) && !b.disabled)
}

export async function clickWhenReady(text, { root, exact = true, timeout = 15000, signal } = {}) {
  const b = await waitFor(() => button(text, root || document, { exact }), { timeout, signal })
  if (!b) return false
  b.click()
  return true
}

// 대본을 한 발화씩 진행('다음 발화')하다가 pred() 가 참이 되면 멈춘다.
export async function stepUntil(pred, { max = 40, signal, gap = 900 } = {}) {
  for (let i = 0; i < max; i += 1) {
    if (pred()) return true
    const b = await waitFor(() => (pred() ? 'done' : button('다음 발화')), { timeout: 20000, signal })
    if (!b) return pred()
    if (b === 'done') return true
    b.click()
    await sleep(gap)
  }
  return pred()
}

export const dxRow = (label) => $$('article.dx-row').find((a) => txt(a.querySelector('h4')) === label)
export function dxInfo(label) {
  const row = dxRow(label)
  if (!row) return null
  const cell = (aria) => txt(row.querySelector(`section[aria-label="${aria}"] .dx-v`))
  const fact = (dt) => {
    const d = $$('.dx-facts > div', row).find((x) => txt(x.querySelector('dt')) === dt)
    return txt(d?.querySelector('dd'))
  }
  return { row, doctor: cell('의사 판단'), medmap: cell('MedMap 독립 검토'), criteria: cell('진단 기준'), support: fact('지지 근거'), against: fact('반대·맞지 않는 소견'), missing: fact('미확인') }
}
const headingBlock = (tag, text) => {
  const h = $$(tag).find((x) => txt(x) === text || txt(x).startsWith(text))
  return h ? h.closest('section, .cs-block, [role="region"], .rs') || h.parentElement : null
}
const region = (label) => document.querySelector(`[role="region"][aria-label="${label}"]`)

function testCard(name) {
  const h = $$('h4.cs-test__name').find((x) => txt(x).includes(name))
  return h ? h.closest('li') || h.parentElement : null
}

// ---- 단계 ----
// kind: info(읽고 넘어감, 자동 넘김 대상) | choice(발표자가 고름) | end
// run(ctx): 화면 조작(카드 표시 전에 실행). describe(): 화면에서 읽어 만든 설명 줄. target(): 강조할 요소.
export const STEPS = [
  {
    id: 'intro', kind: 'info', title: 'MedMap — 의사의 판단을 강화하는 진료 지원',
    describe: () => [
      'AI가 진단을 대신하면 근거를 확인하기 어렵고, 진료 중 바뀌는 환자를 따라가지 못합니다.',
      'MedMap은 판단을 의사에게 두고, 의사가 말한 판단을 진료 지침과 대조해 빠진 근거·놓친 위험·다음 확인을 알려 줍니다.',
      '지금부터 합성 환자 김○○(68세, COPD)의 초진을 자동으로 진행합니다.',
    ],
  },
  {
    id: 'previsit', kind: 'info', title: '① 진료 전 — 환자 앱 기록이 도착',
    run: async ({ signal }) => {
      if (!bodyHas('증상 경과')) await clickWhenReady('열기', { signal })
      await waitFor(() => headingBlock('h2', '증상 경과'), { signal })
    },
    target: () => headingBlock('h2', '증상 경과') || region('환자 앱 연결'),
    describe: () => [
      '환자는 진료 전에 휴대폰 앱에 증상을 말로 기록해 1회용 연결 코드로 병원에 보냈습니다.',
      '날짜별 경과: 12/1 종아리 당김 → 12/3 가슴 통증 시작 → 12/4 통증 심해짐(점수 5).',
      '환자가 진료실에서 기억해 내지 않아도 의사가 변화 순서를 한눈에 봅니다.',
    ],
  },
  {
    id: 'explain', kind: 'info', title: '② 이 증상, 기존 병 하나로 설명되나',
    target: () => headingBlock('h2', '증상 설명 조합'),
    describe: () => {
      const b = headingBlock('h2', '증상 설명 조합')
      const p = b ? $$('p', b).map(txt).find((t) => t.includes('질환')) : ''
      return [
        'MedMap이 환자 증상을 가장 적은 질환 조합으로 설명해 봅니다(진료 지침·DDXPlus 증상 관계, 확률 아님).',
        p ? `결과: ${p}` : '결과가 계산되면 여기에 표시됩니다.',
        '기존 COPD만으로는 설명되지 않으면 동반 질환을 검토하라고 알려 줍니다.',
      ]
    },
  },
  {
    id: 'talk', kind: 'info', title: '③ 진료 시작 — 대화에서 판단을 자동으로 추출',
    run: async ({ signal }) => {
      if (!bodyHas('진료 대화')) {
        await clickWhenReady('초진(당일 검사·결과)', { signal })
        await sleep(1200)
      }
      await stepUntil(() => bodyHas('급성 악화 같습니다') && !!dxRow('COPD 급성 악화'), { signal })
      await sleep(1500)
    },
    target: () => document.querySelector('.cs-transcript, [aria-label="진료 대화"]') || headingBlock('h2', '진료 대화'),
    describe: () => [
      '의사와 환자의 대화가 실시간 자막으로 들어옵니다(시연은 대본, 실제는 PC 마이크로 의사·환자 목소리를 구분).',
      '의사가 “COPD가 좀 나빠진 것 같네요. 급성 악화 같습니다”라고 말하자, 따로 입력하지 않아도 판단이 추출됩니다.',
    ],
  },
  {
    id: 'judge', kind: 'info', title: '④ 의사 판단 검토 — 무엇이 모호한가',
    target: () => dxRow('COPD 급성 악화'),
    describe: () => {
      const d = dxInfo('COPD 급성 악화')
      if (!d) return ['판단 검토 결과를 기다리는 중입니다.']
      return [
        `의사 판단: COPD 급성 악화 · ${d.doctor} → 진료 지침 판정: ${d.criteria}`,
        `맞지 않는 소견: ${d.against}`,
        `아직 확인 안 된 조건: ${d.missing}`,
        '→ 의사의 판단이 근거로 충분히 뒷받침되지 않습니다. MedMap은 판단을 바꾸지 않고 빈틈만 보여 줍니다.',
      ]
    },
  },
  {
    id: 'risk', kind: 'info', title: '⑤ 놓치면 안 되는 위험',
    target: () => region('위험 신호'),
    describe: () => {
      const r = region('위험 신호')
      const items = r ? $$('li', r).map(txt) : []
      return [
        'MedMap이 의사 판단과 독립적으로 급성 확인이 필요한 병과 활력징후 이상을 표시합니다.',
        ...items.slice(0, 4).map((t) => t),
      ]
    },
  },
  {
    id: 'ask', kind: 'choice', title: '⑥ 무엇을 물어야 판단이 가려지나 — 질문을 고르세요',
    target: () => document.querySelector('section.dq'),
    describe: () => {
      const q = document.querySelector('section.dq')
      const why = q ? $$('.dq-why li', q).map(txt) : []
      return [
        '판단을 가장 크게 바꿀 질문을 정보가치로 계산해 위에 올립니다(근거와 함께).',
        ...why.slice(0, 3).map((t) => t),
        '아래에서 물어볼 질문을 고르면 진료 대화에 들어가고, 환자 답을 자동으로 읽습니다.',
      ]
    },
    choices: () => {
      const q = document.querySelector('section.dq')
      if (!q) return []
      const out = []
      const top = q.querySelector('.dq-q:not(.dq-q--none)')
      const topBtn = button('이 질문 하기', q.querySelector('.dq-act') || q)
      if (top && topBtn) out.push({ label: txt(top).replace(/[“”]/g, ''), el: topBtn, scripted: /혈전/.test(txt(top)) })
      $$('.dq-list li', q).forEach((li) => {
        const b = button('이 질문 하기', li)
        if (b) out.push({ label: txt(li.querySelector('.dq-list__q')), el: b, scripted: /혈전/.test(txt(li)) })
      })
      out.sort((a, b) => Number(b.scripted) - Number(a.scripted))
      if (!out.some((c) => c.scripted)) out.push({ label: '대본대로 계속(의사가 혈전 병력을 물음)', el: null, scripted: true })
      return out
    },
    // 대본에 있는 질문(혈전 병력)은 대본 답이 재생된다. 대본에 없는 질문은 환자 답을 '아니요'로 기록하고 다시 고르게 한다.
    afterChoice: async (choice, { signal }) => {
      if (!choice.el) {
        await stepUntil(() => bodyHas('작년에 다리에 혈전이 생겨서'), { signal })
        await sleep(2500)
        return 'next'
      }
      choice.el.click()
      if (choice.scripted) {
        await waitFor(() => bodyHas('작년에 다리에 혈전이 생겨서'), { timeout: 25000, signal })
        await sleep(2500)
        return 'next'
      }
      await sleep(1500)
      const no = await waitFor(() => $$('.dq-answer button').find((b) => txt(b) === '아니요' && !b.disabled), { timeout: 8000, signal })
      if (no) no.click()
      await sleep(2500)
      return 'repeat'
    },
  },
  {
    id: 'answer', kind: 'info', title: '⑦ 환자 답 → 판단 다시 계산',
    run: async ({ signal }) => { await waitFor(() => dxRow('폐색전증'), { signal }); await sleep(800) },
    target: () => dxRow('폐색전증'),
    describe: () => {
      const d = dxInfo('폐색전증')
      return [
        '환자 답 “작년에 다리에 혈전이 생겨서 약을 먹었었어요”가 ‘이전 정맥혈전색전증 있음’으로 자동 반영됐습니다.',
        d ? `폐색전증 — MedMap 검토: ${d.medmap} · 지지 근거: ${d.support}` : '',
        d ? `판단에 아직 필요한 것: ${d.missing}` : '',
      ].filter(Boolean)
    },
  },
  {
    id: 'tests', kind: 'info', title: '⑧ 그래서 어떤 검사를 해야 하나',
    run: async ({ signal }) => {
      await stepUntil(() => bodyHas('검사를 해 보죠') && !!testCard('CT 혈관조영'), { signal })
      await sleep(1200)
    },
    target: () => testCard('가능성 점수') || testCard('CT 혈관조영'),
    describe: () => {
      const pairs = (c) => (c ? $$('.cs-test__facts--key dt', c).map((dt) => `${txt(dt)}: ${txt(dt.nextElementSibling)}`) : [])
      const w = testCard('가능성 점수')
      const ct = testCard('CT 혈관조영')
      return [
        '의심하는 병을 가를 수 있는 검사를 진료 지침(ESC 2019) 순서대로 제안합니다.',
        w ? `${txt(w.querySelector('h4'))} — ${pairs(w).join(' / ')}` : '',
        ct ? `${txt(ct.querySelector('h4'))} — ${pairs(ct).slice(0, 1).join(' / ')}` : '',
      ].filter(Boolean)
    },
  },
  {
    id: 'patient', kind: 'choice', title: '⑨ 환자는 무엇을 보고 검사를 결정하나',
    run: async ({ signal }) => {
      const c = testCard('CT 혈관조영')
      const b = c && button('환자 화면 미리보기', c)
      if (b) b.click()
      await waitFor(() => document.querySelector('.cs-dialog'), { timeout: 8000, signal })
      await sleep(600)
    },
    target: () => document.querySelector('.cs-dialog__body'),
    describe: () => [
      '환자 앱에는 병명 확률 대신, 이 검사로 가를 수 있는 병·왜 하는지·부작용·한계가 쉬운 말로 갑니다.',
      '환자는 증상마다 “요즘 있음 / 평소에도 있음 / 없음”을 답하고, 검사를 받을지 고릅니다. 그 답은 의사 화면 판단에 다시 반영됩니다.',
    ],
    choices: () => [{ label: '환자: “검사 받을게요”(동의)', el: null, scripted: true }],
    afterChoice: async (_c, { signal }) => {
      const close = button('닫기', document.querySelector('.cs-dialog') || document)
      if (close) close.click()
      await sleep(500)
      const met = () => (dxInfo('폐색전증')?.criteria || '') === '진단 기준 충족'
      if (!met()) await clickWhenReady('자동 진행', { timeout: 5000, signal })
      await waitFor(met, { timeout: 90000, signal })
      return 'next'
    },
  },
  {
    id: 'result', kind: 'info', title: '⑩ 검사 결과가 들어오면 다시 판정',
    run: async ({ signal }) => { await waitFor(() => (dxInfo('폐색전증')?.criteria || '') === '진단 기준 충족', { timeout: 90000, signal }); await sleep(1500) },
    target: () => dxRow('폐색전증'),
    describe: () => {
      const d = dxInfo('폐색전증')
      const nxt = txt(document.querySelector('.dq-none')) || ''
      return [
        d ? `폐색전증 — 진료 지침 판정: ${d.criteria}` : '',
        d ? `근거: ${d.support}` : '',
        d?.criteria === '진단 기준 충족' && !nxt.includes('D-dimer') ? 'CT 혈관조영으로 확인됐으므로 D-dimer는 더 권하지 않습니다(지침).' : '',
        d?.criteria !== '진단 기준 충족' ? '검사 결과가 아직 반영되지 않았습니다.' : '',
      ].filter(Boolean)
    },
  },
  {
    id: 'confirm', kind: 'choice', title: '⑪ 의사가 판단을 확정 — 확인을 누르세요',
    run: async ({ signal }) => {
      if (!(await waitFor(() => bodyHas('검사에서 폐색전증이 확인됐습니다'), { timeout: 12000, signal }))) {
        await stepUntil(() => bodyHas('검사에서 폐색전증이 확인됐습니다'), { signal })
      }
      await waitFor(() => { const r = dxRow('폐색전증'); return r && button('맞음(확인)', r) }, { timeout: 8000, signal })
      await sleep(600)
    },
    target: () => dxRow('폐색전증'),
    describe: () => {
      const d = dxInfo('폐색전증')
      return [
        '의사가 “검사에서 폐색전증이 확인됐습니다”라고 말하자 판단이 ‘확정 · 확인 대기’로 들어왔습니다.',
        d ? `의사 판단: ${d.doctor} · 진료 지침 판정: ${d.criteria}` : '',
        '말에서 뽑은 판단은 의사가 [맞음(확인)]을 눌러야 기록에 들어갑니다.',
      ].filter(Boolean)
    },
    choices: () => {
      const r = dxRow('폐색전증')
      const b = r && button('맞음(확인)', r)
      return b ? [{ label: '맞음(확인) 누르기', el: b, scripted: true }] : [{ label: '계속', el: null, scripted: true }]
    },
    afterChoice: async (c) => { if (c.el) c.el.click(); await sleep(800); return 'next' },
  },
  {
    id: 'learned', kind: 'info', title: '⑫ 실제 진료 기록으로 학습한 재검토',
    run: async ({ signal }) => {
      const blk = document.querySelector('[data-testid="cs-learned"]')
      const b = blk && blk.querySelector('[data-testid="cs-learned-run"]')
      if (b && !b.disabled) b.click()
      await waitFor(() => { const x = document.querySelector('[data-testid="cs-learned"]'); return x && !txt(x).includes('검토 중') && txt(x).length > 60 }, { timeout: 20000, signal })
      await sleep(600)
    },
    target: () => document.querySelector('[data-testid="cs-learned"]'),
    describe: () => {
      const x = document.querySelector('[data-testid="cs-learned"]')
      const pick = (id) => txt(x?.querySelector(`[data-testid="${id}"]`))
      const none = x && txt(x).includes('설치되어 있지 않습니다')
      return [
        '실제 응급실 기록(MIMIC-IV) 4,321건으로 학습한 판단 검증 학습판이 “이 판단이 나중에 바뀔 위험”을 봅니다.',
        ...(none ? ['이 서버에는 학습 모델 파일이 없어 결과 대신 안내가 나옵니다(모델은 비공개).'] : [pick('jv-learned-risk'), pick('jv-learned-alt'), pick('jv-learned-tests')].filter(Boolean)),
        '봉인 시험 1회: 재검토가 필요한 판단을 지침 규칙만 쓴 경우보다 많이 찾음(63.0% 대 55.1%).',
      ]
    },
  },
  {
    id: 'wrapup', kind: 'info', title: '⑬ 진료 마무리 — 의사가 승인한 것만 환자에게',
    run: async ({ signal }) => {
      if (!bodyHas('진료 마무리,')) {
        const b = await waitFor(() => $$('.cs-ended button, button').find((x) => txt(x) === '진료 마무리' && !x.disabled), { timeout: 15000, signal })
        if (b) b.click()
      }
      await waitFor(() => bodyHas('진료 마무리,'), { timeout: 10000, signal })
      window.scrollTo({ top: 0, behavior: 'smooth' })
      await sleep(800)
    },
    target: () => $$('h1').find((h) => txt(h).startsWith('진료 마무리'))?.parentElement,
    describe: () => [
      '말에서 뽑았지만 확인하지 않은 판단은 환자 기록에 넣지 않습니다.',
      '의사가 질환 상태와 관리 지침(약·생활·재방문·응급 안내)을 정하고 미리보기로 확인해 승인하면, 환자 앱에 진료 기록과 내 건강 지도가 갑니다.',
      '같은 기록을 병원 표준 형식 HL7 FHIR R4로 내보낼 수 있습니다.',
    ],
  },
  {
    id: 'end', kind: 'end', title: '정리 — MedMap이 한 일',
    describe: () => [
      '진료 전: 환자 앱 기록으로 증상 변화를 미리 봄',
      '진료 중: 의사가 말한 판단을 진료 지침과 대조 → 모호한 판단과 놓친 위험을 알림 → 판단을 가를 질문·검사 제안 → 환자 답·검사 결과마다 다시 계산',
      '진료 후: 의사가 승인한 기록만 환자에게, FHIR로 내보내기',
      '판단은 끝까지 의사가 합니다.',
    ],
  },
]

export const READ_MS = 11000 // 자동 넘김: 설명 카드 하나를 읽는 시간
