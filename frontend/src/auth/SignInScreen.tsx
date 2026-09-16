import { useMemo, useState, type FormEvent } from 'react'

import { isSupabaseConfigured, supabase } from '../lib/supabase'
import { useAuth } from './AuthProvider'
import { toPlainEnglishAuthError } from './errorMessages'
import { getPasswordCompositionError, PASSWORD_HINT } from './passwordPolicy'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type Mode = 'sign-in' | 'sign-up'

export function SignInScreen() {
  const { signInWithPassword, signUpWithPassword, signInWithGoogle } = useAuth()

  const [mode, setMode] = useState<Mode>('sign-in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [infoMessage, setInfoMessage] = useState<string | null>(null)
  const [showForgotPassword, setShowForgotPassword] = useState(false)
  const [touched, setTouched] = useState({ email: false, password: false })

  const emailError = useMemo(() => {
    if (!email) return 'Enter your email address.'
    if (!EMAIL_PATTERN.test(email)) return 'Enter a valid email address.'
    return null
  }, [email])

  const passwordError = useMemo(() => {
    if (!password) return 'Enter your password.'
    if (mode === 'sign-up') return getPasswordCompositionError(password)
    return null
  }, [password, mode])

  const isValid = !emailError && !passwordError

  function resetMessages() {
    setErrorMessage(null)
    setInfoMessage(null)
    setShowForgotPassword(false)
  }

  function switchMode(nextMode: Mode) {
    setMode(nextMode)
    resetMessages()
    setTouched({ email: false, password: false })
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!isValid || submitting) return

    resetMessages()
    setSubmitting(true)

    const result =
      mode === 'sign-in'
        ? await signInWithPassword(email, password)
        : await signUpWithPassword(email, password)

    setSubmitting(false)

    if (result.error) {
      const friendly = toPlainEnglishAuthError(result.error)
      setErrorMessage(friendly)
      if (mode === 'sign-in' && friendly === 'Your email or password is incorrect.') {
        setShowForgotPassword(true)
      }
      return
    }

    if (mode === 'sign-up' && result.needsEmailConfirmation) {
      setInfoMessage('Check your inbox to verify your email.')
    }
  }

  async function handleGoogleSignIn() {
    resetMessages()
    const result = await signInWithGoogle()
    if (result.error) {
      setErrorMessage(toPlainEnglishAuthError(result.error))
    }
  }

  async function handleForgotPassword() {
    if (!supabase) {
      setErrorMessage('Authentication is not configured for this deployment.')
      return
    }
    if (emailError) {
      setErrorMessage('Enter your email address above first, then try again.')
      return
    }
    const { error } = await supabase.auth.resetPasswordForEmail(email)
    if (error) {
      setErrorMessage(toPlainEnglishAuthError(error.message))
      return
    }
    setErrorMessage(null)
    setShowForgotPassword(false)
    setInfoMessage('Check your inbox for a link to reset your password.')
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1>
          <img src="/circuit-logo.svg" alt="Circuit" className="h-10 w-auto" />
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          A skeptical second read of your analysis before you act on it.
        </p>

        {!isSupabaseConfigured && (
          <div
            role="alert"
            className="mt-6 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-800"
          >
            Authentication is not configured for this deployment. Set
            VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to enable sign-in.
          </div>
        )}

        <div className="mt-6 flex rounded-md border border-slate-200 p-1 text-sm">
          <button
            type="button"
            onClick={() => switchMode('sign-in')}
            className={`flex-1 rounded px-3 py-1.5 font-medium transition-colors ${
              mode === 'sign-in'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
            aria-pressed={mode === 'sign-in'}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => switchMode('sign-up')}
            className={`flex-1 rounded px-3 py-1.5 font-medium transition-colors ${
              mode === 'sign-up'
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
            aria-pressed={mode === 'sign-up'}
          >
            Create account
          </button>
        </div>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit} noValidate>
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-slate-700">
              Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              onBlur={() => setTouched((prev) => ({ ...prev, email: true }))}
              aria-invalid={touched.email && Boolean(emailError)}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            />
            {touched.email && emailError && (
              <p className="mt-1 text-xs text-red-600">{emailError}</p>
            )}
          </div>

          <div>
            <label htmlFor="password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete={mode === 'sign-in' ? 'current-password' : 'new-password'}
              aria-describedby={mode === 'sign-up' ? 'password-hint' : undefined}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              onBlur={() => setTouched((prev) => ({ ...prev, password: true }))}
              aria-invalid={touched.password && Boolean(passwordError)}
              className="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            />
            {touched.password && passwordError ? (
              <p className="mt-1 text-xs text-red-600">{passwordError}</p>
            ) : (
              mode === 'sign-up' && (
                <p id="password-hint" className="mt-1 text-xs text-slate-500">
                  {PASSWORD_HINT}
                </p>
              )
            )}
          </div>

          {errorMessage && (
            <p role="alert" className="text-sm text-red-600">
              {errorMessage}
            </p>
          )}
          {showForgotPassword && (
            <button
              type="button"
              onClick={handleForgotPassword}
              className="text-sm font-medium text-slate-600 underline underline-offset-2 hover:text-slate-900"
            >
              Forgot password?
            </button>
          )}
          {infoMessage && (
            <p role="status" className="text-sm text-emerald-600">
              {infoMessage}
            </p>
          )}

          <button
            type="submit"
            disabled={!isValid || submitting || !isSupabaseConfigured}
            className="w-full rounded-md bg-slate-900 px-3 py-2 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {submitting
              ? 'Please wait…'
              : mode === 'sign-in'
                ? 'Sign in'
                : 'Create account'}
          </button>
        </form>

        <div className="mt-4 flex items-center gap-3 text-xs text-slate-500">
          <div className="h-px flex-1 bg-slate-200" />
          or
          <div className="h-px flex-1 bg-slate-200" />
        </div>

        <button
          type="button"
          onClick={handleGoogleSignIn}
          disabled={!isSupabaseConfigured}
          className="mt-4 flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <img src="/google-logo.png" alt="" className="h-5 w-5" />
          Continue with Google
        </button>
      </div>
    </div>
  )
}
