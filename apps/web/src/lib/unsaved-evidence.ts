import { useSyncExternalStore } from 'react'

// A correction can be lost from controls outside the Forensics route. Keep a
// single client-side signal so the shell can protect it as well.
let dirty = false
const listeners = new Set<() => void>()

export function setUnsavedEvidence(value: boolean) {
  if (dirty === value) return
  dirty = value
  for (const listener of listeners) listener()
}

export function hasUnsavedEvidence() { return dirty }

export function useUnsavedEvidence() {
  return useSyncExternalStore(
    (listener) => { listeners.add(listener); return () => listeners.delete(listener) },
    () => dirty,
    () => false,
  )
}
