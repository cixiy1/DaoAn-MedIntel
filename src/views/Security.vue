<template>
  <div class="security">
    <el-alert
      type="info"
      :closable="false"
      title="每个安全措施均按「攻击输入 → 防护动作 → 系统响应 → 审计证据」闭环设计，可演示、可复核。"
    />

    <el-row :gutter="16" style="margin-top: 16px">
      <el-col :md="8" :xs="24" v-for="layer in data.layers" :key="layer.key">
        <el-card shadow="never" class="layer">
          <template #header><b>{{ layer.name }}</b></template>
          <el-timeline>
            <el-timeline-item
              v-for="(it, i) in layer.items"
              :key="i"
              type="warning"
              :hollow="true"
            >
              <div class="atk"><b>攻击：</b>{{ it.attack }}</div>
              <div class="act"><b>防护：</b>{{ it.action }}</div>
              <div class="resp"><b>响应：</b>{{ it.response }}</div>
              <div class="aud">审计：{{ it.audit }}</div>
            </el-timeline-item>
          </el-timeline>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header><b>审计日志</b></template>
      <el-table :data="data.auditLogs" stripe>
        <el-table-column prop="time" label="时间" width="180" />
        <el-table-column prop="type" label="类型" width="110">
          <template #default="{ row }"><el-tag size="small">{{ row.type }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="actor" label="操作方" width="110" />
        <el-table-column prop="result" label="结果" width="90">
          <template #default="{ row }">
            <el-tag :type="row.result === '拦截' ? 'danger' : 'success'" size="small">{{ row.result }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="detail" label="详情" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getSecurityOverview } from '../api/security'

const data = ref({ layers: [], auditLogs: [] })

onMounted(async () => {
  data.value = await getSecurityOverview()
})
</script>

<style scoped>
.layer { margin-bottom: 16px; }
.atk { color: #b91c1c; font-size: 13px; }
.act { color: #15803d; font-size: 13px; margin-top: 2px; }
.resp { color: #374151; font-size: 13px; margin-top: 2px; }
.aud { color: #9ca3af; font-size: 12px; margin-top: 2px; }
</style>
