import request from './request'
import { mockChat } from '../mock'

/**
 * 农业问答（RAG 检索增强）
 *
 * TODO(后端对接): POST /api/chat
 *   入参: { message: string, history?: [], diagnosisId?: string }
 *   后端链路: FAISS 检索 → LLM(Qwen/DeepSeek) 生成 → 安全校验(用药兜底/注入防护)
 *   返回: { answer, sources[], refused }
 */
export async function askAgriculture(payload) {
  // ===== TODO: 替换为真实后端调用 =====
  // return request.post('/api/chat', payload)
  return mockChat(payload)
}
