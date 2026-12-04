import type { OperationalAssumptions, Plan } from '@/client'

/** An operational fact the operator confirms before a recovery plan is applied. */
export type AssumptionName = Plan['required_assumptions'][number]
export type Assumptions = Required<OperationalAssumptions>

export const assumptionLabels: Record<AssumptionName, string> = {
  printing_feasible: 'Replacement papers can be printed in time',
  delivery_feasible: 'Papers can be delivered to the affected centres in time for their sitting',
  reserve_available: 'The reserve copies are physically available in the required quantity',
  reserve_separately_protected: 'The reserve was stored and protected separately from the exposed site',
}

export const unconfirmed: Assumptions = { printing_feasible: false, delivery_feasible: false, reserve_available: false, reserve_separately_protected: false }

/** The required assumptions not yet confirmed, in the plan's order. */
export function missing(required: AssumptionName[], value: Assumptions): AssumptionName[] {
  return required.filter((name) => !value[name])
}
