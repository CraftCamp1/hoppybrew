/**
 * Stand-in for Nuxt's `#components` virtual module, for plain vitest.
 *
 * Nuxt generates `#components` at build time from the auto-import scan, so a
 * component that does `import { Icon } from '#components'` cannot be mounted
 * in vitest without it -- the import fails to resolve and the whole spec file
 * errors out before a single test runs. Same situation as the `~` alias
 * already in `vitest.config.ts`, which exists because shadcn components import
 * `~/lib/utils`.
 *
 * Deliberately minimal: these render nothing and assert nothing. A spec that
 * cares what an icon looks like is testing Nuxt, not this app.
 */
import { defineComponent, h } from 'vue'

/** `<Icon name="mdi:bottle-wine" />` -- renders the name, swallows the rest. */
export const Icon = defineComponent({
  name: 'IconStub',
  props: { name: { type: String, default: '' } },
  setup: (props) => () => h('span', { 'data-icon': props.name }),
})

/** `<NuxtLink to="/x">` -- an anchor, so link text stays findable. */
export const NuxtLink = defineComponent({
  name: 'NuxtLinkStub',
  props: { to: { type: [String, Object], default: '' } },
  setup: (props, { slots }) =>
    () => h('a', { href: typeof props.to === 'string' ? props.to : '' }, slots.default?.()),
})
