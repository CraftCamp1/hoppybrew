/**
 * Turning a YouTube description into something safe to show, and the small
 * formatters the video library uses (#560).
 *
 * A description is text somebody else wrote, so it is never given to
 * `v-html`. `describeSegments` splits it into plain text, links and
 * timestamps; the template renders each as text, an `<a>` or a seek button.
 * A link is only ever `http:` or `https:` -- the pattern cannot match
 * anything else -- so a `javascript:` URL stays text.
 *
 * Chapters follow YouTube's own convention: lines that start with a
 * timestamp (`0:00 Intro`), in ascending order. YouTube also wants the first
 * at 0:00 and at least three; this is a little more forgiving (two ascending
 * stamps make chapters) because a list someone wrote by hand is still useful
 * to click even when YouTube itself would not draw it on the progress bar.
 */

export interface Chapter {
  seconds: number
  /** As written in the description, e.g. `1:02:03`. */
  time: string
  label: string
}

export type DescriptionSegment =
  | { kind: 'text'; text: string }
  | { kind: 'link'; text: string; href: string }
  | { kind: 'time'; text: string; seconds: number }

const STAMP = String.raw`(?:\d{1,2}:)?\d{1,2}:\d{2}`
const CHAPTER_LINE = new RegExp(
  String.raw`^\s*[-*•]?\s*[[(]?(${STAMP})[\])]?\s*(?:[-–—:|.)]\s*)?(.*\S)\s*$`
)
// A URL, or a timestamp standing on its own (not inside a longer number).
const SEGMENT = new RegExp(
  String.raw`(https?:\/\/[^\s<>"'\`]+)|(?<![\d:])(${STAMP})(?![\d:])`,
  'g'
)
const TRAILING_PUNCTUATION = /[.,;:!?)\]}'"]+$/

/** `"1:02:03"` -> `3723`; `"14:05"` -> `845`. NaN for anything else. */
export const parseTimestamp = (value: string): number => {
  const parts = value.split(':').map((part) => Number(part))
  if (parts.length < 2 || parts.length > 3 || parts.some((n) => !Number.isInteger(n) || n < 0)) {
    return Number.NaN
  }
  // Minutes and seconds past 59 are not a time anybody wrote on purpose.
  if (parts.slice(1).some((n) => n > 59)) return Number.NaN
  return parts.reduce((total, n) => total * 60 + n, 0)
}

/** The chapters in a description, or `[]` when it has none. */
export const parseChapters = (description: string | null | undefined): Chapter[] => {
  if (!description) return []
  const chapters: Chapter[] = []
  for (const line of description.split(/\r?\n/)) {
    const match = CHAPTER_LINE.exec(line)
    if (!match) continue
    const seconds = parseTimestamp(match[1])
    const label = match[2].trim()
    if (Number.isNaN(seconds) || !label) continue
    const previous = chapters[chapters.length - 1]
    // A stamp that goes backwards starts a different list (a tracklist, a
    // second set of chapters); keep the first ascending run.
    if (previous && seconds <= previous.seconds) break
    chapters.push({ seconds, time: match[1], label })
  }
  return chapters.length >= 2 ? chapters : []
}

/** Text, links and timestamps, in order. Rendered without `v-html`. */
export const describeSegments = (text: string | null | undefined): DescriptionSegment[] => {
  if (!text) return []
  const segments: DescriptionSegment[] = []
  const pushText = (value: string) => {
    if (!value) return
    const last = segments[segments.length - 1]
    if (last && last.kind === 'text') last.text += value
    else segments.push({ kind: 'text', text: value })
  }
  let cursor = 0
  for (const match of text.matchAll(SEGMENT)) {
    const start = match.index ?? 0
    pushText(text.slice(cursor, start))
    if (match[1]) {
      const url = match[1].replace(TRAILING_PUNCTUATION, '')
      segments.push({ kind: 'link', text: url, href: url })
      cursor = start + url.length
      continue
    }
    const seconds = parseTimestamp(match[2])
    if (Number.isNaN(seconds)) pushText(match[2])
    else segments.push({ kind: 'time', text: match[2], seconds })
    cursor = start + match[0].length
  }
  pushText(text.slice(cursor))
  return segments
}

/** `845` -> `"14:05"`, `3723` -> `"1:02:03"`. `''` when unknown. */
export const formatDuration = (seconds: number | null | undefined): string => {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) return ''
  const whole = Math.floor(seconds)
  const h = Math.floor(whole / 3600)
  const m = Math.floor((whole % 3600) / 60)
  const s = whole % 60
  const mm = h ? String(m).padStart(2, '0') : String(m)
  return `${h ? `${h}:` : ''}${mm}:${String(s).padStart(2, '0')}`
}

/** A section's total: `"3 h 12 min"`, `"45 min"`. */
export const formatTotalDuration = (seconds: number | null | undefined): string => {
  if (!seconds || seconds < 0) return '0 min'
  const minutes = Math.round(seconds / 60)
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  if (!h) return `${m} min`
  return m ? `${h} h ${m} min` : `${h} h`
}

/** `52300` -> `"52K views"`, `1` -> `"1 view"`. `''` when unknown. */
export const formatViews = (count: number | null | undefined): string => {
  if (count === null || count === undefined || !Number.isFinite(count)) return ''
  if (count === 1) return '1 view'
  if (count < 1000) return `${count} views`
  const compact = new Intl.NumberFormat('en', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(count)
  return `${compact} views`
}

/** `2022-03-01T17:00:00Z` -> `"1 Mar 2022"`. */
export const formatPublished = (iso: string | null | undefined): string => {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date)
}
