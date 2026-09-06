import { useAuth } from './auth/AuthProvider'
import { SubmissionPage } from './submission/SubmissionPage'

export function AppShell() {
  const { user, signOut } = useAuth()

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <h1 className="text-lg font-semibold text-slate-900">Circuit</h1>
        <div className="flex items-center gap-4 text-sm text-slate-600">
          <span>Signed in as {user?.email}</span>
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
          >
            Sign out
          </button>
        </div>
      </header>
      <main>
        <SubmissionPage />
      </main>
    </div>
  )
}
