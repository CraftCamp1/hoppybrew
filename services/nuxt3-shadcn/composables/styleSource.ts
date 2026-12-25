/**
 * What a style guideline source looks like on a badge: its short name and its
 * colour. One definition for the style list and the style detail page.
 *
 * The detail page used to carry its own colour switch and feed it the source's
 * full name ("BJCP 2021", "Brewers Association 2026"), which never matched an
 * abbreviation, so every badge there was grey while the list coloured the same
 * source correctly (#441).
 */

export interface StyleSourceLike {
  name?: string | null
  abbreviation?: string | null
}

/** "BJCP", "BA", "WBC"; the first letters of the name when none is stored. */
export function styleSourceAbbr(
  source: StyleSourceLike | null | undefined
): string {
  return source?.abbreviation || source?.name?.substring(0, 4) || '?'
}

/**
 * The badge background for a source, by abbreviation. Neutral when unknown.
 * "BJCP Cider" is the BJCP's too, so it takes the BJCP colour.
 */
export function styleSourceColor(abbr: string | null | undefined): string {
  switch ((abbr || '').toUpperCase()) {
    case 'BJCP':
    case 'BJCP CIDER':
      return 'bg-stage-brewing text-stage-brewing-foreground'
    case 'BA':
      return 'bg-malt text-malt-foreground'
    case 'WBC':
      return 'bg-water text-water-foreground'
    default:
      return 'bg-neutral text-neutral-foreground'
  }
}
