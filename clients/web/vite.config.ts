import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const apiTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000'

const proxy = {
  '/api': { target: apiTarget, changeOrigin: false },
  '/health': { target: apiTarget, changeOrigin: false },
  '/docs': { target: apiTarget, changeOrigin: false },
  '/cli': { target: apiTarget, changeOrigin: false },
  '/openapi.json': { target: apiTarget, changeOrigin: false },
}

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
})
