// Drives a running preview through the product's populated states, then captures them.
// Usage: pnpm capture:states --base http://127.0.0.1:15400 --out <dir>
// It resets the active scenario, so point it only at a disposable stack. Every state is made through the UI or public API.
import { execFileSync } from 'node:child_process'
import { mkdir } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from '@playwright/test'

const { values } = parseArgs({ options: { base: { type: 'string' }, out: { type: 'string' } } })
if (!values.base || !values.out) {
  console.error('Usage: node scripts/capture-states.mjs --base <url> --out <dir>')
  process.exit(2)
}
const base = values.base.replace(/\/$/, '')
const out = resolve(values.out)
const api = (path, body) => fetch(`${base}/api${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) }).then((r) => r.json())
const matrix = (dir, args = []) => execFileSync('node', ['scripts/screenshots.mjs', '--base', base, '--out', join(out, dir), ...args], { stdio: 'inherit' })

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const shot = async (name) => { await page.waitForLoadState('networkidle'); await page.screenshot({ path: join(out, `${name}-1440x900.png`), fullPage: true }) }
await mkdir(out, { recursive: true })

await api('/scenarios/quick/activate')
await api('/reset')
matrix('uncompiled', ['--routes', 'control-room,compile,forensics,recovery', '--viewports', '1440x900'])

await api('/compile', { mode: 'isolated' })
await page.goto(`${base}/`)
await page.getByRole('button', { name: /^Batch Perak/ }).click()
await page.getByRole('button', { name: /Simulate a leak at/ }).click()
await page.getByText(/eligible reserves|No primary paper/).first().waitFor()
await shot('atlas-what-if')

await page.goto(`${base}/forensics`)
await page.getByRole('button', { name: 'Use sample leaked photo' }).click()
await page.getByRole('button', { name: 'Analyse evidence' }).click()
await page.getByRole('region', { name: 'Matched original paper' }).waitFor({ timeout: 120000 })
await shot('breach-forensics')
await page.getByRole('button', { name: /Everything in this storage site/ }).click()
await page.waitForURL(/recovery/)
await page.getByRole('button', { name: 'Check eligible reserves' }).waitFor()
await shot('breach-recovery')

await page.getByRole('button', { name: 'Check eligible reserves' }).click()
await page.getByRole('radio').first().check()
await page.getByRole('heading', { name: 'Before and after' }).waitFor()
for (const box of await page.getByRole('checkbox').all()) await box.check()
await page.getByRole('button', { name: 'Activate reserve' }).click()
await page.getByText('Sealed reserve activated.').waitFor()
matrix('recovered')

await api('/reset')
await page.goto(`${base}/compile`)
await page.getByLabel('New scenario').selectOption('booklet')
for (let n = 0; n < 60; n += 1) {
  const scenario = await fetch(`${base}/api/scenario`).then((r) => r.json())
  if (scenario.scenario.preset === 'booklet') break
  await page.waitForTimeout(500)
}
await page.reload()
await page.getByRole('button', { name: 'Compile papers', exact: true }).click()
await page.getByRole('table', { name: 'Papers in this compilation' }).waitFor({ timeout: 120000 })
await shot('booklet-compile')
matrix('booklet', ['--routes', 'compile,studio,control-room', '--viewports', '1280x720,390x844'])
await api('/scenarios/quick/activate')
await api('/reset')
await browser.close()
