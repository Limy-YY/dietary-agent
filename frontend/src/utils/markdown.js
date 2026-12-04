import MarkdownIt from 'markdown-it'

// html:false —— 原始 HTML 一律转义，防止 LLM 输出注入脚本/标签（XSS）。
// linkify:true —— 裸 URL 自动变链接；breaks:true —— 换行转 <br>，匹配模型输出的多行正文。
const md = new MarkdownIt({ html: false, linkify: true, breaks: true })
// 开启 GFM 表格 / 删除线（markdown-it 的 default 预设已含，这里显式声明以防预设变动）。
md.enable(['table', 'strikethrough'])

// F5（IMP-063）：外链新标签打开并带 noopener/noreferrer，防止 LLM 输出的链接把当前页顶走；
// 页内锚点（# 开头）不套 target=_blank。
const defaultLinkOpen = md.renderer.rules.link_open
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const href = tokens[idx].attrGet('href') || ''
  if (/^https?:\/\//i.test(href)) {
    tokens[idx].attrSet('target', '_blank')
    tokens[idx].attrSet('rel', 'noopener noreferrer')
  }
  return defaultLinkOpen ? defaultLinkOpen(tokens, idx, options, env, self) : self.renderToken(tokens, idx, options)
}

// P0：只放行 <small> 作为免责/口径小字，其余 HTML 继续转义。
// 不用 html:true，避免 LLM 输出任意标签（script / img onerror）造成 XSS。
// 插在 html_inline 之前：代码块、链接、强调等先处理，避免误伤。
const SMALL_OPEN = /^<small(?:\s[^>]*)?>/i
const SMALL_CLOSE = /^<\/small\s*>/i

md.inline.ruler.before('html_inline', 'md_small', (state, silent) => {
  const rest = state.src.slice(state.pos)
  const open = SMALL_OPEN.exec(rest)
  const close = open ? null : SMALL_CLOSE.exec(rest)
  if (!open && !close) return false

  if (open) {
    if (!silent) state.push('md_small_open', 'small', 1)
    state.pos += open[0].length
    state.__mdSmallDepth = (state.__mdSmallDepth || 0) + 1
    return true
  }

  // 没有配对的 <small> 时，</small> 保持普通文本（继续转义），不破坏 token 层级
  if (!(state.__mdSmallDepth > 0)) return false
  state.__mdSmallDepth -= 1
  if (!silent) state.push('md_small_close', 'small', -1)
  state.pos += close[0].length
  return true
})

// 属性一律丢弃，只保留统一的 class，避免模型输出 class/style 干扰现有样式
md.renderer.rules.md_small_open = () => '<small class="md-disclaimer">'
md.renderer.rules.md_small_close = () => '</small>'

// 模型漏写 </small> 时补齐闭合：inline 规则按段落推进，未闭合的 open 会留在该 inline
// 的最后，浏览器随即把后续同级节点全收进 small，整段正文变灰。这里在 inline 解析后按
// 「每个 inline token 内 open/close 配平」补 close token；跨段落的孤立 </small> 仍按文本转义。
md.core.ruler.push('md_small_balance', (state) => {
  for (const token of state.tokens) {
    if (token.type !== 'inline' || !token.children) continue
    let depth = 0
    for (const child of token.children) {
      if (child.type === 'md_small_open') depth += 1
      else if (child.type === 'md_small_close') depth -= 1
    }
    for (; depth > 0; depth -= 1) {
      token.children.push(new state.Token('md_small_close', 'small', -1))
    }
  }
  return true
})

// LLM 常把表格写成「制表符分隔」而不是 GFM 的「| … | … |」；这里把连续的制表符行转成竖线表格。
function normalizeTables(text) {
  const lines = text.split('\n')
  const out = []
  let i = 0
  while (i < lines.length) {
    if (!lines[i].includes('\t')) {
      out.push(lines[i])
      i++
      continue
    }
    // 收集连续含制表符的行，作为一个表格（至少表头 + 1 行数据才转换，避免误伤普通文本）
    const run = []
    while (i < lines.length && lines[i].includes('\t')) {
      run.push(lines[i].split('\t').map((c) => c.trim()))
      i++
    }
    if (run.length < 2) {
      for (const r of run) out.push(r.join(' '))
      continue
    }
    const cols = Math.max(...run.map((r) => r.length))
    const cell = (c) => (c == null ? '' : String(c)).replace(/\|/g, '\\|')
    const row = (r) => '| ' + Array.from({ length: cols }, (_, j) => cell(r[j])).join(' | ') + ' |'
    out.push(row(run[0]))
    out.push('|' + Array.from({ length: cols }, () => '---').join('|') + '|')
    for (const r of run.slice(1)) out.push(row(r))
  }
  return out.join('\n')
}

// LLM 常输出「裸小节标题行（如 能量）+ 连续空行 + 独立短段落」，渲染成一片稀疏的 <p>。
// 这里做确定性收拢：压掉连续空行、去行尾空格，并把「独占一行」的小节标题提升为 markdown 标题，
// 让层级在前端兜底成立，不依赖模型当天是否遵守排版要求。
const H2_HEADINGS = new Set(['为什么这样搭', '搭配依据', '搭配理由'])
const H3_HEADINGS = new Set([
  '能量', '蛋白', '蛋白质', '脂肪', '碳水', '碳水化合物',
  '微量', '微量元素', '维生素', '矿物质', '膳食纤维', '结构', '油盐', '总结',
  '好在哪', '三餐怎么搭', '要注意',
])

// 标题 → 图标：前端确定性加图标，不依赖 LLM 输出 emoji（模型输出不稳定、易漏易乱）。
const HEADING_ICONS = {
  '为什么这样搭': '🧭', '搭配依据': '🧭', '搭配理由': '🧭',
  '好在哪': '✨', '三餐怎么搭': '📋', '要注意': '⚠️',
  '能量': '🍚', '蛋白': '🥚', '蛋白质': '🥚',
  '脂肪': '🥑', '碳水': '🍞', '碳水化合物': '🍞',
  '微量': '🥦', '微量元素': '🥦', '维生素': '🥦', '矿物质': '🥦',
  '膳食纤维': '🌾', '结构': '🍱', '油盐': '🧂', '总结': '📌',
}

// 标题装饰：命中图标表时加 emoji；不自动编号（编号会让 h3 看起来像列表项，
// 削弱与正文的层级差）。emoji 由前端确定性生成，不依赖 LLM 输出。
function normalizeSpacing(text) {
  const out = []
  for (const raw of String(text).split('\n')) {
    const line = raw.replace(/[ \t]+$/, '') // 去行尾空格，防「两个空格+换行」触发硬换行 <br>
    const t = line.trim()
    let processed = line
    if (t && !t.startsWith('#')) {
      if (H2_HEADINGS.has(t)) processed = '## ' + t
      else if (H3_HEADINGS.has(t)) processed = '### ' + t
    }
    const m = processed.match(/^(#{1,4})\s*(.+?)\s*$/)
    if (m) {
      const text = m[2]
      const icon = HEADING_ICONS[text] ? `${HEADING_ICONS[text]} ` : ''
      if (icon) processed = `${m[1]} ${icon}${text}`
    }
    out.push(processed)
  }
  // 连续 3 个及以上换行压成 1 个空行（段间隔）；2 个换行保持正常段落分隔。
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim()
}

// F5（IMP-063）：正文引用 [n] → 上标锚点。
// 只转换「文本 token」里的 [n]，代码块 / [n](url) 链接不误伤；命中上限由 env.citeMax 控制，
// 超过本轮结构化来源数量时保持纯文本，不臆造可点引用。
const CITATION_MAX_DIGITS = 3

md.inline.ruler.before('link', 'citation_ref', (state, silent) => {
  const start = state.pos
  const src = state.src
  if (src.charCodeAt(start) !== 0x5b /* [ */) return false

  let pos = start + 1
  let digits = ''
  while (pos < state.posMax) {
    const code = src.charCodeAt(pos)
    if (code < 0x30 || code > 0x39) break
    digits += src[pos]
    pos += 1
  }

  if (!digits || digits.length > CITATION_MAX_DIGITS) return false
  if (pos >= state.posMax || src.charCodeAt(pos) !== 0x5d /* ] */) return false

  const n = Number(digits)
  if (!n) return false

  const after = pos + 1
  // [n](url) 是 markdown 链接语法，交回 link 规则，不把链接文字当引用
  if (after < state.posMax && src.charCodeAt(after) === 0x28 /* ( */) return false

  const max = Number(state.env?.citeMax || 0)
  if (n > max) {
    // 有来源但编号不在本轮资料列表内（常见于模型把 doc_id 当引用号，如 [15]）：
    // 直接吞掉，避免把无法溯源的编号暴露给用户；无来源时保持原文。
    if (max > 0) {
      if (!silent) {
        const token = state.push('citation_invalid', '', 0)
        token.content = ''
      }
      state.pos = after
      return true
    }
    return false
  }

  const env = state.env || (state.env = {})
  if (!env.__citeCounts) env.__citeCounts = Object.create(null)
  // occurrence 始终按原文出现次数递增（含同一句的重复标注），与 Agent 的 scan 保持一致
  env.__citeCounts[n] = (env.__citeCounts[n] || 0) + 1
  const occurrence = env.__citeCounts[n]

  // 同一句（。！？!?\n 之间）内同一来源只渲染第一次，避免「分句各标一次」的视觉重复；
  // 但计数仍递增，后续句子的 occurrence 不会串位。
  const sentenceKey = Math.max(
    src.lastIndexOf('。', start),
    src.lastIndexOf('！', start),
    src.lastIndexOf('？', start),
    src.lastIndexOf('!', start),
    src.lastIndexOf('?', start),
    src.lastIndexOf('\n', start)
  )
  if (env.__citeSentenceKey !== sentenceKey) {
    env.__citeSentenceKey = sentenceKey
    env.__citeSeen = new Set()
  }
  if (!env.__citeSeen) env.__citeSeen = new Set()
  if (env.__citeSeen.has(n)) {
    if (!silent) {
      const token = state.push('citation_duplicate', '', 0)
      token.content = ''
    }
    state.pos = after
    return true
  }
  env.__citeSeen.add(n)

  if (!silent) {
    // citeMap：检索原编号 → 展示编号（按首次引用顺序重排，避免 1、2、4 断档）
    const citeMap = env.citeMap
    const displayN = citeMap && typeof citeMap.get === 'function' ? (citeMap.get(n) ?? n) : n
    const token = state.push('citation_ref', '', 0)
    token.content = String(displayN)
    token.meta = { n, displayN, occurrence }
  }
  state.pos = after
  return true
})

md.renderer.rules.citation_ref = (tokens, idx) => {
  const n = tokens[idx].meta?.n ?? tokens[idx].content
  const displayN = tokens[idx].meta?.displayN ?? n
  const occurrence = tokens[idx].meta?.occurrence ?? 1
  return `<sup class="cite-ref" data-cite="${n}" data-occurrence="${occurrence}" tabindex="0" role="button" aria-label="引用 ${displayN}">${displayN}</sup>`
}

// 超出本轮来源数量的编号（如模型误用 doc_id 的 [15]）不渲染
md.renderer.rules.citation_invalid = () => ''
// 同一句内同一来源的重复标注不渲染（occurrence 仍按原文计数）
md.renderer.rules.citation_duplicate = () => ''

export function renderMarkdown(text, env = {}) {
  if (!text) return ''
  return md.render(normalizeTables(normalizeSpacing(String(text))), env)
}
