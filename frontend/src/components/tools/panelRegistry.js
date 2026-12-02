import { markRaw } from 'vue'
import GroceryPanel from './panels/GroceryPanel.vue'
import CurrentPlanPanel from './panels/CurrentPlanPanel.vue'
import HistoryPanel from './panels/HistoryPanel.vue'
import ReportPanel from './panels/ReportPanel.vue'

/**
 * 四个工具面板的图标与组件映射，桌面 ToolRail 和移动端 MobileToolsSheet 共用。
 * 面板列表 / 标题 / 类型仍在 src/constants/actions.js。
 */

/* 与 main.html 原型一致的线性图标 */
export const PANEL_ICONS = {
  grocery:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="9" y1="21" x2="9" y2="9"/></svg>',
  current_plan:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
  history:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>',
  report:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/></svg>'
}

export const PANEL_COMPONENTS = {
  grocery: markRaw(GroceryPanel),
  current_plan: markRaw(CurrentPlanPanel),
  history: markRaw(HistoryPanel),
  report: markRaw(ReportPanel)
}
