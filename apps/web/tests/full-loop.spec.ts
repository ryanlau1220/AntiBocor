import { expect, test, type APIResponse, type Response } from '@playwright/test'
import { API } from './env'
const NOTES = [
  'Ubahan langsung / Direct variation',
  'Jika y berubah secara langsung dengan x, pemalar ubahan k dalam y = kx boleh dicari daripada satu pasangan nilai, contohnya kos mencetak dan bilangan helaian.',
  'If y varies directly as x, the constant of variation k in y = kx can be found from one pair of values in everyday situations such as printing costs.',
  '',
  'Nota guru / Teacher note',
  'These notes are synthetic and were written for testing.',
].join('\n')
test('import a source, draft, approve, compile, trace, confirm, recover and open the replacement paper; duplicate confirm and apply stay idempotent', async ({ page, request }) => {
  const scenario = async () => (await request.get(`${API}/scenario`)).json()
  expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()

  await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
  await page.getByRole('button', { name: /Variation/ }).click()
  await page.getByLabel('Source file').setInputFiles({ name: 'variation-notes.txt', mimeType: 'text/plain', buffer: Buffer.from(NOTES) })
  await page.getByLabel('Attribution').fill('Synthetic notes for the full-loop test')
  await page.getByRole('button', { name: 'Import text or PDF' }).click()
  await expect(page.getByText('Imported variation-notes.txt (2 sections)')).toBeVisible()

  await page.getByRole('combobox', { name: 'Curriculum source' }).click()
  await page.getByRole('option', { name: 'variation-notes.txt' }).click()
  await page.getByRole('button', { name: 'Map standards' }).click()
  const grounding = page.getByRole('region', { name: 'Source grounding' })
  await grounding.getByRole('checkbox').first().check()
  await grounding.getByRole('button', { name: 'Save mapping' }).click()
  await expect(grounding.getByText('Mapping saved.')).toBeVisible()
  await page.getByRole('button', { name: 'Draft a new family' }).click()
  const editor = page.getByRole('region', { name: 'Examiner review' })
  const surface = page.getByRole('region', { name: 'Agent review surface' })
  await expect(editor.getByText('passes checks')).toBeVisible({ timeout: 60_000 })
  await expect(surface.getByText('Synthetic notes for the full-loop test')).toBeVisible()
  await editor.getByLabel('p max').fill('15')
  await editor.getByRole('button', { name: 'Save and re-check' }).click()
  const decision = page.getByRole('region', { name: 'Decision' })
  await expect(decision.getByText('Version 2 passes every check')).toBeVisible({ timeout: 15000 })
  await editor.getByRole('button', { name: 'Approve family' }).click()
  await expect(page.getByText(/approved for compilation/)).toBeVisible()
  expect(JSON.stringify(await (await request.get(`${API}/families`)).json())).toMatch(/ai\.variation\.\d{3}/)

  await page.goto('/compile')
  await page.getByRole('button', { name: 'Compile papers' }).click()
  await expect(page.getByRole('table', { name: 'Papers in this compilation' }).getByRole('row')).toHaveCount(6, { timeout: 60_000 })
  const question = (await scenario()).compilation.forms.find((form: { batch_id: string }) => form.batch_id === 'batch-sgr').instances[0]
  const family: string = question.family_id
  await page.goto('/forensics')
  await page.getByLabel('Evidence file').setInputFiles({ name: 'chat-leak.txt', mimeType: 'text/plain', buffer: Buffer.from(`[07:42] Unknown sender: soalan bocor kertas esok!!\n${question.stem.ms}`) })
  await page.getByRole('button', { name: 'Analyse evidence' }).click()
  await expect(page.getByText('Save forensic report')).toBeVisible({ timeout: 90_000 })
  await expect(page.getByText('Lead: question 1 on the Selangor paper')).toBeVisible()

  // The scope options stay enabled while a request runs, so a double click confirms twice.
  const confirms: Response[] = []
  page.on('response', (response) => { if (response.url().endsWith('/confirm')) confirms.push(response) })
  await page.getByRole('button', { name: /Its question family/ }).dblclick()
  await expect(page).toHaveURL(/recovery/)
  await expect.poll(() => confirms.length).toBe(2)
  const confirmed = await Promise.all(confirms.map(async (response) => ({ status: response.status(), body: await response.json() })))
  for (const { status, body } of confirmed) {
    expect(status).toBe(200)
    expect(body.scope).toEqual({ type: 'family', id: family })
    expect(body.confirmed_at).toBe(confirmed[0].body.confirmed_at)
  }
  const incident: string = confirmed[0].body.id
  const again = await request.post(`${API}/incidents/${incident}/confirm`, { data: { scope: 'family', target_id: family } })
  expect(again.status()).toBe(200)
  expect((await again.json()).confirmed_at).toBe(confirmed[0].body.confirmed_at)
  expect((await request.post(`${API}/incidents/${incident}/confirm`, { data: { scope: 'batch', target_id: 'batch-sgr' } })).status()).toBe(409)
  const decisions = (await scenario()).incidents.find((item: { id: string }) => item.id === incident).decisions
  expect(decisions.filter((decision: { action: string }) => decision.action === 'confirmed')).toHaveLength(1)

  await page.getByRole('button', { name: 'Compile preview' }).click()
  await page.getByRole('checkbox', { name: 'Replacement papers can be printed in time' }).check()
  await page.getByRole('checkbox', { name: 'Papers can be delivered to the affected centres in time for their sitting' }).check()
  const version: number = (await scenario()).state.version
  // The server receives the same apply twice at once; the page sees the first answer.
  const applies: APIResponse[] = []
  await page.route('**/api/recovery-plans/*/apply', async (route) => {
    const sent = await Promise.all([route.fetch(), page.request.fetch(route.request())])
    applies.push(...sent)
    await route.fulfill({ response: sent[0] })
  })
  await page.getByRole('button', { name: 'Apply replacement' }).click()
  await expect(page.getByText('Replacement paper assigned.')).toBeVisible()
  expect(applies).toHaveLength(2)
  const applied = await Promise.all(applies.map(async (response) => ({ status: response.status(), body: await response.json() })))
  for (const { status, body } of applied) {
    expect(status).toBe(200)
    expect(body.id).toBe(applied[0].body.id)
    expect(body.applied_at).toBe(applied[0].body.applied_at)
  }
  const plan = applied[0].body
  const replacement: string = plan.assignments[0].replacement_form_id
  const after = await scenario()
  expect(after.state.version).toBe(version + 1)
  expect(after.state.replacement_ids).toHaveLength(1)
  const selangor = after.deployments.find((deployment: { batch_id: string }) => deployment.batch_id === 'batch-sgr')
  expect(selangor.history).toHaveLength(1)
  expect(selangor.active_form_id).toBe(replacement)
  expect(after.incidents.find((item: { id: string }) => item.id === incident).status).toBe('resolved')
  const retry = await request.post(`${API}/recovery-plans/${plan.id}/apply`, { data: { assumptions: { printing_feasible: true, delivery_feasible: true } } })
  expect(retry.status()).toBe(200)
  expect((await retry.json()).applied_at).toBe(plan.applied_at)
  expect((await scenario()).state.version).toBe(version + 1)

  const href = await page.getByRole('link', { name: 'New paper' }).getAttribute('href')
  expect(href).toBe(`/api/forms/${replacement}/paper`)
  const pdf = await request.get(`${API.replace(/\/api$/, '')}${href}`)
  expect(pdf.status()).toBe(200)
  expect(pdf.headers()['content-type']).toContain('application/pdf')
  expect((await pdf.body()).subarray(0, 5).toString()).toBe('%PDF-')
})
