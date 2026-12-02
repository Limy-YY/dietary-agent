import { nextTick, onBeforeUnmount, watch } from 'vue'

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * 轻量 overlay 无障碍辅助：打开时聚焦第一个可聚焦元素，关闭时还原焦点。
 * Escape 只在焦点位于本层内时响应，避免和上层 Element Plus 弹窗抢按键。
 * 不做完整 Tab 焦点陷阱，保持实现简单、低风险。
 */
export function useOverlayA11y({ rootRef, isOpen, onClose }) {
  let lastFocused = null
  let active = false

  const getRoot = () => (typeof rootRef === 'function' ? rootRef() : rootRef?.value)

  function onKeydown(event) {
    if (event.key !== 'Escape') return
    const root = getRoot()
    if (!root) return
    if (!root.contains(document.activeElement)) return
    event.preventDefault()
    event.stopPropagation()
    onClose?.()
  }

  function activate() {
    if (active) return
    active = true
    lastFocused = document.activeElement
    document.addEventListener('keydown', onKeydown)
    nextTick(() => {
      const root = getRoot()
      if (!root) return
      const target = root.querySelector(FOCUSABLE) || root
      target?.focus?.()
    })
  }

  function deactivate() {
    if (!active) return
    active = false
    document.removeEventListener('keydown', onKeydown)
    if (lastFocused && lastFocused.isConnected) lastFocused.focus?.()
    lastFocused = null
  }

  watch(isOpen, (open) => (open ? activate() : deactivate()), { immediate: true })
  onBeforeUnmount(deactivate)

  return { deactivate }
}
