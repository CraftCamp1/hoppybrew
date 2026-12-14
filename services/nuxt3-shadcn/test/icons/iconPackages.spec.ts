/**
 * One icon source, not three (#325).
 *
 * Every icon is `<Icon name="prefix:name">` from @nuxt/icon, whose glyphs are
 * bundled at build time (`nuxt.config.ts` -> `icon.clientBundle`).
 *
 * There used to be two more. `@heroicons/vue` was kept for four icons in one
 * file, the mash step designer. `lucide-vue-next` drew the icons of 29 files
 * as imported components, which put a second copy of many lucide glyphs
 * in the JS next to the iconify bundle, and gave the app two ways to write
 * the same icon. Both packages are gone, and this keeps either of them from
 * coming back by way of a pasted shadcn snippet (the shadcn-vue templates
 * import from lucide-vue-next by default).
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import MashStepDesigner from '@/components/mash/MashStepDesigner.vue'
import { mount } from '@vue/test-utils'
import { Icon } from '../stubs/nuxt-components'

const frontendRoot = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

const sourceFiles = (directory: string): string[] =>
  readdirSync(join(frontendRoot, directory), { withFileTypes: true }).flatMap(
    (entry) => {
      const path = join(directory, entry.name)
      if (entry.isDirectory()) return sourceFiles(path)
      return /\.(vue|ts|js)$/.test(entry.name) ? [path] : []
    }
  )

const FILES = [
  'components',
  'composables',
  'layouts',
  'middleware',
  'pages',
  'plugins',
].flatMap(sourceFiles)

describe('icon packages', () => {
  it('scans the app source (the file list is not empty)', () => {
    expect(FILES.length).toBeGreaterThan(100)
  })

  const importsFrom = (pattern: RegExp) =>
    FILES.filter((file) =>
      pattern.test(readFileSync(join(frontendRoot, file), 'utf8'))
    )

  it('imports no icon from @heroicons', () => {
    expect(importsFrom(/from\s+['"]@heroicons\//)).toEqual([])
  })

  it('imports no icon component from lucide-vue-next', () => {
    expect(importsFrom(/from\s+['"]lucide-vue-next['"]/)).toEqual([])
  })

  it('depends on neither @heroicons/vue nor lucide-vue-next', () => {
    const manifest = JSON.parse(
      readFileSync(join(frontendRoot, 'package.json'), 'utf8')
    )
    const deps = [
      ...Object.keys(manifest.dependencies),
      ...Object.keys(manifest.devDependencies),
    ]
    expect(deps).not.toContain('@heroicons/vue')
    expect(deps).not.toContain('lucide-vue-next')
  })

  it('fills an <Icon> through its shapes, not through the <svg>', () => {
    // A lucide-vue-next component put fill="none" on its <svg>, so a
    // `fill-current` class there won (CSS beats a presentation attribute) and
    // filled the glyph. The iconify glyph that <Icon> draws carries
    // fill="none" on each of its own shapes instead, which a class on the
    // <svg> cannot reach: the star stays an outline and no test notices. The
    // working form is the descendant variant, `[&_*]:fill-current`.
    const bare = /(^|[\s"'`])fill-[a-z]/
    const offenders = FILES.filter((file) => file.endsWith('.vue')).flatMap(
      (file) =>
        [
          ...readFileSync(join(frontendRoot, file), 'utf8').matchAll(
            /<Icon\b[\s\S]*?\/?>/g
          ),
        ]
          .filter((tag) => bare.test(tag[0]))
          .map((tag) => `${file}: ${tag[0].replace(/\s+/g, ' ')}`)
    )
    expect(offenders).toEqual([])
  })
})

describe('the mash step designer', () => {
  it('still draws its add, move and delete icons', async () => {
    const wrapper = mount(MashStepDesigner, {
      props: {
        modelValue: [
          { name: 'Mash In', type: 'Infusion', step_temp: 65, step_time: 60 },
          { name: 'Mash Out', type: 'Temperature', step_temp: 76, step_time: 10 },
        ],
      },
      global: { stubs: { Icon } },
    })

    const icons = wrapper
      .findAll('[data-icon]')
      .map((icon) => icon.attributes('data-icon'))
    const drawn = (name: string) =>
      icons.filter((icon) => icon === `lucide:${name}`).length

    expect(drawn('plus')).toBeGreaterThan(0)
    // One up, one down and one delete per step.
    expect(drawn('chevron-up')).toBe(2)
    expect(drawn('chevron-down')).toBe(2)
    expect(drawn('trash')).toBe(2)
  })
})
