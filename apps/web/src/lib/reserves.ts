import type { Plan } from '@/client'
/** How many reserves the operator must choose: one for each affected primary paper. */
export function reservesNeeded(plan: Pick<Plan, 'affected_form_ids' | 'compromised_reserve_ids'>): number {
  return plan.affected_form_ids.length - plan.compromised_reserve_ids.length
}
/** The reserve choice after the operator toggles one reserve; with one needed, a new choice replaces the old one. */
export function toggleReserve(chosen: string[], id: string, needed: number): string[] {
  if (chosen.includes(id)) return chosen.filter((c) => c !== id)
  if (needed === 1) return [id]
  return chosen.length < needed ? [...chosen, id] : chosen
}
