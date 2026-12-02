<template>
  <div class="chat-input-area">
    <div class="preset-chips-wrap">
      <button
        v-for="c in chips"
        :key="c.key"
        class="chip"
        :class="{ report: c.report }"
        :disabled="sending"
        @click="$emit('send', c.phrase)"
      >
        {{ c.text }}
      </button>
    </div>

    <div class="input-wrap">
      <textarea
        ref="taEl"
        v-model="draft"
        rows="1"
        :placeholder="placeholder"
        :disabled="sending"
        @input="autoGrow"
        @keydown="onKeydown"
      ></textarea>

      <button v-if="sending" class="send-btn" title="停止生成" @click="$emit('stop')">
        <svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="1.5" /></svg>
      </button>
      <button v-else class="send-btn" title="发送" @click="submit">
        <svg viewBox="0 0 24 24"><path d="M12 20V4M5 11l7-7 7 7" /></svg>
      </button>
    </div>

    <p v-if="isMobile" class="composer-disclaimer">内容由 AI 生成，请注意核实</p>
  </div>
</template>

<script setup>
import { nextTick, ref } from 'vue'
import { PRESET_CHIPS } from '@/constants/actions.js'
import { useMobileNav } from '@/composables/useMobileNav.js'

const props = defineProps({
  sending: { type: Boolean, default: false }
})
const emit = defineEmits(['send', 'stop'])

const { isMobile } = useMobileNav()
const draft = ref('')
const taEl = ref(null)

// 手机窄屏放不下 17 个字的占位文案（16px 字号会折成两行被裁），改用短句
const placeholder = window.matchMedia?.('(max-width: 768px)').matches
  ? '聊聊你的配餐需求'
  : '和助手聊聊，咨询配餐或营养建议'

/** 固定 5 个快捷，和 main.html 原型一致；后端 suggestions 不再往这里叠加 */
const chips = PRESET_CHIPS

function autoGrow() {
  nextTick(() => {
    const el = taEl.value
    if (!el) return
    el.style.height = '32px'
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
    el.style.overflowY = el.scrollHeight > 120 ? 'auto' : 'hidden'
  })
}

function submit() {
  if (props.sending) return
  emit('send', draft.value.trim())
  draft.value = ''
  nextTick(autoGrow)
}

function onKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    submit()
  }
}
</script>

<style scoped>
.composer-disclaimer {
  margin: 8px auto 0;
  text-align: center;
  font-size: 11px;
  line-height: 1.5;
  color: var(--text-sub);
}
</style>
