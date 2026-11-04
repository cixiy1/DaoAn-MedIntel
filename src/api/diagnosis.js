import request, { USE_MOCK } from './request'
import { mockDiagnose } from '../mock'

/**
 * 图像诊断（六步诊疗链路：图像采集 → 预处理 → 模型识别 → 可信问答 → 方案生成 → 结果反馈）
 *
 * 真实接口: POST /api/diagnosis
 *   入参（multipart/form-data）:
 *     image: File
 *     meta:  { growthStage?: string, sprayHistory?: string }
 *   后端链路: 接入层(文件校验/EXIF剥离) → 视觉层(ResNet18/MobileNetV3) →
 *            认知层(LLM+RAG) → 安全层(拒识/注入防护/用药兜底) → 写入 SQLite
 *   返回: { category, confidence, isUnknown, explanation, sources[], risks[], preprocessing{} }
 */
export async function diagnoseImage(payload) {
  if (USE_MOCK) return mockDiagnose(payload)

  const fd = new FormData()
  fd.append('image', payload.image)
  if (payload.meta) fd.append('meta', JSON.stringify(payload.meta))
  return request.post('/api/diagnosis', fd)
}
