import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue') },
  {
    path: '/auth/callback',
    name: 'auth-callback',
    component: () => import('../views/AzureCallbackView.vue'),
  },
  {
    path: '/',
    component: () => import('../views/AppShell.vue'),
    meta: { requiresAuth: true },
    children: [
      { path: '', redirect: '/datasets' },
      {
        path: 'datasets',
        name: 'datasets',
        component: () => import('../views/DatasetsView.vue'),
      },
      {
        path: 'datasets/:id',
        name: 'dataset-detail',
        component: () => import('../views/DatasetDetailView.vue'),
        props: true,
      },
      {
        path: 'search',
        name: 'search',
        component: () => import('../views/SearchView.vue'),
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && auth.isAuthenticated) {
    return { name: 'datasets' }
  }
})

export default router
