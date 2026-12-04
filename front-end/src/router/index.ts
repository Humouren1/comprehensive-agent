import { createRouter, createWebHistory } from 'vue-router'
import { restoreSession } from '../services/session'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
      meta: { title: '登录' },
    },
    {
      path: '/register',
      name: 'register',
      component: () => import('../views/RegisterView.vue'),
      meta: { title: '新增账户' },
    },
    {
      path: '/',
      component: () => import('../layouts/WorkspaceLayout.vue'),
      meta: { requiresAuth: true },
      children: [
        { path: '', redirect: '/dashboard' },
        {
          path: 'dashboard',
          name: 'home',
          component: () => import('../views/HomeView.vue'),
          meta: { title: '首页' },
        },
        { path: 'system', redirect: '/system/users' },
        {
          path: 'assistant',
          name: 'ai-assistant',
          component: () => import('../views/AiAssistantView.vue'),
          meta: { title: 'AI 助手', eyebrow: 'AI ASSISTANT' },
        },
        {
          path: 'system/users',
          name: 'user-management',
          component: () => import('../views/system/UserManagementView.vue'),
          meta: { title: '用户管理', group: '系统管理' },
        },
        {
          path: 'system/roles',
          name: 'role-management',
          component: () => import('../views/system/RoleManagementView.vue'),
          meta: { title: '角色管理', group: '系统管理' },
        },
      ],
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/dashboard',
    },
  ],
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.hash) return { el: to.hash }
    if (to.path !== from.path) return { top: 0, left: 0 }
    return false
  },
})

router.beforeEach(async to => {
  if (!to.meta.requiresAuth) return true
  try {
    return await restoreSession() ? true : { name: 'login', query: { reason: 'session-expired' } }
  } catch {
    return { name: 'login', query: { reason: 'service-unavailable' } }
  }
})

router.afterEach((to, _from, failure) => {
  if (!failure) document.title = `${to.meta.title || '账户'} · Agent Workspace`
})

export default router
