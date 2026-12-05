// A deterministic stand-in for the Ollama endpoints the API uses, so browser tests never load a model.
// The chat endpoint answers with one valid numeric variation proposal citing the first source its prompt lists.
// Usage: node tests/fake-ollama.mjs <port>. GET /__calls returns how often each endpoint was called.
import { createHash } from 'node:crypto'
import { createServer } from 'node:http'

const port = Number(process.argv[2])

// The variation proposal GOOD from apps/api/tests/test_studio.py, without its source citation.
const PROPOSAL = {
  answer: { name: 'k', min: 2, max: 9, step: 1, unit: 'RM', label_ms: 'pemalar ubahan k', label_en: 'constant of variation k' },
  givens: [{ name: 'p', min: 2, max: 20, step: 1, unit: null, label_ms: 'bilangan helaian', label_en: 'number of sheets' }],
  computed: [{ name: 'r', expression: 'k*p', unit: 'RM', label_ms: 'kos', label_en: 'cost', shown: true }],
  relation: 'r = k*p',
  show_relation: false,
  context_ms: 'Kos mencetak berubah secara langsung dengan bilangan helaian. {p} helai berharga RM{r}.',
  context_en: 'The cost of printing varies directly as the number of sheets. {p} sheets cost RM{r}.',
  steps: [{ expression: 'r/p', marks: 3, label_ms: 'kos dibahagi bilangan helaian', label_en: 'cost divided by the number of sheets' }],
}

const calls = { chat: 0, embed: 0, show: 0, tags: 0, generate: 0 }
/** The proposal citing the first chunk listed under 'Sources:' in the user prompt, as '[<chunk id>] <text>'. */
function proposal(messages, responseFormat) {
  const content = messages.find((message) => message.role === 'user')?.content ?? ''
  const text = Array.isArray(content) ? content.map((part) => part.text ?? '').join('') : content
  const schema = JSON.stringify(responseFormat)
  if (schema.includes('"item_ms"') && schema.includes('"pattern"')) {
    const allowed = responseFormat?.json_schema?.schema?.properties?.pattern?.enum ?? []
    return { pattern: allowed.includes('variation_price') ? 'variation_price' : allowed[0], item_ms: 'helaian', item_en: 'sheet', setting_ms: '', setting_en: '', reason: 'The requested structure is supported.' }
  }
  if (schema.includes('"context_ms"') && !schema.includes('"answer"')) {
    return { context_ms: 'Sebuah kedai menjual helaian kertas.', context_en: 'A shop sells sheets of paper.' }
  }
  const match = text.match(/\nSources:\n\[([a-z0-9-]+)\]/)
  const choice = schema.includes('"distractors"')
  return { ...PROPOSAL, source_chunk_ids: [match[1]], ...(choice ? { distractors: [
    { expression: 'r - p', why_ms: 'menolak bukannya membahagi', why_en: 'subtracted instead of dividing' },
    { expression: 'r*p', why_ms: 'mendarab bukannya membahagi', why_en: 'multiplied instead of dividing' },
    { expression: 'r + p', why_ms: 'menambah bukannya membahagi', why_en: 'added instead of dividing' },
  ] } : {}) }
}

/** Hashed bag-of-words vector with the BGE-M3 dimension, L2-normalised. */
function vector(text) {
  const values = new Array(1024).fill(0)
  for (const word of text.toLowerCase().match(/\p{L}+|\p{N}+/gu) ?? []) values[parseInt(createHash('md5').update(word).digest('hex').slice(0, 8), 16) % values.length] += 1
  const norm = Math.hypot(...values) || 1
  return values.map((value) => value / norm)
}

const routes = {
  // Ollama's OpenAI-compatible endpoint, which the Studio's Pydantic AI agent calls.
  'POST /v1/chat/completions': (body) => {
    calls.chat += 1
    return {
      id: `chatcmpl-${calls.chat}`,
      object: 'chat.completion',
      created: 0,
      model: body.model,
      choices: [{ index: 0, message: { role: 'assistant', content: JSON.stringify(proposal(body.messages, body.response_format)) }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 900, completion_tokens: 200, total_tokens: 1100 },
    }
  },
  // The warm-up request: Ollama loads the weights and generates nothing.
  'POST /api/generate': (body) => {
    calls.generate += 1
    return { model: body.model, done: true, done_reason: 'load' }
  },
  'POST /api/embed': (body) => {
    calls.embed += 1
    return { embeddings: [body.input].flat().map((text) => vector(String(text))) }
  },
  'POST /api/show': () => {
    calls.show += 1
    return { modelfile: `FROM /fake/blobs/sha256-${'0'.repeat(64)}`, details: { parameter_size: 'fake', quantization_level: 'none' } }
  },
  'GET /api/tags': () => {
    calls.tags += 1
    return { models: [] }
  },
  'GET /__calls': () => calls,
}

function send(response, status, body) {
  response.writeHead(status, { 'Content-Type': 'application/json' })
  response.end(JSON.stringify(body))
}

createServer((request, response) => {
  const chunks = []
  request.on('data', (chunk) => chunks.push(chunk))
  request.on('end', () => {
    const route = routes[`${request.method} ${request.url}`]
    if (!route) return send(response, 404, { error: 'not found' })
    try {
      send(response, 200, route(chunks.length ? JSON.parse(Buffer.concat(chunks).toString('utf8')) : {}))
    } catch {
      send(response, 400, { error: 'invalid request' })
    }
  })
}).listen(port, '127.0.0.1', () => console.log(`fake ollama listening on ${port}`))
