<template>
  <aside class="sidebar-left" :class="{ collapsed }">
    <div class="logo-area">
      <div class="model-logo"><img :src="logo" alt="膳宝" /></div>
      <span class="model-name">膳宝</span>
      <span class="model-desc">膳食智能体</span>
    </div>

    <button class="new-chat-btn" @click="handleNewChat"><span>＋</span> 开启新对话</button>

    <div class="chat-history-list">
      <template v-for="group in chat.groupedSessions" :key="group.label">
        <div class="history-label">{{ group.label }}</div>
        <div
          v-for="s in group.list"
          :key="s.id"
          class="history-item"
          :class="{ active: s.id === chat.activeId }"
          @click="handleSwitch(s.id)"
        >
          <span>{{ s.title }}</span>
          <el-dropdown trigger="click" placement="bottom-end" @command="(cmd) => onCommand(cmd, s)">
            <span class="more-btn" title="会话操作" aria-label="会话操作" @click.stop>···</span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="rename">重命名</el-dropdown-item>
                <el-dropdown-item command="delete" divided>删除会话</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </template>

      <div v-if="!chat.groupedSessions.length" class="history-empty">还没有会话，点上面「开启新对话」</div>
    </div>

    <div class="sidebar-user">
      <div v-if="menuOpen" class="user-menu">
        <button class="menu-item" @click="openProfile"><span>👤</span> 个人档案</button>
        <div class="menu-divider"></div>
        <button class="menu-item" @click="logout"><span>🚪</span> 退出登录</button>
      </div>
      <button class="user-profile-btn" @click.stop="menuOpen = !menuOpen">
        <div class="avatar-img">
          <img v-if="isImageAvatar" :src="displayAvatar" alt="头像" />
          <span v-else>{{ displayAvatar }}</span>
        </div>
        <div class="user-info">
          <div class="user-name">{{ displayName }}</div>
          <div class="user-status">
            {{ profile.goalText ? profile.goalText + '期进行中' : '档案未完善' }}
          </div>
        </div>
        <span style="color: #bdbdbd; font-size: 18px">⋯</span>
      </button>
    </div>
  </aside>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useChatStore } from '@/stores/chat.js'
import { useProfileStore } from '@/stores/profile.js'
import { useAuthStore } from '@/stores/auth.js'
import { useUi } from '@/composables/useUi.js'
import logo from '@/assets/logo.jpg'

const props = defineProps({
  collapsed: { type: Boolean, default: false },
  /** 作为移动端抽屉使用时传 true：选择会话 / 新建 / 档案 / 退出后通知外层关闭 */
  drawer: { type: Boolean, default: false }
})

const emit = defineEmits(['close'])

function closeIfDrawer() {
  if (props.drawer) emit('close')
}

function handleNewChat() {
  chat.newChat()
  closeIfDrawer()
}

function handleSwitch(id) {
  chat.switchSession(id)
  closeIfDrawer()
}

const chat = useChatStore()
const profile = useProfileStore()
const auth = useAuthStore()
const router = useRouter()
const ui = useUi()
const menuOpen = ref(false)

const displayName = computed(() => profile.displayName)
const displayAvatar = computed(() => profile.profile?.avatar || '🍃')
const isImageAvatar = computed(() => String(displayAvatar.value || '').startsWith('data:image'))

async function onCommand(cmd, session) {
  if (cmd === 'rename') {
    let value
    try {
      const res = await ElMessageBox.prompt('给这个会话起个名字', '重命名', {
        inputValue: session.title,
        inputPattern: /^.{1,24}$/,
        inputErrorMessage: '1～24 个字符',
        confirmButtonText: '保存',
        cancelButtonText: '取消'
      })
      value = res.value
    } catch (e) {
      return /* 用户取消 */
    }
    try {
      await chat.renameSession(session.id, value)
      ElMessage.success('会话已重命名')
    } catch (e) {
      /* 后端错误已由 http 拦截器提示，这里不再重复弹 */
    }
    return
  }

  if (cmd === 'delete') {
    try {
      await ElMessageBox.confirm(`删除「${session.title}」？将从服务端删除该会话。`, '删除会话', {
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        type: 'warning'
      })
      try {
        await chat.removeSession(session.id)
        ElMessage.success('会话已删除')
      } catch (e) {
        /* 后端错误已由 http 拦截器提示 */
      }
    } catch (e) {
      /* 用户取消 */
    }
  }
}

function openProfile() {
  menuOpen.value = false
  ui.profileMode = 'view'
  ui.profileOpen = true
  closeIfDrawer()
}

async function logout() {
  menuOpen.value = false
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '退出登录', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning',
      customClass: 'app-confirm-box'
    })
  } catch (e) {
    return /* 用户取消 */
  }
  closeIfDrawer()
  auth.logout()
  chat.clearAll()
  profile.reset()
  router.replace('/login')
}

function onDocClick(e) {
  if (!e.target.closest('.sidebar-user')) menuOpen.value = false
}

onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))
</script>

<style scoped>
.history-empty {
  font-size: 12.5px;
  color: var(--text-sub);
  padding: 10px 12px;
  line-height: 1.7;
}

.more-btn :deep(span) {
  display: inline-flex;
}
</style>
