<template>
  <aside class="tool-panel" :class="{ open: panel.active }">
    <div class="panel-inner">
      <div class="panel-header-title">
        <span class="panel-head-ico" v-html="PANEL_ICONS[panel.active]"></span>
        <span>{{ currentTitle }}</span>
        <span class="type-tag" :class="PANELS.find((x) => x.key === panel.active)?.type">
          {{ PANEL_TYPES[panel.active] }}
        </span>
        <button class="panel-close" title="收起面板" @click="panel.close()">✕</button>
      </div>
      <div class="panel-body">
        <component :is="currentComp" v-if="panel.active" />
      </div>
    </div>
  </aside>

  <aside class="icon-sidebar">
    <button class="toggle-sidebar-btn" title="收起 / 展开工具" @click="iconsCollapsed = !iconsCollapsed">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="4" y="3" width="16" height="10" rx="2" ry="2" />
        <polyline points="8 17 12 21 16 17" />
      </svg>
    </button>

    <div class="tools-group" :class="{ hidden: iconsCollapsed }">
      <button
        v-for="p in PANELS"
        :key="p.key"
        :data-key="p.key"
        class="tool-icon"
        :class="{ active: panel.active === p.key }"
        @click="panel.toggle(p.key)"
      >
        <span class="tool-ico" v-html="PANEL_ICONS[p.key]"></span>
        <span class="tool-label">
          <span class="line">{{ p.line1 }}</span>
          <span class="line">{{ p.line2 }}</span>
        </span>
        <span v-if="p.key === 'report' && panel.unreadReports" class="tool-badge">{{ panel.unreadReports }}</span>
      </button>
    </div>
  </aside>
</template>

<script setup>
import { computed, ref } from 'vue'
import { PANELS, PANEL_TITLES, PANEL_TYPES } from '@/constants/actions.js'
import { usePanelStore } from '@/stores/panel.js'
import { PANEL_ICONS, PANEL_COMPONENTS } from './panelRegistry.js'

const panel = usePanelStore()
const iconsCollapsed = ref(false)

const currentComp = computed(() => PANEL_COMPONENTS[panel.active] || null)
const currentTitle = computed(() => PANEL_TITLES[panel.active] || '')
</script>
