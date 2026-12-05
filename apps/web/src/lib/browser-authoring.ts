import {
  cancelRunApiStudioRunsRunIdCancelPost,
  getRunApiStudioRunsRunIdGet,
  stagedAgentRunApiAgentsStudioStagedPost,
  type ClientGenerationRequest,
  type ClientGenerationResult,
  type RunAgentInput,
  type StagedRun,
  type StudioRunProps,
} from '@/client'
import { HttpAgent } from '@ag-ui/client'
import { EventType, type AGUIEvent } from '@ag-ui/core'
import { localAi } from '@/lib/local-ai/store'

/** The browser is an executor only; the server owns the run, validation and draft. */
export type BrowserAuthoringServices = {
  start: (props: StudioRunProps) => Promise<StagedRun>
  submit: (runId: string, result: ClientGenerationResult) => Promise<StagedRun>
  cancel: (runId: string) => Promise<unknown>
  generate: (request: ClientGenerationRequest, signal: AbortSignal) => Promise<ClientGenerationResult>
}

export function browserAuthoringServices(onEvent: (event: AGUIEvent) => void = () => {}): BrowserAuthoringServices {
  const threadId = crypto.randomUUID()
  async function turn(forwardedProps: Record<string, unknown>, existingRunId?: string): Promise<StagedRun> {
    let stagedId = existingRunId
    let failure: string | null = null
    const agent = new HttpAgent({
      url: '/api/agents/studio/staged', threadId,
      fetch: async (_url, init) => {
        const body = JSON.parse(String(init.body)) as RunAgentInput
        const { response } = await stagedAgentRunApiAgentsStudioStagedPost({ body, baseUrl: window.location.origin, parseAs: 'stream', signal: init.signal ?? undefined, throwOnError: true })
        return response
      },
    })
    try {
      await agent.runAgent({ runId: crypto.randomUUID(), forwardedProps }, { onEvent: ({ event }) => {
        const item = event as AGUIEvent
        onEvent(item)
        if (item.type === EventType.CUSTOM && item.name === 'antibocor.client_generation_request') {
          stagedId = (item.value as ClientGenerationRequest).run_id
        }
        if (item.type === EventType.RUN_ERROR) failure = item.message
      } })
    } catch (error) {
      if (!existingRunId && stagedId) await cancelRunApiStudioRunsRunIdCancelPost({ path: { run_id: stagedId }, baseUrl: window.location.origin, throwOnError: true }).catch(() => undefined)
      throw error
    }
    if (failure) {
      if (!existingRunId && stagedId) await cancelRunApiStudioRunsRunIdCancelPost({ path: { run_id: stagedId }, baseUrl: window.location.origin, throwOnError: true }).catch(() => undefined)
      throw new Error(failure)
    }
    if (!stagedId) throw new Error('The server did not identify the authoring run.')
    try {
      return (await getRunApiStudioRunsRunIdGet({ path: { run_id: stagedId }, baseUrl: window.location.origin, throwOnError: true })).data
    } catch (error) {
      // The initial stream may have reserved an ID even if its follow-up read
      // fails. The caller has not received the ID yet, so release it here.
      if (!existingRunId) await cancelRunApiStudioRunsRunIdCancelPost({ path: { run_id: stagedId }, baseUrl: window.location.origin, throwOnError: true }).catch(() => undefined)
      throw error
    }
  }
  return {
    start: (props) => turn({ action: 'start', ...props }),
    submit: (runId, result) => turn({ action: 'result', run_id: runId, result }, runId),
    cancel: async (runId) => cancelRunApiStudioRunsRunIdCancelPost({ path: { run_id: runId }, baseUrl: window.location.origin, throwOnError: true }),
    generate: (request, signal) => localAi().generate(request, signal),
  }
}

/** Every accepted response is validated by the backend before another request is issued. */
export async function runBrowserAuthoring(
  props: StudioRunProps,
  signal: AbortSignal,
  onStage: (run: StagedRun) => void,
  services: BrowserAuthoringServices = browserAuthoringServices(),
): Promise<StagedRun> {
  let run: StagedRun | undefined
  try {
    if (signal.aborted) throw new Error('Authoring cancelled.')
    run = await services.start(props)
    while (run.status === 'awaiting_client') {
      if (signal.aborted) throw new Error('Authoring cancelled.')
      if (!run.request) throw new Error('The server did not provide the next authoring request.')
      onStage(run)
      const result = await services.generate(run.request, signal)
      if (signal.aborted) throw new Error('Authoring cancelled.')
      try {
        run = await services.submit(run.run_id, result)
      } catch (error) {
        // A lost HTTP response may follow a successful save. The server treats
        // the same result as idempotent, so retry only a network failure once.
        if (!(error instanceof TypeError) || signal.aborted) throw error
        run = await services.submit(run.run_id, result)
      }
    }
    if (run.status !== 'completed' || !run.draft_id) throw new Error(run.reason || `Authoring stopped: ${run.status}.`)
    onStage(run)
    return run
  } catch (error) {
    // A started run reserves a family ID. Release it on cancellation or failure.
    if (run?.status === 'awaiting_client') await services.cancel(run.run_id).catch(() => undefined)
    throw error
  }
}
