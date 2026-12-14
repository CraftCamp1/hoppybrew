/**
 * The Switch exists and toggles its model (#591).
 *
 * Edit Supplier, Configure Scraper and both product forms used <Switch> for
 * their Active / In stock toggles, but components/ui had no Switch, so
 * nothing rendered and the flag could not be changed.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, nextTick, ref } from 'vue'
import { Switch } from '@/components/ui/switch'
import { Label } from '@/components/ui/label'

function host(template: string, initial = true) {
  const active = ref(initial)
  const Host = defineComponent({
    components: { UiSwitch: Switch, UiLabel: Label },
    setup: () => ({ active }),
    template,
  })
  const wrapper = mount(Host, { attachTo: document.body })
  return { wrapper, active }
}

const button = () => document.querySelector<HTMLButtonElement>('button[role="switch"]')!

describe('Switch', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('renders a switch that shows the bound state', () => {
    host('<UiSwitch id="config-active" v-model:checked="active" />')
    expect(button()).toBeTruthy()
    expect(button().id).toBe('config-active')
    expect(button().getAttribute('aria-checked')).toBe('true')
    expect(button().dataset.state).toBe('checked')
  })

  it('toggles v-model:checked on click (Configure Scraper, product forms)', async () => {
    const { active } = host('<UiSwitch id="in_stock" v-model:checked="active" />')
    button().click()
    await nextTick()
    expect(active.value).toBe(false)
    expect(button().getAttribute('aria-checked')).toBe('false')
    button().click()
    await nextTick()
    expect(active.value).toBe(true)
  })

  it('works with :checked + @update:checked (Edit Supplier)', async () => {
    const { active } = host(
      '<UiSwitch id="edit-active" :checked="active" @update:checked="active = $event" />',
      false
    )
    expect(button().getAttribute('aria-checked')).toBe('false')
    button().click()
    await nextTick()
    expect(active.value).toBe(true)
    expect(button().dataset.state).toBe('checked')
  })

  it('works with a plain v-model', async () => {
    const { active } = host('<UiSwitch v-model="active" />')
    button().click()
    await nextTick()
    expect(active.value).toBe(false)
  })

  it('follows the model when the caller changes it', async () => {
    const { active } = host('<UiSwitch v-model:checked="active" />')
    active.value = false
    await nextTick()
    expect(button().getAttribute('aria-checked')).toBe('false')
  })

  it('does not toggle when disabled', async () => {
    const { active } = host('<UiSwitch v-model:checked="active" disabled />')
    button().click()
    await nextTick()
    expect(active.value).toBe(true)
  })

  it('is named by its Label and keeps its own state when unbound', async () => {
    host('<div><UiSwitch id="lonely" /><UiLabel for="lonely">Active</UiLabel></div>')
    expect(button().getAttribute('aria-checked')).toBe('false')
    document.querySelector<HTMLLabelElement>('label[for="lonely"]')!.click()
    await nextTick()
    expect(button().getAttribute('aria-checked')).toBe('true')
  })
})
