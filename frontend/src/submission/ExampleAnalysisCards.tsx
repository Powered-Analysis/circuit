import { useState } from 'react'

import { EXAMPLE_ANALYSES, type ExampleAnalysis } from './exampleAnalyses'

interface ExampleAnalysisCardsProps {
  onLoadExample: (input: { text: string; figures: { filename: string; blob: Blob }[] }) => void
}

/**
 * "Use an example analysis" picker (issue #280): three cards that replace the
 * draft text + attachments with a real sample run, so first-time users can see
 * a report without bringing their own analysis first.
 */
export function ExampleAnalysisCards({ onLoadExample }: ExampleAnalysisCardsProps) {
  const [loadingId, setLoadingId] = useState<string | null>(null)
  const [errorId, setErrorId] = useState<string | null>(null)

  async function handleSelect(example: ExampleAnalysis) {
    if (loadingId) return
    setLoadingId(example.id)
    setErrorId(null)
    try {
      const textResponse = await fetch(example.textUrl)
      if (!textResponse.ok) throw new Error(`failed to fetch ${example.textUrl}`)
      const text = await textResponse.text()

      const figures = await Promise.all(
        example.figures.map(async (figure) => {
          const response = await fetch(figure.url)
          if (!response.ok) throw new Error(`failed to fetch ${figure.url}`)
          return { filename: figure.filename, blob: await response.blob() }
        }),
      )

      onLoadExample({ text, figures })
    } catch {
      setErrorId(example.id)
    } finally {
      setLoadingId(null)
    }
  }

  return (
    <div className="mt-6">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Use an example analysis</p>
      <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-3">
        {EXAMPLE_ANALYSES.map((example) => (
          <button
            key={example.id}
            type="button"
            onClick={() => void handleSelect(example)}
            disabled={loadingId !== null}
            className="rounded-lg border border-slate-200 bg-white p-3 text-left transition-colors hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <p className="text-sm font-semibold text-slate-900">{example.dataset}</p>
            <p className="mt-1 text-xs text-slate-500">{example.description}</p>
            <p className="mt-2 text-xs font-medium text-slate-400">
              {loadingId === example.id ? 'Loading…' : `Written by ${example.model}`}
            </p>
            {errorId === example.id && (
              <p role="alert" className="mt-1 text-xs text-red-600">
                Couldn't load this example — try again.
              </p>
            )}
          </button>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-400">
        Datasets from the{' '}
        <a
          href="https://archive.ics.uci.edu/"
          target="_blank"
          rel="noreferrer"
          className="underline hover:text-slate-600"
        >
          UCI Machine Learning Repository
        </a>
        , used under CC BY 4.0.
      </p>
    </div>
  )
}
