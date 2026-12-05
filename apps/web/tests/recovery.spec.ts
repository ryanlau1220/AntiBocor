import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { API } from './env'

test('compile, trace a cropped photo to its vault, confirm and activate a sealed reserve', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/')
  await expect(page.getByRole('heading', { name: "Control room" })).toBeVisible()
  await page.getByRole('button', { name: 'Compile isolated variants' }).click()
  await expect(page.getByText(/reaches at most 1,640 of 3,560/)).toBeVisible({ timeout: 30000 })

  await page.getByRole('link', { name: /Compile/ }).first().click()
  await expect(page.getByRole('table', { name: 'Papers in this compilation' }).getByRole('row')).toHaveCount(6)
  const paper = await request.get(`${API}/scenario`).then((r) => r.json()).then((s) => s.compilation.forms[0].id)
  const pdf = await request.get(`${API}/forms/${paper}/paper`)
  expect((await pdf.body()).subarray(0, 5).toString()).toBe('%PDF-')

  await page.getByRole('link', { name: /Detect/ }).click()
  await page.getByRole('button', { name: 'Use sample leaked photo' }).click()
  await page.getByRole('button', { name: 'Analyse evidence' }).click()
  await expect(page.getByText('Save forensic report')).toBeVisible({ timeout: 90000 })
  await expect(page.getByText(/Lead: question/)).toBeVisible({ timeout: 20000 })
  await expect(page.getByText('Submitted before the sitting')).toBeVisible()
  const site = page.getByRole('button', { name: /Everything in this storage site/ })
  await expect(site).toContainText('1,640')
  await site.click()

  await expect(page).toHaveURL(/recovery/)
  await expect(page.getByText('Selangor vault 02').first()).toBeVisible()
  await expect(page.getByText('If every centre shared one paper')).toBeVisible()
  await page.getByRole('button', { name: 'Check eligible reserves' }).click()
  await page.getByRole('radio').first().check()
  await expect(page.getByRole('heading', { name: 'Before and after' })).toBeVisible()
  const preview = await request.get(`${API}/scenario`).then((r) => r.json())
  expect(preview.deployments.every((d: { active_form_id: string; original_form_id: string }) => d.active_form_id === d.original_form_id)).toBeTruthy()
  for (const name of ['The reserve copies are physically available in the required quantity', 'The reserve was stored and protected separately from the exposed site', 'Papers can be delivered to the affected centres in time for their sitting']) {
    await page.getByRole('checkbox', { name }).check()
  }
  await page.getByRole('button', { name: 'Activate reserve' }).click()
  await expect(page.getByText('Sealed reserve activated.')).toBeVisible({ timeout: 20000 })
  const reserve = page.getByRole('link', { name: 'New paper' })
  const href = await reserve.getAttribute('href')
  expect(href).toMatch(/reserve-\d\/paper$/)
  expect((await request.get(`${API.replace(/\/api$/, '')}${href}`)).ok()).toBeTruthy()
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Download incident report' }).click()])
  expect(await readFile(await download.path(), 'utf8')).toContain('Assumptions and uncertainty')
})
