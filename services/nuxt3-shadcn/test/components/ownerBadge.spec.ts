/**
 * What the owner looks like on screen (GitHub #444).
 *
 * `OwnerBadge` is the one component behind all four places an owner appears --
 * the recipe list and page, the batch list and page -- so these assertions
 * cover the wording everywhere at once.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import OwnerBadge from '@/components/OwnerBadge.vue'

const STUBS = { Icon: { name: 'Icon', template: '<i />' } }

const mountBadge = (props: Record<string, unknown>) =>
  mount(OwnerBadge, { props, global: { stubs: STUBS } })

describe('OwnerBadge', () => {
  it('shows the owner by name, never the id', () => {
    const badge = mountBadge({
      owner: { id: 2, username: 'alice', full_name: 'Alice Example' },
    })
    expect(badge.text()).toContain('Alice Example')
    // The id is what the brewer cannot resolve (`GET /users/` is admin-only),
    // so it must never be what gets rendered.
    expect(badge.text()).not.toContain('2')
  })

  it('reads "Unassigned" rather than rendering an empty space', () => {
    const badge = mountBadge({ owner: null })
    expect(badge.text()).toContain('Unassigned')
    // Not a zero and not a blank: the house rule about missing values.
    expect(badge.text().trim()).not.toBe('')
    expect(badge.text()).not.toContain('0')
  })

  it('marks an unowned row as muted rather than as an error', () => {
    // No owner is a normal state on every pre-#444 row, so it is italic and
    // muted, not red.
    const unowned = mountBadge({ owner: null })
    expect(unowned.html()).toContain('italic')

    const owned = mountBadge({
      owner: { id: 2, username: 'alice', full_name: 'Alice Example' },
    })
    expect(owned.html()).not.toContain('italic')
  })

  it('prefixes with "Owner:" only when asked', () => {
    const plain = mountBadge({ owner: null })
    expect(plain.text()).not.toContain('Owner:')

    const labelled = mountBadge({ owner: null, showLabel: true })
    expect(labelled.text()).toContain('Owner:')
  })
})
