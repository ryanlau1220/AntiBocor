import type { AssignmentPreview, RecoveryOption, Shortage } from '@/lib/api'

export type TimingSource = RecoveryOption['timings'][number]['source']

/** How many questions of one paper the plan keeps, renumbers (same family, other numbers) or replaces. */
export function previewCounts(preview: Pick<AssignmentPreview, 'questions'>) {
  const counts = { retained: 0, renumbered: 0, replaced: 0 }
  for (const question of preview.questions) counts[question.change] += 1
  return counts
}

const sources: Record<TimingSource, string> = {
  recorded: 'Recorded',
  computed: 'Computed from the recorded sitting',
  user_entered: 'User-entered',
  not_entered: 'Not entered',
  undetermined: 'Undetermined',
}

export function timingSourceLabel(source: TimingSource) {
  return sources[source]
}

/** A sitting from a paper code and two `datetime-local` values read as Malaysia time. */
export function mytSitting(code: string, start: string, end: string) {
  return { paper_code: code.trim(), starts_at: `${start}:00+08:00`, ends_at: `${end}:00+08:00` }
}

/** Independent families still to author before the slot can be filled. */
export function shortageGap(shortage: Pick<Shortage, 'needed' | 'available'>) {
  return Math.max(shortage.needed - shortage.available, 0)
}
