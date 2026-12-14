/**
 * The shared Select shows and returns numeric values (#589).
 *
 * radix-vue matches the selected item with `===` on strings, and SelectItem
 * passed `String(value)`, so a Select bound to a number (supplier id, batch
 * id) never showed its value. The wrapper now hands radix strings on both
 * sides and emits a pick in the picked item's own type. Callers that bind
 * strings themselves (the shopping-list dialogs of #581) keep working.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { defineComponent, nextTick, ref, type Ref } from 'vue'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { createSelectValueRegistry, fromSelectKey } from '@/components/ui/select/selectValue'

const SUPPLIERS = [
  { id: 1, name: 'Malt Shop' },
  { id: 2, name: 'Hop Farm' },
  { id: 10, name: 'Yeast Lab' },
]

function mountPicker<T>(initial: T, itemValue: (s: (typeof SUPPLIERS)[number]) => string | number) {
  const model = ref(initial) as Ref<T>
  const picked: unknown[] = []
  const Host = defineComponent({
    components: { UiSelect: Select, SelectContent, SelectItem, SelectTrigger, SelectValue },
    setup: () => ({ model, suppliers: SUPPLIERS, itemValue, onPick: (v: unknown) => picked.push(v) }),
    template: `
      <UiSelect v-model="model" @update:model-value="onPick">
        <SelectTrigger data-testid="trigger"><SelectValue placeholder="Select supplier" /></SelectTrigger>
        <SelectContent>
          <SelectItem v-for="s in suppliers" :key="s.id" :value="itemValue(s)">{{ s.name }}</SelectItem>
        </SelectContent>
      </UiSelect>`,
  })
  const wrapper = mount(Host, { attachTo: document.body, global: { stubs: { Icon: true } } })
  return { wrapper, model, picked }
}

const triggerText = (wrapper: VueWrapper) => wrapper.get('[data-testid="trigger"]').text()

async function pick(wrapper: VueWrapper, name: string) {
  // Open with the keyboard (jsdom has no real pointer), then choose the item.
  await wrapper.get('[data-testid="trigger"]').trigger('keydown', { key: 'Enter' })
  await flushPromises()
  const option = Array.from(document.querySelectorAll<HTMLElement>('[role="option"]')).find(
    (el) => el.textContent?.trim() === name
  )
  expect(option, `option ${name}`).toBeTruthy()
  option!.dispatchEvent(new Event('pointerup', { bubbles: true }))
  await flushPromises()
  await nextTick()
}

describe('Select with numeric values', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('shows the item whose numeric value is the model', async () => {
    const { wrapper } = mountPicker<number>(2, (s) => s.id)
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Hop Farm')
  })

  it('shows the placeholder for null', async () => {
    const { wrapper } = mountPicker<number | null>(null, (s) => s.id)
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Select supplier')
  })

  it('emits a number for a numeric item and then shows it', async () => {
    const { wrapper, model, picked } = mountPicker<number | null>(null, (s) => s.id)
    await flushPromises()
    await pick(wrapper, 'Yeast Lab')
    expect(model.value).toBe(10)
    expect(picked).toEqual([10])
    expect(triggerText(wrapper)).toBe('Yeast Lab')
  })

  it('follows the model when the caller changes it', async () => {
    const { wrapper, model } = mountPicker<number>(1, (s) => s.id)
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Malt Shop')
    model.value = 10
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Yeast Lab')
  })

  it('still works for callers that bind strings (#581 workaround)', async () => {
    const { wrapper, model } = mountPicker<string>('2', (s) => String(s.id))
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Hop Farm')
    await pick(wrapper, 'Malt Shop')
    expect(model.value).toBe('1')
  })

  it('shows the placeholder for an empty string', async () => {
    const { wrapper } = mountPicker<string>('', (s) => String(s.id))
    await flushPromises()
    expect(triggerText(wrapper)).toBe('Select supplier')
  })
})

describe('fromSelectKey', () => {
  it('returns the registered value in its own type', () => {
    const registry = createSelectValueRegistry()
    registry.register(5)
    registry.register('none')
    expect(fromSelectKey('5', registry, null)).toBe(5)
    expect(fromSelectKey('none', registry, 5)).toBe('none')
  })

  it('falls back to a number only when the model is a number', () => {
    const registry = createSelectValueRegistry()
    expect(fromSelectKey('7', registry, 3)).toBe(7)
    expect(fromSelectKey('7', registry, '3')).toBe('7')
    expect(fromSelectKey('abc', registry, 3)).toBe('abc')
  })

  it('forgets an item once it unregisters', () => {
    const registry = createSelectValueRegistry()
    const unregister = registry.register(5)
    unregister()
    expect(fromSelectKey('5', registry, null)).toBe('5')
  })
})
