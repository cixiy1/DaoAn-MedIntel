import { createRouter, createWebHashHistory } from 'vue-router'

import Home from '../views/Home.vue'
import Diagnosis from '../views/Diagnosis.vue'
import History from '../views/History.vue'
import Security from '../views/Security.vue'
import About from '../views/About.vue'

const routes = [
  { path: '/', name: 'home', component: Home, meta: { title: '工作台' } },
  { path: '/diagnosis', name: 'diagnosis', component: Diagnosis, meta: { title: '智能诊断' } },
  { path: '/history', name: 'history', component: History, meta: { title: '诊断历史' } },
  { path: '/security', name: 'security', component: Security, meta: { title: '安全中心' } },
  { path: '/about', name: 'about', component: About, meta: { title: '项目介绍' } },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

export default router
