<template>
  <el-container class="app">
    <el-header class="app-header">
      <div class="brand" @click="go('/')">
        <span class="logo">🌾</span>
        <div>
          <div class="title">稻安智医</div>
          <div class="sub">水稻病虫害智能诊疗与安全防护系统</div>
        </div>
      </div>
      <el-menu mode="horizontal" :default-active="active" router class="nav">
        <el-menu-item index="/">工作台</el-menu-item>
        <el-menu-item index="/diagnosis">智能诊断</el-menu-item>
        <el-menu-item index="/history">诊断历史</el-menu-item>
        <el-menu-item index="/security">安全中心</el-menu-item>
        <el-menu-item index="/about">项目介绍</el-menu-item>
      </el-menu>
    </el-header>

    <el-main class="app-main">
      <router-view />
    </el-main>

    <el-footer class="app-footer">
      BRICS2026-ST-143 · AI+应用创新与安全设计赛项 · 高职组（大湾区赛区）· 参赛编号〔待报名后填写〕
    </el-footer>
  </el-container>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()
const active = computed(() => route.path)
const go = (p) => router.push(p)
</script>
