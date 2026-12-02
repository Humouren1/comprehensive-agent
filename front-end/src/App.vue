<script setup lang="ts">
import { nextTick, watch } from 'vue'
import { RouterView, useRoute } from 'vue-router'

const route = useRoute()

// Client-side page changes should move keyboard focus into the new content.
// Hash links within a form keep their native focus behavior.
watch(() => route.path, async () => {
  await nextTick()
  document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true })
}, { flush: 'post' })
</script>

<template>
  <RouterView />
</template>
