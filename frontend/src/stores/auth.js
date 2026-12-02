import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { getToken, setToken } from '@/api/http.js'
import {
  fetchMe,
  guest as guestApi,
  login as loginApi,
  logout as logoutApi,
  register as registerApi
} from '@/api/auth.js'

const USER_KEY = 'sz_user'

function readUser() {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function writeUser(user) {
  if (user) localStorage.setItem(USER_KEY, JSON.stringify(user))
  else localStorage.removeItem(USER_KEY)
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(getToken())
  const user = ref(readUser())
  const isAuthenticated = computed(() => Boolean(token.value))
  const displayName = computed(
    () => user.value?.nickname || user.value?.username || ''
  )

  function persist(nextToken, nextUser) {
    token.value = nextToken || ''
    user.value = nextUser || null
    setToken(token.value)
    writeUser(user.value)
  }

  async function login(credentials) {
    const data = await loginApi(credentials)
    persist(data.token, data.user)
    return data
  }

  async function register(payload) {
    const data = await registerApi(payload)
    persist(data.token, data.user)
    return data
  }

  async function guest() {
    const data = await guestApi()
    persist(data.token, data.user)
    return data
  }

  function logout() {
    // 服务端无状态；网络失败也不阻塞本地登出
    logoutApi().catch(() => {})
    persist('', null)
  }

  /** 有 token 时向 /auth/me 软校验；旧匿名 token / 已删账号会被清掉。 */
  async function hydrate() {
    if (!token.value) return null
    try {
      const me = await fetchMe()
      if (me) {
        user.value = me
        writeUser(me)
        return me
      }
      // 1004 被 http 拦截器转成 null：视为账号已失效
      persist('', null)
      return null
    } catch (e) {
      // 401/1002 会触发全局 sz:unauthorized；网络错误保留 token，避免误登出
      if (e?.status === 401 || e?.code === 1002) persist('', null)
      return null
    }
  }

  function clear() {
    persist('', null)
  }

  return {
    token,
    user,
    isAuthenticated,
    displayName,
    login,
    register,
    guest,
    logout,
    hydrate,
    clear
  }
})
