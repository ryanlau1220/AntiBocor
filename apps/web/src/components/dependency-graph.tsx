import { useEffect, useRef } from 'react'
import { batchOf, paperName, reasonText, shortId, type Impact, type Scenario } from '@/lib/api'

/** Exposed scope → papers that carry it → batches → centres, from the manifest. Uncertain related papers hang off dashed edges. */
export function DependencyGraph({ scenario, impact }: { scenario: Scenario; impact: Impact }) {
  const container = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let graph: import('cytoscape').Core | undefined
    let cancelled = false
    void import('cytoscape').then(({ default: cytoscape }) => {
      if (cancelled || !container.current) return
      const forms = scenario.active?.forms ?? []
      const affected = new Set(impact.affected_form_ids)
      const uncertain = new Map<string, string>()
      for (const entry of impact.related) for (const id of entry.form_ids) if (!affected.has(id) && !uncertain.has(id)) uncertain.set(id, reasonText[entry.reason])
      const label = { instance: 'Question', family: 'Family', batch: 'Batch', paper: 'Paper', storage_site: 'Storage site' }[impact.scope_type]
      const elements: import('cytoscape').ElementDefinition[] = [{ data: { id: 'scope', label: `${label}\n${shortId(impact.scope_id)}` }, classes: 'scope' }]
      for (const form of forms) {
        const reason = uncertain.get(form.id)
        const tone = affected.has(form.id) ? 'hit' : reason ? 'uncertain' : 'safe'
        elements.push({ data: { id: form.id, label: paperName(scenario, form.id).replace(' ', '\n') }, classes: tone })
        if (tone === 'hit') elements.push({ data: { source: 'scope', target: form.id }, classes: 'hit' })
        if (reason) elements.push({ data: { source: 'scope', target: form.id, label: reason }, classes: 'uncertain' })
        const batch = batchOf(scenario, form.batch_id)
        if (!batch) continue
        elements.push({ data: { id: batch.id, label: batch.name }, classes: tone })
        elements.push({ data: { source: form.id, target: batch.id }, classes: tone })
        for (const centre of batch.centres) {
          elements.push({ data: { id: centre.id, label: `${centre.name}\n${centre.candidate_count}` }, classes: `${tone} centre` })
          elements.push({ data: { source: batch.id, target: centre.id }, classes: tone })
        }
      }
      graph = cytoscape({
        container: container.current, elements, userZoomingEnabled: false, userPanningEnabled: false, boxSelectionEnabled: false, autoungrabify: true,
        layout: { name: 'breadthfirst', directed: true, roots: ['scope'], spacingFactor: 1.05, padding: 16 },
        style: [
          { selector: 'node', style: { label: 'data(label)', 'text-wrap': 'wrap', 'font-family': 'JetBrains Mono, monospace', 'font-size': 9, 'text-valign': 'center', 'text-halign': 'center', width: 96, height: 38, shape: 'round-rectangle', 'background-color': '#f0ebde', color: '#4a5468', 'border-width': 1, 'border-color': '#cfc5ad' } },
          { selector: 'node.centre', style: { width: 84, height: 32, shape: 'ellipse' } },
          { selector: 'node.hit', style: { 'background-color': '#f3dcd6', 'border-color': '#9a2b2b', color: '#6e1c1c' } },
          { selector: 'node.uncertain', style: { 'background-color': '#f4e5c4', 'border-color': '#a86f12', 'border-style': 'dashed', 'border-width': 1.5, color: '#6b4c12' } },
          { selector: 'node.scope', style: { 'background-color': '#9a2b2b', 'border-color': '#9a2b2b', color: '#fff', width: 110, 'font-weight': 600 } },
          { selector: 'edge', style: { width: 1.2, 'line-color': '#d4cab3', 'target-arrow-color': '#d4cab3', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'arrow-scale': 0.7 } },
          { selector: 'edge.hit', style: { width: 2, 'line-color': '#9a2b2b', 'target-arrow-color': '#9a2b2b' } },
          { selector: 'edge.uncertain', style: { width: 1.5, 'line-style': 'dashed', 'line-color': '#a86f12', 'target-arrow-color': '#a86f12' } },
          { selector: 'edge[label]', style: { label: 'data(label)', 'font-family': 'JetBrains Mono, monospace', 'font-size': 7, color: '#6b4c12', 'text-wrap': 'wrap', 'text-max-width': '90px', 'text-background-color': '#fbf8f0', 'text-background-opacity': 1, 'text-background-padding': '1px' } },
        ],
      })
    })
    return () => {
      cancelled = true
      graph?.destroy()
    }
  }, [scenario, impact])
  return (
    <div>
      <div ref={container} aria-hidden="true" className="h-[340px] w-full rounded-md border bg-[#fbf8f0]" />
      <p className="mt-2 flex flex-wrap gap-4 text-xs text-ink-soft">
        <span className="flex items-center gap-1.5"><span className="size-3 rounded-sm border border-compromise bg-compromise-soft" /> Confirmed exposure</span>
        <span className="flex items-center gap-1.5"><span className="size-3 rounded-sm border border-dashed border-uncertain bg-uncertain-soft" /> Uncertain, not counted</span>
      </p>
    </div>
  )
}
