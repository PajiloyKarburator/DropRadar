import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Сборка кладётся в frontend/dist, её раздаёт FastAPI. В режиме разработки /api проксируется на :8000.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { chunkSizeWarningLimit: 2000 },
})
