<template>
  <div class="result">
    <div class="result-head">
      <el-tag :type="result.isUnknown ? 'info' : 'success'" size="large" effect="dark">
        {{ result.category }}
      </el-tag>
      <div class="conf">
        <el-progress
          type="dashboard"
          :width="92"
          :percentage="pct"
          :color="result.isUnknown ? '#909399' : '#15803d'"
        />
      </div>
    </div>

    <el-alert
      v-if="result.isUnknown"
      type="warning"
      :closable="false"
      title="低置信度：已拒识，建议人工复核或重新拍摄"
      style="margin: 8px 0"
    />

    <h4 class="sec">解释</h4>
    <p class="explain">{{ result.explanation }}</p>

    <h4 class="sec">知识来源</h4>
    <ul class="sources">
      <li v-for="(s, i) in result.sources" :key="i">
        <el-icon><Document /></el-icon>
        <span>{{ s.title }}</span>
        <span class="ref">{{ s.ref }}</span>
      </li>
    </ul>

    <el-alert
      v-if="result.risks && result.risks.length"
      type="error"
      :closable="false"
      title="风险提示"
      style="margin-top: 10px"
    >
      <div v-for="(r, i) in result.risks" :key="i" class="risk">· {{ r }}</div>
    </el-alert>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  result: { type: Object, required: true },
})
const pct = computed(() => Math.round((props.result.confidence || 0) * 100))
</script>

<style scoped>
.result-head { display: flex; align-items: center; gap: 20px; }
.conf { flex: 1; display: flex; justify-content: flex-end; }
.sec { margin: 14px 0 6px; color: #374151; }
.explain { margin: 0; line-height: 1.7; color: #4b5563; }
.sources { margin: 0; padding-left: 0; list-style: none; }
.sources li { display: flex; align-items: center; gap: 6px; padding: 4px 0; color: #4b5563; }
.sources .ref { color: #9ca3af; font-size: 12px; }
.risk { line-height: 1.6; }
</style>
