<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { Menu as AMenu, MenuItem as AMenuItem, SubMenu as ASubMenu } from 'ant-design-vue'
import { HomeOutlined, SettingOutlined, TeamOutlined, SafetyCertificateOutlined, ThunderboltOutlined, MessageOutlined } from '@ant-design/icons-vue'

const props = withDefaults(defineProps<{ collapsed?: boolean }>(), { collapsed: false })
const emit = defineEmits<{ navigate: [] }>()
const route = useRoute()
const selectedKeys = computed(() => [String(route.name)])
const openKeys = ref<string[]>([])

watch([() => route.name, () => props.collapsed], () => {
  openKeys.value = !props.collapsed && route.meta.group === '系统管理' ? ['system'] : []
}, { immediate: true })
</script>

<template>
  <div class="workspace-navigation" :class="{ 'navigation-collapsed': collapsed }">
    <RouterLink :to="{ name: 'home' }" class="workspace-brand" aria-label="Agent Workspace 首页" @click="emit('navigate')">
      <span class="brand-symbol" aria-hidden="true"><span></span><span></span><i></i></span>
      <span v-if="!collapsed" class="workspace-brand-text"><strong>Agent Workspace</strong><small>你的 AI 协作空间</small></span>
    </RouterLink>
    <div class="navigation-label" aria-hidden="true">{{ collapsed ? '···' : '工作空间' }}</div>
    <nav aria-label="主导航">
      <AMenu v-model:open-keys="openKeys" :selected-keys="selectedKeys" mode="inline" theme="dark" class="workspace-menu" :inline-indent="20">
        <AMenuItem key="home"><template #icon><HomeOutlined /></template><RouterLink :to="{ name: 'home' }" @click="emit('navigate')">首页</RouterLink></AMenuItem>
        <AMenuItem key="ai-assistant"><template #icon><MessageOutlined /></template><RouterLink :to="{ name: 'ai-assistant' }" @click="emit('navigate')">AI 助手</RouterLink></AMenuItem>
        <ASubMenu key="system" title="系统管理"><template #icon><SettingOutlined /></template>
          <AMenuItem key="user-management"><template #icon><TeamOutlined /></template><RouterLink :to="{ name: 'user-management' }" @click="emit('navigate')">用户管理</RouterLink></AMenuItem>
          <AMenuItem key="role-management"><template #icon><SafetyCertificateOutlined /></template><RouterLink :to="{ name: 'role-management' }" @click="emit('navigate')">角色管理</RouterLink></AMenuItem>
        </ASubMenu>
      </AMenu>
    </nav>
    <div class="navigation-footer">
      <span class="navigation-footer-icon"><ThunderboltOutlined /></span>
      <div v-if="!collapsed"><strong>让智能，成为日常</strong><p>少一些重复，多一些创造。</p></div>
    </div>
  </div>
</template>
