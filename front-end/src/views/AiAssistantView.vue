<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Alert as AAlert, Button as AButton, Drawer as ADrawer, Textarea as ATextarea } from 'ant-design-vue'
import { ArrowUpOutlined, BulbOutlined, EditOutlined, ReadOutlined, HistoryOutlined, RobotOutlined } from '@ant-design/icons-vue'
import AppIcon from '../components/AppIcon.vue'
import ConversationHistory from '../components/ConversationHistory.vue'
import { MESSAGE_LIMIT, useAssistantChat } from '../composables/useAssistantChat'
import { sessionUser } from '../services/session'
import { chatStorageMode } from '../services/assistant'

defineOptions({ name: 'AiAssistantView' })

const { conversations, activeId, currentConversation, messages, draft, sending, busy,
  loadingHistory, loadingMessages, loadingOlder, historyError, messageError, olderError, error,
  nextCursor, previousCursor, scrollRevision, canSend, send, newConversation,
  loadHistory, selectConversation, loadOlder } = useAssistantChat()
const historyOpen = ref(false)
const historyProps = computed(() => ({ conversations: conversations.value, activeId: activeId.value,
  loading: loadingHistory.value, busy: busy.value, error: historyError.value,
  hasMore: Boolean(nextCursor.value), local: chatStorageMode === 'local' }))
const messageList = ref<HTMLElement>()
const composer = ref<HTMLFormElement>()
const composing = ref(false)
const avatar = computed(() => Array.from(sessionUser.value?.display_name || '我')[0])
const suggestions = [
  { title: '梳理思路', description: '把想法整理得更清晰', prompt: '帮我把一个想法整理成清晰的行动计划。', icon: BulbOutlined },
  { title: '润色文字', description: '让表达更准确自然', prompt: '我想润色一段文字，让表达更简洁自然。', icon: EditOutlined },
  { title: '学习新知', description: '从一个问题开始探索', prompt: '请用简单的例子解释什么是 AI 智能体。', icon: ReadOutlined },
]

function focusInput() {
  composer.value?.querySelector('textarea')?.focus({ preventScroll: true })
}

function useSuggestion(prompt: string) {
  draft.value = prompt
  focusInput()
}

async function submit() {
  if (composing.value || !canSend.value) return
  await send()
  focusInput()
}

function onKeydown(event: KeyboardEvent) {
  // Enter confirms IME candidates; it must not submit an unfinished Chinese phrase.
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || composing.value || event.keyCode === 229) return
  event.preventDefault()
  if (!event.repeat) void submit()
}

async function startNewConversation() {
  newConversation()
  historyOpen.value = false
  await nextTick()
  focusInput()
}

async function openConversation(id: string) {
  await selectConversation(id)
  historyOpen.value = false
}

async function showOlderMessages() {
  const previousHeight = messageList.value?.scrollHeight || 0
  const previousTop = messageList.value?.scrollTop || 0
  await loadOlder()
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = previousTop + messageList.value.scrollHeight - previousHeight
}

watch(scrollRevision, async () => {
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight
})
</script>

<template>
  <div class="assistant-layout">
    <div class="desktop-history">
      <ConversationHistory v-bind="historyProps" @create="startNewConversation" @select="openConversation" @refresh="loadHistory()" @more="loadHistory(true)" />
    </div>
    <ADrawer v-model:open="historyOpen" title="历史对话" placement="left" :width="300" :destroy-on-close="true" :body-style="{ padding: '12px', background: '#0c1220' }">
      <ConversationHistory v-bind="historyProps" @create="startNewConversation" @select="openConversation" @refresh="loadHistory()" @more="loadHistory(true)" />
    </ADrawer>
  <section class="assistant-panel" aria-label="AI 助手对话">
    <header class="assistant-toolbar">
      <div class="assistant-identity">
        <AButton type="text" class="history-toggle" aria-label="查看历史对话" :aria-expanded="historyOpen" @click="historyOpen = true"><template #icon><HistoryOutlined aria-hidden="true" /></template></AButton>
        <span class="assistant-avatar" aria-hidden="true"><AppIcon name="spark" :size="22" /></span>
        <div class="conversation-title"><h2 :title="currentConversation?.title">{{ currentConversation?.title || '新的对话' }}</h2><p>{{ sending ? '正在保存消息…' : '你的智能对话空间' }}</p></div>
      </div>
      <div class="assistant-actions">
        <span class="model-status"><span aria-hidden="true"></span>模型未接入</span>
      </div>
    </header>

    <div ref="messageList" class="assistant-messages" :class="{ 'is-empty': !messages.length }" tabindex="0" aria-label="对话区域">
      <p v-if="loadingMessages" class="chat-loading" role="status">正在读取对话…</p>
      <AAlert v-else-if="messageError" type="error" :message="messageError" show-icon>
        <template #action><AButton v-if="activeId" size="small" @click="selectConversation(activeId)">重试</AButton></template>
      </AAlert>
      <div v-else-if="!messages.length" class="assistant-welcome">
        <div class="welcome-spark" aria-hidden="true"><AppIcon name="spark" :size="38" /></div>
        <span class="assistant-eyebrow">A SPACE FOR YOUR IDEAS</span>
        <h3>有什么想法，<span class="gradient-text">聊聊看。</span></h3>
        <p>从一个问题、一段文字或一个灵感开始。</p>
        <div class="suggestion-grid">
          <button v-for="suggestion in suggestions" :key="suggestion.title" type="button" class="suggestion" @click="useSuggestion(suggestion.prompt)">
            <component :is="suggestion.icon" aria-hidden="true" />
            <strong>{{ suggestion.title }}</strong>
            <span>{{ suggestion.description }}</span>
          </button>
        </div>
      </div>
      <AAlert v-if="olderError" type="error" :message="olderError" show-icon class="chat-error">
        <template #action><AButton size="small" :disabled="busy" @click="showOlderMessages">重试加载</AButton></template>
      </AAlert>
      <AButton v-if="previousCursor" type="text" class="older-messages" :loading="loadingOlder" :disabled="busy && !loadingOlder" @click="showOlderMessages">加载更早消息</AButton>
      <div class="message-log" role="log" aria-label="对话记录" aria-live="polite" aria-relevant="additions">
        <article v-for="message in messages" :key="message.id" class="chat-message" :class="`message-${message.role}`" :aria-label="message.role === 'user' ? '你' : 'AI 助手'">
          <span class="message-avatar" aria-hidden="true"><AppIcon v-if="message.role === 'assistant'" name="spark" :size="21" /><template v-else>{{ avatar }}</template></span>
          <div class="message-body">
            <span class="message-author">{{ message.role === 'user' ? '你' : 'AI 助手' }}</span>
            <p class="message-bubble">{{ message.content }}</p>
          </div>
        </article>
      </div>
      <p v-if="sending" class="sending-status" role="status">正在保存并获取回复…</p>
    </div>

    <form ref="composer" class="assistant-composer" @submit.prevent="submit">
      <AAlert v-if="error" type="error" :message="error" show-icon class="chat-error">
        <template #action><AButton size="small" :disabled="!canSend" @click="submit">重试发送</AButton></template>
      </AAlert>
      <div class="composer-box">
        <label for="assistant-message" class="composer-label">发送消息</label>
        <ATextarea
          id="assistant-message"
          v-model:value="draft"
          class="chat-input"
          placeholder="输入你的问题或想法…"
          :auto-size="{ minRows: 2, maxRows: 5 }"
          :maxlength="MESSAGE_LIMIT"
          :readonly="busy"
          :bordered="false"
          aria-describedby="composer-hint message-limit"
          @keydown="onKeydown"
          @compositionstart="composing = true"
          @compositionend="composing = false"
        />
        <div class="composer-bottom">
          <span id="composer-hint" class="keyboard-hint">Enter 发送 · Shift + Enter 换行</span>
          <div class="send-controls">
            <span id="message-limit" class="message-count">{{ draft.length }} / {{ MESSAGE_LIMIT }}</span>
            <AButton type="primary" html-type="submit" class="send-message" :disabled="!canSend" :loading="sending" aria-label="发送消息">
              <template #icon><ArrowUpOutlined aria-hidden="true" /></template>
            </AButton>
          </div>
        </div>
      </div>
      <p class="assistant-notice"><RobotOutlined aria-hidden="true" />{{ chatStorageMode === 'local' ? '本地预览 · 对话仅保存在当前浏览器' : '账号历史 · 消息由后端保存' }} · 模型暂未接入</p>
    </form>
  </section>
  </div>
</template>

<style scoped>
.assistant-layout { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 16px; height: max(590px, calc(100dvh - 290px)); min-width: 0; }
.desktop-history { min-height: 0; }
.history-toggle.ant-btn { display: none; width: 44px; height: 44px; flex-shrink: 0; color: var(--color-link); font-size: 18px; }
.conversation-title { min-width: 0; }
.conversation-title h2 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chat-loading { margin: auto; text-align: center; color: var(--color-muted); }
.older-messages.ant-btn { display: block; margin: 0 auto 20px; min-height: 44px; color: var(--color-link); }
.assistant-panel {
  --chat-surface: #141e30;
  --chat-border: #2a3b55;
  --chat-blue: #a7c7ff;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--chat-border);
  border-radius: 20px;
  background: radial-gradient(ellipse at 80% 0, rgb(136 85 67 / 7%), transparent 45%), #111a2a;
}
.assistant-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-shrink: 0; padding: 18px 26px; border-bottom: 1px solid var(--color-border); }
.assistant-identity, .assistant-actions, .send-controls { display: flex; align-items: center; gap: 12px; }
.assistant-identity { min-width: 0; }
.assistant-actions { flex-shrink: 0; }
.assistant-avatar, .message-avatar { display: grid; place-items: center; flex-shrink: 0; color: var(--chat-blue); background: #203555; border: 1px solid #365584; border-radius: 12px; }
.assistant-avatar { width: 40px; height: 40px; }
.assistant-identity h2 { margin: 0 0 4px; font-size: 14px; font-weight: 600; color: var(--color-text); }
.assistant-identity p { margin: 0; font-size: 12px; color: var(--color-muted); }
.model-status { display: flex; align-items: center; gap: 7px; padding: 6px 9px; border: 1px solid #51413b; border-radius: 6px; background: #2a2527; color: #e1b99b; font-size: 12px; white-space: nowrap; }
.model-status > span { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.assistant-messages { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior-y: contain; padding: 28px 36px; scrollbar-width: thin; scrollbar-color: #3b4c68 transparent; }
.assistant-messages:focus-visible { outline-offset: -4px; }
.assistant-messages.is-empty { display: flex; flex-direction: column; }
.assistant-welcome { flex-shrink: 0; width: 100%; max-width: 660px; margin: auto; text-align: center; padding: 12px 0; }
.welcome-spark { display: grid; place-items: center; width: 72px; height: 72px; margin: 0 auto 20px; color: #bad3ff; border: 1px solid #425b83; border-radius: 23px; background: linear-gradient(140deg, #253e65, #282733); box-shadow: 0 0 50px rgb(66 114 211 / 12%); }
.assistant-eyebrow { color: #9bacc6; font-size: 10px; letter-spacing: 2px; }
.assistant-welcome h3 { margin: 14px 0 10px; color: var(--color-text); font-size: clamp(24px, 2.2vw, 32px); font-weight: 600; line-height: 1.5; }
.assistant-welcome > p { margin: 0; color: var(--color-muted); font-size: 14px; line-height: 1.7; }
.suggestion-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 30px; }
.suggestion { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; min-width: 0; padding: 17px; text-align: left; border: 1px solid var(--chat-border); border-radius: 12px; background: var(--chat-surface); transition: background 160ms, border-color 160ms; }
.suggestion:hover { background: #1c2c45; border-color: #577cac; }
.suggestion > .anticon { color: var(--chat-blue); font-size: 20px; margin-bottom: 3px; }
.suggestion strong { font-size: 13px; font-weight: 500; }
.suggestion > span:last-child { color: var(--color-muted); font-size: 12px; line-height: 1.5; }
.message-log { width: 100%; max-width: 880px; margin: 0 auto; }
.chat-message { display: flex; align-items: flex-start; gap: 12px; margin-bottom: 26px; }
.chat-message:last-child { margin-bottom: 0; }
.message-avatar { width: 34px; height: 34px; border-radius: 10px; font-size: 13px; }
.message-body { min-width: 0; max-width: 82%; }
.message-author { display: block; margin: 0 0 8px; color: var(--color-muted); font-size: 12px; }
.message-bubble { margin: 0; padding: 13px 17px; border: 1px solid var(--chat-border); border-radius: 0 14px 14px; background: #1a263a; color: var(--color-text); font-size: 15px; line-height: 1.8; white-space: pre-wrap; overflow-wrap: anywhere; }
.message-user { flex-direction: row-reverse; }
.message-user .message-author { text-align: right; }
.message-user .message-avatar { background: #303747; border-color: #505970; color: #dae3f5; }
.message-user .message-bubble { border-color: #345a8b; border-radius: 14px 0 14px 14px; background: #203c63; }
.sending-status { color: var(--color-muted); font-size: 13px; margin: 16px 0 0 46px; }
.assistant-composer { flex-shrink: 0; padding: 18px 26px 16px; border-top: 1px solid var(--color-border); background: #111a2a; }
.composer-box { border: 1px solid #496083; border-radius: 14px; padding: 14px 16px 10px; background: var(--chat-surface); transition: border-color 160ms, box-shadow 160ms; }
.composer-box:focus-within { border-color: #82afff; box-shadow: 0 0 0 3px rgb(80 137 239 / 12%); }
.composer-label { display: block; color: #c0cce0; font-size: 12px; margin-bottom: 6px; }
.chat-input.ant-input { padding: 0; color: var(--color-text); background: transparent; font-size: 15px; line-height: 1.65; resize: none; }
.chat-input.ant-input:focus { box-shadow: none; }
.chat-input.ant-input::placeholder { color: var(--color-subtle); }
.composer-bottom { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 8px; }
.keyboard-hint, .message-count { color: var(--color-subtle); font-size: 12px; }
.send-message.ant-btn { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 11px; font-size: 20px; }
.send-message.ant-btn-primary:not(:disabled) { color: #fff; background: #3068ce; border-color: #4b85ee; }
.send-message.ant-btn-primary:not(:disabled):hover { background: #3776e7; }
.assistant-notice { display: flex; align-items: center; justify-content: center; gap: 7px; margin: 12px 0 0; color: var(--color-subtle); font-size: 12px; line-height: 1.6; text-align: center; }
.chat-error { margin-bottom: 12px; }
@media (max-height: 900px) {
  .welcome-spark, .assistant-eyebrow { display: none; }
  .assistant-welcome h3 { margin-top: 0; }
}
@media (max-width: 1199px) {
  .assistant-layout { grid-template-columns: minmax(0, 1fr); }
  .desktop-history { display: none; }
  .history-toggle.ant-btn { display: inline-flex; align-items: center; justify-content: center; }
}
@media (max-width: 767px) {
  .assistant-layout { height: max(620px, calc(100dvh - 240px)); }
  .assistant-panel { border-radius: 16px; }
  .assistant-toolbar { padding: 14px; gap: 8px; }
  .assistant-identity { gap: 9px; }
  .assistant-actions { gap: 4px; }
  .assistant-avatar { display: none; }
  .assistant-messages { padding: 22px 16px; }
  .assistant-welcome h3 { font-size: 24px; }
  .assistant-welcome > p { font-size: 13px; }
  .welcome-spark { width: 58px; height: 58px; margin-bottom: 16px; border-radius: 18px; }
  .suggestion-grid { grid-template-columns: 1fr; gap: 8px; margin-top: 22px; }
  .suggestion { flex-direction: row; align-items: center; gap: 10px; padding: 12px; }
  .suggestion > .anticon { font-size: 17px; margin: 0; }
  .suggestion > span:last-child { display: none; }
  .message-body { max-width: calc(100% - 44px); }
  .chat-message { gap: 9px; }
  .message-bubble { padding: 11px 13px; font-size: 16px; }
  .assistant-composer { padding: 14px 12px; }
  .composer-box { padding: 12px; }
  .chat-input.ant-input { font-size: 16px; }
  .keyboard-hint { display: none; }
  .composer-bottom { justify-content: flex-end; }
  .assistant-notice { font-size: 12px; align-items: flex-start; }
  .assistant-notice .anticon { margin-top: 3px; }
}
@media (prefers-reduced-motion: reduce) {
  .suggestion, .composer-box { transition: none; }
}
</style>
