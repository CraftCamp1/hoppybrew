/**
 * Hand a text to the person in front of the browser: on the clipboard, or as
 * a file.
 */

/**
 * Put `text` on the clipboard. False when the browser does not allow it, so
 * the page can say so.
 *
 * `navigator.clipboard` only exists on https and localhost, and HoppyBrew is
 * often opened as http://<address on the home network>. There the old copy
 * command is used, which copies what is selected in `field`.
 */
export async function copyText(text: string, field?: HTMLTextAreaElement | null): Promise<boolean> {
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // Refused (no permission): try the old way.
  }
  if (!field) return false
  field.focus()
  field.select()
  try {
    return document.execCommand('copy')
  } catch {
    return false
  }
}

/** Hand the browser a text file to save. */
export function downloadText(text: string, fileName: string, type = 'application/json'): void {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }))
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.click()
  // After the click has been handled, or the download can come out empty.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
