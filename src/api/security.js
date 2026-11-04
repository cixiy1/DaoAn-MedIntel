import request, { USE_MOCK } from './request'
import { mockSecurity } from '../mock'

/**
 * 安全中心：三层防护（数据/模型/应用）+ 审计日志
 *
 * 真实接口: GET /api/security/overview
 *   返回: { layers:[{key,name,items:[{attack,action,response,audit}]}], auditLogs:[] }
 */
export async function getSecurityOverview() {
  if (USE_MOCK) return mockSecurity()
  return request.get('/api/security/overview')
}
