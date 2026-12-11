import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// The SPA and the API share one origin in every environment (LLD 3.10.2, D3-40):
// Nginx serves the built SPA and proxies /api. The dev server reproduces this with a
// proxy, so the browser never makes a cross-origin call and no CORS is needed.
export default defineConfig(({ mode }) => {
  // Server-side only (no VITE_ prefix): never exposed to the browser bundle.
  const env = loadEnv(mode, process.cwd(), 'G1CRM_')
  const apiTarget = env.G1CRM_DEV_API_PROXY_TARGET ?? 'http://127.0.0.1:8000'

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
      },
    },
    preview: { host: '127.0.0.1', port: 4173, strictPort: true },
    build: { sourcemap: false, target: 'es2023' },
  }
})
