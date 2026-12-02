import http from './http.js'

// 登录/注册/游客失败时不要触发全局「会话失效」清 token，也不弹全局 toast；
// 错误由登录页内联展示。
const authRequestConfig = { skipAuthHandler: true, skipGlobalError: true }

export function login(payload) {
  return http.post('/auth/login', payload, authRequestConfig)
}

export function register(payload) {
  return http.post('/auth/register', payload, authRequestConfig)
}

export function guest() {
  return http.post('/auth/guest', {}, authRequestConfig)
}

export function fetchMe() {
  return http.get('/auth/me')
}

export function logout() {
  return http.post('/auth/logout', {}, { skipGlobalError: true }).catch(() => null)
}
