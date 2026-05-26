<script setup>
import { useToastStore } from '../stores/toast'
import Icon from './Icon.vue'

const toast = useToastStore()
</script>

<template>
  <div class="toast-stack">
    <transition-group name="toast">
      <div
        v-for="t in toast.items"
        :key="t.id"
        class="toast"
        :class="t.type"
        role="status"
      >
        <span class="msg">{{ t.message }}</span>
        <button class="icon-btn" @click="toast.dismiss(t.id)" aria-label="Dismiss">
          <Icon name="x" :size="14" />
        </button>
      </div>
    </transition-group>
  </div>
</template>

<style scoped>
.toast-stack {
  position: fixed;
  bottom: 20px;
  right: 20px;
  z-index: 100;
  display: flex;
  flex-direction: column;
  gap: 8px;
  pointer-events: none;
}
.toast {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 12px;
  background: #1f2430;
  color: #fff;
  padding: 10px 12px 10px 16px;
  border-radius: 10px;
  min-width: 280px;
  max-width: 420px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.2);
  font-size: 14px;
  border-left: 3px solid var(--primary);
}
.toast.error   { border-left-color: var(--danger); }
.toast.success { border-left-color: var(--success); }
.toast .msg { flex: 1; }
.toast .icon-btn { color: rgba(255,255,255,0.7); border-color: rgba(255,255,255,0.1); }
.toast .icon-btn:hover { color: #fff; }

.toast-enter-from, .toast-leave-to {
  opacity: 0;
  transform: translateX(20px);
}
.toast-enter-active, .toast-leave-active {
  transition: all 200ms ease;
}
</style>
