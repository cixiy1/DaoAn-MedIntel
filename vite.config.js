import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// 开发态通过 Vite 代理把 /api 转发到本地 FastAPI（默认 :8000），
// 这样前端无需处理 CORS。后端就绪后取消下方 api 注释即可。
export default defineConfig({
  // 生产构建使用相对路径，便于由 FastAPI 从任意子路径静态托管 SPA
  base: './',
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        // 由 main.py --dev 通过 API_TARGET 注入后端实际端口，独立 `pnpm dev` 时回落 8000
        target: process.env.API_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
