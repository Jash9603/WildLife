import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server proxies API + image files to the FastAPI backend, so the browser sees one origin.
export default defineConfig(({ mode }) => {
  const backend = loadEnv(mode, process.cwd(), '').VITE_BACKEND_URL || 'http://127.0.0.1:8000'
  return {
    plugins: [react()],
    server: { port: 5173, proxy: { '/api': backend, '/files': backend } },
  }
})
