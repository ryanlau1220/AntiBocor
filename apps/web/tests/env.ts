export const API_PORT = process.env.E2E_API_PORT ?? '18000'
export const WEB_PORT = process.env.E2E_WEB_PORT ?? '15173'
export const API = `http://127.0.0.1:${API_PORT}/api`
export const OLLAMA_PORT = String(Number(API_PORT) + 1)
