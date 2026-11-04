<template>
  <el-upload
    drag
    :auto-upload="false"
    :show-file-list="false"
    accept="image/*"
    :on-change="onChange"
  >
    <div v-if="!preview" class="up-placeholder">
      <el-icon class="up-icon"><UploadFilled /></el-icon>
      <div class="up-text">拖拽叶片照片到此处，或<em>点击上传</em></div>
      <div class="up-tip">支持 JPG / PNG；建议清晰、正光、无遮挡</div>
    </div>
    <el-image v-else :src="preview" fit="contain" class="up-preview" />
  </el-upload>
</template>

<script setup>
let urlCache = ''

const props = defineProps({
  file: { type: [File, null], default: null },
  preview: { type: String, default: '' },
})
const emit = defineEmits(['update:file', 'update:preview'])

function onChange(uploadFile) {
  const f = uploadFile.raw
  if (!f) return
  if (urlCache) URL.revokeObjectURL(urlCache)
  urlCache = URL.createObjectURL(f)
  emit('update:file', f)
  emit('update:preview', urlCache)
}
</script>

<style scoped>
.up-placeholder { padding: 28px 0; color: #909399; }
.up-icon { font-size: 48px; color: #15803d; }
.up-text { margin-top: 8px; font-size: 14px; }
.up-text em { color: #15803d; font-style: normal; font-weight: 600; }
.up-tip { margin-top: 4px; font-size: 12px; }
.up-preview { width: 100%; height: 240px; border-radius: 8px; }
.up-preview :deep(img) { max-height: 240px; }
</style>
