import { useMemo, useState, type FormEvent } from 'react'

import { toPlainEnglishAuthError } from '../auth/errorMessages'
import { useAuth } from '../auth/AuthProvider'
import { isSupabaseConfigured } from '../lib/supabase'

const MIN_PASSWORD_LENGTH = 8
const PASSWORD_HINT = `Use at least ${MIN_PASSWORD_LENGTH} characters, with uppercase, lowercase, a number, and a symbol.`
const SUCCESS_MESSAGE = 'Your password has been updated.'

export function ChangePasswordForm() {
  const { updatePassword } = useAuth()

  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [successMessage, setSuccessMessage] = useState<string | null>(null)
  const [touched, setTouched] = useState({ newPassword: false, confirmPassword: false })

  const newPasswordError = useMemo(() => {
    if (!newPassword) return 'Enter a new password.'
    if (newPassword.length < MIN_PASSWORD_LENGTH) {
      return `Your password is too short. Use at least ${MIN_PASSWORD_LENGTH} characters.`
    }
    if (
      !/[a-z]/.test(newPassword) ||
      !/[A-Z]/.test(newPassword) ||
      !/[0-9]/.test(newPassword) ||
      !/[^A-Za-z0-9]/.test(newPassword)
    ) {
      return 'Your password needs uppercase and lowercase letters, a number, and a symbol.'
    }
    return null
  }, [newPassword])

  const confirmPasswordError = useMemo(() => {
    if (!confirmPassword) return 'Confirm your new password.'
    if (confirmPassword !== newPassword) return 'Passwords do not match.'
    return null
  }, [confirmPassword, newPassword])

  const isValid = !newPasswordError && !confirmPasswordError

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!isValid || submitting) return

    setErrorMessage(null)
    setSuccessMessage(null)
    setSubmitting(true)

    const result = await updatePassword(newPassword)

    setSubmitting(false)

    if (result.error) {
      setErrorMessage(
        toPlainEnglishAuthError(
          result.error,
          'Something went wrong updating your password. Please try again.',
        ),
      )
      return
    }

    setNewPassword('')
    setConfirmPassword('')
    setTouched({ newPassword: false, confirmPassword: false })
    setSuccessMessage(SUCCESS_MESSAGE)
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit} noValidate>
      <div>
        <label htmlFor="new-password" className="block text-sm font-medium text-slate-700">
          New password
        </label>
        <input
          id="new-password"
          name="new-password"
          type="password"
          autoComplete="new-password"
          aria-describedby="new-password-hint"
          value={newPassword}
          onChange={(event) => setNewPassword(event.target.value)}
          onBlur={() => setTouched((prev) => ({ ...prev, newPassword: true }))}
          aria-invalid={touched.newPassword && Boolean(newPasswordError)}
          className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        />
        {touched.newPassword && newPasswordError ? (
          <p className="mt-1 text-xs text-red-600">{newPasswordError}</p>
        ) : (
          <p id="new-password-hint" className="mt-1 text-xs text-slate-500">
            {PASSWORD_HINT}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="confirm-new-password" className="block text-sm font-medium text-slate-700">
          Confirm new password
        </label>
        <input
          id="confirm-new-password"
          name="confirm-new-password"
          type="password"
          autoComplete="new-password"
          value={confirmPassword}
          onChange={(event) => setConfirmPassword(event.target.value)}
          onBlur={() => setTouched((prev) => ({ ...prev, confirmPassword: true }))}
          aria-invalid={touched.confirmPassword && Boolean(confirmPasswordError)}
          className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
        />
        {touched.confirmPassword && confirmPasswordError && (
          <p className="mt-1 text-xs text-red-600">{confirmPasswordError}</p>
        )}
      </div>

      {errorMessage && (
        <p role="alert" className="text-sm text-red-600">
          {errorMessage}
        </p>
      )}
      {successMessage && (
        <p role="status" className="text-sm text-emerald-600">
          {successMessage}
        </p>
      )}

      <button
        type="submit"
        disabled={!isValid || submitting || !isSupabaseConfigured}
        className="rounded-md bg-slate-900 px-3 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {submitting ? 'Updating…' : 'Update password'}
      </button>
    </form>
  )
}
