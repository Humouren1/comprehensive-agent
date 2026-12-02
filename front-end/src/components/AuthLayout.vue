<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'

const props = withDefaults(defineProps<{ isRegister?: boolean }>(), { isRegister: false })
const helpDialog = ref<HTMLDialogElement>()
const helpTopic = ref<'help' | 'password' | 'privacy'>('help')
const currentYear = new Date().getFullYear()
const helpContent = computed(() => ({
  help: props.isRegister
    ? { title: '如何新增账户？', text: '填写昵称和邮箱，设置至少 12 个字符的密码，并再次输入确认。账户创建成功后，可使用邮箱和密码登录。如果邮箱已注册，请返回登录页；其他问题请联系工作空间管理员。' }
    : { title: '登录遇到问题？', text: '请使用你的邮箱和密码登录。如果尚无账户，可通过登录页下方的“新增账户”入口创建账户。如果无法登录，请先检查邮箱拼写与键盘大小写，再联系工作空间管理员。' },
  password: { title: '找回账户访问权限', text: '请联系你的工作空间管理员核实账户并重置密码。当前工作空间暂未开放自助密码找回，请勿向他人提供你的密码。' },
  privacy: { title: '关于你的账户信息', text: '昵称和邮箱用于识别你的账户，密码仅提交给账户服务，不会保存在浏览器本地。登录时勾选“记住邮箱”，仅邮箱会保存在当前浏览器；取消勾选即可清除。登录会话由服务端管理。' },
}[helpTopic.value]))

function openHelp(topic: typeof helpTopic.value) {
  helpTopic.value = topic
  helpDialog.value?.showModal()
}

defineExpose({ openHelp })
</script>

<template>
  <div class="login-page">
    <a class="skip-link" :href="isRegister ? '#register-form' : '#login-form'">{{ isRegister ? '跳转到新增账户表单' : '跳转到登录表单' }}</a>

    <header class="site-header">
      <RouterLink class="brand" :to="{ name: 'login' }" aria-label="Agent Workspace 首页">
        <span class="brand-symbol" aria-hidden="true"><span></span><span></span><i></i></span>
        <span class="brand-name">Agent <strong>Workspace</strong></span>
        <span class="brand-tag">AI 协作空间</span>
      </RouterLink>
      <button class="header-help" type="button" @click="openHelp('help')">
        <AppIcon name="help" :size="18" /><span>需要帮助？</span>
      </button>
    </header>

    <main class="login-layout" :class="{ 'register-layout': isRegister }" tabindex="-1">
      <section class="intro" aria-labelledby="intro-title">
        <div class="eyebrow"><span class="status-dot"></span> {{ isRegister ? '属于你的智能之旅，从这里开始' : '灵感与智能，在此相遇' }} <span class="eyebrow-line"></span> </div>
        <h1 id="intro-title"><span class="gradient-text">{{ isRegister ? '新的起点，' : '连接智能，' }}</span><br />{{ isRegister ? '让创造触手可及。' : '让灵感即刻发生。' }}</h1>
        <p class="intro-description">{{ isRegister ? '创建你的账户，连接 AI 助手、知识与工作流。' : '一个工作空间，连接你的 AI 助手、知识与工作流。' }}<br class="desktop-break" />{{ isRegister ? '把时间留给灵感，让智能陪你迈出下一步。' : '从一个想法开始，让每一次创造更进一步。' }}</p>

        <div class="workspace-illustration" aria-hidden="true">
          <div class="orbit orbit-outer"></div><div class="orbit orbit-inner"></div>
          <div class="orbit-point orbit-point-blue"></div><div class="orbit-point orbit-point-orange"></div>
          <span class="connection-line line-left"></span><span class="connection-line line-right"></span>
          <div class="floating-node node-left"><AppIcon name="book" :size="25" /></div>
          <div class="core-node"><div class="core-symbol"><AppIcon name="spark" :size="44" /></div></div>
          <div class="floating-node node-right"><AppIcon name="workflow" :size="25" /></div>
          <span class="illustration-caption">YOUR IDEAS. SUPERCHARGED.</span>
        </div>

        <div class="feature-grid">
          <div class="feature"><AppIcon name="agents" :size="22" /><h2>多智能体协作</h2><p>让复杂任务，更简单</p></div>
          <div class="feature"><AppIcon name="book" :size="22" /><h2>连接你的知识</h2><p>让每个答案，有所依据</p></div>
          <div class="feature"><AppIcon name="workflow" :size="22" /><h2>自动化工作流</h2><p>让重复工作，自行完成</p></div>
        </div>
      </section>

      <slot />
    </main>

    <footer class="site-footer"><span>© {{ currentYear }} Agent Workspace</span><span class="footer-motto">少一些重复，多一些创造。</span><div><button type="button" @click="openHelp('privacy')">隐私说明</button><span class="footer-divider"></span><button type="button" @click="openHelp('help')">{{ isRegister ? '账户帮助' : '登录帮助' }}</button></div></footer>

    <dialog ref="helpDialog" class="help-dialog" aria-labelledby="dialog-title" aria-describedby="dialog-description" @click="event => { if (event.target === helpDialog) helpDialog?.close() }">
      <button class="dialog-close" type="button" aria-label="关闭对话框" autofocus @click="helpDialog?.close()"><AppIcon name="close" /></button>
      <div class="login-emblem"><AppIcon name="help" :size="25" /></div>
      <h2 id="dialog-title">{{ helpContent.title }}</h2><p id="dialog-description">{{ helpContent.text }}</p>
      <button type="button" class="submit-button" @click="helpDialog?.close()">我知道了</button>
    </dialog>
  </div>
</template>
