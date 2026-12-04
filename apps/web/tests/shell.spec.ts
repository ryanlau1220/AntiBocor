import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { API } from './env'
const routes = ['/', '/studio', '/network', '/compile', '/forensics', '/recovery']
async function compiled(request: APIRequestContext) {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const compilation = await (await request.post(`${API}/compile`, { data: {} })).json()
  return compilation.id as string
}
async function compilationId(request: APIRequestContext) {
  const scenario = await (await request.get(`${API}/scenario`)).json()
  return (scenario.compilation?.id ?? null) as string | null
}
async function open(page: Page, path: string) {
  await page.goto(path)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
}
test('the skip link and stage navigation move keyboard focus to the page', async ({ page, request }) => {
  await compiled(request)
  await open(page, '/')
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to content' })
  await expect(skip).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#main')).toBeFocused()
  const nav = page.getByRole('navigation', { name: 'Workflow' })
  const links = nav.getByRole('link')
  await expect(links).toHaveCount(6)
  for (const [index, name] of [/^Control room$/, /^Network$/, /^1\s*Author/, /^2\s*Compile/, /^3\s*Detect/, /^4\s*Recover/].entries()) await expect(links.nth(index)).toHaveAccessibleName(name)
  await expect(links.nth(0)).toHaveAttribute('aria-current', 'page')
  await nav.getByRole('link', { name: /Compile/ }).click()
  await expect(page).toHaveURL(/\/compile$/)
  await expect(links.nth(3)).toHaveAttribute('aria-current', 'page')
  await expect(links.nth(0)).not.toHaveAttribute('aria-current', 'page')
  await expect(page.locator('#main')).toBeFocused()
})
test('the interface language switches to Bahasa Melayu and persists', async ({ page }) => {
  await open(page, '/')
  // The navigation's own label is translated too, so find it by position.
  const nav = page.locator('header nav')
  await page.getByRole('group', { name: 'Interface language' }).getByRole('button', { name: 'BM', exact: true }).click()
  for (const label of ['Bilik kawalan', 'Rangkaian', 'Gubal', 'Susun', 'Kesan', 'Pulih']) await expect(nav.getByRole('link', { name: new RegExp(label) })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'ms')
  await expect(page.getByRole('button', { name: 'BM', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await expect(page.getByRole('navigation', { name: 'Aliran kerja' }).getByRole('link', { name: 'Bilik kawalan' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'ms')
  await page.getByRole('button', { name: 'EN', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Workflow' }).getByRole('link', { name: 'Control room' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
})
test('reset asks for confirmation and cancelling changes nothing', async ({ page, request }) => {
  const before = await compiled(request)
  await open(page, '/')
  const trigger = page.getByRole('button', { name: 'Reset scenario' })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Reset the synthetic scenario?' })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
  expect(await compilationId(request)).toBe(before)
  await trigger.click()
  await dialog.getByRole('button', { name: 'Reset scenario' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByText('Synthetic scenario reset')).toBeVisible()
  await expect.poll(() => compilationId(request)).not.toBe(before)
})
test('every route fits a 390 px viewport and Studio collapses to tabs', async ({ page, request }) => {
  await compiled(request)
  await page.setViewportSize({ width: 390, height: 844 })
  for (const path of routes) {
    await open(page, path)
    const { scrollWidth, innerWidth } = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }))
    expect(scrollWidth, path).toBeLessThanOrEqual(innerWidth)
  }
  await open(page, '/studio')
  const tabs = page.getByRole('tablist', { name: 'Studio' })
  await expect(tabs.getByRole('tab', { name: 'Curriculum' })).toHaveAttribute('aria-selected', 'true')
  await tabs.getByRole('tab', { name: 'Authoring desk' }).click()
  await expect(page.getByRole('region', { name: 'Authoring desk' })).toBeVisible()
})
test('reduced motion removes the entrance animation', async ({ page, request }) => {
  await compiled(request)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await open(page, '/')
  const duration = await page.locator('.rise').first().evaluate((element) => parseFloat(getComputedStyle(element).animationDuration))
  expect(duration).toBeLessThanOrEqual(0.00001)
})
