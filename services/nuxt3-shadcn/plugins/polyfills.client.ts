// Polyfills for Node.js modules in browser
import { Buffer } from 'buffer'

// The globals Node code expects, set on objects whose types do not declare them.
type NodeGlobals = { global?: unknown; Buffer?: unknown; process?: unknown }

// Make global available
if (typeof global === 'undefined') {
  ;(globalThis as unknown as NodeGlobals).global = globalThis
}

// Make Buffer available globally
if (typeof window !== 'undefined') {
  const nodeWindow = window as unknown as NodeGlobals
  nodeWindow.Buffer = Buffer
  nodeWindow.global = window
  nodeWindow.process = { env: {} }
}

export default defineNuxtPlugin(() => {
  // Plugin setup - polyfills are loaded
})
