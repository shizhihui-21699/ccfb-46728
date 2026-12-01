import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发模式：5173 端口，/api 代理到 FastAPI(8000)
// 生产构建输出到 dist/，由 FastAPI 直接托管（见 backend/app/main.py）
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
