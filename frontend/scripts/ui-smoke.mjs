/**
 * UI 冒烟测试（真浏览器，不下载 Chromium，直接用本机 Chrome）
 *
 * 前置：npm run dev 已在 5173 跑着
 * 用法：node scripts/ui-smoke.mjs
 * 产物：docs/screenshots/*.png
 */
import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'

const BASE = process.env.E2E_BASE || 'http://127.0.0.1:5173'
const CHROME_CANDIDATES = [
  'C:/Users/30930/AppData/Local/Google/Chrome/Application/chrome.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
]

const shotDir = path.resolve('docs/screenshots')
fs.mkdirSync(shotDir, { recursive: true })

let passed = 0
const failures = []
function ok(name, detail = '') {
  passed += 1
  console.log(`  \u2713 ${name}${detail ? ' — ' + detail : ''}`)
}
function fail(name, e) {
  failures.push(name)
  console.log(`  \u2717 ${name} — ${e.message || e}`)
}

const executablePath = CHROME_CANDIDATES.find((p) => fs.existsSync(p))
if (!executablePath) {
  console.error('没找到 Chrome / Edge，跳过 UI 冒烟')
  process.exit(1)
}

const browser = await chromium.launch({ executablePath, headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 920 }, deviceScaleFactor: 1 })
const consoleErrors = []
page.on('pageerror', (e) => consoleErrors.push(String(e)))
page.on('console', (m) => {
  if (m.type() === 'error') consoleErrors.push(m.text())
})

async function shot(name) {
  await page.screenshot({ path: path.join(shotDir, name), fullPage: false })
}

async function say(text) {
  // 上一轮 SSE 还没结束时 store 会拒绝新消息：以「停止生成」按钮为准，
  // .typing 在正文开始后就消失，不能代表发送已结束。
  await page.waitForFunction(
    () => !document.querySelector('.send-btn[title="停止生成"]'),
    null,
    { timeout: 90000 }
  )
  const before = await page.locator('.msg.ai').count()
  const ta = page.locator('textarea').first()
  await ta.click()
  await ta.fill(text)
  await page.keyboard.press('Enter')
  await page.waitForFunction((n) => document.querySelectorAll('.msg.ai').length > n, before, { timeout: 30000 })
  // 等本轮真正结束再进入下一步，避免下一步在 sending=true 时被 store 拒绝
  await page.waitForFunction(
    () => !document.querySelector('.send-btn[title="停止生成"]'),
    null,
    { timeout: 120000 }
  )
}

try {
  console.log(`\nUI 冒烟 · ${BASE}\n`)

  /* 登录：真实后端优先用 E2E_TOKEN（需已建档账号）；否则拿游客 token 并补最小档案。
     原实现无条件新建游客会把 E2E_TOKEN 覆盖掉，真实后端下首步被 clarify 拦下，
     表现为「等不到餐卡」而不是接口报错。 */
  let authToken = process.env.E2E_TOKEN || ''
  if (!authToken) {
    try {
      const r = await page.request.post(`${BASE}/api/auth/guest`, { data: {} })
      const body = await r.json()
      if (body?.code === 0 && body.data?.token) authToken = body.data.token
    } catch (e) {
      /* 后端不可达时退回演示 token */
    }
  }
  if (!authToken) authToken = 'demo-jwt-token'
  await page.addInitScript((t) => {
    try {
      localStorage.setItem('sz_token', t)
    } catch (e) {}
  }, authToken)

  /* 真实后端：游客默认无档案，先补一份最小档案，避免「生成一日三餐」被后端 clarify 拦下。
     有档案时跳过，不覆盖既有账号的数据。 */
  try {
    const headers = { Authorization: `Bearer ${authToken}` }
    const current = await page.request.get(`${BASE}/api/profile`, { headers })
    const currentBody = await current.json().catch(() => ({}))
    if (current.status() === 404 || currentBody?.code === 1004) {
      await page.request.put(`${BASE}/api/profile`, {
        headers,
        data: {
          name: '冒烟验收',
          gender: '女',
          age: 28,
          height_cm: 163,
          weight_kg: 55,
          goal_code: 'maintain',
          activity_level: '轻度活动',
          conditions: {},
          allergies: []
        }
      })
    }
  } catch (e) {
    /* mock 后端可能没有 /profile；忽略 */
  }

  /* 清 mock 状态，保证空态可复现（仅 mock 有该接口） */
  await page.request.post(`${BASE}/api/__reset`, {
    headers: { Authorization: `Bearer ${authToken}` }
  })

  await page.goto(BASE, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('.msg.ai .greet-hi', { timeout: 15000 })
  await page.waitForSelector('.icon-sidebar .tool-icon', { timeout: 10000 })
  ok('首屏渲染：问候语 + 三栏布局')

  /* 开启新对话 → 欢迎页（与 main.html 一致） */
  await page.locator('.new-chat-btn').click()
  await page.waitForSelector('.welcome-screen', { timeout: 10000 })
  ok('开启新对话后展示欢迎页（对齐 main.html）')
  const chipTexts = await page.locator('.preset-chips-wrap .chip').allInnerTexts()
  if (chipTexts.length !== 5) throw new Error(`底部快捷应为 5 个（对齐 main.html），实际 ${chipTexts.length}`)
  ok('底部固定 5 个快捷（对齐 main.html）', chipTexts.join(' / '))
  await shot('01-welcome.png')

  /* 0. 四个面板的初始空态 */
  for (const key of ['grocery', 'current_plan', 'history', 'report']) {
    try {
      await page.locator(`.tool-icon[data-key="${key}"]`).click()
      await page.waitForSelector('.tool-panel .empty-state', { timeout: 8000 })
    } catch (e) {
      throw new Error(`面板 ${key} 初始空态异常：${e.message.split('\n')[0]}`)
    }
    await page.locator('.panel-close').first().click()
    await page.waitForTimeout(250)
  }
  await page.locator('.tool-icon', { hasText: '当前规划' }).click()
  await page.waitForTimeout(300)
  await shot('00-empty-panel.png')
  await page.locator('.panel-close').first().click()
  await page.waitForTimeout(250)
  ok('四个面板初始均为空态（1004 → 空态，不编数据）')

  /* 1. 底部快捷 chip → SSE 生成今日餐卡 */
  await page.locator('.preset-chips-wrap .chip').first().click()
  // 规则引擎生成本身受 DB 负载影响；Agent 调后端生成接口的超时是 120s，
  // 首位餐卡的等待必须覆盖它，否则会把「后端生成慢」误报成前端渲染失败。
  await page.waitForSelector('.meal-row', { timeout: 150000 })
  await page.waitForSelector('.recipe-card .card-sub', { timeout: 60000 })
  const mealRows = await page.locator('.meal-row').count()
  ok('对话 → 今日餐卡', `${mealRows} 行餐次`)
  await page.waitForTimeout(1500)
  await shot('02-day-plan.png')

  /* 2. 换一换（午餐） */
  const lastCard = page.locator('.recipe-card').last()
  const lunchRow = lastCard.locator('.meal-row').nth(1)
  const before = await lunchRow.locator('.meal-dish').innerText()
  await lunchRow.locator('.swap-btn').click()
  await page.waitForFunction(
    (prev) => {
      const cards = document.querySelectorAll('.recipe-card')
      const card = cards[cards.length - 1]
      const rows = card ? card.querySelectorAll('.meal-row') : []
      const dish = rows[1] && rows[1].querySelector('.meal-dish')
      return dish && dish.textContent.trim() !== prev
    },
    before,
    { timeout: 60000 }
  )
  const after = await page.locator('.recipe-card').last().locator('.meal-row').nth(1).locator('.meal-dish').innerText()
  ok('换候选 → 午餐菜品变化', before.slice(0, 16) + '… → ' + after.slice(0, 16) + '…')
  await shot('03-swapped.png')

  /* 3. 详细食谱弹窗 */
  await page.locator('.recipe-card').last().locator('.meal-row').first().click()
  await page.waitForSelector('.el-dialog', { timeout: 8000 })
  const dialogTitle = await page.locator('.el-dialog__title').innerText()
  await page.waitForTimeout(700)
  ok('单餐点击 → 详细食谱弹窗', dialogTitle)
  await shot('04-recipe-modal.png')
  // RecipeModal 无 footer 按钮（只有 ProfileModal / HistoryDetailModal 有），
  // 原写法 .el-dialog__footer button「关闭」会一直等不到元素；改为 ESC 关闭，等价且不依赖组件细节。
  await page.keyboard.press('Escape')
  await page.waitForTimeout(400)

  /* 4. 确认 → 面板同步 */
  const fixBtn = page.locator('.fix-btn:not([disabled])').last()
  await fixBtn.click()
  await page.waitForSelector('.status-tag.fixed', { timeout: 20000 })
  ok('确认当前方案 → 餐卡置为已生效')

  await page.locator('.tool-icon', { hasText: '当前规划' }).click()
  await page.waitForSelector('.tool-panel .plan-overview', { timeout: 10000 })
  const planTag = await page.locator('.tool-panel .plan-overview .type-tag').innerText()
  if (!planTag.includes('已生效')) throw new Error(`当前规划面板状态异常：${planTag}`)
  await page.waitForTimeout(400)
  ok('面板 · 当前规划显示服务端状态', planTag)
  await shot('05-panel-current.png')

  await page.locator('.tool-icon', { hasText: '食材清单' }).click()
  await page.waitForSelector('.tool-panel .grocery-item', { timeout: 12000 })
  const groceryCount = await page.locator('.tool-panel .grocery-item').count()
  const grocerySample = await page.locator('.tool-panel .grocery-item').first().innerText()
  await page.waitForTimeout(400)
  if (!/\d/.test(grocerySample)) throw new Error(`食材清单没有估算量：${grocerySample.replace(/\n/g, ' ')}`)
  ok('面板 · 食材清单有真实分组条目', `${groceryCount} 项 · ${grocerySample.replace(/\n/g, ' ')}`)
  await shot('06-panel-grocery.png')

  await page.locator('.tool-icon', { hasText: '膳食报告' }).click()
  await page.waitForSelector('.tool-panel .empty-state', { timeout: 12000 })
  // 空态 CTA 已从「生成本方案膳食报告」改为「生成周膳食报告」（ReportPanel 改版），按现文案例匹配
  await page.locator('.tool-panel .es-action', { hasText: '生成周膳食报告' }).click()
  // 报告面板改为「存档列表 + 详情弹窗」：生成后 week 存档落进列表，点开看宏量/趋势/微量/完整度
  await page.waitForSelector('.tool-panel .report-archive-item', { timeout: 60000 })
  const archiveCount = await page.locator('.tool-panel .report-archive-item').count()
  const firstBadge = await page.locator('.tool-panel .report-archive-item .ra-badge').first().innerText()
  if (!archiveCount) throw new Error('报告存档列表为空')
  await page.locator('.tool-panel .report-archive-item').first().click()
  await page.waitForSelector('.report-detail-modal .rp-section-title', { timeout: 10000 })
  await page.waitForSelector('.report-detail-modal .rp-trend', { timeout: 10000 })
  const trendBars = await page.locator('.report-detail-modal .rp-trend .rp-bar').count()
  if (!trendBars) throw new Error('报告详情未渲染每日热量趋势条')
  // 数据口径默认收起：有入口就先展开，再断言详情区（无口径内容时跳过）
  const qualityToggle = page.locator('.report-detail-modal .rc-foot-toggle')
  if (await qualityToggle.count()) {
    await qualityToggle.first().click()
    await page.waitForSelector('.report-detail-modal .rc-quality', { timeout: 10000 })
  }
  await page.waitForTimeout(400)
  ok('面板 · 膳食报告存档（列表 → 详情：宏量 + 趋势 + 微量 + 完整度）', `${archiveCount} 份 · 首条「${firstBadge}」· 趋势 ${trendBars} 天`)
  await shot('07-panel-report.png')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(400)

  await page.locator('.tool-icon', { hasText: '历史方案' }).click()
  await page.waitForSelector('.tool-panel .history-plan', { timeout: 10000 })
  const historyCount = await page.locator('.tool-panel .history-plan').count()
  await page.waitForTimeout(400)
  ok('面板 · 历史方案列表', `${historyCount} 份`)
  await shot('08-panel-history.png')

  await page.locator('.panel-close').first().click()
  await page.waitForTimeout(300)

  /* 4.1 为什么这样搭：done.sections 必须落到页面（IMP-021 / BUG-074），不能只剩引导语 */
  await say('为什么这样搭')
  await page.waitForSelector('.explain-section', { timeout: 60000 })
  const explainSections = await page.locator('.explain-section').count()
  const explainPoints = await page.locator('.explain-section .es-points li').count()
  if (!explainSections || !explainPoints) {
    throw new Error(`分节未渲染：sections=${explainSections} points=${explainPoints}`)
  }
  await page.locator('.explain-section .es-toggle').first().click()
  if (await page.locator('.explain-section .es-points').first().isVisible()) {
    throw new Error('点击分节标题后未收起')
  }
  await page.locator('.explain-section .es-toggle').first().click()
  await page.waitForTimeout(300)
  ok('为什么这样搭 → 结构化分节渲染（可折叠）', `${explainSections} 节 / ${explainPoints} 条要点`)
  await shot('09-explain-sections.png')

  /* 5. 周视图 / 单餐 / 就医提示 */
  await say('排一周食谱')
  await page.waitForSelector('.week-list .week-day', { timeout: 60000 })
  const weekDays = await page.locator('.week-list .week-day').count()
  await page.locator('.week-list .week-day').first().click()
  await page.waitForTimeout(600)
  ok('周视图：7 天折叠卡（首日展开）', `${weekDays} 天`)
  await shot('10-week-plan.png')

  await say('推荐一餐搭配')
  await page.waitForSelector('.cand-list .cand', { timeout: 60000 })
  const candCount = await page.locator('.cand-list .cand').count()
  await page.waitForTimeout(500)
  ok('单餐视图：多候选卡', `${candCount} 个候选`)
  await shot('11-single-meal.png')

  await say('最近总乏力掉发，缺什么营养')
  await page.waitForTimeout(1200)
  const symptomMsg = page.locator('.msg.ai').last()
  const aiText = await symptomMsg.innerText()
  // 医疗边界可能是正文里的「就医」，也可能是后端确定性下发的免责脚注；
  // 两者至少出现一个，不能依赖 LLM 每次都写同一句话。
  const hasDisclaimer = (await symptomMsg.locator('.msg-disclaimer').count()) > 0
  if (!/就医|不构成诊断|仅供参考|不替代/.test(aiText) && !hasDisclaimer) {
    throw new Error(`症状咨询缺少就医边界：${aiText.slice(0, 300).replace(/\n/g, ' ')}`)
  }
  ok('症状咨询：给出就医边界（v1.2 无 medical_hint artifact）')
  await shot('12-medical-hint.png')

  /* 5.1 对话里生成报告 → 右侧「膳食报告」面板必须能回看（不再是空态） */
  await say('生成周膳食报告')
  await page.waitForSelector('.report-card', { timeout: 60000 })
  const chatReportMeta = await page.locator('.report-card .rc-meta').last().innerText()
  if (!/\d{4}-\d{2}-\d{2}/.test(chatReportMeta)) throw new Error(`对话内报告卡缺日期区间：${chatReportMeta}`)
  ok('对话内报告卡带日期区间与餐数', chatReportMeta.replace(/\n/g, ' '))
  await page.locator('.tool-icon[data-key="report"]').click()
  await page.waitForFunction(() => !document.querySelector('.tool-panel .sk-wrap'), null, { timeout: 12000 })
  await page.waitForSelector('.tool-panel .report-archive-item', { timeout: 12000 })
  const archiveTitle = await page.locator('.tool-panel .report-archive-section-title').innerText()
  const archiveCount2 = await page.locator('.tool-panel .report-archive-item').count()
  if (archiveCount2 < 2) throw new Error(`对话生成的报告没有进存档：列表 ${archiveCount2} 份`)
  await page.locator('.tool-panel .report-archive-item').first().click()
  await page.waitForSelector('.report-detail-modal .rp-trend', { timeout: 10000 })
  const panelTrendBars = await page.locator('.report-detail-modal .rp-trend .rp-bar').count()
  const panelSummary = await page.locator('.report-detail-modal .rc-summary').innerText()
  if (!panelTrendBars) throw new Error('存档回看的报告没有趋势条')
  // 以报告头的「记录 N 餐」为准；旧的「已知 3 餐」文案已改版，且属于 .rc-quality 展开区
  if (!/记录\s*3\s*餐/.test(panelSummary)) throw new Error(`报告完整度与实际餐数不符：${panelSummary.replace(/\n/g, ' ')}`)
  await page.waitForTimeout(500)
  ok('对话生成报告 → 存档可回看且详情完整', `${archiveTitle} · 趋势 ${panelTrendBars} 天`)
  await shot('14-report-panel-after-gen.png')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(400)
  await page.locator('.panel-close').first().click()
  await page.waitForTimeout(300)

  /* 6. 轻量档案 */
  await page.locator('.user-profile-btn').click()
  await page.locator('.menu-item', { hasText: '个人档案' }).click()
  await page.waitForSelector('.profile-hero', { timeout: 8000 })
  const profileName = await page.locator('.ph-name').innerText()
  await page.waitForTimeout(700)
  ok('轻量档案弹窗（查看态）', profileName)
  await shot('09-profile.png')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(600)

  /* 6.5 空档案 → 编辑态全空 → 保存被必填校验拦下（仅 Mock 可清空档案） */
  {
    let isMock = false
    try {
      const res = await page.request.post(`${BASE}/api/__reset?profile=empty`, {
        headers: { Authorization: `Bearer ${authToken}` }
      })
      const j = await res.json()
      isMock = j?.code === 0
    } catch (e) {
      /* 非 Mock 后端没有 /__reset */
    }
    if (!isMock) {
      ok('空档案建档回归（跳过：当前不是 Mock 后端）')
    } else {
      try {
        await page.reload({ waitUntil: 'domcontentloaded' })
        await page.waitForSelector('.icon-sidebar .tool-icon', { timeout: 10000 })
        await page.locator('.user-profile-btn').click()
        await page.locator('.menu-item', { hasText: '个人档案' }).click()
        await page.waitForSelector('.profile-empty', { timeout: 8000 })
        const emptyTitle = await page.locator('.profile-empty .pe-title').innerText()
        if (!/还没有个人档案/.test(emptyTitle)) throw new Error(`空态文案不符：${emptyTitle}`)

        await page.locator('.profile-empty button', { hasText: '现在建档' }).click()
        // enterEdit 会先 await 档案加载再切编辑态，标题是异步变化的，必须等文本而不是等元素出现
        await page.waitForFunction(
          () => document.querySelector('.el-dialog__title')?.textContent?.trim() === '编辑档案',
          null,
          { timeout: 8000 }
        )

        const nums = page.locator('.el-dialog input[inputmode="numeric"], .el-dialog input[inputmode="decimal"]')
        if ((await nums.count()) !== 3) throw new Error('核心数字输入框数量不符')
        for (let i = 0; i < 3; i += 1) {
          const v = await nums.nth(i).inputValue()
          if (v !== '') throw new Error(`数字输入框应留空，实际为「${v}」`)
        }
        const align = await nums.first().evaluate((el) => getComputedStyle(el).textAlign)
        if (!['left', 'start'].includes(align)) throw new Error(`核心输入框应左对齐，实际 ${align}`)
        // 全角数字也应能输入并转成半角
        await nums.first().fill('')
        await nums.first().type('２６')
        if ((await nums.first().inputValue()) !== '26') throw new Error('全角数字未转半角')
        await nums.first().fill('') // 清回空值，继续验证五项必填拦截

        const age = page.locator('.pf-field-age input').first()

        // 非法字符：即时过滤 + 字段下方提示
        await age.click()
        await age.type('abc')
        if ((await age.inputValue()) !== '') throw new Error('年龄非法字符未被过滤')
        const illegal = await page.locator('.pf-field-age .field-error').innerText()
        if (!/只能输入整数/.test(illegal)) throw new Error(`非法字符提示不符：${illegal}`)
        await age.type('26')
        if (await page.locator('.pf-field-age .field-error').count()) throw new Error('合法输入后提示未清除')

        // 越界：失焦时给出具体范围
        await age.fill('300')
        await age.blur()
        const range = await page.locator('.pf-field-age .field-error').innerText()
        if (!/10–100/.test(range)) throw new Error(`年龄范围提示不符：${range}`)
        await age.fill('26')
        await age.blur()
        if (await page.locator('.pf-field-age .field-error').count()) throw new Error('合法年龄未清除提示')

        // 身高/体重最多一位小数
        const height = page.locator('.pf-field-height input').first()
        await height.fill('170.55')
        if ((await height.inputValue()) !== '170.5') throw new Error('身高未限制为一位小数')
        const heightErr = await page.locator('.pf-field-height .field-error').innerText()
        if (!/最多一位小数/.test(heightErr)) throw new Error(`身高小数提示不符：${heightErr}`)
        await height.fill('170.5')
        await height.blur()
        if (await page.locator('.pf-field-height .field-error').count()) throw new Error('合法身高未清除提示')
        await height.fill('')

        // 昵称字数计数
        const nick = page.locator('.pf-field-name input').first()
        await nick.fill('')
        await nick.type('一二三四五六七八九十十一')
        if ((await nick.inputValue()).length !== 10) throw new Error('昵称未按 10 字截断')
        const nickCount = await page.locator('.pf-field-name .el-input__count').innerText()
        if (!/10\s*\/\s*10/.test(nickCount)) throw new Error(`昵称计数不符：${nickCount}`)
        await nick.fill('')

        // 过敏原自定义项：重复 / 超长 / 成功添加
        const allergy = page.locator('.pf-field-allergies')
        await allergy.locator('.pill', { hasText: '花生' }).click()
        await allergy.locator('.pill-add').click()
        const pillInput = allergy.locator('.pill-input')
        await pillInput.fill('花生')
        await pillInput.press('Enter')
        const dup = await allergy.locator('.allergy-error').innerText()
        if (!/已在列表中/.test(dup)) throw new Error(`过敏原重复提示不符：${dup}`)
        await pillInput.fill('')
        await pillInput.pressSequentially('一二三四五六七八九十十一十二十三十四十五', { delay: 20 })
        if ((await pillInput.inputValue()).length !== 12) throw new Error('自定义过敏原未按 12 字截断')
        const capCount = await allergy.locator('.pill-count').innerText()
        if (!/12\s*\/\s*12/.test(capCount)) throw new Error(`过敏原计数不符：${capCount}`)
        await pillInput.fill('芝麻')
        if (!(await allergy.locator('.pill-confirm').count())) throw new Error('缺少「添加」确认按钮')
        await allergy.locator('.pill-confirm').click()
        await page.waitForTimeout(200)
        if (await allergy.locator('.allergy-error').count()) throw new Error('过敏原成功添加后提示未清除')
        if (!(await allergy.locator('.pill', { hasText: '芝麻' }).count())) throw new Error('自定义过敏原未加入')

        // 保存：区分「没填」与「填错」
        await age.fill('300')
        await page.locator('.el-dialog__footer button', { hasText: '保存' }).click()
        await page.waitForTimeout(400)
        const mixed = await page.locator('.el-dialog .form-error').innerText()
        if (!/请先补全/.test(mixed) || !/请检查：年龄/.test(mixed)) {
          throw new Error(`汇总文案不符：${mixed}`)
        }

        await age.fill('')
        await page.locator('.el-dialog__footer button', { hasText: '保存' }).click()
        await page.waitForTimeout(400)
        const missingOnly = await page.locator('.el-dialog .form-error').innerText()
        if (/请检查/.test(missingOnly)) throw new Error(`空值不应被判为格式错误：${missingOnly}`)
        const hl = await page.locator('.el-dialog .pf-hl').count()
        if (hl !== 5) throw new Error(`应有 5 个核心字段高亮，实际 ${hl}`)
        const stillEdit = await page.locator('.el-dialog__title').innerText()
        if (stillEdit !== '编辑档案') throw new Error('保存未被拦截，弹窗已退出编辑态')

        await shot('15-profile-empty-validation.png')
        ok('空档案 → 输入校验提示 → 保存区分缺失/填错', `高亮 ${hl} 项`)
      } catch (e) {
        fail('空档案建档回归', e)
      }
      // 恢复 demo 档案，避免影响后续手工演示
      await page.request.post(`${BASE}/api/__reset`, {
        headers: { Authorization: `Bearer ${authToken}` }
      })
    }
  }

  /* 6. 控制台无异常 */
  if (consoleErrors.length) {
    throw new Error(`控制台报错 ${consoleErrors.length} 条：${consoleErrors.slice(0, 3).join(' | ')}`)
  }
  ok('控制台无 JS 报错')
} catch (e) {
  fail('UI 冒烟', e)
  try {
    await shot('99-failure.png')
  } catch (err) {
    /* 截图失败忽略 */
  }
} finally {
  await browser.close()
}

console.log(`\n结果：通过 ${passed} 项，失败 ${failures.length} 项；截图在 docs/screenshots/`)
if (failures.length) process.exit(1)
console.log('UI 链路 OK：空态 → 生成 → 换候选 → 食谱弹窗 → 确认 → 四面板 → 周视图/单餐/就医 → 档案\n')
