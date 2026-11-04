import request, { USE_MOCK } from './request'
import { mockHistory } from '../mock'

/**
 * 诊断历史（按账户隔离，RBAC 过滤，普通用户仅见本人记录）
 *
 * 真实接口: GET /api/history?page=1&size=20
 *   返回: [{ id, category, confidence, user, createdAt, risk }]
 */
export async function getHistory() {
  if (USE_MOCK) return mockHistory()
  return request.get('/api/history', { params: { page: 1, size: 20 } })
}
