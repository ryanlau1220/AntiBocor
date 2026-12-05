import { createLucideIcon, type LucideIcon } from 'lucide-react'
import type { Scope } from '@/lib/api'

/** Brand icons on lucide's 24x24 grid and stroke language, so size, className and the LucideIcon type work like every other icon. */
export const VaultIcon = createLucideIcon('Vault', [
  ['rect', { width: '18', height: '15', x: '3', y: '3', rx: '2', key: 'body' }],
  ['circle', { cx: '12', cy: '10.5', r: '3.5', key: 'dial' }],
  ['path', { d: 'M12 7v1M12 13v1M8.5 10.5h1M14.5 10.5h1', key: 'ticks' }],
  ['path', { d: 'M7 18v3M17 18v3', key: 'feet' }],
])

export const AuthorIcon = createLucideIcon('Author', [
  ['path', { d: 'M12 21 6 13c1-4 3-7 6-10 3 3 5 6 6 10z', key: 'nib' }],
  ['path', { d: 'M12 11v10', key: 'slit' }],
  ['circle', { cx: '12', cy: '9', r: '1.5', key: 'vent' }],
])

export const CompileIcon = createLucideIcon('Compile', [
  ['rect', { width: '12', height: '15', x: '3', y: '3', rx: '2', key: 'back' }],
  ['path', { d: 'M6.5 8h5M6.5 12h5', key: 'backLines' }],
  ['path', { d: 'M16 8h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-1', key: 'front' }],
  ['path', { d: 'M12 15h6M12 18h3', key: 'frontLines' }],
])

export const DetectIcon = createLucideIcon('Detect', [
  ['path', { d: 'M13 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h4', key: 'page' }],
  ['path', { d: 'M13 3l4 4', key: 'fold' }],
  ['circle', { cx: '16', cy: '15', r: '4', key: 'lens' }],
  ['path', { d: 'm22 21-3-3', key: 'handle' }],
  ['path', { d: 'M8 8h4M8 12h2', key: 'scan' }],
])

export const RecoverIcon = createLucideIcon('Recover', [
  ['path', { d: 'M3 12a9 9 0 1 0 3-6.7', key: 'ring' }],
  ['path', { d: 'M3 4v5h5', key: 'head' }],
  ['path', { d: 'm9 12 2 2 4-4', key: 'check' }],
])

export const LeakIcon = createLucideIcon('Leak', [
  ['path', { d: 'M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z', key: 'drop' }],
  ['path', { d: 'm13 9-3 4 3 1-2 4', key: 'crack' }],
])

export const ReserveIcon = createLucideIcon('Reserve', [
  ['rect', { width: '18', height: '15', x: '3', y: '3', rx: '2', key: 'body' }],
  ['path', { d: 'M12 6.5 8.5 8v2.5c0 2 1.5 3.3 3.5 4 2-.7 3.5-2 3.5-4V8z', key: 'shield' }],
  ['path', { d: 'M7 18v3M17 18v3', key: 'feet' }],
])
export const BatchIcon = createLucideIcon('Batch', [
  ['path', { d: 'M7 6V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-1', key: 'back' }],
  ['rect', { width: '13', height: '14', x: '3', y: '7', rx: '2', key: 'front' }],
  ['path', { d: 'M7 12h5M7 16h3', key: 'lines' }],
])
export const CandidateIcon = createLucideIcon('Candidate', [
  ['circle', { cx: '12', cy: '7', r: '3', key: 'head' }],
  ['path', { d: 'M6 21v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2', key: 'body' }],
  ['path', { d: 'M3 21h18', key: 'desk' }],
])
export const CentreIcon = createLucideIcon('Centre', [
  ['path', { d: 'M3 21h18', key: 'ground' }],
  ['path', { d: 'M5 21V10l7-5 7 5v11', key: 'hall' }],
  ['path', { d: 'M12 5V2h4', key: 'flag' }],
  ['path', { d: 'M10 21v-5h4v5', key: 'door' }],
])
export const PaperIcon = createLucideIcon('Paper', [
  ['path', { d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', key: 'sheet' }],
  ['path', { d: 'M14 3v5h5', key: 'fold' }],
  ['path', { d: 'M9 13h6M9 17h4', key: 'lines' }],
])
export const EvidenceIcon = createLucideIcon('Evidence', [
  ['path', { d: 'M3 8V5a2 2 0 0 1 2-2h3M16 3h3a2 2 0 0 1 2 2v3M21 16v3a2 2 0 0 1-2 2h-3M8 21H5a2 2 0 0 1-2-2v-3', key: 'frame' }],
  ['circle', { cx: '12', cy: '12', r: '3', key: 'target' }],
  ['path', { d: 'M12 7v2M12 15v2M7 12h2M15 12h2', key: 'cross' }],
])
export const LeadIcon = createLucideIcon('Lead', [
  ['path', { d: 'M12 21s-6-5.5-6-11a6 6 0 0 1 12 0c0 5.5-6 11-6 11z', key: 'pin' }],
  ['circle', { cx: '12', cy: '10', r: '2', key: 'dot' }],
])
export const ScopeIcon = createLucideIcon('Scope', [
  ['circle', { cx: '12', cy: '12', r: '9', key: 'outer' }],
  ['circle', { cx: '12', cy: '12', r: '4', key: 'inner' }],
  ['path', { d: 'M12 1v4M12 19v4M1 12h4M19 12h4', key: 'ticks' }],
])
export const ReplacementIcon = createLucideIcon('Replacement', [
  ['rect', { width: '8', height: '10', x: '2', y: '3', rx: '1.5', key: 'old' }],
  ['rect', { width: '8', height: '10', x: '14', y: '11', rx: '1.5', key: 'new' }],
  ['path', { d: 'M13 6h3a3 3 0 0 1 3 3M16 3l-3 3 3 3', key: 'swap' }],
])
export const ApprovalIcon = createLucideIcon('Approval', [
  ['path', { d: 'M12 3l2.5 1.8 3.1-.2.9 3 2.5 1.8-1 2.9 1 2.9-2.5 1.8-.9 3-3.1-.2L12 21l-2.5-1.8-3.1.2-.9-3L3 14.6l1-2.9-1-2.9 2.5-1.8.9-3 3.1.2z', key: 'seal' }],
  ['path', { d: 'm9 12 2 2 4-4', key: 'check' }],
])
export const RefusalIcon = createLucideIcon('Refusal', [
  ['path', { d: 'M12 3l2.5 1.8 3.1-.2.9 3 2.5 1.8-1 2.9 1 2.9-2.5 1.8-.9 3-3.1-.2L12 21l-2.5-1.8-3.1.2-.9-3L3 14.6l1-2.9-1-2.9 2.5-1.8.9-3 3.1.2z', key: 'seal' }],
  ['path', { d: 'M8.5 12h7', key: 'bar' }],
])
export const ResitIcon = createLucideIcon('Resit', [
  ['rect', { width: '18', height: '16', x: '3', y: '5', rx: '2', key: 'cal' }],
  ['path', { d: 'M8 3v4M16 3v4M3 10h18', key: 'rings' }],
  ['path', { d: 'M15.5 13.5a3 3 0 1 0 .5 3.5M16 13v2.5h-2.5', key: 'again' }],
])
export const LanguageIcon = createLucideIcon('Language', [
  ['path', { d: 'M4 6h9M8.5 4v2M6 6c0 3 2.5 5.5 5.5 6.5M11 6c-.5 3-3 5.5-6.5 6.5', key: 'script' }],
  ['path', { d: 'm13 20 4.5-10L22 20M14.5 17h6', key: 'latin' }],
])
export const ResetIcon = createLucideIcon('Reset', [
  ['path', { d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h4', key: 'sheet' }],
  ['path', { d: 'M14 3l4 4v2', key: 'fold' }],
  ['path', { d: 'M21 15a5 5 0 1 0-1.5 3.5M21 11v4h-4', key: 'return' }],
])
export const DuplicateIcon = createLucideIcon('Duplicate', [
  ['rect', { width: '16', height: '14', x: '2', y: '3', rx: '2', key: 'body' }],
  ['circle', { cx: '10', cy: '10', r: '3', key: 'dial' }],
  ['path', { d: 'M19 14v8M15 18h8', key: 'plus' }],
])
export const ModelOffIcon = createLucideIcon('ModelOff', [
  ['rect', { width: '10', height: '10', x: '7', y: '7', rx: '2', key: 'chip' }],
  ['path', { d: 'M10 3v2M14 3v2M10 19v2M14 19v2M3 10h2M3 14h2M19 10h2M19 14h2', key: 'pins' }],
  ['path', { d: 'm3 3 18 18', key: 'slash' }],
])
export const PdfIcon = createLucideIcon('Pdf', [
  ['path', { d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', key: 'sheet' }],
  ['path', { d: 'M14 3v5h5', key: 'fold' }],
  ['path', { d: 'M8.5 17c1.5-1 2.5-3 3-5 .5 2 1.5 4 3.5 5-2-.5-4.5-.5-6.5 0z', key: 'mark' }],
])
export const UncertainIcon = createLucideIcon('Uncertain', [
  ['circle', { cx: '12', cy: '12', r: '9', strokeDasharray: '3 3', key: 'ring' }],
  ['path', { d: 'M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 16.5v.01', key: 'mark' }],
])
export const CodeIcon = createLucideIcon('Code', [
  ['rect', { width: '7', height: '7', x: '3', y: '3', rx: '1', key: 'a' }],
  ['rect', { width: '7', height: '7', x: '14', y: '3', rx: '1', key: 'b' }],
  ['rect', { width: '7', height: '7', x: '3', y: '14', rx: '1', key: 'c' }],
  ['path', { d: 'M14 14h3v3M21 14v1M14 21h1M18 21h3v-3', key: 'dots' }],
])
export const ReadIcon = createLucideIcon('Read', [
  ['path', { d: 'M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2', key: 'frame' }],
  ['path', { d: 'M8 8h8M8 12h8M8 16h5', key: 'lines' }],
])
export const SourcesIcon = createLucideIcon('Sources', [
  ['path', { d: 'M4 4h5a2 2 0 0 1 2 2v14a2 2 0 0 0-2-2H4z', key: 'left' }],
  ['path', { d: 'M20 4h-5a2 2 0 0 0-2 2v14a2 2 0 0 1 2-2h5z', key: 'right' }],
  ['path', { d: 'M7 8h2M15 8h2', key: 'lines' }],
])
export const RecordIcon = createLucideIcon('Record', [
  ['path', { d: 'M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4', key: 'tray' }],
  ['path', { d: 'M12 3v11M8 10l4 4 4-4', key: 'in' }],
])
export const MarkingSchemeIcon = createLucideIcon('MarkingScheme', [
  ['path', { d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z', key: 'sheet' }],
  ['path', { d: 'M14 3v5h5', key: 'fold' }],
  ['path', { d: 'm8.5 12 1.5 1.5 2.5-3M8.5 17l1.5 1.5 2.5-3M15 12.5h1M15 17.5h1', key: 'ticks' }],
])
export const DistributionIcon = createLucideIcon('Distribution', [
  ['path', { d: 'M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z', key: 'box' }],
  ['path', { d: 'M7 9V4h10v5', key: 'paper' }],
  ['path', { d: 'M10 13h4', key: 'tape' }],
])
export const QuestionIcon = createLucideIcon('Question', [
  ['rect', { width: '18', height: '18', x: '3', y: '3', rx: '3', key: 'card' }],
  ['path', { d: 'M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17v.01', key: 'mark' }],
])
export const FamilyIcon = createLucideIcon('Family', [
  ['rect', { width: '10', height: '10', x: '2', y: '2', rx: '2', key: 'a' }],
  ['rect', { width: '10', height: '10', x: '12', y: '6', rx: '2', key: 'b' }],
  ['rect', { width: '10', height: '10', x: '6', y: '12', rx: '2', key: 'c' }],
])
export const NetworkSheetIcon = createLucideIcon('NetworkSheet', [
  ['rect', { width: '18', height: '16', x: '3', y: '4', rx: '2', key: 'sheet' }],
  ['path', { d: 'M3 9h18M3 14h18M9 4v16', key: 'grid' }],
  ['circle', { cx: '15.5', cy: '16.5', r: '1', key: 'dial' }],
])
export const RemoveIcon = createLucideIcon('Remove', [
  ['path', { d: 'M4 6h16M9 6V4h6v2', key: 'lid' }],
  ['path', { d: 'M6 6l1 14h10l1-14', key: 'bin' }],
  ['path', { d: 'M10 13h4', key: 'minus' }],
])
export const MessageIcon = createLucideIcon('Message', [
  ['path', { d: 'M21 12a8 8 0 0 1-11.5 7.2L4 20l1-4.5A8 8 0 1 1 21 12z', key: 'bubble' }],
  ['path', { d: 'm13 8-2.5 3.5 2 .5L11 16', key: 'crack' }],
])
export const CurriculumIcon = createLucideIcon('Curriculum', [
  ['path', { d: 'M8 21h10a3 3 0 0 0 3-3v-1H11v1a3 3 0 0 1-3 3zM8 21a3 3 0 0 1-3-3V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12', key: 'scroll' }],
  ['path', { d: 'M9 8h6M9 12h4', key: 'lines' }],
])
export const stageIcons = { author: AuthorIcon, compile: CompileIcon, detect: DetectIcon, recover: RecoverIcon }

/** One icon per scope a leak can be confirmed at, so the scope reads at a glance. */
export const scopeIcons: Record<Scope, LucideIcon> = { instance: QuestionIcon, family: FamilyIcon, paper: PaperIcon, batch: BatchIcon, storage_site: VaultIcon }
