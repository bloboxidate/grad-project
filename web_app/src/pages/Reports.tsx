import { useEffect, useState } from 'react'
import Card from '../components/Card'
import Table from '../components/Table'
import { apiJson, apiDownloadBlob } from '../api'

interface ChecklistItem {
  document_name: string
  framework: string
  requirement: string
  status: string
  severity: string
  last_reviewed: string
}

interface ReportData {
  checklist: ChecklistItem[]
  summary: { total_items: number; compliant: number; partial: number; non_compliant: number }
}

interface ModelsStatus {
  local: { available: boolean; name: string }
  grc: { available: boolean; name: string; enabled: boolean }
  policy_gap: {
    dual_validation_default: boolean
    primary_local_model: string
    validation_local_model: string
  }
}

// API value sent to the backend. Labels shown to the user are "lama 3.1" / "foundation sec".
type LocalModelChoice = 'primary' | 'validation'

// Compliance checklist table + PDF audit export with model choice.
const Reports = () => {
  const [data, setData] = useState<ReportData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pdfLoading, setPdfLoading] = useState(false)
  const [pdfError, setPdfError] = useState<string | null>(null)
  const [modelsStatus, setModelsStatus] = useState<ModelsStatus | null>(null)
  const [localModel, setLocalModel] = useState<LocalModelChoice>('primary')

  useEffect(() => {
    apiJson<ReportData>('/reports/compliance')
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load report'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    apiJson<ModelsStatus>('/models-status')
      .then(setModelsStatus)
      .catch(() => {
        // non-fatal: foundation sec option will show as (not configured) if we never load
      })
  }, [])

  // Badge color for checklist status column.
  const getStatusColor = (status: string) => {
    const s = (status || '').toLowerCase()
    if (s === 'compliant') return 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-200'
    if (s === 'partial') return 'bg-yellow-100 dark:bg-yellow-900/40 text-yellow-800 dark:text-yellow-200'
    if (s === 'gap' || s === 'non-compliant' || s === 'noncompliant')
      return 'bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-200'
    return 'bg-gray-100 dark:bg-slate-600 text-gray-800 dark:text-slate-200'
  }

  // Badge color for checklist severity column.
  const getSeverityColor = (severity: string) => {
    const s = (severity || '').toLowerCase()
    if (s === 'critical' || s === 'high')
      return 'bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-200'
    if (s === 'medium')
      return 'bg-yellow-100 dark:bg-yellow-900/40 text-yellow-800 dark:text-yellow-200'
    if (s === 'low')
      return 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-200'
    return 'bg-gray-100 dark:bg-slate-600 text-gray-800 dark:text-slate-200'
  }

  // Date-only display for "last reviewed" cells.
  const formatDate = (iso: string) => {
    if (!iso) return '—'
    return new Date(iso).toLocaleDateString(undefined, { dateStyle: 'medium' })
  }

  // Download checklist as CSV in the browser.
  const exportCsv = () => {
    if (!data?.checklist.length) return
    const headers = ['Document', 'Framework', 'Requirement', 'Status', 'Severity', 'Last Reviewed']
    const rows = data.checklist.map((r) =>
      [r.document_name, r.framework, r.requirement, r.status, r.severity, formatDate(r.last_reviewed)].map((c) =>
        `"${String(c).replace(/"/g, '""')}"`
      ).join(',')
    )
    const csv = [headers.join(','), ...rows].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `compliance-report-${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  // Request branded audit PDF with local model routing query params.
  const generateAuditPdf = () => {
    setPdfError(null)
    setPdfLoading(true)
    const defaultName = `audit-report-${new Date().toISOString().slice(0, 10)}.pdf`
    const params = new URLSearchParams({
      model_choice: 'local',
      local_model: localModel,
    })
    apiDownloadBlob(`/reports/audit-pdf?${params.toString()}`, defaultName)
      .then(() => setPdfLoading(false))
      .catch((err) => {
        setPdfError(err instanceof Error ? err.message : 'Failed to generate PDF')
        setPdfLoading(false)
      })
  }

  const foundationSecAvailable = Boolean(
    modelsStatus?.policy_gap?.validation_local_model &&
      modelsStatus.policy_gap.validation_local_model.trim().length > 0,
  )

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <div className="flex justify-between items-center flex-wrap gap-4">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Compliance Reports</h1>
            <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
              View and export compliance checklists from policy gap analysis
            </p>
          </div>
          <div className="flex flex-wrap gap-3 items-end">
            <label className="flex flex-col text-xs text-gray-600 dark:text-slate-400">
              <span className="mb-1 font-medium">Select Model</span>
              <select
                value={localModel}
                onChange={(e) => setLocalModel(e.target.value as LocalModelChoice)}
                disabled={pdfLoading}
                title="Pick which local LM Studio model writes the audit report"
                className="bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100 border border-slate-300 dark:border-slate-600 rounded-md px-3 py-2 text-sm disabled:opacity-50"
              >
                <option value="primary">lama 3.1</option>
                <option value="validation" disabled={!foundationSecAvailable}>
                  foundation sec{foundationSecAvailable ? '' : ' (not configured)'}
                </option>
              </select>
            </label>
            <button
              onClick={exportCsv}
              disabled={!data?.checklist?.length}
              className="bg-gray-200 dark:bg-slate-600 text-gray-700 dark:text-slate-200 px-4 py-2 rounded-md hover:bg-gray-300 dark:hover:bg-slate-500 text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Export CSV
            </button>
            <button
              onClick={generateAuditPdf}
              disabled={pdfLoading}
              className="bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-md text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {pdfLoading ? 'Generating PDF…' : 'Generate audit report (PDF)'}
            </button>
          </div>
        </div>
      </div>

      {loading && <p className="text-gray-600 dark:text-slate-400">Loading report…</p>}
      {error && <p className="text-red-600 dark:text-red-400 mb-4">{error}</p>}
      {pdfError && <p className="text-red-600 dark:text-red-400 mb-4">{pdfError}</p>}

      {!loading && data && (
        <>
          <Card title="Compliance Checklist">
            <Table headers={['Document', 'Framework', 'Requirement', 'Status', 'Severity', 'Last Reviewed']}>
              {data.checklist.length === 0 ? (
                <tr>
                  <td
                    colSpan={6}
                    className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-400"
                  >
                    No gap analysis data yet. Run policy gap analysis to see items here.
                  </td>
                </tr>
              ) : (
                data.checklist.map((row, idx) => (
                  <tr key={idx} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                    <td className="px-6 py-4 text-sm text-gray-900 dark:text-slate-100">
                      {row.document_name}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-700 dark:text-slate-300">{row.framework}</td>
                    <td className="px-6 py-4 text-sm text-gray-700 dark:text-slate-300">{row.requirement}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${getStatusColor(row.status)}`}
                      >
                        {row.status || '—'}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${getSeverityColor(row.severity)}`}
                      >
                        {row.severity || '—'}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-500 dark:text-slate-400">
                      {formatDate(row.last_reviewed)}
                    </td>
                  </tr>
                ))
              )}
            </Table>
          </Card>

          <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card title="Summary Statistics">
              <div className="space-y-4">
                <div className="flex justify-between">
                  <span className="text-sm text-gray-600 dark:text-slate-400">Total Items</span>
                  <span className="text-sm font-medium text-gray-900 dark:text-slate-100">
                    {data.summary.total_items}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-gray-600 dark:text-slate-400">Compliant</span>
                  <span className="text-sm font-medium text-green-600 dark:text-green-400">
                    {data.summary.compliant}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-gray-600 dark:text-slate-400">Partial</span>
                  <span className="text-sm font-medium text-yellow-600 dark:text-yellow-400">
                    {data.summary.partial}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-sm text-gray-600 dark:text-slate-400">Non-Compliant / Gap</span>
                  <span className="text-sm font-medium text-red-600 dark:text-red-400">
                    {data.summary.non_compliant}
                  </span>
                </div>
              </div>
            </Card>

            <Card title="Quick Actions">
              <div className="space-y-3">
                <a
                  href="/admin/policy-gap"
                  className="block w-full text-left px-4 py-2 text-sm text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 rounded-md"
                >
                  Policy Gap Analyzer — run or re-run analysis
                </a>
                <p className="text-xs text-gray-500 dark:text-slate-400 px-4">
                  Data on this page comes from analyzed policy documents. Export CSV to download the checklist.
                </p>
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

export default Reports
