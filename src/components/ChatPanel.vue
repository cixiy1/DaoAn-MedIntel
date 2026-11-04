<template>
  <div class="chat">
    <div class="messages" ref="box">
      <div v-if="!messages.length" class="empty">
        向知识库提问，如「稻瘟病用什么药？」「纹枯病怎么预防？」
      </div>
      <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
        <div class="bubble">
          <p v-if="m.role === 'user'" class="txt">{{ m.content }}</p>
          <template v-else>
            <p class="txt">{{ m.content }}</p>
            <div v-if="m.sources && m.sources.length" class="src">
              来源：
              <span v-for="(s, k) in m.sources" :key="k" class="src-item">{{ s.title }}</span>
            </div>
            <el-tag v-if="m.refused" type="warning" size="small">已拒答</el-tag>
          </template>
        </div>
      </div>
    </div>

    <div class="input">
      <el-input
        v-model="text"
        type="textarea"
        :rows="2"
        resize="none"
        placeholder="输入农业问题，回车发送…"
        @keyup.enter.exact.prevent="send"
      />
      <el-button type="primary" :loading="loading" @click="send">发送</el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { askAgriculture } from '../api/chat'

const props = defineProps({
  diagnosisId: { type: String, default: '' },
})

const text = ref('')
const loading = ref(false)
const messages = ref([])
const box = ref(null)

async function send() {
  const q = text.value.trim()
  if (!q || loading.value) return
  messages.value.push({ role: 'user', content: q })
  text.value = ''
  loading.value = true
  await nextTick(scroll)
  try {
    const res = await askAgriculture({ message: q, diagnosisId: props.diagnosisId })
    messages.value.push({
      role: 'assistant',
      content: res.answer,
      sources: res.sources,
      refused: res.refused,
    })
  } catch (e) {
    ElMessage.error('问答请求失败（TODO: 对接后端 /api/chat）')
  } finally {
    loading.value = false
    await nextTick(scroll)
  }
}

function scroll() {
  if (box.value) box.value.scrollTop = box.value.scrollHeight
}
</script>

<style scoped>
.chat { display: flex; flex-direction: column; height: 360px; }
.messages { flex: 1; overflow-y: auto; padding: 4px; }
.empty { color: #9ca3af; font-size: 13px; text-align: center; margin-top: 40px; }
.msg { display: flex; margin: 8px 0; }
.msg.user { justify-content: flex-end; }
.bubble {
  max-width: 80%;
  padding: 8px 12px;
  border-radius: 10px;
  line-height: 1.6;
  font-size: 14px;
  white-space: pre-wrap;
}
.msg.user .bubble { background: #15803d; color: #fff; }
.msg.assistant .bubble { background: #f0f2f5; color: #1f2937; }
.txt { margin: 0; }
.src { margin-top: 6px; font-size: 12px; color: #6b7280; }
.src-item { margin-right: 10px; }
.input { display: flex; gap: 8px; margin-top: 8px; align-items: flex-end; }
.input .el-button { flex-shrink: 0; }
</style>
