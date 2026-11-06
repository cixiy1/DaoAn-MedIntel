<template>
  <div class="camera">
    <el-alert
      v-if="status && status.synthetic"
      type="warning"
      :closable="false"
      show-icon
      title="未检测到 CSI 摄像头，当前返回演示图"
      :description="status.hint"
      class="cam-alert"
    />
    <el-alert
      v-else-if="status && !status.available"
      type="error"
      :closable="false"
      show-icon
      title="摄像头不可用"
      :description="status.hint"
      class="cam-alert"
    />

    <el-radio-group v-if="cameras.length" v-model="current" size="small" :disabled="busy" class="cam-picker">
      <el-radio-button v-for="cam in cameras" :key="cam.index" :label="cam.index" :disabled="!cam.available">
        {{ camLabel(cam) }}
      </el-radio-button>
    </el-radio-group>

    <el-button
      type="primary"
      size="large"
      :loading="busy"
      :disabled="!ready"
      block
      style="margin-top: 12px"
      @click="shoot"
    >
      {{ busy ? '正在拍照…' : '拍照并识别' }}
    </el-button>

    <div class="cam-tip">
      <template v-if="status">
        {{ status.backend }} · {{ status.resolution || '—' }} · 快门后自动送入诊断链路
      </template>
      <template v-else>正在检测摄像头…</template>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { cameraError, capturePhoto, getCameraStatus } from '../api/camera'

const emit = defineEmits(['captured', 'busy'])

const status = ref(null)
const busy = ref(false)
const current = ref(0)

const cameras = computed(() => status.value?.cameras || [])
const ready = computed(() => !!status.value?.available && !busy.value)

function camLabel(cam) {
  const head = cam.location ? `相机 ${cam.index} · ${cam.location}` : `相机 ${cam.index}`
  return `${head} · ${cam.model}`
}

async function load() {
  status.value = await getCameraStatus()
  const first = cameras.value.find((c) => c.available)
  if (first) current.value = first.index
}

async function shoot() {
  busy.value = true
  emit('busy', true)
  try {
    const file = await capturePhoto(current.value)
    emit('captured', { file, preview: URL.createObjectURL(file), camera: current.value })
  } catch (err) {
    ElMessage.error(await cameraError(err))
  } finally {
    busy.value = false
    emit('busy', false)
  }
}

onMounted(load)
</script>

<style scoped>
.cam-alert { margin-bottom: 10px; }
.cam-picker { display: flex; flex-wrap: wrap; gap: 6px; }
.cam-picker :deep(.el-radio-button__inner) { font-size: 12px; }
.cam-tip { margin-top: 8px; font-size: 12px; color: #909399; text-align: center; }
</style>
