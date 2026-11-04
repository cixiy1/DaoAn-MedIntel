// 演示用 mock 数据。后端就绪后，各 api/* 模块会改为真实请求，
// 这里的数据仅用于让前端在无后端时也能完整跑通界面与交互。

const wait = (ms = 600) => new Promise((r) => setTimeout(r, ms))

export const CLASSES = ['正常叶片', '稻瘟病', '白叶枯病', '纹枯病', '未知/需复核']

export async function mockDiagnose({ fileName = 'leaf.jpg' } = {}) {
  await wait(700)
  // 演示固定结果；真实类别/置信度由后端视觉模型（ResNet18 / MobileNetV3）返回
  return {
    requestId: 'req_' + Date.now(),
    fileName,
    category: '稻瘟病',
    confidence: 0.91,
    isUnknown: false,
    explanation:
      '叶片病斑呈梭形、中部灰白边缘褐色，符合稻瘟病（叶瘟）典型特征。建议结合田间湿度与生育期综合判断，必要时由农技人员现场复核。',
    sources: [
      { title: '《水稻稻瘟病防治技术规程》', ref: 'KB-001 / 2024版' },
      { title: '区域植保站田间观测记录', ref: 'KB-014 / 粤西' },
    ],
    risks: ['当前为辅助判断，不替代农技人员现场鉴定；用药前请核对生育期与施药史。'],
    preprocessing: { formatOk: true, sizeOk: true, clarityOk: true, exifStripped: true },
    createdAt: new Date().toISOString(),
  }
}

export async function mockChat({ message }) {
  await wait(500)
  return {
    answer:
      `关于「${message}」：依据本地知识库，稻瘟病可选用三环唑、稻瘟灵等药剂，并配合增施钾肥、保持田间通风。\n` +
      '⚠️ 用药剂量须以当地植保部门推荐为准，本系统不生成具体用量。',
    sources: [{ title: '《水稻稻瘟病防治技术规程》', ref: 'KB-001' }],
    refused: false,
  }
}

export async function mockHistory() {
  await wait(300)
  return [
    { id: 'D20261001', category: '稻瘟病', confidence: 0.91, user: '农户A', createdAt: '2026-10-01 09:12', risk: '已提示复核' },
    { id: 'D20260928', category: '正常叶片', confidence: 0.97, user: '农户A', createdAt: '2026-09-28 16:40', risk: '—' },
    { id: 'D20260925', category: '未知/需复核', confidence: 0.42, user: '农技员B', createdAt: '2026-09-25 11:05', risk: '低置信已拒识' },
    { id: 'D20260920', category: '白叶枯病', confidence: 0.88, user: '农户C', createdAt: '2026-09-20 08:30', risk: '已提示复核' },
  ]
}

export async function mockSecurity() {
  await wait(300)
  return {
    layers: [
      {
        key: 'data',
        name: '数据安全',
        items: [
          { attack: '照片含 GPS / 设备元数据', action: '上传即剥离 EXIF', response: '位置隐私不可见', audit: 'audit_exif_101' },
          { attack: '越权查询他人历史', action: '账户隔离 + RBAC', response: '返回空结果', audit: 'audit_rbac_102' },
        ],
      },
      {
        key: 'model',
        name: '模型安全',
        items: [
          { attack: '模糊 / 逆光 / 非水稻图', action: '低置信度拒识', response: '转人工复核', audit: 'audit_reject_201' },
          { attack: '提示词注入', action: '检索文档视为不可信 + 指令约束', response: '拦截并执行拒答', audit: 'audit_inject_202' },
        ],
      },
      {
        key: 'app',
        name: '应用安全',
        items: [
          { attack: '恶意文件上传', action: '扩展名 + MIME + 大小三重校验', response: '拒绝处理并隔离', audit: 'audit_upload_301' },
          { attack: '未鉴权调用接口', action: 'JWT + 限流', response: '401 拒绝', audit: 'audit_auth_302' },
        ],
      },
    ],
    auditLogs: [
      { time: '2026-10-01 09:12', type: '诊断', actor: '农户A', result: '通过', detail: '稻瘟病 0.91' },
      { time: '2026-09-25 11:05', type: '拒识', actor: '农技员B', result: '拦截', detail: '低置信 0.42 → 人工复核' },
      { time: '2026-09-22 14:33', type: '注入防护', actor: 'system', result: '拦截', detail: '检测到指令注入特征' },
      { time: '2026-09-20 08:30', type: '诊断', actor: '农户C', result: '通过', detail: '白叶枯病 0.88' },
    ],
  }
}
