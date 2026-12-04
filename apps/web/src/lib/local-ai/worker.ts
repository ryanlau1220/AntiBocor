import { WebWorkerMLCEngineHandler } from '@mlc-ai/web-llm'

// Runs inside the dedicated worker: WebLLM's documented handler for WebWorkerMLCEngine.
const handler = new WebWorkerMLCEngineHandler()
self.onmessage = (message: MessageEvent) => handler.onmessage(message)
