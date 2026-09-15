import { useEffect, useState } from 'react'

import { useFocusTrap } from '../lib/useFocusTrap'

interface AttachmentPreviewProps {
  file: File
  filename: string
  onClose: () => void
}

export function AttachmentPreview({ file, filename, onClose }: AttachmentPreviewProps) {
  const dialogRef = useFocusTrap<HTMLDivElement>(onClose)
  const [objectUrl, setObjectUrl] = useState<string | null>(null)

  // Re-created per mounted file and revoked on unmount so we don't leak blob: URLs.
  useEffect(() => {
    const url = URL.createObjectURL(file)
    setObjectUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  return (
    <div
      className="fixed inset-0 z-50 flex min-h-screen items-center justify-center bg-slate-900/50 px-4 py-8"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="attachment-preview-title"
        onClick={(event) => event.stopPropagation()}
        className="flex max-h-full max-w-4xl flex-col items-center rounded-xl border border-slate-200 bg-white p-4 shadow-lg"
      >
        <div className="flex w-full items-start justify-between gap-4">
          <h2 id="attachment-preview-title" className="truncate text-sm font-semibold text-slate-900">
            {filename}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close preview"
            className="shrink-0 rounded-md p-1 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            ✕
          </button>
        </div>
        {objectUrl && (
          <img
            src={objectUrl}
            alt={filename}
            className="mt-3 max-h-[75vh] max-w-full object-contain"
          />
        )}
      </div>
    </div>
  )
}
