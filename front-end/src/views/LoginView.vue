<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import AuthLayout from '../components/AuthLayout.vue'
import { getSuccessPath, login, LoginError } from '../services/auth'

const storageKey = 'agent-workspace:remembered-email'
function readRememberedEmail() {
  try { return localStorage.getItem(storageKey) || '' } catch { return '' }
}

const email = ref(readRememberedEmail())
const password = ref('')
const rememberEmail = ref(Boolean(email.value))
const showPassword = ref(false)
const isSubmitting = ref(false)
const isSuccess = ref(false)
const serverError = ref('')
const errors = reactive({ email: '', password: '' })
const emailInput = ref<HTMLInputElement>()
const passwordInput = ref<HTMLInputElement>()
const errorSummary = ref<HTMLDivElement>()
const layout = ref<InstanceType<typeof AuthLayout>>()
const router = useRouter()
const route = useRoute()
const sessionNotice = computed(() => route.query.reason === 'service-unavailable'
  ? '暂时无法确认登录状态，请检查账户服务后重试。'
  : route.query.reason === 'session-expired' ? '请登录后访问工作空间。' : '')
let viewActive = true
onBeforeUnmount(() => { viewActive = false })

function validate(field: 'email' | 'password') {
  if (isSuccess.value) return
  if (field === 'email') {
    errors.email = !email.value.trim() ? '请输入你的邮箱地址。'
      : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim()) ? '请输入有效的邮箱地址。' : ''
  } else {
    errors.password = !password.value ? '请输入你的密码。' : ''
  }
}

function editField(field: 'email' | 'password') {
  errors[field] = ''
  serverError.value = ''
}

function updateRememberedEmail() {
  try {
    if (rememberEmail.value) localStorage.setItem(storageKey, email.value.trim())
    else localStorage.removeItem(storageKey)
  } catch { /* Login remains usable when browser storage is unavailable. */ }
}

async function submit() {
  if (isSubmitting.value || isSuccess.value) return
  serverError.value = ''
  validate('email')
  validate('password')
  await nextTick()
  if (errors.email && errors.password) { errorSummary.value?.focus(); return }
  if (errors.email) { emailInput.value?.focus(); return }
  if (errors.password) { passwordInput.value?.focus(); return }

  isSubmitting.value = true
  try {
    await login(email.value.trim(), password.value)
    // A response from a page the user has left must not navigate them elsewhere.
    if (!viewActive) return
    updateRememberedEmail()
    password.value = ''
    isSuccess.value = true
    const destination = getSuccessPath()
    await router.replace(router.resolve(destination).meta.requiresAuth ? destination : { name: 'home' })
    // A failed session check can return to the same login component.
    if (viewActive && router.currentRoute.value.name === 'login') isSuccess.value = false
  } catch (error) {
    if (!viewActive) return
    serverError.value = error instanceof LoginError ? error.message : '登录失败，请稍后重试。'
    await nextTick()
    errorSummary.value?.focus()
  } finally {
    isSubmitting.value = false
  }
}

</script>

<template>
  <AuthLayout ref="layout">
      <section class="login-card" aria-labelledby="login-title">
        <div class="card-topline"></div>
        <div class="login-emblem"><AppIcon name="spark" :size="25" /></div>
        <div class="card-heading"><span class="section-kicker">WELCOME BACK</span><h2 id="login-title">欢迎回来</h2><p>登录你的账户，继续与灵感同行。</p></div>

        <form id="login-form" novalidate :aria-busy="isSubmitting" @submit.prevent="submit">
          <p v-if="sessionNotice && !serverError" class="form-message session-notice" role="status">{{ sessionNotice }}</p>
          <div v-if="serverError || (errors.email && errors.password)" ref="errorSummary" class="form-message error-summary" role="alert" tabindex="-1">
            <template v-if="serverError">{{ serverError }}</template>
            <template v-else><span>请补全以下登录信息：</span><a href="#email">{{ errors.email }}</a><a href="#password">{{ errors.password }}</a></template>
          </div>
          <div v-if="isSuccess" class="form-message success-message" role="status"><AppIcon name="check" /><span>登录成功，身份验证已完成。</span></div>

          <div class="form-field">
            <label for="email">邮箱地址</label>
            <div class="input-wrap" :class="{ 'has-error': errors.email }">
              <AppIcon name="mail" />
              <input id="email" ref="emailInput" v-model="email" name="email" type="email" autocomplete="username" inputmode="email" autocapitalize="none" :spellcheck="false" placeholder="you@example.com" required :readonly="isSubmitting || isSuccess" :aria-invalid="Boolean(errors.email)" :aria-describedby="errors.email ? 'email-error' : undefined" @blur="validate('email')" @input="editField('email')" />
            </div>
            <p v-if="errors.email" id="email-error" class="field-error">{{ errors.email }}</p>
          </div>

          <div class="form-field">
            <label for="password">密码</label>
            <div class="input-wrap" :class="{ 'has-error': errors.password }">
              <AppIcon name="lock" />
              <input id="password" ref="passwordInput" v-model="password" name="password" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" placeholder="请输入你的密码" required :readonly="isSubmitting || isSuccess" :aria-invalid="Boolean(errors.password)" :aria-describedby="errors.password ? 'password-error' : undefined" @blur="validate('password')" @input="editField('password')" />
              <button class="password-toggle" type="button" :aria-label="showPassword ? '隐藏密码' : '显示密码'" :aria-pressed="showPassword" @click="showPassword = !showPassword"><AppIcon :name="showPassword ? 'eye-off' : 'eye'" :size="19" /></button>
            </div>
            <p v-if="errors.password" id="password-error" class="field-error">{{ errors.password }}</p>
          </div>

          <div class="form-options">
            <label class="remember-control"><input v-model="rememberEmail" type="checkbox" :disabled="isSubmitting || isSuccess" @change="!rememberEmail && updateRememberedEmail()" /><span>记住邮箱</span></label>
            <button type="button" class="text-button" @click="layout?.openHelp('password')">忘记密码？</button>
          </div>
          <button class="submit-button" type="submit" :disabled="isSubmitting || isSuccess">
            <span v-if="isSubmitting" class="spinner" aria-hidden="true"></span>
            <span>{{ isSubmitting ? '正在登录…' : isSuccess ? '已成功登录' : '登 录' }}</span>
            <AppIcon v-if="!isSubmitting" :name="isSuccess ? 'check' : 'arrow'" :size="19" />
          </button>
          <p class="submit-status sr-only" role="status">{{ isSubmitting ? '正在验证账户，请稍候。' : '' }}</p>
        </form>

        <div class="account-prompt">还没有账户？<RouterLink class="text-button" :to="{ name: 'register' }">新增账户 <AppIcon name="arrow" :size="15" /></RouterLink></div>
        <div class="card-bottom"><AppIcon name="shield" :size="16" /><span>专属工作空间，安心开启每一次创造</span></div>
      </section>
  </AuthLayout>
</template>
