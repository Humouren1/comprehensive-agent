<script setup lang="ts">
import { computed, nextTick, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import AuthLayout from '../components/AuthLayout.vue'
import { registerAccount, RegistrationError, validateRegistration, type RegistrationField } from '../services/registration'

const values = reactive({ name: '', email: '', password: '', confirmPassword: '' })
const errors = reactive({ name: '', email: '', password: '', confirmPassword: '' })
const touched = reactive({ name: false, email: false, password: false, confirmPassword: false })
const passwordVisible = reactive({ password: false, confirmPassword: false })
const submitting = ref(false)
const created = ref(false)
const submitted = ref(false)
const serverError = ref('')
const errorSummary = ref<HTMLDivElement>()
const successPanel = ref<HTMLDivElement>()

const fields = [
  { key: 'name', label: '昵称', icon: 'user', placeholder: '怎么称呼你？', autocomplete: 'nickname' },
  { key: 'email', label: '邮箱地址', icon: 'mail', placeholder: 'you@example.com', autocomplete: 'email' },
  { key: 'password', label: '密码', icon: 'lock', placeholder: '设置至少 12 个字符的密码', autocomplete: 'new-password' },
  { key: 'confirmPassword', label: '确认密码', icon: 'shield', placeholder: '请再次输入密码', autocomplete: 'new-password' },
] as const
const invalidFields = computed(() => fields.filter(field => errors[field.key]))
const passwordsMatch = computed(() => Boolean(values.confirmPassword) && values.password === values.confirmPassword)

function isPassword(field: RegistrationField): field is 'password' | 'confirmPassword' {
  return field === 'password' || field === 'confirmPassword'
}

function inputType(field: RegistrationField) {
  if (isPassword(field)) return passwordVisible[field] ? 'text' : 'password'
  return field === 'email' ? 'email' : 'text'
}

function validateField(field: RegistrationField) {
  touched[field] = true
  errors[field] = validateRegistration(values)[field]
}

function editField(field: RegistrationField) {
  submitted.value = false
  errors[field] = ''
  serverError.value = ''
  if (field === 'password' && touched.confirmPassword) {
    errors.confirmPassword = validateRegistration(values).confirmPassword
  }
}

async function submit() {
  if (submitting.value || created.value) return
  submitted.value = true
  serverError.value = ''
  Object.assign(errors, validateRegistration(values))
  if (invalidFields.value.length) {
    await nextTick()
    errorSummary.value?.focus()
    return
  }

  submitting.value = true
  try {
    await registerAccount(values)
    values.password = ''
    values.confirmPassword = ''
    created.value = true
    await nextTick()
    successPanel.value?.focus()
  } catch (error) {
    serverError.value = error instanceof RegistrationError ? error.message : '新增账户失败，请稍后重试。'
    await nextTick()
    errorSummary.value?.focus()
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <AuthLayout is-register>
    <section class="login-card register-card" aria-labelledby="register-title">
      <div class="card-topline"></div>
      <div class="register-heading">
        <div class="login-emblem"><AppIcon name="user-plus" :size="25" /></div>
        <div class="card-heading"><span class="section-kicker">START SOMETHING NEW</span><h2 id="register-title">新增账户</h2></div>
      </div>
      <p class="register-description">用一个新账户，开启你的智能协作之旅。</p>

      <div v-if="created" id="register-form" ref="successPanel" class="registration-success" role="status" tabindex="-1">
        <span class="success-emblem"><AppIcon name="check" :size="30" /></span>
        <h3>账户创建成功</h3>
        <p>欢迎加入，{{ values.name.trim() }}！<br />现在可以使用 <strong>{{ values.email.trim() }}</strong> 登录。</p>
        <RouterLink :to="{ name: 'login' }" class="submit-button">前往登录 <AppIcon name="arrow" :size="19" /></RouterLink>
      </div>

      <form v-else id="register-form" class="register-form" novalidate :aria-busy="submitting" @submit.prevent="submit">
        <div v-if="serverError || (submitted && invalidFields.length)" ref="errorSummary" class="form-message error-summary" role="alert" tabindex="-1">
          <template v-if="serverError">{{ serverError }}</template>
          <template v-else><span>请检查以下账户信息：</span><a v-for="field in invalidFields" :key="field.key" :href="`#register-${field.key}`">{{ errors[field.key] }}</a></template>
        </div>

        <div v-for="field in fields" :key="field.key" class="form-field">
          <label :for="`register-${field.key}`">{{ field.label }}</label>
          <div class="input-wrap" :class="{ 'has-error': errors[field.key] }">
            <AppIcon :name="field.icon" />
            <input :id="`register-${field.key}`" v-model="values[field.key]" :name="field.key" :type="inputType(field.key)" :autocomplete="field.autocomplete" :inputmode="field.key === 'email' ? 'email' : undefined" :autocapitalize="field.key === 'name' ? undefined : 'none'" :spellcheck="false" :placeholder="field.placeholder" required :readonly="submitting" :aria-invalid="Boolean(errors[field.key])" :aria-describedby="errors[field.key] ? `register-${field.key}-error` : field.key === 'password' ? 'password-hint' : undefined" @blur="validateField(field.key)" @input="editField(field.key)" />
            <button v-if="isPassword(field.key)" type="button" class="password-toggle" :aria-label="`${passwordVisible[field.key] ? '隐藏' : '显示'}${field.label}`" :aria-pressed="passwordVisible[field.key]" @click="passwordVisible[field.key] = !passwordVisible[field.key]"><AppIcon :name="passwordVisible[field.key] ? 'eye-off' : 'eye'" :size="19" /></button>
          </div>
          <div class="field-feedback">
            <p v-if="errors[field.key]" :id="`register-${field.key}-error`" class="field-error">{{ errors[field.key] }}</p>
            <p v-else-if="field.key === 'password'" id="password-hint" class="field-hint">至少 12 个字符，建议使用长密码。</p>
            <p v-else-if="field.key === 'confirmPassword' && passwordsMatch" class="password-match" role="status"><AppIcon name="check" :size="14" />两次密码一致</p>
          </div>
        </div>

        <button class="submit-button" type="submit" :disabled="submitting">
          <span v-if="submitting" class="spinner" aria-hidden="true"></span>
          <span>{{ submitting ? '正在创建账户…' : '创建账户' }}</span>
          <AppIcon v-if="!submitting" name="arrow" :size="19" />
        </button>
        <p class="sr-only" role="status">{{ submitting ? '正在创建账户，请稍候。' : '' }}</p>
      </form>

      <div v-if="!created" class="account-prompt">已有账户？<RouterLink :to="{ name: 'login' }" class="text-button">返回登录 <AppIcon name="arrow" :size="15" /></RouterLink></div>
      <div class="card-bottom"><AppIcon name="shield" :size="16" /><span>连接你的灵感，从拥有一个账户开始</span></div>
    </section>
  </AuthLayout>
</template>
