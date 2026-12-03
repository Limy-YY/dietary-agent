<template>
  <header class="chat-header">
    <button
      v-if="isMobile"
      class="mobile-header-btn mobile-menu-btn"
      type="button"
      aria-label="打开会话列表"
      aria-controls="mobile-session-drawer"
      :aria-expanded="drawerOpen"
      @click="openDrawer"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <line x1="4" y1="7" x2="20" y2="7" />
        <line x1="4" y1="12" x2="20" y2="12" />
        <line x1="4" y1="17" x2="20" y2="17" />
      </svg>
    </button>

    <div class="model-title">
      <div class="model-logo"><img :src="logo" alt="膳宝" /></div>
      <span class="model-name">膳宝</span>
      <span class="model-desc">膳食智能体</span>
    </div>

    <span class="badge">{{ profile.hasProfile ? 'AI 已读取档案' : '待完善档案' }}</span>

    <button
      v-if="isMobile"
      class="mobile-header-btn mobile-tools-btn"
      type="button"
      aria-label="打开工具面板"
      aria-controls="mobile-tools-sheet"
      :aria-expanded="toolsOpen"
      @click="openTools"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="4" y="4" width="6" height="6" rx="1.5" />
        <rect x="14" y="4" width="6" height="6" rx="1.5" />
        <rect x="4" y="14" width="6" height="6" rx="1.5" />
        <rect x="14" y="14" width="6" height="6" rx="1.5" />
      </svg>
      <span v-if="panel.unreadReports" class="mobile-tools-badge">{{ panel.unreadReports > 9 ? '9+' : panel.unreadReports }}</span>
    </button>
  </header>

  <div ref="scrollEl" class="chat-scroll" @scroll="onScroll">
    <WelcomeScreen v-if="chat.isWelcome" @pick="send" />
    <div v-else-if="!chat.messages.length" class="msg ai">
      <div class="bubble">
        <p class="greet-hi">你好，我是膳宝。</p>
        <p class="greet-sub">{{ isMobile ? '按你的档案配餐、算份量。点右上角的工具按钮，可以看食材清单、当前规划、历史方案和膳食报告；下面这些快捷按钮也可以直接试。' : '按你的档案配餐、算份量。右侧四个按钮放着食材清单、当前规划、历史方案和膳食报告，下面这些快捷按钮可以直接试。' }}</p>
        <div v-if="!profile.hasProfile" class="greet-profile">
          <span>首次使用需要先建档，填完后膳宝才能按你的情况配餐。</span>
          <button type="button" class="greet-profile-btn" @click="openProfile">现在建档</button>
        </div>
      </div>
    </div>
    <ChatMessage
      v-for="m in chat.messages"
      :key="m.id"
      :message="m"
      :is-last="m.id === lastAiId"
      @phrase="send"
      @retry="(id) => chat.retry(id)"
    />
  </div>

  <ChatComposer
    :sending="chat.sending"
    @send="send"
    @stop="chat.stop()"
  />
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import ChatMessage from './ChatMessage.vue'
import ChatComposer from './ChatComposer.vue'
import WelcomeScreen from './WelcomeScreen.vue'
import { useChatStore } from '@/stores/chat.js'
import { usePanelStore } from '@/stores/panel.js'
import { useProfileStore } from '@/stores/profile.js'
import { useUi } from '@/composables/useUi.js'
import { useMobileNav } from '@/composables/useMobileNav.js'
import logo from '@/assets/logo.jpg'

const chat = useChatStore()
const panel = usePanelStore()
const profile = useProfileStore()
const ui = useUi()
const { isMobile, drawerOpen, toolsOpen, openDrawer, openTools } = useMobileNav()

/** 首登问候里的「现在建档」：直接进编辑态，省掉「查看空态再点一次」 */
function openProfile() {
  ui.profileMode = 'edit'
  ui.profileOpen = true
}
const scrollEl = ref(null)
const autoStick = ref(true)
// 快捷追问只挂在最新一条 AI 回复下（对齐主流客户端）：旧回复的 chip 会随新一轮发送自动收起。
const lastAiId = computed(() => {
  const list = chat.messages || []
  for (let i = list.length - 1; i >= 0; i--) {
    if (list[i].role === 'ai') return list[i].id
  }
  return ''
})

function onScroll() {
  const el = scrollEl.value
  if (!el) return
  autoStick.value = el.scrollHeight - el.scrollTop - el.clientHeight < 140
}

function scrollToBottom(force = false) {
  nextTick(() => {
    const el = scrollEl.value
    if (!el) return
    if (force || autoStick.value) el.scrollTop = el.scrollHeight
  })
}

// 新消息进入时强制滚到底部
watch(
  () => chat.messages.length,
  () => {
    autoStick.value = true
    scrollToBottom(true)
  }
)

// 流式增量：跟随最后一条消息的高度变化
watch(
  () => {
    const last = chat.messages[chat.messages.length - 1]
    if (!last) return ''
    return `${last.text.length}:${last.blocks.length}:${(last.sections || []).length}:${last.status}`
  },
  () => scrollToBottom(false)
)

function send(text) {
  autoStick.value = true
  chat.send(text)
}

// 进入会话（含首屏恢复历史、切换会话）一律落到最新一条，而不是停在最早的记录
function jumpToLatest() {
  autoStick.value = true
  scrollToBottom(true)
  setTimeout(() => scrollToBottom(true), 120)
  setTimeout(() => scrollToBottom(true), 420)
}

onMounted(jumpToLatest)
watch(() => chat.activeId, jumpToLatest)
watch(
  () => chat.messages[0]?.id,
  () => {
    if (chat.messages.length) jumpToLatest()
  }
)

defineExpose({ scrollToBottom })
</script>

<style scoped>
/* 移动端头部：☰ / 标题 / 九宫格。桌面端不渲染这两个按钮，样式也只在 ≤768 生效 */
@media (max-width: 768px) {
  .chat-header {
    display: grid;
    grid-template-columns: 44px minmax(0, 1fr) 44px;
    align-items: center;
    column-gap: 4px;
  }

  .mobile-header-btn {
    position: relative;
    width: 44px;
    height: 44px;
    padding: 0;
    border: none;
    border-radius: 10px;
    background: transparent;
    color: var(--text-main);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .mobile-header-btn svg {
    width: 22px;
    height: 22px;
  }

  .mobile-tools-btn {
    justify-self: end;
  }

  .mobile-tools-badge {
    position: absolute;
    top: 4px;
    right: 4px;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    border-radius: 8px;
    background: #e8942c;
    color: #fff;
    font-size: 10px;
    line-height: 16px;
    text-align: center;
  }

  .model-title {
    min-width: 0;
    justify-content: center;
  }
}

.greet-profile {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  padding: 10px 12px;
  border: 1px solid var(--brand-medium, #dce8df);
  border-radius: 12px;
  background: var(--brand-light, #eef3ee);
  color: var(--text-sub, #6b7280);
  font-size: 13px;
}

.greet-profile-btn {
  border: none;
  border-radius: 999px;
  background: var(--brand, #4a7c59);
  color: #fff;
  font-size: 12.5px;
  padding: 6px 14px;
  cursor: pointer;
}

.greet-profile-btn:hover {
  background: var(--brand-hover, #3d6a4b);
}
</style>
