import { expect, test } from '@playwright/test'
import { API } from './env'

test('a shared paper reaches every candidate; independent variants contain a leak, replay exactly and validate per paper', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  await page.goto('/')
  await page.getByRole('button', { name: 'Compile isolated variants' }).click()
  await expect(page.getByText(/reaches at most 1,640 of 3,560/)).toBeVisible({ timeout: 30000 })

  await page.getByRole('button', { name: 'Show shared-paper baseline' }).click()
  await expect(page.getByText(/reaches all 3,560/)).toBeVisible({ timeout: 30000 })
  await page.getByRole('button', { name: 'Compile isolated variants' }).click()
  await expect(page.getByText(/reaches at most 1,640 of 3,560/)).toBeVisible({ timeout: 30000 })
  await expect(page.getByText('One leak reaches').filter({ hasText: 'Compile isolated variants' })).toBeVisible()

  await page.getByRole('link', { name: /Compile/ }).first().click()
  await expect(page.getByText('Replay matches')).toBeVisible({ timeout: 30000 })
  await expect(page.getByRole('list', { name: 'Options' }).first()).toBeVisible()
  await expect(page.getByText('Uncalibrated', { exact: true })).toBeVisible()
  const scenario = await request.get(`${API}/scenario`).then((r) => r.json())
  expect(scenario.compilation.mode).toBe('isolated')
  await expect(page.getByRole('link', { name: 'Download distribution package' })).toHaveAttribute('href', `/api/compilations/${scenario.compilation.id}/package`)

  await page.getByRole('button', { name: 'Validation' }).first().click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText('4 of 4 questions validated')).toBeVisible({ timeout: 30000 })
  await expect(dialog.getByRole('link', { name: 'Download JSON' })).toHaveAttribute('download', /validation-report\.json$/)
  const first = scenario.compilation.forms[0].id
  const report = await request.get(`${API}/forms/${first}/validation-report`).then((r) => r.json())
  expect(report.passed).toBe(true)
})

test('a recovery replacement in use opens its own validation report', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const compiled = await request.post(`${API}/compile`, { data: {} }).then((r) => r.json())
  const leaked = compiled.forms.find((f: { batch_id: string | null }) => f.batch_id === 'batch-sgr').instances[0]
  const evidence = { file: { name: 'leak.txt', mimeType: 'text/plain', buffer: Buffer.from(leaked.stem.ms) } }
  const incident = await request.post(`${API}/evidence`, { multipart: evidence }).then((r) => r.json())
  expect((await request.post(`${API}/incidents/${incident.id}/confirm`, { data: { scope: 'family', target_id: leaked.family_id } })).ok()).toBeTruthy()
  const plan = await request.post(`${API}/incidents/${incident.id}/recompile`).then((r) => r.json())
  expect(plan.status).toBe('recompilation_available')
  expect((await request.post(`${API}/recovery-plans/${plan.id}/apply`, { data: { assumptions: { printing_feasible: true, delivery_feasible: true } } })).ok()).toBeTruthy()
  const replacement = plan.assignments[0].replacement_form_id

  await page.goto('/compile')
  await page.getByRole('button', { name: 'Selangor replacement', exact: true }).click()
  const card = page.getByRole('article', { name: 'Selangor replacement' })
  await card.getByRole('button', { name: 'Validation' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('heading', { name: 'Validation report: Selangor replacement' })).toBeVisible()
  await expect(dialog.getByText('4 of 4 questions validated')).toBeVisible({ timeout: 30000 })
  await expect(dialog.getByText('Passed', { exact: true })).toBeVisible()
  await expect(dialog.getByRole('link', { name: 'Download JSON' })).toHaveAttribute('download', `${replacement}-validation-report.json`)
})

test('the print room opens one paper, compares two side by side and offers the actual PDF', async ({ page, request }) => {
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
  const compiled = await request.post(`${API}/compile`, { data: {} }).then((r) => r.json())
  await page.setViewportSize({ width: 1280, height: 720 })
  await page.goto('/compile')
  const index = page.getByRole('table', { name: 'Papers in this compilation' })
  await expect(index.getByRole('row')).toHaveCount(compiled.forms.length + 1)
  await expect(page.getByRole('article')).toHaveCount(1)
  await expect(page.getByRole('link', { name: 'Paper PDF' })).toHaveAttribute('href', `/api/forms/${compiled.forms[0].id}/paper`)
  await expect(page.getByRole('link', { name: 'Marking scheme' })).toBeVisible()
  await page.getByRole('tab', { name: 'PDF' }).click()
  await expect(page.getByRole('tabpanel').locator('iframe')).toHaveAttribute('src', new RegExp(`/api/forms/${compiled.forms[0].id}/paper#`))
  await index.getByRole('checkbox', { name: 'Compare Perak paper' }).check()
  await index.getByRole('checkbox', { name: 'Compare Selangor paper' }).check()
  await expect(page.getByRole('article')).toHaveCount(2)
  await expect(page.getByText('Marks per objective')).toBeVisible()
  await page.getByRole('button', { name: /Close comparison/ }).first().click()
  await expect(page.getByRole('article')).toHaveCount(1)
  const compileButton = page.getByRole('button', { name: 'Compile again' })
  expect(await compileButton.evaluate((el) => el.getBoundingClientRect().bottom <= window.innerHeight)).toBe(true)
})
