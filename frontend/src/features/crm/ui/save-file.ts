import type { DownloadedFile } from '@/lib/api/client'

/** Hands a downloaded file to the browser, as a plain link with `download` would. */
export function saveFile(file: DownloadedFile, fallbackName: string): void {
  const url = URL.createObjectURL(file.blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = file.filename ?? fallbackName
  anchor.rel = 'noopener'
  anchor.style.display = 'none'
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  // Revoked after the click has been handled; some browsers read the URL asynchronously.
  window.setTimeout(() => {
    URL.revokeObjectURL(url)
  }, 0)
}
