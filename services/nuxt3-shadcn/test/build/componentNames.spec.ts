/**
 * Every component a template names is one the app has.
 *
 * Vue does not stop at a name it does not know: it writes an empty
 * `<profiletemperaturechart>` into the page and a warning in a log nobody
 * reads. The charts of the mash and fermentation cards were missing from
 * Planning like that, because Nuxt registers them as `BatchProfile...`.
 *
 * A name is known when the file imports it, or when Nuxt registers it: those
 * names come from the file Nuxt writes for the type check.
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const registry = join(root, '.nuxt', 'components.d.ts')
const BUILT_IN = ['Transition', 'TransitionGroup', 'KeepAlive', 'Teleport', 'Suspense']

const vueFiles = (directory: string): string[] =>
  readdirSync(join(root, directory), { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name)
    return entry.isDirectory() ? vueFiles(path) : path.endsWith('.vue') ? [path] : []
  })

describe('the names of components in templates', () => {
  it.skipIf(!existsSync(registry))('are all imported or registered', () => {
    const registered = new Set(
      [...readFileSync(registry, 'utf8').matchAll(/(?:const |['"]?)([A-Z]\w+)['"]?\s*:/g)].map((found) => found[1])
    )
    expect(registered.has('BatchMashProfileCard')).toBe(true)

    const files = ['app.vue', 'error.vue', ...['components', 'layouts', 'pages'].flatMap(vueFiles)]
    const unknown = files.flatMap((file) => {
      const source = readFileSync(join(root, file), 'utf8')
      const scripts = [...source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)].map((found) => found[1]).join('\n')
      const template = source.replace(/<(script|style)\b[\s\S]*?<\/\1>/g, '').replace(/<!--[\s\S]*?-->/g, '')
      const names = new Set([...template.matchAll(/<([A-Z]\w*)/g)].map((found) => found[1]!))
      return [...names]
        .filter((name) => !BUILT_IN.includes(name) && !registered.has(name) && !new RegExp(`\\b${name}\\b`).test(scripts))
        .map((name) => `${file}: <${name}>`)
    })
    expect(unknown).toEqual([])
  })
})
