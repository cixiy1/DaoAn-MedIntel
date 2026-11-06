import request, { USE_MOCK } from './request'

/**
 * 摄像头接口（MIPI CSI-2 双目模组）
 *
 * 真实接口:
 *   GET  /api/camera/status    → { available, backend, synthetic, cameras[], resolution, hint }
 *   POST /api/camera/capture   → image/jpeg（二进制），?camera=0|1
 *   POST /api/camera/diagnose  → 拍照 + 诊断一次完成（脚本 / GPIO 触发用，前端走两步以便预览）
 *
 * 树莓派上是 picamera2 或 rpicam-still 实拍；开发机没有 CSI 口时后端返回演示图，
 * status.synthetic 为 true，界面会明确提示"未检测到摄像头"，不假装是真机拍的。
 */

const MOCK_STATUS = {
  available: true,
  backend: 'mock',
  synthetic: true,
  busy: false,
  resolution: '1920x1080',
  hint: '前端 mock 模式：拍照返回本地示例图',
  cameras: [
    { index: 0, model: '演示相机 · CSI0', location: '左', available: true, native: 'synthetic' },
    { index: 1, model: '演示相机 · CSI1', location: '右', available: true, native: 'synthetic' },
  ],
}

export async function getCameraStatus() {
  if (USE_MOCK) return MOCK_STATUS
  try {
    return await request.get('/api/camera/status')
  } catch (err) {
    return {
      available: false,
      backend: 'offline',
      synthetic: false,
      busy: false,
      resolution: '',
      cameras: [],
      hint: '摄像头接口无响应：后端未启动或版本过旧',
    }
  }
}

/** 拍一张，返回可直接喂给 /api/diagnosis 的 File。 */
export async function capturePhoto(camera = 0) {
  if (USE_MOCK) {
    const blob = await fetch('/demo/demo-leaf.jpg').then((r) => r.blob())
    return new File([blob], `camera${camera}-mock.jpg`, { type: 'image/jpeg' })
  }

  const blob = await request.post('/api/camera/capture', null, {
    params: { camera },
    responseType: 'blob',
    timeout: 30000, // 摄像头启动 + 自动对焦，比普通接口慢
  })
  if (!(blob instanceof Blob) || blob.size === 0) throw new Error('拍照返回空数据')
  return new File([blob], `camera${camera}-${Date.now()}.jpg`, { type: 'image/jpeg' })
}

/** 从 axios 的 blob 错误里抠出后端 detail（503 时是中文提示）。 */
export async function cameraError(err) {
  const data = err?.response?.data
  if (data instanceof Blob) {
    try {
      const parsed = JSON.parse(await data.text())
      if (typeof parsed.detail === 'string') return parsed.detail
    } catch {
      /* 不是 JSON，走下面的兜底 */
    }
  }
  if (typeof data?.detail === 'string') return data.detail
  return err?.message || '拍照失败'
}
