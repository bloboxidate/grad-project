import { useState, useEffect, useRef } from 'react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { apiJson, apiFormData, apiDownloadPolicyDocument, apiDelete } from '../api'
import { normalizeGaps, type AnalyzedDocument, type GapItem } from '../gapAnalysis'
import Card from '../components/Card'
import Table from '../components/Table'
import type { ModelsStatusResponse } from '../components/ModelSelector'

const frameworks = ['PCI DSS', 'ISO 27001', 'NIST CSF', 'SOC 2', 'COBIT 2019']

// Admin PCI/ISO/NIST/SOC/COBIT gap analysis UI (upload, reanalyze, charts, export).
const PolicyGapAnalyzer = () => {
  const [selectedFrameworks, setSelectedFrameworks] = useState<string[]>(['PCI DSS'])
  const [selectedGap, setSelectedGap] = useState<GapItem | null>(null)
  const [analyzedDocuments, setAnalyzedDocuments] = useState<AnalyzedDocument[]>([])
  const [selectedDocumentId, setSelectedDocumentId] = useState<number | null>(null)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [viewingDocId, setViewingDocId] = useState<number | null>(null)
  const [viewText, setViewText] = useState<string | null>(null)
  const [viewError, setViewError] = useState<string | null>(null)
  const [showOnlyItemsToFix, setShowOnlyItemsToFix] = useState(true)
  /** Modal for choosing LLM before upload analyze or reanalyze */
  const [gapLlmModal, setGapLlmModal] = useState<
    null | { kind: 'upload'; file: File } | { kind: 'reanalyze' }
  >(null)
  const [modalLlmChoice, setModalLlmChoice] = useState<'local' | 'grc'>('local')
  /** Local-only: second LM pass for validation (default from server env). */
  const [modalDualValidation, setModalDualValidation] = useState(true)
  /** Local + dual-validation OFF: which of the two local models runs the single pass. */
  const [modalLocalModel, setModalLocalModel] = useState<'primary' | 'validation'>('primary')
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusResponse | null>(null)
  const [modelsStatusLoaded, setModelsStatusLoaded] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    loadDocuments()
  }, [])

  // When the selected document changes, sync the framework filter to that document's frameworks so its gaps are visible
  useEffect(() => {
    const doc = analyzedDocuments.find((d) => d.id === selectedDocumentId)
    if (doc?.frameworks) {
      const docFrameworks = doc.frameworks
        .split(',')
        .map((f) => f.trim())
        .filter(Boolean)
      if (docFrameworks.length > 0) {
        setSelectedFrameworks(docFrameworks)
      }
    }
  }, [selectedDocumentId, analyzedDocuments])

  // Load analyzed-doc list for the sidebar.
  const loadDocuments = () => {
    setLoadError(null)
    apiJson<AnalyzedDocument[]>('/policy-gap-analysis/documents')
      .then((list) => {
        setAnalyzedDocuments(list)
        if (list.length > 0 && !list.some((d) => d.id === selectedDocumentId)) {
          setSelectedDocumentId(list[0].id)
        }
        if (list.length === 0) setSelectedDocumentId(null)
      })
      .catch((err) => setLoadError(err instanceof Error ? err.message : 'Failed to load documents'))
  }

  // Fetch extracted text for the read-only document modal.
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

  // Tear down document preview state.
  const closeView = () => {
    setViewingDocId(null)
    setViewText(null)
    setViewError(null)
  }

  // Download stored policy text for one analysis row.
  const handleDownload = async (doc: AnalyzedDocument) => {
    try {
      await apiDownloadPolicyDocument(doc.id, doc.file_name)
    } catch (err) {
      console.error(err)
      setAnalysisError(err instanceof Error ? err.message : 'Download failed')
    }
  }

  // Delete analysis record after confirmation; fix selection if needed.
  const handleRemove = async (doc: AnalyzedDocument, e: React.MouseEvent) => {
    e.stopPropagation()
    if (!window.confirm(`Remove "${doc.document_name}" and its gap analysis?`)) return
    try {
      await apiDelete(`/policy-gap-analysis/documents/${doc.id}`)
      setAnalyzedDocuments((prev) => prev.filter((d) => d.id !== doc.id))
      if (selectedDocumentId === doc.id) {
        const next = analyzedDocuments.find((d) => d.id !== doc.id)
        setSelectedDocumentId(next?.id ?? null)
      }
    } catch (err) {
      console.error(err)
      setAnalysisError(err instanceof Error ? err.message : 'Failed to remove document')
    }
  }

  const selectedDocument = analyzedDocuments.find((d) => d.id === selectedDocumentId)
  const gaps = normalizeGaps(selectedDocument?.gaps)
  const filteredGaps = gaps.filter(
    (g) =>
      selectedFrameworks.length === 0 || selectedFrameworks.includes(g.framework),
  )
  // Table: by default show only items to fix (Partial or Gap); toggle can show all
  const gapsToShow = showOnlyItemsToFix
    ? filteredGaps.filter((g) => g.status !== 'Compliant')
    : filteredGaps

  // Open LLM picker for re-run on the selected document.
  const openReanalyzeModal = () => {
    if (!selectedDocumentId || selectedFrameworks.length === 0 || isAnalyzing) return
    setModalLlmChoice('local')
    setModalLocalModel('primary')
    setGapLlmModal({ kind: 'reanalyze' })
  }

  useEffect(() => {
    if (!gapLlmModal) {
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
  }, [gapLlmModal])

  useEffect(() => {
    if (!gapLlmModal || !modelsStatus?.grc.enabled) return
    if (modalLlmChoice === 'grc' && !modelsStatus.grc.available) {
      setModalLlmChoice('local')
    }
  }, [gapLlmModal, modelsStatus, modalLlmChoice])

  // Close modal and reset hidden file input.
  const closeGapLlmModal = () => {
    setGapLlmModal(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  // Multipart upload to /policy-gap-analysis with framework + model options.
  const runGapUpload = async (
    file: File,
    choice: string,
    dualValidation: boolean,
    localModel: string | null,
  ) => {
    setAnalysisError(null)
    setIsAnalyzing(true)
    const formData = new FormData()
    formData.append('file', file)
    formData.append('frameworks', selectedFrameworks.join(','))
    formData.append('model_choice', choice)
    if (choice === 'local') {
      formData.append('dual_validation', dualValidation ? '1' : '0')
      if (!dualValidation && localModel) {
        formData.append('local_model', localModel)
      }
    }
    try {
      const doc = await apiFormData<AnalyzedDocument>('/policy-gap-analysis', formData)
      setAnalyzedDocuments((prev) => [doc, ...prev])
      setSelectedDocumentId(doc.id)
    } catch (error) {
      console.error('Analysis failed:', error)
      setAnalysisError(
        error instanceof Error
          ? error.message
          : 'Analysis failed. Is the backend (and AI service) running?',
      )
    } finally {
      setIsAnalyzing(false)
    }
  }

  // JSON reanalyze for the selected document id.
  const runGapReanalyze = async (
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
        frameworks: selectedFrameworks,
        model_choice: choice,
        dual_validation: choice === 'local' ? dualValidation : false,
      }
      if (choice === 'local' && !dualValidation && localModel) {
        body.local_model = localModel
      }
      const updated = await apiJson<AnalyzedDocument>('/policy-gap-analysis/reanalyze', {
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

  // Run upload or reanalyze after modal confirms model routing.
  const confirmGapLlmModal = async () => {
    if (!gapLlmModal) return
    const choice = modalLlmChoice === 'grc' ? 'grc' : 'local'
    const dual = choice === 'local' ? modalDualValidation : false
    // Only send a model override when running local single-pass.
    const localModel = choice === 'local' && !dual ? modalLocalModel : null
    const m = gapLlmModal
    closeGapLlmModal()
    if (m.kind === 'upload') {
      await runGapUpload(m.file, choice, dual, localModel)
    } else {
      await runGapReanalyze(choice, dual, localModel)
    }
  }

  // Compliance breakdown for chart (by status)
  const compliantCount = filteredGaps.filter((g) => g.status === 'Compliant').length
  const partialCount = filteredGaps.filter((g) => g.status === 'Partial').length
  const gapCount = filteredGaps.filter((g) => g.status === 'Gap').length
  const totalRequirements = filteredGaps.length
  const compliancePercentage =
    totalRequirements > 0
      ? Math.round(
          ((compliantCount + partialCount * 0.5) / totalRequirements) * 100
        )
      : 0
  const chartData = [
    { name: 'Compliant', value: compliantCount, color: '#22c55e' },
    { name: 'Partial', value: partialCount, color: '#eab308' },
    { name: 'Gap', value: gapCount, color: '#ef4444' },
  ].filter((d) => d.value > 0)

  // File input chose a document: open LLM modal in upload mode.
  const handleFileSelected = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files
    if (!files || files.length === 0) return
    const file = files[0]
    setModalLlmChoice('local')
    setModalLocalModel('primary')
    setGapLlmModal({ kind: 'upload', file })
  }

  // Tailwind badge classes for gap status column.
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

  // Tailwind badge classes for severity column.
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

  // Locale short date/time for tables.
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
    gapLlmModal?.kind === 'reanalyze' ? 'Re-analyze with which AI?' : 'Run gap analysis with which AI?'
  const modalSubtitle =
    gapLlmModal?.kind === 'upload' && gapLlmModal.file
      ? `File: ${gapLlmModal.file.name}`
      : 'Uses the selected frameworks for this document.'

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      {gapLlmModal && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50 dark:bg-black/60"
          role="presentation"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeGapLlmModal()
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="gap-llm-modal-title"
            className="w-full max-w-md rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 shadow-xl p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <h2
              id="gap-llm-modal-title"
              className="text-lg font-semibold text-slate-900 dark:text-slate-100"
            >
              {modalTitle}
            </h2>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{modalSubtitle}</p>
            {!modelsStatusLoaded && (
              <p className="mt-2 text-xs text-slate-400 dark:text-slate-500">Checking AI backends…</p>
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
                  name="gap-llm"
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
                    Runs on this machine. {!localAvailable ? 'Status: not detected — may still work if the server is up.' : 'Reachable.'}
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
                    name="gap-llm"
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
                      Hosted model (e.g. Colab/ngrok). {modelsStatus?.grc.name ? `Model: ${modelsStatus.grc.name}` : ''}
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
                      After lama 3.1, run a second pass with foundation sec on the same document and
                      merge results. Turn off for a faster single-model run. Not used for online (GRC).
                    </p>
                  </div>
                </label>
              ) : null}

              {modalLlmChoice === 'local' && !modalDualValidation ? (
                <div className="p-3 rounded-lg border border-slate-200 dark:border-slate-600 bg-slate-50/60 dark:bg-slate-700/30">
                  <label
                    htmlFor="gap-local-model"
                    className="block text-sm font-medium text-slate-800 dark:text-slate-200"
                  >
                    Local model
                  </label>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
                    Pick which LM Studio model runs the single-pass analysis.
                  </p>
                  <select
                    id="gap-local-model"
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
                onClick={closeGapLlmModal}
                className="px-4 py-2 text-sm font-medium text-slate-700 dark:text-slate-200 bg-white dark:bg-slate-700 border border-slate-300 dark:border-slate-600 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-600"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void confirmGapLlmModal()}
                disabled={modalLlmChoice === 'grc' && !grcAvailable}
                className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {gapLlmModal?.kind === 'reanalyze' ? 'Reanalyze' : 'Analyze'}
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <div className="flex flex-wrap items-start justify-between gap-4 mb-2">
          <div className="flex items-center gap-3">
            <div className="h-9 w-1 rounded-full bg-blue-500 dark:bg-blue-400" />
            <h1 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Policy Gap Analyzer</h1>
          </div>
        </div>
        <p className="text-sm text-slate-500 dark:text-slate-400 ml-4">
          Analyze policy compliance gaps against security frameworks. Results are saved so you can always see them. When you
          upload or reanalyze, you will choose the AI backend (local or online).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <Card title="Framework Selection">
          <div className="mb-4">
            <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
              Select Frameworks (one or more)
            </label>
            <select
              multiple
              value={selectedFrameworks}
              onChange={(e) => {
                const options = Array.from(e.target.selectedOptions).map(
                  (opt) => opt.value,
                )
                setSelectedFrameworks(options)
              }}
              className="block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500 text-base h-32 bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
              style={{ fontSize: '16px' }}
            >
              {frameworks.map((framework) => (
                <option key={framework} value={framework}>
                  {framework}
                </option>
              ))}
            </select>
            <p className="mt-2 text-xs text-gray-500 dark:text-slate-400">
              Hold Ctrl (Windows) or Cmd (Mac) to select multiple frameworks.
            </p>
            {analyzedDocuments.length > 0 && selectedDocumentId && (
              <div className="mt-3">
                <button
                  type="button"
                  onClick={openReanalyzeModal}
                  disabled={isAnalyzing || selectedFrameworks.length === 0}
                  className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {isAnalyzing ? 'Analyzing…' : 'Reanalyze with selected frameworks'}
                </button>
              </div>
            )}
          </div>
        </Card>

        <Card title="Document Upload">
          <div className="mb-4">
            <label className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
              Upload Policy Documents
            </label>
            <div className="mt-1 flex justify-center px-6 pt-5 pb-6 border-2 border-gray-300 dark:border-slate-600 border-dashed rounded-md">
              <div className="space-y-1 text-center">
                <svg
                  className="mx-auto h-12 w-12 text-gray-400 dark:text-slate-500"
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
                    <span>Upload files</span>
                    <input
                      ref={fileInputRef}
                      type="file"
                      className="sr-only"
                      multiple
                      accept=".pdf,.docx,.txt"
                      onChange={handleFileSelected}
                      disabled={isAnalyzing}
                    />
                  </label>
                  <p className="pl-1">or drag and drop</p>
                </div>
                <p className="text-xs text-gray-500 dark:text-slate-400">
                  PDF, DOCX, TXT up to 10MB. After you pick a file, choose local or online AI to run gap analysis.
                </p>
              </div>
            </div>
          </div>
          {isAnalyzing && (
            <p className="mt-2 text-sm text-blue-600 dark:text-blue-400">Analyzing document with AI…</p>
          )}
          {analysisError && (
            <p className="mt-2 text-sm text-red-600 dark:text-red-400">{analysisError}</p>
          )}
        </Card>
      </div>

      {(analyzedDocuments.length > 0 || !loadError) && (
        <Card title="Saved policies" className="mb-6">
          <p className="text-sm text-gray-600 dark:text-slate-400 mb-3">
            Select a policy to view its gap analysis. View text, download, or remove old policies.
          </p>
          {analyzedDocuments.length === 0 ? (
            <div className="flex flex-wrap items-center gap-3 py-2">
              <p className="text-sm text-gray-500 dark:text-slate-400">
                No analyzed documents yet. Upload a document above to run gap analysis.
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
          <p className="text-sm text-gray-600 dark:text-slate-400 mb-4">
            Distribution by status for selected frameworks
            {selectedDocument ? ` (${selectedDocument.document_name})` : ''}.
          </p>
          <div className="flex flex-col sm:flex-row items-center gap-6">
            <div className="w-full sm:w-64 h-64 flex-shrink-0 relative" style={{ minHeight: '256px' }}>
              {isAnalyzing ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <svg
                    className="w-full h-full"
                    viewBox="0 0 100 100"
                    style={{ maxWidth: '100%', maxHeight: '100%' }}
                  >
                    <defs>
                      <linearGradient id="chart-load-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                        <stop offset="0%" stopColor="#3b82f6" />
                        <stop offset="50%" stopColor="#8b5cf6" />
                        <stop offset="100%" stopColor="#06b6d4" />
                      </linearGradient>
                    </defs>
                    {/* Background ring */}
                    <circle
                      cx="50"
                      cy="50"
                      r="42"
                      fill="none"
                      stroke="#e5e7eb"
                      strokeWidth="8"
                    />
                    {/* Spinning gradient segment (group so spin is around donut center) */}
                    <g style={{ transformOrigin: '50px 50px' }} className="animate-spin">
                      <circle
                        cx="50"
                        cy="50"
                        r="42"
                        fill="none"
                        stroke="url(#chart-load-gradient)"
                        strokeWidth="8"
                        strokeLinecap="round"
                        strokeDasharray="66 198"
                      />
                    </g>
                  </svg>
                  <p className="absolute text-sm font-medium text-gray-500 dark:text-slate-400 animate-pulse" style={{ bottom: '28%', marginLeft: '6px' }}>
                    Analyzing…
                  </p>
                </div>
              ) : (
                <>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={chartData.length ? chartData : [{ name: 'No data', value: 1, color: '#e5e7eb' }]}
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
                        contentStyle={{ backgroundColor: 'white', border: '1px solid #e5e7eb', borderRadius: '6px', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                  {/* Custom legend below chart so color box and text align */}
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
              {selectedFrameworks.length > 0 ? (
                <ul className="list-disc list-inside space-y-1">
                  {selectedFrameworks.map((fw) => (
                    <li key={fw}>{fw}</li>
                  ))}
                </ul>
              ) : (
                <p>All frameworks</p>
              )}
            </div>
          </div>
        </Card>
      )}

      <Card title="Gap Analysis Results">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
          <p className="text-sm text-gray-600 dark:text-slate-400">
            {totalRequirements} requirement{totalRequirements !== 1 ? 's' : ''}: {compliantCount} Compliant, {partialCount} Partial, {gapCount} Gap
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
        <Table headers={['Policy', 'Framework Requirement', 'Description', 'Status', 'Severity', 'Actions']}>
          {gapsToShow.length === 0 && !isAnalyzing && (
            <tr>
              <td
                colSpan={6}
                className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-400"
              >
                {analyzedDocuments.length === 0
                  ? 'Select framework(s), then upload a policy document (PDF, DOCX, or TXT). Results will be saved so you can always see them.'
                  : selectedDocument
                    ? filteredGaps.length === 0
                      ? 'No gaps match the selected framework filter, or this document has no gaps.'
                      : 'No items to fix — all requirements are compliant for the selected frameworks.'
                    : 'Select a saved policy above or upload a new document.'}
              </td>
            </tr>
          )}
          {gapsToShow.map((gap) => (
            <tr key={gap.id} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
              <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900 dark:text-slate-100">
                {gap.policy}
              </td>
              <td className="px-6 py-4 text-sm text-gray-500 dark:text-slate-400 max-w-xs sm:max-w-md break-words align-top">
                {gap.requirement}
              </td>
              <td
                className="px-6 py-4 align-top text-[0.8rem] whitespace-normal text-gray-500 dark:text-slate-400 max-w-[220px]"
              >
                {gap.description?.trim() || '—'}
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
                {analyzedDocuments.find((d) => d.id === viewingDocId)?.document_name ?? 'Policy document'}
              </h3>
              <button type="button" onClick={closeView} className="text-gray-400 hover:text-gray-600 dark:text-slate-400 dark:hover:text-slate-200 text-xl">
                ✕
              </button>
            </div>
            <div className="flex-1 overflow-y-auto border border-slate-200 dark:border-slate-600 rounded p-4 bg-gray-50 dark:bg-slate-700/50 min-h-[200px]">
              {viewError && <p className="text-sm text-red-600 dark:text-red-400">{viewError}</p>}
              {viewText !== null && (
                <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans">{viewText}</pre>
              )}
              {viewText === null && !viewError && <p className="text-sm text-gray-500 dark:text-slate-400">Loading…</p>}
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
                  <h3 className="text-lg font-medium text-gray-900 dark:text-slate-100">{selectedGap.policy}</h3>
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
                  <h4 className="text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">Missing Controls:</h4>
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
                    <p className="text-sm text-gray-600 dark:text-slate-400">{selectedGap.recommendations}</p>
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

export default PolicyGapAnalyzer
