/**
 * An AI answer as elements (see `composables/aiMarkdown.ts`). A render
 * function because spans nest; every string goes in as a text node.
 */
import { defineComponent, h, type VNode } from 'vue'
import { aiBlocks, type AiBlock, type AiSpan } from '@/composables/aiMarkdown'

function span(part: AiSpan): VNode | string | (VNode | string)[] {
  switch (part.kind) {
    case 'text':
      return part.text
    case 'code':
      return h('code', { class: 'rounded bg-muted px-1 font-mono text-[0.85em]' }, part.text)
    case 'bold':
      return h('strong', part.spans.map(span))
    case 'italic':
      return h('em', part.spans.map(span))
    case 'link': {
      const link = h(
        'a',
        {
          href: part.href,
          target: '_blank',
          rel: 'noopener noreferrer',
          class: 'underline break-all',
        },
        part.text
      )
      // Where it really goes, unless that is what it says already.
      if (part.text === part.href) return link
      return [link, h('span', { class: 'break-all text-xs text-muted-foreground' }, ` (${part.href})`)]
    }
  }
}

function block(part: AiBlock): VNode {
  switch (part.kind) {
    case 'rule':
      return h('hr', { class: 'border-border' })
    case 'code':
      return h(
        'pre',
        { class: 'overflow-x-auto rounded bg-muted p-2 font-mono text-xs', tabindex: '0' },
        part.text
      )
    case 'heading':
      return h('p', { class: 'font-semibold' }, part.spans.map(span))
    case 'quote':
      return h(
        'blockquote',
        { class: 'border-l-2 border-border pl-3 text-muted-foreground' },
        part.spans.map(span)
      )
    case 'list': {
      let number = part.start - 1
      return h(
        'ul',
        { class: 'space-y-1' },
        part.items.map((item) =>
          h('li', { class: 'flex gap-2', style: { paddingLeft: `${item.depth}rem` } }, [
            h(
              'span',
              { class: 'shrink-0 text-muted-foreground' },
              part.ordered && item.depth === 0 ? `${++number}.` : '•'
            ),
            h('span', { class: 'min-w-0' }, item.spans.map(span)),
          ])
        )
      )
    }
    default:
      return h('p', { class: 'whitespace-pre-line' }, part.spans.map(span))
  }
}

export default defineComponent({
  name: 'AiText',
  props: { text: { type: String, required: true } },
  setup(props) {
    return () => h('div', { class: 'space-y-2 break-words' }, aiBlocks(props.text).map(block))
  },
})
