import { expect, test } from '@playwright/test'
import { API } from './env'

const catalog = 'https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json'
const surfaceId = 'review_1234567890abcdef'

function stream(components: unknown[], threadId: string, runId: string) {
  const events = [
    { type: 'RUN_STARTED', threadId, runId },
    { type: 'STEP_STARTED', stepName: 'retrieve_sources' },
    { type: 'STEP_FINISHED', stepName: 'retrieve_sources' },
    { type: 'CUSTOM', name: 'antibocor.step_result', value: { step: 'retrieve_sources', chunks: ['sec-2-variation'] } },
    { type: 'ACTIVITY_SNAPSHOT', messageId: surfaceId, activityType: 'a2ui-surface', replace: true, content: { a2ui_operations: [
      { version: '1.0', createSurface: { surfaceId, catalogId: catalog } },
      { version: '1.0', updateComponents: { surfaceId, components } },
    ] } },
    { type: 'RUN_FINISHED', threadId, runId, result: { draft_id: 'missing', status: 'draft' } },
  ]
  return events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join('')
}

for (const valid of [true, false]) {
  test(`Studio review surface ${valid ? 'renders a validated A2UI tree' : 'rejects an unsupported component'}`, async ({ page, request }) => {
    expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()
    const components = valid
      ? [
          { id: 'root', component: 'Column', children: ['grounding', 'samples'] },
          { id: 'grounding', component: 'Card', child: 'grounding_body' },
          { id: 'grounding_body', component: 'Column', children: ['grounding_head', 'src_0'] },
          { id: 'grounding_head', component: 'Text', text: 'Grounding', variant: 'caption' },
          { id: 'src_0', component: 'Text', text: 'Variation section' },
          { id: 'samples', component: 'Card', child: 'samples_body' },
          { id: 'samples_body', component: 'Column', children: ['samples_head', 'sample_0'] },
          { id: 'samples_head', component: 'Text', text: 'Samples', variant: 'caption' },
          { id: 'sample_0', component: 'Row', children: ['sample_0_q', 'sample_0_a'] },
          { id: 'sample_0_q', component: 'Text', text: 'Given that y varies directly as x' },
          { id: 'sample_0_a', component: 'Text', text: 'Answer 12', variant: 'caption' },
        ]
      : [{ id: 'root', component: 'Column', children: ['act'] }, { id: 'act', component: 'Button', child: 'x' }]
    await page.route('**/api/agents/studio/run', async (route) => {
      const input = route.request().postDataJSON()
      await route.fulfill({ status: 200, contentType: 'text/event-stream', body: stream(components, input.threadId, input.runId) })
    })
    await page.goto('/studio')
  await page.getByText('Optional AI drafting assistant', { exact: true }).first().click()
    await expect(page.getByRole('button', { name: /Linear equations in one variable/ })).toBeVisible()
    await page.getByRole('button', { name: 'Draft a new family' }).click()
    const surface = page.getByRole('region', { name: 'Agent review surface' })
    await expect(surface).toBeVisible()
    if (valid) {
      await expect(surface.getByText('Given that y varies directly as x')).toBeVisible()
      await expect(surface.getByText('Answer 12')).toBeVisible()
      await expect(surface.getByRole('button')).toHaveCount(0)
    } else {
      await expect(surface.getByRole('alert')).toContainText('failed validation')
    }
  })
}
