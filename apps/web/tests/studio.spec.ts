import { expect, test, type APIRequestContext } from '@playwright/test'
import { API, OLLAMA_PORT } from './env'

async function chatCalls(request: APIRequestContext): Promise<number> {
  const calls = await (await request.get(`http://127.0.0.1:${OLLAMA_PORT}/__calls`)).json()
  return calls.chat
}

test('draft a family in two stages, edit and re-check it, then approve it without further model calls', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const before = await chatCalls(request)
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  await page.getByRole('button', { name: /Variation/ }).click()
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  const editor = page.getByRole('region', { name: 'Examiner review' })
  const surface = page.getByRole('region', { name: 'Agent review surface' })
  await expect(editor.getByText('passes checks')).toBeVisible({ timeout: 60000 })
  await expect(surface.getByText('Bahasa Melayu', { exact: true })).toBeVisible()
  await expect(surface.getByText('English', { exact: true })).toBeVisible()

  await editor.getByText('Quantities and units').click()
  const quantity = editor.locator('fieldset').filter({ has: page.getByText('p given') })
  await quantity.getByLabel('English').fill('number of printed sheets')
  await expect(page.getByRole('region', { name: 'Decision' }).getByRole('button', { name: 'Approve family' })).toBeDisabled()
  const livePreview = page.waitForRequest((request) => request.url().includes('/preview') && request.method() === 'POST' && request.postDataJSON().quantities?.some((q: { name: string; label_en: string }) => q.name === 'p' && q.label_en === 'number of printed sheets'))
  await livePreview
  await editor.getByLabel('p max').fill('15')
  await editor.getByRole('button', { name: 'Resample' }).click()
  await expect(editor.getByText('48 of 48 valid 8 answers')).toBeVisible()
  await expect(editor.getByText(/^Answer RM \d+$/)).toHaveCount(3)
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  const decision = page.getByRole('region', { name: 'Decision' })
  await expect(decision.getByText('Version 2 passes every check')).toBeVisible({ timeout: 15000 })
  // Only the review run can deliver version 2's surface; the authoring run composed version 1.
  await expect(surface.getByText('Version 2 · passes every check')).toBeVisible()
  await expect(surface.getByText('p from 10 to 15')).toBeVisible()
  await editor.getByText('Quantities and units').click()
  await expect(editor.locator('fieldset').filter({ has: page.getByText('p given') }).getByLabel('English')).toHaveValue('number of printed sheets')

  await editor.getByLabel('k max').fill('2')
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  await expect(editor.getByText('failed checks')).toBeVisible()
  await expect(editor.getByText(/Only 6 parameter combinations exist/)).toBeVisible()
  await expect(editor.getByRole('button', { name: 'Approve family' })).toBeDisabled()
  await expect(surface.getByText('Version 3 · fails a check')).toBeVisible()

  await editor.getByLabel('k max').fill('9')
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  await expect(editor.getByText('passes checks')).toBeVisible()
  await editor.getByRole('button', { name: 'Approve family' }).click()
  await expect(page.getByText(/approved for compilation/)).toBeVisible()
  await expect(page.getByText('approved', { exact: true }).first()).toBeVisible()
  expect(await chatCalls(request) - before).toBe(2)
})

test('edits and saves multiple-choice distractors and their rationales', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  await page.getByRole('button', { name: /Variation/ }).click()
  await page.getByRole('combobox', { name: 'Question format' }).click()
  await page.getByRole('option', { name: 'Multiple choice' }).click()
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  const editor = page.getByRole('region', { name: 'Examiner review' })
  await expect(editor.getByText('passes checks')).toBeVisible({ timeout: 60000 })
  await editor.getByText('Distractors', { exact: true }).click()
  const first = editor.locator('fieldset').filter({ has: page.getByText('Distractor 1', { exact: true }) })
  await first.getByLabel('Reason (English)').fill('subtracted instead of finding the rate')
  const sent = page.waitForRequest((req) => req.url().includes('/preview') && req.method() === 'POST' && req.postDataJSON().distractors?.[0]?.rationale_en === 'subtracted instead of finding the rate')
  await sent
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  await expect(page.getByRole('region', { name: 'Decision' }).getByText('Version 2 passes every check')).toBeVisible({ timeout: 15000 })
  await editor.getByText('Distractors', { exact: true }).click()
  await expect(editor.locator('fieldset').filter({ has: page.getByText('Distractor 1', { exact: true }) }).getByLabel('Reason (English)')).toHaveValue('subtracted instead of finding the rate')
})

test('forwards the selected question format and examiner brief', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  await page.getByRole('combobox', { name: 'Question format' }).click()
  await page.getByRole('option', { name: 'Multiple choice' }).click()
  await page.getByLabel('Brief (optional)').fill('  Compare the cost of two bus routes  ')
  const sent = page.waitForRequest((request) => request.url().endsWith('/api/agents/studio/run') && request.method() === 'POST')
  await page.route('**/api/agents/studio/run', (route) => route.abort())
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  const payload = (await sent).postDataJSON()
  expect(payload.forwardedProps).toMatchObject({ format: 'multiple_choice', brief: 'Compare the cost of two bus routes' })
})

test('cancels a pending authoring request and returns to idle', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  let release!: () => void
  const held = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/agents/studio/run', async (route) => {
    await held
    await route.abort().catch(() => {})
  })
  try {
    await page.goto('/studio')
    await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
    const sent = page.waitForRequest((req) => req.url().endsWith('/api/agents/studio/run') && req.method() === 'POST')
    await page.getByRole('button', { name: 'Draft a new family' }).click()
    await sent
    await expect(page.getByRole('button', { name: 'Drafting…', exact: true })).toBeDisabled()
    await page.getByRole('button', { name: 'Cancel drafting' }).click()
    await expect(page.getByRole('alert').filter({ hasText: 'Run cancelled.' })).toBeVisible({ timeout: 10000 })
    await expect(page.getByRole('button', { name: 'Draft a new family' })).toBeEnabled()
    await expect(page.getByRole('button', { name: 'Cancel drafting' })).toHaveCount(0)
  } finally {
    release()
  }
})
