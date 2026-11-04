<template>
  <el-card shadow="never">
    <template #header>
      <b>诊断历史</b>
      <span class="hint">（按账户隔离，普通用户仅见本人记录）</span>
    </template>
    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column prop="id" label="记录编号" width="140" />
      <el-table-column prop="category" label="识别类别" width="140">
        <template #default="{ row }">
          <el-tag
            :type="row.category === '未知/需复核' ? 'info' : row.category === '正常叶片' ? 'success' : 'danger'"
            size="small"
          >
            {{ row.category }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="confidence" label="置信度" width="110">
        <template #default="{ row }">{{ Math.round(row.confidence * 100) }}%</template>
      </el-table-column>
      <el-table-column prop="user" label="操作人" width="110" />
      <el-table-column prop="createdAt" label="时间" width="180" />
      <el-table-column prop="risk" label="风险提示" />
    </el-table>
  </el-card>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { getHistory } from '../api/history'

const rows = ref([])
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    rows.value = await getHistory()
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.hint { font-size: 12px; color: #909399; font-weight: 400; margin-left: 8px; }
</style>
