import { defineConfig } from 'vite'
import { tanstackStart } from '@tanstack/react-start/plugin/vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  cacheDir: process.env.VITE_CACHE_DIR || 'node_modules/.vite',
  resolve: { tsconfigPaths: true },
  // Pre-bundle lazily imported client libraries so a first visit never triggers a reload.
  optimizeDeps: { include: ['katex', 'cytoscape', '@ag-ui/client', '@a2ui/react', '@a2ui/web_core', '@a2ui/web_core/catalogs/basic/v1', 'zod', 'sonner'] },
  plugins: [tailwindcss(), tanstackStart(), react()],
  server: { proxy: { '/api': process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000' } },
})
