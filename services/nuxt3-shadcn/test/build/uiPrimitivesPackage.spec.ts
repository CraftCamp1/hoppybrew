/**
 * One headless-primitives library, not two (#325).
 *
 * Every shadcn component here is built on `radix-vue`, except that the
 * tooltip and the collapsible (the sidebar's groups) had been generated
 * against its successor, `reka-ui`. The two are the same primitives under two
 * names, so the browser downloaded a second copy of the shared machinery
 * (popper, presence, dismissable layer, ...) for seven small wrapper files.
 * Those import `radix-vue` now and `reka-ui` is no longer installed.
 *
 * Moving the whole app to `reka-ui` is the other way to get to one library;
 * whichever way it goes, it should be one. This fails if a generated
 * component brings the second one back.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join, posix } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { h } from 'vue'

import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'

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
  'middleware',
  'pages',
  'plugins',
].flatMap(sourceFiles)

const importsFrom = (library: string): string[] => {
  const pattern = new RegExp(`from\\s+['"]${library}['"]`)
  return FILES.filter((file) =>
    pattern.test(readFileSync(join(frontendRoot, file), 'utf8'))
  )
}

describe('headless UI primitives', () => {
  it('all come from radix-vue', () => {
    expect(importsFrom('radix-vue').length).toBeGreaterThan(30)
    expect(importsFrom('reka-ui')).toEqual([])
  })

  it('include the tooltip and the collapsible', () => {
    const users = importsFrom('radix-vue')
    expect(users).toContain('components/ui/tooltip/TooltipContent.vue')
    expect(users).toContain('components/ui/collapsible/Collapsible.vue')
  })

  it('leave reka-ui out of the dependencies', () => {
    const manifest = JSON.parse(
      readFileSync(join(frontendRoot, 'package.json'), 'utf8')
    )
    expect(Object.keys(manifest.dependencies)).toContain('radix-vue')
    expect(Object.keys(manifest.dependencies)).not.toContain('reka-ui')
    expect(Object.keys(manifest.devDependencies)).not.toContain('reka-ui')
  })
})

describe('the collapsible, on radix-vue', () => {
  const mountGroup = (open: boolean) =>
    mount({
      render: () =>
        h(Collapsible, { open }, () => [
          h(CollapsibleTrigger, () => 'Profiles'),
          h(CollapsibleContent, () => h('a', { href: '/profiles' }, 'Overview')),
        ]),
    })

  it('shows its content when open', async () => {
    const wrapper = mountGroup(true)
    await flushPromises()
    expect(wrapper.find('button').attributes('data-state')).toBe('open')
    expect(wrapper.find('a[href="/profiles"]').exists()).toBe(true)
  })

  it('hides its content when closed', async () => {
    const wrapper = mountGroup(false)
    await flushPromises()
    expect(wrapper.find('button').attributes('data-state')).toBe('closed')
    expect(wrapper.find('a[href="/profiles"]').exists()).toBe(false)
  })

  it('hands the open state to its slot', () => {
    const seen: boolean[] = []
    mount({
      render: () =>
        h(
          Collapsible,
          { open: true },
          {
            default: ({ open }: { open: boolean }) => {
              seen.push(open)
              return h('span')
            },
          }
        ),
    })
    expect(seen).toContain(true)
  })
})
