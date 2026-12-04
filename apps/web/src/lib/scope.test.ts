import { describe, expect, it } from 'vitest'
import type { Fusion, Incident } from './api'
import { capital, evidenceText, itemLabel, leadSpans, leadText, questionText, scopeOptions } from './scope'
import { candidate, paper, scenario } from './test-scenario'

const SGR = 'comp-0a1b2c3d4e5f-batch-sgr'
const PRK = 'comp-0a1b2c3d4e5f-batch-prk'
const RESERVE_1 = 'comp-0a1b2c3d4e5f-reserve-1'

/** Selangor question 2 (the default candidate), Selangor question 1 and Perak question 1. */
const sgr2 = candidate()
const sgr1 = candidate({ instance_id: 'item-1b3d5f7a9c0e2b4d6f83', family_id: 'demo.linear.002', question_numbers: { [SGR]: 1 }, spans: [2] })
const prk1 = candidate({ instance_id: 'item-3f9a1c0e5b7d2a4c6e81', family_id: 'demo.linear.001', form_ids: [PRK], batch_ids: ['batch-prk'], storage_site_ids: ['vault-prk-01'], question_numbers: { [PRK]: 1 }, spans: [4] })

function fusion(overrides: Partial<Fusion> = {}): Fusion {
  return {
    lead: null, lead_reason: null, other_leads: [], shown: [], abstention_reason: null, contradictions: [], score_note: '',
    instances: [], families: [], papers: [], storage_sites: [], ...overrides,
  }
}

const incident = (f: Fusion) => ({ report: { fusion: f } }) as unknown as Incident
const summary = (groups: ReturnType<typeof scopeOptions>) => groups.map((g) => ({ title: g.title, options: g.options.map((o) => [o.key, o.title, o.detail]) }))

describe('scopeOptions', () => {
  it('offers the question, its family, its batch and its storage site for an instance lead', () => {
    const groups = scopeOptions(incident(fusion({ lead: { type: 'instance', id: sgr2.instance_id }, instances: [sgr2], papers: [paper()] })), scenario())
    expect(summary(groups)).toEqual([{
      title: 'Question 2 on the Selangor paper',
      options: [
        [`instance:${sgr2.instance_id}`, 'This exact question', 'Question 2 on the Selangor paper'],
        ['family:demo.variation.002', 'Its question family', 'demo.variation.002'],
        ['batch:batch-sgr', 'The whole paper for this batch', 'Selangor'],
        ['storage_site:vault-sgr-02', 'Everything in this storage site', 'Selangor vault 02'],
      ],
    }])
    expect(groups[0].options.map((o) => [o.scope, o.id])).toEqual([['instance', sgr2.instance_id], ['family', 'demo.variation.002'], ['batch', 'batch-sgr'], ['storage_site', 'vault-sgr-02']])
  })

  it('offers a reserve paper and its store, never a batch', () => {
    const reserve = paper({ form_id: RESERVE_1, batch_id: null, storage_site_id: 'store-reserve', is_reserve: true, code: true })
    const groups = scopeOptions(incident(fusion({ lead: { type: 'paper', id: RESERVE_1 }, papers: [reserve] })), scenario())
    expect(summary(groups)).toEqual([{
      title: 'The whole Reserve 1',
      options: [[`paper:${RESERVE_1}`, 'This whole reserve paper', 'Reserve 1'], ['storage_site:store-reserve', 'Everything in this storage site', 'National reserve store']],
    }])
  })

  it('offers the batch and its storage site for a batch lead', () => {
    const groups = scopeOptions(incident(fusion({ lead: { type: 'batch', id: 'batch-sgr' }, papers: [paper()] })), scenario())
    expect(summary(groups)).toEqual([{ title: 'The whole Selangor paper', options: [['batch:batch-sgr', 'The whole paper for this batch', 'Selangor'], ['storage_site:vault-sgr-02', 'Everything in this storage site', 'Selangor vault 02']] }])
  })

  it('gives one group per lead on a different paper', () => {
    const f = fusion({ lead: { type: 'instance', id: sgr2.instance_id }, other_leads: [{ type: 'instance', id: prk1.instance_id }], instances: [sgr2, prk1] })
    const groups = scopeOptions(incident(f), scenario())
    expect(groups.map((g) => g.title)).toEqual(['Question 2 on the Selangor paper', 'Question 1 on the Perak paper'])
    expect(groups[1].options.map((o) => o.key)).toEqual([`instance:${prk1.instance_id}`, 'family:demo.linear.001', 'batch:batch-prk', 'storage_site:vault-prk-01'])
  })

  it('does not repeat an option of an earlier group and drops a group left empty', () => {
    const f = fusion({
      lead: { type: 'instance', id: sgr2.instance_id }, other_leads: [{ type: 'instance', id: sgr1.instance_id }, { type: 'batch', id: 'batch-sgr' }],
      instances: [sgr2, sgr1], papers: [paper()],
    })
    const groups = scopeOptions(incident(f), scenario())
    expect(groups.map((g) => g.title)).toEqual(['Question 2 on the Selangor paper', 'Question 1 on the Selangor paper'])
    expect(groups[1].options.map((o) => o.key)).toEqual([`instance:${sgr1.instance_id}`, 'family:demo.linear.002'])
  })

  it('without a lead, uses the strongest supported question and the decoded primary paper', () => {
    const unsupported = candidate({ instance_id: 'item-9d1f3b5d7e9a0c2e4a65', level: 'none' })
    const decoded = paper({ form_id: PRK, batch_id: 'batch-prk', storage_site_id: 'vault-prk-01', code: true })
    const groups = scopeOptions(incident(fusion({ instances: [unsupported, sgr2], papers: [paper(), decoded] })), scenario())
    expect(groups.map((g) => [g.key, g.options.map((o) => o.key)])).toEqual([
      [`instance:${sgr2.instance_id}`, [`instance:${sgr2.instance_id}`, 'family:demo.variation.002', 'batch:batch-sgr', 'storage_site:vault-sgr-02']],
      ['batch:batch-prk', ['batch:batch-prk', 'storage_site:vault-prk-01']],
    ])
  })

  it('without a lead, uses the family of a family-level match and the decoded reserve paper', () => {
    const family = candidate({ level: 'family' })
    const reserve = paper({ form_id: RESERVE_1, batch_id: null, storage_site_id: 'store-reserve', is_reserve: true, code: true })
    const groups = scopeOptions(incident(fusion({ instances: [family], families: [family], papers: [reserve] })), scenario())
    expect(groups.map((g) => [g.title, g.options.map((o) => o.key)])).toEqual([
      ['Question family demo.variation.002', ['family:demo.variation.002', 'batch:batch-sgr', 'storage_site:vault-sgr-02']],
      ['The whole Reserve 1', [`paper:${RESERVE_1}`, 'storage_site:store-reserve']],
    ])
  })

  it('offers nothing for an incident without a report', () => expect(scopeOptions({ report: null } as unknown as Incident, scenario())).toEqual([]))

  it('offers only explicitly reviewable current content from a historical paper', () => {
    const old = { report: { fusion: fusion(), historical: { matches: [{ form_id: 'old-paper', current_content_matches: [{ type: 'instance', id: sgr2.instance_id }, { type: 'family', id: sgr2.family_id }] }] } } } as unknown as Incident
    const groups = scopeOptions(old, scenario())
    expect(groups).toHaveLength(1)
    expect(groups[0].title).toContain('Possible current content also on historical paper')
    expect(groups[0].options.map((option) => option.key)).toEqual([`instance:${sgr2.instance_id}`, `family:${sgr2.family_id}`])
    expect(groups[0].options.every((option) => option.scope === 'instance' || option.scope === 'family')).toBe(true)
  })
})

describe('lead labels', () => {
  const f = fusion({ instances: [sgr2] })
  it('names a found instance by its question', () => expect(leadText({ type: 'instance', id: sgr2.instance_id }, f, scenario())).toBe('question 2 on the Selangor paper'))
  it('names a missing instance by its short id', () => expect(leadText({ type: 'instance', id: 'item-ffffffffffffffffffff' }, f, scenario())).toBe('question ffffffffffffffffffff'))
  it('names a family', () => expect(leadText({ type: 'family', id: 'demo.linear.001' }, f, scenario())).toBe('question family demo.linear.001'))
  it('names a batch paper', () => expect(leadText({ type: 'batch', id: 'batch-sbh' }, f, scenario())).toBe('the whole Sabah paper'))
  it('names a paper', () => expect(leadText({ type: 'paper', id: 'comp-0a1b2c3d4e5f-reserve-2' }, f, scenario())).toBe('the whole Reserve 2'))

  it('counts the other papers carrying a question', () => {
    expect(questionText(candidate({ form_ids: [SGR, PRK] }), scenario())).toBe('question 2 on the Selangor paper and 1 other paper')
    expect(questionText(candidate({ form_ids: [SGR, PRK, RESERVE_1] }), scenario())).toBe('question 2 on the Selangor paper and 2 other papers')
  })

  it('names a reserve without an article', () => expect(questionText(candidate({ form_ids: [RESERVE_1], question_numbers: { [RESERVE_1]: 1 } }), scenario())).toBe('question 1 on Reserve 1'))

  it('capitalises the first letter', () => {
    expect(capital('the whole Selangor paper')).toBe('The whole Selangor paper')
    expect(capital('')).toBe('')
  })
})

describe('leadSpans', () => {
  it('unions the spans of candidates backing the lead and the other leads', () => {
    const sameFamily = candidate({ instance_id: 'item-5c7e9a1c3f5b7d9f0b47', family_id: 'demo.linear.001', level: 'family', spans: [4, 6] })
    const unsupported = candidate({ instance_id: 'item-7a9c1e3a5d7f9b1d3f29', family_id: 'demo.linear.001', level: 'none', spans: [8] })
    const unrelated = candidate({ instance_id: 'item-2a4c6e8a0d2f4b6d8e56', family_id: 'demo.variation.003', spans: [9] })
    const f = fusion({ lead: { type: 'instance', id: sgr2.instance_id }, other_leads: [{ type: 'family', id: 'demo.linear.001' }], instances: [sgr2, prk1, sameFamily, unsupported, unrelated] })
    expect(leadSpans(f)).toEqual([0, 1, 4, 6])
  })

  it('is empty without a lead', () => expect(leadSpans(fusion({ instances: [sgr2] }))).toEqual([]))
})

describe('evidenceText', () => {
  it('lists questions, families and code', () => expect(evidenceText(2, 1, true)).toBe('2 questions · 1 family · code'))
  it('lists a single question', () => expect(evidenceText(1, 0, false)).toBe('1 question'))
  it('pluralises families', () => expect(evidenceText(0, 2, false)).toBe('2 families'))
  it('falls back to wording only', () => expect(evidenceText(0, 0, false)).toBe('wording only'))
})

describe('itemLabel', () => {
  it('names an instance by its question', () => expect(itemLabel(scenario(), { type: 'instance', id: 'item-6e8a0c2e4b6d8f0a1c74' })).toBe('Question 2 on the Selangor paper'))
  it('names a paper', () => expect(itemLabel(scenario(), { type: 'paper', id: 'comp-0a1b2c3d4e5f-reserve-2' })).toBe('Reserve 2'))
  it('names a family', () => expect(itemLabel(scenario(), { type: 'family', id: 'demo.linear.001' })).toBe('Question family demo.linear.001'))
})
