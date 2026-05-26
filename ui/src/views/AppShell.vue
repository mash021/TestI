<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import Icon from '../components/Icon.vue'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const searchQuery = ref('')
const sidebarOpen = ref(false)

function logout() {
  auth.logout()
  router.replace('/login')
}

function submitSearch() {
  const q = searchQuery.value.trim()
  if (!q) return
  router.push({ name: 'search', query: { q } })
  sidebarOpen.value = false
}

watch(() => route.fullPath, () => { sidebarOpen.value = false })
</script>

<template>
  <div class="shell" :class="{ 'sidebar-open': sidebarOpen }">
    <header class="topbar">
      <button
        class="hamburger"
        @click="sidebarOpen = !sidebarOpen"
        :aria-expanded="sidebarOpen"
        aria-label="Toggle navigation"
      >
        <span></span><span></span><span></span>
      </button>
      <div class="topbar-brand">
        <div class="logo">C</div>
        <strong>Azure CRM</strong>
      </div>
    </header>

    <div
      class="backdrop"
      :class="{ visible: sidebarOpen }"
      @click="sidebarOpen = false"
    ></div>

    <aside class="sidebar">
      <div class="brand">
        <div class="logo">C</div>
        <div>
          <strong>Azure CRM</strong>
          <div class="muted" style="font-size:11px">Datasets &amp; records</div>
        </div>
      </div>

      <form class="search" @submit.prevent="submitSearch">
        <Icon name="search" :size="15" class="search-icon" />
        <input
          v-model="searchQuery"
          type="search"
          placeholder="Search all datasets…"
        />
      </form>

      <nav>
        <router-link to="/datasets" class="nav-item">
          <Icon name="database" :size="16" />
          <span>Datasets</span>
        </router-link>
        <router-link :to="{ name: 'search' }" class="nav-item">
          <Icon name="search" :size="16" />
          <span>Search</span>
        </router-link>
      </nav>

      <div class="user" v-if="auth.user">
        <div class="avatar">{{ auth.user.email[0].toUpperCase() }}</div>
        <div class="info">
          <div class="email">{{ auth.user.email }}</div>
          <div class="muted">{{ auth.user.is_admin ? 'Admin' : 'Member' }}</div>
        </div>
        <button class="logout-btn" @click="logout" title="Sign out" aria-label="Sign out">
          <Icon name="logout" :size="16" />
        </button>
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

.topbar { display: none; }
.backdrop { display: none; }

.sidebar {
  background: #1f2430;
  color: #e5e8ef;
  padding: 22px 18px;
  display: flex;
  flex-direction: column;
  gap: 22px;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
}
.brand { display: flex; align-items: center; gap: 12px; }
.logo {
  width: 38px; height: 38px;
  display: flex; align-items: center; justify-content: center;
  background: var(--primary);
  color: #fff;
  border-radius: 8px;
  font-weight: 700;
  flex-shrink: 0;
}
.brand .muted { color: #9aa3b5; }

.search {
  position: relative;
}
.search .search-icon {
  position: absolute;
  left: 10px;
  top: 50%;
  transform: translateY(-50%);
  color: #9aa3b5;
  pointer-events: none;
}
.search input {
  width: 100%;
  background: rgba(255,255,255,0.06);
  border: 1px solid rgba(255,255,255,0.08);
  color: #e5e8ef;
  padding: 9px 10px 9px 32px;
  font-size: 13px;
}
.search input::placeholder { color: #7d869a; }
.search input:focus {
  background: rgba(255,255,255,0.1);
  border-color: var(--primary);
  box-shadow: none;
}

nav { display: flex; flex-direction: column; gap: 4px; }
.nav-item {
  display: flex; align-items: center; gap: 10px;
  color: #cdd3e0;
  padding: 9px 10px;
  border-radius: 8px;
  font-size: 14px;
}
.nav-item :deep(.icon) { color: #9aa3b5; }
.nav-item:hover { background: rgba(255,255,255,0.06); text-decoration: none; }
.nav-item:hover :deep(.icon) { color: #e5e8ef; }
.nav-item.router-link-active {
  background: rgba(0, 120, 212, 0.18);
  color: #fff;
}
.nav-item.router-link-active :deep(.icon) { color: #fff; }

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
  flex-shrink: 0;
}
.user .info { flex: 1; min-width: 0; }
.user .email {
  font-size: 13px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.user .muted { color: #9aa3b5; font-size: 11px; }
.logout-btn {
  width: 32px; height: 32px;
  display: inline-flex; align-items: center; justify-content: center;
  padding: 0;
  background: transparent;
  border: 1px solid rgba(255,255,255,0.12);
  color: #cdd3e0;
  flex-shrink: 0;
}
.logout-btn:hover { background: rgba(255,255,255,0.06); color: #fff; }

.content {
  padding: 30px 36px;
  overflow-x: hidden;
  min-width: 0;
}

/* ---------- Tablet ---------- */
@media (max-width: 1024px) {
  .shell { grid-template-columns: 220px 1fr; }
  .content { padding: 24px 22px; }
}

/* ---------- Mobile ---------- */
@media (max-width: 768px) {
  .shell {
    grid-template-columns: 1fr;
  }

  .topbar {
    position: sticky;
    top: 0;
    z-index: 30;
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 12px 16px;
    background: #1f2430;
    color: #fff;
    border-bottom: 1px solid rgba(255,255,255,0.06);
  }
  .topbar-brand {
    display: flex; align-items: center; gap: 10px;
    font-size: 15px;
  }
  .topbar-brand .logo { width: 30px; height: 30px; font-size: 16px; }

  .hamburger {
    width: 38px; height: 38px;
    padding: 0;
    display: flex; flex-direction: column; gap: 4px;
    align-items: center; justify-content: center;
    background: transparent;
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px;
  }
  .hamburger span {
    display: block;
    width: 18px; height: 2px;
    background: #fff;
    border-radius: 1px;
    transition: transform 200ms, opacity 200ms;
  }
  .shell.sidebar-open .hamburger span:nth-child(1) {
    transform: translateY(6px) rotate(45deg);
  }
  .shell.sidebar-open .hamburger span:nth-child(2) { opacity: 0; }
  .shell.sidebar-open .hamburger span:nth-child(3) {
    transform: translateY(-6px) rotate(-45deg);
  }

  .sidebar {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(280px, 80vw);
    z-index: 40;
    transform: translateX(-100%);
    transition: transform 240ms ease;
    box-shadow: 0 0 30px rgba(0,0,0,0.3);
  }
  .shell.sidebar-open .sidebar { transform: translateX(0); }

  .backdrop {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(0,0,0,0.5);
    z-index: 35;
    opacity: 0;
    pointer-events: none;
    transition: opacity 200ms ease;
  }
  .backdrop.visible {
    opacity: 1;
    pointer-events: auto;
  }

  .content {
    padding: 18px 16px;
  }
}
</style>
