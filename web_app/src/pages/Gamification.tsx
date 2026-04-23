import { useEffect, useState } from 'react'
import Card from '../components/Card'
import Table from '../components/Table'
import { apiJson } from '../api'

interface LeaderboardEntry {
  user_id: number
  email: string
  full_name?: string | null
  total_points: number
}

interface PolicyDocumentPublic {
  id: number
  document_name: string
  file_name: string
  created_at: string
}

interface GeneratedQuizListItem {
  id: number
  title: string
  source_type: string
  created_at: string
}

interface GeneratedQuizDetail {
  id: number
  title: string
  source_type: string
  created_at: string
  quiz_content: string
}

interface ParsedQuizQuestion {
  question: string
  options: string[]
  correct_index: number
}

// Fix common malformed quiz JSON where `options` array is not closed before `correct_index`.
function repairMissingOptionsArrayClose(jsonStr: string): string {
  return jsonStr.replace(/(?<!\]),\s*("correct_index"\s*:\s*\d+)/g, '],$1')
}

// Parse stored quiz JSON into rows for the admin preview table.
function parseQuizContentForView(quizContent: string): ParsedQuizQuestion[] | null {
  try {
    const data = JSON.parse(repairMissingOptionsArrayClose(quizContent)) as { questions?: unknown[] }
    if (!data?.questions || !Array.isArray(data.questions)) return null
    const out: ParsedQuizQuestion[] = []
    for (const q of data.questions as Record<string, unknown>[]) {
      if (!q || typeof q !== 'object') continue
      const question = String(q.question ?? '').trim()
      const options = Array.isArray(q.options) ? q.options.map((o) => String(o).trim()).filter(Boolean) : []
      const correct_index = Number(q.correct_index)
      if (!question || options.length < 2) continue
      out.push({
        question,
        options,
        correct_index: Number.isFinite(correct_index) && correct_index >= 0 && correct_index < options.length ? correct_index : 0,
      })
    }
    return out.length > 0 ? out : null
  } catch {
    return null
  }
}

const CYBERSECURITY_AWARENESS_CARD = {
  id: 'cybersecurity_awareness',
  document_name: 'Cybersecurity awareness',
} as const

type QuizKpiCard = PolicyDocumentPublic | typeof CYBERSECURITY_AWARENESS_CARD

// Type guard: synthetic card for non-policy awareness quizzes.
function isCybersecurityAwareness(card: QuizKpiCard): card is typeof CYBERSECURITY_AWARENESS_CARD {
  return (card as { id?: string }).id === 'cybersecurity_awareness'
}

// Admin: leaderboard, quiz generation from policies or awareness template, previews.
const Gamification = () => {
  const [entries, setEntries] = useState<LeaderboardEntry[]>([])
  const [policyDocuments, setPolicyDocuments] = useState<PolicyDocumentPublic[]>([])
  const [loading, setLoading] = useState(true)
  const [quizCardsLoading, setQuizCardsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [generatingFor, setGeneratingFor] = useState<QuizKpiCard | null>(null)
  const [quizResult, setQuizResult] = useState<{ title: string; content: string } | null>(null)
  const [quizError, setQuizError] = useState<string | null>(null)
  const [normalizeLoading, setNormalizeLoading] = useState(false)
  const [normalizeResult, setNormalizeResult] = useState<{ updated: number; total: number } | null>(null)
  const [normalizeError, setNormalizeError] = useState<string | null>(null)
  const [quizzes, setQuizzes] = useState<GeneratedQuizListItem[]>([])
  const [quizzesLoading, setQuizzesLoading] = useState(true)
  const [viewingQuiz, setViewingQuiz] = useState<GeneratedQuizDetail | null>(null)
  const [viewingQuizLoading, setViewingQuizLoading] = useState(false)
  const [deleteConfirmId, setDeleteConfirmId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  // Fetch quiz leaderboard and map total_score → total_points for the table.
  const loadLeaderboard = () => {
    setLoading(true)
    setError(null)
    apiJson<{ user_id: number; email: string; full_name: string | null; total_score: number }[]>('/quiz/leaderboard', { method: 'GET' })
      .then((rows) => setEntries(rows.map((e) => ({ user_id: e.user_id, email: e.email, full_name: e.full_name, total_points: e.total_score }))))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load leaderboard'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadLeaderboard()
  }, [])

  // Policies eligible as quiz sources.
  const loadPolicyDocuments = () => {
    setQuizCardsLoading(true)
    apiJson<PolicyDocumentPublic[]>('/policy-documents')
      .then(setPolicyDocuments)
      .catch(() => setPolicyDocuments([]))
      .finally(() => setQuizCardsLoading(false))
  }

  useEffect(() => {
    loadPolicyDocuments()
  }, [])

  // Admin list of generated quizzes.
  const loadQuizzes = () => {
    setQuizzesLoading(true)
    apiJson<GeneratedQuizListItem[]>('/quiz/generated', { method: 'GET' })
      .then(setQuizzes)
      .catch(() => setQuizzes([]))
      .finally(() => setQuizzesLoading(false))
  }

  useEffect(() => {
    loadQuizzes()
  }, [])

  const quizKpiCards: QuizKpiCard[] = [CYBERSECURITY_AWARENESS_CARD, ...policyDocuments]

  // POST /quiz/generate for awareness or a specific policy doc.
  const handleGenerateQuiz = async (card: QuizKpiCard) => {
    setGeneratingFor(card)
    setQuizResult(null)
    setQuizError(null)
    try {
      if (isCybersecurityAwareness(card)) {
        const res = await apiJson<{ id: number; title: string; quiz_content: string }>('/quiz/generate', {
          method: 'POST',
          body: JSON.stringify({ type: 'cybersecurity_awareness' }),
        })
        setQuizResult({ title: res.title, content: res.quiz_content })
      } else {
        const res = await apiJson<{ id: number; title: string; quiz_content: string }>('/quiz/generate', {
          method: 'POST',
          body: JSON.stringify({ type: 'policy', policy_document_id: card.id }),
        })
        setQuizResult({ title: res.title, content: res.quiz_content })
      }
    } catch (err) {
      setQuizError(err instanceof Error ? err.message : 'Failed to generate quiz')
    } finally {
      setGeneratingFor(null)
    }
  }

  // Repair/normalize stored quiz JSON server-side.
  const handleNormalizeQuizDatabase = async () => {
    setNormalizeLoading(true)
    setNormalizeResult(null)
    setNormalizeError(null)
    try {
      const res = await apiJson<{ updated: number; total: number }>('/admin/quiz/normalize-database', {
        method: 'POST',
      })
      setNormalizeResult(res)
    } catch (err) {
      setNormalizeError(err instanceof Error ? err.message : 'Failed to normalize quiz database')
    } finally {
      setNormalizeLoading(false)
    }
  }

  // Load one quiz for the admin preview modal.
  const handleViewQuiz = async (id: number) => {
    setViewingQuizLoading(true)
    setViewingQuiz(null)
    try {
      const detail = await apiJson<GeneratedQuizDetail>(`/quiz/generated/${id}`)
      setViewingQuiz(detail)
    } catch {
      setViewingQuiz(null)
    } finally {
      setViewingQuizLoading(false)
    }
  }

  // DELETE generated quiz and refresh list.
  const handleDeleteQuiz = async (id: number) => {
    setDeletingId(id)
    try {
      await apiJson(`/quiz/generated/${id}`, { method: 'DELETE' })
      setDeleteConfirmId(null)
      loadQuizzes()
    } finally {
      setDeletingId(null)
    }
  }

  // Table/datetime formatting.
  const formatDate = (iso: string) => {
    if (!iso) return '—'
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  }

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Gamification</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          Generate quizzes and view the leaderboard.
        </p>
      </div>

      <Card title="Generate quizzes" className="mb-8">
        <p className="text-sm text-gray-500 dark:text-slate-400 mb-4">
          Generate quizzes from saved policy documents or cybersecurity awareness. Employees will see generated quizzes on their Quizzes page.
        </p>
        {quizCardsLoading && <p className="text-gray-600 dark:text-slate-400">Loading...</p>}
        {!quizCardsLoading && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {quizKpiCards.map((card) => {
              const isCybersecurity = isCybersecurityAwareness(card)
              const name = isCybersecurity ? card.document_name : card.document_name
              const isGenerating = generatingFor === card
              return (
                <div
                  key={isCybersecurity ? 'cybersecurity_awareness' : `policy-${card.id}`}
                  className="rounded-lg border border-slate-200 dark:border-slate-600 p-4 bg-slate-50/50 dark:bg-slate-700/30 flex flex-col"
                >
                  <h4 className="text-base font-medium text-gray-900 dark:text-slate-100 mb-2">{name}</h4>
                  <p className="text-sm text-gray-600 dark:text-slate-400 mb-4 flex-1">
                    {isCybersecurity
                      ? 'General cybersecurity best practices, phishing, passwords, and safe browsing.'
                      : 'Generate a quiz based on this policy document.'}
                  </p>
                  <button
                    type="button"
                    onClick={() => handleGenerateQuiz(card)}
                    disabled={isGenerating}
                    className="w-full px-4 py-2 rounded-md text-sm font-medium bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {isGenerating ? 'Generating...' : 'Generate'}
                  </button>
                </div>
              )
            })}
          </div>
        )}
        <div className="mt-6 pt-4 border-t border-slate-200 dark:border-slate-600">
          <p className="text-sm text-gray-500 dark:text-slate-400 mb-2">
            If quizzes were saved with raw model output, normalize them so only the quiz JSON is stored.
          </p>
          <button
            type="button"
            onClick={handleNormalizeQuizDatabase}
            disabled={normalizeLoading}
            className="px-4 py-2 rounded-md text-sm font-medium bg-slate-600 text-white hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {normalizeLoading ? 'Normalizing…' : 'Normalize quiz database'}
          </button>
          {normalizeResult !== null && (
            <p className="mt-2 text-sm text-green-600 dark:text-green-400">
              {normalizeResult.updated === 0
                ? `No quizzes needed updating (all ${normalizeResult.total} already in correct format).`
                : `Updated ${normalizeResult.updated} of ${normalizeResult.total} quiz${normalizeResult.total !== 1 ? 'zes' : ''} in the database.`}
            </p>
          )}
          {normalizeError && (
            <p className="mt-2 text-sm text-red-600 dark:text-red-400">{normalizeError}</p>
          )}
        </div>
      </Card>

      <Card title="Generated quizzes" className="mb-8">
        <p className="text-sm text-gray-500 dark:text-slate-400 mb-4">
          View or delete quizzes. Employees see these on their Quizzes page.
        </p>
        {quizzesLoading && <p className="text-gray-600 dark:text-slate-400">Loading quizzes...</p>}
        {!quizzesLoading && (
          <Table headers={['Title', 'Source', 'Created', 'Actions']}>
            {quizzes.map((quiz) => (
              <tr key={quiz.id} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                <td className="px-6 py-4 text-sm font-medium text-gray-900 dark:text-slate-100">
                  {quiz.title}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                  {quiz.source_type === 'cybersecurity_awareness' ? 'Cybersecurity awareness' : 'Policy-based'}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                  {formatDate(quiz.created_at)}
                </td>
                <td className="px-6 py-4 whitespace-nowrap">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleViewQuiz(quiz.id)}
                      className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:underline"
                    >
                      View
                    </button>
                    <span className="text-slate-300 dark:text-slate-600">|</span>
                    <button
                      type="button"
                      onClick={() => setDeleteConfirmId(quiz.id)}
                      className="text-sm font-medium text-red-600 dark:text-red-400 hover:underline"
                    >
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {quizzes.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-6 py-4 text-sm text-gray-600 dark:text-slate-400"
                >
                  No generated quizzes yet.
                </td>
              </tr>
            )}
          </Table>
        )}
      </Card>

      {(quizResult || quizError) && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
          onClick={() => { setQuizResult(null); setQuizError(null) }}
          role="dialog"
          aria-modal="true"
          aria-label="Generated quiz"
        >
          <div
            className="bg-white dark:bg-slate-800 rounded-xl shadow-xl max-w-2xl w-full max-h-[85vh] flex flex-col border border-slate-200 dark:border-slate-700"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-700 flex-shrink-0">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-slate-100">
                {quizResult ? quizResult.title : 'Quiz generation'}
              </h3>
              <button
                type="button"
                onClick={() => { setQuizResult(null); setQuizError(null) }}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-slate-300 text-xl leading-none"
                aria-label="Close"
              >
                ×
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6">
              {quizError && <p className="text-red-600 dark:text-red-400 text-sm">{quizError}</p>}
              {quizResult && (
                <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans">
                  {quizResult.content}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}

      {/* View quiz modal */}
      {(viewingQuiz !== null || viewingQuizLoading) && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
          onClick={() => !viewingQuizLoading && setViewingQuiz(null)}
          role="dialog"
          aria-modal="true"
          aria-label="View quiz"
        >
          <div
            className="bg-white dark:bg-slate-800 rounded-xl shadow-xl max-w-2xl w-full max-h-[85vh] flex flex-col border border-slate-200 dark:border-slate-700"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-700 flex-shrink-0">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-slate-100 truncate pr-2">
                {viewingQuiz ? viewingQuiz.title : 'Quiz'}
              </h3>
              <button
                type="button"
                onClick={() => setViewingQuiz(null)}
                disabled={viewingQuizLoading}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-slate-300 text-xl leading-none disabled:opacity-50"
                aria-label="Close"
              >
                ×
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-6">
              {viewingQuizLoading && <p className="text-gray-600 dark:text-slate-400">Loading...</p>}
              {viewingQuiz && !viewingQuizLoading && (() => {
                const questions = parseQuizContentForView(viewingQuiz.quiz_content)
                return (
                  <>
                    <p className="text-xs text-gray-500 dark:text-slate-400 mb-4">
                      {viewingQuiz.source_type === 'cybersecurity_awareness' ? 'Cybersecurity awareness' : 'Policy-based'} · {formatDate(viewingQuiz.created_at)}
                    </p>
                    {questions ? (
                      <div className="space-y-5">
                        {questions.map((q, idx) => (
                          <div
                            key={idx}
                            className="rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50/50 dark:bg-slate-800/50 p-4"
                          >
                            <p className="text-sm font-semibold text-gray-900 dark:text-slate-100 mb-2">
                              {idx + 1}. {q.question}
                            </p>
                            <ul className="list-none space-y-1.5">
                              {q.options.map((opt, oidx) => (
                                <li
                                  key={oidx}
                                  className={`text-sm ${oidx === q.correct_index ? 'text-green-700 dark:text-green-300 font-medium' : 'text-gray-700 dark:text-slate-300'}`}
                                >
                                  <span className="mr-2">{String.fromCharCode(65 + oidx)}.</span>
                                  {opt}
                                  {oidx === q.correct_index && (
                                    <span className="ml-2 text-green-600 dark:text-green-400">✓ Correct</span>
                                  )}
                                </li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-slate-200 font-sans bg-slate-50 dark:bg-slate-900/50 p-4 rounded-lg">
                        {viewingQuiz.quiz_content}
                      </pre>
                    )}
                  </>
                )
              })()}
            </div>
          </div>
        </div>
      )}

      {/* Delete confirm modal */}
      {deleteConfirmId !== null && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
          onClick={() => !deletingId && setDeleteConfirmId(null)}
          role="dialog"
          aria-modal="true"
          aria-label="Confirm delete"
        >
          <div
            className="bg-white dark:bg-slate-800 rounded-xl shadow-xl max-w-sm w-full p-6 border border-slate-200 dark:border-slate-700"
            onClick={(e) => e.stopPropagation()}
          >
            <p className="text-gray-900 dark:text-slate-100 font-medium mb-2">Delete this quiz?</p>
            <p className="text-sm text-gray-600 dark:text-slate-400 mb-4">
              This will remove the quiz and all attempt records. This cannot be undone.
            </p>
            <div className="flex gap-3 justify-end">
              <button
                type="button"
                onClick={() => setDeleteConfirmId(null)}
                disabled={!!deletingId}
                className="px-4 py-2 rounded-md text-sm font-medium border border-slate-300 dark:border-slate-600 text-gray-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => handleDeleteQuiz(deleteConfirmId)}
                disabled={!!deletingId}
                className="px-4 py-2 rounded-md text-sm font-medium bg-red-600 text-white hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {deletingId === deleteConfirmId ? 'Deleting…' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      <Card title="Leaderboard" className="mb-8">
        <p className="text-sm text-gray-500 dark:text-slate-400 mb-3">
          Employees ranked by quiz points (includes in-progress quiz score).
        </p>
        {loading && <p className="text-gray-600 dark:text-slate-400">Loading leaderboard...</p>}
        {error && <p className="text-red-600 dark:text-red-400">{error}</p>}

        {!loading && !error && (
          <Table headers={['Rank', 'Name', 'Email', 'Points']}>
            {entries.map((entry, index) => (
              <tr key={entry.user_id} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900 dark:text-slate-100">
                  #{index + 1}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900 dark:text-slate-100">
                  {entry.full_name || 'N/A'}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                  {entry.email}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">
                  {entry.total_points.toLocaleString()}
                </td>
              </tr>
            ))}
            {entries.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-400"
                >
                  No gamification activity yet.
                </td>
              </tr>
            )}
          </Table>
        )}
      </Card>
    </div>
  )
}

export default Gamification
