/** Test fixture: the parts of the demo scenario the label and scope helpers read, with the real ID formats. */
import type { InstanceCandidate, PaperCandidate, Scenario } from './api'

const site = (id: string, name: string, kind: 'vault' | 'reserve_store', region: string) => ({ id, name, kind, region })
const centre = (id: string, name: string, candidate_count: number) => ({ id, name, candidate_count })
const form = (id: string, batch_id: string | null, storage_site_id: string, instances: [string, string][]) => ({
  id, batch_id, storage_site_id, is_reserve: batch_id === null, total_marks: 10, instances: instances.map(([itemId, family_id]) => ({ id: itemId, family_id })),
})

export function scenario(overrides: Partial<Scenario> = {}): Scenario {
  const compilation = {
    id: 'comp-0a1b2c3d4e5f',
    mode: 'isolated',
    forms: [
      form('comp-0a1b2c3d4e5f-batch-prk', 'batch-prk', 'vault-prk-01', [['item-3f9a1c0e5b7d2a4c6e81', 'demo.linear.001'], ['item-8c2e4a6f0b1d3e5a7c92', 'demo.variation.001']]),
      form('comp-0a1b2c3d4e5f-batch-sgr', 'batch-sgr', 'vault-sgr-02', [['item-1b3d5f7a9c0e2b4d6f83', 'demo.linear.002'], ['item-6e8a0c2e4b6d8f0a1c74', 'demo.variation.002']]),
      form('comp-0a1b2c3d4e5f-batch-sbh', 'batch-sbh', 'vault-sbh-03', [['item-9d1f3b5d7e9a0c2e4a65', 'demo.linear.003'], ['item-2a4c6e8a0d2f4b6d8e56', 'demo.variation.003']]),
      form('comp-0a1b2c3d4e5f-reserve-1', null, 'store-reserve', [['item-5c7e9a1c3f5b7d9f0b47', 'demo.linear.004'], ['item-0f2b4d6f8a0c2e4a6c38', 'demo.variation.004']]),
      form('comp-0a1b2c3d4e5f-reserve-2', null, 'store-reserve', [['item-7a9c1e3a5d7f9b1d3f29', 'demo.linear.005'], ['item-4e6a8c0e2b4f6d8b0d1a', 'demo.variation.005']]),
    ],
  }
  return {
    scenario: { id: 'quick', name: 'Quick demonstration', preset: 'quick', created_at: '2026-12-01T00:00:00+00:00', issued: true, active: true },
    blueprint: {
      id: 'demo-mathematics', version: 1, subject: 'Mathematics', title: { ms: 'Matematik: Kertas Demonstrasi', en: 'Mathematics: Demonstration Paper' },
      sections: [{ id: 'A', title: { ms: 'Bahagian A', en: 'Section A' }, slots: [{ objective_id: 'algebra.linear', marks: 3, count: 1 }, { objective_id: 'relations.variation', marks: 3, count: 1 }] }],
      total_marks: 6,
      sitting: { paper_code: 'MATH-DEMO-2', starts_at: '2026-12-14T08:00:00+08:00', ends_at: '2026-12-14T10:30:00+08:00' },
      max_shared_families: 0, max_shared_instances: 0, reserve_count: 2,
    },
    network: {
      storage_sites: [
        site('vault-prk-01', 'Perak vault 01', 'vault', 'Perak'),
        site('vault-sgr-02', 'Selangor vault 02', 'vault', 'Selangor'),
        site('vault-sbh-03', 'Sabah vault 03', 'vault', 'Sabah'),
        site('store-reserve', 'National reserve store', 'reserve_store', 'Putrajaya'),
      ],
      batches: [
        { id: 'batch-prk', name: 'Perak', storage_site_id: 'vault-prk-01', centres: [centre('prk-ipoh', 'Ipoh centre', 640), centre('prk-taiping', 'Taiping centre', 520)] },
        { id: 'batch-sgr', name: 'Selangor', storage_site_id: 'vault-sgr-02', centres: [centre('sgr-shah-alam', 'Shah Alam centre', 880), centre('sgr-klang', 'Klang centre', 760)] },
        { id: 'batch-sbh', name: 'Sabah', storage_site_id: 'vault-sbh-03', centres: [centre('sbh-kota-kinabalu', 'Kota Kinabalu centre', 410), centre('sbh-sandakan', 'Sandakan centre', 350)] },
      ],
      reserve_storage_site_id: 'store-reserve',
    },
    objectives: [
      { id: 'algebra.linear', title: { ms: 'Persamaan linear dalam satu pemboleh ubah', en: 'Linear equations in one variable' }, curriculum_ref: 'kssm-dskp-matematik §1' },
      { id: 'relations.variation', title: { ms: 'Ubahan', en: 'Variation' }, curriculum_ref: 'kssm-dskp-matematik §2' },
    ],
    families: [
      { family_id: 'demo.linear.001', objective_id: 'algebra.linear', version: 1 },
      { family_id: 'demo.variation.001', objective_id: 'relations.variation' },
      { family_id: 'demo.linear.001', objective_id: 'algebra.linear', version: 2 },
    ],
    compilation,
    active: compilation,
    active_sittings: {},
    state: { compilation_id: compilation.id, version: 1, replacement_ids: [] },
    incidents: [],
    recovery_plans: [],
    deployments: [],
    active_deployments: null,
    ...overrides,
  } as unknown as Scenario
}

/** Question 2 on the Selangor paper, matched at instance level. */
export function candidate(overrides: Partial<InstanceCandidate> = {}): InstanceCandidate {
  return {
    instance_id: 'item-6e8a0c2e4b6d8f0a1c74',
    family_id: 'demo.variation.002',
    form_ids: ['comp-0a1b2c3d4e5f-batch-sgr'],
    batch_ids: ['batch-sgr'],
    storage_site_ids: ['vault-sgr-02'],
    question_numbers: { 'comp-0a1b2c3d4e5f-batch-sgr': 2 },
    language: 'en',
    stem: 'y varies directly as x. Given y = 12 when x = 4, find y when x = 7.',
    level: 'instance',
    agreeing: ['wording', 'numbers'],
    channels: { code: false, wording: 92, coverage: 0.9, numbers: { expected: 3, found: 3 }, equation: null, semantic_rank: null, semantic_cosine: null },
    spans: [0, 1],
    contradictions: [],
    ...overrides,
  }
}

/** The Selangor primary paper, without a decoded code. */
export function paper(overrides: Partial<PaperCandidate> = {}): PaperCandidate {
  return {
    form_id: 'comp-0a1b2c3d4e5f-batch-sgr',
    batch_id: 'batch-sgr',
    storage_site_id: 'vault-sgr-02',
    is_reserve: false,
    code: false,
    questions: [],
    families: [],
    ...overrides,
  }
}
