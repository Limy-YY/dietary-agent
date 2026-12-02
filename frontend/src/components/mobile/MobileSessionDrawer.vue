<template>
  <Teleport to="body">
    <Transition name="m-drawer">
      <div v-if="open" ref="rootEl" class="m-drawer-root" tabindex="-1">
        <div class="m-drawer-backdrop" aria-hidden="true" @click="close"></div>
        <SessionSidebar
          class="mobile-session-drawer"
          :collapsed="false"
          drawer
          role="dialog"
          aria-modal="true"
          aria-label="会话列表"
          id="mobile-session-drawer"
          @close="close"
        />
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { ref } from 'vue'
import SessionSidebar from '@/components/sidebar/SessionSidebar.vue'
import { useOverlayA11y } from '@/composables/useOverlayA11y.js'

const props = defineProps({
  open: { type: Boolean, default: false }
})
const emit = defineEmits(['close'])

const rootEl = ref(null)

function close() {
  emit('close')
}

useOverlayA11y({
  rootRef: rootEl,
  isOpen: () => props.open,
  onClose: close
})
</script>

<style scoped>
.m-drawer-root {
  position: fixed;
  inset: 0;
  z-index: 1500;
}

.m-drawer-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(20, 26, 22, 0.42);
}

.m-drawer-enter-active,
.m-drawer-leave-active {
  transition: opacity 0.24s ease;
}

.m-drawer-enter-from,
.m-drawer-leave-to {
  opacity: 0;
}

.m-drawer-enter-active .mobile-session-drawer,
.m-drawer-leave-active .mobile-session-drawer {
  transition: transform 0.28s cubic-bezier(0.4, 0, 0.2, 1);
}

.m-drawer-enter-from .mobile-session-drawer,
.m-drawer-leave-to .mobile-session-drawer {
  transform: translateX(-100%);
}

@media (prefers-reduced-motion: reduce) {
  .m-drawer-enter-active,
  .m-drawer-leave-active,
  .m-drawer-enter-active .mobile-session-drawer,
  .m-drawer-leave-active .mobile-session-drawer {
    transition: none;
  }
}
</style>
