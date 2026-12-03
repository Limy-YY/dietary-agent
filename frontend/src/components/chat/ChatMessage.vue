<template>
  <div ref="rootRef" class="msg" :class="message.role">
    <template v-if="message.role === 'user'">
      <div class="bubble">{{ message.text }}</div>
    </template>

    <template v-else>
      <ClarifyBlock
        v-if="message.clarify"
        :question="message.clarify.question || message.text"
        :missing-fields="message.clarify.missing_fields || []"
      />
      <template v-else>
        <div v-if="message.thinking" class="thinking-line">
          <span class="thinking-dot"></span>{{ message.thinking }}
        </div>
        <div v-else-if="thinkingRecord && message.status === 'done'" class="thinking-record">
          💭 {{ thinkingRecord }}
        </div>
        <div v-if="message.text" class="bubble md-bubble">
          <div
            class="md"
            v-html="bodyHtml"
            @pointerover="onPointerOver"
            @pointerout="onPointerOut"
            @focusin="onFocusIn"
            @focusout="onFocusOut"
            @click="onBubbleClick"
            @keydown="onBubbleKeydown"
          ></div>
          <span v-if="message.status === 'streaming'" class="caret"></span>
        </div>
        <div v-else-if="message.status === 'streaming' && !message.thinking" class="typing"><i></i><i></i><i></i></div>

        <!-- A12（IMP-021）：done.sections 结构化分节，按 title/points 渲染，可折叠、可锚点 -->
        <ExplainSections
          v-if="message.sections && message.sections.length"
          :sections="message.sections"
          :message-id="message.id"
        />

        <!-- P1：医疗免责声明（后端结构化下发），独立脚注，不再依赖正文里的 HTML / 小字 -->
        <p v-if="message.disclaimer" class="msg-disclaimer">{{ message.disclaimer }}</p>

        <!-- F5（IMP-063）：文末参考来源，默认折叠成一行；点正文上标时自动展开并定位 -->
        <div v-if="visibleSources.length" class="cite-sources">
          <button
            type="button"
            class="cite-sources-toggle"
            :aria-expanded="expanded"
            @click="toggleSources"
          >
            <span class="cite-sources-label">参考来源</span>
            <span class="cite-sources-count">{{ visibleSources.length }}</span>
            <svg
              class="cite-sources-chevron"
              :class="{ 'is-open': expanded }"
              viewBox="0 0 16 16"
              width="12"
              height="12"
              aria-hidden="true"
            >
              <path
                d="M4 6l4 4 4-4"
                fill="none"
                stroke="currentColor"
                stroke-width="1.6"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <transition name="cite-fade">
            <div v-if="expanded" class="cite-source-list">
              <div
                v-for="row in visibleSources"
                :key="row.source.id || row.oldN"
                class="cite-card"
                :class="{ 'cite-card-flash': flashId === String(row.source.id ?? row.oldN) }"
                :data-cite-card="String(row.source.id ?? row.oldN)"
              >
                <span class="cite-card-index">{{ row.displayN }}</span>
                <div class="cite-card-body">
                  <a
                    v-if="row.source.url"
                    :href="row.source.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="cite-card-title"
                  >{{ displayTitle(row.source) }}</a>
                  <span v-else class="cite-card-title">{{ displayTitle(row.source) }}</span>
                  <div
                    v-if="displayOrigin(row.source)"
                    class="cite-card-origin"
                    :title="displayOrigin(row.source)"
                  >{{ displayOrigin(row.source) }}</div>
                </div>
                <a
                  v-if="row.source.url"
                  :href="row.source.url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="cite-card-open"
                  aria-label="打开原文"
                >↗</a>
              </div>
            </div>
          </transition>
        </div>
      </template>

      <RendererHost
        v-for="block in message.blocks"
        :key="block.__key"
        :block="block"
        @phrase="(p) => $emit('phrase', p)"
      />

      <div v-if="showSuggestions" class="suggest-row">
        <button
          v-for="(s, i) in message.suggestions"
          :key="'sg' + i"
          class="suggest-chip"
          @click="$emit('phrase', s)"
        >{{ s }}</button>
      </div>

      <div v-if="message.status === 'stopped'" class="bubble" style="color: var(--text-sub); font-size: 13px">
        已停止生成，可以继续追问或重新发送。
      </div>

      <div v-if="message.error" class="msg-error">
        <span>⚠️ {{ message.error }}</span>
        <button @click="$emit('retry', message.id)">重试</button>
      </div>
    </template>

    <!-- F5：正文引用共享气泡层。Teleport 到 body，避免被气泡 / 滚动容器裁切 -->
    <Teleport to="body">
      <div
        v-if="popover.open && popover.source"
        class="cite-popover"
        :style="popover.style"
        role="tooltip"
        @pointerenter="cancelHide"
        @pointerleave="scheduleHide"
        @pointerdown="onPopoverPointerDown"
      >
        <div class="cite-popover-head">
          <span class="cite-popover-badge">{{ badgeOf(popover.source) }}</span>
          <span class="cite-popover-ref">引用 {{ citationMap.get(Number(popover.n)) || popover.n }}</span>
          <span v-if="popover.source.domain" class="cite-popover-domain">{{ popover.source.domain }}</span>
          <span v-else-if="popover.source.source_id" class="cite-popover-domain">{{ popover.source.source_id }}</span>
        </div>
        <div class="cite-popover-title">{{ displayTitle(popover.source) }}</div>

        <template v-if="popover.source.kind === 'reference' && popover.source.reference">
          <div class="cite-reference-headline">{{ popover.source.reference.headline || popover.quote?.quote }}</div>
          <div class="cite-reference-values">
            <span v-if="popover.source.reference.reference_type">
              {{ popover.source.reference.reference_type }}
              {{ fmtRefValue(popover.source.reference.value) }}
              {{ popover.source.reference.unit }}/天
            </span>
            <span v-if="popover.source.reference.ul != null">
              UL {{ fmtRefValue(popover.source.reference.ul) }} {{ popover.source.reference.unit }}/天
            </span>
          </div>
        </template>

        <template v-else-if="popover.source.kind === 'food' && popover.source.food">
          <div class="cite-food-card">
            <div class="cite-food-card-head">
              <div class="cite-food-basis">{{ foodBasisText }}</div>
              <span
                class="cite-food-quality"
                :class="`cite-food-quality-${popover.source.food.data_quality || 'unknown'}`"
                :title="`数据质量：${qualityLabel(popover.source.food.data_quality)}`"
              >{{ qualityLabel(popover.source.food.data_quality) }}</span>
            </div>

            <div v-if="foodMacroRows.length" class="cite-food-group">
              <div class="cite-food-group-title">宏量</div>
              <div class="cite-food-table">
                <div v-for="row in foodMacroRows" :key="row.key" class="cite-food-row">
                  <div v-for="item in row.items" :key="item.key || item.label" class="cite-food-cell">
                    <span class="cite-food-label">{{ item.label }}</span>
                    <span class="cite-food-value">{{ fmtRefValue(item.value) }}<small>{{ item.unit }}</small></span>
                  </div>
                </div>
              </div>
            </div>

            <div v-if="foodMicroRows.length" class="cite-food-group">
              <div class="cite-food-group-title">矿物质与维生素</div>
              <div class="cite-food-table">
                <div v-for="row in foodMicroRows" :key="row.key" class="cite-food-row">
                  <div v-for="item in row.items" :key="item.key || item.label" class="cite-food-cell">
                    <span class="cite-food-label">{{ item.label }}</span>
                    <span class="cite-food-value">{{ fmtRefValue(item.value) }}<small>{{ item.unit }}</small></span>
                  </div>
                </div>
              </div>
            </div>

            <div v-if="foodMissing.length" class="cite-food-missing">未测定：{{ foodMissing.join('、') }}</div>
          </div>
          <!-- 旧消息/旧 Agent 没有 display 字段时，用已有 quote 兜底，避免只剩标题一行 -->
          <blockquote
            v-if="!foodDisplay.length && popover.quote"
            class="cite-quote cite-food-fallback"
          >“{{ popover.quote.quote }}”</blockquote>
          <div
            v-else-if="!foodDisplay.length && popover.source.snippet"
            class="cite-popover-snippet"
          >{{ popover.source.snippet }}</div>
        </template>

        <template v-else-if="popover.quote">
          <blockquote class="cite-quote">“{{ popover.quote.quote }}”</blockquote>
          <div class="cite-quote-meta">
            <span class="cite-match" :class="`cite-match-${popover.quote.match}`">{{ matchLabel(popover.quote.match) }}</span>
            <span v-if="displayLocator(popover.quote.locator)" class="cite-locator">· {{ displayLocator(popover.quote.locator) }}</span>
          </div>
        </template>

        <div v-else-if="popover.source.snippet" class="cite-popover-snippet">{{ popover.source.snippet }}</div>

        <div class="cite-popover-foot">
          <span class="cite-popover-origin" :title="displayOrigin(popover.source)">{{ displayOrigin(popover.source) }}</span>
          <a
            v-if="popover.source.url"
            :href="popover.source.url"
            target="_blank"
            rel="noopener noreferrer"
            class="cite-popover-link"
          >打开原文 ↗</a>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import RendererHost from '@/components/renderer/RendererHost.vue'
import ClarifyBlock from './ClarifyBlock.vue'
import ExplainSections from './ExplainSections.vue'
import { renderMarkdown } from '@/utils/markdown.js'

const props = defineProps({
  message: { type: Object, required: true },
  // 是否最新一条 AI 回复：快捷追问只在该条下展示，避免旧气泡残留过期 chip。
  isLast: { type: Boolean, default: true }
})
defineEmits(['phrase', 'retry'])

const rootRef = ref(null)
const expanded = ref(false)
const flashId = ref('')
const popover = reactive({ open: false, n: null, occurrence: 1, quote: null, source: null, style: {} })

/** IMP-088：食材成分气泡按「宏量 / 矿物质与维生素」两组渲染，数值来自后端 display。 */
const foodDisplay = computed(() => popover.source?.food?.display || [])
const foodMacroItems = computed(() => foodDisplay.value.filter((d) => d.group !== 'micro'))
const foodMicroItems = computed(() => foodDisplay.value.filter((d) => d.group === 'micro'))
const foodMissing = computed(() => popover.source?.food?.missing_labels || [])

/** 两列成行：每组最多 2 对「名称—数值」，最后一行不足补空。 */
function pairRows(items) {
  const rows = []
  for (let i = 0; i < items.length; i += 2) {
    rows.push({ key: items[i]?.key || i, items: items.slice(i, i + 2) })
  }
  return rows
}
const foodMacroRows = computed(() => pairRows(foodMacroItems.value))
const foodMicroRows = computed(() => pairRows(foodMicroItems.value))

/** 卡头统一写口径；非「生」的食材如实标状态（如液态即饮）。 */
const foodBasisText = computed(() => {
  const state = popover.source?.food?.state
  return `每 100g 可食部 · ${state && state !== '生' ? state : '生重'}`
})

function qualityLabel(q) {
  return { official: '官方来源', approx: '估算值', check: '待核查' }[q] || q || '未标注'
}

let activeChip = null
let showTimer = 0
let hideTimer = 0
let flashTimer = 0
// 正在卡片内拖滚动条 / 按下时，不要被 pointerleave 关掉
let popoverDragging = false

const sourceList = computed(() =>
  (props.message.sources || []).filter((s) => s && typeof s === 'object')
)

/**
 * 正文引用编号重排：按首次出现顺序映射为 1..k。
 * 检索结果可能只被引用一部分（如 1、2、4），直接沿用原编号会出现断档；
 * 这里只影响展示编号，data-cite 仍保留检索原编号，用于回溯 source。
 */
const citationMap = computed(() => {
  const map = new Map()
  // 与 markdown 规则保持一致：[n](url) 是链接，不算正文引用
  const re = /\[(\d+)\](?!\()/g
  let m
  while ((m = re.exec(String(props.message.text || '')))) {
    const oldN = Number(m[1])
    if (oldN >= 1 && oldN <= sourceList.value.length && !map.has(oldN)) {
      map.set(oldN, map.size + 1)
    }
  }
  return map
})

/** 文末来源行：只列正文实际引用的条目；显示编号按首次引用顺序重排 */
const visibleSources = computed(() => {
  const rows = sourceList.value.map((source, i) => ({ source, oldN: i + 1 }))
  if (!citationMap.value.size) {
    // 流式期间 sources 已提前到达、正文还没出现第一个引用：先不显示来源列表，
    // 避免「先列 5 条、第一处引用出现后又缩成 1 条」的跳动；done 后仍无引用则展示全部。
    return props.message.status === 'streaming' ? [] : rows.map((row) => ({ ...row, displayN: row.oldN }))
  }
  return rows
    .filter((row) => citationMap.value.has(row.oldN))
    .map((row) => ({ ...row, displayN: citationMap.value.get(row.oldN) }))
    .sort((a, b) => a.displayN - b.displayN)
})

/** 按正文编号 n 找对应引用：先按下标（第 n 条），再按 id 兜底 */
function sourceFor(n) {
  const list = sourceList.value
  return list[Number(n) - 1] || list.find((s) => String(s.id) === String(n)) || null
}

/** 同一来源第 k 次出现的 [n]：按 DOM 顺序数同 data-cite 的上标，与 Agent 的文本顺序一致 */
function occurrenceOf(chip, n) {
  const scope = chip.closest?.('.md') || rootRef.value
  if (!scope) return 1
  const chips = scope.querySelectorAll(`.cite-ref[data-cite="${String(n)}"]`)
  let k = 0
  for (const el of chips) {
    if (el === chip) return k + 1
    k += 1
  }
  return 1
}

/** 优先取 occurrence 对应的 quote；异常时按 quotes[0] → fallback → snippet 降级 */
function quoteFor(source, occurrence) {
  const quotes = source?.quotes || []
  const hit = quotes.find((q) => Number(q.occurrence) === Number(occurrence))
  if (hit) return hit
  if (quotes.length) return quotes[0]
  if (source?.fallback_quote) return source.fallback_quote
  if (source?.snippet) return { quote: source.snippet, locator: '资料开头', match: 'snippet' }
  return null
}

function matchLabel(match) {
  return {
    claim: '原文摘录',
    query: '按你的问题匹配',
    snippet: '未找到对应原句，展示资料开头',
    reference: '参考值',
    notice: '库内暂无参考值',
    food: '每 100g 可食部'
  }[match] || ''
}

/** 资料定位只给用户看小节名；「补充资料 ·」「第 N 句」是内部溯源信息 */
function displayLocator(locator) {
  return String(locator || '')
    .replace(/^补充资料\s*·\s*/, '')
    .replace(/\s*·\s*第\s*\d+(?:\s*[–-]\s*\d+)?\s*句(?:（含前句）)?\s*$/, '')
    .replace(/^第\s*\d+(?:\s*[–-]\s*\d+)?\s*句(?:（含前句）)?\s*$/, '')
    .trim()
}

function fmtRefValue(value) {
  if (value == null || value === '') return '—'
  const num = Number(value)
  return Number.isInteger(num) ? String(num) : String(value)
}

function displayTitle(s) {
  return s?.title || s?.source || s?.url || '来源'
}

/** 来源机构 + 域名/文号：有 URL 显示域名，无 URL 显示 DG-2022 / DRIs 2023 之类的文号 */
function displayOrigin(s) {
  if (!s) return ''
  let org = s.source || ''
  const title = s.title || ''
  // 后端 source 常拼成「机构 · 文档标题」，标题已在主行展示，这里去掉尾部的重复段
  const suffix = title ? ` · ${title}` : ''
  if (suffix && org.endsWith(suffix)) org = org.slice(0, -suffix.length).trim()
  if (org === title) org = ''
  const meta = s.domain || s.source_id || ''
  return [org, meta].filter(Boolean).join(' · ')
}

/** 来源类型徽章：按文号 / 机构名确定性判断，不新增后端契约字段 */
function badgeOf(s) {
  if (!s) return ''
  const id = String(s.source_id || '')
  const source = String(s.source || '')
  const domain = String(s.domain || '')
  if (s.kind === 'reference') return '营养参考值'
  if (s.kind === 'notice') return '提示'
  if (s.kind === 'symptom') return '症状线索'
  if (s.kind === 'food') return '食材成分'
  if (id.startsWith('DG-') || source.includes('膳食指南')) return '膳食指南'
  if (id.includes('DRIs') || source.includes('参考摄入量')) return '营养参考值'
  if (id.startsWith('NHC') || source.includes('食养指南')) return '食养指南'
  if (/NIH|WHO|世界卫生组织|美国国立/.test(source) || /(^|\.)nih\.gov$|(^|\.)who\.int$/.test(domain)) {
    return '机构资料'
  }
  return '知识库'
}

/** 流式期间 sources 未到，[n] 保持纯文本；done 后按来源数量转成可交互上标 */
const bodyHtml = computed(() =>
  renderMarkdown(props.message.text, {
    citeMax: sourceList.value.length,
    citeMap: citationMap.value
  })
)

function chipFrom(ev) {
  return ev.target?.closest?.('.cite-ref') || null
}

function isTouchDevice() {
  return Boolean(window.matchMedia?.('(hover: none)').matches)
}

function toggleSources() {
  expanded.value = !expanded.value
}

function positionFor(el) {
  const rect = el.getBoundingClientRect()
  const width = Math.min(320, window.innerWidth - 24)
  const gap = 8
  const placeAbove = rect.top > Math.min(220, window.innerHeight * 0.55)
  let left = rect.left + rect.width / 2 - width / 2
  left = Math.max(12, Math.min(left, window.innerWidth - width - 12))

  const style = { width: `${width}px`, left: `${left}px` }
  if (placeAbove) {
    style.bottom = `${Math.max(12, window.innerHeight - rect.top + gap)}px`
    style.maxHeight = `${Math.max(96, rect.top - gap - 12)}px`
  } else {
    style.top = `${rect.bottom + gap}px`
    style.maxHeight = `${Math.max(96, window.innerHeight - rect.bottom - gap - 12)}px`
  }
  return style
}

function showFor(chip) {
  if (!chip?.isConnected) return
  const n = Number(chip.dataset.cite)
  const src = sourceFor(n)
  if (!src) return
  // 优先用 markdown 规则写入的原始 occurrence（含同句重复计数），避免与 Agent 的 quotes 串位
  const occurrence = Number(chip.dataset.occurrence) || occurrenceOf(chip, n)
  clearTimeout(hideTimer)
  activeChip = chip
  popover.n = n
  popover.occurrence = occurrence
  popover.source = src
  popover.quote = quoteFor(src, occurrence)
  popover.style = positionFor(chip)
  popover.open = true
}

function scheduleShow(chip) {
  clearTimeout(showTimer)
  showTimer = setTimeout(() => showFor(chip), 90)
}

function cancelHide() {
  clearTimeout(hideTimer)
}

function hideNow() {
  clearTimeout(showTimer)
  clearTimeout(hideTimer)
  popover.open = false
  popover.source = null
  popover.quote = null
  activeChip = null
}

function scheduleHide() {
  if (popoverDragging) return
  clearTimeout(hideTimer)
  hideTimer = setTimeout(hideNow, 140)
}

/** 卡片内部滚动（滚轮 / 滚动条 / 长摘录块）不关闭；只有页面/聊天区滚动才关闭 */
function onWindowScroll(ev) {
  const target = ev.target
  if (target instanceof Element && target.closest?.('.cite-popover')) return
  hideNow()
}

function onPopoverPointerDown() {
  popoverDragging = true
  cancelHide()
}

function onDocPointerUp(ev) {
  if (!popoverDragging) return
  popoverDragging = false
  if (ev.target?.closest?.('.cite-popover')) return
  scheduleHide()
}

function onPointerOver(ev) {
  // 触屏没有 hover：由 click 统一打开气泡，避免 pointerout 紧跟着把气泡关掉
  if (isTouchDevice()) return
  const chip = chipFrom(ev)
  if (!chip || activeChip === chip) return
  scheduleShow(chip)
}

function onPointerOut(ev) {
  if (isTouchDevice()) return
  const chip = chipFrom(ev)
  if (!chip) return
  const to = ev.relatedTarget
  if (to?.closest?.('.cite-ref') || to?.closest?.('.cite-popover')) return
  clearTimeout(showTimer)
  scheduleHide()
}

function onFocusIn(ev) {
  const chip = chipFrom(ev)
  if (chip) showFor(chip)
}

function onFocusOut(ev) {
  const to = ev.relatedTarget
  if (to?.closest?.('.cite-ref') || to?.closest?.('.cite-popover')) return
  scheduleHide()
}

function jumpTo(n) {
  const src = sourceFor(n)
  if (!src) return
  hideNow()
  expanded.value = true
  const key = String(src.id ?? n)
  nextTick(() => {
    const cards = rootRef.value?.querySelectorAll('[data-cite-card]') || []
    const el = Array.from(cards).find((node) => node.dataset.citeCard === key)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    flashId.value = key
    clearTimeout(flashTimer)
    flashTimer = setTimeout(() => {
      flashId.value = ''
    }, 1400)
  })
}

function onBubbleClick(ev) {
  const chip = chipFrom(ev)
  if (!chip) return
  ev.preventDefault()
  // 触屏没有 hover：点一下先看气泡；桌面端点击跳到底部来源卡
  if (isTouchDevice()) {
    showFor(chip)
    return
  }
  jumpTo(Number(chip.dataset.cite))
}

function onBubbleKeydown(ev) {
  const chip = chipFrom(ev)
  if (!chip) return
  if (ev.key === 'Enter' || ev.key === ' ') {
    ev.preventDefault()
    jumpTo(Number(chip.dataset.cite))
  } else if (ev.key === 'Escape') {
    hideNow()
    chip.blur?.()
  }
}

function onDocPointerDown(ev) {
  if (!popover.open) return
  if (ev.target?.closest?.('.cite-ref') || ev.target?.closest?.('.cite-popover')) return
  hideNow()
}

onMounted(() => {
  window.addEventListener('scroll', onWindowScroll, true)
  window.addEventListener('resize', hideNow)
  document.addEventListener('pointerdown', onDocPointerDown, true)
  document.addEventListener('pointerup', onDocPointerUp, true)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', onWindowScroll, true)
  window.removeEventListener('resize', hideNow)
  document.removeEventListener('pointerdown', onDocPointerDown, true)
  document.removeEventListener('pointerup', onDocPointerUp, true)
  clearTimeout(showTimer)
  clearTimeout(hideTimer)
  clearTimeout(flashTimer)
})

// 第二帧 sources 到达时，按当前 n / occurrence 刷新已打开的 popover
watch(
  () => props.message.sources,
  () => {
    if (!popover.open) return
    const src = sourceFor(popover.n)
    if (!src) {
      hideNow()
      return
    }
    popover.source = src
    popover.quote = quoteFor(src, popover.occurrence)
  },
  { deep: true }
)

// 思考记录：过滤掉「理解需求 / 读取档案 / 整理回复」这类元步骤，只留核心动作，折叠成一行「已X」
const META_STEPS = ['正在理解你的需求', '正在读取档案', '正在整理回复']
const thinkingRecord = computed(() => {
  const actions = (props.message.thinkingSteps || []).filter((s) => !META_STEPS.includes(s))
  return actions.length ? actions.map((s) => '已' + s.replace(/^正在/, '')).join(' · ') : ''
})

// 快捷追问 chip：只在回复完成后、且有建议时展示（IMP-027 / B1，suggestions 已由 store 归一化为字符串数组）
const showSuggestions = computed(
  () => props.isLast && props.message.status === 'done' && (props.message.suggestions || []).length > 0
)
</script>

<style scoped>
/* 过程可见：思考步骤条 */
.thinking-line {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 2px 0 6px;
  color: var(--text-sub, #7a7a7a);
  font-size: 13px;
}
.thinking-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #4a7c59;
  flex: none;
  animation: thinking-pulse 1s ease-in-out infinite;
}
@keyframes thinking-pulse {
  0%, 100% { opacity: 0.3; transform: scale(0.8); }
  50% { opacity: 1; transform: scale(1.1); }
}

/* 完成后折叠成一行记录 */
.thinking-record {
  padding: 2px 0 6px;
  color: var(--text-sub, #9a9a9a);
  font-size: 12px;
}

/* B1 快捷追问 chip：气泡下方一排，点击即发送 */
.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0 4px;
}
.suggestion-chip {
  padding: 6px 14px;
  border: 1px solid var(--border-soft, #dfe5e0);
  border-radius: 999px;
  background: #fff;
  color: var(--text-sub, #5a5a5a);
  font-size: 13px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color 0.15s, color 0.15s, background 0.15s;
}
.suggestion-chip:hover {
  border-color: var(--brand-medium, #4a7c59);
  color: var(--brand-medium, #4a7c59);
  background: #f7faf8;
}

/* markdown 正文样式（v-html 注入的内容不受 scoped 约束，用 :deep 命中） */
/* white-space 必须 normal：父级 .bubble 的 pre-wrap 会把 markdown 块间换行渲染成可见空行 */
.md {
  white-space: normal;
  font-size: 15.5px;
  line-height: 1.8;
  /* 正文宽度跟随对话栏，避免右侧突然空出一块；密度靠字号/行高/段距改善 */
  max-width: 100%;
}
/* .bubble .md 提升优先级，压过 base.css 里 .msg.ai .bubble p{margin:0} */
.bubble .md :deep(p) { margin: 0 0 14px; }
.bubble .md :deep(p:last-child) { margin-bottom: 0; }

/* 标题：深色 + 字号阶梯 + 上大下小间距（对齐主流 LLM 客户端，不用彩色标题） */
.md :deep(h1),
.md :deep(h2),
.md :deep(h3),
.md :deep(h4) { color: var(--text-main); font-weight: 700; line-height: 1.4; letter-spacing: 0.01em; }
.md :deep(h1) { font-size: 24px; margin: 36px 0 16px; }
.md :deep(h2) { font-size: 21px; margin: 34px 0 14px; }
.md :deep(h3) { font-size: 18px; margin: 30px 0 12px; }
.md :deep(h4) { font-size: 16.5px; margin: 24px 0 10px; }
/* 首个元素贴顶，避免开头空一块 */
.md :deep(> :first-child) { margin-top: 0; }

/* 列表：项间距放大 + 圆点浅品牌色 */
.md :deep(ul),
.md :deep(ol) { margin: 4px 0 14px; padding-left: 22px; }
.md :deep(li) { margin: 6px 0; line-height: 1.75; }
.md :deep(li::marker) { color: var(--brand); }

/* 正文加粗降到 600，避免和 700 的标题抢层级 */
.md :deep(strong) { font-weight: 600; }

/* 免责/口径小字：只由 markdown.js 的 <small> 白名单产生，不开放其他 HTML */
.md :deep(small.md-disclaimer) {
  font-size: 0.85em;
  line-height: 1.7;
  color: var(--text-sub);
}

/* P1：结构化医疗免责声明，气泡下方独立脚注 */
.msg-disclaimer {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--border);
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-sub);
}
.md :deep(hr) { border: none; border-top: 1px solid var(--border-soft, #e5e7eb); margin: 12px 0; }

/* 表格：字号与正文同级、表头浅底、行 hover */
.md :deep(table) {
  border-collapse: collapse;
  /* 两列表格不再各占 50% 铺满正文；内容多宽表格多宽 */
  width: auto;
  min-width: 280px;
  max-width: 100%;
  margin: 4px 0 16px;
  font-size: 14px;
}
.md :deep(th),
.md :deep(td) { border: 1px solid #dce8df; padding: 8px 14px; text-align: left; vertical-align: top; }
.md :deep(th) { background: #eef3ee; font-weight: 600; color: #2f4a37; }
.md :deep(tbody tr:hover) { background: #fafcfa; }

.md :deep(code) {
  background: #f2f4f3;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 0.9em;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
}
.md :deep(pre) { background: #f2f4f3; padding: 10px 12px; border-radius: 6px; overflow-x: auto; margin: 0 0 10px; }
.md :deep(pre code) { background: none; padding: 0; }
.md :deep(blockquote) { border-left: 3px solid #4a7c59; margin: 12px 0 0; padding: 4px 0 4px 12px; color: #6b6b6b; font-size: 13px; line-height: 1.7; }
.md :deep(a) { color: #4a7c59; }

/* F5（IMP-063）：正文上标引用做成小气泡。v-html 注入的节点用 :deep 命中，避免 scoped 失效 */
.md :deep(.cite-ref) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 15px;
  margin: 0 2px 0 0;
  padding: 0 4px;
  border: 1px solid var(--cite-chip-border, #d3e4d8);
  border-radius: 999px;
  background: var(--cite-chip-bg, #e9f2ec);
  color: var(--cite-chip-text, #35634a);
  font-size: 10px;
  font-weight: 700;
  line-height: 13px;
  vertical-align: super;
  cursor: pointer;
  user-select: none;
  transition: background 0.12s, border-color 0.12s, color 0.12s;
}
.md :deep(.cite-ref:hover),
.md :deep(.cite-ref:focus-visible) {
  background: var(--cite-chip-bg-hover, #dcebdf);
  border-color: var(--brand, #4a7c59);
  color: var(--brand-hover, #3d6a4b);
  outline: none;
}

/* 悬浮气泡：fixed + Teleport 到 body，自动上下翻转、左右夹取 */
.cite-popover {
  position: fixed;
  z-index: 3000;
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 12px 14px;
  border: 1px solid var(--cite-chip-border, #d3e4d8);
  border-radius: 12px;
  background: var(--cite-popover-bg, #fff);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06), 0 1px 3px rgba(0, 0, 0, 0.04);
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #c8d6cc transparent;
  animation: cite-pop-in 0.12s ease-out;
}
@keyframes cite-pop-in {
  from { opacity: 0; transform: translateY(3px); }
  to { opacity: 1; transform: translateY(0); }
}

.cite-popover-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.cite-popover-badge {
  flex: none;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--cite-chip-bg, #e9f2ec);
  color: var(--cite-chip-text, #35634a);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.6;
}

.cite-popover-domain {
  min-width: 0;
  margin-left: auto;
  overflow: hidden;
  color: var(--text-sub, #9a9a9a);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cite-popover-ref {
  flex: none;
  color: var(--text-sub, #9a9a9a);
  font-size: 10.5px;
  font-weight: 600;
}

.cite-popover-title {
  color: var(--text-main, #1a1a1a);
  font-size: 13.5px;
  font-weight: 650;
  line-height: 1.5;
}

/* 原文摘录：气泡的视觉主角 */
.cite-quote {
  margin: 2px 0 0;
  padding: 8px 11px;
  border-left: 3px solid var(--brand-medium, #dce8df);
  border-radius: 0 8px 8px 0;
  background: var(--brand-light, #eef3ee);
  color: var(--text-main, #1a1a1a);
  font-size: 13px;
  line-height: 1.75;
  max-height: 7.5em;
  overflow-y: auto;
  overscroll-behavior: contain;
  white-space: normal;
}

.cite-quote-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  color: var(--text-sub, #9a9a9a);
  font-size: 11px;
  line-height: 1.5;
}

.cite-match { font-weight: 600; }
.cite-match-claim { color: var(--brand-hover, #3d6a4b); }
.cite-match-query { color: #6b7f72; }
.cite-match-snippet { color: #a06a1f; }
.cite-match-reference { color: var(--brand-hover, #3d6a4b); }
.cite-match-notice { color: #a06a1f; }
.cite-locator { color: var(--text-sub, #9a9a9a); }

.cite-reference-headline {
  color: var(--text-main, #1a1a1a);
  font-size: 14px;
  font-weight: 650;
  line-height: 1.5;
}

.cite-reference-values {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  color: var(--brand-hover, #3d6a4b);
  font-size: 12.5px;
  font-weight: 600;
}

/* IMP-088：食材成分气泡 —— 浅色成分卡 + 两列表格（每行两对「名称—数值」） */
.cite-food-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 9px 10px;
  border: 1px solid rgba(74, 124, 89, 0.12);
  border-radius: 10px;
  background: var(--brand-light, #f4f8f5);
}

.cite-food-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.cite-food-basis {
  color: var(--text-sub, #8a938d);
  font-size: 11px;
  line-height: 1.4;
}

.cite-food-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.cite-food-group-title {
  color: var(--brand-hover, #3d6a4b);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.cite-food-table {
  display: flex;
  flex-direction: column;
}

.cite-food-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 0 14px;
  padding: 3px 0;
  border-bottom: 1px solid rgba(74, 124, 89, 0.09);
}

.cite-food-row:last-child {
  border-bottom: none;
}

.cite-food-cell {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  min-width: 0;
}

.cite-food-label {
  overflow: hidden;
  color: #5f6663;
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cite-food-value {
  flex: none;
  color: var(--text-main, #1a1a1a);
  font-size: 12px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.cite-food-value small {
  margin-left: 2px;
  color: var(--text-sub, #9a9a9a);
  font-size: 10px;
  font-weight: 500;
}

.cite-food-missing {
  color: var(--text-sub, #9a9a9a);
  font-size: 10.5px;
  line-height: 1.5;
}

.cite-food-quality {
  flex: none;
  padding: 1px 7px;
  border-radius: 999px;
  background: #f2f2f2;
  color: #6b6b6b;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.6;
}

.cite-food-quality-official { background: #e9f2ec; color: #35634a; }
.cite-food-quality-approx { background: #fdf3e3; color: #a06a1f; }
.cite-food-quality-check { background: #f2f2f2; color: #6b6b6b; }

/* 旧消息没有结构化 display 时，按后端 content 的换行展示 */
.cite-food-fallback {
  max-height: 12em;
  white-space: pre-line;
}

.cite-popover-snippet {
  display: -webkit-box;
  overflow: hidden;
  color: #5f6663;
  font-size: 12.5px;
  line-height: 1.65;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.cite-popover-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 2px;
}

.cite-popover-origin {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--text-sub, #9a9a9a);
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cite-popover-link {
  flex: none;
  color: var(--brand-hover, #3d6a4b);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
}
.cite-popover-link:hover { text-decoration: underline; }

.cite-popover-nolink {
  flex: none;
  color: var(--text-sub, #9a9a9a);
  font-size: 11px;
}

/* 文末来源：默认折叠成一行 */
.cite-sources {
  margin-top: 10px;
}

.cite-sources-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border: 1px solid var(--border-soft, #e8e8e8);
  border-radius: 999px;
  background: #fff;
  color: var(--text-sub, #7a7a7a);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.cite-sources-toggle:hover {
  border-color: var(--brand-medium, #dce8df);
  background: #f7faf8;
  color: var(--brand-hover, #3d6a4b);
}

.cite-sources-count {
  min-width: 16px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--brand-light, #eef3ee);
  color: var(--brand-hover, #3d6a4b);
  font-size: 10.5px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

.cite-sources-chevron {
  transition: transform 0.18s ease;
}
.cite-sources-chevron.is-open {
  transform: rotate(180deg);
}

.cite-source-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 8px;
}

.cite-card {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid var(--border-soft, #eef0ee);
  border-radius: 10px;
  background: #fff;
  transition: background 0.2s, border-color 0.2s;
}
.cite-card:hover {
  border-color: var(--brand-medium, #dce8df);
  background: #fafcfa;
}

.cite-card-flash {
  animation: cite-card-flash 1.4s ease;
}
@keyframes cite-card-flash {
  0%, 100% { background: #fff; border-color: var(--border-soft, #eef0ee); }
  15%, 60% { background: var(--brand-light, #eef3ee); border-color: var(--brand-medium, #dce8df); }
}

.cite-card-index {
  flex: none;
  width: 18px;
  height: 18px;
  border-radius: 5px;
  background: var(--brand-light, #eef3ee);
  color: var(--brand-hover, #3d6a4b);
  font-size: 11px;
  font-weight: 700;
  line-height: 18px;
  text-align: center;
}

.cite-card-body {
  flex: 1;
  min-width: 0;
}

.cite-card-title {
  display: block;
  overflow: hidden;
  color: var(--brand-hover, #3d6a4b);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
  text-decoration: none;
  text-overflow: ellipsis;
  white-space: nowrap;
}
a.cite-card-title:hover { text-decoration: underline; }

.cite-card-origin {
  margin-top: 2px;
  overflow: hidden;
  color: var(--text-sub, #9a9a9a);
  font-size: 11.5px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cite-card-open {
  flex: none;
  padding: 0 2px;
  color: var(--text-sub, #9a9a9a);
  font-size: 13px;
  line-height: 18px;
  text-decoration: none;
}
.cite-card-open:hover { color: var(--brand-hover, #3d6a4b); }

.cite-fade-enter-active,
.cite-fade-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.cite-fade-enter-from,
.cite-fade-leave-to {
  opacity: 0;
  transform: translateY(-2px);
}

/* 快捷追问 chip（IMP-027）：回复完成后气泡下方一排可点追问 */
.suggest-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.suggest-chip {
  font-size: 12.5px;
  line-height: 1.4;
  color: var(--brand-hover, #3d6a4b);
  background: var(--brand-light, #eef3ee);
  border: 1px solid var(--brand-medium, #dce8df);
  border-radius: 999px;
  padding: 5px 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.suggest-chip:hover {
  background: var(--brand-medium, #dce8df);
}
</style>
