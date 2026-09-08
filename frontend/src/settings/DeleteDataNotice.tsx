const SUPPORT_EMAIL = 'support@getcircuit.app'

export function DeleteDataNotice() {
  return (
    <p className="text-sm text-slate-600">
      Full account and data deletion is available now — contact the Circuit team at{' '}
      <a
        href={`mailto:${SUPPORT_EMAIL}`}
        className="font-medium text-slate-700 underline underline-offset-2 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
      >
        {SUPPORT_EMAIL}
      </a>{' '}
      and we&apos;ll take care of it. A self-service "Delete my data" control is arriving in a
      later update.
    </p>
  )
}
