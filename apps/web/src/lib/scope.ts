/** Confirmable scopes for forensic leads and the labels that name them. */
import { batchOf, paperName, questionLabel, shortId, siteOf, type Fusion, type IncludableItem, type Incident, type InstanceCandidate, type Scenario, type Scope, type ScopeItem } from './api'

export function capital(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "question 2 on the Selangor paper" or "question 1 on Reserve 2", as the API words it. */
export function questionText(candidate: InstanceCandidate, scenario: Scenario) {
  const [form, ...others] = candidate.form_ids
  const name = paperName(scenario, form)
  const more = others.length ? ` and ${others.length} other paper${others.length > 1 ? 's' : ''}` : ''
  return `question ${candidate.question_numbers[form]} on ${name.startsWith('Reserve') ? name : `the ${name}`}${more}`
}

export function leadText(item: ScopeItem, fusion: Fusion, scenario: Scenario) {
  if (item.type === 'instance') {
    const candidate = fusion.instances.find((c) => c.instance_id === item.id)
    return candidate ? questionText(candidate, scenario) : `question ${shortId(item.id)}`
  }
  if (item.type === 'family') return `question family ${item.id}`
  if (item.type === 'batch') return `the whole ${batchOf(scenario, item.id)?.name ?? item.id} paper`
  return `the whole ${paperName(scenario, item.id)}`
}

function backs(candidate: InstanceCandidate, item: ScopeItem) {
  if (candidate.level === 'none') return false
  if (item.type === 'instance') return candidate.instance_id === item.id
  if (item.type === 'family') return candidate.family_id === item.id
  return item.type === 'batch' ? candidate.batch_ids.includes(item.id) : candidate.form_ids.includes(item.id)
}

/** Evidence lines supporting the lead and the other leads. */
export function leadSpans(fusion: Fusion) {
  const leads = fusion.lead ? [fusion.lead, ...fusion.other_leads] : []
  return [...new Set(fusion.instances.filter((c) => leads.some((item) => backs(c, item))).flatMap((c) => c.spans))]
}

/** "2 questions · code", or "wording only" for a paper listed on similar wording alone. */
export function evidenceText(questions: number, families: number, code: boolean) {
  const parts = [questions && `${questions} question${questions > 1 ? 's' : ''}`, families && `${families} famil${families > 1 ? 'ies' : 'y'}`, code && 'code']
  return parts.filter(Boolean).join(' · ') || 'wording only'
}

export type ScopeOption = { key: string; scope: Scope; id: string; title: string; detail: string }

/** Confirmable scopes for one lead, narrowest first. */
function leadOptions(item: ScopeItem, fusion: Fusion, scenario: Scenario) {
  const options: ScopeOption[] = []
  const add = (scope: Scope, id: string | null | undefined, title: string, detail?: string) => { if (id) options.push({ key: `${scope}:${id}`, scope, id, title, detail: detail ?? id }) }
  const candidate = item.type === 'instance' ? fusion.instances.find((c) => c.instance_id === item.id) : item.type === 'family' ? fusion.families.find((c) => c.family_id === item.id) : undefined
  const paper = item.type === 'batch' ? fusion.papers.find((p) => p.batch_id === item.id) : item.type === 'paper' ? fusion.papers.find((p) => p.form_id === item.id) : undefined
  if (item.type === 'instance') add('instance', item.id, 'This exact question', candidate ? capital(questionText(candidate, scenario)) : shortId(item.id))
  if (candidate) add('family', candidate.family_id, 'Its question family')
  if (paper?.is_reserve) add('paper', paper.form_id, 'This whole reserve paper', paperName(scenario, paper.form_id))
  const batch = paper ? (paper.is_reserve ? null : paper.batch_id) : candidate?.batch_ids[0]
  add('batch', batch, 'The whole paper for this batch', batchOf(scenario, batch)?.name)
  const site = paper?.storage_site_id ?? candidate?.storage_site_ids[0]
  add('storage_site', site, 'Everything in this storage site', site ? siteOf(scenario, site)?.name : undefined)
  return options
}

/** One option group per lead paper; without a lead, from the strongest supported question and the decoded paper. */
export function scopeOptions(incident: Incident, scenario: Scenario) {
  const fusion = incident.report?.fusion
  if (!fusion) return []
  const supported = fusion.instances.find((c) => c.level !== 'none')
  const decoded = fusion.papers.find((p) => p.code)
  const items: ScopeItem[] = fusion.lead ? [fusion.lead, ...fusion.other_leads] : [
    ...(supported ? [supported.level === 'instance' ? { type: 'instance' as const, id: supported.instance_id } : { type: 'family' as const, id: supported.family_id }] : []),
    ...(decoded ? [decoded.batch_id && !decoded.is_reserve ? { type: 'batch' as const, id: decoded.batch_id } : { type: 'paper' as const, id: decoded.form_id }] : []),
  ]
  const seen = new Set<string>()
  const unseen = (option: ScopeOption) => {
    if (seen.has(option.key)) return false
    seen.add(option.key)
    return true
  }
  const groups = items
    .map((item) => ({ key: `${item.type}:${item.id}`, title: capital(leadText(item, fusion, scenario)), options: leadOptions(item, fusion, scenario).filter(unseen) }))
    .filter((group) => group.options.length > 0)
  for (const match of incident.report?.historical?.matches ?? []) {
    const options = match.current_content_matches.map((item) => ({ key: `${item.type}:${item.id}`, scope: item.type as Scope, id: item.id,
      title: item.type === 'instance' ? 'Review this current question' : 'Review this current family', detail: item.id })).filter(unseen)
    if (options.length) groups.push({ key: `history:${match.form_id}`, title: `Possible current content also on historical paper ${shortId(match.form_id)}`, options })
  }
  return groups
}

export function itemLabel(scenario: Scenario, item: IncludableItem) {
  if (item.type === 'instance') return questionLabel(scenario, item.id)
  if (item.type === 'paper') return paperName(scenario, item.id)
  return `Question family ${item.id}`
}
