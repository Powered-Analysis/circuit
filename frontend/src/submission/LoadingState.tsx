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
  // `progress.step` counts *completed* steps (dispatcher.py emits it once a
  // step finishes), so the step currently in flight is one past that —
  // otherwise the bar reads as stuck at "Step 1" through all of context
  // review and again jumps straight to "complete" once the last reviewer
  // finishes, before the user ever sees the final step render.
  const completed = progress?.step ?? 0
  const total = progress?.total ?? PROGRESS_TOTAL_STEPS
  const runningStep = Math.min(completed + 1, total)
  const pct = Math.min(100, Math.max(4, Math.round((completed / total) * 100)))

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-2xl flex-col items-center justify-center px-6 py-16">
      <div role="status" aria-live="polite" className="text-center">
        <p className="text-sm font-medium text-slate-700">Reviewing your analysis…</p>
        <p className="mt-1 text-xs text-slate-500">
          This usually takes a few minutes. Running Step {runningStep} of {total}.
        </p>
        <p className="mt-3 text-xs text-slate-500">
          Keep this tab open until the review finishes. Closing it, navigating away, or losing
          your connection will end the review and use one of your daily critiques, with no way
          to resume it.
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
