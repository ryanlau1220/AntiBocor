import { HttpAgent } from '@ag-ui/client'
import { EventType, type AGUIEvent } from '@ag-ui/core'
import { useCallback, useEffect, useRef, useState } from 'react'

export type Step = { name: string; status: 'running' | 'done' | 'failed'; startedAt: number; endedAt?: number; detail?: { chunks?: string[]; errors?: string[]; summary?: string; intent?: { pattern: string; item_ms: string; item_en: string; reason: string }; failed_checks?: string[] } }
export type AgentRun = { steps: Step[]; running: boolean; error: string | null; activity: unknown[] | null; result: Record<string, unknown> | null }

const idle: AgentRun = { steps: [], running: false, error: null, activity: null, result: null }

/** Fold one AG-UI event into the run state; events the UI does not show return the run unchanged. */
export function applyEvent(run: AgentRun, event: AGUIEvent, now: number): AgentRun {
  switch (event.type) {
    case EventType.STEP_STARTED:
      return { ...run, steps: [...run.steps, { name: event.stepName, status: 'running', startedAt: now }] }
    case EventType.STEP_FINISHED:
      return { ...run, steps: run.steps.map((s) => (s.name === event.stepName && s.status === 'running' ? { ...s, status: 'done', endedAt: now } : s)) }
    case EventType.CUSTOM: {
      if (event.name !== 'antibocor.step_result') return run
      const value = event.value as { step: string; chunks?: string[]; errors?: string[]; summary?: string; intent?: { pattern: string; item_ms: string; item_en: string; reason: string }; failed_checks?: string[] }
      return { ...run, steps: run.steps.map((s) => (s.name === value.step ? { ...s, detail: value, status: value.errors?.length ? 'failed' : s.status } : s)) }
    }
    case EventType.ACTIVITY_SNAPSHOT: {
      if (event.activityType !== 'a2ui-surface') return run
      const content = event.content as { a2ui_operations?: unknown[] }
      return { ...run, activity: content.a2ui_operations ?? null }
    }
    case EventType.RUN_ERROR:
      return { ...run, error: event.message }
    case EventType.RUN_FINISHED:
      return { ...run, result: (event.result ?? null) as Record<string, unknown> | null }
    default:
      return run
  }
}

/** Run an AG-UI agent endpoint and keep its real step events as UI state. */
export function useAgentRun(url: string) {
  const [run, setRun] = useState<AgentRun>(idle)
  const active = useRef<HttpAgent | null>(null)
  const cancelled = useRef(false)
  const start = useCallback(async (forwardedProps: Record<string, string>) => {
    if (active.current) return
    setRun({ ...idle, running: true })
    cancelled.current = false
    const update = (fn: (run: AgentRun) => AgentRun) => setRun((current) => fn(current))
    const agent = new HttpAgent({ url, threadId: crypto.randomUUID() })
    active.current = agent
    try {
      await agent.runAgent({ runId: crypto.randomUUID(), forwardedProps }, {
        onEvent: ({ event }) => update((r) => applyEvent(r, event as AGUIEvent, Date.now())),
      })
    } catch (error) {
      update((r) => ({ ...r, error: cancelled.current ? 'Run cancelled.' : error instanceof Error ? error.message : String(error) }))
    } finally {
      active.current = null
      update((r) => ({ ...r, running: false, error: cancelled.current ? 'Run cancelled.' : r.error }))
    }
  }, [url])
  const cancel = useCallback(() => { cancelled.current = true; active.current?.abortRun() }, [])
  useEffect(() => () => { active.current?.abortRun() }, [])
  const reset = useCallback(() => setRun(idle), [])
  return { run, start, reset, cancel }
}

const stepLabels: Record<string, string> = {
  embed_sources: 'Embed curriculum chunks (BGE-M3)',
  retrieve_sources: 'Retrieve curriculum sources',
  interpret_intent: 'Interpret the assessment brief',
  validate_intent: 'Check the requested structure',
  interpret_intent_retry: 'Clarify the interpretation',
  validate_intent_retry: 'Recheck the requested structure',
  draft_wording_1: 'Draft the bilingual wording',
  validate_wording_1: 'Check the generated family',
  draft_wording_2: 'Revise the bilingual wording',
  validate_wording_2: 'Recheck the generated family',
  draft_attempt_1: 'Local model drafts a family',
  validate_attempt_1: 'Code checks the draft',
  draft_attempt_2: 'Model revises using the failed checks',
  validate_attempt_2: 'Code checks the revision',
  draft_attempt_3: 'Model revises again',
  validate_attempt_3: 'Code checks the second revision',
  save_draft: 'Save draft for examiner review',
  compose_review_surface: 'Compose review surface',
  decode_codes: 'Decode printed codes',
  ocr_original: 'OCR the evidence as received',
  derive_copy: 'Derive a corrected copy with OpenCV',
  ocr_corrected: 'OCR the corrected copy',
  ocr_flipped: 'OCR the copy turned 180°',
  read_text: 'Read text evidence',
  read_pdf: 'Read PDF pages',
  match_channels: 'Match wording, numbers, equations and codes',
  semantic_retrieval: 'Multilingual semantic retrieval',
  fuse_evidence: 'Fuse channels into ranked leads',
  save_report: 'Save forensic report',
}

export function stepLabel(name: string) {
  return stepLabels[name] ?? name.replaceAll('_', ' ')
}
