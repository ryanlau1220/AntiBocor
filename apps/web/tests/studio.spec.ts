import { expect, test, type APIRequestContext } from '@playwright/test'
import { API, OLLAMA_PORT } from './env'

async function chatCalls(request: APIRequestContext): Promise<number> {
  const calls = await (await request.get(`http://127.0.0.1:${OLLAMA_PORT}/__calls`)).json()
  return calls.chat
}

test('draft a family, edit and re-check it, then approve it with exactly one model call', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const before = await chatCalls(request)
  await page.goto('/studio')
  await page.getByRole('button', { name: /Variation/ }).click()
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  const editor = page.getByRole('region', { name: 'Examiner review' })
  const surface = page.getByRole('region', { name: 'Agent review surface' })
  await expect(editor.getByText('passes checks')).toBeVisible({ timeout: 60000 })
  await expect(surface.getByText('Bahasa Melayu', { exact: true })).toBeVisible()
  await expect(surface.getByText('English', { exact: true })).toBeVisible()

  await editor.getByLabel('p max').fill('11')
  await editor.getByRole('button', { name: 'Resample' }).click()
  await expect(editor.getByText('80 of 80 valid · 8 answers')).toBeVisible()
  await expect(editor.getByText(/^Answer RM \d+$/)).toHaveCount(3)
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  const decision = page.getByRole('region', { name: 'Decision' })
  await expect(decision.getByText('Version 2 passes every check')).toBeVisible({ timeout: 15000 })
  // Only the review run can deliver version 2's surface; the authoring run composed version 1.
  await expect(surface.getByText('Version 2 · passes every check')).toBeVisible()
  await expect(surface.getByText('p from 2 to 11')).toBeVisible()

  await editor.getByLabel('k max').fill('2')
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  await expect(editor.getByText('failed checks')).toBeVisible()
  await expect(editor.getByText(/Only 10 parameter combinations exist/)).toBeVisible()
  await expect(editor.getByRole('button', { name: 'Approve family' })).toBeDisabled()
  await expect(surface.getByText('Version 3 · fails a check')).toBeVisible()

  await editor.getByLabel('k max').fill('9')
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  await expect(editor.getByText('passes checks')).toBeVisible()
  await editor.getByRole('button', { name: 'Approve family' }).click()
  await expect(page.getByText(/approved for compilation/)).toBeVisible()
  await expect(page.getByText(/^ai\.variation\.\d{3} v1$/)).toBeVisible()
  expect(await chatCalls(request) - before).toBe(1)
})
