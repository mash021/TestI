<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const error = ref('')

onMounted(async () => {
  const code = route.query.code
  if (!code) {
    error.value = 'Missing authorization code'
    return
  }
  try {
    await auth.azureCallback(
      code,
      `${window.location.origin}/auth/callback`,
    )
    router.replace('/datasets')
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Azure sign-in failed'
  }
})
</script>

<template>
  <div class="wrap">
    <div class="card">
      <h2 style="margin-top:0">Completing sign-in&hellip;</h2>
      <div v-if="error" class="alert error">{{ error }}</div>
      <p v-else><span class="spinner"></span> Talking to Azure AD&hellip;</p>
    </div>
  </div>
</template>

<style scoped>
.wrap {
  min-height: 100vh;
  display: flex; align-items: center; justify-content: center;
  padding: 20px;
}
.card { width: min(440px, 100%); }
</style>
