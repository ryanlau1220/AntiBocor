import { EventType, type AGUIEvent } from '@ag-ui/core'
import { describe, expect, it } from 'vitest'
import { applyEvent, stepLabel, type AgentRun, type Step } from './agent'

const run = (steps: Step[] = []): AgentRun => ({ steps, running: true, error: null, activity: null, result: null })
const running = (name: string, startedAt = 1000): Step => ({ name, status: 'running', startedAt })

describe('applyEvent', () => {
  it('appends a running step when a step starts', () => {
    const event: AGUIEvent = { type: EventType.STEP_STARTED, stepName: 'retrieve_sources' }
    expect(applyEvent(run([running('embed_sources')]), event, 2000).steps).toEqual([running('embed_sources'), { name: 'retrieve_sources', status: 'running', startedAt: 2000 }])
  })

  it('finishes the running step of that name with its end time', () => {
    const event: AGUIEvent = { type: EventType.STEP_FINISHED, stepName: 'retrieve_sources' }
    expect(applyEvent(run([running('retrieve_sources')]), event, 2500).steps).toEqual([{ name: 'retrieve_sources', status: 'done', startedAt: 1000, endedAt: 2500 }])
  })

  it('finishes only the running step when an earlier step of the same name is done', () => {
    const done: Step = { name: 'match_channels', status: 'done', startedAt: 100, endedAt: 200 }
    const event: AGUIEvent = { type: EventType.STEP_FINISHED, stepName: 'match_channels' }
    expect(applyEvent(run([done, running('match_channels')]), event, 3000).steps).toEqual([done, { ...running('match_channels'), status: 'done', endedAt: 3000 }])
  })

  it('leaves other steps alone when a step finishes', () => {
    const event: AGUIEvent = { type: EventType.STEP_FINISHED, stepName: 'save_report' }
    expect(applyEvent(run([running('fuse_evidence')]), event, 3000).steps).toEqual([running('fuse_evidence')])
  })

  it('marks a step failed when its result has errors', () => {
    const value = { step: 'validate_attempt_1', errors: ['Answer does not satisfy the stem'] }
    const event: AGUIEvent = { type: EventType.CUSTOM, name: 'antibocor.step_result', value }
    expect(applyEvent(run([running('validate_attempt_1')]), event, 0).steps).toEqual([{ ...running('validate_attempt_1'), status: 'failed', detail: value }])
  })

  it('keeps the status of a step whose result has no errors', () => {
    const value = { step: 'retrieve_sources', chunks: ['dskp-1', 'dskp-4'], errors: [], summary: '2 chunks' }
    const event: AGUIEvent = { type: EventType.CUSTOM, name: 'antibocor.step_result', value }
    const done: Step = { name: 'retrieve_sources', status: 'done', startedAt: 1, endedAt: 2 }
    expect(applyEvent(run([done]), event, 0).steps).toEqual([{ ...done, detail: value }])
  })

  it('ignores other custom events', () => {
    const before = run([running('save_draft')])
    const event: AGUIEvent = { type: EventType.CUSTOM, name: 'antibocor.other', value: { step: 'save_draft', errors: ['x'] } }
    expect(applyEvent(before, event, 0)).toBe(before)
  })

  it('takes the A2UI operations from an a2ui-surface activity', () => {
    const operations = [{ version: '1.0' }, { version: '1.0' }]
    const event: AGUIEvent = { type: EventType.ACTIVITY_SNAPSHOT, messageId: 'review', activityType: 'a2ui-surface', content: { a2ui_operations: operations } }
    expect(applyEvent(run(), event, 0).activity).toBe(operations)
  })

  it('sets no activity when an a2ui-surface carries no operations', () => {
    const event: AGUIEvent = { type: EventType.ACTIVITY_SNAPSHOT, messageId: 'review', activityType: 'a2ui-surface', content: {} }
    expect(applyEvent({ ...run(), activity: [{}] }, event, 0).activity).toBeNull()
  })

  it('ignores other activity types', () => {
    const before = run()
    const event: AGUIEvent = { type: EventType.ACTIVITY_SNAPSHOT, messageId: 'plan', activityType: 'plan', content: { a2ui_operations: [] } }
    expect(applyEvent(before, event, 0)).toBe(before)
  })

  it('records a run error', () => {
    const event: AGUIEvent = { type: EventType.RUN_ERROR, message: 'Ollama is not reachable' }
    expect(applyEvent(run(), event, 0).error).toBe('Ollama is not reachable')
  })

  it('records the run result', () => {
    const event: AGUIEvent = { type: EventType.RUN_FINISHED, threadId: 't', runId: 'r', result: { draft_id: 'draft-1' } }
    expect(applyEvent(run(), event, 0).result).toEqual({ draft_id: 'draft-1' })
  })

  it('records a null result when the run finishes without one', () => {
    const event: AGUIEvent = { type: EventType.RUN_FINISHED, threadId: 't', runId: 'r' }
    expect(applyEvent({ ...run(), result: { stale: true } }, event, 0).result).toBeNull()
  })

  it('returns the same run for events the UI does not show', () => {
    const before = run([running('decode_codes')])
    const started: AGUIEvent = { type: EventType.RUN_STARTED, threadId: 't', runId: 'r' }
    const snapshot: AGUIEvent = { type: EventType.STATE_SNAPSHOT, snapshot: { stage: 'ocr' } }
    expect(applyEvent(before, started, 0)).toBe(before)
    expect(applyEvent(before, snapshot, 0)).toBe(before)
  })
})

describe('stepLabel', () => {
  it('names a known step', () => expect(stepLabel('save_report')).toBe('Save forensic report'))
  it('spells out an unknown step', () => expect(stepLabel('draft_attempt_4')).toBe('draft attempt 4'))
})
