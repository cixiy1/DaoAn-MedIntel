import axios from 'axios'

// 是否使用前端内置 mock。默认 false（走真实后端）。
// 开发调试不想起后端时，可在 .env 设 VITE_USE_MOCK=true。
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

// 后端基址：默认空（相对路径），接口以 /api 开头直接打到后端。
// - 开发态（vite dev）：由 vite.config.js 的 proxy 把 /api 转发到后端（见下方注释）。
// - 生产态（FastAPI 托管 dist）：后端本身响应 /api/*，相对路径即可。
// 后端独立部署时，用 VITE_API_BASE 覆盖，例如 http://host:8000
const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '',
  timeout: 30000,
})

request.interceptors.response.use(
  (res) => res.data,
  (err) => {
    // TODO(后端对接): 统一错误处理，例如 401 跳登录、拦截提示等
    return Promise.reject(err)
  }
)

export default request
