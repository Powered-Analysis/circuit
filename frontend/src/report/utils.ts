import type { Finding, ReportBody, ReviewerCategory, Severity } from './types'

export interface FindingWithCategoryIndex {
  finding: Finding
  /** This finding's position within its own category's list — see the doc comment on `withCategoryIndex`. */
  categoryIndex: number
}

/**
 * `/api/feedback`'s `finding_index` is the finding's position within its own
 * category's list (`findings_by_category[category]`), NOT its position in the
 * flat `findings` list. The flat list and every per-category list are sorted
 * with the same comparator (severity desc, not_fixable first, canonical
 * category order — see `aggregator.py::_sort_findings`), and a finding's
 * category never changes, so the k-th time a given category is encountered
 * while scanning the flat list in order is exactly
 * `findings_by_category[category][k]`. A running per-category counter over
 * the flat list therefore reproduces the correct `finding_index` without a
 * second pass over `findings_by_category`.
 */
export function withCategoryIndex(findings: Finding[]): FindingWithCategoryIndex[] {
  const counters = new Map<ReviewerCategory, number>()
  return findings.map((finding) => {
    const categoryIndex = counters.get(finding.error_category) ?? 0
    counters.set(finding.error_category, categoryIndex + 1)
    return { finding, categoryIndex }
  })
}

/** Splits an already severity-sorted list into its two tiers, preserving relative order. */
export function bySeverityTier(
  findings: FindingWithCategoryIndex[],
): Record<Severity, FindingWithCategoryIndex[]> {
  return {
    critical: findings.filter((entry) => entry.finding.severity === 'critical'),
    standard: findings.filter((entry) => entry.finding.severity === 'standard'),
  }
}

export function countBySeverity(findings: Finding[]): Record<Severity, number> {
  const counts: Record<Severity, number> = { critical: 0, standard: 0 }
  for (const finding of findings) {
    counts[finding.severity] += 1
  }
  return counts
}

/** e.g. "1 Critical, 2 Standard" — omits a tier with zero findings. */
export function formatSeverityCountLabel(findings: Finding[]): string {
  const counts = countBySeverity(findings)
  const parts: string[] = []
  if (counts.critical > 0) parts.push(`${counts.critical} Critical`)
  if (counts.standard > 0) parts.push(`${counts.standard} Standard`)
  return parts.join(', ')
}

/**
 * Categories present in `findings_by_category` with an empty array — the
 * "no finding" clean-pass outcome state (PRD 3). Preserves the canonical
 * category ordering the backend already keys this dict by.
 */
export function cleanPassCategories(findingsByCategory: ReportBody['findings_by_category']): ReviewerCategory[] {
  return (Object.entries(findingsByCategory) as [ReviewerCategory, Finding[]][])
    .filter(([, findings]) => findings.length === 0)
    .map(([category]) => category)
}
