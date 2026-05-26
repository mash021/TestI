<script setup>
import { onMounted } from 'vue'
import { useAuthStore } from './stores/auth'
import ToastContainer from './components/ToastContainer.vue'

const auth = useAuthStore()
onMounted(async () => {
  if (auth.isAuthenticated && !auth.user) {
    try {
      await auth.fetchMe()
    } catch (e) {
      auth.logout()
    }
  }
})
</script>

<template>
  <router-view />
  <ToastContainer />
</template>
