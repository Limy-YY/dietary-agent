<template>
  <el-dialog
    v-model="open"
    :title="mode === 'edit' ? '编辑档案' : '个人档案'"
    width="560px"
    top="8vh"
    append-to-body
    @open="onOpen"
    @closed="onClosed"
  >
    <!-- 查看态 -->
    <div v-if="mode === 'view'">
      <!-- 首次加载中 -->
      <div v-if="profile.loading && !profile.loaded" class="sk-wrap">
        <div class="skeleton sk-line" style="width: 60%"></div>
        <div class="skeleton sk-line" style="width: 80%"></div>
        <div class="skeleton sk-line" style="width: 45%"></div>
      </div>

      <!-- 加载失败：可重试，不要把「失败」当成「无档案」 -->
      <div v-else-if="profile.error && !profile.hasProfile" class="profile-empty">
        <p class="pe-title">档案加载失败</p>
        <p class="pe-sub">{{ profile.error }}</p>
        <el-button @click="retryLoad">重新加载</el-button>
      </div>

      <!-- 确认无档案（游客 / 新注册用户首次进入） -->
      <div v-else-if="!profile.hasProfile" class="profile-empty">
        <p class="pe-title">还没有个人档案</p>
        <p class="pe-sub">补充性别、年龄、身高、体重与健康目标后，膳宝才能按你的情况配餐。</p>
        <el-button type="primary" @click="enterEdit">现在建档</el-button>
      </div>

      <template v-else>
        <div class="profile-hero">
          <div class="ph-avatar">
            <img v-if="isImageAvatar" :src="p.avatar" alt="头像" />
            <span v-else>{{ p.avatar || '🍃' }}</span>
          </div>
          <div>
            <div class="ph-name">{{ profile.displayName }}</div>
            <div class="ph-sub">目标：<span class="ph-goal">{{ goalLabel }}</span></div>
          </div>
        </div>

        <div class="pf-list">
          <div class="pf-li">
            <span class="pf-k">性别</span>
            <span class="pf-v">{{ displayText(p.gender) }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">年龄</span>
            <span class="pf-v">{{ fmtValue(p.age, '岁') }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">身高</span>
            <span class="pf-v">{{ fmtValue(p.height_cm, 'cm') }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">体重</span>
            <span class="pf-v">{{ fmtValue(p.weight_kg, 'kg') }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">BMI</span>
            <span class="pf-v">{{ profile.bmi || '—' }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">活动水平</span>
            <span class="pf-v">{{ displayText(p.activity_level) }}</span>
          </div>
          <div class="pf-li">
            <span class="pf-k">疾病限制</span>
            <div class="pf-v pf-tags">
              <span v-for="item in conditionList" :key="item.id" class="pf-tag" :class="'cond-' + item.status">
                {{ item.label }} · {{ CONDITION_STATUS[item.status] }}
              </span>
              <span v-if="hasUnknownConditions" class="pf-tag pf-tag-muted">
                {{ conditionList.length ? '其余' : '' }}{{ CONDITION_STATUS.unknown }}
              </span>
            </div>
          </div>
          <div class="pf-li">
            <span class="pf-k">过敏原</span>
            <div class="pf-v pf-tags">
              <span v-for="a in p.allergies || []" :key="a" class="pf-tag">{{ a }}</span>
              <!-- null/undefined = 未问过（未填写）；空数组 = 契约约定的「无限制」 -->
              <span v-if="p.allergies == null" class="pf-tag pf-tag-muted">未填写</span>
              <span v-else-if="!p.allergies.length" class="pf-tag">无</span>
            </div>
          </div>
          <div class="pf-li">
            <span class="pf-k">能量目标</span>
            <span class="pf-v">{{ targetKcalText }}</span>
          </div>
        </div>
      </template>
    </div>

    <!-- 编辑态 -->
    <div v-else>
      <el-form label-position="top" :model="form">
        <div class="pf-group">
          <div class="pf-avatar-name">
            <div class="avatar-big" title="点击上传图片" @click="pickAvatar">
              <img v-if="isFormImageAvatar" :src="form.avatar" alt="头像" />
              <span v-else>{{ form.avatar || '🍃' }}</span>
            </div>
            <div class="pf-avatar-name-field">
              <el-form-item label="昵称" style="margin-bottom: 4px">
                <el-input v-model="form.name" maxlength="10" placeholder="怎么称呼你" />
              </el-form-item>
              <div class="avatar-upload-tip">点击头像可上传图片，自动裁成圆形</div>
            </div>
          </div>
          <input ref="avatarFileInput" type="file" accept="image/*" class="pf-file" @change="onAvatarFile" />
        </div>

        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="性别" required :class="{ 'pf-hl': isHl('gender') }">
              <el-select
                v-model="form.gender"
                placeholder="请选择性别"
                clearable
                :value-on-clear="null"
                style="width: 100%"
              >
                <el-option label="女" value="女" />
                <el-option label="男" value="男" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="年龄" required :class="{ 'pf-hl': isHl('age') }">
              <!-- 用 text 输入而非 type=number：后者在中文输入法/全角数字下会吞键，且默认居中 -->
              <el-input
                v-model="form.age"
                inputmode="numeric"
                placeholder="请输入年龄"
                style="width: 100%"
                @input="form.age = sanitizeNumber($event)"
              />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="健康目标" required :class="{ 'pf-hl': isHl('goal_code') }">
              <el-select
                v-model="form.goal_code"
                placeholder="请选择健康目标"
                clearable
                :value-on-clear="null"
                style="width: 100%"
              >
                <el-option v-for="g in GOAL_OPTIONS" :key="g.value" :label="g.label" :value="g.value" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>

        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="身高（cm）" required :class="{ 'pf-hl': isHl('height_cm') }">
              <el-input
                v-model="form.height_cm"
                class="pf-num-input"
                inputmode="decimal"
                placeholder="请输入身高"
                style="width: 100%"
                @input="form.height_cm = sanitizeNumber($event, { decimal: true })"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="体重（kg）" required :class="{ 'pf-hl': isHl('weight_kg') }">
              <el-input
                v-model="form.weight_kg"
                class="pf-num-input"
                inputmode="decimal"
                placeholder="请输入体重"
                style="width: 100%"
                @input="form.weight_kg = sanitizeNumber($event, { decimal: true })"
              />
            </el-form-item>
          </el-col>
        </el-row>

        <div class="pf-group" :class="{ 'pf-hl-group': isHl('activity_level') }">
          <span class="field-label">活动水平</span>
          <el-select
            v-model="form.activity_level"
            placeholder="未选择时按久坐少动估算"
            clearable
            :value-on-clear="null"
            style="width: 100%"
          >
            <el-option v-for="a in ACTIVITY_OPTIONS" :key="a.value" :label="a.label" :value="a.value" />
          </el-select>
          <div class="field-hint">不选择时，能量目标按「久坐少动」估算。</div>
        </div>

        <div class="pf-group" :class="{ 'pf-hl-group': isHl('conditions') }">
          <span class="field-label">疾病情况</span>
          <div class="cond-grid">
            <div v-for="id in conditionIds" :key="id" class="cond-row">
              <span class="cond-name">{{ conditionLabels[id] }}</span>
              <el-select v-model="form.conditions[id]" size="small" style="width: 120px">
                <el-option v-for="(label, key) in CONDITION_STATUS" :key="key" :label="label" :value="key" />
              </el-select>
            </div>
          </div>
          <div v-if="!conditionIds.length" class="cond-empty">疾病项目录加载中或为空，暂无法编辑疾病限制</div>
        </div>

        <div class="pf-group" :class="{ 'pf-hl-group': isHl('allergies') }">
          <span class="field-label">过敏原 / 忌口</span>
          <PillGroup v-model="form.allergies" :options="ALLERGY_OPTIONS" allow-custom />
        </div>
      </el-form>
      <div v-if="missingFields.length" class="form-error">
        请先补全：{{ missingFields.map((f) => FIELD_LABELS[f]).join('、') }}
      </div>
      <div class="modal-note">
        带 * 的核心字段需填齐后才能保存；能量目标会根据你的身高、体重、年龄、性别与活动水平自动计算。
      </div>
    </div>

    <template #footer>
      <div v-if="mode === 'view'" style="display: flex; justify-content: flex-end">
        <el-button v-if="profile.hasProfile" type="primary" @click="enterEdit">编辑档案</el-button>
      </div>
      <div v-else style="display: flex; justify-content: flex-end; gap: 10px">
        <el-button @click="cancelEdit">取消</el-button>
        <el-button type="primary" :loading="profile.saving" :disabled="!formReady" @click="save">保存</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import PillGroup from './PillGroup.vue'
import { useProfileStore } from '@/stores/profile.js'
import { useUi } from '@/composables/useUi.js'
import { fetchConditionCatalog } from '@/api/profile.js'

const ui = useUi()
const profile = useProfileStore()

const highlightFields = computed(() => new Set(ui.profileHighlight || []))

/** 展示层文案：中文名称不落业务映射表，仅用于表单选项与兜底展示 */
const GOAL_OPTIONS = [
  { value: 'maintain', label: '维持' },
  { value: 'fat_loss', label: '减脂' },
  { value: 'muscle_gain', label: '增肌' },
  { value: 'glucose_control', label: '控糖' },
  { value: 'digestive_health', label: '改善肠胃' }
]
// 病种字典从 GET /conditions/catalog 动态拉取，前端不写死
const conditionCatalog = ref([]) // [{ condition_id, name_zh }]
const conditionCatalogLoaded = ref(false)
const conditionIds = computed(() => conditionCatalog.value.map((c) => c.condition_id))
const conditionLabels = computed(() => {
  const m = {}
  conditionCatalog.value.forEach((c) => {
    m[c.condition_id] = c.name_zh || c.condition_id
  })
  return m
})
const CONDITION_STATUS = { confirmed: '已确诊', suspected: '疑似', unknown: '未填写' }
const ALLERGY_OPTIONS = ['花生', '牛奶', '海鲜', '鸡蛋', '麸质', '无']
const ACTIVITY_OPTIONS = [
  { value: '久坐少动', label: '久坐少动' },
  { value: '轻度活动', label: '轻度活动' },
  { value: '中度活动', label: '中度活动' },
  { value: '重度活动', label: '重度活动' }
]

const open = computed({
  get: () => ui.profileOpen,
  set: (v) => {
    ui.profileOpen = v
    if (!v) ui.profileHighlight = []
  }
})
const mode = computed({
  get: () => ui.profileMode,
  set: (v) => (ui.profileMode = v)
})

const p = computed(() => profile.profile || {})
const isImageAvatar = computed(() => String(p.value.avatar || '').startsWith('data:image'))
const goalLabel = computed(
  () => p.value.goal_name || GOAL_OPTIONS.find((g) => g.value === p.value.goal_code)?.label || '未填写'
)
/** 铁律 null≠0：只有 null/undefined 才判「未计算」，0 或非法值也如实呈现为数字，不做假兜底 */
const targetKcalText = computed(() => {
  const v = p.value.target_calories
  if (v == null) return '未计算'
  const n = Number(v)
  return Number.isFinite(n) ? `约 ${Math.round(n)} kcal` : '未计算'
})

const avatarFileInput = ref(null)
const isFormImageAvatar = computed(() => String(form.avatar || '').startsWith('data:image'))

const conditionList = computed(() => {
  const c = p.value.conditions || {}
  return conditionIds.value.filter((id) => c[id] && c[id].status && c[id].status !== 'unknown').map((id) => ({
    id,
    label: conditionLabels.value[id] || id,
    status: c[id].status
  }))
})

/** 三态下「未填写」≠「无」：只要还有未核查的疾病项就提示，避免把 unknown 误读成「无病」 */
const hasUnknownConditions = computed(() => {
  const c = p.value.conditions || {}
  if (!conditionIds.value.length) return true
  return conditionIds.value.some((id) => !c[id] || !c[id].status || c[id].status === 'unknown')
})

function fmtValue(v, unit) {
  if (v === null || v === undefined || v === '') return '—'
  return `${v} ${unit}`
}

/** 文本/枚举类缺失显示「未填写」，与数值类的「—」区分 */
function displayText(v) {
  return v === null || v === undefined || v === '' ? '未填写' : String(v)
}

/** 建档核心字段：填齐后后端才接受（backend/app/schemas/profile.py） */
const CORE_FIELDS = ['gender', 'age', 'height_cm', 'weight_kg', 'goal_code']
const FIELD_LABELS = {
  gender: '性别',
  age: '年龄',
  height_cm: '身高',
  weight_kg: '体重',
  goal_code: '健康目标'
}

const form = reactive({
  name: '',
  avatar: '',
  gender: null,
  age: null,
  height_cm: null,
  weight_kg: null,
  goal_code: null,
  activity_level: null,
  conditions: {},
  allergies: []
})
const backup = ref(null)
// 档案加载完成前禁用保存，避免用半截表单误覆盖真实档案
const formReady = ref(false)
// 只有用户点过保存后才显示缺失高亮，避免一打开就飘红
const attemptedSave = ref(false)

function emptyConditions() {
  const out = {}
  conditionIds.value.forEach((id) => {
    out[id] = 'unknown'
  })
  return out
}

/** 表单回到空白态：核心字段一律 null，不预填任何数值 */
function resetForm() {
  form.name = ''
  form.avatar = ''
  form.gender = null
  form.age = null
  form.height_cm = null
  form.weight_kg = null
  form.goal_code = null
  form.activity_level = null
  form.conditions = emptyConditions()
  form.allergies = []
}

/** 空值→null，有限数字原样保留（遵守 null≠0，不把 0 当成缺失吞掉） */
function numOrNull(v) {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

/**
 * 数字输入净化：全角数字转半角，只保留数字与（可选）一个小数点。
 * 不用 el-input-number 的原因：它渲染 type=number，中文输入法/全角数字下可能吞键。
 */
function sanitizeNumber(value, { decimal = false } = {}) {
  let s = String(value ?? '')
    .replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0))
    .replace(/．/g, '.')
  s = s.replace(decimal ? /[^\d.]/g : /\D/g, '')
  if (decimal) {
    const dot = s.indexOf('.')
    if (dot >= 0) s = s.slice(0, dot + 1) + s.slice(dot + 1).replace(/\./g, '')
  }
  return s
}

/** 空列表或含「无」→ 回显为 ['无']，与后端「空数组=无限制」口径对齐，保证编辑态能看到选中态 */
function toNoneList(list) {
  const arr = list || []
  return arr.length && !arr.includes('无') ? [...arr] : ['无']
}

function fillForm() {
  const pr = profile.profile || {}
  form.name = pr.name ?? ''
  form.avatar = pr.avatar ?? ''
  // 只有明确是男/女才回填；null/旧值一律留空，不默认成「女」
  form.gender = pr.gender === '男' || pr.gender === '女' ? pr.gender : null
  form.age = numOrNull(pr.age)
  form.height_cm = numOrNull(pr.height_cm)
  form.weight_kg = numOrNull(pr.weight_kg)
  form.goal_code = GOAL_OPTIONS.some((g) => g.value === pr.goal_code) ? pr.goal_code : null
  form.activity_level = ACTIVITY_OPTIONS.some((a) => a.value === pr.activity_level)
    ? pr.activity_level
    : null
  // 无档案时过敏原保持未选；已有档案才把「空数组」回显为「无」
  form.allergies = profile.hasProfile ? toNoneList(pr.allergies) : []
  const cond = emptyConditions()
  conditionIds.value.forEach((id) => {
    const st = pr.conditions && pr.conditions[id] && pr.conditions[id].status
    cond[id] = ['confirmed', 'suspected', 'unknown'].includes(st) ? st : 'unknown'
  })
  form.conditions = cond
  return {
    ...form,
    allergies: [...form.allergies],
    conditions: { ...cond }
  }
}

/** 打开/进入编辑的统一入口：先清空，再拉最新档案回填，确保无档案时是空白表单 */
async function hydrateForm() {
  formReady.value = false
  attemptedSave.value = false
  resetForm()
  await profile.load({ force: true })
  await loadConditionCatalog()
  // 字典加载后重新铺一遍 conditions，避免目录晚到导致疾病项缺失
  resetForm()
  backup.value = fillForm()
  formReady.value = true
}

async function loadConditionCatalog() {
  if (conditionCatalogLoaded.value) return
  try {
    conditionCatalog.value = (await fetchConditionCatalog()) || []
  } catch (e) {
    conditionCatalog.value = []
  } finally {
    conditionCatalogLoaded.value = true
  }
}

async function onOpen() {
  // 必须 await：load() 返回共享的 in-flight Promise，应用刚启动时也能真正等到结果，
  // 避免回填时读到空档案、用户保存时把臆造值写回（BUG-048）。
  await hydrateForm()
}

/** 查看态 / 空态进入编辑：等档案与表单就绪后再切换，避免空表单闪烁 */
async function enterEdit() {
  await hydrateForm()
  mode.value = 'edit'
}

async function retryLoad() {
  await hydrateForm()
}

function pickAvatar() {
  avatarFileInput.value && avatarFileInput.value.click()
}

async function onAvatarFile(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = '' // 允许重复选择同一张图
  if (!file) return
  if (!/^image\//.test(file.type)) {
    ElMessage.warning('请选择图片文件')
    return
  }
  const dataUrl = await cropAvatar(file)
  if (dataUrl) form.avatar = dataUrl
}

/** 居中裁成方形、压到 160px 再存 dataURL，避免大图撑爆档案字段 */
function cropAvatar(file) {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = () => {
      const img = new Image()
      img.onload = () => {
        const size = 160
        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        ctx.fillStyle = '#fff'
        ctx.fillRect(0, 0, size, size)
        const s = Math.min(img.width, img.height)
        ctx.drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, size, size)
        resolve(canvas.toDataURL('image/jpeg', 0.88))
      }
      img.onerror = () => {
        ElMessage.error('这张图读不出来，换一张试试')
        resolve(null)
      }
      img.src = reader.result
    }
    reader.onerror = () => resolve(null)
    reader.readAsDataURL(file)
  })
}

function cancelEdit() {
  attemptedSave.value = false
  const b = backup.value
  if (b) {
    Object.assign(form, {
      ...b,
      allergies: [...b.allergies],
      conditions: { ...b.conditions }
    })
  } else {
    resetForm()
  }
  mode.value = 'view'
}

/** 弹窗关闭后复位校验状态，下次打开不沿用上次的高亮/禁用 */
function onClosed() {
  attemptedSave.value = false
  formReady.value = false
}

/** 核心字段是否非法（空值或越界）；规则与后端 ProfileUpsertRequest 保持一致 */
function fieldInvalid(field) {
  if (field === 'gender') return form.gender !== '男' && form.gender !== '女'
  if (field === 'goal_code') return !GOAL_OPTIONS.some((g) => g.value === form.goal_code)
  if (form[field] == null || form[field] === '') return true
  const n = Number(form[field])
  if (field === 'age') return !Number.isInteger(n) || n < 10 || n > 100
  if (field === 'height_cm') return !Number.isFinite(n) || n < 120 || n > 220
  if (field === 'weight_kg') return !Number.isFinite(n) || n < 30 || n > 200
  return false
}

const missingFields = computed(() =>
  attemptedSave.value ? CORE_FIELDS.filter(fieldInvalid) : []
)
const isHl = (field) => highlightFields.value.has(field) || missingFields.value.includes(field)

async function save() {
  if (!formReady.value) return
  // 档案加载失败时编辑区可能是空表单；此时保存会把错误数据写回真实档案（BUG-048 变体）
  if (profile.error && !profile.hasProfile) {
    ElMessage.warning('档案尚未加载成功，请先重试加载再保存')
    return
  }
  attemptedSave.value = true
  const bad = CORE_FIELDS.filter(fieldInvalid)
  if (bad.length) {
    ElMessage.warning(`请先补全：${bad.map((f) => FIELD_LABELS[f]).join('、')}`)
    return
  }
  const payload = {
    // 昵称/头像只是展示兜底，用户没填就存 null，不写入「小膳/🍃」
    name: String(form.name || '').trim() || null,
    avatar: form.avatar || null,
    gender: form.gender,
    age: Number(form.age),
    height_cm: Number(form.height_cm),
    weight_kg: Number(form.weight_kg),
    goal_code: form.goal_code,
    // 未选择活动水平时不传该键，由后端默认「久坐少动」
    ...(form.activity_level ? { activity_level: form.activity_level } : {}),
    conditions: conditionIds.value.reduce((acc, id) => {
      acc[id] = { status: form.conditions[id] || 'unknown' }
      return acc
    }, {}),
    allergies: form.allergies.filter((x) => x && x !== '无')
  }
  try {
    await profile.save(payload)
    ElMessage.success('档案已保存')
    attemptedSave.value = false
    backup.value = fillForm()
    mode.value = 'view'
  } catch (e) {
    ElMessage.error(e.message || '保存失败，请稍后重试')
  }
}

onMounted(loadConditionCatalog)
</script>

<style scoped>
.sk-wrap {
  padding: 8px 0;
}

.profile-empty {
  padding: 16px 0 8px;
  text-align: center;
}

.pe-title {
  margin: 8px 0 6px;
  font-weight: 600;
  color: var(--text-main, #333);
}

.pe-sub {
  margin: 0 0 16px;
  font-size: 13px;
  color: var(--text-sub, #888);
  line-height: 1.6;
}

.pf-avatar-name {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}

.pf-avatar-name-field {
  flex: 1;
  min-width: 0;
}

.cond-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px 32px;
}

.cond-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}

.cond-name {
  font-size: 13px;
  color: var(--text-main, #333);
  /* 固定名称宽度，让「痛风/高血压」等字数不同的病种其输入框左缘对齐 */
  width: 3em;
  flex-shrink: 0;
}

/* clarify 补录引导：缺失字段高亮 */
.pf-hl :deep(.el-form-item__label) {
  color: #4a7c59;
  font-weight: 700;
}
.pf-hl :deep(.el-form-item__label)::before {
  content: '待补 · ';
  color: #e8942c;
  font-weight: 600;
}
.pf-hl-group .field-label {
  color: #4a7c59;
  font-weight: 700;
}
.pf-hl-group .field-label::before {
  content: '待补 · ';
  color: #e8942c;
  font-weight: 600;
}
/* 缺失字段的输入框也描边提示，避免只高亮标签 */
.pf-hl :deep(.el-input__wrapper),
.pf-hl :deep(.el-select__wrapper),
.pf-hl-group :deep(.el-input__wrapper),
.pf-hl-group :deep(.el-select__wrapper) {
  box-shadow: 0 0 0 1px #e8942c inset;
}

.field-hint {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-sub, #999);
}

/*
 * 身高/体重是纯数字输入，14px 中文占位在 30px 行高下视觉重心比年龄栏高 1px。
 * 只在「占位态」做 1px 视觉补偿；填入数字后保持几何居中。
 * 1.5x 及以上缩放时本来就没有这 1px 偏差，补偿反而会过冲，因此按设备像素比关闭。
 */
@media (max-resolution: 1.49dppx) {
  .pf-num-input :deep(.el-input__inner:placeholder-shown) {
    position: relative;
    top: 1px;
  }
}

.form-error {
  margin-top: 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #fdf3e7;
  color: #b26a12;
  font-size: 13px;
  line-height: 1.5;
}

.cond-empty {
  font-size: 12px;
  color: var(--text-sub, #999);
  padding: 4px 0;
}
</style>
