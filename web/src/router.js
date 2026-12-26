import { createRouter, createWebHashHistory } from 'vue-router'
import { getToken } from './api.js'
import LoginView from './views/LoginView.vue'
import FeedView from './views/FeedView.vue'
import LibraryView from './views/LibraryView.vue'
import FavoritesView from './views/FavoritesView.vue'
import SettingsView from './views/SettingsView.vue'

const routes = [
  { path: '/', redirect: '/feed' },
  { path: '/login', component: LoginView },
  { path: '/feed', component: FeedView },
  { path: '/library', component: LibraryView },
  { path: '/favorites', component: FavoritesView },
  { path: '/settings', component: SettingsView }
]

const router = createRouter({ history: createWebHashHistory(), routes })

router.beforeEach((to) => {
  if (to.path !== '/login' && !getToken()) return '/login'
  return true
})

export default router
