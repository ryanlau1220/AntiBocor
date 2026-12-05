import { expect, test } from '@playwright/test'

// The web server is built with VITE_LOCAL_AI_HOST=mock: a labelled placeholder host replaces WebLLM, so no GPU or model is involved.
// These tests cover the interface and lifecycle states only, never generation quality.
const status = (page: import('@playwright/test').Page) => page.getByTestId('local-ai-status')

test('the shell reports local AI without downloading, and Studio prepares it with real progress', async ({ page }) => {
  await page.goto('/')
  await expect(status(page)).toHaveCount(0)
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  const panel = page.getByTestId('local-ai-panel')
  await expect(panel).toContainText('Local AI not downloaded')
  await expect(panel).toContainText('2.3 GB download')
  await expect(panel).toContainText('no question text leaves the browser')
  await panel.getByRole('button', { name: 'Prepare local AI' }).click()
  await expect(panel.getByRole('progressbar', { name: 'Download progress' })).toBeVisible()
  await expect(panel).toContainText('MOCK download')
  await expect(panel).toContainText('Local AI ready')
  await expect(status(page)).toHaveCount(0)
  // The rest of the Studio stays usable while the model is loaded or preparing.
  await expect(page.getByRole('button', { name: 'Draft a new family' })).toBeEnabled()
  await panel.getByRole('button', { name: 'Unload from memory' }).click()
  await expect(panel).toContainText('downloaded, unloaded')
  await panel.getByRole('button', { name: 'Remove download' }).click()
  await expect(panel).toContainText('Local AI not downloaded')
})

test('the status and panel switch to Malay', async ({ page }) => {
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  await page.getByRole('button', { name: 'BM' }).click()
  await expect(page.getByTestId('local-ai-panel')).toContainText('AI setempat belum dimuat turun')
  await expect(page.getByRole('button', { name: 'Sediakan AI setempat' })).toBeVisible()
  await expect(page.getByRole('combobox', { name: 'Model penulisan' })).toBeVisible()
})

test('an unsupported browser says why and leaves the rest of the product usable', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('antibocor-mock-ai', 'unsupported'))
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  const panel = page.getByTestId('local-ai-panel')
  await expect(status(page)).toContainText('Local AI unsupported')
  await expect(panel).toContainText('no WebGPU')
  await expect(panel).toContainText('Existing approved families remain available')
  await expect(panel.getByRole('button', { name: 'Prepare local AI' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Draft a new family' })).toBeEnabled()
  await page.getByRole('navigation', { name: 'Workflow' }).getByRole('link', { name: /Compile/ }).click()
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})

test('the experimental browser executor submits each stage for server validation and saves a labelled mock draft', async ({ page, request }) => {
  await request.post('/api/reset')
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  const panel = page.getByTestId('local-ai-panel')
  await panel.getByRole('button', { name: 'Prepare local AI' }).click()
  await expect(panel).toContainText('Local AI ready')
  await page.getByRole('combobox', { name: 'Authoring model' }).click()
  await page.getByRole('option', { name: 'Browser model (experimental)' }).click()
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  await expect(page.getByText('Draft saved for review')).toBeVisible({ timeout: 60000 })
  await expect(page.getByText('Retrieve curriculum sources')).toBeVisible()
  await expect(page.getByText('Check the requested structure')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Validation evidence' })).toBeVisible()
  const drafts = await (await request.get('/api/drafts')).json()
  const draft = drafts.find((item: { attempts: { model: string }[] }) => item.attempts.some((attempt) => attempt.model.includes('test-fixture')))
  expect(draft).toBeTruthy()
  expect(draft.status).toBe('validated')
  expect(draft.attempts.map((attempt: { provenance: string }) => attempt.provenance)).toEqual(['client_reported', 'client_reported'])
  await page.getByRole('region', { name: 'Decision' }).getByRole('button', { name: 'Approve family' }).click()
  await expect(page.getByText(/approved for compilation/)).toBeVisible()
  // Force the isolated compiler to use the newly approved family rather than
  // assuming it chose the draft from a larger inventory.
  const compilationResponse = await request.post('/api/compile', { data: { excluded_family_ids: ['demo.linear.001', 'demo.linear.002'] } })
  expect(compilationResponse.ok()).toBeTruthy()
  const compilation = await compilationResponse.json()
  expect(compilation.forms.some((form: { instances: { family_id: string }[] }) => form.instances.some((item) => item.family_id === draft.family_id))).toBe(true)
})
