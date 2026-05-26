import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || '/api'

const client = axios.create({
  baseURL,
  timeout: 30000,
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshing = null

async function tryRefresh() {
  const refresh = localStorage.getItem('refresh_token')
  if (!refresh) return null
  if (refreshing) return refreshing
  refreshing = axios
    .post(`${baseURL}/auth/refresh`, { refresh_token: refresh })
    .then((res) => {
      localStorage.setItem('token', res.data.access_token)
      localStorage.setItem('refresh_token', res.data.refresh_token)
      return res.data.access_token
    })
    .catch(() => null)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config || {}
    const status = error.response?.status

    if (status === 401 && !original._retry && !original.url?.includes('/auth/')) {
      original._retry = true
      const newToken = await tryRefresh()
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`
        return client.request(original)
      }
      try {
        const { useAuthStore } = await import('../stores/auth')
        useAuthStore().logout()
      } catch {}
      try {
        const { default: router } = await import('../router')
        if (router.currentRoute.value.name !== 'login') {
          router.replace({ name: 'login' })
        }
      } catch {}
    }

    const message =
      error.response?.data?.error?.message ||
      error.response?.data?.detail ||
      error.message ||
      'Request failed'
    if (status && status >= 500) {
      try {
        const { useToastStore } = await import('../stores/toast')
        useToastStore().push({ type: 'error', message })
      } catch {}
    }
    return Promise.reject(error)
  },
)

export default client
