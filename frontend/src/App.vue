<template>
  <!-- Element Plus 按需引入后，中文文案（确认/取消等）由根级 ConfigProvider 统一提供 -->
  <el-config-provider :locale="zhCn">
    <router-view />
  </el-config-provider>
</template>

<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useAuthStore } from '@/stores/auth.js'
import { useChatStore } from '@/stores/chat.js'
import { useProfileStore } from '@/stores/profile.js'

const router = useRouter()
const auth = useAuthStore()
const chat = useChatStore()
const profile = useProfileStore()

function onUnauthorized() {
  auth.logout()
  chat.clearAll()
  profile.reset()
  ElMessage.warning('登录已失效，请重新登录')
  if (router.currentRoute.value.path !== '/login') {
    router.replace({
      path: '/login',
      query: { redirect: router.currentRoute.value.fullPath }
    })
  }
}

onMounted(() => {
  window.addEventListener('sz:unauthorized', onUnauthorized)
  // 有 token 时软校验账号；旧匿名 token / 已删账号会让 /me 返回 401
  auth.hydrate()
})

onBeforeUnmount(() => window.removeEventListener('sz:unauthorized', onUnauthorized))
</script>
