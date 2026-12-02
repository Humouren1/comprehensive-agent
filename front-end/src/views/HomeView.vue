<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { Card as ACard } from 'ant-design-vue'
import { ArrowRightOutlined, TeamOutlined, SafetyCertificateOutlined } from '@ant-design/icons-vue'
import AppIcon from '../components/AppIcon.vue'
import { sessionUser } from '../services/session'

const name = computed(() => sessionUser.value?.display_name || '朋友')
</script>

<template>
  <section class="home-welcome" aria-labelledby="welcome-title">
    <div class="welcome-copy">
      <span class="welcome-kicker"><span class="status-dot"></span> YOUR INTELLIGENT WORKSPACE</span>
      <p class="welcome-greeting">你好，{{ name }}。</p>
      <h2 id="welcome-title">让每一个想法，<br /><span class="gradient-text">都有新的可能。</span></h2>
      <p class="welcome-description">连接智能，专注创造。<br />从这里开始，开启今天的工作。</p>
    </div>
    <div class="welcome-art" aria-hidden="true">
      <div class="workspace-illustration">
        <div class="orbit orbit-outer"></div><div class="orbit orbit-inner"></div>
        <div class="orbit-point orbit-point-blue"></div><div class="orbit-point orbit-point-orange"></div>
        <span class="connection-line line-left"></span><span class="connection-line line-right"></span>
        <div class="floating-node node-left"><AppIcon name="book" :size="25" /></div>
        <div class="core-node"><div class="core-symbol"><AppIcon name="spark" :size="44" /></div></div>
        <div class="floating-node node-right"><AppIcon name="workflow" :size="25" /></div>
        <span class="illustration-caption">YOUR IDEAS. SUPERCHARGED.</span>
      </div>
    </div>
  </section>

  <section class="home-shortcuts" aria-labelledby="shortcut-title">
    <div class="section-heading"><div><h2 id="shortcut-title">快捷入口</h2><p>快速前往你的工作页面</p></div><span>系统管理</span></div>
    <div class="shortcut-grid">
      <RouterLink :to="{ name: 'user-management' }" class="shortcut-link">
        <ACard class="shortcut-card" :bordered="false">
          <span class="shortcut-icon"><TeamOutlined /></span><div class="shortcut-copy"><h3>用户管理</h3><p>前往用户管理页面</p></div><ArrowRightOutlined class="shortcut-arrow" />
        </ACard>
      </RouterLink>
      <RouterLink :to="{ name: 'role-management' }" class="shortcut-link">
        <ACard class="shortcut-card" :bordered="false">
          <span class="shortcut-icon shortcut-icon-warm"><SafetyCertificateOutlined /></span><div class="shortcut-copy"><h3>角色管理</h3><p>前往角色管理页面</p></div><ArrowRightOutlined class="shortcut-arrow" />
        </ACard>
      </RouterLink>
    </div>
  </section>
</template>
