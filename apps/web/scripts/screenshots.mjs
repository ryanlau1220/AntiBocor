// Route audit: full-page screenshots plus console, network, overflow and quick accessibility checks.
// Usage: pnpm audit:routes --base http://127.0.0.1:4317 --out <dir>. It only navigates; it never clicks.
import { mkdir, writeFile } from 'node:fs/promises'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { chromium } from '@playwright/test'

const { values } = parseArgs({ options: { base: { type: 'string' }, out: { type: 'string' }, routes: { type: 'string' }, viewports: { type: 'string' } } })
if (!values.base || !values.out) {
  console.error('Usage: node scripts/screenshots.mjs --base <url> --out <dir> [--routes control-room,compile] [--viewports 1440x900,390x844]')
  process.exit(2)
}
const base = values.base.replace(/\/$/, '')
const out = resolve(values.out)

const allRoutes = [
  { name: 'control-room', path: '/' },
  { name: 'network', path: '/network' },
  { name: 'studio', path: '/studio' },
  { name: 'compile', path: '/compile' },
  { name: 'forensics', path: '/forensics' },
  { name: 'recovery', path: '/recovery' },
]
const allViewports = [
  { width: 1440, height: 900 },
  { width: 1280, height: 720 },
  { width: 1920, height: 1080 },
  { width: 390, height: 844, mobile: true },
]

const routes = values.routes ? allRoutes.filter((route) => values.routes.split(',').includes(route.name)) : allRoutes
const viewports = values.viewports ? allViewports.filter(({ width, height }) => values.viewports.split(',').includes(`${width}x${height}`)) : allViewports

// Measured against the requested width: a mobile browser widens innerWidth to fit content that overflows.
function overflow(width) {
  const scrolls = (el) => ['auto', 'scroll'].includes(getComputedStyle(el).overflowX)
  const insideScroller = (el) => {
    for (let node = el.parentElement; node && node !== document.body; node = node.parentElement) if (scrolls(node)) return true
    return false
  }
  const offenders = []
  let count = 0
  for (const el of document.querySelectorAll('body *')) {
    const right = el.getBoundingClientRect().right
    if (right <= width + 1 || insideScroller(el)) continue
    count += 1
    // Report the outermost offender; its descendants overflow because it does.
    if (offenders.length < 10 && !offenders.some((o) => o.el.contains(el))) offenders.push({ el, right })
  }
  return {
    scrollOverflow: document.documentElement.scrollWidth - width,
    innerWidth,
    offendingCount: count,
    elements: offenders.map(({ el, right }) => ({
      tag: el.tagName.toLowerCase(),
      class: typeof el.className === 'string' ? el.className.slice(0, 160) : '',
      text: (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 80),
      right: Math.round(right),
    })),
  }
}

function a11y() {
  const rendered = (el) => el.getClientRects().length > 0
  const describe = (el) => el.outerHTML.replace(/\s+/g, ' ').slice(0, 200)
  const labelledBy = (el) =>
    (el.getAttribute('aria-labelledby') || '')
      .split(/\s+/)
      .map((id) => document.getElementById(id)?.textContent?.trim())
      .filter(Boolean)
      .join(' ')
  const name = (el) =>
    (el.getAttribute('aria-label') || '').trim() ||
    labelledBy(el) ||
    (el.textContent || '').trim() ||
    (el.getAttribute('title') || '').trim() ||
    [...el.querySelectorAll('img[alt], svg title')].map((n) => n.getAttribute('alt') || n.textContent).join(' ').trim()

  const headings = [...document.querySelectorAll('h1, h2, h3, h4, h5, h6')].filter(rendered)
  const skippedHeadings = []
  let previous = 0
  for (const h of headings) {
    const level = Number(h.tagName[1])
    if (previous && level > previous + 1) skippedHeadings.push({ from: `h${previous}`, to: `h${level}`, text: h.textContent.trim().slice(0, 80) })
    previous = level
  }
  const fields = [...document.querySelectorAll('input, select, textarea')].filter(
    (el) => el.type !== 'hidden' && rendered(el) && !el.labels?.length && !el.getAttribute('aria-label') && !labelledBy(el) && !el.getAttribute('title'),
  )
  return {
    h1Count: headings.filter((h) => h.tagName === 'H1').length,
    skippedHeadings,
    unnamedButtons: [...document.querySelectorAll('button, [role="button"]')].filter((el) => rendered(el) && !name(el)).map(describe),
    unnamedLinks: [...document.querySelectorAll('a[href]')].filter((el) => rendered(el) && !name(el)).map(describe),
    unlabelledFields: fields.map(describe),
    imagesWithoutAlt: [...document.querySelectorAll('img:not([alt])')].map(describe),
  }
}

await mkdir(out, { recursive: true })
const browser = await chromium.launch()
const report = []
try {
  for (const viewport of viewports) {
    const { width, height, mobile } = viewport
    const context = await browser.newContext({
      viewport: { width, height },
      ...(mobile ? { isMobile: true, hasTouch: true, deviceScaleFactor: 2 } : {}),
    })
    for (const route of routes) {
      const page = await context.newPage()
      const consoleMessages = []
      const failedRequests = []
      page.on('console', (msg) => {
        if (msg.type() === 'error' || msg.type() === 'warning') consoleMessages.push({ type: msg.type(), text: msg.text() })
      })
      page.on('pageerror', (error) => consoleMessages.push({ type: 'pageerror', text: String(error) }))
      page.on('requestfailed', (request) => failedRequests.push({ url: request.url(), method: request.method(), failure: request.failure()?.errorText }))
      page.on('response', (response) => {
        if (response.status() >= 400) failedRequests.push({ url: response.url(), method: response.request().method(), status: response.status() })
      })

      await page.goto(base + route.path, { waitUntil: 'networkidle' })
      await page.locator('h1').first().waitFor()
      const file = `${route.name}-${width}x${height}.png`
      await page.screenshot({ path: join(out, file), fullPage: true })
      const layout = await page.evaluate(overflow, width)
      const checks = await page.evaluate(a11y)
      await page.keyboard.press('Tab')
      const firstFocus = await page.evaluate(() => (document.activeElement && document.activeElement !== document.body ? document.activeElement.outerHTML.replace(/\s+/g, ' ').slice(0, 200) : null))

      report.push({ route: route.name, path: route.path, viewport: { width, height, mobile: Boolean(mobile) }, file, console: consoleMessages, failedRequests, overflow: layout, a11y: { ...checks, firstFocus } })
      console.log(`${file}: overflow ${layout.scrollOverflow}px, ${consoleMessages.length} console, ${failedRequests.length} failed requests`)
      await page.close()
    }
    await context.close()
  }
} finally {
  await browser.close()
}
await writeFile(join(out, 'report.json'), JSON.stringify({ base, capturedAt: new Date().toISOString(), results: report }, null, 2) + '\n')
