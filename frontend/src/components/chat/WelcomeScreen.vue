<template>
  <div class="welcome-screen">
    <div v-if="!profile.hasProfile" class="ws-profile-hint">
      <div class="ws-profile-text">
        <strong>还没有个人档案</strong>
        <span>首次使用（注册 / 游客）时没有档案是正常的；先建档，膳宝才能按你的情况配餐。</span>
      </div>
      <button class="ws-profile-btn" type="button" @click="openProfile">现在建档</button>
    </div>
    <div class="ws-logo"><img :src="logo" alt="膳宝" /></div>
    <div class="ws-title">今天想吃点什么？</div>
    <div class="ws-sub">说说你的想法，或者直接选一个下面的事开始。</div>
    <div class="ws-chips">
      <button class="ws-chip" @click="$emit('pick', '生成一日三餐')">安排今天三餐</button>
      <button class="ws-chip" @click="$emit('pick', '生成一周食谱')">排一周食谱</button>
      <button class="ws-chip" @click="$emit('pick', '推荐一餐搭配')">推荐一餐</button>
      <button class="ws-chip" @click="$emit('pick', '生成方案膳食报告')">看膳食报告</button>
    </div>
  </div>
</template>

<script setup>
import logo from '@/assets/logo.jpg'
import { useProfileStore } from '@/stores/profile.js'
import { useUi } from '@/composables/useUi.js'

defineEmits(['pick'])

const profile = useProfileStore()
const ui = useUi()

function openProfile() {
  // 「现在建档」直接进编辑态，不再先展示一次空档案视图
  ui.profileMode = 'edit'
  ui.profileOpen = true
}
</script>

<style scoped>
.ws-profile-hint {
  width: min(560px, 100%);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 0 auto 22px;
  padding: 14px 16px;
  border: 1px solid var(--brand-medium, #dce8df);
  border-radius: 14px;
  background: var(--brand-light, #eef3ee);
  text-align: left;
}

.ws-profile-text {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ws-profile-text strong {
  font-size: 14px;
  color: var(--text-main, #1f2329);
}

.ws-profile-text span {
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-sub, #6b7280);
}

.ws-profile-btn {
  flex-shrink: 0;
  border: none;
  border-radius: 999px;
  background: var(--brand, #4a7c59);
  color: #fff;
  font-size: 13px;
  padding: 8px 16px;
  cursor: pointer;
}

.ws-profile-btn:hover {
  background: var(--brand-hover, #3d6a4b);
}

@media (max-width: 560px) {
  .ws-profile-hint {
    flex-direction: column;
    align-items: stretch;
  }

  .ws-profile-btn {
    align-self: flex-end;
  }
}
</style>
