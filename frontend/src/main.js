import { createApp } from 'vue'
import { createPinia } from 'pinia'

import App from './App.vue'
import router from './router/index.js'
import './styles/base.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')

// 移动端可视高度同步：iOS 键盘弹出 / 地址栏收放时 visualViewport 会变，而 100vh 不变。
// 用真实可视高度驱动 .app-shell（见 base.css），输入框才不会被键盘挡住。
// pinch 缩放时 scale !== 1，跳过同步，避免整页跟着缩放高度。
function syncAppHeight() {
  const vv = window.visualViewport
  if (!vv || vv.scale !== 1) return
  document.documentElement.style.setProperty('--app-height', `${Math.round(vv.height)}px`)
}

if (window.visualViewport) {
  syncAppHeight()
  window.visualViewport.addEventListener('resize', syncAppHeight)
}
