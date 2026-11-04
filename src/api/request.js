import axios from 'axios'

// 后端基址：默认走 Vite 代理 /api（见 vite.config.js）。
// 可用 .env 的 VITE_API_BASE 覆盖，例如 http://localhost:8000
const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '/api',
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
