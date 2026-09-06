import { PROGRESS_TOTAL_STEPS } from './constants'
import type { ProgressPayload } from './types'

interface LoadingStateProps {
  progress: ProgressPayload | null
}

/**
 * Stream A progress display. Deliberately category-agnostic — never renders
 * `progress.category` or a reviewer name (PRD 4 / PRD 10 require the live
 * bar to stay generic; per-category detail belongs to the report, a later cycle).
 */
export function LoadingState({ progress }: LoadingStateProps) {
  const step = progress?.step ?? 0
  const total = progress?.total ?? PROGRESS_TOTAL_STEPS
  const pct = Math.min(100, Math.max(4, Math.round((step / total) * 100)))

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-2xl flex-col items-center justify-center px-6 py-16">
      <div role="status" aria-live="polite" className="text-center">
        <p className="text-sm font-medium text-slate-700">Reviewing your analysis…</p>
        <p className="mt-1 text-xs text-slate-400">
          This usually takes about a minute. Step {Math.max(step, 1)} of {total}.
        </p>
      </div>
      <div className="mt-6 w-full max-w-sm overflow-hidden rounded-full bg-slate-200">
        <div
          className="h-2 animate-pulse rounded-full bg-slate-900 transition-[width] duration-500 ease-out"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}
