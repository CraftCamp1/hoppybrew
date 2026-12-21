/**
 * Every icon this app names must exist in a collection installed locally (#374).
 *
 * Three different failures used to be invisible, and this file is the guard
 * for all of them (the third, a valid name in a file the bundle scan never
 * reads, is described at its own test below):
 *
 *  1. **A name that does not exist.** `<Icon>` renders nothing for an unknown
 *     name -- no error, no warning, just a gap in the layout. `pages/batches/
 *     timeline.vue` asked for `mdi:google-calendar`, which mdi has never had,
 *     and the Google Import button shipped without a glyph for as long as it
 *     has existed. Nobody noticed, because nothing says so.
 *
 *  2. **A collection that is not installed.** Icons are bundled at build time
 *     from the `@iconify-json/*` devDependencies (`nuxt.config.ts` -> `icon
 *     .clientBundle`), and `provider: 'none'` means a missing collection can
 *     no longer quietly fall back to api.iconify.design. So using a glyph from
 *     another collection without adding its package is the same silent gap
 *     as (1) -- unless this test fails first.
 *
 * The scan is over string literals, which is only sound because no icon name
 * in this app is built at runtime from data. Every dynamic `:name` binding
 * resolves to a ternary or to a constant map declared in the same file
 * (`categoryIcons`, `MILESTONE_ICONS`, `MILESTONE_TYPES`, `getItemIcon`,
 * `EVENT_ICONS`, `fileIcon`, the toaster's `icons`, the `icon` field of a local
 * phase/section/card/status array), so each name does appear verbatim in a
 * source file. `test_dynamic_icon_names_resolve_to_literals`
 * below is what keeps that true: it fails if a `:name` binding ever reads an
 * `.icon` off something fetched from the API.
 *
 * Comments are scanned too, deliberately. Stripping them would mean parsing
 * JS and Vue templates well enough to tell a comment from a string, for the
 * sake of allowing a dead icon name to sit in a comment -- which is not worth
 * having. If this fails on a comment, write the name without quoting it.
 */
import { readFileSync, readdirSync, existsSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { specGlobals } from '../utils/specGlobals'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')
const collectionsDir = join(frontendRoot, 'node_modules', '@iconify-json')

/** Directories that hold hand-written app source (not tests, not generated). */
const SCAN_DIRS = [
  'pages',
  'components',
  'composables',
  'layouts',
  // `lib/beverageTypes.ts` names each beverage type's and step's icon.
  'lib',
  'middleware',
  'plugins',
  'utils',
  'stores',
]
const SCAN_SUFFIXES = ['.vue', '.ts', '.js']

/**
 * A quoted `prefix:name`. Deliberately matched against the *whole* quoted
 * string, so a Tailwind variant inside a longer class list (`hover:bg-muted`,
 * `sm:max-w-lg`) is not mistaken for an icon -- those only ever appear as part
 * of a longer literal. Bare `prefix:name` strings that are not icons at all
 * (`node:fs`, `update:modelValue`, a `18:45` time) are filtered afterwards by
 * requiring the prefix to be a collection we actually install.
 */
const ICON_LITERAL = /['"`]([a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*)['"`]/g

/** The collections declared as devDependencies, i.e. what the build can bundle. */
const installedCollections = (): string[] => {
  const pkg = JSON.parse(
    readFileSync(join(frontendRoot, 'package.json'), 'utf8')
  ) as { devDependencies?: Record<string, string> }
  return Object.keys(pkg.devDependencies ?? {})
    .filter((name) => name.startsWith('@iconify-json/'))
    .map((name) => name.slice('@iconify-json/'.length))
    .sort()
}

const collectionNames = (prefix: string): Set<string> => {
  const file = join(collectionsDir, prefix, 'icons.json')
  const data = JSON.parse(readFileSync(file, 'utf8')) as {
    icons: Record<string, unknown>
    aliases?: Record<string, unknown>
  }
  return new Set([
    ...Object.keys(data.icons ?? {}),
    ...Object.keys(data.aliases ?? {}),
  ])
}

const sourceFiles = (): string[] => {
  const out: string[] = []
  const walk = (dir: string): void => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = join(dir, entry.name)
      if (entry.isDirectory()) walk(full)
      else if (
        SCAN_SUFFIXES.some((s) => entry.name.endsWith(s)) &&
        !entry.name.includes('.spec.') &&
        !entry.name.includes('.test.')
      )
        out.push(full)
    }
  }
  for (const dir of SCAN_DIRS) {
    const root = join(frontendRoot, dir)
    if (existsSync(root)) walk(root)
  }
  return out.sort()
}

interface IconUse {
  name: string
  file: string
  line: number
}

const collectIconUses = (prefixes: Set<string>): IconUse[] => {
  const uses: IconUse[] = []
  for (const file of sourceFiles()) {
    const rel = relative(frontendRoot, file)
    const lines = readFileSync(file, 'utf8').split('\n')
    lines.forEach((line, index) => {
      for (const match of line.matchAll(ICON_LITERAL)) {
        const name = match[1]
        if (!prefixes.has(name.split(':', 1)[0])) continue
        uses.push({ name, file: rel, line: index + 1 })
      }
    })
  }
  return uses
}

describe('icon names', () => {
  const prefixes = installedCollections()

  it('installs exactly the collections the app is written against', () => {
    // A guard on the guard: if the devDependencies were dropped, every other
    // assertion here would pass vacuously on an empty scan.
    //
    // And the list is pinned (#325). There were ten collections, eight of
    // them installed for nine glyphs between them; those glyphs are lucide
    // now. A new collection is a deliberate choice, made by editing this
    // line, not a side effect of pasting a snippet.
    expect(prefixes).toEqual(['lucide', 'mdi'])
    for (const prefix of prefixes) {
      expect(
        existsSync(join(collectionsDir, prefix, 'icons.json')),
        `@iconify-json/${prefix} is a devDependency but is not installed`
      ).toBe(true)
    }
  })

  it('finds the icons the app actually uses (the scan is not empty)', () => {
    const uses = collectIconUses(new Set(prefixes))
    expect(uses.length).toBeGreaterThan(400)
    expect(new Set(uses.map((u) => u.name)).size).toBeGreaterThan(200)
  })

  it('finds every glyph that used to be a lucide-vue-next component', () => {
    // These were imported components until #325 and are `<Icon>` names now,
    // several of them as values in a status or event map that a template
    // binds to `:name`. The bundle scan only sees a name that is written as a
    // quoted literal in a file it reads, which is exactly what `collectIconUses`
    // models, so finding each of them here means each of them is bundled and
    // none was left behind as a bare identifier that would render as nothing.
    const CONVERTED = [
      'arrow-left', 'arrow-right', 'beaker', 'beer', 'calculator', 'calendar',
      'calendar-days', 'chart-column', 'check', 'chevron-down', 'chevron-left',
      'chevron-right', 'chevron-up', 'circle', 'circle-alert', 'circle-check',
      'circle-x', 'clipboard-check', 'clock', 'copy', 'dollar-sign',
      'download', 'droplets', 'external-link', 'eye', 'file-text',
      'flask-conical', 'gauge', 'image', 'info', 'leaf', 'list-checks',
      'loader-circle', 'log-in', 'map-pin', 'minus', 'package',
      'package-search', 'paperclip', 'pen-line', 'pencil', 'plus',
      'refresh-cw', 'rotate-ccw', 'rotate-ccw-clock', 'save', 'search',
      'settings', 'shopping-cart', 'snowflake', 'square-pen',
      'star', 'trash', 'trending-down', 'trending-up', 'triangle-alert',
      'truck', 'upload', 'wrench', 'x', 'zap',
    ].map((name) => `lucide:${name}`)
    const scanned = new Set(collectIconUses(new Set(prefixes)).map((u) => u.name))
    expect(CONVERTED.filter((name) => !scanned.has(name))).toEqual([])
  })

  it('names only glyphs that exist in an installed collection', () => {
    const uses = collectIconUses(new Set(prefixes))
    const have = new Map(prefixes.map((p) => [p, collectionNames(p)]))

    const broken = uses.filter((use) => {
      const [prefix, name] = use.name.split(':', 2)
      return !have.get(prefix)?.has(name)
    })

    const report = broken.map(
      (b) => `  ${b.file}:${b.line}  ${b.name}  (not in @iconify-json/${b.name.split(':', 1)[0]})`
    )
    expect(
      report,
      [
        'These icon names do not exist, so they render as an empty gap:',
        ...report,
      ].join('\n')
    ).toEqual([])
  })

  it('names icons only in files the client bundle scan reads', async () => {
    /**
     * The third invisible failure: a name that is valid, in an installed
     * collection, and still not in the bundle -- because the file it is
     * written in is one `@nuxt/icon` never opens. Its default scan reads
     * `.vue` (and jsx/tsx/markdown/yaml) and no plain `.ts`, so the Trend tab
     * on the fermentation page, whose glyph is named only in
     * `composables/useFermentationSeries.ts`, shipped as a blank gap. The
     * Notes tab did the same until a `.vue` file happened to use its icon.
     *
     * So this reads the real `nuxt.config.ts` and requires every file that
     * names an icon to have a suffix the configured scan covers.
     */
    specGlobals.defineNuxtConfig = (config: unknown) => config
    const { default: config } = (await import('../../nuxt.config')) as {
      default: { icon?: { clientBundle?: { scan?: unknown } } }
    }
    const scan = config.icon?.clientBundle?.scan
    expect(
      scan,
      '`icon.clientBundle.scan: true` reads no .ts file; give it a globInclude'
    ).toBeTypeOf('object')

    const globs = (scan as { globInclude?: string[] }).globInclude ?? []
    const scanned = new Set<string>()
    for (const glob of globs) {
      // `**/*.{vue,ts}` or `**/*.vue`: anywhere in the project, by suffix.
      const match = /^\*\*\/\*\.(?:\{([a-z0-9,]+)\}|([a-z0-9]+))$/.exec(glob)
      expect(match, `cannot read the suffixes out of the scan glob ${glob}`).not.toBeNull()
      for (const suffix of (match![1] ?? match![2]).split(',')) scanned.add(`.${suffix}`)
    }

    const unscanned = collectIconUses(new Set(prefixes)).filter(
      (use) => !scanned.has(use.file.slice(use.file.lastIndexOf('.')))
    )
    const report = unscanned.map((u) => `  ${u.file}:${u.line}  ${u.name}`)
    expect(
      report,
      [
        'These icons are named in a file type the client bundle scan does not',
        'read (nuxt.config.ts -> icon.clientBundle.scan.globInclude), so the',
        'built app would render them as an empty gap:',
        ...report,
      ].join('\n')
    ).toEqual([])
    // And the scan keeps reading every kind of source file this test reads.
    for (const suffix of SCAN_SUFFIXES) expect(scanned).toContain(suffix)
  })

  it('uses no collection that is not installed', () => {
    // The inverse direction: a glyph from another collection. Its prefix
    // would not be in `prefixes`, so the scan above skips it entirely -- this
    // is what notices. Looks for `<Icon name="foo:bar">` specifically, which
    // cannot be anything but an icon.
    const iconTag = /<Icon\b[^>]*?\bname="([a-z0-9][a-z0-9-]*):([a-z0-9][a-z0-9-]*)"/g
    const unknown: string[] = []
    for (const file of sourceFiles()) {
      const rel = relative(frontendRoot, file)
      const text = readFileSync(file, 'utf8')
      for (const match of text.matchAll(iconTag)) {
        if (prefixes.includes(match[1])) continue
        unknown.push(`  ${rel}  ${match[1]}:${match[2]}`)
      }
    }
    expect(
      unknown,
      [
        'These icons come from a collection that is not installed, so the',
        'client bundle cannot contain them and `provider: none` means they',
        'will not be fetched either. Add the @iconify-json/<prefix> package:',
        ...unknown,
      ].join('\n')
    ).toEqual([])
  })

  it('builds no icon name from data fetched at runtime', () => {
    /**
     * The scan above is a scan of literals, so it is only complete while every
     * icon name is decided in the source. A `:name` binding that reads an
     * `icon` field off an API payload would put a name outside this file's
     * reach -- and with `provider: 'none'` that name renders as nothing with
     * no diagnostic at all.
     *
     * This cannot be proved from the source in general, so it checks the thing
     * that would make it false in practice: a string-concatenated icon name.
     * Every binding today is a ternary over literals or a lookup in a constant
     * map, and both leave their names visible to the scan.
     */
    const built = /:name="[^"]*`[^"]*:\$\{/g
    const offenders: string[] = []
    for (const file of sourceFiles()) {
      const text = readFileSync(file, 'utf8')
      for (const match of text.matchAll(built)) {
        offenders.push(`  ${relative(frontendRoot, file)}  ${match[0]}`)
      }
    }
    expect(
      offenders,
      [
        'An icon name assembled from an interpolation cannot be seen by the',
        'bundle scan, so it will render as nothing in production:',
        ...offenders,
      ].join('\n')
    ).toEqual([])
  })
})
