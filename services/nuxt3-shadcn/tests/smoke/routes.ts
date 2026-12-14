/**
 * Route discovery for the smoke sweep (issue #364).
 *
 * The list of routes is derived from the `pages/` tree instead of being
 * hand-maintained, so a page added later is swept without anyone remembering
 * to register it. The mapping mirrors Nuxt's file-system router:
 *
 *   pages/index.vue          -> /
 *   pages/tools.vue          -> /tools
 *   pages/products/index.vue -> /products
 *   pages/library/videos/index.vue -> /library/videos
 *
 * A page file and a directory of the same name (e.g. `beer-styles.vue` plus
 * `beer-styles/index.vue`) both resolve to the same path; duplicates are
 * collapsed.
 *
 * Routes with a dynamic segment (`[id]`, `[...slug]`) are reported separately
 * and NOT swept: a meaningful id has to come from real data, which this
 * backend-free sweep does not have. They are returned so the spec can print
 * what it is not covering.
 */
import { readdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const pagesDir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'pages')

export interface DiscoveredRoutes {
  /** Routes with no dynamic segment, sorted. */
  staticRoutes: string[]
  /** Routes containing at least one dynamic segment, sorted. */
  dynamicRoutes: string[]
}

const toRoutePath = (segments: string[], file: string): string => {
  const name = file.replace(/\.vue$/, '')
  const parts = name === 'index' ? segments : [...segments, name]
  return parts.length ? `/${parts.join('/')}` : '/'
}

const collect = (
  dir: string,
  segments: string[],
  found: Set<string>
): void => {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      collect(join(dir, entry.name), [...segments, entry.name], found)
    } else if (entry.name.endsWith('.vue')) {
      found.add(toRoutePath(segments, entry.name))
    }
  }
}

export const discoverRoutes = (): DiscoveredRoutes => {
  const found = new Set<string>()
  collect(pagesDir, [], found)

  const all = [...found].sort()
  return {
    staticRoutes: all.filter((route) => !route.includes('[')),
    dynamicRoutes: all.filter((route) => route.includes('[')),
  }
}
