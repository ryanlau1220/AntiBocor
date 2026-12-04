import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

/** Interface strings only. IDs, paper codes, model names, family IDs and math are never translated, and bilingual paper content always shows both languages. */
export type Locale = 'en' | 'ms'

const enNumber = new Intl.NumberFormat('en-MY')
const msNumber = new Intl.NumberFormat('ms-MY')

const en = {
  skipToContent: 'Skip to content',
  nav: {
    label: 'Workflow',
    controlRoom: 'Control room',
    network: 'Network',
    author: 'Author',
    compile: 'Compile',
    detect: 'Detect',
    recover: 'Recover',
  },
  stage: {
    approvedFamilies: (count: number) => `${count} approved families`,
    notCompiled: 'not compiled',
    sharedBaseline: 'shared-paper baseline',
    isolatedPapers: (count: number) => `${count} isolated papers`,
    underReview: (count: number) => `${count} under review`,
    reports: (count: number) => `${count} report${count === 1 ? '' : 's'}`,
    awaitingDecision: (count: number) => `${count} awaiting decision`,
    resolved: (count: number) => `${count} resolved`,
  },
  ai: {
    ready: 'Local AI ready',
    unavailable: 'Local AI unavailable',
    checking: 'Checking local AI',
    modelReady: 'ready',
    modelMissing: 'missing',
  },
  sitting: {
    original: 'Original',
    none: 'No sitting compiled',
  },
  scenario: {
    synthetic: 'Synthetic scenario',
    candidates: (count: number) => `${enNumber.format(count)} candidates`,
    switch: 'Scenario',
    create: 'New scenario',
    duplicate: 'Duplicate',
    active: (name: string) => `${name} is active`,
  },
  reset: {
    open: 'Reset scenario',
    title: 'Reset the synthetic scenario?',
    description: (name: string) => `This deletes every compiled paper, incident report, recovery decision, Studio draft and uploaded file in ${name}, then restores its preset.`,
    cancel: 'Cancel',
    confirm: 'Reset scenario',
    done: 'Synthetic scenario reset',
  },
  language: {
    label: 'Interface language',
  },
  states: {
    loading: 'Loading scenario',
    error: 'Error',
    retry: 'Try again',
    close: 'Close',
    notFound: 'This page does not exist.',
    backToControlRoom: 'Go to the control room',
    apiDown: 'The local API is not reachable.',
    apiDownDetail: 'Start the API on 127.0.0.1:8000, then try again.',
  },
  pages: {
    controlRoom: 'Control room',
    studio: 'Assessment studio',
    compile: 'Compile papers',
    forensics: 'Forensics',
    recovery: 'Recovery',
  },
  atlas: {
    editNetwork: 'Edit the distribution network',
    eyebrow: 'Distribution atlas',
    isolatedHeadline: (sites: number, candidates: number) => `${sites} vaults each hold a different paper for ${enNumber.format(candidates)} candidates.`,
    isolatedDetail: (worst: number, total: number) => `One leaked paper reaches at most ${enNumber.format(worst)} of ${enNumber.format(total)} candidates.`,
    sharedHeadline: (candidates: number) => `One shared paper serves every batch — ${enNumber.format(candidates)} candidates.`,
    sharedDetail: (candidates: number) => `A single leak of this paper reaches all ${enNumber.format(candidates)} candidates.`,
    notCompiledHeadline: 'No papers compiled yet.',
    notCompiledDetail: 'Compile one isolated paper per vault plus sealed reserves, or the shared-paper baseline to compare.',
    comparison: 'Isolated variants vs shared paper',
    oneLeakReaches: 'One leak reaches',
    candidatesLabel: 'candidates',
    papersLabel: 'papers in use',
    sharedFamiliesLabel: 'families shared between papers',
    vaultsLabel: 'vaults',
    compileIsolated: 'Compile isolated variants',
    compileShared: 'Show shared-paper baseline',
    investigate: 'Investigate evidence',
    inspector: 'Inspector',
    inspectorEmpty: 'Select a vault, batch or centre on the atlas to inspect its paper, population and exposure.',
    currentPaper: 'Current paper',
    originalPaper: 'Original paper',
    paper: (name: string) => `${name} paper`,
    population: 'Population',
    centres: (count: number) => `${count} centre${count === 1 ? '' : 's'}`,
    exposure: 'Exposure',
    noRecordedExposure: 'No recorded exposure.',
    affectedCandidates: (count: number) => `${enNumber.format(count)} affected candidates`,
    reserves: 'Sealed reserves',
    nextAction: 'Next action',
    openRecovery: 'Open recovery',
    caseLog: 'Case log',
    noEvidence: 'No evidence reported.',
    vault: 'Vault',
    reserveStore: 'Reserve store',
    clickToInspect: 'Select to inspect',
  },
  network: {
    breach: 'Breach',
    exposed: 'Exposed',
    uncertain: 'Uncertain',
    reserveActive: 'Reserve active',
    replaced: 'Replaced',
    sealed: 'Sealed',
    batch: 'Batch',
    candidates: 'candidates',
    noPaper: 'no paper compiled',
    holds: (paper: string) => `holds the ${paper}`,
    sitsElsewhere: (batch: string, paper: string) => `${batch} now sits ${paper}, held elsewhere`,
    reserveApart: 'held apart from every primary paper',
    sealedReserves: 'Sealed reserves',
    allReservesInUse: 'All reserves are in use',
    compileToSeal: 'Compile papers to seal reserves',
    uncertainExposure: 'Uncertain related exposure',
  },
  containment: {
    affected: 'Affected candidates',
    shared: 'If every centre shared one paper',
    summary: (affected: number, total: number, percent: number) =>
      `${enNumber.format(affected)} of ${enNumber.format(total)} candidates (${percent}%) depend on the exposed content. These are dependency counts for the synthetic scenario, not observed spread or resit decisions.`,
  },
  evidence: {
    viewer: 'Evidence viewer',
    zoom: 'Zoom',
    rotate: 'Rotate',
    reset: 'Reset',
    matchesOriginal: 'Matched original',
    noMatchShown: 'The confirmed or leading match appears here once identified.',
    corrected: 'Corrected copy',
    original: 'Original',
    asReceived: 'As received',
  },
  printRoom: {
    blueprint: 'Blueprint',
    blueprintVersion: (version: number) => `version ${version}`,
    marks: 'marks',
    questions: 'questions',
    sections: (count: number) => `${count} section${count === 1 ? '' : 's'}`,
    feasibility: 'Feasibility',
    feasible: 'Can be filled from the approved inventory',
    infeasible: 'Cannot be filled as it stands',
    checking: 'Checking…',
    constraints: 'Compile policy',
    compile: 'Compile papers',
    compileAgain: 'Compile again',
    solving: 'Solving…',
    compareForms: 'Compare forms',
    comparisonOf: (a: string, b: string) => `${a} vs ${b}`,
    marksPerObjective: 'Marks per objective',
    same: 'same',
    differs: (a: number, b: number) => `${a} vs ${b}`,
    nothingPublished: 'Nothing was published.',
    solver: 'solver',
  },
  steps: {
    events: 'AG-UI events',
    running: 'running',
    sources: (chunks: string) => `sources ${chunks}`,
  },
  question: {
    options: 'Options',
    answer: 'Answer',
  },
  split: {
    studio: 'Studio',
    draft: 'Draft',
    inventory: 'Inventory',
  },
  footer: 'Synthetic demonstration · no real papers, candidates or authenticated examiners · local inference only',
}

export type Messages = typeof en

const ms: Messages = {
  skipToContent: 'Langkau ke kandungan',
  nav: {
    label: 'Aliran kerja',
    controlRoom: 'Bilik kawalan',
    network: 'Rangkaian',
    author: 'Gubal',
    compile: 'Susun',
    detect: 'Kesan',
    recover: 'Pulih',
  },
  stage: {
    approvedFamilies: (count) => `${count} famili diluluskan`,
    notCompiled: 'belum disusun',
    sharedBaseline: 'garis dasar kertas dikongsi',
    isolatedPapers: (count) => `${count} kertas terasing`,
    underReview: (count) => `${count} sedang disemak`,
    reports: (count) => `${count} laporan`,
    awaitingDecision: (count) => `${count} menunggu keputusan`,
    resolved: (count) => `${count} selesai`,
  },
  ai: {
    ready: 'AI setempat sedia',
    unavailable: 'AI setempat tidak tersedia',
    checking: 'Menyemak AI setempat',
    modelReady: 'sedia',
    modelMissing: 'tidak tersedia',
  },
  sitting: {
    original: 'Asal',
    none: 'Tiada sesi peperiksaan disusun',
  },
  scenario: {
    synthetic: 'Senario sintetik',
    candidates: (count) => `${msNumber.format(count)} calon`,
    switch: 'Senario',
    create: 'Senario baharu',
    duplicate: 'Salin',
    active: (name) => `${name} kini aktif`,
  },
  reset: {
    open: 'Set semula senario',
    title: 'Set semula senario sintetik?',
    description: (name) => `Tindakan ini memadam setiap kertas yang disusun, laporan insiden, keputusan pemulihan, draf Studio dan fail yang dimuat naik dalam ${name}, kemudian memulihkan pratetapnya.`,
    cancel: 'Batal',
    confirm: 'Set semula senario',
    done: 'Senario sintetik telah diset semula',
  },
  language: {
    label: 'Bahasa antara muka',
  },
  states: {
    loading: 'Memuatkan senario',
    error: 'Ralat',
    retry: 'Cuba lagi',
    close: 'Tutup',
    notFound: 'Halaman ini tidak wujud.',
    backToControlRoom: 'Pergi ke bilik kawalan',
    apiDown: 'API setempat tidak dapat dihubungi.',
    apiDownDetail: 'Mulakan API pada 127.0.0.1:8000, kemudian cuba lagi.',
  },
  pages: {
    controlRoom: 'Bilik kawalan',
    studio: 'Studio penilaian',
    compile: 'Susun kertas',
    forensics: 'Forensik',
    recovery: 'Pemulihan',
  },
  atlas: {
    editNetwork: 'Sunting rangkaian pengedaran',
    eyebrow: 'Atlas pengedaran',
    isolatedHeadline: (sites, candidates) => `${sites} peti besi masing-masing menyimpan kertas berbeza untuk ${msNumber.format(candidates)} calon.`,
    isolatedDetail: (worst, total) => `Satu kertas bocor mencapai paling banyak ${msNumber.format(worst)} daripada ${msNumber.format(total)} calon.`,
    sharedHeadline: (candidates) => `Satu kertas dikongsi untuk semua kelompok — ${msNumber.format(candidates)} calon.`,
    sharedDetail: (candidates) => `Satu kebocoran kertas ini mencapai kesemua ${msNumber.format(candidates)} calon.`,
    notCompiledHeadline: 'Belum ada kertas disusun.',
    notCompiledDetail: 'Susun satu kertas terasing bagi setiap peti besi berserta kertas simpanan dimeterai, atau garis dasar kertas dikongsi untuk perbandingan.',
    comparison: 'Kertas terasing lawan kertas dikongsi',
    oneLeakReaches: 'Satu kebocoran mencapai',
    candidatesLabel: 'calon',
    papersLabel: 'kertas digunakan',
    sharedFamiliesLabel: 'famili dikongsi antara kertas',
    vaultsLabel: 'peti besi',
    compileIsolated: 'Susun varian terasing',
    compileShared: 'Tunjukkan garis dasar kertas dikongsi',
    investigate: 'Siasat bukti',
    inspector: 'Pemeriksa',
    inspectorEmpty: 'Pilih peti besi, kelompok atau pusat pada atlas untuk memeriksa kertas, populasi dan pendedahannya.',
    currentPaper: 'Kertas semasa',
    originalPaper: 'Kertas asal',
    paper: (name) => `Kertas ${name}`,
    population: 'Populasi',
    centres: (count) => `${count} pusat`,
    exposure: 'Pendedahan',
    noRecordedExposure: 'Tiada pendedahan direkodkan.',
    affectedCandidates: (count) => `${msNumber.format(count)} calon terjejas`,
    reserves: 'Kertas simpanan dimeterai',
    nextAction: 'Tindakan seterusnya',
    openRecovery: 'Buka pemulihan',
    caseLog: 'Log kes',
    noEvidence: 'Tiada bukti dilaporkan.',
    vault: 'Peti besi',
    reserveStore: 'Kedai simpanan',
    clickToInspect: 'Pilih untuk memeriksa',
  },
  network: {
    breach: 'Diceroboh',
    exposed: 'Terdedah',
    uncertain: 'Tidak pasti',
    reserveActive: 'Simpanan aktif',
    replaced: 'Diganti',
    sealed: 'Dimeterai',
    batch: 'Kelompok',
    candidates: 'calon',
    noPaper: 'tiada kertas disusun',
    holds: (paper) => `menyimpan ${paper}`,
    sitsElsewhere: (batch, paper) => `${batch} kini menduduki ${paper}, disimpan di tempat lain`,
    reserveApart: 'diasingkan daripada setiap kertas utama',
    sealedReserves: 'Kertas simpanan dimeterai',
    allReservesInUse: 'Semua kertas simpanan sedang digunakan',
    compileToSeal: 'Susun kertas untuk memeterai kertas simpanan',
    uncertainExposure: 'Pendedahan berkaitan tidak pasti',
  },
  containment: {
    affected: 'Calon terjejas',
    shared: 'Jika setiap pusat peperiksaan berkongsi satu kertas',
    summary: (affected, total, percent) =>
      `${msNumber.format(affected)} daripada ${msNumber.format(total)} calon (${percent}%) bergantung pada kandungan yang terdedah. Ini kiraan kebergantungan bagi senario sintetik, bukan penyebaran yang diperhatikan atau keputusan peperiksaan semula.`,
  },
  evidence: {
    viewer: 'Pemapar bukti',
    zoom: 'Zum',
    rotate: 'Putar',
    reset: 'Set semula',
    matchesOriginal: 'Padanan asal',
    noMatchShown: 'Padanan yang disahkan atau terkemuka akan dipaparkan di sini setelah dikenal pasti.',
    corrected: 'Salinan dibetulkan',
    original: 'Asal',
    asReceived: 'Seperti diterima',
  },
  printRoom: {
    blueprint: 'Rangka kertas',
    blueprintVersion: (version) => `versi ${version}`,
    marks: 'markah',
    questions: 'soalan',
    sections: (count) => `${count} bahagian`,
    feasibility: 'Kelayakan',
    feasible: 'Boleh diisi daripada inventori yang diluluskan',
    infeasible: 'Tidak boleh diisi seperti sekarang',
    checking: 'Menyemak…',
    constraints: 'Dasar susunan',
    compile: 'Susun kertas',
    compileAgain: 'Susun semula',
    solving: 'Menyelesaikan…',
    compareForms: 'Bandingkan kertas',
    comparisonOf: (a, b) => `${a} lawan ${b}`,
    marksPerObjective: 'Markah bagi setiap objektif',
    same: 'sama',
    differs: (a, b) => `${a} lawan ${b}`,
    nothingPublished: 'Tiada apa-apa diterbitkan.',
    solver: 'penyelesai',
  },
  steps: {
    events: 'Peristiwa AG-UI',
    running: 'sedang berjalan',
    sources: (chunks) => `sumber ${chunks}`,
  },
  question: {
    options: 'Pilihan',
    answer: 'Jawapan',
  },
  split: {
    studio: 'Studio',
    draft: 'Draf',
    inventory: 'Inventori',
  },
  footer: 'Demonstrasi sintetik · tiada kertas, calon atau pemeriksa sahih yang sebenar · inferens setempat sahaja',
}

export const messages: Record<Locale, Messages> = { en, ms }

const STORAGE_KEY = 'antibocor.locale'
const LocaleContext = createContext<{ locale: Locale; setLocale: (locale: Locale) => void } | null>(null)

/** Starts in English so the server render and hydration agree, then applies the stored choice. */
export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>('en')
  useEffect(() => {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored === 'en' || stored === 'ms') setLocale(stored)
  }, [])
  useEffect(() => {
    document.documentElement.lang = locale
  }, [locale])
  const value = useMemo(() => ({
    locale,
    setLocale: (next: Locale) => {
      localStorage.setItem(STORAGE_KEY, next)
      setLocale(next)
    },
  }), [locale])
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>
}

export function useLocale() {
  const context = useContext(LocaleContext)
  if (!context) throw new Error('useLocale must be used inside LocaleProvider')
  return context
}

export function useT(): Messages {
  return messages[useLocale().locale]
}
