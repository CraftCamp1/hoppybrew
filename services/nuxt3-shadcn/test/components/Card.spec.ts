import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import Card from '@/components/ui/card/Card.vue'

describe('Card.vue', () => {
  it('renders card content correctly', () => {
    const wrapper = mount(Card, {
      slots: {
        default: '<div>Test Card Content</div>',
      },
    })

    expect(wrapper.text()).toContain('Test Card Content')
  })

  it('applies custom classes when provided', () => {
    const wrapper = mount(Card, {
      props: {
        class: 'custom-card-class',
      },
    })

    expect(wrapper.classes()).toContain('custom-card-class')
  })
})
