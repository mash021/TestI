import { defineStore } from 'pinia'
import client from '../api/client'

function persistTokens(data) {
  localStorage.setItem('token', data.access_token)
  if (data.refresh_token) {
    localStorage.setItem('refresh_token', data.refresh_token)
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('token') || '',
    user: null,
  }),
  getters: {
    isAuthenticated: (s) => !!s.token,
  },
  actions: {
    async loginWithPassword(email, password) {
      const { data } = await client.post('/auth/login', { email, password })
      this.token = data.access_token
      persistTokens(data)
      await this.fetchMe()
    },
    async fetchMe() {
      const { data } = await client.get('/auth/me')
      this.user = data
    },
    async azureLoginUrl() {
      const { data } = await client.get('/auth/azure/login-url')
      return data.login_url
    },
    async azureCallback(code, redirectUri) {
      const { data } = await client.post('/auth/azure/callback', {
        code,
        redirect_uri: redirectUri,
      })
      this.token = data.access_token
      persistTokens(data)
      await this.fetchMe()
    },
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('token')
      localStorage.removeItem('refresh_token')
    },
  },
})
