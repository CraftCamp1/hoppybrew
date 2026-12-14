/**
 * Settings > About (#357): the Liberapay link is a plain link -- it opens in
 * a new tab, sends no referrer, and the card loads nothing from Liberapay or
 * GitHub (no script, iframe or image).
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount, type VueWrapper } from '@vue/test-utils'
import AboutCard from '@/components/settings/AboutCard.vue'
import { PROJECT_LINKS } from '@/utils/projectLinks'

let wrapper: VueWrapper | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
})

describe('Settings About card', () => {
  it('shows the version and the AGPL licence', () => {
    ;(globalThis as Record<string, unknown>).useRuntimeConfig = vi.fn(() => ({
      public: { appVersion: '9.8.7' },
    }))
    wrapper = mount(AboutCard)
    expect(wrapper.text()).toContain('Version 9.8.7')
    expect(wrapper.text()).toContain('GNU AGPL v3.0')
  })

  it('the Liberapay link is a plain link that opens in a new tab', () => {
    wrapper = mount(AboutCard)
    const link = wrapper.get('[data-testid="settings-about-liberapay"]')
    expect(link.element.tagName).toBe('A')
    expect(link.attributes('href')).toBe(PROJECT_LINKS.liberapay)
    expect(link.attributes('href')).toMatch(/^https:\/\/liberapay\.com\//)
    expect(link.attributes('target')).toBe('_blank')
    expect(link.attributes('rel')).toBe('noopener noreferrer')
    expect(link.text()).toContain('Liberapay')
  })

  it('offers only Liberapay -- no Ko-fi or other donation site', () => {
    wrapper = mount(AboutCard)
    const hrefs = wrapper.findAll('a').map(a => a.attributes('href'))
    expect(hrefs.filter(h => !/^https:\/\/(liberapay\.com|github\.com)\//.test(h ?? ''))).toEqual([])
    expect(wrapper.text()).toContain('give once or regularly')
  })

  it('has a quiet "Support the project" section', () => {
    wrapper = mount(AboutCard)
    expect(wrapper.get('[data-testid="settings-about-support"]').text()).toContain('Support the project')
  })

  it('loads nothing from another site', () => {
    wrapper = mount(AboutCard)
    expect(wrapper.findAll('script, iframe, img, link')).toHaveLength(0)
  })
})
