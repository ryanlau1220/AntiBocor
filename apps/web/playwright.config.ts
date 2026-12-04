import { defineConfig } from '@playwright/test'
import { API_PORT, OLLAMA_PORT, WEB_PORT } from './tests/env'

// Ports are configurable so several checkouts can run the suite at once.
export default defineConfig({
  testDir: './tests',
  workers: 1,
  // The suite runs real OCR, CP-SAT and PDF rendering on a CPU it shares with model inference and other checkouts.
  timeout: 180_000,
  expect: { timeout: 15_000 },
  projects: [{ name: 'warmup', testMatch: /warmup\.setup\.ts/ }, { name: 'e2e', dependencies: ['warmup'] }],
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, browserName: 'chromium' },
  webServer: [
    {
      command: `node tests/fake-ollama.mjs ${OLLAMA_PORT}`,
      wait: { stdout: /fake ollama listening/ },
      reuseExistingServer: false,
      timeout: 10000,
    },
    {
      command: `rm -rf /tmp/antibocor-e2e-${API_PORT}-artifacts && export POSTGRES_DB=antibocor_e2e_${API_PORT} ARTIFACT_DIR=/tmp/antibocor-e2e-${API_PORT}-artifacts && (cd ../api && .venv/bin/python -m antibocor.bootstrap --recreate) && OLLAMA_URL=http://127.0.0.1:${OLLAMA_PORT} ../api/.venv/bin/uvicorn antibocor.api.main:app --app-dir ../api --host 127.0.0.1 --port ${API_PORT}`,
      wait: { stderr: /Uvicorn running on/ },
      reuseExistingServer: false,
      timeout: 30000,
    },
    {
      command: `VITE_CACHE_DIR=/tmp/antibocor-vite-playwright-${WEB_PORT} API_PROXY_TARGET=http://127.0.0.1:${API_PORT} pnpm exec vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      wait: { stdout: /Local:/ },
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
})
