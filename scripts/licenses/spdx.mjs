/**
 * The smallest SPDX-expression check that covers what package.json files
 * actually say: `MIT`, `(MIT OR Apache-2.0)`, `(BSD-3-Clause OR GPL-2.0)`,
 * `MIT AND Zlib`. OR passes when either side passes, AND needs both.
 * Anything that is not a recognisable identifier (a URL, "SEE LICENSE IN
 * ...", UNKNOWN) does not pass.
 */
export function licenseAllowed(expression, allowed) {
  if (!expression || typeof expression !== 'string') return false
  const ok = new Set(allowed)
  const text = expression.trim().replace(/^\((.*)\)$/, '$1')
  if (/\s+OR\s+/i.test(text)) return text.split(/\s+OR\s+/i).some((part) => licenseAllowed(part, allowed))
  if (/\s+AND\s+/i.test(text)) return text.split(/\s+AND\s+/i).every((part) => licenseAllowed(part, allowed))
  return ok.has(text.replace(/\+$/, ''))
}
