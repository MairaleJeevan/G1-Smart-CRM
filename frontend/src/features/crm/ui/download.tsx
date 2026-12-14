import { Download, Loader2 } from 'lucide-react'
import { useRef, useState } from 'react'

import { Button } from '@/components/ui/button'
import type { DownloadedFile } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'

import { errorMessage } from '../api/hooks'
import { saveFile } from './save-file'
import { useToast } from './toast-context'

interface DownloadLinkProps {
  /** Same-origin URL of the file: the link still works without JavaScript. */
  readonly href: string
  readonly label: string
  /** Name used when the response does not name the file. */
  readonly fallbackName: string
  /** Fetches the same file through the API client, so failures are ERR-01 errors. */
  readonly fetchFile: () => Promise<DownloadedFile>
}

/**
 * A download link that fetches the file itself instead of letting the browser navigate.
 * While it works the link is busy (a second click is ignored); a failure is shown as an
 * error toast with the server's message and reference ID, never saved as a file.
 */
export function DownloadLink({ href, label, fallbackName, fetchFile }: DownloadLinkProps) {
  const { notify } = useToast()
  const [busy, setBusy] = useState(false)
  const running = useRef(false)

  async function download() {
    running.current = true
    setBusy(true)
    try {
      saveFile(await fetchFile(), fallbackName)
    } catch (error) {
      const reference =
        error instanceof ApiError && error.referenceId ? ` Reference ID: ${error.referenceId}` : ''
      notify('error', 'The file could not be downloaded', `${errorMessage(error)}${reference}`)
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  return (
    <>
      <Button variant="outline" size="sm" asChild>
        <a
          href={href}
          download
          aria-busy={busy || undefined}
          aria-disabled={busy || undefined}
          className={busy ? 'pointer-events-none opacity-70' : undefined}
          onClick={(event) => {
            event.preventDefault()
            if (!running.current) void download()
          }}
        >
          {busy ? (
            <Loader2 aria-hidden="true" className="animate-spin" />
          ) : (
            <Download aria-hidden="true" />
          )}
          {label}
        </a>
      </Button>
      <span role="status" className="sr-only">
        {busy ? `Preparing ${fallbackName}…` : ''}
      </span>
    </>
  )
}
