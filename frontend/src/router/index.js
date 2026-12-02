import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from '@/api/http.js'

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录 · 膳宝' }
  },
  {
    path: '/',
    name: 'chat',
    // 路由懒加载（IMP-005）：按需拉取页面 chunk，减小首屏主包
    component: () => import('@/views/ChatView.vue'),
    meta: { title: '膳宝 · 膳食搭配智能体' }
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 用 localStorage 的 token 判断，避免 Pinia 初始化时序问题。
// 过期/无效 token 由 App.vue 的 sz:unauthorized 兜底回登录页。
router.beforeEach((to) => {
  const authed = Boolean(getToken())
  if (to.meta.public) {
    return authed && to.path === '/login' ? { path: '/' } : true
  }
  if (!authed) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  return true
})

export default router
