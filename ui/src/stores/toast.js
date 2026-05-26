import { defineStore } from 'pinia'

let nextId = 1

export const useToastStore = defineStore('toast', {
  state: () => ({ items: [] }),
  actions: {
    push({ type = 'info', message, timeout = 5000 }) {
      const id = nextId++
      this.items.push({ id, type, message })
      if (timeout) {
        setTimeout(() => this.dismiss(id), timeout)
      }
    },
    dismiss(id) {
      this.items = this.items.filter((t) => t.id !== id)
    },
  },
})
