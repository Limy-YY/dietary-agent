<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-brand">
        <div class="brand-logo"><img :src="logo" alt="膳宝" /></div>
        <div class="brand-text">
          <h1>膳宝</h1>
          <p>会对话的膳食搭配智能体</p>
        </div>
      </div>

      <div class="pill-row auth-switch">
        <button
          type="button"
          class="pill"
          :class="{ on: mode === 'login' }"
          @click="switchMode('login')"
        >
          登录
        </button>
        <button
          type="button"
          class="pill"
          :class="{ on: mode === 'register' }"
          @click="switchMode('register')"
        >
          注册
        </button>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        class="auth-form"
      >
        <el-form-item v-if="mode === 'register'" label="昵称（可选）" prop="nickname">
          <el-input
            v-model="form.nickname"
            maxlength="20"
            placeholder="怎么称呼你"
            autocomplete="nickname"
          />
        </el-form-item>

        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            placeholder="3–32 位字母、数字或下划线"
            autocomplete="username"
          />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="至少 8 位"
            :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-form-item v-if="mode === 'register'" label="确认密码" prop="confirmPassword">
          <el-input
            v-model="form.confirmPassword"
            type="password"
            show-password
            placeholder="再输入一次密码"
            autocomplete="new-password"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-form-item v-if="mode === 'login'" class="tight-item">
          <el-checkbox v-model="form.remember">记住我（7 天内免登录）</el-checkbox>
        </el-form-item>

        <el-form-item v-if="mode === 'register'" prop="agreed" class="tight-item">
          <el-checkbox v-model="form.agreed">
            我已阅读并同意《用户协议》与《隐私政策》
          </el-checkbox>
        </el-form-item>

        <p v-if="errorText" class="auth-error">{{ errorText }}</p>

        <el-button
          class="auth-submit"
          type="primary"
          size="large"
          :loading="submitting"
          @click="submit"
        >
          {{ mode === 'login' ? '登录' : '注册并登录' }}
        </el-button>
      </el-form>

      <div class="auth-divider"><span>或</span></div>

      <el-button class="auth-guest" size="large" :loading="guestLoading" @click="enterAsGuest">
        游客体验（免注册）
      </el-button>
      <p class="auth-hint">游客数据仅保存在当前浏览器，清除浏览器数据后将无法找回。</p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import logo from '@/assets/logo.jpg'
import { useAuthStore } from '@/stores/auth.js'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const mode = ref('login')
const submitting = ref(false)
const guestLoading = ref(false)
const errorText = ref('')
const formRef = ref(null)

const form = reactive({
  username: '',
  password: '',
  nickname: '',
  confirmPassword: '',
  remember: false,
  agreed: false
})

function validateConfirm(_rule, value, callback) {
  if (mode.value !== 'register') return callback()
  if (!value) return callback(new Error('请再次输入密码'))
  if (value !== form.password) return callback(new Error('两次输入的密码不一致'))
  callback()
}

function validateAgreement(_rule, value, callback) {
  if (mode.value === 'register' && !value) {
    return callback(new Error('请先阅读并同意用户协议'))
  }
  callback()
}

function validateUsername(_rule, value, callback) {
  if (value && String(value).toLowerCase().startsWith('guest_')) {
    return callback(new Error('用户名不能以 guest_ 开头'))
  }
  callback()
}

const rules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    {
      pattern: /^[A-Za-z0-9_]{3,32}$/,
      message: '3–32 位字母、数字或下划线',
      trigger: 'blur'
    },
    { validator: validateUsername, trigger: 'blur' }
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 8, max: 64, message: '密码长度 8–64 位', trigger: 'blur' }
  ],
  confirmPassword: [{ validator: validateConfirm, trigger: 'blur' }],
  agreed: [{ validator: validateAgreement, trigger: 'change' }]
}

function safeRedirect() {
  const target = String(route.query.redirect || '/')
  return target.startsWith('/') && !target.startsWith('//') ? target : '/'
}

function switchMode(next) {
  if (mode.value === next) return
  mode.value = next
  errorText.value = ''
  formRef.value?.clearValidate()
}

async function submit() {
  if (submitting.value) return
  errorText.value = ''
  try {
    await formRef.value.validate()
  } catch {
    return
  }
  submitting.value = true
  const wasLogin = mode.value === 'login'
  try {
    if (wasLogin) {
      await auth.login({
        username: form.username.trim(),
        password: form.password,
        remember: form.remember
      })
    } else {
      await auth.register({
        username: form.username.trim(),
        password: form.password,
        nickname: form.nickname.trim() || undefined
      })
    }
    await router.replace(safeRedirect())
    ElMessage.success(wasLogin ? '登录成功' : '注册成功，已自动登录')
  } catch (e) {
    submitting.value = false
    errorText.value = e?.message || '操作失败，请稍后再试'
  }
}

async function enterAsGuest() {
  if (guestLoading.value) return
  errorText.value = ''
  guestLoading.value = true
  try {
    await auth.guest()
    // 等懒加载 chunk 解析 + 守卫通过 + 导航确认后再提示，避免 loading 先复位、
    // 旧页面停留、toast 与整页切换叠加造成的抖动。
    await router.replace(safeRedirect())
    ElMessage.success('已进入游客体验')
  } catch (e) {
    // 失败才复位 loading，让用户可以重试；成功路径随导航卸载，保持 loading 到切走
    guestLoading.value = false
    errorText.value = e?.message || '游客体验暂时不可用'
  }
}

onMounted(() => {
  // Vite dev 首次进入 ChatView 才现场编译整棵组件树，在登录页空闲时预热，
  // 减少游客点击后「延迟进入」的等待（与路由懒加载是同一模块，不会重复加载）。
  if (import.meta.env.DEV) import('@/views/ChatView.vue')
})
</script>

<style scoped>
.auth-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 16px;
  overflow-y: auto;
  box-sizing: border-box;
  background: linear-gradient(135deg, #f3f8f4 0%, #fbfbfb 55%, #eef3ee 100%);
}

.auth-card {
  width: 100%;
  max-width: 420px;
  background: #fff;
  border: 1px solid var(--border-strong, #e3e3e3);
  border-radius: 16px;
  box-shadow: 0 18px 50px rgba(0, 0, 0, 0.18);
  padding: 30px 30px 24px;
}

.auth-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 22px;
}

.brand-logo {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid var(--brand-medium, #dce8df);
  background: var(--brand-light, #eef3ee);
  flex-shrink: 0;
}

.brand-logo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.brand-text h1 {
  margin: 0;
  font-size: 22px;
  line-height: 1.2;
  color: var(--text-main, #1f2329);
}

.brand-text p {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--text-sub, #8a8f99);
}

.auth-switch {
  margin-bottom: 18px;
}

.auth-form :deep(.el-form-item__label) {
  font-weight: 600;
  color: var(--text-main, #1f2329);
}

.tight-item :deep(.el-form-item__content) {
  margin-top: -4px;
}

.auth-error {
  margin: 2px 0 12px;
  color: #d14343;
  font-size: 13px;
  line-height: 1.5;
}

.auth-submit {
  width: 100%;
  border-radius: 999px;
  height: 42px;
  font-size: 15px;
}

.auth-divider {
  position: relative;
  text-align: center;
  margin: 18px 0 14px;
  color: var(--text-sub, #8a8f99);
  font-size: 12px;
}

.auth-divider::before,
.auth-divider::after {
  content: '';
  position: absolute;
  top: 50%;
  width: 38%;
  height: 1px;
  background: var(--border-strong, #e3e3e3);
}

.auth-divider::before {
  left: 0;
}

.auth-divider::after {
  right: 0;
}

.auth-divider span {
  position: relative;
  background: #fff;
  padding: 0 10px;
}

.auth-guest {
  width: 100%;
  border-radius: 999px;
  height: 42px;
}

.auth-hint {
  margin: 10px 0 0;
  color: var(--text-sub, #8a8f99);
  font-size: 12px;
  text-align: center;
  line-height: 1.6;
}
</style>
