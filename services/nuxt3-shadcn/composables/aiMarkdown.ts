/**
 * The small part of Markdown an AI answer is shown with.
 *
 * An answer is text from outside: the model may repeat what a shared recipe or
 * a note told it to say. It is never given to `v-html`. This splits it into
 * blocks and spans, and `components/ai/AiText.ts` renders those as elements
 * with text in them, so HTML in an answer is shown as the characters it is.
 *
 * Bold, italics, code, headings, lists, quotes and links; nothing that loads
 * anything. An image becomes a link to it. A link goes through `safeExternalUrl`
 * and always shows the address it really goes to, whatever its text says.
 */
import { safeExternalUrl } from '@/lib/safeUrl'

export type AiSpan =
  | { kind: 'text' | 'code'; text: string }
  | { kind: 'bold' | 'italic'; spans: AiSpan[] }
  | { kind: 'link'; text: string; href: string }

export type AiBlock =
  | { kind: 'paragraph' | 'heading' | 'quote'; spans: AiSpan[] }
  | { kind: 'list'; ordered: boolean; start: number; items: { depth: number; spans: AiSpan[] }[] }
  | { kind: 'code'; text: string }
  | { kind: 'rule' }

/** A longer line is shown as it is: the patterns below look ahead. */
const MAX_LINE = 4000

const SPAN = new RegExp(
  [
    '`([^`]+)`', // 1 code
    String.raw`!?\[([^\]]*)\]\(\s*<?([^()\s<>]+(?:\([^()\s]*\)[^()\s<>]*)*)>?(?:\s+"[^"]*")?\s*\)`, // 2, 3 link
    String.raw`(https?:\/\/[^\s<>"'\`]+)`, // 4 bare address
    String.raw`\*\*(?=\S)([^*]+(?:\*[^*]+\*[^*]*)?)\*\*`, // 5 bold
    String.raw`(?<![\w*])\*(?=[^\s*])([^*]+)\*(?![\w*])`, // 6 italic
    String.raw`(?<!\w)__(?=\S)([^_]+)__(?!\w)`, // 7 bold
    String.raw`(?<!\w)_(?=[^\s_])([^_]+)_(?!\w)`, // 8 italic
  ].join('|'),
  'g'
)
const TRAILING_PUNCTUATION = /[.,;:!?)\]}'"*_]+$/

/** The address as the browser will go to it (an odd host name in punycode). */
function realAddress(value: string): string | undefined {
  const safe = safeExternalUrl(value)
  return safe ? new URL(safe).href : undefined
}

export function aiSpans(line: string): AiSpan[] {
  if (line.length > MAX_LINE) return [{ kind: 'text', text: line }]
  const spans: AiSpan[] = []
  const pushText = (text: string) => {
    if (!text) return
    const last = spans[spans.length - 1]
    if (last?.kind === 'text') last.text += text
    else spans.push({ kind: 'text', text })
  }
  let cursor = 0
  for (const match of line.matchAll(SPAN)) {
    const start = match.index ?? 0
    pushText(line.slice(cursor, start))
    cursor = start + match[0].length
    const [whole, code, linkText, linkTarget, bare, bold, italic, bold2, italic2] = match
    if (code !== undefined) {
      spans.push({ kind: 'code', text: code })
    } else if (linkTarget !== undefined) {
      const href = realAddress(linkTarget)
      if (href) spans.push({ kind: 'link', text: linkText?.trim() || href, href })
      else pushText(whole)
    } else if (bare !== undefined) {
      const url = bare.replace(TRAILING_PUNCTUATION, '')
      const href = realAddress(url)
      if (href) spans.push({ kind: 'link', text: href, href })
      else pushText(url)
      cursor = start + url.length
    } else if (bold !== undefined || bold2 !== undefined) {
      spans.push({ kind: 'bold', spans: aiSpans(bold ?? bold2 ?? '') })
    } else {
      spans.push({ kind: 'italic', spans: aiSpans(italic ?? italic2 ?? '') })
    }
  }
  pushText(line.slice(cursor))
  return spans
}

const ITEM = /^(\s*)(?:([-*+•])|(\d{1,4})[.)])\s+(.*)$/

export function aiBlocks(text: string): AiBlock[] {
  const blocks: AiBlock[] = []
  let paragraph: string[] = []
  const flush = () => {
    if (paragraph.length) blocks.push({ kind: 'paragraph', spans: aiSpans(paragraph.join('\n')) })
    paragraph = []
  }
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i] ?? ''
    const fence = /^\s*(```|~~~)/.exec(line)
    if (fence) {
      flush()
      const code: string[] = []
      // An answer still being written has no closing fence yet.
      while (++i < lines.length && !lines[i]?.trimStart().startsWith(fence[1] ?? '```')) {
        code.push(lines[i] ?? '')
      }
      blocks.push({ kind: 'code', text: code.join('\n') })
      continue
    }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      // A table: kept in columns, as typed, in a box that scrolls.
      flush()
      const last = blocks[blocks.length - 1]
      const rows = [line.trim()]
      while (/^\s*\|/.test(lines[i + 1] ?? '')) rows.push((lines[++i] ?? '').trim())
      if (last?.kind === 'code' && rows.length === 1) last.text += `\n${rows[0]}`
      else blocks.push({ kind: 'code', text: rows.join('\n') })
      continue
    }
    if (!line.trim()) {
      flush()
      continue
    }
    if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line)) {
      flush()
      blocks.push({ kind: 'rule' })
      continue
    }
    const heading = /^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$/.exec(line)
    if (heading) {
      flush()
      blocks.push({ kind: 'heading', spans: aiSpans(heading[1] ?? '') })
      continue
    }
    const quote = /^\s{0,3}>\s?(.*)$/.exec(line)
    if (quote) {
      flush()
      blocks.push({ kind: 'quote', spans: aiSpans(quote[1] ?? '') })
      continue
    }
    const item = ITEM.exec(line)
    if (item) {
      flush()
      const ordered = item[3] !== undefined
      const depth = Math.min(3, Math.floor((item[1] ?? '').replace(/\t/g, '  ').length / 2))
      const entry = { depth, spans: aiSpans(item[4] ?? '') }
      const last = blocks[blocks.length - 1]
      // A bullet under a numbered item belongs to the same list.
      if (last?.kind === 'list' && (last.ordered === ordered || depth > 0)) last.items.push(entry)
      else blocks.push({ kind: 'list', ordered, start: Number(item[3] ?? 1), items: [entry] })
      continue
    }
    paragraph.push(line.trim())
  }
  flush()
  return blocks
}
