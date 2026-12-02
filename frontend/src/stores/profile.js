import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { fetchProfile, updateProfile } from '@/api/profile.js'
import { useAuthStore } from '@/stores/auth.js'

export const useProfileStore = defineStore('profile', () => {
  const auth = useAuthStore()
  const profile = ref(null)
  const loading = ref(false)
  // 至少有一次请求成功落定（含 1004→null 的「确认无档案」），用于区分「加载中 / 无档案」
  const loaded = ref(false)
  const saving = ref(false)
  const error = ref('')

  // 同一时刻只允许一个 GET 在飞，所有调用方共享同一个 Promise（BUG-048 的 await 才能真正等到结果）
  let inflight = null
  // 登出/切号后递增，丢弃旧账号的请求结果
  let epoch = 0

  // 唯一展示名：档案昵称 → 账号昵称 → 用户名 → 品牌兜底。
  // 弹窗 hero 与左下角用户区都读这里，避免两处兜底链不一致（BUG-068）。
  const displayName = computed(
    () => profile.value?.name || auth.user?.nickname || auth.user?.username || '小膳'
  )
  const avatar = computed(() => profile.value?.avatar || '🍃')
  const goalText = computed(() => profile.value?.goal_name || '')
  const targetKcal = computed(() => {
    const v = profile.value?.target_calories
    if (v == null) return null
    const n = Number(v)
    return Number.isFinite(n) ? n : null
  })
  const bmi = computed(() => {
    if (!profile.value?.height_cm || !profile.value?.weight_kg) return ''
    const h = Number(profile.value.height_cm) / 100
    return (Number(profile.value.weight_kg) / (h * h)).toFixed(1)
  })
  const hasProfile = computed(() => Boolean(profile.value))

  async function load({ force = false } = {}) {
    if (inflight) return inflight
    // 只有「已确认有档案」才复用缓存；无档案/上次失败时再次打开会重新校验，
    // 以便发现 Agent 在对话中新建/更新的档案。force=true 时强制回源。
    if (!force && loaded.value && profile.value) return profile.value

    const myEpoch = epoch
    loading.value = true
    error.value = ''
    const p = (async () => {
      try {
        const next = await fetchProfile() // 1004 → null
        if (myEpoch === epoch) {
          profile.value = next
          loaded.value = true
        }
        return next
      } catch (e) {
        if (myEpoch === epoch) {
          error.value = e.message || '档案加载失败'
          loaded.value = false // 失败不标记已加载，下次打开可重试
        }
        return profile.value
      } finally {
        if (myEpoch === epoch) {
          loading.value = false
          inflight = null
        }
      }
    })()
    inflight = p
    return p
  }

  async function save(payload) {
    saving.value = true
    try {
      const next = await updateProfile(payload)
      if (next) {
        profile.value = next
        loaded.value = true
        error.value = ''
      }
      return next
    } finally {
      saving.value = false
    }
  }

  function reset() {
    epoch += 1
    inflight = null
    profile.value = null
    loading.value = false
    loaded.value = false
    saving.value = false
    error.value = ''
  }

  return {
    profile,
    loading,
    loaded,
    saving,
    error,
    displayName,
    avatar,
    goalText,
    targetKcal,
    bmi,
    hasProfile,
    load,
    save,
    reset
  }
})
