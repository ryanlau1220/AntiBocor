import { expect, test } from '@playwright/test'
import { API } from './env'

const DAY = 24 * 60 * 60 * 1000
/** A `datetime-local` value in Malaysia time (UTC+8). */
const myt = (ms: number) => new Date(ms + 8 * 60 * 60 * 1000).toISOString().slice(0, 16)

test('long lead times recommend a reschedule, which assigns a fresh paper at a later sitting', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const { blueprint } = await (await request.get(`${API}/scenario`)).json()
  const { version: _, ...content } = blueprint
  const start = Date.now() + 10 * DAY
  const sitting = { ...content.sitting, starts_at: `${myt(start)}:00+08:00`, ends_at: `${myt(start + 2.5 * 60 * 60 * 1000)}:00+08:00` }
  expect((await request.post(`${API}/scenarios/quick/blueprint`, { data: { ...content, sitting } })).ok()).toBeTruthy()
  const compilation = await (await request.post(`${API}/compile`, { data: {} })).json()
  const question = compilation.forms.find((entry: { batch_id: string }) => entry.batch_id === 'batch-sgr').instances[0]
  const incident = await (await request.post(`${API}/evidence`, { multipart: { file: { name: 'evidence.txt', mimeType: 'text/plain', buffer: Buffer.from(question.stem.en) } } })).json()
  expect((await request.post(`${API}/incidents/${incident.id}/confirm`, { data: { scope: 'family', target_id: question.family_id } })).ok()).toBeTruthy()

  await page.goto(`/recovery?incident=${incident.id}`)
  await page.getByLabel('Reserve delivery lead time (hours)').fill('700')
  await page.getByLabel('Printing and delivery lead time (hours)').fill('700')
  await page.getByRole('button', { name: 'Compare options' }).click()
  await expect(page.getByRole('columnheader', { name: /Reschedule/ })).toContainText('Recommended')
  await expect(page.getByRole('table', { name: 'Recovery options' }).getByText('User-entered').first()).toBeVisible()

  const later = Date.now() + 30 * DAY
  await page.getByLabel('New sitting paper code').fill('MATH-LATER')
  await page.getByLabel('New sitting start (Malaysia time)').fill(myt(later))
  await page.getByLabel('New sitting end (Malaysia time)').fill(myt(later + 2.5 * 60 * 60 * 1000))
  await page.getByRole('button', { name: 'Preview rescheduled paper' }).click()
  await expect(page.getByRole('heading', { name: 'Before and after' })).toBeVisible({ timeout: 30000 })
  await page.getByLabel('Replacement papers can be printed in time').check()
  await page.getByLabel('Papers can be delivered to the affected centres in time for their sitting').check()
  await page.getByRole('button', { name: 'Apply reschedule' }).click()
  await expect(page.getByText('Sitting rescheduled; replacement paper assigned.')).toBeVisible()
  const scenario = await (await request.get(`${API}/scenario`)).json()
  const deployed = scenario.active.forms.find((entry: { batch_id: string }) => entry.batch_id === 'batch-sgr')
  expect(scenario.active_sittings[deployed.id].paper_code).toBe('MATH-LATER')
})
