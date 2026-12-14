/**
 * A `<Label for>` names the `<Checkbox id>` it points at (#499).
 *
 * The Checkbox wraps its <input> in a <label>, and `id` used to fall through
 * to that wrapper. "Low inventory only" on Manage Inventory --
 * `<Checkbox id="low-stock">` beside `<Label for="low-stock">` -- therefore
 * pointed `for` at a <label>, which labels nothing, and the box had no
 * accessible name. The same pairing is used for eight other boxes.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent, ref } from 'vue'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'

const LowStockFilter = defineComponent({
  components: { Checkbox, UiLabel: Label },
  setup: () => ({ lowStockOnly: ref(false) }),
  template: `<div>
    <Checkbox v-model:checked="lowStockOnly" id="low-stock" />
    <UiLabel for="low-stock">Low inventory only</UiLabel>
  </div>`,
})

describe('Checkbox id', () => {
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('is on the input, so the Label names the checkbox', () => {
    const wrapper = mount(LowStockFilter, { attachTo: document.body })

    const input = wrapper.get<HTMLInputElement>('input[type="checkbox"]').element
    expect(input.id).toBe('low-stock')
    // Only one element carries the id.
    expect(document.querySelectorAll('#low-stock')).toHaveLength(1)

    const label = wrapper.get<HTMLLabelElement>('label[for="low-stock"]').element
    expect(label.control).toBe(input)
    expect(Array.from(input.labels ?? []).map((l) => l.textContent?.trim())).toContain(
      'Low inventory only'
    )
  })

  it('still toggles through v-model:checked', async () => {
    const wrapper = mount(LowStockFilter, { attachTo: document.body })

    await wrapper.get('input[type="checkbox"]').setValue(true)

    expect((wrapper.vm as any).lowStockOnly).toBe(true)
  })

  it('renders no id at all when none is given', () => {
    const wrapper = mount(Checkbox)

    expect(wrapper.get('input').attributes('id')).toBeUndefined()
    expect(wrapper.attributes('id')).toBeUndefined()
  })
})
