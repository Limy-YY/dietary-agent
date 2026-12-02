<template>
  <div class="pill-row">
    <button
      v-for="opt in pillOptions"
      :key="opt"
      type="button"
      class="pill"
      :class="{ on: modelValue.includes(opt), off: !modelValue.includes(opt) }"
      @click="toggle(opt)"
    >
      {{ opt }}
    </button>

    <template v-if="allowCustom">
      <!-- 输入框与计数器绑定成一组，避免 flex 换行把「0/12」单独折到下一行 -->
      <span v-if="adding" class="pill-input-group">
        <input
          ref="inputEl"
          v-model="draft"
          class="pill-input"
          placeholder="输入过敏原"
          :maxlength="maxLength"
          :title="`回车或点「添加」确认，最多 ${maxLength} 个字符`"
          @input="emit('invalid', '')"
          @keydown.enter.prevent="confirmCustom('enter')"
          @blur="confirmCustom('blur')"
        />
        <span
          class="pill-count"
          :class="{ over: draftChars > maxLength, limit: draftChars === maxLength }"
        >
          {{ draftChars }}/{{ maxLength }}
        </span>
        <button
          type="button"
          class="pill-confirm"
          @mousedown.prevent
          @click="confirmCustom('button')"
        >
          添加
        </button>
      </span>
      <button v-else type="button" class="pill-add" @click="startAdd">＋ 自定义</button>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  options: { type: Array, default: () => [] },
  allowCustom: { type: Boolean, default: false },
  maxLength: { type: Number, default: 12 },
  maxCount: { type: Number, default: 10 }
})
const emit = defineEmits(['update:modelValue', 'invalid'])

const adding = ref(false)
const draft = ref('')
const inputEl = ref(null)
// 与原生 maxlength 的计数口径一致（UTF-16），避免 emoji 等场景计数器与截断位置对不上
const draftChars = computed(() => draft.value.length)
// 预设项 + 已添加的自定义项（否则自定义项写进模型却不会渲染成胶囊）
const pillOptions = computed(() => [
  ...props.options,
  ...props.modelValue.filter((x) => !props.options.includes(x))
])

function toggle(opt) {
  emit('invalid', '')
  const list = [...props.modelValue]
  const NONE = '无'
  if (opt === NONE) {
    // 「无」= 清空其它选项（无限制）；再点一次仍保持「无」，不进入「什么都没选」的歧义态
    emit('update:modelValue', [NONE])
    return
  }
  const idx = list.indexOf(opt)
  if (idx >= 0) list.splice(idx, 1)
  else list.push(opt)
  emit('update:modelValue', list.filter((x) => x !== NONE))
}

function startAdd() {
  emit('invalid', '')
  adding.value = true
  nextTick(() => inputEl.value && inputEl.value.focus())
}

function reject(message, source) {
  emit('invalid', message)
  if (source !== 'blur') {
    // 回车/点「添加」被拒时保持输入态，方便用户直接修改
    nextTick(() => inputEl.value && inputEl.value.focus())
    return
  }
  draft.value = ''
  adding.value = false
}

function confirmCustom(source = 'enter') {
  // 回车/点击后输入框卸载会再触发一次 blur，必须阻止重复处理
  if (!adding.value) return
  const v = draft.value.trim()

  if (!v) {
    // 失焦空值视为取消；回车或点「添加」提交空值才提示
    if (source === 'blur') {
      draft.value = ''
      adding.value = false
    } else {
      reject('请输入过敏原名称', source)
    }
    return
  }
  if (v.length > props.maxLength) {
    return reject(`自定义过敏原最多 ${props.maxLength} 个字符`, source)
  }
  if (props.modelValue.includes(v)) {
    return reject(`「${v}」已在列表中`, source)
  }
  if (props.options.includes(v)) {
    return reject(`「${v}」是预设选项，请直接点选`, source)
  }
  const real = props.modelValue.filter((x) => x !== '无')
  if (real.length >= props.maxCount) {
    return reject(`最多添加 ${props.maxCount} 项过敏原`, source)
  }

  emit('update:modelValue', [...real, v])
  emit('invalid', '')
  draft.value = ''
  adding.value = false
}
</script>

<style scoped>
.pill-row {
  align-items: center;
}

/* 胶囊/输入框/添加入口统一 31px 高，文字用 flex 垂直居中；避免按钮默认 padding 让中文偏下 */
.pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 31px;
  padding: 0 14px;
  box-sizing: border-box;
  line-height: 1;
}

.pill-add {
  height: 31px;
  padding: 0 12px;
  box-sizing: border-box;
}

.pill-input {
  /* 91px = 左右各 13px 留白 + 占位文字宽度，保证「输入过敏原」左右间距一致 */
  width: 91px;
  height: 31px;
  /* 原生 input 的中文占位在 31px 高下略偏上，下移 2px 与胶囊文字中心对齐 */
  padding: 2px 12px 0;
  box-sizing: border-box;
}

.pill-input-group {
  display: inline-flex;
  align-items: center;
  height: 31px;
  gap: 6px;
  flex: 0 0 auto;
  white-space: nowrap;
}

.pill-count {
  align-self: center;
  font-size: 11px;
  color: var(--text-sub, #999);
  white-space: nowrap;
}
.pill-count.limit {
  color: #e8942c;
}
.pill-count.over {
  color: #d14343;
}

.pill-confirm {
  height: 31px;
  padding: 0 12px;
  border: 1px solid var(--brand);
  border-radius: 999px;
  background: var(--brand);
  color: #fff;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.pill-confirm:hover {
  background: var(--brand-hover);
}
</style>
