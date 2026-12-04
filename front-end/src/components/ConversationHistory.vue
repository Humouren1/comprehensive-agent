<script setup lang="ts">
import { Button as AButton } from 'ant-design-vue'
import { PlusOutlined, ReloadOutlined, MessageOutlined } from '@ant-design/icons-vue'
import type { Conversation } from '../types/assistant'

defineProps<{
  conversations: Conversation[]
  activeId: string | null
  loading: boolean
  busy: boolean
  error: string
  hasMore: boolean
  local: boolean
}>()
defineEmits<{ create: []; select: [id: string]; refresh: []; more: [] }>()

function dateLabel(date: string) {
  const value = new Date(date)
  return Number.isNaN(value.getTime()) ? '' : new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(value)
}
</script>

<template>
  <aside class="conversation-history" aria-label="历史对话">
    <AButton type="primary" class="new-conversation" :disabled="busy" @click="$emit('create')">
      <template #icon><PlusOutlined aria-hidden="true" /></template>开启新对话
    </AButton>
    <div class="history-heading">
      <h2>历史对话</h2>
      <AButton type="text" class="refresh-history" aria-label="刷新历史对话" :loading="loading" :disabled="busy" @click="$emit('refresh')">
        <template #icon><ReloadOutlined aria-hidden="true" /></template>
      </AButton>
    </div>
    <div class="history-list">
      <p v-if="error" class="history-error" role="alert">{{ error }}<button type="button" :disabled="loading || busy" @click="$emit('refresh')">重新加载</button></p>
      <p v-if="loading && !conversations.length" class="history-empty" role="status">正在加载历史对话…</p>
      <div v-else-if="!conversations.length && !error" class="history-empty"><MessageOutlined aria-hidden="true" /><p>还没有历史对话</p><span>发送第一条消息后自动保存</span></div>
      <button v-for="conversation in conversations" :key="conversation.id" type="button" class="history-item" :class="{ active: activeId === conversation.id }" :aria-current="activeId === conversation.id ? 'true' : undefined" :aria-label="`打开对话：${conversation.title}`" :title="conversation.title" :disabled="busy" @click="$emit('select', conversation.id)">
        <span class="history-item-title"><MessageOutlined aria-hidden="true" /><strong>{{ conversation.title }}</strong></span>
        <span class="history-preview">{{ conversation.preview }}</span>
        <time :datetime="conversation.updated_at">{{ dateLabel(conversation.updated_at) }}</time>
      </button>
      <AButton v-if="hasMore" type="text" class="load-more" :loading="loading" :disabled="busy" @click="$emit('more')">加载更多对话</AButton>
    </div>
    <p class="history-storage">{{ local ? '本地预览 · 仅保存在当前浏览器' : '账号历史 · 通过服务端保存' }}</p>
  </aside>
</template>

<style scoped>
.conversation-history { display: flex; flex-direction: column; height: 100%; min-height: 0; padding: 18px 12px 14px; border: 1px solid var(--color-border); border-radius: 16px; background: #111a2a; }
.new-conversation.ant-btn { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; min-height: 44px; background: #284f8b; border-color: #4574b7; color: #fff; font-size: 13px; }
.history-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin: 18px 4px 8px; }
.history-heading h2 { margin: 0; font-size: 12px; color: var(--color-muted); font-weight: 500; }
.refresh-history.ant-btn { width: 40px; height: 40px; color: var(--color-muted); }
.history-list { flex: 1; min-height: 0; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #3b4c68 transparent; padding: 3px; }
.history-item { display: flex; flex-direction: column; gap: 9px; width: 100%; min-width: 0; margin-bottom: 8px; padding: 13px 11px; border: 1px solid transparent; border-radius: 10px; background: transparent; text-align: left; color: var(--color-text); transition: background 160ms, border-color 160ms; }
.history-item:hover { background: #19283e; }
.history-item.active { background: #1d304c; border-color: #3c608b; }
.history-item:disabled { cursor: wait; opacity: .65; }
.history-item-title { display: flex; align-items: center; gap: 8px; width: 100%; }
.history-item-title .anticon { color: #9abcf7; flex-shrink: 0; }
.history-item strong { font-size: 13px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-preview { display: block; width: 100%; color: var(--color-muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.history-item time { color: var(--color-subtle); font-size: 11px; }
.history-empty { color: var(--color-muted); text-align: center; padding: 34px 0; font-size: 13px; }
.history-empty > .anticon { font-size: 26px; color: #849dc1; }
.history-empty p { margin: 15px 0 8px; }
.history-empty span { font-size: 12px; }
.history-storage { margin: 12px 0 0; padding-top: 14px; border-top: 1px solid var(--color-border); color: var(--color-subtle); text-align: center; font-size: 11px; line-height: 1.7; }
.history-error { color: var(--color-error); font-size: 12px; line-height: 1.8; padding: 8px; }
.history-error button { display: block; margin-top: 10px; border: 0; padding: 8px 0; background: transparent; color: var(--color-link); }
.load-more.ant-btn { width: 100%; min-height: 44px; color: var(--color-link); }
@media (prefers-reduced-motion: reduce) { .history-item { transition: none; } }
</style>
