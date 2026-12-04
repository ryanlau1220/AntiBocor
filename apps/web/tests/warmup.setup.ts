import { expect, test as setup } from '@playwright/test'
setup('load every page once', async ({ page }) => {
  setup.setTimeout(240_000)
  // A cold Vite dev server compiles each route on its first visit, so the suite starts only after every page has loaded once.
  for (const path of ['/', '/compile', '/forensics', '/recovery', '/studio']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible({ timeout: 120_000 })
  }
})
