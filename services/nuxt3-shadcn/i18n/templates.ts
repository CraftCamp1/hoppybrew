/**
 * Finds the English texts in a Vue template and has them looked up.
 *
 * `<p>Kept for {{ days }} days</p>` compiles as if it said
 * `<p>{{ $tx('Kept for {0} days', [days]) }}</p>`, so the templates stay plain
 * English and nobody has to remember to wrap a text. The texts are:
 *
 * - text between tags, together with the values inside it;
 * - the attributes in `TEXT_ATTRIBUTE` (title, placeholder, aria-label...);
 * - a string a displayed expression can end in: `{{ open ? 'Hide' : 'Show' }}`.
 *
 * `translate="no"` on an element leaves it and everything in it alone.
 *
 * The same walk lists the texts for `scripts/translations.mjs`, so the
 * catalogue and the build cannot disagree about what a text is.
 */
import { babelParse } from 'vue/compiler-sfc'

/* The parts of Vue's template tree used here (@vue/compiler-core NodeTypes). */
const ELEMENT = 1
const TEXT = 2
const COMMENT = 3
const SIMPLE_EXPRESSION = 4
const INTERPOLATION = 5
const ATTRIBUTE = 6
const DIRECTIVE = 7
const NOT_CONSTANT = 0

type Node = any

/** Texts by the name of the attribute that carries them. */
export const TEXT_ATTRIBUTE =
  /^(aria-label|alt|placeholder|title|label|description|hint|note|heading|subtitle|count|(.+-)(title|description|label|hint|placeholder|text|note))$/

const SKIPPED_TAGS = new Set(['script', 'style', 'code', 'pre', 'kbd'])

/** Two letters in a row: "min" is a text, "%" and "x" are not. */
const hasWords = (text: string) => /\p{L}{2,}|\be\.g\./u.test(text)

/** What looks like a key or a CSS class rather than something to read. */
const isWordy = (text: string) =>
  hasWords(text) && !/^[a-z\d]+([-_:/][a-z\d]+)+$/.test(text) && !/^(e?s)$/.test(text)

const tidy = (text: string) => text.replace(/\s+/g, ' ')

interface Edit {
  start: number
  end: number
  text: string
}

const call = (text: string, params: string[]) =>
  `$tx(${JSON.stringify(text)}${params.length ? `, [${params.join(', ')}]` : ''})`

/**
 * An expression whose value is shown, with the strings it can end in looked
 * up. Only results are touched: in `kind === 'beer' ? 'Beer' : name` that is
 * 'Beer', never the 'beer' it compares with.
 */
export const translateExpression = (source: string, found: (text: string) => void): string => {
  if (!/['"`]/.test(source)) return source
  let root: Node
  try {
    const file = babelParse(`(${source})`, { plugins: ['typescript'] }) as Node
    root = file.program.body[0]?.expression
  } catch {
    return source
  }
  const edits: Edit[] = []
  const textOf = (node: Node) => source.slice(node.start - 1, node.end - 1)
  const visit = (node: Node): void => {
    if (!node) return
    switch (node.type) {
      case 'ParenthesizedExpression':
      case 'TSAsExpression':
      case 'TSNonNullExpression':
        return visit(node.expression)
      case 'ConditionalExpression':
        visit(node.consequent)
        return visit(node.alternate)
      case 'LogicalExpression':
        if (node.operator !== '&&') visit(node.left)
        return visit(node.right)
      case 'StringLiteral': {
        if (!isWordy(node.value)) return
        const text = tidy(node.value).trim()
        found(text)
        edits.push({
          start: node.start - 1,
          end: node.end - 1,
          text: padded(node.value, call(text, [])),
        })
        return
      }
      case 'TemplateLiteral': {
        const raw = node.quasis
          .map((part: Node, i: number) => part.value.cooked + (i < node.expressions.length ? `{${i}}` : ''))
          .join('')
        if (!isWordy(raw.replace(/\{\d+\}/g, ' ').trim())) return
        const text = tidy(raw).trim()
        found(text)
        const params = node.expressions.map((part: Node) => translateExpression(textOf(part), found))
        edits.push({ start: node.start - 1, end: node.end - 1, text: padded(raw, call(text, params)) })
      }
    }
  }
  visit(root)
  return edits
    .sort((a, b) => b.start - a.start)
    .reduce((out, edit) => out.slice(0, edit.start) + edit.text + out.slice(edit.end), source)
}

/** The spaces around a text are layout, not part of what is looked up. */
const padded = (raw: string, lookup: string) => {
  const before = /^\s/.test(raw) ? `' ' + ` : ''
  const after = /\s$/.test(raw) ? ` + ' '` : ''
  return before || after ? `(${before}${lookup}${after})` : lookup
}

const expression = (content: string, loc: Node) => ({
  type: SIMPLE_EXPRESSION,
  content,
  isStatic: false,
  constType: NOT_CONSTANT,
  loc,
})

const translateAttributes = (element: Node, found: (text: string) => void) => {
  element.props = element.props.map((prop: Node) => {
    if (prop.type === ATTRIBUTE && prop.value && TEXT_ATTRIBUTE.test(prop.name)) {
      if (!isWordy(prop.value.content)) return prop
      const text = tidy(prop.value.content).trim()
      found(text)
      return {
        type: DIRECTIVE,
        name: 'bind',
        rawName: `:${prop.name}`,
        exp: expression(call(text, []), prop.value.loc),
        arg: { ...expression(prop.name, prop.nameLoc ?? prop.loc), isStatic: true, constType: 3 },
        modifiers: [],
        loc: prop.loc,
      }
    }
    if (
      prop.type === DIRECTIVE && prop.name === 'bind' && prop.arg?.isStatic &&
      TEXT_ATTRIBUTE.test(prop.arg.content) && prop.exp?.type === SIMPLE_EXPRESSION
    ) {
      const changed = translateExpression(prop.exp.content, found)
      if (changed !== prop.exp.content) return { ...prop, exp: expression(changed, prop.exp.loc) }
    }
    return prop
  })
}

const translateRun = (run: Node[], found: (text: string) => void): Node[] => {
  const params: string[] = []
  const raw = run
    .map((node) => {
      if (node.type === TEXT) return node.content
      params.push(translateExpression(node.content.content, found))
      return `{${params.length - 1}}`
    })
    .join('')
  if (!hasWords(raw.replace(/\{\d+\}/g, ' '))) {
    let next = 0
    return run.map((node) =>
      node.type === TEXT
        ? node
        : { ...node, content: expression(params[next++]!, node.content.loc) }
    )
  }
  const text = tidy(raw).trim()
  found(text)
  return [{
    type: INTERPOLATION,
    content: expression(padded(raw, call(text, params)), run[0].loc),
    loc: run[0].loc,
  }]
}

/** Walks a template tree, changes it in place and reports every text. */
export const translateTree = (parent: Node, found: (text: string) => void = () => {}) => {
  const children: Node[] = []
  let run: Node[] = []
  const flush = () => {
    if (run.length) children.push(...translateRun(run, found))
    run = []
  }
  for (const child of parent.children ?? []) {
    if (child.type === TEXT || child.type === INTERPOLATION) {
      run.push(child)
      continue
    }
    if (child.type === COMMENT && run.length) continue
    flush()
    children.push(child)
    if (child.type !== ELEMENT || SKIPPED_TAGS.has(child.tag)) continue
    const has = (name: string) => child.props.some((prop: Node) => prop.type === ATTRIBUTE && prop.name === name)
    if (child.props.some((prop: Node) => prop.name === 'translate' && prop.value?.content === 'no')) continue
    if (child.props.some((prop: Node) => prop.type === DIRECTIVE && prop.name === 'pre')) continue
    translateAttributes(child, found)
    // An <option> with no value sends its text to the server: leave it alone.
    const valueBound = child.props.some((prop: Node) => prop.type === DIRECTIVE && prop.arg?.content === 'value')
    if (child.tag === 'option' && !has('value') && !valueBound) continue
    translateTree(child, found)
  }
  flush()
  parent.children = children
}

/** For `vue.compilerOptions.nodeTransforms`: one pass, before Vue's own. */
export const translateTemplates = (node: Node) => {
  if (node.type === 0) translateTree(node)
}
