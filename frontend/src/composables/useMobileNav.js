import { computed, ref } from 'vue'

/**
 * 移动端导航状态（单例）。
 * - isMobile 为 false 时，所有移动层组件都不渲染，本模块只是空转。
 * - drawerOpen / toolsOpen 互斥，打开一个会先关掉另一个。
 * - lastPanelKey 记住上次看的工具面板，重开 sheet 时回到那一页。
 */
const MOBILE_QUERY = '(max-width: 768px)'

const mql =
  typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia(MOBILE_QUERY)
    : null

const isMobile = ref(mql ? mql.matches : false)
const drawerOpen = ref(false)
const toolsOpen = ref(false)
const lastPanelKey = ref('grocery')

if (mql) {
  const onChange = (event) => {
    isMobile.value = event.matches
    // 回到桌面端只收视图状态；panel.active 保留，交给桌面 ToolRail 继续显示
    if (!event.matches) {
      drawerOpen.value = false
      toolsOpen.value = false
    }
  }
  if (typeof mql.addEventListener === 'function') mql.addEventListener('change', onChange)
  else if (typeof mql.addListener === 'function') mql.addListener(onChange)
}

const anyOverlayOpen = computed(() => drawerOpen.value || toolsOpen.value)

function openDrawer() {
  toolsOpen.value = false
  drawerOpen.value = true
}

function closeDrawer() {
  drawerOpen.value = false
}

function toggleDrawer() {
  if (drawerOpen.value) closeDrawer()
  else openDrawer()
}

function openTools() {
  drawerOpen.value = false
  toolsOpen.value = true
}

function closeTools() {
  toolsOpen.value = false
}

function toggleTools() {
  if (toolsOpen.value) closeTools()
  else openTools()
}

function closeAll() {
  drawerOpen.value = false
  toolsOpen.value = false
}

function rememberPanel(key) {
  if (key) lastPanelKey.value = key
}

export function useMobileNav() {
  return {
    isMobile,
    drawerOpen,
    toolsOpen,
    lastPanelKey,
    anyOverlayOpen,
    openDrawer,
    closeDrawer,
    toggleDrawer,
    openTools,
    closeTools,
    toggleTools,
    closeAll,
    rememberPanel
  }
}
