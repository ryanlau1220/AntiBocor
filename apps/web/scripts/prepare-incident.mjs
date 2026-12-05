// Generates src/lib/incident-prepared.json: one real Ollama review per specialist for the quick reference incident.
// Usage: OLLAMA_MODEL=qwen3:8b OLLAMA_URL=http://127.0.0.1:11434 pnpm prepare:incident
// It starts an isolated database, API and production build, drives the product as a user would, and reads each specialist's
// input from the page. Nothing is written unless Ollama answered and every review passed validation.
import { spawn } from 'node:child_process'
import { mkdtemp, rm, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { chromium } from '@playwright/test'

const model = process.env.OLLAMA_MODEL ?? 'qwen3:8b'
const ollama = (process.env.OLLAMA_URL ?? 'http://127.0.0.1:11434').replace(/\/$/, '')
const apiPort = process.env.PREPARE_API_PORT ?? '18100'
const webPort = process.env.PREPARE_WEB_PORT ?? '15300'
const output = fileURLToPath(new URL('../src/lib/incident-prepared.json', import.meta.url))
const roleOrder = ['audit', 'forensics', 'impact', 'recovery']

const tags = await fetch(`${ollama}/api/tags`).then((r) => r.json()).catch(() => null)
const digest = tags?.models.find((m) => m.name === model)?.digest
if (!digest) { console.error(`Ollama model ${model} is not available at ${ollama}.`); process.exit(1) }

const children = []
const run = (command, env = {}) => spawn('bash', ['-c', command], { stdio: ['ignore', 'pipe', 'pipe'], env: { ...process.env, ...env }, detached: true })
const ready = (child, pattern) => new Promise((resolve, reject) => {
  const watch = (chunk) => { if (pattern.test(chunk.toString())) resolve() }
  child.stdout.on('data', watch); child.stderr.on('data', watch)
  child.on('exit', (code) => reject(new Error(`exited with ${code} before ready`)))
})
const stop = () => children.forEach((c) => { try { process.kill(-c.pid) } catch { /* already stopped */ } })
process.on('exit', stop)

let browser
// Keep the build below the app so the SSR bundle can resolve its node_modules.
const buildDir = await mkdtemp(join(fileURLToPath(new URL('..', import.meta.url)), '.prepare-build-'))
try {
  const env = { POSTGRES_DB: `antibocor_e2e_${apiPort}`, ARTIFACT_DIR: `/tmp/antibocor-e2e-${apiPort}-artifacts` }
  const api = run(`rm -rf "$ARTIFACT_DIR" && (cd ../api && .venv/bin/python -m antibocor.bootstrap --recreate) && ../api/.venv/bin/uvicorn antibocor.api.main:app --app-dir ../api --host 127.0.0.1 --port ${apiPort}`, env)
  children.push(api); await ready(api, /Uvicorn running on/)
  const web = run(`pnpm exec vite build --outDir "$PREPARE_BUILD_DIR" && API_PROXY_TARGET=http://127.0.0.1:${apiPort} pnpm exec vite preview --outDir "$PREPARE_BUILD_DIR" --host 127.0.0.1 --port ${webPort} --strictPort`, { PREPARE_BUILD_DIR: buildDir, VITE_LOCAL_AI_HOST: '' })
  children.push(web); await ready(web, /Local:/)

  browser = await chromium.launch()
  const page = await browser.newPage()
  const inputs = new Map()
  const collect = async () => {
    for (const role of await page.evaluate(() => window.incidentAgents.roles.filter((r) => r.facts.length).map((r) => window.incidentAgents.reviewInput(r)))) {
      const known = inputs.get(role.role)
      if (known && JSON.stringify(known) !== JSON.stringify(role)) throw new Error(`The ${role.role} input changed between stages.`)
      inputs.set(role.role, role)
    }
  }
  await page.goto(`http://127.0.0.1:${webPort}/command`)
  await page.getByRole('button', { name: 'Start incident simulation' }).click({ timeout: 60000 })
  const confirm = page.getByRole('button', { name: /Confirm scope & find reserve/ })
  await confirm.waitFor({ timeout: 120000 })
  await collect()
  await confirm.click()
  await page.getByText('Reserve eligibility').waitFor({ timeout: 60000 })
  await collect()
  const missing = roleOrder.filter((id) => !inputs.has(id))
  if (missing.length) throw new Error(`No input was produced for ${missing.join(', ')}.`)

  const entries = []
  for (const id of roleOrder) {
    const input = inputs.get(id)
    const response = await fetch(`${ollama}/api/chat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, stream: false, think: false, messages: [{ role: 'user', content: JSON.stringify(input) }],
        format: await page.evaluate((i) => window.incidentAgents.reviewSchema({ id: i.role, facts: i.facts, allowed: i.allowed_actions }), input),
        options: { temperature: 0, seed: 42 } }),
    })
    if (!response.ok) throw new Error(`Ollama answered ${response.status} for ${id}.`)
    const review = JSON.parse((await response.json()).message.content)
    const valid = await page.evaluate(([i, r]) => window.incidentAgents.validateReview({ id: i.role, facts: i.facts, allowed: i.allowed_actions }, r), [input, review])
    if (!valid) throw new Error(`The ${id} review was rejected by validation: ${JSON.stringify(review)}`)
    const inputHash = await page.evaluate((i) => window.incidentAgents.hashInput(i), input)
    entries.push({ role: id, model, digest, contract: input.version, inputHash, createdAt: new Date().toISOString(), input, review: { focus: review.focus, supporting: review.supporting, action: review.action } })
    console.log(`${id}: ${review.action} (focus ${review.focus})`)
  }
  await writeFile(output, JSON.stringify(entries, null, 2) + '\n')
  console.log(`Wrote ${entries.length} entries from ${model} ${digest.slice(0, 12)}`)
} catch (error) {
  console.error(error instanceof Error ? error.message : error)
  process.exitCode = 1
} finally {
  await browser?.close()
  stop()
  await rm(buildDir, { recursive: true, force: true })
}
