import { expect, test } from '@playwright/test'
import { API } from './env'

test('create and compile the synthetic booklet without changing the quick scenario', async ({ page, request }) => {
  await page.goto('/compile')
  const before = await (await request.get(`${API}/scenario`)).json()
  await page.getByLabel('New scenario').selectOption('booklet')
  await expect.poll(async () => (await (await request.get(`${API}/scenario`)).json()).scenario.preset).toBe('booklet')
  await expect(page.getByText('20', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Compile papers', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Paper PDF' })).toHaveCount(3, { timeout: 120000 })
  const booklet = await (await request.get(`${API}/scenario`)).json()
  expect(booklet.compilation.forms.every((form: { instances: unknown[]; total_marks: number }) => form.instances.length === 20 && form.total_marks === 55)).toBe(true)
  await page.getByLabel('Scenario', { exact: true }).selectOption(before.scenario.id)
  await expect.poll(async () => (await (await request.get(`${API}/scenario`)).json()).scenario.id).toBe(before.scenario.id)
  const after = await (await request.get(`${API}/scenario`)).json()
  expect(after.state).toEqual(before.state)
  expect(after.incidents).toEqual(before.incidents)
})
