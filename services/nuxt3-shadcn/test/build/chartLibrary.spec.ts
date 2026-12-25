/**
 * The chart library: Apache ECharts, loaded by the pages that draw a chart,
 * never by every page, and never from the network.
 *
 * Highcharts drew the fermentation and profile charts until #359 (licence
 * audit): it is proprietary, so it could not ship in a public release under
 * the project's licence. It was replaced with Apache ECharts (Apache-2.0).
 *
 * #325 still holds. `nuxt-highcharts` was once registered as a Nuxt module;
 * its plugin put the whole charting library into the entry chunk -- the
 * script every page downloads before it can show anything -- although
 * nothing rendered a chart through it. The components that draw charts now
 * import `lib/echarts.ts`, which registers only the parts they use from the
 * modular `echarts/core` entry, so the library travels only with those
 * components' pages and is tree-shaken to what they draw.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, posix } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { specGlobals } from '../utils/specGlobals'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

const sourceFiles = (directory: string): string[] =>
  readdirSync(join(frontendRoot, directory), { withFileTypes: true }).flatMap(
    (entry) => {
      const path = posix.join(directory, entry.name)
      if (entry.isDirectory()) return sourceFiles(path)
      return /\.(vue|ts|js)$/.test(entry.name) ? [path] : []
    }
  )

const FILES = [
  'components',
  'composables',
  'layouts',
  'lib',
  'middleware',
  'pages',
  'plugins',
].flatMap(sourceFiles)

const read = (file: string): string =>
  readFileSync(join(frontendRoot, file), 'utf8')

const manifest = JSON.parse(read('package.json')) as {
  dependencies: Record<string, string>
  devDependencies: Record<string, string>
}
const allDependencies = () => [
  ...Object.keys(manifest.dependencies),
  ...Object.keys(manifest.devDependencies),
]

/** Every module specifier a file imports from. */
const importsOf = (file: string): string[] =>
  [...read(file).matchAll(/(?:from|import)\s*\(?\s*['"]([^'"]+)['"]/g)].map((m) => m[1])

describe('Highcharts', () => {
  it('scans the app source (the file list is not empty)', () => {
    expect(FILES.length).toBeGreaterThan(100)
  })

  it('is not a dependency, nor its Nuxt module', () => {
    expect(allDependencies()).not.toContain('highcharts')
    expect(allDependencies()).not.toContain('nuxt-highcharts')
  })

  it('is imported nowhere', () => {
    const importers = FILES.filter((file) => importsOf(file).some((m) => /^(nuxt-)?highcharts(\/|$)/.test(m)))
    expect(importers).toEqual([])
  })

  it('is not registered as a Nuxt module', async () => {
    specGlobals.defineNuxtConfig = (config: unknown) => config
    const { default: config } = (await import('../../nuxt.config')) as {
      default: { modules?: unknown[] }
    }
    const modules = (config.modules ?? []).map((entry) =>
      Array.isArray(entry) ? entry[0] : entry
    )
    expect(modules.length).toBeGreaterThan(0)
    expect(modules).not.toContain('nuxt-highcharts')
  })

  it('has no user of the global component or helper its module installed', () => {
    // `<highchart>`, `<highstock>`, `<highmap>` and `$highcharts` only existed
    // while the module was registered; without it they render as nothing.
    const offenders = FILES.filter((file) =>
      /<high(chart|stock|map)\b|\$highcharts\b/.test(read(file))
    )
    expect(offenders).toEqual([])
  })
})

describe('Apache ECharts', () => {
  const echartsImporters = FILES.filter((file) => importsOf(file).some((m) => /^echarts(\/|$)/.test(m)))

  it('is a dependency of its own', () => {
    expect(Object.keys(manifest.dependencies)).toContain('echarts')
  })

  it('is imported in one place, from the modular entry points only', () => {
    // Not `import * as echarts from 'echarts'`: the full bundle carries every
    // chart type and component, and defeats tree-shaking.
    expect(echartsImporters).toEqual(['lib/echarts.ts'])
    const specifiers = importsOf('lib/echarts.ts').filter((m) => m.startsWith('echarts'))
    expect(specifiers.sort()).toEqual(['echarts/charts', 'echarts/components', 'echarts/core', 'echarts/renderers'])
  })

  it('travels with the components that draw charts, and nothing global', () => {
    // A value import, not `import type` (types vanish at build time).
    const users = FILES.filter((file) => /^import (?!type )[^\n]*from ['"][@~]\/lib\/echarts['"]/m.test(read(file)))
    expect(users.sort()).toEqual([
      'components/batch/FermentationTracker.vue',
      'components/batch/ProfileTemperatureChart.vue',
    ])
    // The option builders only take its types, which vanish at build time.
    for (const file of FILES.filter((f) => f.startsWith('composables/'))) {
      for (const line of read(file).split('\n').filter((l) => /from ['"][@~]\/lib\/echarts['"]/.test(l))) {
        expect(line, file).toMatch(/^import type /)
      }
    }
  })

  it('loads nothing from the network: no CDN, no remote maps or fonts', () => {
    const chartFiles = ['lib/echarts.ts', 'lib/chartParts.ts', ...FILES.filter((f) => /fermentationSeries|profileTemperatureChart|chartSurface|batchAnnotations/.test(f))]
    for (const file of chartFiles) expect(read(file), file).not.toMatch(/https?:\/\//)
  })
})
