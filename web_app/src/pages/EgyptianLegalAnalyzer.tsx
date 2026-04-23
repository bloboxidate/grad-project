import { useState, useEffect, useRef } from 'react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { apiJson, apiFormData, apiDownloadPolicyDocument, apiDelete } from '../api'
import { normalizeGaps, type AnalyzedDocument, type GapItem } from '../gapAnalysis'
import Card from '../components/Card'
import Table from '../components/Table'
import type { ModelsStatusResponse } from '../components/ModelSelector'

/**
 * Egyptian legal/regulatory compliance analyzer.
 *
 * Same text-extraction + JSON schema as the Policy Gap Analyzer but:
 *  - The six Egyptian legal sources are fixed (not user-selectable).
 *  - You can upload a new document OR pick any document already stored in
 *    the database and run the Egyptian-legal assessment on it.
 */

const EGYPTIAN_LEGAL_FRAMEWORKS = [
  'Egyptian Data Protection Law (Law 151/2020)',
  'Egyptian Central Bank and Banking Sector Law (Law 194/2020)',
  'CBE Cybersecurity Framework',
  'FRA Cybersecurity Regulations',
  'NTRA Security Standards',
  'EG-CERT Guidelines',
] as const

interface SourceDocument {
  id: number
  document_name: string
  file_name: string
  created_at: string
}

// Upsert one analyzed doc in local list after API returns (reanalyze keeps order).
function mergeOrPrependAnalyzedDoc(
  prev: AnalyzedDocument[],
  doc: AnalyzedDocument,
): AnalyzedDocument[] {
  const i = prev.findIndex((d) => d.id === doc.id)
  if (i >= 0) {
    const next = [...prev]
    next[i] = doc
    return next
  }
  return [doc, ...prev]
}

type RunMode =
  | { kind: 'upload'; file: File }
  | { kind: 'existing'; sourceId: number; sourceName: string }
  | { kind: 'reanalyze' }

// Egyptian six-framework analyzer: upload, pick existing source, or reanalyze.
const EgyptianLegalAnalyzer = () => {
  const [selectedGap, setSelectedGap] = useState<GapItem | null>(null)
  const [analyzedDocuments, setAnalyzedDocuments] = useState<AnalyzedDocument[]>([])
  const [sourceDocuments, setSourceDocuments] = useState<SourceDocument[]>([])
  const [selectedDocumentId, setSelectedDocumentId] = useState<number | null>(null)
  const [pickerSourceId, setPickerSourceId] = useState<string>('')
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [viewingDocId, setViewingDocId] = useState<number | null>(null)
  const [viewText, setViewText] = useState<string | null>(null)
  const [viewError, setViewError] = useState<string | null>(null)
  const [frameworkFilter, setFrameworkFilter] = useState<string>('all')
  const [showOnlyItemsToFix, setShowOnlyItemsToFix] = useState(true)
  const [llmModal, setLlmModal] = useState<RunMode | null>(null)
  const [modalLlmChoice, setModalLlmChoice] = useState<'local' | 'grc'>('local')
  const [modalDualValidation, setModalDualValidation] = useState(true)
  /** Local + dual-validation OFF: which of the two local models runs the single pass. */
  const [modalLocalModel, setModalLocalModel] = useState<'primary' | 'validation'>('primary')
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusResponse | null>(null)
  const [modelsStatusLoaded, setModelsStatusLoaded] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    loadDocuments()
    loadSourceDocuments()
  }, [])

  // Load Egyptian analysis rows for the sidebar.
  const loadDocuments = () => {
    setLoadError(null)
    apiJson<AnalyzedDocument[]>('/egyptian-legal-analysis/documents')
      .then((list) => {
        setAnalyzedDocuments(list)
        if (list.length > 0 && !list.some((d) => d.id === selectedDocumentId)) {
          setSelectedDocumentId(list[0].id)
        }
        if (list.length === 0) setSelectedDocumentId(null)
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load documents'))
  }

  // Policies uploaded for "run Egyptian legal on existing document" picker.
  const loadSourceDocuments = () => {
    apiJson<SourceDocument[]>('/egyptian-legal-analysis/source-documents')
      .then((list) => setSourceDocuments(list))
      .catch(() => setSourceDocuments([]))
  }

  // Load extracted text for preview modal.
  const openView = async (id: number) => {
    setViewingDocId(id)
    setViewText(null)
    setViewError(null)
    try {
      const res = await apiJson<{ text: string }>(`/policy-documents/${id}/text`)
      setViewText(res.text)
    } catch (err) {
      setViewError(err instanceof Error ? err.message : 'Failed to load text')
    }
  }

  // Close document preview modal.
  const closeView = () => {
    setViewingDocId(null)
    setViewText(null)
    setViewError(null)
  }

  // Download analyzed policy text.
  const handleDownload = async (doc: AnalyzedDocument) => {
    try {
      await apiDownloadPolicyDocument(doc.id, doc.file_name)
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : 'Download failed')
    }
  }

  // Delete Egyptian legal analysis row.
  const handleRemove = async (doc: AnalyzedDocument, e: React.MouseEvent) => {
    e.stopPropagation()
    if (!window.confirm(`Remove the Egyptian legal analysis for "${doc.document_name}"?`)) return
    try {
      await apiDelete(`/egyptian-legal-analysis/documents/${doc.id}`)
      setAnalyzedDocuments((prev) => prev.filter((d) => d.id !== doc.id))
      if (selectedDocumentId === doc.id) {
        const next = analyzedDocuments.find((d) => d.id !== doc.id)
        setSelectedDocumentId(next?.id ?? null)
      }
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : 'Failed to remove analysis')
    }
  }

  const selectedDocument = analyzedDocuments.find((d) => d.id === selectedDocumentId)
  const gaps = normalizeGaps(selectedDocument?.gaps)
  const filteredGaps =
    frameworkFilter === 'all' ? gaps : gaps.filter((g) => g.framework === frameworkFilter)
  const gapsToShow = showOnlyItemsToFix
    ? filteredGaps.filter((g) => g.status !== 'Compliant')
    : filteredGaps

  useEffect(() => {
    if (!llmModal) {
      setModelsStatus(null)
      setModelsStatusLoaded(false)
      return
    }
    setModelsStatusLoaded(false)
    let cancelled = false
    apiJson<ModelsStatusResponse>('/models-status', { method: 'GET' })
      .then((data) => {
        if (!cancelled) {
          setModelsStatus(data)
          const d = data.policy_gap?.dual_validation_default
          if (typeof d === 'boolean') setModalDualValidation(d)
          setModelsStatusLoaded(true)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setModelsStatus(null)
          setModelsStatusLoaded(true)
        }
      })
    return () => {
      cancelled = true
    }
  }, [llmModal])

  useEffect(() => {
    if (!llmModal || !modelsStatus?.grc.enabled) return
    if (modalLlmChoice === 'grc' && !modelsStatus.grc.available) {
      setModalLlmChoice('local')
    }
  }, [llmModal, modelsStatus, modalLlmChoice])

  // Close LLM modal and reset file input.
  const closeModal = () => {
    setLlmModal(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  // New upload: open modal in upload mode with selected file.
  const handleFileSelected = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files
    if (!files || files.length === 0) return
    const file = files[0]
    setModalLlmChoice('local')
    setModalLocalModel('primary')
    setLlmModal({ kind: 'upload', file })
  }

  // Run Egyptian legal on a policy already in DB (picker).
  const handleRunExisting = () => {
    if (!pickerSourceId) return
    const id = Number(pickerSourceId)
    const src = sourceDocuments.find((d) => d.id === id)
    if (!src) return
    setModalLlmChoice('local')
    setModalLocalModel('primary')
    setLlmModal({ kind: 'existing', sourceId: id, sourceName: src.document_name })
  }

  // Re-run assessment for the selected Egyptian analysis doc.
  const openReanalyzeModal = () => {
    if (!selectedDocumentId || isAnalyzing) return
    setModalLlmChoice('local')
    setModalLocalModel('primary')
    setLlmModal({ kind: 'reanalyze' })
  }

  // POST multipart new Egyptian legal analysis.
  const runUpload = async (
    file: File,
    choice: string,
    dualValidation: boolean,
    localModel: string | null,
  ) => {
    setAnalysisError(null)
    setIsAnalyzing(true)
    const formData = new FormData()
    formData.append('file', file)
    formData.append('model_choice', choice)
    if (choice === 'local') {
      formData.append('dual_validation', dualValidation ? '1' : '0')
      if (!dualValidation && localModel) {
        formData.append('local_model', localModel)
      }
    }
    try {
      const doc = await apiFormData<AnalyzedDocument>('/egyptian-legal-analysis', formData)
      setAnalyzedDocuments((prev) => mergeOrPrependAnalyzedDoc(prev, doc))
      setSelectedDocumentId(doc.id)
      loadSourceDocuments()
    } catch (error) {
      setAnalysisError(
        error instanceof Error
          ? error.message
          : 'Analysis failed. Is the backend (and AI service) running?',
      )
    } finally {
      setIsAnalyzing(false)
    }
  }

  // POST from-existing body for Egyptian legal pipeline.
  const runFromExisting = async (
    sourceId: number,
    choice: string,
    dualValidation: boolean,
    localModel: string | null,
  ) => {
    setAnalysisError(null)
    setIsAnalyzing(true)
    try {
      const body: Record<string, unknown> = {
        source_document_id: sourceId,
        model_choice: choice,
        dual_validation: choice === 'local' ? dualValidation : false,
      }
      if (choice === 'local' && !dualValidation && localModel) {
        body.local_model = localModel
      }
      const doc = await apiJson<AnalyzedDocument>('/egyptian-legal-analysis/from-existing', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setAnalyzedDocuments((prev) => mergeOrPrependAnalyzedDoc(prev, doc))
      setSelectedDocumentId(doc.id)
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : 'Analysis failed')
    } finally {
      setIsAnalyzing(false)
    }
  }

  // POST reanalyze for current Egyptian analysis id.
  const runReanalyze = async (
    choice: string,
    dualValidation: boolean,
    localModel: string | null,
  ) => {
    if (!selectedDocumentId) return
    setAnalysisError(null)
    setIsAnalyzing(true)
    try {
      const body: Record<string, unknown> = {
        document_id: selectedDocumentId,
        model_choice: choice,
        dual_validation: choice === 'local' ? dualValidation : false,
      }
      if (choice === 'local' && !dualValidation && localModel) {
        body.local_model = localModel
      }
      const updated = await apiJson<AnalyzedDocument>('/egyptian-legal-analysis/reanalyze', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setAnalyzedDocuments((prev) => prev.map((d) => (d.id === updated.id ? updated : d)))
    } catch (err) {
      setAnalysisError(err instanceof Error ? err.message : 'Re-analysis failed')
    } finally {
      setIsAnalyzing(false)
    }
  }

  // Dispatch upload / existing / reanalyze after modal OK.
  const confirmModal = async () => {
    if (!llmModal) return
    const choice = modalLlmChoice === 'grc' ? 'grc' : 'local'
    const dual = choice === 'local' ? modalDualValidation : false
    const localModel = choice === 'local' && !dual ? modalLocalModel : null
    const m = llmModal
    closeModal()
    if (m.kind === 'upload') {
      await runUpload(m.file, choice, dual, localModel)
    } else if (m.kind === 'existing') {
      await runFromExisting(m.sourceId, choice, dual, localModel)
    } else {
      await runReanalyze(choice, dual, localModel)
    }
  }

  const compliantCount = filteredGaps.filter((g) => g.status === 'Compliant').length
  const partialCount = filteredGaps.filter((g) => g.status === 'Partial').length
  const gapCount = filteredGaps.filter((g) => g.status === 'Gap').length
  const totalRequirements = filteredGaps.length
  const compliancePercentage =
    totalRequirements > 0
      ? Math.round(((compliantCount + partialCount * 0.5) / totalRequirements) * 100)
      : 0
  const chartData = [
    { name: 'Compliant', value: compliantCount, color: '#22c55e' },
    { name: 'Partial', value: partialCount, color: '#eab308' },
    { name: 'Gap', value: gapCount, color: '#ef4444' },
  ].filter((d) => d.value > 0)

  // Status cell badge classes.
  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Compliant':
        return 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-200'
      case 'Partial':
        return 'bg-yellow-100 dark:bg-yellow-900/40 text-yellow-800 dark:text-yellow-200'
      case 'Gap':
        return 'bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-200'
      default:
        return 'bg-gray-100 dark:bg-slate-600 text-gray-800 dark:text-slate-200'
    }
  }

  // Severity cell badge classes.
  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'High':
        return 'bg-red-100 dark:bg-red-900/40 text-red-800 dark:text-red-200'
      case 'Medium':
        return 'bg-yellow-100 dark:bg-yellow-900/40 text-yellow-800 dark:text-yellow-200'
      case 'Low':
        return 'bg-green-100 dark:bg-green-900/40 text-green-800 dark:text-green-200'
      default:
        return 'bg-gray-100 dark:bg-slate-600 text-gray-800 dark:text-slate-200'
    }
  }

  // Short locale datetime for tables.
  const formatDate = (s: string) => {
    try {
      return new Date(s).toLocaleDateString(undefined, {
        dateStyle: 'short',
        timeStyle: 'short',
      })
    } catch {
      return s
    }
  }

  const grcEnabled = modelsStatus?.grc.enabled === true
  const grcAvailable = modelsStatus?.grc.available === true
  const localAvailable = modelsStatus?.local.available !== false
  const modalTitle =
    llmModal?.kind === 'reanalyze'
      ? 'Re-analyze with which AI?'
      : llmModal?.kind === 'existing'
        ? 'Analyze existing document with which AI?'
        : 'Run Egyptian legal analysis with which AI?'
  const modalSubtitle =
    llmModal?.kind === 'upload' && llmModal.file
      ? `File: ${llmModal.file.name}`
      : llmModal?.kind === 'existing'
        ? `Document: ${llmModal.sourceName}`
        : llmModal?.kind === 'reanalyze' && selectedDocument
          ? `Updating saved analysis for “${selectedDocument.document_name}” (same list entry).`
          : 'Uses the six fixed Egyptian legal sources.'

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      {llmModal && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50 dark:bg-black/60"
          role="presentation"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeModal()
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="egy-llm-modal-title"
            className="w-full max-w-md rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 shadow-xl p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <h2
              id="egy-llm-modal-title"
              className="text-lg font-semibold text-slate-900 dark:text-slate-100"
            >
              {modalTitle}
            </h2>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{modalSubtitle}</p>
            {!modelsStatusLoaded && (
              <p className="mt-2 text-xs text-slate-400 dark:text-slate-500">
                Checking AI backends…
              </p>
            )}

            <div className="mt-5 space-y-3">
              <label
                className={`flex items-start gap-3 p-4 rounded-lg border cursor-pointer transition-colors ${
                  modalLlmChoice === 'local'
                    ? 'border-blue-500 dark:border-blue-400 bg-blue-50/80 dark:bg-blue-900/20'
                    : 'border-slate-200 dark:border-slate-600 hover:bg-slate-50 dark:hover:bg-slate-700/50'
                }`}
              >
                <input
                  type="radio"
                  name="egy-llm"
                  className="mt-1"
                  checked={modalLlmChoice === 'local'}
                  onChange={() => setModalLlmChoice('local')}
                />
                <div>
                  <div className="flex items-center gap-2 font-medium text-slate-800 dark:text-slate-200">
                    <span
                      className={`h-2 w-2 rounded-full shrink-0 ${
                        localAvailable ? 'bg-emerald-500' : 'bg-amber-400'
                      }`}
                    />
                    Local LLM (LM Studio)
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Runs on this machine.{' '}
                    {!localAvailable
                      ? 'Status: not detected — may still work if the server is up.'
                      : 'Reachable.'}
                  </p>
                </div>
              </label>

              {grcEnabled ? (
                <label
                  className={`flex items-start gap-3 p-4 rounded-lg border transition-colors ${
                    !grcAvailable ? 'opacity-60 cursor-not-allowed' : 'cursor-pointer'
                  } ${
                    modalLlmChoice === 'grc' && grcAvailable
                      ? 'border-blue-500 dark:border-blue-400 bg-blue-50/80 dark:bg-blue-900/20'
                      : 'border-slate-200 dark:border-slate-600 hover:bg-slate-50 dark:hover:bg-slate-700/50'
                  }`}
                >
                  <input
                    type="radio"
                    name="egy-llm"
                    className="mt-1"
                    checked={modalLlmChoice === 'grc'}
                    disabled={!grcAvailable}
                    onChange={() => grcAvailable && setModalLlmChoice('grc')}
                  />
                  <div>
                    <div className="flex items-center gap-2 font-medium text-slate-800 dark:text-slate-200">
                      <span
                        className={`h-2 w-2 rounded-full shrink-0 ${
                          grcAvailable ? 'bg-emerald-500' : 'bg-slate-400'
                        }`}
                      />
                      Online LLM (GRC)
                      {!grcAvailable ? (
                        <span className="text-xs font-normal text-slate-500">(offline)</span>
                      ) : null}
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                      Hosted model (e.g. Colab/ngrok).{' '}
                      {modelsStatus?.grc.name ? `Model: ${modelsStatus.grc.name}` : ''}
                    </p>
                  </div>
                </label>
              ) : null}

              {modalLlmChoice === 'local' ? (
                <label className="flex items-start gap-3 p-3 rounded-lg border border-slate-200 dark:border-slate-600 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-700/40">
                  <input
                    type="checkbox"
                    className="mt-1 rounded border-slate-300 dark:border-slate-500"
                    checked={modalDualValidation}
                    onChange={(e) => setModalDualValidation(e.target.checked)}
                  />
                  <div>
                    <span className="text-sm font-medium text-slate-800 dark:text-slate-200">
                      Dual-model validation (local)
                    </span>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                      After lama 3.1, run a second pass with foundation sec on the same document
                      and merge results. Turn off for a faster single-model run. Not used for
                      online (GRC).
                    </p>
                  </div>
                </label>
              ) : null}

              {modalLlmChoice === 'local' && !modalDualValidation ? (
                <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-600 bg-slate-50/60 dark:bg-slate-700/30">
                  <label
                    htmlFor="egy-local-model"
                    className="block text-sm font-medium text-slate-800 dark:text-slate-200"
                  >
                    Local model
                  </label>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Pick which LM Studio model runs the single-pass analysis.
                  </p>
                  <select
                    id="egy-local-model"
                    value={modalLocalModel}
                    onChange={(e) =>
                      setModalLocalModel(e.target.value === 'validation' ? 'validation' : 'primary')
                    }
                    className="mt-2 w-full rounded-md border border-slate-300 dark:border-slate-500 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  >
                    <option value="primary">lama 3.1</option>
                    <option value="validation">foundation sec</option>
                  </select>
                </div>
              ) : null}
            </div>

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={closeModal}
                className="px-4 py-2 text-sm font-medium text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-700 border border-slate-300 dark:border-slate-600 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-600"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void confirmModal()}
                disabled={modalLlmChoice === 'grc' && !grcAvailable}
                className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {llmModal?.kind === 'reanalyze' ? 'Reanalyze' : 'Analyze'}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <div className="flex flex-wrap items-start justify-between gap-4 mb-2">
          <div className="flex items-center gap-3">
            <div className="h-9 w-1 rounded-full bg-amber-500 dark:bg-amber-400" />
            <h1 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">
              Egyptian Legal Compliance Analyzer
            </h1>
          </div>
        </div>
        <p className="text-sm text-slate-500 dark:text-slate-400 ml-4">
          Assess a policy or procedure document against the six fixed Egyptian legal and regulatory
          sources. Upload, pick a stored document, or{' '}
          <strong className="font-medium text-slate-600 dark:text-slate-300">
            re-run analysis on an item you already saved
          </strong>{' '}
          — no new upload or picker required. Re-running the same file updates that saved row (no
          duplicates in the list).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <Card title="Legal sources (fixed)">
          <p className="text-sm text-gray-600 dark:text-slate-400 mb-3">
            Every analysis on this page is run against all six Egyptian sources. You cannot change
            this list.
          </p>
          <ol className="list-decimal list-inside space-y-1 text-sm text-slate-700 dark:text-slate-300">
            {EGYPTIAN_LEGAL_FRAMEWORKS.map((fw) => (
              <li key={fw}>{fw}</li>
            ))}
          </ol>
          {analyzedDocuments.length > 0 && selectedDocumentId && (
            <div className="mt-4 space-y-2">
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Select an analysis in “Saved Egyptian-legal analyses” below, then re-run on the
                stored legal text without uploading again.
              </p>
              <button
                type="button"
                onClick={openReanalyzeModal}
                disabled={isAnalyzing}
                className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isAnalyzing ? 'Analyzing…' : 'Re-run legal analysis (selected document)'}
              </button>
            </div>
          )}
        </Card>

        <Card title="Run analysis">
          <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
            Option 1 — Upload a new document
          </label>
          <div className="mt-1 flex justify-center px-6 pt-5 pb-6 border-2 border-gray-300 dark:border-slate-600 border-dashed rounded-md">
            <div className="space-y-1 text-center">
              <svg
                className="mx-auto h-10 w-10 text-gray-400 dark:text-slate-500"
                stroke="currentColor"
                fill="none"
                viewBox="0 0 48 48"
              >
                <path
                  d="M28 8H12a4 4 0 00-4 4v20m32-12v8m0 0v8a4 4 0 01-4 4H12a4 4 0 01-4-4v-4m32-4l-3.172-3.172a4 4 0 00-5.656 0L28 28M8 32l9.172-9.172a4 4 0 015.656 0L28 28m0 0l4 4m4-24h8m-4-4v8m-12 4h.02"
                  strokeWidth={2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <div className="flex text-sm text-gray-600 dark:text-slate-400">
                <label className="relative cursor-pointer bg-transparent rounded-md font-medium text-blue-600 dark:text-blue-400 hover:text-blue-500 dark:hover:text-blue-300">
                  <span>Upload file</span>
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="sr-only"
                    accept=".pdf,.docx,.txt"
                    onChange={handleFileSelected}
                    disabled={isAnalyzing}
                  />
                </label>
                <p className="pl-1">or drag and drop</p>
              </div>
              <p className="text-xs text-gray-500 dark:text-slate-400">
                PDF, DOCX, TXT. Same text-extraction pipeline as the Policy Gap Analyzer.
              </p>
            </div>
          </div>

          <div className="mt-6">
            <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
              Option 2 — Pick a document already in the database
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={pickerSourceId}
                onChange={(e) => setPickerSourceId(e.target.value)}
                disabled={isAnalyzing || sourceDocuments.length === 0}
                className="flex-1 min-w-[220px] px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
              >
                <option value="">
                  {sourceDocuments.length === 0
                    ? 'No stored documents yet — upload one first'
                    : 'Choose a stored document…'}
                </option>
                {sourceDocuments.map((d) => {
                  const hasEgyptian = analyzedDocuments.some(
                    (a) => a.file_name === d.file_name && a.document_name === d.document_name,
                  )
                  return (
                    <option key={d.id} value={d.id}>
                      {d.document_name} — {formatDate(d.created_at)}
                      {hasEgyptian ? ' · Egyptian analysis exists (Analyze refreshes it)' : ''}
                    </option>
                  )
                })}
              </select>
              <button
                type="button"
                onClick={handleRunExisting}
                disabled={isAnalyzing || !pickerSourceId}
                className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                Analyze
              </button>
              <button
                type="button"
                onClick={loadSourceDocuments}
                className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300"
              >
                Refresh
              </button>
            </div>
            <p className="mt-1 text-xs text-gray-500 dark:text-slate-400">
              Shows every policy document stored in the database. If that file already has an
              Egyptian-legal result (same name), analyzing again updates that row — it will not
              appear twice in the saved list.
            </p>
          </div>

          {analyzedDocuments.length > 0 && selectedDocumentId && (
            <div className="mt-6 rounded-lg border border-blue-200 dark:border-blue-800 bg-blue-50/60 dark:bg-blue-900/25 px-4 py-3">
              <p className="text-sm font-medium text-slate-800 dark:text-slate-200">
                Re-run on saved legal text only
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                The document selected in “Saved Egyptian-legal analyses” below is already stored.
                Use this to refresh the assessment without uploading or using the picker.
              </p>
              <button
                type="button"
                onClick={openReanalyzeModal}
                disabled={isAnalyzing}
                className="mt-3 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isAnalyzing ? 'Analyzing…' : 'Re-run legal analysis on selected saved item'}
              </button>
            </div>
          )}

          {isAnalyzing && (
            <p className="mt-3 text-sm text-blue-600 dark:text-blue-400">
              Analyzing document with AI…
            </p>
          )}
          {analysisError && (
            <p className="mt-3 text-sm text-red-600 dark:text-red-400">{analysisError}</p>
          )}
        </Card>
      </div>

      {(analyzedDocuments.length > 0 || !loadError) && (
        <Card title="Saved Egyptian-legal analyses" className="mb-6">
          <p className="text-sm text-gray-600 dark:text-slate-400 mb-3">
            Select an analysis to view its findings. View the source text, download it, or remove
            old analyses.
          </p>
          {analyzedDocuments.length === 0 ? (
            <div className="flex flex-wrap items-center gap-3 py-2">
              <p className="text-sm text-gray-500 dark:text-slate-400">
                No Egyptian-legal analyses yet. Upload a document or pick a stored one above.
              </p>
              <button
                type="button"
                onClick={loadDocuments}
                className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300"
              >
                Refresh list
              </button>
            </div>
          ) : (
            <ul className="space-y-1">
              {analyzedDocuments.map((doc) => (
                <li key={doc.id} className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedDocumentId(doc.id)}
                    className={`flex-1 text-left px-3 py-2 rounded-md text-sm font-medium ${
                      selectedDocumentId === doc.id
                        ? 'bg-blue-100 dark:bg-blue-900/40 text-blue-800 dark:text-blue-200'
                        : 'text-gray-700 dark:text-slate-300 hover:bg-gray-100 dark:hover:bg-slate-700/50'
                    }`}
                  >
                    {doc.document_name} — {formatDate(doc.created_at)}
                  </button>
                  <button
                    type="button"
                    onClick={() => openView(doc.id)}
                    className="text-sm text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 whitespace-nowrap"
                  >
                    View
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownload(doc)}
                    className="text-sm text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 whitespace-nowrap"
                  >
                    Download
                  </button>
                  <button
                    type="button"
                    onClick={(e) => handleRemove(doc, e)}
                    className="text-sm text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-300 whitespace-nowrap"
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {loadError && (
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <p className="text-sm text-amber-600 dark:text-amber-400">{loadError}</p>
          <button
            type="button"
            onClick={loadDocuments}
            className="text-sm font-medium text-amber-700 dark:text-amber-300 hover:underline"
          >
            Try again
          </button>
        </div>
      )}

      {selectedDocument && (
        <Card title="Compliance overview" className="mb-6">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <p className="text-sm text-gray-600 dark:text-slate-400">
              Distribution by status across all Egyptian legal sources
              {selectedDocument ? ` (${selectedDocument.document_name})` : ''}.
            </p>
            <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-slate-400">
              Filter by source:
              <select
                value={frameworkFilter}
                onChange={(e) => setFrameworkFilter(e.target.value)}
                className="px-2 py-1 border border-gray-300 dark:border-slate-600 rounded-md text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
              >
                <option value="all">All sources</option>
                {EGYPTIAN_LEGAL_FRAMEWORKS.map((fw) => (
                  <option key={fw} value={fw}>
                    {fw}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex flex-col sm:flex-row items-center gap-6">
            <div
              className="w-full sm:w-64 h-64 flex-shrink-0 relative"
              style={{ minHeight: '256px' }}
            >
              {isAnalyzing ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <svg className="w-full h-full" viewBox="0 0 100 100">
                    <defs>
                      <linearGradient
                        id="egy-chart-load-gradient"
                        x1="0%"
                        y1="0%"
                        x2="100%"
                        y2="100%"
                      >
                        <stop offset="0%" stopColor="#3b82f6" />
                        <stop offset="50%" stopColor="#8b5cf6" />
                        <stop offset="100%" stopColor="#06b6d4" />
                      </linearGradient>
                    </defs>
                    <circle
                      cx="50"
                      cy="50"
                      r="42"
                      fill="none"
                      stroke="#e5e7eb"
                      strokeWidth="8"
                    />
                    <g style={{ transformOrigin: '50px 50px' }} className="animate-spin">
                      <circle
                        cx="50"
                        cy="50"
                        r="42"
                        fill="none"
                        stroke="url(#egy-chart-load-gradient)"
                        strokeWidth="8"
                        strokeLinecap="round"
                        strokeDasharray="66 198"
                      />
                    </g>
                  </svg>
                  <p
                    className="absolute text-sm font-medium text-gray-500 dark:text-slate-400 animate-pulse"
                    style={{ bottom: '28%', marginLeft: '6px' }}
                  >
                    Analyzing…
                  </p>
                </div>
              ) : (
                <>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={
                          chartData.length
                            ? chartData
                            : [{ name: 'No data', value: 1, color: '#e5e7eb' }]
                        }
                        cx="50%"
                        cy="50%"
                        innerRadius="55%"
                        outerRadius="85%"
                        paddingAngle={2}
                        dataKey="value"
                        nameKey="name"
                      >
                        {chartData.length
                          ? chartData.map((entry) => (
                              <Cell key={entry.name} fill={entry.color} />
                            ))
                          : [<Cell key="nodata" fill="#e5e7eb" />]}
                      </Pie>
                      <Tooltip
                        formatter={(value) => [`${value ?? 0} requirement(s)`, '']}
                        wrapperStyle={{ zIndex: 50 }}
                        contentStyle={{
                          backgroundColor: 'white',
                          border: '1px solid #e5e7eb',
                          borderRadius: '6px',
                          boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  {chartData.length > 0 && (
                    <div className="flex flex-wrap justify-center gap-x-6 gap-y-1.5 -mt-4">
                      {chartData.map((entry) => (
                        <div
                          key={entry.name}
                          className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400"
                        >
                          <span
                            className="shrink-0 w-3 h-3 rounded-sm border border-slate-300/50 dark:border-slate-600"
                            style={{ backgroundColor: entry.color }}
                          />
                          <span>{entry.name}</span>
                        </div>
                      ))}
                    </div>
                  )}
                  {totalRequirements > 0 && (
                    <div
                      className="absolute inset-0 flex items-center justify-center pointer-events-none"
                      style={{ marginTop: '-0.5rem', zIndex: 0 }}
                    >
                      <div className="text-center">
                        <span className="text-3xl font-bold text-gray-900 dark:text-slate-100">
                          {compliancePercentage}%
                        </span>
                        <p className="text-xs text-gray-500 dark:text-slate-400">Compliance</p>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
            <div className="text-sm text-gray-600 dark:text-slate-400">
              <p className="mb-2 font-medium text-gray-700 dark:text-slate-300">
                Sources assessed:
              </p>
              <ul className="list-disc list-inside space-y-1">
                {EGYPTIAN_LEGAL_FRAMEWORKS.map((fw) => (
                  <li key={fw}>{fw}</li>
                ))}
              </ul>
            </div>
          </div>
        </Card>
      )}

      <Card title="Gap Analysis Results">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <p className="text-sm text-gray-600 dark:text-slate-400">
            {totalRequirements} requirement{totalRequirements !== 1 ? 's' : ''}: {compliantCount}{' '}
            Compliant, {partialCount} Partial, {gapCount} Gap
          </p>
          <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-slate-400 cursor-pointer">
            <input
              type="checkbox"
              checked={showOnlyItemsToFix}
              onChange={(e) => setShowOnlyItemsToFix(e.target.checked)}
              className="rounded border-gray-300 dark:border-slate-600 text-blue-600 focus:ring-blue-500 bg-white dark:bg-slate-700"
            />
            Show only items to fix (Partial / Gap)
          </label>
        </div>
        <Table headers={['Policy', 'Source & Requirement', 'Status', 'Severity', 'Actions']}>
          {gapsToShow.length === 0 && !isAnalyzing && (
            <tr>
              <td
                colSpan={5}
                className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-400"
              >
                {analyzedDocuments.length === 0
                  ? 'Upload a policy document (PDF, DOCX, or TXT) or pick one from the database. The assessment will run against all six Egyptian legal sources.'
                  : selectedDocument
                    ? filteredGaps.length === 0
                      ? 'No findings for the selected source filter.'
                      : 'No items to fix — all requirements are compliant for the selected source.'
                    : 'Select a saved analysis above or run a new one.'}
              </td>
            </tr>
          )}
          {gapsToShow.map((gap) => (
            <tr key={gap.id} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
              <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900 dark:text-slate-100">
                {gap.policy}
              </td>
              <td className="px-6 py-4 text-sm text-gray-500 dark:text-slate-400 max-w-xs sm:max-w-md break-words align-top">
                <div className="font-medium text-gray-700 dark:text-slate-300">{gap.framework}</div>
                <div>{gap.requirement}</div>
              </td>
              <td className="px-6 py-4 whitespace-nowrap">
                <span
                  className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${getStatusColor(
                    gap.status,
                  )}`}
                >
                  {gap.status}
                </span>
              </td>
              <td className="px-6 py-4 whitespace-nowrap">
                <span
                  className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${getSeverityColor(
                    gap.severity,
                  )}`}
                >
                  {gap.severity}
                </span>
              </td>
              <td className="px-6 py-4 whitespace-nowrap">
                <button
                  type="button"
                  onClick={() => setSelectedGap(gap)}
                  className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 underline focus:outline-none focus:ring-2 focus:ring-blue-500 rounded"
                >
                  View details
                </button>
              </td>
            </tr>
          ))}
        </Table>
      </Card>

      {viewingDocId !== null && (
        <div className="fixed inset-0 bg-gray-600 bg-opacity-50 dark:bg-black/60 overflow-y-auto h-full w-full z-50">
          <div className="relative top-12 mx-auto p-5 border border-slate-200 dark:border-slate-600 w-11/12 md:w-3/4 lg:w-2/3 max-h-[80vh] shadow-lg rounded-md bg-white dark:bg-slate-800 flex flex-col">
            <div className="flex justify-between items-center mb-4 flex-shrink-0">
              <h3 className="text-lg font-medium text-gray-900 dark:text-slate-100">
                {analyzedDocuments.find((d) => d.id === viewingDocId)?.document_name ??
                  'Policy document'}
              </h3>
              <button
                type="button"
                onClick={closeView}
                className="text-gray-400 hover:text-gray-600 dark:text-slate-400 dark:hover:text-slate-200 text-xl"
              >
                ✕
              </button>
            </div>
            <div className="flex-1 overflow-y-auto border border-slate-200 dark:border-slate-600 rounded p-4 bg-gray-50 dark:bg-slate-700/50 min-h-[200px]">
              {viewError && <p className="text-sm text-red-600 dark:text-red-400">{viewError}</p>}
              {viewText !== null && (
                <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans">
                  {viewText}
                </pre>
              )}
              {viewText === null && !viewError && (
                <p className="text-sm text-gray-500 dark:text-slate-400">Loading…</p>
              )}
            </div>
          </div>
        </div>
      )}

      {selectedGap && (
        <div className="fixed inset-0 bg-gray-600 bg-opacity-50 dark:bg-black/60 overflow-y-auto h-full w-full z-50">
          <div className="relative top-20 mx-auto p-5 border border-slate-200 dark:border-slate-600 w-11/12 md:w-3/4 lg:w-1/2 shadow-lg rounded-md bg-white dark:bg-slate-800">
            <div className="mt-3">
              <div className="flex justify-between items-center mb-4">
                <div>
                  <h3 className="text-lg font-medium text-gray-900 dark:text-slate-100">
                    {selectedGap.policy}
                  </h3>
                  <p className="text-sm text-gray-500 dark:text-slate-400 mt-1">
                    {selectedGap.framework} · {selectedGap.requirement}
                  </p>
                  {selectedGap.description?.trim() ? (
                    <p className="text-sm text-gray-500 dark:text-slate-400 mt-2 max-w-prose">
                      {selectedGap.description}
                    </p>
                  ) : null}
                </div>
                <button
                  onClick={() => setSelectedGap(null)}
                  className="text-gray-400 hover:text-gray-600 dark:text-slate-400 dark:hover:text-slate-200"
                >
                  ✕
                </button>
              </div>
              <div className="space-y-4">
                <div>
                  <h4 className="text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                    Missing Controls:
                  </h4>
                  <ul className="list-disc list-inside text-sm text-gray-600 dark:text-slate-400">
                    {selectedGap.missingControls?.length > 0 ? (
                      selectedGap.missingControls.map((control, index) => (
                        <li key={index}>{control}</li>
                      ))
                    ) : (
                      <li>None</li>
                    )}
                  </ul>
                </div>
                {selectedGap.recommendations && (
                  <div>
                    <h4 className="text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                      Recommendations:
                    </h4>
                    <p className="text-sm text-gray-600 dark:text-slate-400">
                      {selectedGap.recommendations}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default EgyptianLegalAnalyzer
