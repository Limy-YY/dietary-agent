<template>
  <div v-if="items.length" class="explain-sections">
    <section
      v-for="(sec, i) in items"
      :id="anchorId(i)"
      :key="anchorId(i)"
      class="explain-section"
    >
      <div class="es-head">
        <button
          type="button"
          class="es-toggle"
          :aria-expanded="!isCollapsed(i)"
          :aria-controls="`${anchorId(i)}-body`"
          @click="toggle(i)"
        >
          <svg
            class="es-chevron"
            :class="{ 'is-open': !isCollapsed(i) }"
            viewBox="0 0 16 16"
            width="12"
            height="12"
            aria-hidden="true"
          >
            <path
              d="M6 4l4 4-4 4"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <span class="es-title">{{ sec.title }}</span>
          <span v-if="sec.points.length" class="es-count">{{ sec.points.length }}</span>
        </button>
        <a
          class="es-anchor"
          :href="`#${anchorId(i)}`"
          :title="`「${sec.title}」锚点链接`"
          :aria-label="`「${sec.title}」锚点链接`"
          @click.prevent="onAnchor(i)"
        >#</a>
      </div>
      <ul v-show="!isCollapsed(i)" :id="`${anchorId(i)}-body`" class="es-points">
        <li v-for="(point, j) in sec.points" :key="j">{{ point }}</li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import { computed, reactive } from 'vue'

const props = defineProps({
  // 已由 normalizeSections 归一化为 [{ title, points: string[] }]
  sections: { type: Array, default: () => [] },
  // 消息 id 参与锚点，保证同一会话内多轮分节的 id 不冲突
  messageId: { type: String, default: 'msg' }
})

const items = computed(() => (Array.isArray(props.sections) ? props.sections : []))

// 默认全部展开；用户可逐节收起，状态只属于当前消息，不落库
const collapsed = reactive({})

function isCollapsed(i) {
  return Boolean(collapsed[i])
}

function toggle(i) {
  collapsed[i] = !collapsed[i]
}

function anchorId(i) {
  return `sec-${props.messageId}-${i}`
}

/** 锚点：更新地址栏 hash 并平滑定位；右键可复制该节链接 */
function onAnchor(i) {
  const id = anchorId(i)
  const el = document.getElementById(id)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  try {
    history.replaceState(null, '', `#${id}`)
  } catch (e) {
    /* file:// 等环境不允许改 history 时忽略，仍完成定位 */
  }
}
</script>

<style scoped>
.explain-sections {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}

.explain-section {
  border: 1px solid var(--border-soft, #eef0ee);
  border-radius: 10px;
  background: #fff;
  padding: 8px 12px;
}

.es-head {
  display: flex;
  align-items: center;
  gap: 6px;
}

.es-toggle {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 2px 0;
  border: none;
  background: transparent;
  color: var(--text-main, #1a1a1a);
  font-size: 14.5px;
  font-weight: 650;
  line-height: 1.5;
  text-align: left;
  cursor: pointer;
}

.es-chevron {
  flex: none;
  color: var(--brand-hover, #3d6a4b);
  transition: transform 0.18s ease;
}
.es-chevron.is-open {
  transform: rotate(90deg);
}

.es-title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.es-count {
  flex: none;
  min-width: 16px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--brand-light, #eef3ee);
  color: var(--brand-hover, #3d6a4b);
  font-size: 10.5px;
  font-weight: 700;
  line-height: 16px;
  text-align: center;
}

.es-anchor {
  flex: none;
  padding: 0 3px;
  color: var(--text-sub, #b0b0b0);
  font-size: 13px;
  line-height: 18px;
  text-decoration: none;
  opacity: 0;
  transition: opacity 0.15s, color 0.15s;
}
.explain-section:hover .es-anchor,
.es-anchor:focus-visible {
  opacity: 1;
}
.es-anchor:hover {
  color: var(--brand-hover, #3d6a4b);
}

.es-points {
  margin: 4px 0 2px;
  padding-left: 22px;
  color: var(--text-main, #1a1a1a);
  font-size: 14.5px;
  line-height: 1.75;
}
.es-points li {
  margin: 4px 0;
}
.es-points li::marker {
  color: var(--brand, #4a7c59);
}

@media (hover: none) {
  .es-anchor {
    opacity: 0.55;
  }
}
</style>
