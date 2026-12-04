import { expect, test } from '@playwright/test'
import { API } from './env'

test('a resit requires its own sitting and later evidence does not inherit the original window', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const compilation = await (await request.post(`${API}/compile`, { data: {} })).json()
  const form = compilation.forms.find((entry: { batch_id: string }) => entry.batch_id === 'batch-sbh')
  const question = form.instances[0]
  const incident = await (await request.post(`${API}/evidence`, { multipart: { file: { name: 'evidence.txt', mimeType: 'text/plain', buffer: Buffer.from(question.stem.en) } } })).json()
  const confirmation = await request.post(`${API}/incidents/${incident.id}/confirm`, { data: { scope: 'instance', target_id: question.id, sitting_status: 'sat' } })
  expect(confirmation.ok()).toBeTruthy()
  await page.goto(`/recovery?incident=${incident.id}`)
  await page.getByLabel('Resit paper code').fill('MATH-RESIT')
  await page.getByLabel('Resit start (Malaysia time)').fill('2026-12-15T08:00')
  await page.getByLabel('Resit end (Malaysia time)').fill('2026-12-15T10:30')
  await page.getByRole('button', { name: 'Compile preview' }).click()
  await page.getByLabel(/I have verified that printing and delivery/).check()
  await page.getByRole('button', { name: 'Apply resit paper' }).click()
  await expect(page.getByText('Resit paper assigned.')).toBeVisible()
  const scenario = await (await request.get(`${API}/scenario`)).json()
  const deployed = scenario.active.forms.find((entry: { batch_id: string }) => entry.batch_id === 'batch-sbh')
  expect(scenario.active_sittings[deployed.id].paper_code).toBe('MATH-RESIT')
  const reserve = scenario.active.forms.find((entry: { is_reserve: boolean }) => entry.is_reserve)
  expect(scenario.active_sittings[reserve.id].paper_code).not.toBe('MATH-RESIT')
  await page.getByRole('link', { name: /Compile/ }).click()
  await expect(page.getByText(/MATH-RESIT.*15 Dec 2026/)).toBeVisible()
  const later = await (await request.post(`${API}/evidence`, { multipart: { file: { name: 'later.txt', mimeType: 'text/plain', buffer: Buffer.from(deployed.instances[0].stem.en) } } })).json()
  expect(later.timing.position).toBe('undetermined')
})
