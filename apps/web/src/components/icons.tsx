import { createLucideIcon } from 'lucide-react'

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

export const stageIcons = { author: AuthorIcon, compile: CompileIcon, detect: DetectIcon, recover: RecoverIcon }
