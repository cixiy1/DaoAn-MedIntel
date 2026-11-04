<template>
  <div class="home">
    <el-card shadow="never" class="hero">
      <h1>多模态 AI · 可信知识库 · 三层安全防护</h1>
      <p>
        面向基层农技人员与种植户的水稻病虫害辅助诊疗系统。上传叶片照片，沿
        「图像识别 → 信息补充 → 知识检索 → 可信建议 → 安全校验 → 记录留存」
        完成一次可追溯的诊疗。系统定位为辅助决策工具，不替代农技人员现场鉴定。
      </p>
      <div class="acts">
        <el-button type="primary" size="large" @click="go('/diagnosis')">开始智能诊断</el-button>
        <el-button size="large" @click="go('/security')">查看安全防护</el-button>
      </div>
    </el-card>

    <el-card shadow="never" class="chain">
      <template #header><b>六步智能诊疗链路</b></template>
      <div class="steps">
        <template v-for="(s, i) in steps" :key="i">
          <div class="step">
            <div class="num">{{ i + 1 }}</div>
            <div class="label">{{ s }}</div>
          </div>
          <el-icon v-if="i < steps.length - 1" class="arrow"><Right /></el-icon>
        </template>
      </div>
    </el-card>

    <el-row :gutter="16" class="cards">
      <el-col :xs="12" :sm="6" v-for="(c, i) in cards" :key="i">
        <el-card shadow="hover" class="stat" @click="go(c.to)">
          <el-icon class="ic"><component :is="c.icon" /></el-icon>
          <div class="ct">{{ c.title }}</div>
          <div class="cd">{{ c.desc }}</div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'

const router = useRouter()
const go = (p) => router.push(p)

const steps = ['图像采集', '预处理', '模型识别', '可信问答', '方案生成', '结果反馈']

const cards = [
  { title: '智能诊断', desc: '上传叶片照片获取类别与解释', icon: 'Camera', to: '/diagnosis' },
  { title: '诊断历史', desc: '本人记录可追溯', icon: 'List', to: '/history' },
  { title: '安全中心', desc: '三层防护与审计', icon: 'Lock', to: '/security' },
  { title: '项目介绍', desc: '设计、创新与评分映射', icon: 'InfoFilled', to: '/about' },
]
</script>

<style scoped>
.hero h1 { margin: 0 0 10px; color: #15803d; font-size: 22px; }
.hero p { margin: 0 0 16px; color: #4b5563; line-height: 1.8; }
.acts { display: flex; gap: 12px; }
.chain { margin-top: 16px; }
.steps { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.step { display: flex; flex-direction: column; align-items: center; width: 130px; padding: 10px; }
.num {
  width: 32px; height: 32px; border-radius: 50%;
  background: #15803d; color: #fff; font-weight: 700;
  display: flex; align-items: center; justify-content: center; margin-bottom: 6px;
}
.label { font-size: 13px; color: #374151; text-align: center; }
.arrow { color: #9ca3af; }
.cards { margin-top: 16px; }
.stat { cursor: pointer; text-align: center; }
.ic { font-size: 28px; color: #15803d; }
.ct { font-weight: 600; margin-top: 6px; }
.cd { font-size: 12px; color: #909399; margin-top: 2px; }
</style>
