<template>
  <Teleport to="body">
    <Transition name="m-sheet">
      <div v-if="open" ref="rootEl" class="m-sheet-root" tabindex="-1">
        <section class="m-sheet" role="dialog" aria-modal="true" aria-label="工具面板">
          <div class="m-sheet-head">
            <button class="m-sheet-back" type="button" aria-label="返回" @click="close">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="15 18 9 12 15 6" />
              </svg>
            </button>
            <span class="m-sheet-title">工具栏</span>
          </div>

          <div class="m-sheet-tabs" role="tablist" aria-label="工具面板切换">
            <button
              v-for="(p, i) in PANELS"
              :key="p.key"
              class="m-sheet-tab"
              :class="{ active: panel.active === p.key }"
              role="tab"
              aria-controls="m-tools-tabpanel"
              :aria-selected="panel.active === p.key"
              :tabindex="panel.active === p.key ? 0 : -1"
              @click="selectTab(p.key)"
              @keydown="onTabKeydown($event, i)"
            >
              <span class="m-sheet-tab-ico" v-html="PANEL_ICONS[p.key]"></span>
              <span class="m-sheet-tab-label">{{ p.label }}</span>
              <span
                v-if="p.key === 'report' && panel.unreadReports"
                class="m-sheet-badge"
              >{{ panel.unreadReports > 9 ? '9+' : panel.unreadReports }}</span>
            </button>
          </div>

          <div id="m-tools-tabpanel" class="m-sheet-body" role="tabpanel">
            <component :is="currentComp" v-if="panel.active" />
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { PANELS } from '@/constants/actions.js'
import { PANEL_ICONS, PANEL_COMPONENTS } from '@/components/tools/panelRegistry.js'
import { usePanelStore } from '@/stores/panel.js'
import { useChatStore } from '@/stores/chat.js'
import { useMobileNav } from '@/composables/useMobileNav.js'
import { useOverlayA11y } from '@/composables/useOverlayA11y.js'

const props = defineProps({
  open: { type: Boolean, default: false }
})
const emit = defineEmits(['close'])

const panel = usePanelStore()
const chat = useChatStore()
const nav = useMobileNav()
const rootEl = ref(null)

const currentComp = computed(() => PANEL_COMPONENTS[panel.active] || null)

function selectTab(key) {
  // 用 open 而不是 toggle：点当前 tab 不应把面板关掉
  panel.open(key)
  nav.rememberPanel(key)
}

function close() {
  panel.close()
  emit('close')
}

function onTabKeydown(event, index) {
  const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']
  if (!keys.includes(event.key)) return
  event.preventDefault()
  const last = PANELS.length - 1
  let next = index
  if (event.key === 'ArrowLeft') next = index === 0 ? last : index - 1
  else if (event.key === 'ArrowRight') next = index === last ? 0 : index + 1
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = last

  selectTab(PANELS[next].key)
  const tabs = event.currentTarget.closest('.m-sheet-tabs')?.querySelectorAll('.m-sheet-tab')
  tabs?.[next]?.focus()
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      if (!panel.active) panel.open(nav.lastPanelKey.value || 'grocery')
    } else if (nav.isMobile.value) {
      if (panel.active) panel.close()
    }
  }
)

// store 触发的打开（食材清单按钮 / 历史方案复用）在移动端也要自动弹 sheet
watch(
  () => panel.active,
  (key) => {
    if (!key) return
    nav.rememberPanel(key)
    if (!props.open && nav.isMobile.value) nav.openTools()
  }
)

// 面板里的按钮会发起对话，sheet 挡着看不到回复，发送时自动收起
watch(
  () => chat.sending,
  (sending) => {
    if (sending && props.open) nav.closeTools()
  }
)

useOverlayA11y({
  rootRef: rootEl,
  isOpen: () => props.open,
  onClose: close
})
</script>

<style scoped>
.m-sheet-root {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 1600;
  height: var(--app-height, 100vh);
  height: var(--app-height, 100dvh);
  overflow: hidden;
}

.m-sheet {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  padding-top: env(safe-area-inset-top);
  padding-bottom: env(safe-area-inset-bottom);
}

.m-sheet-head {
  position: relative;
  height: 48px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 12px;
  border-bottom: 1px solid var(--border);
}

.m-sheet-back {
  position: absolute;
  left: 4px;
  top: 50%;
  transform: translateY(-50%);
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

.m-sheet-back svg {
  width: 22px;
  height: 22px;
}

.m-sheet-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-main);
}

.m-sheet-tabs {
  display: flex;
  align-items: stretch;
  /* 首尾贴住内容区左右边线，中间两个在剩余空间里等距分布 */
  justify-content: space-between;
  padding: 0 22px;
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}

.m-sheet-tab {
  position: relative;
  /* 宽度由 icon/文字自身决定，整行靠 space-between 分布 */
  flex: 0 0 auto;
  min-height: 52px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 2px;
  padding: 6px 0;
  border: none;
  background: transparent;
  color: var(--text-sub);
  font-size: 12px;
  font-family: inherit;
  cursor: pointer;
}

.m-sheet-tab.active {
  color: var(--brand);
}

.m-sheet-tab.active::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 24px;
  height: 2px;
  border-radius: 1px;
  background: var(--brand);
}

.m-sheet-tab-ico {
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.m-sheet-tab-ico :deep(svg) {
  width: 18px;
  height: 18px;
}

.m-sheet-tab-label {
  white-space: nowrap;
  line-height: 1.2;
  text-align: center;
}

.m-sheet-badge {
  position: absolute;
  top: 0;
  left: calc(50% + 7px);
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

.m-sheet-body {
  flex: 1;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  overscroll-behavior: contain;
  padding: 12px 22px 16px;
}

.m-sheet-enter-active,
.m-sheet-leave-active {
  transition: transform 0.28s cubic-bezier(0.4, 0, 0.2, 1);
}

.m-sheet-enter-from,
.m-sheet-leave-to {
  transform: translateX(100%);
}

@media (prefers-reduced-motion: reduce) {
  .m-sheet-enter-active,
  .m-sheet-leave-active {
    transition: none;
  }
}
</style>
