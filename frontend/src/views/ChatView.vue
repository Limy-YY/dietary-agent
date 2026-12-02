<template>
  <div class="app-shell">
    <SessionSidebar v-if="!isMobile" :collapsed="leftCollapsed" />

    <button
      v-if="!isMobile"
      class="sidebar-toggle-btn"
      title="收起 / 展开会话列表"
      @click="leftCollapsed = !leftCollapsed"
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <line x1="9" y1="3" x2="9" y2="21" />
      </svg>
    </button>

    <main class="chat-main">
      <ChatPane />
    </main>

    <ToolRail v-if="!isMobile" />

    <!-- 移动端：左侧会话抽屉 + 右上角工具面板（都 Teleport 到 body） -->
    <MobileSessionDrawer v-if="isMobile" :open="drawerOpen" @close="closeDrawer" />
    <MobileToolsSheet v-if="isMobile" :open="toolsOpen" @close="closeTools" />

    <ProfileModal />
    <RecipeModal />
    <HistoryDetailModal />
    <ReportDetailModal />
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import SessionSidebar from '@/components/sidebar/SessionSidebar.vue'
import ChatPane from '@/components/chat/ChatPane.vue'
import ToolRail from '@/components/tools/ToolRail.vue'
import MobileSessionDrawer from '@/components/mobile/MobileSessionDrawer.vue'
import MobileToolsSheet from '@/components/mobile/MobileToolsSheet.vue'
import ProfileModal from '@/components/profile/ProfileModal.vue'
import RecipeModal from '@/components/renderer/RecipeModal.vue'
import HistoryDetailModal from '@/components/tools/panels/HistoryDetailModal.vue'
import ReportDetailModal from '@/components/tools/panels/ReportDetailModal.vue'
import { useProfileStore } from '@/stores/profile.js'
import { useChatStore } from '@/stores/chat.js'
import { usePanelStore } from '@/stores/panel.js'
import { useMobileNav } from '@/composables/useMobileNav.js'

const leftCollapsed = ref(false)
const profile = useProfileStore()
const chat = useChatStore()
const panel = usePanelStore()
const { isMobile, drawerOpen, toolsOpen, closeDrawer, closeTools, openTools } = useMobileNav()

// 断点切换：桌面→手机时把已打开的面板交接给 sheet；手机→桌面只收视图，保留 panel.active
watch(isMobile, (mobile) => {
  if (mobile) {
    closeDrawer()
    if (panel.active) openTools()
  } else {
    closeDrawer()
    closeTools()
  }
})

onMounted(() => {
  // 路由守卫已保证已登录；401/1002 由 App.vue 全局处理并回登录页。
  // 登录页首次实例化 chat store 时无 token，refreshSessions 会跳过；这里补拉一次。
  profile.load()
  chat.refreshSessions()
})
</script>
