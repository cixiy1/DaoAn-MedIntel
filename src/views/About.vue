<template>
  <el-card shadow="never">
    <h2>项目概述</h2>
    <p class="para">
      水稻是我国最重要的主粮作物之一，而稻瘟病、白叶枯病、纹枯病及各类虫害常年造成显著减产。广大小规模种植户与基层农技人员普遍缺乏实时、专业的病害识别能力，常因误判盲目用药。本项目「稻安智医」构建一套基于多模态人工智能的水稻病虫害智能诊疗与安全防护系统，定位为农业辅助决策工具，不替代农技人员现场鉴定。
    </p>

    <el-divider />
    <h2>五大功能模块</h2>
    <el-table :data="modules" border>
      <el-table-column prop="name" label="模块" width="140" />
      <el-table-column prop="input" label="输入" width="160" />
      <el-table-column prop="output" label="输出" width="240" />
      <el-table-column prop="impl" label="技术实现" />
    </el-table>

    <el-divider />
    <h2>创新点</h2>
    <ul class="list">
      <li v-for="(x, i) in innovations" :key="i">{{ x }}</li>
    </ul>

    <el-divider />
    <h2>技术栈</h2>
    <div>
      <el-tag v-for="t in stack" :key="t" class="tag">{{ t }}</el-tag>
    </div>

    <el-divider />
    <h2>评分权重映射</h2>
    <el-table :data="scores" border>
      <el-table-column prop="dim" label="考核维度" width="200" />
      <el-table-column prop="weight" label="权重" width="100" />
      <el-table-column prop="chap" label="对应章节" />
    </el-table>
  </el-card>
</template>

<script setup>
const modules = [
  { name: '图片诊断', input: '叶片图像', output: '病害类别 + 置信度 + 解释 + 来源引用', impl: 'FastAPI → 视觉模型 → LLM + RAG' },
  { name: '农业问答', input: '自然语言问题', output: '带引用的答案 + 风险提示', impl: 'FAISS 检索 → LLM → 安全校验' },
  { name: '诊断历史', input: '用户身份', output: '本人历史记录（权限隔离）', impl: 'SQLite + RBAC 过滤' },
  { name: '安全中心', input: '管理员', output: '攻击拦截日志、审计证据', impl: '审计日志聚合 + 可视化' },
  { name: '语音拓展(选做)', input: '语音', output: '文本接入问答链路', impl: 'FunASR 语音转写' },
]

const innovations = [
  '可信诊疗闭环：将「知识来源引用」作为输出的强制字段，契合农业场景对用药安全的强约束。',
  '三层安全可验证化：每个安全措施绑定攻击样例与审计证据，使安全防护从「说明」变为「可演示、可复核」。',
  '轻量可部署：视觉模型与向量库均可在边缘设备运行，降低基层部署门槛。',
]

const stack = ['Vue 3', 'Element Plus', 'Python', 'FastAPI', 'ResNet18 / MobileNetV3', 'Qwen / DeepSeek', 'FAISS', 'SQLite']

const scores = [
  { dim: '场景功能完备性', weight: '30%', chap: '三、总体架构；四、功能模块' },
  { dim: '安全防护水平', weight: '25%', chap: '五、三层安全防护' },
  { dim: 'AI 模型优化设计', weight: '20%', chap: '六、多模型协同设计' },
  { dim: '展演水平', weight: '15%', chap: '八、演示与验收规划' },
  { dim: '创新设计水平', weight: '10%', chap: '七、创新点' },
]
</script>

<style scoped>
.para { line-height: 1.9; color: #4b5563; }
.list { line-height: 1.9; color: #4b5563; padding-left: 18px; }
.tag { margin: 0 8px 8px 0; }
</style>
