<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const email = ref('admin@example.com')
const password = ref('admin123')
const loading = ref(false)
const error = ref('')

async function submit() {
  loading.value = true
  error.value = ''
  try {
    await auth.loginWithPassword(email.value, password.value)
    router.replace(route.query.redirect || '/datasets')
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Login failed'
  } finally {
    loading.value = false
  }
}

async function azure() {
  error.value = ''
  try {
    const url = await auth.azureLoginUrl()
    window.location.href = url
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Azure AD is not configured on the server'
  }
}
</script>

<template>
  <div class="login-page">
    <div class="card login-card">
      <div class="brand">
        <div class="logo">C</div>
        <div>
          <h1>Azure CRM</h1>
          <p class="muted">Sign in to manage your imported datasets</p>
        </div>
      </div>

      <form @submit.prevent="submit" class="form">
        <div>
          <label>Email</label>
          <input v-model="email" type="email" autocomplete="username" required />
        </div>
        <div>
          <label>Password</label>
          <input v-model="password" type="password" autocomplete="current-password" required />
        </div>
        <div v-if="error" class="alert error">{{ error }}</div>
        <button type="submit" class="primary" :disabled="loading">
          <span v-if="loading" class="spinner"></span>
          <span v-else>Sign in</span>
        </button>
      </form>

      <div class="divider"><span>or</span></div>

      <button class="azure" @click="azure">
        <svg width="18" height="18" viewBox="0 0 23 23">
          <rect width="10" height="10" x="1"  y="1"  fill="#F25022"/>
          <rect width="10" height="10" x="12" y="1"  fill="#7FBA00"/>
          <rect width="10" height="10" x="1"  y="12" fill="#00A4EF"/>
          <rect width="10" height="10" x="12" y="12" fill="#FFB900"/>
        </svg>
        Sign in with Microsoft (Azure AD)
      </button>

      <p class="muted hint">Default dev login: <code>admin@example.com</code> / <code>admin123</code></p>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #0078d4 0%, #1a3a8a 100%);
  padding: 20px;
}
.login-card {
  width: min(420px, 100%);
  padding: 32px;
}
@media (max-width: 480px) {
  .login-page { padding: 12px; }
  .login-card { padding: 22px 18px; border-radius: 10px; }
}
.brand {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 24px;
}
.brand h1 { margin: 0; font-size: 20px; }
.brand p { margin: 4px 0 0; }
.logo {
  width: 44px; height: 44px;
  display: flex; align-items: center; justify-content: center;
  background: var(--primary);
  color: #fff;
  border-radius: 10px;
  font-weight: 700; font-size: 22px;
}
.form { display: flex; flex-direction: column; gap: 14px; }
.form button { padding: 11px; }
.divider {
  display: flex; align-items: center; gap: 10px;
  color: var(--text-muted);
  font-size: 12px;
  margin: 22px 0 14px;
}
.divider::before, .divider::after {
  content: ''; flex: 1; height: 1px; background: var(--border);
}
.azure {
  width: 100%;
  display: flex; align-items: center; justify-content: center; gap: 10px;
  padding: 11px;
}
.hint { margin-top: 18px; text-align: center; }
.hint code {
  background: var(--surface-2);
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 12px;
}
</style>
