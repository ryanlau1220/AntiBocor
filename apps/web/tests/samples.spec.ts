import { expect, test, type Page } from '@playwright/test'
import { API } from './env'
async function recover(page: Page, request: Parameters<Parameters<typeof test>[2]>[0]['request'], sample: string, lead: string) {
  await page.goto('/forensics')
  await page.getByRole('button', { name: sample }).click()
  await page.getByRole('button', { name: 'Analyse evidence' }).click()
  await expect(page.getByText(lead)).toBeVisible({ timeout: 90_000 })
  await page.getByRole('button', { name: /Everything in this storage site/ }).click()
  await expect(page).toHaveURL(/recovery/)
  await page.getByRole('button', { name: 'Check eligible reserves' }).click()
  await page.getByRole('radio').first().check()
  for (const name of ['The reserve copies are physically available in the required quantity', 'The reserve was stored and protected separately from the exposed site', 'Papers can be delivered to the affected centres in time for their sitting']) {
    await page.getByRole('checkbox', { name }).check()
  }
  await page.getByRole('button', { name: 'Activate reserve' }).click()
  await expect(page.getByText('Sealed reserve activated.')).toBeVisible({ timeout: 20_000 })
  void request
}
test('sample icons fill the curriculum import and the network CSV', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/studio')
  await page.getByRole('button', { name: 'Use sample curriculum' }).click()
  await page.getByRole('button', { name: 'Import text or PDF' }).click()
  await expect(page.getByText(/Imported synthetic-curriculum\.txt/)).toBeVisible()
  await page.goto('/network')
  await page.getByRole('button', { name: 'Use sample network CSV' }).click()
  await expect(page.getByText('All rows clean')).toBeVisible()
})
test('sample leaked photo traces to question 2 on the Selangor paper and recovers', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  expect((await request.post(`${API}/compile`, { data: {} })).ok()).toBeTruthy()
  await page.goto('/network')
  await expect(page.getByRole('button', { name: 'Use sample network CSV' })).toBeDisabled()
  await recover(page, request, 'Use sample leaked photo', 'Lead: question 2 on the Selangor paper')
})
test('sample leaked message traces to question 3 on the Sabah paper', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  expect((await request.post(`${API}/compile`, { data: {} })).ok()).toBeTruthy()
  await recover(page, request, 'Use sample leaked message', 'Lead: question 3 on the Sabah paper')
})
