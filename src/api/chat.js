import request, { USE_MOCK } from './request'
import { mockChat } from '../mock'

/**
 * 农业问答（RAG 检索增强）
 *
 * 真实接口: POST /api/chat
 *   入参: { message: string, history?: [], diagnosisId?: string }
 *   后端链路: FAISS 检索 → LLM(Qwen/DeepSeek) 生成 → 安全校验(用药兜底/注入防护)
 *   返回: { answer, sources[], refused }
 */
export async function askAgriculture(payload) {
  if (USE_MOCK) return mockChat(payload)
  return request.post('/api/chat', payload)
}
