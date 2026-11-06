<template>
  <div class="diagnosis">
    <el-row :gutter="16">
      <!-- 左：采集与预处理 -->
      <el-col :xs="24" :md="10">
        <el-card shadow="never" class="panel">
          <template #header><b>① 图像采集与预处理</b></template>

          <el-tabs v-model="mode" class="capture-tabs">
            <el-tab-pane label="上传照片" name="upload">
              <ImageUploader v-model:file="file" v-model:preview="previewUrl" />
            </el-tab-pane>

            <el-tab-pane label="摄像头拍照" name="camera">
              <CameraCapture @captured="onCaptured" @busy="capturing = $event" />
              <div v-if="previewUrl" class="shot-preview">
                <el-image :src="previewUrl" fit="contain" />
              </div>
              <div class="auto-row">
                <el-switch v-model="autoDiagnose" size="small" />
                <span>拍照后自动识别</span>
              </div>
            </el-tab-pane>
          </el-tabs>

          <el-divider>预处理校验</el-divider>
          <el-descriptions :column="1" size="small" border v-if="lastResult && lastResult.preprocessing">
            <el-descriptions-item label="格式校验">{{ ok(lastResult.preprocessing.formatOk) }}</el-descriptions-item>
            <el-descriptions-item label="大小校验">{{ ok(lastResult.preprocessing.sizeOk) }}</el-descriptions-item>
            <el-descriptions-item label="清晰度校验">{{ ok(lastResult.preprocessing.clarityOk) }}</el-descriptions-item>
            <el-descriptions-item label="EXIF 剥离">
              {{ ok(lastResult.preprocessing.exifStripped) }}
              <span v-if="lastResult.preprocessing.cameraCapture" class="hint-inline">（采集帧无元数据）</span>
            </el-descriptions-item>
          </el-descriptions>

          <el-button
            type="primary"
            size="large"
            :loading="loading"
            :disabled="!file || capturing"
            block
            style="margin-top: 12px"
            @click="runDiagnosis"
          >
            {{ lastResult ? '重新诊断' : '开始诊断' }}
          </el-button>
        </el-card>
      </el-col>

      <!-- 右：诊断结果 + 农业问答 -->
      <el-col :xs="24" :md="14">
        <el-card shadow="never" class="panel">
          <template #header><b>② 诊断结果</b></template>
          <el-empty v-if="!lastResult && !loading" description="上传照片或用摄像头拍照后开始诊断" />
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
import { ElMessage } from 'element-plus'
import ImageUploader from '../components/ImageUploader.vue'
import CameraCapture from '../components/CameraCapture.vue'
import DiagnosisResult from '../components/DiagnosisResult.vue'
import ChatPanel from '../components/ChatPanel.vue'
import { diagnoseImage } from '../api/diagnosis'

const file = ref(null)
const previewUrl = ref('')
const loading = ref(false)
const capturing = ref(false)
const lastResult = ref(null)
const mode = ref('upload')
const autoDiagnose = ref(true)
const route = useRoute()

const ok = (v) => (v ? '通过' : '未通过')

async function runDiagnosis() {
  if (!file.value) return
  loading.value = true
  try {
    lastResult.value = await diagnoseImage({ image: file.value, fileName: file.value.name })
  } catch (err) {
    const detail = err?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '诊断失败，请重试')
  } finally {
    loading.value = false
  }
}

// 摄像头拍完：换预览图，按开关自动走一次诊断
async function onCaptured({ file: shot, preview }) {
  if (previewUrl.value && previewUrl.value !== preview) URL.revokeObjectURL(previewUrl.value)
  file.value = shot
  previewUrl.value = preview
  if (autoDiagnose.value) await runDiagnosis()
}

// 演示开关：访问 /#/diagnosis?demo=1 自动加载示例图并触发一次真实诊断（仅用于答辩/截图，不影响正常交互）
// ?tab=camera 直接进拍照模式，现场演示/触摸屏可少点一步
onMounted(async () => {
  if (route.query.tab === 'camera') mode.value = 'camera'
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

<style scoped>
.capture-tabs :deep(.el-tabs__header) { margin-bottom: 12px; }
.shot-preview { margin-top: 10px; }
.shot-preview .el-image {
  width: 100%;
  height: 240px;
  border-radius: 8px;
  background: #f5f7fa;
}
.auto-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  font-size: 13px;
  color: #606266;
}
.hint-inline { margin-left: 4px; color: #909399; font-size: 12px; }
</style>
