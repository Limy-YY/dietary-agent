<template>
  <div class="app-shell">
    <SessionSidebar :collapsed="leftCollapsed" />

    <button class="sidebar-toggle-btn" title="收起 / 展开会话列表" @click="leftCollapsed = !leftCollapsed">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <line x1="9" y1="3" x2="9" y2="21" />
      </svg>
    </button>

    <main class="chat-main">
      <ChatPane />
    </main>

    <ToolRail />

    <ProfileModal />
    <RecipeModal />
    <HistoryDetailModal />
    <ReportDetailModal />
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import SessionSidebar from '@/components/sidebar/SessionSidebar.vue'
import ChatPane from '@/components/chat/ChatPane.vue'
import ToolRail from '@/components/tools/ToolRail.vue'
import ProfileModal from '@/components/profile/ProfileModal.vue'
import RecipeModal from '@/components/renderer/RecipeModal.vue'
import HistoryDetailModal from '@/components/tools/panels/HistoryDetailModal.vue'
import ReportDetailModal from '@/components/tools/panels/ReportDetailModal.vue'
import { useProfileStore } from '@/stores/profile.js'
import { useChatStore } from '@/stores/chat.js'

const leftCollapsed = ref(false)
const profile = useProfileStore()
const chat = useChatStore()

onMounted(() => {
  // 路由守卫已保证已登录；401/1002 由 App.vue 全局处理并回登录页。
  // 登录页首次实例化 chat store 时无 token，refreshSessions 会跳过；这里补拉一次。
  profile.load()
  chat.refreshSessions()
})
</script>
