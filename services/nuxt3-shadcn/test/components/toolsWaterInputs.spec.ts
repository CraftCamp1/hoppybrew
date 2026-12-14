/**
 * The two Water Adjust pieces of the Tools page with logic of their own (#66):
 * the ion boxes, which build their ids from a prefix, and the grain bill,
 * which edits malts in place and asks the page to add or remove one.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { reactive } from 'vue'
import WaterIonInputs from '@/components/tools/WaterIonInputs.vue'
import MashGristEditor from '@/components/tools/MashGristEditor.vue'

const profile = () =>
  reactive({
    calcium: 50,
    magnesium: 10,
    sodium: 15,
    chloride: 60,
    sulfate: 120,
    bicarbonate: 80,
  })

describe('WaterIonInputs', () => {
  it('keeps the ids and labels the page has always had', () => {
    const wrapper = mount(WaterIonInputs, {
      props: { title: 'Source Water Profile (ppm)', idPrefix: 'src', profile: profile() },
    })
    expect(wrapper.get('h3').text()).toBe('Source Water Profile (ppm)')
    const ids = wrapper.findAll('input').map((i) => i.attributes('id'))
    expect(ids).toEqual(['srcCa', 'srcMg', 'srcNa', 'srcCl', 'srcSO4', 'srcHCO3'])
    const labels = wrapper.findAll('label').map((l) => [l.attributes('for'), l.text()])
    expect(labels[4]).toEqual(['srcSO4', 'Sulfate (SO₄²⁻)'])
  })

  it('writes a typed number into the profile it was given', async () => {
    const water = profile()
    const wrapper = mount(WaterIonInputs, {
      props: { title: 'Target', idPrefix: 'tgt', profile: water },
    })
    await wrapper.get('#tgtCl').setValue('95')
    expect(water.chloride).toBe(95)
  })
})

describe('MashGristEditor', () => {
  const grist = () => reactive([{ name: 'Pilsner malt', weight_kg: 5, color: 3.5 }])

  it('edits the malt in place', async () => {
    const malts = grist()
    const wrapper = mount(MashGristEditor, { props: { grist: malts } })
    await wrapper.get('#mashMaltName0').setValue('Crystal 150')
    await wrapper.get('#mashMaltWeight0').setValue('0.4')
    expect(malts[0]).toEqual({ name: 'Crystal 150', weight_kg: 0.4, color: 3.5 })
  })

  it('asks the page to add a malt, and to remove the one clicked', async () => {
    const malts = reactive([
      { name: 'A', weight_kg: 1, color: 3 },
      { name: 'B', weight_kg: 1, color: 300 },
    ])
    const wrapper = mount(MashGristEditor, { props: { grist: malts } })
    const removes = wrapper.findAll('[data-testid="mash-malt-remove"]')
    expect(removes[1].attributes('aria-label')).toBe('Remove malt 2')
    await removes[1].trigger('click')
    await wrapper.get('[data-testid="mash-malt-add"]').trigger('click')
    expect(wrapper.emitted('remove')).toEqual([[1]])
    expect(wrapper.emitted('add')).toHaveLength(1)
  })
})
