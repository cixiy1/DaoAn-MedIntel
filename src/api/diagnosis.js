import request from './request'
import { mockDiagnose } from '../mock'

/**
 * 图像诊断（六步诊疗链路：图像采集 → 预处理 → 模型识别 → 可信问答 → 方案生成 → 结果反馈）
 *
 * TODO(后端对接): POST /api/diagnosis
 *   入参（multipart/form-data）:
 *     image: File
 *     meta:  { growthStage?: string, sprayHistory?: string }
 *   后端链路: 接入层(文件校验/EXIF剥离) → 视觉层(ResNet18/MobileNetV3) →
 *            认知层(LLM+RAG) → 安全层(拒识/注入防护/用药兜底) → 写入 SQLite
 *   返回: { category, confidence, isUnknown, explanation, sources[], risks[], preprocessing{} }
 */
export async function diagnoseImage(payload) {
  // ===== TODO: 替换为真实后端调用（取消注释并删除下方 mock 返回值） =====
  // const fd = new FormData()
  // fd.append('image', payload.image)
  // fd.append('meta', JSON.stringify(payload.meta || {}))
  // return request.post('/api/diagnosis', fd)
  return mockDiagnose(payload)
}
