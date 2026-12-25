/**
 * The geometry of the flavour wheel: which segment sits where.
 *
 * Three rings: where a flavour comes from, its group, the flavour. Every
 * flavour gets the same angle, so no segment is a "bigger" flavour. Zooming
 * gives one source the whole circle; everything else shrinks to nothing, so a
 * zoom is one list of angles moving to another (`mixAngles`).
 *
 * Angles are in turns: 0 is twelve o'clock, 1 is all the way round.
 */
import { FLAVOUR_SOURCES } from './index'
import type { FlavourVerdict } from './types'

export type WheelRing = 'source' | 'group' | 'flavour'

export interface WheelNode {
  ring: WheelRing
  key: string
  /** Unique across the rings: a group and a flavour may share a key. */
  id: string
  name: string
  /** For a segment the name does not fit in. */
  short?: string
  sourceKey: string
  /** Its place in the unzoomed wheel. */
  start: number
  end: number
  /** For the shade: which group of its source it belongs to. */
  groupIndex: number
  verdict?: FlavourVerdict
}

export interface Angles {
  start: number
  end: number
}

const total = FLAVOUR_SOURCES.reduce((sum, source) => sum + source.groups.reduce((n, group) => n + group.flavours.length, 0), 0)

/** Every segment, ring by ring within its source, clockwise. */
export const WHEEL_NODES: readonly WheelNode[] = buildNodes()

function buildNodes(): WheelNode[] {
  const nodes: WheelNode[] = []
  let at = 0
  for (const source of FLAVOUR_SOURCES) {
    const sourceStart = at
    source.groups.forEach((group, groupIndex) => {
      const groupStart = at
      for (const flavour of group.flavours) {
        nodes.push({
          ring: 'flavour',
          key: flavour.key,
          id: `flavour:${flavour.key}`,
          name: flavour.name,
          short: flavour.short,
          sourceKey: source.key,
          start: at / total,
          end: (at + 1) / total,
          groupIndex,
          verdict: flavour.verdict,
        })
        at += 1
      }
      nodes.push({
        ring: 'group',
        key: group.key,
        id: `group:${source.key}/${group.key}`,
        name: group.name,
        short: group.short,
        sourceKey: source.key,
        start: groupStart / total,
        end: at / total,
        groupIndex,
      })
    })
    nodes.push({
      ring: 'source',
      key: source.key,
      id: `source:${source.key}`,
      name: source.name,
      short: source.short,
      sourceKey: source.key,
      start: sourceStart / total,
      end: at / total,
      groupIndex: 0,
    })
  }
  return nodes
}

/** Where every segment sits with `zoom` (a source key) filling the circle. */
export function anglesFor(zoom: string | null): Map<string, Angles> {
  const focus = zoom ? WHEEL_NODES.find((node) => node.ring === 'source' && node.key === zoom) : null
  const from = focus?.start ?? 0
  const width = (focus?.end ?? 1) - from
  const place = (turn: number) => Math.min(1, Math.max(0, (turn - from) / width))
  return new Map(WHEEL_NODES.map((node) => [node.id, { start: place(node.start), end: place(node.end) }]))
}

/** Between two layouts: `t` 0 is `a`, 1 is `b`. */
export function mixAngles(a: Map<string, Angles>, b: Map<string, Angles>, t: number): Map<string, Angles> {
  return new Map(
    [...b].map(([id, to]) => {
      const from = a.get(id) ?? to
      return [id, { start: from.start + (to.start - from.start) * t, end: from.end + (to.end - from.end) * t }]
    })
  )
}

/** Half the drawing, in SVG units: the outer ring and the marks round it. */
export const HALF = 354
export const OUTER = 334

/**
 * Inner and outer radius of every ring. `depth` 0 is the whole wheel, 1 is
 * zoomed in: the middle grows and the source ring is gone. `compact` (a phone)
 * leaves more for the names: those of the sources in the whole wheel, those of
 * the flavours after a zoom.
 */
export function ringsFor(depth: number, compact: boolean): Record<WheelRing, [number, number]> {
  const between = (whole: number, zoomed: number) => whole + (zoomed - whole) * depth
  const middle = between(compact ? 54 : 44, compact ? 76 : 90)
  const source = between(compact ? 158 : 112, middle)
  const group = between(compact ? 222 : 194, compact ? 164 : 188)
  return { source: [middle, source], group: [source, group], flavour: [group, OUTER] }
}

/** Font size in screen pixels; null when the ring shows no names. */
export function fontPixels(ring: WheelRing, zoomed: boolean, compact: boolean): number | null {
  if (zoomed) return compact ? 11 : 13
  // Half of the names would fit a phone, which looks broken: all or none.
  if (compact) return ring === 'source' ? 12 : null
  return ring === 'flavour' ? 10 : 11.5
}

const round = (n: number) => Math.round(n * 100) / 100

/** A point `radius` from the centre (0, 0) at `turn`. */
export function pointAt(turn: number, radius: number): { x: number; y: number } {
  const angle = turn * 2 * Math.PI
  return { x: round(Math.sin(angle) * radius), y: round(-Math.cos(angle) * radius) }
}

/** The SVG path of a ring segment. A full circle is drawn as two halves. */
export function arcPath({ start, end }: Angles, inner: number, outer: number): string {
  if (end - start <= 0.0001) return ''
  if (end - start > 0.9999) {
    const ring = (r: number, sweep: 0 | 1) => `M0 ${-r}A${r} ${r} 0 1 ${sweep} 0 ${r}A${r} ${r} 0 1 ${sweep} 0 ${-r}Z`
    return ring(outer, 1) + ring(inner, 0)
  }
  const large = end - start > 0.5 ? 1 : 0
  const a = pointAt(start, outer)
  const b = pointAt(end, outer)
  const c = pointAt(end, inner)
  const d = pointAt(start, inner)
  return `M${a.x} ${a.y}A${outer} ${outer} 0 ${large} 1 ${b.x} ${b.y}L${c.x} ${c.y}A${inner} ${inner} 0 ${large} 0 ${d.x} ${d.y}Z`
}

/** How a segment's name is written, or null when it does not fit. */
export interface WheelLabel {
  lines: string[]
  /** An SVG transform for the text, whose middle sits on (0, 0). */
  transform: string
}

/** How wide a letter is, as a share of the font size; measured a little high, so text never touches an edge. */
function letterWidth(letter: string): number {
  // An accent does not make it wider.
  const plain = letter.normalize('NFD')[0]!
  if (/[iljtfrI' ]/.test(plain)) return 0.33
  if (/[mwMW]/.test(plain)) return 0.86
  return /[A-Z]/.test(plain) ? 0.68 : 0.56
}
export const textWidth = (text: string, fontSize: number): number =>
  [...text].reduce((sum, letter) => sum + letterWidth(letter), 0) * fontSize

/** `name` on exactly `count` lines, as even as its words allow; null if it has too few words. */
export function splitName(name: string, count: number): string[] | null {
  const words = name.split(' ')
  if (words.length < count) return null
  if (count === 1) return [name]
  let best: string[] | null = null
  const longest = (lines: string[]) => Math.max(...lines.map((line) => textWidth(line, 1)))
  for (let first = 1; first <= words.length - count + 1; first += 1) {
    const rest = splitName(words.slice(first).join(' '), count - 1)
    if (!rest) continue
    const lines = [words.slice(0, first).join(' '), ...rest]
    if (!best || longest(lines) < longest(best)) best = lines
  }
  return best
}

/** Does a box with its middle at `turn`, `radius`, turned by `degrees`, lie inside the segment? */
function boxFits(angles: Angles, inner: number, outer: number, turn: number, radius: number, w: number, h: number, degrees: number): boolean {
  const middle = pointAt(turn, radius)
  const cos = Math.cos((degrees * Math.PI) / 180)
  const sin = Math.sin((degrees * Math.PI) / 180)
  const half = (angles.end - angles.start) / 2
  // Corners and the middle of each side: the inner edge curves into the box.
  for (const [u, v] of [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]]) {
    const dx = (u * w) / 2
    const dy = (v * h) / 2
    const x = middle.x + dx * cos - dy * sin
    const y = middle.y + dx * sin + dy * cos
    const r = Math.hypot(x, y)
    if (r < inner + 2 || r > outer - 2) return false
    if (half > 0.499) continue
    const away = Math.abs(((Math.atan2(x, -y) / (2 * Math.PI) - turn + 1.5) % 1) - 0.5)
    if (away > half - 1 / (2 * Math.PI * r)) return false
  }
  return true
}

/**
 * The label of a segment: upright when it fits that way, else along the spoke
 * (pushed to the outer edge, where the segment is widest), else along the
 * ring. Never upside down. The short name is for when the full one fits
 * nowhere; null when that does not fit either.
 */
export function labelFor(name: string, angles: Angles, inner: number, outer: number, fontSize: number, short?: string): WheelLabel | null {
  const turn = (angles.start + angles.end) / 2
  const middle = (inner + outer) / 2
  const upsideDown = turn > 0.25 && turn < 0.75
  const spoke = turn * 360 - (turn > 0.5 ? 270 : 90)
  const ring = turn * 360 - (upsideDown ? 180 : turn >= 0.75 ? 360 : 0)
  const outward = (share: number) => () => inner + (outer - inner) * share
  const ways: { degrees: number; radii: ((w: number) => number)[] }[] = [
    { degrees: 0, radii: [outward(0.5), outward(0.58), outward(0.66)] },
    { degrees: spoke, radii: [() => middle, (w) => outer - 5 - w / 2] },
    { degrees: ring, radii: [outward(0.5), outward(0.58)] },
  ]
  for (const { degrees, radii } of ways) {
    for (const count of [1, 2, 3]) {
      const lines = splitName(name, count)
      if (!lines) break
      const w = Math.max(...lines.map((line) => textWidth(line, fontSize)))
      // One line is as high as its letters; more have the space between them.
      const h = fontSize * (0.85 + (count - 1) * LINE_HEIGHT)
      for (const radiusFor of radii) {
        const radius = radiusFor(w)
        if (!boxFits(angles, inner, outer, turn, radius, w, h, degrees)) continue
        const { x, y } = pointAt(turn, radius)
        return { lines, transform: `translate(${x} ${y})${degrees ? ` rotate(${round(degrees)})` : ''}` }
      }
    }
  }
  return short ? labelFor(short, angles, inner, outer, fontSize) : null
}

/** From one line of a label to the next, as a share of the font size. */
export const LINE_HEIGHT = 1.12

/**
 * How far out a lit flavour reaches in its ring: a hint a third, clear two
 * thirds, strong all the way. The length says it, so it does not take colour.
 */
export const litOuter = (inner: number, outer: number, level: number): number => inner + ((outer - inner) * Math.min(3, Math.max(0, level))) / 3
