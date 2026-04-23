/*
Purpose: Shared types and normalization for policy-gap and Egyptian-legal analyzer API payloads.
Used by: PolicyGapAnalyzer.tsx, EgyptianLegalAnalyzer.tsx (gaps JSON from /api/* analysis endpoints).
Flow: Coerce snake_case and loose model shapes into stable GapItem[] for tables and charts.
*/

export interface GapItem {
  id: number
  policy: string
  framework: string
  requirement: string
  description: string
  status: string
  severity: string
  missingControls: string[]
  recommendations: string
}

export interface AnalyzedDocument {
  id: number
  document_name: string
  file_name: string
  frameworks: string | null
  gaps: GapItem[]
  created_at: string
}

// Map one API gap object (mixed casing/types) to the UI GapItem shape.
function normalizeGapItem(raw: unknown, index: number): GapItem {
  if (!raw || typeof raw !== 'object') {
    return {
      id: index + 1,
      policy: '',
      framework: '',
      requirement: '',
      description: '',
      status: 'Gap',
      severity: 'Medium',
      missingControls: [],
      recommendations: '',
    }
  }
  const o = raw as Record<string, unknown>
  const id = typeof o.id === 'number' ? o.id : index + 1
  const policy = String(o.policy ?? o.Policy ?? '').trim() || 'Unnamed'
  const framework = String(o.framework ?? o.Framework ?? '').trim()
  const requirement = String(o.requirement ?? o.Requirement ?? '').trim()
  const description = String(o.description ?? o.Description ?? '').trim()
  const status = String(o.status ?? o.Status ?? 'Gap').trim() || 'Gap'
  const severity = String(o.severity ?? o.Severity ?? 'Medium').trim() || 'Medium'
  const mc = o.missingControls ?? o.missing_controls
  const missingControls = Array.isArray(mc) ? mc.map((c) => String(c)) : []
  const recommendations = String(o.recommendations ?? o.Recommendations ?? '').trim()
  return { id, policy, framework, requirement, description, status, severity, missingControls, recommendations }
}

// Normalize gaps from an array or JSON string into GapItem[] for tables/charts.
export function normalizeGaps(raw: unknown): GapItem[] {
  if (Array.isArray(raw)) return raw.map((item, i) => normalizeGapItem(item, i))
  if (typeof raw === 'string' && raw.trim()) {
    try {
      const parsed = JSON.parse(raw) as unknown
      if (Array.isArray(parsed)) return parsed.map((item, i) => normalizeGapItem(item, i))
    } catch {
      // ignore
    }
  }
  return []
}
