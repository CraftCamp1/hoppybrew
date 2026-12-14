/**
 * CSV in and out, RFC 4180 style (#548).
 *
 * The beer-style import used to split each line on `,` and each file on `\n`,
 * so a name or description with a comma, a quote or a line break came back
 * mangled, and the page could not re-import its own export. There is no CSV
 * library in package.json and nothing else in the frontend parses CSV (the
 * product import is parsed by the backend), so this is the one small parser,
 * pure and tested.
 *
 * - Fields are separated by `,`, records by `\n` or `\r\n` (a lone `\r` too).
 * - A field in double quotes may hold commas, line breaks and `""` (one `"`).
 * - A UTF-8 byte-order mark at the start is dropped (Excel writes one).
 * - Blank lines are skipped; a short row is not padded.
 */

/** The rows of a CSV text, each a list of its fields, unquoted. */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  // Whether the current record has anything in it yet (a quoted empty field
  // counts), so a blank line is told apart from a record of one empty field.
  let started = false
  let i = text.charCodeAt(0) === 0xfeff ? 1 : 0

  const endField = () => {
    row.push(field)
    field = ''
  }
  const endRow = () => {
    endField()
    if (started) rows.push(row)
    row = []
    started = false
  }

  for (; i < text.length; i++) {
    const c = text[i]
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i++
        } else {
          quoted = false
        }
      } else {
        field += c
      }
      continue
    }
    if (c === '"') {
      quoted = true
      started = true
    } else if (c === ',') {
      endField()
      started = true
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++
      endRow()
    } else {
      field += c
      started = true
    }
  }
  if (started) endRow()
  return rows
}

/**
 * One CSV field: nothing for null or undefined, `0` for zero, and in quotes
 * (with `"` doubled) when it holds a comma, a quote or a line break.
 */
export function csvField(value: unknown): string {
  if (value === null || value === undefined) return ''
  const text = String(value)
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** A CSV text from rows of values, one record per line. */
export function toCsv(rows: unknown[][]): string {
  return rows.map((row) => row.map(csvField).join(',')).join('\n')
}
