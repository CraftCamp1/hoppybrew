/**
 * An AI answer as text with a little Markdown (composables/aiMarkdown.ts and
 * components/ai/AiText.ts). What matters is what it does not do: no HTML from
 * the answer, nothing that loads by itself, no link that hides where it goes.
 */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AiText from '@/components/ai/AiText'
import { aiBlocks, aiSpans } from '@/composables/aiMarkdown'

const render = (text: string) => mount(AiText, { props: { text } })

describe('the small Markdown of an answer', () => {
  it('knows paragraphs, headings, lists, code and emphasis', () => {
    const wrapper = render(
      '## Mash\n\nHold at **66 °C** for *60* minutes.\nThen `sparge`.\n\n1. Heat\n   - slowly\n2. Stir\n\n> Rest\n\n---\n\n```\na < b\n```'
    )
    expect(wrapper.find('strong').text()).toBe('66 °C')
    expect(wrapper.find('em').text()).toBe('60')
    expect(wrapper.find('code').text()).toBe('sparge')
    expect(wrapper.find('pre').text()).toBe('a < b')
    expect(wrapper.find('blockquote').text()).toBe('Rest')
    expect(wrapper.find('hr').exists()).toBe(true)
    expect(wrapper.findAll('li').map((li) => li.text())).toEqual(['1.Heat', '•slowly', '2.Stir'])
  })

  it('shows HTML as the characters it is', () => {
    const wrapper = render('<img src=x onerror=alert(1)> <script>alert(1)</script>\n\n- <b>no</b>')
    expect(wrapper.find('img, script, b').exists()).toBe(false)
    expect(wrapper.text()).toContain('<img src=x onerror=alert(1)>')
  })

  it('turns an image into a link and loads nothing', () => {
    const wrapper = render('![a cat](https://evil.example/pixel.png?data=1)')
    expect(wrapper.find('img').exists()).toBe(false)
    expect(wrapper.find('a').attributes('href')).toBe('https://evil.example/pixel.png?data=1')
  })

  it('shows where a link really goes', () => {
    const wrapper = render('[https://bank.example](https://evil.example/x) and https://a.example/b.')
    expect(wrapper.text()).toBe(
      'https://bank.example (https://evil.example/x) and https://a.example/b.'
    )
    const links = wrapper.findAll('a')
    expect(links.map((a) => a.attributes('href'))).toEqual([
      'https://evil.example/x',
      'https://a.example/b',
    ])
    expect(links[0]!.attributes('rel')).toContain('noopener')
    // A host name in look-alike letters is shown the way the browser reads it.
    expect(render('[x](https://аpple.example/)').text()).toContain('xn--')
  })

  it.each(['javascript:alert(1)', 'data:text/html,x', 'JaVaScRiPt:alert(1)', '/recipes/1', '//evil.example'])(
    'makes no link of %s',
    (address) => {
      const wrapper = render(`[click](${address})`)
      expect(wrapper.find('a').exists()).toBe(false)
      expect(wrapper.text()).toContain(address)
    }
  )

  it('keeps a table readable and copes with a half-written answer', () => {
    expect(aiBlocks('| a | b |\n|---|---|\n| 1 | 2 |')).toEqual([
      { kind: 'code', text: '| a | b |\n|---|---|\n| 1 | 2 |' },
    ])
    expect(aiBlocks('```\nstill writ')).toEqual([{ kind: 'code', text: 'still writ' }])
    expect(aiSpans('**not closed')).toEqual([{ kind: 'text', text: '**not closed' }])
    expect(aiSpans('5 * 3 * 2 and snake_case_name')).toEqual([
      { kind: 'text', text: '5 * 3 * 2 and snake_case_name' },
    ])
  })

  it.each(['**a', '[', '*a ', '_a ', '`', '![](', '[a](('])('is quick with a wall of %s', (piece) => {
    const started = performance.now()
    aiBlocks(piece.repeat(60_000 / piece.length))
    aiSpans(piece.repeat(3_900 / piece.length))
    expect(performance.now() - started).toBeLessThan(500)
  })
})
