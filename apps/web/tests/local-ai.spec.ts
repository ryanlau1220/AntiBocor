import { expect, test } from '@playwright/test'

// The web server is built with VITE_LOCAL_AI_HOST=mock: a labelled placeholder host replaces WebLLM, so no GPU or model is involved.
// These tests cover the interface and lifecycle states only, never generation quality.
const status = (page: import('@playwright/test').Page) => page.getByTestId('local-ai-status')

test('the shell reports local AI without downloading, and Studio prepares it with real progress', async ({ page }) => {
  await page.goto('/')
  await expect(status(page)).toContainText('Local AI not downloaded')
  await status(page).click()
  const panel = page.getByTestId('local-ai-panel')
  await expect(panel).toContainText('Qwen3 4B · 2.3 GB download')
  await expect(panel).toContainText('no key is needed')
  await panel.getByRole('button', { name: 'Prepare local AI' }).click()
  await expect(panel.getByRole('progressbar', { name: 'Download progress' })).toBeVisible()
  await expect(panel).toContainText('MOCK download')
  await expect(status(page)).toContainText('Local AI ready')
  // The rest of the Studio stays usable while the model is loaded or preparing.
  await expect(page.getByRole('button', { name: 'Draft a new family' })).toBeEnabled()
  await panel.getByRole('button', { name: 'Unload from memory' }).click()
  await expect(status(page)).toContainText('downloaded, unloaded')
  await panel.getByRole('button', { name: 'Remove download' }).click()
  await expect(status(page)).toContainText('Local AI not downloaded')
})

test('the status and panel switch to Malay', async ({ page }) => {
  await page.goto('/studio')
  await page.getByRole('button', { name: 'BM' }).click()
  await expect(status(page)).toContainText('AI setempat belum dimuat turun')
  await expect(page.getByRole('button', { name: 'Sediakan AI setempat' })).toBeVisible()
})

test('an unsupported browser says why and leaves the rest of the product usable', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('antibocor-mock-ai', 'unsupported'))
  await page.goto('/studio')
  const panel = page.getByTestId('local-ai-panel')
  await expect(status(page)).toContainText('Local AI unsupported')
  await expect(panel).toContainText('no WebGPU')
  await expect(panel).toContainText('without AI')
  await expect(panel.getByRole('button', { name: 'Prepare local AI' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Draft a new family' })).toBeEnabled()
  await page.getByRole('navigation', { name: 'Workflow' }).getByRole('link', { name: /Compile/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})
