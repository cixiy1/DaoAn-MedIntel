<template>
  <div class="diagnosis">
    <el-row :gutter="16">
      <!-- 左：上传与预处理 -->
      <el-col :xs="24" :md="10">
        <el-card shadow="never" class="panel">
          <template #header><b>① 上传与预处理</b></template>
          <ImageUploader v-model:file="file" v-model:preview="previewUrl" />

          <el-divider>预处理校验</el-divider>
          <el-descriptions :column="1" size="small" border v-if="lastResult && lastResult.preprocessing">
            <el-descriptions-item label="格式校验">{{ ok(lastResult.preprocessing.formatOk) }}</el-descriptions-item>
            <el-descriptions-item label="大小校验">{{ ok(lastResult.preprocessing.sizeOk) }}</el-descriptions-item>
            <el-descriptions-item label="清晰度校验">{{ ok(lastResult.preprocessing.clarityOk) }}</el-descriptions-item>
            <el-descriptions-item label="EXIF 剥离">{{ ok(lastResult.preprocessing.exifStripped) }}</el-descriptions-item>
          </el-descriptions>

          <el-button
            type="primary"
            size="large"
            :loading="loading"
            :disabled="!file"
            block
            style="margin-top: 12px"
            @click="runDiagnosis"
          >
            开始诊断
          </el-button>
        </el-card>
      </el-col>

      <!-- 右：诊断结果 + 农业问答 -->
      <el-col :xs="24" :md="14">
        <el-card shadow="never" class="panel">
          <template #header><b>② 诊断结果</b></template>
          <el-empty v-if="!lastResult && !loading" description="上传叶片图像后点击「开始诊断」" />
          <el-skeleton v-else-if="loading" :rows="6" animated />
          <DiagnosisResult v-else-if="lastResult" :result="lastResult" />
        </el-card>

        <el-card shadow="never" class="panel" v-if="lastResult">
          <template #header><b>③ 农业问答（可信知识库 RAG）</b></template>
          <ChatPanel :diagnosis-id="lastResult.requestId" />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import ImageUploader from '../components/ImageUploader.vue'
import DiagnosisResult from '../components/DiagnosisResult.vue'
import ChatPanel from '../components/ChatPanel.vue'
import { diagnoseImage } from '../api/diagnosis'

const file = ref(null)
const previewUrl = ref('')
const loading = ref(false)
const lastResult = ref(null)
const route = useRoute()

const ok = (v) => (v ? '通过' : '未通过')

async function runDiagnosis() {
  if (!file.value) return
  loading.value = true
  try {
    lastResult.value = await diagnoseImage({ image: file.value, fileName: file.value.name })
  } finally {
    loading.value = false
  }
}

// 演示开关：访问 /#/diagnosis?demo=1 自动加载示例图并触发一次真实诊断（仅用于答辩/截图，不影响正常交互）
onMounted(async () => {
  if (route.query.demo === '1') {
    try {
      const blob = await fetch('/demo/demo-leaf.jpg').then((r) => r.blob())
      const f = new File([blob], 'demo-leaf.jpg', { type: 'image/jpeg' })
      file.value = f
      previewUrl.value = URL.createObjectURL(blob)
      await runDiagnosis()
    } catch (e) {
      console.warn('demo 示例图加载失败，请确认 public/demo/demo-leaf.jpg 存在', e)
    }
  }
})
</script>
