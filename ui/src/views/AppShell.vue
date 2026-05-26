<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()

function logout() {
  auth.logout()
  router.replace('/login')
}
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="logo">C</div>
        <div>
          <strong>Azure CRM</strong>
          <div class="muted" style="font-size:11px">Datasets &amp; records</div>
        </div>
      </div>

      <nav>
        <router-link to="/datasets" class="nav-item">
          <span class="dot"></span> Datasets
        </router-link>
      </nav>

      <div class="user" v-if="auth.user">
        <div class="avatar">{{ auth.user.email[0].toUpperCase() }}</div>
        <div class="info">
          <div class="email">{{ auth.user.email }}</div>
          <div class="muted">{{ auth.user.is_admin ? 'Admin' : 'Member' }}</div>
        </div>
        <button @click="logout" title="Sign out">⎋</button>
      </div>
    </aside>

    <main class="content">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 260px 1fr;
  min-height: 100vh;
}
.sidebar {
  background: #1f2430;
  color: #e5e8ef;
  padding: 22px 18px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}
.brand { display: flex; align-items: center; gap: 12px; }
.logo {
  width: 38px; height: 38px;
  display: flex; align-items: center; justify-content: center;
  background: var(--primary);
  color: #fff;
  border-radius: 8px;
  font-weight: 700;
}
.brand .muted { color: #9aa3b5; }

nav { display: flex; flex-direction: column; gap: 4px; }
.nav-item {
  display: flex; align-items: center; gap: 10px;
  color: #cdd3e0;
  padding: 9px 10px;
  border-radius: 8px;
  font-size: 14px;
}
.nav-item:hover { background: rgba(255,255,255,0.06); text-decoration: none; }
.nav-item.router-link-active {
  background: rgba(0, 120, 212, 0.18);
  color: #fff;
}
.dot {
  width: 8px; height: 8px; border-radius: 50%;
  background: currentColor; opacity: 0.6;
}

.user {
  margin-top: auto;
  display: flex; align-items: center; gap: 10px;
  background: rgba(255,255,255,0.04);
  padding: 10px;
  border-radius: 10px;
}
.user .avatar {
  width: 34px; height: 34px; border-radius: 50%;
  background: var(--primary); color: #fff;
  display: flex; align-items: center; justify-content: center;
  font-weight: 600;
}
.user .info { flex: 1; min-width: 0; }
.user .email {
  font-size: 13px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.user .muted { color: #9aa3b5; font-size: 11px; }
.user button {
  background: transparent;
  border: 1px solid rgba(255,255,255,0.12);
  color: #cdd3e0;
}

.content {
  padding: 30px 36px;
  overflow: auto;
}

@media (max-width: 720px) {
  .shell { grid-template-columns: 1fr; }
  .sidebar { flex-direction: row; align-items: center; padding: 12px; }
  nav { flex-direction: row; flex: 1; justify-content: center; }
  .user { margin: 0; }
  .content { padding: 18px; }
}
</style>
