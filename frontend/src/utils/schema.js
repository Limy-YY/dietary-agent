/**
 * schema 适配层（v1.2）：唯一字段源为《Agent 输出契约 v1.2》。
 * 上游 payload → 渲染视图模型（视图模型只做展示派生，不补算营养数值）。
 * 数值铁律：null = 未知，视图里保留 null，由组件渲染「—」/「暂无数据」。
 */

export function pick(obj, ...keys) {
  if (!obj || typeof obj !== 'object') return undefined
  for (const k of keys) {
    if (obj[k] !== undefined && obj[k] !== null && obj[k] !== '') return obj[k]
  }
  return undefined
}

/** 只接受确实存在的数值，null / 缺字段 / 空串都返回 null，绝不回落 0 */
export function numOrNull(v) {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

export function arr(v) {
  return Array.isArray(v) ? v : []
}

export function str(v, fallback = '') {
  return typeof v === 'string' ? v : v == null ? fallback : String(v)
}

export function fmtNum(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return String(n)
}

export function fmtPct(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return `${Math.round(n * 10) / 10}%`
}

/* 热量（kcal）统一保留 1 位小数 */
export function fmtKcal(v) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return n.toFixed(1)
}

/** 从 URL 抽取域名（无协议时补全再解析），抽不出来返回空串 */
export function domainOfUrl(url) {
  const u = String(url || '').trim()
  if (!u) return ''
  try {
    const host = new URL(/^https?:\/\//i.test(u) ? u : `https://${u}`).hostname
    return host.replace(/^www\./, '')
  } catch (e) {
    return ''
  }
}

/** 缺乏后果归一化：deficiency 可能是对象 {possible_manifestations, interpretation}，也可能是 JSON 字符串 */
function normalizeDeficiency(raw) {
  let d = raw
  if (typeof d === 'string') {
    try { d = JSON.parse(d) } catch { d = {} }
  }
  if (!d || typeof d !== 'object') d = {}
  const items = arr(d.possible_manifestations).map((x) => str(x)).filter(Boolean)
  const note = str(d.interpretation, '').trim()
  return { items, note }
}

/** 营养提示引用来源归一化：优先 references[]，兼容旧 source 字符串 + source_url */
function normalizeTipReferences(t) {
  const raw = arr(pick(t, 'references'))
  const refs = raw
    .map((r) => {
      if (typeof r === 'string') {
        const label = r.trim()
        return label ? { label, title: '', url: '' } : null
      }
      if (!r || typeof r !== 'object') return null
      const label = str(pick(r, 'label', 'name', 'source'), '').trim()
      if (!label) return null
      return {
        label,
        title: str(pick(r, 'title', 'description'), ''),
        url: str(pick(r, 'url', 'source_url'), '')
      }
    })
    .filter(Boolean)
  if (refs.length) return refs
  const source = str(pick(t, 'source', 'source_name'), '')
  if (!source) return []
  const url = str(pick(t, 'source_url'), '')
  const parts = source.split('/').map((s) => s.trim()).filter(Boolean)
  return parts.map((label, i) => ({
    label,
    title: '',
    url: i === parts.length - 1 ? url : ''
  }))
}

/** F9/B2：营养提示归一化。兼容旧字符串数组与 {title,text,source}；保留 function/deficiency/sources 结构化分段，text 作兜底 */
export function normalizeNutritionTips(list) {
  return arr(list)
    .map((t) => {
      if (t == null) return null
      if (typeof t === 'string') {
        const text = t.trim()
        return text ? { title: '', headline: '', text, source: '', source_url: '', references: [], function: [], deficiency: { items: [], note: '' }, sources: [], food_sources: [], status: '', coverage_pct: null, daily_amount: null, reference_value: null, reference_type: '', age_group: '', unit: '' } : null
      }
      const title = str(pick(t, 'title', 'nutrient', 'name', 'name_zh'), '')
      const headline = str(pick(t, 'headline'), '')
      const text = str(pick(t, 'text', 'advice', 'content', 'message'), '').trim()
      const source = str(pick(t, 'source', 'source_name'), '')
      const fn = arr(pick(t, 'function')).map((x) => str(x)).filter(Boolean)
      const deficiency = normalizeDeficiency(pick(t, 'deficiency'))
      const foodSources = arr(pick(t, 'food_sources', 'sources')).map((x) => str(x)).filter(Boolean)
      const structured = fn.length || deficiency.items.length || deficiency.note || foodSources.length
      if (!text && !headline && !structured) return null
      return {
        title,
        headline,
        text,
        source,
        source_url: str(pick(t, 'source_url'), ''),
        references: normalizeTipReferences(t),
        function: fn,
        deficiency,
        sources: foodSources,
        food_sources: foodSources,
        status: str(pick(t, 'status'), ''),
        coverage_pct: numOrNull(pick(t, 'coverage_pct')),
        daily_amount: numOrNull(pick(t, 'daily_amount')),
        reference_value: numOrNull(pick(t, 'reference_value')),
        reference_type: str(pick(t, 'reference_type'), ''),
        age_group: str(pick(t, 'age_group'), ''),
        unit: str(pick(t, 'unit'), '')
      }
    })
    .filter(Boolean)
}

const QUOTE_MATCHES = new Set(['claim', 'query', 'snippet', 'reference', 'notice', 'food'])

/** 引用摘录归一化：未知 match 降级为 snippet，不把未识别状态说成“精确匹配” */
function normalizeQuote(q) {
  if (q == null || typeof q !== 'object') return null
  const quote = str(pick(q, 'quote'), '')
  if (!quote) return null
  const match = str(pick(q, 'match'), 'snippet')
  return {
    occurrence: numOrNull(pick(q, 'occurrence')),
    quote,
    locator: str(pick(q, 'locator'), ''),
    match: QUOTE_MATCHES.has(match) ? match : 'snippet'
  }
}

function normalizeReference(ref) {
  if (ref == null || typeof ref !== 'object') return null
  const headline = str(pick(ref, 'headline'), '')
  if (!headline && pick(ref, 'value') == null) return null
  return {
    nutrient_id: str(pick(ref, 'nutrient_id'), ''),
    name_zh: str(pick(ref, 'name_zh'), ''),
    unit: str(pick(ref, 'unit'), ''),
    age_group: str(pick(ref, 'age_group'), ''),
    sex: str(pick(ref, 'sex'), ''),
    reference_type: str(pick(ref, 'reference_type'), ''),
    value: numOrNull(pick(ref, 'value')),
    ul: numOrNull(pick(ref, 'ul')),
    headline
  }
}

/** IMP-088：食材成分归一化；display 已由后端按「宏量 / 矿物质与维生素」分好组 */
function normalizeFood(food) {
  if (food == null || typeof food !== 'object') return null
  const headline = str(pick(food, 'headline'), '')
  const display = arr(pick(food, 'display'))
    .map((d) => {
      const label = str(pick(d, 'label'), '')
      const value = numOrNull(pick(d, 'value'))
      if (!label || value == null) return null
      return {
        key: str(pick(d, 'key'), ''),
        label,
        value,
        unit: str(pick(d, 'unit'), ''),
        group: str(pick(d, 'group'), 'micro')
      }
    })
    .filter(Boolean)
  if (!headline && !display.length) return null
  return {
    food_id: str(pick(food, 'food_id'), ''),
    name: str(pick(food, 'name'), ''),
    state: str(pick(food, 'state'), ''),
    basis: str(pick(food, 'basis'), ''),
    headline,
    edible_portion_pct: numOrNull(pick(food, 'edible_portion_pct')),
    data_quality: str(pick(food, 'data_quality'), ''),
    source_url: str(pick(food, 'source_url'), ''),
    display,
    missing_labels: arr(pick(food, 'missing_labels')).map((x) => str(x)).filter(Boolean)
  }
}

/** F5（IMP-063）：结构化引用归一化，供正文上标 / 悬浮气泡 / 来源卡使用 */
export function normalizeSources(list) {
  return arr(list)
    .map((s, i) => {
      if (s == null || typeof s !== 'object') return null
      const url = str(pick(s, 'url', 'source_url', 'link'), '')
      const seen = new Set()
      const quotes = arr(pick(s, 'quotes'))
        .map(normalizeQuote)
        .filter(Boolean)
        .sort((a, b) => (a.occurrence || 0) - (b.occurrence || 0))
        .filter((q) => {
          if (q.occurrence == null) return true
          if (seen.has(q.occurrence)) return false
          seen.add(q.occurrence)
          return true
        })
      return {
        id: str(pick(s, 'id', 'source_id', 'doc_id'), String(i + 1)),
        title: str(pick(s, 'title'), ''),
        source: str(pick(s, 'source', 'publisher'), ''),
        // 文号（DG-2022 / DRIs 2023 / NHC-CKD-2023）：无 URL 时用作来源的可信标识
        source_id: str(pick(s, 'source_id'), ''),
        url,
        snippet: str(pick(s, 'snippet', 'content', 'summary'), ''),
        domain: str(pick(s, 'domain'), '') || domainOfUrl(url),
        kind: str(pick(s, 'kind'), ''),
        quotes,
        fallback_quote: normalizeQuote(pick(s, 'fallback_quote')),
        reference: normalizeReference(pick(s, 'reference')),
        food: normalizeFood(pick(s, 'food'))
      }
    })
    .filter(Boolean)
}

/**
 * A12（IMP-021）：结构化分节归一化。
 * 契约：`sections: [{title: string, points: string[]}]`；一旦下发，前端必须渲染，不得静默丢弃。
 * 兼容 points 元素为 `{text|content|label}`；空标题、空要点的小节丢弃，无内容返回 []。
 */
export function normalizeSections(list) {
  return arr(list)
    .map((s) => {
      if (typeof s === 'string') {
        const title = s.trim()
        return title ? { title, points: [] } : null
      }
      if (!s || typeof s !== 'object') return null
      const title = str(pick(s, 'title', 'heading', 'name'), '').trim()
      const points = arr(pick(s, 'points', 'items', 'bullets'))
        .map((p) =>
          typeof p === 'string'
            ? p.trim()
            : str(pick(p, 'text', 'content', 'label'), '').trim()
        )
        .filter(Boolean)
      if (!title && !points.length) return null
      return { title: title || '说明', points }
    })
    .filter(Boolean)
}

/* ---------- 枚举展示（只做中文标签，不承载业务映射表） ---------- */

const MEAL_LABELS = { 早: '早餐', 午: '午餐', 晚: '晚餐' }
const MEAL_TIMES = { 早: '07:30', 午: '12:00', 晚: '18:30' }
const MEAL_COLORS = { 早: '#e8942c', 午: '#4a7c59', 晚: '#3b7fd4' }
const PLAN_TYPES = { 餐: 'meal', 日: 'day', 多日: 'multi', 周: 'week', 自定义: 'custom' }
const PLAN_TITLES = { 餐: '一餐搭配', 日: '一日三餐', 多日: '多日方案', 周: '一周食谱', 自定义: '自定义方案' }
export const STATUS_LABELS = { draft: '草稿', candidates: '待确认', fixed: '已生效', superseded: '已取代' }

export const GOAL_LABELS = {
  maintain: '维持',
  fat_loss: '减脂',
  muscle_gain: '增肌',
  glucose_control: '控糖',
  digestive_health: '改善肠胃'
}

export function goalLabel(code) {
  return (code && GOAL_LABELS[code]) || ''
}

export function planTypeKey(v) {
  return PLAN_TYPES[v] || 'day'
}

export function planTypeTitle(v) {
  return PLAN_TITLES[v] || '膳食方案'
}

export function mealLabel(v) {
  return MEAL_LABELS[v] || str(v, '餐次')
}

/* ---------- 菜品 / 候选 / 餐位 ---------- */

/**
 * 份量描述去重：后端 portion_text 形如「1份（约2个蛋；配方用量：番茄120g、鸡蛋100g）」，
 * 其中「配方用量：…」枚举与下方「食材」清单重复，展示时只保留「N份」与实用比喻（如「约2个蛋」）。
 */
function cleanPortion(text) {
  if (!text) return text
  return text
    .replace(/；?配方用量：[^）]*/, '')
    .replace(/（）/, '')
}

function dishView(d) {
  const estimated = numOrNull(pick(d, 'estimated_g'))
  return {
    dish_id: str(pick(d, 'dish_id'), ''),
    name: str(pick(d, 'name'), '未命名菜品'),
    role: str(pick(d, 'role'), ''),
    amount: cleanPortion(str(pick(d, 'portion_text'), '')) || (estimated === null ? '—' : `约 ${estimated} g`),
    kcal: null,
    // 做法要点：method_override（换做法覆盖）优先，缺省回落到 core.dish 的 method_text
    tip: str(pick(d, 'method_override', 'method_text'), ''),
    ingredients: arr(pick(d, 'ingredients')),
    steps: arr(pick(d, 'steps')),
    display_order: numOrNull(pick(d, 'display_order')) || 0
  }
}

function candidateView(c, i) {
  const dishes = arr(c && c.dishes).map(dishView)
  const macro = (c && c.macro_estimate) || {}
  const oilSalt = (c && c.oil_salt_estimate) || {}
  return {
    candidate_id: str(pick(c, 'candidate_id'), `c${i}`),
    rank: numOrNull(pick(c, 'rank')) || i + 1,
    name: dishes.map((d) => d.name).join(' + ') || `候选 ${i + 1}`,
    kcal: numOrNull(pick(macro, 'kcal')),
    protein_g: numOrNull(pick(macro, 'protein_g')),
    fat_g: numOrNull(pick(macro, 'fat_g')),
    carb_g: numOrNull(pick(macro, 'carb_g')),
    fiber_g: numOrNull(pick(macro, 'fiber_g')),
    desc: str(pick(c, 'why_text'), ''),
    reason_codes: arr(pick(c, 'reason_codes')),
    oil_g: numOrNull(pick(oilSalt, 'oil_g')),
    salt_g: numOrNull(pick(oilSalt, 'salt_g')),
    advice: str(pick(c, 'eating_order_advice'), ''),
    dishes
  }
}

/**
 * v1.2 MealCard slot → 视图 slot
 * slot: meal_slot_id / slot_date / meal_type / display_order / target_macro /
 *       selected_candidate_id / candidates[]
 */
export function normalizeSlot(slot) {
  const s = slot || {}
  const candidates = arr(s.candidates).map(candidateView)
  const selectedId = pick(s, 'selected_candidate_id')
  const selected =
    candidates.find((c) => String(c.candidate_id) === String(selectedId)) || candidates[0] || null
  const target = s.target_macro || {}
  const dishes = selected ? selected.dishes : []
  const meal = str(pick(s, 'meal_type'), '午')
  return {
    slot_id: str(pick(s, 'meal_slot_id', 'slot_id'), ''),
    meal_type: meal,
    label: mealLabel(meal),
    time: MEAL_TIMES[meal] || '',
    color: MEAL_COLORS[meal] || 'var(--brand)',
    slot_date: str(pick(s, 'slot_date'), ''),
    display_order: numOrNull(pick(s, 'display_order')) || 0,
    kcal: selected ? selected.kcal : null,
    target_kcal: numOrNull(pick(target, 'kcal')),
    protein_g: selected ? selected.protein_g : null,
    oil_g: selected ? selected.oil_g : null,
    salt_g: selected ? selected.salt_g : null,
    dishes,
    dish_text: dishes.map((d) => d.name).join(' + '),
    dish_count: numOrNull(pick(s, 'dish_count')) || dishes.length,
    candidates,
    selected_candidate_id: selected ? selected.candidate_id : '',
    micro: []
  }
}

function sortSlots(slots) {
  return slots.slice().sort((a, b) => {
    if (a.slot_date !== b.slot_date) return a.slot_date < b.slot_date ? -1 : 1
    return a.display_order - b.display_order
  })
}

function sumKnown(list) {
  const nums = list.filter((v) => v !== null && v !== undefined && Number.isFinite(Number(v)))
  if (!nums.length) return null
  return nums.reduce((s, v) => s + Number(v), 0)
}

function sumComplete(list) {
  return list.length && list.every((v) => v != null && Number.isFinite(Number(v)))
    ? Math.round(list.reduce((s, v) => s + Number(v), 0) * 10) / 10
    : null
}

function weekdayOf(iso) {
  if (!iso) return ''
  const d = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(d.getTime())) return ''
  return ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
}

function mdOf(iso) {
  return iso ? iso.slice(5) : ''
}

function todayIso() {
  const d = new Date()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

function dayLabelOf(iso) {
  if (!iso) return ''
  if (iso === todayIso()) return '今天'
  return weekdayOf(iso)
}

/** ISO 日期相对今天的中文标签（今天/明天/后天/昨天/前天），超出范围返回空串。 */
function relativeDay(iso) {
  if (!iso) return ''
  const d = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(d.getTime())) return ''
  const t = new Date()
  t.setHours(0, 0, 0, 0)
  const diff = Math.round((d - t) / 86400000)
  return { 0: '今天', 1: '明天', 2: '后天', '-1': '昨天', '-2': '前天' }[diff] || ''
}

/**
 * 方案日期标签：单日「明天 · 12-05」，多日「明天 · 12-05 ~ 12-11」。
 * 卡片/右侧面板共用，禁止再对任意单日方案写死「今日」（BUG-083）。
 */
export function planDateLabel(start, end) {
  if (!start) return ''
  const head = relativeDay(start) || weekdayOf(start)
  const tail = end && end !== start ? `${mdOf(start)} ~ ${mdOf(end)}` : mdOf(start)
  return head ? `${head} · ${tail}` : tail
}

/** 按真实起止日期生成方案标题；无日期时才回退静态类型名。 */
export function planTitleFor(planType, start, end) {
  if (start && (planType === '日' || planType === '餐')) {
    const head = relativeDay(start) || weekdayOf(start)
    const kind = planType === '日' ? '三餐' : '一餐'
    const emoji = planType === '日' ? '🗓️' : '🍱'
    return `${emoji} ${head}${kind} · ${mdOf(start)}`
  }
  return PLAN_TITLES[planType] || '膳食方案'
}

function groupDays(slots) {
  const map = new Map()
  slots.forEach((s) => {
    if (!map.has(s.slot_date)) map.set(s.slot_date, [])
    map.get(s.slot_date).push(s)
  })
  return [...map.entries()].map(([iso, list]) => ({
    date: mdOf(iso),
    iso,
    weekday: weekdayOf(iso),
    is_today: iso === todayIso(),
    kcal: sumComplete(list.map((s) => s.kcal)),
    target_kcal: sumComplete(list.map((s) => s.target_kcal)),
    slots: sortSlots(list)
  }))
}

/* ---------- MealCard ---------- */

export function normalizeMealCard(payload) {
  const p = payload || {}
  const planType = str(pick(p, 'plan_type'), '日')
  const start = str(pick(p, 'start_date'), '')
  const end = str(pick(p, 'end_date'), '')
  const slots = arr(p.slots).map(normalizeSlot)
  const days = groupDays(slots)
  return {
    type: 'meal_card',
    raw_id: str(pick(p, 'meal_plan_id'), ''),
    display_index: numOrNull(pick(p, 'display_index')),
    plan_type: planType,
    plan_key: planTypeKey(planType),
    scope: planTypeKey(planType),
    scope_label: planTypeTitle(planType),
    // 优先用 Agent 下发的真实日期标题；缺省时按 start/end 推导，绝不写死「今日」（BUG-083）。
    title: str(pick(p, 'title'), '') || planTitleFor(planType, start, end),
    date_label: str(pick(p, 'date_label'), '') || planDateLabel(start, end),
    status: str(pick(p, 'status'), 'draft'),
    status_label: STATUS_LABELS[str(pick(p, 'status'), 'draft')] || '草稿',
    is_executed: Boolean(pick(p, 'is_executed')),
    start_date: start,
    end_date: end,
    range_text: start && end ? `${start} ~ ${end}` : '',
    goal_code: str(pick(p, 'goal_code'), ''),
    goal_energy_kcal: numOrNull(pick(p, 'goal_energy_kcal')),
    macro_ratio: p.macro_ratio || null,
    // F7（IMP-076）：副标题合计改用各餐实际选中热量求和，与全天目标天然不同；
    // 任一餐实际热量缺失则省略「本方案合计」段，不回落 0。
    subtitle: planType === '餐'
      ? `本餐目标 ${fmtKcal(slots[0]?.target_kcal)} kcal · 单餐候选`
      : (() => {
          const goal = numOrNull(pick(p, 'goal_energy_kcal'))
          const actualKcal = sumComplete(slots.map((s) => s.kcal))
          const parts = []
          if (goal !== null) {
            parts.push(`全天目标 ${fmtKcal(goal)} kcal${days.length > 1 ? `（共 ${days.length} 天）` : ''}`)
          }
          if (actualKcal !== null) parts.push(`本方案合计 ${fmtKcal(actualKcal)} kcal`)
          return parts.join(' · ')
        })(),
    slots,
    days,
    reason: str(pick(p, 'why_summary'), ''),
    reference_hints: arr(pick(p, 'reference_hints')),
    data_quality_notes: arr(pick(p, 'data_quality_notes'))
  }
}

/* ---------- CurrentPlan ---------- */

export function normalizeCurrentPlan(payload) {
  const p = payload || {}
  // 真后端 /meal-plan/current 返回 _serialize_plan（无 has_plan 字段），以 meal_plan_id 判有无方案
  const hasPlan = pick(p, 'meal_plan_id') != null
  if (!hasPlan) {
    return { type: 'current_plan', has_plan: false, plan: null }
  }
  const planType = str(pick(p, 'plan_type'), '日')
  const start = str(pick(p, 'start_date'), '')
  const end = str(pick(p, 'end_date'), '')
  const slots = arr(p.slots).map((s) => {
    // 真后端：槽位带 candidates → 走标准 normalizeSlot（含菜名/热量）
    if (arr(s.candidates).length) return normalizeSlot(s)
    // 旧 Mock 扁平结构（dish_names/dish_ids/kcal），保留兼容，待 Mock 对齐后端结构后删除
    const view = normalizeSlot({ ...s, candidates: [] })
    const names = arr(pick(s, 'dish_names')).map((n) => str(n))
    const kcal = numOrNull(pick(s, 'kcal'))
    return {
      ...view,
      kcal,
      dishes: names.map((name, i) => ({
        dish_id: str(arr(pick(s, 'dish_ids'))[i], ''),
        name,
        role: '',
        amount: '',
        kcal: null,
        tip: '',
        steps: []
      })),
      dish_text: names.join(' + '),
      dish_count: names.length
    }
  })
  const days = groupDays(slots)
  return {
    type: 'current_plan',
    has_plan: true,
    plan: {
      has_plan: true,
      plan_id: str(pick(p, 'meal_plan_id'), ''),
      plan_type: planType,
      status: str(pick(p, 'status'), 'draft'),
      title: planTitleFor(planType, start, end),
      date_label: planDateLabel(start, end),
      range_text: start && end ? `${start} ~ ${end}` : '',
      goal_energy_kcal: numOrNull(pick(p, 'goal_energy_kcal')),
      fixed_at: str(pick(p, 'fixed_at'), ''),
      days,
      slots,
      // IMP-014：方案级「为什么这样搭」依据（后端 _serialize_plan 已吐 why_summary /
      // reference_hints / data_quality_notes），面板只读渲染，不补算。
      why_summary: str(pick(p, 'why_summary'), ''),
      reference_hints: arr(pick(p, 'reference_hints')),
      // F9（IMP-070）：科普化营养提示，读取后端落库的 nutrition_tips（只读展示，不实时生成）；
      // 后端/数据岗未就绪时面板回退渲染旧 reference_hints。兼容顶层与 generation_context 两种落位。
      nutrition_tips: normalizeNutritionTips(pick(p, 'nutrition_tips') || (p.generation_context || {}).nutrition_tips),
      data_quality_notes: arr(pick(p, 'data_quality_notes'))
    }
  }
}

/* ---------- ShoppingList ---------- */

export function normalizeGroups(groups) {
  return arr(groups).map((g, gi) => {
    const dayDate = str(pick(g, 'day_date'), '')
    return {
      group_id: str(pick(g, 'group_id'), `g${gi}`),
      category: str(pick(g, 'category'), '其他'),
      day_date: dayDate,
      day: dayLabelOf(dayDate),
      day_short: mdOf(dayDate),
      items: arr(g.items).map((it, ii) => {
        const qty = numOrNull(pick(it, 'estimated_quantity'))
        const unit = str(pick(it, 'unit'), '')
        const preset = str(pick(it, 'amount'), '')
        const baseId = str(pick(it, 'ingredient_id') || pick(it, 'item_id'), `it${gi}${ii}`)
        return {
          // 同食材跨天重复出现时用 day_date 后缀保证勾选键唯一（周/多日按天分列）
          item_id: dayDate ? `${baseId}@${dayDate}` : baseId,
          name: str(pick(it, 'name'), ''),
          amount: preset || (qty === null ? '估算量待补' : `${fmtNum(qty)} ${unit}`.trim()),
          checked: false
        }
      })
    }
  })
}

/* ---------- NutritionReport ---------- */

const MICRO_KEYS = ['calcium', 'iron', 'zinc', 'vitamin_a', 'vitamin_b1', 'vitamin_b2', 'vitamin_c']
// 关键微量主指标 = 完整天日均达成率（key_micro_summary.status）→ 环形颜色
const MICRO_STATUS = { 达标: 'ok', 不足: 'warn', 超标: 'danger', 参考提示: 'neutral' }

const MACRO_LEVEL_TAG = { ok: '达标', warn: '注意', low: '偏低', high: '偏高' }

function macroSegment(name, pct, color, level, range) {
  const p = numOrNull(pct)
  const lv = typeof level === 'string' && level ? level : ''
  const rangeText =
    Array.isArray(range) && range.length === 2 ? `${range[0]}~${range[1]}%` : ''
  return {
    name,
    percent: p,
    color,
    tag: p === null ? '暂无数据' : MACRO_LEVEL_TAG[lv] || '',
    tag_level:
      lv === 'ok' ? 'ok' : lv === 'warn' || lv === 'low' || lv === 'high' ? 'warn' : 'neutral',
    desc: rangeText ? `合理区间 ${rangeText}` : '供能比'
  }
}

function trendMicroView(micro) {
  if (!micro || typeof micro !== 'object' || Array.isArray(micro)) return {}
  const out = {}
  Object.keys(micro).forEach((k) => {
    out[k] = numOrNull(micro[k])
  })
  return out
}

function trendDayView(day, i) {
  const d = day || {}
  const date = str(pick(d, 'date'), '')
  const statusZh = str(pick(d, 'status'), '参考提示')
  return {
    date,
    label: str(pick(d, 'label'), date.slice(5) || `第${i + 1}天`),
    calories: numOrNull(pick(d, 'calories')),
    protein_g: numOrNull(pick(d, 'protein_g')),
    fat_g: numOrNull(pick(d, 'fat_g')),
    carb_g: numOrNull(pick(d, 'carb_g')),
    fiber_g: numOrNull(pick(d, 'fiber_g')),
    oil_g: numOrNull(pick(d, 'oil_g')),
    salt_g: numOrNull(pick(d, 'salt_g')),
    micro: trendMicroView(pick(d, 'micro')),
    meal_count: numOrNull(pick(d, 'meal_count')),
    known_meal_count: numOrNull(pick(d, 'known_meal_count')),
    status: ['ok', 'over', 'low'].includes(statusZh) ? statusZh : 'neutral',
    status_zh: statusZh,
    show_date: true
  }
}

function normalizeDailyTrend(list) {
  return arr(list).map(trendDayView)
}

function achievementView(achievement) {
  if (!achievement || typeof achievement !== 'object' || Array.isArray(achievement)) return null
  const macro = achievement.macro && typeof achievement.macro === 'object' ? achievement.macro : {}
  const micro = achievement.micro && typeof achievement.micro === 'object' ? achievement.micro : {}
  return {
    micro_overall_pct: numOrNull(pick(achievement, 'micro_overall_pct')),
    micro_evaluable_count: numOrNull(pick(achievement, 'micro_evaluable_count')),
    micro_total_count: numOrNull(pick(achievement, 'micro_total_count')),
    macro,
    micro
  }
}

function normalizeInsights(v) {
  // 新结构：{verdict, plan[{level,text}], advice[{text}], trend[{text}]}
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    const mapText = (x) =>
      (Array.isArray(x) ? x : [])
        .map((it) => ({ text: str(it && it.text, '') }))
        .filter((it) => it.text)
    return {
      legacy: false,
      verdict: str(v.verdict, ''),
      plan: (Array.isArray(v.plan) ? v.plan : [])
        .map((it) => ({ level: str(it && it.level, 'warn'), text: str(it && it.text, '') }))
        .filter((it) => it.text),
      advice: mapText(v.advice),
      trend: mapText(v.trend),
      items: []
    }
  }
  // 旧结构 string[]（历史落库报告）→ 降级平铺渲染，不丢内容
  const legacy = Array.isArray(v) ? v.filter((t) => typeof t === 'string' && t) : []
  return {
    legacy: true,
    verdict: '',
    plan: [],
    advice: [],
    trend: [],
    items: legacy
  }
}

export function normalizeReport(report) {
  const r = report || {}
  const macro = r.macro_summary || {}
  const microMap = r.key_micro_summary || {}
  const completeness = r.completeness || {}
  const summary = r.summary || {}
  const trendSource = arr(pick(summary, 'daily_trend')).length
    ? pick(summary, 'daily_trend')
    : pick(r, 'daily_trend')
  const reportType = str(pick(r, 'report_type'), 'plan')
  const start = str(pick(r, 'period_start'), '')
  const end = str(pick(r, 'period_end'), '')
  const daySpan =
    start && end
      ? Math.max(1, Math.round((new Date(end) - new Date(start)) / 86400000) + 1)
      : null
  const achievement = achievementView(pick(summary, 'achievement'))
  const macroAchieve = (achievement && achievement.macro) || {}
  const microAchieve = (achievement && achievement.micro) || {}
  const mealCount = numOrNull(pick(completeness, 'meal_count'))
  const energy = numOrNull(pick(macro, 'energy_kcal'))
  const planStats = pick(summary, 'plan_stats') || {}
  const coverage = summary.coverage || {}

  const macroCell = (key) => macroAchieve[key] || {}
  const segments = [
    macroSegment(
      '蛋白质', pick(macro, 'protein_pct'), 'protein',
      macroCell('protein_pct').level, macroCell('protein_pct').range
    ),
    macroSegment(
      '碳水', pick(macro, 'carb_pct'), 'carb',
      macroCell('carb_pct').level, macroCell('carb_pct').range
    ),
    macroSegment(
      '脂肪', pick(macro, 'fat_pct'), 'fat',
      macroCell('fat_pct').level, macroCell('fat_pct').range
    )
  ]

  // 关键微量主指标 = 完整天日均达成率（covered_pct = 完整天日均摄入 ÷ 每日参考量），
  // 部分记录天不计入、不外推；达标天数只统计「三餐齐全」的完整天，作为环下注脚。
  const microItems = MICRO_KEYS.map((k) => {
    const m = microMap[k] || {}
    const a = microAchieve[k] || {}
    const coveredPct = numOrNull(m.covered_pct)
    const mStatus = str(m.status, '')
    const hasData = coveredPct != null
    return {
      key: k,
      name: str(pick(m, 'name_zh'), k),
      unit: str(pick(m, 'unit'), ''),
      covered_pct: coveredPct,
      intake: numOrNull(m.intake),
      target: numOrNull(m.target),
      achieved_days: numOrNull(a.achieved_days),
      valid_days: numOrNull(a.valid_days),
      over_days: numOrNull(a.over_days),
      under_days: numOrNull(a.under_days),
      percent: coveredPct,
      value: hasData ? coveredPct + '%' : '—',
      // 无完整天（参考提示）→ neutral「—」；达标绿 / 不足琥珀 / 超标红
      status: !hasData ? 'neutral' : MICRO_STATUS[mStatus] || 'neutral'
    }
  }).filter((x) => x.name)

  return {
    report_id: str(pick(r, 'nutrition_report_id'), ''),
    meal_plan_id: str(pick(r, 'meal_plan_id'), ''),
    scope: reportType,
    report_type: reportType,
    headline:
      reportType === 'plan'
        ? `方案营养复盘（${daySpan ?? '—'} 天）`
        : reportType === 'week'
          ? '周膳食报告'
          : reportType === 'month'
            ? '月膳食报告'
            : reportType === 'custom'
              ? '自定义膳食报告'
              : '膳食报告',
    meta: {
      range_start: start,
      range_end: end,
      range_text: start && end ? `${start} ~ ${end}` : '—',
      generated_at: str(pick(r, 'generated_at'), ''),
      window_days: numOrNull(pick(r, 'window_days')),
      valid_days: daySpan,
      total_meals: mealCount,
      target_kcal: energy
    },
    macro: {
      center_value: fmtNum(energy),
      center_label: '日均 kcal',
      segments
    },
    extra_metrics: [
      {
        key: 'oil', name: '烹调油', unit: 'g', ref_label: '上限',
        value: numOrNull(pick(macro, 'oil_g')),
        reference: numOrNull(pick(macro, 'oil_reference')),
        pct: numOrNull(pick(macro, 'oil_pct')),
        status: str(pick(macro, 'oil_status'), 'unknown')
      },
      {
        key: 'sodium', name: '钠', unit: 'mg', ref_label: '上限',
        value: numOrNull(pick(macro, 'sodium_mg')),
        reference: numOrNull(pick(macro, 'sodium_reference')),
        pct: numOrNull(pick(macro, 'sodium_pct')),
        status: str(pick(macro, 'sodium_status'), 'unknown')
      },
      {
        key: 'fiber', name: '膳食纤维', unit: 'g', ref_label: 'AI',
        value: numOrNull(pick(macro, 'fiber_g')),
        reference: numOrNull(pick(macro, 'fiber_reference')),
        pct: numOrNull(pick(macro, 'fiber_pct')),
        status: str(pick(macro, 'fiber_status'), 'unknown')
      }
    ],
    micro: {
      title: '关键微量（完整天）',
      items: microItems,
      evaluable_count: microItems.filter((x) => x.covered_pct != null).length,
      total_count: MICRO_KEYS.length
    },
    coverage: {
      days: numOrNull(pick(coverage, 'days')),
      recorded_days: numOrNull(pick(coverage, 'recorded_days')),
      full_days: numOrNull(pick(coverage, 'full_days')),
      partial_days: numOrNull(pick(coverage, 'partial_days')),
      empty_days: numOrNull(pick(coverage, 'empty_days'))
    },
    completeness: {
      meal_count: mealCount,
      known_meal_count: numOrNull(pick(completeness, 'known_meal_count')),
      missing_meal_count: numOrNull(pick(completeness, 'missing_meal_count'))
    },
    reference_hints: arr(pick(summary, 'reference_hints')),
    data_quality_notes: arr(pick(summary, 'data_quality_notes')),
    plan_stats: {
      total_plans: numOrNull(pick(planStats, 'total_plans')),
      executed_plans: numOrNull(pick(planStats, 'executed_plans'))
    },
    achievement,
    sources: arr(pick(r, 'sources')),
    insights: normalizeInsights(pick(summary, 'insights')),
    daily_trend: normalizeDailyTrend(trendSource),
    expanded: false
  }
}

/* ---------- artifact 分发 ---------- */

/** 结构化块的稳定唯一 key。
 *  有 raw_id 的块（餐卡/清单）用 `type:raw_id` 作为稳定身份：换一换/选用/确认都是同一方案的
 *  就地更新，key 不变 → Vue 不重建组件 → 不重放 card-fade-in 淡入（避免每次换菜闪一下）。
 *  残留 ref 的清理由 MealCardBlock 的 watch 显式复位（原 BUG-045 靠「内容变化换 key 重建」实现，
 *  会连带重放淡入动画，故改为稳定 key + 显式复位）。
 */
function _hashStr(s) {
  let h = 0
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0
  return String(h >>> 0)
}

function _blockKey(block) {
  if (block && block.raw_id) return `${block.type}:${block.raw_id}`
  // 无 raw_id 的瞬时块（quick_actions / unknown / report）：内容指纹兜底保证稳定唯一。
  let content = ''
  try {
    content = JSON.stringify(block)
  } catch (e) {
    content = String(block && block.type) || ''
  }
  return `${block.type}:${_hashStr(content)}`
}

export function normalizeArtifact(type, payload) {
  let block
  if (type === 'meal_card') block = normalizeMealCard(payload)
  else if (type === 'current_plan') block = normalizeCurrentPlan(payload)
  else if (type === 'shopping_list') {
    block = {
      type: 'shopping_list',
      raw_id: str(pick(payload, 'shopping_list_id'), ''),
      meal_plan_id: str(pick(payload, 'meal_plan_id'), ''),
      total_items: numOrNull(pick(payload, 'total_items')),
      generated_at: str(pick(payload, 'generated_at'), ''),
      groups: normalizeGroups(pick(payload, 'groups'))
    }
  } else if (type === 'nutrition_report') block = { type: 'nutrition_report', ...normalizeReport(payload) }
  else if (type === 'quick_actions') {
    block = {
      type: 'quick_actions',
      actions: Array.isArray(payload.actions)
        ? payload.actions.map((a) => ({ label: str(pick(a, 'label'), ''), phrase: str(pick(a, 'phrase'), '') }))
        : []
    }
  } else {
    block = { type: 'unknown', raw_type: str(type, ''), payload }
  }
  if (block && typeof block === 'object') block.__key = _blockKey(block)
  return block
}
