/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** `mock` swaps the browser model for a labelled placeholder host. Set only by the Playwright build. */
  readonly VITE_LOCAL_AI_HOST?: 'mock'
}
