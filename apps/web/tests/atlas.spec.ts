import { expect, test } from '@playwright/test'
import { API } from './env'

test('the atlas selects vaults, batches and centres independently', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/')
  const vault = page.getByRole('button', { name: /Perak vault 01/ })
  const batch = page.getByRole('button', { name: 'Batch Perak', exact: true })
  const centre = page.getByRole('button', { name: /Ipoh centre/ })
  await vault.click()
  await expect(vault).toHaveAttribute('aria-pressed', 'true')
  await batch.click()
  await expect(batch).toHaveAttribute('aria-pressed', 'true')
  await expect(vault).toHaveAttribute('aria-pressed', 'false')
  await centre.click()
  await expect(centre).toHaveAttribute('aria-pressed', 'true')
  await expect(batch).toHaveAttribute('aria-pressed', 'false')
  await expect(page.getByRole('complementary', { name: 'Inspector' })).toContainText('Ipoh centre')
})
