import type { ObjectivePlan, SolverProof } from '@/client'
import type { Scenario } from '@/lib/api'

/** A saved solver result applies only to the exact scenario and policy inputs. */
export function inventorySnapshotKey(scenario: Scenario, variants: unknown): string {
  return JSON.stringify([scenario.scenario.id, scenario.state, scenario.blueprint, scenario.network, scenario.families, scenario.incidents, scenario.compilation?.id, variants])
}

/** The Studio search that opens the objective and, when the slots need one authorable kind, that format. */
export function authoringSearch(row: Pick<ObjectivePlan, 'objective_id' | 'kinds'>): { objective: string; format?: 'numeric' | 'multiple_choice' } {
  const [only] = row.kinds.length === 1 ? row.kinds : []
  return { objective: row.objective_id, ...(only === 'numeric' || only === 'multiple_choice' ? { format: only } : {}) }
}

export function proofText(solver: SolverProof): string {
  switch (solver.verdict) {
    case 'not_run': return 'Solver not run'
    case 'optimal': return 'Solver found the best papers'
    case 'feasible': return 'Solver found papers, not proven best'
    case 'infeasible': return 'Solver proved no papers exist'
    case 'unknown': return 'Solver could not decide within its limit'
    case 'invalid': return 'Inventory is not valid for compiling'
  }
}
