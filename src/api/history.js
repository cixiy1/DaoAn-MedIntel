import request from './request'
import { mockHistory } from '../mock'

/**
 * 诊断历史（按账户隔离，RBAC 过滤，普通用户仅见本人记录）
 *
 * TODO(后端对接): GET /api/history?page=1&size=20
 *   返回: [{ id, category, confidence, user, createdAt, risk }]
 */
export async function getHistory() {
  // ===== TODO: 替换为真实后端调用 =====
  // return request.get('/api/history', { params: { page: 1, size: 20 } })
  return mockHistory()
}
