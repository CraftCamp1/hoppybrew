/**
 * A photo from this phone, made ready for the Tasting Journal: its date read,
 * turned the right way up, shrunk, and without anything else that was in the
 * file. The server does the last three again; here they keep the place where
 * a photo was taken on the phone, and an upload short.
 */

import { tx } from '@/lib/translate'

/** Long side in pixels: enough for the small print of a label. As the server's. */
export const EDGE_PX = 2000
export const THUMB_PX = 400

/** Not a photo that can be used, with the sentence for the person. */
export class PhotoRefused extends Error {}

export interface PreparedPhoto {
  picture: ArrayBuffer
  thumb: ArrayBuffer
  /** When it was taken, or the file's own date. Null when neither can be right. */
  takenAt: string | null
}

export type PhotoFormat = 'jpeg' | 'png' | 'webp' | 'heic'

/** What the first bytes say it is; the name and the type are only claims. */
export function photoFormat(bytes: Uint8Array): PhotoFormat | null {
  const text = (from: number, to: number) => String.fromCharCode(...bytes.subarray(from, to))
  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return 'jpeg'
  if (bytes[0] === 0x89 && text(1, 4) === 'PNG') return 'png'
  if (text(0, 4) === 'RIFF' && text(8, 12) === 'WEBP') return 'webp'
  if (text(4, 8) === 'ftyp' && /^(hei[cxms]|hev[cx]|mif1|msf1|avif)$/.test(text(8, 12))) return 'heic'
  return null
}

// -- the date -----------------------------------------------------------------

const DATE_TIME = 0x0132
const EXIF_IFD = 0x8769
const DATE_TAKEN = 0x9003
const OFFSET_TAKEN = 0x9011

/** The fields of one directory of a TIFF block: tag -> where its entry is. */
function directory(view: DataView, start: number, at: number, little: boolean): Map<number, number> {
  const entries = new Map<number, number>()
  const count = view.getUint16(start + at, little)
  for (let i = 0; i < count; i++) {
    const entry = start + at + 2 + i * 12
    entries.set(view.getUint16(entry, little), entry)
  }
  return entries
}

function textOf(view: DataView, start: number, entry: number | undefined, little: boolean): string | null {
  if (entry === undefined) return null
  const length = view.getUint32(entry + 4, little)
  if (length > 64) return null
  const at = length <= 4 ? entry + 8 : start + view.getUint32(entry + 8, little)
  let text = ''
  for (let i = 0; i < length; i++) {
    const code = view.getUint8(at + i)
    if (!code) break
    text += String.fromCharCode(code)
  }
  return text
}

/**
 * When a photo was taken, from its EXIF data, or null.
 *
 * The block starts with `Exif` and two zeros in a JPEG and in an iPhone's
 * HEIC alike, so it is searched for instead of reading either format. A time
 * without a time zone is read in this phone's: it was most likely taken with
 * it. A date that cannot be right (a camera that lost its clock) is no date.
 */
export function photoDate(bytes: Uint8Array, now = Date.now()): string | null {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  for (let at = bytes.indexOf(0x45); at >= 0; at = bytes.indexOf(0x45, at + 1)) {
    if (bytes[at + 1] !== 0x78 || bytes[at + 2] !== 0x69 || bytes[at + 3] !== 0x66 || bytes[at + 4] || bytes[at + 5]) continue
    try {
      const start = at + 6
      const order = view.getUint16(start)
      if (order !== 0x4949 && order !== 0x4d4d) continue
      const little = order === 0x4949
      const main = directory(view, start, view.getUint32(start + 4, little), little)
      const pointer = main.get(EXIF_IFD)
      const exif = pointer === undefined ? new Map<number, number>() : directory(view, start, view.getUint32(pointer + 8, little), little)
      const said =
        textOf(view, start, exif.get(DATE_TAKEN), little) ?? textOf(view, start, main.get(DATE_TIME), little)
      const parts = /^(\d{4}):(\d\d):(\d\d) (\d\d:\d\d:\d\d)/.exec(said ?? '')
      if (!parts) return null
      const offset = textOf(view, start, exif.get(OFFSET_TAKEN), little) ?? ''
      const zone = /^[+-]\d\d:\d\d$/.test(offset) ? offset : ''
      return plausible(Date.parse(`${parts[1]}-${parts[2]}-${parts[3]}T${parts[4]}${zone}`), now)
    } catch {
      // Points outside the file: not an EXIF block, or a broken one.
    }
  }
  return null
}

/** Not before there were such photos, and not in the future. */
const plausible = (time: number, now: number): string | null =>
  time > Date.UTC(1995, 0, 1) && time <= now + 3_600_000 ? new Date(time).toISOString() : null

// -- the picture ----------------------------------------------------------------

type Drawable = ImageBitmap | HTMLImageElement

/** The decoded picture, the right way up. */
async function decode(file: Blob): Promise<{ image: Drawable; width: number; height: number; close: () => void }> {
  try {
    const image = await createImageBitmap(file, { imageOrientation: 'from-image' })
    return { image, width: image.width, height: image.height, close: () => image.close() }
  } catch {
    // An older browser without that option, or one that decodes HEIC only here.
  }
  const url = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = url
    await image.decode()
    return { image, width: image.naturalWidth, height: image.naturalHeight, close: () => URL.revokeObjectURL(url) }
  } catch (error) {
    URL.revokeObjectURL(url)
    throw error
  }
}

async function draw(image: CanvasImageSource, width: number, height: number, edge: number, quality: number) {
  const scale = Math.min(1, edge / Math.max(width, height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  const context = canvas.getContext('2d')
  if (!context) throw new Error('No canvas')
  // A transparent picture would otherwise turn black in a JPEG.
  context.fillStyle = '#fff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.imageSmoothingQuality = 'high'
  context.drawImage(image, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
  if (!blob) throw new Error('No picture')
  return { canvas, data: await blob.arrayBuffer() }
}

const HEIC_WORDS =
  tx('This photo is in the HEIC format, which this browser cannot read. Take it with the button here, or save it as JPEG first. On an iPhone: Settings, Camera, Formats, Most Compatible.')

/**
 * Read, turn, shrink. A canvas has pixels and nothing else, so what comes out
 * of it has no place, no date and no phone model in it.
 */
export async function preparePhoto(file: File): Promise<PreparedPhoto> {
  let bytes: Uint8Array
  try {
    bytes = new Uint8Array(await file.arrayBuffer())
  } catch {
    throw new PhotoRefused(tx('This photo could not be opened. If it is in the cloud, download it to this phone first.'))
  }
  const format = photoFormat(bytes)
  if (!format) throw new PhotoRefused(tx('This file is not a photo. Choose a JPEG, PNG or WebP picture.'))
  const takenAt = photoDate(bytes) ?? plausible(file.lastModified, Date.now())
  let decoded
  try {
    decoded = await decode(new Blob([bytes as BlobPart], { type: `image/${format}` }))
  } catch {
    throw new PhotoRefused(format === 'heic' ? HEIC_WORDS : tx('This photo is damaged or incomplete and could not be read.'))
  }
  try {
    const { canvas, data: picture } = await draw(decoded.image, decoded.width, decoded.height, EDGE_PX, 0.85)
    const { data: thumb } = await draw(canvas, canvas.width, canvas.height, THUMB_PX, 0.75)
    return { picture, thumb, takenAt }
  } catch {
    throw new PhotoRefused(tx('This phone has too little memory for this photo right now. Close some apps and try again.'))
  } finally {
    decoded.close()
  }
}
