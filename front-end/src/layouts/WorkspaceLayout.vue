<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import {
  ConfigProvider as AConfigProvider, Layout as ALayout, LayoutSider as ALayoutSider,
  LayoutHeader as ALayoutHeader, LayoutContent as ALayoutContent, Button as AButton,
  Breadcrumb as ABreadcrumb, BreadcrumbItem as ABreadcrumbItem, Avatar as AAvatar,
  Dropdown as ADropdown, Menu as AMenu, MenuItem as AMenuItem, Drawer as ADrawer,
  Alert as AAlert, Grid, theme,
} from 'ant-design-vue'
import { MenuFoldOutlined, MenuUnfoldOutlined, DownOutlined, LogoutOutlined, HomeOutlined } from '@ant-design/icons-vue'
import WorkspaceNavigation from '../components/WorkspaceNavigation.vue'
import { logout, sessionUser, SessionError } from '../services/session'
import '../workspace.css'

const route = useRoute()
const router = useRouter()
const screens = Grid.useBreakpoint()
const mobile = computed(() => !screens.value.lg)
const collapsed = ref(false)
const drawerOpen = ref(false)
const signingOut = ref(false)
const logoutError = ref('')
const displayName = computed(() => sessionUser.value?.display_name || sessionUser.value?.email || '我的账户')
const avatarText = computed(() => Array.from(displayName.value)[0]?.toUpperCase())
const year = new Date().getFullYear()
const today = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())
const workspaceTheme = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorPrimary: '#4b86ff', colorBgBase: '#0b101d', colorBgContainer: '#141d2e',
    colorBgElevated: '#1a2539', colorText: '#f4f6fc', colorTextSecondary: '#a0abc0',
    colorBorder: '#2b3850', borderRadius: 10,
    fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif',
  },
}

watch(mobile, () => { drawerOpen.value = false })
watch(() => route.path, () => { drawerOpen.value = false })

function toggleNavigation() {
  if (mobile.value) drawerOpen.value = !drawerOpen.value
  else collapsed.value = !collapsed.value
}

async function signOut() {
  if (signingOut.value) return
  signingOut.value = true
  logoutError.value = ''
  try {
    await logout()
    await router.replace({ name: 'login' })
  } catch (error) {
    logoutError.value = error instanceof SessionError ? error.message : '退出登录失败，请稍后重试。'
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <AConfigProvider :theme="workspaceTheme">
    <ALayout class="workspace-shell">
      <a href="#workspace-content" class="skip-link">跳转到主要内容</a>
      <ALayoutSider v-if="!mobile" :width="248" :collapsed-width="80" :collapsed="collapsed" :trigger="null" class="workspace-sider">
        <WorkspaceNavigation :collapsed="collapsed" />
      </ALayoutSider>
      <ADrawer v-model:open="drawerOpen" title="工作空间导航" placement="left" :width="280" :body-style="{ padding: 0 }" class="workspace-drawer">
        <WorkspaceNavigation @navigate="drawerOpen = false" />
      </ADrawer>
      <ALayout class="workspace-main" :style="{ marginLeft: mobile ? '0' : collapsed ? '80px' : '248px' }">
        <ALayoutHeader class="workspace-header">
          <div class="workspace-header-left">
            <AButton type="text" class="sidebar-toggle" :aria-label="mobile ? '打开导航菜单' : collapsed ? '展开导航菜单' : '收起导航菜单'" :aria-expanded="mobile ? drawerOpen : !collapsed" @click="toggleNavigation">
              <template #icon><MenuUnfoldOutlined v-if="mobile || collapsed" /><MenuFoldOutlined v-else /></template>
            </AButton>
            <ABreadcrumb class="workspace-breadcrumb">
              <ABreadcrumbItem><RouterLink :to="{ name: 'home' }" aria-label="首页"><HomeOutlined /></RouterLink></ABreadcrumbItem>
              <ABreadcrumbItem v-if="route.meta.group">{{ route.meta.group }}</ABreadcrumbItem>
              <ABreadcrumbItem>{{ route.meta.title }}</ABreadcrumbItem>
            </ABreadcrumb>
          </div>
          <div class="workspace-header-right">
            <span class="workspace-label">AI WORKSPACE</span>
            <ADropdown :trigger="['click']">
              <AButton type="text" class="account-button" :loading="signingOut" aria-label="账户菜单" aria-haspopup="menu">
                <AAvatar :size="30" class="account-avatar">{{ avatarText }}</AAvatar><span class="account-name">{{ displayName }}</span><DownOutlined class="account-chevron" />
              </AButton>
              <template #overlay><AMenu><AMenuItem key="logout" :disabled="signingOut" @click="signOut"><template #icon><LogoutOutlined /></template>退出登录</AMenuItem></AMenu></template>
            </ADropdown>
          </div>
        </ALayoutHeader>
        <ALayoutContent id="workspace-content" class="workspace-content" tabindex="-1">
          <AAlert v-if="logoutError" type="error" show-icon :message="logoutError" closable class="workspace-alert" @close="logoutError = ''" />
          <div class="workspace-page-heading">
            <div><span class="page-eyebrow">{{ route.meta.eyebrow || (route.name === 'home' ? 'OVERVIEW' : 'SYSTEM MANAGEMENT') }}</span><h1>{{ route.meta.title }}</h1><p v-if="route.name === 'home'">欢迎回到你的智能协作空间。</p></div>
            <span v-if="route.name === 'home'" class="workspace-date">{{ today }}</span>
          </div>
          <RouterView v-slot="{ Component }">
            <KeepAlive include="AiAssistantView">
              <component :is="Component" />
            </KeepAlive>
          </RouterView>
        </ALayoutContent>
        <footer class="workspace-footer"><span>© {{ year }} Agent Workspace</span><span>灵感与智能，在此相遇。</span></footer>
      </ALayout>
    </ALayout>
  </AConfigProvider>
</template>
