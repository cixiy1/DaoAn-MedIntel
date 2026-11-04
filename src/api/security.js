import request from './request'
import { mockSecurity } from '../mock'

/**
 * 安全中心：三层防护（数据/模型/应用）+ 审计日志
 *
 * TODO(后端对接): GET /api/security/overview
 *   返回: { layers:[{key,name,items:[{attack,action,response,audit}]}], auditLogs:[] }
 */
export async function getSecurityOverview() {
  // ===== TODO: 替换为真实后端调用 =====
  // return request.get('/api/security/overview')
  return mockSecurity()
}
